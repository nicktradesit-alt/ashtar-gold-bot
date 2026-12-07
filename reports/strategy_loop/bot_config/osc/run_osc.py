"""Stochastic RSI, Williams %R and Vortex gates on the default bot's 15m entries (research only, no orders).

Gate at entry bar i uses only bars closed before i. Same protocol as the other bot_config studies.
For a buy, "stretched" = oscillator oversold (StochRSI/%R-scaled below lvl) ; sell mirrored.
require = only trade when stretched (skip/half otherwise); avoid = skip/half when stretched.
Vortex: "against" = VI- > VI+ for a buy (VI+ > VI- for a sell), i.e. trend pointing against the fade.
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
sys.path.insert(0, str(HERE.parents[2] / "ema_grid"))
sys.path.insert(0, str(HERE.parents[2] / "indicator_research"))
import engine  # noqa: E402
import ta  # noqa: E402

T, B, A, _ = engine.data("gold")[15]
H, LO, C = ((B[:, k] + A[:, k]) / 2 for k in (1, 2, 3))


def prev(x):
    out = np.full(len(x), np.nan)
    out[1:] = x[:-1]
    return out


def stochrsi(n=14, k=3):
    r = np.nan_to_num(ta.rsi(C, n), nan=50.0)
    lo, hi = ta.rolling_min(r, n), ta.rolling_max(r, n)
    with np.errstate(divide="ignore", invalid="ignore"):
        s = 100 * (r - lo) / (hi - lo)
    s = np.nan_to_num(s, nan=50.0)
    return np.convolve(s, np.ones(k) / k)[: len(s)]  # 0-100, low = oversold


def willr(n):  # scaled 0-100, low = oversold (i.e. %R + 100)
    hh, ll = ta.rolling_max(H, n), ta.rolling_min(LO, n)
    with np.errstate(divide="ignore", invalid="ignore"):
        return 100 * (C - ll) / (hh - ll)


def vortex(n):
    vmp = np.abs(H[1:] - LO[:-1])
    vmm = np.abs(LO[1:] - H[:-1])
    tr = ta.true_range(H, LO, C)[1:]
    cs = lambda v: np.concatenate([[0], np.cumsum(np.nan_to_num(v))])  # noqa: E731
    s = lambda v: (cs(v)[n:] - cs(v)[:-n])  # noqa: E731
    with np.errstate(divide="ignore", invalid="ignore"):
        vip, vim = s(vmp) / s(tr), s(vmm) / s(tr)
    out_p = np.full(len(C), np.nan)
    out_m = np.full(len(C), np.nan)
    out_p[n:], out_m[n:] = vip, vim
    return out_p, out_m


GRID = []
for lvl, rule in itertools.product((20, 30), ("require_skip", "require_half", "avoid_skip", "avoid_half")):
    GRID.append(("stochrsi", 14, lvl, rule))
for n, rule in itertools.product((14, 28), ("require_skip", "require_half", "avoid_skip", "avoid_half")):
    GRID.append(("willr", n, 20, rule))
for n, rule in itertools.product((14, 28), ("against_skip", "against_half")):
    GRID.append(("vortex", n, 0, rule))


def gate_for(cfg):
    kind, n, lvl, rule = cfg
    w = 0.0 if rule.endswith("skip") else 0.5
    if kind == "vortex":
        vp, vm = (prev(x) for x in vortex(n))
        buy_bad, sell_bad = vm > vp, vp > vm
        return {"buy": np.where(buy_bad, w, 1.0), "sell": np.where(sell_bad, w, 1.0)}
    osc = prev(stochrsi(n) if kind == "stochrsi" else willr(n))
    buy_s, sell_s = osc < lvl, osc > 100 - lvl
    if rule.startswith("require"):
        return {"buy": np.where(buy_s, 1.0, w), "sell": np.where(sell_s, 1.0, w)}
    return {"buy": np.where(buy_s, w, 1.0), "sell": np.where(sell_s, w, 1.0)}


def score(g):
    kw = {"entry_gate": g} if g is not None else {}
    net = lambda win, off=0: engine.run({"window": win, "offset": off, "commission": True, "kw": kw})  # noqa: E731
    held = net("oos")
    return {"tune_median": statistics.median(net("tune", o)["net_pnl"] for o in engine.TUNE_OFFSETS),
            "held_out": held["net_pnl"], "held_out_tpm": held["trades_per_month"], "held_out_dd": held["max_dd_pct"],
            "held_out_starts": [net("oos", o)["net_pnl"] for o in engine.OFFSETS],
            "wf_test": [net(f"wf{k}test")["net_pnl"] for k in (1, 2, 3, 4)]}


def one(cfg):
    r = score(None if cfg is None else gate_for(cfg))
    r["cfg"] = cfg
    return r


def main():
    with Pool(4) as p:
        res = p.map(one, [None, *GRID], chunksize=1)
    base = res[0]
    for r in res[1:]:
        hs = sum(a > b for a, b in zip(r["held_out_starts"], base["held_out_starts"], strict=True))
        wf = sum(a > b for a, b in zip(r["wf_test"], base["wf_test"], strict=True))
        r["checks"] = {"tune": r["tune_median"] > base["tune_median"], "held_out": r["held_out"] > base["held_out"],
                       "starts": f"{hs}/7", "folds": f"{wf}/4"}
        r["checks"]["pass"] = bool(r["checks"]["tune"] and r["checks"]["held_out"] and hs >= 5 and wf >= 3)
        print(r["cfg"], round(r["tune_median"]), round(r["held_out"]), r["held_out_tpm"], r["checks"], flush=True)
    print("baseline", base["tune_median"], base["held_out"], base["wf_test"])
    (HERE / "osc.json").write_text(json.dumps({"orders_sent": False, "baseline": base, "grid": res[1:]}, indent=1))


if __name__ == "__main__":
    main()
