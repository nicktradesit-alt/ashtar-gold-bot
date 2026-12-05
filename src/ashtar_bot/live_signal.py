"""Live entry decisions that match the backtest exactly by replaying the backtest engine.

On every check the engine is run over the closed 15-minute bars plus one extra bar made from
the current quote (open = high = low = close = the quote). Entries are only allowed on that
last bar, so the engine's own rules decide: snapshot NWE band touch (mult 2.5, near-touch
0.15 ATR), closed 1h+4h HyperTrend bias with counter-trend half size, E4 EMA 25/50 on closed
1h bars, blocked UTC hours, news blackout, stop = N x ATR. If the engine would open a trade on
that bar, the live bot opens one at the current price.

Broker history gives one price per bar; the ask side is rebuilt as bid + the current spread.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import UTC, datetime
from decimal import Decimal

import numpy as np

from ashtar_bot.historical_backtest import dukascopy_assumption, run_bidask_backtest
from ashtar_bot.releases import load_release_times
from ashtar_bot.settings import TradingSettings
from ashtar_bot.targets import rate_for_completed_count
from ashtar_bot.timeframes import aggregate_bidask

RESEARCH_LEVERAGE = 100.0  # the tested target rule: distance = rate x price / 100
MIN_15M_BARS = 600
_REPLAY_BALANCE = Decimal("10000000")  # sizing is redone with broker data; avoid min-lot skips


@dataclass(frozen=True)
class Signal:
    side: str
    price: float
    stop_distance: float
    target_distance: float
    counter_trend: bool
    bar_time: datetime


def weekly_claims_times(start: datetime, end: datetime) -> tuple[int, ...]:
    """US jobless claims: Thursdays 08:30 New York time. Used past the end of the release file."""

    from datetime import timedelta
    from zoneinfo import ZoneInfo

    ny = ZoneInfo("America/New_York")
    day = start.astimezone(ny).replace(hour=8, minute=30, second=0, microsecond=0)
    out = []
    while day <= end:
        if day.weekday() == 3:
            out.append(int(day.astimezone(UTC).timestamp()))
        day += timedelta(days=1)
    return tuple(out)


def release_times(now: datetime) -> tuple[tuple[int, ...], bool]:
    """Scheduled releases plus weekly claims after the file ends. Returns (times, file_covers_now)."""

    times = load_release_times()
    covered = bool(times) and times[-1] >= int(now.timestamp())
    if not covered:
        from datetime import timedelta

        last = datetime.fromtimestamp(times[-1], UTC) if times else now - timedelta(days=1)
        times = tuple(sorted(set(times) | set(weekly_claims_times(last, now + timedelta(days=7)))))
    return times, covered


def bars_to_arrays(bars: list[dict], spread: float) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    t = np.array([int(b["t"]) // 1000 for b in bars], dtype=np.int64)
    bid = np.array([[float(b["o"]), float(b["h"]), float(b["l"]), float(b["c"])] for b in bars])
    return t, bid, bid + spread


def decide(
    bars_5m: list[dict],
    bid: float,
    ask: float,
    now: datetime,
    settings: TradingSettings,
    completed_trades: int,
) -> Signal | None:
    """Return the trade the backtest engine would open at this quote, or None."""

    if ask <= bid or bid <= 0:
        return None
    t5, b5, a5 = bars_to_arrays(bars_5m, ask - bid)
    t15, b15, a15, _ = aggregate_bidask(t5, b5, a5, "15m")
    bar_open = int(now.timestamp()) // 900 * 900
    return decide_15m(t15, b15, a15, bid, ask, bar_open, now, settings, completed_trades)


def decide_15m(
    t15: np.ndarray,
    b15: np.ndarray,
    a15: np.ndarray,
    bid: float,
    ask: float,
    bar_open: int,
    now: datetime,
    settings: TradingSettings,
    completed_trades: int,
) -> Signal | None:
    """Same as decide() on already-built closed 15m bid/ask bars."""

    if t15.shape[0] < MIN_15M_BARS:
        return None
    if bar_open <= int(t15[-1]):
        return None  # the current bar is not a new bar after the last closed one
    t = np.append(t15, bar_open)
    qb = np.full((1, 4), bid)
    qa = np.full((1, 4), ask)
    b = np.vstack([b15, qb])
    a = np.vstack([a15, qa])
    stamp = datetime.fromtimestamp(bar_open, UTC)
    scale = settings.counter_trend_risk_scale
    costs = replace(dukascopy_assumption(), max_lot=1e9)
    news, _ = release_times(now) if settings.news_skip else ((), True)
    result = run_bidask_backtest(
        t, b, a,
        costs=costs,
        starting_balance=_REPLAY_BALANCE,
        bar_minutes=15,
        entry_not_before=stamp,
        atr_multiple=float(settings.stop_atr_multiple),
        counter_trend="skip" if scale <= 0 else "half",
        block_entry_hours_utc=tuple(settings.blocked_entry_hours_utc),
        release_times=news,
        trailing_halt=False,
        precheck_daily_stop=False,
        daily_cap_fraction=None,
        daily_loss_cap=Decimal("1e12"),
    )
    last = int(t.shape[0]) - 1
    trades = result.get("trade_list")
    listed = trades if isinstance(trades, list) else []
    rows = [r for r in listed if isinstance(r, dict) and r.get("entry_index") == last]
    if len(rows) != 1:
        return None
    row = rows[0]
    side = str(row["side"])
    price = ask if side == "buy" else bid
    rate = float(rate_for_completed_count(completed_trades)) * float(settings.profit_target_scale)
    return Signal(
        side=side,
        price=price,
        stop_distance=float(row["stop_distance"]),
        target_distance=rate * price / RESEARCH_LEVERAGE,
        counter_trend=bool(row.get("counter_trend")),
        bar_time=stamp,
    )
