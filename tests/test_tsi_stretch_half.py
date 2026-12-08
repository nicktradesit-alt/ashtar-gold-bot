"""Opt-in TSI stretch half-size rule in the backtest. Prices are fixtures, not XAUUSD."""
from __future__ import annotations

import inspect

import numpy as np
import pytest
from tests.test_missed_trade_options import I, _kw, _series

from ashtar_bot.historical_backtest import _with_tsi_stretch_half, run_bidask_backtest
from ashtar_bot.indicators import true_strength_index


def test_tsi_reaches_the_extremes_on_one_way_moves() -> None:
    rising = np.arange(100.0, 160.0)
    assert true_strength_index(rising, 13, 7)[-1] == pytest.approx(100.0)
    assert true_strength_index(rising[::-1], 13, 7)[-1] == pytest.approx(-100.0)
    assert np.isnan(true_strength_index(np.full(60, 100.0), 13, 7)).all()


def test_tsi_uses_no_later_bars_and_checks_its_arguments() -> None:
    close = 100.0 + np.cumsum(np.random.default_rng(3).normal(0, 0.5, 400))
    full = true_strength_index(close, 13, 7)
    assert np.isnan(full[:20]).all() and np.isfinite(full[20:]).all()
    for end in (1, 21, 199, 400):
        np.testing.assert_allclose(true_strength_index(close[:end], 13, 7), full[:end])
    for lengths in ((0, 7), (13, 0)):
        with pytest.raises(ValueError):
            true_strength_index(close, *lengths)


def test_gate_halves_the_stretched_side_from_the_previous_bar_and_keeps_the_caller_gate() -> None:
    close = np.arange(100.0, 160.0)  # TSI is 100 from index 20
    n = close.shape[0]
    caller = {"buy": np.full(n, 0.5), "sell": np.ones(n), "buy_ct": np.ones(n)}
    gate = _with_tsi_stretch_half(caller, close, (13, 7, 25.0))
    assert (gate["buy"][:21] == 0.5).all() and (gate["buy"][21:] == 0.25).all()
    assert (gate["buy_ct"][:21] == 1.0).all() and (gate["buy_ct"][21:] == 0.5).all()
    assert (gate["sell"] == 1.0).all()
    assert (caller["buy"] == 0.5).all()
    falling = _with_tsi_stretch_half(None, close[::-1], (13, 7, 25.0))
    assert (falling["sell"][21:] == 0.5).all() and (falling["buy"] == 1.0).all()


def test_option_is_off_by_default_validated_and_reduces_size() -> None:
    assert inspect.signature(run_bidask_backtest).parameters["tsi_stretch_half"].default is None
    times, bid, ask = _series()  # steadily rising, so a buy is stretched
    ask[I, 2] -= 8.0
    for bad in ((0, 7, 25.0), (13, 0, 25.0), (13, 7, 0.0), (13, 7, 100.0)):
        with pytest.raises(ValueError):
            run_bidask_backtest(times, bid, ask, tsi_stretch_half=bad, **_kw())
    plain = run_bidask_backtest(times, bid, ask, **_kw())["trade_list"][0]
    halved = run_bidask_backtest(times, bid, ask, tsi_stretch_half=(13, 7, 25.0), **_kw())["trade_list"][0]
    assert halved["entry_time"] == plain["entry_time"]
    assert float(halved["lots"]) < float(plain["lots"])
