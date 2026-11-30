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

Each of these files is well under GitHub's 100 MB file limit, so they are stored
as single files, not split by month. Other paths under `data/dukascopy/`
(day-side caches, retries, the 1-minute gold download, prior-year files) stay
gitignored.

## 1-minute gold

`data/dukascopy/xauusd_m1_bidask.npz` is not in this commit. The downloader
(`scripts/download_dukascopy_m1.py`) was still running when these M5 files were
added, and a partial file is not committed. After that download finishes, the
assembled 1-minute file can be added in a follow-up. If it is over about 95 MB,
split it by month.

## Reloading from the feed

To refresh or replace a file, use the existing download scripts
(`scripts/download_dukascopy_xauusd.py` for gold,
`scripts/download_dukascopy_symbol.py` for Nasdaq,
`scripts/download_dukascopy_m1.py` for 1-minute gold). Those scripts write the
same paths the backtests already load.
