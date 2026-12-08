"""Round-number price levels as an entry gate or exit on the default bot.

Research only.

Mid prices (average of bid and ask) on 15m bars. Levels are every multiple of a step S dollars
(S = 10, 25, 50 or 100). "Near" means within 0.2 * S of a level.
Modes (buy side shown; sell mirrors it), applied to the last closed bar:
  into:      reduce a buy while the close is near the next level above it (buying into that level).
  nofloor:   reduce a buy while the close is not near a level at or below it (no level just underneath).
  broke:     reduce a buy while the close is under a level that the close 4 bars (1h) earlier was above.
_half = half size, _skip = no trade. exit: close a long at the 15m close when the close has just crossed below
a level; SL and TP stay.
Gates use bars closed by the entry bar's open.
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

STEPS = (10, 25, 50, 100)
MODES = ("into", "nofloor", "broke")
GRID = list(itertools.product(STEPS, [f"{m}_{w}" for m, w in itertools.product(MODES, ("half", "skip"))] + ["exit"]))
NEAR = 0.2
LOOKBACK = 4


def bars() -> tuple[np.ndarray, np.ndarray]:
    """(15m open times, mid OHLC)."""
    t, bid, ask, _ = engine.data("gold")[15]
    return t, (bid[:, :4] + ask[:, :4]) / 2


def indicator(step: int, ohlc: np.ndarray) -> dict[str, np.ndarray]:
    """Per 15m bar, known at that bar's close."""
    c = ohlc[:, 3]
    cell = np.floor(c / step)
    above_floor = c - cell * step
    near_floor = above_floor <= NEAR * step
    near_ceiling = (step - above_floor) <= NEAR * step
    prev = np.r_[cell[0], cell[:-1]]
    old = np.r_[np.full(LOOKBACK, cell[0]), cell[:-LOOKBACK]]
    return {"near_floor": near_floor, "near_ceiling": near_ceiling,
            "broke_down": cell < old, "broke_up": cell > old,
            "cross_down": cell < prev, "cross_up": cell > prev}


def flags(mode: str, d: dict[str, np.ndarray]) -> tuple[np.ndarray, np.ndarray]:
    """(reduce buy, reduce sell) per 15m bar."""
    if mode == "into":
        return d["near_ceiling"], d["near_floor"]
    if mode == "nofloor":
        return ~d["near_floor"], ~d["near_ceiling"]
    return d["broke_down"], d["broke_up"]


def hooks(cand: tuple) -> dict:
    step, rule = cand
    t, ohlc = bars()
    d = indicator(step, ohlc)
    if rule == "exit":
        return {"exit_signal": (d["cross_down"], d["cross_up"])}
    mode, size = rule.split("_")
    w = 0.0 if size == "skip" else 0.5
    # last 15m bar closed by each entry bar's open
    j = np.searchsorted(t + 900, t, side="right") - 1
    k = np.maximum(j, 0)
    buy, sell = ((j >= 0) & v[k] for v in flags(mode, d))
    return {"entry_gate": {"buy": np.where(buy, w, 1.0), "sell": np.where(sell, w, 1.0)}}


def label(cand: tuple) -> str:
    return f"${cand[0]} {cand[1]}"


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
    """Values on a truncated series must equal those on the full series (no lookahead)."""
    t, ohlc = bars()
    for step in STEPS:
        full = indicator(step, ohlc)
        mid = t.shape[0] // 2
        for n in (3000, *range(mid, mid + 97, 5), t.shape[0] - 1):
            part = indicator(step, ohlc[:n])
            for k in full:
                assert np.array_equal(part[k], full[k][:n]), (step, k, n)
        shares = {m: [round(float(v.mean()), 3) for v in flags(m, full)] for m in MODES}
        print(step, "flag shares", shares, "exit bars", [int(full[k].sum()) for k in ("cross_down", "cross_up")],
              file=sys.stderr)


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
    (HERE / "round_levels.json").write_text(json.dumps(out, indent=1) + "\n")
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
