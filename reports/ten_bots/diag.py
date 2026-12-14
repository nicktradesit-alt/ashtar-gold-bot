"""Diagnostics for one bot's trades in one period: where it makes and loses money (in R, risk units)."""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime

import numpy as np


def r_of(o) -> float:
    import harness as h

    return (o.exit_price - o.entry) * o.side / o.stop_dist - h.MKT.comm_rt / (o.stop_dist * h.MKT.units)


def breakdown(D, outs, start: datetime, end: datetime) -> dict:
    s, e = D.idx(start), D.idx(end)
    sel = [o for o in outs if s <= o.fill < e]
    groups: dict[str, dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))
    for o in sel:
        r = r_of(o)
        groups["side"]["buy" if o.side > 0 else "sell"].append(r)
        groups["kind"][getattr(o, "meta", {}).get("kind", "-")].append(r)
        groups["ny_hour"][f"{int(D.M.nyh[o.fill]):02d}"].append(r)
        groups["hold_bars"][("<=4" if o.exit - o.fill <= 4 else "<=16" if o.exit - o.fill <= 16 else ">16")].append(r)
        b = D.M.bias["ht"][o.fill]
        groups["with_ht"]["with" if b == o.side else "against" if b == -o.side else "flat"].append(r)
    out = {"n": len(sel), "avg_r": round(float(np.mean([r_of(o) for o in sel])), 3) if sel else None}
    for g, d in groups.items():
        out[g] = {k: [len(v), round(float(np.mean(v)), 3)] for k, v in sorted(d.items())}
    return out
