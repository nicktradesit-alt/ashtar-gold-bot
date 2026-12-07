"""Aroon as an entry gate on the default bot. Research only: no orders.

TradingView definition: up = 100 * (n - bars since the highest high of the last n+1 bars) / n, down the
same for the lowest low, on 15m or 1h mid bars. For a buy, "with" = up and "against" = down (mirrored for
a sell). Gates use the last indicator bar closed by the entry bar's open:
  trend: reduce when with - against <= -50 (Aroon points strongly against the trade).
  need: reduce unless with - against <= -50 (trade full size only when it does).
  fresh: reduce when against = 100 (the last closed indicator bar made the adverse n-bar extreme).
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

RULES = tuple(f"{r}_{w}" for r, w in itertools.product(("trend", "need", "fresh"), ("half", "skip")))
GRID = list(itertools.product((15, 60), (14, 25), RULES))


def aroon(h: np.ndarray, low: np.ndarray, n: int) -> tuple[np.ndarray, np.ndarray]:
    """NaN during warm-up. Ties go to the most recent bar, as TradingView's highestbars does."""
    up = np.full(h.shape[0], np.nan)
    down = up.copy()
    wh = np.lib.stride_tricks.sliding_window_view(h, n + 1)[:, ::-1]
    wl = np.lib.stride_tricks.sliding_window_view(low, n + 1)[:, ::-1]
    up[n:] = 100.0 * (n - wh.argmax(axis=1)) / n
    down[n:] = 100.0 * (n - wl.argmin(axis=1)) / n
    return up, down


def bars(tf: int) -> tuple[np.ndarray, np.ndarray]:
    """Open times and mid OHLC of the indicator timeframe."""
    if tf == 15:
        t, bid, ask, _ = engine.data("gold")[15]
    else:
        t5, b5, a5, _ = engine.data("gold")[5]
        t, bid, ask, _ = aggregate_bidask(t5, b5, a5, "1h")
    return t, (bid + ask) / 2


def hooks(cand: tuple) -> dict:
    tf, n, rule = cand
    t15 = engine.data("gold")[15][0]
    t, mid = bars(tf)
    up, down = aroon(mid[:, 1], mid[:, 2], n)
    name, size = rule.split("_")
    j = np.searchsorted(t + tf * 60, t15, side="right") - 1
    k = np.maximum(j, 0)
    gate = {}
    for side, with_, against in (("buy", up, down), ("sell", down, up)):
        w = np.where(j >= 0, with_[k], np.nan)
        a = np.where(j >= 0, against[k], np.nan)
        if name == "trend":
            ok = (w - a) > -50.0
        elif name == "need":
            ok = (w - a) <= -50.0
        else:
            ok = a < 100.0
        ok = ok | ~np.isfinite(a)  # warm-up: leave the default alone
        gate[side] = np.where(ok, 1.0, 0.0 if size == "skip" else 0.5)
    return {"entry_gate": gate}


def evaluate(cand: tuple | None) -> dict:
    kw = {} if cand is None else hooks(cand)

    def run(win: str, offset: int = 0, keep: bool = False) -> dict:
        return engine.run({"window": win, "offset": offset, "commission": True, "kw": kw, "keep": keep})

    tune = [run("tune", o) for o in engine.TUNE_OFFSETS]
    held = run("oos")
    return {
        "setting": "default" if cand is None else f"{cand[0]}m n{cand[1]} {cand[2]}",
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
    (HERE / "aroon.json").write_text(json.dumps(out, indent=1) + "\n")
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
