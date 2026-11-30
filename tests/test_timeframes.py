"""15-minute bars come only from complete 5-minute groups."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import numpy as np

from ashtar_bot.models import Candle
from ashtar_bot.timeframes import DEFAULT_ENTRY_TIMEFRAME, aggregate_bidask, aggregate_candles


def test_default_entry_is_15m_and_a_gap_is_not_filled() -> None:
    from ashtar_bot.timeframes import ENTRY_TIMEFRAMES

    assert DEFAULT_ENTRY_TIMEFRAME == "15m"
    assert "1m" in ENTRY_TIMEFRAMES
    start = datetime(2026, 1, 5, 0, 0, tzinfo=UTC)
    candles = [
        Candle(start + timedelta(minutes=5 * i), 10 + i, 11 + i, 9 + i, 10.5 + i) for i in range(3)
    ]
    candles.append(Candle(start + timedelta(minutes=20), 20, 21, 19, 20))
    built, dropped = aggregate_candles(candles, "15m")
    assert dropped == 1
    assert len(built) == 1
    assert built[0].open == 10
    assert built[0].close == 12.5
    assert built[0].high == 13
    assert built[0].low == 9


def test_twelve_real_five_minute_bars_make_one_hour() -> None:
    start = int(datetime(2026, 1, 5, tzinfo=UTC).timestamp())
    times = np.array([start + 300 * i for i in range(12)], dtype=np.int64)
    bid = np.tile(np.array([[10.0, 12.0, 9.0, 11.0]]), (12, 1))
    bid[-1, 3] = 11.5
    ask = bid + 0.4
    out_t, out_b, _out_a, dropped = aggregate_bidask(times, bid, ask, "1h")
    assert dropped == 0
    assert out_t.tolist() == [start]
    assert out_b[0].tolist() == [10.0, 12.0, 9.0, 11.5]
    short = times[:11]
    _t, _b, _a, missing = aggregate_bidask(short, bid[:11], ask[:11], "1h")
    assert missing == 1
    assert _t.size == 0


def test_four_hour_bias_ignores_the_one_hour_direction() -> None:
    from ashtar_bot.htf import entry_agrees

    assert entry_agrees("buy", "4h", direction_1h=-1, direction_4h=1) == "agree"
    assert entry_agrees("buy", "4h", direction_1h=1, direction_4h=None) == "missing_htf"
    assert entry_agrees("sell", "none", direction_1h=None, direction_4h=None) == "agree"


def test_one_minute_bars_can_form_a_closed_hour_and_are_not_split_from_five() -> None:
    from ashtar_bot.htf import aggregate_closed
    from ashtar_bot.research_report import build_research_report
    from ashtar_bot.synthetic import synthetic_candles

    start = datetime(2026, 1, 5, tzinfo=UTC)
    minutes = [
        Candle(start + timedelta(minutes=i), 100.0, 101.0, 99.0, 100.4) for i in range(60)
    ]
    hours = aggregate_closed(minutes, 60, bar_minutes=1)
    assert len(hours) == 1
    assert hours[0].close_time == start + timedelta(hours=1)
    report = build_research_report(
        synthetic_candles(80, minutes=1), origin="synthetic", label="fixture", entry_timeframe="1m"
    )
    assert report["entry_timeframe"] == "1m"
    assert report["orders_disarmed"] is True
    htf = report["htf"]
    assert isinstance(htf, dict)
    assert htf["mode"] == "1h+4h"


def test_bid_ask_15m_uses_the_real_extremes() -> None:
    start = int(datetime(2026, 1, 5, tzinfo=UTC).timestamp())
    times = np.array([start, start + 300, start + 600], dtype=np.int64)
    bid = np.array([[10, 12, 9, 11], [11, 14, 10, 13], [13, 13.5, 8, 12]], dtype=np.float64)
    ask = bid + 0.5
    out_t, out_b, out_a, dropped = aggregate_bidask(times, bid, ask, "15m")
    assert dropped == 0
    assert int(out_t[0]) == start
    assert out_b[0].tolist() == [10, 14, 8, 12]
    assert out_a[0, 0] == 10.5
