"""Load Dukascopy XAUUSD 1-minute bid/ask bars.

Default source: the committed file data/dukascopy/xauusd_m1_bidask.npz (Task D2). Setting
ASHTAR_M1_DIR instead reads a folder of per-day *_BID.npz / *_ASK.npz cache files (the partial
snapshot used for the first run of this study). Only days that have BOTH sides are used;
missing days stay missing (nothing is filled).
Bars outside the gold session and repeated flat quotes are dropped with the same rule the M5
research uses (`_tradable`). A covered day = a weekday with at least MIN_BARS tradable bars.
"""

from __future__ import annotations

import os
import sys
from datetime import UTC, datetime
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "reports"))
from run_explorer_grid import _tradable  # noqa: E402

MIN_BARS = 600


M1_FILE = ROOT / "data" / "dukascopy" / "xauusd_m1_bidask.npz"


def _load_file(path: Path) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    z = np.load(path)
    return z["time"].astype(np.int64), z["bid"].astype(float), z["ask"].astype(float)


def load() -> tuple[np.ndarray, np.ndarray, np.ndarray, list[str]]:
    env = os.environ.get("ASHTAR_M1_DIR")
    if env:
        times, bid, ask = _load_days(Path(env))
    else:
        times, bid, ask = _load_file(M1_FILE)
    return _finish(times, bid, ask)


def _load_days(d: Path) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    days = sorted({p.name[:10] for p in d.glob("*_BID.npz")} & {p.name[:10] for p in d.glob("*_ASK.npz")})
    ts, bs, as_ = [], [], []
    for day in days:
        b = np.load(d / f"{day}_BID.npz")
        a = np.load(d / f"{day}_ASK.npz")
        base = int(datetime.fromisoformat(day).replace(tzinfo=UTC).timestamp())
        sb = dict(zip(b["seconds"].tolist(), range(len(b["seconds"])), strict=True))
        common = [s for s in a["seconds"].tolist() if s in sb]
        ia = {s: i for i, s in enumerate(a["seconds"].tolist())}
        if not common:
            continue
        ts.append(np.array([base + s for s in common], dtype=np.int64))
        bs.append(b["ohlc"][[sb[s] for s in common]])
        as_.append(a["ohlc"][[ia[s] for s in common]])
    times = np.concatenate(ts)
    bid = np.concatenate(bs)
    ask = np.concatenate(as_)
    order = np.argsort(times, kind="stable")
    return times[order], bid[order], ask[order]


def _finish(
    times: np.ndarray, bid: np.ndarray, ask: np.ndarray
) -> tuple[np.ndarray, np.ndarray, np.ndarray, list[str]]:
    ok = np.isfinite(bid).all(axis=1) & np.isfinite(ask).all(axis=1) & (ask[:, 3] >= bid[:, 3] - 1e-9)
    times, bid, ask, _ = _tradable(times[ok], bid[ok], ask[ok])
    day_of = times // 86400
    keys, counts = np.unique(day_of, return_counts=True)
    covered = [
        datetime.fromtimestamp(int(k) * 86400, tz=UTC).date().isoformat()
        for k, c in zip(keys, counts, strict=True)
        if c >= MIN_BARS and datetime.fromtimestamp(int(k) * 86400, tz=UTC).weekday() < 5
    ]
    return times, bid, ask, covered


if __name__ == "__main__":
    t, b, a, cov = load()
    print(len(t), "bars;", len(cov), "covered weekdays", cov[0], "->", cov[-1])
