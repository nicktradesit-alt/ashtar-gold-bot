"""Exit management (breakeven, trailing stop, partial take-profit), ATR stop multiple, target scale,
volatility-scaled sizing and the entry-bar-breach convention. Prices are fixtures, not XAUUSD."""
from __future__ import annotations

import inspect
from decimal import Decimal

import numpy as np
import pytest
from tests.test_missed_trade_options import I, _kw, _series  # noqa: F401

from ashtar_bot.historical_backtest import (
    _ExitConfig,
    _manage_exit,
    _Position,
    _rolling_mean,
    _vol_size_scale,
    run_bidask_backtest,
)


def _entry_geometry():
    """Fill, stop distance and target distance of the single touch trade at index I."""
    times, bid, ask = _series()
    ask[I, 2] -= 8.0
    trade = run_bidask_backtest(times, bid, ask, **_kw())["trade_list"][0]
    return trade["entry"], trade["stop_distance"], trade["target_distance"], trade["lots"]


def _path(steps: list[tuple[float, float, float, float]], *, breach: bool = False):
    """Fixture bars after the touch. Each step is (open, high, low, close) as offsets from the fill (bid)."""
    fill, _sd, _td, _lots = _entry_geometry()
    times, bid, ask = _series()
    ask[I, 2] -= 8.0
    if breach:
        bid[I, 2] -= 8.0
    for k, (o, h, low, c) in enumerate(steps, start=1):
        bid[I + k] = [fill + o, fill + h, fill + low, fill + c]
        ask[I + k] = bid[I + k] + 0.04
    return times, bid, ask


def _first(times, bid, ask, **extra):
    result = run_bidask_backtest(times, bid, ask, **_kw(**extra))
    return result, result["trade_list"][0]


def test_new_options_default_to_off_and_do_not_change_trading() -> None:
    params = inspect.signature(run_bidask_backtest).parameters
    assert params["breakeven_at"].default == 0.0
    assert params["trail_atr"].default == 0.0 and params["trail_start"].default == 0.0
    assert params["partial_tp_fraction"].default == 0.0
    assert params["target_scale"].default == 1.0
    assert params["vol_size"].default == "off"
    assert params["entry_bar_breach"].default == "stop_out"
    assert not _ExitConfig().active
    fill, sd, td, _ = _entry_geometry()
    times, bid, ask = _path([(0.0, 0.7 * td, -0.01, 0.3 * td), (0.2 * td, td + 1.0, 0.0, td)])
    plain = run_bidask_backtest(times, bid, ask, **_kw())
    explicit = run_bidask_backtest(
        times, bid, ask, **_kw(), breakeven_at=0.0, trail_atr=0.0, partial_tp_fraction=0.0, target_scale=1.0,
        vol_size="off",
    )
    assert plain["trade_list"] == explicit["trade_list"]
    assert plain["net_pnl"] == explicit["net_pnl"]


def test_breakeven_moves_the_stop_to_entry_from_the_next_bar() -> None:
    _fill, sd, td, _ = _entry_geometry()
    steps = [
        (0.0, 0.7 * td, 0.0, 0.3 * td),  # runs 70% of the way to the target, then fades
        (0.3 * td, 0.3 * td, -0.05, 0.1),  # dips back through the entry
        (0.1, td + 2.0, 0.1, td + 1.0),  # would have reached the target
    ]
    times, bid, ask = _path(steps)
    _, plain = _first(times, bid, ask)
    assert plain["reason"] in {"target", "target_gap"} and plain["pnl"] > 0 and not plain["stop_moved"]
    _, be = _first(times, bid, ask, breakeven_at=0.6)
    assert be["stop_moved"] and be["reason"] == "stop" and be["exit_index"] == I + 2
    assert be["exit"] == pytest.approx(be["entry"]) and be["pnl"] == pytest.approx(0.0, abs=1e-6)
    assert be["stop_distance"] == pytest.approx(sd)  # reported risk stays the original stop
    # Not reached far enough: the stop does not move.
    _, none = _first(times, bid, ask, breakeven_at=0.8)
    assert not none["stop_moved"] and none["pnl"] > 0


def test_trailing_stop_follows_the_best_price_and_never_loosens() -> None:
    _fill, _sd, td, _ = _entry_geometry()
    steps = [
        (0.0, 0.8 * td, 0.0, 0.7 * td),
        (0.7 * td, 0.8 * td, 0.4 * td, 0.5 * td),  # pulls back to 0.4 td, above the trailed stop
        (0.5 * td, 0.55 * td, -0.2, 0.0),  # falls through the trail
    ]
    times, bid, ask = _path(steps)
    _, plain = _first(times, bid, ask)
    _, trailed = _first(times, bid, ask, trail_start=0.5, trail_atr=0.5)
    # The pullback bar opens below the trailed stop, so it exits at that open (a gap fill), in profit.
    assert trailed["stop_moved"] and trailed["reason"] in {"stop", "stop_gap"}
    assert trailed["pnl"] > 0 > plain["pnl"]
    assert trailed["entry"] < trailed["exit"] < trailed["entry"] + 0.8 * td
    with pytest.raises(ValueError):
        run_bidask_backtest(*_series(900), costs=_kw()["costs"], trail_atr=-1.0)


def test_partial_take_profit_banks_part_and_can_protect_the_rest() -> None:
    fill, sd, td, lots = _entry_geometry()
    steps = [
        (0.0, 0.6 * td, 0.0, 0.5 * td),
        (0.5 * td, 0.5 * td, -sd - 1.0, -sd),  # then collapses through the original stop
    ]
    times, bid, ask = _path(steps)
    _, plain = _first(times, bid, ask)
    _, partial = _first(times, bid, ask, partial_tp_fraction=0.5, partial_tp_at=0.5)
    level_gain = 0.5 * td * (lots * 100.0) * 0.5  # half the position closed half-way to the target
    assert partial["partial_lots"] == pytest.approx(lots / 2, abs=0.011)
    assert partial["partial_pnl"] == pytest.approx(level_gain, rel=0.05)
    assert partial["pnl"] > plain["pnl"]
    assert partial["lots"] == pytest.approx(lots)  # trade record keeps the initial size
    _, guarded = _first(
        times, bid, ask, partial_tp_fraction=0.5, partial_tp_at=0.5, partial_move_breakeven=True
    )
    assert guarded["pnl"] == pytest.approx(guarded["partial_pnl"], rel=1e-6)  # remainder exits at entry
    assert guarded["pnl"] > partial["pnl"]


def test_partial_take_profit_is_skipped_when_the_position_is_too_small_to_split() -> None:
    position = _Position(
        side="buy", lots=0.01, ounces=1.0, entry=100.0, stop=98.0, target=102.0, entry_index=0,
        entry_time="t", rate=0.5, margin=1.0, commission=0.0, atr=1.0, initial_stop=98.0, max_favourable=100.0,
    )
    cfg = _ExitConfig(partial_fraction=0.5, partial_at=0.5)
    bar = np.array([100.0, 101.2, 99.9, 101.0])
    assert _manage_exit(position, bar, bar + 0.04, 1, "t", cfg) is None
    assert position.partial_done and position.partial_gross == 0.0 and position.ounces == 1.0


def test_target_scale_and_atr_multiple_change_the_geometry() -> None:
    _fill, sd, td, _ = _entry_geometry()
    times, bid, ask = _series()
    ask[I, 2] -= 8.0
    wide = run_bidask_backtest(times, bid, ask, **_kw(), atr_multiple=3.0)["trade_list"][0]
    assert wide["stop_distance"] == pytest.approx(sd * 1.5, rel=1e-6)
    far = run_bidask_backtest(times, bid, ask, **_kw(), target_scale=2.0)["trade_list"][0]
    assert far["target_distance"] == pytest.approx(td * 2.0, rel=1e-6)
    assert far["stop_distance"] == pytest.approx(sd)
    for bad in ({"target_scale": 0.0}, {"atr_multiple": 0.0}, {"breakeven_at": 1.0}, {"partial_tp_fraction": 1.0},
                {"partial_tp_at": 1.0}, {"vol_size": "x"}, {"entry_bar_breach": "x"}, {"vol_size_lookback": 1}):
        with pytest.raises(ValueError):
            run_bidask_backtest(*_series(900), costs=_kw()["costs"], **bad)


def test_volatility_scaled_sizing_helpers() -> None:
    assert _vol_size_scale("inverse", 1.0, 1.0) == Decimal("1")
    assert _vol_size_scale("inverse", 4.0, 1.0) == Decimal("0.5")  # clipped
    assert _vol_size_scale("inverse", 0.25, 1.0) == Decimal("1.5")  # clipped
    assert _vol_size_scale("cut_high", 0.25, 1.0) == Decimal("1")  # never adds risk
    assert _vol_size_scale("cut_high", 2.0, 1.0) == Decimal("0.5")
    assert _vol_size_scale("boost_low", 2.0, 1.0) == Decimal("1")  # never cuts risk
    assert _vol_size_scale("boost_low", 0.8, 1.0) == Decimal("1.25")
    assert _vol_size_scale("inverse", float("nan"), 1.0) == Decimal("1")
    ref = _rolling_mean(np.arange(1.0, 11.0), 4)
    assert np.isnan(ref[:4]).all() and ref[4] == pytest.approx(3.5) and ref[9] == pytest.approx(8.5)


def test_vol_size_changes_lots_with_the_volatility_ratio_and_off_is_neutral() -> None:
    times, bid, ask = _series()
    ask[I, 2] -= 8.0
    off = run_bidask_backtest(times, bid, ask, **_kw())["trade_list"][0]
    # The fixture ATR jumps on the bar before the touch, so risk is cut when the mode is "cut_high".
    spike = bid.copy(), ask.copy()
    spike[0][I - 1, 1] += 3.0
    spike[1][I - 1, 1] += 3.0
    base = run_bidask_backtest(times, spike[0], spike[1], **_kw())["trade_list"][0]
    cut = run_bidask_backtest(times, spike[0], spike[1], **_kw(), vol_size="cut_high")["trade_list"][0]
    assert cut["lots"] < base["lots"]
    boost = run_bidask_backtest(times, spike[0], spike[1], **_kw(), vol_size="boost_low")["trade_list"][0]
    assert boost["lots"] == pytest.approx(base["lots"])  # high vol: boost_low leaves it alone
    assert off["lots"] > 0


def test_entry_bar_breach_skip_versus_stop_out() -> None:
    times, bid, ask = _path([(0.0, 0.2, 0.0, 0.1)], breach=True)
    skipped = run_bidask_backtest(times, bid, ask, **_kw())
    assert all(t["entry_index"] != I for t in skipped["trade_list"])
    out = run_bidask_backtest(times, bid, ask, **_kw(entry_bar_breach="stop_out"))
    first = out["trade_list"][0]
    assert first["entry_index"] == I and first["exit_index"] == I and first["reason"] == "entry_bar_stop"
    assert first["pnl"] < 0 and first["exit"] == pytest.approx(first["entry"] - first["stop_distance"])
    assert out["net_pnl"] < skipped["net_pnl"]


def test_engine_default_books_entry_bar_breaches_as_losses() -> None:
    times, bid, ask = _path([(0.0, 0.2, 0.0, 0.1)], breach=True)
    kw = _kw()
    kw.pop("entry_bar_breach")  # the fixtures pin "skip"; here use the engine default
    default = run_bidask_backtest(times, bid, ask, **kw)
    assert default["entry_bar_breach"] == "stop_out"
    assert default["trade_list"][0]["reason"] == "entry_bar_stop"
