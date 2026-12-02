"""ICT scalper: small targets, even smaller stops (Task R14). Research only, no orders.

Same ICT setups as reports/ict_study (bias, killzone, liquidity sweep, shift with displacement
and an FVG) on 5m bid/ask bars, but managed as a scalp: a tight stop just past the FVG,
1R / 1.5R / 2R targets, optional move to break-even after 0.5R or 1R, and an optional time
exit (30 min / 1 h / 4 h). Same tune / held-out / walk-forward protocol and pass rule as R8-R13;
settings averaging fewer than 3 trades a month in tune are not ranked. Also reports how much of
each trade's risk the spread and commission eat.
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
sys.path[:0] = [str(HERE.parents[0] / "ict_study"), str(HERE.parents[0] / "ema_grid"),
                str(HERE.parents[0] / "indicator_research")]
import engine  # noqa: E402
import ict  # noqa: E402
import run_ict  # noqa: E402

SETUPS = list(itertools.product(("none", "h4_flow", "h1_flow", "ht"), ("lon", "ny", "lon_ny", "sb"),
                                ("swing", "all"), (False, True), (0.8,)))
SIMS = list(itertools.product(("edge", "ce"), ("tight", "fvg"), ("1", "1.5", "2"), (None, 0.5, 1.0),
                              (None, 6, 12, 48)))


def outs(sc: tuple, sim: tuple) -> list[ict.Outcome]:
    bias, kz, liq, cb, disp = sc
    entry, stop, target, be, hold = sim
    setups = ict.find_setups(run_ict.M, bias=bias, kz=kz, liq=liq, closeback=cb, disp=disp)
    res = [ict.resolve(run_ict.M, s, entry=entry, stop=stop, target=target, pd_filter=False, be_at=be,
                       max_hold=hold) for s in setups]
    return sorted((o for o in res if o is not None), key=lambda o: o.fill)


def tune_one(sc: tuple) -> list[tuple]:
    M = run_ict.M
    rows = []
    for sim in SIMS:
        o = outs(sc, sim)
        runs = [ict.equity_run(M, o, s, run_ict.TUNE_END) for s in run_ict.TUNE_STARTS]
        rows.append((sc, sim, statistics.median(r["net"] for r in runs), runs[0]["trades"]))
    return rows


def evaluate(sc: tuple, sim: tuple) -> dict:
    M = run_ict.M
    o = outs(sc, sim)
    idx = run_ict.idx
    cost = [((M.ask[z.fill, 0] - M.bid[z.fill, 0]) + 0.07) / z.stop_dist for z in o]
    return {
        "tune_median": statistics.median(ict.equity_run(M, o, s, run_ict.TUNE_END)["net"] for s in run_ict.TUNE_STARTS),
        "held_out": ict.equity_run(M, o, idx(engine.window("oos")[0]), M.n),
        "held_out_starts": [ict.equity_run(M, o, idx(engine.window("oos", k)[0]), M.n)["net"] for k in engine.OFFSETS],
        "wf_test": [ict.equity_run(M, o, idx(f[2]), idx(f[3]))["net"] for f in engine.FOLDS],
        "full": ict.equity_run(M, o, 0, M.n),
        "median_stop_usd_per_oz": round(float(np.median([z.stop_dist for z in o])), 2) if o else None,
        "median_cost_share_of_risk": round(float(np.median(cost)), 3) if cost else None,
    }


def main() -> None:
    t, b, a, _ = engine.data("gold")[5]
    run_ict.M = ict.Market(t, b, a)
    run_ict.TUNE_STARTS = [run_ict.idx(engine.window("tune", o)[0]) for o in engine.TUNE_OFFSETS]
    run_ict.TUNE_END = run_ict.idx(engine.window("tune")[1])
    base = run_ict.baseline()
    with Pool(2) as pool:
        rows = [r for chunk in pool.imap_unordered(tune_one, SETUPS) for r in chunk]
    rows.sort(key=lambda r: -r[2])
    busy = [r for r in rows if r[3] >= 24]
    print("configs", len(rows), "ranked", len(busy), "profitable", sum(r[2] > 0 for r in busy), flush=True)
    top = []
    for sc, sim, *_ in busy[:10]:
        ev = evaluate(sc, sim)
        ev["settings"] = {**dict(zip(("bias", "killzone", "liquidity", "closeback", "displacement"), sc, strict=True)),
                          **dict(zip(("entry", "stop", "target_r", "breakeven_at_r", "max_hold_5m_bars"), sim,
                                     strict=True))}
        ev["checks"] = run_ict.passes(ev, base)
        top.append(ev)
        print("top", ev["settings"], ev["tune_median"], ev["held_out"]["net"], ev["wf_test"], ev["checks"],
              ev["median_stop_usd_per_oz"], ev["median_cost_share_of_risk"], flush=True)
    # How the scalp knobs do on average across all ranked settings (tune medians).
    knobs: dict[str, dict[str, float]] = {}
    for i, name in enumerate(("entry", "stop", "target_r", "breakeven_at_r", "max_hold_5m_bars")):
        vals: dict[str, list[float]] = {}
        for _, sim, med, _ in busy:
            vals.setdefault(str(sim[i]), []).append(med)
        knobs[name] = {k: round(statistics.median(v), 1) for k, v in vals.items()}
    out = {
        "orders_sent": False,
        "finished": datetime.now(UTC).isoformat(),
        "baseline_default": {"tune_median": base["tune_median"], "held_out": base["held_out"]["net_pnl"],
                             "wf_test": base["wf_test"]},
        "configs_tried": len(rows), "ranked_3_trades_a_month": len(busy),
        "profitable_in_tune": sum(r[2] > 0 for r in busy),
        "median_tune_result_by_knob": knobs,
        "top10": top,
    }
    (HERE / "scalp.json").write_text(json.dumps(out, indent=1, default=str))
    print(json.dumps(knobs), flush=True)


if __name__ == "__main__":
    main()
