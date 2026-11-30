from __future__ import annotations

import json
import logging
from datetime import UTC, datetime, timedelta

import pytest

from ashtar_bot.broker import EndpointRejected
from ashtar_bot.tl_client import (
    AuthLost,
    Credentials,
    ReadClient,
    RequestRejected,
    TransportError,
    UpstreamError,
)

NOW = datetime(2026, 11, 30, 12, 0, tzinfo=UTC)
ACCESS = "access-token-SECRET-1"
REFRESH = "refresh-token-SECRET-1"
PASSWORD = "hunter2-SECRET"


def creds() -> Credentials:
    return Credentials(email="trader@example.com", password=PASSWORD, server="GATESFX-DEMO")


def token_body(access: str = ACCESS, refresh: str = REFRESH, minutes: int = 60) -> bytes:
    expire = (NOW + timedelta(minutes=minutes)).isoformat().replace("+00:00", "Z")
    return json.dumps({"accessToken": access, "refreshToken": refresh, "expireDate": expire}).encode()


class FakeTransport:
    """Scripted responses keyed by (method, path). Records every call."""

    def __init__(self) -> None:
        self.calls: list[dict[str, object]] = []
        self.responses: dict[tuple[str, str], list[tuple[int, bytes]]] = {}

    def add(self, method: str, path: str, status: int, body: bytes | dict[str, object]) -> None:
        raw = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.responses.setdefault((method, path), []).append((status, raw))

    def __call__(
        self, method: str, url: str, headers: dict[str, str], body: bytes | None, timeout: float
    ) -> tuple[int, bytes]:
        path = url.split("/backend-api", 1)[1].split("?", 1)[0]
        self.calls.append({"method": method, "url": url, "path": path, "headers": dict(headers), "body": body})
        queue = self.responses.get((method, path))
        if not queue:
            raise AssertionError(f"unexpected call {method} {path}")
        return queue.pop(0)


class Clock:
    def __init__(self) -> None:
        self.now = NOW

    def __call__(self) -> datetime:
        return self.now


def logged_in(transport: FakeTransport, clock: Clock | None = None) -> ReadClient:
    transport.add("POST", "/auth/jwt/token", 201, token_body())
    client = ReadClient("https://demo.tradelocker.com", creds(), transport=transport, clock=clock or Clock())
    client.login()
    return client


def test_login_posts_documented_credentials_to_demo_base() -> None:
    transport = FakeTransport()
    logged_in(transport)
    call = transport.calls[0]
    assert call["url"] == "https://demo.tradelocker.com/backend-api/auth/jwt/token"
    assert call["method"] == "POST"
    assert json.loads(call["body"]) == {  # type: ignore[arg-type]
        "email": "trader@example.com",
        "password": PASSWORD,
        "server": "GATESFX-DEMO",
    }


def test_live_or_foreign_host_is_rejected_before_any_call() -> None:
    transport = FakeTransport()
    for url in ("https://live.tradelocker.com", "https://evil.example.com/backend-api"):
        with pytest.raises(EndpointRejected):
            ReadClient(url, creds(), transport=transport)
    assert transport.calls == []


def test_get_sends_bearer_token() -> None:
    transport = FakeTransport()
    client = logged_in(transport)
    transport.add("GET", "/auth/jwt/all-accounts", 200, {"accounts": []})
    assert client.get("/auth/jwt/all-accounts") == {"accounts": []}
    assert transport.calls[-1]["headers"]["Authorization"] == f"Bearer {ACCESS}"  # type: ignore[index]


def test_trade_paths_require_and_send_acc_num() -> None:
    transport = FakeTransport()
    client = logged_in(transport)
    with pytest.raises(RequestRejected, match="accNum"):
        client.get("/trade/accounts")
    client.select_account("3")
    transport.add("GET", "/trade/accounts", 200, {"s": "ok", "d": []})
    client.get("/trade/accounts")
    assert transport.calls[-1]["headers"]["accNum"] == "3"  # type: ignore[index]


@pytest.mark.parametrize(
    "path",
    [
        "/trade/accounts/12/orders",
        "/trade/positions/99",
        "/trade/accounts/12/../orders",
        "/auth/jwt/token",
        "/trade/history/extra",
        "https://evil.example.com/x",
    ],
)
def test_paths_outside_the_read_allowlist_never_reach_the_transport(path: str) -> None:
    transport = FakeTransport()
    client = logged_in(transport)
    client.select_account("3")
    before = len(transport.calls)
    with pytest.raises(RequestRejected):
        client.get(path)
    assert len(transport.calls) == before


def test_client_has_no_write_methods() -> None:
    for name in ("post", "patch", "put", "delete", "place_order", "close_position"):
        assert not hasattr(ReadClient, name)


def test_query_parameters_are_encoded_and_limited() -> None:
    transport = FakeTransport()
    client = logged_in(transport)
    client.select_account("3")
    transport.add("GET", "/trade/history", 200, {"s": "ok", "d": {"barDetails": []}})
    client.get("/trade/history", {"tradableInstrumentId": 316, "routeId": 7, "resolution": "5m", "lookback": "1D"})
    assert "resolution=5m" in str(transport.calls[-1]["url"])
    with pytest.raises(RequestRejected):
        client.get("/trade/history", {"resolution": "5m&x=1"})


def test_token_is_refreshed_before_expiry() -> None:
    transport = FakeTransport()
    clock = Clock()
    client = logged_in(transport, clock)
    clock.now = NOW + timedelta(minutes=59, seconds=30)
    transport.add("POST", "/auth/jwt/refresh", 201, token_body("access-2", "refresh-2", minutes=120))
    transport.add("GET", "/auth/jwt/all-accounts", 200, {"accounts": []})
    client.get("/auth/jwt/all-accounts")
    refresh_call = transport.calls[-2]
    assert refresh_call["path"] == "/auth/jwt/refresh"
    assert json.loads(refresh_call["body"]) == {"refreshToken": REFRESH}  # type: ignore[arg-type]
    assert transport.calls[-1]["headers"]["Authorization"] == "Bearer access-2"  # type: ignore[index]


def test_failed_refresh_halts_and_does_not_log_in_again() -> None:
    transport = FakeTransport()
    clock = Clock()
    client = logged_in(transport, clock)
    clock.now = NOW + timedelta(hours=2)
    transport.add("POST", "/auth/jwt/refresh", 400, b"Bad Request")
    with pytest.raises(AuthLost):
        client.get("/auth/jwt/all-accounts")
    assert [c["path"] for c in transport.calls].count("/auth/jwt/token") == 1
    with pytest.raises(AuthLost):
        client.get("/auth/jwt/all-accounts")


def test_get_before_login_is_refused() -> None:
    transport = FakeTransport()
    client = ReadClient("https://demo.tradelocker.com", creds(), transport=transport)
    with pytest.raises(AuthLost):
        client.get("/auth/jwt/all-accounts")
    assert transport.calls == []


def test_login_failure_and_bad_token_body_fail_closed() -> None:
    transport = FakeTransport()
    transport.add("POST", "/auth/jwt/token", 400, b"Bad Request")
    client = ReadClient("https://demo.tradelocker.com", creds(), transport=transport)
    with pytest.raises(AuthLost):
        client.login()
    transport.add("POST", "/auth/jwt/token", 201, {"accessToken": ACCESS})
    with pytest.raises(AuthLost):
        client.login()


def test_non_2xx_and_unreadable_json_raise_upstream_error() -> None:
    transport = FakeTransport()
    client = logged_in(transport)
    transport.add("GET", "/auth/jwt/all-accounts", 500, b"oops")
    with pytest.raises(UpstreamError) as exc:
        client.get("/auth/jwt/all-accounts")
    assert exc.value.status == 500
    transport.add("GET", "/auth/jwt/all-accounts", 200, b"not json")
    with pytest.raises(UpstreamError):
        client.get("/auth/jwt/all-accounts")


def test_401_on_read_marks_auth_lost() -> None:
    transport = FakeTransport()
    client = logged_in(transport)
    transport.add("GET", "/auth/jwt/all-accounts", 401, b"")
    with pytest.raises(AuthLost):
        client.get("/auth/jwt/all-accounts")


def test_transport_failure_surfaces_without_secrets() -> None:
    def broken(method: str, url: str, headers: dict[str, str], body: bytes | None, timeout: float) -> tuple[int, bytes]:
        raise TransportError(f"connection reset while sending {headers.get('Authorization')}")

    client = ReadClient("https://demo.tradelocker.com", creds(), transport=broken)
    with pytest.raises(AuthLost) as exc:
        client.login()
    assert PASSWORD not in str(exc.value)


def test_secrets_never_appear_in_repr_errors_or_logs(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG, logger="ashtar_bot.tl_client")
    transport = FakeTransport()
    client = logged_in(transport)
    transport.add("GET", "/auth/jwt/all-accounts", 500, ACCESS.encode())
    with pytest.raises(UpstreamError) as exc:
        client.get("/auth/jwt/all-accounts")
    text = " ".join([repr(client), repr(creds()), str(creds()), str(exc.value), caplog.text])
    for secret in (PASSWORD, ACCESS, REFRESH):
        assert secret not in text
    assert "trader@example.com" not in text


def test_credentials_from_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TL_EMAIL", "a@b.c")
    monkeypatch.setenv("TL_PASSWORD", "pw")
    monkeypatch.setenv("TL_SERVER", "SRV")
    assert Credentials.from_env() == Credentials("a@b.c", "pw", "SRV")
    monkeypatch.delenv("TL_SERVER")
    with pytest.raises(AuthLost, match="TL_SERVER"):
        Credentials.from_env()


def test_accounts_command_lists_accounts_and_sends_no_orders(monkeypatch: pytest.MonkeyPatch) -> None:
    import io

    from ashtar_bot.cli import main

    monkeypatch.setenv("TL_EMAIL", "trader@example.com")
    monkeypatch.setenv("TL_PASSWORD", PASSWORD)
    monkeypatch.setenv("TL_SERVER", "GATESFX-DEMO")
    transport = FakeTransport()
    transport.add("POST", "/auth/jwt/token", 201, token_body(minutes=60 * 24 * 365 * 10))
    account = {"id": "77", "name": "Demo", "currency": "USD", "status": "ACTIVE", "accNum": "1", "aaccountBalance": 100}
    transport.add("GET", "/auth/jwt/all-accounts", 200, {"accounts": [account]})
    out = io.StringIO()
    assert main(["accounts"], stdout=out, transport=transport) == 0
    report = json.loads(out.getvalue())
    assert report["ok"] is True and report["orders_sent"] is False
    assert report["accounts"] == [{"id": "77", "name": "Demo", "currency": "USD", "status": "ACTIVE", "accNum": "1"}]
    assert {c["method"] for c in transport.calls} == {"POST", "GET"}
    assert PASSWORD not in out.getvalue() and ACCESS not in out.getvalue()


def test_accounts_command_without_credentials_does_not_contact(monkeypatch: pytest.MonkeyPatch) -> None:
    import io

    from ashtar_bot.cli import main

    for name in ("TL_EMAIL", "TL_PASSWORD", "TL_SERVER"):
        monkeypatch.delenv(name, raising=False)
    transport = FakeTransport()
    out = io.StringIO()
    assert main(["accounts"], stdout=out, transport=transport) == 1
    assert json.loads(out.getvalue())["contacted"] is False
    assert transport.calls == []
    assert main(["accounts", "--url", "https://live.tradelocker.com"], stdout=io.StringIO(), transport=transport) == 2
