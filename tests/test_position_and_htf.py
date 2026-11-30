from __future__ import annotations

from datetime import timedelta

from tests.test_reference_sim import candle

from ashtar_bot.htf import DEFAULT_HTF_MODE, aggregate_closed, direction_as_of, direction_series, entry_agrees
from ashtar_bot.position_policy import apply_position_policy
from ashtar_bot.touch import Touch


def test_trailing_halt_uses_the_peak_and_the_stop_must_fit_the_day() -> None:
    from decimal import Decimal

    from ashtar_bot.risk_profile import entries_allowed, stop_fits_daily_allowance

    assert entries_allowed(equity=Decimal("150"), baseline=Decimal("100"), peak=Decimal("200")) == (
        False,
        "trailing_drawdown_halt",
    )
    assert entries_allowed(equity=Decimal("160"), baseline=Decimal("100"), peak=Decimal("200"))[0] is True
    assert stop_fits_daily_allowance(Decimal("100"), Decimal("-50"), Decimal("140")) is False
    assert stop_fits_daily_allowance(Decimal("80"), Decimal("-50"), Decimal("140")) is True


def test_daily_cap_reacts_after_the_loss_is_on_the_book() -> None:
    from decimal import Decimal

    from ashtar_bot.risk_profile import RISK_FRACTION, entries_allowed

    assert RISK_FRACTION == Decimal("0.025")
    allowed, reason = entries_allowed(
        equity=Decimal("2000"), baseline=Decimal("2000"), daily_pnl=Decimal("0"), daily_cap=Decimal("60")
    )
    assert allowed is True and reason == "allowed"
    blocked, why = entries_allowed(
        equity=Decimal("1939"), baseline=Decimal("2000"), daily_pnl=Decimal("-61"), daily_cap=Decimal("60")
    )
    assert blocked is False and why == "daily_loss_cap"


def test_default_risk_control_is_the_trailing_halt_with_a_ten_percent_day() -> None:
    import inspect
    from decimal import Decimal

    from ashtar_bot.historical_backtest import run_bidask_backtest
    from ashtar_bot.research_report import build_research_report
    from ashtar_bot.risk_profile import DRAWDOWN_CUTOFF_FRACTION, RISK_FRACTION
    from ashtar_bot.synthetic import synthetic_candles

    from ashtar_bot.historical_backtest import (
        DEFAULT_BACKTEST_HALT_FRACTION,
        DEFAULT_BACKTEST_RISK_FRACTION,
        DEFAULT_SOFT_THROTTLE,
    )

    defaults = inspect.signature(run_bidask_backtest).parameters
    assert RISK_FRACTION == Decimal("0.025")
    assert DRAWDOWN_CUTOFF_FRACTION == Decimal("0.25")
    assert defaults["risk_fraction"].default == DEFAULT_BACKTEST_RISK_FRACTION == Decimal("0.035")
    assert defaults["trailing_halt"].default is True
    assert defaults["soft_throttle"].default is DEFAULT_SOFT_THROTTLE is True
    assert defaults["halt_fraction"].default == DEFAULT_BACKTEST_HALT_FRACTION == Decimal("0.27")
    assert defaults["daily_cap_fraction"].default == Decimal("0.10")
    assert defaults["precheck_daily_stop"].default is True
    assert defaults["skip_ny_open"].default is False
    report = build_research_report(synthetic_candles(), origin="synthetic", label="fixture")
    text = " ".join(str(item) for item in report["assumptions"])
    assert "Two and a half percent of equity" in text
    assert "25% drop from the equity peak" in text
    assert "Risk stays at 2.5%" in text
    assert "10% of equity" in text


def test_default_filter_requires_both_closed_hours() -> None:
    from ashtar_bot.research_report import build_research_report
    from ashtar_bot.synthetic import synthetic_candles

    assert DEFAULT_HTF_MODE == "1h+4h"
    assert entry_agrees("buy", DEFAULT_HTF_MODE, direction_1h=1, direction_4h=-1) == "blocked_4h"
    assert entry_agrees("buy", DEFAULT_HTF_MODE, direction_1h=1, direction_4h=1) == "agree"
    report = build_research_report(synthetic_candles(), origin="synthetic", label="fixture")
    htf = report["htf"]
    assert isinstance(htf, dict)
    assert htf["mode"] == "1h+4h"
    assert report["entry_timeframe"] == "15m"


def _touch(index: int, kind: str) -> Touch:
    return Touch(index=index, kind=kind, price=100.0, band=100.0)


def _hours(rising_then_drop: bool = False) -> list:
    bars = []
    price = 100.0
    for index in range(24):
        if index < 12:
            close = price + 1.0
        elif rising_then_drop:
            close = price - 5.0
        else:
            close = price + 0.2
        bars.append(candle(index, price, max(price, close) + 0.2, min(price, close) - 0.2, close))
        price = close
    return bars


def test_opposite_touch_does_not_close_and_repeat_does_not_stack() -> None:
    touches = [_touch(0, "buy"), _touch(1, "sell"), _touch(2, "buy")]
    agrees = {0: "agree", 1: "agree", 2: "agree"}
    steps = apply_position_policy(touches, agrees)
    assert [step.disposition for step in steps] == [
        "provisional_entry",
        "ignored_opposite",
        "ignored_repeat",
    ]
    assert [step.side for step in steps] == ["buy", "buy", "buy"]
    assert all(step.order is False for step in steps)


def test_stop_can_exit_and_a_later_touch_can_enter() -> None:
    touches = [_touch(0, "buy"), _touch(2, "sell")]
    steps = apply_position_policy(touches, {0: "agree", 2: "agree"}, exits=[(1, "stop")])
    assert [step.disposition for step in steps] == ["provisional_entry", "exit", "provisional_entry"]
    assert steps[1].kind == "stop"
    assert steps[2].side == "sell"


def test_one_hour_filter_blocks_countertrend_entries() -> None:
    assert entry_agrees("buy", "1h", direction_1h=-1, direction_4h=1) == "blocked_1h"
    assert entry_agrees("sell", "1h", direction_1h=-1, direction_4h=1) == "agree"
    steps = apply_position_policy([_touch(0, "buy")], {0: "blocked_1h"})
    assert steps[0].disposition == "blocked_1h"
    assert steps[0].side is None


def test_one_hour_and_four_hour_mode() -> None:
    assert entry_agrees("buy", "1h+4h", direction_1h=1, direction_4h=-1) == "blocked_4h"
    assert entry_agrees("buy", "1h+4h", direction_1h=1, direction_4h=None) == "missing_htf"
    assert entry_agrees("sell", "1h+4h", direction_1h=-1, direction_4h=-1) == "agree"
    assert entry_agrees("buy", "1h", direction_1h=1, direction_4h=-1) == "agree"
    assert entry_agrees("buy", "1h+2h", 1, 1, direction_2h=1) == "agree"
    assert entry_agrees("buy", "1h+2h", 1, 1, direction_2h=-1) == "blocked_2h"
    assert entry_agrees("buy", "1h+2h", 1, 1, direction_2h=None) == "missing_htf"
    assert entry_agrees("sell", "2h", 1, 1, direction_2h=-1) == "agree"
    assert entry_agrees("buy", "2h", 1, 1, direction_2h=-1) == "blocked_2h"


def test_missing_higher_timeframe_blocks_and_does_not_use_a_forming_bar() -> None:
    assert entry_agrees("buy", "1h", direction_1h=None, direction_4h=1) == "missing_htf"
    short = [candle(i, 100, 101, 99, 100) for i in range(3)]
    assert aggregate_closed(short, 60) == []
    bars = _hours(rising_then_drop=True)
    closed = aggregate_closed(bars, 60)
    assert len(closed) == 2
    directions = direction_series(closed, "hypertrend")
    during_second_hour = closed[1].open_time + timedelta(minutes=30)
    assert during_second_hour < closed[1].close_time
    assert direction_as_of(closed, directions, during_second_hour) == direction_series(closed[:1], "hypertrend")[-1]
    assert direction_as_of(closed, directions, closed[1].open_time) == directions[0]
    assert direction_as_of(closed, directions, closed[0].open_time) is None
