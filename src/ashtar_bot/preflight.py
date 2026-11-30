"""Read-only preflight. ``preflight`` never opens a socket; ``live_preflight`` reports on a read-only pass.

A missing fixture is a failed check, not a pretend connection. Example payloads
are labelled and are not GatesFX metadata.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from decimal import Decimal

import numpy as np

from ashtar_bot.broker import EndpointRejected, check_demo_account, demo_rest_base, parse_history
from ashtar_bot.indicators import rma, true_range
from ashtar_bot.models import FIRST_BAND_INDEX
from ashtar_bot.nwe import FIRST_SCRIPT_H, FIRST_SCRIPT_MULT
from ashtar_bot.risk import parse_instrument
from ashtar_bot.tl_reader import AccountRead, strictest_spacing_seconds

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
            # A count, not names: setting names like TL_PASSWORD must not appear in a report either.
            "ignored_credential_settings": len(present),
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


def live_preflight(read: AccountRead, base_url: str) -> dict[str, object]:
    """Turn one read-only pass over a real account into the same report shape as ``preflight``.

    Arming stays off here: this report only says whether the read side works.
    """

    fixture: dict[str, object] = {
        "environment_url": base_url,
        "expected_account_id": read.account.account_id or "",
        "account": read.raw.get("account"),
        "resolution": "5m",
    }
    if "instrument" in read.raw and read.quote is not None and read.account.currency:
        fixture.update(
            instrument=read.raw["instrument"],
            price=str(read.quote.ask),
            account_currency=read.account.currency,
            instrument_source="tradelocker_instrument_details",
        )
    if "history" in read.raw:
        fixture["history"] = read.raw["history"]
    report = preflight(fixture)
    checks = report["checks"]
    assert isinstance(checks, list)
    for check in checks:
        if check["name"] == "permissions":
            check.update(ok=True, detail="read-only GET requests only", orders_called=False)
        elif check["name"] == "connectivity":
            check.update(ok=True, contacted=True, detail="signed in and read the account")
    closed = read.closed_bars
    report.update(
        contacted=True,
        problems=list(read.problems),
        checks_passing_except_contact=bool(report["checks_passing_except_contact"]) and not read.problems,
        market=read.market,
        symbol=None if read.instrument is None else {
            "name": read.instrument.name,
            "tradable_instrument_id": read.instrument.tradable_instrument_id,
            "bar_source": read.instrument.bar_source,
            "type": read.instrument.instrument_type,
        },
        quote=None if read.quote is None else {"bid": read.quote.bid, "ask": read.quote.ask},
        closed_bars=None if closed is None else {
            "count": len(closed.bars),
            "dropped_forming": closed.dropped_forming,
            "gaps": closed.gaps,
            "enough_for_bands": len(closed.bars) > FIRST_BAND_INDEX,
        },
        rate_limit_spacing_seconds=None if read.config is None else strictest_spacing_seconds(read.config),
        instrument_summary=_spec_summary(read),
        instrument_diagnostics=read.spec_diagnostics,
        shadow_mode="full" if read.spec is not None and not read.problems else (
            "signals_only" if read.signal_only_ready() else "blocked"
        ),
    )
    return report


def _spec_summary(read: AccountRead) -> dict[str, object] | None:
    spec = read.spec
    if spec is None:
        return None
    summary: dict[str, object] = {
        "lot_size": str(spec.lot_size),
        "lot_step": str(spec.lot_step),
        "min_lot": str(spec.min_lot),
        "max_lot": str(spec.max_lot),
        "tick_size": str(spec.tick_size),
        "tick_cost": str(spec.tick_cost),
        "leverage": str(spec.leverage),
        "quoting_currency": spec.quoting_currency,
        "qty_units_vs_lots": "unresolved",
    }
    bars = read.closed_bars.bars if read.closed_bars is not None else ()
    if len(bars) >= 15:
        highs = np.array([float(str(bar["h"])) for bar in bars])
        lows = np.array([float(str(bar["l"])) for bar in bars])
        closes = np.array([float(str(bar["c"])) for bar in bars])
        atr = rma(true_range(highs, lows, closes), 14)[-1]
        if np.isfinite(atr) and atr > 0:
            stop_distance = Decimal(str(round(float(atr) * 2, 6)))
            loss = stop_distance / spec.tick_size * spec.tick_cost * spec.min_lot
            summary["atr14_m5"] = round(float(atr), 4)
            summary["min_lot_loss_at_2atr_stop"] = str(loss.quantize(Decimal("0.01")))
    return summary
