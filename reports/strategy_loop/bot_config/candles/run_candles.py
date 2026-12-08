"""Candlestick patterns (TradingView-style) as an entry gate or exit on the default bot. Research only.

All patterns use mid OHLC of one closed bar (15m or 1h). For a buy (mirrored for a sell):
  wick:   lower wick >= 50% of the bar's high-low range (rejection of lower prices).
  engulf: up body that covers the previous bar's down body (bullish engulfing).
  clv:    close in the top 30% of the bar's range.
need: reduce unless the pattern is there.  avoid: reduce when it is there.  _half = half size, _skip = no trade.
exit: close at the 15m close when the last closed bar shows the opposite engulfing; SL and TP stay.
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

RULES = tuple(f"{r}_{w}" for r, w in itertools.product(("need", "avoid"), ("half", "skip")))
PATTERNS = ("wick", "engulf", "clv")
GRID = [("gate", tf, p, rule) for tf, p, rule in itertools.product((15, 60), PATTERNS, RULES)]
GRID += [("exit", tf, "engulf", "exit") for tf in (15, 60)]


def patterns(ohlc: np.ndarray, name: str) -> tuple[np.ndarray, np.ndarray]:
    """(bullish, bearish) flag per bar, using that bar and the one before only."""
    o, h, low, c = ohlc.T
    rng = h - low
    ok = rng > 0
    if name == "wick":
        return ok & (np.minimum(o, c) - low >= 0.5 * rng), ok & (h - np.maximum(o, c) >= 0.5 * rng)
    if name == "clv":
        return ok & (c - low >= 0.7 * rng), ok & (h - c >= 0.7 * rng)
    po = np.concatenate(([np.nan], o[:-1]))
    pc = np.concatenate(([np.nan], c[:-1]))
    bull = (pc < po) & (c > o) & (o <= pc) & (c >= po)
    bear = (pc > po) & (c < o) & (o >= pc) & (c <= po)
    return bull, bear


def bars(tf: int) -> tuple[np.ndarray, np.ndarray]:
    """(open times, mid OHLC)."""
    if tf == 15:
        t, bid, ask, _ = engine.data("gold")[15]
    else:
        t5, b5, a5, _ = engine.data("gold")[5]
        t, bid, ask, _ = aggregate_bidask(t5, b5, a5, "1h")
    return t, (bid[:, :4] + ask[:, :4]) / 2


def closed_values(tf: int, name: str, known_after: int) -> tuple[np.ndarray, np.ndarray]:
    """Flags of the last `tf` bar closed by (15m bar open + known_after seconds), per 15m bar; False before any."""
    t15 = engine.data("gold")[15][0]
    t, ohlc = bars(tf)
    j = np.searchsorted(t + tf * 60, t15 + known_after, side="right") - 1
    bull, bear = (np.where(j >= 0, v[np.maximum(j, 0)], False) for v in patterns(ohlc, name))
    return bull, bear


def hooks(cand: tuple) -> dict:
    kind, tf, name, rule = cand
    if kind == "exit":
        bull, bear = closed_values(tf, name, 900)  # known at this 15m bar's close
        return {"exit_signal": (bear, bull)}
    bull, bear = closed_values(tf, name, 0)  # known at this 15m bar's open
    mode, size = rule.split("_")
    w = 0.0 if size == "skip" else 0.5
    out = {}
    for side, present in (("buy", bull), ("sell", bear)):
        out[side] = np.where(~present if mode == "need" else present, w, 1.0)
    return {"entry_gate": out}


def label(cand: tuple) -> str:
    kind, tf, name, rule = cand
    return f"{tf}m {name} {rule}"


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
    """Flags on a truncated series must equal flags on the full series."""
    _, ohlc = bars(15)
    for name in PATTERNS:
        full = patterns(ohlc, name)
        for n in (500, 7000, ohlc.shape[0] - 1):
            assert all(np.array_equal(p, f[:n]) for p, f in zip(patterns(ohlc[:n], name), full, strict=True)), n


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
    (HERE / "candles.json").write_text(json.dumps(out, indent=1) + "\n")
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
