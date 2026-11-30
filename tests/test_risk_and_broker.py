from __future__ import annotations

from decimal import Decimal
from pathlib import Path

import pytest

from ashtar_bot.broker import (
    BROKER_TRANSMISSION_ENABLED,
    BrokerView,
    EndpointRejected,
    SpyTransport,
    check_demo_account,
    demo_rest_base,
    normalize_rows,
    parse_history,
    plan_demo_orders,
    redact,
    reduce_broker_state,
    transmit,
)
from ashtar_bot.models import RiskCaps
from ashtar_bot.risk import (
    example_instrument_payload,
    floor_to_step,
    parse_instrument,
    size_by_risk,
)


def _spec(price: str = "2400"):
    spec, reason = parse_instrument(
        example_instrument_payload(),
        price=Decimal(price),
        account_currency="USD",
        source="EXAMPLE_ONLY_NOT_A_GATESFX_SPEC",
    )
    assert spec is not None, reason
    assert spec.is_example
    return spec


def test_floor_never_rounds_a_lot_up() -> None:
    assert floor_to_step(Decimal("0.0299"), Decimal("0.01")) == Decimal("0.02")


def test_risk_cap_floors_lots_and_does_not_treat_units_as_lots() -> None:
    decision = size_by_risk(
        equity=Decimal("50000"),
        entry=Decimal("2400"),
        stop=Decimal("2280"),
        spec=_spec(),
        risk_fraction=Decimal("0.0025"),
        max_notional_fraction=Decimal("0.20"),
    )
    assert decision.accepted
    assert decision.lots == Decimal("0.01")
    assert decision.units == Decimal("1.00")
    assert decision.actual_risk_cash == Decimal("120")
    assert decision.binding_constraint == "account_risk"
    assert decision.lots != decision.units


def test_tiny_account_is_refused_below_min_lot() -> None:
    decision = size_by_risk(
        equity=Decimal("1000"),
        entry=Decimal("2400"),
        stop=Decimal("2280"),
        spec=_spec(),
        risk_fraction=Decimal("0.0025"),
        max_notional_fraction=Decimal("0.20"),
    )
    assert not decision.accepted
    assert decision.reason == "below_min_lot"


def test_notional_cap_binds_before_a_huge_risk_size() -> None:
    decision = size_by_risk(
        equity=Decimal("50000"),
        entry=Decimal("2400"),
        stop=Decimal("2399.90"),
        spec=_spec(),
        risk_fraction=Decimal("0.0025"),
        max_notional_fraction=Decimal("0.20"),
    )
    assert decision.accepted
    assert decision.lots == Decimal("0.04")
    assert decision.binding_constraint == "notional_cap"


def test_missing_metadata_and_currency_and_halt_fail_closed() -> None:
    payload = example_instrument_payload()
    details = payload["d"]
    assert isinstance(details, dict)
    broken = {"s": "ok", "d": {key: value for key, value in details.items() if key != "lotStep"}}
    spec, reason = parse_instrument(broken, price=Decimal("2400"), account_currency="USD", source="broker_payload")
    assert spec is None and reason == "instrument_metadata_incomplete"
    mismatch, reason = parse_instrument(payload, price=Decimal("2400"), account_currency="EUR", source="broker_payload")
    assert mismatch is None and reason == "currency_conversion_unavailable"
    halted = {"s": "ok", "d": {**details, "symbolStatus": "TRADING_HALT"}}
    spec, reason = parse_instrument(halted, price=Decimal("2400"), account_currency="USD", source="broker_payload")
    assert spec is None and reason == "instrument_not_fully_open"
    high_band = {
        "s": "ok",
        "d": {
            **details,
            "tickSize": [{"leftRangeLimit": 10000, "tickSize": "0.01"}],
        },
    }
    spec, reason = parse_instrument(high_band, price=Decimal("2400"), account_currency="USD", source="broker_payload")
    assert spec is None and reason == "tick_band_missing"


def test_risk_caps_cannot_be_marked_approved() -> None:
    with pytest.raises(ValueError):
        RiskCaps(approved=True)


@pytest.mark.parametrize(
    "url",
    [
        "https://live.tradelocker.com",
        "https://live.tradelocker.com/backend-api",
        "https://demo.tradelocker.com.evil.com",
        "https://evil.com/demo.tradelocker.com",
        "https://demo.tradelocker.com@evil.com",
        "http://demo.tradelocker.com",
        "https://demo.tradelocker.com:8443",
        "https://demo.tradelocker.com/backend-api/redirect",
        "https://demo.tradelocker.com/backend-api?next=https://live.tradelocker.com",
        "https://api.tradelocker.com",
        "https://connect.tradelocker.com",
        "https://stg.tradelocker.com",
        "https://127.0.0.1",
        "https://user:pass@demo.tradelocker.com/backend-api",
    ],
)
def test_live_and_arbitrary_urls_are_rejected(url: str) -> None:
    with pytest.raises(EndpointRejected):
        demo_rest_base(url)


def test_official_demo_origins_normalize_to_the_rest_base() -> None:
    assert demo_rest_base("https://demo.tradelocker.com") == "https://demo.tradelocker.com/backend-api"
    assert demo_rest_base("https://demo.tradelocker.com/") == "https://demo.tradelocker.com/backend-api"
    assert demo_rest_base("https://DEMO.TRADELOCKER.COM/backend-api/") == "https://demo.tradelocker.com/backend-api"


def test_account_type_must_be_lowercase_demo_and_active() -> None:
    ok = check_demo_account(
        {"s": "ok", "d": [{"id": "42", "type": "demo", "status": "ACTIVE", "currency": "USD"}]},
        "42",
    )
    assert ok.ok and ok.reason == "demo_active"
    live = check_demo_account(
        {"s": "ok", "d": [{"id": "42", "type": "live", "status": "ACTIVE", "currency": "USD"}]},
        "42",
    )
    assert not live.ok and live.reason == "not_demo"
    shouted = check_demo_account(
        {"s": "ok", "d": [{"id": "42", "type": "DEMO", "status": "ACTIVE", "currency": "USD"}]},
        "42",
    )
    assert not shouted.ok
    missing = check_demo_account({"s": "ok", "d": [{"id": "7", "status": "ACTIVE"}]}, "42")
    assert missing.reason == "unknown_account"
    inactive = check_demo_account(
        {"s": "ok", "d": [{"id": "42", "type": "demo", "status": "SUSPENDED", "currency": "USD"}]},
        "42",
    )
    assert inactive.reason == "account_not_active"


def test_history_parser_accepts_chart_resolutions_and_never_marks_bars_closed() -> None:
    payload = {"s": "ok", "d": {"barDetails": [{"t": 1, "o": 1, "h": 2, "l": 0.5, "c": 1.5, "v": 0}]}}
    refused = parse_history(payload, "1m")
    assert refused["ok"] is False and refused["reason"] == "resolution_unsupported"
    for resolution in ("5m", "15m", "1H", "4H"):
        parsed = parse_history(payload, resolution)
        assert parsed["ok"] is True
        bars = parsed["bars"]
        assert isinstance(bars, list)
        assert bars[0]["complete"] is False
        assert bars[0]["source"] == "tradelocker_history_unconfirmed"


def test_order_lifecycle_fail_closed_and_idempotent_snapshot() -> None:
    accepted = reduce_broker_state(
        BrokerView(),
        {"type": "place_response", "http_status": 200, "body": {"s": "ok", "d": {"orderId": "55"}}},
    )
    assert accepted.phase == "entry_accepted_unfilled"
    assert accepted.qty is None
    unknown = reduce_broker_state(BrokerView(), {"type": "place_response", "http_status": 500, "body": None})
    assert unknown.phase == "halted" and unknown.kill
    rejected = reduce_broker_state(BrokerView(), {"type": "place_response", "http_status": 403, "body": {"s": "error"}})
    assert rejected.phase == "flat"
    naked = {
        "type": "position_snapshot",
        "positions": [{"id": "9", "side": "buy", "qty": "0.01", "stopLossId": None, "takeProfitId": None}],
        "orders": [],
    }
    unprotected = reduce_broker_state(accepted, naked)
    assert unprotected.phase == "open_unprotected" and unprotected.kill and unprotected.flatten_required
    protected_event = {
        "type": "position_snapshot",
        "positions": [{"id": "9", "side": "buy", "qty": "0.01", "stopLossId": "3", "takeProfitId": "4"}],
        "orders": [
            {"id": "3", "stopLoss": "2280", "stopLossType": "absolute"},
            {"id": "4", "takeProfit": "2410", "takeProfitType": "absolute"},
        ],
        "expected_stop": "2280",
        "expected_target": "2410",
        "tick": "0.01",
    }
    protected = reduce_broker_state(accepted, protected_event)
    again = reduce_broker_state(protected, protected_event)
    assert protected.phase == "open_protected"
    assert again.qty == protected.qty == "0.01"
    assert again.position_id == "9"
    mismatched = reduce_broker_state(
        accepted,
        {**protected_event, "expected_stop": "2000"},
    )
    assert mismatched.phase == "open_unprotected"
    modify = reduce_broker_state(protected, {"type": "modify_response", "http_status": 500, "body": None})
    assert modify.flatten_required and modify.kill and modify.phase == "open_unprotected"
    closing = reduce_broker_state(protected, {"type": "close_response", "http_status": 200, "body": {"s": "ok"}})
    assert closing.phase == "flatten_unconfirmed"
    flat = reduce_broker_state(closing, {"type": "position_snapshot", "positions": [], "orders": []})
    assert flat.phase == "flat"
    many = reduce_broker_state(
        accepted,
        {"type": "position_snapshot", "positions": [{}, {}], "orders": []},
    )
    assert many.phase == "halted"


def test_column_map_is_required_and_secrets_are_redacted() -> None:
    assert normalize_rows(["id"], [["1"], ["2"]]) is not None
    assert normalize_rows(["id"], [["1", "extra"]]) is None
    assert redact({"password": "hunter2", "nested": {"accessToken": "abc"}, "qty": 1}) == {
        "password": "***",
        "nested": {"accessToken": "***"},
        "qty": 1,
    }


def test_preview_never_chooses_a_qty_and_transmit_does_not_call_transport() -> None:
    assert BROKER_TRANSMISSION_ENABLED is False
    account = check_demo_account(
        {"s": "ok", "d": [{"id": "42", "type": "demo", "status": "ACTIVE", "currency": "USD"}]},
        "42",
    )
    decision = size_by_risk(
        equity=Decimal("50000"),
        entry=Decimal("2400"),
        stop=Decimal("2280"),
        spec=_spec(),
        risk_fraction=Decimal("0.0025"),
        max_notional_fraction=Decimal("0.20"),
    )
    plan = plan_demo_orders(
        base_url="https://demo.tradelocker.com",
        account=account,
        spec=_spec(),
        size=decision,
        side="buy",
        entry=Decimal("2400"),
        stop=Decimal("2280"),
        target=Decimal("2450"),
    )
    assert plan["transmittable"] is False
    assert "broker_transmission_disarmed" in plan["blocked"]
    commands = plan["commands"]
    assert isinstance(commands, list) and commands
    body = commands[0]["body"]
    assert isinstance(body, dict)
    assert body["qty"] is None
    assert body["validity"] == "IOC"
    assert body["stopLossType"] == "absolute"
    bad_prices = plan_demo_orders(
        base_url="https://live.tradelocker.com",
        account=account,
        spec=_spec(),
        size=decision,
        side="buy",
        entry=Decimal("2400"),
        stop=Decimal("2500"),
        target=Decimal("2300"),
    )
    assert bad_prices["commands"] == []
    assert "endpoint_rejected" in bad_prices["blocked"]
    spy = SpyTransport()
    result = transmit(plan, spy)
    assert result["sent"] is False
    assert spy.calls == []


def test_package_source_does_not_open_a_network_client() -> None:
    root = Path(__file__).resolve().parents[1] / "src" / "ashtar_bot"
    banned = ("import requests", "import httpx", "import socket", "urlopen", "TLAPI(", "http.client")
    for path in root.rglob("*.py"):
        text = path.read_text()
        for token in banned:
            assert token not in text, f"{path.name} contains {token}"
