"""Momentum ideas (research, backtest only).

1. A separate momentum bot: when price moves fast one way (at least `mult` x ATR over the last
   `bars` closed bars), enter the same way at the next bar's open (buy at the ask, sell at the bid),
   stop `stop_atr` x ATR away, target `rr` x the stop, exit after `hold` bars at the latest.
   One position at a time, the same blocked hours (0, 2, 8, 20 UTC) as the default, 1% risk,
   $2,000 start, $7/lot, 100 oz/lot, 0.01 lot minimum, 1:100. When one bar touches both the stop
   and the target, the stop is taken. Settings are picked on the tune window only and then run
   held-out and in the 4 walk-forward test folds.
2. The opposite: the default bot skipping its usual band trades right after a fast move against
   the trade ("don't catch a falling knife").
"""

from __future__ import annotations

import itertools
import statistics
import sys
from datetime import UTC, datetime
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[0] / "ema_grid"))
sys.path.insert(0, str(HERE.parents[0] / "indicator_research"))
import engine  # noqa: E402
import mlfeat  # noqa: E402
import ta  # noqa: E402

from ashtar_bot.indicators import hypertrend  # noqa: E402

CONTRACT = 100.0
COMMISSION_PER_LOT_RT = 7.0
BLOCKED_HOURS = {0, 2, 8, 20}


def htf_direction(t: np.ndarray, mid: np.ndarray, minutes: int) -> np.ndarray:
    """1h HyperTrend direction known at each bar's open (closed 1h bars only)."""

    from emafeat import _resample

    kt, _, kh, kl, kc = _resample(t, mid[:, 0], mid[:, 1], mid[:, 2], mid[:, 3], minutes)
    d = hypertrend(kh, kl, kc).direction.astype(float)
    j = np.searchsorted(kt + minutes * 60, t, side="right") - 1
    return np.where(j >= 0, d[np.maximum(j, 0)], 0.0)


def simulate(t: np.ndarray, bid: np.ndarray, ask: np.ndarray, start: int, end: int, *, bars: int, mult: float,
             stop_atr: float, rr: float, hold: int, htf: np.ndarray | None, risk: float = 0.01,
             balance: float = 2000.0) -> dict[str, float]:
    mid = (bid + ask) / 2
    atr = ta.atr(mid[:, 1], mid[:, 2], mid[:, 3], 14)
    move = np.full(t.shape[0], np.nan)
    move[bars:] = (mid[bars:, 3] - mid[:-bars, 3]) / atr[bars:]
    hours = (t // 3600) % 24
    equity = peak = balance
    max_dd = 0.0
    rs: list[float] = []
    pnls: list[float] = []
    i = max(start, 220)
    while i < min(end, t.shape[0] - 1) - 1:
        m = move[i]
        if not np.isfinite(m) or abs(m) < mult or not np.isfinite(atr[i]):
            i += 1
            continue
        side = 1 if m > 0 else -1
        if hours[i + 1] in BLOCKED_HOURS or (htf is not None and htf[i + 1] != side):
            i += 1
            continue
        if equity <= peak * 0.73:
            break
        entry = ask[i + 1, 0] if side > 0 else bid[i + 1, 0]
        dist = stop_atr * atr[i]
        lots = np.floor(equity * risk / (dist * CONTRACT) / 0.01) * 0.01
        if lots < 0.01:
            i += 1
            continue
        stop = entry - side * dist
        target = entry + side * dist * rr
        exit_price = None
        j = i + 1
        while j < min(i + 1 + hold, t.shape[0]):
            lo, hi = (bid[j, 2], bid[j, 1]) if side > 0 else (ask[j, 2], ask[j, 1])
            if (side > 0 and lo <= stop) or (side < 0 and hi >= stop):
                exit_price = stop
                break
            if (side > 0 and hi >= target) or (side < 0 and lo <= target):
                exit_price = target
                break
            j += 1
        if exit_price is None:
            j = min(i + hold, t.shape[0] - 1)
            exit_price = bid[j, 3] if side > 0 else ask[j, 3]
        pnl = (exit_price - entry) * side * lots * CONTRACT - COMMISSION_PER_LOT_RT * lots
        equity += pnl
        peak = max(peak, equity)
        max_dd = max(max_dd, (peak - equity) / peak)
        pnls.append(pnl)
        rs.append(pnl / (dist * lots * CONTRACT))
        i = j + 1
    months = (t[min(end, t.shape[0]) - 1] - t[start]) / (86400 * 30.4375)
    return {
        "trades": len(pnls), "trades_per_month": round(len(pnls) / months, 1) if months > 0 else 0.0,
        "net": round(sum(pnls), 2), "win_rate": round(float(np.mean([p > 0 for p in pnls])), 3) if pnls else 0.0,
        "avg_r": round(float(np.mean(rs)), 3) if rs else 0.0, "max_dd_pct": round(100 * max_dd, 2),
    }


def index_at(t: np.ndarray, when: datetime | None) -> int:
    return t.shape[0] if when is None else int(np.searchsorted(t, int(when.timestamp())))


def main() -> None:
    out: dict[str, object] = {"orders_sent": False}
    for tf in (15, 5):
        t, b, a = engine.data("gold")[tf][:3]
        htf = htf_direction(t, (b + a) / 2, 60)
        grid = list(itertools.product((1, 2, 4), (1.0, 1.5, 2.0, 3.0), (1.0, 1.5), (1.0, 1.5, 2.0), (None, "1h")))
        tune = []
        for bars, mult, stop, rr, filt in grid:
            hold = 16 if tf == 15 else 48
            starts = [index_at(t, engine.window("tune", off)[0]) for off in engine.TUNE_OFFSETS]
            stop_i = index_at(t, engine.window("tune")[1])
            nets = [simulate(t, b, a, s, stop_i, bars=bars, mult=mult, stop_atr=stop, rr=rr, hold=hold,
                             htf=htf if filt else None)["net"] for s in starts]
            tune.append(((bars, mult, stop, rr, filt, hold), statistics.median(nets)))
        tune.sort(key=lambda kv: -kv[1])
        rows = []
        for (bars, mult, stop, rr, filt, hold), med in tune[:5]:
            kw = dict(bars=bars, mult=mult, stop_atr=stop, rr=rr, hold=hold, htf=htf if filt else None)
            oos_start = index_at(t, engine.window("oos")[0])
            held = simulate(t, b, a, oos_start, t.shape[0], **kw)
            wf = [simulate(t, b, a, index_at(t, engine.FOLDS[k][2]), index_at(t, engine.FOLDS[k][3]), **kw)["net"]
                  for k in range(4)]
            full = simulate(t, b, a, 0, t.shape[0], **kw)
            rows.append({"settings": {"bars": bars, "mult": mult, "stop_atr": stop, "rr": rr, "filter": filt,
                                      "hold_bars": hold}, "tune_median": med, "held_out": held, "wf_test": wf,
                         "full": full})
            print(tf, rows[-1], flush=True)
        out[f"momentum_bot_{tf}m"] = {"configs_tried": len(grid), "profitable_in_tune": sum(m > 0 for _, m in tune),
                                       "top5": rows}
    # 2. Skip band trades right after a fast move against the trade.
    t5, b5, a5, _ = engine.data("gold")[5]
    t15 = engine.data("gold")[15][0]
    F = mlfeat.Features(t5, b5, a5, t15)
    fast = F.dirn["fast_move_1h"]
    base_tune = statistics.median(engine.run({"window": "tune", "offset": o, "commission": True})["net_pnl"]
                                  for o in engine.TUNE_OFFSETS)
    base_oos = engine.run({"window": "oos", "commission": True})["net_pnl"]
    knife = []
    for x in (1.5, 2.0, 3.0):
        gate = {"buy": np.where(fast <= -x, 0.0, 1.0), "sell": np.where(fast >= x, 0.0, 1.0)}
        med = statistics.median(engine.run({"window": "tune", "offset": o, "commission": True,
                                            "kw": {"entry_gate": gate}})["net_pnl"] for o in engine.TUNE_OFFSETS)
        oos = engine.run({"window": "oos", "commission": True, "kw": {"entry_gate": gate}})
        knife.append({"skip_after_move_against_atr": x, "tune_median": med, "held_out": oos["net_pnl"],
                      "held_out_trades_per_month": oos["trades_per_month"]})
        print("knife", knife[-1], flush=True)
    out["skip_after_fast_move_against"] = {"baseline_tune_median": base_tune, "baseline_held_out": base_oos,
                                           "rows": knife}
    import json

    (HERE / "momentum.json").write_text(json.dumps(out, indent=1, default=str))
    print("done", datetime.now(UTC).isoformat())


if __name__ == "__main__":
    main()
