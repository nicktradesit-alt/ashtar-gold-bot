"""Save real Dukascopy XAUUSD 1-minute bid and ask bars.

Missing days stay missing. Prices are not invented. The month in the URL is
zero-based, matching the Dukascopy feed. Downloads are throttled and resumable
(day-side cache under data/dukascopy/m1_days) because the feed may return HTTP 429.

Usage: python scripts/download_dukascopy_m1.py [--out DIR] [--cache DIR] [--min-interval S] [--attempts N]
A second run re-reads the cache and only requests the day-sides that are still missing.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import socket
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import UTC, datetime
from pathlib import Path

import threading

import numpy as np

_GATE = threading.Lock()
_MIN_INTERVAL = 0.4
_ATTEMPTS = 6
_MAX_BACKOFF = 60.0
_LAST_REQUEST = [0.0]

_spec = importlib.util.spec_from_file_location(
    "download_dukascopy_xauusd", Path(__file__).with_name("download_dukascopy_xauusd.py")
)
if _spec is None or _spec.loader is None:
    raise RuntimeError("download script is missing")
_download = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_download)

OUT = Path("data/dukascopy")
CACHE = OUT / "m1_days"
START = _download.START
END = _download.END


def _retry(day: datetime, side: str) -> tuple[str | None, list[tuple[int, float, float, float, float]]]:
    delay = 1.5
    last = "not tried"
    rows: list[tuple[int, float, float, float, float]] = []
    for attempt in range(_ATTEMPTS):
        with _GATE:
            now = time.monotonic()
            wait = _MIN_INTERVAL - (now - _LAST_REQUEST[0])
            if wait > 0:
                time.sleep(wait)
            _LAST_REQUEST[0] = time.monotonic()
        _day, _side, error, rows = _download._fetch(day, side)
        if error is None:
            return None, rows
        last = error
        # 404/empty weekend files are not retried and are never invented.
        if "404" in last or "Not Found" in last:
            return last, rows
        busy = any(token in last for token in ("429", "503", "502", "timed out", "Timeout", "Temporary"))
        if not busy and attempt >= 1:
            return last, rows
        time.sleep(delay)
        delay = min(delay * 2.0, _MAX_BACKOFF)
    return last, rows


def _load_cached(path: Path) -> list[tuple[int, float, float, float, float]]:
    packed = np.load(path)
    seconds = packed["seconds"]
    ohlc = packed["ohlc"]
    return [
        (int(seconds[i]), float(ohlc[i, 0]), float(ohlc[i, 1]), float(ohlc[i, 2]), float(ohlc[i, 3]))
        for i in range(seconds.shape[0])
    ]


def _save_cached(path: Path, rows: list[tuple[int, float, float, float, float]]) -> None:
    if not rows:
        np.savez_compressed(path, seconds=np.zeros(0, dtype=np.int32), ohlc=np.zeros((0, 4)))
        return
    seconds = np.array([row[0] for row in rows], dtype=np.int32)
    ohlc = np.array([row[1:] for row in rows], dtype=np.float64)
    np.savez_compressed(path, seconds=seconds, ohlc=ohlc)


def main() -> None:
    from datetime import timedelta

    global OUT, CACHE, _MIN_INTERVAL, _ATTEMPTS, _MAX_BACKOFF
    parser = argparse.ArgumentParser(description="Throttled, resumable Dukascopy XAUUSD 1-minute downloader")
    parser.add_argument("--out", type=Path, default=OUT, help="directory for the merged npz and meta files")
    parser.add_argument("--cache", type=Path, default=None, help="day-side cache directory (default OUT/m1_days)")
    parser.add_argument("--min-interval", type=float, default=_MIN_INTERVAL, help="seconds between requests")
    parser.add_argument("--attempts", type=int, default=_ATTEMPTS, help="tries per day-side (429/503 back off)")
    parser.add_argument("--max-backoff", type=float, default=_MAX_BACKOFF, help="longest wait between tries, seconds")
    args = parser.parse_args()
    OUT = args.out
    CACHE = args.cache if args.cache is not None else OUT / "m1_days"
    _MIN_INTERVAL, _ATTEMPTS, _MAX_BACKOFF = args.min_interval, args.attempts, args.max_backoff
    OUT.mkdir(parents=True, exist_ok=True)
    socket.setdefaulttimeout(25)
    CACHE.mkdir(parents=True, exist_ok=True)
    days: list[datetime] = []
    cursor = START
    while cursor <= END:
        days.append(cursor)
        cursor += timedelta(days=1)
    jobs: list[tuple[datetime, str]] = []
    cached: dict[tuple[str, str], list[tuple[int, float, float, float, float]]] = {}
    for day in days:
        for side in ("BID", "ASK"):
            path = CACHE / f"{day.date().isoformat()}_{side}.npz"
            key = (day.date().isoformat(), side)
            if path.exists():
                cached[key] = _load_cached(path)
            else:
                jobs.append((day, side))
    print(f"cached {len(cached)} fetching {len(jobs)}", flush=True)
    errors: list[str] = []
    if jobs:
        errors, cached = _fetch_jobs(jobs, cached, errors)
    _write(days, cached, errors)


def _fetch_jobs(
    jobs: list[tuple[datetime, str]],
    cached: dict[tuple[str, str], list[tuple[int, float, float, float, float]]],
    errors: list[str],
) -> tuple[list[str], dict[tuple[str, str], list[tuple[int, float, float, float, float]]]]:
    done = 0
    with ThreadPoolExecutor(max_workers=1) as pool:
        futures = {pool.submit(_retry, day, side): (day, side) for day, side in jobs}
        for future in as_completed(futures):
            day, side = futures[future]
            error, rows = future.result()
            done += 1
            key = (day.date().isoformat(), side)
            if error:
                errors.append(f"{key[0]} {side} {error}")
            else:
                cached[key] = rows
                _save_cached(CACHE / f"{key[0]}_{side}.npz", rows)
            if done % 20 == 0:
                print(f"fetched {done}/{len(jobs)} errors {len(errors)}", flush=True)
    return errors, cached


def _write(
    days: list[datetime],
    cached: dict[tuple[str, str], list[tuple[int, float, float, float, float]]],
    errors: list[str],
) -> None:
    bid: dict[int, tuple[float, float, float, float]] = {}
    ask: dict[int, tuple[float, float, float, float]] = {}
    for day in days:
        key_day = day.date().isoformat()
        start = int(day.timestamp())
        for side, target in (("BID", bid), ("ASK", ask)):
            for seconds, open_, high, low, close in cached.get((key_day, side), []):
                target[start + int(seconds)] = (open_, high, low, close)
    stamps = sorted(set(bid) & set(ask))
    bid_rows = [bid[stamp] for stamp in stamps]
    ask_rows = [ask[stamp] for stamp in stamps]
    np.savez_compressed(
        OUT / "xauusd_m1_bidask.npz",
        time=np.array(stamps, dtype=np.int64),
        bid=np.array(bid_rows, dtype=np.float64) if bid_rows else np.zeros((0, 4)),
        ask=np.array(ask_rows, dtype=np.float64) if ask_rows else np.zeros((0, 4)),
    )
    meta = {
        "source": "https://datafeed.dukascopy.com/datafeed/XAUUSD",
        "instrument": "XAUUSD",
        "native_timeframe": "1 minute",
        "sides": ["BID", "ASK"],
        "price_scale": 1000,
        "start": START.isoformat(),
        "end": END.isoformat(),
        "m1_bars": len(stamps),
        "download_errors": errors,
        "prices_are_real_feed": True,
        "synthetic_fill": False,
    }
    (OUT / "xauusd_m1_bidask.meta.json").write_text(json.dumps(meta))
    print(json.dumps({"m1_bars": len(stamps), "errors": len(errors)}), flush=True)


if __name__ == "__main__":
    main()
