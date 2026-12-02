"""Default bot + the structure trend bot side by side (Task R12). Research only, no orders.

Each bot runs on its own $2,000 (default at its 3.5% risk, the structure bot at 1%), and the
two trade lists are merged by exit time. Compared with running the default on $4,000 (its
results doubled). Also the daily correlation of the two bots' results.
"""

from __future__ import annotations

import collections
import json
import sys
from datetime import datetime
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[0] / "ict_study"), str(HERE.parents[0] / "ema_grid"),
                str(HERE.parents[0] / "indicator_research")]
import engine  # noqa: E402
import hft  # noqa: E402
import ict  # noqa: E402

SETTING = ("both", "bos", "1.0", False, "flip")


def hft_events(M: ict.Market, outs: list[ict.Outcome], start: int, end: int, risk: float = 0.01):
    eq, busy, ev = 2000.0, -1, []
    for z in outs:
        if z.fill < start or z.fill >= end or z.fill <= busy:
            continue
        lots = min(np.floor(eq * risk / (z.stop_dist * 100) / 0.01) * 0.01, np.floor(eq * 0.9 / z.entry / 0.01) * 0.01)
        if lots < 0.01:
            continue
        p = (z.exit_price - z.entry) * z.side * lots * 100 - 7 * lots
        eq += p
        busy = z.exit
        ev.append((float(M.t[z.exit]), p))
    return ev


def curve(ev: list[tuple[float, float]]) -> dict:
    ev = sorted(ev)
    eq = np.cumsum([p for _, p in ev])
    peak = np.maximum.accumulate(np.concatenate([[0.0], eq]))[1:]
    return {"net": round(float(eq[-1]), 2), "max_drawdown_usd": round(float((peak - eq).max()), 2), "trades": len(ev)}


def main() -> None:
    t, b, a, _ = engine.data("gold")[5]
    M = ict.Market(t, b, a)
    F = hft.Frames(M)
    dirn, trig, stop, block, ex = SETTING
    sigs = hft.signals(F, dirn=dirn, trig=trig, stop=stop, block=block)
    outs = sorted((o for o in (hft.resolve(F, s, ex, dirn) for s in sigs) if o is not None), key=lambda o: o.fill)
    out: dict[str, object] = {"orders_sent": False, "structure_bot": dict(zip(
        ("direction_1h", "trigger_15m", "stop_atr", "block_hours", "exit"), SETTING, strict=True))}
    wins = {"full": None, "oos": engine.SPLIT}
    wins.update({f"wf{k + 1}test": f[2] for k, f in enumerate(engine.FOLDS)})
    for w, start_dt in wins.items():
        start = 0 if start_dt is None else int(np.searchsorted(M.t, int(start_dt.timestamp())))
        end = M.n
        if w.startswith("wf"):
            end = int(np.searchsorted(M.t, int(engine.FOLDS[int(w[2]) - 1][3].timestamp())))
        rows = engine.run({"window": w, "commission": True, "keep": True})["trade_rows"]
        de = [(datetime.fromisoformat(x["time"]).timestamp(), float(x["pnl"])) for x in rows]
        he = hft_events(M, outs, start, end)
        d1: collections.Counter = collections.Counter()
        d2: collections.Counter = collections.Counter()
        for ts, p in de:
            d1[int(ts // 86400)] += p
        for ts, p in he:
            d2[int(ts // 86400)] += p
        days = sorted(set(d1) | set(d2))
        out[w] = {
            "default_2000": curve(de), "structure_bot_2000": curve(he), "both_4000": curve(de + he),
            "default_4000": curve([(ts, 2 * p) for ts, p in de]),
            "daily_correlation": round(float(np.corrcoef([d1[k] for k in days], [d2[k] for k in days])[0, 1]), 3),
        }
        print(w, out[w], flush=True)
    (HERE / "combine.json").write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
