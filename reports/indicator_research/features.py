"""Causal feature table for the indicator research (see ta.py for the indicator maths).

`build(times, bid, ask, bar_minutes)` returns arrays aligned to the entry bars. Keys ending in
nothing are "as of the last CLOSED bar before bar i" (safe to use for an entry on bar i).
Keys starting with "now_" include bar i itself and are used only for bar-close exits.
"""
from __future__ import annotations

import numpy as np
import ta

from ashtar_bot.indicators import causal_nw, gaussian_weights
from ashtar_bot.releases import load_release_times


def build(times: np.ndarray, bid: np.ndarray, ask: np.ndarray, bar_minutes: int) -> dict[str, np.ndarray]:
    t = times.astype(np.int64)
    o = (bid[:, 0] + ask[:, 0]) / 2
    h = (bid[:, 1] + ask[:, 1]) / 2
    lo = (bid[:, 2] + ask[:, 2]) / 2
    c = (bid[:, 3] + ask[:, 3]) / 2
    per_day = int(24 * 60 / bar_minutes)
    F: dict[str, np.ndarray] = {}
    P = ta.prev
    F["close"] = P(c)
    a14 = ta.atr(h, lo, c, 14)
    F["atr"] = P(a14)
    F["atr_pct"] = P(ta.rolling_percentile(a14, 10 * per_day))
    adx_v, pdi, mdi = ta.adx(h, lo, c, 14)
    F["adx"], F["pdi"], F["mdi"] = P(adx_v), P(pdi), P(mdi)
    F["rsi"] = P(ta.rsi(c, 14))
    F["rsi7"] = P(ta.rsi(c, 7))
    F["stoch"] = P(ta.stochastic(h, lo, c, 14, 3))
    F["cci"] = P(ta.cci(h, lo, c, 20))
    _, _, hist = ta.macd(c)
    F["macd_hist"] = P(hist)
    mid20 = ta.sma(c, 20)
    sd20 = ta.rolling_std(c, 20)
    F["bb_up"], F["bb_lo"] = P(mid20 + 2 * sd20), P(mid20 - 2 * sd20)
    F["bb_width_pct"] = P(ta.rolling_percentile(4 * sd20 / mid20, 10 * per_day))
    e20 = ta.ema(c, 20)
    a10 = ta.atr(h, lo, c, 10)
    F["kc_up"], F["kc_lo"] = P(e20 + 1.5 * a10), P(e20 - 1.5 * a10)
    F["st"] = P(ta.supertrend(h, lo, c, 10, 3.0))
    F["vwap"] = P(ta.session_vwap(t, h, lo, c))
    piv = ta.daily_pivots(t, h, lo, c)
    F["pivot"], F["r1"], F["s1"] = piv["p"], piv["r1"], piv["s1"]  # previous day: already causal
    F["don_hi"], F["don_lo"] = P(ta.rolling_max(h, 20)), P(ta.rolling_min(lo, 20))
    for n in (5, 10, 20):
        F[f"swing_lo{n}"], F[f"swing_hi{n}"] = P(ta.rolling_min(lo, n)), P(ta.rolling_max(h, n))
    for f, s in ((25, 50), (50, 200), (9, 21), (20, 50)):
        F[f"ema{f}_{s}_e"] = P(np.sign(ta.ema(c, f) - ta.ema(c, s)))
    # Higher timeframes from closed buckets only.
    for label, seconds in (("1h", 3600), ("4h", 14400)):
        _, ho, hh, hl, hc, pos = ta.resample(t, o, h, lo, c, seconds)
        A = lambda v, pos=pos: ta.align(v, pos)  # noqa: E731
        for f, s in ((9, 21), (12, 26), (20, 50), (25, 50), (25, 100), (50, 100), (50, 200), (10, 30)):
            F[f"ema{f}_{s}_{label}"] = A(np.sign(ta.ema(hc, f) - ta.ema(hc, s)))
        F[f"st_{label}"] = A(ta.supertrend(hh, hl, hc, 10, 3.0))
        F[f"adx_{label}"] = A(ta.adx(hh, hl, hc, 14)[0])
        F[f"rsi_{label}"] = A(ta.rsi(hc, 14))
        F[f"macd_hist_{label}"] = A(ta.macd(hc)[2])
        top, bot = ta.ichimoku_cloud(hh, hl)
        F[f"ichi_top_{label}"], F[f"ichi_bot_{label}"], F[f"close_{label}"] = A(top), A(bot), A(hc)
    # Calendar / microstructure.
    F["hour"] = ((t // 3600) % 24).astype(np.float64)
    F["weekday"] = (((t // 86400) + 3) % 7).astype(np.float64)  # 0 = Monday
    spread = ask[:, 3] - bid[:, 3]
    F["spread"] = P(spread)
    F["spread_ratio"] = P(spread / np.where(ta.sma(spread, per_day) > 0, ta.sma(spread, per_day), np.nan))
    rel = np.array(load_release_times(), dtype=np.int64)
    j = np.searchsorted(rel, t)
    nxt = np.where(j < rel.size, rel[np.minimum(j, rel.size - 1)] - t, 10**9)
    prv = np.where(j > 0, t - rel[np.maximum(j - 1, 0)], 10**9)
    F["min_to_next_release"] = nxt / 60.0
    F["min_since_release"] = prv / 60.0
    # Exit-only (bar i included): NWE midline (causal endpoint) and RSI.
    F["now_close"] = c
    F["now_mid"] = causal_nw(c, gaussian_weights(8.0, 500))
    F["now_rsi"] = ta.rsi(c, 14)
    F["now_high"], F["now_low"] = h, lo
    return F
