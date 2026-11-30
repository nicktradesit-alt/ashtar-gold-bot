"""Broker-lot sizing from instrument metadata.

This is not the Pine reference quantity. Reference quantity stays in price units.
Lot math refuses to run when the metadata required to convert units is missing.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from decimal import ROUND_FLOOR, Decimal


def _decimal(value: object) -> Decimal | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, Decimal):
        return value
    if isinstance(value, (int, float, str)):
        try:
            parsed = Decimal(str(value))
        except Exception:
            return None
        if not parsed.is_finite():
            return None
        return parsed
    return None


def floor_to_step(value: Decimal, step: Decimal) -> Decimal:
    if step <= 0:
        raise ValueError("lot step must be positive")
    units = (value / step).to_integral_value(rounding=ROUND_FLOOR)
    return units * step


@dataclass(frozen=True)
class InstrumentSpec:
    """Normalized instrument details. source must say where the numbers came from."""

    name: str
    lot_size: Decimal
    lot_step: Decimal
    min_lot: Decimal
    max_lot: Decimal
    tick_size: Decimal
    tick_cost: Decimal
    leverage: Decimal
    quoting_currency: str
    account_currency: str
    symbol_status: str
    instrument_type: str
    source: str
    tradable_instrument_id: str | None = None
    route_id: str | None = None

    @property
    def is_example(self) -> bool:
        return self.source.startswith("EXAMPLE_ONLY")


@dataclass(frozen=True)
class SizeDecision:
    accepted: bool
    reason: str
    lots: Decimal | None
    units: Decimal | None
    raw_lots: Decimal | None
    actual_risk_cash: Decimal | None
    notional: Decimal | None
    margin: Decimal | None
    binding_constraint: str | None
    qty_if_order_qty_is_lots: Decimal | None
    qty_if_order_qty_is_units: Decimal | None


def example_instrument_payload() -> dict[str, object]:
    """Placeholder contract math for unit tests and the disarmed preview.

    These numbers are not a GatesFX specification and not a quote.
    """

    return {
        "s": "ok",
        "d": {
            "name": "EXAMPLE_XAUUSD",
            "type": "FOREX",
            "lotSize": 100,
            "lotStep": "0.01",
            "minLot": "0.01",
            "maxLot": 50,
            "leverage": "100",
            "quotingCurrency": "USD",
            "symbolStatus": "FULLY_OPEN",
            "tickSize": [{"leftRangeLimit": 0, "tickSize": "0.01"}],
            "tickCost": [{"leftRangeLimit": 0, "tickCost": "1"}],
            "tradableInstrumentId": "0",
            "routeId": "0",
        },
        "_example": "EXAMPLE_ONLY_NOT_A_GATESFX_SPEC",
    }


def _select_band(bands: object, price: Decimal, value_key: str) -> Decimal | None:
    if not isinstance(bands, list) or not bands:
        return None
    best_limit: Decimal | None = None
    best_value: Decimal | None = None
    for band in bands:
        if not isinstance(band, Mapping):
            return None
        limit = _decimal(band.get("leftRangeLimit"))
        value = _decimal(band.get(value_key))
        if limit is None or value is None:
            return None
        if limit <= price and (best_limit is None or limit > best_limit):
            best_limit = limit
            best_value = value
    return best_value


def tick_band_report(payload: object, price: Decimal) -> dict[str, object]:
    """Describe the shape of ``tickSize`` and ``tickCost`` so a refusal can be traced to the field.

    Reports keys, types and whether a band covers ``price``. It never fills in a value.
    """

    details = payload.get("d", payload) if isinstance(payload, dict) else None
    if not isinstance(details, dict):
        return {"readable": False}
    report: dict[str, object] = {"readable": True, "price": str(price)}
    for key in ("tickSize", "tickCost"):
        bands = details.get(key)
        entry: dict[str, object] = {"present": key in details, "type": type(bands).__name__}
        if isinstance(bands, list):
            entry["count"] = len(bands)
            item_keys: set[str] = set()
            limits: list[Decimal] = []
            unreadable = 0
            for band in bands:
                if not isinstance(band, Mapping):
                    unreadable += 1
                    continue
                item_keys.update(str(k) for k in band)
                limit = _decimal(band.get("leftRangeLimit"))
                value = _decimal(band.get(key))
                if limit is None or value is None:
                    unreadable += 1
                else:
                    limits.append(limit)
            entry["item_keys"] = sorted(item_keys)
            entry["unreadable_items"] = unreadable
            entry["lowest_left_range_limit"] = str(min(limits)) if limits else None
            entry["covers_price"] = any(limit <= price for limit in limits)
            entry["selected"] = None if (chosen := _select_band(bands, price, key)) is None else str(chosen)
        report[key] = entry
    for key in ("lotSize", "lotStep", "minLot", "maxLot", "leverage", "quotingCurrency", "symbolStatus", "type"):
        report[key] = details.get(key) if key in details else "absent"
    return report


def parse_instrument(
    payload: object,
    *,
    price: Decimal,
    account_currency: str,
    source: str,
) -> tuple[InstrumentSpec | None, str]:
    """Read a GET /trade/instruments/{id} body. Missing fields fail closed."""

    if not isinstance(payload, dict):
        return None, "instrument_payload_unreadable"
    details = payload.get("d", payload)
    if not isinstance(details, dict):
        return None, "instrument_details_missing"
    if payload.get("s") not in (None, "ok"):
        return None, "instrument_status_not_ok"
    required = (
        "lotSize",
        "lotStep",
        "minLot",
        "maxLot",
        "leverage",
        "quotingCurrency",
        "symbolStatus",
        "tickSize",
        "tickCost",
        "name",
        "type",
    )
    if any(key not in details for key in required):
        return None, "instrument_metadata_incomplete"
    quoting = details.get("quotingCurrency")
    status = details.get("symbolStatus")
    name = details.get("name")
    kind = details.get("type")
    if not isinstance(quoting, str) or not isinstance(status, str):
        return None, "instrument_metadata_incomplete"
    if not isinstance(name, str) or not isinstance(kind, str):
        return None, "instrument_metadata_incomplete"
    if quoting != account_currency:
        return None, "currency_conversion_unavailable"
    if status != "FULLY_OPEN":
        return None, "instrument_not_fully_open"
    lot_size = _decimal(details.get("lotSize"))
    lot_step = _decimal(details.get("lotStep"))
    min_lot = _decimal(details.get("minLot"))
    max_lot = _decimal(details.get("maxLot"))
    leverage = _decimal(details.get("leverage"))
    tick_size = _select_band(details.get("tickSize"), price, "tickSize")
    tick_cost = _select_band(details.get("tickCost"), price, "tickCost")
    numbers = (lot_size, lot_step, min_lot, max_lot, leverage, tick_size, tick_cost)
    if any(item is None or item <= 0 for item in numbers):
        if tick_size is None or tick_cost is None:
            return None, "tick_band_missing"
        return None, "instrument_metadata_invalid"
    assert lot_size and lot_step and min_lot and max_lot and leverage and tick_size and tick_cost
    if min_lot > max_lot:
        return None, "instrument_metadata_invalid"
    instrument_id = details.get("tradableInstrumentId")
    route_id = details.get("routeId")
    return (
        InstrumentSpec(
            name=name,
            lot_size=lot_size,
            lot_step=lot_step,
            min_lot=min_lot,
            max_lot=max_lot,
            tick_size=tick_size,
            tick_cost=tick_cost,
            leverage=leverage,
            quoting_currency=quoting,
            account_currency=account_currency,
            symbol_status=status,
            instrument_type=kind,
            source=source,
            tradable_instrument_id=None if instrument_id is None else str(instrument_id),
            route_id=None if route_id is None else str(route_id),
        ),
        "ok",
    )


def size_by_risk(
    *,
    equity: Decimal,
    entry: Decimal,
    stop: Decimal,
    spec: InstrumentSpec,
    risk_fraction: Decimal,
    max_notional_fraction: Decimal,
) -> SizeDecision:
    """Floor lots so the estimated loss does not exceed the cash risk cap.

    P&L for one lot is (price distance / tick size) * tick cost. tick cost is the
    documented instrument field, used only when quoting currency matches the
    account currency. It is not a GatesFX gold measurement.
    """

    if equity <= 0 or entry <= 0:
        return _refuse("non_positive_equity_or_price")
    distance = abs(entry - stop)
    if distance <= 0:
        return _refuse("non_positive_stop_distance")
    ticks = distance / spec.tick_size
    loss_per_lot = ticks * spec.tick_cost
    if loss_per_lot <= 0:
        return _refuse("non_positive_loss_per_lot")
    risk_cash = equity * risk_fraction
    raw_lots = risk_cash / loss_per_lot
    lots = floor_to_step(raw_lots, spec.lot_step)
    binding = "account_risk"
    if lots > spec.max_lot:
        lots = floor_to_step(spec.max_lot, spec.lot_step)
        binding = "max_lot"
    notional_cap = equity * max_notional_fraction
    unit_notional = spec.lot_size * entry
    if unit_notional <= 0:
        return _refuse("non_positive_notional")
    max_lots_notional = floor_to_step(notional_cap / unit_notional, spec.lot_step)
    if lots > max_lots_notional:
        lots = max_lots_notional
        binding = "notional_cap"
    max_lots_margin = floor_to_step((equity * spec.leverage) / unit_notional, spec.lot_step)
    if lots > max_lots_margin:
        lots = max_lots_margin
        binding = "margin"
    if lots < spec.min_lot:
        return SizeDecision(
            accepted=False,
            reason="below_min_lot",
            lots=lots,
            units=lots * spec.lot_size,
            raw_lots=raw_lots,
            actual_risk_cash=lots * loss_per_lot,
            notional=lots * unit_notional,
            margin=(lots * unit_notional) / spec.leverage,
            binding_constraint=binding,
            qty_if_order_qty_is_lots=lots,
            qty_if_order_qty_is_units=lots * spec.lot_size,
        )
    actual_risk = lots * loss_per_lot
    if actual_risk > risk_cash:
        return _refuse("risk_cap_exceeded", raw_lots=raw_lots)
    notional = lots * unit_notional
    margin = notional / spec.leverage
    return SizeDecision(
        accepted=True,
        reason="sized",
        lots=lots,
        units=lots * spec.lot_size,
        raw_lots=raw_lots,
        actual_risk_cash=actual_risk,
        notional=notional,
        margin=margin,
        binding_constraint=binding,
        qty_if_order_qty_is_lots=lots,
        qty_if_order_qty_is_units=lots * spec.lot_size,
    )


def _refuse(reason: str, raw_lots: Decimal | None = None) -> SizeDecision:
    return SizeDecision(
        accepted=False,
        reason=reason,
        lots=None,
        units=None,
        raw_lots=raw_lots,
        actual_risk_cash=None,
        notional=None,
        margin=None,
        binding_constraint=None,
        qty_if_order_qty_is_lots=None,
        qty_if_order_qty_is_units=None,
    )
