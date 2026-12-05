"""Read-only TradeLocker REST client.

Request shapes follow the public API reference (public-api.tradelocker.com):
``POST /auth/jwt/token`` with email, password and server returns
``accessToken``, ``refreshToken`` and ``expireDate``; ``POST /auth/jwt/refresh``
takes ``refreshToken``; every ``/trade/*`` request carries ``accNum``, taken
from ``/auth/jwt/all-accounts``.

This client can only issue the GET paths in ``READ_PATHS``. It has no method
that writes, and it never logs in twice on its own: a lost session raises
``AuthLost`` and stays lost until the caller builds a new client.
"""

from __future__ import annotations

import json
import logging
import os
import re
import urllib.error
import urllib.request
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from urllib.parse import urlencode

from ashtar_bot.broker import OFFICIAL_LIVE_REST_BASE, demo_rest_base

log = logging.getLogger(__name__)

Transport = Callable[[str, str, dict[str, str], bytes | None, float], tuple[int, bytes]]

READ_PATHS: tuple[re.Pattern[str], ...] = tuple(
    re.compile(pattern)
    for pattern in (
        r"/auth/jwt/all-accounts",
        r"/trade/accounts",
        r"/trade/accounts/[0-9]+/instruments",
        r"/trade/instruments/[0-9]+",
        r"/trade/history",
        r"/trade/quotes",
        r"/trade/config",
    )
)
_QUERY_KEY = re.compile(r"[A-Za-z][A-Za-z0-9]{0,40}")
_QUERY_VALUE = re.compile(r"[A-Za-z0-9_.:-]{1,64}")
REFRESH_MARGIN = timedelta(minutes=2)
DEFAULT_TIMEOUT = 15.0
MAX_BODY_BYTES = 8 * 1024 * 1024


class AuthLost(RuntimeError):
    """No usable session. The caller must decide whether to sign in again."""


class RequestRejected(ValueError):
    """The request is outside what this client may send. Nothing was sent."""


class TransportError(OSError):
    """The request could not be completed at the network level."""


class UpstreamError(RuntimeError):
    """The broker answered, but not with a usable success response."""

    def __init__(self, path: str, status: int, reason: str) -> None:
        super().__init__(f"{path} answered {status}: {reason}")
        self.path = path
        self.status = status


@dataclass(frozen=True)
class Credentials:
    email: str = field(repr=False)
    password: str = field(repr=False)
    server: str = field(repr=False)

    @classmethod
    def from_env(cls, environ: Mapping[str, str] | None = None) -> Credentials:
        env = os.environ if environ is None else environ
        missing = [name for name in ("TL_EMAIL", "TL_PASSWORD", "TL_SERVER") if not env.get(name)]
        if missing:
            raise AuthLost("missing environment variables: " + ", ".join(missing))
        return cls(env["TL_EMAIL"], env["TL_PASSWORD"], env["TL_SERVER"])

    def __str__(self) -> str:
        return "Credentials(***)"


@dataclass
class _Session:
    access: str
    refresh: str
    expires: datetime


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # type: ignore[no-untyped-def]
        raise TransportError(f"redirect {code} refused")


def urllib_transport(
    method: str, url: str, headers: dict[str, str], body: bytes | None, timeout: float
) -> tuple[int, bytes]:
    """Plain HTTPS through the standard library. Redirects are refused so the token can't follow one."""

    opener = urllib.request.build_opener(_NoRedirect)
    request = urllib.request.Request(url, data=body, headers=headers, method=method)
    try:
        with opener.open(request, timeout=timeout) as response:
            return int(response.status), response.read(MAX_BODY_BYTES + 1)
    except urllib.error.HTTPError as exc:
        return int(exc.code), exc.read(MAX_BODY_BYTES + 1)
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise TransportError(type(exc).__name__) from None


def _utcnow() -> datetime:
    return datetime.now(UTC)


class ReadClient:
    def __init__(
        self,
        base_url: str,
        credentials: Credentials,
        *,
        transport: Transport | None = None,
        clock: Callable[[], datetime] | None = None,
        timeout: float = DEFAULT_TIMEOUT,
        live: bool = False,
    ) -> None:
        # Live uses the one documented live root; nothing user-typed reaches the network.
        self._base = OFFICIAL_LIVE_REST_BASE if live else demo_rest_base(base_url)
        self._credentials = credentials
        self._transport: Transport = transport or urllib_transport
        self._clock = clock or _utcnow
        self._timeout = timeout
        self._session: _Session | None = None
        self._lost = False
        self._acc_num: str | None = None

    def __repr__(self) -> str:
        state = "lost" if self._lost else ("signed_in" if self._session else "signed_out")
        return f"ReadClient(base={self._base!r}, state={state}, accNum={self._acc_num!r})"

    @property
    def base_url(self) -> str:
        return self._base

    def login(self) -> None:
        if self._lost:
            raise AuthLost("session was lost; build a new client to sign in again")
        body = {
            "email": self._credentials.email,
            "password": self._credentials.password,
            "server": self._credentials.server,
        }
        self._session = self._token_request("/auth/jwt/token", body)

    def select_account(self, acc_num: str) -> None:
        if not isinstance(acc_num, str) or not acc_num.isdigit():
            raise RequestRejected("accNum must be the digits from /auth/jwt/all-accounts")
        self._acc_num = acc_num

    def get(self, path: str, params: Mapping[str, str | int] | None = None) -> object:
        if not any(pattern.fullmatch(path) for pattern in READ_PATHS):
            raise RequestRejected(f"{path!r} is not a read-only endpoint")
        query = _encode_query(params)
        headers = {"Accept": "application/json"}
        if path.startswith("/trade/"):
            if self._acc_num is None:
                raise RequestRejected("select_account(accNum) is required before /trade/* reads")
            headers["accNum"] = self._acc_num
        headers["Authorization"] = f"Bearer {self._fresh_session().access}"
        status, raw = self._send("GET", path + query, headers, None)
        log.debug("GET %s -> %s", path, status)
        if status == 401:
            self._mark_lost()
            raise AuthLost(f"{path} answered 401")
        if status != 200:
            raise UpstreamError(path, status, "not 200")
        return _parse_json(path, status, raw)

    def _fresh_session(self) -> _Session:
        if self._lost:
            raise AuthLost("session was lost; build a new client to sign in again")
        if self._session is None:
            raise AuthLost("not signed in")
        if self._clock() + REFRESH_MARGIN >= self._session.expires:
            try:
                self._session = self._token_request("/auth/jwt/refresh", {"refreshToken": self._session.refresh})
            except AuthLost:
                self._mark_lost()
                raise
        return self._session

    def _token_request(self, path: str, body: dict[str, str]) -> _Session:
        headers = {"Accept": "application/json", "Content-Type": "application/json"}
        try:
            status, raw = self._send("POST", path, headers, json.dumps(body).encode())
        except TransportError as exc:
            raise AuthLost(f"{path} failed at the network level: {type(exc).__name__}") from None
        log.debug("POST %s -> %s", path, status)
        if status not in (200, 201):
            raise AuthLost(f"{path} answered {status}")
        try:
            payload = _parse_json(path, status, raw)
        except UpstreamError:
            raise AuthLost(f"{path} returned an unreadable body") from None
        if not isinstance(payload, dict):
            raise AuthLost(f"{path} returned an unreadable body")
        access = payload.get("accessToken")
        refresh = payload.get("refreshToken")
        expires = _parse_expiry(payload.get("expireDate"))
        if not isinstance(access, str) or not access or not isinstance(refresh, str) or not refresh:
            raise AuthLost(f"{path} response is missing a token")
        if expires is None:
            raise AuthLost(f"{path} response has no readable expireDate")
        return _Session(access, refresh, expires)

    def _send(self, method: str, path_and_query: str, headers: dict[str, str], body: bytes | None) -> tuple[int, bytes]:
        status, raw = self._transport(method, self._base + path_and_query, headers, body, self._timeout)
        if len(raw) > MAX_BODY_BYTES:
            raise UpstreamError(path_and_query.split("?", 1)[0], status, "response too large")
        return status, raw

    def _mark_lost(self) -> None:
        self._lost = True
        self._session = None


def _encode_query(params: Mapping[str, str | int] | None) -> str:
    if not params:
        return ""
    pairs: list[tuple[str, str]] = []
    for key, value in params.items():
        text = str(value)
        if isinstance(value, bool) or not _QUERY_KEY.fullmatch(key) or not _QUERY_VALUE.fullmatch(text):
            raise RequestRejected(f"query parameter {key!r} is not allowed")
        pairs.append((key, text))
    return "?" + urlencode(pairs)


def _parse_json(path: str, status: int, raw: bytes) -> object:
    try:
        return json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise UpstreamError(path, status, "body is not JSON") from None


def _parse_expiry(value: object) -> datetime | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return None
    return parsed.astimezone(UTC)
