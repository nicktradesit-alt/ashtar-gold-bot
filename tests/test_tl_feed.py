"""Feed, health and chart-server tests. Fixtures follow the recorded TradeLocker shape; prices are made up."""

from __future__ import annotations

import io
import json
import threading
from datetime import UTC, datetime, timedelta
from pathlib import Path
from urllib.request import urlopen

import pytest

from ashtar_bot.broker import parse_history
from ashtar_bot.chart_server import serve
from ashtar_bot.cli import main
from ashtar_bot.tl_client import Credentials, ReadClient
from ashtar_bot.tl_feed import (
    QUOTE_STALE_AFTER,
    LiveFeed,
    build_overlays,
    evaluate_live_feed,
    likely_gold_session_closed,
)
from ashtar_bot.tl_reader import Quote, confirm_closed_bars
from test_tl_reader import NOW, Broker, bars, healthy_routes, history_payload

FIXTURE_DIR = Path(__file__).parent / "fixtures"
M15 = 15 * 60 * 1000
H1 = 60 * 60 * 1000
H4 = 4 * 60 * 60 * 1000


def test_recorded_shape_fixture_parses_for_15m_1h_and_4h() -> None:
    payload = json.loads((FIXTURE_DIR / "tl_history_shape.json").read_text())
    for resolution in ("15m", "1H", "4H"):
        parsed = parse_history(payload, resolution)
        assert parsed["ok"] is True
        assert parsed["bars"][0]["complete"] is False
        closed = confirm_closed_bars(payload, datetime(2026, 11, 30, 20, 0, tzinfo=UTC), resolution)
        assert closed.bars and all(bar["complete"] is True for bar in closed.bars)


def test_stale_quote_and_auth_errors_fail_closed() -> None:
    quote = Quote(bid=2601.0, ask=2601.4, received_at=NOW - timedelta(seconds=20))
    closed = confirm_closed_bars(
        history_payload(bars(datetime(2026, 11, 30, 11, 0, tzinfo=UTC), 6, step_ms=M15)),
        NOW,
        "15m",
    )
    stale = evaluate_live_feed(now=NOW, quote=quote, closed=closed, resolution="15m")
    assert stale.ok is False and stale.reason == "stale_quote"
    lost = evaluate_live_feed(
        now=NOW,
        quote=Quote(bid=2601.0, ask=2601.4, received_at=NOW),
        closed=closed,
        resolution="15m",
        auth_error="auth_lost",
    )
    assert lost.ok is False and lost.reason == "auth_lost"
    fresh = evaluate_live_feed(
        now=NOW,
        quote=Quote(bid=2601.0, ask=2601.4, received_at=NOW - timedelta(seconds=2)),
        closed=closed,
        resolution="15m",
    )
    assert fresh.ok is True and fresh.reason == "ok"
    # Age just inside the quote window is still healthy.
    edge = evaluate_live_feed(
        now=NOW,
        quote=Quote(bid=2601.0, ask=2601.4, received_at=NOW - QUOTE_STALE_AFTER),
        closed=closed,
        resolution="15m",
    )
    assert edge.ok is True


def test_stale_bars_fail_closed_and_weekend_is_labelled() -> None:
    # Last closed 15m bar ends at 12:00; at 13:00 that is stale (period + 60s slack).
    later = datetime(2026, 11, 30, 13, 0, tzinfo=UTC)
    closed = confirm_closed_bars(
        history_payload(bars(datetime(2026, 11, 30, 11, 0, tzinfo=UTC), 4, step_ms=M15)),
        datetime(2026, 11, 30, 12, 2, tzinfo=UTC),
        "15m",
    )
    quote = Quote(bid=2601.0, ask=2601.4, received_at=later)
    stale = evaluate_live_feed(now=later, quote=quote, closed=closed, resolution="15m")
    assert stale.ok is False and stale.reason == "stale_bars"
    saturday = datetime(2026, 11, 28, 15, 0, tzinfo=UTC)
    assert likely_gold_session_closed(saturday) is True
    friday_quote = Quote(bid=2601.0, ask=2601.4, received_at=datetime(2026, 11, 27, 20, 55, tzinfo=UTC))
    weekend = evaluate_live_feed(now=saturday, quote=friday_quote, closed=closed, resolution="15m")
    assert weekend.ok is False and weekend.reason == "session_closed"


class Clock:
    def __init__(self, start: datetime) -> None:
        self.now = start

    def __call__(self) -> datetime:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now = self.now + timedelta(seconds=seconds)


class HistoryBroker(Broker):
    """Same recorded-shape routes as the reader tests, with history split by resolution."""

    def __init__(self, routes: dict[str, object], history: dict[str, object], *, quote_status: int = 200) -> None:
        super().__init__(routes)
        self.history = history
        self.quote_status = quote_status

    def __call__(
        self, method: str, url: str, headers: dict[str, str], body: bytes | None, timeout: float
    ) -> tuple[int, bytes]:
        path = url.split("/backend-api", 1)[1].split("?", 1)[0]
        if path == "/trade/history":
            self.calls.append((method, url))
            query = url.split("?", 1)[1] if "?" in url else ""
            resolution = "5m"
            for part in query.split("&"):
                if part.startswith("resolution="):
                    resolution = part.split("=", 1)[1]
            payload = self.history.get(resolution) or history_payload([])
            return 200, json.dumps(payload).encode()
        if path == "/trade/quotes" and self.quote_status != 200:
            self.calls.append((method, url))
            return self.quote_status, b"{}"
        return super().__call__(method, url, headers, body, timeout)


def _history_set() -> dict[str, object]:
    start_15 = datetime(2026, 11, 19, 7, 0, tzinfo=UTC)
    start_1h = datetime(2026, 11, 20, 12, 0, tzinfo=UTC)
    start_4h = datetime(2026, 10, 1, 12, 0, tzinfo=UTC)
    return {
        "5m": history_payload(bars(datetime(2026, 11, 25, 12, 0, tzinfo=UTC), 200)),
        "15m": history_payload(bars(start_15, 1100, step_ms=M15)),
        "1H": history_payload(bars(start_1h, 220, step_ms=H1)),
        "4H": history_payload(bars(start_4h, 220, step_ms=H4)),
    }


def test_live_feed_polls_quotes_and_closed_15m_bars() -> None:
    clock = Clock(NOW)
    broker = HistoryBroker(healthy_routes(), _history_set())
    client = ReadClient(
        "https://demo.tradelocker.com", Credentials("e", "p", "s"), transport=broker, clock=clock
    )
    client.login()
    feed = LiveFeed.connect(
        client,
        account_id="77",
        chart_timeframe="15m",
        clock=clock,
        sleeper=lambda _: None,
    )
    assert feed.instrument.name == "XAUUSD"
    assert feed.quote is not None and feed.quote.bid == 2601.1
    closed = feed.bars["15m"]
    assert closed.bars and closed.bars[-1]["complete"] is True
    # At 12:02:30 the 12:00 15m bar is still forming.
    last_open = datetime.fromtimestamp(int(closed.bars[-1]["t"]) / 1000, tz=UTC)
    assert last_open <= datetime(2026, 11, 30, 11, 45, tzinfo=UTC)
    health = feed.health()
    assert health.ok is True
    # A later poll still uses GET only.
    feed.poll_quote()
    methods = {method for method, _ in broker.calls}
    assert methods <= {"POST", "GET"}
    assert sum(1 for method, _ in broker.calls if method == "POST") == 1


def test_live_feed_auth_loss_fails_closed_and_stops_polling() -> None:
    clock = Clock(NOW)
    broker = HistoryBroker(healthy_routes(), _history_set())
    client = ReadClient(
        "https://demo.tradelocker.com", Credentials("e", "p", "s"), transport=broker, clock=clock
    )
    client.login()
    feed = LiveFeed.connect(
        client,
        account_id="77",
        chart_timeframe="15m",
        clock=clock,
        sleeper=lambda _: None,
        load_history=True,
    )
    broker.quote_status = 401
    assert feed.poll_quote() is None
    health = feed.health()
    assert health.ok is False and health.reason == "auth_lost"
    calls_before = len(broker.calls)
    assert feed.poll_quote() is None
    assert feed.poll_bars() is None
    assert len(broker.calls) == calls_before


def test_overlays_include_nwe_and_stepped_1h_emas() -> None:
    now = datetime(2026, 11, 30, 18, 0, tzinfo=UTC)
    entry = confirm_closed_bars(
        history_payload(bars(datetime(2026, 11, 19, 7, 0, tzinfo=UTC), 1100, step_ms=M15)),
        now,
        "15m",
    )
    h1 = confirm_closed_bars(
        history_payload(bars(datetime(2026, 11, 20, 0, 0, tzinfo=UTC), 220, step_ms=H1)),
        now,
        "1H",
    )
    h4 = confirm_closed_bars(
        history_payload(bars(datetime(2026, 10, 1, 0, 0, tzinfo=UTC), 220, step_ms=H4)),
        now,
        "4H",
    )
    overlays = build_overlays(entry, h1, h4)
    assert overlays["nwe_upper"] and overlays["nwe_lower"] and overlays["nwe_mid"]
    assert overlays["ema25_1h"] and overlays["ema50_1h"]
    assert overlays["bias"]["label"] in {"long", "short", "mixed", "unknown"}
    # Stepped 1h values only fall inside a closed 1h bar, never after it has closed.
    last_1h = int(h1.bars[-1]["t"]) // 1000
    for point in overlays["ema25_1h"]:
        assert last_1h <= int(point["time"]) < last_1h + 3600 or int(point["time"]) < last_1h


def test_chart_once_and_server_serve_state_without_secrets(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TL_EMAIL", "trader@example.com")
    monkeypatch.setenv("TL_PASSWORD", "pw-SECRET")
    monkeypatch.setenv("TL_SERVER", "SRV")
    broker = HistoryBroker(healthy_routes(), _history_set())
    out = io.StringIO()
    code = main(["chart", "--once", "--account-id", "77"], stdout=out, transport=broker)
    raw = out.getvalue()
    assert "pw-SECRET" not in raw and "trader@example.com" not in raw
    payload = json.loads(raw)
    assert payload["orders_sent"] is False
    assert payload["instrument"]["name"] == "XAUUSD"
    assert payload["quote"]["bid"] == 2601.1
    assert payload["candles"]
    assert code in {0, 1}

    client = ReadClient(
        "https://demo.tradelocker.com", Credentials("e", "p", "s"), transport=broker, clock=lambda: NOW
    )
    client.login()
    feed = LiveFeed.connect(client, account_id="77", clock=lambda: NOW, sleeper=lambda _: None)
    started = threading.Event()
    holder: dict[str, object] = {}

    def ready(host: str, port: int) -> None:
        holder["url"] = f"http://{host}:{port}"
        started.set()

    server, service = serve(feed, host="127.0.0.1", port=0, quote_every=0.05, bars_every=10.0, ready=ready)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    assert started.wait(timeout=3)
    try:
        with urlopen(holder["url"] + "/api/health", timeout=3) as response:  # noqa: S310
            health = json.loads(response.read().decode())
        assert health["orders_sent"] is False
        with urlopen(holder["url"] + "/api/state", timeout=3) as response:  # noqa: S310
            state = json.loads(response.read().decode())
        page = urlopen(holder["url"] + "/", timeout=3).read().decode()  # noqa: S310
        assert "Lightweight Charts" in page or "ASHTAR" in page
        body = json.dumps(state)
        assert "pw-SECRET" not in body and "trader@example.com" not in body
        assert state["instrument"]["source"] == "broker-reported"
        assert state["orders_sent"] is False
    finally:
        service.stop()
        server.shutdown()
        server.server_close()
