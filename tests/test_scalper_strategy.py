"""Rules of the scalper backtest. The prices here are a fixture, not XAUUSD."""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal

import numpy as np

from ashtar_bot.historical_backtest import dukascopy_assumption
from ashtar_bot.scalper_strategy import (
    SCALPER_ENABLED_DEFAULT,
    SCALPER_ENTRIES,
    SCALPER_REVERSE,
    SCALPER_STOP_ATR,
    SCALPER_TP_ATR,
    ScalperConfig,
    _slip,
    in_london_ny_session,
    primary_variant_count,
    run_scalper_backtest,
)


def _fixture(
    count: int = 1400, minutes: int = 5, start: datetime | None = None
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    start = start or datetime(2024, 1, 2, 12, 0, tzinfo=UTC)  # inside London/NY in January
    times = int(start.timestamp()) + np.arange(count, dtype=np.int64) * minutes * 60
    close = 2000.0 + np.arange(count, dtype=np.float64) * 0.02
    bid = np.column_stack((close, close + 0.05, close - 0.05, close))
    ask = bid + 0.04
    return times, bid, ask


def _run(
    times: np.ndarray,
    bid: np.ndarray,
    ask: np.ndarray,
    *,
    entry: str = "touch_5m",
    **overrides: object,
) -> dict[str, object]:
    kwargs = dict(
        tp_atr=0.5,
        stop_atr=1.0,
        reverse=True,
        session="all",
        max_trades_day=0,
        release_skip=False,
        slippage_usd=0.0,
    )
    kwargs.update(overrides)
    config = ScalperConfig(entry=entry, **kwargs)  # type: ignore[arg-type]
    return run_scalper_backtest(
        times,
        bid,
        ask,
        config=config,
        costs=dukascopy_assumption(),
        starting_balance=Decimal("2000"),
        trailing_halt=False,
        daily_cap_fraction=None,
        daily_loss_cap=Decimal("100000"),
    )


def test_scalper_is_off_by_default_and_stays_unarmed() -> None:
    assert SCALPER_ENABLED_DEFAULT is False
    times, bid, ask = _fixture()
    result = _run(times, bid, ask)
    assert result["orders_sent"] is False
    assert result["enabled_default"] is False
    assert result["repaint_used_for_entries"] is False
    assert result["strategy"] == "scalper_reversal"
    for trade in result["trade_list"]:  # type: ignore[union-attr]
        assert trade["order_sent"] is False


def test_primary_grid_counts_are_declared() -> None:
    assert primary_variant_count(have_m1=True) == (
        len(SCALPER_ENTRIES) * len(SCALPER_TP_ATR) * len(SCALPER_STOP_ATR) * len(SCALPER_REVERSE)
    )
    assert primary_variant_count(have_m1=True) == 48
    assert primary_variant_count(have_m1=False) == 24


def test_band_touch_buy_fills_at_the_ask_and_takes_the_quick_target() -> None:
    from ashtar_bot.indicators import nw_bands

    times, bid, ask = _fixture()
    index = 1100
    mid_c = (bid[:, 3] + ask[:, 3]) / 2.0
    lower = float(nw_bands(mid_c, 8.0, 3.0).lower[index])
    # Touch just through the lower band, well above a wide stop.
    touch_low = lower - 0.05
    ask[index, 2] = touch_low
    bid[index, 2] = touch_low - 0.04
    target_bar = index + 3
    ask[target_bar, 1] += 8.0
    bid[target_bar, 1] += 8.0
    result = _run(times, bid, ask, stop_atr=8.0, tp_atr=0.3, reverse=False)
    trades = result["trade_list"]
    assert isinstance(trades, list) and len(trades) >= 1
    first = trades[0]
    assert first["side"] == "buy"
    assert first["order_sent"] is False
    assert first["reason"] in {"target", "target_gap"}
    assert float(first["exit"]) > float(first["entry"])


def test_entry_bar_that_reaches_the_stop_is_a_loss() -> None:
    times, bid, ask = _fixture()
    index = 1100
    ask[index, 2] -= 8.0
    bid[index, 2] -= 8.0
    result = _run(times, bid, ask, stop_atr=0.5, tp_atr=1.0, reverse=False)
    trades = result["trade_list"]
    assert isinstance(trades, list) and len(trades) >= 1
    first = trades[0]
    assert first["reason"] == "entry_bar_stop"
    assert float(first["pnl"]) < 0


def test_same_bar_stop_and_target_after_entry_books_the_stop() -> None:
    times, bid, ask = _fixture()
    index = 1100
    # Touch on this bar, then on the next bar both the stop and the target are in range.
    ask[index, 2] -= 0.8
    bid[index, 2] -= 0.8
    later = index + 2
    bid[later, 1] += 6.0
    bid[later, 2] -= 6.0
    ask[later, 1] += 6.0
    ask[later, 2] -= 6.0
    result = _run(times, bid, ask, stop_atr=1.0, tp_atr=0.5, reverse=False)
    trades = [t for t in result["trade_list"] if t["reason"] in {"stop", "entry_bar_stop"}]  # type: ignore[union-attr]
    assert trades
    chosen = trades[0]
    if chosen["reason"] == "stop":
        assert chosen["resolution"] == "stop_first_same_bar"
        assert chosen["ambiguous_path"] is True


def test_hypertrend_flip_entry_fills_the_next_bar_open() -> None:
    times, bid, ask = _fixture()
    direction = np.ones(times.shape[0], dtype=np.float64)
    flip_at = 1100
    direction[flip_at:] = -1.0
    ask[flip_at + 1, 0] = 2100.0
    bid[flip_at + 1, 0] = 2099.9
    result = run_scalper_backtest(
        times,
        bid,
        ask,
        config=ScalperConfig(
            entry="flip_5m",
            tp_atr=4.0,
            stop_atr=8.0,
            reverse=False,
            session="all",
            max_trades_day=0,
            release_skip=False,
        ),
        costs=dukascopy_assumption(),
        starting_balance=Decimal("2000"),
        trailing_halt=False,
        daily_cap_fraction=None,
        daily_loss_cap=Decimal("100000"),
        direction_override=direction,
    )
    trades = result["trade_list"]
    assert isinstance(trades, list) and len(trades) >= 1
    first = trades[0]
    assert first["side"] == "sell"
    # Fill is the next bar's bid open, not the flip bar itself.
    assert first["entry_index"] == flip_at + 1
    assert abs(float(first["entry"]) - 2099.9) < 1e-9
    assert result["direction_override_used"] is True


def test_reverse_on_hypertrend_flip_closes_then_opens_the_opposite_side() -> None:
    times, bid, ask = _fixture()
    direction = np.ones(times.shape[0], dtype=np.float64)
    flip_at = 1100
    direction[flip_at:] = -1.0
    # Second flip back up while short, after the short has been open for a bar.
    second = flip_at + 4
    direction[second:] = 1.0
    result = run_scalper_backtest(
        times,
        bid,
        ask,
        config=ScalperConfig(
            entry="flip_5m",
            tp_atr=8.0,
            stop_atr=8.0,
            reverse=True,
            session="all",
            max_trades_day=0,
            release_skip=False,
        ),
        costs=dukascopy_assumption(),
        starting_balance=Decimal("2000"),
        trailing_halt=False,
        daily_cap_fraction=None,
        daily_loss_cap=Decimal("100000"),
        direction_override=direction,
    )
    trades = result["trade_list"]
    assert isinstance(trades, list) and len(trades) >= 2
    assert trades[0]["side"] == "sell"
    assert trades[0]["reason"] == "reverse_flip"
    assert trades[1]["side"] == "buy"
    assert int(result["reversals"]) >= 1
    # The reverse open happens at the flip bar close (same index as the closing trade).
    assert trades[1]["entry_index"] == trades[0]["exit_index"]
    assert trades[1]["entry_time"] == trades[0]["exit_time"]


def test_no_reverse_leaves_the_bot_flat_after_a_target() -> None:
    times, bid, ask = _fixture()
    index = 1100
    ask[index, 2] -= 4.0
    bid[index, 2] -= 4.0
    ask[index + 3, 1] += 8.0
    bid[index + 3, 1] += 8.0
    result = _run(times, bid, ask, stop_atr=8.0, tp_atr=0.3, reverse=False, max_trades_day=1)
    trades = result["trade_list"]
    assert isinstance(trades, list)
    assert all(t["reason"] != "reverse_flip" and t["reason"] != "reverse_band" for t in trades)


def test_session_filter_skips_outside_london_or_new_york() -> None:
    # 1-minute bars: 500 minutes after 23:00 UTC is still before the 08:00 London / 08:00 ET open.
    times, bid, ask = _fixture(count=800, minutes=1, start=datetime(2024, 1, 2, 23, 0, tzinfo=UTC))
    direction = np.ones(times.shape[0], dtype=np.float64)
    direction[500:] = -1.0
    result = run_scalper_backtest(
        times,
        bid,
        ask,
        config=ScalperConfig(
            entry="flip_1m",
            session="london_ny",
            max_trades_day=0,
            release_skip=False,
            stop_atr=8.0,
            tp_atr=8.0,
        ),
        costs=dukascopy_assumption(),
        starting_balance=Decimal("2000"),
        trailing_halt=False,
        daily_cap_fraction=None,
        daily_loss_cap=Decimal("100000"),
        direction_override=direction,
    )
    assert result["trades"] == 0
    assert int(result["skipped_session"]) >= 1
    assert in_london_ny_session(datetime(2024, 1, 2, 14, 0, tzinfo=UTC)) is True
    assert in_london_ny_session(datetime(2024, 1, 2, 0, 0, tzinfo=UTC)) is False


def test_max_trades_per_day_is_enforced() -> None:
    times, bid, ask = _fixture()
    direction = np.ones(times.shape[0], dtype=np.float64)
    # Many flips from mid-morning, all on the same UTC day, each stopped out on the entry bar.
    for offset in range(0, 40, 2):
        direction[800 + offset :] = -1.0 if (offset // 2) % 2 == 0 else 1.0
    result = run_scalper_backtest(
        times,
        bid,
        ask,
        config=ScalperConfig(
            entry="flip_5m",
            reverse=False,
            session="all",
            max_trades_day=2,
            release_skip=False,
            stop_atr=0.5,
            tp_atr=0.3,
        ),
        costs=dukascopy_assumption(),
        starting_balance=Decimal("2000"),
        trailing_halt=False,
        daily_cap_fraction=None,
        daily_loss_cap=Decimal("100000"),
        direction_override=direction,
    )
    entries = {}
    for trade in result["trade_list"]:  # type: ignore[union-attr]
        day = str(trade["entry_time"])[:10]
        entries[day] = entries.get(day, 0) + 1
    assert entries
    assert max(entries.values()) <= 2
    assert int(result["skipped_cap"]) >= 1


def test_commission_and_slippage_reduce_pnl() -> None:
    times, bid, ask = _fixture()
    direction = np.ones(times.shape[0], dtype=np.float64)
    direction[1100:] = -1.0
    direction[1200:] = 1.0
    base_cfg = dict(
        entry="flip_5m",
        tp_atr=8.0,
        stop_atr=8.0,
        reverse=False,
        session="all",
        max_trades_day=0,
        release_skip=False,
    )
    free = run_scalper_backtest(
        times, bid, ask,
        config=ScalperConfig(**base_cfg),  # type: ignore[arg-type]
        costs=dukascopy_assumption(),
        starting_balance=Decimal("2000"),
        trailing_halt=False,
        daily_cap_fraction=None,
        daily_loss_cap=Decimal("100000"),
        direction_override=direction,
    )
    costly_costs = dukascopy_assumption()
    from dataclasses import replace

    costly_costs = replace(costly_costs, commission_per_side_per_lot=3.5)
    costly = run_scalper_backtest(
        times, bid, ask,
        config=ScalperConfig(**base_cfg, slippage_usd=0.2),  # type: ignore[arg-type]
        costs=costly_costs,
        starting_balance=Decimal("2000"),
        trailing_halt=False,
        daily_cap_fraction=None,
        daily_loss_cap=Decimal("100000"),
        direction_override=direction,
    )
    assert free["trades"] == costly["trades"]
    assert float(costly["net_pnl"]) < float(free["net_pnl"])
    if costly["trade_list"]:
        first = costly["trade_list"][0]  # type: ignore[index]
        assert float(first["commission"]) > 0


def test_slip_moves_the_price_against_the_trader() -> None:
    assert _slip("buy", 100.0, 0.2, opening=True) == 100.2
    assert _slip("buy", 100.0, 0.2, opening=False) == 99.8
    assert _slip("sell", 100.0, 0.2, opening=True) == 99.8
    assert _slip("sell", 100.0, 0.2, opening=False) == 100.2
    assert _slip("buy", 100.0, 0.0, opening=True) == 100.0


def test_mismatched_config_is_rejected() -> None:
    try:
        ScalperConfig(entry="touch_15m").validate()
    except ValueError:
        return
    raise AssertionError("expected ValueError")
