"""WaveTrend Oscillator (LazyBear) as a gate or exit on the default bot. Research only: no orders.

WaveTrend on mid bars: ap = hlc3; esa = EMA(ap, n1); d = EMA(|ap - esa|, n1); ci = (ap - esa) / (0.015 d);
wt1 = EMA(ci, n2); wt2 = SMA(wt1, 4). Level 53 is the script's second overbought / oversold line.

Gates use the last indicator bar closed by the entry bar's open:
  stretch_half / stretch_skip: half size / skip unless wt1 is stretched against the trade (buy: wt1 <= -53).
  turn_half / turn_skip: half size / skip unless wt1 has turned the trade's way (buy: wt1 > wt2).
Exit: close at the 15m bar close when an opposite cross completes in the extreme zone
(long: wt1 crosses below wt2 with wt1 >= 53; mirror for a short). SL and TP stay.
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

PARAMS = ((10, 21), (9, 12))  # (channel, average): LazyBear default and a faster one
RULES = ("stretch_half", "stretch_skip", "turn_half", "turn_skip", "exit")
GRID = [(n1, n2, tf, rule) for (n1, n2), tf, rule in itertools.product(PARAMS, (15, 60), RULES)]
LEVEL = 53.0


def ema(x: np.ndarray, n: int) -> np.ndarray:
    out = np.empty_like(x)
    out[0] = x[0]
    k = 2.0 / (n + 1)
    for i in range(1, x.shape[0]):
        out[i] = out[i - 1] + k * (x[i] - out[i - 1])
    return out


def wavetrend(h: np.ndarray, low: np.ndarray, c: np.ndarray, n1: int, n2: int) -> tuple[np.ndarray, np.ndarray]:
    ap = (h + low + c) / 3
    esa = ema(ap, n1)
    d = ema(np.abs(ap - esa), n1)
    ci = np.where(d > 0, (ap - esa) / (0.015 * np.where(d > 0, d, 1.0)), 0.0)
    wt1 = ema(ci, n2)
    wt2 = np.full_like(wt1, np.nan)
    wt2[3:] = np.convolve(wt1, np.ones(4) / 4, mode="valid")
    warm = 5 * max(n1, n2)
    wt1[:warm], wt2[:warm] = np.nan, np.nan
    return wt1, wt2


def bars(tf: int) -> tuple[np.ndarray, np.ndarray]:
    """Open times and mid OHLC of the indicator timeframe."""
    if tf == 15:
        t, bid, ask, _ = engine.data("gold")[15]
    else:
        t5, b5, a5, _ = engine.data("gold")[5]
        t, bid, ask, _ = aggregate_bidask(t5, b5, a5, "1h")
    return t, (bid + ask) / 2


def hooks(cand: tuple) -> dict:
    n1, n2, tf, rule = cand
    t15 = engine.data("gold")[15][0]
    t, mid = bars(tf)
    wt1, wt2 = wavetrend(mid[:, 1], mid[:, 2], mid[:, 3], n1, n2)
    if rule == "exit":
        before1 = np.concatenate([[np.nan], wt1[:-1]])
        before2 = np.concatenate([[np.nan], wt2[:-1]])
        down = (wt1 < wt2) & (before1 >= before2) & (wt1 >= LEVEL)
        up = (wt1 > wt2) & (before1 <= before2) & (wt1 <= -LEVEL)
        # fire once, on the 15m bar at whose close the indicator bar first counts as closed
        j = np.searchsorted(t + tf * 60, t15 + 900, side="right") - 1
        new = (j >= 0) & (j != np.concatenate([[-1], j[:-1]]))
        k = np.maximum(j, 0)
        return {"exit_signal": (new & down[k], new & up[k])}
    j = np.searchsorted(t + tf * 60, t15, side="right") - 1
    k = np.maximum(j, 0)
    v1 = np.where(j >= 0, wt1[k], np.nan)
    v2 = np.where(j >= 0, wt2[k], np.nan)
    mode, size = rule.split("_")
    w = 0.0 if size == "skip" else 0.5
    if mode == "stretch":
        ok = {"buy": v1 <= -LEVEL, "sell": v1 >= LEVEL}
    else:
        ok = {"buy": v1 > v2, "sell": v1 < v2}
    unknown = ~np.isfinite(v1) | ~np.isfinite(v2)  # warm-up: leave the default alone
    return {"entry_gate": {side: np.where(m | unknown, 1.0, w) for side, m in ok.items()}}


def evaluate(cand: tuple | None) -> dict:
    kw = {} if cand is None else hooks(cand)

    def run(win: str, offset: int = 0, keep: bool = False) -> dict:
        return engine.run({"window": win, "offset": offset, "commission": True, "kw": kw, "keep": keep})

    tune = [run("tune", o) for o in engine.TUNE_OFFSETS]
    held = run("oos")
    return {
        "setting": "default" if cand is None else f"{cand[0]}/{cand[1]} {cand[2]}m {cand[3]}",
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
    (HERE / "wavetrend.json").write_text(json.dumps(out, indent=1) + "\n")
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
