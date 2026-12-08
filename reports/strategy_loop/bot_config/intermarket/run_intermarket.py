"""Nasdaq 100 as an intermarket filter on the default gold bot. Research only: no broker, no orders.

TradingView-style "Correlation Coefficient" and rate-of-change against a second symbol, on 1h mid closes of
XAUUSD and the Nasdaq 100 CFD (both Dukascopy), using only the hours both have bars. r = 1h log returns.

corr<n>:  Pearson correlation of the last n gold and Nasdaq returns.
  pos       reduce entries while corr > +0.3
  neg       reduce entries while corr < -0.3
  coupled   reduce entries while |corr| > 0.3
  decoupled reduce entries while |corr| < 0.1
mom<L>:   z = L-bar Nasdaq log change / (std of the last 120 Nasdaq returns * sqrt(L)).
  headwind  reduce a gold buy while z > 1, a sell while z < -1
  tailwind  reduce a gold buy while z < -1, a sell while z > 1 (reverse control)
  shock     reduce both sides while |z| > 2
_half = half size, _skip = no trade. Values come from 1h bars closed by the 15m entry bar's open; if the last such
bar closed more than 3 hours earlier (weekend, holiday, data gap) the gate does nothing.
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
REPORTS = HERE.parents[2]
sys.path.insert(0, str(REPORTS / "ema_grid"))
import engine  # noqa: E402

from ashtar_bot.timeframes import aggregate_bidask  # noqa: E402

CORR_MODES = ("pos", "neg", "coupled", "decoupled")
MOM_MODES = ("headwind", "tailwind", "shock")
GRID = [(f"corr{n}", m, s) for n, m, s in itertools.product((24, 120), CORR_MODES, ("half", "skip"))]
GRID += [(f"mom{n}", m, s) for n, m, s in itertools.product((4, 24), MOM_MODES, ("half", "skip"))]
STALE = 3 * 3600


def hourly(instr: str) -> tuple[np.ndarray, np.ndarray]:
    """(1h open times, mid close)."""
    t5, b5, a5, _ = engine.data(instr)[5]
    t, bid, ask, _ = aggregate_bidask(t5, b5, a5, "1h")
    return t, (bid[:, 3] + ask[:, 3]) / 2


def common() -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    tg, g = hourly("gold")
    tn, n = hourly("nas100")
    t, i, j = np.intersect1d(tg, tn, return_indices=True)
    return t, g[i], n[j]


def features(gold: np.ndarray, nas: np.ndarray) -> dict[str, np.ndarray]:
    rg = np.r_[np.nan, np.diff(np.log(gold))]
    rn = np.r_[np.nan, np.diff(np.log(nas))]
    out = {}
    for n in (24, 120):
        c = np.full(gold.shape[0], np.nan)
        for k in range(n, gold.shape[0]):
            x, y = rg[k - n + 1 : k + 1], rn[k - n + 1 : k + 1]
            if x.std() > 0 and y.std() > 0:
                c[k] = np.corrcoef(x, y)[0, 1]
        out[f"corr{n}"] = c
    sd = np.full(gold.shape[0], np.nan)
    for k in range(120, gold.shape[0]):
        sd[k] = rn[k - 119 : k + 1].std()
    for n in (4, 24):
        change = np.full(gold.shape[0], np.nan)
        change[n:] = np.log(nas[n:] / nas[:-n])
        out[f"mom{n}"] = change / (sd * np.sqrt(n))
    return out


def flags(mode: str, x: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """(reduce buy, reduce sell). NaN compares False, so unknown values never reduce."""
    if mode == "pos":
        a = x > 0.3
    elif mode == "neg":
        a = x < -0.3
    elif mode == "coupled":
        a = np.abs(x) > 0.3
    elif mode == "decoupled":
        a = np.abs(x) < 0.1
    elif mode == "shock":
        a = np.abs(x) > 2
    elif mode == "headwind":
        return x > 1, x < -1
    else:
        return x < -1, x > 1
    return a, a


def aligned(t: np.ndarray, values: np.ndarray, entry_open: np.ndarray) -> np.ndarray:
    closes = t + 3600
    j = np.searchsorted(closes, entry_open, side="right") - 1
    ok = (j >= 0) & (entry_open - closes[np.maximum(j, 0)] <= STALE)
    return np.where(ok, values[np.maximum(j, 0)], np.nan)


_F: tuple | None = None


def cache() -> tuple:
    global _F
    if _F is None:
        t, g, n = common()
        _F = (t, features(g, n))
    return _F


def hooks(cand: tuple) -> dict:
    name, mode, size = cand
    t, feats = cache()
    buy, sell = flags(mode, aligned(t, feats[name], engine.data("gold")[15][0]))
    w = 0.0 if size == "skip" else 0.5
    return {"entry_gate": {"buy": np.where(buy, w, 1.0), "sell": np.where(sell, w, 1.0)}}


def evaluate(cand: tuple | None) -> dict:
    kw = {} if cand is None else hooks(cand)

    def run(win: str, offset: int = 0) -> dict:
        return engine.run({"window": win, "offset": offset, "commission": True, "kw": kw})

    tune = [run("tune", o) for o in engine.TUNE_OFFSETS]
    held = run("oos")
    return {
        "setting": "default" if cand is None else f"{cand[0]} {cand[1]}_{cand[2]}",
        "tune_median": statistics.median(r["net_pnl"] for r in tune),
        "tune_runs": [r["net_pnl"] for r in tune],
        "tune_trades": tune[0]["trades"],
        "held_out": {x: held[x] for x in ("net_pnl", "trades", "win_rate", "max_dd_pct", "halted")},
        "held_out_starts": [run("oos", o)["net_pnl"] for o in engine.OFFSETS],
        "folds": [run(f"wf{i}test")["net_pnl"] for i in (1, 2, 3, 4)],
    }


def check_data() -> dict:
    """No-lookahead check (truncated series gives the same values) and how often each rule is active."""
    t, g, n = common()
    full = features(g, n)
    for cut in (500, t.shape[0] // 2, t.shape[0] - 1):
        part = features(g[:cut], n[:cut])
        assert all(np.allclose(part[k], full[k][:cut], equal_nan=True) for k in full), cut
    opens = engine.data("gold")[15][0]
    info = {"common_hours": int(t.shape[0]), "gold_hours": int(hourly("gold")[0].shape[0]),
            "nas_hours": int(hourly("nas100")[0].shape[0]),
            "share_unknown_corr24": round(float(np.isnan(aligned(t, full["corr24"], opens)).mean()), 3), "active": {}}
    for name, mode, _ in GRID[::2]:
        buy, sell = flags(mode, aligned(t, full[name], opens))
        info["active"][f"{name} {mode}"] = [round(float(buy.mean()), 3), round(float(sell.mean()), 3)]
    return info


def main() -> None:
    info = check_data()
    print(info, file=sys.stderr)
    base = evaluate(None)
    with Pool(2) as pool:
        rows = pool.map(evaluate, GRID, chunksize=1)
    for r in rows:
        starts = sum(a > b for a, b in zip(r["held_out_starts"], base["held_out_starts"], strict=True))
        folds = sum(a > b for a, b in zip(r["folds"], base["folds"], strict=True))
        r["starts_beat"], r["folds_beat"] = starts, folds
        r["pass"] = bool(r["tune_median"] > base["tune_median"]
                         and r["held_out"]["net_pnl"] > base["held_out"]["net_pnl"]
                         and starts >= 5 and folds >= 3)
    out = {"orders_sent": False, "data": info, "default": base, "grid": rows}
    (HERE / "intermarket.json").write_text(json.dumps(out, indent=1) + "\n")
    print("| Setting | Tune median | Held-out | Held-out max DD % | Starts beat | Folds beat | Folds (net $) |"
          " Trades tune/held | Pass |")
    print("|---|---|---|---|---|---|---|---|---|")
    for r in [base, *rows]:
        h = r["held_out"]
        starts = f"{r['starts_beat']}/7" if "starts_beat" in r else "-"
        folds = f"{r['folds_beat']}/4" if "folds_beat" in r else "-"
        verdict = "PASS" if r.get("pass") else ("no" if "pass" in r else "-")
        print(f"| {r['setting']} | {r['tune_median']:,.0f} | {h['net_pnl']:,.0f} | {h['max_dd_pct']} | "
              f"{starts} | {folds} | {' / '.join(f'{x:,.0f}' for x in r['folds'])} | "
              f"{r['tune_trades']}/{h['trades']} | {verdict} |")


if __name__ == "__main__":
    main()
