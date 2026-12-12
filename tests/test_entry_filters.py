"""Causal entry filters (prior-range, ATR spike, cooldown, gap, release blackout) and the release schedule.
Prices are fixtures, not XAUUSD."""
from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal

import numpy as np
import pytest
from tests.test_missed_trade_options import I, _kw, _series

from ashtar_bot.historical_backtest import _entry_block, _strong_setup, run_bidask_backtest
from ashtar_bot.releases import ALL_KINDS, HIGH_IMPACT, load_release_times


def _block(**extra):
    n = 400
    times = 1_700_000_000 + np.arange(n, dtype=np.int64) * 900
    mid_h = np.full(n, 101.0)
    mid_l = np.full(n, 100.0)
    atr = np.full(n, 1.0)
    args = dict(
        times=times, mid_h=mid_h, mid_l=mid_l, atr=atr, bar_minutes=15, max_prior_range_atr=0.0, max_atr_spike=0.0,
        cooldown_range_atr=0.0, cooldown_bars=0, skip_after_gap_bars=0, release_times=(), before_minutes=0,
        after_minutes=0,
    )
    args.update(extra)
    return args


def test_all_filters_off_blocks_nothing() -> None:
    assert not _entry_block(**_block()).any()


def test_prior_range_filter_blocks_the_bar_after_a_big_bar_only() -> None:
    args = _block(max_prior_range_atr=2.0)
    args["mid_h"][200] = 104.0  # range 4 vs ATR 1
    block = _entry_block(**args)
    assert block[201] and block.sum() == 1  # the next bar, never the big bar itself (no look-ahead)


def test_atr_spike_filter_uses_the_previous_bar_atr_against_its_96_bar_average() -> None:
    args = _block(max_atr_spike=1.5)
    args["atr"][250:255] = 3.0
    block = _entry_block(**args)
    assert block[251] and not block[250] and not block[100]


def test_cooldown_skips_k_bars_after_a_big_candle() -> None:
    args = _block(cooldown_range_atr=2.5, cooldown_bars=3)
    args["mid_h"][100] = 105.0
    block = _entry_block(**args)
    assert list(np.flatnonzero(block)) == [101, 102, 103]
    with pytest.raises(ValueError):
        run_bidask_backtest(*_series(900), costs=_kw()["costs"], cooldown_bars=2)


def test_gap_filter_skips_bars_after_a_session_gap() -> None:
    args = _block(skip_after_gap_bars=2)
    args["times"][150:] += 3 * 3600  # a three hour hole before bar 150
    assert list(np.flatnonzero(_entry_block(**args))) == [150, 151]


def test_release_blackout_covers_the_window_and_bars_overlapping_it() -> None:
    args = _block()
    release = int(args["times"][200]) + 300  # five minutes into bar 200
    base = dict(args, release_times=(release,))
    assert list(np.flatnonzero(_entry_block(**base))) == [200]  # the bar that contains the release
    wide = _entry_block(**dict(base, before_minutes=30, after_minutes=60))
    assert wide[198] and wide[200] and wide[204] and not wide[196] and not wide[205]


def test_release_blackout_in_the_engine_blocks_the_touch_and_stays_off_by_default() -> None:
    times, bid, ask = _series()
    ask[I, 2] -= 8.0
    free = run_bidask_backtest(times, bid, ask, **_kw())
    assert any(t["entry_index"] == I for t in free["trade_list"])
    blocked = run_bidask_backtest(times, bid, ask, **_kw(), release_times=(int(times[I]),))
    assert all(t["entry_index"] != I for t in blocked["trade_list"])
    assert blocked["entry_filters"]["blocked_bars"] >= 1 and free["entry_filters"]["blocked_bars"] == 0


def test_prior_range_filter_in_the_engine() -> None:
    times, bid, ask = _series()
    ask[I, 2] -= 8.0
    bid[I - 1, 1] += 6.0
    ask[I - 1, 1] += 6.0
    assert any(t["entry_index"] == I for t in run_bidask_backtest(times, bid, ask, **_kw())["trade_list"])
    filtered = run_bidask_backtest(times, bid, ask, **_kw(), max_prior_range_atr=2.0)
    assert all(t["entry_index"] != I for t in filtered["trade_list"])


def test_release_schedule_is_utc_dst_aware_and_complete() -> None:
    def stamp(text: str) -> int:
        return int(datetime.fromisoformat(text).replace(tzinfo=UTC).timestamp())

    every = load_release_times()
    assert every == tuple(sorted(set(every)))
    high = load_release_times(HIGH_IMPACT)
    assert len(high) < len(every)
    assert stamp("2026-07-14T12:30:00") in high  # CPI 08:30 EDT
    assert stamp("2026-01-13T13:30:00") in high  # CPI 08:30 EST
    assert stamp("2026-06-17T18:00:00") in high  # FOMC statement 14:00 EDT
    assert stamp("2025-12-10T19:00:00") in high  # FOMC statement 14:00 EST
    assert stamp("2027-01-13T13:30:00") in high  # CPI Dec 2026, BLS 2027 schedule
    assert stamp("2027-06-09T18:00:00") in high  # FOMC 14:00 EDT, Fed 2027 calendar
    assert stamp("2028-01-01T00:00:00") > every[-1]  # file ends in 2027
    assert load_release_times(("FOMC",)).__len__() == 17
    with pytest.raises(ValueError):
        load_release_times(("GDP",))
    assert set(HIGH_IMPACT) < set(ALL_KINDS)


def test_strong_setup_needs_full_stack_and_a_touch_of_the_1h_band_on_the_trade_side() -> None:
    band = (100.0, 110.0)
    assert _strong_setup("buy", 100.2, 0.3, 1, band)  # within near-touch of the lower band, bullish stack
    assert not _strong_setup("buy", 100.5, 0.3, 1, band)  # not at the band
    assert not _strong_setup("buy", 100.0, 0.3, 0, band)  # stack not aligned
    assert not _strong_setup("buy", 100.0, 0.3, -1, band)  # stack opposite
    assert _strong_setup("sell", 109.8, 0.3, -1, band)
    assert not _strong_setup("sell", 109.8, 0.3, 1, band)
    assert not _strong_setup("buy", 100.0, 0.3, 1, (float("nan"), 110.0))


def test_strong_setup_bonus_is_off_by_default_and_validated() -> None:
    times, bid, ask = _series()
    ask[I, 2] -= 8.0
    off = run_bidask_backtest(times, bid, ask, **_kw())
    zero = run_bidask_backtest(times, bid, ask, **_kw(), strong_setup_risk_bonus=Decimal("0"))
    assert [t["pnl"] for t in off["trade_list"]] == [t["pnl"] for t in zero["trade_list"]]
    assert off["strong_setup_trades"] == 0 and not any(t["strong_setup"] for t in off["trade_list"])
    with pytest.raises(ValueError):
        run_bidask_backtest(times, bid, ask, **_kw(), strong_setup_risk_bonus=Decimal("-0.01"))
    with pytest.raises(ValueError):
        run_bidask_backtest(times, bid, ask, **_kw(), strong_setup_risk_bonus=Decimal("0.05"))
    bonus = run_bidask_backtest(times, bid, ask, **_kw(), strong_setup_risk_bonus=Decimal("0.01"))
    assert bonus["strong_setup_risk_bonus"] == 0.01
    # trades that are not flagged strong are sized exactly as without the bonus
    first = {t["entry_index"]: t for t in off["trade_list"]}
    for trade in bonus["trade_list"]:
        if not trade["strong_setup"] and trade["entry_index"] in first:
            assert trade["lots"] == first[trade["entry_index"]]["lots"]
            break


def test_release_skip_is_on_by_default_and_can_be_pinned_off() -> None:
    import inspect

    params = inspect.signature(run_bidask_backtest).parameters
    assert params["release_times"].default is None  # None = load the public schedule
    assert params["release_before_minutes"].default == 0 and params["release_after_minutes"].default == 15
    from ashtar_bot.historical_backtest import LEGACY_SNAPSHOT_OPTIONS

    assert LEGACY_SNAPSHOT_OPTIONS["release_times"] == ()


def test_default_release_skip_uses_the_schedule_and_blocks_only_release_bars() -> None:
    schedule = load_release_times()
    times = np.arange(schedule[10] - 3600, schedule[10] + 7200, 900, dtype=np.int64)
    bid = np.column_stack([np.full(times.shape[0], 2000.0 + k) for k in (0, 0.5, -0.5, 0)])
    default = run_bidask_backtest(times, bid, bid + 0.1, **_kw(near_touch_atr=0.15))
    off = run_bidask_backtest(times, bid, bid + 0.1, **_kw(near_touch_atr=0.15), release_times=())
    assert default["entry_filters"]["release_events"] == len(schedule)
    assert off["entry_filters"]["release_events"] == 0
    # bar containing the release plus the following 15 minutes: 2 bars of 15m
    assert default["entry_filters"]["blocked_bars"] == 2 and off["entry_filters"]["blocked_bars"] == 0


def test_default_release_skip_never_changes_runs_outside_the_schedule() -> None:
    times, bid, ask = _series()  # fixtures are from Dec 2023, outside the Nov 2025 - Nov 2026 schedule
    ask[I, 2] -= 8.0
    pinned_off = run_bidask_backtest(times, bid, ask, **_kw(), release_times=())
    default = run_bidask_backtest(times, bid, ask, **_kw())
    assert [t["pnl"] for t in default["trade_list"]] == [t["pnl"] for t in pinned_off["trade_list"]]
    assert default["entry_filters"]["blocked_bars"] == 0
