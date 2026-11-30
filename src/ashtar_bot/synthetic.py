"""Deterministic fictional M5 prices.

The path is a seeded walk plus a few level shifts so the dashboard has crossings
to inspect. It is not a gold quote, not a GatesFX export, and not a forecast.
"""

from __future__ import annotations

import math
from datetime import UTC, datetime, timedelta

import numpy as np

from ashtar_bot.models import Candle

SYNTHETIC_SEED = 20261108
SYNTHETIC_START = datetime(2020, 1, 6, 0, 0, tzinfo=UTC)
SYNTHETIC_BARS = 3600
# Level shifts after the band warmup, in price units, applied from that index onward.
SYNTHETIC_SHOCKS: dict[int, float] = {
    1100: -28.0,
    1260: 32.0,
    1420: -30.0,
    1520: 27.0,
}


def synthetic_candles(
    bars: int = SYNTHETIC_BARS,
    seed: int = SYNTHETIC_SEED,
    minutes: int = 5,
) -> list[Candle]:
    if bars < 1:
        raise ValueError("synthetic series must contain at least one bar")
    if bars > 5000:
        raise ValueError("synthetic series is capped at 5000 bars")
    if minutes not in {1, 5, 60}:
        raise ValueError("synthetic candles are 1, 5, or 60 minutes")
    rng = np.random.default_rng(seed)
    close = np.empty(bars, dtype=np.float64)
    close[0] = 2400.0
    for index in range(1, bars):
        close[index] = close[index - 1] + 0.12 * math.sin(index / 17.0) + float(rng.normal(0.0, 0.22))
    for index, jump in SYNTHETIC_SHOCKS.items():
        if index < bars:
            close[index:] += jump
    open_ = np.empty(bars, dtype=np.float64)
    open_[0] = close[0]
    open_[1:] = close[:-1]
    wick = rng.uniform(0.35, 1.4, size=bars)
    high = np.maximum(open_, close) + wick
    low = np.minimum(open_, close) - wick
    candles: list[Candle] = []
    for index in range(bars):
        candles.append(
            Candle(
                open_time=SYNTHETIC_START + timedelta(minutes=minutes * index),
                open=float(open_[index]),
                high=float(high[index]),
                low=float(low[index]),
                close=float(close[index]),
                complete=True,
            )
        )
    return candles
