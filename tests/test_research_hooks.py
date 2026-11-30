"""Research hooks on run_bidask_backtest (entry gate, structural stop, signal exit, time stop).
All default off; prices are fixtures, not XAUUSD."""
from __future__ import annotations

import inspect

import numpy as np
import pytest
from tests.test_missed_trade_options import I, _kw, _series  # noqa: F401
from tests.test_refinement_options import _entry_geometry, _path

from ashtar_bot.historical_backtest import run_bidask_backtest


def _touch():
    times, bid, ask = _series()
    ask[I, 2] -= 8.0
    return times, bid, ask


def _arrays(n: int, value: float = 1.0) -> dict[str, np.ndarray]:
    return {"buy": np.full(n, value), "sell": np.full(n, value)}


def test_hooks_default_off_and_neutral_gate_changes_nothing() -> None:
    params = inspect.signature(run_bidask_backtest).parameters
    assert params["entry_gate"].default is None
    assert params["stop_level_at"].default is None
    assert params["exit_signal"].default is None
    assert params["time_stop_bars"].default == 0
    times, bid, ask = _touch()
    plain = run_bidask_backtest(times, bid, ask, **_kw())
    gated = run_bidask_backtest(times, bid, ask, entry_gate=_arrays(times.shape[0]), **_kw())
    assert plain["trade_list"] == gated["trade_list"]
    assert plain["trades"] >= 1 and gated["skipped_gate"] == 0


def test_zero_gate_blocks_the_entry_and_half_gate_halves_size() -> None:
    times, bid, ask = _touch()
    n = times.shape[0]
    blocked = run_bidask_backtest(times, bid, ask, entry_gate=_arrays(n, 0.0), **_kw())
    assert blocked["trades"] == 0 and blocked["skipped_gate"] >= 1
    full = run_bidask_backtest(times, bid, ask, **_kw())["trade_list"][0]
    half = run_bidask_backtest(times, bid, ask, entry_gate=_arrays(n, 0.5), **_kw())["trade_list"][0]
    assert half["lots"] < full["lots"]


def test_hook_arrays_must_align() -> None:
    times, bid, ask = _touch()
    with pytest.raises(ValueError):
        run_bidask_backtest(times, bid, ask, entry_gate=_arrays(3), **_kw())
    with pytest.raises(ValueError):
        run_bidask_backtest(times, bid, ask, time_stop_bars=-1, **_kw())


def test_structural_stop_used_only_when_beyond_fill() -> None:
    fill, sd, _td, _lots = _entry_geometry()
    times, bid, ask = _touch()
    n = times.shape[0]
    atr = sd / 2.0  # default stop is 2 x ATR
    far = np.full(n, fill - 2.5 * atr)
    wide = run_bidask_backtest(times, bid, ask, stop_level_at=(far, far + 1e6), **_kw())["trade_list"][0]
    assert wide["stop_distance"] == pytest.approx(2.5 * atr, rel=1e-6)
    through = np.full(n, fill + 1.0)  # price already below the level: keep the ATR stop
    kept = run_bidask_backtest(times, bid, ask, stop_level_at=(through, through), **_kw())["trade_list"][0]
    assert kept["stop_distance"] == pytest.approx(sd, rel=1e-6)


def test_time_stop_and_signal_exit_close_at_bar_close() -> None:
    _fill, sd, _td, _ = _entry_geometry()
    steps = [(0.0, 0.2 * sd, -0.2 * sd, 0.1 * sd)] * 6  # inside both stop and target
    times, bid, ask = _path(steps)
    timed = run_bidask_backtest(times, bid, ask, time_stop_bars=3, **_kw(trailing_halt=False))["trade_list"][0]
    assert timed["reason"] == "time_stop" and timed["exit_index"] == I + 3
    signal = np.zeros(times.shape[0], dtype=bool)
    signal[I + 2] = True
    exits = (signal, np.zeros_like(signal))
    sig = run_bidask_backtest(times, bid, ask, exit_signal=exits, **_kw(trailing_halt=False))["trade_list"][0]
    assert sig["reason"] == "signal_exit" and sig["exit_index"] == I + 2
    assert sig["exit"] == pytest.approx(float(bid[I + 2, 3]))
