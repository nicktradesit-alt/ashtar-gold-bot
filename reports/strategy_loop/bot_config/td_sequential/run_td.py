"""TD Sequential setup count (DeMark, as in TradingView) as an entry gate or exit on the default bot. Research only.

Sell setup count = consecutive mid closes above the close 4 bars earlier; buy setup count = consecutive closes below it.
The count is not reset at 9. For a buy, "exhausted" = buy setup count >= n (a run down); mirrored for sells.
  need: reduce unless exhausted.  avoid: reduce when exhausted.  _half = half size, _skip = no trade.
  exit L: close at the 15m close when the opposite count (sell setup for a buy, buy setup for a sell) >= L; SL/TP stay.
Gates use bars closed by the entry bar's open. The 13-bar countdown phase is not tested.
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

RULES = tuple(f"{r}_{w}" for r, w in itertools.product(("need", "avoid"), ("half", "skip")))
GRID = [("gate", tf, x, rule) for tf, x, rule in itertools.product((15, 60), (6, 9), RULES)]
GRID += [("exit", tf, level, "exit") for tf, level in itertools.product((15, 60), (7, 9))]
LOOKBACK = 4


def td_counts(c: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """(buy setup count, sell setup count) per bar, using that bar and earlier bars only."""
    down = np.zeros(c.shape[0])
    up = np.zeros(c.shape[0])
    for i in range(LOOKBACK, c.shape[0]):
        if c[i] < c[i - LOOKBACK]:
            down[i] = down[i - 1] + 1
        elif c[i] > c[i - LOOKBACK]:
            up[i] = up[i - 1] + 1
    return down, up


def closed_values(tf: int, known_after: int) -> tuple[np.ndarray, np.ndarray]:
    """Counts of the last `tf` bar closed by (15m bar open + known_after seconds), per 15m bar; 0 before any."""
    t15, b15, a15, _ = engine.data("gold")[15]
    if tf == 15:
        t, bid, ask = t15, b15, a15
    else:
        t5, b5, a5, _ = engine.data("gold")[5]
        t, bid, ask, _ = aggregate_bidask(t5, b5, a5, "1h")
    j = np.searchsorted(t + tf * 60, t15 + known_after, side="right") - 1
    down, up = (np.where(j >= 0, v[np.maximum(j, 0)], 0) for v in td_counts((bid[:, 3] + ask[:, 3]) / 2))
    return down, up


def hooks(cand: tuple) -> dict:
    kind, tf, x, rule = cand
    if kind == "exit":
        down, up = closed_values(tf, 900)  # known at this 15m bar's close
        return {"exit_signal": (up >= x, down >= x)}
    down, up = closed_values(tf, 0)  # known at this 15m bar's open
    mode, size = rule.split("_")
    w = 0.0 if size == "skip" else 0.5
    out = {}
    for side, exhausted in (("buy", down >= x), ("sell", up >= x)):
        reduce = ~exhausted if mode == "need" else exhausted
        out[side] = np.where(reduce, w, 1.0)
    return {"entry_gate": out}


def label(cand: tuple) -> str:
    kind, tf, x, rule = cand
    return f"{tf}m exit {x}" if kind == "exit" else f"{tf}m n{x} {rule}"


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
    """Counts on a truncated series must equal counts on the full series."""
    _, bid, ask, _ = engine.data("gold")[15]
    c = (bid[:, 3] + ask[:, 3]) / 2
    full = td_counts(c)
    for n in (500, 7000, c.shape[0] - 1):
        assert all(np.array_equal(p, f[:n]) for p, f in zip(td_counts(c[:n]), full, strict=True)), n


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
    (HERE / "td.json").write_text(json.dumps(out, indent=1) + "\n")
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
