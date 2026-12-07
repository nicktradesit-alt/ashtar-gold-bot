"""Squeeze Momentum (TTM-style) and Hull MA slope gates on the default bot's 15m entries.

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
sys.path.insert(0, str(HERE.parents[2] / "indicator_research"))
import engine  # noqa: E402
import ta  # noqa: E402


def wma(x, n):
    w = np.arange(1, n + 1, dtype=float)
    out = np.full(len(x), np.nan)
    for i in range(n - 1, len(x)):
        out[i] = (x[i - n + 1:i + 1] * w).sum() / w.sum()
    return out


def hma(x, n):
    h = n // 2
    s = int(np.sqrt(n))
    raw = 2 * wma(x, h) - wma(x, n)
    return wma(np.nan_to_num(raw, nan=0.0), s) * np.where(np.isnan(wma(x, n)), np.nan, 1)


def linreg_last(x, n):
    out = np.full(len(x), np.nan)
    t = np.arange(n, dtype=float)
    tm = t.mean()
    den = ((t - tm) ** 2).sum()
    for i in range(n - 1, len(x)):
        y = x[i - n + 1:i + 1]
        if np.isnan(y).any():
            continue
        b = ((t - tm) * (y - y.mean())).sum() / den
        out[i] = y.mean() + b * (n - 1 - tm)
    return out


def squeeze(h, lo, c, n=20):
    basis = ta.sma(c, n)
    dev = 2.0 * ta.rolling_std(c, n)
    a = ta.sma(ta.true_range(h, lo, c), n)
    on = (basis + dev < basis + 1.5 * a) & (basis - dev > basis - 1.5 * a)
    mid = ((ta.rolling_max(h, n) + ta.rolling_min(lo, n)) / 2 + basis) / 2
    mom = linreg_last(c - mid, n)
    return on.astype(float), mom


def feats():
    t, b, a, _ = engine.data("gold")[15]
    mid = (b + a) / 2
    h, lo, c = mid[:, 1], mid[:, 2], mid[:, 3]
    shift = lambda x: np.r_[np.nan, x[:-1]]  # noqa: E731  value at i from bars < i
    on, mom = squeeze(h, lo, c)
    atr = ta.atr(h, lo, c, 14)
    hm = hma(c, 21)
    return {"sq_on": shift(on), "mom": shift(mom), "dmom": shift(np.r_[np.nan, np.diff(mom)]),
            "hslope": shift(np.r_[np.nan, np.diff(hm)] / atr)}


F = feats()
GRID = []
for w in (0.0, 0.5):
    GRID.append(("sq_on", 1, w))             # skip/half during squeeze
    GRID.append(("mom_fade", 0, w))          # momentum still pushing against trade (buy: mom falling)
    GRID.append(("mom_neg", 0, w))           # buy while mom<0 / sell while mom>0 (momentum with the band break)
    for thr in (0.1, 0.25):
        GRID.append(("hma_against", thr, w))  # HMA21 slope against the fade by > thr ATR/bar


def gate(spec):
    key, thr, w = spec
    n = len(F["mom"])
    buy = np.ones(n)
    sell = np.ones(n)
    if key == "sq_on":
        bad = F["sq_on"] == 1
        buy = np.where(bad, w, 1.0); sell = buy.copy()
    elif key == "mom_fade":
        d = F["dmom"]
        buy = np.where(np.isfinite(d) & (d < 0), w, 1.0)
        sell = np.where(np.isfinite(d) & (d > 0), w, 1.0)
    elif key == "mom_neg":
        m = F["mom"]
        buy = np.where(np.isfinite(m) & (m < 0), w, 1.0)
        sell = np.where(np.isfinite(m) & (m > 0), w, 1.0)
    else:
        s = F["hslope"]
        buy = np.where(np.isfinite(s) & (s < -thr), w, 1.0)
        sell = np.where(np.isfinite(s) & (s > thr), w, 1.0)
    return {"buy": buy, "sell": sell}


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
    (HERE / "squeeze_hma.json").write_text(json.dumps({"orders_sent": False, "baseline": base, "grid": rows[1:]},
                                                      indent=1, default=str))
    print("BASE", base["tune_median"], base["held_out"], base["wf_test"])
    for r in rows[1:]:
        print(r["spec"], round(r["tune_median"]), round(r["held_out"]), f'{r["starts_beat"]}/7',
              f'{r["folds_beat"]}/4', r["pass"])
