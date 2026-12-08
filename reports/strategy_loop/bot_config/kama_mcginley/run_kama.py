"""Kaufman Adaptive MA (KAMA) and McGinley Dynamic as an entry gate or exit on the default bot.

Research only.

Mid OHLC (average of bid and ask bar values) on 15m or 1h bars.
KAMA(10, 2, 30): efficiency ratio over 10 bars sets the smoothing between EMA(2) and EMA(30) speeds, squared.
McGinley Dynamic(14): md += (close - md) / (14 * (close / md) ** 4).
Distance = (close - line) / Wilder ATR(14).
Modes (buy side shown; sell mirrors it), applied to the last closed bar:
  against: reduce a buy while the line is falling.
  with:    reduce a buy while the line is rising (reverse control).
  near:    reduce a buy unless close is at least 1 ATR below the line (keep stretched entries only).
  far:     reduce a buy while close is more than 3 ATR below the line (avoid very stretched entries).
_half = half size, _skip = no trade (near and far are tested at both). exit: close at the 15m close when the
indicator-timeframe close has just crossed back to the far side of the line (long: above it); SL and TP stay.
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

KINDS = ("kama", "mcg")
MODES = ("against", "with", "near", "far")
GRID = list(itertools.product((15, 60), KINDS, [f"{m}_{w}" for m, w in itertools.product(MODES, ("half", "skip"))]
                              + ["exit"]))
WARMUP = 200


def bars(tf: int) -> tuple[np.ndarray, np.ndarray]:
    """(open times, mid OHLC)."""
    if tf == 15:
        t, bid, ask, _ = engine.data("gold")[15]
    else:
        t5, b5, a5, _ = engine.data("gold")[5]
        t, bid, ask, _ = aggregate_bidask(t5, b5, a5, "1h")
    return t, (bid[:, :4] + ask[:, :4]) / 2


def kama(c: np.ndarray, n: int = 10, fast: int = 2, slow: int = 30) -> np.ndarray:
    out = c.astype(float).copy()
    step = np.r_[0.0, np.abs(np.diff(c))]
    path = np.cumsum(step)
    kf, ks = 2.0 / (fast + 1), 2.0 / (slow + 1)
    for i in range(n, c.shape[0]):
        vol = path[i] - path[i - n]
        er = abs(c[i] - c[i - n]) / vol if vol > 0 else 0.0
        sc = (er * (kf - ks) + ks) ** 2
        out[i] = out[i - 1] + sc * (c[i] - out[i - 1])
    return out


def mcginley(c: np.ndarray, n: int = 14) -> np.ndarray:
    out = c.astype(float).copy()
    for i in range(1, c.shape[0]):
        out[i] = out[i - 1] + (c[i] - out[i - 1]) / (n * (c[i] / out[i - 1]) ** 4)
    return out


def atr(ohlc: np.ndarray, n: int = 14) -> np.ndarray:
    _, h, low, c = ohlc.T
    pc = np.r_[c[0], c[:-1]]
    out = np.maximum(h - low, np.maximum(np.abs(h - pc), np.abs(low - pc)))
    for i in range(1, c.shape[0]):
        out[i] = out[i - 1] + (out[i] - out[i - 1]) / n
    return out


def indicator(kind: str, ohlc: np.ndarray) -> dict[str, np.ndarray]:
    c = ohlc[:, 3]
    line = kama(c) if kind == "kama" else mcginley(c)
    a = atr(ohlc)
    dist = np.divide(c - line, a, out=np.zeros_like(c), where=a > 0)
    slope = np.r_[0.0, np.diff(line)]
    warm = np.arange(c.shape[0]) >= WARMUP
    return {"warm": warm, "up": warm & (slope > 0), "down": warm & (slope < 0), "dist": np.where(warm, dist, 0.0)}


def closed_index(tf: int, known_after: int) -> np.ndarray:
    """Index of the last `tf` bar closed by each 15m open + known_after (-1 if none)."""
    t15 = engine.data("gold")[15][0]
    t, _ = bars(tf)
    return np.searchsorted(t + tf * 60, t15 + known_after, side="right") - 1


def flags(mode: str, x: dict[str, np.ndarray]) -> tuple[np.ndarray, np.ndarray]:
    """(reduce buy, reduce sell) per `tf` bar."""
    d, w = x["dist"], x["warm"]
    if mode == "against":
        return x["down"], x["up"]
    if mode == "with":
        return x["up"], x["down"]
    if mode == "near":
        return w & (d > -1.0), w & (d < 1.0)
    return w & (d < -3.0), w & (d > 3.0)


def exit_flags(x: dict[str, np.ndarray]) -> tuple[np.ndarray, np.ndarray]:
    """(close long, close short), true only on the bar where close crosses the line."""
    d = x["dist"]
    p = np.r_[0.0, d[:-1]]
    return x["warm"] & (d > 0) & (p <= 0), x["warm"] & (d < 0) & (p >= 0)


def hooks(cand: tuple) -> dict:
    tf, kind, rule = cand
    x = indicator(kind, bars(tf)[1])
    if rule == "exit":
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
    tf, kind, rule = cand
    return f"{tf}m {kind} {rule}"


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
        for kind in KINDS:
            full = indicator(kind, ohlc)
            for n in (500, ohlc.shape[0] // 2, ohlc.shape[0] - 1):
                part = indicator(kind, ohlc[:n])
                assert all(np.array_equal(part[k], full[k][:n]) for k in full), (tf, kind, n)
            shares = {m: [round(float(v.mean()), 3) for v in flags(m, full)] for m in MODES}
            crosses = sum(int(v.sum()) for v in exit_flags(full))
            print(tf, kind, "flag shares", shares, "crosses", crosses, file=sys.stderr)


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
    (HERE / "kama_mcginley.json").write_text(json.dumps(out, indent=1) + "\n")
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
