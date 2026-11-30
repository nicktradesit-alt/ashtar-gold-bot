"""Cycle 2: calendar-month profit breakdown (by exit month, UTC) of the current default and reference variants
on the real Dukascopy XAUUSD bid/ask backtest (Nov 9 2025 - Nov 8 2026), stop_out accounting, $2,000 start.
Month return % = month P&L / equity at the start of that month. Backtest only; no orders, no broker."""
from __future__ import annotations

import dataclasses
import json
import statistics
import sys
from collections import OrderedDict
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import run_cycle2_grid as c2  # noqa: E402
import run_more_trades_grid as g  # noqa: E402

from ashtar_bot.historical_backtest import dukascopy_assumption, run_bidask_backtest  # noqa: E402

OUT = Path("/workspace/ashtar/extracted/reports/monthly_breakdown.json")
CASES = [
    ("default (near 0.15)", {}),
    ("cycle-1 default (near 0.1)", {"near_touch_atr": 0.1}),
    ("release-all -0/+15min (NOT adopted)", {"_releases": (c2.ALL, 0, 15)}),
]


def monthly(trades: list[dict], start: float) -> list[dict]:
    pnl: OrderedDict[str, float] = OrderedDict()
    cnt: dict[str, int] = {}
    for t in sorted(trades, key=lambda x: x["exit_time"]):
        k = str(t["exit_time"])[:7]
        pnl[k] = pnl.get(k, 0.0) + float(t["pnl"])
        cnt[k] = cnt.get(k, 0) + 1
    rows, eq = [], start
    for k, v in pnl.items():
        rows.append({"month": k, "trades": cnt[k], "pnl": round(v, 2), "start_equity": round(eq, 2),
                     "pct": round(100 * v / eq, 2) if eq > 0 else None})
        eq += v
    return rows


def stats(rows: list[dict], key: str) -> dict:
    full = [r for r in rows if "2025-12" <= r["month"] <= "2026-10"]
    out = {}
    for label, sel in (("full11", full), ("all", rows)):
        vals = [r[key] for r in sel if r[key] is not None]
        out[label] = {"months": len(vals), "median": round(statistics.median(vals), 2),
                      "worst": round(min(vals), 2), "best": round(max(vals), 2),
                      "pct_profitable": round(100 * sum(v > 0 for v in vals) / len(vals), 1)}
    return out


def main() -> None:
    g._init()
    times, bid, ask = g._PACK["15m"]
    res = {}
    for name, kw0 in CASES:
        for com in (False, True):
            kw = dict(kw0)
            if "_releases" in kw:
                _w, b, a = kw.pop("_releases")
                kw.update(release_times=c2.load_release_times(), release_before_minutes=b, release_after_minutes=a)
            costs = dukascopy_assumption()
            if com:
                costs = dataclasses.replace(costs, commission_per_side_per_lot=g.COMMISSION_ROUND_TURN / 2)
            r = run_bidask_backtest(times, bid, ask, costs=costs, starting_balance=Decimal("2000"),
                                    entry_not_before=g.ENTRY_START, bar_minutes=15,
                                    entry_bar_breach="stop_out", **kw)
            rows = monthly(r["trade_list"], 2000.0)
            res[f"{name} | {'$7' if com else 'no commission'}"] = {
                "rows": rows, "usd": stats(rows, "pnl"), "pct": stats(rows, "pct"),
                "total": round(sum(x["pnl"] for x in rows), 2)}
    OUT.write_text(json.dumps(res, indent=1))
    for k, v in res.items():
        print(k, "total", v["total"])
        print("  $ :", v["usd"]["full11"], "| pct:", v["pct"]["full11"])
        print("  ", " ".join(f"{r['month'][2:]}:{r['pnl']:+.0f}" for r in v["rows"]))


if __name__ == "__main__":
    main()
