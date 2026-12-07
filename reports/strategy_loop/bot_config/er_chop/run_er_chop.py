"""Kaufman efficiency ratio and Choppiness Index as regime gates on the default bot (backtest only).

PYTHONPATH=src python3 reports/strategy_loop/bot_config/er_chop/run_er_chop.py
Gate value for an entry bar at T uses only bars closed by T. Protocol: tune (7 starts median), then held-out
(7 starts) and 4 walk-forward test folds for tune winners. Pass = beat default on tune, held-out, >=5/7, >=3/4.
"""
from __future__ import annotations
import itertools, json, statistics, sys, time
from multiprocessing import Pool
from pathlib import Path
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(ROOT / "reports" / "ema_grid"))
sys.path.insert(0, str(ROOT / "reports" / "indicator_research"))
import engine  # noqa: E402
import ta  # noqa: E402
from emafeat import _resample  # noqa: E402


def er(c, n):
    d = np.abs(np.diff(c, prepend=np.nan))
    s = np.convolve(np.nan_to_num(d), np.ones(n), "full")[: len(c)]
    s[: n] = np.nan
    ch = np.abs(c - np.concatenate([np.full(n, np.nan), c[:-n]]))
    return ch / np.where(s > 0, s, np.nan)


def chop(h, low, c, n=14):
    tr = ta.true_range(h, low, c)
    s = np.convolve(np.nan_to_num(tr), np.ones(n), "full")[: len(c)]
    rng = ta.rolling_max(h, n) - ta.rolling_min(low, n)
    out = 100 * np.log10(s / np.where(rng > 0, rng, np.nan)) / np.log10(n)
    out[: n] = np.nan
    return out


_F: dict = {}


def feats():
    if _F:
        return _F
    t15 = engine.data("gold")[15][0].astype(np.int64)
    t5, b5, a5, _ = engine.data("gold")[5]
    mid = (b5 + a5) / 2
    for tf in (15, 60):
        kt, _, kh, kl, kc = _resample(t5, mid[:, 0], mid[:, 1], mid[:, 2], mid[:, 3], tf)
        idx = np.searchsorted(kt + tf * 60, t15, side="right") - 1
        ok = idx >= 0
        ii = np.maximum(idx, 0)
        for n in (10, 20):
            _F[f"er{n}_{tf}"] = np.where(ok, er(kc, n)[ii], np.nan)
        _F[f"chop14_{tf}"] = np.where(ok, chop(kh, kl, kc)[ii], np.nan)
    return _F


def make_gate(cfg):
    kind, n, tf, thr, mode = cfg
    f = feats()[f"{kind}{n}_{tf}"]
    # trending regime: high ER or low CHOP -> reduce (mean-reversion bot). "calm" variants reduce the opposite.
    bad = (f > thr) if kind == "er" else (f < thr)
    bad = np.where(np.isfinite(f), bad, False)
    w = 0.0 if mode == "skip" else 0.5
    g = np.where(bad, w, 1.0)
    return {"buy": g, "sell": g}


GRID = [("er", n, tf, thr, m) for n, tf, thr, m in itertools.product((10, 20), (15, 60), (0.3, 0.4, 0.5), ("skip", "half"))]
GRID += [("chop", 14, tf, thr, m) for tf, thr, m in itertools.product((15, 60), (38.2, 45.0), ("skip", "half"))]


def net(w, off=0, cfg=None):
    spec = {"window": w, "offset": off, "commission": True}
    if cfg:
        spec["kw"] = {"entry_gate": make_gate(cfg)}
    return engine.run(spec)


def tune(cfg):
    runs = [net("tune", o, cfg) for o in engine.TUNE_OFFSETS]
    return cfg, statistics.median(r["net_pnl"] for r in runs), runs[0]["trades_per_month"]


def full(cfg):
    held = net("oos", 0, cfg)
    starts = [net("oos", o, cfg)["net_pnl"] for o in engine.OFFSETS]
    folds = [net(f"wf{k}test", 0, cfg)["net_pnl"] for k in (1, 2, 3, 4)]
    return cfg, {"held_out": held["net_pnl"], "held_dd": held["max_dd_pct"], "tpm": held["trades_per_month"],
                 "starts": starts, "folds": folds}


if __name__ == "__main__":
    t0 = time.time()
    base = {"tune": statistics.median(net("tune", o)["net_pnl"] for o in engine.TUNE_OFFSETS),
            "held_out": net("oos")["net_pnl"],
            "starts": [net("oos", o)["net_pnl"] for o in engine.OFFSETS],
            "folds": [net(f"wf{k}test")["net_pnl"] for k in (1, 2, 3, 4)]}
    print("base", base, time.time() - t0, flush=True)
    with Pool(4) as p:
        tr = p.map(tune, GRID)
        fr = dict((tuple(c), r) for c, r in p.map(full, GRID))  # run all; grid is small
    rows = []
    for cfg, med, tpm in tr:
        r = fr[tuple(cfg)]
        hs = sum(a > b for a, b in zip(r["starts"], base["starts"]))
        wf = sum(a > b for a, b in zip(r["folds"], base["folds"]))
        ok = med > base["tune"] and r["held_out"] > base["held_out"] and hs >= 5 and wf >= 3
        rows.append({"cfg": list(cfg), "tune_median": med, "tune_tpm": tpm, **r, "starts_beat": f"{hs}/7",
                     "folds_beat": f"{wf}/4", "pass": bool(ok)})
    (HERE / "er_chop.json").write_text(json.dumps({"orders_sent": False, "baseline": base, "rows": rows}, indent=1))
    print("passes", sum(r["pass"] for r in rows), "of", len(rows), time.time() - t0)
