"""Experiment BC1: Kaufman Efficiency Ratio / Choppiness Index regime gate on the default bot.
Backtest only; no broker. Run: PYTHONPATH=src python3 reports/strategy_loop/bot_config/regime_er_chop_v2/run.py"""
from __future__ import annotations
import itertools, json, statistics, sys
from pathlib import Path
import numpy as np
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(ROOT / "reports/ema_grid")); sys.path.insert(0, str(ROOT / "reports/indicator_research"))
import engine, ta  # noqa: E402

t, b, a, F = engine.data("gold")[15]
mid = (b + a) / 2
o, h, lo, c = mid[:, 0], mid[:, 1], mid[:, 2], mid[:, 3]

def er(c, n):
    out = np.full(c.shape[0], np.nan)
    d = np.abs(c[n:] - c[:-n])
    path = np.convolve(np.abs(np.diff(c)), np.ones(n), "valid")  # sum of n abs diffs ending at i
    out[n:] = d / np.where(path[: d.shape[0]] > 0, path[: d.shape[0]], np.nan)
    return out

def chop(h, lo, c, n):
    tr = ta.true_range(h, lo, c)
    s = np.convolve(tr, np.ones(n), "valid")
    hh = ta.rolling_max(h, n); ll = ta.rolling_min(lo, n)
    out = np.full(c.shape[0], np.nan)
    rng = (hh - ll)[n - 1:]
    out[n - 1:] = 100 * np.log10(s / np.where(rng > 0, rng, np.nan)) / np.log10(n)
    return out

def feature(ind, tf, n):
    if tf == 15:
        v = er(c, n) if ind == "er" else chop(h, lo, c, n)
        return ta.prev(v)
    keys, ho, hh, hl, hc, pos = ta.resample(t, o, h, lo, c, 3600)
    v = er(hc, n) if ind == "er" else chop(hh, hl, hc, n)
    return ta.align(v, pos)

GRID = []
for ind, tf, n, mode in itertools.product(("er", "chop"), (15, 60), (14, 28), ("skip", "half")):
    for thr in ((0.3, 0.45) if ind == "er" else (38.2, 50.0)):
        GRID.append((ind, tf, n, thr, mode))

def gate(spec):
    ind, tf, n, thr, mode = spec
    v = feature(ind, tf, n)
    trending = (v > thr) if ind == "er" else (v < thr)
    trending &= np.isfinite(v)
    w = 0.0 if mode == "skip" else 0.5
    g = np.where(trending, w, 1.0)
    return {"buy": g, "sell": g.copy()}

def evalgate(g):
    kw = {"entry_gate": g} if g else {}
    r = lambda w, off=0: engine.run({"window": w, "offset": off, "commission": True, "kw": kw})
    tune = [r("tune", x)["net_pnl"] for x in engine.TUNE_OFFSETS]
    held = r("oos")
    return {"tune_median": statistics.median(tune), "held_out": held["net_pnl"], "held_dd": held["max_dd_pct"],
            "tpm": held["trades_per_month"],
            "held_out_starts": [r("oos", x)["net_pnl"] for x in engine.OFFSETS],
            "wf_test": [r(f"wf{k}test")["net_pnl"] for k in (1, 2, 3, 4)]}

base = evalgate(None)
print("baseline", base, flush=True)
rows = []
for spec in GRID:
    e = evalgate(gate(spec))
    hs = sum(x > y for x, y in zip(e["held_out_starts"], base["held_out_starts"]))
    wf = sum(x > y for x, y in zip(e["wf_test"], base["wf_test"]))
    e.update(spec=list(spec), starts_beaten=f"{hs}/7", folds_beaten=f"{wf}/4",
             passes=bool(e["tune_median"] > base["tune_median"] and e["held_out"] > base["held_out"] and hs >= 5 and wf >= 3))
    rows.append(e)
    print(spec, round(e["tune_median"]), round(e["held_out"]), e["starts_beaten"], e["folds_beaten"], e["passes"], flush=True)
(HERE / "results.json").write_text(json.dumps({"orders_sent": False, "baseline": base, "grid": rows}, indent=1))
