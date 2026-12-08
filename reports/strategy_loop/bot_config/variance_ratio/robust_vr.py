"""Robustness checks for the one passing variance-ratio setting (60m n200 q4, skip when VR < 0.8). Research only.

Neighbouring n/q/threshold values, other costs, a one-hour-late reading, NAS100, random skips of the same share of
hours, and which of the default bot's trades the gate removes.
"""

from __future__ import annotations

import itertools
import json
import statistics
import sys
from multiprocessing import Pool
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import run_vr  # noqa: E402
from run_vr import engine  # noqa: E402

from ashtar_bot.timeframes import aggregate_bidask  # noqa: E402

BASE = (200, 4, 1.25)  # n, q, thr (skip when VR < 1 / thr)
_DEFAULT: dict[tuple, dict] = {}


def flag(instr: str, n: int, q: int, thr: float, lag: int = 0) -> np.ndarray:
    t15 = engine.data(instr)[15][0]
    t5, b5, a5, _ = engine.data(instr)[5]
    t, bid, ask, _ = aggregate_bidask(t5, b5, a5, "1h")
    vr = run_vr.variance_ratio((bid[:, 3] + ask[:, 3]) / 2, n, q)
    j = np.searchsorted(t + 3600, t15, side="right") - 1 - lag
    return np.where(j >= 0, vr[np.maximum(j, 0)], np.nan) < 1 / thr


def random_flag(seed: int) -> np.ndarray:
    """Circular shift of the real flag: same share and clustering, unrelated timing."""
    real = flag("gold", *BASE)
    return np.roll(real, int(np.random.default_rng(seed).integers(2000, real.size - 2000)))


def score(job: dict) -> dict:
    instr = job.get("instr", "gold")
    f = random_flag(job["seed"]) if "seed" in job else flag(instr, *job["params"], job.get("lag", 0))
    w = np.where(f, 0.0, 1.0)
    gated = {"entry_gate": {"buy": w, "sell": w}}
    commission = job.get("commission_rt", 7.0)

    def run(kw: dict, win: str, offset: int = 0) -> float:
        engine.COMMISSION_RT = commission
        return engine.run({"instr": instr, "window": win, "offset": offset, "kw": kw})["net_pnl"]

    def collect(kw: dict) -> dict:
        return {
            "tune": statistics.median(run(kw, "tune", o) for o in engine.TUNE_OFFSETS),
            "held": run(kw, "oos"),
            "starts": [run(kw, "oos", o) for o in engine.OFFSETS],
            "folds": [run(kw, f"wf{i}test") for i in (1, 2, 3, 4)],
        }

    key = (instr, commission)
    if key not in _DEFAULT:  # per worker process
        _DEFAULT[key] = collect({})
    d, g = _DEFAULT[key], collect(gated)
    starts = sum(a > b for a, b in zip(g["starts"], d["starts"], strict=True))
    folds = sum(a > b for a, b in zip(g["folds"], d["folds"], strict=True))
    return {
        **job,
        "default_tune": d["tune"], "tune": g["tune"], "default_held": d["held"], "held": g["held"],
        "starts_beat": starts, "folds_beat": folds, "folds": g["folds"],
        "pass": bool(g["tune"] > d["tune"] and g["held"] > d["held"] and starts >= 5 and folds >= 3),
    }


def removed_trades(win: str) -> dict:
    """The default bot's own trades split by whether the gate flags the entry bar."""
    f = flag("gold", *BASE)
    rows = engine.run({"window": win, "keep": True})["trade_rows"]
    out = {}
    for name, keep in (("flagged", True), ("not_flagged", False)):
        sel = [r for r in rows if bool(f[r["i"]]) == keep]
        out[name] = {
            "trades": len(sel),
            "sum_r": round(sum(r["r"] for r in sel), 2),
            "avg_r": round(sum(r["r"] for r in sel) / len(sel), 3) if sel else None,
        }
    sel = sorted((r for r in rows if f[r["i"]]), key=lambda r: r["r"])
    out["flagged_months"] = sorted({r["time"][:7] for r in sel})
    out["flagged_worst3_r"] = [round(r["r"], 2) for r in sel[:3]]
    return out


def main() -> None:
    jobs = [{"check": "neighbour", "params": p}
            for p in itertools.product((150, 200, 250, 300), (3, 4, 6), (1.18, 1.25, 1.33))]
    jobs += [{"check": f"cost ${c}", "params": BASE, "commission_rt": c} for c in (0.0, 14.0, 30.0)]
    jobs += [{"check": f"late {k}h", "params": BASE, "lag": k} for k in (1, 2, 4)]
    jobs += [{"check": "nas100", "params": BASE, "instr": "nas100"}]
    jobs += [{"check": "shifted flag", "params": BASE, "seed": s} for s in range(40)]
    with Pool(2) as pool:
        rows = pool.map(score, jobs, chunksize=1)
    trades = {w: removed_trades(w) for w in ("tune", "oos", "full")}
    out = {"orders_sent": False, "checks": rows, "default_trades_by_flag": trades}
    (HERE / "robust.json").write_text(json.dumps(out, indent=1) + "\n")
    for r in rows:
        if r["check"] != "shifted flag":
            print(r["check"], r["params"], f"tune {r['tune']:,.0f}/{r['default_tune']:,.0f}",
                  f"held {r['held']:,.0f}/{r['default_held']:,.0f}", f"{r['starts_beat']}/7 {r['folds_beat']}/4",
                  "PASS" if r["pass"] else "no")
    near = [r for r in rows if r["check"] == "neighbour"]
    print("neighbours passing", sum(r["pass"] for r in near), "/", len(near),
          "beat tune+held", sum(r["tune"] > r["default_tune"] and r["held"] > r["default_held"] for r in near))
    sh = [r for r in rows if r["check"] == "shifted flag"]
    real = next(r for r in near if tuple(r["params"]) == BASE)
    print("shifted: pass", sum(r["pass"] for r in sh), "of", len(sh),
          "tune>=real", sum(r["tune"] >= real["tune"] for r in sh),
          "held>=real", sum(r["held"] >= real["held"] for r in sh),
          "both>=real", sum(r["tune"] >= real["tune"] and r["held"] >= real["held"] for r in sh))
    print(json.dumps(trades, indent=1))


if __name__ == "__main__":
    main()
