"""Dashboard payload for the unarmed Gold M5 research view.

The chart uses the first-script bandwidth, h=8 and mult=3. ASHTAR's h=11, mult=1
crosses, 5% price stop, and 100% equity size stay in an inactive section.
"""

from __future__ import annotations

import math
from decimal import Decimal

import numpy as np

from ashtar_bot import BANNER
from ashtar_bot.htf import (
    DEFAULT_HTF_MODE,
    HTF_METHODS,
    aggregate_closed,
    direction_as_of,
    direction_series,
    entry_agrees,
)
from ashtar_bot.indicators import atr_nz, ema, hypertrend, sma
from ashtar_bot.models import BROKER_DIFFERENCES, Candle
from ashtar_bot.nwe import (
    ENTRY_BAND_SOURCE,
    FIRST_SCRIPT_H,
    FIRST_SCRIPT_MULT,
    bands_for_entries,
    repainting_curve,
)
from ashtar_bot.position_policy import apply_position_policy
from ashtar_bot.preflight import preflight
from ashtar_bot.report import build_report
from ashtar_bot.risk_profile import (
    ATR_MULTIPLE,
    PROPOSED_DAILY_LOSS_CAP,
    RISK_FRACTION,
    STARTING_BALANCE,
    atr_distance,
)
from ashtar_bot.simulate import validate_candle_series
from ashtar_bot.studio_status import studio_status
from ashtar_bot.targets import SCHEDULE, rate_for_completed_count
from ashtar_bot.timeframes import DEFAULT_ENTRY_TIMEFRAME, aggregate_candles, entry_bar_duration, minutes_for
from ashtar_bot.touch import snapshot_touches

ARM_BLOCKERS = (
    "gatesfx_demo_account_unverified",
    "gatesfx_demo_margin_unverified",
    "gatesfx_demo_spread_unverified",
    "gatesfx_demo_fees_unverified",
    "gatesfx_demo_min_lot_unverified",
)


def _native_spacing(candles: list[Candle]) -> int:
    if len(candles) < 2:
        return 0
    return int((candles[1].open_time - candles[0].open_time).total_seconds())


def _num(value: float) -> float | None:
    if not math.isfinite(value):
        return None
    return round(float(value), 6)


def _series(values: np.ndarray) -> list[float | None]:
    return [_num(float(item)) for item in values]


def build_research_report(
    candles: list[Candle],
    *,
    origin: str,
    label: str,
    h: float = FIRST_SCRIPT_H,
    mult: float = FIRST_SCRIPT_MULT,
    entry_timeframe: str = DEFAULT_ENTRY_TIMEFRAME,
) -> dict[str, object]:
    if origin not in {"synthetic", "user_csv"}:
        raise ValueError("data origin must be synthetic or user_csv")
    inactive: dict[str, object]
    native = _native_spacing(candles)
    if entry_timeframe == "1m" or (entry_timeframe == "1h" and native == 3600):
        expected = 60 if entry_timeframe == "1m" else 3600
        if native not in {0, expected}:
            raise ValueError("1-minute and native 1-hour entries are not built by splitting longer bars")
        inactive = {"account": None, "trades": []}
        entry_candles, dropped_buckets = list(candles), 0
    else:
        validate_candle_series(candles)
        inactive = build_report(candles, origin=origin, label=label)
        entry_candles, dropped_buckets = aggregate_candles(candles, entry_timeframe)
    if not entry_candles:
        raise ValueError("no complete entry-timeframe bars")
    bar_minutes = minutes_for(entry_timeframe)
    candles = entry_candles
    close = np.array([item.close for item in candles], dtype=np.float64)
    high = np.array([item.high for item in candles], dtype=np.float64)
    low = np.array([item.low for item in candles], dtype=np.float64)
    snapshot = bands_for_entries(close, h, mult)
    repaint = repainting_curve(close, h)
    repaint_residual = np.abs(close - repaint)
    repaint_mae = _finite_mean_band(repaint, repaint_residual, mult)
    touches = snapshot_touches(high, low, close, h, mult)
    atr = atr_nz(high, low, close, 14)
    latest_atr = float(atr[-1]) if atr.shape[0] else float("nan")
    distance = atr_distance(None if not math.isfinite(latest_atr) else Decimal(str(round(latest_atr, 6))))
    trend = hypertrend(high, low, close)
    inactive_account = inactive.get("account")
    inactive_trades = inactive.get("trades")
    inactive_trade_count = len(inactive_trades) if isinstance(inactive_trades, list) else 0
    last = candles[-1]
    candle_rows = [
        {
            "time": item.open_time.isoformat(),
            "open": _num(item.open),
            "high": _num(item.high),
            "low": _num(item.low),
            "close": _num(item.close),
        }
        for item in candles
    ]
    htf_mode = DEFAULT_HTF_MODE
    bars_1h = aggregate_closed(candles, 60, bar_minutes)
    bars_4h = aggregate_closed(candles, 240, bar_minutes)
    dir_1h = direction_series(bars_1h, "hypertrend")
    dir_4h = direction_series(bars_4h, "hypertrend")
    agrees = {
        touch.index: entry_agrees(
            touch.kind if touch.kind in {"buy", "sell"} else "buy",
            htf_mode,
            direction_as_of(bars_1h, dir_1h, candles[touch.index].open_time),
            direction_as_of(bars_4h, dir_4h, candles[touch.index].open_time),
        )
        for touch in touches
        if touch.kind in {"buy", "sell"}
    }
    steps = apply_position_policy(touches, agrees)
    touch_rows = []
    for step in steps:
        source = next(item for item in touches if item.index == step.index and item.kind == step.kind)
        row = source.to_dict()
        row["time"] = candles[step.index].open_time.isoformat()
        row["disposition"] = step.disposition
        row["text"] = _touch_text(step.kind, step.disposition)
        row["order"] = False
        touch_rows.append(row)
    return {
        "schema_version": 2,
        "banner": BANNER,
        "data_origin": origin,
        "data_label": label,
        "synthetic": origin == "synthetic",
        "connection": "OFFLINE",
        "orders_disarmed": True,
        "broker_transmission_enabled": False,
        "profile": "unarmed_touch_research",
        "armable": False,
        "entry_band_source": ENTRY_BAND_SOURCE,
        "repaint_used_for_entries": False,
        "arm_blockers": list(ARM_BLOCKERS),
        "params": {
            "h": h,
            "mult": mult,
            "source": "first_script_bandwidth",
            "inactive_ashtar_h": 11,
            "inactive_ashtar_mult": 1,
            "stop_loss_meaning": "ATR multiple proposal; not the inactive 5% price stop",
            "qty_percent": None,
            "qty_meaning": "not used; 100% equity belongs only to the inactive reference",
            "initial_capital": float(STARTING_BALANCE),
        },
        "fill_model": {
            "label": "costs_unknown_until_broker_metadata",
            "spread_price": None,
            "slippage_price": None,
            "commission_per_side_per_unit": None,
        },
        "modifications": {
            "enabled": False,
            "ema170_side": False,
            "hypertrend_alignment": False,
            "changes_signals": False,
        },
        "warmup": {
            "first_band_index": 997,
            "first_band_bar_number": 998,
            "first_cross_index": None,
            "first_cross_bar_number": None,
            "bars_loaded": len(candles),
            "cross_possible": False,
            "touch_uses": "newest_bar_snapshot_recomputed_at_the_tested_price",
        },
        "latest_confirmed_candle": candle_rows[-1],
        "next_evaluation": {
            "earliest_open": (last.open_time + entry_bar_duration(entry_timeframe)).isoformat(),
            "text": (
                f"A forming {entry_timeframe} bar can be tested on each quote. "
                "The band uses that quote and older closes only. "
                "This series is synthetic, so the clock is not a live feed."
            ),
        },
        "account": {
            "virtual_balance": float(STARTING_BALANCE),
            "initial_capital": float(STARTING_BALANCE),
            "closed_pnl": 0.0,
            "max_drawdown_cash": 0.0,
            "open_position": None,
            "accounting_note": (
                "Flat $100 simulation profile for a later start. No orders were simulated. "
                "This is not a performance record, not a forecast, and not GatesFX P&L."
            ),
        },
        "candles": candle_rows,
        "bands": {
            "estimate": _series(snapshot.estimate),
            "upper": _series(snapshot.upper),
            "lower": _series(snapshot.lower),
            "upper_color": "teal",
            "lower_color": "red",
            "upper_meaning": "geometric upper band; provisional sell on touch",
            "lower_meaning": "geometric lower band; provisional buy on touch",
        },
        "repaint_bands": {
            "estimate": _series(repaint),
            "upper": _series(repaint_mae[0]),
            "lower": _series(repaint_mae[1]),
            "label": "REPAINTING display curve. Historical points change when later bars arrive and are not signals.",
        },
        "overlays": {
            "ema1585": _series(ema(close, 1585)),
            "ema170": _series(ema(close, 170)),
            "ema100": _series(ema(close, 100)),
            "ema610": _series(ema(close, 610)),
            "hyper_avg": _series(trend.average),
            "hyper_upper": _series(trend.upper),
            "hyper_lower": _series(trend.lower),
            "hyper_os": _series(trend.direction),
            "hyper_hide": [bool(item) for item in trend.hide.tolist()],
        },
        "signals": {"buy": [], "sell": []},
        "equity_curve": [float(STARTING_BALANCE)],
        "trades": [],
        "provisional_touches": [row for row in touch_rows if row["disposition"] == "provisional_entry"],
        "touch_decisions": touch_rows,
        "entry_timeframe": entry_timeframe,
        "entry_bar_minutes": bar_minutes,
        "incomplete_entry_buckets_dropped": dropped_buckets,
        "htf": _htf_status(candles[-1].open_time, bars_1h, dir_1h, bars_4h, dir_4h, htf_mode),
        "ledger": [
            {
                "type": row["kind"],
                "time": row["time"],
                "text": row["text"],
                "bar_index": row["bar_index"],
            }
            for row in touch_rows
        ],
        "guarded_preview": [_example_schedule()],
        "assumptions": _assumptions(),
        "broker_differences": list(BROKER_DIFFERENCES),
        "gates": {
            "connection": "OFFLINE",
            "orders_disarmed": True,
            "kill_switch_engaged_for_broker": True,
            "arming_available": False,
        },
        "risk_proposal": {
            "starting_balance": "100",
            "risk_fraction_per_trade": format(RISK_FRACTION, "f"),
            "atr_multiple": format(ATR_MULTIPLE, "f"),
            "latest_synthetic_atr14": _num(latest_atr),
            "stop_distance_price": None if distance is None else format(distance, "f"),
            "daily_loss_cap": format(PROPOSED_DAILY_LOSS_CAP, "f"),
            "emergency_drawdown_from_start": "30",
            "drawdown_is_a_guarantee": False,
            "optimized": False,
            "size": "unavailable_until_broker_metadata",
        },
        "target_schedule": {
            "basis": "committed_margin",
            "rates": [format(item, "f") for item in SCHEDULE],
            "next_rate": format(rate_for_completed_count(0), "f"),
            "completed_trades": 0,
            "advances_on": "fully_completed_trade_only",
            "example_only": {
                "margin": "10",
                "targets": ["5.00", "4.00", "3.00", "2.50"],
                "label": "Illustration if margin were 10. Not GatesFX metadata.",
            },
            "live_target_pnl": None,
            "reason": "broker margin is not verified",
        },
        "preflight": preflight(None),
        "studio": studio_status(),
        "inactive_pine_reference": {
            "active": False,
            "name": "ASHTAR NWE cross, h=11, mult=1",
            "ending_virtual_balance": inactive_account.get("virtual_balance")
            if isinstance(inactive_account, dict)
            else None,
            "trade_count": inactive_trade_count,
            "note": "Inactive. Its crosses, 5% price stop, and 100% equity size are not the touch rules.",
        },
    }


def _finite_mean_band(estimate: np.ndarray, residual: np.ndarray, mult: float) -> tuple[np.ndarray, np.ndarray]:
    mae = sma(residual, 499) * mult
    return estimate + mae, estimate - mae


def _touch_text(kind: str, disposition: str) -> str:
    if disposition == "ignored_opposite":
        return "Opposite-band touch ignored. The open trade stays open until its stop or profit target."
    if disposition == "ignored_repeat":
        return "Same-band touch ignored. A second position is not added."
    if disposition == "missing_htf":
        return "Higher-timeframe direction is missing, so the entry is blocked."
    if disposition == "blocked_1h":
        return "1-hour HyperTrend does not agree, so the entry is blocked."
    if disposition == "blocked_4h":
        return "4-hour HyperTrend does not agree, so the entry is blocked."
    if disposition == "ignored_ambiguous":
        return "Both bands were touched on this candle. No entry is recorded."
    if kind == "buy" and disposition == "provisional_entry":
        return "Provisional buy: lower red band touch, and the closed 1-hour and 4-hour directions agree. Not an order."
    if kind == "sell" and disposition == "provisional_entry":
        return "Provisional sell: upper teal band touch, and the closed 1-hour and 4-hour directions agree. Not an order."
    return disposition


def _htf_status(
    moment: object,
    bars_1h: list,
    dir_1h: list[int | None],
    bars_4h: list,
    dir_4h: list[int | None],
    mode: str,
) -> dict[str, object]:
    from datetime import datetime

    if not isinstance(moment, datetime):
        raise ValueError("htf moment must be a timestamp")
    one = direction_as_of(bars_1h, dir_1h, moment)
    four = direction_as_of(bars_4h, dir_4h, moment)
    return {
        "mode": mode,
        "method": "hypertrend",
        "methods_available": list(HTF_METHODS),
        "method_note": (
            "hypertrend uses multiplier 5, slope 14, width 0.8, ATR 200 on closed 1H and 4H candles. "
            "ema_slope is the alternative: EMA 100 and EMA 170 must both slope the same way."
        ),
        "direction_1h": _word(one),
        "direction_4h": _word(four),
        "closed_1h_bars": len(bars_1h),
        "closed_4h_bars": len(bars_4h),
        "uses_forming_candle": False,
    }


def _word(direction: int | None) -> str:
    if direction == 1:
        return "up"
    if direction == -1:
        return "down"
    return "unavailable"


def _example_schedule() -> dict[str, object]:
    return {
        "trade_id": 0,
        "accepted": False,
        "reason": "example_margin_only",
        "lots": None,
        "units": None,
        "actual_risk_cash": "1.00",
        "binding_constraint": None,
        "instrument": "EXAMPLE_ONLY_NOT_A_GATESFX_SPEC",
        "transmission": "disarmed",
        "qty_submitted": None,
        "margin_example": "10",
        "target_pnls_if_margin_stayed_10": ["5.00", "4.00", "3.00", "2.50"],
    }


def _assumptions() -> list[str]:
    return [
        "Bandwidth h=8 and multiplier 3 are the first-script defaults. ASHTAR h=11 and mult=1 are inactive.",
        "EMAs 100, 170, 610, and 1585, and HyperTrend, are drawn and do not filter touches.",
        "A buy is a touch of the geometric lower band, drawn red. A sell is a touch of the geometric upper band, drawn teal.",
        "The touch uses the price being tested as the newest source. It does not wait for the candle to close and it is not a close cross.",
        "On a quote, the buy compares the ask with the lower band and the sell compares the bid with the upper band. Missing bid or ask blocks the quote touch.",
        "Entries use the fixed newest-bar snapshot only. That choice is locked.",
        "The dashed curve is the repainting window. It is display-only and cannot create an entry.",
        "While one trade is open, an opposite-band touch does not close or reverse it, and a same-band touch does not add a second trade. Exit is the stop or the profit target.",
        "The default entry timeframe is 15 minutes. Five minutes is the other choice. Bands are the snapshot on that timeframe. A buy is a lower-band touch and a sell is an upper-band touch.",
        "Direction bias is the closed 1-hour and closed 4-hour HyperTrend, and both must agree. A missing direction blocks the entry. The forming higher-timeframe candle is not used.",
        "The stop distance proposal is 2 times ATR(14). Two and a half percent of equity is the loss budget. A 25% drop from the equity peak flattens and stops new entries until a person re-arms. Risk stays at 2.5% until that halt. The daily loss cap is 10% of equity at the start of the UTC day. A new entry is blocked when its full stop would go through the remaining daily allowance. None of these cap a gap.",
        "The profit target is 50%, then 40%, then 30%, then 25% of the margin frozen at entry. The index moves once per fully closed trade.",
        "Without verified margin, tick value, and minimum lot, no size or target price is produced.",
        "Sample prices are synthetic. Nothing here is a GatesFX backtest.",
    ]
