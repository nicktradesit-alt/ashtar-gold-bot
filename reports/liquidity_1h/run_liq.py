"""Run the 1h liquidity reversal study (Task R17). Research only, no orders.

Same protocol and pass rule as R8-R16 (tune median of 7 starts -> top 10 on held-out, 7 held-out
starts, 4 folds). Ranked at 1% risk among settings with at least 6 trades a month in tune; also
reported at 3.5%. Also: how often do 1h turning points come right after a sweep of older 1h
liquidity, and does running the best setting next to the default lower the drawdown?
"""

from __future__ import annotations

import itertools
import json
import statistics
import sys
from dataclasses import asdict
from datetime import UTC, datetime
from multiprocessing import Pool
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[0] / "ict_study"), str(HERE.parents[0] / "ema_grid"),
                str(HERE.parents[0] / "indicator_research"), str(HERE.parents[0] / "hft_structure")]
import engine  # noqa: E402
import ict  # noqa: E402
import liq  # noqa: E402
import run_ict  # noqa: E402

GRID = [liq.Cfg(*v) for v in itertools.product((2, 3), (3, 5, 10), ("reclaim", "mss"), (4, 8), (0.2, 0.5),
                                                 ("r2", "r3", "r4", "opp", "trail"), ("none", "h4_flow", "ht"))]
RISK = 0.01
H1S: dict[int, liq.H1] = {}


def run_one(cfg: liq.Cfg) -> tuple:
    M = run_ict.M
    outs = liq.find_trades(M, H1S[cfg.k], cfg)
    runs = [ict.equity_run(M, outs, s, run_ict.TUNE_END, risk=RISK) for s in run_ict.TUNE_STARTS]
    return cfg, statistics.median(r["net"] for r in runs), runs[0]["trades"]


def evaluate(cfg: liq.Cfg, risk: float) -> dict:
    M = run_ict.M
    o = liq.find_trades(M, H1S[cfg.k], cfg)
    idx = run_ict.idx
    return {
        "tune_median": statistics.median(ict.equity_run(M, o, s, run_ict.TUNE_END, risk=risk)["net"]
                                         for s in run_ict.TUNE_STARTS),
        "held_out": ict.equity_run(M, o, idx(engine.window("oos")[0]), M.n, risk=risk),
        "held_out_starts": [ict.equity_run(M, o, idx(engine.window("oos", k)[0]), M.n, risk=risk)["net"]
                            for k in engine.OFFSETS],
        "wf_test": [ict.equity_run(M, o, idx(f[2]), idx(f[3]), risk=risk)["net"] for f in engine.FOLDS],
        "full": ict.equity_run(M, o, 0, M.n, risk=risk),
    }


def turning_points(m: ict.Market, h1: liq.H1, days: int = 5) -> dict:
    """Share of 1h swing points that came within 2h after price took out an older 1h swing."""

    hit = total = 0
    highs = [(p, lv) for _, lv, p in h1.highs]
    lows = [(p, lv) for _, lv, p in h1.lows]
    for pts, older, cmp in ((highs, highs, 1), (lows, lows, -1)):
        for pt, lv in pts:
            total += 1
            prior = [x for x in older if pt - days * 86400 <= x[0] < pt - 3 * 3600]
            if any((lv - p_lv) * cmp > 0 for _, p_lv in prior):
                hit += 1
    return {"swing_points": total, "that_took_out_older_1h_liquidity": hit,
            "share": round(hit / total, 3) if total else None}


def main() -> None:
    t, b, a, _ = engine.data("gold")[15]
    run_ict.M = ict.Market(t, b, a)
    run_ict.TUNE_STARTS = [run_ict.idx(engine.window("tune", o)[0]) for o in engine.TUNE_OFFSETS]
    run_ict.TUNE_END = run_ict.idx(engine.window("tune")[1])
    for k in (2, 3):
        H1S[k] = liq.H1(run_ict.M, k)
    base = run_ict.baseline()
    with Pool(2) as pool:
        rows = pool.map(run_one, GRID, chunksize=8)
    rows.sort(key=lambda r: -r[1])
    busy = [r for r in rows if r[2] >= 48]
    print("configs", len(rows), "ranked", len(busy), "profitable", sum(r[1] > 0 for r in busy), flush=True)
    top = []
    for cfg, *_ in busy[:10]:
        ev = evaluate(cfg, RISK)
        ev["settings"] = asdict(cfg)
        ev["checks"] = run_ict.passes(ev, base)
        ev["at_3_5pct"] = {k: v for k, v in evaluate(cfg, 0.035).items() if k in ("held_out", "wf_test", "full")}
        top.append(ev)
        print("top", asdict(cfg), round(ev["tune_median"]), ev["held_out"]["net"], ev["held_out"]["trades_per_month"],
              [round(x) for x in ev["wf_test"]], ev["full"]["net"], ev["full"]["max_dd_pct"], ev["checks"], flush=True)
    knobs: dict[str, dict[str, float]] = {}
    for name in ("k", "lookback_days", "confirm", "window", "buf", "target", "bias"):
        vals: dict[str, list[float]] = {}
        for cfg, med, _ in busy:
            vals.setdefault(str(getattr(cfg, name)), []).append(med)
        knobs[name] = {k: round(statistics.median(v), 1) for k, v in vals.items()}
    out = {
        "orders_sent": False, "finished": datetime.now(UTC).isoformat(), "risk_per_trade": RISK,
        "baseline_default_3_5pct": {"tune_median": base["tune_median"], "held_out": base["held_out"]["net_pnl"],
                                    "wf_test": base["wf_test"]},
        "turning_points": turning_points(run_ict.M, H1S[2]),
        "configs_tried": len(rows), "ranked_6_trades_a_month": len(busy),
        "profitable_in_tune": sum(r[1] > 0 for r in busy), "median_tune_by_knob": knobs,
        "top10": top,
    }
    (HERE / "liq.json").write_text(json.dumps(out, indent=1, default=str))
    print(json.dumps(out["turning_points"]), json.dumps(knobs), flush=True)


if __name__ == "__main__":
    main()
