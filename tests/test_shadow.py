"""Shadow-mode tests on a made-up random-walk price path. Not market data."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal

import numpy as np
import pytest

from ashtar_bot.broker import AccountCheck
from ashtar_bot.risk import parse_instrument
from ashtar_bot.shadow import ShadowEngine
from ashtar_bot.tl_reader import M5_MS, Quote

START = datetime(2026, 9, 1, tzinfo=UTC)
BARS = 11_000


def spec():  # type: ignore[no-untyped-def]
    payload = {
        "s": "ok",
        "d": {
            "name": "XAUUSD", "type": "FOREX", "lotSize": 100, "lotStep": 0.01, "minLot": 0.01, "maxLot": 50,
            "leverage": 100, "quotingCurrency": "USD", "symbolStatus": "FULLY_OPEN",
            "tickSize": [{"leftRangeLimit": 0, "tickSize": 0.01}], "tickCost": [{"leftRangeLimit": 0, "tickCost": 1}],
        },
    }
    parsed, reason = parse_instrument(payload, price=Decimal("2600"), account_currency="USD", source="test_fixture")
    assert parsed is not None, reason
    return parsed


def path_bars(count: int = BARS, seed: int = 7) -> list[dict[str, object]]:
    rng = np.random.default_rng(seed)
    closes = 2600 + np.cumsum(rng.normal(0, 0.8, count))
    base = int(START.timestamp() * 1000)
    rows = []
    previous = closes[0]
    for i, close in enumerate(closes):
        high = max(previous, close) + abs(rng.normal(0, 0.3))
        low = min(previous, close) - abs(rng.normal(0, 0.3))
        rows.append({"t": base + i * M5_MS, "o": float(previous), "h": float(high), "l": float(low),
                     "c": float(close), "complete": True})
        previous = close
    return rows


@pytest.fixture(scope="module")
def bars() -> list[dict[str, object]]:
    return path_bars()


def engine(htf_mode: str = "1h+4h") -> ShadowEngine:
    account = AccountCheck(True, "demo_active", account_id="77", currency="USD", status="ACTIVE")
    return ShadowEngine(
        spec=spec(), account=account, base_url="https://demo.tradelocker.com", equity=Decimal("2000"),
        htf_mode=htf_mode,
    )


def after_last(bars: list[dict[str, object]], minutes: float = 1) -> datetime:
    last = datetime.fromtimestamp(int(str(bars[-1]["t"])) / 1000, tz=UTC)
    return last + timedelta(minutes=5 + minutes)


def test_warming_up_and_stale_inputs_are_blocked(bars: list[dict[str, object]]) -> None:
    shadow = engine()
    shadow.add_closed_bars(bars[:500])
    now = after_last(bars[:500])
    assert shadow.on_quote(Quote(2600.0, 2600.3, now), now)["reason"] == "warming_up"
    assert shadow.on_quote(Quote(2600.0, 2600.3, now - timedelta(minutes=1)), now)["reason"] == "quote_stale"
    later = now + timedelta(hours=1)
    assert shadow.on_quote(Quote(2600.0, 2600.3, later), later)["reason"] == "bars_stale"


def test_quote_inside_the_bands_does_nothing(bars: list[dict[str, object]]) -> None:
    shadow = engine()
    shadow.add_closed_bars(bars)
    now = after_last(bars)
    last = float(str(bars[-1]["c"]))
    assert shadow.on_quote(Quote(last, last + 0.3, now), now)["event"] == "none"
    assert shadow.log == []


def test_touch_goes_through_the_trend_filter(bars: list[dict[str, object]]) -> None:
    shadow = engine("1h+4h")
    shadow.add_closed_bars(bars)
    now = after_last(bars)
    last = float(str(bars[-1]["c"]))
    row = shadow.on_quote(Quote(last - 200, last - 199.7, now), now)
    assert row["side"] == "buy" and row["orders_sent"] is False
    assert row["event"] in ("would_open", "touch_blocked")
    assert row["htf"] in ("agree", "blocked_1h", "blocked_4h", "missing_htf")


def test_would_open_then_close_at_stop_with_one_signal_per_bar(bars: list[dict[str, object]]) -> None:
    shadow = engine("none")
    shadow.add_closed_bars(bars)
    now = after_last(bars)
    last = float(str(bars[-1]["c"]))
    opened = shadow.on_quote(Quote(last - 200, last - 199.7, now), now)
    assert opened["event"] == "would_open", opened
    assert Decimal(str(opened["lots"])) >= Decimal("0.01")
    assert opened["stop"] < opened["entry"] < opened["target"]  # type: ignore[operator]
    assert "broker_transmission_disarmed" in opened["preview_blocked"]  # type: ignore[operator]
    assert shadow.on_quote(Quote(last - 200, last - 199.7, now), now)["event"] == "none"
    stop = float(str(opened["stop"]))
    closed = shadow.on_quote(Quote(stop - 1, stop - 0.7, now + timedelta(seconds=5)), now + timedelta(seconds=5))
    assert closed["event"] == "would_close" and closed["reason"] == "stop"
    assert Decimal(str(closed["pnl"])) < 0
    assert shadow.completed_trades == 1 and shadow.position is None
    again = shadow.on_quote(Quote(last - 200, last - 199.7, now + timedelta(seconds=10)), now + timedelta(seconds=10))
    assert again["event"] == "none"  # still the same entry bar


def test_target_exit_and_size_refusal(bars: list[dict[str, object]]) -> None:
    shadow = engine("none")
    shadow.add_closed_bars(bars)
    now = after_last(bars)
    last = float(str(bars[-1]["c"]))
    opened = shadow.on_quote(Quote(last - 200, last - 199.7, now), now)
    target = float(str(opened["target"]))
    closed = shadow.on_quote(Quote(target + 1, target + 1.3, now), now)
    assert closed["reason"] == "target" and Decimal(str(closed["pnl"])) > 0

    tiny = engine("none")
    tiny.equity = Decimal("5")
    tiny.add_closed_bars(bars)
    row = tiny.on_quote(Quote(last - 200, last - 199.7, now), now)
    assert row["event"] == "touch_blocked" and str(row["reason"]).startswith("size_")


def test_duplicate_and_incomplete_bars_are_ignored(bars: list[dict[str, object]]) -> None:
    shadow = engine()
    assert shadow.add_closed_bars(bars[:10]) == 10
    assert shadow.add_closed_bars(bars[:10]) == 0
    assert shadow.add_closed_bars([{**bars[10], "complete": False}]) == 0


@pytest.mark.parametrize("tick_bands_usable", [True, False])
def test_run_shadow_polls_with_get_only_and_logs_events(  # type: ignore[no-untyped-def]
    tmp_path, bars, tick_bands_usable: bool
) -> None:
    import json

    from ashtar_bot.shadow import run_shadow
    from ashtar_bot.tl_client import Credentials, ReadClient
    from ashtar_bot.tl_reader import read_account

    last_close = float(str(bars[-1]["c"]))
    state = {"now": after_last(bars), "quote": {"ap": last_close + 0.3, "bp": last_close}}
    detail = {
        "name": "XAUUSD", "type": "FOREX", "lotSize": 100, "lotStep": 0.01, "minLot": 0.01, "maxLot": 50,
        "leverage": 100, "quotingCurrency": "USD", "symbolStatus": "FULLY_OPEN",
        "tickSize": [{"leftRangeLimit": 0, "tickSize": 0.01}], "tickCost": [{"leftRangeLimit": 0, "tickCost": 1}],
    }
    if not tick_bands_usable:
        detail["tickSize"] = [{"tickSize": 0.01}]  # no leftRangeLimit: the spec can't be built
    routes: dict[str, object] = {
        "/auth/jwt/all-accounts": {"accounts": [{"id": "77", "accNum": "1", "aaccountBalance": "2000"}]},
        "/trade/accounts": {"s": "ok", "d": [{"id": "77", "type": "demo", "status": "ACTIVE", "currency": "USD"}]},
        "/trade/config": {"s": "ok", "d": {k: {"id": k, "title": k, "columns": [{"id": "id"}]}
                                           for k in ("positionsConfig", "ordersConfig", "accountDetailsConfig")}},
        "/trade/accounts/77/instruments": {"s": "ok", "d": {"instruments": [{
            "name": "XAUUSD", "tradableInstrumentId": 316, "type": "FOREX",
            "routes": [{"id": 1, "type": "INFO"}, {"id": 2, "type": "TRADE"}]}]}},
        "/trade/instruments/316": {"s": "ok", "d": detail},
        "/trade/history": {"s": "ok", "d": {"barDetails": [
            {k: v for k, v in b.items() if k != "complete"} for b in bars
        ]}},
    }
    calls: list[str] = []

    def broker(method: str, url: str, headers: dict[str, str], body: bytes | None, timeout: float) -> tuple[int, bytes]:
        path = url.split("/backend-api", 1)[1].split("?", 1)[0]
        calls.append(method)
        if path == "/auth/jwt/token":
            expire = (state["now"] + timedelta(days=1)).isoformat()  # type: ignore[operator]
            return 201, json.dumps({"accessToken": "a", "refreshToken": "r", "expireDate": expire}).encode()
        if path == "/trade/quotes":
            return 200, json.dumps({"s": "ok", "d": state["quote"]}).encode()
        return 200, json.dumps(routes[path]).encode()

    clock = lambda: state["now"]  # noqa: E731
    client = ReadClient("https://demo.tradelocker.com", Credentials("e", "p", "s"), transport=broker, clock=clock)
    client.login()
    read = read_account(client, clock=clock)
    assert read.problems == (() if tick_bands_usable else ("tick_band_missing",)), read.problems

    def sleep(seconds: float) -> None:
        state["now"] = state["now"] + timedelta(seconds=seconds)  # type: ignore[operator]
        if state["now"] > after_last(bars, 1.2):  # type: ignore[operator]
            state["quote"] = {"ap": last_close - 199.7, "bp": last_close - 200}

    log = tmp_path / "shadow.jsonl"
    summary = run_shadow(client, read, log_path=str(log), max_minutes=1, clock=clock, sleep=sleep)
    assert summary["ok"] is True and summary["orders_sent"] is False
    assert set(calls) == {"POST", "GET"} and calls.count("POST") == 1
    rows = [json.loads(line) for line in log.read_text().splitlines()]
    assert rows and all(row["orders_sent"] is False for row in rows)
    assert rows[0]["side"] == "buy"
    assert summary["mode"] == ("full" if tick_bands_usable else "signals_only")
    if not tick_bands_usable:
        assert rows[0]["event"] == "would_signal" and summary["completed_trades"] == 0
        assert all("lots" not in row for row in rows)


def test_signals_only_engine_logs_signals_without_sizing_or_positions(bars: list[dict[str, object]]) -> None:
    account = AccountCheck(True, "demo_active", account_id="77", currency="USD", status="ACTIVE")
    shadow = ShadowEngine(
        spec=None, account=account, base_url="https://demo.tradelocker.com", equity=Decimal("0"),
        htf_mode="none", symbol="XAUUSD", spec_problem="tick_band_missing",
    )
    shadow.add_closed_bars(bars)
    now = after_last(bars)
    last = float(str(bars[-1]["c"]))
    row = shadow.on_quote(Quote(last - 200, last - 199.7, now), now)
    assert row["event"] == "would_signal" and row["side"] == "buy"
    assert row["signals_only"] == "tick_band_missing" and row["sizing"] == "unavailable: tick_band_missing"
    assert "lots" not in row and "target" not in row and "preview_blocked" not in row
    assert shadow.position is None and row["orders_sent"] is False
    assert row["stop"] < row["entry"]  # type: ignore[operator]
