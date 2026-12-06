"""Broker login in the operating system's keychain (macOS Keychain, Windows Credential Manager).

Nothing is ever written to a file. If no keychain is available the login is kept in memory for
this session only and the user signs in again next time.
"""

from __future__ import annotations

import json

from ashtar_bot.tl_client import Credentials

SERVICE = "ASHTAR trading bot"
ENTRY = "tradelocker-login"


def _keyring():  # type: ignore[no-untyped-def]
    try:
        import keyring  # type: ignore[import-not-found,unused-ignore]
    except Exception:
        return None
    return keyring


def available() -> bool:
    return _keyring() is not None


def save(creds: Credentials) -> bool:
    kr = _keyring()
    if kr is None:
        return False
    kr.set_password(SERVICE, ENTRY, json.dumps({"email": creds.email, "password": creds.password,
                                                "server": creds.server}))
    return True


def load() -> Credentials | None:
    kr = _keyring()
    if kr is None:
        return None
    try:
        raw = kr.get_password(SERVICE, ENTRY)
    except Exception:
        return None
    if not raw:
        return None
    try:
        data = json.loads(raw)
        return Credentials(str(data["email"]), str(data["password"]), str(data["server"]))
    except (ValueError, KeyError, TypeError):
        return None


def forget() -> None:
    kr = _keyring()
    if kr is None:
        return
    try:
        kr.delete_password(SERVICE, ENTRY)
    except Exception:
        pass
