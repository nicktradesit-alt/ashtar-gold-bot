"""Opt-in UT Bot flip exit in the backtest. Prices are fixtures, not XAUUSD."""
from __future__ import annotations

import inspect

import numpy as np
import pytest
from tests.test_missed_trade_options import I, _kw
from tests.test_refinement_options import _path

from ashtar_bot import historical_backtest
from ashtar_bot.historical_backtest import run_bidask_backtest
from ashtar_bot.indicators import ut_bot_direction


def _ohlc(closes: list[float]) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    c = np.array(closes, dtype=float)
    return c + 0.5, c - 0.5, c


def test_direction_follows_a_rise_then_flips_on_a_fall() -> None:
    high, low, close = _ohlc([10, 11, 12, 13, 14, 15, 11, 7, 6, 5])
    direction = ut_bot_direction(high, low, close, 3, 1.0, warmup=1)
    assert direction.tolist() == [0, 1, 1, 1, 1, 1, -1, -1, -1, -1]


def test_direction_uses_no_later_bars() -> None:
    rng = np.random.default_rng(7)
    high, low, close = _ohlc(list(100 + np.cumsum(rng.normal(0, 1, 400))))
    full = ut_bot_direction(high, low, close, 10, 2.0)
    assert not full[:100].any()
    for end in (0, 2, 150, 399, 400):
        part = ut_bot_direction(high[:end], low[:end], close[:end], 10, 2.0)
        assert np.array_equal(part, full[:end])


def test_ut_bot_exit_is_off_by_default_and_validated() -> None:
    assert inspect.signature(run_bidask_backtest).parameters["ut_bot_exit"].default is None
    times, bid, ask = _path([(0.0, 0.1, -0.1, 0.0)] * 3)
    for bad in ((0, 2.0), (10, 0.0), (10, -1.0)):
        with pytest.raises(ValueError):
            run_bidask_backtest(times, bid, ask, ut_bot_exit=bad, **_kw())


def test_ut_bot_exit_closes_at_the_close_of_the_flip_bar(monkeypatch: pytest.MonkeyPatch) -> None:
    """A flip against an open buy closes it at that bar's bid close."""
    times, bid, ask = _path([(0.0, 0.1, -0.1, 0.0)] * 6)
    flip = I + 3

    def fake(high: np.ndarray, *_: object) -> np.ndarray:
        out = np.ones(high.shape[0])
        out[flip:] = -1.0
        return out

    monkeypatch.setattr(historical_backtest, "ut_bot_direction", fake)
    options = _kw(trailing_halt=False, target_scale=10.0)
    trade = run_bidask_backtest(times, bid, ask, ut_bot_exit=(10, 2.0), **options)["trade_list"][0]
    assert trade["side"] == "buy"
    assert trade["reason"] == "signal_exit"
    assert trade["exit_index"] == flip
    assert trade["exit"] == pytest.approx(float(bid[flip, 3]))
