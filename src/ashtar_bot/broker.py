"""Disarmed TradeLocker demo adapter.

The request shapes follow the public Trading API 2.11.0 pages and the official
``tradelocker`` 0.56.2 client. ``transmit`` does not call a transport. This
module does not import an HTTP client and does not construct ``TLAPI``, because
that constructor authenticates immediately.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, replace
from decimal import Decimal
from urllib.parse import urlsplit

from ashtar_bot.models import coerce_int
from ashtar_bot.risk import InstrumentSpec, SizeDecision

# Official OpenAPI server for the demo environment, and the environment string
# the Python client documents. The client appends /backend-api itself.
OFFICIAL_DEMO_ORIGIN = "https://demo.tradelocker.com"
OFFICIAL_DEMO_REST_BASE = "https://demo.tradelocker.com/backend-api"
OFFICIAL_LIVE_REST_BASE = "https://live.tradelocker.com/backend-api"
DOCUMENTED_API_VERSION = "2.11.0"
DOCUMENTED_PYTHON_CLIENT = "tradelocker==0.56.2"

# Hard latch for the old preview path (plan_demo_orders / transmit). Real orders go only through
# tl_trade.TradeClient, which the `ashtar trade` command builds after its own checks.
BROKER_TRANSMISSION_ENABLED: bool = False

SECRET_KEYS = {
    "password",
    "pass",
    "email",
    "username",
    "accesstoken",
    "refreshtoken",
    "authorization",
    "developer-api-key",
    "developer_api_key",
    "token",
}


class EndpointRejected(ValueError):
    """The URL is not the official demo REST host."""


class ExecutionDisarmed(RuntimeError):
    """Broker transmission is not available in this build."""


def demo_rest_base(url: str) -> str:
    """Accept only the official demo origin or its documented /backend-api root."""

    if not isinstance(url, str):
        raise EndpointRejected("url must be a string")
    raw = url.strip()
    if not raw or any(char in raw for char in (" ", "\\", "\x00", "@")):
        raise EndpointRejected("url is blank or contains a forbidden character")
    parts = urlsplit(raw)
    if parts.scheme.lower() != "https":
        raise EndpointRejected("only https is accepted")
    if parts.username or parts.password:
        raise EndpointRejected("userinfo is not accepted")
    if parts.query or parts.fragment:
        raise EndpointRejected("query and fragment are not accepted")
    host = parts.hostname
    if host is None or host.lower() != "demo.tradelocker.com":
        raise EndpointRejected("host is not demo.tradelocker.com")
    if parts.port not in (None, 443):
        raise EndpointRejected("a non-default port is not accepted")
    path = parts.path or ""
    if "//" in path or ".." in path or "\\" in path:
        raise EndpointRejected("path is not the documented API root")
    trimmed = path.rstrip("/")
    if trimmed not in ("", "/backend-api"):
        raise EndpointRejected("path is not the documented API root")
    return OFFICIAL_DEMO_REST_BASE


def redact(value: object) -> object:
    if isinstance(value, dict):
        cleaned: dict[str, object] = {}
        for key, item in value.items():
            if str(key).lower() in SECRET_KEYS:
                cleaned[str(key)] = "***"
            else:
                cleaned[str(key)] = redact(item)
        return cleaned
    if isinstance(value, list):
        return [redact(item) for item in value]
    return value


@dataclass(frozen=True)
class AccountCheck:
    ok: bool
    reason: str
    account_id: str | None = None
    currency: str | None = None
    status: str | None = None


def check_demo_account(payload: object, expected_id: str) -> AccountCheck:
    """Require GET /trade/accounts to say type == demo and status == ACTIVE.

    ``/auth/jwt/all-accounts`` does not include the type field, so it cannot
    prove the account is a demo account.
    """

    if not isinstance(payload, dict) or payload.get("s") != "ok":
        return AccountCheck(False, "unverified_account")
    rows = payload.get("d")
    if not isinstance(rows, list):
        return AccountCheck(False, "unverified_account")
    matches = [row for row in rows if isinstance(row, dict) and str(row.get("id")) == str(expected_id)]
    if len(matches) != 1:
        return AccountCheck(False, "unknown_account")
    row = matches[0]
    account_type = row.get("type")
    status = row.get("status")
    currency = row.get("currency")
    if account_type != "demo":
        return AccountCheck(False, "not_demo", account_id=str(expected_id), status=_text(status))
    if status != "ACTIVE":
        return AccountCheck(False, "account_not_active", account_id=str(expected_id), status=_text(status))
    if not isinstance(currency, str) or not currency:
        return AccountCheck(False, "missing_currency", account_id=str(expected_id), status="ACTIVE")
    return AccountCheck(True, "demo_active", account_id=str(expected_id), currency=currency, status="ACTIVE")


# TradeLocker history resolutions used by the chart and the closed-bar feed.
# 1-minute remains unsupported here until a dedicated task asks for it.
HISTORY_RESOLUTIONS: dict[str, int] = {
    "5m": 5 * 60 * 1000,
    "15m": 15 * 60 * 1000,
    "1H": 60 * 60 * 1000,
    "4H": 4 * 60 * 60 * 1000,
}


def parse_history(payload: object, resolution: str) -> dict[str, object]:
    """Parse GET /trade/history. Bars are returned incomplete on purpose.

    The schema does not prove that ``t`` is the open rather than another stamp,
    and a request with ``to`` in the future can include the forming bar. This
    parser never marks a broker bar closed. Supported resolutions are 5m, 15m,
    1H and 4H (TradeLocker's spellings).
    """

    if resolution not in HISTORY_RESOLUTIONS:
        return {"ok": False, "reason": "resolution_unsupported", "bars": []}
    if not isinstance(payload, dict) or payload.get("s") != "ok":
        return {"ok": False, "reason": "unusable_history", "bars": []}
    body = payload.get("d")
    if not isinstance(body, dict):
        return {"ok": False, "reason": "unusable_history", "bars": []}
    rows = body.get("barDetails")
    if not isinstance(rows, list):
        return {"ok": False, "reason": "unusable_history", "bars": []}
    bars: list[dict[str, object]] = []
    for row in rows:
        if not isinstance(row, Mapping):
            return {"ok": False, "reason": "unusable_history", "bars": []}
        try:
            bars.append(
                {
                    "t": int(row["t"]),
                    "o": float(row["o"]),
                    "h": float(row["h"]),
                    "l": float(row["l"]),
                    "c": float(row["c"]),
                    "complete": False,
                    "source": "tradelocker_history_unconfirmed",
                }
            )
        except (KeyError, TypeError, ValueError):
            return {"ok": False, "reason": "unusable_history", "bars": []}
    return {"ok": True, "reason": "parsed_unconfirmed", "bars": bars}


def parse_place_response(http_status: int, body: object) -> dict[str, object]:
    """An order id means the server accepted a request. It does not mean a fill."""

    if http_status == 200 and isinstance(body, dict) and body.get("s") == "ok":
        data = body.get("d")
        if isinstance(data, dict) and data.get("orderId") not in (None, ""):
            return {
                "outcome": "accepted",
                "order_id": str(data["orderId"]),
                "filled": False,
            }
        return {"outcome": "unknown", "filled": False, "reason": "missing_order_id"}
    if http_status in {401, 403, 404, 400}:
        return {"outcome": "rejected", "filled": False, "http_status": http_status}
    return {"outcome": "unknown", "filled": False, "http_status": http_status}


def parse_modify_response(http_status: int, body: object) -> dict[str, object]:
    """204 has no body, so it does not prove the new stop or target."""

    if http_status == 200 and isinstance(body, dict) and body.get("s") == "ok":
        return {"outcome": "acknowledged_unverified", "confirmed": False}
    if http_status in {401, 403, 404, 400}:
        return {"outcome": "rejected", "confirmed": False}
    return {"outcome": "unknown", "confirmed": False, "http_status": http_status}


def parse_close_response(http_status: int, body: object) -> dict[str, object]:
    if http_status == 200 and isinstance(body, dict) and body.get("s") == "ok":
        return {"outcome": "close_requested", "flat": False}
    if http_status in {401, 403, 404, 400}:
        return {"outcome": "rejected", "flat": False}
    return {"outcome": "unknown", "flat": False}


def normalize_rows(columns: object, rows: object) -> list[dict[str, object]] | None:
    """Map config-defined columns. Missing required names fail closed.

    Positional examples in the order docs are not used, because the docs say
    the column names come from /trade/config.
    """

    if not isinstance(columns, list) or not all(isinstance(item, str) for item in columns):
        return None
    if not isinstance(rows, list):
        return None
    names = [str(item) for item in columns]
    normalized: list[dict[str, object]] = []
    for row in rows:
        if not isinstance(row, list) or len(row) != len(names):
            return None
        normalized.append(dict(zip(names, row, strict=True)))
    return normalized


@dataclass(frozen=True)
class BrokerView:
    phase: str = "flat"
    kill: bool = True
    position_id: str | None = None
    entry_order_id: str | None = None
    qty: str | None = None
    side: str | None = None
    flatten_required: bool = False
    notes: tuple[str, ...] = ()

    def note(self, text: str) -> BrokerView:
        return replace(self, notes=self.notes + (text,))


def reduce_broker_state(state: BrokerView, event: Mapping[str, object]) -> BrokerView:
    """Fold a parsed broker event. Unknown outcomes fail closed and do not invent fills."""

    kind = str(event.get("type"))
    if kind == "place_response":
        parsed = parse_place_response(coerce_int(event["http_status"]), event.get("body"))
        if parsed["outcome"] == "accepted":
            return replace(
                state,
                phase="entry_accepted_unfilled",
                entry_order_id=str(parsed["order_id"]),
                qty=None,
                side=None,
            ).note("place accepted; not a fill")
        if parsed["outcome"] == "rejected":
            return state.note("entry rejected; no position assumed")
        return replace(state, phase="halted", kill=True, flatten_required=True).note(
            "entry response unknown; fail closed"
        )
    if kind == "position_snapshot":
        return _apply_snapshot(state, event)
    if kind == "modify_response":
        parsed = parse_modify_response(coerce_int(event["http_status"]), event.get("body"))
        if parsed["outcome"] == "acknowledged_unverified":
            return replace(state, phase="open_unprotected", kill=True).note(
                "modify acknowledged but protection is unverified until a snapshot matches"
            )
        return replace(state, phase="open_unprotected", kill=True, flatten_required=True).note(
            "modify failed or unknown; protection not assumed"
        )
    if kind == "close_response":
        parsed = parse_close_response(coerce_int(event["http_status"]), event.get("body"))
        if parsed["outcome"] == "close_requested":
            return replace(state, phase="flatten_unconfirmed", kill=True).note(
                "close requested; position is not marked flat"
            )
        return replace(state, phase="halted", kill=True, flatten_required=True).note("close failed or unknown")
    return replace(state, phase="halted", kill=True).note("unrecognized broker event")


def _apply_snapshot(state: BrokerView, event: Mapping[str, object]) -> BrokerView:
    positions = event.get("positions")
    orders = event.get("orders")
    if not isinstance(positions, list) or not isinstance(orders, list):
        return replace(state, phase="halted", kill=True).note("snapshot unreadable")
    if len(positions) > 1:
        return replace(state, phase="halted", kill=True, flatten_required=True).note("more than one net position")
    if len(positions) == 0:
        if state.phase == "flatten_unconfirmed":
            return replace(
                state,
                phase="flat",
                position_id=None,
                qty=None,
                side=None,
                flatten_required=False,
                kill=True,
            ).note("snapshot confirms flat after a close request")
        if state.phase in {"open_protected", "open_unprotected", "entry_accepted_unfilled"}:
            return replace(state, phase="halted", kill=True, flatten_required=True).note(
                "position disappeared without a confirmed close"
            )
        return replace(state, phase="flat", position_id=None, qty=None, side=None)
    position = positions[0]
    if not isinstance(position, Mapping):
        return replace(state, phase="halted", kill=True).note("position row unreadable")
    verdict = _protection_verdict(
        position,
        orders,
        event.get("expected_stop"),
        event.get("expected_target"),
        event.get("tick"),
    )
    qty = None if position.get("qty") is None else str(position.get("qty"))
    side = None if position.get("side") is None else str(position.get("side"))
    position_id = None if position.get("id") is None else str(position.get("id"))
    if verdict == "ok":
        return replace(
            state,
            phase="open_protected",
            kill=state.kill,
            position_id=position_id,
            qty=qty,
            side=side,
            flatten_required=False,
        ).note("protective stop and target match the snapshot")
    return replace(
        state,
        phase="open_unprotected",
        kill=True,
        position_id=position_id,
        qty=qty,
        side=side,
        flatten_required=True,
    ).note(verdict)


def _protection_verdict(
    position: Mapping[str, object],
    orders: list[object],
    expected_stop: object,
    expected_target: object,
    tick: object,
) -> str:
    stop_id = position.get("stopLossId")
    target_id = position.get("takeProfitId")
    if stop_id in (None, 0, "0", ""):
        return "missing_stop"
    if target_id in (None, 0, "0", ""):
        return "missing_target"
    stop_order = _find_order(orders, stop_id)
    target_order = _find_order(orders, target_id)
    if stop_order is None or target_order is None:
        return "linked_order_missing"
    tick_size = _as_decimal(tick)
    expected_stop_dec = _as_decimal(expected_stop)
    expected_target_dec = _as_decimal(expected_target)
    if tick_size is None or tick_size <= 0 or expected_stop_dec is None or expected_target_dec is None:
        return "expected_prices_missing"
    stop_price = _as_decimal(stop_order.get("stopLoss"))
    if stop_price is None:
        stop_price = _as_decimal(stop_order.get("stopPrice"))
    target_price = _as_decimal(target_order.get("takeProfit"))
    if target_price is None:
        target_price = _as_decimal(target_order.get("price"))
    if stop_price is None or abs(stop_price - expected_stop_dec) > tick_size:
        return "stop_price_mismatch"
    if target_price is None or abs(target_price - expected_target_dec) > tick_size:
        return "target_price_mismatch"
    return "ok"


def _find_order(orders: list[object], order_id: object) -> Mapping[str, object] | None:
    for order in orders:
        if isinstance(order, Mapping) and str(order.get("id")) == str(order_id):
            return order
    return None


def _as_decimal(value: object) -> Decimal | None:
    if isinstance(value, bool) or value is None:
        return None
    try:
        parsed = Decimal(str(value))
    except Exception:
        return None
    if not parsed.is_finite():
        return None
    return parsed


def _text(value: object) -> str | None:
    return None if value is None else str(value)


def plan_demo_orders(
    *,
    base_url: str,
    account: AccountCheck,
    spec: InstrumentSpec | None,
    size: SizeDecision | None,
    side: str,
    entry: Decimal,
    stop: Decimal,
    target: Decimal,
    position_id: str | None = None,
    modifying: bool = False,
) -> dict[str, object]:
    """Build a preview. Every plan is non-transmittable in this build."""

    blocked: list[str] = ["broker_transmission_disarmed"]
    try:
        rest = demo_rest_base(base_url)
    except EndpointRejected as exc:
        return {
            "transmittable": False,
            "blocked": blocked + ["endpoint_rejected"],
            "endpoint_reason": str(exc),
            "commands": [],
        }
    if not account.ok or account.reason != "demo_active":
        blocked.append(account.reason or "account_not_demo")
    if spec is None:
        blocked.append("missing_instrument_metadata")
    elif spec.symbol_status != "FULLY_OPEN":
        blocked.append("instrument_not_fully_open")
    if spec is not None and not spec.route_id:
        blocked.append("missing_route_id")
    if size is None or not size.accepted or size.lots is None:
        blocked.append("size_refused" if size is None else size.reason)
    if side == "buy":
        prices_ok = stop < entry < target
    elif side == "sell":
        prices_ok = target < entry < stop
    else:
        prices_ok = False
        blocked.append("invalid_side")
    if not prices_ok:
        blocked.append("invalid_protective_prices")
    commands: list[dict[str, object]] = []
    # A command body is attached only as a preview when the trading gates pass.
    # Transmission stays blocked even then. qty is deliberately null.
    trading_blocks = [item for item in blocked if item != "broker_transmission_disarmed"]
    if not trading_blocks and spec is not None and size is not None and size.lots is not None:
        if modifying and position_id:
            commands.append(
                {
                    "method": "PATCH",
                    "url": f"{rest}/trade/positions/{position_id}",
                    "body": {
                        "stopLoss": format(stop, "f"),
                        "stopLossType": "absolute",
                        "takeProfit": format(target, "f"),
                        "takeProfitType": "absolute",
                    },
                    "note": (
                        "Preview of a protective update. The stop stays the entry stop; the target changes. Not sent."
                    ),
                }
            )
        else:
            commands.append(
                {
                    "method": "POST",
                    "url": f"{rest}/trade/accounts/{account.account_id}/orders",
                    "body": {
                        "qty": None,
                        "qty_decision": "unresolved_units_vs_lots",
                        "qty_if_order_qty_is_lots": format(size.lots, "f"),
                        "qty_if_order_qty_is_units": format(size.units or Decimal("0"), "f"),
                        "side": side,
                        "type": "market",
                        "validity": "IOC",
                        "price": 0,
                        "routeId": spec.route_id,
                        "tradableInstrumentId": spec.tradable_instrument_id,
                        "stopLoss": format(stop, "f"),
                        "stopLossType": "absolute",
                        "takeProfit": format(target, "f"),
                        "takeProfitType": "absolute",
                        "strategyId": "ashtar-m5",
                    },
                    "note": (
                        "Preview only. OpenAPI calls qty units; the official client treats "
                        "small quantities like lots. Neither number is submitted."
                    ),
                }
            )
    return {
        "transmittable": False,
        "blocked": blocked,
        "commands": commands,
        "api_version": DOCUMENTED_API_VERSION,
        "python_client": DOCUMENTED_PYTHON_CLIENT,
        "rest_base": rest,
    }


class SpyTransport:
    """Test double. Production transmit must not call it."""

    def __init__(self) -> None:
        self.calls: list[object] = []

    def send(self, request: object) -> object:
        self.calls.append(request)
        raise AssertionError("broker transport was called")


def transmit(request: object, transport: SpyTransport | None = None) -> dict[str, object]:
    """Return without sending. The transport argument exists so tests can watch it."""

    if BROKER_TRANSMISSION_ENABLED is not False:
        raise ExecutionDisarmed("Broker transmission constant is not false.")
    del transport
    return {
        "sent": False,
        "reason": "disarmed",
        "preview": redact(request),
    }
