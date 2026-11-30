"""Refinement cycle 1: near-touch tolerance, exit management (breakeven / trailing / partial TP),
ATR stop multiple, target scale and volatility-scaled sizing, each against the CURRENT engine default
(15m, mult 2.5, near 0.1, E4 on 1h, CT half, 3.5% risk, 27% halt, half-risk on, bias 1h+4h).

Every variant is run under both entry-bar conventions:
  skip      the historical rule (a trade whose entry bar already reaches the stop is not taken - optimistic)
  stop_out  that trade is booked as a loss at the stop (what a live order would have done)
and on 7 start dates (0..60 days after Nov 9 2025), with and without $7/lot, plus the H1/H2 restarts
(split May 10 2026). Real Dukascopy XAUUSD bid/ask only. No orders, no broker.

Usage: run_refinement_grid.py stage1 | stage2
"""
from __future__ import annotations

import dataclasses
import json
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from datetime import timedelta
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import run_more_trades_grid as g  # noqa: E402

from ashtar_bot.historical_backtest import dukascopy_assumption, run_bidask_backtest  # noqa: E402

REPORTS = Path("/workspace/ashtar/extracted/reports")
OFFSETS = (0, 10, 20, 30, 40, 50, 60)
CONVENTIONS = ("skip", "stop_out")
DD_LIMIT = 27.0
# Cycle-0 engine default (near-touch 0.1), pinned so this study reproduces after the default moved to 0.15.
BASE_KW = {"near_touch_atr": 0.1, "release_times": ()}  # release skip pinned off (it became a default after cycle 2)

SINGLES: list[tuple[str, str, dict]] = [
    ("default", "default", {}),
    ("old-baseline(near0,E2)", "reference", {"near_touch_atr": 0.0, "ema_mode": "E2"}),
    ("near-0.0(E4)", "near", {"near_touch_atr": 0.0}),
    ("near-0.15", "near", {"near_touch_atr": 0.15}),
    ("near-0.2", "near", {"near_touch_atr": 0.2}),
    ("near-0.25", "near", {"near_touch_atr": 0.25}),
    ("near-0.3", "near", {"near_touch_atr": 0.3}),
    ("be-0.4", "exit", {"breakeven_at": 0.4}),
    ("be-0.6", "exit", {"breakeven_at": 0.6}),
    ("be-0.8", "exit", {"breakeven_at": 0.8}),
    ("trail-s0.3-a1.0", "exit", {"trail_start": 0.3, "trail_atr": 1.0}),
    ("trail-s0.5-a0.5", "exit", {"trail_start": 0.5, "trail_atr": 0.5}),
    ("trail-s0.5-a1.0", "exit", {"trail_start": 0.5, "trail_atr": 1.0}),
    ("trail-s0.5-a1.5", "exit", {"trail_start": 0.5, "trail_atr": 1.5}),
    ("trail-s0.7-a1.0", "exit", {"trail_start": 0.7, "trail_atr": 1.0}),
    ("partial-50%@0.5", "exit", {"partial_tp_fraction": 0.5, "partial_tp_at": 0.5}),
    ("partial-50%@0.7", "exit", {"partial_tp_fraction": 0.5, "partial_tp_at": 0.7}),
    ("partial-50%@0.5+be", "exit", {"partial_tp_fraction": 0.5, "partial_tp_at": 0.5, "partial_move_breakeven": True}),
    ("partial-50%@0.3+be", "exit", {"partial_tp_fraction": 0.5, "partial_tp_at": 0.3, "partial_move_breakeven": True}),
    ("stop-1.5xATR", "stop", {"atr_multiple": 1.5}),
    ("stop-1.75xATR", "stop", {"atr_multiple": 1.75}),
    ("stop-2.25xATR", "stop", {"atr_multiple": 2.25}),
    ("stop-2.5xATR", "stop", {"atr_multiple": 2.5}),
    ("target-x0.8", "target", {"target_scale": 0.8}),
    ("target-x0.9", "target", {"target_scale": 0.9}),
    ("target-x1.1", "target", {"target_scale": 1.1}),
    ("target-x1.25", "target", {"target_scale": 1.25}),
    ("volsize-inverse", "volsize", {"vol_size": "inverse"}),
    ("volsize-cut_high", "volsize", {"vol_size": "cut_high"}),
    ("volsize-boost_low", "volsize", {"vol_size": "boost_low"}),
]


def run_one(spec: dict) -> dict:
    times, bid, ask = g._PACK["15m"]
    costs = dukascopy_assumption()
    if spec["commission"]:
        costs = dataclasses.replace(costs, commission_per_side_per_lot=g.COMMISSION_ROUND_TURN / 2)
    kw = {**BASE_KW, **spec["kw"]}
    start = g.ENTRY_START + timedelta(days=spec["offset"])
    end = None
    if spec["window"] == "h1":
        end = g.SPLIT
    elif spec["window"] == "h2":
        start = g.SPLIT
    result = run_bidask_backtest(
        times, bid, ask, costs=costs, starting_balance=Decimal("2000"), entry_not_before=start,
        entry_not_after=end, bar_minutes=15, entry_bar_breach=spec["convention"], **kw,
    )
    m = g._metrics(result, 2000.0)
    m.update(
        entry_bar_stops=sum(1 for t in result["trade_list"] if t["reason"] == "entry_bar_stop"),
        skipped_other=int(result["skipped_other"]),
        stop_moved=sum(1 for t in result["trade_list"] if t.get("stop_moved")),
        partials=sum(1 for t in result["trade_list"] if t.get("partial_lots")),
    )
    return {"key": spec["key"], "m": m}


def build_specs(variants: list[tuple[str, str, dict]]) -> list[dict]:
    specs = []
    for name, _grp, kw in variants:
        for conv in CONVENTIONS:
            for off in OFFSETS:
                for com in (False, True):
                    specs.append({"key": (name, conv, "offset", off, com), "kw": kw, "convention": conv,
                                  "window": "full", "offset": off, "commission": com})
            for win in ("h1", "h2"):
                for com in (False, True):
                    specs.append({"key": (name, conv, win, 0, com), "kw": kw, "convention": conv,
                                  "window": win, "offset": 0, "commission": com})
    return specs


def summarise(variants, results) -> list[dict]:
    by = {r["key"]: r["m"] for r in results}
    rows = []
    for name, grp, kw in variants:
        for conv in CONVENTIONS:
            full = by[(name, conv, "offset", 0, False)]
            full7 = by[(name, conv, "offset", 0, True)]
            h1, h2 = by[(name, conv, "h1", 0, False)], by[(name, conv, "h2", 0, False)]
            h1c, h2c = by[(name, conv, "h1", 0, True)], by[(name, conv, "h2", 0, True)]
            offs = {o: (by[(name, conv, "offset", o, False)], by[(name, conv, "offset", o, True)]) for o in OFFSETS}
            rows.append({
                "variant": name, "group": grp, "overrides": kw, "convention": conv,
                "trades_per_month": round(full["trades"] / g.MONTHS, 1),
                "full": full, "full_7": full7, "h1": h1, "h2": h2, "h1_7": h1c, "h2_7": h2c,
                "net_0_by_offset": [offs[o][0]["net_pnl"] for o in OFFSETS],
                "net_7_by_offset": [offs[o][1]["net_pnl"] for o in OFFSETS],
                "dd_by_offset": [offs[o][0]["max_drawdown_pct_of_peak"] for o in OFFSETS],
                "halted_by_offset": [offs[o][0]["halted"] or offs[o][1]["halted"] for o in OFFSETS],
                "trades_by_offset": [offs[o][0]["trades"] for o in OFFSETS],
                "total_r_by_offset": [offs[o][0]["total_r"] for o in OFFSETS],
            })
    base = {r["convention"]: r for r in rows if r["variant"] == "default"}
    for r in rows:
        b = base[r["convention"]]
        wins7 = sum(1 for a, c in zip(r["net_7_by_offset"], b["net_7_by_offset"]) if a > c)
        r["starts_beating_default_net7"] = wins7
        r["max_dd_any_start"] = max(r["dd_by_offset"])
        r["halted_any_start"] = any(r["halted_by_offset"])
        r["median_net_7"] = sorted(r["net_7_by_offset"])[len(OFFSETS) // 2]
        r["min_net_7"] = min(r["net_7_by_offset"])
        r["adoptable"] = bool(
            r["variant"] != "default"
            and r["full_7"]["net_pnl"] > b["full_7"]["net_pnl"]
            and r["full"]["max_drawdown_pct_of_peak"] <= DD_LIMIT
            and r["h2"]["net_pnl"] >= b["h2"]["net_pnl"]
            and r["h2_7"]["net_pnl"] >= b["h2_7"]["net_pnl"]
            and wins7 == len(OFFSETS)
            and r["max_dd_any_start"] <= DD_LIMIT
            and not r["halted_any_start"]
        )
    return rows


def promising(rows: list[dict], convention: str) -> list[dict]:
    b = next(r for r in rows if r["variant"] == "default" and r["convention"] == convention)
    return [
        r for r in rows
        if r["convention"] == convention and r["variant"] not in {"default", "old-baseline(near0,E2)"}
        and r["starts_beating_default_net7"] >= 5 and r["max_dd_any_start"] <= DD_LIMIT and not r["halted_any_start"]
        and r["full_7"]["net_pnl"] > b["full_7"]["net_pnl"]
    ]


STAGE2: list[tuple[str, str, dict]] = [("default", "default", {}), ("near-0.15", "near", {"near_touch_atr": 0.15})]
for _k in (0.15, 0.2):
    _n = {"near_touch_atr": _k}
    STAGE2 += [
        (f"near-{_k}+partial@0.5", "combo", {**_n, "partial_tp_fraction": 0.5, "partial_tp_at": 0.5}),
        (f"near-{_k}+target-x1.1", "combo", {**_n, "target_scale": 1.1}),
        (f"near-{_k}+target-x1.25", "combo", {**_n, "target_scale": 1.25}),
        (f"near-{_k}+partial@0.5+target-x1.1", "combo",
         {**_n, "partial_tp_fraction": 0.5, "partial_tp_at": 0.5, "target_scale": 1.1}),
        (f"near-{_k}+partial@0.5+target-x1.25", "combo",
         {**_n, "partial_tp_fraction": 0.5, "partial_tp_at": 0.5, "target_scale": 1.25}),
        (f"near-{_k}+trail-s0.5-a0.5", "combo", {**_n, "trail_start": 0.5, "trail_atr": 0.5}),
        (f"near-{_k}+ny-skip-800-1000", "combo", {**_n, "ny_open_mode": "skip_800_1000"}),
    ]
STAGE2 += [
    ("ny-skip-800-1000", "ny", {"ny_open_mode": "skip_800_1000"}),
    ("ny-skip-930-1000", "ny", {"ny_open_mode": "skip_930_1000"}),
    ("near-0.2+volsize-boost_low", "combo", {"near_touch_atr": 0.2, "vol_size": "boost_low"}),
]


def stage_variants(stage: str) -> list[tuple[str, str, dict]]:
    return SINGLES if stage == "stage1" else STAGE2


def main() -> None:
    stage = sys.argv[1] if len(sys.argv) > 1 else "stage1"
    variants = stage_variants(stage)
    t0 = time.perf_counter()
    g._init()
    specs = build_specs(variants)
    with ProcessPoolExecutor(max_workers=8, initializer=g._init) as pool:
        results = list(pool.map(run_one, specs, chunksize=4))
    rows = summarise(variants, results)
    out = {
        "orders_sent": False, "broker_connection": False, "data_kind": "real Dukascopy XAUUSD bid/ask",
        "window": "Nov 9 2025 - Nov 8 2026, $2,000 start", "split_at_utc": g.SPLIT.isoformat(),
        "offsets_days": list(OFFSETS), "commission_round_turn": g.COMMISSION_ROUND_TURN,
        "conventions": {"skip": "entry bar already through the stop => trade not taken (optimistic)",
                        "stop_out": "same trade booked as a loss at the stop (realistic)"},
        "adoption_rule": "full-period $7 net > default, DD<=27% (full and every start), H2 (no commission and $7) >= "
                         "default, beats default $7 net on all 7 start dates, never halted",
        "elapsed_seconds": round(time.perf_counter() - t0, 1), "rows": rows,
    }
    (REPORTS / f"refinement_grid_{stage}.json").write_text(json.dumps(out, indent=1))
    print(f"{stage}: {len(variants)} variants x {len(CONVENTIONS)} conventions, {len(specs)} runs, {out['elapsed_seconds']}s")


if __name__ == "__main__":
    main()
