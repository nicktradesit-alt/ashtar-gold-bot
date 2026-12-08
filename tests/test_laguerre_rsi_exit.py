"""Opt-in Laguerre RSI exit in the backtest. Prices are fixtures, not XAUUSD."""
from __future__ import annotations

import inspect

import numpy as np
import pytest
from tests.test_missed_trade_options import I, _kw
from tests.test_refinement_options import _path

from ashtar_bot import historical_backtest
from ashtar_bot.historical_backtest import run_bidask_backtest
from ashtar_bot.indicators import laguerre_rsi


def test_value_is_high_in_a_rise_and_low_in_a_fall() -> None:
    rise = np.arange(100.0, 130.0)
    assert laguerre_rsi(rise, 0.7)[-1] == pytest.approx(1.0)
    assert laguerre_rsi(rise[::-1], 0.7)[-1] == pytest.approx(0.0)
    assert laguerre_rsi(np.full(5, 100.0), 0.7).tolist() == [0.5] * 5
    assert laguerre_rsi(np.array([]), 0.7).shape == (0,)


def test_value_uses_no_later_bars() -> None:
    rng = np.random.default_rng(7)
    close = 100 + np.cumsum(rng.normal(0, 1, 400))
    full = laguerre_rsi(close, 0.7)
    assert ((full >= 0) & (full <= 1)).all()
    for end in (1, 2, 150, 399, 400):
        assert np.array_equal(laguerre_rsi(close[:end], 0.7), full[:end])


def test_laguerre_rsi_exit_is_off_by_default_and_validated() -> None:
    assert inspect.signature(run_bidask_backtest).parameters["laguerre_rsi_exit"].default is None
    times, bid, ask = _path([(0.0, 0.1, -0.1, 0.0)] * 3)
    for bad in ((-0.1, 0.8), (1.0, 0.8), (0.7, 0.5), (0.7, 1.0)):
        with pytest.raises(ValueError):
            run_bidask_backtest(times, bid, ask, laguerre_rsi_exit=bad, **_kw())


def test_laguerre_rsi_exit_closes_a_buy_at_the_close_of_the_cross_bar(monkeypatch: pytest.MonkeyPatch) -> None:
    """The value dropping back under the level closes an open buy at that bar's bid close."""
    times, bid, ask = _path([(0.0, 0.1, -0.1, 0.0)] * 6)
    cross = I + 3

    def fake(close: np.ndarray, _: float) -> np.ndarray:
        out = np.full(close.shape[0], 0.9)
        out[cross:] = 0.6
        return out

    monkeypatch.setattr(historical_backtest, "laguerre_rsi", fake)
    options = _kw(trailing_halt=False, target_scale=10.0)
    trade = run_bidask_backtest(times, bid, ask, laguerre_rsi_exit=(0.7, 0.8), **options)["trade_list"][0]
    assert trade["side"] == "buy"
    assert trade["reason"] == "signal_exit"
    assert trade["exit_index"] == cross
    assert trade["exit"] == pytest.approx(float(bid[cross, 3]))
