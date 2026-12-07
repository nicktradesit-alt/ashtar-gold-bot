"""Choppiness Index regime gate on the default bot (research only, no broker, no orders).

CHOP(n) = 100 * log10(sum(TR, n) / (max(high, n) - min(low, n))) / log10(n). High = range-bound.
The default bot buys/sells band extremes (mean reversion), so we test skipping/halving entries when the
market is trending (CHOP < thr) and, for completeness, the opposite (CHOP > thr).
Value at an entry comes from the last bar of that timeframe closed before the entry bar opens.
Protocol: tune Nov 9 2025 - Jul 9 2026 (median of 7 starts), held-out Jul 9 - Nov 8 2026 (7 starts),
4 walk-forward test folds. Pass only if it beats the default on tune, held-out, >=5/7 starts, >=3/4 folds.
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
import engine  # noqa: E402
import ta  # noqa: E402

GRID = list(itertools.product((15, 60), (14, 28), (38.2, 50.0, 61.8), ("skip_trend", "half_trend", "skip_chop")))
GATES: dict[tuple, dict] = {}


def chop(h, lo, c, n):
    tr = ta.true_range(h, lo, c)
    s = np.full(c.shape[0], np.nan)
    cs = np.cumsum(np.nan_to_num(tr))
    s[n - 1:] = cs[n - 1:] - np.concatenate(([0.0], cs[:-n]))[: c.shape[0] - n + 1]
    rng = ta.rolling_max(h, n) - ta.rolling_min(lo, n)
    with np.errstate(all="ignore"):
        return 100 * np.log10(s / rng) / np.log10(n)


def build(tf, n, thr, mode):
    t5, b5, a5, _ = engine.data("gold")[5]
    T = engine.data("gold")[15][0].astype(np.int64)
    mid = (b5 + a5) / 2
    h, lo, c = mid[:, 1], mid[:, 2], mid[:, 3]
    sec = tf * 60
    bucket = t5 - t5 % sec
    keys, first = np.unique(bucket, return_index=True)
    last = np.append(first[1:], t5.shape[0]) - 1
    kh, kl, kc = np.maximum.reduceat(h, first), np.minimum.reduceat(lo, first), c[last]
    ci = chop(kh, kl, kc, n)
    idx = np.searchsorted(keys + sec, T, side="right") - 1
    v = np.where(idx >= 0, ci[np.maximum(idx, 0)], np.nan)
    fin = np.isfinite(v)
    if mode == "skip_chop":
        bad = fin & (v > thr)
        g = np.where(bad, 0.0, 1.0)
    else:
        bad = fin & (v < thr)
        g = np.where(bad, 0.0 if mode == "skip_trend" else 0.5, 1.0)
    return {"buy": g, "sell": g.copy()}


def net(spec, g):
    return engine.run({**spec, "commission": True, "kw": {"entry_gate": g} if g else {}})["net_pnl"]


def evaluate(cfg):
    g = build(*cfg)
    tune = [net({"window": "tune", "offset": o}, g) for o in engine.TUNE_OFFSETS]
    r = {"cfg": cfg, "tune_median": statistics.median(tune)}
    return r, g


def full(cfg):
    g = build(*cfg)
    held = engine.run({"window": "oos", "commission": True, "kw": {"entry_gate": g}})
    return {"held_out": held["net_pnl"], "held_dd": held["max_dd_pct"], "tpm": held["trades_per_month"],
            "held_out_starts": [net({"window": "oos", "offset": o}, g) for o in engine.OFFSETS],
            "wf_test": [net({"window": f"wf{k}test"}, g) for k in (1, 2, 3, 4)]}


def tune_only(cfg):
    return evaluate(cfg)[0]


def main():
    base = {"tune_median": statistics.median(net({"window": "tune", "offset": o}, None) for o in engine.TUNE_OFFSETS),
            "held_out": net({"window": "oos"}, None),
            "held_out_starts": [net({"window": "oos", "offset": o}, None) for o in engine.OFFSETS],
            "wf_test": [net({"window": f"wf{k}test"}, None) for k in (1, 2, 3, 4)]}
    print("baseline", base, flush=True)
    with Pool(4) as p:
        rows = p.map(tune_only, GRID)
        for r in rows:
            print(r, flush=True)
        # held-out/folds for every config (full grid reported)
        outs = p.map(full, GRID)
    for r, o in zip(rows, outs, strict=True):
        r.update(o)
        hs = sum(a > b for a, b in zip(r["held_out_starts"], base["held_out_starts"], strict=True))
        wf = sum(a > b for a, b in zip(r["wf_test"], base["wf_test"], strict=True))
        r["checks"] = {"tune": r["tune_median"] > base["tune_median"], "held_out": r["held_out"] > base["held_out"],
                       "starts": f"{hs}/7", "folds": f"{wf}/4"}
        r["checks"]["pass"] = bool(r["checks"]["tune"] and r["checks"]["held_out"] and hs >= 5 and wf >= 3)
    (HERE / "chop.json").write_text(json.dumps({"baseline": base, "rows": rows}, indent=1, default=str))
    for r in rows:
        print(r["cfg"], round(r["tune_median"]), round(r["held_out"]), r["checks"], flush=True)


if __name__ == "__main__":
    main()
