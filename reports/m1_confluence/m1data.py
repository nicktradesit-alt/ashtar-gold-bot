"""Load the cached Dukascopy XAUUSD 1-minute day files (BID + ASK) into bid/ask bar arrays.

Only days that have BOTH sides cached are used; missing days stay missing (nothing is filled).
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


def m1_dir() -> Path:
    env = os.environ.get("ASHTAR_M1_DIR")
    return Path(env) if env else ROOT / "data" / "dukascopy" / "m1_snapshot"


def load() -> tuple[np.ndarray, np.ndarray, np.ndarray, list[str]]:
    d = m1_dir()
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
    times, bid, ask = times[order], bid[order], ask[order]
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
