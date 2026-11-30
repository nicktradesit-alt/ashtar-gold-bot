"""Near-touch tolerance, second position, same-bar re-entry, relaxed EMA modes, and the
missed-setup recorder / hypothetical simulator. Prices are fixtures, not XAUUSD."""
from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal

import numpy as np
import pytest

from ashtar_bot.historical_backtest import (
    WIDTH,
    _buy_fill,
    _sell_fill,
    dukascopy_assumption,
    ema_confluence,
    hypothetical_trade,
    run_bidask_backtest,
)
from ashtar_bot.indicators import atr_nz, gaussian_weights, nw_bands
from ashtar_bot.models import KERNEL_LENGTH

I = 3000


def _series(count: int = 3600, slope: float = 0.05):
    start = datetime(2023, 12, 15, tzinfo=UTC)
    times = int(start.timestamp()) + np.arange(count, dtype=np.int64) * 900
    close = 200.0 + np.arange(count, dtype=np.float64) * slope
    bid = np.column_stack((close, close + 0.02, close - 0.02, close))
    return times, bid, bid + 0.04


def _kw(**extra):
    base = dict(
        mode="none", costs=dukascopy_assumption(), bar_minutes=15, starting_balance=Decimal("2000"),
        band_mult=3.0, counter_trend="skip", ema_mode="none", ema_source="entry", soft_throttle=False,
        risk_fraction=Decimal("0.025"), halt_fraction=Decimal("0.25"), near_touch_atr=0.0,
        entry_bar_breach="skip",  # these fixtures predate the stop_out default
    )
    base.update(extra)
    return base


def _held_fixture(second: bool):
    """Buy touch at I, then flat bars just above the fill so the position stays open for 39 bars."""
    times, bid, ask = _series()
    ask[I, 2] -= 8.0
    fill = run_bidask_backtest(times, bid, ask, **_kw())["trade_list"][0]["entry"]
    times, bid, ask = _series()
    ask[I, 2] -= 8.0
    for j in range(I + 1, I + 40):
        level = fill + 0.2
        bid[j] = [level, level + 0.1, level - 0.02, level]
        ask[j] = bid[j] + 0.04
    if second:
        ask[I + 4, 2] -= 8.0
    return times, bid, ask, fill


def test_buy_and_sell_fill_tolerance_widens_the_touch_and_zero_is_exact() -> None:
    times, bid, ask = _series()
    mid_c = (bid[:, 3] + ask[:, 3]) / 2.0
    mid_h = (bid[:, 1] + ask[:, 1]) / 2.0
    mid_l = (bid[:, 2] + ask[:, 2]) / 2.0
    residual = np.abs(mid_c - nw_bands(mid_c, 8.0, 3.0).estimate)
    atr_prev = float(atr_nz(mid_h, mid_l, mid_c, 14)[I - 1])
    prior = float(residual[I - WIDTH : I].sum())
    weights = gaussian_weights(8.0, KERNEL_LENGTH)
    den = float(weights.sum())
    history = mid_c[:I]
    open_ = float(ask[I, 0])

    def depth_for(near: float) -> float:
        for depth in np.arange(0.0, 3.0, 0.001):
            bar = np.array([open_, open_ + 0.02, open_ - depth, open_])
            if _buy_fill(history, bar, weights, den, prior, 3.0, near) is not None:
                return float(depth)
        raise AssertionError("no touch")

    exact = depth_for(0.0)
    near = 0.3 * atr_prev
    assert near > 0 and depth_for(near) < exact - near / 4
    # A bar that misses the exact band by half the tolerance fills only with the tolerance, at band + near.
    bar = np.array([open_, open_ + 0.02, open_ - (exact - near / 2), open_])
    assert _buy_fill(history, bar, weights, den, prior, 3.0, 0.0) is None
    fill = _buy_fill(history, bar, weights, den, prior, 3.0, near)
    assert fill is not None and float(bar[2]) <= fill <= open_
    # Sell side mirrors it.
    bid_open = float(bid[I, 0])
    sell_exact = next(
        float(d) for d in np.arange(0.0, 3.0, 0.001)
        if _sell_fill(history, np.array([bid_open, bid_open + d, bid_open - 0.02, bid_open]), weights, den, prior, 3.0)
        is not None
    )
    sell_bar = np.array([bid_open, bid_open + (sell_exact - near / 2), bid_open - 0.02, bid_open])
    assert _sell_fill(history, sell_bar, weights, den, prior, 3.0, 0.0) is None
    sell = _sell_fill(history, sell_bar, weights, den, prior, 3.0, near)
    assert sell is not None and bid_open <= sell <= float(sell_bar[1])


def test_engine_near_touch_takes_a_near_miss_the_exact_rule_skips() -> None:
    times, bid, ask = _series()
    mid_c = (bid[:, 3] + ask[:, 3]) / 2.0
    mid_h = (bid[:, 1] + ask[:, 1]) / 2.0
    mid_l = (bid[:, 2] + ask[:, 2]) / 2.0
    residual = np.abs(mid_c - nw_bands(mid_c, 8.0, 3.0).estimate)
    atr_prev = float(atr_nz(mid_h, mid_l, mid_c, 14)[I - 1])
    prior = float(residual[I - WIDTH : I].sum())
    weights = gaussian_weights(8.0, KERNEL_LENGTH)
    den = float(weights.sum())
    open_ = float(ask[I, 0])
    exact = next(
        float(d) for d in np.arange(0.0, 3.0, 0.001)
        if _buy_fill(mid_c[:I], np.array([open_, open_ + 0.02, open_ - d, open_]), weights, den, prior, 3.0) is not None
    )
    near = 0.3 * atr_prev
    ask[I, 2] = open_ - (exact - near / 2)
    assert run_bidask_backtest(times, bid, ask, **_kw())["trades"] == 0
    hit = run_bidask_backtest(times, bid, ask, **_kw(near_touch_atr=0.3))
    assert hit["trades"] == 1 and hit["trade_list"][0]["side"] == "buy"
    assert hit["near_touch_atr"] == 0.3


def test_second_position_only_when_enabled_same_side_and_scaled_risk() -> None:
    times, bid, ask, _fill = _held_fixture(second=False)
    one = run_bidask_backtest(times, bid, ask, **_kw(), max_positions=1)
    assert [t["entry_index"] for t in one["trade_list"] if I < t["entry_index"] <= I + 39] == []
    two = run_bidask_backtest(times, bid, ask, **_kw(), max_positions=2)
    extra = [t for t in two["trade_list"] if I < t["entry_index"] <= I + 39]
    assert extra and all(t["side"] == "buy" for t in extra)
    half = run_bidask_backtest(times, bid, ask, **_kw(), max_positions=2, second_position_risk_scale=Decimal("0.5"))
    extra_half = [t for t in half["trade_list"] if I < t["entry_index"] <= I + 39]
    assert extra_half and extra_half[0]["lots"] < 0.75 * extra[0]["lots"]
    assert two["max_positions"] == 2


def test_same_bar_reentry_is_off_by_default_and_enters_on_the_closing_bar_when_on() -> None:
    times, bid, ask, _fill = _held_fixture(second=False)
    off = run_bidask_backtest(times, bid, ask, **_kw(), record_missed=True)
    closing = [m for m in off["missed_setups"] if m["kind"] == "same_bar_after_close" and m["filters_pass"]]
    assert closing, "touch on the bar a position closed should be recorded"
    index = int(closing[0]["index"])
    assert index not in [t["entry_index"] for t in off["trade_list"]]
    on = run_bidask_backtest(times, bid, ask, **_kw(), same_bar_reentry=True)
    assert index in [t["entry_index"] for t in on["trade_list"]]
    assert on["same_bar_reentry"] is True


def test_record_missed_does_not_change_trading_and_labels_open_position_touches() -> None:
    times, bid, ask, _fill = _held_fixture(second=True)
    quiet = run_bidask_backtest(times, bid, ask, **_kw())
    loud = run_bidask_backtest(times, bid, ask, **_kw(), record_missed=True)
    for key in ("trades", "net_pnl", "max_drawdown", "wins", "halted"):
        assert quiet[key] == loud[key]
    assert quiet["missed_setups"] == [] and quiet["entry_diag"] == {}
    kinds = {m["kind"] for m in loud["missed_setups"]}
    assert "open_position" in kinds
    assert I in loud["entry_diag"] and "closed_beyond_band" in loud["entry_diag"][I]


def test_hypothetical_trade_reproduces_a_real_trade_exactly() -> None:
    times, bid, ask, _fill = _held_fixture(second=False)
    result = run_bidask_backtest(times, bid, ask, **_kw(), max_positions=1)
    real = result["trade_list"][0]
    setup = {
        "index": real["entry_index"], "side": real["side"], "fill": real["entry"],
        "atr": real["stop_distance"] / 2.0, "equity": 2000.0, "completed": 0,
        "risk": 0.025, "is_counter": False,
    }
    sim = hypothetical_trade(setup, times, bid, ask, dukascopy_assumption())
    assert sim is not None
    assert sim["exit_index"] == real["exit_index"]
    assert sim["pnl"] == pytest.approx(real["pnl"])
    assert sim["r"] > 0
    # A setup the engine would refuse (stop so wide the minimum lot risks too much) returns None,
    # unless the diagnostic explicitly forces the minimum lot.
    wide = dict(setup, atr=500.0)
    assert hypothetical_trade(wide, times, bid, ask, dukascopy_assumption()) is None
    forced = hypothetical_trade(wide, times, bid, ask, dukascopy_assumption(), force_min_lot=True)
    assert forced is not None and forced["lots"] == pytest.approx(0.01)


def test_relaxed_ema_modes() -> None:
    e = lambda *v: np.array(v, dtype=float)  # noqa: E731
    assert ema_confluence("buy", 100.0, "E4", e(105, 104, 106, 90), 1.0, False)  # 25>50 only
    assert not ema_confluence("buy", 100.0, "E2", e(105, 104, 106, 90), 1.0, False)
    assert not ema_confluence("sell", 100.0, "E4", e(105, 104, 106, 90), 1.0, False)
    assert ema_confluence("sell", 100.0, "E4", e(103, 104, 106, 90), 1.0, False)
    assert not ema_confluence("buy", 100.0, "E4", e(np.nan, 104, 106, 90), 1.0, False)
    # E2ct: trend-agreeing touches always pass, counter-trend must satisfy the full E2 stack.
    assert ema_confluence("buy", 100.0, "E2ct", e(100, 101, 102, 103), 1.0, False)
    assert not ema_confluence("buy", 100.0, "E2ct", e(100, 101, 102, 103), 1.0, True)
    assert ema_confluence("buy", 100.0, "E2ct", e(105, 104, 103, 100), 1.0, True)


def test_new_option_validation() -> None:
    times, bid, ask = _series(800)
    for bad in ({"near_touch_atr": -0.1}, {"near_touch_atr": 3.0}, {"max_positions": 0}, {"max_positions": 4},
                {"second_position_risk_scale": Decimal("0")}, {"ema_mode": "E9"}):
        with pytest.raises(ValueError):
            run_bidask_backtest(times, bid, ask, costs=dukascopy_assumption(), **bad)
