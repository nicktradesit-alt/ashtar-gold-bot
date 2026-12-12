"""Build data/releases/us_releases_2025_2026.csv from official public schedules (no invented dates).

Sources (fetched 2026-11-29; the raw extracts are in data/releases/raw/):
  CPI, Employment Situation (NFP), PPI : BLS "Schedule of Selected Releases" 2025 and 2026
      https://www.bls.gov/schedule/2025/home.htm , https://www.bls.gov/schedule/2026/home.htm  (08:30 ET)
  Retail sales (advance)               : Census economic indicator calendar 2025 and 2026 (08:30 ET)
      https://www.census.gov/economic-indicators/calendar-listview-2025.html (and -2026)
  FOMC decision days                   : statement 14:00 ET, see
      https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm
  Initial jobless claims               : FRED release calendar for the DOL weekly claims report (07:30 CT = 08:30 ET)
      https://fred.stlouisfed.org/releases/calendar?rid=180&y=2025 and y=2026
Only dates inside Nov 9 2025 - Dec 31 2027 are written (2027 BLS/Census/Fed added 2026-12-12; FRED had no
2027 claims dates yet, so claims after Dec 17 2026 use the weekly fallback in releases.py). 2025 dates reflect the post-shutdown BLS/Census
revisions on those pages.
"""
from __future__ import annotations

import csv
import re
from datetime import date, datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "releases" / "raw"
OUT = ROOT / "data" / "releases" / "us_releases_2025_2026.csv"
ET = ZoneInfo("America/New_York")
START, END = date(2025, 11, 9), date(2027, 12, 31)

FOMC_DECISION_DAYS = [  # second day of each meeting, Fed calendar page
    date(2025, 12, 10), date(2026, 1, 28), date(2026, 3, 18), date(2026, 4, 29),
    date(2026, 6, 17), date(2026, 7, 29), date(2026, 9, 16), date(2026, 10, 28), date(2026, 12, 9),
    # 2027 (Fed calendar, fetched 2026-12-12; tentative until confirmed at the prior meeting)
    date(2027, 1, 27), date(2027, 3, 17), date(2027, 4, 28), date(2027, 6, 9),
    date(2027, 7, 28), date(2027, 9, 15), date(2027, 10, 27), date(2027, 11, 17),
]
# FRED calendar for the DOL weekly claims report. 2025 is listed date by date (the October-November 2025
# shutdown gap is why Nov 13 is absent); 2026 is every Thursday from Jan 8, with Wed Nov 25 for Thanksgiving week.
CLAIMS_2025 = [date(2025, 11, 20), date(2025, 11, 26), date(2025, 12, 4), date(2025, 12, 11), date(2025, 12, 18),
               date(2025, 12, 24), date(2025, 12, 31)]


def _claims_2026() -> list[date]:
    day, out = date(2026, 1, 8), []
    while day <= date(2026, 12, 17):
        out.append(day)
        day += timedelta(days=7)
    return out


def _bls(path: Path) -> list[tuple[str, date, time]]:
    rows = []
    pattern = re.compile(r"\|\s*\w+, (\w+ \d+, \d{4})\s*\|\s*(\d\d:\d\d [AP]M)\s*\|\s*(.+?)\s*\|")
    for line in path.read_text().splitlines():
        m = pattern.match(line)
        if not m:
            continue
        name = m.group(3)
        kind = None
        if name.startswith("Employment Situation for"):
            kind = "NFP"
        elif name.startswith("Consumer Price Index for"):
            kind = "CPI"
        elif name.startswith("Producer Price Index for"):
            kind = "PPI"
        if kind:
            rows.append((
                kind,
                datetime.strptime(m.group(1), "%B %d, %Y").date(),
                datetime.strptime(m.group(2), "%I:%M %p").time(),
            ))
    return rows


def build() -> list[dict[str, str]]:
    events: list[tuple[str, date, time]] = []
    events += _bls(RAW / "bls_2025_schedule.txt") + _bls(RAW / "bls_2026_schedule.txt") + _bls(RAW / "bls_2027_schedule.txt")
    for line in (RAW / "census_retail_sales_dates.txt").read_text().splitlines()[1:]:
        day_text, clock_text = [p.strip() for p in line.split("|")]
        events.append((
            "RETAIL_SALES",
            datetime.strptime(day_text, "%B %d, %Y").date(),
            datetime.strptime(clock_text, "%I:%M %p").time(),
        ))
    events += [("FOMC", d, time(14, 0)) for d in FOMC_DECISION_DAYS]
    events += [("JOBLESS_CLAIMS", d, time(8, 30)) for d in CLAIMS_2025 + _claims_2026()]
    rows = []
    for kind, day, clock in sorted(set(events), key=lambda e: (datetime.combine(e[1], e[2]), e[0])):
        if not START <= day <= END:
            continue
        local = datetime.combine(day, clock, tzinfo=ET)
        rows.append({"release": kind, "date_et": day.isoformat(), "time_et": clock.strftime("%H:%M"),
                     "utc": local.astimezone(ZoneInfo("UTC")).strftime("%Y-%m-%dT%H:%M:%SZ")})
    return rows


if __name__ == "__main__":
    data = build()
    with OUT.open("w", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=["release", "date_et", "time_et", "utc"])
        writer.writeheader()
        writer.writerows(data)
    counts: dict[str, int] = {}
    for r in data:
        counts[r["release"]] = counts.get(r["release"], 0) + 1
    print(len(data), counts)
