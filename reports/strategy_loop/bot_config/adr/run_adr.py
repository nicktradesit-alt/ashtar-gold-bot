"""Average Daily Range (ADR) used as an entry gate on the default bot. Research only: no orders.

used = (today's high - low over the 15m mid bars closed before the entry bar) / ADR(n), where ADR(n) is
the mean high-low of the previous n UTC days. Days with fewer than 48 15m bars (weekend stubs, large
data gaps) are left out of the average. Warm-up (fewer than n such days) leaves the default alone.
  cap: reduce when used >= x (the day has already travelled far; do not fade it).
  need: reduce when used < x (fade only after the day has travelled far).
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

RULES = tuple(f"{r}_{w}" for r, w in itertools.product(("cap", "need"), ("half", "skip")))
GRID = list(itertools.product((10, 20), (0.75, 1.0), RULES))
MIN_BARS = 48


def adr_used(t: np.ndarray, high: np.ndarray, low: np.ndarray, n: int) -> np.ndarray:
    """Per bar: range of the same UTC day's earlier bars over ADR(n). NaN during warm-up."""
    out = np.full(t.shape[0], np.nan)
    day = t // 86400
    starts = np.r_[0, np.flatnonzero(np.diff(day)) + 1, t.shape[0]]
    ranges: list[float] = []
    for a, b in itertools.pairwise(starts):
        if len(ranges) >= n:
            adr = float(np.mean(ranges[-n:]))
            used = np.zeros(b - a)  # first bar of the day: nothing travelled yet
            used[1:] = (np.maximum.accumulate(high[a:b - 1]) - np.minimum.accumulate(low[a:b - 1])) / adr
            out[a:b] = used
        if b - a >= MIN_BARS:
            ranges.append(float(high[a:b].max() - low[a:b].min()))
    return out


def hooks(cand: tuple) -> dict:
    n, x, rule = cand
    t, bid, ask, _ = engine.data("gold")[15]
    mid = (bid + ask) / 2
    used = adr_used(t, mid[:, 1], mid[:, 2], n)
    name, size = rule.split("_")
    ok = used < x if name == "cap" else used >= x
    ok = ok | ~np.isfinite(used)
    mult = np.where(ok, 1.0, 0.0 if size == "skip" else 0.5)
    return {"entry_gate": {"buy": mult, "sell": mult}}


def evaluate(cand: tuple | None) -> dict:
    kw = {} if cand is None else hooks(cand)

    def run(win: str, offset: int = 0, keep: bool = False) -> dict:
        return engine.run({"window": win, "offset": offset, "commission": True, "kw": kw, "keep": keep})

    tune = [run("tune", o) for o in engine.TUNE_OFFSETS]
    held = run("oos")
    return {
        "setting": "default" if cand is None else f"adr{cand[0]} x{cand[1]:.2f} {cand[2]}",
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
    (HERE / "adr.json").write_text(json.dumps(out, indent=1) + "\n")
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
