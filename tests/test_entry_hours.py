"""Default UTC hour block for new entries (Task R6). Prices are fixtures, not XAUUSD."""
from __future__ import annotations

import inspect

import pytest
from tests.test_missed_trade_options import I, _kw, _series  # noqa: F401

from ashtar_bot.historical_backtest import DEFAULT_BLOCK_ENTRY_HOURS_UTC, run_bidask_backtest


def _touch():
    times, bid, ask = _series()
    ask[I, 2] -= 8.0
    return times, bid, ask


def test_default_blocks_utc_hours_0_2_8_20() -> None:
    assert DEFAULT_BLOCK_ENTRY_HOURS_UTC == (0, 2, 8, 20)
    params = inspect.signature(run_bidask_backtest).parameters
    assert params["block_entry_hours_utc"].default == DEFAULT_BLOCK_ENTRY_HOURS_UTC


def test_touch_in_a_blocked_hour_is_skipped_and_empty_tuple_restores_it() -> None:
    times, bid, ask = _touch()
    hour = int(times[I]) // 3600 % 24
    off = run_bidask_backtest(times, bid, ask, block_entry_hours_utc=(), **_kw())
    assert any(t["entry_index"] == I for t in off["trade_list"])
    assert off["entry_filters"]["blocked_hour_bars"] == 0
    blocked = run_bidask_backtest(times, bid, ask, block_entry_hours_utc=(hour,), **_kw())
    assert all(t["entry_index"] != I for t in blocked["trade_list"])
    assert blocked["entry_filters"]["blocked_hour_bars"] >= 1
    other = run_bidask_backtest(times, bid, ask, block_entry_hours_utc=((hour + 1) % 24,), **_kw())
    assert any(t["entry_index"] == I for t in other["trade_list"])


def test_open_positions_are_not_closed_by_the_hour_block() -> None:
    times, bid, ask = _touch()
    hour = int(times[I]) // 3600 % 24
    later = tuple(h for h in range(24) if h != hour)
    run = run_bidask_backtest(times, bid, ask, block_entry_hours_utc=later, **_kw())
    trade = next(t for t in run["trade_list"] if t["entry_index"] == I)
    assert trade["reason"] not in {"block_entry_hours_utc"}


def test_bad_hours_are_refused() -> None:
    times, bid, ask = _touch()
    with pytest.raises(ValueError):
        run_bidask_backtest(times, bid, ask, block_entry_hours_utc=(24,), **_kw())
