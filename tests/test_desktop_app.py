"""Desktop app: license keys, keychain fallback, the local server's token and host checks."""

from __future__ import annotations

import json
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from ashtar_bot import app, licensing, secrets_store


def test_license_keys_verify_and_reject_tampering(tmp_path: Path) -> None:
    key = Ed25519PrivateKey.generate()
    pub = tmp_path / "pub.txt"
    pub.write_text(licensing.public_key_text(key))
    good = licensing.make_key(key, {"id": "1", "email": "a@b.c", "plan": "lifetime", "issued": "2026-12-06"})
    status = licensing.check(good, pub)
    assert status.state == "valid" and status.email == "a@b.c" and status.allows_trading
    assert licensing.check(good[:-3] + ("A" if good[-3] != "A" else "B") + good[-2:], pub).state == "invalid"
    other = licensing.make_key(Ed25519PrivateKey.generate(), {"email": "x"})
    assert licensing.check(other, pub).state == "invalid"
    assert licensing.check(None, pub).state == "missing" and not licensing.check(None, pub).allows_trading
    blank = tmp_path / "blank.txt"
    blank.write_text("# no key yet\n")
    assert licensing.check(None, blank).state == "developer_build"


def test_keychain_is_optional() -> None:
    # In this environment there may be no keyring; the store must say so instead of writing files.
    from ashtar_bot.tl_client import Credentials

    if not secrets_store.available():
        assert secrets_store.save(Credentials("e", "p", "s")) is False
        assert secrets_store.load() is None


@pytest.fixture
def server(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(secrets_store, "load", lambda: None)
    service = app.AppService()
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), app.make_handler(service, "tok"))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{httpd.server_address[1]}", service
    httpd.shutdown()


def _call(url: str, path: str, body: object | None = None, token: str | None = "tok") -> tuple[int, object]:
    data = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(url + path, data=data, method="GET" if body is None else "POST")
    if token:
        req.add_header("X-Ashtar-Token", token)
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            raw = resp.read()
            return resp.status, json.loads(raw) if raw[:1] in (b"{", b"[") else raw.decode()
    except urllib.error.HTTPError as err:
        return err.code, None


def test_api_requires_the_launch_token(server) -> None:
    url, _ = server
    assert _call(url, "/api/status", token=None)[0] == 403
    assert _call(url, "/api/kill", {}, token="wrong")[0] == 403
    code, page = _call(url, "/")
    assert code == 200 and "tok" in str(page) and "__TOKEN__" not in str(page)


def test_status_settings_and_start_gates(server) -> None:
    url, _ = server
    code, st = _call(url, "/api/status")
    assert code == 200 and st["settings"]["max_drawdown_pct"] == 25.0 and not st["disclosure_accepted"]
    code, r = _call(url, "/api/settings", {"changes": {"risk_per_trade_pct": "50"}})
    assert r["ok"] is False
    code, r = _call(url, "/api/settings", {"changes": {"risk_per_trade_pct": "2"}})
    assert r["ok"] and any("risk_per_trade_pct" in w for w in r["warnings"])
    assert "disclosure" in _call(url, "/api/start", {})[1]["error"]
    _call(url, "/api/accept-disclosure", {})
    err = _call(url, "/api/start", {})[1]["error"]
    assert "Sign in" in err or "AshtarBridge" in err or "MetaTrader" in err  # not connected to any platform yet
    _call(url, "/api/kill", {})
    assert _call(url, "/api/status")[1]["kill_switch"] is True
    _call(url, "/api/resume", {})
    assert _call(url, "/api/status")[1]["kill_switch"] is False
