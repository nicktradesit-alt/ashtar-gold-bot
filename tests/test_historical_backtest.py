"""Rules of the bid/ask backtest. The prices here are a fixture, not XAUUSD."""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal

import numpy as np

from ashtar_bot.historical_backtest import LEGACY_SNAPSHOT_OPTIONS, _exit_on_bar, _Position, dukascopy_assumption, run_bidask_backtest


def _fixture(count: int = 3600) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    start = datetime(2024, 1, 2, tzinfo=UTC)
    times = int(start.timestamp()) + np.arange(count, dtype=np.int64) * 300
    close = 200.0 + np.arange(count, dtype=np.float64) * 0.02
    bid = np.column_stack((close, close + 0.02, close - 0.02, close))
    ask = bid + 0.04
    return times, bid, ask


def test_backtest_stays_unarmed_and_ignores_the_opposite_touch() -> None:
    times, bid, ask = _fixture()
    index = 2500
    ask[index, 2] -= 3.0
    bid[index + 3, 1] += 0.30
    bid[index + 6, 2] -= 6.0
    bid[index + 6, 3] = bid[index + 6, 2]
    ask[index + 6, 2] = bid[index + 6, 2] + 0.04
    ask[index + 6, 3] = bid[index + 6, 3] + 0.04
    result = run_bidask_backtest(times, bid, ask, mode="1h", costs=dukascopy_assumption(), bar_minutes=5, **LEGACY_SNAPSHOT_OPTIONS)
    assert result["orders_sent"] is False
    assert result["entry_band_source"] == "newest_bar_snapshot"
    assert result["repaint_used_for_entries"] is False
    trades = result["trade_list"]
    assert isinstance(trades, list)
    assert len(trades) == 1
    assert trades[0]["side"] == "buy"
    assert trades[0]["order_sent"] is False
    assert trades[0]["reason"] in {"stop", "stop_gap"}


def test_min_lot_is_skipped_when_the_stop_is_wider_than_one_percent() -> None:
    times, bid, ask = _fixture()
    index = 2500
    span = slice(index - 20, index)
    bid[span, 1] += 15.0
    bid[span, 2] -= 15.0
    ask[span, 1] += 15.0
    ask[span, 2] -= 15.0
    ask[index, 2] -= 30.0
    result = run_bidask_backtest(times, bid, ask, mode="1h", costs=dukascopy_assumption(), bar_minutes=5, **LEGACY_SNAPSHOT_OPTIONS)
    assert int(result["skipped_min_lot"]) >= 1
    assert result["orders_sent"] is False


def test_same_bar_stop_and_target_books_the_stop() -> None:
    position = _Position(
        side="buy",
        lots=0.01,
        ounces=1.0,
        entry=100.0,
        stop=99.0,
        target=101.0,
        entry_index=0,
        entry_time="2024-01-02T00:00:00+00:00",
        rate=0.5,
        margin=1.0,
        commission=0.0,
    )
    bar = np.array([100.0, 101.2, 98.0, 100.0])
    closed = _exit_on_bar(position, bar, bar)
    assert closed is not None
    trade = closed[1]
    assert trade["reason"] == "stop"
    assert trade["exit"] == 99.0
    assert trade["ambiguous_path"] is True
    assert trade["resolution"] == "stop_first_same_bar"
    assert trade["path_kind_before_rule"] == "target"


def test_two_thousand_start_is_labeled_on_the_result() -> None:
    times, bid, ask = _fixture(1200)
    result = run_bidask_backtest(
        times,
        bid,
        ask,
        mode="1h",
        costs=dukascopy_assumption(),
        bar_minutes=5,
        starting_balance=Decimal("2000"),
        daily_loss_cap=Decimal("60"),
        **LEGACY_SNAPSHOT_OPTIONS,
    )
    assert result["starting_balance"] == 2000.0
    assert result["daily_loss_cap"] == 60.0
    assert result["orders_sent"] is False

