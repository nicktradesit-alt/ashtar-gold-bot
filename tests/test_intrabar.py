"""Task P2: off-by-default M1 intrabar resolution and limit-fill haircut.

Minute paths and the 15m series are fixtures, not XAUUSD prices, except the pinned reference run, which reads
the committed Dukascopy file (backtest only; nothing is sent to a broker).
"""
from __future__ import annotations

import dataclasses
import hashlib
import inspect
import json
import sys
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

import numpy as np
import pytest
from tests.test_missed_trade_options import WIDTH, I, _kw, _series

from ashtar_bot.historical_backtest import (
    _buy_fill,
    _exit_on_bar,
    _m1_exit_order,
    _m1_resolve_entry,
    _M1BarSource,
    _new_m1_stats,
    _Position,
    _sell_fill,
    dukascopy_assumption,
    infer_tick_size,
    run_bidask_backtest,
)
from ashtar_bot.indicators import gaussian_weights, nw_bands
from ashtar_bot.models import KERNEL_LENGTH

ROOT = Path(__file__).resolve().parents[1]
M5_FILE = ROOT / "data" / "dukascopy" / "xauusd_m5_bidask.npz"


# --- helpers -------------------------------------------------------------------------------------------------


def _buy(entry: float = 100.0, stop: float = 99.0, target: float = 101.0) -> _Position:
    return _Position(
        side="buy", lots=0.1, ounces=10.0, entry=entry, stop=stop, target=target, entry_index=0,
        entry_time="2026-01-05T14:00:00+00:00", rate=0.5, margin=100.0, commission=0.0, stopped_on_entry=True,
    )


def _sell(entry: float = 100.0, stop: float = 101.0, target: float = 99.0) -> _Position:
    return dataclasses.replace(_buy(entry, stop, target), side="sell")


def _minutes(bid_rows: list[list[float]], spread: float = 0.02) -> tuple[np.ndarray, np.ndarray]:
    bid = np.array(bid_rows, dtype=np.float64)
    return bid, bid + spread


def _expand(bar: np.ndarray) -> np.ndarray:
    """15 minutes that reproduce a 15m OHLC bar: open, up to the high, down to the low, then the close."""

    o, h, low, c = (float(x) for x in bar)
    rows = [[o, o, o, o], [o, h, o, h], [h, h, low, low]]
    rows += [[low, low, low, low]] * 11
    rows.append([low, max(low, c), min(low, c), c])
    return np.array(rows, dtype=np.float64)


def _m1_for(times: np.ndarray, bid: np.ndarray, ask: np.ndarray, custom: dict[int, np.ndarray] | None = None):
    """Minute bars for every 15m bar; `custom` gives the bid minutes of chosen bars (ask = bid + the bar spread)."""

    custom = custom or {}
    ts, bs, as_ = [], [], []
    for j in range(times.shape[0]):
        b = custom[j] if j in custom else _expand(bid[j])
        a = custom[j] + (ask[j, 0] - bid[j, 0]) if j in custom else _expand(ask[j])
        ts.append(int(times[j]) + 60 * np.arange(15, dtype=np.int64))
        bs.append(b)
        as_.append(a)
    return np.concatenate(ts), np.vstack(bs), np.vstack(as_)


# --- defaults and the pinned reference run -------------------------------------------------------------------


def test_options_are_off_by_default() -> None:
    params = inspect.signature(run_bidask_backtest).parameters
    assert params["intrabar"].default == "off"
    assert params["fill_haircut_ticks"].default == 0.0
    assert params["m1_bars"].default is None and params["tick_size"].default is None


@pytest.mark.skipif(not M5_FILE.exists(), reason="committed Dukascopy M5 file not present")
def test_reference_default_is_unchanged_with_the_options_off() -> None:
    """Pinned to origin/main 4db8bd2 (engine default, stop_out, $2,000, assumed $7/lot): 419 trades, +$2,953.48."""

    sys.path.insert(0, str(ROOT / "reports"))
    from run_profit_diagnostics import load_15m

    times, bid, ask = load_15m()
    costs = dataclasses.replace(dukascopy_assumption(), commission_per_side_per_lot=3.5)
    kw = dict(costs=costs, starting_balance=Decimal("2000"), entry_not_before=datetime(2025, 11, 9, tzinfo=UTC),
              bar_minutes=15, entry_bar_breach="stop_out")
    expected = "b8a31d3c181ea86f63625f3b80ffad062ae637255a8e21f9bb7e14f86e2b8962"
    for extra in ({}, {"intrabar": "off", "fill_haircut_ticks": 0.0}):
        result = run_bidask_backtest(times, bid, ask, **kw, **extra)  # type: ignore[arg-type]
        trades = result["trade_list"]
        assert isinstance(trades, list) and len(trades) == 419
        assert round(float(result["net_pnl"]), 2) == 2953.48  # type: ignore[arg-type]
        digest = hashlib.sha256(json.dumps(trades, sort_keys=True, default=str).encode()).hexdigest()
        assert digest == expected


def test_bad_option_values_are_refused() -> None:
    times, bid, ask = _series()
    with pytest.raises(ValueError):
        run_bidask_backtest(times, bid, ask, intrabar="m5", **_kw())
    with pytest.raises(ValueError):
        run_bidask_backtest(times, bid, ask, intrabar="m1", **_kw(entry_bar_breach="stop_out"))  # no minutes
    with pytest.raises(ValueError):
        run_bidask_backtest(times, bid, ask, fill_haircut_ticks=-1.0, **_kw())
    with pytest.raises(ValueError):
        run_bidask_backtest(times, bid, ask, fill_haircut_ticks=1.0, tick_size=0.0, **_kw())
    m1 = _m1_for(times, bid, ask)
    with pytest.raises(ValueError):
        run_bidask_backtest(times, bid, ask, intrabar="m1", m1_bars=m1, **_kw(entry_bar_breach="skip"))


# --- tick size -----------------------------------------------------------------------------------------------


def test_tick_size_is_read_from_the_price_grid() -> None:
    assert infer_tick_size(np.array([[2000.125, 2000.5]]), np.array([[2000.375, 2001.0]])) == pytest.approx(0.001)
    assert infer_tick_size(np.array([[200.05, 200.1]]), np.array([[200.09, 200.2]])) == pytest.approx(0.01)
    assert infer_tick_size(np.array([[2000.0]]), np.array([[2001.0]])) == pytest.approx(1.0)
    with pytest.raises(ValueError):
        infer_tick_size(np.array([]), np.array([]))


@pytest.mark.skipif(not M5_FILE.exists(), reason="committed Dukascopy M5 file not present")
def test_dukascopy_gold_tick_is_the_feed_price_scale() -> None:
    packed = np.load(M5_FILE)
    assert infer_tick_size(packed["bid"], packed["ask"]) == pytest.approx(0.001)  # price_scale 1000 in the meta


# --- fill haircut --------------------------------------------------------------------------------------------


def test_haircut_needs_price_to_trade_through_the_limit() -> None:
    times, bid, ask = _series()
    mid_c = (bid[:, 3] + ask[:, 3]) / 2.0
    residual = np.abs(mid_c - nw_bands(mid_c, 8.0, 3.0).estimate)
    prior = float(residual[I - WIDTH : I].sum())
    weights = gaussian_weights(8.0, KERNEL_LENGTH)
    den = float(weights.sum())
    history = mid_c[:I]
    open_ = float(ask[I, 0])
    haircut = 0.05

    def depth_for(cut: float) -> float:
        for depth in np.arange(0.0, 5.0, 0.001):
            bar = np.array([open_, open_ + 0.02, open_ - depth, open_])
            if _buy_fill(history, bar, weights, den, prior, 3.0, 0.0, cut) is not None:
                return float(depth)
        raise AssertionError("no touch")

    exact, cut = depth_for(0.0), depth_for(haircut)
    assert cut > exact
    touch = np.array([open_, open_ + 0.02, open_ - exact, open_])
    assert _buy_fill(history, touch, weights, den, prior, 3.0, 0.0, haircut) is None  # a bare touch does not fill
    through = np.array([open_, open_ + 0.02, open_ - cut, open_])
    filled = _buy_fill(history, through, weights, den, prior, 3.0, 0.0, haircut)
    assert filled is not None and filled == _buy_fill(history, through, weights, den, prior, 3.0, 0.0, 0.0)
    assert float(through[2]) <= filled - haircut + 1e-9  # the low is at least the haircut beyond the limit
    gap = np.array([open_ - 5.0, open_ - 4.9, open_ - 5.1, open_ - 5.0])  # opens below the band: gap fill at open
    assert _buy_fill(history, gap, weights, den, prior, 3.0, 0.0, haircut) == pytest.approx(open_ - 5.0)
    bid_open = float(bid[I, 0])
    sell_exact = next(
        float(d) for d in np.arange(0.0, 5.0, 0.001)
        if _sell_fill(history, np.array([bid_open, bid_open + d, bid_open - 0.02, bid_open]), weights, den, prior, 3.0)
        is not None
    )
    sell_touch = np.array([bid_open, bid_open + sell_exact, bid_open - 0.02, bid_open])
    assert _sell_fill(history, sell_touch, weights, den, prior, 3.0, 0.0, haircut) is None


def test_haircut_in_the_engine_counts_blocked_touches_and_scales_with_the_tick() -> None:
    times, bid, ask = _series()
    ask[I, 2] -= 8.0
    base = run_bidask_backtest(times, bid, ask, **_kw())
    deep = run_bidask_backtest(times, bid, ask, fill_haircut_ticks=2.0, **_kw())
    assert base["trade_list"] == deep["trade_list"]  # 8.0 through the band: a 2-tick haircut changes nothing
    info = deep["intrabar"]
    assert isinstance(info, dict) and info["haircut_price"] == pytest.approx(0.02)  # fixture tick 0.01
    blocked = run_bidask_backtest(times, bid, ask, fill_haircut_ticks=1.0, tick_size=50.0, **_kw())
    info = blocked["intrabar"]
    assert isinstance(info, dict) and info["touches_blocked_by_haircut"] >= 1
    assert len(blocked["trade_list"]) < len(base["trade_list"])  # type: ignore[arg-type]


# --- minute-order resolution of the entry bar ----------------------------------------------------------------


def test_entry_bar_stop_after_the_fill_stays_a_stop() -> None:
    bid, ask = _minutes([[100.5, 100.6, 100.4, 100.4], [100.4, 100.4, 99.95, 100.0], [100.0, 100.1, 98.9, 99.0]])
    pos, stats = _buy(), _new_m1_stats()
    assert _m1_resolve_entry(pos, (bid, ask), 100.5, 100.52, 0.0, stats) == ("stop", False)
    assert pos.stopped_on_entry and stats["entry_stop_after_fill"] == 1 and stats["ambiguous_minutes"] == 0


def test_target_after_the_fill_and_before_the_stop_wins() -> None:
    rows = [[100.5, 100.6, 100.4, 100.4], [100.4, 100.4, 99.9, 100.0], [100.0, 101.1, 100.0, 101.0],
            [101.0, 101.0, 98.9, 99.0]]
    pos, stats = _buy(), _new_m1_stats()
    assert _m1_resolve_entry(pos, _minutes(rows), 100.5, 100.52, 0.0, stats) == ("target", False)
    assert not pos.stopped_on_entry
    assert stats["entry_target_after_fill"] == 1 and stats["entry_15m_said_stop_m1_said_target"] == 1


def test_target_in_the_fill_minute_is_not_credited_and_is_counted() -> None:
    rows = [[100.5, 101.2, 99.9, 100.0], [100.0, 100.1, 98.9, 99.0]]  # fill and target in minute 0
    pos, stats = _buy(), _new_m1_stats()
    assert _m1_resolve_entry(pos, _minutes(rows), 100.5, 100.52, 0.0, stats) == ("stop", True)
    assert stats["ambiguous_minutes"] == 1


def test_stop_and_target_in_one_minute_is_ambiguous_and_booked_as_the_stop() -> None:
    rows = [[100.5, 100.6, 99.9, 100.0], [100.0, 101.2, 98.9, 99.0]]
    pos, stats = _buy(), _new_m1_stats()
    assert _m1_resolve_entry(pos, _minutes(rows), 100.5, 100.52, 0.0, stats) == ("stop", True)
    assert pos.stopped_on_entry and stats["ambiguous_minutes"] == 1


def test_neither_level_after_the_fill_leaves_the_trade_open() -> None:
    rows = [[100.5, 100.6, 99.9, 100.0], [100.0, 100.5, 99.5, 100.2]]
    pos, stats = _buy(), _new_m1_stats()
    assert _m1_resolve_entry(pos, _minutes(rows), 100.5, 100.52, 0.0, stats) == ("open", False)
    assert not pos.stopped_on_entry and stats["entry_neither_after_fill"] == 1


def test_gap_fill_target_in_the_first_minute_is_after_the_fill() -> None:
    pos = _buy(entry=100.02)  # the bar's ask open: a gap fill
    rows = [[100.0, 101.2, 99.95, 101.0], [101.0, 101.0, 98.9, 99.0]]
    assert _m1_resolve_entry(pos, _minutes(rows), 100.0, 100.02, 0.0, _new_m1_stats()) == ("target", False)


def test_haircut_moves_the_fill_minute() -> None:
    # Minute 1 touches the limit (ask low 100.0); only minute 3 trades 0.05 through it. The target in minute 2
    # comes before the haircut fill, so it does not count; the stop in minute 4 does.
    rows = [[100.5, 100.6, 100.4, 100.4], [100.4, 100.4, 99.98, 100.2], [100.2, 101.1, 100.2, 101.0],
            [100.5, 100.5, 99.9, 100.0], [100.0, 100.0, 98.9, 99.0]]
    stats = _new_m1_stats()
    assert _m1_resolve_entry(_buy(), _minutes(rows), 100.5, 100.52, 0.0, stats)[0] == "target"
    assert _m1_resolve_entry(_buy(), _minutes(rows), 100.5, 100.52, 0.05, stats) == ("stop", False)


def test_sell_side_mirrors_the_buy_side() -> None:
    # Sell limit 100.0 on the bid; held side is the ask (bid + 0.02).
    rows = [[99.5, 99.6, 99.4, 99.6], [99.6, 100.05, 99.6, 100.0], [100.0, 100.0, 98.9, 99.0],
            [99.0, 101.2, 99.0, 101.0]]
    assert _m1_resolve_entry(_sell(), _minutes(rows), 99.5, 99.52, 0.0, _new_m1_stats()) == ("target", False)


def test_missing_minutes_keep_the_15m_rule() -> None:
    pos, stats = _buy(), _new_m1_stats()
    assert _m1_resolve_entry(pos, None, 100.5, 100.52, 0.0, stats) == ("fallback", False)
    assert pos.stopped_on_entry and stats["entry_bars_no_consistent_m1"] == 1


# --- minute bars for a 15m bar -------------------------------------------------------------------------------


def test_minute_source_only_uses_complete_matching_minutes() -> None:
    times, bid, ask = _series(count=4)
    m_t, m_b, m_a = _m1_for(times, bid, ask)
    source = _M1BarSource(times, bid, ask, 15, m_t, m_b, m_a)
    rows = source.rows(1)
    assert rows is not None and rows[0].shape == (15, 4)
    gap = np.ones(m_t.shape[0], dtype=bool)
    gap[20] = False  # one minute of bar 1 missing
    source = _M1BarSource(times, bid, ask, 15, m_t[gap], m_b[gap], m_a[gap])
    assert source.rows(1) is None and source.rows(0) is not None
    wrong = m_b.copy()
    wrong[17, 1] += 1.0  # a minute high above the 15m high
    assert _M1BarSource(times, bid, ask, 15, m_t, wrong, m_a).rows(1) is None


# --- later bars that hold both the stop and the target -------------------------------------------------------


def test_later_bar_with_both_levels_follows_minute_order() -> None:
    target_first = _minutes([[100.0, 101.1, 99.9, 101.0], [101.0, 101.0, 98.9, 99.0]])
    stop_first = _minutes([[100.0, 100.1, 98.9, 99.0], [99.0, 101.1, 99.0, 101.0]])
    both = _minutes([[100.0, 101.1, 98.9, 100.0]])
    assert _m1_exit_order(_buy(), target_first) == ("target", 101.0, False)
    assert _m1_exit_order(_buy(), stop_first) == ("stop", 99.0, False)
    assert _m1_exit_order(_buy(), both) == ("stop", 99.0, True)


def test_exit_on_bar_uses_minutes_only_when_the_bar_is_ambiguous() -> None:
    bar_b = np.array([100.0, 101.1, 98.9, 99.0])
    bar_a = bar_b + 0.02
    stats = _new_m1_stats()
    plain = _exit_on_bar(_buy(), bar_b, bar_a)
    assert plain is not None and plain[1]["reason"] == "stop"
    m1 = _exit_on_bar(_buy(), bar_b, bar_a, minutes=_minutes([[100.0, 101.1, 99.9, 101.0],
                                                              [101.0, 101.0, 98.9, 99.0]]), m1_stats=stats)
    assert m1 is not None and m1[1]["reason"] == "target" and m1[1]["resolution"] == "m1_minute_order"
    assert stats["exit_resolved"] == 1 and stats["exit_target_first"] == 1
    kept = _exit_on_bar(_buy(), bar_b, bar_a, minutes=None, m1_stats=stats)
    assert kept is not None and kept[1]["reason"] == "stop" and stats["exit_bars_kept_15m_rule"] == 1


# --- the engine with intrabar="m1" ---------------------------------------------------------------------------


def _entry_bar_fixture():
    """Bar I opens at 350, its low (341.98) is far below the buy fill (about 348.0) and its stop (fill - 0.14)."""

    times, bid, ask = _series()
    bid[I, 2] -= 8.0
    ask[I, 2] -= 8.0
    return times, bid, ask


def test_engine_m1_turns_an_entry_bar_stop_into_a_target_only_when_minutes_say_so() -> None:
    times, bid, ask = _entry_bar_fixture()
    kw = _kw(entry_bar_breach="stop_out")
    off = run_bidask_backtest(times, bid, ask, **kw)
    first = off["trade_list"][0]  # type: ignore[index]
    assert first["reason"] == "entry_bar_stop"
    entry, target = float(first["entry"]), float(first["entry"]) + float(first["target_distance"])
    o, h, low, c = (float(x) for x in bid[I])
    assert target < h  # the target is inside the bar's range
    dip = entry - 0.06  # bid low that puts the ask (bid + 0.04) through the limit but not the bid on the stop
    target_first = np.array([[o, h, o, h], [h, h, dip, dip], [dip, target + 0.1, dip, target + 0.1],
                             [target + 0.1, target + 0.1, low, low]] + [[low, c, low, c]] + [[c, c, c, c]] * 10)
    stop_first = np.array([[o, h, o, h], [h, h, dip, dip], [dip, target - 0.5, dip, target - 0.5],
                           [target - 0.5, target - 0.5, low, low]] + [[low, c, low, c]] + [[c, c, c, c]] * 10)
    for minutes, reason in ((target_first, "target"), (stop_first, "entry_bar_stop")):
        m1 = _m1_for(times, bid, ask, {I: minutes})
        result = run_bidask_backtest(times, bid, ask, intrabar="m1", m1_bars=m1, **kw)
        trade = result["trade_list"][0]  # type: ignore[index]
        assert trade["reason"] == reason and trade["exit_index"] == I
        assert trade["resolution"] == "m1_entry_bar"
        info = result["intrabar"]
        assert isinstance(info, dict) and info["entry_bars_resolved"] >= 1
    # Without minutes for the entry bar the 15m rule stays and the result equals the off run.
    times_m, bid_m, ask_m = _m1_for(times, bid, ask)
    keep = (times_m < times[I]) | (times_m >= times[I] + 900)
    kept = run_bidask_backtest(times, bid, ask, intrabar="m1", m1_bars=(times_m[keep], bid_m[keep], ask_m[keep]),
                               **kw)
    assert kept["trade_list"] == off["trade_list"]
    info = kept["intrabar"]
    assert isinstance(info, dict) and info["entry_bars_no_consistent_m1"] >= 1
