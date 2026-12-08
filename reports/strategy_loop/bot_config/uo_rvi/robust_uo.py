"""Robustness checks on the one passing setting (15m Ultimate Oscillator 7/14/28, exit level 70). Research only.

Neighbouring lengths and levels, the exit read 1 or 2 bars late, other commissions, 40 time-shifted copies of the same
exit flags, NAS100 as a second instrument, the full year, and what the signal exit changes trade by trade. Run after
the grid; none of this is used to pick another setting or to change the pass rule.
"""

from __future__ import annotations

import itertools
import json
import statistics
from decimal import Decimal
from multiprocessing import Pool
from pathlib import Path

import numpy as np
import run_uo_rvi as u
from run_uo_rvi import engine

from ashtar_bot.historical_backtest import run_bidask_backtest

HERE = Path(__file__).resolve().parent
PASSED = (7, 70)  # (short length, buy exit level); middle and long lengths are 2x and 4x the short one
NEAR = list(itertools.product((5, 6, 7, 8, 10), (66, 68, 70, 72, 74)))
SHIFTS = [137 * k for k in range(1, 41)]


def uo(ohlc: np.ndarray, short: int) -> np.ndarray:
    h, low, c = ohlc[:, 1], ohlc[:, 2], ohlc[:, 3]
    pc = np.r_[c[0], c[:-1]]
    bp = c - np.minimum(low, pc)
    tr = np.maximum(h, pc) - np.minimum(low, pc)
    total = np.zeros(len(c))
    for n, weight in ((short, 4.0), (2 * short, 2.0), (4 * short, 1.0)):
        num, den = u.roll_sum(bp, n), u.roll_sum(tr, n)
        total += weight * np.divide(num, den, out=np.where(np.isnan(den), np.nan, 0.5), where=den > 0)
    return 100.0 * total / 7.0


def exit_arrays(instr: str, spec: tuple, delay: int = 0, shift: int = 0) -> tuple[np.ndarray, np.ndarray]:
    """(close buys, close sells); sells mirror buys at 100 - level."""
    short, level = spec
    _, bid, ask, _ = engine.data(instr)[15]
    v = uo((bid[:, :4] + ask[:, :4]) / 2, short)
    prev = np.r_[np.nan, v[:-1]]
    out = []
    for flip in ((v < level) & (prev >= level), (v > 100 - level) & (prev <= 100 - level)):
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


def trade_effect(win: str) -> dict:
    """Trades closed by the signal, compared with the default's trade opened at the same time."""
    engine.COMMISSION_RT = 7.0
    t, b, a, _ = engine.data("gold")[15]
    start, end = engine.window(win)
    runs = []
    for sp in (None, PASSED):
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
        "window": win,
        "trades": len(new),
        "signal_exits": len(cut),
        "matched": len(gains),
        "better": sum(g > 0 for g in gains),
        "worse": sum(g < 0 for g in gains),
        "matched_gain": round(sum(gains), 2),
        "gain_without_top3": round(sum(gains[3:]), 2),
        "exit_entry_times": [str(x["entry_time"]) for x in cut],
        "top3": [round(g, 2) for g in gains[:3]],
    }


def main() -> None:
    jobs: list[dict] = [{"name": "default"}]
    jobs += [{"name": "neighbour", "spec": p} for p in NEAR]
    jobs += [{"name": f"delay{k}", "spec": PASSED, "delay": k} for k in (1, 2)]
    jobs += [{"name": "shift", "spec": PASSED, "shift": s} for s in SHIFTS]
    jobs += [{"name": f"rt{rt:g}", "spec": PASSED, "rt": rt} for rt in (0.0, 14.0, 30.0)]
    jobs += [{"name": "nas", "spec": PASSED, "instr": "nas100"}]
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
    near = [r for r in rows if r["name"] == "neighbour"]
    shift = [r for r in rows if r["name"] == "shift"]
    real = next(r for r in near if tuple(r["spec"]) == PASSED)
    summary = {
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
    for r in [real, *(x for x in rows if x["name"] not in ("neighbour", "shift"))]:
        ref = base[(r.get("instr", "gold"), r.get("rt", 7.0))]
        print(f"{r['name']:12} tune {r['tune_median']:>7.0f} ({ref['tune_median']:.0f}) held "
              f"{r['held_out']:>6.0f} ({ref['held_out']:.0f}) starts {r['starts_beat']}/7 folds "
              f"{r['folds_beat']}/4 full {r['full']:.0f} ({ref['full']:.0f}) {'PASS' if r['pass'] else ''}")
    print(summary)
    effects = [trade_effect(w) for w in ("tune", "oos", "full")]
    for e in effects:
        print(e)
    (HERE / "robust.json").write_text(
        json.dumps({"orders_sent": False, "summary": summary, "rows": rows, "trade_effect": effects}, indent=1) + "\n")


if __name__ == "__main__":
    main()
