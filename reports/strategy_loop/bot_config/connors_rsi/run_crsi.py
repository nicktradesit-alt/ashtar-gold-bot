"""Connors RSI (TradingView default 3, 2, 100) as an entry gate or exit on the default bot. Research only: no orders.

CRSI = mean of RSI(close, 3), RSI(up/down streak, 2) and percentrank(1-bar % change, 100), on mid closes.
A trade is "stretched" when CRSI <= x for a buy or >= 100 - x for a sell.
  need: reduce unless stretched (fade only a stretched move).
  avoid: reduce when stretched (do not fade a move still running hard).
  exit L: close at the 15m close when CRSI >= L for a buy or <= 100 - L for a sell; SL and TP stay.
_half = half size, _skip = no trade. Gates use bars closed by the entry bar's open; warm-up leaves the default alone.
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
sys.path.insert(0, str(REPORTS / "indicator_research"))
import engine  # noqa: E402
import ta  # noqa: E402

from ashtar_bot.timeframes import aggregate_bidask  # noqa: E402

RULES = tuple(f"{r}_{w}" for r, w in itertools.product(("need", "avoid"), ("half", "skip")))
GRID = [("gate", tf, x, rule) for tf, x, rule in itertools.product((15, 60), (10, 20), RULES)]
GRID += [("exit", tf, level, "exit") for tf, level in itertools.product((15, 60), (70, 90))]
RANK = 100


def connors_rsi(c: np.ndarray) -> np.ndarray:
    """CRSI per bar, using that bar and earlier bars only. NaN until the percent rank window is full."""
    streak = np.zeros(c.shape[0])
    for i in range(1, c.shape[0]):
        if c[i] > c[i - 1]:
            streak[i] = max(streak[i - 1], 0) + 1
        elif c[i] < c[i - 1]:
            streak[i] = min(streak[i - 1], 0) - 1
    roc = np.r_[np.nan, np.diff(c) / c[:-1] * 100]
    rank = np.full(c.shape[0], np.nan)
    window = np.lib.stride_tricks.sliding_window_view(roc, RANK + 1)  # RANK previous values + current
    rank[RANK:] = (window[:, :-1] <= window[:, -1:]).sum(axis=1) * 100.0 / RANK
    rank[: RANK + 1] = np.nan  # the first window includes the undefined change of bar 0
    return (ta.rsi(c, 3) + ta.rsi(streak, 2) + rank) / 3


def closed_values(tf: int, known_after: int) -> np.ndarray:
    """CRSI of the last `tf` bar closed by (15m bar open + known_after seconds), per 15m bar."""
    t15, b15, a15, _ = engine.data("gold")[15]
    if tf == 15:
        t, bid, ask = t15, b15, a15
    else:
        t5, b5, a5, _ = engine.data("gold")[5]
        t, bid, ask, _ = aggregate_bidask(t5, b5, a5, "1h")
    value = connors_rsi((bid[:, 3] + ask[:, 3]) / 2)
    j = np.searchsorted(t + tf * 60, t15 + known_after, side="right") - 1
    return np.where(j >= 0, value[np.maximum(j, 0)], np.nan)


def hooks(cand: tuple) -> dict:
    kind, tf, x, rule = cand
    if kind == "exit":
        v = closed_values(tf, 900)  # known at this 15m bar's close
        return {"exit_signal": (v >= x, v <= 100 - x)}  # NaN compares False
    v = closed_values(tf, 0)  # known at this 15m bar's open
    mode, size = rule.split("_")
    w = 0.0 if size == "skip" else 0.5
    out = {}
    for side, stretched in (("buy", v <= x), ("sell", v >= 100 - x)):
        reduce = ~stretched if mode == "need" else stretched
        out[side] = np.where(reduce & np.isfinite(v), w, 1.0)
    return {"entry_gate": out}


def label(cand: tuple) -> str:
    kind, tf, x, rule = cand
    return f"{tf}m exit {x}" if kind == "exit" else f"{tf}m x{x} {rule}"


def evaluate(cand: tuple | None) -> dict:
    kw = {} if cand is None else hooks(cand)

    def run(win: str, offset: int = 0) -> dict:
        return engine.run({"window": win, "offset": offset, "commission": True, "kw": kw})

    tune = [run("tune", o) for o in engine.TUNE_OFFSETS]
    held = run("oos")
    return {
        "setting": "default" if cand is None else label(cand),
        "tune_median": statistics.median(r["net_pnl"] for r in tune),
        "tune_runs": [r["net_pnl"] for r in tune],
        "tune_trades": tune[0]["trades"],
        "held_out": {x: held[x] for x in ("net_pnl", "trades", "win_rate", "max_dd_pct", "halted")},
        "held_out_starts": [run("oos", o)["net_pnl"] for o in engine.OFFSETS],
        "folds": [run(f"wf{i}test")["net_pnl"] for i in (1, 2, 3, 4)],
    }


def check_causal() -> None:
    """CRSI on a truncated series must equal CRSI on the full series."""
    _, bid, ask, _ = engine.data("gold")[15]
    c = (bid[:, 3] + ask[:, 3]) / 2
    full = connors_rsi(c)
    for n in (500, 7000, c.shape[0] - 1):
        assert np.allclose(connors_rsi(c[:n]), full[:n], equal_nan=True), n
    assert np.nanmin(full) >= 0 and np.nanmax(full) <= 100


def main() -> None:
    check_causal()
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
    (HERE / "crsi.json").write_text(json.dumps(out, indent=1) + "\n")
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
