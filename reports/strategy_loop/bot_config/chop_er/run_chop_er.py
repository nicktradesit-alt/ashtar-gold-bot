"""Choppiness Index and Kaufman Efficiency Ratio regime gates on the default bot's 15m entries.

Research only: backtest, no broker, no orders. Gate at entry bar i uses only bars closed before i.
Protocol: tune median of 7 starts, held-out Jul 9 - Nov 8 2026 (7 starts), 4 walk-forward test folds.
"""
from __future__ import annotations

import json
import statistics
import sys
from multiprocessing import Pool
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2] / "ema_grid"))
import engine  # noqa: E402


def chop(h, lo, c, n=14):
    pc = np.r_[c[0], c[:-1]]
    tr = np.maximum(h - lo, np.maximum(abs(h - pc), abs(lo - pc)))
    out = np.full(len(c), np.nan)
    for i in range(n - 1, len(c)):
        rng = h[i - n + 1:i + 1].max() - lo[i - n + 1:i + 1].min()
        out[i] = 100 * np.log10(tr[i - n + 1:i + 1].sum() / rng) / np.log10(n) if rng > 0 else np.nan
    return out


def er(c, n=10):
    out = np.full(len(c), np.nan)
    d = np.abs(np.diff(c))
    for i in range(n, len(c)):
        v = d[i - n:i].sum()
        out[i] = abs(c[i] - c[i - n]) / v if v > 0 else np.nan
    return out


def feats():
    t, b, a, _ = engine.data("gold")[15]
    mid = (b + a) / 2
    h, lo, c = mid[:, 1], mid[:, 2], mid[:, 3]
    shift = lambda x: np.r_[np.nan, x[:-1]]  # noqa: E731  value at i from bars < i
    return {"chop14": shift(chop(h, lo, c, 14)), "chop28": shift(chop(h, lo, c, 28)),
            "er10": shift(er(c, 10)), "er20": shift(er(c, 20))}


F = feats()
# (name, feature, rule, threshold, weight): "trend" = block/half when feature says trending
GRID = []
for key, thrs, trending in (("chop14", (38.2, 45.0), "lt"), ("chop28", (38.2, 45.0), "lt"),
                            ("er10", (0.4, 0.55), "gt"), ("er20", (0.3, 0.45), "gt")):
    for thr in thrs:
        for w in (0.0, 0.5):
            GRID.append((key, trending, thr, w))
for thr, w in ((61.8, 0.0), (61.8, 0.5)):  # opposite hypothesis: skip very choppy
    GRID.append(("chop14", "gt", thr, w))


def gate(spec):
    key, rule, thr, w = spec
    v = F[key]
    bad = np.isfinite(v) & ((v < thr) if rule == "lt" else (v > thr))
    g = np.where(bad, w, 1.0)
    return {"buy": g, "sell": g}


def one(spec_gate):
    spec, g = spec_gate
    kw = {"entry_gate": g} if g is not None else {}

    def net(s):
        return engine.run({"commission": True, "kw": kw, **s})
    tune = [net({"window": "tune", "offset": o})["net_pnl"] for o in engine.TUNE_OFFSETS]
    held = net({"window": "oos"})
    starts = [net({"window": "oos", "offset": o})["net_pnl"] for o in engine.OFFSETS]
    folds = [net({"window": f"wf{k}test"})["net_pnl"] for k in (1, 2, 3, 4)]
    return {"spec": spec, "tune_median": statistics.median(tune), "held_out": held["net_pnl"],
            "held_trades_pm": held["trades_per_month"], "held_dd": held["max_dd_pct"],
            "held_out_starts": starts, "wf_test": folds}


if __name__ == "__main__":
    jobs = [(None, None)] + [(s, gate(s)) for s in GRID]
    with Pool(3) as p:
        rows = p.map(one, jobs)
    base = rows[0]
    for r in rows[1:]:
        hs = sum(a > b for a, b in zip(r["held_out_starts"], base["held_out_starts"]))
        wf = sum(a > b for a, b in zip(r["wf_test"], base["wf_test"]))
        r["starts_beat"], r["folds_beat"] = hs, wf
        r["pass"] = bool(r["tune_median"] > base["tune_median"] and r["held_out"] > base["held_out"]
                         and hs >= 5 and wf >= 3)
    (HERE / "chop_er.json").write_text(json.dumps({"orders_sent": False, "baseline": base, "grid": rows[1:]},
                                                  indent=1, default=str))
    print("BASE", base["tune_median"], base["held_out"], base["wf_test"])
    for r in rows[1:]:
        print(r["spec"], round(r["tune_median"]), round(r["held_out"]), f'{r["starts_beat"]}/7',
              f'{r["folds_beat"]}/4', r["pass"])
