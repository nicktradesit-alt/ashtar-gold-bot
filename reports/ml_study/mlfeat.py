"""Causal features for every 15m entry bar, for both trade sides (research, backtest only).

A row for entry bar i (which opens at times15[i]) uses only bars that had closed before it opened.
Directional features are multiplied by the side (+1 buy, -1 sell), so "positive" always means
"in favour of the trade". The model sees EMAs as numbers (distance, order, slope), not as rules.

Feature groups:
- momentum: moves over the last 1-96 bars in ATR, the fastest 1-hour move, share of up closes
- structure: where price sits in the last 20/50/100-bar range, distance to those swing highs/lows,
  20/50-bar regression slope, higher-highs/higher-lows count over recent swings
- volatility: ATR percentile, last bar's range, ATR now vs 1 day ago
- EMA ribbon 25/50/75/100/150/200 on 15m, 1h and 4h: distance from price, order, width, EMA 200 slope
- HyperTrend direction on 1h and 4h, RSI(14), hour of day and weekday
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[0] / "indicator_research"))
sys.path.insert(0, str(HERE.parents[0] / "ema_grid"))
import ta  # noqa: E402
from emafeat import _resample  # noqa: E402

from ashtar_bot.indicators import hypertrend  # noqa: E402

RIBBON = (25, 50, 75, 100, 150, 200)
NAN = np.nan


def _lag(x: np.ndarray, k: int) -> np.ndarray:
    out = np.full_like(x, NAN, dtype=float)
    out[k:] = x[:-k]
    return out


def _roll_max(x: np.ndarray, n: int) -> np.ndarray:
    return ta.rolling_max(x, n)


def _roll_min(x: np.ndarray, n: int) -> np.ndarray:
    return ta.rolling_min(x, n)


def _slope(c: np.ndarray, n: int) -> np.ndarray:
    """Least-squares slope of the last n closes (per bar)."""

    x = np.arange(n) - (n - 1) / 2
    denom = float((x**2).sum())
    out = np.full(c.shape[0], NAN)
    for i in range(n - 1, c.shape[0]):
        w = c[i - n + 1 : i + 1]
        out[i] = float((x * (w - w.mean())).sum()) / denom
    return out


def _swing_counts(h: np.ndarray, lo: np.ndarray, width: int = 3, lookback: int = 6) -> tuple[np.ndarray, np.ndarray]:
    """Net count of higher-highs and higher-lows among the last `lookback` confirmed swing points.

    A swing high at j is confirmed only `width` bars later, so the value at bar i uses swings up to i - width.
    """

    n = h.shape[0]
    is_hi = np.zeros(n, dtype=bool)
    is_lo = np.zeros(n, dtype=bool)
    for j in range(width, n - width):
        seg_h = h[j - width : j + width + 1]
        seg_l = lo[j - width : j + width + 1]
        is_hi[j] = h[j] == seg_h.max()
        is_lo[j] = lo[j] == seg_l.min()
    hh = np.full(n, NAN)
    hl = np.full(n, NAN)
    his: list[float] = []
    los: list[float] = []
    for i in range(n):
        j = i - width
        if j >= 0:
            if is_hi[j]:
                his.append(h[j])
            if is_lo[j]:
                los.append(lo[j])
        if len(his) > lookback:
            his = his[-lookback:]
        if len(los) > lookback:
            los = los[-lookback:]
        if len(his) >= 3:
            hh[i] = float(np.sign(np.diff(his)).sum())
        if len(los) >= 3:
            hl[i] = float(np.sign(np.diff(los)).sum())
    return hh, hl


class Features:
    def __init__(self, t5: np.ndarray, b5: np.ndarray, a5: np.ndarray, t15: np.ndarray) -> None:
        mid5 = (b5 + a5) / 2
        T = t15.astype(np.int64)
        self.times = T
        n = T.shape[0]
        # 15m bars (mid), as the engine sees them; feature row i uses bar i-1 and earlier.
        k15, o, h, lo, c = _resample(t5, mid5[:, 0], mid5[:, 1], mid5[:, 2], mid5[:, 3], 15)
        idx = np.searchsorted(k15 + 900, T, side="right") - 1
        ok = idx >= 0
        ii = np.maximum(idx, 0)

        def al(x: np.ndarray) -> np.ndarray:
            return np.where(ok, x[ii], NAN)

        atr = ta.atr(h, lo, c, 14)
        sym: dict[str, np.ndarray] = {}  # same for both sides
        dirn: dict[str, np.ndarray] = {}  # sign flips with the side
        for k in (1, 2, 4, 8, 16, 32, 96):
            dirn[f"ret_{k}"] = al((c - _lag(c, k)) / atr)
        move4 = (c - _lag(c, 4)) / atr
        dirn["fast_move_1h"] = al(move4)
        sym["fast_move_1h_abs"] = al(np.abs(move4))
        sym["max_abs_move_1h_last_day"] = al(ta.rolling_max(np.abs(move4), 96))
        up = (c > _lag(c, 1)).astype(float)
        dirn["up_share_20"] = al(ta.sma(up, 20) - 0.5)
        for n_ in (20, 50, 100):
            hi = _roll_max(h, n_)
            low = _roll_min(lo, n_)
            rng = np.where(hi - low > 0, hi - low, NAN)
            dirn[f"range_pos_{n_}"] = al((c - low) / rng - 0.5)
            sym[f"to_high_{n_}"] = al((hi - c) / atr)
            sym[f"to_low_{n_}"] = al((c - low) / atr)
        for n_ in (20, 50):
            dirn[f"slope_{n_}"] = al(_slope(c, n_) / atr)
        hh, hl = _swing_counts(h, lo)
        dirn["higher_highs"] = al(hh)
        dirn["higher_lows"] = al(hl)
        sym["atr_pct"] = al(ta.rolling_percentile(atr, 960) / 100)
        sym["bar_range"] = al((h - lo) / atr)
        sym["atr_change_1d"] = al(atr / _lag(atr, 96))
        dirn["rsi"] = al(ta.rsi(c, 14) - 50)
        # EMA ribbon on 15m, 1h, 4h.
        i5 = np.searchsorted(t5 + 300, T, side="right") - 1
        price = np.where(i5 >= 0, mid5[np.maximum(i5, 0), 3], NAN)
        for tf, label in ((15, "15m"), (60, "1h"), (240, "4h")):
            kt, _, kh, kl, kc = _resample(t5, mid5[:, 0], mid5[:, 1], mid5[:, 2], mid5[:, 3], tf)
            j = np.searchsorted(kt + tf * 60, T, side="right") - 1
            okj = j >= 0
            jj = np.maximum(j, 0)

            def alt(x: np.ndarray, okj: np.ndarray = okj, jj: np.ndarray = jj) -> np.ndarray:
                return np.where(okj, x[jj], NAN)

            a_tf = ta.atr(kh, kl, kc, 14)
            emas = {m: ta.ema(kc, m) for m in RIBBON}
            for m in RIBBON:
                dirn[f"{label}_ema{m}_dist"] = (price - alt(emas[m])) / alt(a_tf)
            stack = np.stack([emas[m] for m in RIBBON], axis=1)
            order = (stack[:, :-1] > stack[:, 1:]).sum(axis=1) / (len(RIBBON) - 1) - 0.5
            dirn[f"{label}_ribbon_order"] = alt(np.where(np.isfinite(emas[200]), order, NAN))
            sym[f"{label}_ribbon_width"] = alt((stack.max(axis=1) - stack.min(axis=1)) / a_tf)
            dirn[f"{label}_ema200_slope"] = alt((emas[200] - _lag(emas[200], 5)) / a_tf)
            if tf in (60, 240):
                dirn[f"{label}_hypertrend"] = alt(hypertrend(kh, kl, kc).direction.astype(float))
        hours = (T // 3600) % 24
        sym["hour_sin"] = np.sin(2 * np.pi * hours / 24)
        sym["hour_cos"] = np.cos(2 * np.pi * hours / 24)
        sym["weekday"] = ((T // 86400) + 4) % 7  # 1970-01-01 was a Thursday
        self.sym = sym
        self.dirn = dirn
        self.names = [*sym, *dirn, "side"]
        self.n = n

    def matrix(self, side: int) -> np.ndarray:
        """Feature rows for every entry bar as if trading `side` (+1 buy, -1 sell)."""

        cols = [self.sym[k] for k in self.sym] + [self.dirn[k] * side for k in self.dirn]
        cols.append(np.full(self.n, float(side)))
        return np.column_stack(cols)
