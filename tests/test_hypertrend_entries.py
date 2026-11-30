"""HyperTrend-average flips are a backtest entry only. Prices here are a fixture."""

from __future__ import annotations

from datetime import UTC, datetime

import numpy as np

from ashtar_bot.historical_backtest import dukascopy_assumption
from ashtar_bot.hypertrend_entries import run_hypertrend_flip_backtest


def _series(count: int = 80) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    start = datetime(2024, 1, 2, tzinfo=UTC)
    times = int(start.timestamp()) + np.arange(count, dtype=np.int64) * 300
    close = 100.0 + np.arange(count, dtype=np.float64) * 0.01
    bid = np.column_stack((close, close + 0.05, close - 0.05, close))
    ask = bid + 0.04
    return times, bid, ask


def test_down_flip_sells_at_the_next_open_and_does_not_reverse() -> None:
    times, bid, ask = _series()
    bid[40, 3] -= 0.2
    ask[40, 3] -= 0.2
    bid[55, 3] += 0.2
    ask[55, 3] += 0.2
    result = run_hypertrend_flip_backtest(
        times, bid, ask, costs=dukascopy_assumption(), htf_mode=None, exit_on_opposite_flip=False
    )
    assert result["orders_sent"] is False
    assert result["entry"] == "hypertrend_average_flip"
    trades = result["trade_list"]
    assert isinstance(trades, list)
    sells = [trade for trade in trades if trade["side"] == "sell"]
    assert sells
    assert sells[0]["entry_index"] == 41
    assert all(trade["side"] == "sell" for trade in trades)


def test_opposite_flip_exits_only_in_the_flip_exit_variant() -> None:
    times, bid, ask = _series()
    bid[40, 3] -= 0.2
    ask[40, 3] -= 0.2
    result = run_hypertrend_flip_backtest(
        times, bid, ask, costs=dukascopy_assumption(), htf_mode=None, exit_on_opposite_flip=True
    )
    trades = result["trade_list"]
    assert isinstance(trades, list)
    assert trades[0]["side"] == "sell"
    assert trades[0]["reason"] == "hypertrend_flip"
    assert trades[0]["exit_index"] == int(trades[0]["entry_index"]) + 1
    assert all(trade["entry_index"] != trades[0]["exit_index"] for trade in trades)
    assert result["orders_sent"] is False


def test_one_hour_filter_blocks_a_flip_the_unfiltered_run_takes() -> None:
    times, bid, ask = _series()
    bid[20, 3] -= 0.3
    ask[20, 3] -= 0.3
    plain = run_hypertrend_flip_backtest(
        times, bid, ask, costs=dukascopy_assumption(), htf_mode=None, exit_on_opposite_flip=False
    )
    filtered = run_hypertrend_flip_backtest(
        times, bid, ask, costs=dukascopy_assumption(), htf_mode="1h", exit_on_opposite_flip=False
    )
    assert int(plain["trades"]) >= 1
    assert int(filtered["skipped_filter"]) >= 1
    assert filtered["orders_sent"] is False
