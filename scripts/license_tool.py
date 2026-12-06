"""Owner tool for license keys. Keep the private key file OFF GitHub and backed up safely.

    python scripts/license_tool.py init --private ~/ashtar-license-private.key
        makes a key pair, saves the private key, and prints the public key to paste into
        src/ashtar_bot/resources/license_public_key.txt (then rebuild the app)
    python scripts/license_tool.py make --private ~/ashtar-license-private.key --email buyer@example.com
        prints a license key for one customer
"""

from __future__ import annotations

import argparse
import sys
import uuid
from datetime import UTC, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from cryptography.hazmat.primitives import serialization  # noqa: E402
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey  # noqa: E402

from ashtar_bot.licensing import make_key, public_key_text  # noqa: E402


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("action", choices=("init", "make"))
    p.add_argument("--private", required=True, type=Path)
    p.add_argument("--email", default="")
    p.add_argument("--plan", default="lifetime")
    a = p.parse_args()
    path = a.private.expanduser()
    if a.action == "init":
        if path.exists():
            print("A private key already exists there; not overwriting.")
            return 1
        key = Ed25519PrivateKey.generate()
        path.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                           serialization.NoEncryption()))
        path.chmod(0o600)
        print("Private key saved to", path, "(back it up; never share or commit it)")
        print("Public key (paste into src/ashtar_bot/resources/license_public_key.txt):")
        print(public_key_text(key))
        return 0
    loaded = serialization.load_pem_private_key(path.read_bytes(), password=None)
    if not isinstance(loaded, Ed25519PrivateKey):
        print("not an Ed25519 key")
        return 1
    if not a.email:
        print("--email is required")
        return 1
    payload = {"id": uuid.uuid4().hex[:12], "email": a.email, "plan": a.plan,
               "issued": datetime.now(UTC).strftime("%Y-%m-%d")}
    print(make_key(loaded, payload))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
