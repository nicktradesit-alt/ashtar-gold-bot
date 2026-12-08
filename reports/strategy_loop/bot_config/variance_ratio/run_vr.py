"""Variance ratio (a Hurst-style serial-correlation measure) as a regime gate on the default bot. Research only.

On 15m or 1h mid closes: VR = var(q-bar log returns) / (q * var(1-bar log returns)) over the last n closed bars'
1-bar returns, using overlapping q-bar sums, means removed, no small-sample bias correction. VR > 1 means moves tended
to persist; VR < 1 means they tended to reverse. Equivalent Hurst estimate: 0.5 + ln(VR) / (2 ln q).
trend: reduce when VR > thr.   revert: reduce when VR < 1 / thr (the reverse control).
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

RULES = tuple(f"{m}_{w}" for m, w in itertools.product(("trend", "revert"), ("half", "skip")))
LENGTHS = (100, 200)
HORIZONS = (4, 16)
THRESHOLDS = (1.0, 1.25)
GRID = list(itertools.product((15, 60), LENGTHS, HORIZONS, THRESHOLDS, RULES))


def variance_ratio(close: np.ndarray, n: int, q: int) -> np.ndarray:
    """VR of the n one-bar log returns ending at each bar; NaN before n returns."""
    out = np.full(close.shape[0], np.nan)
    r = np.diff(np.log(close))
    w = np.lib.stride_tricks.sliding_window_view(r, n)
    w = w - w.mean(axis=1, keepdims=True)
    c = np.concatenate([np.zeros((w.shape[0], 1)), np.cumsum(w, axis=1)], axis=1)
    sq = c[:, q:] - c[:, :-q]
    v1 = (w * w).mean(axis=1)
    out[n:] = np.divide((sq * sq).mean(axis=1), q * v1, out=np.ones_like(v1), where=v1 > 0)
    return out


def bars(tf: int) -> tuple[np.ndarray, np.ndarray]:
    """(open times, mid close)."""
    if tf == 15:
        t, bid, ask, _ = engine.data("gold")[15]
    else:
        t5, b5, a5, _ = engine.data("gold")[5]
        t, bid, ask, _ = aggregate_bidask(t5, b5, a5, "1h")
    return t, (bid[:, 3] + ask[:, 3]) / 2


def closed_values(tf: int, n: int, q: int) -> np.ndarray:
    """VR of the last `tf` bar closed by each 15m bar's open; NaN before any."""
    t15 = engine.data("gold")[15][0]
    t, close = bars(tf)
    j = np.searchsorted(t + tf * 60, t15, side="right") - 1
    return np.where(j >= 0, variance_ratio(close, n, q)[np.maximum(j, 0)], np.nan)


def flags(cand: tuple) -> np.ndarray:
    tf, n, q, thr, rule = cand
    vr = closed_values(tf, n, q)
    return vr > thr if rule.startswith("trend") else vr < 1 / thr  # False while NaN


def hooks(cand: tuple) -> dict:
    w = np.where(flags(cand), 0.0 if cand[-1].endswith("skip") else 0.5, 1.0)
    return {"entry_gate": {"buy": w, "sell": w}}


def label(cand: tuple) -> str:
    tf, n, q, thr, rule = cand
    return f"{tf}m n{n} q{q} thr{thr} {rule}"


def evaluate(cand: tuple | None) -> dict:
    kw = {} if cand is None else hooks(cand)

    def run(win: str, offset: int = 0) -> dict:
        return engine.run({"window": win, "offset": offset, "commission": True, "kw": kw})

    tune = [run("tune", o) for o in engine.TUNE_OFFSETS]
    held = run("oos")
    return {
        "setting": "default" if cand is None else label(cand),
        "share_of_bars_flagged": None if cand is None else round(float(flags(cand).mean()), 3),
        "tune_median": statistics.median(r["net_pnl"] for r in tune),
        "tune_runs": [r["net_pnl"] for r in tune],
        "tune_trades": tune[0]["trades"],
        "held_out": {x: held[x] for x in ("net_pnl", "trades", "win_rate", "max_dd_pct", "halted")},
        "held_out_starts": [run("oos", o)["net_pnl"] for o in engine.OFFSETS],
        "folds": [run(f"wf{i}test")["net_pnl"] for i in (1, 2, 3, 4)],
    }


def check_causal() -> None:
    """Values on a truncated series must equal the full series; spot values must match a direct computation."""
    _, close = bars(15)
    for n, q in itertools.product(LENGTHS, HORIZONS):
        full = variance_ratio(close, n, q)
        for m in (500, 7000, close.shape[0] - 1):
            assert np.allclose(variance_ratio(close[:m], n, q), full[:m], equal_nan=True), m
        for i in (n, 1234, 9999):
            r = np.diff(np.log(close[i - n : i + 1]))
            d = r - r.mean()
            s = np.convolve(d, np.ones(q), mode="valid")
            assert np.isclose(full[i], np.mean(s**2) / (q * np.mean(d**2)))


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
    (HERE / "variance_ratio.json").write_text(json.dumps(out, indent=1) + "\n")
    print("| Setting | Bars flagged | Tune median | Held-out | Held-out max DD % | Starts beat | Folds beat |"
          " Folds (net $) | Trades tune/held | Pass |")
    print("|---|---|---|---|---|---|---|---|---|---|")
    for r in [base, *rows]:
        h = r["held_out"]
        share = r["share_of_bars_flagged"]
        share_s = "-" if share is None else f"{share:.0%}"
        starts = f"{r['starts_beat']}/7" if "starts_beat" in r else "-"
        folds = f"{r['folds_beat']}/4" if "folds_beat" in r else "-"
        verdict = "PASS" if r.get("pass") else ("no" if "pass" in r else "-")
        print(f"| {r['setting']} | {share_s} | {r['tune_median']:,.0f} | {h['net_pnl']:,.0f} | {h['max_dd_pct']} | "
              f"{starts} | {folds} | {' / '.join(f'{x:,.0f}' for x in r['folds'])} | "
              f"{r['tune_trades']}/{h['trades']} | {verdict} |")


if __name__ == "__main__":
    main()
