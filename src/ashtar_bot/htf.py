"""Higher-timeframe direction from closed candles only.

Default direction is the first-script HyperTrend: multiplier 5, slope 14, zone
width 0.8 (the "80%" width), ATR length 200, Wilder/RMA, same update order as
the M5 overlay. Up is +1, down is -1. A flat or unfinished reading is missing
data and blocks the entry.

`ema_slope` is the swappable alternative: both EMA 100 and EMA 170 must slope
the same way on the closed higher-timeframe closes. Mixed or flat slopes block.

A 1-hour, 2-hour, or 4-hour candle is usable only after it has closed. The M5 bar may
use a higher-timeframe candle whose close time is at or before the M5 open.
The hour that contains the M5 bar is still forming and is ignored.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import numpy as np

from ashtar_bot.indicators import ema, hypertrend
from ashtar_bot.models import Candle

HTF_MODES = ("1h", "1h+4h", "4h", "1h+2h", "2h", "none")
DEFAULT_HTF_MODE = "1h+4h"
HTF_METHODS = ("hypertrend", "ema_slope")


@dataclass(frozen=True)
class HtfBar:
    open_time: datetime
    close_time: datetime
    open: float
    high: float
    low: float
    close: float


def aggregate_closed(
    candles: list[Candle] | tuple[Candle, ...],
    minutes: int,
    bar_minutes: int = 5,
) -> list[HtfBar]:
    """Build closed higher-timeframe bars. Incomplete buckets are dropped."""

    if minutes not in {15, 30, 60, 120, 240}:
        raise ValueError("only 15, 30, 60, 120, and 240 minute buckets are supported")
    if bar_minutes not in {1, 5, 15, 60} or minutes % bar_minutes != 0:
        raise ValueError("bar size must be 1, 5, 15, or 60 minutes and divide the higher timeframe")
    need = minutes // bar_minutes
    step = bar_minutes * 60
    span = timedelta(minutes=minutes)
    groups: dict[datetime, list[Candle]] = defaultdict(list)
    bucket_seconds = minutes * 60
    for candle in candles:
        stamp = int(candle.open_time.timestamp())
        start = datetime.fromtimestamp(stamp - (stamp % bucket_seconds), tz=UTC)
        groups[start].append(candle)
    built: list[HtfBar] = []
    for start in sorted(groups):
        group = sorted(groups[start], key=lambda item: item.open_time)
        if len(group) != need:
            continue
        contiguous = all(
            (group[i].open_time - group[i - 1].open_time).total_seconds() == step for i in range(1, len(group))
        )
        if not contiguous or group[0].open_time != start:
            continue
        built.append(
            HtfBar(
                open_time=start,
                close_time=start + span,
                open=group[0].open,
                high=max(item.high for item in group),
                low=min(item.low for item in group),
                close=group[-1].close,
            )
        )
    return built


def direction_series(bars: list[HtfBar], method: str = "hypertrend") -> list[int | None]:
    """Direction after each closed bar, using only that bar and older ones."""

    if method not in HTF_METHODS:
        raise ValueError("unknown higher-timeframe method")
    if not bars:
        return []
    high = np.array([item.high for item in bars], dtype=np.float64)
    low = np.array([item.low for item in bars], dtype=np.float64)
    close = np.array([item.close for item in bars], dtype=np.float64)
    if method == "hypertrend":
        trend = hypertrend(high, low, close, multiplier=5.0, slope=14.0, width=0.8, atr_length=200)
        return [_sign(value) for value in trend.direction]
    return [_ema_slope_at(close, index) for index in range(close.shape[0])]


def direction_as_of(
    bars: list[HtfBar],
    directions: list[int | None],
    moment: datetime,
) -> int | None:
    """Latest direction whose candle closed at or before `moment`."""

    chosen: int | None = None
    for bar, direction in zip(bars, directions, strict=True):
        if bar.close_time <= moment:
            chosen = direction
        else:
            break
    return chosen


def entry_agrees(
    side: str,
    mode: str,
    direction_1h: int | None,
    direction_4h: int | None,
    direction_2h: int | None = None,
) -> str:
    """`agree` or a fail-closed reason. Missing direction never counts as agreement."""

    if mode not in HTF_MODES or side not in {"buy", "sell"}:
        return "missing_htf"
    if mode == "none":
        return "agree"
    want = 1 if side == "buy" else -1
    if mode in {"4h", "2h"}:
        reading = direction_4h if mode == "4h" else direction_2h
        if reading is None:
            return "missing_htf"
        if reading != want:
            return "blocked_4h" if mode == "4h" else "blocked_2h"
        return "agree"
    if direction_1h is None:
        return "missing_htf"
    if direction_1h != want:
        return "blocked_1h"
    if mode == "1h":
        return "agree"
    if mode == "1h+2h":
        if direction_2h is None:
            return "missing_htf"
        if direction_2h != want:
            return "blocked_2h"
        return "agree"
    if direction_4h is None:
        return "missing_htf"
    if direction_4h != want:
        return "blocked_4h"
    return "agree"


def _sign(value: float) -> int | None:
    if not np.isfinite(value) or value == 0:
        return None
    return 1 if value > 0 else -1


def _ema_slope_at(close: np.ndarray, index: int) -> int | None:
    if index < 1:
        return None
    fast = ema(close[: index + 1], 100)
    slow = ema(close[: index + 1], 170)
    if not np.isfinite(fast[-1]) or not np.isfinite(fast[-2]) or not np.isfinite(slow[-1]) or not np.isfinite(slow[-2]):
        return None
    fast_slope = float(fast[-1] - fast[-2])
    slow_slope = float(slow[-1] - slow[-2])
    if fast_slope > 0 and slow_slope > 0:
        return 1
    if fast_slope < 0 and slow_slope < 0:
        return -1
    return None
