"""JSON contract consumed by the local dashboard."""

from __future__ import annotations

import math
from collections.abc import Iterable
from decimal import Decimal

from ashtar_bot import BANNER
from ashtar_bot.models import (
    BROKER_DIFFERENCES,
    REFERENCE_ASSUMPTIONS,
    Candle,
    FillModel,
    ModificationFlags,
    RiskCaps,
    StrategyParams,
)
from ashtar_bot.risk import example_instrument_payload, parse_instrument, size_by_risk
from ashtar_bot.simulate import Prepared, RunState, run_reference


def _num(value: float) -> float | None:
    if not math.isfinite(value):
        return None
    return round(float(value), 6)


def _series(values: Iterable[float]) -> list[float | None]:
    return [_num(float(item)) for item in values]


def narrate(event: dict[str, object]) -> str:
    kind = str(event.get("type"))
    side = str(event.get("side") or "")
    if kind == "entry_signaled":
        if side == "long":
            return (
                "Confirmed candle closed under the lower band. A long is queued for the next "
                "candle's open. Reference size is percent of equity in price units. Nothing is sent."
            )
        return (
            "Confirmed candle closed over the upper band. A short is queued for the next "
            "candle's open. Nothing is sent."
        )
    if kind == "entry_filled":
        return (
            f"Reference fill at the next candle open ({event.get('price')}). "
            "The entry candle is not protected yet. Pine's default historical timing is the next open; "
            "this was not matched to a TradingView export."
        )
    if kind == "exit_armed":
        return (
            f"Stop {event.get('stop')} is anchored to the entry fill and is a percent of that "
            f"price, not a percent of the account. Target {event.get('limit')} is the band "
            f"plus or minus {event.get('buffer_price_units')} price units. "
            f"It can fill from bar {event.get('active_from_bar')} onward."
        )
    if kind == "exit_filled":
        ambiguous = " Intrabar path was ambiguous." if event.get("intrabar_ambiguity") else ""
        tie = f" Tie-break: {event.get('tie_break')}." if event.get("tie_break") else ""
        return f"Exit {event.get('reason')} at {event.get('price')}.{ambiguous}{tie}"
    if kind == "signal_ignored_same_direction":
        return "Same-direction cross ignored. Reference pyramiding is 0, so size is not added."
    if kind == "entry_blocked":
        return f"Entry blocked ({event.get('reason')}). No new order was created."
    if kind == "both_signals_last_wins":
        return "Buy and sell were both true. The script places the short last, so the short is the pending order."
    if kind == "protective_not_filled":
        return "Stop and target were not on opposite sides of the market, so no fill was invented."
    return kind.replace("_", " ")


def _trades(events: tuple[dict[str, object], ...] | list[dict[str, object]]) -> list[dict[str, object]]:
    open_trades: dict[int, dict[str, object]] = {}
    closed: list[dict[str, object]] = []
    for event in events:
        kind = event.get("type")
        trade_id = event.get("trade_id")
        if kind == "entry_filled" and isinstance(trade_id, int):
            open_trades[trade_id] = {
                "id": trade_id,
                "side": event.get("side"),
                "qty": event.get("qty"),
                "entry_time": event.get("time"),
                "entry_price": event.get("price"),
                "entry_bar": event.get("bar_index"),
                "signal_bar": event.get("signal_bar"),
                "exit_time": None,
                "exit_price": None,
                "exit_reason": None,
                "pnl": None,
                "intrabar_ambiguity": False,
                "status": "open",
            }
        elif kind == "exit_filled" and isinstance(trade_id, int) and trade_id in open_trades:
            trade = open_trades.pop(trade_id)
            pnl_raw = event.get("pnl")
            trade.update(
                {
                    "exit_time": event.get("time"),
                    "exit_price": event.get("price"),
                    "exit_reason": event.get("reason"),
                    "pnl": _num(float(pnl_raw)) if isinstance(pnl_raw, (int, float)) else None,
                    "intrabar_ambiguity": bool(event.get("intrabar_ambiguity")),
                    "status": "closed",
                }
            )
            closed.append(trade)
    closed.extend(open_trades.values())
    return closed


def _guarded_preview(events: list[dict[str, object]], params: StrategyParams) -> list[dict[str, object]]:
    caps = RiskCaps()
    payload = example_instrument_payload()
    previews: list[dict[str, object]] = []
    for event in events:
        if event.get("type") != "entry_signaled":
            continue
        close = event.get("signal_close")
        side = str(event.get("side"))
        if not isinstance(close, (int, float)):
            continue
        entry = Decimal(str(close))
        if side == "long":
            stop = entry * (Decimal("1") - Decimal(str(params.stop_loss_pct)) / Decimal("100"))
            target_note = (
                "target is not known from the signal close without the band; preview checks the stop side only"
            )
            target = entry * Decimal("1.01")
        else:
            stop = entry * (Decimal("1") + Decimal(str(params.stop_loss_pct)) / Decimal("100"))
            target = entry * Decimal("0.99")
            target_note = (
                "short target placeholder is 1 percent inside the close so the price geometry can be checked; "
                "it is not the band"
            )
        spec, spec_reason = parse_instrument(
            payload,
            price=entry,
            account_currency="USD",
            source="EXAMPLE_ONLY_NOT_A_GATESFX_SPEC",
        )
        if spec is None:
            previews.append({"trade_id": event.get("trade_id"), "accepted": False, "reason": spec_reason})
            continue
        # Equity at the signal is on the event. Fall back to initial capital.
        equity_raw = event.get("equity")
        equity = (
            Decimal(str(equity_raw)) if isinstance(equity_raw, (int, float)) else Decimal(str(params.initial_capital))
        )
        decision = size_by_risk(
            equity=equity,
            entry=entry,
            stop=stop,
            spec=spec,
            risk_fraction=caps.max_account_risk_fraction,
            max_notional_fraction=caps.max_notional_fraction,
        )
        previews.append(
            {
                "trade_id": event.get("trade_id"),
                "label": "user_unapproved_proposed_caps",
                "instrument": "EXAMPLE_ONLY_NOT_A_GATESFX_SPEC",
                "estimated_at": "signal_close",
                "lookahead": False,
                "entry": format(entry, "f"),
                "stop": format(stop, "f"),
                "target_note": target_note,
                "illustrative_target": format(target, "f"),
                "accepted": decision.accepted,
                "reason": decision.reason,
                "lots": None if decision.lots is None else format(decision.lots, "f"),
                "units": None if decision.units is None else format(decision.units, "f"),
                "raw_lots": None if decision.raw_lots is None else format(decision.raw_lots, "f"),
                "actual_risk_cash": None
                if decision.actual_risk_cash is None
                else format(decision.actual_risk_cash, "f"),
                "binding_constraint": decision.binding_constraint,
                "qty_submitted": None,
                "transmission": "disarmed",
            }
        )
    return previews


def build_report(
    candles: list[Candle],
    *,
    origin: str,
    label: str,
    params: StrategyParams | None = None,
    fill: FillModel | None = None,
    modifications: ModificationFlags | None = None,
    entries_allowed: bool = True,
) -> dict[str, object]:
    if origin not in {"synthetic", "user_csv"}:
        raise ValueError("data origin must be synthetic or user_csv")
    settings = params or StrategyParams()
    costs = fill or FillModel()
    flags = modifications or ModificationFlags()
    prepared, state = run_reference(
        candles,
        settings,
        costs,
        flags,
        entries_allowed=entries_allowed,
    )
    return _pack(
        prepared,
        state,
        origin=origin,
        label=label,
        params=settings,
        fill=costs,
        flags=flags,
        entries_allowed=entries_allowed,
    )


def _pack(
    prepared: Prepared,
    state: RunState,
    *,
    origin: str,
    label: str,
    params: StrategyParams,
    fill: FillModel,
    flags: ModificationFlags,
    entries_allowed: bool,
) -> dict[str, object]:
    candles_out: list[dict[str, object]] = []
    for candle in prepared.candles:
        candles_out.append(
            {
                "time": candle.open_time.isoformat(),
                "open": _num(candle.open),
                "high": _num(candle.high),
                "low": _num(candle.low),
                "close": _num(candle.close),
            }
        )
    events = [{**event, "text": narrate(event)} for event in state.events]
    trades = _trades(events)
    closed_pnl = 0.0
    for trade in trades:
        pnl = trade.get("pnl")
        if trade.get("status") == "closed" and isinstance(pnl, float):
            closed_pnl += pnl
    equity = list(state.equity_curve)
    ending = equity[-1] if equity else params.initial_capital
    peak = params.initial_capital
    max_drawdown = 0.0
    for value in equity:
        peak = max(peak, value)
        max_drawdown = max(max_drawdown, peak - value)
    last = prepared.candles[-1]
    position = None if state.position is None else state.position.to_dict()
    return {
        "schema_version": 1,
        "banner": BANNER,
        "data_origin": origin,
        "data_label": label,
        "synthetic": origin == "synthetic",
        "connection": "OFFLINE",
        "orders_disarmed": True,
        "broker_transmission_enabled": False,
        "kill_switch_default": True,
        "profile": prepared.profile,
        "entries_allowed_in_this_run": entries_allowed,
        "params": {
            "h": params.h,
            "mult": params.mult,
            "buffer_points": params.buffer_points,
            "stop_loss_pct": params.stop_loss_pct,
            "stop_loss_meaning": "percent of entry price, not percent of account",
            "qty_percent": params.qty_percent,
            "qty_meaning": "reference notional as a percent of equity, not a broker risk model",
            "initial_capital": params.initial_capital,
        },
        "fill_model": {
            "label": fill.label,
            "spread_price": fill.spread_price,
            "slippage_price": fill.slippage_price,
            "commission_per_side_per_unit": fill.commission_per_side_per_unit,
        },
        "modifications": {
            "enabled": flags.enabled,
            "ema170_side": flags.ema170_side,
            "hypertrend_alignment": flags.hypertrend_alignment,
            "changes_signals": flags.changes_signals,
        },
        "warmup": {
            "first_band_index": 997,
            "first_band_bar_number": 998,
            "first_cross_index": 998,
            "first_cross_bar_number": 999,
            "bars_loaded": len(prepared.candles),
            "cross_possible": len(prepared.candles) > 998,
        },
        "latest_confirmed_candle": candles_out[-1],
        "next_evaluation": {
            "earliest_open": last.close_time.isoformat(),
            "text": (
                "The next evaluation is the following completed 5-minute candle. "
                "This clock is the synthetic or imported series, not a live feed, and it does not trade every candle."
            ),
        },
        "account": {
            "virtual_balance": _num(ending),
            "initial_capital": params.initial_capital,
            "closed_pnl": _num(closed_pnl),
            "max_drawdown_cash": _num(max_drawdown),
            "open_position": position,
            "accounting_note": (
                "These numbers are the reference accounting identity on this path. "
                "They are not a performance record, not a forecast, and not GatesFX P&L."
            ),
        },
        "candles": candles_out,
        "bands": {
            "estimate": _series(prepared.estimate.tolist()),
            "upper": _series(prepared.upper.tolist()),
            "lower": _series(prepared.lower.tolist()),
        },
        "overlays": {
            "ema1585": _series(prepared.ema1585.tolist()),
            "ema170": _series(prepared.ema170.tolist()),
            "ema100": _series(prepared.ema100.tolist()),
            "ema610": _series(prepared.ema610.tolist()),
            "hyper_avg": _series(prepared.hyper_avg.tolist()),
            "hyper_upper": _series(prepared.hyper_upper.tolist()),
            "hyper_lower": _series(prepared.hyper_lower.tolist()),
            "hyper_os": _series(prepared.hyper_os.tolist()),
            "hyper_hide": [bool(item) for item in prepared.hyper_hide.tolist()],
        },
        "signals": {
            "buy": [bool(item) for item in prepared.buy.tolist()],
            "sell": [bool(item) for item in prepared.sell.tolist()],
        },
        "equity_curve": [_num(item) for item in equity],
        "trades": trades,
        "ledger": events,
        "guarded_preview": _guarded_preview(events, params),
        "assumptions": list(REFERENCE_ASSUMPTIONS),
        "broker_differences": list(BROKER_DIFFERENCES),
        "gates": {
            "connection": "OFFLINE",
            "orders_disarmed": True,
            "kill_switch_engaged_for_broker": True,
            "arming_available": False,
        },
    }


def max_drawdown(equity: list[float]) -> float:
    peak = equity[0] if equity else 0.0
    worst = 0.0
    for value in equity:
        peak = max(peak, value)
        worst = max(worst, peak - value)
    return worst
