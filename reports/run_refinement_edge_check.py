"""Size-independent edge check for refinement cycle 1.

At $2,000 the minimum lot (0.01) binds on wide-stop setups and compounding makes single dollar paths
noisy. Here the same variants start with $20,000 (the min lot rarely binds), under both entry-bar
conventions and 7 start dates, and are compared on avg R / total R and on the dollar result.
Real Dukascopy XAUUSD only. No orders, no broker."""
from __future__ import annotations

import dataclasses
import json
import statistics
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from datetime import timedelta
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import run_more_trades_grid as g  # noqa: E402

from ashtar_bot.historical_backtest import dukascopy_assumption, run_bidask_backtest  # noqa: E402

OUT = Path("/workspace/ashtar/extracted/reports/refinement_edge_check.json")
OFFSETS = (0, 10, 20, 30, 40, 50, 60)
BALANCE = 20000
BASE_KW = {"near_touch_atr": 0.1, "release_times": ()}  # cycle-0 default, pinned
CONVENTIONS = ("skip", "stop_out")
VARIANTS = {
    "default(near0.1)": {},
    "near-0.15": {"near_touch_atr": 0.15},
    "near-0.2": {"near_touch_atr": 0.2},
    "near-0.15+partial@0.5": {"near_touch_atr": 0.15, "partial_tp_fraction": 0.5, "partial_tp_at": 0.5},
    "near-0.15+partial@0.5+target-x1.1": {"near_touch_atr": 0.15, "partial_tp_fraction": 0.5, "partial_tp_at": 0.5,
                                          "target_scale": 1.1},
    "near-0.15+target-x1.25": {"near_touch_atr": 0.15, "target_scale": 1.25},
    "partial@0.5": {"partial_tp_fraction": 0.5, "partial_tp_at": 0.5},
    "be-0.6": {"breakeven_at": 0.6},
    "trail-s0.5-a1.0": {"trail_start": 0.5, "trail_atr": 1.0},
    "stop-1.5xATR": {"atr_multiple": 1.5},
    "stop-2.5xATR": {"atr_multiple": 2.5},
    "target-x1.25": {"target_scale": 1.25},
    "volsize-inverse": {"vol_size": "inverse"},
    "old-baseline(near0,E2)": {"near_touch_atr": 0.0, "ema_mode": "E2"},
}


def run_one(spec: dict) -> dict:
    times, bid, ask = g._PACK["15m"]
    costs = dataclasses.replace(dukascopy_assumption(), commission_per_side_per_lot=3.5 if spec["commission"] else 0.0)
    r = run_bidask_backtest(
        times, bid, ask, costs=costs, starting_balance=Decimal(BALANCE),
        entry_not_before=g.ENTRY_START + timedelta(days=spec["offset"]), bar_minutes=15,
        entry_bar_breach=spec["convention"], **{**BASE_KW, **spec["kw"]},
    )
    m = g._metrics(r, float(BALANCE))
    return {"spec": (spec["name"], spec["convention"], spec["offset"], spec["commission"]),
            "trades": m["trades"], "net": m["net_pnl"], "dd": m["max_drawdown_pct_of_peak"], "wr": m["win_rate"],
            "avg_r": m["avg_r"], "total_r": m["total_r"], "halted": m["halted"],
            "entry_stops": sum(1 for t in r["trade_list"] if t["reason"] == "entry_bar_stop"),
            "min_lot_skips": m["skipped_min_lot"]}


def main() -> None:
    t0 = time.perf_counter()
    g._init()
    specs = [{"name": n, "kw": kw, "convention": c, "offset": o, "commission": com}
             for n, kw in VARIANTS.items() for c in CONVENTIONS for o in OFFSETS for com in (False, True)]
    with ProcessPoolExecutor(max_workers=8, initializer=g._init) as pool:
        res = list(pool.map(run_one, specs, chunksize=4))
    by = {r["spec"]: r for r in res}
    rows = []
    for n in VARIANTS:
        for c in CONVENTIONS:
            nets7 = [by[(n, c, o, True)]["net"] for o in OFFSETS]
            nets0 = [by[(n, c, o, False)]["net"] for o in OFFSETS]
            r0 = [by[(n, c, o, False)] for o in OFFSETS]
            rows.append({
                "variant": n, "convention": c, "balance": BALANCE,
                "median_trades": statistics.median(r["trades"] for r in r0),
                "median_wr": round(statistics.median(r["wr"] for r in r0), 3),
                "median_avg_r": round(statistics.median(r["avg_r"] for r in r0), 3),
                "median_total_r": round(statistics.median(r["total_r"] for r in r0), 1),
                "min_total_r": min(r["total_r"] for r in r0),
                "median_net_0": round(statistics.median(nets0), 0), "median_net_7": round(statistics.median(nets7), 0),
                "min_net_7": round(min(nets7), 0), "max_dd_any": max(r["dd"] for r in r0),
                "halted_any": any(r["halted"] for r in r0), "median_entry_stops": statistics.median(r["entry_stops"] for r in r0),
                "net_7_by_offset": nets7, "total_r_by_offset": [r["total_r"] for r in r0],
            })
    OUT.write_text(json.dumps({"orders_sent": False, "balance": BALANCE, "offsets_days": list(OFFSETS),
                               "elapsed_seconds": round(time.perf_counter() - t0, 1), "rows": rows}, indent=1))
    print(len(specs), "runs", round(time.perf_counter() - t0, 1), "s")
    for c in CONVENTIONS:
        print(c)
        for r in sorted([x for x in rows if x["convention"] == c], key=lambda x: -x["median_total_r"]):
            print(f"{r['variant']:38} n {r['median_trades']:5} WR {r['median_wr']:5} avgR {r['median_avg_r']:6} totR med {r['median_total_r']:6} min {r['min_total_r']:6} "
                  f"net0 {r['median_net_0']:8} net7 {r['median_net_7']:8} min7 {r['min_net_7']:8} dd {r['max_dd_any']:5} stops {r['median_entry_stops']}")


if __name__ == "__main__":
    main()
