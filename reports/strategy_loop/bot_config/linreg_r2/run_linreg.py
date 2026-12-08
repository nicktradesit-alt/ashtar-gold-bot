"""Linear regression slope and R-squared (trend quality) as an entry gate on the default bot. Research only.

Mid close of the last n closed 15m or 1h bars is regressed on the bar number. A trend is "clean" when R^2 >= thr.
against: reduce when a clean trend points against the trade (slope < 0 for a buy, > 0 for a sell).
with:    reduce when a clean trend points the trade's way.
_half = half size, _skip = no trade. Gates use bars closed by the entry bar's open.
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

RULES = tuple(f"{m}_{w}" for m, w in itertools.product(("against", "with"), ("half", "skip")))
LENGTHS = (20, 50)
THRESHOLDS = (0.5, 0.8)
GRID = list(itertools.product((15, 60), LENGTHS, THRESHOLDS, RULES))


def linreg(close: np.ndarray, n: int) -> tuple[np.ndarray, np.ndarray]:
    """(slope per bar, R^2) of the n closes ending at each bar; NaN before n bars."""
    slope = np.full(close.shape[0], np.nan)
    r2 = np.full(close.shape[0], np.nan)
    w = np.lib.stride_tricks.sliding_window_view(close, n)
    x = np.arange(n) - (n - 1) / 2
    y = w - w.mean(axis=1, keepdims=True)
    sxy, sxx, syy = y @ x, float(x @ x), (y * y).sum(axis=1)
    slope[n - 1:] = sxy / sxx
    r2[n - 1:] = np.divide(sxy**2, sxx * syy, out=np.zeros_like(sxy), where=syy > 0)
    return slope, r2


def bars(tf: int) -> tuple[np.ndarray, np.ndarray]:
    """(open times, mid OHLC)."""
    if tf == 15:
        t, bid, ask, _ = engine.data("gold")[15]
    else:
        t5, b5, a5, _ = engine.data("gold")[5]
        t, bid, ask, _ = aggregate_bidask(t5, b5, a5, "1h")
    return t, (bid[:, :4] + ask[:, :4]) / 2


def closed_values(tf: int, n: int) -> tuple[np.ndarray, np.ndarray]:
    """(slope, R^2) of the last `tf` bar closed by each 15m bar's open; NaN before any."""
    t15 = engine.data("gold")[15][0]
    t, ohlc = bars(tf)
    j = np.searchsorted(t + tf * 60, t15, side="right") - 1
    slope, r2 = (np.where(j >= 0, v[np.maximum(j, 0)], np.nan) for v in linreg(ohlc[:, 3], n))
    return slope, r2


def hooks(cand: tuple) -> dict:
    tf, n, thr, rule = cand
    slope, r2 = closed_values(tf, n)
    mode, size = rule.split("_")
    w = 0.0 if size == "skip" else 0.5
    clean = r2 >= thr  # False while NaN
    up, down = clean & (slope > 0), clean & (slope < 0)
    hit = {"buy": down, "sell": up} if mode == "against" else {"buy": up, "sell": down}
    return {"entry_gate": {side: np.where(flag, w, 1.0) for side, flag in hit.items()}}


def label(cand: tuple) -> str:
    tf, n, thr, rule = cand
    return f"{tf}m n{n} r2>={thr} {rule}"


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
    """Values on a truncated series must equal values on the full series; R^2 must match np.corrcoef."""
    _, ohlc = bars(15)
    close = ohlc[:, 3]
    for n in LENGTHS:
        full = linreg(close, n)
        for m in (500, 7000, close.shape[0] - 1):
            cut = linreg(close[:m], n)
            assert all(np.allclose(p, f[:m], equal_nan=True) for p, f in zip(cut, full, strict=True)), m
        for i in (n - 1, 1234, 9999):
            y = close[i - n + 1 : i + 1]
            assert np.isclose(full[0][i], np.polyfit(np.arange(n), y, 1)[0])
            assert np.isclose(full[1][i], np.corrcoef(np.arange(n), y)[0, 1] ** 2)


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
    (HERE / "linreg_r2.json").write_text(json.dumps(out, indent=1) + "\n")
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
