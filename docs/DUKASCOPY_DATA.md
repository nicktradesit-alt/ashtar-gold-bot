# Dukascopy historical data

The files under `data/dukascopy/` that are tracked in this repository are public
Dukascopy historical bid/ask bars. They are included so backtests can run without
a fresh download. They are for research use only. They are not a GatesFX or
TradeLocker feed, not a live quote, and not a forecast.

## Committed files

Window: 9 Nov 2025 through 8 Nov 2026. Arrays in each `.npz` are `time` (Unix
seconds, UTC), `bid`, and `ask` (open/high/low/close). Companion `.meta.json`
files record the source URL, bar counts, and any download gaps. Gaps are not
filled.

| File | Instrument | Bars | Notes |
|---|---|---:|---|
| `data/dukascopy/xauusd_m5_bidask.npz` | XAUUSD | 92,448 | 5-minute gold bid/ask |
| `data/dukascopy/xauusd_m5_bidask.meta.json` | XAUUSD | | metadata for the gold file |
| `data/dukascopy/nas100_m5_bidask.npz` | USATECHIDXUSD (Nasdaq 100 CFD) | 105,120 | 5-minute Nasdaq bid/ask, stored under the name the backtests load |
| `data/dukascopy/nas100_m5_bidask.meta.json` | USATECHIDXUSD | | metadata for the Nasdaq file |
| `data/dukascopy/xauusd_m1_bidask.npz` | XAUUSD | 393,120 | 1-minute gold bid/ask (has gaps, see below) |
| `data/dukascopy/xauusd_m1_bidask.meta.json` | XAUUSD | | metadata for the 1-minute file, including the 106 download errors |

Each of these files is well under GitHub's 100 MB file limit, so they are stored
as single files, not split by month. Other paths under `data/dukascopy/`
(day-side caches, retries, prior-year files) stay gitignored.

## 1-minute gold

`data/dukascopy/xauusd_m1_bidask.npz` (about 6 MB, one file; no monthly split needed)
was assembled by `scripts/download_dukascopy_m1.py` from Dukascopy's public BID and
ASK minute files for 9 Nov 2025 through 8 Nov 2026. SHA-256
`90ba3bc8e2f07825fd3e3a094bc457471138dec7aef1c0137595fd7b2a2fd2f6`.

- 393,120 bars = 273 calendar days x 1,440 minutes. A day is included only when both
  its BID and ASK files downloaded; every included day has all 1,440 minutes (closed
  or quiet minutes are flat bars from the feed, not filled by us).
- 106 day-side downloads failed (SSL EOF, HTTP 503, dropped connections) on 92
  distinct days; those days are missing entirely. They are listed in
  `download_errors` in the `.meta.json`. Gaps are not filled and no prices are
  invented (`synthetic_fill: false`).
- Of the 260 weekdays in the window, 189 have at least 600 active (non-flat)
  minutes. 68 weekdays are missing and 3 are present but thin. Weekdays
  without usable 1-minute data:
  missing: 2026-03-02, 2026-03-25, 2026-04-06, 2026-04-07, 2026-04-09, 2026-04-17, 2026-04-20, 2026-04-29, 2026-05-01, 2026-05-13, 2026-05-14, 2026-05-15, 2026-05-19, 2026-05-21, 2026-05-27, 2026-06-03, 2026-06-09, 2026-06-10, 2026-06-11, 2026-06-17, 2026-06-25, 2026-06-29, 2026-07-03, 2026-07-07, 2026-07-08, 2026-07-13, 2026-07-14, 2026-07-20, 2026-07-23, 2026-07-24, 2026-07-29, 2026-07-31, 2026-08-03, 2026-08-04, 2026-08-05, 2026-08-07, 2026-08-11, 2026-08-17, 2026-08-18, 2026-08-20, 2026-08-21, 2026-08-25, 2026-08-26, 2026-08-27, 2026-08-28, 2026-08-31, 2026-09-03, 2026-09-04, 2026-09-08, 2026-09-11, 2026-09-14, 2026-09-17, 2026-09-22, 2026-09-24, 2026-09-25, 2026-09-28, 2026-09-29, 2026-10-01, 2026-10-02, 2026-10-05, 2026-10-06, 2026-10-14, 2026-10-15, 2026-10-16, 2026-10-23, 2026-10-27, 2026-10-28, 2026-11-04.
  Present but thin (holidays): 2025-12-25, 2026-01-01, 2026-04-03.
- The missing days cluster from March 2026 onward. Results that use this file should
  report the exact days they cover. The 5-minute file has no such gaps.

## Reloading from the feed

To refresh or replace a file, use the existing download scripts
(`scripts/download_dukascopy_xauusd.py` for gold,
`scripts/download_dukascopy_symbol.py` for Nasdaq,
`scripts/download_dukascopy_m1.py` for 1-minute gold). Those scripts write the
same paths the backtests already load.
