"""Bot-config experiment 1: Kaufman Efficiency Ratio and Choppiness Index as regime gates on the default
bot's 15m entries (backtest only, no broker). Protocol as reports/ict_study/run_ict.py: tune median of 7
starts, held-out, 7 held-out starts, 4 walk-forward test folds. Values use bars closed before the entry bar."""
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

t, b, a, _ = engine.data("gold")[15]
mid = (b + a) / 2
O, H, L, C = mid[:, 0], mid[:, 1], mid[:, 2], mid[:, 3]


def shift1(x):
    o = np.full_like(x, np.nan)
    o[1:] = x[:-1]
    return o


def ker(n):
    ch = np.abs(C - np.roll(C, n))
    vol = np.convolve(np.abs(np.diff(C, prepend=C[0])), np.ones(n), "full")[: len(C)]
    r = ch / np.where(vol > 0, vol, np.nan)
    r[:n] = np.nan
    return r


def chop(n):
    pc = np.roll(C, 1)
    tr = np.maximum(H - L, np.maximum(np.abs(H - pc), np.abs(L - pc)))
    s = np.convolve(tr, np.ones(n), "full")[: len(C)]
    hh = np.array([H[max(0, i - n + 1): i + 1].max() for i in range(len(C))])
    ll = np.array([L[max(0, i - n + 1): i + 1].min() for i in range(len(C))])
    r = 100 * np.log10(s / (hh - ll)) / np.log10(n)
    r[:n] = np.nan
    return r


def gate_for(kind, n, thr, mode):
    x = shift1(ker(n) if kind == "ER" else chop(n))
    # ER high = trending, CHOP low = trending; "bad" = trending (the default is a band-reversal bot)
    bad = (x > thr) if kind == "ER" else (x < thr)
    w = 0.0 if mode == "skip" else 0.5
    g = np.where(bad, w, 1.0)
    return {"buy": g, "sell": g}


GRID = [("ER", n, th, m) for n in (20, 40, 80) for th in (0.25, 0.35, 0.5) for m in ("skip", "half")] + \
       [("CHOP", n, th, m) for n in (14, 28) for th in (45.0, 55.0) for m in ("skip", "half")]


def net(spec, g):
    return engine.run({"commission": True, "kw": {"entry_gate": g}, **spec})["net_pnl"]


def base_row():
    return {
        "tune": [engine.run({"window": "tune", "offset": o, "commission": True})["net_pnl"] for o in engine.TUNE_OFFSETS],
        "held": engine.run({"window": "oos", "commission": True})["net_pnl"],
        "starts": [engine.run({"window": "oos", "offset": o, "commission": True})["net_pnl"] for o in engine.OFFSETS],
        "folds": [engine.run({"window": f"wf{k}test", "commission": True})["net_pnl"] for k in (1, 2, 3, 4)],
    }


def one(cfg):
    g = gate_for(*cfg)
    return {
        "cfg": cfg,
        "blocked_frac": float((g["buy"] < 1).mean()),
        "tune": [net({"window": "tune", "offset": o}, g) for o in engine.TUNE_OFFSETS],
        "held": net({"window": "oos"}, g),
        "starts": [net({"window": "oos", "offset": o}, g) for o in engine.OFFSETS],
        "folds": [net({"window": f"wf{k}test"}, g) for k in (1, 2, 3, 4)],
    }


if __name__ == "__main__":
    base = base_row()
    with Pool(2) as p:
        rows = p.map(one, GRID)
    for r in rows:
        r["tune_median"] = statistics.median(r["tune"])
        hs = sum(x > y for x, y in zip(r["starts"], base["starts"]))
        wf = sum(x > y for x, y in zip(r["folds"], base["folds"]))
        r["starts_beat"], r["folds_beat"] = f"{hs}/7", f"{wf}/4"
        r["pass"] = bool(r["tune_median"] > statistics.median(base["tune"]) and r["held"] > base["held"] and hs >= 5 and wf >= 3)
    base["tune_median"] = statistics.median(base["tune"])
    (HERE / "er_chop.json").write_text(json.dumps({"baseline": base, "grid": rows}, indent=1))
    print("base tune_med", base["tune_median"], "held", base["held"], "folds", base["folds"])
    for r in rows:
        print(r["cfg"], round(r["blocked_frac"], 2), round(r["tune_median"]), round(r["held"]), r["starts_beat"], r["folds_beat"], r["pass"])
