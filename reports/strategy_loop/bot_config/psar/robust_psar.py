"""Robustness checks on the one passing setting (Parabolic SAR 0.01/0.1, 15m flip exit). Research only.

Neighbouring SAR settings, a one-bar-late exit, higher commission, NAS100 as a second instrument, and a
trade-by-trade count of what the signal exit changes. None of these change the protocol verdict rules.
"""

from __future__ import annotations

import itertools
import json
import statistics
from collections import Counter
from decimal import Decimal
from multiprocessing import Pool
from pathlib import Path

import numpy as np
import run_psar as rp
from run_psar import engine

from ashtar_bot.historical_backtest import run_bidask_backtest

HERE = Path(__file__).resolve().parent


def exit_arrays(instr: str, step: float, cap: float, delay: int) -> tuple[np.ndarray, np.ndarray]:
    _, bid, ask, _ = engine.data(instr)[15]
    mid = (bid + ask) / 2
    d, _ = rp.psar(mid[:, 1], mid[:, 2], mid[:, 3], step, cap)
    before = np.concatenate([[0.0], d[:-1]])
    out = []
    for flip in ((d == -1) & (before == 1), (d == 1) & (before == -1)):
        out.append(np.concatenate([np.zeros(delay, bool), flip[: flip.size - delay]]))
    return out[0], out[1]


def evaluate(job: dict) -> dict:
    instr = job.get("instr", "gold")
    kw = {}
    if job.get("sar"):
        kw["exit_signal"] = exit_arrays(instr, *job["sar"], job.get("delay", 0))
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
    }


def trade_effect(win: str) -> dict:
    """Same window with and without the exit: exit reasons and P&L of trades by shared entry time."""
    t, b, a, _ = engine.data("gold")[15]
    start, end = engine.window(win)
    runs = []
    for sar in (None, (0.01, 0.1)):
        kw = {k: v for k, v in engine.DEFAULT_KW.items() if not k.startswith("_")}
        if sar:
            kw["exit_signal"] = exit_arrays("gold", *sar, 0)
        res = run_bidask_backtest(t, b, a, costs=engine.costs("gold", True), starting_balance=Decimal("2000"),
                                  entry_not_before=start, entry_not_after=end, **{**kw, "bar_minutes": 15})
        runs.append([x for x in res["trade_list"] if isinstance(x, dict)])
    base, new = runs
    key = "reason" if "reason" in new[0] else "exit_reason"
    cut = [x for x in new if x[key] == "signal_exit"]
    by_entry = {str(x["entry_time"]): x for x in base}
    pairs = [(float(x["pnl"]), float(by_entry[str(x["entry_time"])]["pnl"]), str(x["entry_time"]))
             for x in cut if str(x["entry_time"]) in by_entry]
    gains = sorted((n - o for n, o, _ in pairs), reverse=True)
    return {
        "window": win,
        "reasons": dict(Counter(x[key] for x in new)),
        "signal_exits": len(cut),
        "matched": len(pairs),
        "better": sum(g > 0 for g in gains),
        "worse": sum(g < 0 for g in gains),
        "matched_gain": round(sum(gains), 2),
        "gain_without_top3": round(sum(gains[3:]), 2),
    }


def main() -> None:
    near = [(s, c) for s, c in itertools.product((0.005, 0.0075, 0.01, 0.0125, 0.015), (0.08, 0.1, 0.15, 0.2))]
    jobs = [{"name": "default"}]
    jobs += [{"name": "neighbour", "sar": p} for p in near]
    jobs += [{"name": "delay1", "sar": (0.01, 0.1), "delay": 1}]
    for rt in (0.0, 14.0, 30.0):
        jobs += [{"name": f"default rt{rt:g}", "rt": rt}, {"name": f"sar rt{rt:g}", "sar": (0.01, 0.1), "rt": rt}]
    jobs += [{"name": "nas default", "instr": "nas100"}, {"name": "nas sar", "instr": "nas100", "sar": (0.01, 0.1)}]
    with Pool(2) as pool:
        rows = pool.map(evaluate, jobs, chunksize=1)
    base = {(r.get("instr", "gold"), r.get("rt", 7.0)): r for r in rows if "sar" not in r}
    for r in rows:
        ref = base[(r.get("instr", "gold"), r.get("rt", 7.0))]
        r["starts_beat"] = sum(x > y for x, y in zip(r["held_out_starts"], ref["held_out_starts"], strict=True))
        r["folds_beat"] = sum(x > y for x, y in zip(r["folds"], ref["folds"], strict=True))
        r["pass"] = bool(r["tune_median"] > ref["tune_median"] and r["held_out"] > ref["held_out"]
                         and r["starts_beat"] >= 5 and r["folds_beat"] >= 3)
        print(f"{r['name']:16} {str(r.get('sar', '')):14} tune {r['tune_median']:>7.0f} held {r['held_out']:>6.0f} "
              f"starts {r['starts_beat']}/7 folds {r['folds_beat']}/4 {'PASS' if r['pass'] else ''}")
    effects = [trade_effect(w) for w in ("tune", "oos", "full")]
    for e in effects:
        print(e)
    (HERE / "robust.json").write_text(
        json.dumps({"orders_sent": False, "rows": rows, "trade_effect": effects}, indent=1) + "\n")


if __name__ == "__main__":
    main()
