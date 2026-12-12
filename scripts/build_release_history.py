"""Build data/releases/us_releases_2021_2025.csv: US releases Nov 9 2021 - Nov 8 2025, for multi-year backtests.

Same format and kinds as us_releases_2025_2026.csv (built by build_release_schedule.py, whose helpers this reuses).
Sources (fetched 2026-12-12): BLS release schedules 2021-2025 (raw/bls_2021_2024_schedule.txt, raw/bls_2025_schedule.txt),
Census economic-indicator calendars 2021-2025 (raw/census_retail_sales_2021_2024.txt, raw/census_retail_sales_dates.txt),
the Fed's FOMC calendar page (statement days below; Jan 31 2024 checked against the Fed's press release).
Jobless claims: every Thursday 08:30 ET, Wednesday in Thanksgiving week. This is an approximation (other holiday
shifts are not modelled); the dated DOL/FRED list is not on the pages above for these years.
The live bot does not read this file.
"""

from __future__ import annotations

import csv
import importlib.util
from datetime import date, datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "releases" / "raw"
OUT = ROOT / "data" / "releases" / "us_releases_2021_2025.csv"
ET = ZoneInfo("America/New_York")
START, END = date(2021, 11, 9), date(2025, 11, 8)
_spec = importlib.util.spec_from_file_location("brs", ROOT / "scripts" / "build_release_schedule.py")
assert _spec and _spec.loader
brs = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(brs)

FOMC = [date(2021, 11, 3), date(2021, 12, 15),
        date(2022, 1, 26), date(2022, 3, 16), date(2022, 5, 4), date(2022, 6, 15), date(2022, 7, 27),
        date(2022, 9, 21), date(2022, 11, 2), date(2022, 12, 14),
        date(2023, 2, 1), date(2023, 3, 22), date(2023, 5, 3), date(2023, 6, 14), date(2023, 7, 26),
        date(2023, 9, 20), date(2023, 11, 1), date(2023, 12, 13),
        date(2024, 1, 31), date(2024, 3, 20), date(2024, 5, 1), date(2024, 6, 12), date(2024, 7, 31),
        date(2024, 9, 18), date(2024, 11, 7), date(2024, 12, 18),
        date(2025, 1, 29), date(2025, 3, 19), date(2025, 5, 7), date(2025, 6, 18), date(2025, 7, 30),
        date(2025, 9, 17), date(2025, 10, 29)]


def _thanksgiving(year: int) -> date:
    d = date(year, 11, 1)
    first_thu = d + timedelta(days=(3 - d.weekday()) % 7)
    return first_thu + timedelta(days=21)


def _claims() -> list[date]:
    out, d = [], START + timedelta(days=(3 - START.weekday()) % 7)
    while d <= END:
        out.append(d - timedelta(days=1) if d == _thanksgiving(d.year) else d)
        d += timedelta(days=7)
    return out


def _census(path: Path) -> list[tuple[str, date, time]]:
    rows = []
    for line in path.read_text().splitlines()[1:]:
        if "|" in line:
            day_text, clock_text = [p.strip() for p in line.split("|")]
            rows.append(("RETAIL_SALES", datetime.strptime(day_text, "%B %d, %Y").date(),
                         datetime.strptime(clock_text, "%I:%M %p").time()))
    return rows


def build() -> list[dict[str, str]]:
    ev: list[tuple[str, date, time]] = []
    ev += brs._bls(RAW / "bls_2021_2024_schedule.txt") + brs._bls(RAW / "bls_2025_schedule.txt")
    ev += _census(RAW / "census_retail_sales_2021_2024.txt") + _census(RAW / "census_retail_sales_dates.txt")
    ev += [("FOMC", d, time(14, 0)) for d in FOMC]
    ev += [("JOBLESS_CLAIMS", d, time(8, 30)) for d in _claims()]
    rows = []
    for kind, day, clock in sorted(set(ev), key=lambda e: (datetime.combine(e[1], e[2]), e[0])):
        if START <= day <= END:
            local = datetime.combine(day, clock, tzinfo=ET)
            rows.append({"release": kind, "date_et": day.isoformat(), "time_et": clock.strftime("%H:%M"),
                         "utc": local.astimezone(ZoneInfo("UTC")).strftime("%Y-%m-%dT%H:%M:%SZ")})
    return rows


if __name__ == "__main__":
    data = build()
    with OUT.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["release", "date_et", "time_et", "utc"])
        w.writeheader()
        w.writerows(data)
    counts: dict[str, int] = {}
    for r in data:
        counts[r["release"]] = counts.get(r["release"], 0) + 1
    print(len(data), counts)
