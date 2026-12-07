"""Vortex(14) and Hull MA(21) slope as directional gates on the default bot (research only; no orders).

Gate: a buy needs the indicator pointing up, a sell pointing down (Vortex: VI+ > VI-; HMA: HMA[i] > HMA[i-3]),
else skip (weight 0) or half size (0.5). Counter-trend entries are already half size in the default via the EMA rule.
Values come from the last bar closed before the entry bar opens. Protocol as reports/ict_study/run_ict.py.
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
ROOT = HERE.parents[3]
sys.path.insert(0, str(ROOT / "reports" / "ema_grid"))
sys.path.insert(0, str(ROOT / "reports" / "indicator_research"))
import emafeat  # noqa: E402
import engine  # noqa: E402


def wma(x, n):
    w = np.arange(1, n + 1, dtype=float)
    out = np.full(x.shape[0], np.nan)
    for i in range(n - 1, x.shape[0]):
        out[i] = (x[i - n + 1:i + 1] * w).sum() / w.sum()
    return out


def hma(c, n=21):
    h = n // 2
    raw = 2 * wma(c, h) - wma(c, n)
    ok = np.nan_to_num(raw)
    return wma(ok, int(np.sqrt(n)))


def vortex(h, lo, c, n=14):
    pc, ph, pl = np.r_[c[0], c[:-1]], np.r_[h[0], h[:-1]], np.r_[lo[0], lo[:-1]]
    tr = np.maximum(h - lo, np.maximum(abs(h - pc), abs(lo - pc)))
    vp, vm = abs(h - pl), abs(lo - ph)
    k = np.ones(n)
    s = lambda x: np.convolve(x, k)[: x.shape[0]]  # noqa: E731
    out = (s(vp) - s(vm)) / np.maximum(s(tr), 1e-9)
    out[: n] = np.nan
    return out


def build():
    t5, b5, a5, _ = engine.data("gold")[5]
    t15 = engine.data("gold")[15][0]
    mid = (b5 + a5) / 2
    o, h, lo, c = mid[:, 0], mid[:, 1], mid[:, 2], mid[:, 3]
    f = {}
    for tf in (15, 60):
        kt, ko, kh, kl, kc = emafeat._resample(t5, o, h, lo, c, tf)
        idx = np.searchsorted(kt + tf * 60, t15, side="right") - 1
        ii = np.maximum(idx, 0)
        hm = hma(kc, 21)
        sl = hm - np.r_[[np.nan] * 3, hm[:-3]]
        for name, arr in (("vortex", vortex(kh, kl, kc)), ("hma", sl)):
            f[(name, tf)] = np.where(idx >= 0, arr[ii], np.nan)
    return f


GRID = list(itertools.product(("vortex", "hma"), (15, 60), ("skip", "half")))
FEATS = None


def gate_for(g):
    global FEATS
    if FEATS is None:  # built per process, so spawn-based pools (Windows/macOS) work too
        FEATS = build()
    name, tf, mode = g
    v = FEATS[(name, tf)]
    fin = np.isfinite(v)
    up = (v > 0) | ~fin
    dn = (v < 0) | ~fin
    lo_w = 0.0 if mode == "skip" else 0.5
    return {"buy": np.where(up, 1.0, lo_w), "sell": np.where(dn, 1.0, lo_w)}


def net(spec, g):
    return engine.run({**spec, "commission": True, "kw": {"entry_gate": g}})["net_pnl"]


def evaluate(g):
    gt = gate_for(g)
    held = engine.run({"window": "oos", "commission": True, "kw": {"entry_gate": gt}})
    return {"gate": list(g),
            "tune_median": statistics.median(net({"window": "tune", "offset": o}, gt) for o in engine.TUNE_OFFSETS),
            "held_out": held["net_pnl"], "held_trades_pm": held["trades_per_month"], "held_dd": held["max_dd_pct"],
            "held_out_starts": [net({"window": "oos", "offset": o}, gt) for o in engine.OFFSETS],
            "wf_test": [net({"window": f"wf{k}test"}, gt) for k in (1, 2, 3, 4)]}


def main():
    b = lambda spec: engine.run({**spec, "commission": True})["net_pnl"]  # noqa: E731
    base = {"tune_median": statistics.median(b({"window": "tune", "offset": o}) for o in engine.TUNE_OFFSETS),
            "held_out": b({"window": "oos"}), "held_out_starts": [b({"window": "oos", "offset": o}) for o in engine.OFFSETS],
            "wf_test": [b({"window": f"wf{k}test"}) for k in (1, 2, 3, 4)]}
    print("baseline", base, flush=True)
    with Pool(2) as p:
        evs = p.map(evaluate, GRID)
    for e in evs:
        hs = sum(a > c for a, c in zip(e["held_out_starts"], base["held_out_starts"], strict=True))
        wf = sum(a > c for a, c in zip(e["wf_test"], base["wf_test"], strict=True))
        e["starts_beaten"], e["folds_beaten"] = hs, wf
        e["pass"] = bool(e["tune_median"] > base["tune_median"] and e["held_out"] > base["held_out"] and hs >= 5 and wf >= 3)
        print(e["gate"], round(e["tune_median"]), round(e["held_out"]), hs, wf, e["pass"], flush=True)
    (HERE / "vortex_hma.json").write_text(json.dumps({"orders_sent": False, "baseline": base, "grid": evs}, indent=1))


if __name__ == "__main__":
    main()
