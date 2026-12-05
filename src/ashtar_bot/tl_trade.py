"""TradeLocker order client: market orders with the stop and target attached, positions, closes.

Rules (from AGENTS.md):
- A POST is never retried. If its outcome is unknown, the caller must reconcile from a
  positions snapshot before doing anything else.
- An order id is not a fill and a close request is not flat: callers confirm from positions.
- Every order carries an absolute stop loss and take profit.
- Only documented endpoints; quantities are lots (the close endpoint documents qty as lots).
"""

from __future__ import annotations

import json
import logging
from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal

from ashtar_bot.broker import normalize_rows, parse_close_response, parse_place_response
from ashtar_bot.tl_client import AuthLost, ReadClient, RequestRejected, TransportError, UpstreamError, _parse_json

log = logging.getLogger(__name__)
STRATEGY_TAG = "ashtar"


@dataclass(frozen=True)
class OrderResult:
    outcome: str  # accepted | rejected | unknown
    order_id: str | None
    detail: str = ""


@dataclass(frozen=True)
class Position:
    id: str
    instrument_id: str
    side: str
    qty: Decimal
    avg_price: Decimal
    stop_loss_id: str | None
    take_profit_id: str | None

    @property
    def protected(self) -> bool:
        return bool(self.stop_loss_id) and bool(self.take_profit_id)


class TradeClient(ReadClient):
    """ReadClient plus the four write calls the bot needs. Built only by the trade command."""

    def __init__(self, *args: object, **kwargs: object) -> None:
        super().__init__(*args, **kwargs)  # type: ignore[arg-type]

    # ---- reads -------------------------------------------------------------------------
    def _trade_get(self, path: str) -> object:
        return self._authed("GET", path, None)

    def positions(self, account_id: str, columns: list[str]) -> list[Position]:
        body = self._trade_get(f"/trade/accounts/{_digits(account_id)}/positions")
        data = body.get("d") if isinstance(body, dict) and body.get("s") == "ok" else None
        rows = data.get("positions") if isinstance(data, dict) else None
        table = normalize_rows(columns, rows)
        if table is None:
            raise UpstreamError("/positions", 200, "positions do not match positionsConfig")
        out = []
        for row in table:
            try:
                out.append(
                    Position(
                        id=str(row["id"]),
                        instrument_id=str(row["tradableInstrumentId"]),
                        side=str(row["side"]).lower(),
                        qty=Decimal(str(row["qty"])),
                        avg_price=Decimal(str(row["avgPrice"])),
                        stop_loss_id=_opt(row.get("stopLossId")),
                        take_profit_id=_opt(row.get("takeProfitId")),
                    )
                )
            except (KeyError, ArithmeticError, ValueError):
                raise UpstreamError("/positions", 200, "position row missing a required column") from None
        return out

    def equity(self, account_id: str, columns: list[str]) -> Decimal:
        body = self._trade_get(f"/trade/accounts/{_digits(account_id)}/state")
        data = body.get("d") if isinstance(body, dict) and body.get("s") == "ok" else None
        values = data.get("accountDetailsData") if isinstance(data, dict) else None
        if not isinstance(values, list) or len(values) != len(columns):
            raise UpstreamError("/state", 200, "state does not match accountDetailsConfig")
        named = dict(zip(columns, values, strict=True))
        for key in ("projectedBalance", "equity"):
            if key in named:
                try:
                    value = Decimal(str(named[key]))
                except ArithmeticError:
                    break
                if value.is_finite():
                    return value
        raise UpstreamError("/state", 200, "no equity column (projectedBalance) in account state")

    # ---- writes (no retries) -----------------------------------------------------------
    def place_market(
        self,
        account_id: str,
        *,
        instrument_id: str,
        route_id: str,
        side: str,
        lots: Decimal,
        stop_loss: Decimal,
        take_profit: Decimal,
    ) -> OrderResult:
        if side not in ("buy", "sell") or lots <= 0:
            raise RequestRejected("bad side or size")
        if (side == "buy" and not stop_loss < take_profit) or (side == "sell" and not take_profit < stop_loss):
            raise RequestRejected("stop and target are on the wrong sides")
        body = {
            "qty": float(lots),
            "routeId": int(_digits(route_id)),
            "side": side,
            "validity": "IOC",
            "type": "market",
            "price": 0,
            "tradableInstrumentId": int(_digits(instrument_id)),
            "stopLoss": float(stop_loss),
            "stopLossType": "absolute",
            "takeProfit": float(take_profit),
            "takeProfitType": "absolute",
            "strategyId": STRATEGY_TAG,
        }
        try:
            status, parsed = self._write("POST", f"/trade/accounts/{_digits(account_id)}/orders", body)
        except TransportError as exc:
            return OrderResult("unknown", None, f"network: {exc}")
        verdict = parse_place_response(status, parsed)
        return OrderResult(str(verdict["outcome"]), _opt(verdict.get("order_id")), f"http {status}")

    def close_position(self, position_id: str) -> str:
        try:
            status, parsed = self._write("DELETE", f"/trade/positions/{_digits(position_id)}", {"qty": 0})
        except TransportError:
            return "unknown"
        if status == 204:
            return "close_requested"
        return str(parse_close_response(status, parsed)["outcome"])

    # ---- plumbing ----------------------------------------------------------------------
    def _authed(self, method: str, path: str, payload: object) -> object:
        if self._acc_num is None:
            raise RequestRejected("select_account(accNum) first")
        headers = {
            "Accept": "application/json",
            "accNum": self._acc_num,
            "Authorization": f"Bearer {self._fresh_session().access}",
        }
        status, raw = self._send(method, path, headers, None)
        if status == 401:
            self._mark_lost()
            raise AuthLost(f"{path} answered 401")
        if status != 200:
            raise UpstreamError(path, status, "not 200")
        return _parse_json(path, status, raw)

    def _write(self, method: str, path: str, payload: Mapping[str, object]) -> tuple[int, object]:
        if self._acc_num is None:
            raise RequestRejected("select_account(accNum) first")
        headers = {
            "Accept": "application/json",
            "Content-Type": "application/json",
            "accNum": self._acc_num,
            "Authorization": f"Bearer {self._fresh_session().access}",
        }
        status, raw = self._send(method, path, headers, json.dumps(payload).encode())
        log.info("%s %s -> %s", method, path, status)
        if status == 401:
            self._mark_lost()
            raise AuthLost(f"{path} answered 401")
        try:
            parsed = json.loads(raw.decode("utf-8")) if raw else None
        except (UnicodeDecodeError, json.JSONDecodeError):
            parsed = None
        return status, parsed


def _digits(value: object) -> str:
    text = str(value)
    if not text.isdigit():
        raise RequestRejected("ids must be digits")
    return text


def _opt(value: object) -> str | None:
    if value in (None, "", 0, "0", "null"):
        return None
    return str(value)
