"""2h HyperTrend bias, NY-open flow windows, risk progression, and regime helpers.

Prices here are fixtures, not XAUUSD.
"""
from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

import numpy as np
import pytest

from ashtar_bot.historical_backtest import (
    _progressed_risk,
    _select_htf_mode,
    dukascopy_assumption,
    run_bidask_backtest,
)
from ashtar_bot.htf import aggregate_closed
from ashtar_bot.historical_backtest import _mid_candles


NY = ZoneInfo("America/New_York")


def _series(start: datetime, count: int, minutes: int = 15, slope: float = 0.05) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    times = int(start.timestamp()) + np.arange(count, dtype=np.int64) * minutes * 60
    close = 200.0 + np.arange(count, dtype=np.float64) * slope
    bid = np.column_stack((close, close + 0.02, close - 0.02, close))
    ask = bid + 0.04
    return times, bid, ask


def _touch_buy(ask: np.ndarray, index: int, depth: float = 8.0) -> None:
    ask[index, 2] -= depth


def _index_at(times: np.ndarray, moment: datetime) -> int:
    stamp = int(moment.timestamp())
    matches = np.where(times == stamp)[0]
    assert matches.size == 1, moment
    return int(matches[0])


def _legacy_none(**extra):
    return dict(
        mode="none",
        costs=dukascopy_assumption(),
        bar_minutes=15,
        starting_balance=Decimal("2000"),
        band_mult=3.0,
        counter_trend="skip",
        ema_mode="none",
        ema_source="entry",
        soft_throttle=False,
        risk_fraction=Decimal("0.025"),
        halt_fraction=Decimal("0.25"),
        near_touch_atr=0.0,
        **extra,
    )


def test_aggregate_closed_builds_complete_2h_bars_and_drops_incomplete() -> None:
    start = datetime(2024, 1, 2, tzinfo=UTC)
    times, bid, ask = _series(start, 16, minutes=15)
    candles = _mid_candles(times, bid, ask)
    complete = aggregate_closed(candles, 120, 15)
    assert len(complete) == 2
    assert (complete[0].close_time - complete[0].open_time).total_seconds() == 7200
    assert complete[0].open == candles[0].open and complete[0].close == candles[7].close
    assert complete[1].open == candles[8].open and complete[1].close == candles[15].close
    assert len(aggregate_closed(candles[:-1], 120, 15)) == 1


def test_progressed_risk_rules() -> None:
    base = Decimal("0.035")
    step = Decimal("0.01")
    cap = Decimal("0.065")
    def trades(*pnls):
        return [{"pnl": value} for value in pnls]

    assert _progressed_risk(base, [], 2000.0, "off", step, cap) == base
    assert _progressed_risk(base, trades(-10, -10, -10), 2000.0, "add_after_loss", step, cap) == Decimal("0.065")
    assert _progressed_risk(base, trades(-10, 10), 2000.0, "add_after_loss", step, cap) == base
    assert _progressed_risk(base, trades(10, 10, 10), 2000.0, "add_after_win", step, cap) == Decimal("0.065")
    assert _progressed_risk(base, trades(10, -10), 2000.0, "add_after_win", step, cap) == base
    assert _progressed_risk(base, trades(-10, -10), 2000.0, "half_after_2_losses", step, cap) == base / 2
    assert _progressed_risk(base, trades(-10, -10, 10), 2000.0, "half_after_2_losses", step, cap) == base
    # 20 rising closed-trade equities stay above the average, then a drop below it.
    climb = trades(*([5.0] * 19 + [-80.0]))
    assert _progressed_risk(base, climb, 2000.0, "equity_ma20", step, cap) == base / 2
    assert _progressed_risk(base, trades(*([5.0] * 20)), 2000.0, "equity_ma20", step, cap) == base


def test_select_htf_mode() -> None:
    assert _select_htf_mode("1h+4h", "fixed", 1, -1, 1, True, 1) == "1h+4h"
    assert _select_htf_mode("1h+4h", "vol", 1, 1, 1, True, 1) == "1h+2h"
    assert _select_htf_mode("1h+4h", "vol", 1, 1, 1, False, 1) == "1h+4h"
    assert _select_htf_mode("1h+4h", "agree", 1, 1, -1, False, 1) == "1h+2h"
    assert _select_htf_mode("1h+4h", "agree", 1, -1, -1, False, 1) == "1h+4h"
    assert _select_htf_mode("1h+4h", "ema_stack", 1, 1, -1, False, 1) == "1h+2h"
    assert _select_htf_mode("1h+4h", "ema_stack", 1, -1, 1, False, 1) == "1h+4h"


def test_skip_ny_open_windows_are_dst_aware() -> None:
    start = datetime(2023, 12, 15, tzinfo=UTC)  # EST, UTC-5; long enough for band warmup
    times, bid, ask = _series(start, 3200)
    # 9:30 ET = 14:30 UTC; 10:00 ET = 15:00 UTC
    winter_930 = datetime(2024, 1, 10, 14, 30, tzinfo=UTC)
    winter_1000 = datetime(2024, 1, 10, 15, 0, tzinfo=UTC)
    assert winter_930.astimezone(NY).hour == 9 and winter_930.astimezone(NY).minute == 30
    i930 = _index_at(times, winter_930)
    i1000 = _index_at(times, winter_1000)
    _touch_buy(ask, i930)
    opened = run_bidask_backtest(times, bid, ask, **_legacy_none())
    skipped = run_bidask_backtest(times, bid, ask, **_legacy_none(ny_open_mode="skip_930_1000"))
    assert opened["trades"] == 1 and skipped["trades"] == 0
    assert int(skipped["skipped_session"]) >= 1

    times, bid, ask = _series(start, 3200)
    _touch_buy(ask, i1000)
    at_open = run_bidask_backtest(times, bid, ask, **_legacy_none(ny_open_mode="skip_930_1000"))
    assert at_open["trades"] == 1

    # Summer 9:30 EDT = 13:30 UTC
    summer_start = datetime(2024, 5, 1, tzinfo=UTC)
    times, bid, ask = _series(summer_start, 4500)
    summer_930 = datetime(2024, 6, 11, 13, 30, tzinfo=UTC)
    assert summer_930.astimezone(NY).hour == 9 and summer_930.astimezone(NY).minute == 30
    _touch_buy(ask, _index_at(times, summer_930))
    summer = run_bidask_backtest(times, bid, ask, **_legacy_none(ny_open_mode="skip_930_1000"))
    assert summer["trades"] == 0 and int(summer["skipped_session"]) >= 1


def test_flow_open15_follows_the_closed_930_bar_and_skips_the_forming_bar() -> None:
    start = datetime(2023, 12, 15, tzinfo=UTC)
    times, bid, ask = _series(start, 3200, slope=0.05)
    bar_930 = datetime(2024, 1, 10, 14, 30, tzinfo=UTC)
    bar_945 = datetime(2024, 1, 10, 14, 45, tzinfo=UTC)
    i930 = _index_at(times, bar_930)
    i945 = _index_at(times, bar_945)
    _touch_buy(ask, i930)
    during = run_bidask_backtest(times, bid, ask, **_legacy_none(ny_open_mode="flow_open15"))
    assert during["trades"] == 0
    assert int(during["skipped_flow"]) >= 1

    times, bid, ask = _series(start, 3200, slope=0.05)
    bid[i930, 0] -= 1.0; ask[i930, 0] -= 1.0
    # After the 9:30 bar closes up, a buy at 9:45 agrees with the opening move.
    _touch_buy(ask, i945)
    agree = run_bidask_backtest(times, bid, ask, **_legacy_none(ny_open_mode="flow_open15"))
    assert agree["trades"] == 1 and agree["trade_list"][0]["side"] == "buy"

    times, bid, ask = _series(start, 3200, slope=0.05)
    bid[i930, 0] -= 1.0; ask[i930, 0] -= 1.0
    bid[i945, 1] += 8.0  # sell touch against the up opening bar
    fade = run_bidask_backtest(times, bid, ask, **_legacy_none(ny_open_mode="flow_open15"))
    assert fade["trades"] == 0
    assert int(fade["skipped_flow"]) >= 1


def test_skip_800_1000_blocks_the_8am_hour() -> None:
    start = datetime(2023, 12, 15, tzinfo=UTC)
    times, bid, ask = _series(start, 3200)
    at_8 = datetime(2024, 1, 10, 13, 15, tzinfo=UTC)  # 8:15 ET
    assert at_8.astimezone(NY).hour == 8
    _touch_buy(ask, _index_at(times, at_8))
    blocked = run_bidask_backtest(times, bid, ask, **_legacy_none(ny_open_mode="skip_800_1000"))
    legacy = run_bidask_backtest(times, bid, ask, **_legacy_none(skip_ny_open=True))
    assert blocked["trades"] == 0 and legacy["trades"] == 0


def test_bad_adaptive_options_raise() -> None:
    times, bid, ask = _series(datetime(2024, 1, 2, tzinfo=UTC), 600)
    for bad in (
        {"ny_open_mode": "lunch"},
        {"htf_select": "random"},
        {"regime_mode": "magic"},
        {"risk_progress": "martingale_forever"},
    ):
        with pytest.raises(ValueError):
            run_bidask_backtest(times, bid, ask, costs=dukascopy_assumption(), **bad)
