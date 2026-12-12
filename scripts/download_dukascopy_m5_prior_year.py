"""Download Dukascopy XAUUSD bid/ask minutes for 9 Nov 2024 through 8 Nov 2025.

Writes a separate 5-minute file. Does not replace the later year and does not
fill missing minutes.
"""

from __future__ import annotations

import importlib.util
import json
import socket
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import UTC, datetime, timedelta
from pathlib import Path

import numpy as np

_spec = importlib.util.spec_from_file_location(
    "download_dukascopy_xauusd", Path(__file__).with_name("download_dukascopy_xauusd.py")
)
if _spec is None or _spec.loader is None:
    raise RuntimeError("download script is missing")
_base = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_base)

import os

START = datetime.fromisoformat(os.environ.get("DUKA_START", "2024-11-09")).replace(tzinfo=UTC)
END = datetime.fromisoformat(os.environ.get("DUKA_END", "2025-11-08")).replace(tzinfo=UTC)
TAG = os.environ.get("DUKA_TAG", "2024")
WORKERS = int(os.environ.get("DUKA_WORKERS", "8"))
ATTEMPTS = int(os.environ.get("DUKA_ATTEMPTS", "3"))
OUT = Path("data/dukascopy")
CACHE = OUT / f"m1_{TAG}_days"


def _retry(day: datetime, side: str) -> tuple[str | None, list[tuple[int, float, float, float, float]]]:
    delay = 0.4 if ATTEMPTS <= 3 else 3.0
    last = "not tried"
    rows: list[tuple[int, float, float, float, float]] = []
    for _attempt in range(ATTEMPTS):
        _day, _side, error, rows = _base._fetch(day, side)
        if error is None:
            return None, rows
        last = error
        time.sleep(delay)
        delay = min(delay * 2, 60.0)
    return last, rows


def _save(path: Path, rows: list[tuple[int, float, float, float, float]]) -> None:
    if not rows:
        np.savez_compressed(path, seconds=np.zeros(0, dtype=np.int32), ohlc=np.zeros((0, 4)))
        return
    np.savez_compressed(
        path,
        seconds=np.array([row[0] for row in rows], dtype=np.int32),
        ohlc=np.array([row[1:] for row in rows], dtype=np.float64),
    )


def _load(path: Path) -> list[tuple[int, float, float, float, float]]:
    packed = np.load(path)
    seconds, ohlc = packed["seconds"], packed["ohlc"]
    return [(int(seconds[i]), float(ohlc[i, 0]), float(ohlc[i, 1]), float(ohlc[i, 2]), float(ohlc[i, 3])) for i in range(seconds.shape[0])]


def main() -> None:
    socket.setdefaulttimeout(25)
    CACHE.mkdir(parents=True, exist_ok=True)
    days: list[datetime] = []
    cursor = START
    while cursor <= END:
        days.append(cursor)
        cursor += timedelta(days=1)
    cached: dict[tuple[str, str], list[tuple[int, float, float, float, float]]] = {}
    jobs: list[tuple[datetime, str]] = []
    for day in days:
        for side in ("BID", "ASK"):
            path = CACHE / f"{day.date().isoformat()}_{side}.npz"
            key = (day.date().isoformat(), side)
            if path.exists():
                cached[key] = _load(path)
            else:
                jobs.append((day, side))
    print(f"cached {len(cached)} fetching {len(jobs)}", flush=True)
    errors: list[str] = []
    if jobs:
        with ThreadPoolExecutor(max_workers=WORKERS) as pool:
            futures = {pool.submit(_retry, day, side): (day, side) for day, side in jobs}
            done = 0
            for future in as_completed(futures):
                day, side = futures[future]
                error, rows = future.result()
                done += 1
                key = (day.date().isoformat(), side)
                if error:
                    errors.append(f"{key[0]} {side} {error}")
                else:
                    cached[key] = rows
                    _save(CACHE / f"{key[0]}_{side}.npz", rows)
                if done % 40 == 0:
                    print(f"fetched {done}/{len(jobs)} errors {len(errors)}", flush=True)
    bid: dict[int, tuple[float, float, float, float]] = {}
    ask: dict[int, tuple[float, float, float, float]] = {}
    for day in days:
        start = int(day.timestamp())
        for side, target in (("BID", bid), ("ASK", ask)):
            for seconds, open_, high, low, close in cached.get((day.date().isoformat(), side), []):
                target[start + int(seconds)] = (float(open_), float(high), float(low), float(close))
    stamps = sorted(set(bid) & set(ask))
    buckets: dict[int, list[int]] = {}
    for stamp in stamps:
        bucket = stamp - (stamp % 300)
        buckets.setdefault(bucket, []).append(stamp)
    m5_time: list[int] = []
    bid_ohlc: list[tuple[float, float, float, float]] = []
    ask_ohlc: list[tuple[float, float, float, float]] = []
    incomplete = 0
    for bucket in sorted(buckets):
        minutes = sorted(buckets[bucket])
        if minutes != [bucket + 60 * i for i in range(5)]:
            incomplete += 1
            continue

        def pack(source: dict[int, tuple[float, float, float, float]]) -> tuple[float, float, float, float]:
            high = max(source[item][1] for item in minutes)
            low = min(source[item][2] for item in minutes)
            return source[minutes[0]][0], high, low, source[minutes[-1]][3]

        m5_time.append(bucket)
        bid_ohlc.append(pack(bid))
        ask_ohlc.append(pack(ask))
    gaps = []
    for prev, nxt in zip(m5_time, m5_time[1:], strict=False):
        if nxt - prev == 300:
            continue
        start_dt = datetime.fromtimestamp(prev, tz=UTC)
        end_dt = datetime.fromtimestamp(nxt, tz=UTC)
        gaps.append(
            {
                "from": start_dt.isoformat(),
                "to": end_dt.isoformat(),
                "seconds": int(nxt - prev),
                "kind": _base._gap_kind(start_dt, end_dt),
            }
        )
    unexpected = [gap for gap in gaps if gap["kind"] == "unexpected"]
    meta = {
        "source": "https://datafeed.dukascopy.com/datafeed/XAUUSD",
        "instrument": "XAUUSD",
        "start": START.isoformat(),
        "end": END.isoformat(),
        "m5_bars": len(m5_time),
        "incomplete_m5_buckets_dropped": incomplete,
        "download_errors": errors,
        "unexpected_gaps": unexpected,
        "unexpected_gap_count": len(unexpected),
        "prices_are_real_feed": True,
        "synthetic_fill": False,
    }
    np.savez_compressed(
        OUT / f"xauusd_m5_{TAG}_bidask.npz",
        time=np.array(m5_time, dtype=np.int64),
        bid=np.array(bid_ohlc, dtype=np.float64),
        ask=np.array(ask_ohlc, dtype=np.float64),
    )
    (OUT / f"xauusd_m5_{TAG}_bidask.meta.json").write_text(json.dumps(meta))
    print(json.dumps({"m5_bars": len(m5_time), "errors": len(errors), "unexpected_gaps": len(unexpected)}), flush=True)


if __name__ == "__main__":
    main()
