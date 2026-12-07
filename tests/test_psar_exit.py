"""Opt-in Parabolic SAR flip exit in the backtest. Prices are fixtures, not XAUUSD."""
from __future__ import annotations

import inspect

import numpy as np
import pytest
from tests.test_missed_trade_options import I, _kw
from tests.test_refinement_options import _path

from ashtar_bot.historical_backtest import run_bidask_backtest
from ashtar_bot.indicators import parabolic_sar_direction


def _ohlc(closes: list[float]) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    c = np.array(closes, dtype=float)
    return c + 0.5, c - 0.5, c


def test_sar_follows_a_rise_then_flips_on_a_fall() -> None:
    high, low, close = _ohlc([10, 11, 12, 13, 14, 15, 12, 9, 8, 7])
    direction = parabolic_sar_direction(high, low, close, 0.02, 0.2)
    assert direction.tolist() == [0, 1, 1, 1, 1, 1, 1, -1, -1, -1]


def test_sar_uses_no_later_bars() -> None:
    rng = np.random.default_rng(7)
    high, low, close = _ohlc(list(100 + np.cumsum(rng.normal(0, 1, 400))))
    full = parabolic_sar_direction(high, low, close, 0.01, 0.1)
    for end in (2, 50, 199, 400):
        part = parabolic_sar_direction(high[:end], low[:end], close[:end], 0.01, 0.1)
        assert np.array_equal(part, full[:end])


def test_psar_exit_is_off_by_default_and_validated() -> None:
    assert inspect.signature(run_bidask_backtest).parameters["psar_exit"].default is None
    times, bid, ask = _path([(0.0, 0.1, -0.1, 0.0)] * 3)
    for bad in ((0.0, 0.1), (0.2, 0.1), (0.1, 1.5)):
        with pytest.raises(ValueError):
            run_bidask_backtest(times, bid, ask, psar_exit=bad, **_kw())


def test_psar_exit_closes_at_the_close_of_the_flip_bar() -> None:
    """The option must match the same flips passed through the exit_signal hook."""
    # climb far enough to turn the SAR up, then fall back while staying above the stop
    climb = [(k - 1.0, k + 0.1, k - 1.0, float(k)) for k in range(1, 5)]
    drop = [(4.0, 4.0, 2.0, 2.0), (2.0, 2.0, 0.5, 0.5), (0.5, 0.6, 0.4, 0.5)]
    times, bid, ask = _path(climb + drop)
    options = _kw(trailing_halt=False, target_scale=10.0)  # keep the target out of reach
    mid = (bid + ask) / 2
    direction = parabolic_sar_direction(mid[:, 1], mid[:, 2], mid[:, 3], 0.2, 0.2)
    before = np.concatenate([[0.0], direction[:-1]])
    flips = ((direction == -1) & (before == 1), (direction == 1) & (before == -1))
    opted = run_bidask_backtest(times, bid, ask, psar_exit=(0.2, 0.2), **options)
    hooked = run_bidask_backtest(times, bid, ask, exit_signal=flips, **options)
    assert opted["trade_list"] == hooked["trade_list"]
    trade = opted["trade_list"][0]
    assert trade["reason"] == "signal_exit"
    assert trade["exit_index"] > I and flips[0][trade["exit_index"]]
    assert trade["exit"] == pytest.approx(float(bid[trade["exit_index"], 3]))
