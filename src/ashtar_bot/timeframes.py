"""Entry-timeframe choice for the snapshot band strategy.

The default entry chart is 15 minutes. Five minutes, one minute, and one
hour are options. A 15-minute bar needs three real 5-minute bars. A 1-hour
bar needs twelve real 5-minute bars. Incomplete groups are dropped, not filled.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import numpy as np

from ashtar_bot.models import Candle

ENTRY_TIMEFRAMES = ("15m", "5m", "1m", "1h")
DEFAULT_ENTRY_TIMEFRAME = "15m"


def minutes_for(timeframe: str) -> int:
    if timeframe == "15m":
        return 15
    if timeframe == "5m":
        return 5
    if timeframe == "1m":
        return 1
    if timeframe == "1h":
        return 60
    raise ValueError("entry timeframe must be 15m, 5m, 1m, or 1h")


def aggregate_candles(candles: list[Candle] | tuple[Candle, ...], timeframe: str) -> tuple[list[Candle], int]:
    """Return entry candles and the count of incomplete buckets that were dropped."""

    target = minutes_for(timeframe)
    if not candles:
        return [], 0
    source = _source_minutes(candles)
    if target == source:
        return list(candles), 0
    if source != 5 or target not in {15, 60}:
        raise ValueError("only 5-minute candles can be aggregated, and only to 15 minutes or 1 hour")
    need = 3 if target == 15 else 12
    bucket_seconds = target * 60
    groups: dict[int, list[Candle]] = {}
    for candle in candles:
        stamp = int(candle.open_time.timestamp())
        groups.setdefault(stamp - (stamp % bucket_seconds), []).append(candle)
    built: list[Candle] = []
    dropped = 0
    for bucket in sorted(groups):
        group = sorted(groups[bucket], key=lambda item: item.open_time)
        expected = [bucket + 300 * i for i in range(need)]
        actual = [int(item.open_time.timestamp()) for item in group]
        if actual != expected:
            dropped += 1
            continue
        built.append(
            Candle(
                open_time=datetime.fromtimestamp(bucket, tz=UTC),
                open=group[0].open,
                high=max(item.high for item in group),
                low=min(item.low for item in group),
                close=group[-1].close,
            )
        )
    return built, dropped


def aggregate_bidask(
    times: np.ndarray,
    bid: np.ndarray,
    ask: np.ndarray,
    timeframe: str,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, int]:
    """Aggregate 5-minute bid/ask bars. The source step is read from the timestamps."""

    target = minutes_for(timeframe)
    if target in {1, 5} or times.shape[0] < 2:
        return times, bid, ask, 0
    if target == 15:
        need, bucket_seconds = 3, 900
    elif target == 60:
        need, bucket_seconds = 12, 3600
    else:
        raise ValueError("cannot aggregate to that timeframe")
    groups: dict[int, list[int]] = {}
    for index, stamp in enumerate(times.tolist()):
        bucket = int(stamp) - (int(stamp) % bucket_seconds)
        groups.setdefault(bucket, []).append(index)
    out_t: list[int] = []
    out_b: list[tuple[float, float, float, float]] = []
    out_a: list[tuple[float, float, float, float]] = []
    dropped = 0
    for bucket in sorted(groups):
        indexes = groups[bucket]
        expected = [bucket + 300 * i for i in range(need)]
        actual = [int(times[index]) for index in indexes]
        if actual != expected:
            dropped += 1
            continue
        out_t.append(bucket)
        out_b.append(_pack(bid, indexes))
        out_a.append(_pack(ask, indexes))
    return (
        np.array(out_t, dtype=np.int64),
        np.array(out_b, dtype=np.float64),
        np.array(out_a, dtype=np.float64),
        dropped,
    )


def _pack(prices: np.ndarray, indexes: list[int]) -> tuple[float, float, float, float]:
    return (
        float(prices[indexes[0], 0]),
        max(float(prices[index, 1]) for index in indexes),
        min(float(prices[index, 2]) for index in indexes),
        float(prices[indexes[-1], 3]),
    )


def _source_minutes(candles: list[Candle] | tuple[Candle, ...]) -> int:
    if len(candles) < 2:
        return 5
    delta = (candles[1].open_time - candles[0].open_time).total_seconds()
    if delta == 900:
        return 15
    if delta == 300:
        return 5
    raise ValueError("candles are not a 5-minute or 15-minute grid")


def entry_bar_duration(timeframe: str) -> timedelta:
    return timedelta(minutes=minutes_for(timeframe))
