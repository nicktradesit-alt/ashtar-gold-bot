"""Parabolic SAR as a gate, exit or stop on the default bot. Research only: no orders.

SAR follows the standard Wilder / TradingView `ta.sar(start, increment, max)` recursion on mid bars.
Gate (SAR direction from bars closed by the entry bar's open): `with_half` = half size when SAR points against
the trade side; `against_half` / `against_skip` = half size / skip when SAR already points the trade's way.
Exit: close at the 15m bar close when SAR flips against the position (SL and TP stay).
Stop: use the SAR that applies to the forming bar as the structural stop when it is on the stop side of the
fill and at least 0.5 ATR away (capped at 4 ATR); otherwise the default ATR stop is kept.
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

PARAMS = ((0.02, 0.2), (0.01, 0.1))  # (start = increment, max): TradingView default and a slower one
RULES = ("with_half", "against_half", "against_skip", "exit", "stop")
GRID = [(s, m, tf, rule) for (s, m), tf, rule in itertools.product(PARAMS, (15, 60), RULES)]


def psar(h: np.ndarray, low: np.ndarray, c: np.ndarray, step: float, cap: float) -> tuple[np.ndarray, np.ndarray]:
    """After each bar closes: direction (+1 / -1, 0 on the first bar) and the SAR for the next bar."""
    n = c.shape[0]
    direction = np.zeros(n)
    nxt = np.full(n, np.nan)
    up = bool(c[1] >= c[0])
    ep = max(h[0], h[1]) if up else min(low[0], low[1])
    sar = min(low[0], low[1]) if up else max(h[0], h[1])
    af = step
    for i in range(1, n):
        if i >= 2:
            sar = float(nxt[i - 1])
            if up and low[i] < sar:  # flip down
                up, sar, ep, af = False, max(ep, h[i]), low[i], step
            elif not up and h[i] > sar:  # flip up
                up, sar, ep, af = True, min(ep, low[i]), h[i], step
            elif up and h[i] > ep:
                ep, af = h[i], min(af + step, cap)
            elif not up and low[i] < ep:
                ep, af = low[i], min(af + step, cap)
        new = sar + af * (ep - sar)
        # the next SAR may not sit inside the last two bars' range
        new = min(new, low[i], low[i - 1]) if up else max(new, h[i], h[i - 1])
        direction[i] = 1.0 if up else -1.0
        nxt[i] = new
    return direction, nxt


def closed_values(step: float, cap: float, tf: int, known_after: int) -> tuple[np.ndarray, np.ndarray]:
    """Direction and next-bar SAR of the last `tf` bar closed by (15m open + known_after s), per 15m bar."""
    t15, b15, a15, _ = engine.data("gold")[15]
    if tf == 15:
        t, bid, ask = t15, b15, a15
    else:
        t5, b5, a5, _ = engine.data("gold")[5]
        t, bid, ask, _ = aggregate_bidask(t5, b5, a5, "1h")
    mid = (bid + ask) / 2
    direction, nxt = psar(mid[:, 1], mid[:, 2], mid[:, 3], step, cap)
    j = np.searchsorted(t + tf * 60, t15 + known_after, side="right") - 1
    k = np.maximum(j, 0)
    return np.where(j >= 0, direction[k], 0.0), np.where(j >= 0, nxt[k], np.nan)


def hooks(cand: tuple) -> dict:
    step, cap, tf, rule = cand
    if rule == "exit":
        d, _ = closed_values(step, cap, tf, 900)  # known at this 15m bar's close
        before = np.concatenate([[0.0], d[:-1]])
        return {"exit_signal": ((d == -1) & (before == 1), (d == 1) & (before == -1))}
    d, level = closed_values(step, cap, tf, 0)  # known at this 15m bar's open
    if rule == "stop":
        return {"stop_level_at": (np.where(d == 1, level, np.nan), np.where(d == -1, level, np.nan))}
    mode, size = rule.split("_")
    w = 0.0 if size == "skip" else 0.5
    out = {}
    for side, sign in (("buy", 1), ("sell", -1)):
        hit = d == (sign if mode == "against" else -sign)
        out[side] = np.where(hit, w, 1.0)
    return {"entry_gate": out}


def evaluate(cand: tuple | None) -> dict:
    kw = {} if cand is None else hooks(cand)

    def run(win: str, offset: int = 0) -> dict:
        return engine.run({"window": win, "offset": offset, "commission": True, "kw": kw})

    tune = [run("tune", o) for o in engine.TUNE_OFFSETS]
    held = run("oos")
    return {
        "setting": "default" if cand is None else f"{cand[0]:g}/{cand[1]:g} {cand[2]}m {cand[3]}",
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
    (HERE / "psar.json").write_text(json.dumps(out, indent=1) + "\n")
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
