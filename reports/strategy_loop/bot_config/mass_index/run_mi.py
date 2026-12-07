"""Mass Index (Dorsey) as an entry gate on the default bot. Research only: no orders.

MI = 25-bar sum of EMA(high - low, 9) / EMA(EMA(high - low, 9), 9) on 15m or 1h mid bars. It has no
direction; it rises when ranges widen. Gates use the last indicator bar closed by the entry bar's open:
  avoid26.5 / avoid27: reduce when MI >= the level (ranges expanding).
  need25 / need26: reduce unless MI >= the level.
  bulge8 / bulge24: reduce unless a reversal bulge (MI above 27, then back below 26.5) completed in the
  last 8 / 24 indicator bars.
_half = half size, _skip = no trade.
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
import engine  # noqa: E402

from ashtar_bot.timeframes import aggregate_bidask  # noqa: E402

RULES = tuple(f"{r}_{w}" for r, w in itertools.product(
    ("avoid26.5", "avoid27", "need25", "need26", "bulge8", "bulge24"), ("half", "skip")))
GRID = list(itertools.product((15, 60), RULES))


def ema(x: np.ndarray, n: int) -> np.ndarray:
    out = np.empty_like(x)
    out[0] = x[0]
    k = 2.0 / (n + 1)
    for i in range(1, x.shape[0]):
        out[i] = out[i - 1] + k * (x[i] - out[i - 1])
    return out


def mass_index(h: np.ndarray, low: np.ndarray) -> np.ndarray:
    e1 = ema(h - low, 9)
    e2 = ema(e1, 9)
    ratio = np.where(e2 > 0, e1 / np.where(e2 > 0, e2, 1.0), 1.0)
    out = np.full(ratio.shape[0], np.nan)
    out[24:] = np.convolve(ratio, np.ones(25), mode="valid")
    out[:100] = np.nan  # warm-up
    return out


def bulge_done(mi: np.ndarray) -> np.ndarray:
    """True on the bar where MI falls back below 26.5 after having been above 27."""
    out = np.zeros(mi.shape[0], dtype=bool)
    armed = False
    for i, v in enumerate(mi):
        if v > 27.0:
            armed = True
        elif armed and v < 26.5:
            out[i], armed = True, False
    return out


def bars(tf: int) -> tuple[np.ndarray, np.ndarray]:
    """Open times and mid OHLC of the indicator timeframe."""
    if tf == 15:
        t, bid, ask, _ = engine.data("gold")[15]
    else:
        t5, b5, a5, _ = engine.data("gold")[5]
        t, bid, ask, _ = aggregate_bidask(t5, b5, a5, "1h")
    return t, (bid + ask) / 2


def hooks(cand: tuple) -> dict:
    tf, rule = cand
    t15 = engine.data("gold")[15][0]
    t, mid = bars(tf)
    mi = mass_index(mid[:, 1], mid[:, 2])
    name, size = rule.split("_")
    j = np.searchsorted(t + tf * 60, t15, side="right") - 1
    k = np.maximum(j, 0)
    value = np.where(j >= 0, mi[k], np.nan)
    if name.startswith("avoid"):
        ok = value < float(name[5:])
    elif name.startswith("need"):
        ok = value >= float(name[4:])
    else:
        n = int(name[5:])
        done = bulge_done(mi).astype(int)
        recent = np.convolve(done, np.ones(n, dtype=int))[: done.shape[0]] > 0
        ok = (j >= 0) & recent[k]
    ok = ok | ~np.isfinite(value)  # warm-up: leave the default alone
    weights = np.where(ok, 1.0, 0.0 if size == "skip" else 0.5)
    return {"entry_gate": {"buy": weights, "sell": weights.copy()}}


def evaluate(cand: tuple | None) -> dict:
    kw = {} if cand is None else hooks(cand)

    def run(win: str, offset: int = 0, keep: bool = False) -> dict:
        return engine.run({"window": win, "offset": offset, "commission": True, "kw": kw, "keep": keep})

    tune = [run("tune", o) for o in engine.TUNE_OFFSETS]
    held = run("oos")
    return {
        "setting": "default" if cand is None else f"{cand[0]}m {cand[1]}",
        "tune_median": statistics.median(r["net_pnl"] for r in tune),
        "tune_runs": [r["net_pnl"] for r in tune],
        "tune_trades": tune[0]["trades"],
        "held_out": {x: held[x] for x in ("net_pnl", "trades", "win_rate", "max_dd_pct", "halted")},
        "held_out_starts": [run("oos", o)["net_pnl"] for o in engine.OFFSETS],
        "folds": [run(f"wf{i}test")["net_pnl"] for i in (1, 2, 3, 4)],
    }


def main() -> None:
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
    out = {"orders_sent": False, "default": base, "grid": rows}
    (HERE / "mass_index.json").write_text(json.dumps(out, indent=1) + "\n")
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
