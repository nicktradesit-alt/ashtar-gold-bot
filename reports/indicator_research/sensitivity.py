"""Sensitivity of the in-sample hour block (UTC 0, 2, 8, 20): drop one hour at a time and try
neighbours. Reported only; nothing here was used to choose a candidate. Backtest only, no broker."""
from __future__ import annotations

import json
import statistics
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common  # noqa: E402
import run_research as rr  # noqa: E402

VARIANTS = {
    "none (baseline)": [],
    "0,2,8,20 (IS choice)": [0, 2, 8, 20],
    "2,8,20": [2, 8, 20], "0,8,20": [0, 8, 20], "0,2,20": [0, 2, 20], "0,2,8": [0, 2, 8],
    "0,1,2,8,20": [0, 1, 2, 8, 20], "23,0,2,8,20": [23, 0, 2, 8, 20], "0,2,8,18,20": [0, 2, 8, 18, 20],
    "0,2,8,9,20,21": [0, 2, 8, 9, 20, 21],
}


def job(args):
    name, hours, win, offset = args
    cand = {"id": name, "kw": {}, "gates": [("block_hours", {"hours": hours})] if hours else [], "exit": None, "stop": None}
    row = common.run(rr.kwargs_for(cand), win, True, offset)
    row["id"] = name
    return row


def main() -> None:
    jobs = [(n, h, w, o) for n, h in VARIANTS.items() for w in ("is", "oos") for o in (0,)]
    jobs += [(n, h, "oos", o) for n, h in VARIANTS.items() for o in common.OOS_OFFSETS if o]
    jobs += [(n, h, "full", 0) for n, h in VARIANTS.items()]
    with ProcessPoolExecutor(4, initializer=rr._init) as pool:
        rows = list(pool.map(job, jobs))
    out = {}
    for n in VARIANTS:
        mine = [r for r in rows if r["id"] == n]
        oos = [r for r in mine if r["window"] == "oos"]
        out[n] = {
            "is": next(r for r in mine if r["window"] == "is"),
            "oos": next(r for r in oos if r["offset"] == 0),
            "full": next(r for r in mine if r["window"] == "full"),
            "oos_starts_median": round(statistics.median(r["net_pnl"] for r in oos), 2),
        }
    (common.HERE / "sensitivity.json").write_text(json.dumps(out, indent=1))
    for n, v in out.items():
        print(f"{n:24} IS {v['is']['net_pnl']:8.2f} OOS {v['oos']['net_pnl']:8.2f} OOSmed {v['oos_starts_median']:8.2f} "
              f"full {v['full']['net_pnl']:8.2f} dd {v['full']['max_dd_pct']:5.2f} tpm {v['full']['trades_per_month']}")


if __name__ == "__main__":
    main()
