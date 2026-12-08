"""Bill Williams Alligator and Awesome Oscillator (TradingView) as an entry gate or exit on the default bot.

Research only.

Mid OHLC (average of bid and ask bar values) on 15m or 1h bars, median price hl2. Alligator: jaw = SMMA13 shifted 8,
teeth = SMMA8 shifted 5, lips = SMMA5 shifted 3 (the value on a bar is the average from `shift` bars earlier).
Awesome Oscillator: AO = SMA5(hl2) - SMA34(hl2).
Gate modes (buy side shown; sell mirrors it), applied to the last closed bar:
  against:  reduce a buy while the mouth is open downward (lips < teeth < jaw).
  with:     reduce a buy while it is open upward (reverse control).
  sleeping: reduce while the three lines are not in order either way.
  awake:    reduce while they are in order either way (control for sleeping).
  aofall:   reduce a buy while AO is not rising.
  aorise:   reduce a buy while AO is rising (reverse control).
_half = half size, _skip = no trade. exit_cross: close at the 15m close when lips newly cross below teeth (long) /
above (short). exit_ao: close when AO has just fallen two bars in a row (long) / risen two (short). SL and TP stay.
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

MODES = ("against", "with", "sleeping", "awake", "aofall", "aorise")
EXITS = ("exit_cross", "exit_ao")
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


def smma(x: np.ndarray, n: int) -> np.ndarray:
    """Wilder / smoothed moving average, seeded with the first value."""
    out = np.empty_like(x)
    out[0] = x[0]
    for i in range(1, x.shape[0]):
        out[i] = out[i - 1] + (x[i] - out[i - 1]) / n
    return out


def sma(x: np.ndarray, n: int) -> np.ndarray:
    c = np.r_[0.0, np.cumsum(x)]
    out = np.full(x.shape[0], x[0])
    out[n - 1 :] = (c[n:] - c[:-n]) / n
    return out


def back(x: np.ndarray, k: int) -> np.ndarray:
    """Value from k bars earlier."""
    return np.r_[np.full(k, x[0]), x[:-k]]


def alligator(ohlc: np.ndarray) -> dict[str, np.ndarray]:
    _, h, low, _ = ohlc.T
    mid = (h + low) / 2
    jaw, teeth, lips = (back(smma(mid, n), k) for n, k in ((13, 8), (8, 5), (5, 3)))
    ao = sma(mid, 5) - sma(mid, 34)
    d = np.r_[0.0, np.diff(ao)]
    warm = np.arange(mid.shape[0]) >= 100
    return {
        "up": warm & (lips > teeth) & (teeth > jaw),
        "down": warm & (lips < teeth) & (teeth < jaw),
        "lips_below": warm & (lips < teeth),
        "lips_above": warm & (lips > teeth),
        "ao_rising": warm & (d > 0),
        "ao_falling": warm & (d < 0),
        "warm": warm,
    }


def closed_index(tf: int, known_after: int) -> np.ndarray:
    """Index of the last `tf` bar closed by each 15m open + known_after (-1 if none)."""
    t15 = engine.data("gold")[15][0]
    t, _ = bars(tf)
    return np.searchsorted(t + tf * 60, t15 + known_after, side="right") - 1


def flags(mode: str, x: dict[str, np.ndarray]) -> tuple[np.ndarray, np.ndarray]:
    """(reduce buy, reduce sell) per `tf` bar."""
    w = x["warm"]
    if mode == "against":
        return x["down"], x["up"]
    if mode == "with":
        return x["up"], x["down"]
    if mode == "sleeping":
        v = w & ~(x["up"] | x["down"])
        return v, v
    if mode == "awake":
        v = x["up"] | x["down"]
        return v, v
    if mode == "aofall":
        return w & ~x["ao_rising"], w & ~x["ao_falling"]
    return x["ao_rising"], x["ao_falling"]


def exit_flags(rule: str, x: dict[str, np.ndarray]) -> tuple[np.ndarray, np.ndarray]:
    """(close long, close short), true only on the bar where the condition starts."""

    def prev(v: np.ndarray) -> np.ndarray:
        return np.r_[False, v[:-1]]

    if rule == "exit_cross":
        long_c, short_c = x["lips_below"], x["lips_above"]
    else:
        long_c = x["ao_falling"] & prev(x["ao_falling"])
        short_c = x["ao_rising"] & prev(x["ao_rising"])
    return long_c & ~prev(long_c), short_c & ~prev(short_c)


def hooks(cand: tuple) -> dict:
    kind, tf, rule = cand
    x = alligator(bars(tf)[1])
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
    """Indicator values on a truncated series must equal those on the full series (no lookahead)."""
    for tf in (15, 60):
        _, ohlc = bars(tf)
        full = alligator(ohlc)
        for n in (500, ohlc.shape[0] // 2, ohlc.shape[0] - 1):
            part = alligator(ohlc[:n])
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
    (HERE / "alligator.json").write_text(json.dumps(out, indent=1) + "\n")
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
