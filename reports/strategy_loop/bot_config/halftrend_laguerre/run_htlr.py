"""HalfTrend and Ehlers Laguerre RSI as an entry gate or exit on the default bot.

Research only. Mid prices (average of bid and ask).

HalfTrend (after the public TradingView script by everget), amplitude A, on 15m or 1h bars. Rules (buy side shown,
sell mirrors it): against_half / against_skip = half size / no trade for a buy while HalfTrend is down;
with_half = half size for a buy while HalfTrend is up; exit = close a long when HalfTrend flips to down.

Laguerre RSI (Ehlers), gamma g, 15m bars, value 0..1. need_half / need_skip = reduce a buy unless the value is below
0.2; knife_half / knife_skip = reduce a buy while it is below 0.2; exit = close a long when the value crosses back
below 0.8. SL and TP stay for both exits. Gates use bars closed by the entry bar's open.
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

HT_RULES = ("against_half", "against_skip", "with_half", "exit")
LR_RULES = ("need_half", "need_skip", "knife_half", "knife_skip", "exit")
GRID = [("ht", a, tf, r) for a, tf, r in itertools.product((2, 4), (15, 60), HT_RULES)] + [
    ("lrsi", g, 15, r) for g, r in itertools.product((0.5, 0.7, 0.85), LR_RULES)
]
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


def halftrend(ohlc: np.ndarray, amp: int) -> np.ndarray:
    """True where HalfTrend is down, known at that bar's close. The line itself and the ATR channel are not needed."""
    h, low, c = ohlc[:, 1], ohlc[:, 2], ohlc[:, 3]
    down = np.zeros(len(c), dtype=bool)
    trend = next_trend = 0
    max_low, min_high = low[0], h[0]
    for i in range(len(c)):
        j, p = max(i - amp + 1, 0), max(i - 1, 0)
        high_price, low_price = h[j : i + 1].max(), low[j : i + 1].min()
        high_ma, low_ma = h[j : i + 1].mean(), low[j : i + 1].mean()
        if next_trend == 1:
            max_low = max(low_price, max_low)
            if high_ma < max_low and c[i] < low[p]:
                trend, next_trend, min_high = 1, 0, high_price
        else:
            min_high = min(high_price, min_high)
            if low_ma > min_high and c[i] > h[p]:
                trend, next_trend, max_low = 0, 1, low_price
        down[i] = trend == 1
    return down


def laguerre_rsi(close: np.ndarray, g: float) -> np.ndarray:
    out = np.full(len(close), 0.5)
    l0 = l1 = l2 = l3 = float(close[0])
    for i, x in enumerate(close.tolist()):
        a, b, c = l0, l1, l2
        l0 = (1 - g) * x + g * l0
        l1 = -g * l0 + a + g * l1
        l2 = -g * l1 + b + g * l2
        l3 = -g * l2 + c + g * l3
        diffs = (l0 - l1, l1 - l2, l2 - l3)
        up = sum(d for d in diffs if d > 0)
        total = sum(abs(d) for d in diffs)
        if total > 1e-9:
            out[i] = up / total
        elif i:
            out[i] = out[i - 1]
    return out


def hooks(cand: tuple) -> dict:
    kind, param, tf, rule = cand
    t, ohlc = bars(tf)
    t15, _ = bars(15)
    if kind == "ht":
        down = halftrend(ohlc, param)
        up = ~down
        prev = np.r_[down[0], down[:-1]]
        cross_long, cross_short = down & ~prev, up & prev
    else:
        v = laguerre_rsi(ohlc[:, 3], param)
        prev = np.r_[v[0], v[:-1]]
        cross_long, cross_short = (v < 0.8) & (prev >= 0.8), (v > 0.2) & (prev <= 0.2)
    if rule == "exit":
        # fire on the 15m bar at whose close the indicator bar has just completed
        j = np.searchsorted(t + tf * 60, t15 + 900, side="right") - 1
        fresh = (j >= 0) & (j != np.r_[-1, j[:-1]])
        k = np.maximum(j, 0)
        return {"exit_signal": (fresh & cross_long[k], fresh & cross_short[k])}
    if kind == "ht":
        mode, size = rule.split("_")
        buy_flag, sell_flag = (down, up) if mode == "against" else (up, down)
    else:
        mode, size = rule.split("_")
        low_v, high_v = v < 0.2, v > 0.8
        buy_flag, sell_flag = (~low_v, ~high_v) if mode == "need" else (low_v, high_v)
    w = 0.0 if size == "skip" else 0.5
    # last indicator bar closed by each entry bar's open
    j = np.searchsorted(t + tf * 60, t15, side="right") - 1
    k = np.maximum(j, 0)
    buy, sell = ((j >= 0) & x[k] for x in (buy_flag, sell_flag))
    return {"entry_gate": {"buy": np.where(buy, w, 1.0), "sell": np.where(sell, w, 1.0)}}


def label(cand: tuple) -> str:
    kind, param, tf, rule = cand
    if kind == "ht":
        return f"HalfTrend A{param} {'1h' if tf == 60 else '15m'} {rule}"
    return f"LaguerreRSI g{param} {rule}"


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
    for tf in (15, 60):
        t, ohlc = bars(tf)
        series = {"ht2": lambda x: halftrend(x, 2), "ht4": lambda x: halftrend(x, 4)}
        if tf == 15:
            series |= {f"lr{g}": (lambda x, g=g: laguerre_rsi(x[:, 3], g)) for g in (0.5, 0.7, 0.85)}
        for name, fn in series.items():
            full = fn(ohlc)
            mid = len(t) // 2
            for n in (3000, *range(mid, mid + 97, 13), len(t) - 1):
                assert np.array_equal(fn(ohlc[:n]), full[:n]), (tf, name, n)
            flags = (full,) if full.dtype == bool else (full < 0.2, full > 0.8)
            share = [float(f.mean()) for f in flags]
            print(tf, name, "share", np.round(share, 3), file=sys.stderr)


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
    (HERE / "halftrend_laguerre.json").write_text(json.dumps(out, indent=1) + "\n")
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
