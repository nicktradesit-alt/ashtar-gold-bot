"""True Strength Index (TradingView ta.tsi, scaled to -100..100) as an entry gate or exit on the default bot.
Research only.

TSI of the mid close on 15m or 1h bars: 100 * EMA(EMA(change, long), short) / EMA(EMA(|change|, long), short);
signal = EMA(TSI, signal length). Lengths long/short/signal: (25, 13, 13) and (13, 7, 7).
Gate modes (buy side shown; sell mirrors it):
  with:     reduce a buy when TSI is below its signal line (momentum against the trade).
  counter:  reduce a buy when TSI is above its signal line (reverse control).
  chase:    reduce a buy when TSI >= 25 (already stretched up).
  need:     reduce a buy unless TSI <= -25 (only buy when stretched down).
_half = half size, _skip = no trade. exit: close at the 15m close when a newly closed bar's TSI crosses below its
signal line (long) or above it (short); SL and TP stay. Gates use bars closed by the entry bar's open.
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

LENGTHS = ((25, 13, 13), (13, 7, 7))
MODES = ("with", "counter", "chase", "need")
GRID = [("gate", tf, ln, f"{m}_{w}") for tf, ln, m, w in
        itertools.product((15, 60), LENGTHS, MODES, ("half", "skip"))]
GRID += [("exit", tf, ln, "exit") for tf, ln in itertools.product((15, 60), LENGTHS)]


def tsi(close: np.ndarray, lengths: tuple[int, int, int]) -> tuple[np.ndarray, np.ndarray]:
    """(TSI, signal). NaN until the smoothings have seen their full lengths."""
    long, short, sig = lengths
    change = np.diff(close, prepend=close[0])
    change[0] = np.nan
    num = ta.ema(ta.ema(change, long), short)
    den = ta.ema(ta.ema(np.abs(change), long), short)
    with np.errstate(divide="ignore", invalid="ignore"):
        line = np.where(den > 0, 100 * num / den, np.nan)
    line[: long + short] = np.nan
    signal = ta.ema(line, sig)
    signal[: long + short + sig] = np.nan
    return line, signal


def bars(tf: int) -> tuple[np.ndarray, np.ndarray]:
    """(open times, mid close)."""
    if tf == 15:
        t, bid, ask, _ = engine.data("gold")[15]
    else:
        t5, b5, a5, _ = engine.data("gold")[5]
        t, bid, ask, _ = aggregate_bidask(t5, b5, a5, "1h")
    return t, (bid[:, 3] + ask[:, 3]) / 2


def closed_values(tf: int, lengths: tuple, known_after: int) -> tuple[np.ndarray, ...]:
    """(index of the last `tf` bar closed by 15m open + known_after, its TSI and signal, both one bar before)."""
    t15 = engine.data("gold")[15][0]
    t, close = bars(tf)
    j = np.searchsorted(t + tf * 60, t15 + known_after, side="right") - 1
    line, signal = tsi(close, lengths)

    def at(v: np.ndarray, back: int) -> np.ndarray:
        return np.where(j >= back, v[np.maximum(j - back, 0)], np.nan)

    return j, at(line, 0), at(signal, 0), at(line, 1), at(signal, 1)


def flags(mode: str, now: np.ndarray, sig: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """(reduce buy, reduce sell). Nothing is reduced while TSI is not yet defined."""
    ok = np.isfinite(now) & np.isfinite(sig)
    if mode == "with":
        buy, sell = now < sig, now > sig
    elif mode == "counter":
        buy, sell = now > sig, now < sig
    elif mode == "chase":
        buy, sell = now >= 25, now <= -25
    else:
        buy, sell = ~(now <= -25), ~(now >= 25)
    return ok & buy, ok & sell


def hooks(cand: tuple) -> dict:
    kind, tf, lengths, rule = cand
    if kind == "exit":
        j, now, sig, before, sig_before = closed_values(tf, lengths, 900)
        # act once, on the 15m bar where a new `tf` bar has just closed
        fresh = np.r_[True, j[1:] != j[:-1]]
        return {"exit_signal": (fresh & (before >= sig_before) & (now < sig),
                                fresh & (before <= sig_before) & (now > sig))}
    mode, size = rule.split("_")
    w = 0.0 if size == "skip" else 0.5
    _, now, sig, _, _ = closed_values(tf, lengths, 0)
    buy, sell = flags(mode, now, sig)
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
    """TSI on a truncated series must equal TSI on the full series (no lookahead)."""
    for tf, ln in itertools.product((15, 60), LENGTHS):
        _, close = bars(tf)
        full = tsi(close, ln)
        for n in (500, close.shape[0] // 2, close.shape[0] - 1):
            for a, b in zip(tsi(close[:n], ln), full, strict=True):
                assert np.array_equal(a, b[:n], equal_nan=True), (tf, ln, n)
        v = full[0][np.isfinite(full[0])]
        print(tf, ln, "share <=-25 / >=25", round(float((v <= -25).mean()), 3), round(float((v >= 25).mean()), 3),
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
    (HERE / "tsi.json").write_text(json.dumps(out, indent=1) + "\n")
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
