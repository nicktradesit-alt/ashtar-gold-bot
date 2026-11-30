"""Plain-numpy versions of common TradingView / TradeLocker indicators for research runs.

Every function returns a value per bar that uses that bar and earlier bars only (no future
data). Callers shift by one bar (`prev`) before using a value at entry time, because the
engine decides an entry on bar i from bars that closed before i.

The Dukascopy file has no traded volume, so `session_vwap` is a time-weighted average of the
typical price from the UTC day open (labelled TWAP in the report), not a true VWAP.
"""
from __future__ import annotations

import numpy as np

NAN = float("nan")


def prev(values: np.ndarray) -> np.ndarray:
    out = np.empty_like(values, dtype=np.float64)
    out[0] = NAN
    out[1:] = values[:-1]
    return out


def ema(x: np.ndarray, n: int) -> np.ndarray:
    out = np.full(x.shape[0], NAN)
    alpha = 2.0 / (n + 1)
    value = NAN
    for i, v in enumerate(x):
        if not np.isfinite(v):
            out[i] = value
            continue
        value = v if not np.isfinite(value) else value + alpha * (v - value)
        out[i] = value
    out[: n - 1] = NAN
    return out


def rma(x: np.ndarray, n: int) -> np.ndarray:
    out = np.full(x.shape[0], NAN)
    value = NAN
    count = 0
    acc = 0.0
    for i, v in enumerate(x):
        if not np.isfinite(v):
            out[i] = value
            continue
        if count < n:
            acc += v
            count += 1
            if count == n:
                value = acc / n
        else:
            value = (value * (n - 1) + v) / n
        out[i] = value
    return out


def sma(x: np.ndarray, n: int) -> np.ndarray:
    out = np.full(x.shape[0], NAN)
    if x.shape[0] >= n:
        c = np.cumsum(np.insert(x, 0, 0.0))
        out[n - 1 :] = (c[n:] - c[:-n]) / n
    return out


def rolling_std(x: np.ndarray, n: int) -> np.ndarray:
    out = np.full(x.shape[0], NAN)
    if x.shape[0] >= n:
        w = np.lib.stride_tricks.sliding_window_view(x, n)
        out[n - 1 :] = w.std(axis=1)
    return out


def rolling_max(x: np.ndarray, n: int) -> np.ndarray:
    out = np.full(x.shape[0], NAN)
    if x.shape[0] >= n:
        out[n - 1 :] = np.lib.stride_tricks.sliding_window_view(x, n).max(axis=1)
    return out


def rolling_min(x: np.ndarray, n: int) -> np.ndarray:
    out = np.full(x.shape[0], NAN)
    if x.shape[0] >= n:
        out[n - 1 :] = np.lib.stride_tricks.sliding_window_view(x, n).min(axis=1)
    return out


def true_range(h: np.ndarray, low: np.ndarray, c: np.ndarray) -> np.ndarray:
    pc = np.concatenate([[c[0]], c[:-1]])
    return np.maximum(h - low, np.maximum(np.abs(h - pc), np.abs(low - pc)))


def atr(h: np.ndarray, low: np.ndarray, c: np.ndarray, n: int = 14) -> np.ndarray:
    return rma(true_range(h, low, c), n)


def rsi(c: np.ndarray, n: int = 14) -> np.ndarray:
    d = np.diff(c, prepend=c[0])
    up = rma(np.maximum(d, 0.0), n)
    dn = rma(np.maximum(-d, 0.0), n)
    with np.errstate(divide="ignore", invalid="ignore"):
        rs = up / dn
        return np.where(dn == 0, 100.0, 100.0 - 100.0 / (1.0 + rs))


def macd(c: np.ndarray, fast: int = 12, slow: int = 26, signal: int = 9) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    line = ema(c, fast) - ema(c, slow)
    sig = ema(np.nan_to_num(line, nan=0.0), signal)
    sig[~np.isfinite(line)] = NAN
    return line, sig, line - sig


def adx(h: np.ndarray, low: np.ndarray, c: np.ndarray, n: int = 14) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    up = np.diff(h, prepend=h[0])
    dn = -np.diff(low, prepend=low[0])
    plus_dm = np.where((up > dn) & (up > 0), up, 0.0)
    minus_dm = np.where((dn > up) & (dn > 0), dn, 0.0)
    tr = rma(true_range(h, low, c), n)
    with np.errstate(divide="ignore", invalid="ignore"):
        pdi = 100 * rma(plus_dm, n) / tr
        mdi = 100 * rma(minus_dm, n) / tr
        dx = 100 * np.abs(pdi - mdi) / (pdi + mdi)
    return rma(np.nan_to_num(dx, nan=0.0), n), pdi, mdi


def stochastic(h: np.ndarray, low: np.ndarray, c: np.ndarray, n: int = 14, smooth: int = 3) -> np.ndarray:
    hh, ll = rolling_max(h, n), rolling_min(low, n)
    with np.errstate(divide="ignore", invalid="ignore"):
        k = 100 * (c - ll) / (hh - ll)
    return sma(np.nan_to_num(k, nan=50.0), smooth)


def cci(h: np.ndarray, low: np.ndarray, c: np.ndarray, n: int = 20) -> np.ndarray:
    tp = (h + low + c) / 3
    out = np.full(tp.shape[0], NAN)
    if tp.shape[0] >= n:
        w = np.lib.stride_tricks.sliding_window_view(tp, n)
        mean = w.mean(axis=1)
        md = np.abs(w - mean[:, None]).mean(axis=1)
        with np.errstate(divide="ignore", invalid="ignore"):
            out[n - 1 :] = (tp[n - 1 :] - mean) / (0.015 * md)
    return out


def supertrend(h: np.ndarray, low: np.ndarray, c: np.ndarray, n: int = 10, mult: float = 3.0) -> np.ndarray:
    """+1 / -1 direction, TradingView ta.supertrend rules."""
    a = atr(h, low, c, n)
    mid = (h + low) / 2
    upper = mid + mult * a
    lower = mid - mult * a
    direction = np.full(c.shape[0], NAN)
    fu, fl, d = NAN, NAN, 1.0
    for i in range(c.shape[0]):
        if not np.isfinite(a[i]):
            continue
        pu, pl = fu, fl
        fu = upper[i] if not np.isfinite(pu) or upper[i] < pu or c[i - 1] > pu else pu
        fl = lower[i] if not np.isfinite(pl) or lower[i] > pl or c[i - 1] < pl else pl
        if np.isfinite(pu) and d < 0 and c[i] > pu:
            d = 1.0
        elif np.isfinite(pl) and d > 0 and c[i] < pl:
            d = -1.0
        direction[i] = d
    return direction


def ichimoku_cloud(h: np.ndarray, low: np.ndarray, conv: int = 9, base: int = 26, span_b: int = 52,
                   shift: int = 26) -> tuple[np.ndarray, np.ndarray]:
    """Cloud top / bottom as plotted at each bar (spans computed `shift` bars earlier)."""
    tenkan = (rolling_max(h, conv) + rolling_min(low, conv)) / 2
    kijun = (rolling_max(h, base) + rolling_min(low, base)) / 2
    a = (tenkan + kijun) / 2
    b = (rolling_max(h, span_b) + rolling_min(low, span_b)) / 2
    a_s = np.concatenate([np.full(shift, NAN), a[:-shift]])
    b_s = np.concatenate([np.full(shift, NAN), b[:-shift]])
    return np.fmax(a_s, b_s), np.fmin(a_s, b_s)


def session_vwap(times: np.ndarray, h: np.ndarray, low: np.ndarray, c: np.ndarray) -> np.ndarray:
    """UTC-day anchored time-weighted typical price (no volume in the data, so this is a TWAP)."""
    tp = (h + low + c) / 3
    day = times // 86400
    out = np.empty(tp.shape[0])
    acc, cnt, cur = 0.0, 0, -1
    for i in range(tp.shape[0]):
        if day[i] != cur:
            cur, acc, cnt = day[i], 0.0, 0
        acc += tp[i]
        cnt += 1
        out[i] = acc / cnt
    return out


def daily_pivots(times: np.ndarray, h: np.ndarray, low: np.ndarray, c: np.ndarray) -> dict[str, np.ndarray]:
    """Classic floor pivots from the previous UTC day's high / low / close, per bar."""
    day = times // 86400
    keys = np.unique(day)
    hi = {k: float(h[day == k].max()) for k in keys}
    lo = {k: float(low[day == k].min()) for k in keys}
    cl = {k: float(c[day == k][-1]) for k in keys}
    prev_key = {k: (keys[j - 1] if j > 0 else None) for j, k in enumerate(keys)}
    out = {name: np.full(c.shape[0], NAN) for name in ("p", "r1", "s1")}
    for i, k in enumerate(day):
        pk = prev_key[k]
        if pk is None:
            continue
        p = (hi[pk] + lo[pk] + cl[pk]) / 3
        out["p"][i] = p
        out["r1"][i] = 2 * p - lo[pk]
        out["s1"][i] = 2 * p - hi[pk]
    return out


def rolling_percentile(x: np.ndarray, n: int) -> np.ndarray:
    """Share (0-100) of the previous n values at or below the current value."""
    out = np.full(x.shape[0], NAN)
    for i in range(n, x.shape[0]):
        w = x[i - n : i]
        w = w[np.isfinite(w)]
        if w.size and np.isfinite(x[i]):
            out[i] = 100.0 * float((w <= x[i]).sum()) / w.size
    return out


def resample(times: np.ndarray, o: np.ndarray, h: np.ndarray, low: np.ndarray, c: np.ndarray,
             seconds: int) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Group entry bars into higher-timeframe buckets. Returns bucket start, OHLC, and for every
    entry bar the index of the last bucket that had fully closed before that bar opened (-1 if none)."""
    bucket = times - times % seconds
    keys, first = np.unique(bucket, return_index=True)
    last = np.append(first[1:], times.shape[0]) - 1
    ho = o[first]
    hc = c[last]
    hh = np.maximum.reduceat(h, first)
    hl = np.minimum.reduceat(low, first)
    pos = np.searchsorted(keys, bucket, side="left") - 1  # previous bucket (closed before this bar)
    return keys, ho, hh, hl, hc, pos


def align(values: np.ndarray, pos: np.ndarray) -> np.ndarray:
    out = np.full(pos.shape[0], NAN)
    ok = pos >= 0
    out[ok] = values[pos[ok]]
    return out
