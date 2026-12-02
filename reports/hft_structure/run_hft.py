"""Run the 1h/15m structure HFT study (Task R12). Research only: no broker calls, no orders.

Same protocol as R8-R11: rank on the tune window (median of 7 starts), run the top 10 on the
held-out months (7 starts) and the 4 walk-forward folds; pass = beat the default on all four.
Only settings averaging at least 15 trades a month in tune are ranked (the point is more trades).
"""

from __future__ import annotations

import itertools
import json
import statistics
import sys
from datetime import UTC, datetime
from multiprocessing import Pool
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[0] / "ict_study"))
sys.path.insert(0, str(HERE.parents[0] / "ema_grid"))
sys.path.insert(0, str(HERE.parents[0] / "indicator_research"))
import engine  # noqa: E402
import hft  # noqa: E402
import ict  # noqa: E402
import run_ict  # noqa: E402

SIG_GRID = list(itertools.product(("h1_flow", "ht", "both", "none"), ("bos", "hl", "flip", "any"),
                                  ("swing", "1.0", "1.5"), (True, False)))
# 1% risk: at the default's 3.5% almost every busy setting hit the 27% drawdown stop within ~50 trades.
RISK = 0.01
EXITS = ("r1", "r1.5", "r2", "flip", "flip2r")
F: hft.Frames
AVG_R: dict = {}


def outs_for(sc: tuple, ex: str) -> list[ict.Outcome]:
    dirn, trig, stop, block = sc
    sigs = hft.signals(F, dirn=dirn, trig=trig, stop=stop, block=block)
    res = [hft.resolve(F, s, ex, dirn) for s in sigs]
    return sorted((o for o in res if o is not None), key=lambda o: o.fill)


def tune_one(sc: tuple) -> list[tuple]:
    rows = []
    for ex in EXITS:
        outs = outs_for(sc, ex)
        runs = [ict.equity_run(F.m, outs, s, run_ict.TUNE_END, risk=RISK) for s in run_ict.TUNE_STARTS]
        rows.append((sc, ex, statistics.median(r["net"] for r in runs), runs[0]["trades"]))
    return rows


def evaluate(sc: tuple, ex: str, risk: float = RISK) -> dict:
    M = F.m
    outs = outs_for(sc, ex)
    idx = run_ict.idx
    tune = [ict.equity_run(M, outs, s, run_ict.TUNE_END, risk=risk)["net"] for s in run_ict.TUNE_STARTS]
    return {
        "tune_median": statistics.median(tune),
        "held_out": ict.equity_run(M, outs, idx(engine.window("oos")[0]), M.n, risk=risk),
        "held_out_starts": [ict.equity_run(M, outs, idx(engine.window("oos", o)[0]), M.n, risk=risk)["net"]
                            for o in engine.OFFSETS],
        "wf_test": [ict.equity_run(M, outs, idx(f[2]), idx(f[3]), risk=risk)["net"] for f in engine.FOLDS],
        "full": ict.equity_run(M, outs, 0, M.n, risk=risk),
    }


def main() -> None:
    global F
    t, b, a, _ = engine.data("gold")[5]
    run_ict.M = ict.Market(t, b, a)
    run_ict.TUNE_STARTS = [run_ict.idx(engine.window("tune", o)[0]) for o in engine.TUNE_OFFSETS]
    run_ict.TUNE_END = run_ict.idx(engine.window("tune")[1])
    F = hft.Frames(run_ict.M)
    base = run_ict.baseline()
    with Pool(2) as pool:
        rows = [r for chunk in pool.imap_unordered(tune_one, SIG_GRID) for r in chunk]
    rows.sort(key=lambda r: -r[2])
    global AVG_R
    AVG_R = {}
    for sc, ex, *_ in rows:
        o = outs_for(sc, ex)
        AVG_R["|".join(map(str, sc)) + "|" + ex] = round(float(np.mean(
            [(z.exit_price - z.entry) * z.side / z.stop_dist for z in o])), 3) if o else None
    busy = [r for r in rows if r[3] >= 120]
    print("configs", len(rows), "with >=15/month", len(busy), "profitable", sum(r[2] > 0 for r in busy), flush=True)
    top = []
    for sc, ex, *_ in busy[:10]:
        ev = evaluate(sc, ex)
        ev["settings"] = {**dict(zip(("direction_1h", "trigger_15m", "stop", "block_hours"), sc, strict=True)),
                          "exit": ex}
        ev["checks"] = run_ict.passes(ev, base)
        ev["at_3_5pct_risk"] = evaluate(sc, ex, risk=0.035)
        top.append(ev)
        print("top", ev["settings"], ev["tune_median"], ev["held_out"], ev["wf_test"], ev["checks"], flush=True)
    out = {
        "orders_sent": False,
        "finished": datetime.now(UTC).isoformat(),
        "baseline_default": {"tune_median": base["tune_median"], "held_out": base["held_out"]["net_pnl"],
                             "held_out_starts": base["held_out_starts"], "wf_test": base["wf_test"],
                             "full": base["full"]["net_pnl"],
                             "full_trades_per_month": base["full"]["trades_per_month"]},
        "risk_per_trade": RISK,
        "all_trades_avg_r": AVG_R,
        "configs_tried": len(rows),
        "configs_with_15_trades_a_month": len(busy),
        "profitable_in_tune_with_15_a_month": sum(r[2] > 0 for r in busy),
        "tune_median_quantiles_busy": [float(np.percentile([r[2] for r in busy], q)) for q in (10, 50, 90)]
        if busy else [],
        "top10": top,
    }
    (HERE / "hft.json").write_text(json.dumps(out, indent=1, default=str))
    print("done", flush=True)


if __name__ == "__main__":
    main()
