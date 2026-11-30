"""Local read-only live chart for TradeLocker XAUUSD candles.

Serves a small page that uses TradingView Lightweight Charts and polls
``/api/state``. The process only signs in and issues GET requests. It never
places an order.
"""

from __future__ import annotations

import json
import threading
from collections.abc import Callable
from datetime import UTC, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

from ashtar_bot.broker import redact
from ashtar_bot.tl_feed import LiveFeed

STATIC_DIR = Path(__file__).with_name("chart_static")
MIME = {
    ".html": "text/html; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".ico": "image/x-icon",
}


class ChartService:
    """Owns the live feed, a background poller, and the latest safe snapshot."""

    def __init__(self, feed: LiveFeed, *, quote_every: float = 1.0, bars_every: float = 15.0) -> None:
        self.feed = feed
        self.quote_every = quote_every
        self.bars_every = bars_every
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._snapshot: dict[str, object] = feed.snapshot()

    def start(self) -> None:
        if self._thread is not None:
            return
        self._thread = threading.Thread(target=self._loop, name="ashtar-chart-poll", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=5)

    def snapshot(self) -> dict[str, object]:
        with self._lock:
            return json.loads(json.dumps(self._snapshot))

    def _loop(self) -> None:
        last_bars = datetime.fromtimestamp(0, tz=UTC)
        while not self._stop.is_set():
            now = self.feed._clock()
            self.feed.poll_quote()
            if (now - last_bars).total_seconds() >= self.bars_every:
                # Refresh the visible timeframe plus the 1h/4h bias sources.
                for resolution in {self.feed.chart_timeframe, "1H", "4H"}:
                    if self.feed.auth_error:
                        break
                    self.feed.poll_bars(resolution)
                last_bars = self.feed._clock()
            snap = self.feed.snapshot()
            with self._lock:
                self._snapshot = snap
            if self.feed.auth_error:
                break
            self._stop.wait(self.quote_every)


def make_handler(service: ChartService) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: object) -> None:  # noqa: A003
            # Stay quiet: request lines must never carry tokens or credentials.
            return

        def do_GET(self) -> None:  # noqa: N802
            path = urlparse(self.path).path
            if path in {"/", "/index.html"}:
                self._send_file(STATIC_DIR / "index.html")
                return
            if path.startswith("/static/"):
                name = Path(path).name
                target = (STATIC_DIR / name).resolve()
                if not str(target).startswith(str(STATIC_DIR.resolve())) or not target.is_file():
                    self._send(404, b"not found", "text/plain; charset=utf-8")
                    return
                self._send_file(target)
                return
            if path == "/api/state":
                self._send_json(service.snapshot())
                return
            if path == "/api/health":
                snap = service.snapshot()
                health = snap.get("health") if isinstance(snap, dict) else None
                payload = health if isinstance(health, dict) else {"ok": False, "reason": "unreadable"}
                payload = {**payload, "orders_sent": False}
                self._send_json(payload)
                return
            self._send(404, b"not found", "text/plain; charset=utf-8")

        def do_POST(self) -> None:  # noqa: N802
            self._send(405, b"POST is not allowed; this server is read-only", "text/plain; charset=utf-8")

        def _send_file(self, path: Path) -> None:
            data = path.read_bytes()
            mime = MIME.get(path.suffix, "application/octet-stream")
            self._send(200, data, mime)

        def _send_json(self, payload: object) -> None:
            body = json.dumps(redact(payload), separators=(",", ":")).encode()
            self._send(200, body, "application/json; charset=utf-8")

        def _send(self, status: int, body: bytes, content_type: str) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

    return Handler


def serve(
    feed: LiveFeed,
    *,
    host: str = "127.0.0.1",
    port: int = 8765,
    quote_every: float = 1.0,
    bars_every: float = 15.0,
    ready: Callable[[str, int], None] | None = None,
) -> tuple[ThreadingHTTPServer, ChartService]:
    """Start the poller and HTTP server. Caller serves_forever or shuts down."""

    service = ChartService(feed, quote_every=quote_every, bars_every=bars_every)
    service.start()
    handler = make_handler(service)
    server = ThreadingHTTPServer((host, port), handler)
    if ready is not None:
        bound = server.server_address
        ready(str(bound[0]), int(bound[1]))
    return server, service

