"""Ultimate Oscillator and Relative Vigor Index as an entry gate or exit on the default bot.

Research only. Mid prices (average of bid and ask). Buy side shown, sells mirror it.

Ultimate Oscillator (Larry Williams, 7/14/28, TradingView built-in formula), 15m or 1h bars, level L = 35 or 45:
need_half / need_skip = half size / no trade for a buy unless UO < L; knife_half / knife_skip = reduce a buy while
UO < L; exit = close a long when UO crosses back below H = 65 or 70.

Relative Vigor Index (TradingView built-in, length 10, 4-bar weighted signal line), 15m or 1h bars:
against_half / against_skip = reduce a buy while RVI < signal; with_half = half size while RVI > signal;
exit = close a long when RVI crosses below signal; exit_above0 = the same, only if RVI is above 0.

SL and TP stay for every exit. Gates use bars closed by the entry bar's open.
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

TFS = (15, 60)
UO_RULES = ("need_half", "need_skip", "knife_half", "knife_skip")
RVI_RULES = ("against_half", "against_skip", "with_half", "exit", "exit_above0")
GRID = (
    [("uo", level, tf, r) for level, tf, r in itertools.product((35, 45), TFS, UO_RULES)]
    + [("uo", level, tf, "exit") for level, tf in itertools.product((65, 70), TFS)]
    + [("rvi", 10, tf, r) for tf, r in itertools.product(TFS, RVI_RULES)]
)
_BARS: dict[int, tuple[np.ndarray, np.ndarray]] = {}


def bars(tf: int) -> tuple[np.ndarray, np.ndarray]:
    """(open times, mid OHLC) for 15m or 1h bars."""
    if tf not in _BARS:
        if tf == 15:
            t, bid, ask, _ = engine.data("gold")[15]
        else:
            t5, b5, a5, _ = engine.data("gold")[5]
            t, bid, ask, _ = aggregate_bidask(t5, b5, a5, "1h")
        _BARS[tf] = (t, (bid[:, :4] + ask[:, :4]) / 2)
    return _BARS[tf]


def roll_sum(x: np.ndarray, n: int) -> np.ndarray:
    out = np.full(len(x), np.nan)
    if len(x) >= n:
        out[n - 1 :] = np.lib.stride_tricks.sliding_window_view(x, n).sum(axis=1)
    return out


def ultimate(ohlc: np.ndarray) -> np.ndarray:
    h, low, c = ohlc[:, 1], ohlc[:, 2], ohlc[:, 3]
    pc = np.r_[c[0], c[:-1]]
    bp = c - np.minimum(low, pc)
    tr = np.maximum(h, pc) - np.minimum(low, pc)
    total = np.zeros(len(c))
    for n, weight in ((7, 4.0), (14, 2.0), (28, 1.0)):
        num, den = roll_sum(bp, n), roll_sum(tr, n)
        total += weight * np.divide(num, den, out=np.where(np.isnan(den), np.nan, 0.5), where=den > 0)
    return 100.0 * total / 7.0


def swma(x: np.ndarray) -> np.ndarray:
    out = np.full(len(x), np.nan)
    out[3:] = (x[:-3] + 2 * x[1:-2] + 2 * x[2:-1] + x[3:]) / 6.0
    return out


def vigor(ohlc: np.ndarray, n: int = 10) -> tuple[np.ndarray, np.ndarray]:
    num = roll_sum(swma(ohlc[:, 3] - ohlc[:, 0]), n)
    den = roll_sum(swma(ohlc[:, 1] - ohlc[:, 2]), n)
    rvi = np.divide(num, den, out=np.full(len(num), np.nan), where=den > 0)
    return rvi, swma(rvi)


def hooks(cand: tuple) -> dict:
    kind, level, tf, rule = cand
    t, ohlc = bars(tf)
    t15, _ = bars(15)
    if kind == "uo":
        v = ultimate(ohlc)
        prev = np.r_[np.nan, v[:-1]]
        # NaN compares False, so warm-up bars never reduce or close a trade
        cross_long = (v < level) & (prev >= level)
        cross_short = (v > 100 - level) & (prev <= 100 - level)
    else:
        v, sig = vigor(ohlc, level)
        below, above = v < sig, v > sig
        cross_long = below & np.r_[False, (v >= sig)[:-1]]
        cross_short = above & np.r_[False, (v <= sig)[:-1]]
        if rule == "exit_above0":
            cross_long, cross_short = cross_long & (v > 0), cross_short & (v < 0)
    if rule.startswith("exit"):
        # fire on the 15m bar at whose close the indicator bar has just completed
        j = np.searchsorted(t + tf * 60, t15 + 900, side="right") - 1
        fresh = (j >= 0) & (j != np.r_[-1, j[:-1]])
        k = np.maximum(j, 0)
        return {"exit_signal": (fresh & cross_long[k], fresh & cross_short[k])}
    mode, size = rule.split("_")
    if kind == "uo":
        known = ~np.isnan(v)
        low_v, high_v = v < level, v > 100 - level
        buy_flag, sell_flag = (known & ~low_v, known & ~high_v) if mode == "need" else (low_v, high_v)
    else:
        buy_flag, sell_flag = (below, above) if mode == "against" else (above, below)
    w = 0.0 if size == "skip" else 0.5
    # last indicator bar closed by each entry bar's open
    j = np.searchsorted(t + tf * 60, t15, side="right") - 1
    k = np.maximum(j, 0)
    buy, sell = ((j >= 0) & x[k] for x in (buy_flag, sell_flag))
    return {"entry_gate": {"buy": np.where(buy, w, 1.0), "sell": np.where(sell, w, 1.0)}}


def label(cand: tuple) -> str:
    kind, level, tf, rule = cand
    frame = "1h" if tf == 60 else "15m"
    return f"UO L{level} {frame} {rule}" if kind == "uo" else f"RVI{level} {frame} {rule}"


def evaluate(cand: tuple | None) -> dict:
    kw = {} if cand is None else hooks(cand)

    def run(win: str, offset: int = 0) -> dict:
        return engine.run({"window": win, "offset": offset, "commission": True, "kw": kw})

    tune = [run("tune", o) for o in engine.TUNE_OFFSETS]
    held = run("oos")
    row = {
        "setting": "default" if cand is None else label(cand),
        "tune_median": statistics.median(r["net_pnl"] for r in tune),
        "tune_runs": [r["net_pnl"] for r in tune],
        "tune_trades": tune[0]["trades"],
        "held_out": {x: held[x] for x in ("net_pnl", "trades", "win_rate", "max_dd_pct", "halted")},
        "held_out_starts": [run("oos", o)["net_pnl"] for o in engine.OFFSETS],
        "folds": [run(f"wf{i}test")["net_pnl"] for i in (1, 2, 3, 4)],
    }
    if cand is not None and cand[3].startswith("exit"):
        long_flag, short_flag = kw["exit_signal"]
        row["exit_flag_share"] = [float(long_flag.mean()), float(short_flag.mean())]
    return row


def check_causal() -> None:
    """Values on a truncated series must equal those on the full series (no lookahead)."""
    for tf in TFS:
        t, ohlc = bars(tf)
        for fn in (ultimate, lambda x: vigor(x)[0], lambda x: vigor(x)[1]):
            full = fn(ohlc)
            mid = len(t) // 2
            for n in (3000, *range(mid, mid + 97, 13), len(t) - 1):
                assert np.allclose(fn(ohlc[:n]), full[:n], equal_nan=True), (tf, n)
        v = ultimate(ohlc)
        for level in (35, 45):
            print(tf, "UO share below", level, round(float((v < level).mean()), 3),
                  "above", 100 - level, round(float((v > 100 - level).mean()), 3), file=sys.stderr)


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
    (HERE / "uo_rvi.json").write_text(json.dumps(out, indent=1) + "\n")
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
