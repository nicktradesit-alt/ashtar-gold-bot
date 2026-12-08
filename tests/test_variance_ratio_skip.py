"""Opt-in variance-ratio entry skip in the backtest. Prices are fixtures, not XAUUSD."""
from __future__ import annotations

import inspect
from datetime import UTC, datetime, timedelta

import numpy as np
import pytest
from tests.test_missed_trade_options import _kw, _series

from ashtar_bot.historical_backtest import _with_variance_ratio_skip, run_bidask_backtest
from ashtar_bot.htf import HtfBar
from ashtar_bot.indicators import variance_ratio

START = datetime(2026, 1, 5, tzinfo=UTC)


def _hours(closes: np.ndarray) -> list[HtfBar]:
    hour = timedelta(hours=1)
    return [HtfBar(START + i * hour, START + (i + 1) * hour, c, c, c, c) for i, c in enumerate(closes.tolist())]


def test_ratio_is_low_for_reversing_moves_and_high_for_persistent_ones() -> None:
    reversing = np.array([100.0, 101.0] * 20)
    assert variance_ratio(reversing, 20, 4)[-1] < 0.1
    steps = np.repeat([1.0, -1.0, 1.0, -1.0], 10)
    persistent = 100.0 * np.exp(0.01 * np.cumsum(steps))
    assert variance_ratio(persistent, 30, 4)[-1] > 1.5


def test_ratio_uses_no_later_bars_and_checks_its_arguments() -> None:
    rng = np.random.default_rng(7)
    close = 100.0 * np.exp(np.cumsum(rng.normal(0, 0.001, 400)))
    full = variance_ratio(close, 50, 4)
    assert np.isnan(full[:50]).all() and np.isfinite(full[50:]).all()
    for end in (10, 51, 199, 400):
        np.testing.assert_allclose(variance_ratio(close[:end], 50, 4), full[:end])
    for n, q in ((4, 4), (10, 1)):
        with pytest.raises(ValueError):
            variance_ratio(close, n, q)


def test_gate_reads_only_closed_hours_and_keeps_the_caller_gate() -> None:
    bars = _hours(np.array([100.0, 101.0] * 10))
    first_value = 8  # index of the first finite ratio with n = 8
    times = np.array([int(START.timestamp()) + 900 * i for i in range(4 * len(bars))], dtype=np.int64)
    n = times.shape[0]
    caller = {"buy": np.full(n, 0.5), "sell": np.ones(n), "buy_ct": np.ones(n)}
    gate = _with_variance_ratio_skip(caller, times, bars, (8, 4, 0.8))
    opens_after_close = 4 * (first_value + 1)  # first 15m bar at or after that hour closed
    assert (gate["buy"][:opens_after_close] == 0.5).all()
    assert (gate["buy"][opens_after_close:] == 0.0).all()
    assert (gate["sell"][opens_after_close:] == 0.0).all()
    assert (gate["buy_ct"][opens_after_close:] == 0.0).all()
    assert (caller["buy"] == 0.5).all()


def test_option_is_off_by_default_validated_and_blocks_entries() -> None:
    assert inspect.signature(run_bidask_backtest).parameters["variance_ratio_skip"].default is None
    times, bid, ask = _series()
    ask[200:, 2] -= 8.0
    for bad in ((8, 8, 0.8), (8, 1, 0.8), (8, 4, 0.0)):
        with pytest.raises(ValueError):
            run_bidask_backtest(times, bid, ask, variance_ratio_skip=bad, **_kw())
    plain = run_bidask_backtest(times, bid, ask, **_kw())
    never = run_bidask_backtest(times, bid, ask, variance_ratio_skip=(8, 4, 1e-12), **_kw())
    always = run_bidask_backtest(times, bid, ask, variance_ratio_skip=(8, 4, 1e12), **_kw())
    assert plain["trades"] >= 1
    assert never["trade_list"] == plain["trade_list"]
    assert always["trades"] == 0 and always["skipped_gate"] >= 1
