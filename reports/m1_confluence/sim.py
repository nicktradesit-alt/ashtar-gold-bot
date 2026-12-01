"""Small bid/ask simulator for standalone MA-confluence entries (backtest only, no broker).

Accounting mirrors the NWE engine's labelled assumptions where it can:
- market entry at the bar OPEN (buy at ask, sell at bid) on the bar after the signal bar closed;
- stop = stop_k x ATR(14) of the last closed 15m bar; target = target_r x stop distance;
- exits on bid (buys) / ask (sells); stop first when a bar reaches both; gaps through the stop
  fill at the open; the entry bar itself can stop the trade out (stop_out convention);
- risk 3.5% of marked equity, halved below 87.5% of peak (soft throttle); 0.01-lot minimum and
  step, 100 oz per lot, 1:100 leverage; $/lot round-turn commission; 10% daily loss cap
  precheck; 27% trailing halt flattens and stops trading; one position at a time;
- a position open across a missing-data gap (> 3 h that is not the normal weekend close) is
  closed at the last bar before the gap (reason data_gap) so missing days never fill trades.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

OZ = 100.0
LEVERAGE = 100.0
MIN_LOT = 0.01


@dataclass
class SimConfig:
    stop_k: float = 1.5
    target_r: float = 1.0
    risk: float = 0.035
    commission_rt: float = 7.0
    max_hold: int = 240
    cooldown: int = 15
    halt: float = 0.27
    soft: float = 0.125
    daily_cap: float = 0.10


def _weekend_gap(t0: int, t1: int) -> bool:
    wd0 = ((t0 // 86400) + 3) % 7  # 0 = Monday
    return wd0 == 4 and (t1 - t0) < 3 * 86400


def simulate(
    times: np.ndarray,
    bid: np.ndarray,
    ask: np.ndarray,
    signal: np.ndarray,
    atr_ref: np.ndarray,
    allowed: np.ndarray,
    cfg: SimConfig,
    start_cash: float = 2000.0,
) -> dict:
    n = times.shape[0]
    cash = start_cash
    peak = start_cash
    max_dd = 0.0
    halted = False
    day = -1
    day_anchor = start_cash
    pos: dict | None = None
    trades: list[dict] = []
    last_exit = -(10**9)
    min_lot_skips = 0
    per_lot_comm = cfg.commission_rt

    def close(p: dict, price: float, reason: str, i: int) -> None:
        nonlocal cash, last_exit
        sign = 1 if p["side"] > 0 else -1
        pnl = sign * (price - p["entry"]) * p["lots"] * OZ - per_lot_comm * p["lots"]
        cash += pnl
        trades.append(
            {
                "side": "buy" if sign > 0 else "sell",
                "entry_index": p["i"],
                "exit_index": i,
                "entry_time": int(times[p["i"]]),
                "exit_time": int(times[i]),
                "entry": p["entry"],
                "exit": price,
                "lots": p["lots"],
                "stop_distance": p["dist"],
                "pnl": pnl,
                "reason": reason,
            }
        )
        last_exit = i

    def manage(p: dict, i: int, from_open: bool) -> bool:
        bar = bid[i] if p["side"] > 0 else ask[i]
        o, h, low, c = (float(x) for x in bar)
        if p["side"] > 0:
            if not from_open and o <= p["stop"]:
                close(p, o, "stop_gap", i)
                return True
            if not from_open and o >= p["target"]:
                close(p, o, "target_gap", i)
                return True
            if low <= p["stop"]:
                close(p, p["stop"], "entry_bar_stop" if from_open else "stop", i)
                return True
            if h >= p["target"]:
                close(p, p["target"], "target", i)
                return True
        else:
            if not from_open and o >= p["stop"]:
                close(p, o, "stop_gap", i)
                return True
            if not from_open and o <= p["target"]:
                close(p, o, "target_gap", i)
                return True
            if h >= p["stop"]:
                close(p, p["stop"], "entry_bar_stop" if from_open else "stop", i)
                return True
            if low <= p["target"]:
                close(p, p["target"], "target", i)
                return True
        if i - p["i"] >= cfg.max_hold:
            close(p, c, "time_stop", i)
            return True
        return False

    for i in range(n):
        d = int(times[i]) // 86400
        if pos is not None and i > pos["i"]:
            if manage(pos, i, False):
                pos = None
        mark = cash
        if pos is not None:
            px = bid[i, 3] if pos["side"] > 0 else ask[i, 3]
            mark += (1 if pos["side"] > 0 else -1) * (float(px) - pos["entry"]) * pos["lots"] * OZ
        if d != day:
            day, day_anchor = d, mark
        peak = max(peak, mark)
        if peak > 0:
            max_dd = max(max_dd, (peak - mark) / peak)
        if not halted and mark <= peak * (1 - cfg.halt):
            if pos is not None:
                close(pos, float(bid[i, 3] if pos["side"] > 0 else ask[i, 3]), "trailing_drawdown_halt", i)
                pos = None
            halted = True
        if (
            pos is not None
            and i + 1 < n
            and times[i + 1] - times[i] > 3 * 3600
            and not _weekend_gap(int(times[i]), int(times[i + 1]))
        ):
            close(pos, float(bid[i, 3] if pos["side"] > 0 else ask[i, 3]), "data_gap", i)
            pos = None
        if halted or pos is not None or not allowed[i] or signal[i] == 0 or i - last_exit < cfg.cooldown:
            continue
        if i + 1 < n and times[i + 1] - times[i] > 3 * 3600 and not _weekend_gap(int(times[i]), int(times[i + 1])):
            continue  # last bar before a data gap: no entry
        atr = float(atr_ref[i])
        if not math.isfinite(atr) or atr <= 0:
            continue
        side = 1 if signal[i] > 0 else -1
        fill = float(ask[i, 0] if side > 0 else bid[i, 0])
        dist = cfg.stop_k * atr
        risk = cfg.risk / 2 if mark <= peak * (1 - cfg.soft) else cfg.risk
        lots = math.floor(mark * risk / (dist * OZ) / MIN_LOT + 1e-9) * MIN_LOT
        max_lots = math.floor(mark * LEVERAGE / (fill * OZ) / MIN_LOT + 1e-9) * MIN_LOT
        lots = round(min(lots, max_lots), 2)
        if lots < MIN_LOT:
            min_lot_skips += 1
            continue
        remaining = cfg.daily_cap * day_anchor + (mark - day_anchor)
        if dist * lots * OZ + per_lot_comm * lots > remaining:
            continue
        pos = {
            "side": side,
            "entry": fill,
            "lots": lots,
            "dist": dist,
            "i": i,
            "stop": fill - side * dist,
            "target": fill + side * cfg.target_r * dist,
        }
        if manage(pos, i, True):
            pos = None
    if pos is not None:
        close(pos, float(bid[-1, 3] if pos["side"] > 0 else ask[-1, 3]), "end_of_data", n - 1)
    return {
        "trades": trades,
        "net_pnl": cash - start_cash,
        "max_dd": max_dd,
        "halted": halted,
        "min_lot_skips": min_lot_skips,
        "orders_sent": False,
    }
