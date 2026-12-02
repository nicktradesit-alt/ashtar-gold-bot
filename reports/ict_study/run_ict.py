"""Run the ICT study (Task R11). Research only: no broker calls, no orders.

Protocol (same as R8-R10): settings are ranked on the tune window (Nov 9 2025 - Jul 9 2026,
median of 7 start dates); only the top 10 are then run on the held-out months (Jul 9 - Nov 8
2026, 7 start dates) and the 4 walk-forward test folds. A setting passes only if it beats the
current default bot on the tune median, the held-out run, at least 5 of 7 held-out starts and
at least 3 of 4 folds. Part 2 uses the ICT bias and killzones as confluence on the default bot.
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
sys.path.insert(0, str(HERE.parents[0] / "ema_grid"))
sys.path.insert(0, str(HERE.parents[0] / "indicator_research"))
import engine  # noqa: E402
import ict  # noqa: E402

SETUP_GRID = list(itertools.product(
    ("none", "pd_close", "pd_mid", "h4_flow", "h1_flow", "ht"),  # bias
    ("lon", "ny", "lon_ny", "sb"),  # killzone
    ("asia", "pd", "swing", "all"),  # liquidity swept
    (False, True),  # close back inside after the sweep
    (0.8, 1.2),  # displacement body / ATR
))
SIM_GRID = list(itertools.product(("edge", "ce", "ote"), ("sweep", "fvg"), ("2", "3", "dol"), (False, True)))

M: ict.Market
TUNE_STARTS: list[int]
TUNE_END: int


def idx(when: datetime | None) -> int:
    return M.n if when is None else int(np.searchsorted(M.t, int(when.timestamp())))


def outcomes(sc: tuple, sim: tuple) -> list[ict.Outcome]:
    bias, kz, liq, cb, disp = sc
    entry, stop, target, pdf = sim
    setups = ict.find_setups(M, bias=bias, kz=kz, liq=liq, closeback=cb, disp=disp)
    outs = [ict.resolve(M, s, entry=entry, stop=stop, target=target, pd_filter=pdf) for s in setups]
    return sorted((o for o in outs if o is not None), key=lambda o: o.fill)


def tune_one(sc: tuple) -> list[tuple]:
    bias, kz, liq, cb, disp = sc
    setups = ict.find_setups(M, bias=bias, kz=kz, liq=liq, closeback=cb, disp=disp)
    rows = []
    for sim in SIM_GRID:
        entry, stop, target, pdf = sim
        if entry == "ote" and stop == "fvg":
            continue  # OTE always uses the sweep stop
        outs = [ict.resolve(M, s, entry=entry, stop=stop, target=target, pd_filter=pdf) for s in setups]
        outs = sorted((o for o in outs if o is not None), key=lambda o: o.fill)
        runs = [ict.equity_run(M, outs, s, TUNE_END) for s in TUNE_STARTS]
        rows.append((sc, sim, statistics.median(r["net"] for r in runs), runs[0]["trades"], runs[0]["avg_r"]))
    return rows


def evaluate(sc: tuple, sim: tuple, risk: float = 0.035) -> dict:
    outs = outcomes(sc, sim)
    tune = [ict.equity_run(M, outs, s, TUNE_END, risk=risk)["net"] for s in TUNE_STARTS]
    held = ict.equity_run(M, outs, idx(engine.window("oos")[0]), M.n, risk=risk)
    held_starts = [ict.equity_run(M, outs, idx(engine.window("oos", o)[0]), M.n, risk=risk)["net"]
                   for o in engine.OFFSETS]
    folds = [ict.equity_run(M, outs, idx(f[2]), idx(f[3]), risk=risk)["net"] for f in engine.FOLDS]
    full = ict.equity_run(M, outs, 0, M.n, risk=risk)
    return {"tune_median": statistics.median(tune), "held_out": held, "held_out_starts": held_starts,
            "wf_test": folds, "full": full}


def baseline() -> dict:
    def net(spec: dict) -> float:
        return engine.run({"commission": True, **spec})["net_pnl"]

    return {
        "tune_median": statistics.median(net({"window": "tune", "offset": o}) for o in engine.TUNE_OFFSETS),
        "held_out": engine.run({"window": "oos", "commission": True}),
        "held_out_starts": [net({"window": "oos", "offset": o}) for o in engine.OFFSETS],
        "wf_test": [net({"window": f"wf{k}test"}) for k in (1, 2, 3, 4)],
        "full": engine.run({"window": "full", "commission": True}),
    }


def passes(row: dict, base: dict) -> dict:
    hs = sum(a > b for a, b in zip(row["held_out_starts"], base["held_out_starts"], strict=True))
    wf = sum(a > b for a, b in zip(row["wf_test"], base["wf_test"], strict=True))
    checks = {
        "tune": row["tune_median"] > base["tune_median"],
        "held_out": row["held_out"]["net"] > base["held_out"]["net_pnl"],
        "held_out_starts": f"{hs}/7",
        "folds": f"{wf}/4",
    }
    checks["pass"] = bool(checks["tune"] and checks["held_out"] and hs >= 5 and wf >= 3)
    return checks


def confluence(base: dict) -> list[dict]:
    """ICT bias / killzones as a gate on the default bot's own 15m entries."""

    t15 = engine.data("gold")[15][0]
    j = np.clip(np.searchsorted(M.t, t15, side="right") - 1, 0, M.n - 1)
    rows = []
    cands: list[tuple[str, dict]] = []
    for name in ("pd_close", "pd_mid", "h4_flow", "h1_flow"):
        b = M.bias[name][j]
        for mode, w in (("skip", 0.0), ("half", 0.5)):
            cands.append((f"bias_{name}_{mode}",
                          {"buy": np.where(b < 0, w, 1.0), "sell": np.where(b > 0, w, 1.0)}))
    kz = M.kz_index("lon_ny")[j] >= 0
    cands.append(("killzones_only", {"buy": kz.astype(float), "sell": kz.astype(float)}))
    for name, g in cands:
        tune = statistics.median(engine.run({"window": "tune", "offset": o, "commission": True,
                                             "kw": {"entry_gate": g}})["net_pnl"] for o in engine.TUNE_OFFSETS)
        held = engine.run({"window": "oos", "commission": True, "kw": {"entry_gate": g}})
        starts = [engine.run({"window": "oos", "offset": o, "commission": True, "kw": {"entry_gate": g}})["net_pnl"]
                  for o in engine.OFFSETS]
        folds = [engine.run({"window": f"wf{k}test", "commission": True, "kw": {"entry_gate": g}})["net_pnl"]
                 for k in (1, 2, 3, 4)]
        row = {"gate": name, "tune_median": tune, "held_out": {"net": held["net_pnl"],
               "trades_per_month": held["trades_per_month"], "max_dd_pct": held["max_dd_pct"]},
               "held_out_starts": starts, "wf_test": folds}
        row["checks"] = passes(row, base)
        rows.append(row)
        print("gate", name, row["tune_median"], row["held_out"], row["checks"], flush=True)
    return rows


def main() -> None:
    global M, TUNE_STARTS, TUNE_END
    t, b, a, _ = engine.data("gold")[5]
    M = ict.Market(t, b, a)
    TUNE_STARTS = [idx(engine.window("tune", o)[0]) for o in engine.TUNE_OFFSETS]
    TUNE_END = idx(engine.window("tune")[1])
    base = baseline()
    print("baseline", base["tune_median"], base["held_out"]["net_pnl"], base["wf_test"], flush=True)
    with Pool(2) as pool:
        rows = [r for chunk in pool.imap_unordered(tune_one, SETUP_GRID, chunksize=4) for r in chunk]
    rows.sort(key=lambda r: -r[2])
    # A first run ranked every setting; its top 10 were all lucky few-trade settings (1-3 trades in
    # the held-out months, all failed). Rank only settings with at least 3 trades a month in tune.
    unfiltered_top = [{"settings": [list(r[0]), list(r[1])], "tune_median": r[2], "tune_trades": r[3]}
                      for r in rows[:10]]
    rows_all = rows
    rows = [r for r in rows if r[3] >= 24]
    print("configs", len(rows), "profitable in tune", sum(r[2] > 0 for r in rows), flush=True)
    top = []
    for sc, sim, *_ in rows[:10]:
        ev = evaluate(sc, sim)
        ev["settings"] = dict(zip(("bias", "killzone", "liquidity", "closeback", "displacement"), sc, strict=True))
        ev["settings"].update(dict(zip(("entry", "stop", "target", "premium_discount"), sim, strict=True)))
        ev["checks"] = passes(ev, base)
        ev["at_1pct_risk"] = evaluate(sc, sim, risk=0.01)["held_out"]
        top.append(ev)
        print("top", ev["settings"], ev["tune_median"], ev["held_out"], ev["wf_test"], ev["checks"], flush=True)
    by_bias: dict[str, float] = {}
    for sc, _, med, _, _ in rows_all:
        by_bias[sc[0]] = max(by_bias.get(sc[0], -1e9), med)
    out = {
        "orders_sent": False,
        "finished": datetime.now(UTC).isoformat(),
        "baseline_default": {"tune_median": base["tune_median"], "held_out": base["held_out"]["net_pnl"],
                             "held_out_starts": base["held_out_starts"], "wf_test": base["wf_test"],
                             "full": base["full"]["net_pnl"]},
        "configs_tried": len(rows_all),
        "profitable_in_tune": sum(r[2] > 0 for r in rows_all),
        "configs_with_3_trades_a_month": len(rows),
        "profitable_in_tune_with_3_trades_a_month": sum(r[2] > 0 for r in rows),
        "unfiltered_top10_tune_only": unfiltered_top,
        "best_tune_median_by_bias": by_bias,
        "top10": top,
        "confluence_on_default": confluence(base),
    }
    (HERE / "ict.json").write_text(json.dumps(out, indent=1, default=str))
    print("done", flush=True)


if __name__ == "__main__":
    main()
