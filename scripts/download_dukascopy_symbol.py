"""Download Dukascopy bid and ask minutes for any symbol and aggregate to complete M5 bars.

Default: the Nasdaq 100 index CFD (Dukascopy symbol USATECHIDXUSD) for the same year as the gold file.

    .venv/bin/python scripts/download_dukascopy_symbol.py
    .venv/bin/python scripts/download_dukascopy_symbol.py --symbol USATECHIDXUSD --name nas100 \
        --start 2025-11-09 --end 2026-11-08 --expect 5000 40000

The price scale (raw integer divisor) is detected from the expected price range and recorded in the
meta file; the download refuses to save if no single scale fits. Missing minutes are not filled.
Writes data/dukascopy/<name>_m5_bidask.npz and .meta.json.
"""

from __future__ import annotations

import argparse
import json
import time
import lzma
import struct
import sys
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import UTC, datetime, timedelta
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from ashtar_bot.market_research import pick_price_scale  # noqa: E402

FEED = "https://datafeed.dukascopy.com/datafeed"
RECORD = struct.Struct(">IIIIIf")
OUT = Path("data/dukascopy")
UA = {"User-Agent": "ashtar-research/0.1"}

Raw = list[tuple[int, int, int, int, int]]


def fetch(symbol: str, day: datetime, side: str, attempts: int = 1,
          cache: Path | None = None) -> tuple[datetime, str, str | None, Raw]:
    """One day of one side. Retries with growing waits; a finished day is cached (even an empty one)."""
    path = cache / f"{day.date()}_{side}.npy" if cache else None
    if path is not None and path.exists():
        arr = np.load(path)
        return day, side, None, [tuple(int(v) for v in r) for r in arr]  # type: ignore[misc]
    url = f"{FEED}/{symbol}/{day.year}/{day.month - 1:02d}/{day.day:02d}/{side}_candles_min_1.bi5"
    raw = b""
    last = ""
    wait = 3.0
    for attempt in range(attempts):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=40) as response:
                raw = response.read()
            last = ""
            break
        except Exception as exc:  # noqa: BLE001 - record the failure, never invent bars
            last = str(exc)
            if attempt + 1 < attempts:
                time.sleep(wait)
                wait = min(wait * 2, 60.0)
    if last:
        return day, side, last, []
    if not raw:
        return day, side, None, []
    try:
        blob = lzma.decompress(raw)
    except lzma.LZMAError as exc:
        return day, side, f"lzma:{exc}", []
    rows: Raw = []
    for offset in range(0, len(blob) - len(blob) % RECORD.size, RECORD.size):
        seconds, open_, close, low, high, _volume = RECORD.unpack_from(blob, offset)
        rows.append((int(seconds), open_, high, low, close))
    if path is not None:
        np.save(path, np.array(rows, dtype=np.int64).reshape(-1, 5))
    return day, side, None, rows


def aggregate(minutes: dict[int, tuple[float, float, float, float]], stamps: list[int]) -> tuple[list[int], list, int]:
    buckets: dict[int, list[int]] = {}
    for stamp in stamps:
        buckets.setdefault(stamp - stamp % 300, []).append(stamp)
    times: list[int] = []
    ohlc: list[tuple[float, float, float, float]] = []
    incomplete = 0
    for bucket in sorted(buckets):
        group = sorted(buckets[bucket])
        if group != [bucket + 60 * i for i in range(5)]:
            incomplete += 1
            continue
        times.append(bucket)
        ohlc.append((
            minutes[group[0]][0],
            max(minutes[m][1] for m in group),
            min(minutes[m][2] for m in group),
            minutes[group[-1]][3],
        ))
    return times, ohlc, incomplete


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--symbol", default="USATECHIDXUSD")
    parser.add_argument("--name", default="nas100")
    parser.add_argument("--start", default="2025-11-09")
    parser.add_argument("--end", default="2026-11-08")
    parser.add_argument("--expect", nargs=2, type=float, default=(5000.0, 40000.0), metavar=("LOW", "HIGH"))
    parser.add_argument("--workers", type=int, default=12)
    parser.add_argument("--attempts", type=int, default=1)
    parser.add_argument("--cache", action="store_true", help="keep finished days in data/dukascopy/<name>_days")
    args = parser.parse_args()
    cache = OUT / f"{args.name}_days" if args.cache else None
    if cache is not None:
        cache.mkdir(parents=True, exist_ok=True)
    start = datetime.fromisoformat(args.start).replace(tzinfo=UTC)
    end = datetime.fromisoformat(args.end).replace(tzinfo=UTC)
    days = [start + timedelta(days=i) for i in range((end - start).days + 1)]
    raw: dict[str, dict[int, tuple[int, int, int, int]]] = {"BID": {}, "ASK": {}}
    errors: list[str] = []
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = [pool.submit(fetch, args.symbol, day, side, args.attempts, cache) for day in days for side in ("BID", "ASK")]
        for done, future in enumerate(as_completed(futures), 1):
            day, side, error, rows = future.result()
            if error:
                errors.append(f"{day.date()} {side} {error}")
            day_start = int(day.timestamp())
            for seconds, o, h, low, c in rows:
                raw[side][day_start + seconds] = (o, h, low, c)
            if done % 50 == 0:
                print(f"downloaded {done}/{len(futures)} files", flush=True)
    stamps = sorted(set(raw["BID"]) & set(raw["ASK"]))
    if not stamps:
        raise SystemExit(f"No minutes downloaded for {args.symbol}. First errors: {errors[:3]}")
    scale = pick_price_scale([raw["BID"][s][3] for s in stamps], *args.expect)
    if scale is None:
        raise SystemExit(f"No single price scale puts {args.symbol} inside {args.expect}; nothing saved.")
    scaled = {
        side: {s: tuple(v / scale for v in raw[side][s]) for s in stamps} for side in ("BID", "ASK")
    }
    times, bid, incomplete = aggregate(scaled["BID"], stamps)  # type: ignore[arg-type]
    ask_times, ask, _ = aggregate(scaled["ASK"], stamps)  # type: ignore[arg-type]
    if times != ask_times:
        raise SystemExit("bid and ask M5 buckets differ; nothing saved")
    OUT.mkdir(parents=True, exist_ok=True)
    meta = {
        "source": f"{FEED}/{args.symbol}",
        "instrument": args.symbol,
        "name": args.name,
        "sides": ["BID", "ASK"],
        "aggregated_timeframe": "5 minutes",
        "price_scale": scale,
        "start": start.isoformat(),
        "end": end.isoformat(),
        "m5_bars": len(times),
        "incomplete_m5_buckets_dropped": incomplete,
        "download_errors": errors,
        "prices_are_real_feed": True,
        "synthetic_fill": False,
    }
    np.savez_compressed(
        OUT / f"{args.name}_m5_bidask.npz",
        time=np.array(times, dtype=np.int64),
        bid=np.array(bid, dtype=np.float64),
        ask=np.array(ask, dtype=np.float64),
    )
    (OUT / f"{args.name}_m5_bidask.meta.json").write_text(json.dumps(meta, indent=2))
    print(json.dumps({k: meta[k] for k in ("instrument", "price_scale", "m5_bars", "incomplete_m5_buckets_dropped")}))
    print(f"download errors: {len(errors)}")


if __name__ == "__main__":
    main()
