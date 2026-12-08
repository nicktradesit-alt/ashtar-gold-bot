"""Elder Impulse System and Elder Ray (TradingView) as an entry gate or exit on the default bot. Research only.

Mid OHLC (average of bid and ask bar values) on 15m or 1h bars. EMA13 of close; MACD(12,26,9) histogram.
Impulse: green = EMA13 and histogram both rose from the previous bar, red = both fell, otherwise blue.
Elder Ray: bull = high - EMA13, bear = low - EMA13. ATR = Wilder ATR(14) of the same bars.
Gate modes (buy side shown; sell mirrors it), applied to the last closed bar:
  impulse:  reduce a buy while the bar is red (Elder's censorship rule).
  reverse:  reduce a buy while it is green (reverse control).
  turn:     reduce a buy while bear power is not rising (mirror: bull power not falling).
  stretch2: reduce a buy while bear power < -2 ATR (mirror: bull power > 2 ATR).
  classic:  reduce a buy unless EMA13 rose and bear power is below zero and rising (Elder Ray entry rule).
_half = half size, _skip = no trade. exit_red: close at the 15m close when a newly closed bar turns red (long) /
green (short). exit_fade: close when the colour in favour (green for longs) has just ended. SL and TP stay.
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

from ashtar_bot.timeframes import aggregate_bidask  # noqa: E402

MODES = ("impulse", "reverse", "turn", "stretch2", "classic")
EXITS = ("exit_red", "exit_fade")
GRID = [("gate", tf, f"{m}_{w}") for tf, m, w in itertools.product((15, 60), MODES, ("half", "skip"))]
GRID += [("exit", tf, e) for tf, e in itertools.product((15, 60), EXITS)]


def bars(tf: int) -> tuple[np.ndarray, np.ndarray]:
    """(open times, mid OHLC)."""
    if tf == 15:
        t, bid, ask, _ = engine.data("gold")[15]
    else:
        t5, b5, a5, _ = engine.data("gold")[5]
        t, bid, ask, _ = aggregate_bidask(t5, b5, a5, "1h")
    return t, (bid[:, :4] + ask[:, :4]) / 2


def ema(x: np.ndarray, n: int) -> np.ndarray:
    out = np.empty_like(x)
    out[0] = x[0]
    k = 2 / (n + 1)
    for i in range(1, x.shape[0]):
        out[i] = out[i - 1] + k * (x[i] - out[i - 1])
    return out


def elder(ohlc: np.ndarray) -> dict[str, np.ndarray]:
    _, h, low, c = ohlc.T
    e13 = ema(c, 13)
    macd = ema(c, 12) - ema(c, 26)
    hist = macd - ema(macd, 9)
    de = np.r_[0.0, np.diff(e13)]
    dh = np.r_[0.0, np.diff(hist)]
    prev_c = np.r_[c[0], c[:-1]]
    tr = np.maximum(h - low, np.maximum(np.abs(h - prev_c), np.abs(low - prev_c)))
    atr = np.empty_like(tr)
    atr[0] = tr[0]
    for i in range(1, tr.shape[0]):
        atr[i] = atr[i - 1] + (tr[i] - atr[i - 1]) / 14
    bull, bear = h - e13, low - e13
    warm = np.arange(c.shape[0]) >= 100
    return {
        "green": warm & (de > 0) & (dh > 0),
        "red": warm & (de < 0) & (dh < 0),
        "bear_rising": np.r_[False, np.diff(bear) > 0],
        "bull_falling": np.r_[False, np.diff(bull) < 0],
        "ema_up": de > 0,
        "ema_down": de < 0,
        "bear": bear,
        "bull": bull,
        "atr": atr,
        "warm": warm,
    }


def closed_index(tf: int, known_after: int) -> np.ndarray:
    """Index of the last `tf` bar closed by each 15m open + known_after (-1 if none)."""
    t15 = engine.data("gold")[15][0]
    t, _ = bars(tf)
    return np.searchsorted(t + tf * 60, t15 + known_after, side="right") - 1


def flags(mode: str, x: dict[str, np.ndarray]) -> tuple[np.ndarray, np.ndarray]:
    """(reduce buy, reduce sell) per `tf` bar."""
    if mode == "impulse":
        return x["red"], x["green"]
    if mode == "reverse":
        return x["green"], x["red"]
    w = x["warm"]
    if mode == "turn":
        return w & ~x["bear_rising"], w & ~x["bull_falling"]
    if mode == "stretch2":
        return w & (x["bear"] < -2 * x["atr"]), w & (x["bull"] > 2 * x["atr"])
    buy_ok = x["ema_up"] & (x["bear"] < 0) & x["bear_rising"]
    sell_ok = x["ema_down"] & (x["bull"] > 0) & x["bull_falling"]
    return w & ~buy_ok, w & ~sell_ok


def exit_flags(rule: str, x: dict[str, np.ndarray]) -> tuple[np.ndarray, np.ndarray]:
    """(close long, close short), true only on the bar where the colour changes."""

    def prev(v: np.ndarray) -> np.ndarray:
        return np.r_[False, v[:-1]]

    green, red = x["green"], x["red"]
    if rule == "exit_red":
        return red & ~prev(red), green & ~prev(green)
    return prev(green) & ~green, prev(red) & ~red


def hooks(cand: tuple) -> dict:
    kind, tf, rule = cand
    x = elder(bars(tf)[1])
    if kind == "exit":
        j = closed_index(tf, 900)
        # act once, on the 15m bar where a new `tf` bar has just closed
        fresh = np.r_[True, j[1:] != j[:-1]] & (j >= 0)
        long_x, short_x = exit_flags(rule, x)
        return {"exit_signal": (fresh & long_x[np.maximum(j, 0)], fresh & short_x[np.maximum(j, 0)])}
    mode, size = rule.split("_")
    w = 0.0 if size == "skip" else 0.5
    j = closed_index(tf, 0)
    buy, sell = (np.where(j >= 0, v[np.maximum(j, 0)], False) for v in flags(mode, x))
    return {"entry_gate": {"buy": np.where(buy, w, 1.0), "sell": np.where(sell, w, 1.0)}}


def label(cand: tuple) -> str:
    _, tf, rule = cand
    return f"{tf}m {rule}"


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
    """Elder values on a truncated series must equal those on the full series (no lookahead)."""
    for tf in (15, 60):
        _, ohlc = bars(tf)
        full = elder(ohlc)
        for n in (500, ohlc.shape[0] // 2, ohlc.shape[0] - 1):
            part = elder(ohlc[:n])
            assert all(np.array_equal(part[k], full[k][:n]) for k in full), (tf, n)
        for m in MODES:
            print(tf, m, "share reduced buy/sell", [round(float(v.mean()), 3) for v in flags(m, full)], file=sys.stderr)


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
    (HERE / "elder.json").write_text(json.dumps(out, indent=1) + "\n")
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
