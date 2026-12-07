"""Chandelier Exit as a stop or exit change on the default NWE bot. Research only: no broker, no orders.

Chandelier lines follow the common TradingView version (extremes of close, Wilder ATR(n), ratcheting):
long line = highest(close, n) - k * ATR(n); short line = lowest(close, n) + k * ATR(n).
Two uses, each on n in (11, 22) and k in (3, 4, 5):
  stop: initial stop at the line of the last closed bar, when it is 0.75 ATR or more beyond the fill
        (capped at 3 ATR), else the default ATR stop. The target is unchanged.
  exit: close a buy at the bar close when the close crosses below the long line on that bar
        (mirror for sells). SL and TP stay in place.
"""

from __future__ import annotations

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

CLIP = (0.75, 3.0)
GRID = [(mode, n, k) for mode in ("stop", "exit") for n in (11, 22) for k in (3.0, 4.0, 5.0)]


def lines(h: np.ndarray, low: np.ndarray, c: np.ndarray, n: int, k: float) -> tuple[np.ndarray, np.ndarray]:
    a = ta.atr(h, low, c, n)
    long_raw = ta.rolling_max(c, n) - k * a
    short_raw = ta.rolling_min(c, n) + k * a
    long_line, short_line = long_raw.copy(), short_raw.copy()
    for i in range(1, c.shape[0]):
        if np.isfinite(long_line[i - 1]) and c[i - 1] > long_line[i - 1]:
            long_line[i] = max(long_raw[i], long_line[i - 1])
        if np.isfinite(short_line[i - 1]) and c[i - 1] < short_line[i - 1]:
            short_line[i] = min(short_raw[i], short_line[i - 1])
    return long_line, short_line


def hooks(mode: str, n: int, k: float) -> dict:
    _, bid, ask, _ = engine.data("gold")[15]
    mid = (np.asarray(bid, float) + np.asarray(ask, float)) / 2
    h, low, c = mid[:, 1], mid[:, 2], mid[:, 3]
    long_line, short_line = lines(h, low, c, n, k)
    if mode == "stop":
        return {"stop_level_at": (ta.prev(long_line), ta.prev(short_line)), "stop_clip_atr": CLIP}
    pc, pl, ps = ta.prev(c), ta.prev(long_line), ta.prev(short_line)
    return {"exit_signal": ((c < long_line) & (pc >= pl), (c > short_line) & (pc <= ps))}


def evaluate(cand: tuple | None) -> dict:
    kw = {} if cand is None else hooks(*cand)

    def run(win: str, offset: int = 0) -> dict:
        return engine.run({"window": win, "offset": offset, "commission": True, "kw": kw})

    tune = [run("tune", o) for o in engine.TUNE_OFFSETS]
    held = run("oos")
    return {
        "setting": "default" if cand is None else f"{cand[0]} n{cand[1]} k{cand[2]:g}",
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
        rows = pool.map(evaluate, GRID)
    for r in rows:
        starts = sum(a > b for a, b in zip(r["held_out_starts"], base["held_out_starts"], strict=True))
        folds = sum(a > b for a, b in zip(r["folds"], base["folds"], strict=True))
        r["starts_beat"], r["folds_beat"] = starts, folds
        r["pass"] = bool(r["tune_median"] > base["tune_median"]
                         and r["held_out"]["net_pnl"] > base["held_out"]["net_pnl"]
                         and starts >= 5 and folds >= 3)
    (HERE / "chandelier.json").write_text(json.dumps({"default": base, "grid": rows}, indent=1) + "\n")
    for r in [base, *rows]:
        h = r["held_out"]
        print(f"| {r['setting']} | {r['tune_median']:,.0f} | {r['tune_trades']} | {h['net_pnl']:,.0f} | {h['trades']} | "
              f"{h['max_dd_pct']} | {r.get('starts_beat', '-')}/7 | {r.get('folds_beat', '-')}/4 | {r.get('pass', '-')} |"
              f" {[round(x) for x in r['folds']]}")


if __name__ == "__main__":
    main()
