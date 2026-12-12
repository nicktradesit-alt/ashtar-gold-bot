"""Run the five-strategy study (Task R19). Research only, no orders.

Protocol as R8-R18: Nov 9 2025 - Jul 9 2026 tune (median of 7 starts), Jul 9 - Nov 8 2026 held-out
(7 starts), 4 walk-forward folds, $2,000 start, $7/lot round trip, Dukascopy bid/ask 15m.
Risk is 3.5% per trade (owner: at least 3%), the same as the default bot, so the comparison is
like for like. Risk is never cut in drawdown. Each strategy: small grid, ranked by tune median among
settings that trade often enough, top 3 judged on held-out + folds against the default.
"""

from __future__ import annotations

import itertools
import json
import statistics
import sys
import time
from dataclasses import asdict
from datetime import UTC, datetime
from multiprocessing import Pool
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[0] / "ict_study"), str(HERE.parents[0] / "ema_grid"),
                str(HERE.parents[0] / "indicator_research")]
import engine  # noqa: E402
import five  # noqa: E402
import ict  # noqa: E402
import run_ict  # noqa: E402

RISK = 0.035
G: dict = {}

GRIDS = {
    "level": ([five.LevelCfg(*v) for v in itertools.product(
        (2, 3, 4), (0.25, 0.5), (3, 7), ("reclaim", "mss"), (4,), (0.3,), ("r2", "r3", "opp"), ("none", "ht"))], 4.0),
    "london": ([five.LondonCfg(*v) for v in itertools.product(
        ("mid", "far"), (1.0, 1.5, 2.0, 3.0), (5.0, 10.0), (0.0, 0.2), ("none", "ht"))], 2.0),
    "squeeze": ([five.SqueezeCfg(*v) for v in itertools.product((4, 6, 8), (1.25, 1.5, 2.0), (1.5, 2.0, 3.0))], 2.0),
    "rsi2": ([five.RsiCfg(*v) for v in itertools.product((5.0, 10.0, 20.0), (100, 200), (1.5, 2.5), (0.75, 1.0, 1.5))], 2.0),
    "momo": ([five.MomoCfg(*v) for v in itertools.product((9.5, 10.5, 12.0), (0.5, 1.0, 1.5), (2.0, 3.0), (1.0, 1.5, 2.0))], 2.0),
}


def trades(name: str, cfg) -> list:
    M = run_ict.M
    if name == "level":
        return five.level_trades(M, cfg)
    if name == "london":
        return five.london_trades(M, cfg)
    if name == "squeeze":
        return five.squeeze_trades(M, G["h1"], cfg)
    if name == "rsi2":
        return five.rsi2_trades(M, G["h1"], cfg)
    return five.momo_trades(M, cfg)


def tune_one(job: tuple) -> tuple:
    name, cfg = job
    o = trades(name, cfg)
    runs = [ict.equity_run(run_ict.M, o, s, run_ict.TUNE_END, risk=RISK) for s in run_ict.TUNE_STARTS]
    return name, cfg, statistics.median(r["net"] for r in runs), runs[0]["trades_per_month"]


def monthly(o: list) -> dict:
    """Month-by-month P&L of the full-year run (same sizing rules as equity_run)."""
    M = run_ict.M
    eq = peak = 2000.0
    busy = -1
    out: dict[str, float] = {}
    for z in o:
        if z.fill <= busy or eq <= peak * 0.73:
            continue
        lots = np.floor(eq * RISK / (z.stop_dist * 100) / 0.01) * 0.01
        lots = min(lots, np.floor(eq * 0.9 / z.entry / 0.01) * 0.01)
        if lots < 0.01:
            continue
        pnl = (z.exit_price - z.entry) * z.side * lots * 100 - 7.0 * lots
        eq += pnl
        peak = max(peak, eq)
        busy = z.exit
        mo = datetime.fromtimestamp(int(M.t[z.exit]), UTC).strftime("%Y-%m")
        out[mo] = round(out.get(mo, 0.0) + pnl, 2)
    return out


def evaluate(name: str, cfg) -> dict:
    M, idx = run_ict.M, run_ict.idx
    o = trades(name, cfg)
    ev = {
        "tune_median": statistics.median(ict.equity_run(M, o, s, run_ict.TUNE_END, risk=RISK)["net"]
                                         for s in run_ict.TUNE_STARTS),
        "held_out": ict.equity_run(M, o, idx(engine.window("oos")[0]), M.n, risk=RISK),
        "held_out_starts": [ict.equity_run(M, o, idx(engine.window("oos", k)[0]), M.n, risk=RISK)["net"]
                            for k in engine.OFFSETS],
        "wf_test": [ict.equity_run(M, o, idx(f[2]), idx(f[3]), risk=RISK)["net"] for f in engine.FOLDS],
        "full": ict.equity_run(M, o, 0, M.n, risk=RISK),
        "full_monthly": monthly(o),
    }
    ev["losing_months"] = sum(v < 0 for v in ev["full_monthly"].values())
    return ev


def setup() -> None:
    t, b, a, _ = engine.data("gold")[15]
    run_ict.M = ict.Market(t, b, a)
    run_ict.TUNE_STARTS = [run_ict.idx(engine.window("tune", o)[0]) for o in engine.TUNE_OFFSETS]
    run_ict.TUNE_END = run_ict.idx(engine.window("tune")[1])
    G["h1"] = five.HTF(run_ict.M, 60)


def main() -> None:
    only = sys.argv[1:] or list(GRIDS)
    setup()
    base = run_ict.baseline()
    print("baseline", round(base["tune_median"]), base["held_out"]["net_pnl"], base["wf_test"], flush=True)
    jobs = [(n, c) for n in only for c in GRIDS[n][0]]
    t0 = time.time()
    with Pool(2, initializer=setup) as pool:
        rows = pool.map(tune_one, jobs, chunksize=4)
    print("grid done", len(rows), round(time.time() - t0), "s", flush=True)
    result: dict = {"orders_sent": False, "finished": "", "risk_per_trade": RISK,
                    "baseline_default": {"tune_median": base["tune_median"], "held_out": base["held_out"]["net_pnl"],
                                         "held_out_starts": base["held_out_starts"], "wf_test": base["wf_test"],
                                         "full_net": base["full"]["net_pnl"]},
                    "strategies": {}}
    for name in only:
        mine = sorted((r for r in rows if r[0] == name), key=lambda r: -r[2])
        busy = [r for r in mine if r[3] >= GRIDS[name][1]]
        top = []
        for _, cfg, med, tpm in busy[:3]:
            ev = evaluate(name, cfg)
            ev["settings"] = asdict(cfg)
            ev["checks"] = run_ict.passes(ev, base)
            top.append(ev)
            print(name, asdict(cfg), "tune", round(ev["tune_median"]), "ho", ev["held_out"]["net"],
                  ev["held_out"]["trades_per_month"], "wf", [round(x) for x in ev["wf_test"]], "full",
                  ev["full"]["net"], ev["full"]["max_dd_pct"], "PF", ev["full"]["profit_factor"],
                  "lose_m", ev["losing_months"], ev["checks"], flush=True)
        result["strategies"][name] = {
            "configs": len(mine), "busy_enough": len(busy),
            "profitable_in_tune": sum(r[2] > 0 for r in busy),
            "tune_median_spread": [round(busy[-1][2]) if busy else None, round(busy[0][2]) if busy else None],
            "top3": top,
        }
    result["finished"] = datetime.now(UTC).isoformat()
    out = HERE / ("five.json" if not sys.argv[1:] else f"five_{'_'.join(only)}.json")
    out.write_text(json.dumps(result, indent=1, default=str))


if __name__ == "__main__":
    main()
