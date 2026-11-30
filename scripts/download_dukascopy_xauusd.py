"""Download real Dukascopy XAUUSD bid and ask minutes and aggregate to M5.

Prices are the feed's scaled integers divided by 1000. Missing minutes are
recorded and not filled. Empty weekend files are expected and are not gaps
inside the trading week.
"""

from __future__ import annotations

import json
import lzma
import struct
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import UTC, datetime, timedelta
from pathlib import Path

import numpy as np

BASE = "https://datafeed.dukascopy.com/datafeed/XAUUSD"
PRICE_SCALE = 1000.0
RECORD = struct.Struct(">IIIIIf")
START = datetime(2025, 11, 9, tzinfo=UTC)
END = datetime(2026, 11, 8, tzinfo=UTC)
OUT = Path("data/dukascopy")
UA = {"User-Agent": "ashtar-research/0.1"}


def _day_url(day: datetime, side: str) -> str:
    return f"{BASE}/{day.year}/{day.month - 1:02d}/{day.day:02d}/{side}_candles_min_1.bi5"


def _fetch(day: datetime, side: str) -> tuple[datetime, str, str | None, list[tuple[int, float, float, float, float]]]:
    url = _day_url(day, side)
    request = urllib.request.Request(url, headers=UA)
    try:
        with urllib.request.urlopen(request, timeout=40) as response:
            raw = response.read()
    except Exception as exc:  # noqa: BLE001 - record the feed failure, do not invent bars
        return day, side, str(exc), []
    if not raw:
        return day, side, None, []
    try:
        blob = lzma.decompress(raw)
    except lzma.LZMAError as exc:
        return day, side, f"lzma:{exc}", []
    rows: list[tuple[int, float, float, float, float]] = []
    for offset in range(0, len(blob) - len(blob) % RECORD.size, RECORD.size):
        seconds, open_, close, low, high, _volume = RECORD.unpack_from(blob, offset)
        rows.append((int(seconds), open_ / PRICE_SCALE, high / PRICE_SCALE, low / PRICE_SCALE, close / PRICE_SCALE))
    return day, side, None, rows


def _expected_days() -> list[datetime]:
    days = []
    cursor = START
    while cursor <= END:
        days.append(cursor)
        cursor += timedelta(days=1)
    return days


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    days = _expected_days()
    bid: dict[int, tuple[float, float, float, float]] = {}
    ask: dict[int, tuple[float, float, float, float]] = {}
    errors: list[str] = []
    jobs = [(day, side) for day in days for side in ("BID", "ASK")]
    done = 0
    with ThreadPoolExecutor(max_workers=12) as pool:
        futures = [pool.submit(_fetch, day, side) for day, side in jobs]
        for future in as_completed(futures):
            day, side, error, rows = future.result()
            done += 1
            if error:
                errors.append(f"{day.date()} {side} {error}")
            else:
                target = bid if side == "BID" else ask
                day_start = int(day.timestamp())
                for seconds, open_, high, low, close in rows:
                    target[day_start + int(seconds)] = (open_, high, low, close)
            if done % 50 == 0:
                print(f"downloaded {done}/{len(jobs)} files", flush=True)
    print(f"bid minutes {len(bid)} ask minutes {len(ask)} errors {len(errors)}", flush=True)
    stamps = sorted(set(bid) & set(ask))
    m5_time: list[int] = []
    bid_ohlc: list[tuple[float, float, float, float]] = []
    ask_ohlc: list[tuple[float, float, float, float]] = []
    incomplete = 0
    buckets: dict[int, list[int]] = {}
    for stamp in stamps:
        bucket = stamp - (stamp % 300)
        buckets.setdefault(bucket, []).append(stamp)
    for bucket in sorted(buckets):
        minutes = sorted(buckets[bucket])
        expected = [bucket + 60 * i for i in range(5)]
        if minutes != expected:
            incomplete += 1
            continue
        def pack(source: dict[int, tuple[float, float, float, float]]) -> tuple[float, float, float, float]:
            first = source[minutes[0]]
            last = source[minutes[-1]]
            high = max(source[item][1] for item in minutes)
            low = min(source[item][2] for item in minutes)
            return first[0], high, low, last[3]

        bid_ohlc.append(pack(bid))
        ask_ohlc.append(pack(ask))
        m5_time.append(bucket)
    gaps = []
    for prev, nxt in zip(m5_time, m5_time[1:], strict=False):
        delta = nxt - prev
        if delta == 300:
            continue
        start = datetime.fromtimestamp(prev, tz=UTC)
        end = datetime.fromtimestamp(nxt, tz=UTC)
        kind = _gap_kind(start, end)
        gaps.append({"from": start.isoformat(), "to": end.isoformat(), "seconds": delta, "kind": kind})
    unexpected = [gap for gap in gaps if gap["kind"] == "unexpected"]
    meta = {
        "source": "https://datafeed.dukascopy.com/datafeed/XAUUSD",
        "instrument": "XAUUSD",
        "sides": ["BID", "ASK"],
        "native_timeframe": "1 minute",
        "aggregated_timeframe": "5 minutes",
        "price_scale": PRICE_SCALE,
        "start": START.isoformat(),
        "end": END.isoformat(),
        "m5_bars": len(m5_time),
        "incomplete_m5_buckets_dropped": incomplete,
        "download_errors": errors,
        "gaps": gaps,
        "unexpected_gap_count": len(unexpected),
        "prices_are_real_feed": True,
        "synthetic_fill": False,
    }
    np.savez_compressed(
        OUT / "xauusd_m5_bidask.npz",
        time=np.array(m5_time, dtype=np.int64),
        bid=np.array(bid_ohlc, dtype=np.float64),
        ask=np.array(ask_ohlc, dtype=np.float64),
    )
    (OUT / "xauusd_m5_bidask.meta.json").write_text(json.dumps(meta, indent=2))
    print(json.dumps({k: meta[k] for k in ("m5_bars", "incomplete_m5_buckets_dropped", "unexpected_gap_count", "download_errors")}))


def _gap_kind(start: datetime, end: datetime) -> str:
    """Weekend and the Dukascopy daily break are expected. Anything else is a data gap."""

    if start.weekday() == 4 and end.weekday() == 6:
        return "weekend"
    if start.weekday() == 4 and end.weekday() == 0 and (end - start) < timedelta(days=3):
        return "weekend"
    if start.hour == 21 and end.hour == 22 and (end - start) <= timedelta(hours=2):
        return "daily_break"
    if (end - start) <= timedelta(hours=2) and start.hour == 21:
        return "daily_break"
    return "unexpected"


if __name__ == "__main__":
    main()
