"""RSI divergence (TradingView "RSI Divergence Indicator" style) as an entry gate or exit on the default bot.
Research only.

RSI(14) of the mid close on 15m or 1h bars. Pivots are on the RSI, 5 bars each side, so a pivot is known 5 bars late.
Bullish divergence compares two RSI pivot lows 5-60 bars apart (bearish mirrors it with pivot highs and bar highs):
  regular: bar low lower, RSI higher.   hidden: bar low higher, RSI lower.
  Both are active on the confirmation bar and the 9 bars after it.
  live:    not waiting for a new pivot: the last closed bar's low is below the low at the last confirmed RSI pivot low
           (5-60 bars back) while its RSI is above that pivot's RSI.
need: reduce unless the trade side's divergence is active.  against: reduce when the opposite side's is active.
_half = half size, _skip = no trade. exit: close at the 15m close when the last closed bar confirms an opposite regular
divergence; SL and TP stay. Gates use bars closed by the entry bar's open.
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

RULES = tuple(f"{m}_{w}" for m, w in itertools.product(("need", "against"), ("half", "skip")))
KINDS = ("regular", "hidden", "live")
GRID = [("gate", tf, k, rule) for tf, k, rule in itertools.product((15, 60), KINDS, RULES)]
GRID += [("exit", tf, "regular", "exit") for tf in (15, 60)]
LB, MIN_GAP, MAX_GAP, ACTIVE = 5, 5, 60, 10


def rsi(close: np.ndarray, n: int = 14) -> np.ndarray:
    d = np.diff(close, prepend=np.nan)
    up = ta.rma(np.where(np.isfinite(d), np.maximum(d, 0), np.nan), n)
    dn = ta.rma(np.where(np.isfinite(d), np.maximum(-d, 0), np.nan), n)
    return 100 - 100 / (1 + np.divide(up, dn, out=np.full(up.shape, np.inf), where=dn != 0))


def one_side(osc: np.ndarray, price: np.ndarray, kind: str, confirm_only: bool = False) -> np.ndarray:
    """Bullish flags from (RSI, bar low). The bearish side is the same call on (-RSI, -bar high)."""
    n = osc.shape[0]
    flag = np.zeros(n, dtype=bool)
    last = None  # index of the last confirmed pivot
    for i in range(n):
        p = i - LB
        if p >= LB:
            w = osc[p - LB : i + 1]
            if np.isfinite(w).all() and osc[p] < w[:LB].min() and osc[p] <= w[LB + 1 :].min():
                if last is not None and MIN_GAP <= p - last <= MAX_GAP and kind != "live":
                    lower_price, higher_osc = price[p] < price[last], osc[p] > osc[last]
                    hidden = price[p] > price[last] and osc[p] < osc[last]
                    if (lower_price and higher_osc) if kind == "regular" else hidden:
                        flag[i : i + (1 if confirm_only else ACTIVE)] = True
                last = p
        if kind == "live" and last is not None and MIN_GAP <= i - last <= MAX_GAP:
            flag[i] = price[i] < price[last] and osc[i] > osc[last]
    return flag


def divergence(ohlc: np.ndarray, kind: str, confirm_only: bool = False) -> tuple[np.ndarray, np.ndarray]:
    r = rsi(ohlc[:, 3])
    return one_side(r, ohlc[:, 2], kind, confirm_only), one_side(-r, -ohlc[:, 1], kind, confirm_only)


def bars(tf: int) -> tuple[np.ndarray, np.ndarray]:
    """(open times, mid OHLC)."""
    if tf == 15:
        t, bid, ask, _ = engine.data("gold")[15]
    else:
        t5, b5, a5, _ = engine.data("gold")[5]
        t, bid, ask, _ = aggregate_bidask(t5, b5, a5, "1h")
    return t, (bid[:, :4] + ask[:, :4]) / 2


def closed_values(tf: int, kind: str, known_after: int, confirm_only: bool = False) -> tuple[np.ndarray, np.ndarray]:
    """Flags of the last `tf` bar closed by (15m bar open + known_after seconds), per 15m bar; False before any."""
    t15 = engine.data("gold")[15][0]
    t, ohlc = bars(tf)
    j = np.searchsorted(t + tf * 60, t15 + known_after, side="right") - 1
    flags = divergence(ohlc, kind, confirm_only)
    bull, bear = (np.where(j >= 0, v[np.maximum(j, 0)], False) for v in flags)
    return bull, bear


def hooks(cand: tuple) -> dict:
    kind, tf, name, rule = cand
    if kind == "exit":
        bull, bear = closed_values(tf, name, 900, confirm_only=True)
        return {"exit_signal": (bear, bull)}
    bull, bear = closed_values(tf, name, 0)
    mode, size = rule.split("_")
    w = 0.0 if size == "skip" else 0.5
    hit = {"buy": ~bull, "sell": ~bear} if mode == "need" else {"buy": bear, "sell": bull}
    return {"entry_gate": {side: np.where(flag, w, 1.0) for side, flag in hit.items()}}


def label(cand: tuple) -> str:
    _, tf, name, rule = cand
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
    """Flags on a truncated series must equal flags on the full series (no lookahead)."""
    for tf in (15, 60):
        _, ohlc = bars(tf)
        for kind, conf in [(k, False) for k in KINDS] + [("regular", True)]:
            full = divergence(ohlc, kind, conf)
            for n in (500, ohlc.shape[0] // 2, ohlc.shape[0] - 1):
                cut = divergence(ohlc[:n], kind, conf)
                assert all(np.array_equal(p, f[:n]) for p, f in zip(cut, full, strict=True)), (tf, kind, n)
            print(tf, kind, conf, "bull/bear share", *(round(float(f.mean()), 4) for f in full), file=sys.stderr)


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
    (HERE / "rsi_divergence.json").write_text(json.dumps(out, indent=1) + "\n")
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
