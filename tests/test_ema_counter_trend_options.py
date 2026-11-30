"""Research options on the bid/ask backtest: band multiplier, counter-trend half size,
EMA 25/50/100/250 confluence. Prices here are a fixture, not XAUUSD."""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal

import numpy as np
import pytest

from ashtar_bot.historical_backtest import (
    WIDTH,
    _buy_fill,
    _ema_table,
    LEGACY_SNAPSHOT_OPTIONS,
    dukascopy_assumption,
    ema_confluence,
    run_bidask_backtest,
)
from ashtar_bot.htf import aggregate_closed
from ashtar_bot.historical_backtest import _mid_candles
from ashtar_bot.indicators import ema, gaussian_weights
from ashtar_bot.models import KERNEL_LENGTH


def _fixture(count: int = 3600, slope: float = 0.02) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    start = datetime(2024, 1, 2, tzinfo=UTC)
    times = int(start.timestamp()) + np.arange(count, dtype=np.int64) * 300
    close = 200.0 + np.arange(count, dtype=np.float64) * slope
    bid = np.column_stack((close, close + 0.02, close - 0.02, close))
    ask = bid + 0.04
    return times, bid, ask


def _strip(result: dict) -> dict:
    return {k: v for k, v in result.items() if k not in {"band_mult", "counter_trend_mode", "ema_mode", "ema_source"}}


def test_legacy_options_restore_the_locked_snapshot_rules() -> None:
    times, bid, ask = _fixture()
    ask[2500, 2] -= 3.0
    plain = run_bidask_backtest(times, bid, ask, mode="1h", costs=dukascopy_assumption(), bar_minutes=5, **LEGACY_SNAPSHOT_OPTIONS)
    explicit = run_bidask_backtest(
        times, bid, ask, mode="1h", costs=dukascopy_assumption(), bar_minutes=5,
        band_mult=3.0, counter_trend="skip", ema_mode="none", ema_source="entry", near_touch_atr=0.0,
        entry_bar_breach="skip",
        release_times=(),
        risk_fraction=LEGACY_SNAPSHOT_OPTIONS["risk_fraction"],
        halt_fraction=LEGACY_SNAPSHOT_OPTIONS["halt_fraction"],
        soft_throttle=False,
    )
    assert _strip(plain) == _strip(explicit)
    assert plain["band_mult"] == 3.0 and plain["counter_trend_mode"] == "skip" and plain["ema_mode"] == "none"
    assert plain["skipped_ema"] == 0 and plain["counter_trend_opened"] == 0


def test_recommended_defaults_are_the_winning_setup() -> None:
    from decimal import Decimal
    import inspect
    from ashtar_bot.historical_backtest import (
        DEFAULT_BACKTEST_HALT_FRACTION,
        DEFAULT_BACKTEST_RISK_FRACTION,
        DEFAULT_BAND_MULT,
        DEFAULT_COUNTER_TREND,
        DEFAULT_EMA_MODE,
        DEFAULT_EMA_SOURCE,
        DEFAULT_NEAR_TOUCH_ATR,
        DEFAULT_SOFT_THROTTLE,
    )

    params = inspect.signature(run_bidask_backtest).parameters
    assert params["band_mult"].default == DEFAULT_BAND_MULT == 2.5
    assert params["counter_trend"].default == DEFAULT_COUNTER_TREND == "half"
    assert params["ema_mode"].default == DEFAULT_EMA_MODE == "E4"
    assert params["near_touch_atr"].default == DEFAULT_NEAR_TOUCH_ATR == 0.15
    assert params["ema_source"].default == DEFAULT_EMA_SOURCE == "1h"
    assert params["risk_fraction"].default == DEFAULT_BACKTEST_RISK_FRACTION == Decimal("0.035")
    assert params["halt_fraction"].default == DEFAULT_BACKTEST_HALT_FRACTION == Decimal("0.27")
    assert params["soft_throttle"].default is DEFAULT_SOFT_THROTTLE is True
    assert params["mode"].default == "1h+4h"
    assert params["bar_minutes"].default == 15


def test_counter_trend_touch_is_skipped_by_default_and_half_size_when_enabled() -> None:
    times, bid, ask = _fixture()
    index = 2500
    bid[index, 1] += 3.0  # upper (sell) touch against the rising 1h trend
    kwargs = dict(mode="1h", costs=dukascopy_assumption(), bar_minutes=5, starting_balance=Decimal("2000"), risk_fraction=Decimal("0.025"), ema_mode="none", ema_source="entry", band_mult=3.0, soft_throttle=False, near_touch_atr=0.0)
    skipped = run_bidask_backtest(times, bid, ask, counter_trend="skip", **kwargs)
    assert skipped["trades"] == 0
    assert int(skipped["skipped_filter"]) >= 1
    half = run_bidask_backtest(times, bid, ask, counter_trend="half", **kwargs)
    unfiltered = run_bidask_backtest(times, bid, ask, **{**kwargs, "mode": "none"})
    assert half["trades"] == 1 and half["counter_trend_opened"] == 1
    trade = half["trade_list"][0]
    full = unfiltered["trade_list"][0]
    assert trade["counter_trend"] is True and trade["side"] == "sell" and full["side"] == "sell"
    assert full["counter_trend"] is False
    assert full["lots"] < 50.0  # not capped by max lot
    assert trade["lots"] == pytest.approx(full["lots"] / 2, abs=0.011)
    assert half["orders_sent"] is False


def test_lower_band_multiplier_catches_a_shallower_touch() -> None:
    rng = np.random.default_rng(3)
    history = 100.0 + np.cumsum(rng.normal(0, 0.2, 600))
    weights = gaussian_weights(8.0, KERNEL_LENGTH)
    denominator = float(weights.sum())
    estimate_hist = np.array(
        [np.dot(history[i - KERNEL_LENGTH + 1 : i + 1], weights[::-1]) / denominator for i in range(KERNEL_LENGTH, 600)]
    )
    residual = np.abs(history[KERNEL_LENGTH:600] - estimate_hist)
    prior = residual[-WIDTH:]
    prior_sum = float(prior.sum())
    found_25 = found_3 = None
    for depth in np.linspace(0.0, 10.0, 2001):
        low = float(history[-1] - depth)
        bar = np.array([history[-1], history[-1] + 0.1, low, history[-1]])
        if found_25 is None and _buy_fill(history, bar, weights, denominator, prior_sum, 2.5) is not None:
            found_25 = depth
        if found_3 is None and _buy_fill(history, bar, weights, denominator, prior_sum, 3.0) is not None:
            found_3 = depth
    assert found_25 is not None and found_3 is not None
    assert found_25 < found_3


def test_ema_confluence_rules() -> None:
    up = np.array([105.0, 104.0, 103.0, 100.0])
    down = np.array([95.0, 96.0, 97.0, 100.0])
    mixed = np.array([104.0, 105.0, 103.0, 100.0])
    assert ema_confluence("buy", 101.0, "E1", up, 1.0, False)
    assert not ema_confluence("buy", 99.0, "E1", up, 1.0, False)
    assert ema_confluence("sell", 99.0, "E1", up, 1.0, False)
    assert ema_confluence("buy", 90.0, "E2", up, 1.0, False)
    assert not ema_confluence("sell", 90.0, "E2", up, 1.0, False)
    assert ema_confluence("sell", 90.0, "E2", down, 1.0, False)
    assert not ema_confluence("buy", 90.0, "E2", mixed, 1.0, False)
    # E3: trend trades pass; counter-trend only near an EMA (0.5 x ATR)
    assert ema_confluence("buy", 50.0, "E3", up, 1.0, False)
    assert ema_confluence("buy", 103.4, "E3", up, 1.0, True)
    assert not ema_confluence("buy", 101.6, "E3", up, 1.0, True)
    nan = np.full(4, np.nan)
    assert not ema_confluence("buy", 100.0, "E1", nan, 1.0, False)
    assert not ema_confluence("buy", 100.0, "E2", nan, 1.0, False)
    assert not ema_confluence("buy", 100.0, "E3", nan, 1.0, True)
    assert ema_confluence("buy", 100.0, "none", None, 1.0, True)


def test_ema_table_uses_only_closed_bars_and_waits_for_warmup() -> None:
    times, bid, ask = _fixture(count=12 * 300)
    mid_c = (bid[:, 3] + ask[:, 3]) / 2.0
    entry = _ema_table(times, mid_c, [], "entry")
    assert np.isnan(entry[0]).all()
    assert np.isnan(entry[24, 0]) and np.isfinite(entry[25, 0])  # EMA25 ready after 25 closed bars
    assert entry[100, 0] == pytest.approx(ema(mid_c, 25)[99])
    candles = _mid_candles(times, bid, ask)
    bars_1h = aggregate_closed(candles, 60, 5)
    table = _ema_table(times, mid_c, bars_1h, "1h")
    closes = np.array([bar.close for bar in bars_1h])
    # bar index 12*30 + 5 sits inside hour 30, so only hours 0..29 have closed
    assert table[12 * 30 + 5, 0] == pytest.approx(ema(closes, 25)[29])
    assert np.isnan(table[12 * 30 + 5, 3])  # EMA250 on 1h not ready yet


def test_aggregate_closed_builds_complete_30m_bars_and_drops_incomplete() -> None:
    times, bid, ask = _fixture(count=12)  # one hour of 5m bars, then drop the last bar of the second half-hour
    candles = _mid_candles(times, bid, ask)
    complete = aggregate_closed(candles, 30, 5)
    assert len(complete) == 2
    assert (complete[0].close_time - complete[0].open_time).total_seconds() == 1800
    assert complete[0].open == candles[0].open
    assert complete[0].close == candles[5].close
    assert complete[1].open == candles[6].open
    assert complete[1].close == candles[11].close
    incomplete = aggregate_closed(candles[:-1], 30, 5)
    assert len(incomplete) == 1
    assert incomplete[0].open_time == complete[0].open_time


def test_ema_table_30m_uses_only_closed_bars_and_waits_for_warmup() -> None:
    times, bid, ask = _fixture(count=6 * 80)
    mid_c = (bid[:, 3] + ask[:, 3]) / 2.0
    candles = _mid_candles(times, bid, ask)
    bars_30m = aggregate_closed(candles, 30, 5)
    table = _ema_table(times, mid_c, bars_30m, "30m")
    closes = np.array([bar.close for bar in bars_30m])
    # 6 five-minute bars per 30m. Index 6*40 + 2 sits inside bucket 40, so only 0..39 have closed.
    assert table[6 * 40 + 2, 0] == pytest.approx(ema(closes, 25)[39])
    assert np.isnan(table[6 * 20, 0])  # EMA25 on 30m not ready after 20 closed 30m bars
    assert np.isfinite(table[6 * 25, 0])  # ready once 25 closed 30m bars exist


def test_ema_source_15m_matches_entry_on_15m_bars() -> None:
    times, bid, ask = _fixture()
    ask[2500, 2] -= 3.0
    kwargs = dict(
        mode="1h",
        costs=dukascopy_assumption(),
        bar_minutes=15,
        starting_balance=Decimal("2000"),
        ema_mode="E2",
    )
    # Aggregate the 5m fixture to 15m the same way the engine would if given 15m bars.
    from ashtar_bot.timeframes import aggregate_bidask

    t15, b15, a15, dropped = aggregate_bidask(times, bid, ask, "15m")
    assert dropped == 0
    entry = run_bidask_backtest(t15, b15, a15, ema_source="entry", **kwargs)
    explicit = run_bidask_backtest(t15, b15, a15, ema_source="15m", **kwargs)
    assert entry["trades"] == explicit["trades"]
    assert entry["skipped_ema"] == explicit["skipped_ema"]
    assert entry["net_pnl"] == explicit["net_pnl"]
    assert entry["ema_source"] == "entry" and explicit["ema_source"] == "15m"


def test_bad_option_values_raise() -> None:
    times, bid, ask = _fixture(1200)
    for bad in ({"counter_trend": "full"}, {"ema_mode": "E9"}, {"ema_source": "4h"}, {"band_mult": 0.0}):
        with pytest.raises(ValueError):
            run_bidask_backtest(times, bid, ask, mode="1h", costs=dukascopy_assumption(), bar_minutes=5, **bad)


def test_ema_filter_blocks_and_counts() -> None:
    times, bid, ask = _fixture()
    ask[2500, 2] -= 3.0  # buy touch in an uptrend
    kwargs = dict(mode="1h", costs=dukascopy_assumption(), bar_minutes=5, starting_balance=Decimal("100000"), band_mult=3.0, counter_trend="skip", ema_mode="none", ema_source="entry", soft_throttle=False, near_touch_atr=0.0)
    base = run_bidask_backtest(times, bid, ask, **kwargs)
    e2 = run_bidask_backtest(times, bid, ask, **{**kwargs, "ema_mode": "E2"})  # rising: 25>50>100, buy allowed
    assert base["trades"] == 1 and e2["trades"] == 1
    # falling fixture: a buy touch is counter-trend; E1 should block it even with ct half
    times, bid, ask = _fixture(slope=-0.02)
    ask[2500, 2] -= 3.0
    blocked = run_bidask_backtest(times, bid, ask, **{**kwargs, "counter_trend": "half", "ema_mode": "E1"})
    assert blocked["trades"] == 0 and blocked["skipped_ema"] >= 1
