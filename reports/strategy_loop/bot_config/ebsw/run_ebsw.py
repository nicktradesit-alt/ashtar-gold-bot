"""Ehlers Even Better Sinewave (EBSW) as an entry gate or exit on the default bot.

Research only.

Mid close (average of bid and ask) on 15m or 1h bars. Fixed: high-pass duration 40, SuperSmoother period 10.
a1 = (1 - sin(2pi/40)) / cos(2pi/40); HP = 0.5 (1 + a1) (close - close[1]) + a1 HP[1].
SuperSmoother of (HP + HP[1]) / 2 with period 10 gives Filt. Wave = mean(Filt, Filt[1], Filt[2]),
power = mean of their squares, EBSW = Wave / sqrt(power), between -1 and 1.
Modes (buy side shown; sell mirrors it), applied to the last closed bar:
  falling: reduce a buy while EBSW is falling (cycle not yet turned up).
  rising:  reduce a buy while EBSW is rising (reverse control).
  upper:   reduce a buy while EBSW is above 0 (wrong half of the cycle).
  pinned:  reduce a buy while EBSW is below -0.8 (Ehlers reads a pinned value as a down trend).
_half = half size, _skip = no trade. exit: close a long at the 15m close when EBSW has just crossed below 0
on the indicator timeframe; SL and TP stay.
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

DURATION = 40
SMOOTH = 10
MODES = ("falling", "rising", "upper", "pinned")
GRID = list(itertools.product((15, 60), [f"{m}_{w}" for m, w in itertools.product(MODES, ("half", "skip"))] + ["exit"]))
WARMUP = 200


def bars(tf: int) -> tuple[np.ndarray, np.ndarray]:
    """(open times, mid OHLC)."""
    if tf == 15:
        t, bid, ask, _ = engine.data("gold")[15]
    else:
        t5, b5, a5, _ = engine.data("gold")[5]
        t, bid, ask, _ = aggregate_bidask(t5, b5, a5, "1h")
    return t, (bid[:, :4] + ask[:, :4]) / 2


def ebsw(close: np.ndarray, duration: int = DURATION, smooth: int = SMOOTH) -> np.ndarray:
    angle = 2 * np.pi / duration
    a1 = (1 - np.sin(angle)) / np.cos(angle)
    a = np.exp(-np.sqrt(2) * np.pi / smooth)
    c2 = 2 * a * np.cos(np.sqrt(2) * np.pi / smooth)
    c3 = -a * a
    c1 = 1 - c2 - c3
    hp, filt = np.zeros_like(close), np.zeros_like(close)
    for i in range(1, close.shape[0]):
        hp[i] = 0.5 * (1 + a1) * (close[i] - close[i - 1]) + a1 * hp[i - 1]
        filt[i] = c1 * (hp[i] + hp[i - 1]) / 2 + c2 * filt[i - 1] + c3 * filt[max(i - 2, 0)]
    f1, f2 = np.r_[0.0, filt[:-1]], np.r_[0.0, 0.0, filt[:-2]]
    wave = (filt + f1 + f2) / 3
    root = np.sqrt((filt**2 + f1**2 + f2**2) / 3)
    return np.divide(wave, root, out=np.zeros_like(wave), where=root > 0)


def indicator(ohlc: np.ndarray) -> dict[str, np.ndarray]:
    x = ebsw(ohlc[:, 3])
    return {"warm": np.arange(x.shape[0]) >= WARMUP, "x": x, "prev": np.r_[x[0], x[:-1]]}


def closed_index(tf: int, known_after: int) -> np.ndarray:
    """Index of the last `tf` bar closed by each 15m open + known_after (-1 if none)."""
    t15 = engine.data("gold")[15][0]
    t, _ = bars(tf)
    return np.searchsorted(t + tf * 60, t15 + known_after, side="right") - 1


def flags(mode: str, d: dict[str, np.ndarray]) -> tuple[np.ndarray, np.ndarray]:
    """(reduce buy, reduce sell) per `tf` bar."""
    x, prev, w = d["x"], d["prev"], d["warm"]
    if mode == "falling":
        return w & (x < prev), w & (x > prev)
    if mode == "rising":
        return w & (x > prev), w & (x < prev)
    if mode == "upper":
        return w & (x > 0), w & (x < 0)
    return w & (x < -0.8), w & (x > 0.8)


def exit_flags(d: dict[str, np.ndarray]) -> tuple[np.ndarray, np.ndarray]:
    """(close long, close short), true only on the bar where EBSW crosses zero against the position."""
    x, prev, w = d["x"], d["prev"], d["warm"]
    return w & (x < 0) & (prev >= 0), w & (x > 0) & (prev <= 0)


def hooks(cand: tuple) -> dict:
    tf, rule = cand
    x = indicator(bars(tf)[1])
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
    tf, rule = cand
    return f"{tf}m ebsw {rule}"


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
        full = indicator(ohlc)
        for n in (500, ohlc.shape[0] // 2, ohlc.shape[0] - 1):
            part = indicator(ohlc[:n])
            assert all(np.array_equal(part[k], full[k][:n]) for k in full), (tf, n)
        shares = {m: [round(float(v.mean()), 3) for v in flags(m, full)] for m in MODES}
        print(tf, "flag shares", shares, "exit starts", sum(int(v.sum()) for v in exit_flags(full)), file=sys.stderr)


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
    (HERE / "ebsw.json").write_text(json.dumps(out, indent=1) + "\n")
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
