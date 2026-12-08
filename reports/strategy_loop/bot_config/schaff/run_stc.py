"""Schaff Trend Cycle (TradingView "Schaff Trend Cycle" style) as an entry gate or exit on the default bot.
Research only.

STC of the mid close on 15m or 1h bars: macd = EMA(fast) - EMA(slow); stochastic of macd over `cycle` bars, smoothed
with factor 0.5; stochastic of that over `cycle` bars, smoothed with factor 0.5 again (0-100). A flat stochastic window
keeps the previous value. Lengths: (23, 50, 10) and (12, 26, 10).
Gate modes (buy side shown; sell mirrors it):
  with:     reduce a buy when STC is falling (slope against the trade).
  counter:  reduce a buy when STC is rising (reverse control; a band reversal usually buys into a fall).
  chase:    reduce a buy when STC >= 75 (already at the top of the cycle).
  need:     reduce a buy unless STC <= 25 (only buy from the bottom of the cycle).
_half = half size, _skip = no trade. exit: close at the 15m close when the last closed bar's STC crosses down through
75 (long) or up through 25 (short); SL and TP stay. Gates use bars closed by the entry bar's open.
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
import ta  # noqa: E402

from ashtar_bot.timeframes import aggregate_bidask  # noqa: E402

LENGTHS = ((23, 50, 10), (12, 26, 10))
MODES = ("with", "counter", "chase", "need")
GRID = [("gate", tf, ln, f"{m}_{w}") for tf, ln, m, w in
        itertools.product((15, 60), LENGTHS, MODES, ("half", "skip"))]
GRID += [("exit", tf, ln, "exit") for tf, ln in itertools.product((15, 60), LENGTHS)]


def smoothed_stoch(x: np.ndarray, n: int) -> np.ndarray:
    out = np.full(x.shape[0], np.nan)
    raw = value = np.nan
    for i in range(n - 1, x.shape[0]):
        w = x[i - n + 1 : i + 1]
        if not np.isfinite(w).all():
            continue
        lo, hi = w.min(), w.max()
        if hi > lo:
            raw = 100 * (x[i] - lo) / (hi - lo)
        if np.isfinite(raw):
            value = raw if not np.isfinite(value) else value + 0.5 * (raw - value)
            out[i] = value
    return out


def stc(close: np.ndarray, lengths: tuple[int, int, int]) -> np.ndarray:
    fast, slow, cycle = lengths
    macd = ta.ema(close, fast) - ta.ema(close, slow)
    return smoothed_stoch(smoothed_stoch(macd, cycle), cycle)


def bars(tf: int) -> tuple[np.ndarray, np.ndarray]:
    """(open times, mid close)."""
    if tf == 15:
        t, bid, ask, _ = engine.data("gold")[15]
    else:
        t5, b5, a5, _ = engine.data("gold")[5]
        t, bid, ask, _ = aggregate_bidask(t5, b5, a5, "1h")
    return t, (bid[:, 3] + ask[:, 3]) / 2


def closed_values(tf: int, lengths: tuple, known_after: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(index of the last `tf` bar closed by 15m open + known_after, its STC, the STC one bar before), per 15m bar."""
    t15 = engine.data("gold")[15][0]
    t, close = bars(tf)
    j = np.searchsorted(t + tf * 60, t15 + known_after, side="right") - 1
    v = stc(close, lengths)
    now = np.where(j >= 0, v[np.maximum(j, 0)], np.nan)
    before = np.where(j >= 1, v[np.maximum(j - 1, 0)], np.nan)
    return j, now, before


def flags(mode: str, now: np.ndarray, before: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """(reduce buy, reduce sell). Nothing is reduced while STC is not yet defined."""
    ok = np.isfinite(now) & np.isfinite(before)
    if mode == "with":
        buy, sell = now < before, now > before
    elif mode == "counter":
        buy, sell = now > before, now < before
    elif mode == "chase":
        buy, sell = now >= 75, now <= 25
    else:
        buy, sell = ~(now <= 25), ~(now >= 75)
    return ok & buy, ok & sell


def hooks(cand: tuple) -> dict:
    kind, tf, lengths, rule = cand
    if kind == "exit":
        j, now, before = closed_values(tf, lengths, 900)
        # act once, on the 15m bar where a new `tf` bar has just closed
        fresh = np.r_[True, j[1:] != j[:-1]]
        return {"exit_signal": (fresh & (before >= 75) & (now < 75), fresh & (before <= 25) & (now > 25))}
    mode, size = rule.split("_")
    w = 0.0 if size == "skip" else 0.5
    _, now, before = closed_values(tf, lengths, 0)
    buy, sell = flags(mode, now, before)
    return {"entry_gate": {"buy": np.where(buy, w, 1.0), "sell": np.where(sell, w, 1.0)}}


def label(cand: tuple) -> str:
    _, tf, ln, rule = cand
    return f"{tf}m {ln[0]}/{ln[1]}/{ln[2]} {rule}"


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
    """STC on a truncated series must equal STC on the full series (no lookahead)."""
    for tf, ln in itertools.product((15, 60), LENGTHS):
        _, close = bars(tf)
        full = stc(close, ln)
        for n in (500, close.shape[0] // 2, close.shape[0] - 1):
            assert np.array_equal(stc(close[:n], ln), full[:n], equal_nan=True), (tf, ln, n)
        v = full[np.isfinite(full)]
        print(tf, ln, "share <=25 / >=75", round(float((v <= 25).mean()), 3), round(float((v >= 75).mean()), 3),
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
    (HERE / "stc.json").write_text(json.dumps(out, indent=1) + "\n")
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
