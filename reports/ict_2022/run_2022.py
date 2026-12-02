"""Run the ICT 2022-model / macro / IPDA / unicorn study (Task R16). Research only, no orders.

Same protocol and pass rule as R8-R15: rank on the tune window (median of 7 starts), top 10 on
held-out (7 starts) and 4 walk-forward folds. Settings with fewer than 2 trades a month in tune
are not ranked.
"""

from __future__ import annotations

import itertools
import json
import statistics
import sys
from datetime import UTC, datetime
from multiprocessing import Pool
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[0] / "ict_study"), str(HERE.parents[0] / "ema_grid"),
                str(HERE.parents[0] / "indicator_research")]
import engine  # noqa: E402
import ict  # noqa: E402
import ict2  # noqa: E402
import run_ict  # noqa: E402

SETUPS = list(itertools.product(("none", "h1_flow", "h4_flow", "ht"), ("lon_ny", "macro", "sb"),
                                ("mid_lon", "all"), (False, True), ("none", "mo", "ipda20", "ipda40", "ipda60")))


def outs(sc: tuple, mg: str) -> list[ict.Outcome]:
    bias, kz, liq, uni, pd = sc
    setups = ict2.find_setups(run_ict.M, bias=bias, kz=kz, liq=liq, unicorn=uni, pd=pd)
    res = [ict.resolve(run_ict.M, s, pd_filter=False, **ict2.MANAGEMENT[mg]) for s in setups]
    return sorted((o for o in res if o is not None), key=lambda o: o.fill)


def tune_one(sc: tuple) -> list[tuple]:
    M = run_ict.M
    rows = []
    for mg in ict2.MANAGEMENT:
        o = outs(sc, mg)
        runs = [ict.equity_run(M, o, s, run_ict.TUNE_END) for s in run_ict.TUNE_STARTS]
        rows.append((sc, mg, statistics.median(r["net"] for r in runs), runs[0]["trades"]))
    return rows


def evaluate(sc: tuple, mg: str) -> dict:
    M = run_ict.M
    o = outs(sc, mg)
    idx = run_ict.idx
    return {
        "tune_median": statistics.median(ict.equity_run(M, o, s, run_ict.TUNE_END)["net"] for s in run_ict.TUNE_STARTS),
        "held_out": ict.equity_run(M, o, idx(engine.window("oos")[0]), M.n),
        "held_out_starts": [ict.equity_run(M, o, idx(engine.window("oos", k)[0]), M.n)["net"] for k in engine.OFFSETS],
        "wf_test": [ict.equity_run(M, o, idx(f[2]), idx(f[3]))["net"] for f in engine.FOLDS],
        "full": ict.equity_run(M, o, 0, M.n),
    }


def main() -> None:
    t, b, a, _ = engine.data("gold")[5]
    run_ict.M = ict.Market(t, b, a)
    ict2.add_levels(run_ict.M)
    run_ict.TUNE_STARTS = [run_ict.idx(engine.window("tune", o)[0]) for o in engine.TUNE_OFFSETS]
    run_ict.TUNE_END = run_ict.idx(engine.window("tune")[1])
    base = run_ict.baseline()
    with Pool(2) as pool:
        rows = [r for chunk in pool.imap_unordered(tune_one, SETUPS) for r in chunk]
    rows.sort(key=lambda r: -r[2])
    busy = [r for r in rows if r[3] >= 16]
    print("configs", len(rows), "ranked", len(busy), "profitable", sum(r[2] > 0 for r in busy), flush=True)
    top = []
    for sc, mg, *_ in busy[:10]:
        ev = evaluate(sc, mg)
        ev["settings"] = {**dict(zip(("bias", "killzone", "liquidity", "unicorn", "premium_discount"), sc,
                                     strict=True)), "management": mg}
        ev["checks"] = run_ict.passes(ev, base)
        top.append(ev)
        print("top", ev["settings"], ev["tune_median"], ev["held_out"]["net"], ev["held_out"]["trades"],
              ev["wf_test"], ev["checks"], flush=True)
    # Each new ICT piece on its own: best tune median with and without it.
    pieces = {}
    for name, test in (("macro_killzone", lambda sc: sc[1] == "macro"),
                       ("mid_lon_liquidity", lambda sc: sc[2] == "mid_lon"),
                       ("unicorn", lambda sc: sc[3]), ("midnight_open_pd", lambda sc: sc[4] == "mo"),
                       ("ipda_pd", lambda sc: sc[4].startswith("ipda"))):
        w = [r[2] for r in busy if test(r[0])]
        wo = [r[2] for r in busy if not test(r[0])]
        pieces[name] = {"ranked_with": len(w), "median_tune_with": round(statistics.median(w), 1) if w else None,
                        "median_tune_without": round(statistics.median(wo), 1) if wo else None}
    out = {
        "orders_sent": False, "finished": datetime.now(UTC).isoformat(),
        "baseline_default": {"tune_median": base["tune_median"], "held_out": base["held_out"]["net_pnl"],
                             "wf_test": base["wf_test"]},
        "configs_tried": len(rows), "ranked_2_trades_a_month": len(busy),
        "profitable_in_tune": sum(r[2] > 0 for r in busy), "pieces": pieces, "top10": top,
    }
    (HERE / "ict2022.json").write_text(json.dumps(out, indent=1, default=str))
    print(json.dumps(pieces), flush=True)


if __name__ == "__main__":
    main()
