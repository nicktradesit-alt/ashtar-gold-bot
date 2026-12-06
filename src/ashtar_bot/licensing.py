"""License keys for the paid app: Ed25519-signed, checked offline.

The owner keeps the private key (never in this repository) and makes one key per sale with
scripts/license_tool.py. The app holds only the public key in resources/license_public_key.txt.
If that file has no key yet, the build is a developer build and runs without a license.

Key format: ASHTAR-<base32 of (json payload + 64-byte signature)>
Payload: {"id": "...", "email": "...", "plan": "lifetime", "issued": "YYYY-MM-DD"}
"""

from __future__ import annotations

import base64
import json
from dataclasses import dataclass
from pathlib import Path

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

PUBLIC_KEY_PATH = Path(__file__).resolve().parent / "resources" / "license_public_key.txt"
PREFIX = "ASHTAR-"


@dataclass(frozen=True)
class LicenseStatus:
    state: str  # valid | invalid | missing | developer_build
    email: str = ""
    plan: str = ""
    detail: str = ""

    @property
    def allows_trading(self) -> bool:
        return self.state in ("valid", "developer_build")


def _public_key(path: Path = PUBLIC_KEY_PATH) -> Ed25519PublicKey | None:
    if not path.exists():
        return None
    text = path.read_text().strip()
    if not text or text.startswith("#"):
        return None
    return Ed25519PublicKey.from_public_bytes(base64.b64decode(text))


def make_key(private: Ed25519PrivateKey, payload: dict[str, str]) -> str:
    body = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    blob = body + private.sign(body)
    return PREFIX + base64.b32encode(blob).decode().rstrip("=")


def check(key: str | None, public_key_path: Path = PUBLIC_KEY_PATH) -> LicenseStatus:
    pub = _public_key(public_key_path)
    if pub is None:
        return LicenseStatus("developer_build", detail="no public key in this build")
    if not key:
        return LicenseStatus("missing", detail="enter your license key")
    text = "".join(key.split()).upper()
    if not text.startswith(PREFIX):
        return LicenseStatus("invalid", detail="keys start with ASHTAR-")
    raw = text[len(PREFIX):]
    try:
        blob = base64.b32decode(raw + "=" * (-len(raw) % 8))
    except ValueError:
        return LicenseStatus("invalid", detail="key is damaged")
    if len(blob) <= 64:
        return LicenseStatus("invalid", detail="key is too short")
    body, sig = blob[:-64], blob[-64:]
    try:
        pub.verify(sig, body)
        data = json.loads(body)
    except (InvalidSignature, ValueError):
        return LicenseStatus("invalid", detail="key is not valid for this app")
    return LicenseStatus("valid", email=str(data.get("email", "")), plan=str(data.get("plan", "")))


def public_key_text(private: Ed25519PrivateKey) -> str:
    from cryptography.hazmat.primitives import serialization

    raw = private.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    return base64.b64encode(raw).decode()
