"""Robustness checks on the two passing settings (15m UT Bot 10/2 and Range Filter 50/2 flip exits). Research only.

Neighbouring settings, exits read 1 or 2 bars late, other commissions, 40 time-shifted copies of the same exit
flags, NAS100 as a second instrument, the full year, and a count of what the signal exit changes trade by trade.
Run after the grid; none of this is used to pick another setting or to change the pass rule.
"""

from __future__ import annotations

import itertools
import json
import statistics
from decimal import Decimal
from multiprocessing import Pool
from pathlib import Path

import numpy as np
import run_utrf as u
from run_utrf import engine

from ashtar_bot.historical_backtest import run_bidask_backtest

HERE = Path(__file__).resolve().parent
PASSED = (("ut", 10, 2.0), ("rf", 50, 2.0))
NEAR = {
    "ut": [("ut", n, k) for n, k in itertools.product((7, 10, 14, 20), (1.5, 1.75, 2.0, 2.25, 2.5))],
    "rf": [("rf", n, k) for n, k in itertools.product((30, 40, 50, 60, 75), (1.5, 1.75, 2.0, 2.25, 2.5))],
}
SHIFTS = [137 * k for k in range(1, 41)]


def exit_arrays(instr: str, spec: tuple, delay: int = 0, shift: int = 0) -> tuple[np.ndarray, np.ndarray]:
    _, bid, ask, _ = engine.data(instr)[15]
    x = u.indicator(spec, (bid[:, :4] + ask[:, :4]) / 2)
    out = []
    for flip in u.exit_flags(x):
        if shift:
            flip = np.roll(flip, shift)
        if delay:
            flip = np.r_[np.zeros(delay, bool), flip[:-delay]]
        out.append(flip)
    return out[0], out[1]


def evaluate(job: dict) -> dict:
    instr = job.get("instr", "gold")
    kw = {}
    if job.get("spec"):
        kw["exit_signal"] = exit_arrays(instr, job["spec"], job.get("delay", 0), job.get("shift", 0))
    rt = job.get("rt", 7.0)
    engine.COMMISSION_RT = rt

    def run(win: str, offset: int = 0) -> float:
        spec = {"instr": instr, "window": win, "offset": offset, "commission": rt > 0, "kw": kw}
        return engine.run(spec)["net_pnl"]

    return {
        **job,
        "tune_median": statistics.median(run("tune", o) for o in engine.TUNE_OFFSETS),
        "held_out": run("oos"),
        "held_out_starts": [run("oos", o) for o in engine.OFFSETS],
        "folds": [run(f"wf{i}test") for i in (1, 2, 3, 4)],
        "full": run("full"),
    }


def trade_effect(spec: tuple, win: str) -> dict:
    """Trades closed by the signal, compared with the default's trade opened at the same time."""
    engine.COMMISSION_RT = 7.0
    t, b, a, _ = engine.data("gold")[15]
    start, end = engine.window(win)
    runs = []
    for sp in (None, spec):
        kw = {k: v for k, v in engine.DEFAULT_KW.items() if not k.startswith("_")}
        if sp:
            kw["exit_signal"] = exit_arrays("gold", sp)
        res = run_bidask_backtest(t, b, a, costs=engine.costs("gold", True), starting_balance=Decimal("2000"),
                                  entry_not_before=start, entry_not_after=end, **{**kw, "bar_minutes": 15})
        runs.append([x for x in res["trade_list"] if isinstance(x, dict)])
    base, new = runs
    cut = [x for x in new if x["reason"] == "signal_exit"]
    by_entry = {str(x["entry_time"]): x for x in base}
    gains = sorted((float(x["pnl"]) - float(by_entry[str(x["entry_time"])]["pnl"])
                    for x in cut if str(x["entry_time"]) in by_entry), reverse=True)
    return {
        "spec": spec,
        "window": win,
        "trades": len(new),
        "signal_exits": len(cut),
        "matched": len(gains),
        "better": sum(g > 0 for g in gains),
        "worse": sum(g < 0 for g in gains),
        "matched_gain": round(sum(gains), 2),
        "gain_without_top3": round(sum(gains[3:]), 2),
    }


def main() -> None:
    jobs = [{"name": "default"}]
    for sp in PASSED:
        jobs += [{"name": "neighbour", "spec": p, "of": sp[0]} for p in NEAR[sp[0]]]
        jobs += [{"name": f"delay{k}", "spec": sp, "of": sp[0], "delay": k} for k in (1, 2)]
        jobs += [{"name": "shift", "spec": sp, "of": sp[0], "shift": s} for s in SHIFTS]
        jobs += [{"name": f"rt{rt:g}", "spec": sp, "of": sp[0], "rt": rt} for rt in (0.0, 14.0, 30.0)]
        jobs += [{"name": "nas", "spec": sp, "of": sp[0], "instr": "nas100"}]
    jobs += [{"name": f"default rt{rt:g}", "rt": rt} for rt in (0.0, 14.0, 30.0)]
    jobs += [{"name": "nas default", "instr": "nas100"}]
    with Pool(2) as pool:
        rows = pool.map(evaluate, jobs, chunksize=1)
    base = {(r.get("instr", "gold"), r.get("rt", 7.0)): r for r in rows if "spec" not in r}
    for r in rows:
        ref = base[(r.get("instr", "gold"), r.get("rt", 7.0))]
        r["starts_beat"] = sum(x > y for x, y in zip(r["held_out_starts"], ref["held_out_starts"], strict=True))
        r["folds_beat"] = sum(x > y for x, y in zip(r["folds"], ref["folds"], strict=True))
        r["d_tune"] = round(r["tune_median"] - ref["tune_median"], 2)
        r["d_held"] = round(r["held_out"] - ref["held_out"], 2)
        r["pass"] = bool(r["d_tune"] > 0 and r["d_held"] > 0 and r["starts_beat"] >= 5 and r["folds_beat"] >= 3)
    summary = {}
    for sp in PASSED:
        mine = [r for r in rows if r.get("of") == sp[0]]
        near = [r for r in mine if r["name"] == "neighbour"]
        shift = [r for r in mine if r["name"] == "shift"]
        real = next(r for r in near if tuple(r["spec"]) == sp)
        summary[sp[0]] = {
            "neighbours": len(near),
            "neighbours_pass": sum(r["pass"] for r in near),
            "neighbours_pass_specs": [r["spec"] for r in near if r["pass"]],
            "neighbours_beat_tune_and_held": sum(r["d_tune"] > 0 and r["d_held"] > 0 for r in near),
            "neighbour_d_held_range": [min(r["d_held"] for r in near), max(r["d_held"] for r in near)],
            "neighbour_d_tune_range": [min(r["d_tune"] for r in near), max(r["d_tune"] for r in near)],
            "shifted_pass": sum(r["pass"] for r in shift),
            "shifted_ge_tune": sum(r["tune_median"] >= real["tune_median"] for r in shift),
            "shifted_ge_held": sum(r["held_out"] >= real["held_out"] for r in shift),
            "shifted_ge_both": sum(r["tune_median"] >= real["tune_median"] and r["held_out"] >= real["held_out"]
                                   for r in shift),
        }
        for r in [real, *(x for x in mine if x["name"] not in ("neighbour", "shift"))]:
            ref = base[(r.get("instr", "gold"), r.get("rt", 7.0))]
            print(f"{sp[0]} {r['name']:10} tune {r['tune_median']:>7.0f} ({ref['tune_median']:.0f}) held "
                  f"{r['held_out']:>6.0f} ({ref['held_out']:.0f}) starts {r['starts_beat']}/7 folds "
                  f"{r['folds_beat']}/4 full {r['full']:.0f} ({ref['full']:.0f}) {'PASS' if r['pass'] else ''}")
        print(sp[0], summary[sp[0]])
    effects = [trade_effect(sp, w) for sp in PASSED for w in ("tune", "oos", "full")]
    for e in effects:
        print(e)
    (HERE / "robust.json").write_text(
        json.dumps({"orders_sent": False, "summary": summary, "rows": rows, "trade_effect": effects}, indent=1) + "\n")


if __name__ == "__main__":
    main()
