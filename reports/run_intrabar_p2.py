"""Task P2 (hypothesis H0): M1 intrabar resolution and limit-fill haircut on the reference default.

Backtest only (no broker, no orders). Runs the engine default on real Dukascopy XAUUSD M5 bid/ask aggregated to
15m, Nov 9 2025 - Nov 8 2026, $2,000 start, `entry_bar_breach="stop_out"`, an ASSUMED $7/lot round-turn
commission, over a grid declared here before running it:

    intrabar in ("off", "m1")  x  fill_haircut_ticks in (0, 1, 2)   -> 6 variants (off/0 is the reference)

A 10-tick sensitivity (`GRID_SENSITIVITY`, declared after the main grid) is reported separately.
The tick is read from the price grid of the data (`infer_tick_size`; 0.001 for this feed, price scale 1000).
`intrabar="m1"` uses real Dukascopy 1-minute bid/ask bars; a 15m bar whose minutes are missing or do not
reproduce the bar keeps the 15m rule, and the number of such bars is reported. Every variant is also run from the
7 start dates of Task P1. All numbers are backtests under `ASSUMPTIONS`; none is a forecast.

Usage: .venv/bin/python reports/run_intrabar_p2.py [--m1 PATH] [--out PATH]
"""
from __future__ import annotations

import argparse
import dataclasses
import hashlib
import json
import sys
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))

from run_profit_diagnostics import (  # noqa: E402
    DATA_END,
    DATA_START,
    START_OFFSETS_DAYS,
    load_15m,
    monthly,
    r_multiple,
)

from ashtar_bot.historical_backtest import (  # noqa: E402
    _m1_resolve_entry,
    _M1BarSource,
    _new_m1_stats,
    _Position,
    dukascopy_assumption,
    infer_tick_size,
    run_bidask_backtest,
)

M1_FILE = ROOT / "data" / "dukascopy" / "xauusd_m1_bidask.npz"
OUT = HERE / "intrabar_p2" / "results.json"
BALANCE = Decimal("2000")
BALANCE_LARGE = Decimal("20000")  # to see past the 0.01 minimum lot (plan: R metrics and $20,000 runs are primary)
COMMISSION_ROUND_TURN = 7.0
GRID: tuple[tuple[str, float], ...] = tuple((mode, ticks) for mode in ("off", "m1") for ticks in (0.0, 1.0, 2.0))
REFERENCE = ("off", 0.0)
# Declared after the main grid, once it showed that the data tick is $0.001 (far below the spread): a 10-tick
# ($0.01) haircut as a labelled sensitivity. Not used for the H0 verdict, which the task fixes at 1 tick.
GRID_SENSITIVITY: tuple[tuple[str, float], ...] = (("off", 10.0), ("m1", 10.0))
ASSUMPTIONS = {
    "kind": "backtest, not a forecast or performance claim",
    "data_15m": "Dukascopy XAUUSD M5 bid/ask (data/dukascopy/xauusd_m5_bidask.npz) aggregated to 15m",
    "data_m1": "Dukascopy XAUUSD 1-minute bid/ask; days missing from the file keep the 15m rule (counted)",
    "window": "entries from 2025-11-09 UTC, data to 2026-11-08 UTC",
    "starting_balance_usd": 2000,
    "entry_bar_breach": "stop_out (a limit fill whose own bar reaches the stop is booked as a full loss)",
    "commission": "$7 per lot round turn is an ASSUMPTION ($3.50 per side)",
    "config": "engine defaults at origin/main 4db8bd2: 15m, NWE mult 2.5, near_touch_atr 0.15, E4 on 1h EMAs, "
              "counter-trend half size, 3.5% risk, 27% trailing halt, half-risk on, bias 1h+4h, release skip "
              "-0/+15 min, entry hours 00, 02, 08, 20 UTC blocked",
    "contract": "ASSUMPTION: 100 oz per lot, 0.01 minimum lot, 1:100 leverage (dukascopy_assumption())",
    "r_definition": "net P&L / (stop distance x lots x 100); after spread and the $7/lot commission",
    "ambiguity": "a minute that holds both the stop and the target is booked as the stop; a target in a touch-fill "
                 "minute is not credited; both are counted in ambiguous_minutes",
}


def load_m1(path: Path) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    packed = np.load(path)
    return packed["time"].astype(np.int64), packed["bid"].astype(float), packed["ask"].astype(float)


def run(times: np.ndarray, bid: np.ndarray, ask: np.ndarray, mode: str, ticks: float,
        m1: tuple[np.ndarray, np.ndarray, np.ndarray], start: datetime = DATA_START,
        balance: Decimal = BALANCE) -> dict[str, Any]:
    costs = dataclasses.replace(dukascopy_assumption(), commission_per_side_per_lot=COMMISSION_ROUND_TURN / 2)
    return run_bidask_backtest(times, bid, ask, costs=costs, starting_balance=balance, entry_not_before=start,
                               bar_minutes=15, entry_bar_breach="stop_out", intrabar=mode,
                               m1_bars=m1 if mode == "m1" else None, fill_haircut_ticks=ticks)


def summary(result: dict[str, Any], balance: Decimal = BALANCE) -> dict[str, Any]:
    trades = [t for t in result["trade_list"] if isinstance(t, dict)]
    rs = [r_multiple(t) for t in trades]
    months = (DATA_END - DATA_START).total_seconds() / (86400 * 30.4375)
    reasons: dict[str, dict[str, float]] = {}
    for t, r in zip(trades, rs, strict=True):
        row = reasons.setdefault(str(t["reason"]), {"trades": 0, "total_r": 0.0})
        row["trades"] += 1
        row["total_r"] = round(row["total_r"] + r, 2)
    same_bar = [t for t in trades if int(t["exit_index"]) == int(t["entry_index"])]
    return {
        "trades": len(trades), "trades_per_month": round(len(trades) / months, 1),
        "net_pnl": round(float(result["net_pnl"]), 2),
        "max_dd_pct": round(float(result["max_drawdown_pct_of_peak"]) * 100, 2),
        "win_rate": round(float(result["win_rate"]), 4),
        "avg_r": round(sum(rs) / len(rs), 4) if rs else None, "total_r": round(sum(rs), 2),
        "halted": bool(result["halted"]),
        "entry_bar_stops": sum(t["reason"] == "entry_bar_stop" for t in trades),
        "entry_bar_stops_r": round(sum(r for t, r in zip(trades, rs, strict=True)
                                       if t["reason"] == "entry_bar_stop"), 2),
        "entry_bar_targets": sum(t["reason"] == "target" for t in same_bar),
        "trades_with_ambiguous_minute": sum(t["resolution"] == "m1_ambiguous_minute_stop_first"
                                            or (t["resolution"] == "m1_entry_bar" and bool(t["ambiguous_path"]))
                                            for t in trades),
        "by_exit_reason": dict(sorted(reasons.items())),
        "skipped_min_lot": result["skipped_min_lot"], "ambiguous_bars": result["ambiguous_bars"],
        "intrabar": result["intrabar"],
        "monthly": monthly(trades, float(balance))["full_months_summary"],
    }


def paired_entry_bars(result: dict[str, Any], bid: np.ndarray, ask: np.ndarray, source: _M1BarSource,
                      haircut: float) -> dict[str, Any]:
    """The reference run's own entries, entry bar re-read from minutes (same trades, no path effects).

    For each reference trade whose entry bar has matching minutes: what the 15m rule booked on the entry bar
    (entry_bar_stop or not) against what the minute order says (stop, target or still open after the fill)."""

    trades = [t for t in result["trade_list"] if isinstance(t, dict)]
    table: dict[str, dict[str, Any]] = {}
    no_minutes = 0
    stats = _new_m1_stats()
    for t in trades:
        i = int(t["entry_index"])
        minutes = source.rows(i)
        if minutes is None:
            no_minutes += 1
            continue
        sign = 1.0 if t["side"] == "buy" else -1.0
        entry = float(t["entry"])
        stop = entry - sign * float(t["stop_distance"])
        target = entry + sign * float(t["target_distance"])
        pos = _Position(side=str(t["side"]), lots=float(t["lots"]), ounces=float(t["lots"]) * 100.0, entry=entry,
                        stop=stop, target=target,
                        entry_index=i, entry_time=str(t["entry_time"]), rate=0.0, margin=0.0, commission=0.0,
                        stopped_on_entry=t["reason"] == "entry_bar_stop")
        outcome, ambiguous = _m1_resolve_entry(pos, minutes, float(bid[i, 0]), float(ask[i, 0]), haircut, stats)
        key = f"15m:{'entry_bar_stop' if t['reason'] == 'entry_bar_stop' else 'not_stopped_on_entry_bar'}"
        row = table.setdefault(key, {})
        cell = row.setdefault(f"m1:{outcome}", {"trades": 0, "ambiguous": 0, "r_as_booked_15m": 0.0})
        cell["trades"] += 1
        cell["ambiguous"] += int(ambiguous)
        cell["r_as_booked_15m"] = round(cell["r_as_booked_15m"] + r_multiple(t), 2)
    return {"reference_trades": len(trades), "entry_bars_without_matching_minutes": no_minutes,
            "table": table, "ambiguous_minutes": stats["ambiguous_minutes"]}


def m1_coverage(times: np.ndarray, bid: np.ndarray, ask: np.ndarray, m1: tuple[np.ndarray, np.ndarray, np.ndarray],
                path: Path) -> dict[str, Any]:
    source = _M1BarSource(times, bid, ask, 15, *m1)
    in_window = np.nonzero(times >= int(DATA_START.timestamp()))[0]
    usable = sum(source.rows(int(i)) is not None for i in in_window)
    days = sorted({datetime.fromtimestamp(int(t), tz=UTC).date().isoformat() for t in m1[0]})
    return {"file": str(path.relative_to(ROOT)) if path.is_relative_to(ROOT) else path.name,
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "m1_bars": int(m1[0].shape[0]),
            "calendar_days": len(days), "first_day": days[0], "last_day": days[-1],
            "bars_15m_in_window": int(in_window.shape[0]), "bars_15m_with_matching_minutes": int(usable),
            "share_matching": round(usable / max(1, in_window.shape[0]), 4)}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--m1", type=Path, default=M1_FILE, help="1-minute bid/ask npz (time, bid, ask)")
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args()
    times, bid, ask = load_15m()
    m1 = load_m1(args.m1)
    tick = infer_tick_size(bid, ask)
    out: dict[str, Any] = {"task": "P2", "hypothesis": "H0", "assumptions": ASSUMPTIONS, "orders_sent": False,
                           "grid": [{"intrabar": m, "fill_haircut_ticks": t} for m, t in GRID],
                           "grid_sensitivity": [{"intrabar": m, "fill_haircut_ticks": t} for m, t in GRID_SENSITIVITY],
                           "variants_tried": len(GRID) + len(GRID_SENSITIVITY), "tick_size_from_data": tick,
                           "m1_coverage": m1_coverage(times, bid, ask, m1, args.m1.resolve()), "variants": {}}
    print("coverage", out["m1_coverage"], "tick", tick, flush=True)
    source = _M1BarSource(times, bid, ask, 15, *m1)
    reference = run(times, bid, ask, REFERENCE[0], REFERENCE[1], m1)
    out["paired_reference_entry_bars"] = {
        f"haircut={int(t)}": paired_entry_bars(reference, bid, ask, source, t * tick) for t in (0.0, 1.0, 2.0)}
    print("paired", json.dumps(out["paired_reference_entry_bars"]["haircut=0"]), flush=True)
    for mode, ticks in GRID + GRID_SENSITIVITY:
        name = f"intrabar={mode},haircut={int(ticks)}"
        head = summary(run(times, bid, ask, mode, ticks, m1))
        starts = []
        for days in START_OFFSETS_DAYS:
            s = summary(run(times, bid, ask, mode, ticks, m1, DATA_START + timedelta(days=days)))
            starts.append({"start_offset_days": days, **{k: s[k] for k in ("trades", "net_pnl", "max_dd_pct",
                                                                         "avg_r", "total_r", "halted")}})
        large = summary(run(times, bid, ask, mode, ticks, m1, balance=BALANCE_LARGE), BALANCE_LARGE)
        out["variants"][name] = {"intrabar": mode, "fill_haircut_ticks": ticks, "headline": head,
                                 "start_dates": starts,
                                 "headline_20000": {k: large[k] for k in (
                                     "trades", "trades_per_month", "net_pnl", "max_dd_pct", "win_rate", "avg_r",
                                     "total_r", "halted", "entry_bar_stops", "entry_bar_targets", "skipped_min_lot",
                                     "monthly")}}
        print(name, {k: head[k] for k in ("trades", "trades_per_month", "avg_r", "total_r", "net_pnl", "max_dd_pct",
                                          "entry_bar_stops", "entry_bar_targets", "monthly")},
              "| $20k", {k: large[k] for k in ("trades", "avg_r", "total_r", "net_pnl", "max_dd_pct",
                                               "entry_bar_stops")}, flush=True)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(out, indent=1, default=str) + "\n")
    print("wrote", args.out)


if __name__ == "__main__":
    main()
