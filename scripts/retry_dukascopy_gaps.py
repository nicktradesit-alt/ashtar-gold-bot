"""Retry Dukascopy days that failed, then merge them into the M5 file.

Successful days already on disk are left as they are. A day that still fails
stays a gap. No price is invented.
"""

from __future__ import annotations

import importlib.util
import json
import socket
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import UTC, datetime
from pathlib import Path

import numpy as np

_spec = importlib.util.spec_from_file_location(
    "download_dukascopy_xauusd", Path(__file__).with_name("download_dukascopy_xauusd.py")
)
if _spec is None or _spec.loader is None:
    raise RuntimeError("download script is missing")
_download = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_download)
OUT = _download.OUT
_fetch = _download._fetch
_gap_kind = _download._gap_kind

CACHE = OUT / "retry"
META = OUT / "xauusd_m5_bidask.meta.json"
NPZ = OUT / "xauusd_m5_bidask.npz"


def _retry(day: datetime, side: str) -> tuple[datetime, str, str | None, list[tuple[int, float, float, float, float]]]:
    delay = 0.5
    last = "not tried"
    rows: list[tuple[int, float, float, float, float]] = []
    for _attempt in range(2):
        _day, _side, error, rows = _fetch(day, side)
        if error is None:
            return day, side, None, rows
        last = error
        time.sleep(delay)
        delay *= 2
    return day, side, last, rows


def _pack_day(day: datetime, bid: dict[int, tuple[float, float, float, float]], ask: dict[int, tuple[float, float, float, float]]) -> tuple[list[int], list[tuple[float, float, float, float]], list[tuple[float, float, float, float]]]:
    stamps = sorted(set(bid) & set(ask))
    buckets: dict[int, list[int]] = {}
    for stamp in stamps:
        bucket = stamp - (stamp % 300)
        buckets.setdefault(bucket, []).append(stamp)
    times: list[int] = []
    bid_rows: list[tuple[float, float, float, float]] = []
    ask_rows: list[tuple[float, float, float, float]] = []
    for bucket in sorted(buckets):
        minutes = sorted(buckets[bucket])
        if minutes != [bucket + 60 * i for i in range(5)]:
            continue

        def pack(source: dict[int, tuple[float, float, float, float]]) -> tuple[float, float, float, float]:
            high = max(source[item][1] for item in minutes)
            low = min(source[item][2] for item in minutes)
            return source[minutes[0]][0], high, low, source[minutes[-1]][3]

        times.append(bucket)
        bid_rows.append(pack(bid))
        ask_rows.append(pack(ask))
    return times, bid_rows, ask_rows


def main() -> None:
    meta = json.loads(META.read_text())
    failed: set[datetime] = set()
    for line in meta.get("download_errors", []):
        failed.add(datetime.fromisoformat(str(line).split(" ", 1)[0]).replace(tzinfo=UTC))
    CACHE.mkdir(parents=True, exist_ok=True)
    still_failed: list[str] = []
    added_times: list[int] = []
    added_bid: list[tuple[float, float, float, float]] = []
    added_ask: list[tuple[float, float, float, float]] = []
    socket.setdefaulttimeout(20)
    fetched: dict[tuple[str, str], list[tuple[int, float, float, float, float]]] = {}
    jobs: list[tuple[datetime, str]] = []
    for day in sorted(failed):
        for side in ("BID", "ASK"):
            cache = CACHE / f"{day.date().isoformat()}_{side}.json"
            if cache.exists():
                fetched[(day.date().isoformat(), side)] = [tuple(row) for row in json.loads(cache.read_text())]
            else:
                jobs.append((day, side))
    print(f"cached {len(fetched)} fetching {len(jobs)}", flush=True)
    done = 0
    with ThreadPoolExecutor(max_workers=6) as pool:
        futures = [pool.submit(_retry, day, side) for day, side in jobs]
        for future in as_completed(futures):
            day, side, error, rows = future.result()
            done += 1
            key = (day.date().isoformat(), side)
            if error:
                still_failed.append(f"{key[0]} {side} {error}")
            else:
                fetched[key] = rows
                (CACHE / f"{key[0]}_{side}.json").write_text(json.dumps(rows))
            if done % 20 == 0:
                print(f"retried {done}/{len(jobs)} still failed {len(still_failed)}", flush=True)
    for day in sorted(failed):
        key_day = day.date().isoformat()
        bid_rows_m1 = fetched.get((key_day, "BID"))
        ask_rows_m1 = fetched.get((key_day, "ASK"))
        if not bid_rows_m1 or not ask_rows_m1:
            continue
        start = int(day.timestamp())
        bid = {start + int(row[0]): (float(row[1]), float(row[2]), float(row[3]), float(row[4])) for row in bid_rows_m1}
        ask = {start + int(row[0]): (float(row[1]), float(row[2]), float(row[3]), float(row[4])) for row in ask_rows_m1}
        times, bid_rows, ask_rows = _pack_day(day, bid, ask)
        added_times.extend(times)
        added_bid.extend(bid_rows)
        added_ask.extend(ask_rows)
    original = np.load(NPZ)
    times = np.concatenate([original["time"], np.array(added_times, dtype=np.int64)]) if added_times else original["time"]
    bid = np.concatenate([original["bid"], np.array(added_bid, dtype=np.float64)]) if added_times else original["bid"]
    ask = np.concatenate([original["ask"], np.array(added_ask, dtype=np.float64)]) if added_times else original["ask"]
    order = np.argsort(times, kind="mergesort")
    times, bid, ask = times[order], bid[order], ask[order]
    keep = np.ones(times.shape[0], dtype=bool)
    keep[1:] = times[1:] != times[:-1]
    times, bid, ask = times[keep], bid[keep], ask[keep]
    gaps = []
    for prev, nxt in zip(times.tolist(), times[1:].tolist(), strict=False):
        if nxt - prev == 300:
            continue
        start_dt = datetime.fromtimestamp(int(prev), tz=UTC)
        end_dt = datetime.fromtimestamp(int(nxt), tz=UTC)
        gaps.append({"from": start_dt.isoformat(), "to": end_dt.isoformat(), "seconds": int(nxt - prev), "kind": _gap_kind(start_dt, end_dt)})
    meta["m5_bars"] = int(times.shape[0])
    meta["retry_still_failed"] = still_failed
    meta["download_errors"] = still_failed
    meta["gaps"] = gaps
    meta["unexpected_gap_count"] = sum(1 for gap in gaps if gap["kind"] == "unexpected")
    meta["retry_added_bars"] = len(added_times)
    np.savez_compressed(NPZ, time=times, bid=bid, ask=ask)
    META.write_text(json.dumps(meta))
    print(json.dumps({"m5_bars": meta["m5_bars"], "added": len(added_times), "still_failed": len(still_failed), "unexpected": meta["unexpected_gap_count"]}))


if __name__ == "__main__":
    main()
