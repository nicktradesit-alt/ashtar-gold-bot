"""Noise check for the 'more trades' variants: same rules, seven different start dates.

Compounding and the 50/40/30/25% target schedule make a single path noisy. A real improvement
should beat the baseline on most start dates, not just the one calendar window. Real Dukascopy
XAUUSD only. No orders, no broker."""
from __future__ import annotations

import dataclasses
import json
import statistics
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import run_more_trades_grid as g  # noqa: E402

from ashtar_bot.historical_backtest import dukascopy_assumption, run_bidask_backtest  # noqa: E402

OUT = Path("/workspace/ashtar/extracted/reports/more_trades_robustness.json")
OFFSETS = (0, 10, 20, 30, 40, 50, 60)
VARIANTS = {
    "baseline": {},
    "near-0.1": {"near_touch_atr": 0.1},
    "near-0.15": {"near_touch_atr": 0.15},
    "near-0.2": {"near_touch_atr": 0.2},
    "near-0.25": {"near_touch_atr": 0.25},
    "ema-E4": {"ema_mode": "E4"},
    "mult-2.0": {"band_mult": 2.0},
    "near-0.1+E4": {"near_touch_atr": 0.1, "ema_mode": "E4"},
    "near-0.15+E4": {"near_touch_atr": 0.15, "ema_mode": "E4"},
    "near-0.2+E4": {"near_touch_atr": 0.2, "ema_mode": "E4"},
    "near-0.25+E4": {"near_touch_atr": 0.25, "ema_mode": "E4"},
    "mult-2.0+E4": {"band_mult": 2.0, "ema_mode": "E4"},
    "near-0.2+mult-2.0+E4": {"near_touch_atr": 0.2, "band_mult": 2.0, "ema_mode": "E4"},
    "same-bar-reentry": {"same_bar_reentry": True},
}


def call(spec: dict) -> dict:
    times, bid, ask = g._PACK["15m"]
    costs = dukascopy_assumption()
    if spec["commission"]:
        costs = dataclasses.replace(costs, commission_per_side_per_lot=3.5)
    start = g.ENTRY_START + timedelta(days=spec["offset"])
    kw = dict(g.BASE_KW)
    kw.update(spec["kw"])
    r = run_bidask_backtest(times, bid, ask, costs=costs, starting_balance=Decimal("2000"),
                            entry_not_before=start, bar_minutes=15, **kw)
    m = g._metrics(r, 2000.0)
    return {"variant": spec["name"], "offset": spec["offset"], "commission": spec["commission"],
            "trades": m["trades"], "net": m["net_pnl"], "dd": m["max_drawdown_pct_of_peak"],
            "halted": m["halted"], "avg_r": m["avg_r"], "total_r": m["total_r"], "pf": m["profit_factor"]}


def main() -> None:
    t0 = time.perf_counter()
    g._init()
    specs = [{"name": n, "kw": kw, "offset": o, "commission": c}
             for n, kw in VARIANTS.items() for o in OFFSETS for c in (False, True)]
    with ProcessPoolExecutor(max_workers=6, initializer=g._init) as pool:
        rows = list(pool.map(call, specs))
    by: dict = {}
    for r in rows:
        by.setdefault(r["variant"], {}).setdefault(r["commission"], {})[r["offset"]] = r
    base = by["baseline"]
    out = []
    for name in VARIANTS:
        v = by[name]
        n7 = [v[True][o]["net"] for o in OFFSETS]
        n0 = [v[False][o]["net"] for o in OFFSETS]
        b7 = [base[True][o]["net"] for o in OFFSETS]
        b0 = [base[False][o]["net"] for o in OFFSETS]
        entry = {
            "variant": name,
            "net_7_by_offset": n7,
            "net_0_by_offset": n0,
            "median_net_7": round(statistics.median(n7), 1),
            "min_net_7": round(min(n7), 1),
            "beats_baseline_net7_count": sum(1 for a, b in zip(n7, b7) if a > b),
            "beats_baseline_net0_count": sum(1 for a, b in zip(n0, b0) if a > b),
            "median_avg_r": round(statistics.median(v[False][o]["avg_r"] for o in OFFSETS), 3),
            "median_total_r": round(statistics.median(v[False][o]["total_r"] for o in OFFSETS), 1),
            "median_trades": statistics.median(v[False][o]["trades"] for o in OFFSETS),
            "max_dd_any_offset": max(v[True][o]["dd"] for o in OFFSETS),
            "halted_any_offset": any(v[True][o]["halted"] or v[False][o]["halted"] for o in OFFSETS),
        }
        out.append(entry)
    OUT.write_text(json.dumps({"offsets_days": OFFSETS, "orders_sent": False, "rows": out,
                               "elapsed_seconds": round(time.perf_counter() - t0, 1)}, indent=2))
    print(f"{'variant':24} {'med$7':>8} {'min$7':>8} {'beat$7':>6} {'beat$0':>6} {'medR':>6} {'medTotR':>8} {'medN':>5} {'maxDD':>6} halt")
    for e in out:
        print(f"{e['variant']:24} {e['median_net_7']:8} {e['min_net_7']:8} {e['beats_baseline_net7_count']:>4}/7 {e['beats_baseline_net0_count']:>4}/7 {e['median_avg_r']:6} {e['median_total_r']:8} {e['median_trades']:5} {e['max_dd_any_offset']:6} {e['halted_any_offset']}")
        print("     $7 by start offset:", e["net_7_by_offset"])


if __name__ == "__main__":
    main()
