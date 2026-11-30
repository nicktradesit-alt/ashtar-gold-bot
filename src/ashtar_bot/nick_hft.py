"""Nick Trades HyperTrend scalper ("HFT" bot), backtest only.

Structure comes from the Nick Trades HyperTrend (multiplier 5, slope 14, width 0.8,
ATR 200) on closed 15-minute and 5-minute bars built from complete 1-minute groups.
Entries are on 1-minute bars: when the 1-minute HyperTrend flips back into the
structure's direction (a pullback ending), the bot enters at the next 1-minute
open (buy at the ask, sell at the bid). Stop is ``stop_atr`` x ATR(14) of the
1-minute bars, target ``reward_risk`` x the stop. It also exits at the next open
when the 5-minute structure turns against it, or after ``max_hold_minutes``.

Everything is causal: a bar's direction is used only after that bar has closed.
When one 1-minute bar touches both the stop and the target, the stop is taken.
Nothing here talks to a broker.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime

import numpy as np

from ashtar_bot.historical_backtest import CostAssumptions
from ashtar_bot.indicators import atr_nz, hypertrend


@dataclass(frozen=True)
class HftConfig:
    structure: tuple[int, ...] = (15, 5)  # HTF minutes whose HyperTrend must agree
    reward_risk: float = 1.5
    stop_atr: float = 1.5
    min_stop_spreads: float = 3.0
    risk_fraction: float = 0.005
    daily_loss_fraction: float = 0.03
    halt_fraction: float = 0.20
    max_trades_per_day: int = 20
    max_hold_minutes: int = 120
    exit_on_structure_flip: bool = True
    release_times: tuple[int, ...] = ()
    release_after_minutes: int = 15
    release_before_minutes: int = 0
    pullback_to_average_atr: float = 0.0  # >0: price must have come within N x ATR(5m) of the 5m HT average
    session_utc: tuple[int, int] | None = None  # (start hour, end hour) for new entries, e.g. (7, 20)
    label: str = "nick_hft"


@dataclass
class _Open:
    side: int
    entry: float
    stop: float
    target: float
    lots: float
    entry_index: int
    distance: float
    commission: float


@dataclass
class HftResult:
    trades: list[dict[str, object]] = field(default_factory=list)
    curve: list[float] = field(default_factory=list)
    max_drawdown: float = 0.0
    max_drawdown_pct: float = 0.0
    halted: bool = False
    skipped: dict[str, int] = field(default_factory=dict)

    def as_dict(self) -> dict[str, object]:
        return {
            "trade_list": self.trades,
            "equity_curve": self.curve,
            "max_drawdown": round(self.max_drawdown, 2),
            "max_drawdown_pct": round(self.max_drawdown_pct, 2),
            "halted": self.halted,
            "skipped": self.skipped,
            "skipped_min_lot": self.skipped.get("min_lot", 0),
        }


def closed_bars(times: np.ndarray, ohlc: np.ndarray, minutes: int) -> tuple[np.ndarray, np.ndarray]:
    """Complete higher-timeframe bars from 1-minute bars. Returns (close times, OHLC)."""

    span = minutes * 60
    buckets = times - times % span
    starts = np.flatnonzero(np.r_[True, buckets[1:] != buckets[:-1]])
    ends = np.r_[starts[1:], times.shape[0]]
    keep_close: list[int] = []
    rows: list[tuple[float, float, float, float]] = []
    for a, b in zip(starts, ends, strict=True):
        if b - a != minutes or times[b - 1] - times[a] != span - 60:
            continue
        chunk = ohlc[a:b]
        rows.append((chunk[0, 0], chunk[:, 1].max(), chunk[:, 2].min(), chunk[-1, 3]))
        keep_close.append(int(buckets[a]) + span)
    return np.array(keep_close, dtype=np.int64), np.array(rows, dtype=np.float64).reshape(-1, 4)


def _aligned_direction(times: np.ndarray, mid: np.ndarray, minutes: int) -> tuple[np.ndarray, np.ndarray]:
    """For each 1-minute bar, the HyperTrend direction and average of the last closed HTF bar."""

    close_times, bars = closed_bars(times, mid, minutes)
    out_dir = np.zeros(times.shape[0])
    out_avg = np.full(times.shape[0], np.nan)
    if close_times.shape[0] < 2:
        return out_dir, out_avg
    trend = hypertrend(bars[:, 1], bars[:, 2], bars[:, 3])
    known_at = times + 60  # a 1-minute bar is closed one minute after its open
    index = np.searchsorted(close_times, known_at, side="right") - 1
    valid = index >= 0
    out_dir[valid] = trend.direction[index[valid]]
    out_avg[valid] = trend.average[index[valid]]
    return out_dir, out_avg


def run_nick_hft(
    times: np.ndarray,
    bid: np.ndarray,
    ask: np.ndarray,
    *,
    costs: CostAssumptions,
    config: HftConfig | None = None,
    starting_balance: float = 2000.0,
    entry_not_before: datetime | None = None,
    entry_not_after: datetime | None = None,
) -> dict[str, object]:
    if bid.shape != ask.shape or bid.shape[0] != times.shape[0] or bid.shape[1] != 4:
        raise ValueError("bid and ask M1 arrays must align")
    config = config or HftConfig()
    times = np.asarray(times, dtype=np.int64)
    mid = (bid + ask) / 2.0
    n = times.shape[0]
    d1 = hypertrend(mid[:, 1], mid[:, 2], mid[:, 3]).direction
    atr1 = atr_nz(mid[:, 1], mid[:, 2], mid[:, 3], 14)
    structure = [_aligned_direction(times, mid, m) for m in config.structure]
    avg5 = _aligned_direction(times, mid, 5)[1] if config.pullback_to_average_atr > 0 else None
    atr5 = None
    if avg5 is not None:
        close5, bars5 = closed_bars(times, mid, 5)
        a5 = atr_nz(bars5[:, 1], bars5[:, 2], bars5[:, 3], 14)
        idx = np.searchsorted(close5, times + 60, side="right") - 1
        atr5 = np.where(idx >= 0, a5[np.clip(idx, 0, None)], np.nan)
    releases = np.array(sorted(config.release_times), dtype=np.int64)
    lo = int(entry_not_before.timestamp()) if entry_not_before else None
    hi = int(entry_not_after.timestamp()) if entry_not_after else None
    units = costs.contract_oz
    result = HftResult()
    equity = starting_balance
    peak = equity
    day = ""
    day_start = equity
    day_trades = 0
    held: _Open | None = None
    pending_exit = False

    def skip(reason: str) -> None:
        result.skipped[reason] = result.skipped.get(reason, 0) + 1

    def close(position: _Open, price: float, index: int, reason: str) -> None:
        nonlocal equity
        gross = (price - position.entry) * position.side * position.lots * units
        fee = position.commission + costs.commission_per_side_per_lot * position.lots
        pnl = gross - fee
        equity += pnl
        result.trades.append({
            "side": "buy" if position.side > 0 else "sell",
            "entry_time": datetime.fromtimestamp(int(times[position.entry_index]), tz=UTC).isoformat(),
            "exit_time": datetime.fromtimestamp(int(times[index]) + 60, tz=UTC).isoformat(),
            "entry": round(position.entry, 3),
            "exit": round(price, 3),
            "stop_distance": round(position.distance, 4),
            "lots": round(position.lots, 4),
            "pnl": round(pnl, 2),
            "reason": reason,
            "minutes": index - position.entry_index + 1,
        })

    for i in range(1, n - 1):
        stamp = int(times[i])
        key = datetime.fromtimestamp(stamp, tz=UTC).strftime("%Y-%m-%d")
        if key != day:
            day, day_start, day_trades = key, equity, 0
        if held is not None:
            if pending_exit:
                price = bid[i, 0] if held.side > 0 else ask[i, 0]
                close(held, float(price), i, "structure_flip")
                held, pending_exit = None, False
            else:
                lo_px, hi_px = (bid[i, 2], bid[i, 1]) if held.side > 0 else (ask[i, 2], ask[i, 1])
                hit_stop = lo_px <= held.stop if held.side > 0 else hi_px >= held.stop
                hit_target = hi_px >= held.target if held.side > 0 else lo_px <= held.target
                if hit_stop:
                    close(held, held.stop, i, "stop")
                    held = None
                elif hit_target:
                    close(held, held.target, i, "target")
                    held = None
                elif i - held.entry_index + 1 >= config.max_hold_minutes:
                    close(held, float(bid[i, 3] if held.side > 0 else ask[i, 3]), i, "time")
                    held = None
                elif config.exit_on_structure_flip and structure[-1][0][i] == -held.side:
                    pending_exit = True
        peak = max(peak, equity)
        drawdown = peak - equity
        if drawdown > result.max_drawdown:
            result.max_drawdown = drawdown
            result.max_drawdown_pct = 100 * drawdown / peak if peak > 0 else 0.0
        result.curve.append(equity)
        if result.halted:
            continue
        if equity <= peak * (1 - config.halt_fraction):
            result.halted = True
            continue
        if held is not None or (lo is not None and stamp < lo) or (hi is not None and stamp >= hi):
            continue
        direction = d1[i]
        if not (direction in (1.0, -1.0) and d1[i - 1] != direction):
            continue
        if any(s[0][i] != direction for s in structure):
            skip("structure_disagrees")
            continue
        moment = datetime.fromtimestamp(stamp, tz=UTC)
        if moment.weekday() == 4 and moment.hour >= 20 or moment.weekday() == 6 and moment.hour < 23:
            skip("session_edge")
            continue
        if config.session_utc and not (config.session_utc[0] <= moment.hour < config.session_utc[1]):
            skip("outside_session")
            continue
        if releases.shape[0]:
            at = np.searchsorted(releases, stamp + 60 + config.release_before_minutes * 60, side="right") - 1
            if at >= 0 and stamp - int(releases[at]) < config.release_after_minutes * 60:
                skip("release_window")
                continue
        if day_trades >= config.max_trades_per_day:
            skip("max_trades_per_day")
            continue
        if equity <= day_start * (1 - config.daily_loss_fraction):
            skip("daily_loss_cap")
            continue
        if avg5 is not None and atr5 is not None:
            reach = config.pullback_to_average_atr * float(atr5[i])
            recent = mid[max(0, i - 4): i + 1]
            near = recent[:, 2].min() <= avg5[i] + reach if direction > 0 else recent[:, 1].max() >= avg5[i] - reach
            if not np.isfinite(reach) or not near:
                skip("no_pullback")
                continue
        spread = float(ask[i + 1, 0] - bid[i + 1, 0])
        distance = max(config.stop_atr * float(atr1[i]), config.min_stop_spreads * spread)
        if not np.isfinite(distance) or distance <= 0:
            skip("atr_unavailable")
            continue
        raw_lots = equity * config.risk_fraction / (distance * units)
        lots = np.floor(raw_lots / costs.lot_step + 1e-9) * costs.lot_step
        lots = min(lots, costs.max_lot)
        if lots < costs.min_lot:
            skip("min_lot")
            continue
        if lots * units * float(mid[i, 3]) / costs.leverage > equity:
            skip("margin")
            continue
        entry = float(ask[i + 1, 0] if direction > 0 else bid[i + 1, 0])
        side = int(direction)
        held = _Open(
            side=side,
            entry=entry,
            stop=entry - side * distance,
            target=entry + side * distance * config.reward_risk,
            lots=float(lots),
            entry_index=i + 1,
            distance=distance,
            commission=costs.commission_per_side_per_lot * float(lots),
        )
        day_trades += 1
    if held is not None:
        close(held, float(bid[n - 1, 3] if held.side > 0 else ask[n - 1, 3]), n - 1, "end_of_data")
    return result.as_dict()
