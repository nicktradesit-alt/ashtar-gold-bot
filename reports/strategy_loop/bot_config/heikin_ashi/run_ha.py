"""Heikin Ashi candles (TradingView chart type) as an entry gate or exit on the default bot. Research only.

HA built from mid OHLC (average of bid and ask bar values) on 15m or 1h bars: ha_close = (o+h+l+c)/4; ha_open =
(previous ha_open + previous ha_close)/2, seeded with (o+c)/2. Green = ha_close > ha_open, red = ha_close < ha_open.
Gate modes (buy side shown; sell mirrors it), applied to the last closed HA candle:
  with:     reduce a buy while the candle is red (not yet turned the trade's way).
  counter:  reduce a buy while it is green (reverse control).
  wickless: reduce a buy while it is red with no upper wick (the strong-trend candle against the trade).
  turn:     reduce a buy while it is red and its body is not smaller than the previous body (not yet tiring).
  run3/5:   reduce a buy after 3 / 5 or more red candles in a row.
_half = half size, _skip = no trade. exit1/exit2: close at the 15m close when a newly closed HA bar is exactly the
1st / 2nd red candle after a green one (long), mirrored for shorts; SL and TP stay.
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

MODES = ("with", "counter", "wickless", "turn", "run3", "run5")
GRID = [("gate", tf, f"{m}_{w}") for tf, m, w in itertools.product((15, 60), MODES, ("half", "skip"))]
GRID += [("exit", tf, f"exit{k}") for tf, k in itertools.product((15, 60), (1, 2))]


def bars(tf: int) -> tuple[np.ndarray, np.ndarray]:
    """(open times, mid OHLC)."""
    if tf == 15:
        t, bid, ask, _ = engine.data("gold")[15]
    else:
        t5, b5, a5, _ = engine.data("gold")[5]
        t, bid, ask, _ = aggregate_bidask(t5, b5, a5, "1h")
    return t, (bid[:, :4] + ask[:, :4]) / 2


def heikin_ashi(ohlc: np.ndarray) -> dict[str, np.ndarray]:
    o, h, low, c = ohlc.T
    hc = (o + h + low + c) / 4
    ho = np.empty_like(hc)
    ho[0] = (o[0] + c[0]) / 2
    for i in range(1, hc.shape[0]):
        ho[i] = (ho[i - 1] + hc[i - 1]) / 2
    green, red = hc > ho, hc < ho
    body = np.abs(hc - ho)
    prev_body = np.r_[np.nan, body[:-1]]
    green_run = np.zeros(hc.shape[0], int)
    red_run = np.zeros(hc.shape[0], int)
    for i in range(hc.shape[0]):
        green_run[i] = (green_run[i - 1] if i else 0) + 1 if green[i] else 0
        red_run[i] = (red_run[i - 1] if i else 0) + 1 if red[i] else 0
    return {
        "green": green,
        "red": red,
        "no_upper": red & (h <= ho + 1e-9),
        "no_lower": green & (low >= ho - 1e-9),
        "red_not_tiring": red & ~(body < prev_body),
        "green_not_tiring": green & ~(body < prev_body),
        "green_run": green_run,
        "red_run": red_run,
    }


def closed_index(tf: int, known_after: int) -> np.ndarray:
    """Index of the last `tf` bar closed by each 15m open + known_after (-1 if none)."""
    t15 = engine.data("gold")[15][0]
    t, _ = bars(tf)
    return np.searchsorted(t + tf * 60, t15 + known_after, side="right") - 1


def flags(mode: str, ha: dict[str, np.ndarray]) -> tuple[np.ndarray, np.ndarray]:
    """(reduce buy, reduce sell) per `tf` bar."""
    if mode == "with":
        return ha["red"], ha["green"]
    if mode == "counter":
        return ha["green"], ha["red"]
    if mode == "wickless":
        return ha["no_upper"], ha["no_lower"]
    if mode == "turn":
        return ha["red_not_tiring"], ha["green_not_tiring"]
    n = int(mode[3:])
    return ha["red_run"] >= n, ha["green_run"] >= n


def exit_flags(k: int, ha: dict[str, np.ndarray]) -> tuple[np.ndarray, np.ndarray]:
    """(close long, close short): the k-th candle of a run that directly followed the opposite colour."""
    out = []
    for run, other in ((ha["red_run"], ha["green_run"]), (ha["green_run"], ha["red_run"])):
        before = np.r_[np.zeros(k, int), other[:-k]]
        out.append((run == k) & (before > 0))
    return out[0], out[1]


def hooks(cand: tuple) -> dict:
    kind, tf, rule = cand
    ha = heikin_ashi(bars(tf)[1])
    if kind == "exit":
        j = closed_index(tf, 900)
        # act once, on the 15m bar where a new `tf` bar has just closed
        fresh = np.r_[True, j[1:] != j[:-1]] & (j >= 0)
        long_x, short_x = exit_flags(int(rule[4:]), ha)
        return {"exit_signal": (fresh & long_x[np.maximum(j, 0)], fresh & short_x[np.maximum(j, 0)])}
    mode, size = rule.split("_")
    w = 0.0 if size == "skip" else 0.5
    j = closed_index(tf, 0)
    buy, sell = (np.where(j >= 0, x[np.maximum(j, 0)], False) for x in flags(mode, ha))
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
    """HA flags on a truncated series must equal those on the full series (no lookahead)."""
    for tf in (15, 60):
        _, ohlc = bars(tf)
        full = heikin_ashi(ohlc)
        for n in (500, ohlc.shape[0] // 2, ohlc.shape[0] - 1):
            part = heikin_ashi(ohlc[:n])
            assert all(np.array_equal(part[k], full[k][:n]) for k in full), (tf, n)
        for m in MODES:
            print(tf, m, "share reduced buy/sell", [round(float(x.mean()), 3) for x in flags(m, full)], file=sys.stderr)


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
    (HERE / "ha.json").write_text(json.dumps(out, indent=1) + "\n")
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
