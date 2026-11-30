"""Pine-reference broker emulator for completed 5-minute candles.

The assumptions that are not a certified TradingView replay are listed in
``REFERENCE_ASSUMPTIONS``. Costs default to zero. Overlays do not change
signals unless modification flags say so.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

import numpy as np

from ashtar_bot.indicators import (
    BoolArray,
    FloatArray,
    apply_signal_filters,
    crossover,
    crossunder,
    ema,
    hypertrend,
    nw_bands,
)
from ashtar_bot.models import (
    Candle,
    FillModel,
    ModificationFlags,
    PendingEntry,
    Position,
    Protective,
    RunState,
    StrategyParams,
)


@dataclass(frozen=True)
class Prepared:
    candles: tuple[Candle, ...]
    upper: FloatArray
    lower: FloatArray
    estimate: FloatArray
    buy: BoolArray
    sell: BoolArray
    ema1585: FloatArray
    ema170: FloatArray
    ema100: FloatArray
    ema610: FloatArray
    hyper_avg: FloatArray
    hyper_upper: FloatArray
    hyper_lower: FloatArray
    hyper_os: FloatArray
    hyper_hide: np.ndarray[tuple[int], np.dtype[np.bool_]]
    profile: str


def validate_candle_series(candles: list[Candle] | tuple[Candle, ...]) -> None:
    if not candles:
        raise ValueError("no candles")
    previous: Candle | None = None
    for candle in candles:
        candle.validate_shape()
        if not candle.complete:
            raise ValueError("reference replay refuses an incomplete candle")
        if previous is not None:
            delta = (candle.open_time - previous.open_time).total_seconds()
            if delta != 300:
                raise ValueError(
                    f"candle grid is not contiguous 5-minute UTC bars; gap or overlap at {candle.open_time.isoformat()}"
                )
        previous = candle


def prepare(
    candles: list[Candle] | tuple[Candle, ...],
    params: StrategyParams,
    modifications: ModificationFlags | None = None,
) -> Prepared:
    params.validate()
    flags = modifications or ModificationFlags()
    series = tuple(candles)
    validate_candle_series(series)
    close = np.array([item.close for item in series], dtype=np.float64)
    high = np.array([item.high for item in series], dtype=np.float64)
    low = np.array([item.low for item in series], dtype=np.float64)
    bands = nw_bands(close, params.h, params.mult)
    raw_buy = crossunder(close, bands.lower)
    raw_sell = crossover(close, bands.upper)
    ema1585 = ema(close, 1585)
    ema170 = ema(close, 170)
    ema100 = ema(close, 100)
    ema610 = ema(close, 610)
    trend = hypertrend(high, low, close)
    buy, sell = apply_signal_filters(
        raw_buy,
        raw_sell,
        close,
        ema170,
        trend.direction,
        enabled=flags.enabled,
        ema170_side=flags.ema170_side,
        hypertrend_alignment=flags.hypertrend_alignment,
    )
    profile = "strategy_modification" if flags.changes_signals else "pine_reference"
    return Prepared(
        candles=series,
        upper=bands.upper,
        lower=bands.lower,
        estimate=bands.estimate,
        buy=buy,
        sell=sell,
        ema1585=ema1585,
        ema170=ema170,
        ema100=ema100,
        ema610=ema610,
        hyper_avg=trend.average,
        hyper_upper=trend.upper,
        hyper_lower=trend.lower,
        hyper_os=trend.direction,
        hyper_hide=trend.hide,
        profile=profile,
    )


def _market_adjust(price: float, side: int, fill: FillModel) -> float:
    adverse = fill.spread_price / 2.0 + fill.slippage_price
    return price + adverse * float(side)


def _equity(state: RunState, mark: float, initial: float) -> float:
    unrealized = 0.0
    if state.position is not None:
        if state.position.side > 0:
            unrealized = (mark - state.position.avg_price) * state.position.qty
        else:
            unrealized = (state.position.avg_price - mark) * state.position.qty
    return initial + state.realized + unrealized


def _event(kind: str, candle: Candle, bar_index: int, **fields: object) -> dict[str, object]:
    payload: dict[str, object] = {
        "type": kind,
        "bar_index": bar_index,
        "time": candle.open_time.isoformat(),
    }
    payload.update(fields)
    return payload


@dataclass(frozen=True)
class ExitDecision:
    price: float
    kind: str
    ambiguous: bool
    path: str
    tie_break: str | None = None


def resolve_protective(
    side: int,
    open_: float,
    high: float,
    low: float,
    close: float,
    stop: float,
    limit: float,
) -> ExitDecision | None:
    """Resolve an already-armed stop and limit against one completed candle."""

    if side > 0:
        if not stop < limit:
            return ExitDecision(price=open_, kind="invalid_geometry", ambiguous=True, path="none")
        if open_ <= stop:
            return ExitDecision(price=open_, kind="stop_gap", ambiguous=False, path="open_gap")
        if open_ >= limit:
            return ExitDecision(price=open_, kind="target_gap", ambiguous=False, path="open_gap")
    else:
        if not limit < stop:
            return ExitDecision(price=open_, kind="invalid_geometry", ambiguous=True, path="none")
        if open_ >= stop:
            return ExitDecision(price=open_, kind="stop_gap", ambiguous=False, path="open_gap")
        if open_ <= limit:
            return ExitDecision(price=open_, kind="target_gap", ambiguous=False, path="open_gap")

    both = low <= stop <= high and low <= limit <= high
    dist_high = abs(high - open_)
    dist_low = abs(open_ - low)
    tie = dist_high == dist_low
    if tie and both:
        return ExitDecision(
            price=stop,
            kind="stop",
            ambiguous=True,
            path="tie",
            tie_break="stop_before_target",
        )
    if dist_high < dist_low:
        path = (open_, high, low, close)
        path_name = "open_high_low_close"
    else:
        path = (open_, low, high, close)
        path_name = "open_low_high_close" if not tie else "tie_single_level"
    hit = _first_level(path, stop, limit)
    if hit is None:
        return None
    return ExitDecision(price=hit[1], kind=hit[0], ambiguous=both, path=path_name, tie_break=hit[2])


def _first_level(
    path: tuple[float, float, float, float], stop: float, limit: float
) -> tuple[str, float, str | None] | None:
    for start, end in zip(path, path[1:], strict=False):
        hits: list[tuple[float, str, float]] = []
        for name, price in (("stop", stop), ("target", limit)):
            lo, hi = (start, end) if start <= end else (end, start)
            if lo <= price <= hi:
                hits.append((abs(price - start), name, price))
        if not hits:
            continue
        hits.sort()
        if len(hits) > 1 and hits[0][0] == hits[1][0]:
            stop_hit = next(item for item in hits if item[1] == "stop")
            return ("stop", stop_hit[2], "stop_before_target_same_distance")
        _distance, name, price = hits[0]
        return (name, price, None)
    return None


def _close_position(
    state: RunState,
    candle: Candle,
    bar_index: int,
    exit_price: float,
    kind: str,
    ambiguous: bool,
    path: str,
    tie_break: str | None,
    fill: FillModel,
) -> RunState:
    position = state.position
    assert position is not None
    exit_side = -position.side
    if kind in {"target"}:
        priced = exit_price
    elif kind == "invalid_geometry":
        return state
    else:
        priced = _market_adjust(exit_price, exit_side, fill)
    if position.side > 0:
        gross = (priced - position.avg_price) * position.qty
    else:
        gross = (position.avg_price - priced) * position.qty
    commission = fill.commission_per_side_per_unit * position.qty
    realized = state.realized + gross - commission
    events = state.events + (
        _event(
            "exit_filled",
            candle,
            bar_index,
            trade_id=position.trade_id,
            side="long" if position.side > 0 else "short",
            price=priced,
            theoretical_price=exit_price,
            qty=position.qty,
            pnl=gross - commission,
            reason=kind,
            intrabar_ambiguity=ambiguous,
            path=path,
            tie_break=tie_break,
        ),
    )
    return replace(state, realized=realized, position=None, protective=None, events=events)


def _open_position(
    state: RunState,
    candle: Candle,
    bar_index: int,
    pending: PendingEntry,
    fill: FillModel,
) -> RunState:
    priced = _market_adjust(candle.open, pending.side, fill)
    commission = fill.commission_per_side_per_unit * pending.qty
    events = state.events
    realized = state.realized
    position = state.position
    if position is not None:
        exit_side = -position.side
        close_price = _market_adjust(candle.open, exit_side, fill)
        if position.side > 0:
            gross = (close_price - position.avg_price) * position.qty
        else:
            gross = (position.avg_price - close_price) * position.qty
        close_commission = fill.commission_per_side_per_unit * position.qty
        realized = realized + gross - close_commission
        through_stop = False
        if state.protective is not None:
            if position.side > 0:
                through_stop = candle.open <= state.protective.stop
            else:
                through_stop = candle.open >= state.protective.stop
        events = events + (
            _event(
                "exit_filled",
                candle,
                bar_index,
                trade_id=position.trade_id,
                side="long" if position.side > 0 else "short",
                price=close_price,
                theoretical_price=candle.open,
                qty=position.qty,
                pnl=gross - close_commission,
                reason="reverse_at_next_open",
                intrabar_ambiguity=False,
                path="open",
                open_also_through_protective=through_stop,
            ),
        )
    realized -= commission
    opened = Position(
        side=pending.side,
        qty=pending.qty,
        avg_price=priced,
        entry_bar=bar_index,
        entry_time=candle.open_time.isoformat(),
        trade_id=pending.trade_id,
    )
    events = events + (
        _event(
            "entry_filled",
            candle,
            bar_index,
            trade_id=pending.trade_id,
            side="long" if pending.side > 0 else "short",
            price=priced,
            theoretical_price=candle.open,
            qty=pending.qty,
            signal_bar=pending.signal_bar,
            signal_close=pending.signal_close,
            reason="next_bar_open",
        ),
    )
    return replace(state, realized=realized, position=opened, pending=None, protective=None, events=events)


def step_bar(
    state: RunState,
    bar_index: int,
    candle: Candle,
    upper: float,
    lower: float,
    buy: bool,
    sell: bool,
    params: StrategyParams,
    fill: FillModel,
    *,
    entries_allowed: bool = True,
) -> tuple[RunState, str]:
    """Apply one completed bar. A repeated index does not create another order."""

    if state.halted:
        return state, "halted"
    if state.last_bar_index is None:
        if bar_index != 0:
            return state, "gap"
    elif bar_index == state.last_bar_index:
        return state, "duplicate"
    elif bar_index != state.last_bar_index + 1:
        return state, "gap"

    current = state
    if current.pending is not None:
        current = _open_position(current, candle, bar_index, current.pending, fill)
    elif (
        current.position is not None
        and current.protective is not None
        and current.protective.active_from_bar <= bar_index
    ):
        decision = resolve_protective(
            current.position.side,
            candle.open,
            candle.high,
            candle.low,
            candle.close,
            current.protective.stop,
            current.protective.limit,
        )
        if decision is not None and decision.kind != "invalid_geometry":
            current = _close_position(
                current,
                candle,
                bar_index,
                decision.price,
                decision.kind,
                decision.ambiguous,
                decision.path,
                decision.tie_break,
                fill,
            )
        elif decision is not None and current.protective is not None:
            protective_order = current.protective
            current = replace(
                current,
                events=current.events
                + (
                    _event(
                        "protective_not_filled",
                        candle,
                        bar_index,
                        reason="invalid_geometry",
                        stop=protective_order.stop,
                        limit=protective_order.limit,
                    ),
                ),
            )

    equity = _equity(current, candle.close, params.initial_capital)
    events = current.events
    pending = current.pending
    next_trade_id = current.next_trade_id

    signal_buy = buy
    signal_sell = sell
    if not entries_allowed and (signal_buy or signal_sell):
        events = events + (
            _event(
                "entry_blocked",
                candle,
                bar_index,
                reason="kill_switch_or_feed_gate",
                buy=signal_buy,
                sell=signal_sell,
            ),
        )
        signal_buy = False
        signal_sell = False

    if signal_buy and signal_sell:
        events = events + (_event("both_signals_last_wins", candle, bar_index, winner="short"),)
        signal_buy = False
        signal_sell = True

    def _queue(side: int) -> None:
        nonlocal events, pending, next_trade_id
        if current.position is not None and current.position.side == side:
            events = events + (
                _event(
                    "signal_ignored_same_direction",
                    candle,
                    bar_index,
                    side="long" if side > 0 else "short",
                ),
            )
            return
        if equity <= 0:
            events = events + (_event("entry_blocked", candle, bar_index, reason="non_positive_equity"),)
            return
        qty = equity * (params.qty_percent / 100.0) / candle.close
        if qty <= 0 or qty != qty:
            events = events + (_event("entry_blocked", candle, bar_index, reason="invalid_quantity"),)
            return
        pending = PendingEntry(
            side=side,
            qty=qty,
            signal_bar=bar_index,
            signal_time=candle.open_time.isoformat(),
            trade_id=next_trade_id,
            signal_close=candle.close,
        )
        next_trade_id += 1
        events = events + (
            _event(
                "entry_signaled",
                candle,
                bar_index,
                trade_id=pending.trade_id,
                side="long" if side > 0 else "short",
                qty=qty,
                equity=equity,
                signal_close=candle.close,
                reason="band_cross_confirmed_candle",
            ),
        )

    if signal_buy:
        _queue(1)
    elif signal_sell:
        _queue(-1)

    protective = current.protective
    if current.position is not None and np.isfinite(upper) and np.isfinite(lower):
        if current.position.side > 0:
            stop = current.position.avg_price * (1.0 - params.stop_loss_pct / 100.0)
            limit = float(upper) - params.buffer_points
        else:
            stop = current.position.avg_price * (1.0 + params.stop_loss_pct / 100.0)
            limit = float(lower) + params.buffer_points
        protective = Protective(
            stop=stop,
            limit=limit,
            active_from_bar=bar_index + 1,
            placed_bar=bar_index,
        )
        events = events + (
            _event(
                "exit_armed",
                candle,
                bar_index,
                trade_id=current.position.trade_id,
                stop=stop,
                limit=limit,
                active_from_bar=bar_index + 1,
                stop_is_price_percent=True,
                buffer_price_units=params.buffer_points,
            ),
        )
    elif current.position is None:
        protective = None

    updated = replace(
        current,
        pending=pending,
        protective=protective,
        events=events,
        last_bar_index=bar_index,
        next_trade_id=next_trade_id,
        equity_curve=current.equity_curve + (equity,),
    )
    return updated, "applied"


def replay(
    prepared: Prepared,
    params: StrategyParams,
    fill: FillModel | None = None,
    *,
    entries_allowed: bool = True,
) -> RunState:
    costs = fill or FillModel()
    costs.validate()
    params.validate()
    state = RunState()
    for index, candle in enumerate(prepared.candles):
        upper = float(prepared.upper[index])
        lower = float(prepared.lower[index])
        state, status = step_bar(
            state,
            index,
            candle,
            upper,
            lower,
            bool(prepared.buy[index]),
            bool(prepared.sell[index]),
            params,
            costs,
            entries_allowed=entries_allowed,
        )
        if status not in {"applied", "duplicate"}:
            raise RuntimeError(f"replay stopped with {status} at {index}")
    return state


def run_reference(
    candles: list[Candle] | tuple[Candle, ...],
    params: StrategyParams | None = None,
    fill: FillModel | None = None,
    modifications: ModificationFlags | None = None,
    *,
    entries_allowed: bool = True,
) -> tuple[Prepared, RunState]:
    settings = params or StrategyParams()
    prepared = prepare(candles, settings, modifications)
    state = replay(prepared, settings, fill, entries_allowed=entries_allowed)
    return prepared, state
