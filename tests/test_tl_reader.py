"""Payload shapes follow public-api.tradelocker.com. Values are made up for tests, not broker data."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from ashtar_bot.tl_client import Credentials, ReadClient
from ashtar_bot.tl_reader import (
    M5_MS,
    DataRefused,
    confirm_closed_bars,
    find_instrument,
    parse_config,
    parse_market_spec,
    parse_quote,
    read_account,
    strictest_spacing_seconds,
)

NOW = datetime(2026, 11, 30, 12, 2, 30, tzinfo=UTC)


def config_payload(rate_limits: object = None) -> dict[str, object]:
    panel = {"id": "p", "title": "t", "columns": [{"id": "id"}, {"id": "tradableInstrumentId"}, {"id": "side"}]}
    return {
        "s": "ok",
        "d": {
            "positionsConfig": panel,
            "ordersConfig": panel,
            "accountDetailsConfig": {"id": "a", "title": "a", "columns": [{"id": "balance"}, {"id": "equity"}]},
            "rateLimits": rate_limits
            if rate_limits is not None
            else [{"rateLimitType": "QUOTES", "measure": "SECONDS", "intervalNum": 1, "limit": 2}],
            "limits": [{"limitType": "QUOTES_HISTORY_BARS", "limit": 20000}],
        },
    }


def instruments_payload(*rows: dict[str, object]) -> dict[str, object]:
    return {"s": "ok", "d": {"instruments": list(rows)}}


def gold_row(name: str = "XAUUSD", **extra: object) -> dict[str, object]:
    row: dict[str, object] = {
        "id": 1,
        "name": name,
        "tradableInstrumentId": 316,
        "type": "FOREX",
        "marketDataExchange": "x",
        "tradingExchange": "x",
        "barSource": "BID",
        "routes": [{"id": 451, "type": "INFO"}, {"id": 452, "type": "TRADE"}],
    }
    row.update(extra)
    return row


def details_payload() -> dict[str, object]:
    return {
        "s": "ok",
        "d": {
            "name": "XAUUSD",
            "type": "FOREX",
            "lotSize": 100,
            "lotStep": 0.01,
            "minLot": 0.01,
            "maxLot": 50,
            "leverage": 100,
            "quotingCurrency": "USD",
            "symbolStatus": "FULLY_OPEN",
            "marketDataExchange": "x",
            "tradingExchange": "x",
            "tickSize": [{"leftRangeLimit": 0, "tickSize": 0.01}],
            "tickCost": [{"leftRangeLimit": 0, "tickCost": 1}],
        },
    }


def bars(start: datetime, count: int, step_ms: int = M5_MS) -> list[dict[str, object]]:
    base = int(start.timestamp() * 1000)
    return [
        {"t": base + i * step_ms, "o": 2600.0 + i, "h": 2602.0 + i, "l": 2599.0 + i, "c": 2601.0 + i, "v": 1}
        for i in range(count)
    ]


def history_payload(rows: list[dict[str, object]]) -> dict[str, object]:
    return {"s": "ok", "d": {"barDetails": rows}}


# --- config -----------------------------------------------------------------


def test_config_columns_and_rate_limits() -> None:
    config = parse_config(config_payload())
    assert config.columns["positionsConfig"] == ("id", "tradableInstrumentId", "side")
    assert config.rate_limits[0].min_spacing_seconds() == 0.5
    assert config.limits == {"QUOTES_HISTORY_BARS": 20000}
    assert strictest_spacing_seconds(config) == 1.0


def test_config_accepts_single_object_rate_limit_and_respects_tight_limits() -> None:
    config = parse_config(config_payload({"rateLimitType": "ALL", "measure": "MINUTES", "intervalNum": 1, "limit": 20}))
    assert strictest_spacing_seconds(config) == 3.0


@pytest.mark.parametrize(
    "mutate,reason",
    [
        (lambda d: d.pop("positionsConfig"), "config_panel_missing"),
        (lambda d: d["ordersConfig"].update(columns=[{"id": "a"}, {"id": "a"}]), "config_duplicate_column"),
        (lambda d: d["ordersConfig"].update(columns=[{"description": "no id"}]), "config_unreadable"),
        (lambda d: d.update(rateLimits=[{"rateLimitType": "X", "measure": "HOURS", "intervalNum": 1, "limit": 1}]),
         "config_rate_limit_unreadable"),
        (lambda d: d.update(rateLimits=[{"rateLimitType": "X", "measure": "SECONDS", "intervalNum": 1, "limit": 0}]),
         "config_rate_limit_unreadable"),
    ],
)
def test_config_fails_closed(mutate, reason: str) -> None:  # type: ignore[no-untyped-def]
    payload = config_payload()
    mutate(payload["d"])
    with pytest.raises(DataRefused) as exc:
        parse_config(payload)
    assert exc.value.reason == reason


# --- instrument lookup ------------------------------------------------------


@pytest.mark.parametrize("name", ["XAUUSD", "XAUUSD.", "XAUUSD+", "xauusd.m", "GOLD"])
def test_gold_found_under_broker_spellings(name: str) -> None:
    gold = find_instrument(instruments_payload(gold_row(name), gold_row("EURUSD", tradableInstrumentId=1)))
    assert (gold.tradable_instrument_id, gold.info_route_id, gold.trade_route_id) == ("316", "451", "452")
    assert gold.bar_source == "BID"


def test_two_gold_symbols_are_refused_unless_named() -> None:
    payload = instruments_payload(gold_row("XAUUSD"), gold_row("XAUUSD.pro", tradableInstrumentId=999))
    with pytest.raises(DataRefused) as exc:
        find_instrument(payload)
    assert exc.value.reason == "symbol_ambiguous"
    assert find_instrument(payload, preferred_name="XAUUSD.pro").tradable_instrument_id == "999"


@pytest.mark.parametrize(
    "row,reason",
    [
        (gold_row("EURUSD"), "symbol_not_found"),
        (gold_row(type="FUTURES"), "symbol_is_futures"),
        (gold_row(routes=[{"id": 451, "type": "INFO"}]), "symbol_route_missing"),
        (gold_row(tradableInstrumentId=None), "symbol_id_missing"),
    ],
)
def test_gold_lookup_fails_closed(row: dict[str, object], reason: str) -> None:
    with pytest.raises(DataRefused) as exc:
        find_instrument(instruments_payload(row))
    assert exc.value.reason == reason


def test_spec_uses_ids_from_the_instrument_list_and_is_not_an_example() -> None:
    gold = find_instrument(instruments_payload(gold_row()))
    spec = parse_market_spec(
        details_payload(), gold, price=Decimal("2600"), account_currency="USD", source="tradelocker_instrument_details"
    )
    assert spec.tradable_instrument_id == "316" and spec.route_id == "452"
    assert spec.is_example is False and spec.min_lot == Decimal("0.01")


def test_spec_refuses_missing_metadata_and_currency_mismatch() -> None:
    gold = find_instrument(instruments_payload(gold_row()))
    broken = details_payload()
    del broken["d"]["minLot"]  # type: ignore[attr-defined]
    with pytest.raises(DataRefused, match="instrument_metadata_incomplete"):
        parse_market_spec(broken, gold, price=Decimal("2600"), account_currency="USD", source="x")
    with pytest.raises(DataRefused, match="currency_conversion_unavailable"):
        parse_market_spec(details_payload(), gold, price=Decimal("2600"), account_currency="EUR", source="x")


# --- quotes -----------------------------------------------------------------


def test_quote_parsing_and_age() -> None:
    quote = parse_quote({"s": "ok", "d": {"ap": 2601.5, "bp": 2601.1, "as": 1, "bs": 1}}, NOW)
    assert (quote.bid, quote.ask) == (2601.1, 2601.5)
    assert quote.age(NOW + timedelta(seconds=3)) == timedelta(seconds=3)


@pytest.mark.parametrize(
    "body,reason",
    [
        ({"ap": 2601.5}, "quote_side_missing"),
        ({"ap": 2600.0, "bp": 2601.0}, "quote_crossed_or_nonpositive"),
        ({"ap": "nan", "bp": 2601.0}, "quote_side_missing"),
        ({"ap": 1.0, "bp": 0}, "quote_crossed_or_nonpositive"),
    ],
)
def test_bad_quotes_fail_closed(body: dict[str, object], reason: str) -> None:
    with pytest.raises(DataRefused) as exc:
        parse_quote({"s": "ok", "d": body}, NOW)
    assert exc.value.reason == reason


def test_naive_quote_time_is_refused() -> None:
    with pytest.raises(DataRefused, match="quote_time_naive"):
        parse_quote({"s": "ok", "d": {"ap": 2.0, "bp": 1.0}}, datetime(2026, 1, 1))


# --- closed bars ------------------------------------------------------------


def test_forming_bar_is_dropped_and_closed_bars_marked_complete() -> None:
    start = datetime(2026, 11, 30, 11, 50, tzinfo=UTC)
    rows = bars(start, 3)  # 11:50, 11:55, 12:00; at 12:02:30 the 12:00 bar is still forming
    closed = confirm_closed_bars(history_payload(rows), NOW)
    assert [bar["t"] for bar in closed.bars] == [rows[0]["t"], rows[1]["t"]]
    assert closed.dropped_forming == 1
    assert all(bar["complete"] for bar in closed.bars)


def test_gaps_are_counted_not_filled() -> None:
    start = datetime(2026, 11, 30, 10, 0, tzinfo=UTC)
    rows = bars(start, 2) + bars(start + timedelta(minutes=30), 2)
    closed = confirm_closed_bars(history_payload(rows), NOW)
    assert closed.gaps == 1 and len(closed.bars) == 4


@pytest.mark.parametrize(
    "rows,reason",
    [
        ([{"t": 1_700_000_000_123, "o": 1.0, "h": 1.0, "l": 1.0, "c": 1.0}], "bar_off_m5_grid"),
        (bars(datetime(2026, 11, 30, 10, tzinfo=UTC), 2)[::-1], "bar_order_or_duplicate"),
        (bars(datetime(2026, 11, 30, 10, tzinfo=UTC), 1) * 2, "bar_order_or_duplicate"),
        ([{"t": 1_764_500_400_000, "o": 2.0, "h": 1.0, "l": 0.5, "c": 1.0}], "bar_range_invalid"),
        ([{"t": 1_764_500_400_000, "o": 0.0, "h": 1.0, "l": 0.0, "c": 1.0}], "bar_price_invalid"),
    ],
)
def test_bad_history_fails_closed(rows: list[dict[str, object]], reason: str) -> None:
    with pytest.raises(DataRefused) as exc:
        confirm_closed_bars(history_payload(rows), NOW)
    assert exc.value.reason == reason


# --- the read-only sequence against a fake broker ---------------------------


class Broker:
    """A fake TradeLocker that answers by path and records calls."""

    def __init__(self, routes: dict[str, object]) -> None:
        self.routes = routes
        self.calls: list[tuple[str, str]] = []

    def __call__(
        self, method: str, url: str, headers: dict[str, str], body: bytes | None, timeout: float
    ) -> tuple[int, bytes]:
        path = url.split("/backend-api", 1)[1].split("?", 1)[0]
        self.calls.append((method, url))
        if path == "/auth/jwt/token":
            expire = (NOW + timedelta(days=3650)).isoformat().replace("+00:00", "Z")
            return 201, json.dumps({"accessToken": "a", "refreshToken": "r", "expireDate": expire}).encode()
        if path not in self.routes:
            return 404, b"{}"
        return 200, json.dumps(self.routes[path]).encode()


def healthy_routes() -> dict[str, object]:
    return {
        "/auth/jwt/all-accounts": {"accounts": [{"id": "77", "accNum": "1", "currency": "USD", "status": "ACTIVE"}]},
        "/trade/accounts": {"s": "ok", "d": [{"id": "77", "type": "demo", "status": "ACTIVE", "currency": "USD"}]},
        "/trade/config": config_payload(),
        "/trade/accounts/77/instruments": instruments_payload(gold_row()),
        "/trade/quotes": {"s": "ok", "d": {"ap": 2601.5, "bp": 2601.1}},
        "/trade/instruments/316": details_payload(),
        "/trade/history": history_payload(bars(datetime(2026, 11, 25, 12, 0, tzinfo=UTC), 1200)),
    }


def client_for(broker: Broker) -> ReadClient:
    client = ReadClient("https://demo.tradelocker.com", Credentials("e", "p", "s"), transport=broker, clock=lambda: NOW)
    client.login()
    return client


def test_read_account_collects_everything_with_get_only() -> None:
    broker = Broker(healthy_routes())
    result = read_account(client_for(broker), clock=lambda: NOW)
    assert result.problems == ()
    assert result.account.ok and result.acc_num == "1"
    assert result.spec is not None and result.spec.route_id == "452"
    assert result.closed_bars is not None and len(result.closed_bars.bars) == 1200
    assert {method for method, _ in broker.calls} == {"POST", "GET"}
    assert sum(1 for method, _ in broker.calls if method == "POST") == 1
    history_url = next(url for _, url in broker.calls if "/trade/history" in url)
    assert "routeId=451" in history_url and "resolution=5m" in history_url


def test_read_account_reports_every_problem() -> None:
    routes = healthy_routes()
    routes["/trade/accounts"] = {"s": "ok", "d": [{"id": "77", "type": "live", "status": "ACTIVE", "currency": "USD"}]}
    routes["/trade/quotes"] = {"s": "ok", "d": {"ap": 2601.5}}
    result = read_account(client_for(Broker(routes)), clock=lambda: NOW)
    assert "not_demo" in result.problems
    assert "quote_side_missing" in result.problems and "instrument_needs_price" in result.problems


def test_several_accounts_need_a_choice() -> None:
    routes = healthy_routes()
    routes["/auth/jwt/all-accounts"] = {"accounts": [{"id": "1", "accNum": "1"}, {"id": "2", "accNum": "2"}]}
    result = read_account(client_for(Broker(routes)), clock=lambda: NOW)
    assert result.problems == ("account_choice_needed",)
    chosen = read_account(client_for(Broker(routes)), account_id="2", clock=lambda: NOW)
    assert chosen.acc_num == "2"
    assert "http_404_/trade/accounts/2/instruments" in chosen.problems


def test_preflight_live_command_reports_ready_reads_and_records_redacted(
    monkeypatch: pytest.MonkeyPatch, tmp_path
) -> None:  # type: ignore[no-untyped-def]
    import io

    from ashtar_bot.cli import main

    monkeypatch.setenv("TL_EMAIL", "trader@example.com")
    monkeypatch.setenv("TL_PASSWORD", "pw-SECRET")
    monkeypatch.setenv("TL_SERVER", "SRV")
    broker = Broker(healthy_routes())
    out = io.StringIO()
    code = main(["preflight", "--live", "--record", str(tmp_path)], stdout=out, transport=broker)
    report = json.loads(out.getvalue())
    assert code == 0, report["problems"]
    assert report["contacted"] is True and report["orders_sent"] is False
    assert report["ready_for_arming"] is False
    assert report["symbol"]["name"] == "XAUUSD" and report["market"] == "gold"
    assert report["instrument_summary"]["min_lot"] == "0.01"
    assert "min_lot_loss_at_2atr_stop" in report["instrument_summary"]
    assert {method for method, _ in broker.calls} <= {"POST", "GET"}
    saved = " ".join(path.read_text() for path in tmp_path.iterdir())
    assert "pw-SECRET" not in saved and "trader@example.com" not in saved
    assert (tmp_path / "instrument.json").exists()


def test_preflight_live_fails_when_account_is_live() -> None:
    import io

    from ashtar_bot.cli import main

    routes = healthy_routes()
    routes["/trade/accounts"] = {"s": "ok", "d": [{"id": "77", "type": "live", "status": "ACTIVE", "currency": "USD"}]}
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv("TL_EMAIL", "e")
        mp.setenv("TL_PASSWORD", "p")
        mp.setenv("TL_SERVER", "s")
        out = io.StringIO()
        assert main(["preflight", "--live"], stdout=out, transport=Broker(routes)) == 1
    assert "not_demo" in json.loads(out.getvalue())["problems"]


@pytest.mark.parametrize("name", ["NAS100", "US100", "USTEC", "NAS100.cash", "ustech100", "NDX"])
def test_nasdaq_found_under_broker_spellings(name: str) -> None:
    payload = instruments_payload(gold_row(), gold_row(name, tradableInstrumentId=500, type="INDICES"))
    found = find_instrument(payload, "nasdaq")
    assert found.tradable_instrument_id == "500" and found.instrument_type == "INDICES"
    assert find_instrument(payload, "gold").tradable_instrument_id == "316"


def test_nasdaq_futures_and_unknown_markets_are_refused() -> None:
    with pytest.raises(DataRefused) as exc:
        find_instrument(instruments_payload(gold_row("NAS100", type="FUTURES")), "nasdaq")
    assert exc.value.reason == "symbol_is_futures"
    with pytest.raises(DataRefused, match="market_unknown"):
        find_instrument(instruments_payload(gold_row()), "oil")


def test_read_account_for_nasdaq() -> None:
    routes = healthy_routes()
    routes["/trade/accounts/77/instruments"] = instruments_payload(
        gold_row(), gold_row("US100", tradableInstrumentId=500, type="INDICES")
    )
    nasdaq_details = details_payload()
    nasdaq_details["d"]["name"] = "US100"  # type: ignore[index]
    routes["/trade/instruments/500"] = nasdaq_details
    result = read_account(client_for(Broker(routes)), market="nasdaq", clock=lambda: NOW)
    assert result.problems == (), result.problems
    assert result.market == "nasdaq" and result.instrument is not None and result.instrument.name == "US100"


# --- missing or unusable tick bands --------------------------------------------


@pytest.mark.parametrize(
    "tick_size",
    [
        [],
        [{"tickSize": 0.01}],
        [{"leftRangeLimit": 999999, "tickSize": 0.01}],
        [{"leftRangeLimit": 0, "tickSize": None}],
    ],
)
def test_unusable_tick_bands_allow_signals_only_and_explain_why(tick_size: list[object]) -> None:
    from ashtar_bot.preflight import live_preflight

    routes = healthy_routes()
    details = details_payload()
    details["d"]["tickSize"] = tick_size  # type: ignore[index]
    routes["/trade/instruments/316"] = details
    result = read_account(client_for(Broker(routes)), clock=lambda: NOW)
    assert result.spec is None and result.problems == ("tick_band_missing",)
    assert result.spec_problem == "tick_band_missing" and result.signal_only_ready()
    diag = result.spec_diagnostics
    assert diag is not None and diag["tickSize"]["selected"] is None  # type: ignore[index]
    assert diag["tickCost"]["selected"] == "1"  # type: ignore[index]
    report = live_preflight(result, "https://demo.tradelocker.com/backend-api")
    assert report["shadow_mode"] == "signals_only"
    assert report["checks_passing_except_contact"] is False and report["ready_for_arming"] is False
    assert report["instrument_diagnostics"] == diag


def test_signals_only_is_refused_when_anything_else_is_wrong() -> None:
    routes = healthy_routes()
    details = details_payload()
    details["d"]["tickSize"] = []  # type: ignore[index]
    routes["/trade/instruments/316"] = details
    routes["/trade/accounts"] = {"s": "ok", "d": [{"id": "77", "type": "live", "status": "ACTIVE", "currency": "USD"}]}
    result = read_account(client_for(Broker(routes)), clock=lambda: NOW)
    assert "not_demo" in result.problems
    assert not result.signal_only_ready()


def test_tick_band_report_describes_shapes_without_inventing_values() -> None:
    from ashtar_bot.risk import tick_band_report

    report = tick_band_report(
        {"s": "ok", "d": {"tickSize": [{"leftRangeLimit": 0, "tickSize": "0.01"}], "tickCost": "1"}}, Decimal("2600")
    )
    assert report["tickSize"] == {
        "present": True, "type": "list", "count": 1, "item_keys": ["leftRangeLimit", "tickSize"],
        "unreadable_items": 0, "lowest_left_range_limit": "0", "covers_price": True, "selected": "0.01",
    }
    assert report["tickCost"] == {"present": True, "type": "str"}
    assert report["lotSize"] == "absent"



def test_closed_bars_for_15m_1h_and_4h_drop_the_forming_bar() -> None:
    """Same recorded barDetails shape as M5, with UTC-aligned stamps for each resolution."""

    now = datetime(2026, 11, 30, 19, 18, tzinfo=UTC)
    cases = {
        "15m": (15 * 60 * 1000, datetime(2026, 11, 30, 18, 30, tzinfo=UTC), 4),
        "1H": (60 * 60 * 1000, datetime(2026, 11, 30, 16, 0, tzinfo=UTC), 4),
        "4H": (4 * 60 * 60 * 1000, datetime(2026, 11, 30, 4, 0, tzinfo=UTC), 4),
    }
    for resolution, (step, start, count) in cases.items():
        rows = bars(start, count, step_ms=step)
        closed = confirm_closed_bars(history_payload(rows), now, resolution)
        # last bar is still forming at 19:18 for a 19:15 15m / 19:00 1H / 16:00 4H open.
        assert closed.dropped_forming == 1
        assert len(closed.bars) == count - 1
        assert all(bar["complete"] is True for bar in closed.bars)


def test_off_grid_15m_bar_is_refused() -> None:
    rows = [{"t": 1_764_500_400_123, "o": 1.0, "h": 1.0, "l": 1.0, "c": 1.0}]
    with pytest.raises(DataRefused) as exc:
        confirm_closed_bars(history_payload(rows), NOW, "15m")
    assert exc.value.reason == "bar_off_grid"
