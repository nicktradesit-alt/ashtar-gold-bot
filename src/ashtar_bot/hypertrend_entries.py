"""Backtest-only entries from the first-script HyperTrend average.

The average line is the Nick Trades HyperTrend `htAvg`: multiplier 5, slope 14,
zone width 0.8, ATR 200. Its direction is the sign of the change in that
average. +1 is up and is drawn teal. -1 is down and is drawn red. A flat
change is 0 and is not a buy or a sell.

A flip is known only when the 5-minute bar has closed. The fill is the next
bar's open: buy at the ask, sell at the bid. This module does not change the
snapshot-band entry path and it does not send an order.
"""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal

import numpy as np

from ashtar_bot.historical_backtest import (
    CostAssumptions,
    _align,
    _exit_on_bar,
    _flatten,
    _mid_candles,
    _money,
    _Position,
)
from ashtar_bot.htf import aggregate_closed, direction_series, entry_agrees
from ashtar_bot.indicators import atr_nz, hypertrend
from ashtar_bot.risk import InstrumentSpec, size_by_risk
from ashtar_bot.risk_profile import (
    ATR_MULTIPLE,
    PROPOSED_DAILY_LOSS_CAP,
    RISK_FRACTION,
    STARTING_BALANCE,
    entries_allowed,
)
from ashtar_bot.targets import rate_for_completed_count

FAR_TARGET = 1_000_000.0


def run_hypertrend_flip_backtest(
    times: np.ndarray,
    bid: np.ndarray,
    ask: np.ndarray,
    *,
    costs: CostAssumptions,
    htf_mode: str | None,
    exit_on_opposite_flip: bool,
    starting_balance: Decimal = STARTING_BALANCE,
    daily_loss_cap: Decimal = PROPOSED_DAILY_LOSS_CAP,
) -> dict[str, object]:
    if htf_mode not in {None, "1h", "1h+4h"}:
        raise ValueError("htf_mode must be none, 1h, or 1h+4h")
    if bid.shape != ask.shape or bid.shape[0] != times.shape[0] or bid.shape[1] != 4:
        raise ValueError("bid and ask M5 arrays must align")
    mid_h = (bid[:, 1] + ask[:, 1]) / 2.0
    mid_l = (bid[:, 2] + ask[:, 2]) / 2.0
    mid_c = (bid[:, 3] + ask[:, 3]) / 2.0
    trend = hypertrend(mid_h, mid_l, mid_c, multiplier=5.0, slope=14.0, width=0.8, atr_length=200)
    direction = trend.direction
    atr = atr_nz(mid_h, mid_l, mid_c, 14)
    candles = _mid_candles(times, bid, ask)
    bars_1h = aggregate_closed(candles, 60)
    bars_4h = aggregate_closed(candles, 240)
    aligned_1h = _align(times, bars_1h, direction_series(bars_1h, "hypertrend"))
    aligned_4h = _align(times, bars_4h, direction_series(bars_4h, "hypertrend"))
    start_cash = float(starting_balance)
    realized = 0.0
    day_anchor = start_cash
    day_key = ""
    previous_equity = start_cash
    peak = start_cash
    max_dd = 0.0
    max_dd_pct = 0.0
    halted = False
    position: _Position | None = None
    completed = 0
    trades: list[dict[str, object]] = []
    skipped_min_lot = 0
    skipped_filter = 0
    skipped_other = 0
    pending_side: str | None = None
    pending_flip_exit = False
    curve: list[float] = []

    def cash_equity() -> float:
        return realized + start_cash

    def mark(index: int) -> float:
        if position is None:
            return cash_equity()
        if position.side == "buy":
            return cash_equity() + (float(bid[index, 3]) - position.entry) * position.ounces
        return cash_equity() + (position.entry - float(ask[index, 3])) * position.ounces

    for index in range(int(times.shape[0])):
        stamp = datetime.fromtimestamp(int(times[index]), tz=UTC)
        key = stamp.date().isoformat()
        if key != day_key:
            day_key = key
            day_anchor = previous_equity
        closed_this_bar = False
        if position is not None and pending_flip_exit and index > position.entry_index:
            forced = _exit_at_open(position, bid[index], ask[index], index, stamp.isoformat())
            realized += forced[0]
            trades.append(forced[1])
            completed += 1
            position = None
            pending_flip_exit = False
            closed_this_bar = True
        elif position is not None and index > position.entry_index:
            closed = _exit_on_bar(position, bid[index], ask[index], exit_index=index, exit_time=stamp.isoformat())
            if closed is not None:
                realized += closed[0]
                trades.append(closed[1])
                completed += 1
                position = None
                closed_this_bar = True
        equity = mark(index)
        allowed, reason = entries_allowed(
            equity=_money(equity),
            baseline=starting_balance,
            daily_pnl=_money(equity - day_anchor),
            daily_cap=daily_loss_cap,
        )
        if halted:
            allowed, reason = False, "emergency_drawdown_cutoff"
        if not allowed and position is not None:
            forced = _flatten(
                position,
                float(bid[index, 3]),
                float(ask[index, 3]),
                reason,
                exit_index=index,
                exit_time=stamp.isoformat(),
            )
            realized += forced[0]
            trades.append(forced[1])
            completed += 1
            position = None
            pending_flip_exit = False
            equity = cash_equity()
            closed_this_bar = True
        if reason == "emergency_drawdown_cutoff":
            halted = True
        can_enter = pending_side is not None and position is None and not closed_this_bar
        if can_enter and not halted and allowed and index > 0 and pending_side is not None:
            opened = _open_at_next_bar(
                pending_side,
                index,
                stamp,
                bid[index],
                ask[index],
                float(atr[index - 1]),
                equity,
                completed,
                aligned_1h[index],
                aligned_4h[index],
                htf_mode,
                costs,
                exit_on_opposite_flip,
            )
            pending_side = None
            if opened[0] == "opened" and isinstance(opened[1], _Position):
                position = opened[1]
                same_bar = _exit_on_bar(position, bid[index], ask[index], exit_index=index, exit_time=stamp.isoformat())
                if same_bar is not None:
                    realized += same_bar[0]
                    trades.append(same_bar[1])
                    completed += 1
                    position = None
                    closed_this_bar = True
            elif opened[0] == "skipped_min_lot":
                skipped_min_lot += 1
            elif opened[0] in {"blocked_1h", "blocked_4h", "missing_htf"}:
                skipped_filter += 1
            elif opened[0] == "skipped":
                skipped_other += 1
        elif pending_side is not None:
            pending_side = None
        if index > 0 and np.isfinite(direction[index]) and np.isfinite(direction[index - 1]):
            if float(direction[index]) != float(direction[index - 1]):
                flipped = _side_for_direction(float(direction[index]))
                if flipped is not None and position is not None and flipped != position.side:
                    if exit_on_opposite_flip:
                        pending_flip_exit = True
                elif flipped is not None and position is None:
                    pending_side = flipped
        equity = mark(index)
        if equity > peak:
            peak = equity
        drawdown = peak - equity
        if drawdown > max_dd:
            max_dd = drawdown
            max_dd_pct = (drawdown / peak) if peak > 0 else 0.0
        previous_equity = equity
        curve.append(equity)
    if position is not None:
        last_time = datetime.fromtimestamp(int(times[-1]), tz=UTC).isoformat()
        forced = _flatten(
            position,
            float(bid[-1, 3]),
            float(ask[-1, 3]),
            "end_of_data",
            exit_index=int(times.shape[0]) - 1,
            exit_time=last_time,
        )
        realized += forced[0]
        trades.append(forced[1])
        curve[-1] = cash_equity()
    ending = curve[-1] if curve else start_cash
    label = "hypertrend_flip"
    if htf_mode:
        label = f"{label}_{htf_mode}"
    if exit_on_opposite_flip:
        label = "hypertrend_flip_exit_1h+4h"
    return {
        "mode": label,
        "entry": "hypertrend_average_flip",
        "htf_mode": htf_mode or "none",
        "exit_on_opposite_flip": exit_on_opposite_flip,
        "orders_sent": False,
        "trades": len(trades),
        "starting_balance": start_cash,
        "daily_loss_cap": float(daily_loss_cap),
        "net_pnl": ending - start_cash,
        "ending_equity": ending,
        "max_drawdown": max_dd,
        "max_drawdown_pct_of_peak": max_dd_pct,
        "skipped_min_lot": skipped_min_lot,
        "skipped_filter": skipped_filter,
        "skipped_other": skipped_other,
        "halted": halted,
        "equity_curve": curve,
        "trade_list": trades,
        "cost_label": costs.label,
    }


def _side_for_direction(direction: float) -> str | None:
    if direction > 0:
        return "buy"
    if direction < 0:
        return "sell"
    return None


def _open_at_next_bar(
    side: str,
    index: int,
    stamp: datetime,
    bid_bar: np.ndarray,
    ask_bar: np.ndarray,
    atr: float,
    equity: float,
    completed: int,
    direction_1h: int | None,
    direction_4h: int | None,
    htf_mode: str | None,
    costs: CostAssumptions,
    flip_exit: bool,
) -> tuple[str, _Position | None]:
    if htf_mode is not None:
        verdict = entry_agrees(side, htf_mode, direction_1h, direction_4h)
        if verdict != "agree":
            return verdict, None
    if not np.isfinite(atr) or atr <= 0:
        return "skipped", None
    fill = float(ask_bar[0]) if side == "buy" else float(bid_bar[0])
    distance = atr * float(ATR_MULTIPLE)
    spec = InstrumentSpec(
        name="ASSUMED_XAUUSD_NOT_GATESFX",
        lot_size=_money(costs.contract_oz),
        lot_step=_money(costs.lot_step),
        min_lot=_money(costs.min_lot),
        max_lot=_money(costs.max_lot),
        tick_size=_money(costs.tick_size),
        tick_cost=_money(costs.tick_cost_per_lot),
        leverage=_money(costs.leverage),
        quoting_currency="USD",
        account_currency="USD",
        symbol_status="FULLY_OPEN",
        instrument_type="FOREX",
        source="ASSUMPTION_NOT_GATESFX",
    )
    decision = size_by_risk(
        equity=_money(equity),
        entry=_money(fill),
        stop=_money(fill - distance),
        spec=spec,
        risk_fraction=RISK_FRACTION,
        max_notional_fraction=_money(costs.leverage),
    )
    if not decision.accepted or decision.lots is None:
        if decision.reason == "below_min_lot" and decision.binding_constraint == "account_risk":
            return "skipped_min_lot", None
        return "skipped", None
    lots = float(decision.lots)
    ounces = lots * costs.contract_oz
    stop = fill - distance if side == "buy" else fill + distance
    margin = float(decision.margin or Decimal("0"))
    if margin <= 0:
        return "skipped", None
    if flip_exit:
        target = fill + FAR_TARGET if side == "buy" else fill - FAR_TARGET
        has_target = False
        rate = 0.0
    else:
        rate_decimal = rate_for_completed_count(completed)
        rate = float(rate_decimal)
        move = float(rate_decimal * _money(margin)) / ounces
        target = fill + move if side == "buy" else fill - move
        has_target = True
    return "opened", _Position(
        side=side,
        lots=lots,
        ounces=ounces,
        entry=fill,
        stop=stop,
        target=target,
        entry_index=index,
        entry_time=stamp.isoformat(),
        rate=rate,
        margin=margin,
        commission=2.0 * lots * costs.commission_per_side_per_lot,
        has_target=has_target,
    )


def _exit_at_open(
    position: _Position, bid_bar: np.ndarray, ask_bar: np.ndarray, index: int, exit_time: str
) -> tuple[float, dict[str, object]]:
    """Opposite-flip exit at the next open. A stop gap at that open wins."""

    if position.side == "buy":
        open_ = float(bid_bar[0])
        if open_ <= position.stop:
            price, reason = open_, "stop_gap"
        else:
            price, reason = open_, "hypertrend_flip"
    else:
        open_ = float(ask_bar[0])
        if open_ >= position.stop:
            price, reason = open_, "stop_gap"
        else:
            price, reason = open_, "hypertrend_flip"
    if position.side == "buy":
        pnl = (price - position.entry) * position.ounces - position.commission
    else:
        pnl = (position.entry - price) * position.ounces - position.commission
    trade = {
        "side": position.side,
        "entry_time": position.entry_time,
        "entry_index": position.entry_index,
        "exit_time": exit_time,
        "exit_index": index,
        "entry": position.entry,
        "exit": price,
        "stop_distance": abs(position.entry - position.stop),
        "target_distance": None,
        "reason": reason,
        "ambiguous_path": False,
        "path_kind_before_rule": reason,
        "resolution": "next_open_after_opposite_flip",
        "pnl": pnl,
        "lots": position.lots,
        "margin": position.margin,
        "target_rate": position.rate,
        "order_sent": False,
    }
    return pnl, trade
