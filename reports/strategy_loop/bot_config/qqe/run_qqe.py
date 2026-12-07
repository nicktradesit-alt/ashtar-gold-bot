"""QQE (Quantitative Qualitative Estimation) as a gate or exit on the default bot. Research only: no orders.

RsiMa = EMA(RSI(close, n), sf); delta = EMA(EMA(|RsiMa - RsiMa[1]|, 2n-1), 2n-1) * factor; a ratcheting
trailing level at RsiMa -/+ delta flips the state when RsiMa crosses it. State +1 = up, -1 = down.
Gate (value from bars closed by the entry bar's open): `with` = skip/half unless the state agrees with the
trade side; `against` = skip/half when the state agrees. Exit: close at the 15m bar close when the state
flips against the position (on the bar where that flip is first known); SL and TP stay.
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
sys.path.insert(0, str(REPORTS / "indicator_research"))
import engine  # noqa: E402
import ta  # noqa: E402

from ashtar_bot.timeframes import aggregate_bidask  # noqa: E402

PARAMS = ((14, 5, 4.236), (6, 5, 3.0))  # classic QQE; the faster setting used by "QQE MOD"
GRID = [
    (n, sf, k, tf, rule)
    for (n, sf, k), tf, rule in itertools.product(
        PARAMS, (15, 60), ("with_skip", "with_half", "against_skip", "against_half", "exit")
    )
]


def qqe_state(c: np.ndarray, n: int, sf: int, factor: float) -> np.ndarray:
    """+1 / -1 per bar (0 during warm-up), using that bar and earlier bars only."""
    ma = ta.ema(ta.rsi(c, n), sf)
    step = np.abs(np.diff(ma, prepend=ma[0]))
    wilders = 2 * n - 1
    delta = ta.ema(ta.ema(step, wilders), wilders) * factor
    state = np.zeros(c.shape[0])
    long_band = short_band = float("nan")
    trend = 1
    for i in range(1, c.shape[0]):
        if not (np.isfinite(ma[i]) and np.isfinite(delta[i])):
            continue
        new_long, new_short = ma[i] - delta[i], ma[i] + delta[i]
        old_long, old_short = long_band, short_band
        if np.isfinite(old_long):
            if ma[i] > old_short and ma[i - 1] <= old_short:
                trend = 1
            elif ma[i] < old_long and ma[i - 1] >= old_long:
                trend = -1
            long_band = max(old_long, new_long) if ma[i - 1] > old_long and ma[i] > old_long else new_long
            short_band = min(old_short, new_short) if ma[i - 1] < old_short and ma[i] < old_short else new_short
            state[i] = trend
        else:
            long_band, short_band = new_long, new_short
    return state


def closed_state(n: int, sf: int, k: float, tf: int, known_after: int) -> np.ndarray:
    """State of the last `tf` bar closed by (15m bar open + known_after seconds), per 15m bar."""
    t15, b15, a15, _ = engine.data("gold")[15]
    if tf == 15:
        t, bid, ask = t15, b15, a15
    else:
        t5, b5, a5, _ = engine.data("gold")[5]
        t, bid, ask, _ = aggregate_bidask(t5, b5, a5, "1h")
    state = qqe_state((bid[:, 3] + ask[:, 3]) / 2, n, sf, k)
    j = np.searchsorted(t + tf * 60, t15 + known_after, side="right") - 1
    return np.where(j >= 0, state[np.maximum(j, 0)], 0.0)


def hooks(cand: tuple) -> dict:
    n, sf, k, tf, rule = cand
    if rule == "exit":
        s = closed_state(n, sf, k, tf, 900)  # known at this 15m bar's close
        before = np.concatenate([[0.0], s[:-1]])
        return {"exit_signal": ((s == -1) & (before == 1), (s == 1) & (before == -1))}
    s = closed_state(n, sf, k, tf, 0)  # known at this 15m bar's open
    mode, size = rule.split("_")
    w = 0.0 if size == "skip" else 0.5
    out = {}
    for side, sign in (("buy", 1), ("sell", -1)):
        agrees = s == sign
        hit = agrees if mode == "against" else (s == -sign)  # warm-up (0) leaves the trade unchanged
        out[side] = np.where(hit, w, 1.0)
    return {"entry_gate": out}


def evaluate(cand: tuple | None) -> dict:
    kw = {} if cand is None else hooks(cand)

    def run(win: str, offset: int = 0) -> dict:
        return engine.run({"window": win, "offset": offset, "commission": True, "kw": kw})

    tune = [run("tune", o) for o in engine.TUNE_OFFSETS]
    held = run("oos")
    return {
        "setting": "default" if cand is None else f"rsi{cand[0]} sf{cand[1]} k{cand[2]:g} {cand[3]}m {cand[4]}",
        "tune_median": statistics.median(r["net_pnl"] for r in tune),
        "tune_runs": [r["net_pnl"] for r in tune],
        "tune_trades": tune[0]["trades"],
        "held_out": {x: held[x] for x in ("net_pnl", "trades", "win_rate", "max_dd_pct", "halted")},
        "held_out_starts": [run("oos", o)["net_pnl"] for o in engine.OFFSETS],
        "folds": [run(f"wf{i}test")["net_pnl"] for i in (1, 2, 3, 4)],
    }


def main() -> None:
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
    (HERE / "qqe.json").write_text(json.dumps(out, indent=1) + "\n")
    for r in [base, *rows]:
        h = r["held_out"]
        print(f"| {r['setting']} | {r['tune_median']:,.0f} | {h['net_pnl']:,.0f} | {h['max_dd_pct']} | "
              f"{r.get('starts_beat', '-')}/7 | {r.get('folds_beat', '-')}/4 | {r.get('pass', '-')} |"
              f" {' / '.join(f'{x:,.0f}' for x in r['folds'])} | tr {r['tune_trades']}/{h['trades']}")


if __name__ == "__main__":
    main()
