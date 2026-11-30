"""Backtest-only rejection pullback. It does not change the bot's entries.

The rules are fixed from the earlier full-sample findings: the 1-hour and
4-hour trend filter stayed, raw band touches did not, and the margin target
was closer than the stop. This module does not send an order.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

import numpy as np

from ashtar_bot.historical_backtest import CostAssumptions, _align, _mid_candles, _money
from ashtar_bot.htf import aggregate_closed, direction_series, entry_agrees
from ashtar_bot.indicators import atr_nz, gaussian_weights, hypertrend, nw_bands
from ashtar_bot.models import KERNEL_LENGTH
from ashtar_bot.nwe import endpoint_from_weights
from ashtar_bot.risk import InstrumentSpec, size_by_risk
from ashtar_bot.risk_profile import (
    ATR_MULTIPLE,
    PROPOSED_DAILY_LOSS_CAP,
    RISK_FRACTION,
    STARTING_BALANCE,
    entries_allowed,
)

WIDTH = KERNEL_LENGTH - 2
NY = ZoneInfo("America/New_York")
RANGE_ATR_LIMIT = 2.0


@dataclass
class _Open:
    side: str
    lots: float
    lots_left: float
    entry: float
    stop: float
    breakeven: float
    r_distance: float
    entry_index: int
    entry_time: str
    armed: bool
    banked: float
    partial_lots: float


def run_pullback_backtest(
    times: np.ndarray,
    bid: np.ndarray,
    ask: np.ndarray,
    *,
    costs: CostAssumptions,
    starting_balance: Decimal = STARTING_BALANCE,
    daily_loss_cap: Decimal = PROPOSED_DAILY_LOSS_CAP,
    entry_not_before: datetime | None = None,
    entry_not_after: datetime | None = None,
    commission_per_lot_round_turn: float = 0.0,
) -> dict[str, object]:
    """Rejection of the snapshot band, confirmed on the close, filled next open."""

    if bid.shape != ask.shape or bid.shape[0] != times.shape[0] or bid.shape[1] != 4:
        raise ValueError("bid and ask M5 arrays must align")
    mid_o = (bid[:, 0] + ask[:, 0]) / 2.0
    mid_h = (bid[:, 1] + ask[:, 1]) / 2.0
    mid_l = (bid[:, 2] + ask[:, 2]) / 2.0
    mid_c = (bid[:, 3] + ask[:, 3]) / 2.0
    bands = nw_bands(mid_c, 8.0, 3.0)
    residual = np.abs(mid_c - bands.estimate)
    atr = atr_nz(mid_h, mid_l, mid_c, 14)
    weights = gaussian_weights(8.0, KERNEL_LENGTH)
    denominator = float(weights.sum())
    trend = hypertrend(mid_h, mid_l, mid_c, multiplier=5.0, slope=14.0, width=0.8, atr_length=200)
    direction = trend.direction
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
    position: _Open | None = None
    pending: str | None = None
    pending_flip = False
    trades: list[dict[str, object]] = []
    skipped_min_lot = 0
    skipped_filter = 0
    skipped_session = 0
    skipped_volatility = 0
    curve: list[float] = []
    last_bid_close = float(bid[0, 3])
    last_ask_close = float(ask[0, 3])
    commission = commission_per_lot_round_turn

    def cash_equity() -> float:
        return realized + start_cash

    def mark(index: int) -> float:
        if position is None:
            return cash_equity()
        price = float(bid[index, 3]) if position.side == "buy" else float(ask[index, 3])
        open_pnl = (price - position.entry) * position.lots_left * costs.contract_oz
        if position.side == "sell":
            open_pnl = -open_pnl
        return cash_equity() + position.banked + open_pnl

    for index in range(int(times.shape[0])):
        stamp = datetime.fromtimestamp(int(times[index]), tz=UTC)
        key = stamp.date().isoformat()
        if key != day_key:
            day_key = key
            day_anchor = previous_equity
        if entry_not_after is not None and stamp >= entry_not_after:
            if position is not None:
                realized += _finish(
                    position, last_bid_close, last_ask_close, "end_of_window", commission, costs, trades, index - 1, ""
                )
                position = None
                if curve:
                    curve[-1] = realized + start_cash
            break
        closed_this_bar = False
        if position is not None and pending_flip and index > position.entry_index:
            realized += _exit_flip_or_stop(position, bid[index], ask[index], commission, costs, trades, index, stamp.isoformat())
            position = None
            pending_flip = False
            closed_this_bar = True
        elif position is not None and index >= position.entry_index:
            outcome = _protect(position, bid[index], ask[index], commission, costs)
            if outcome == "stop":
                realized += _close_at_stop(position, bid[index], ask[index], commission, costs, trades, index, stamp.isoformat())
                position = None
                closed_this_bar = True
            elif outcome == "one_r":
                _take_one_r(position, bid[index], ask[index], commission, costs)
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
            price = float(bid[index, 3]) if position.side == "buy" else float(ask[index, 3])
            realized += _finish(position, price, price, reason, commission, costs, trades, index, stamp.isoformat())
            position = None
            pending_flip = False
            equity = cash_equity()
            closed_this_bar = True
        if reason == "emergency_drawdown_cutoff":
            halted = True
        in_window = entry_not_before is None or stamp >= entry_not_before
        if pending is not None and position is None and not closed_this_bar and not halted and allowed and in_window:
            if _ny_open(stamp):
                skipped_session += 1
            else:
                opened = _open_position(
                    pending, index, stamp, bid[index], ask[index], float(atr[index - 1]), equity,
                    aligned_1h[index], aligned_4h[index], costs,
                )
                if opened[0] == "opened" and isinstance(opened[1], _Open):
                    position = opened[1]
                    outcome = _protect(position, bid[index], ask[index], commission, costs)
                    if outcome == "stop":
                        realized += _close_at_stop(
                            position, bid[index], ask[index], commission, costs, trades, index, stamp.isoformat()
                        )
                        position = None
                        closed_this_bar = True
                    elif outcome == "one_r":
                        _take_one_r(position, bid[index], ask[index], commission, costs)
                elif opened[0] == "skipped_min_lot":
                    skipped_min_lot += 1
                elif opened[0] in {"blocked_1h", "blocked_4h", "missing_htf"}:
                    skipped_filter += 1
            pending = None
        elif pending is not None:
            pending = None
        if position is None and not closed_this_bar and index >= WIDTH and index + 1 < times.shape[0]:
            signal = _rejection(
                index, mid_o, mid_h, mid_l, mid_c, bid[index], ask[index], residual, weights, denominator, float(atr[index - 1])
            )
            if signal == "volatility":
                skipped_volatility += 1
            elif signal in {"buy", "sell"}:
                pending = signal
        if position is not None and index > 0 and np.isfinite(direction[index]) and np.isfinite(direction[index - 1]):
            if float(direction[index]) != float(direction[index - 1]):
                flipped = "buy" if float(direction[index]) > 0 else "sell" if float(direction[index]) < 0 else ""
                if flipped and flipped != position.side:
                    pending_flip = True
        equity = mark(index)
        if equity > peak:
            peak = equity
        drawdown = peak - equity
        if drawdown > max_dd:
            max_dd = drawdown
            max_dd_pct = (drawdown / peak) if peak > 0 else 0.0
        previous_equity = equity
        last_bid_close = float(bid[index, 3])
        last_ask_close = float(ask[index, 3])
        curve.append(equity)
    if position is not None:
        price = last_bid_close if position.side == "buy" else last_ask_close
        realized += _finish(position, price, price, "end_of_data", commission, costs, trades, int(times.shape[0]) - 1, "")
        if curve:
            curve[-1] = realized + start_cash
    ending = curve[-1] if curve else start_cash
    return {
        "strategy": "rejection_pullback",
        "orders_sent": False,
        "trades": len(trades),
        "starting_balance": start_cash,
        "net_pnl": ending - start_cash,
        "ending_equity": ending,
        "max_drawdown": max_dd,
        "max_drawdown_pct_of_peak": max_dd_pct,
        "skipped_min_lot": skipped_min_lot,
        "skipped_filter": skipped_filter,
        "skipped_session": skipped_session,
        "skipped_volatility": skipped_volatility,
        "halted": halted,
        "equity_curve": curve,
        "trade_list": trades,
        "commission_per_lot_round_turn": commission,
    }


def _rejection(
    index: int,
    mid_o: np.ndarray,
    mid_h: np.ndarray,
    mid_l: np.ndarray,
    mid_c: np.ndarray,
    bid_bar: np.ndarray,
    ask_bar: np.ndarray,
    residual: np.ndarray,
    weights: np.ndarray,
    denominator: float,
    atr: float,
) -> str | None:
    if not np.isfinite(atr) or atr <= 0:
        return None
    window = residual[index - WIDTH : index]
    if not np.isfinite(window).all():
        return None
    history = mid_c[:index]
    prior = float(window.sum())
    buy = _confirmed_buy(history, bid_bar, ask_bar, float(mid_o[index]), float(mid_c[index]), weights, denominator, prior)
    sell = _confirmed_sell(history, bid_bar, float(mid_o[index]), float(mid_c[index]), weights, denominator, prior)
    if buy and sell:
        return None
    if not buy and not sell:
        return None
    if float(mid_h[index] - mid_l[index]) > RANGE_ATR_LIMIT * atr:
        return "volatility"
    if buy:
        return "buy"
    return "sell"


def _confirmed_buy(
    history: np.ndarray,
    _bid_bar: np.ndarray,
    ask_bar: np.ndarray,
    mid_open: float,
    mid_close: float,
    weights: np.ndarray,
    denominator: float,
    prior: float,
) -> bool:
    _estimate, _upper, lower_open = endpoint_from_weights(history, float(ask_bar[0]), weights, denominator, prior, WIDTH, 3.0)
    _estimate, _upper, lower_low = endpoint_from_weights(history, float(ask_bar[2]), weights, denominator, prior, WIDTH, 3.0)
    touched = (np.isfinite(lower_open) and float(ask_bar[0]) <= lower_open) or (
        np.isfinite(lower_low) and float(ask_bar[2]) <= lower_low
    )
    _estimate, _upper, lower_close = endpoint_from_weights(history, mid_close, weights, denominator, prior, WIDTH, 3.0)
    return bool(touched and np.isfinite(lower_close) and mid_close > lower_close and mid_close > mid_open)


def _confirmed_sell(
    history: np.ndarray,
    bid_bar: np.ndarray,
    mid_open: float,
    mid_close: float,
    weights: np.ndarray,
    denominator: float,
    prior: float,
) -> bool:
    _estimate, upper_open, _lower = endpoint_from_weights(history, float(bid_bar[0]), weights, denominator, prior, WIDTH, 3.0)
    _estimate, upper_high, _lower = endpoint_from_weights(history, float(bid_bar[1]), weights, denominator, prior, WIDTH, 3.0)
    touched = (np.isfinite(upper_open) and float(bid_bar[0]) >= upper_open) or (
        np.isfinite(upper_high) and float(bid_bar[1]) >= upper_high
    )
    _estimate, upper_close, _lower = endpoint_from_weights(history, mid_close, weights, denominator, prior, WIDTH, 3.0)
    return bool(touched and np.isfinite(upper_close) and mid_close < upper_close and mid_close < mid_open)


def _open_position(
    side: str,
    index: int,
    stamp: datetime,
    bid_bar: np.ndarray,
    ask_bar: np.ndarray,
    atr: float,
    equity: float,
    direction_1h: int | None,
    direction_4h: int | None,
    costs: CostAssumptions,
) -> tuple[str, _Open | None]:
    verdict = entry_agrees(side, "1h+4h", direction_1h, direction_4h)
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
    stop = fill - distance if side == "buy" else fill + distance
    breakeven = float(bid_bar[0]) if side == "buy" else float(ask_bar[0])
    return "opened", _Open(
        side=side,
        lots=lots,
        lots_left=lots,
        entry=fill,
        stop=stop,
        breakeven=breakeven,
        r_distance=distance,
        entry_index=index,
        entry_time=stamp.isoformat(),
        armed=False,
        banked=0.0,
        partial_lots=0.0,
    )


def _protect(position: _Open, bid_bar: np.ndarray, ask_bar: np.ndarray, _commission: float, _costs: CostAssumptions) -> str | None:
    prices = bid_bar if position.side == "buy" else ask_bar
    open_, high, low = float(prices[0]), float(prices[1]), float(prices[2])
    stop_hit = open_ <= position.stop or low <= position.stop if position.side == "buy" else open_ >= position.stop or high >= position.stop
    if position.armed:
        return "stop" if stop_hit else None
    one_r = position.entry + position.r_distance if position.side == "buy" else position.entry - position.r_distance
    one_hit = open_ >= one_r or high >= one_r if position.side == "buy" else open_ <= one_r or low <= one_r
    if stop_hit and one_hit:
        return "stop"
    if stop_hit:
        return "stop"
    if one_hit:
        return "one_r"
    return None


def _take_one_r(position: _Open, bid_bar: np.ndarray, ask_bar: np.ndarray, commission: float, costs: CostAssumptions) -> None:
    one_r = position.entry + position.r_distance if position.side == "buy" else position.entry - position.r_distance
    open_ = float(bid_bar[0]) if position.side == "buy" else float(ask_bar[0])
    favorable_gap = open_ >= one_r if position.side == "buy" else open_ <= one_r
    fill = open_ if favorable_gap else one_r
    part = _half_lots(position.lots_left, costs.lot_step)
    if part > 0:
        position.banked += _leg_pnl(position, fill, part, commission, costs)
        position.partial_lots += part
        position.lots_left = round(position.lots_left - part, 2)
    position.stop = position.breakeven
    position.armed = True


def _exit_flip_or_stop(
    position: _Open,
    bid_bar: np.ndarray,
    ask_bar: np.ndarray,
    commission: float,
    costs: CostAssumptions,
    trades: list[dict[str, object]],
    index: int,
    exit_time: str,
) -> float:
    open_ = float(bid_bar[0]) if position.side == "buy" else float(ask_bar[0])
    through = open_ <= position.stop if position.side == "buy" else open_ >= position.stop
    if through:
        return _finish(position, open_, open_, "stop_gap", commission, costs, trades, index, exit_time)
    return _finish(position, open_, open_, "hypertrend_flip", commission, costs, trades, index, exit_time)


def _finish(
    position: _Open,
    bid_price: float,
    ask_price: float,
    reason: str,
    commission: float,
    costs: CostAssumptions,
    trades: list[dict[str, object]],
    index: int,
    exit_time: str,
) -> float:
    fill = bid_price if position.side == "buy" else ask_price
    final = _leg_pnl(position, fill, position.lots_left, commission, costs)
    total = position.banked + final
    trades.append(
        {
            "side": position.side,
            "entry_time": position.entry_time,
            "entry_index": position.entry_index,
            "exit_time": exit_time,
            "exit_index": index,
            "entry": position.entry,
            "exit": fill,
            "pnl": total,
            "reason": reason,
            "partial_lots": position.partial_lots,
            "armed_1r": position.armed,
            "lots": position.lots,
            "order_sent": False,
        }
    )
    return total


def _leg_pnl(position: _Open, fill: float, lots: float, commission: float, costs: CostAssumptions) -> float:
    if lots <= 0:
        return 0.0
    ounces = lots * costs.contract_oz
    gross = (fill - position.entry) * ounces if position.side == "buy" else (position.entry - fill) * ounces
    return gross - commission * lots


def _half_lots(lots: float, step: float) -> float:
    units = int((lots / 2) / step + 1e-9)
    half = round(units * step, 2)
    if half >= step and lots - half >= step - 1e-9:
        return half
    return 0.0


def _close_at_stop(
    position: _Open,
    bid_bar: np.ndarray,
    ask_bar: np.ndarray,
    commission: float,
    costs: CostAssumptions,
    trades: list[dict[str, object]],
    index: int,
    exit_time: str,
) -> float:
    price, _other = _stop_price(position, bid_bar, ask_bar)
    open_ = float(bid_bar[0]) if position.side == "buy" else float(ask_bar[0])
    gapped = open_ <= position.stop if position.side == "buy" else open_ >= position.stop
    if gapped:
        reason = "stop_gap"
    elif position.armed:
        reason = "breakeven"
    else:
        reason = "stop"
    return _finish(position, price, price, reason, commission, costs, trades, index, exit_time)


def _stop_price(position: _Open, bid_bar: np.ndarray, ask_bar: np.ndarray) -> tuple[float, float]:
    open_ = float(bid_bar[0]) if position.side == "buy" else float(ask_bar[0])
    through = open_ <= position.stop if position.side == "buy" else open_ >= position.stop
    price = open_ if through else position.stop
    return price, price


def _ny_open(stamp: datetime) -> bool:
    hour = stamp.astimezone(NY).hour
    return 8 <= hour <= 9
