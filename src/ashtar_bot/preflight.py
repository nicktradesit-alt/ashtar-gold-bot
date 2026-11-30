"""Read-only preflight. This module does not open a socket.

A missing fixture is a failed check, not a pretend connection. Example payloads
are labelled and are not GatesFX metadata.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from decimal import Decimal

from ashtar_bot.broker import EndpointRejected, check_demo_account, demo_rest_base, parse_history
from ashtar_bot.models import FIRST_BAND_INDEX
from ashtar_bot.nwe import FIRST_SCRIPT_H, FIRST_SCRIPT_MULT
from ashtar_bot.risk import parse_instrument

IGNORED_SECRET_ENV = ("TL_EMAIL", "TL_PASSWORD", "TL_SERVER", "TRADELOCKER_PASSWORD")
READ_ONLY_ENDPOINTS = (
    "GET /auth/jwt/all-accounts",
    "GET /trade/accounts",
    "GET /trade/accounts/{accountId}/instruments",
    "GET /trade/instruments/{tradableInstrumentId}",
    "GET /trade/history?resolution=5m",
)


def preflight(fixture: Mapping[str, object] | None = None) -> dict[str, object]:
    checks: list[dict[str, object]] = []
    present = [name for name in IGNORED_SECRET_ENV if os.environ.get(name)]
    checks.append(
        {
            "name": "credentials",
            "ok": True,
            "detail": "no credential values are read into this report",
            "ignored_env_names": present,
        }
    )
    checks.append(_environment_check(None if fixture is None else fixture.get("environment_url")))
    checks.append(_account_check(fixture))
    checks.append(_instrument_check(fixture))
    checks.append(_history_check(fixture))
    checks.append(
        {
            "name": "permissions",
            "ok": False,
            "detail": "read-only endpoint list is planned; none were called",
            "planned_reads": list(READ_ONLY_ENDPOINTS),
            "orders_called": False,
        }
    )
    checks.append(
        {
            "name": "connectivity",
            "ok": False,
            "contacted": False,
            "detail": "this build did not contact TradeLocker or GatesFX",
        }
    )
    named = {str(item["name"]): item for item in checks}
    ready = all(bool(named[name]["ok"]) for name in ("environment", "account", "instrument", "history"))
    return {
        "ready_for_arming": False,
        "checks_passing_except_contact": ready,
        "contacted": False,
        "orders_disarmed": True,
        "checks": checks,
        "band_defaults": {"h": FIRST_SCRIPT_H, "mult": FIRST_SCRIPT_MULT, "active": False},
    }


def _environment_check(url: object) -> dict[str, object]:
    if not isinstance(url, str) or not url:
        return {"name": "environment", "ok": False, "detail": "demo URL not provided"}
    try:
        base = demo_rest_base(url)
    except EndpointRejected as exc:
        return {"name": "environment", "ok": False, "detail": str(exc)}
    return {"name": "environment", "ok": True, "detail": base}


def _account_check(fixture: Mapping[str, object] | None) -> dict[str, object]:
    if fixture is None or "account" not in fixture:
        return {"name": "account", "ok": False, "detail": "account type not provided; fail closed"}
    account = fixture.get("account")
    expected = fixture.get("expected_account_id")
    if not isinstance(expected, str) or not expected:
        return {"name": "account", "ok": False, "detail": "expected demo account id missing"}
    verdict = check_demo_account(account, expected)
    return {"name": "account", "ok": verdict.ok, "detail": verdict.reason}


def _instrument_check(fixture: Mapping[str, object] | None) -> dict[str, object]:
    if fixture is None or "instrument" not in fixture:
        return {"name": "instrument", "ok": False, "detail": "Gold instrument metadata missing"}
    price = fixture.get("price")
    currency = fixture.get("account_currency")
    if not isinstance(currency, str):
        return {"name": "instrument", "ok": False, "detail": "account currency missing"}
    try:
        parsed = Decimal(str(price))
    except Exception:
        return {"name": "instrument", "ok": False, "detail": "price missing"}
    spec, reason = parse_instrument(
        fixture.get("instrument"),
        price=parsed,
        account_currency=currency,
        source=str(fixture.get("instrument_source") or "unverified_fixture"),
    )
    if spec is None:
        return {"name": "instrument", "ok": False, "detail": reason}
    return {
        "name": "instrument",
        "ok": True,
        "detail": reason,
        "example": spec.is_example,
        "source": spec.source,
    }


def _history_check(fixture: Mapping[str, object] | None) -> dict[str, object]:
    if fixture is None or "history" not in fixture:
        return {
            "name": "history",
            "ok": False,
            "detail": f"M5 history not provided; snapshot warmup needs more than {FIRST_BAND_INDEX} bars",
        }
    parsed = parse_history(fixture.get("history"), str(fixture.get("resolution") or ""))
    if not parsed.get("ok"):
        return {"name": "history", "ok": False, "detail": parsed.get("reason")}
    bars = parsed.get("bars")
    count = len(bars) if isinstance(bars, list) else 0
    enough = count > FIRST_BAND_INDEX
    complete_flags = [bool(bar.get("complete")) for bar in bars] if isinstance(bars, list) else []
    return {
        "name": "history",
        "ok": enough and not any(complete_flags),
        "detail": "parsed as unconfirmed broker bars" if enough else "shorter than snapshot warmup",
        "bars": count,
        "any_marked_complete": any(complete_flags),
    }
