"""Session filters for the bid/ask backtest. Fixture prices, not live broker data."""

from __future__ import annotations

from datetime import UTC, datetime
from zoneinfo import ZoneInfo

import numpy as np
import pytest

from ashtar_bot.historical_backtest import LEGACY_SNAPSHOT_OPTIONS, dukascopy_assumption, run_bidask_backtest


def _bars(start: datetime, count: int, price: float = 25000.0) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    times = np.array([int(start.timestamp()) + 300 * i for i in range(count)], dtype=np.int64)
    close = price + np.arange(count, dtype=np.float64) * 0.05
    bid = np.column_stack((close, close + 0.5, close - 0.5, close))
    ask = bid + 1.0
    return times, bid, ask


def test_skip_930_1030_is_accepted_and_recorded() -> None:
    times, bid, ask = _bars(datetime(2024, 1, 2, tzinfo=UTC), 200)
    result = run_bidask_backtest(
        times,
        bid,
        ask,
        mode="1h",
        costs=dukascopy_assumption(),
        bar_minutes=5,
        ny_open_mode="skip_930_1030",
        **LEGACY_SNAPSHOT_OPTIONS,
    )
    assert result["ny_open_mode"] == "skip_930_1030"
    assert result["entry_session"] == "all"
    assert result["orders_sent"] is False


def test_unknown_entry_session_is_rejected() -> None:
    times, bid, ask = _bars(datetime(2024, 1, 2, tzinfo=UTC), 120)
    with pytest.raises(ValueError, match="entry_session"):
        run_bidask_backtest(
            times,
            bid,
            ask,
            mode="1h",
            costs=dukascopy_assumption(),
            bar_minutes=5,
            entry_session="overnight",
            **LEGACY_SNAPSHOT_OPTIONS,
        )


def test_rth_blocks_entries_outside_cash_hours() -> None:
    ny = ZoneInfo("America/New_York")
    start = datetime(2024, 1, 2, 8, 0, tzinfo=ny)
    times, bid, ask = _bars(start, 4000)
    # Plant deep ask lows at 08:00 ET (outside RTH) and 10:00 ET (inside).
    ask[0, 2] -= 80.0
    ask[24, 2] -= 80.0
    kwargs = dict(mode="1h", bar_minutes=5, **LEGACY_SNAPSHOT_OPTIONS)
    all_hours = run_bidask_backtest(times, bid, ask, costs=dukascopy_assumption(), entry_session="all", **kwargs)
    rth = run_bidask_backtest(times, bid, ask, costs=dukascopy_assumption(), entry_session="rth", **kwargs)

    def in_rth(iso: str) -> bool:
        stamp = datetime.fromisoformat(iso).astimezone(ny)
        minutes = stamp.hour * 60 + stamp.minute
        return 9 * 60 + 30 <= minutes < 16 * 60

    all_entries = [str(t["entry_time"]) for t in all_hours["trade_list"] if isinstance(t, dict)]
    rth_entries = [str(t["entry_time"]) for t in rth["trade_list"] if isinstance(t, dict)]
    assert all(in_rth(item) for item in rth_entries)
    if any(not in_rth(item) for item in all_entries):
        assert int(rth["skipped_session"]) >= 1
        assert len(rth_entries) < len(all_entries)
