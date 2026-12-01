"""Multi-timeframe moving-average features for the 1-minute (or 5-minute proxy) confluence tests.

`build(times, bid, ask, fast_minutes)` returns arrays aligned to the FAST bars, each "as of the
close of bar i" (callers shift by one bar before using them for an entry on bar i+1).
Higher-timeframe values come from the last bucket that had fully closed before bar i opened.
Values within WARMUP fast bars after a data gap are NaN (EMAs would be stale).
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "indicator_research"))
import ta  # noqa: E402

from ashtar_bot.indicators import causal_nw, gaussian_weights  # noqa: E402

WARMUP = 60


def _stack(c: np.ndarray, f: int, m: int, s: int, kind: str = "ema") -> np.ndarray:
    fn = ta.ema if kind == "ema" else ta.sma
    a, b, d = fn(c, f), fn(c, m), fn(c, s)
    out = np.where((a > b) & (b > d), 1.0, np.where((a < b) & (b < d), -1.0, 0.0))
    out[~(np.isfinite(a) & np.isfinite(b) & np.isfinite(d))] = np.nan
    return out


def build(times: np.ndarray, bid: np.ndarray, ask: np.ndarray, fast_minutes: int) -> dict[str, np.ndarray]:
    t = times.astype(np.int64)
    o = (bid[:, 0] + ask[:, 0]) / 2
    h = (bid[:, 1] + ask[:, 1]) / 2
    lo = (bid[:, 2] + ask[:, 2]) / 2
    c = (bid[:, 3] + ask[:, 3]) / 2
    F: dict[str, np.ndarray] = {"open": o, "high": h, "low": lo, "close": c}
    e9, e21, e50 = ta.ema(c, 9), ta.ema(c, 21), ta.ema(c, 50)
    F["e9"], F["e21"], F["e50"] = e9, e21, e50
    F["stack_fast"] = _stack(c, 9, 21, 50)
    F["sma_stack_fast"] = _stack(c, 20, 50, 100, "sma")
    F["e9_21_fast"] = np.sign(e9 - e21)
    F["turn_fast"] = np.sign(c - e9)
    F["nwe_mid_fast"] = causal_nw(c, gaussian_weights(8.0, 500))
    tfs = [("5m", 300), ("15m", 900), ("1h", 3600)] if fast_minutes == 1 else [("15m", 900), ("1h", 3600)]
    for label, seconds in tfs:
        _, ho, hh, hl, hc, pos = ta.resample(t, o, h, lo, c, seconds)
        F[f"stack_{label}"] = ta.align(_stack(hc, 9, 21, 50), pos)
        if label == "15m":
            F["atr_15m"] = ta.align(ta.atr(hh, hl, hc, 14), pos)
        if label == "1h":
            F["bias_1h"] = ta.align(np.sign(ta.ema(hc, 25) - ta.ema(hc, 50)), pos)  # the bot's E4 pair
    if fast_minutes == 5:
        F["stack_5m"] = F["stack_fast"]
    gap = np.zeros(t.shape[0], dtype=bool)
    jumps = np.flatnonzero(np.diff(t) > 3 * 60 * fast_minutes) + 1
    for j in jumps:
        gap[j : j + WARMUP] = True
    for key in ("stack_fast", "sma_stack_fast", "e9_21_fast", "turn_fast"):
        F[key] = np.where(gap, np.nan, F[key])
    F["gap_after"] = np.concatenate([np.diff(t), [0]])  # seconds to the next bar
    F["hour"] = ((t // 3600) % 24).astype(float)
    return F


def triggers(F: dict[str, np.ndarray]) -> dict[str, np.ndarray]:
    """Standalone entry signals (+1 buy / -1 sell / 0) for an entry at the OPEN of bar i, using
    bars closed by then (index k = i - 1)."""
    n = F["close"].shape[0]
    sf, s5, s15, b1 = F["stack_fast"], F["stack_5m"], F["stack_15m"], F["bias_1h"]
    htf = np.where((s15 == b1) & np.isfinite(s15) & (s15 != 0), s15, 0.0)
    all_al = np.where((sf == s5) & (s5 == htf) & (htf != 0), htf, 0.0)
    prev_all = np.concatenate([[0.0], all_al[:-1]])
    new_all = np.where((all_al != 0) & (prev_all != all_al), all_al, 0.0)
    x = F["e9_21_fast"]
    px = np.concatenate([[np.nan], x[:-1]])
    cross = np.where((x != px) & np.isfinite(px) & (x == htf) & (s5 == htf), htf, 0.0)
    c, lo, hi, e9, e21, e50 = F["close"], F["low"], F["high"], F["e9"], F["e21"], F["e50"]
    pb_buy = (htf > 0) & (s5 > 0) & (e21 > e50) & (lo <= e21) & (c > e9)
    pb_sell = (htf < 0) & (s5 < 0) & (e21 < e50) & (hi >= e21) & (c < e9)
    pull = np.where(pb_buy, 1.0, np.where(pb_sell, -1.0, 0.0))
    mid = F["nwe_mid_fast"]
    pm = np.concatenate([[np.nan], mid[:-1]])
    pc = np.concatenate([[np.nan], c[:-1]])
    up = (c > mid) & (pc <= pm) & (htf > 0) & (s5 > 0)
    dn = (c < mid) & (pc >= pm) & (htf < 0) & (s5 < 0)
    nwe = np.where(up, 1.0, np.where(dn, -1.0, 0.0))
    out = {"stack_all_new": new_all, "ema9_21_cross": cross, "pullback_ema21": pull, "nwe_mid_cross": nwe}
    for k, v in out.items():
        v = np.nan_to_num(v, nan=0.0)
        out[k] = np.concatenate([[0.0], v[:-1]])[:n]  # shift: signal at k acts at open of k + 1
    return out


def gates(F: dict[str, np.ndarray]) -> dict[str, tuple[np.ndarray, np.ndarray]]:
    """Confirmation filters for the 15m default: (allow_buy, allow_sell) as of the close of bar i."""
    sf, s5, s15, b1 = F["stack_fast"], F["stack_5m"], F["stack_15m"], F["bias_1h"]
    out = {
        "fast_stack_with": (sf > 0, sf < 0),
        "fast_stack_against": (sf < 0, sf > 0),
        "fast_turn_with": (F["turn_fast"] > 0, F["turn_fast"] < 0),
        "fast_ema9_21_with": (F["e9_21_fast"] > 0, F["e9_21_fast"] < 0),
        "fast_sma_stack_with": (F["sma_stack_fast"] > 0, F["sma_stack_fast"] < 0),
        "fast_above_nwe_mid": (F["close"] > F["nwe_mid_fast"], F["close"] < F["nwe_mid_fast"]),
        "fast_and_5m_stack_with": ((sf > 0) & (s5 > 0), (sf < 0) & (s5 < 0)),
        "all_tf_stack_with": ((sf > 0) & (s5 > 0) & (s15 > 0) & (b1 > 0), (sf < 0) & (s5 < 0) & (s15 < 0) & (b1 < 0)),
        "fast_turn_and_15m_1h_with": (
            (F["turn_fast"] > 0) & (s15 > 0) & (b1 > 0),
            (F["turn_fast"] < 0) & (s15 < 0) & (b1 < 0),
        ),
    }
    return out
