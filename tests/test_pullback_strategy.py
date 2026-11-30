"""The rejection pullback is a backtest alternate. The fixture prices are not XAUUSD."""

from __future__ import annotations

from datetime import UTC, datetime

import numpy as np

from ashtar_bot.historical_backtest import dukascopy_assumption
from ashtar_bot.pullback_strategy import _half_lots, _ny_open, _Open, _protect, run_pullback_backtest


def test_new_york_open_is_skipped_and_half_a_minimum_lot_is_not_split() -> None:
    assert _ny_open(datetime(2026, 1, 15, 14, 0, tzinfo=UTC))
    assert not _ny_open(datetime(2026, 1, 15, 16, 0, tzinfo=UTC))
    assert _half_lots(0.01, 0.01) == 0.0
    assert _half_lots(0.02, 0.01) == 0.01


def test_a_bar_that_reaches_the_stop_and_one_r_books_the_stop() -> None:
    position = _Open(
        side="buy",
        lots=0.02,
        lots_left=0.02,
        entry=100.0,
        stop=98.0,
        breakeven=99.6,
        r_distance=2.0,
        entry_index=0,
        entry_time="2026-01-15T16:00:00+00:00",
        armed=False,
        banked=0.0,
        partial_lots=0.0,
    )
    bar = np.array([100.0, 103.0, 97.0, 100.0])
    assert _protect(position, bar, bar, 0.0, dukascopy_assumption()) == "stop"


def test_pullback_backtest_stays_unarmed() -> None:
    start = datetime(2024, 1, 2, tzinfo=UTC)
    count = 400
    times = int(start.timestamp()) + np.arange(count, dtype=np.int64) * 300
    close = 100.0 + np.arange(count, dtype=np.float64) * 0.02
    bid = np.column_stack((close, close + 0.05, close - 0.05, close))
    ask = bid + 0.04
    result = run_pullback_backtest(times, bid, ask, costs=dukascopy_assumption())
    assert result["orders_sent"] is False
    assert result["strategy"] == "rejection_pullback"
