"""ASHTAR desktop app: a local window (in the default browser) over the trading engine.

Runs a small web server on 127.0.0.1 only. Every API call must carry a random per-launch token
that only the app's own page knows, so other websites can't drive it. The broker login goes to
the OS keychain (if the user ticks "remember") and otherwise stays in memory.
"""

from __future__ import annotations

import json
import os
import secrets
import sys
import threading
import webbrowser
from dataclasses import asdict
from datetime import UTC, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from ashtar_bot import licensing, secrets_store
from ashtar_bot import settings as cfg
from ashtar_bot.broker_api import BrokerError
from ashtar_bot.live_trader import KILL_PATH, RUNTIME, LiveState, Trader
from ashtar_bot.tl_client import AuthLost, Credentials, ReadClient, UpstreamError
from ashtar_bot.tl_reader import DataRefused
from ashtar_bot.trade_cli import LIVE_PHRASE, connect

STATIC = Path(__file__).resolve().parent / "app_static"
DISCLOSURE_VERSION = "2026-12-06"


def data_dir() -> Path:
    if sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    elif os.name == "nt":
        base = Path(os.environ.get("APPDATA", Path.home()))
    else:
        base = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share"))
    return base / "ASHTAR"


class AppService:
    def __init__(self) -> None:
        self.creds: Credentials | None = secrets_store.load()
        self.trader: Trader | None = None
        self.thread: threading.Thread | None = None
        self.stop_event = threading.Event()
        self.error = ""
        self.lock = threading.Lock()

    # ---------------------------------------------------------------- reads
    def license(self) -> licensing.LicenseStatus:
        path = RUNTIME / "license.txt"
        return licensing.check(path.read_text().strip() if path.exists() else None)

    def disclosure_accepted(self) -> bool:
        path = RUNTIME / "disclosure_accepted.json"
        if not path.exists():
            return False
        try:
            return bool(json.loads(path.read_text()).get("version") == DISCLOSURE_VERSION)
        except ValueError:
            return False

    def status(self) -> dict:
        try:
            settings = cfg.load()
            settings_error = ""
        except cfg.SettingsError as exc:
            settings, settings_error = cfg.TradingSettings(), str(exc)
        state = LiveState.load()
        running = self.thread is not None and self.thread.is_alive()
        lic = self.license()
        return {
            "running": running,
            "status": self.trader.last_status if self.trader else "",
            "error": self.error,
            "equity": self.trader.last_equity if self.trader else None,
            "symbol": self.trader.broker.symbol if self.trader else "",
            "platform": settings.platform,
            "signed_in": self.creds is not None,
            "keychain": secrets_store.available(),
            "settings": asdict(settings),
            "settings_error": settings_error,
            "tested": {k: v[0] for k, v in cfg.BOUNDS.items()},
            "bounds": {k: [v[1], v[2], v[3]] for k, v in cfg.BOUNDS.items()},
            "warnings": settings.warnings(),
            "state": asdict(state),
            "kill_switch": KILL_PATH.exists(),
            "license": asdict(lic) | {"allows_trading": lic.allows_trading},
            "disclosure_accepted": self.disclosure_accepted(),
            "events": self.events(),
            "live_phrase": LIVE_PHRASE,
        }

    def events(self, limit: int = 80) -> list[dict]:
        files = sorted(RUNTIME.glob("trades-*.jsonl"))[-3:]
        rows: list[dict] = []
        for f in files:
            for line in f.read_text().splitlines():
                try:
                    rows.append(json.loads(line))
                except ValueError:
                    continue
        return rows[-limit:][::-1]

    # ---------------------------------------------------------------- actions
    def sign_in(self, email: str, password: str, server: str, remember: bool, platform: str = "tradelocker") -> dict:
        if platform in ("mt5", "mt4"):
            return self._sign_in_metatrader(platform, email.strip(), password, server.strip(), remember)
        creds = Credentials(email.strip(), password, server.strip())
        client = ReadClient("https://demo.tradelocker.com", creds)
        try:
            client.login()
            listed = client.get("/auth/jwt/all-accounts")
        except (AuthLost, UpstreamError) as exc:
            # Demo sign-in failed; the same login may be for the live server.
            try:
                client = ReadClient("https://demo.tradelocker.com", creds, live=True)
                client.login()
                listed = client.get("/auth/jwt/all-accounts")
            except (AuthLost, UpstreamError):
                return {"ok": False, "error": f"Sign-in failed: {exc}"}
        self.creds = creds
        remembered = secrets_store.save(creds) if remember else False
        rows = listed.get("accounts", []) if isinstance(listed, dict) else []
        accounts = [{k: r.get(k) for k in ("id", "accNum", "currency", "status", "name")}
                    for r in rows if isinstance(r, dict)]
        return {"ok": True, "accounts": accounts, "remembered": remembered}

    def _sign_in_metatrader(self, platform: str, login: str, password: str, server: str, remember: bool) -> dict:
        """MT5: optional account number/password/server (else the open terminal's login). MT4: the EA."""

        try:
            changes = {"platform": platform}
            if platform == "mt5":
                changes |= {"mt5_login": login, "mt5_server": server}
            settings = cfg.update(cfg.load(), changes)
        except cfg.SettingsError as exc:
            return {"ok": False, "error": str(exc)}
        creds = Credentials(login, password, server) if platform == "mt5" and login and password else None
        try:
            trader = connect(settings, credentials=creds)
        except (AuthLost, UpstreamError, DataRefused, ValueError, BrokerError) as exc:
            return {"ok": False, "error": f"Could not connect: {exc}"}
        cfg.save(settings)
        self.creds = creds
        remembered = secrets_store.save(creds) if (remember and creds is not None) else False
        b = trader.broker
        accounts = [{"id": b.account_id, "accNum": "", "currency": b.spec.account_currency, "status": "ACTIVE",
                     "name": f"{platform.upper()} {b.symbol}"}]
        return {"ok": True, "accounts": accounts, "remembered": remembered, "platform": platform}

    def install_ea(self) -> dict:
        from ashtar_bot.mt_bridge import install_ea

        try:
            copied = install_ea()
        except OSError as exc:
            return {"ok": False, "error": f"Could not copy the bridge: {exc}"}
        if not copied:
            return {"ok": False, "error": "No MetaTrader installation found on this computer. Install MetaTrader "
                                          "first, or copy the AshtarBridge file by hand (see the guide)."}
        return {"ok": True, "count": len(copied)}

    def sign_out(self) -> dict:
        self.stop()
        self.creds = None
        secrets_store.forget()
        return {"ok": True}

    def save_settings(self, changes: dict[str, str]) -> dict:
        try:
            new = cfg.update(cfg.load(), {k: str(v) for k, v in changes.items()})
            cfg.save(new)
        except cfg.SettingsError as exc:
            return {"ok": False, "error": str(exc)}
        return {"ok": True, "warnings": new.warnings()}

    def start(self, phrase: str) -> dict:
        with self.lock:
            if self.thread is not None and self.thread.is_alive():
                return {"ok": False, "error": "already running"}
            if not self.disclosure_accepted():
                return {"ok": False, "error": "Read and accept the risk disclosure first."}
            if not self.license().allows_trading:
                return {"ok": False, "error": "Enter a valid license key first."}
            try:
                settings = cfg.load()
            except cfg.SettingsError as exc:
                return {"ok": False, "error": str(exc)}
            if self.creds is None and settings.platform == "tradelocker":
                return {"ok": False, "error": "Sign in to your broker first."}
            if settings.mode == "live" and phrase != LIVE_PHRASE:
                return {"ok": False, "error": f'Live mode: type exactly "{LIVE_PHRASE}" to start.'}
            try:
                self.trader = connect(settings, credentials=self.creds)
            except (AuthLost, UpstreamError, DataRefused, ValueError, BrokerError) as exc:
                return {"ok": False, "error": f"Could not start: {exc}"}
            self.error = ""
            self.stop_event.clear()
            trader = self.trader

            def body() -> None:
                try:
                    trader.run(should_stop=self.stop_event.is_set)
                except AuthLost as exc:
                    self.error = f"Signed out by the broker ({exc}). Open trades keep their stop and target."
                except Exception as exc:  # keep the window alive and tell the user
                    self.error = f"Stopped after an unexpected error: {exc!r}"

            self.thread = threading.Thread(target=body, daemon=True, name="ashtar-trader")
            self.thread.start()
            return {"ok": True}

    def stop(self) -> dict:
        self.stop_event.set()
        if self.thread is not None:
            self.thread.join(timeout=10)
        return {"ok": True}

    def kill(self) -> dict:
        KILL_PATH.parent.mkdir(parents=True, exist_ok=True)
        KILL_PATH.write_text(datetime.now(UTC).isoformat())
        return {"ok": True, "note": "The bot closes its positions within seconds and stops opening trades."}

    def resume(self) -> dict:
        state = LiveState.load()
        state.halted, state.pending, state.day_blocked = "", {}, ""
        state.save()
        KILL_PATH.unlink(missing_ok=True)
        return {"ok": True}

    def set_license(self, key: str) -> dict:
        lic = licensing.check(key)
        if lic.state != "valid":
            return {"ok": False, "error": lic.detail}
        RUNTIME.mkdir(parents=True, exist_ok=True)
        (RUNTIME / "license.txt").write_text(key.strip())
        return {"ok": True, "email": lic.email}

    def accept_disclosure(self) -> dict:
        RUNTIME.mkdir(parents=True, exist_ok=True)
        (RUNTIME / "disclosure_accepted.json").write_text(json.dumps(
            {"version": DISCLOSURE_VERSION, "accepted_at": datetime.now(UTC).isoformat()}))
        return {"ok": True}


def make_handler(service: AppService, token: str) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args: object) -> None:
            return

        def _send(self, code: int, body: bytes, kind: str) -> None:
            self.send_response(code)
            self.send_header("Content-Type", kind)
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Frame-Options", "SAMEORIGIN")
            self.send_header("Content-Security-Policy", "default-src 'self'; style-src 'self' 'unsafe-inline'; "
                             "script-src 'self' 'unsafe-inline'; connect-src 'self'; frame-ancestors 'self'")
            self.end_headers()
            self.wfile.write(body)

        def _json(self, data: object, code: int = 200) -> None:
            self._send(code, json.dumps(data, default=str).encode(), "application/json")

        def _local(self) -> bool:
            host = (self.headers.get("Host") or "").split(":")[0]
            return host in ("127.0.0.1", "localhost")

        def do_GET(self) -> None:  # noqa: N802
            if not self._local():
                return self._send(403, b"forbidden", "text/plain")
            path = self.path.split("?")[0]
            if path in ("/", "/index.html"):
                html = (STATIC / "index.html").read_text().replace("__TOKEN__", token)
                return self._send(200, html.encode(), "text/html; charset=utf-8")
            if path == "/api/status":
                if self.headers.get("X-Ashtar-Token") != token:
                    return self._send(403, b"forbidden", "text/plain")
                return self._json(service.status())
            if path == "/disclosure":
                text = (STATIC / "disclosure.html").read_text()
                return self._send(200, text.encode(), "text/html; charset=utf-8")
            return self._send(404, b"not found", "text/plain")

        def do_POST(self) -> None:  # noqa: N802
            if not self._local() or self.headers.get("X-Ashtar-Token") != token:
                return self._send(403, b"forbidden", "text/plain")
            size = int(self.headers.get("Content-Length") or 0)
            try:
                body = json.loads(self.rfile.read(min(size, 65536)) or b"{}")
            except ValueError:
                return self._json({"ok": False, "error": "bad request"}, 400)
            routes = {
                "/api/sign-in": lambda: service.sign_in(str(body.get("email", "")), str(body.get("password", "")),
                                                        str(body.get("server", "")), bool(body.get("remember")),
                                                        str(body.get("platform", "tradelocker"))),
                "/api/sign-out": service.sign_out,
                "/api/install-ea": service.install_ea,
                "/api/settings": lambda: service.save_settings(dict(body.get("changes", {}))),
                "/api/start": lambda: service.start(str(body.get("phrase", ""))),
                "/api/stop": service.stop,
                "/api/kill": service.kill,
                "/api/resume": service.resume,
                "/api/license": lambda: service.set_license(str(body.get("key", ""))),
                "/api/accept-disclosure": service.accept_disclosure,
            }
            action = routes.get(self.path.split("?")[0])
            if action is None:
                return self._send(404, b"not found", "text/plain")
            return self._json(action())

    return Handler


def main(argv: list[str] | None = None) -> int:
    folder = data_dir()
    folder.mkdir(parents=True, exist_ok=True)
    os.chdir(folder)  # settings, state, journal and license live here
    token = secrets.token_urlsafe(24)
    service = AppService()
    server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(service, token))
    url = f"http://127.0.0.1:{server.server_address[1]}/"
    print(f"ASHTAR is running at {url}  (data folder: {folder})")
    print("Keep this window open while the bot trades. Close it to stop the bot;")
    print("open trades keep their stop loss and take profit at the broker.")
    if "--no-browser" not in (argv or sys.argv[1:]):
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        service.stop()
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
