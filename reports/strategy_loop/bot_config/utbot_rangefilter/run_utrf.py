"""UT Bot Alerts and Range Filter (popular TradingView indicators) as an entry gate or exit on the default bot.

Research only.

Mid OHLC (average of bid and ask bar values) on 15m or 1h bars.
UT Bot: ATR trailing stop on close, distance = key x Wilder ATR(n); direction is up while close is above the stop.
Range Filter (DonovanWall, as in the common buy/sell script): range = mult x EMA(EMA(|close change|, n), 2n-1);
the filter line moves only when close pulls away by more than the range; direction is up after the line last rose.
Gate modes (buy side shown; sell mirrors it), applied to the last closed bar:
  against: reduce a buy while the indicator points down.
  with:    reduce a buy while it points up (stretched entries kept; reverse of against).
_half = half size, _skip = no trade. exit: close at the 15m close when the indicator has just flipped against the
position; SL and TP stay. Gates use bars closed by the entry bar's open.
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

MODES = ("against", "with")
SPECS = (("ut", 10, 1.0), ("ut", 10, 2.0), ("rf", 100, 3.0), ("rf", 50, 2.0))
GRID = [("gate", tf, s, f"{m}_{w}") for tf, s, m, w in itertools.product((15, 60), SPECS, MODES, ("half", "skip"))]
GRID += [("exit", tf, s, "exit") for tf, s in itertools.product((15, 60), SPECS)]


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
    k = 2.0 / (n + 1)
    for i in range(1, x.shape[0]):
        out[i] = out[i - 1] + (x[i] - out[i - 1]) * k
    return out


def ut_bot(ohlc: np.ndarray, n: int, key: float) -> np.ndarray:
    """+1 / -1 per bar."""
    _, h, low, c = ohlc.T
    pc = np.r_[c[0], c[:-1]]
    tr = np.maximum(h - low, np.maximum(np.abs(h - pc), np.abs(low - pc)))
    atr = tr.copy()
    for i in range(1, c.shape[0]):
        atr[i] = atr[i - 1] + (tr[i] - atr[i - 1]) / n
    out = np.ones(c.shape[0])
    stop = c[0] - key * atr[0]
    for i in range(1, c.shape[0]):
        loss = key * atr[i]
        if c[i] > stop and c[i - 1] > stop:
            stop = max(stop, c[i] - loss)
        elif c[i] < stop and c[i - 1] < stop:
            stop = min(stop, c[i] + loss)
        elif c[i] > stop:
            stop = c[i] - loss
        else:
            stop = c[i] + loss
        out[i] = 1 if c[i] > stop else -1
    return out


def range_filter(ohlc: np.ndarray, n: int, mult: float) -> np.ndarray:
    """+1 / -1 per bar (0 before the line first moves)."""
    c = ohlc[:, 3]
    r = ema(ema(np.abs(np.r_[0.0, np.diff(c)]), n), 2 * n - 1) * mult
    out = np.zeros(c.shape[0])
    f = c[0]
    for i in range(1, c.shape[0]):
        prev = f
        if c[i] > prev:
            f = max(prev, c[i] - r[i])
        else:
            f = min(prev, c[i] + r[i])
        out[i] = 1 if f > prev else -1 if f < prev else out[i - 1]
    return out


def indicator(spec: tuple, ohlc: np.ndarray) -> dict[str, np.ndarray]:
    kind, n, k = spec
    d = ut_bot(ohlc, n, k) if kind == "ut" else range_filter(ohlc, n, k)
    warm = np.arange(d.shape[0]) >= 3 * n if kind == "rf" else np.arange(d.shape[0]) >= 100
    return {"up": warm & (d > 0), "down": warm & (d < 0)}


def closed_index(tf: int, known_after: int) -> np.ndarray:
    """Index of the last `tf` bar closed by each 15m open + known_after (-1 if none)."""
    t15 = engine.data("gold")[15][0]
    t, _ = bars(tf)
    return np.searchsorted(t + tf * 60, t15 + known_after, side="right") - 1


def flags(mode: str, x: dict[str, np.ndarray]) -> tuple[np.ndarray, np.ndarray]:
    """(reduce buy, reduce sell) per `tf` bar."""
    return (x["down"], x["up"]) if mode == "against" else (x["up"], x["down"])


def exit_flags(x: dict[str, np.ndarray]) -> tuple[np.ndarray, np.ndarray]:
    """(close long, close short), true only on the bar where the direction flips."""

    def prev(v: np.ndarray) -> np.ndarray:
        return np.r_[False, v[:-1]]

    return x["down"] & prev(x["up"]), x["up"] & prev(x["down"])


def hooks(cand: tuple) -> dict:
    kind, tf, spec, rule = cand
    x = indicator(spec, bars(tf)[1])
    if kind == "exit":
        j = closed_index(tf, 900)
        # act once, on the 15m bar where a new `tf` bar has just closed
        fresh = np.r_[True, j[1:] != j[:-1]] & (j >= 0)
        long_x, short_x = exit_flags(x)
        return {"exit_signal": (fresh & long_x[np.maximum(j, 0)], fresh & short_x[np.maximum(j, 0)])}
    mode, size = rule.split("_")
    w = 0.0 if size == "skip" else 0.5
    j = closed_index(tf, 0)
    buy, sell = (np.where(j >= 0, v[np.maximum(j, 0)], False) for v in flags(mode, x))
    return {"entry_gate": {"buy": np.where(buy, w, 1.0), "sell": np.where(sell, w, 1.0)}}


def label(cand: tuple) -> str:
    _, tf, (kind, n, k), rule = cand
    return f"{tf}m {kind} {n}/{k:g} {rule}"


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
        for spec in SPECS:
            full = indicator(spec, ohlc)
            for n in (500, ohlc.shape[0] // 2, ohlc.shape[0] - 1):
                part = indicator(spec, ohlc[:n])
                assert all(np.array_equal(part[k], full[k][:n]) for k in full), (tf, spec, n)
            flips = sum(int(v.sum()) for v in exit_flags(full))
            print(tf, spec, "share up/down", [round(float(v.mean()), 3) for v in full.values()], "flips", flips,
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
    (HERE / "utbot_rangefilter.json").write_text(json.dumps(out, indent=1) + "\n")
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
