"""Causal indicators for the reference strategy and the optional overlays.

The trade signal uses only the causal Nadaraya-Watson bands. EMA and HyperTrend
are calculated for display. Their starting state is documented in the reference
notes: a literal bar-0 sign(na) assignment would collapse HyperTrend, so both
the Python overlay and the Pine artifact keep the initial state on bar 0 and
apply the ordered update from bar 1.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view

from ashtar_bot.models import KERNEL_LENGTH, MAE_LENGTH

FloatArray = np.ndarray[tuple[int], np.dtype[np.float64]]
BoolArray = np.ndarray[tuple[int], np.dtype[np.bool_]]


def gaussian_weights(h: float, length: int = KERNEL_LENGTH) -> FloatArray:
    if h < 0.1:
        raise ValueError("h must be >= 0.1")
    if length < 1:
        raise ValueError("length must be positive")
    index = np.arange(length, dtype=np.float64)
    return np.exp(-(index * index) / (h * h * 2.0))


def causal_nw(src: FloatArray, weights: FloatArray) -> FloatArray:
    """out[i] = sum(src[i - k] * weights[k], k=0..n-1) / sum(weights).

    src[i - k] is k bars back. The current bar is included. Future bars are not.
    """

    values = np.asarray(src, dtype=np.float64)
    kernel = np.asarray(weights, dtype=np.float64)
    n = int(values.shape[0])
    width = int(kernel.shape[0])
    out = np.full(n, np.nan, dtype=np.float64)
    denominator = float(kernel.sum())
    if n < width or denominator == 0.0 or not np.isfinite(denominator):
        return out
    windows = sliding_window_view(values, width)
    dots = windows @ kernel[::-1]
    finite = ~np.isnan(windows).any(axis=1)
    out[width - 1 :] = np.where(finite, dots / denominator, np.nan)
    return out


def sma(values: FloatArray, length: int) -> FloatArray:
    """Pine ta.sma: na until every value in the window is finite."""

    series = np.asarray(values, dtype=np.float64)
    out = np.full(series.shape[0], np.nan, dtype=np.float64)
    if length < 1:
        raise ValueError("SMA length must be positive")
    if series.shape[0] < length:
        return out
    windows = sliding_window_view(series, length)
    finite = ~np.isnan(windows).any(axis=1)
    sums = np.where(finite, windows.sum(axis=1), np.nan)
    out[length - 1 :] = sums / float(length)
    return out


@dataclass(frozen=True)
class Bands:
    estimate: FloatArray
    upper: FloatArray
    lower: FloatArray
    mae: FloatArray


def nw_bands(src: FloatArray, h: float, mult: float) -> Bands:
    if mult < 0.1:
        raise ValueError("mult must be >= 0.1")
    weights = gaussian_weights(h, KERNEL_LENGTH)
    estimate = causal_nw(np.asarray(src, dtype=np.float64), weights)
    residual = np.abs(np.asarray(src, dtype=np.float64) - estimate)
    mae = sma(residual, MAE_LENGTH) * float(mult)
    return Bands(estimate=estimate, upper=estimate + mae, lower=estimate - mae, mae=mae)


def crossunder(src: FloatArray, level: FloatArray) -> BoolArray:
    """ta.crossunder(src, level): previous src >= previous level and src < level."""

    source = np.asarray(src, dtype=np.float64)
    band = np.asarray(level, dtype=np.float64)
    out = np.zeros(source.shape[0], dtype=np.bool_)
    if source.shape[0] < 2:
        return out
    prev_src = source[:-1]
    prev_band = band[:-1]
    cur_src = source[1:]
    cur_band = band[1:]
    valid = np.isfinite(prev_src) & np.isfinite(prev_band) & np.isfinite(cur_src) & np.isfinite(cur_band)
    out[1:] = valid & (prev_src >= prev_band) & (cur_src < cur_band)
    return out


def crossover(src: FloatArray, level: FloatArray) -> BoolArray:
    """ta.crossover(src, level): previous src <= previous level and src > level."""

    source = np.asarray(src, dtype=np.float64)
    band = np.asarray(level, dtype=np.float64)
    out = np.zeros(source.shape[0], dtype=np.bool_)
    if source.shape[0] < 2:
        return out
    prev_src = source[:-1]
    prev_band = band[:-1]
    cur_src = source[1:]
    cur_band = band[1:]
    valid = np.isfinite(prev_src) & np.isfinite(prev_band) & np.isfinite(cur_src) & np.isfinite(cur_band)
    out[1:] = valid & (prev_src <= prev_band) & (cur_src > cur_band)
    return out


def ema(src: FloatArray, length: int) -> FloatArray:
    """Pine ta.ema. The first value is the first source value. alpha = 2 / (length + 1)."""

    if length < 1:
        raise ValueError("EMA length must be positive")
    series = np.asarray(src, dtype=np.float64)
    out = np.full(series.shape[0], np.nan, dtype=np.float64)
    if series.shape[0] == 0:
        return out
    alpha = 2.0 / (float(length) + 1.0)
    if np.isfinite(series[0]):
        out[0] = series[0]
    for i in range(1, series.shape[0]):
        if not np.isfinite(series[i]):
            continue
        if not np.isfinite(out[i - 1]):
            out[i] = series[i]
        else:
            out[i] = alpha * series[i] + (1.0 - alpha) * out[i - 1]
    return out


def true_range(high: FloatArray, low: FloatArray, close: FloatArray) -> FloatArray:
    highs = np.asarray(high, dtype=np.float64)
    lows = np.asarray(low, dtype=np.float64)
    closes = np.asarray(close, dtype=np.float64)
    n = int(closes.shape[0])
    out = np.empty(n, dtype=np.float64)
    if n == 0:
        return out
    out[0] = highs[0] - lows[0]
    for i in range(1, n):
        out[i] = max(
            highs[i] - lows[i],
            abs(highs[i] - closes[i - 1]),
            abs(lows[i] - closes[i - 1]),
        )
    return out


def rma(src: FloatArray, length: int) -> FloatArray:
    """Wilder / Pine ta.rma. Seed is the SMA of the first `length` values."""

    if length < 1:
        raise ValueError("RMA length must be positive")
    series = np.asarray(src, dtype=np.float64)
    out = np.full(series.shape[0], np.nan, dtype=np.float64)
    if series.shape[0] < length or np.isnan(series[:length]).any():
        return out
    alpha = 1.0 / float(length)
    out[length - 1] = float(series[:length].sum()) / float(length)
    for i in range(length, series.shape[0]):
        if not np.isfinite(series[i]) or not np.isfinite(out[i - 1]):
            continue
        out[i] = alpha * series[i] + (1.0 - alpha) * out[i - 1]
    return out


def atr_nz(high: FloatArray, low: FloatArray, close: FloatArray, length: int = 200) -> FloatArray:
    """nz(ta.atr(length), 0). ATR itself is na until the RMA seed exists."""

    raw = rma(true_range(high, low, close), length)
    return np.where(np.isfinite(raw), raw, 0.0).astype(np.float64, copy=False)


@dataclass(frozen=True)
class HyperTrend:
    average: FloatArray
    upper: FloatArray
    lower: FloatArray
    direction: FloatArray
    hide: BoolArray


def hypertrend(
    high: FloatArray,
    low: FloatArray,
    close: FloatArray,
    multiplier: float = 5.0,
    slope: float = 14.0,
    width: float = 0.8,
    atr_length: int = 200,
) -> HyperTrend:
    """Prior HyperTrend overlay. Not an entry filter unless a modification switch is on.

    Bar 0 keeps avg = close, hold = 0, os = 1. The ordered update starts on bar 1,
    because avg[1] is na on the first bar and sign(na) would erase the series.
    """

    closes = np.asarray(close, dtype=np.float64)
    n = int(closes.shape[0])
    average = np.full(n, np.nan, dtype=np.float64)
    upper = np.full(n, np.nan, dtype=np.float64)
    lower = np.full(n, np.nan, dtype=np.float64)
    direction = np.full(n, np.nan, dtype=np.float64)
    hide = np.zeros(n, dtype=np.bool_)
    if n == 0:
        return HyperTrend(average, upper, lower, direction, hide)
    atr = atr_nz(high, low, closes, atr_length)
    average[0] = closes[0]
    direction[0] = 1.0
    hold = 0.0
    upper[0] = average[0] + width * hold
    lower[0] = average[0] - width * hold
    os_value = 1.0
    for i in range(1, n):
        prev_avg = float(average[i - 1])
        prev_os = os_value
        prev_hold = hold
        threshold = float(atr[i]) * multiplier
        if abs(float(closes[i]) - prev_avg) > threshold:
            new_avg = (float(closes[i]) + prev_avg) / 2.0
        else:
            new_avg = prev_avg + prev_os * (prev_hold / multiplier / slope)
        delta = new_avg - prev_avg
        if delta > 0:
            new_os = 1.0
        elif delta < 0:
            new_os = -1.0
        else:
            new_os = 0.0
        changed = new_os != prev_os
        new_hold = float(atr[i]) * multiplier if changed else prev_hold
        average[i] = new_avg
        direction[i] = new_os
        upper[i] = new_avg + width * new_hold
        lower[i] = new_avg - width * new_hold
        hide[i] = changed
        os_value = new_os
        hold = new_hold
    return HyperTrend(average, upper, lower, direction, hide)


def parabolic_sar_direction(
    high: FloatArray, low: FloatArray, close: FloatArray, step: float, cap: float
) -> FloatArray:
    """Parabolic SAR trend after each bar closes: +1 up, -1 down, 0 on the first bar.

    Wilder's recursion as in TradingView `ta.sar(step, step, cap)`. The value at index i uses bars
    up to and including i only.
    """

    n = int(close.shape[0])
    direction = np.zeros(n, dtype=np.float64)
    if n < 2:
        return direction
    up = bool(close[1] >= close[0])
    extreme = max(high[0], high[1]) if up else min(low[0], low[1])
    sar = min(low[0], low[1]) if up else max(high[0], high[1])
    factor = step
    following = sar
    for i in range(1, n):
        if i >= 2:
            sar = following
            if up and low[i] < sar:
                up, sar, extreme, factor = False, max(extreme, high[i]), low[i], step
            elif not up and high[i] > sar:
                up, sar, extreme, factor = True, min(extreme, low[i]), high[i], step
            elif up and high[i] > extreme:
                extreme, factor = high[i], min(factor + step, cap)
            elif not up and low[i] < extreme:
                extreme, factor = low[i], min(factor + step, cap)
        following = sar + factor * (extreme - sar)
        # the next bar's SAR may not sit inside the last two bars' range
        following = min(following, low[i], low[i - 1]) if up else max(following, high[i], high[i - 1])
        direction[i] = 1.0 if up else -1.0
    return direction


def apply_signal_filters(
    buy: BoolArray,
    sell: BoolArray,
    close: FloatArray,
    ema170: FloatArray,
    direction: FloatArray,
    *,
    enabled: bool,
    ema170_side: bool,
    hypertrend_alignment: bool,
) -> tuple[BoolArray, BoolArray]:
    """Strategy modification. The default arguments return the original signals."""

    if not enabled or (not ema170_side and not hypertrend_alignment):
        return buy.copy(), sell.copy()
    long_ok = np.ones(buy.shape[0], dtype=np.bool_)
    short_ok = np.ones(sell.shape[0], dtype=np.bool_)
    if ema170_side:
        long_ok &= np.isfinite(close) & np.isfinite(ema170) & (close > ema170)
        short_ok &= np.isfinite(close) & np.isfinite(ema170) & (close < ema170)
    if hypertrend_alignment:
        long_ok &= direction == 1
        short_ok &= direction == -1
    return buy & long_ok, sell & short_ok
