"""Scheduled US data releases used by the backtest's optional release blackout.

The CSV is built by scripts/build_release_schedule.py from official public schedules (BLS, Census, the
Federal Reserve and the DOL claims calendar). Backtest research only; the live path does not use it.
"""
from __future__ import annotations

import csv
from collections.abc import Iterable
from datetime import UTC, datetime
from pathlib import Path

_REPO_PATH = Path(__file__).resolve().parents[2] / "data" / "releases" / "us_releases_2025_2026.csv"
# The desktop app ships a copy inside the package (the repo folder isn't there when installed).
_PACKAGED_PATH = Path(__file__).resolve().parent / "resources" / "us_releases_2025_2026.csv"
DEFAULT_PATH = _REPO_PATH if _REPO_PATH.exists() else _PACKAGED_PATH
HIGH_IMPACT = ("NFP", "CPI", "FOMC", "PPI", "RETAIL_SALES")
ALL_KINDS = HIGH_IMPACT + ("JOBLESS_CLAIMS",)


def load_release_times(kinds: Iterable[str] = ALL_KINDS, path: Path | None = None) -> tuple[int, ...]:
    """UTC epoch seconds of the scheduled releases of the given kinds, sorted."""
    wanted = set(kinds)
    unknown = wanted - set(ALL_KINDS)
    if unknown:
        raise ValueError(f"unknown release kinds: {sorted(unknown)}")
    moments: set[int] = set()
    with (path or DEFAULT_PATH).open(newline="") as handle:
        for row in csv.DictReader(handle):
            if row["release"] in wanted:
                stamp = datetime.fromisoformat(row["utc"].replace("Z", "+00:00")).astimezone(UTC)
                moments.add(int(stamp.timestamp()))
    return tuple(sorted(moments))
