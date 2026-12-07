"""Fisher Transform and Donchian position gates on the default bot's 15m entries (research only, no orders).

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


def fisher(n):
    hl = (H + LO) / 2
    hh, ll = ta.rolling_max(hl, n), ta.rolling_min(hl, n)
    with np.errstate(divide="ignore", invalid="ignore"):
        x = np.nan_to_num(2 * ((hl - ll) / (hh - ll) - 0.5), nan=0.0)
    out = np.zeros(len(C)); v = 0.0; f = 0.0
    for i in range(len(C)):
        v = 0.33 * x[i] + 0.67 * v  # x = 2*(pos-0.5), so 0.33*x == 0.66*(pos-0.5)
        v = min(max(v, -0.999), 0.999)
        f = 0.5 * np.log((1 + v) / (1 - v)) + 0.5 * f
        out[i] = f
    out[:n] = 0.0
    return out  # low = oversold


def donchian_pos(n):
    hh, ll = ta.rolling_max(H, n), ta.rolling_min(LO, n)
    with np.errstate(divide="ignore", invalid="ignore"):
        return np.nan_to_num((C - ll) / (hh - ll), nan=0.5)  # 0 = at range low


GRID = []
for kind, n, lvl in (("fisher", 9, 1.5), ("fisher", 18, 1.5), ("donch", 20, 0.2), ("donch", 50, 0.2)):
    for rule in ("require_skip", "require_half", "avoid_skip", "avoid_half"):
        GRID.append((kind, n, lvl, rule))


def gate_for(cfg):
    kind, n, lvl, rule = cfg
    w = 0.0 if rule.endswith("skip") else 0.5
    if kind == "fisher":
        o = prev(fisher(n)); buy_s, sell_s = o < -lvl, o > lvl
    else:
        o = prev(donchian_pos(n)); buy_s, sell_s = o < lvl, o > 1 - lvl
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
    (HERE / "fisher_donchian.json").write_text(json.dumps({"orders_sent": False, "baseline": base, "grid": res[1:]}, indent=1))


if __name__ == "__main__":
    main()
