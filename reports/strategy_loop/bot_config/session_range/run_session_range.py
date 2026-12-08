"""Session range (Asian range, London opening hour) as an entry gate or exit on the default bot.

Research only.

Mid prices (average of bid and ask) on 15m bars. The range is the high and low of one UTC window of the day:
asia = 00:00-07:00, london = 07:00-08:00 (fixed UTC, daylight saving ignored). A day counts only if at least
80% of the window's bars exist (3 of 4 for the London hour). The range applies from the window's end to 24:00
UTC of the same day; outside that, and on days without a range, nothing changes.
Modes (buy side shown; sell mirrors it), applied to the last closed bar:
  below:   reduce a buy while the close is below the range low (against a breakdown).
  above:   reduce a buy while the close is above the range high.
  inside:  reduce a buy while the close is inside the range.
  unswept: reduce a buy while no bar since the window ended has traded below the range low.
  wide:    reduce either side while the range is wider than the median of the previous 20 ranges.
  narrow:  reduce either side while it is not wider than that median (reverse control of wide).
_half = half size, _skip = no trade. exit: close a long at the 15m close when the close has just crossed below
the range low; SL and TP stay.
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

SESSIONS = {"asia": (0, 7), "london": (7, 8)}
MODES = ("below", "above", "inside", "unswept", "wide", "narrow")
GRID = list(itertools.product(SESSIONS, [f"{m}_{w}" for m, w in itertools.product(MODES, ("half", "skip"))] + ["exit"]))
MEDIAN_DAYS = 20


def bars() -> tuple[np.ndarray, np.ndarray]:
    """(15m open times, mid OHLC)."""
    t, bid, ask, _ = engine.data("gold")[15]
    return t, (bid[:, :4] + ask[:, :4]) / 2


def indicator(session: str, t: np.ndarray, ohlc: np.ndarray) -> dict[str, np.ndarray]:
    """Per 15m bar, known at that bar's close."""
    start, end = SESSIONS[session]
    need = int(np.ceil(0.8 * (end - start) * 4))
    day, sec = t // 86400, t % 86400
    n = t.shape[0]
    valid = np.zeros(n, bool)
    hi, lo = np.full(n, np.nan), np.full(n, np.nan)
    swept_lo, swept_hi = np.zeros(n, bool), np.zeros(n, bool)
    wide, rated = np.zeros(n, bool), np.zeros(n, bool)
    widths: list[float] = []
    edges = np.r_[0, np.flatnonzero(np.diff(day)) + 1, n]
    for a, b in itertools.pairwise(edges):
        inside = a + np.flatnonzero((sec[a:b] >= start * 3600) & (sec[a:b] < end * 3600))
        if inside.size < need:
            continue
        top, bottom = ohlc[inside, 1].max(), ohlc[inside, 2].min()
        # bars whose close is at or after the window's end, so the range is complete
        after = a + np.flatnonzero(sec[a:b] + 900 >= end * 3600)
        if after.size == 0:
            continue
        valid[after], hi[after], lo[after] = True, top, bottom
        post = sec[after] >= end * 3600
        swept_lo[after] = np.logical_or.accumulate(post & (ohlc[after, 2] < bottom))
        swept_hi[after] = np.logical_or.accumulate(post & (ohlc[after, 1] > top))
        if len(widths) >= MEDIAN_DAYS:
            rated[after] = True
            wide[after] = (top - bottom) > np.median(widths[-MEDIAN_DAYS:])
        widths.append(float(top - bottom))
    return {"valid": valid, "hi": hi, "lo": lo, "swept_lo": swept_lo, "swept_hi": swept_hi,
            "wide": wide, "rated": rated, "close": ohlc[:, 3].copy()}


def flags(mode: str, d: dict[str, np.ndarray]) -> tuple[np.ndarray, np.ndarray]:
    """(reduce buy, reduce sell) per 15m bar."""
    v, c, hi, lo = d["valid"], d["close"], d["hi"], d["lo"]
    below, above = v & (c < lo), v & (c > hi)
    if mode == "below":
        return below, above
    if mode == "above":
        return above, below
    if mode == "inside":
        inside = v & (c >= lo) & (c <= hi)
        return inside, inside
    if mode == "unswept":
        return v & ~d["swept_lo"], v & ~d["swept_hi"]
    both = d["rated"] & (d["wide"] if mode == "wide" else ~d["wide"])
    return both, both


def exit_flags(d: dict[str, np.ndarray]) -> tuple[np.ndarray, np.ndarray]:
    """(close long, close short), true only on the bar where the close crosses out of the range against it."""
    v, c, hi, lo = d["valid"], d["close"], d["hi"], d["lo"]
    prev = np.r_[c[0], c[:-1]]
    return v & (c < lo) & (prev >= lo), v & (c > hi) & (prev <= hi)


def hooks(cand: tuple) -> dict:
    session, rule = cand
    t, ohlc = bars()
    d = indicator(session, t, ohlc)
    if rule == "exit":
        return {"exit_signal": exit_flags(d)}
    mode, size = rule.split("_")
    w = 0.0 if size == "skip" else 0.5
    # last 15m bar closed by each entry bar's open; it must be from the same UTC day
    j = np.searchsorted(t + 900, t, side="right") - 1
    k = np.maximum(j, 0)
    same = (j >= 0) & (t[k] // 86400 == t // 86400)
    buy, sell = (same & v[k] for v in flags(mode, d))
    return {"entry_gate": {"buy": np.where(buy, w, 1.0), "sell": np.where(sell, w, 1.0)}}


def label(cand: tuple) -> str:
    return f"{cand[0]} {cand[1]}"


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
    t, ohlc = bars()
    for session in SESSIONS:
        full = indicator(session, t, ohlc)
        # include cuts inside a window and just after one, not only at arbitrary points
        mid = t.shape[0] // 2
        for n in (3000, mid, *range(mid + 1, mid + 97, 5), t.shape[0] - 1):
            part = indicator(session, t[:n], ohlc[:n])
            for k in full:
                nan = full[k].dtype.kind == "f"
                assert np.array_equal(part[k], full[k][:n], equal_nan=nan), (session, k, n)
        shares = {m: [round(float(v.mean()), 3) for v in flags(m, full)] for m in MODES}
        print(session, "flag shares", shares, "exit starts", [int(v.sum()) for v in exit_flags(full)],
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
    (HERE / "session_range.json").write_text(json.dumps(out, indent=1) + "\n")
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
