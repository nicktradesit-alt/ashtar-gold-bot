"""Opt-in Ultimate Oscillator exit in the backtest. Prices are fixtures, not XAUUSD."""
from __future__ import annotations

import inspect

import numpy as np
import pytest
from tests.test_missed_trade_options import I, _kw
from tests.test_refinement_options import _path

from ashtar_bot import historical_backtest
from ashtar_bot.historical_backtest import run_bidask_backtest
from ashtar_bot.indicators import ultimate_oscillator


def test_value_is_high_in_a_rise_and_low_in_a_fall() -> None:
    rise = np.arange(100.0, 140.0)
    assert ultimate_oscillator(rise, rise - 1.0, rise)[-1] == pytest.approx(100.0)
    fall = rise[::-1]
    assert ultimate_oscillator(fall + 1.0, fall, fall)[-1] == pytest.approx(0.0)
    flat = np.full(30, 100.0)
    assert ultimate_oscillator(flat, flat, flat)[-1] == pytest.approx(50.0)
    assert np.isnan(ultimate_oscillator(rise, rise, rise)[:27]).all()
    assert np.isnan(ultimate_oscillator(rise[:3], rise[:3], rise[:3])).all()


def test_value_uses_no_later_bars() -> None:
    rng = np.random.default_rng(7)
    close = 100 + np.cumsum(rng.normal(0, 1, 400))
    high, low = close + rng.random(400), close - rng.random(400)
    full = ultimate_oscillator(high, low, close)
    assert ((full[27:] >= 0) & (full[27:] <= 100)).all()
    for end in (1, 28, 150, 399):
        part = ultimate_oscillator(high[:end], low[:end], close[:end])
        assert np.array_equal(part, full[:end], equal_nan=True)


def test_exit_is_off_by_default_and_validated() -> None:
    assert inspect.signature(run_bidask_backtest).parameters["ultimate_oscillator_exit"].default is None
    times, bid, ask = _path([(0.0, 0.1, -0.1, 0.0)] * 3)
    for bad in (50.0, 100.0, 30.0):
        with pytest.raises(ValueError):
            run_bidask_backtest(times, bid, ask, ultimate_oscillator_exit=bad, **_kw())


def test_exit_closes_a_buy_at_the_close_of_the_cross_bar(monkeypatch: pytest.MonkeyPatch) -> None:
    """The value dropping back under the level closes an open buy at that bar's bid close."""
    times, bid, ask = _path([(0.0, 0.1, -0.1, 0.0)] * 6)
    cross = I + 3

    def fake(high: np.ndarray, low: np.ndarray, close: np.ndarray) -> np.ndarray:
        out = np.full(close.shape[0], 75.0)
        out[cross:] = 60.0
        return out

    monkeypatch.setattr(historical_backtest, "ultimate_oscillator", fake)
    options = _kw(trailing_halt=False, target_scale=10.0)
    trade = run_bidask_backtest(times, bid, ask, ultimate_oscillator_exit=70.0, **options)["trade_list"][0]
    assert trade["side"] == "buy"
    assert trade["reason"] == "signal_exit"
    assert trade["exit_index"] == cross
    assert trade["exit"] == pytest.approx(float(bid[cross, 3]))
