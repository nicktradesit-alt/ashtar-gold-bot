"""Task P1: diagnostics baseline for the current gold default (backtest only, no broker, no orders).

Runs the engine default on real Dukascopy XAUUSD M5 bid/ask aggregated to 15m, Nov 9 2025 - Nov 8 2026,
$2,000 start, `entry_bar_breach="stop_out"`, with and without an assumed $7/lot round-turn commission.
It first checks that the run reproduces the cycle 2 addendum headline numbers, then writes splits of
R after cost (by exit reason, side, counter-trend flag, UTC entry-hour block), average win/loss R,
holding time, cost per trade in R, the calendar-month breakdown and per-start-date totals to
`reports/profit_diagnostics.json`.

R per trade = net P&L / (stop distance x lots x 100 oz), so it is already after spread and, in the $7 run,
after commission. All numbers are backtests under the assumptions in `ASSUMPTIONS`; none is a forecast.

Usage: .venv/bin/python reports/run_profit_diagnostics.py [--out PATH]
"""
from __future__ import annotations

import argparse
import dataclasses
import json
import statistics
import sys
from collections import OrderedDict
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))

from run_explorer_grid import _tradable  # noqa: E402

from ashtar_bot.historical_backtest import dukascopy_assumption, run_bidask_backtest  # noqa: E402
from ashtar_bot.timeframes import aggregate_bidask  # noqa: E402

DATA = ROOT / "data" / "dukascopy" / "xauusd_m5_bidask.npz"
OUT = HERE / "profit_diagnostics.json"
BALANCE = Decimal("2000")
COMMISSION_ROUND_TURN = 7.0
CONTRACT_OZ = 100.0
DATA_START = datetime(2025, 11, 9, tzinfo=UTC)
DATA_END = datetime(2026, 11, 8, tzinfo=UTC)
START_OFFSETS_DAYS = (0, 10, 20, 30, 40, 50, 60)
BAR_MINUTES = 15
HOUR_BLOCKS: tuple[tuple[str, int, int], ...] = (
    ("00-07", 0, 7), ("07-12", 7, 12), ("12-17", 12, 17), ("17-24", 17, 24))
FULL_MONTHS = ("2025-12", "2026-10")  # the 11 complete calendar months in the window

# Cycle 2 addendum headline (reports/refinement_log.md) that this script must reproduce.
EXPECTED = {
    "no_commission": {"trades": 423, "net_pnl": 813.4, "avg_r": 0.076},
    "commission_7": {"trades": 404, "net_pnl": 528.3, "avg_r": 0.073},
}
ASSUMPTIONS = {
    "kind": "backtest, not a forecast or performance claim",
    "data": "Dukascopy XAUUSD M5 bid/ask (data/dukascopy/xauusd_m5_bidask.npz) aggregated to 15m",
    "window": "entries from 2025-11-09 UTC, data to 2026-11-08 UTC",
    "starting_balance_usd": 2000,
    "entry_bar_breach": "stop_out (a limit fill whose own bar reaches the stop is booked as a full loss)",
    "commission": "$7 per lot round turn is an ASSUMPTION ($3.50 per side); the no-commission run uses only the "
                  "file's bid/ask spread",
    "config": "engine defaults: 15m, NWE mult 2.5, near_touch_atr 0.15, E4 on 1h EMAs, counter-trend half size, "
              "3.5% risk, 27% trailing halt, half-risk on, bias 1h+4h, release skip -0/+15 min",
    "contract": "ASSUMPTION: 100 oz per lot, 0.01 minimum lot, 1:100 leverage (dukascopy_assumption())",
    "r_definition": "net P&L / (stop distance x lots x 100); after spread, and after commission in the $7 run",
    "spread_r": "approximate: (ask - bid) at the entry bar's open / stop distance",
}


def r_multiple(trade: dict[str, Any]) -> float:
    risk = float(trade["stop_distance"]) * float(trade["lots"]) * CONTRACT_OZ
    return float(trade["pnl"]) / risk if risk > 0 else 0.0


def entry_hour(trade: dict[str, Any]) -> int:
    return datetime.fromisoformat(str(trade["entry_time"])).astimezone(UTC).hour


def hour_block(hour: int) -> str:
    for name, lo, hi in HOUR_BLOCKS:
        if lo <= hour < hi:
            return name
    raise ValueError(f"hour out of range: {hour}")


def group_stats(rs: list[float]) -> dict[str, Any]:
    if not rs:
        return {"trades": 0, "total_r": 0.0, "avg_r": None, "win_rate": None}
    return {"trades": len(rs), "total_r": round(sum(rs), 2), "avg_r": round(sum(rs) / len(rs), 3),
            "win_rate": round(sum(r > 0 for r in rs) / len(rs), 4)}


def split_by(trades: list[dict[str, Any]], key: Any) -> dict[str, Any]:
    groups: dict[str, list[float]] = {}
    for t in trades:
        groups.setdefault(str(key(t)), []).append(r_multiple(t))
    return {k: group_stats(v) for k, v in sorted(groups.items())}


def win_loss(trades: list[dict[str, Any]]) -> dict[str, Any]:
    rs = [r_multiple(t) for t in trades]
    wins = [r for r in rs if r > 0]
    losses = [r for r in rs if r <= 0]
    avg_win = sum(wins) / len(wins) if wins else 0.0
    avg_loss = sum(losses) / len(losses) if losses else 0.0
    breakeven = -avg_loss / (avg_win - avg_loss) if avg_win - avg_loss > 0 else None
    return {"wins": len(wins), "losses": len(losses), "win_rate": round(len(wins) / len(rs), 4) if rs else None,
            "avg_win_r": round(avg_win, 3), "avg_loss_r": round(avg_loss, 3),
            "breakeven_win_rate": round(breakeven, 4) if breakeven is not None else None}


def holding(trades: list[dict[str, Any]]) -> dict[str, Any]:
    bars = sorted(int(t["exit_index"]) - int(t["entry_index"]) for t in trades)
    if not bars:
        return {}
    q = np.percentile(bars, [25, 50, 75, 90, 95])
    buckets = OrderedDict((label, 0) for label in ("0", "1", "2", "3-4", "5-8", "9-16", "17+"))
    for b in bars:
        label = ("0" if b == 0 else "1" if b == 1 else "2" if b == 2 else "3-4" if b <= 4 else
                 "5-8" if b <= 8 else "9-16" if b <= 16 else "17+")
        buckets[label] += 1
    return {"unit": f"{BAR_MINUTES}-minute bars from entry bar to exit bar (0 = same bar)",
            "p25": float(q[0]), "median": float(q[1]), "p75": float(q[2]), "p90": float(q[3]), "p95": float(q[4]),
            "max": bars[-1], "mean": round(sum(bars) / len(bars), 2), "histogram": dict(buckets)}


def cost_in_r(trades: list[dict[str, Any]], bid: np.ndarray, ask: np.ndarray, commission_rt: float) -> dict[str, Any]:
    com, spr = [], []
    for t in trades:
        stop = float(t["stop_distance"])
        if stop <= 0:
            continue
        i = int(t["entry_index"])
        com.append(commission_rt / (stop * CONTRACT_OZ))
        spr.append(float(ask[i, 0] - bid[i, 0]) / stop)
    if not com:
        return {}
    return {"commission_r_mean": round(statistics.mean(com), 4),
            "commission_r_median": round(statistics.median(com), 4),
            "spread_r_mean_approx": round(statistics.mean(spr), 4),
            "spread_r_median_approx": round(statistics.median(spr), 4),
            "commission_total_r": round(sum(com), 2), "spread_total_r_approx": round(sum(spr), 2)}


def monthly(trades: list[dict[str, Any]], start: float) -> dict[str, Any]:
    pnl: OrderedDict[str, float] = OrderedDict()
    cnt: dict[str, int] = {}
    for t in sorted(trades, key=lambda x: str(x["exit_time"])):
        k = str(t["exit_time"])[:7]
        pnl[k] = pnl.get(k, 0.0) + float(t["pnl"])
        cnt[k] = cnt.get(k, 0) + 1
    rows, eq = [], start
    for k, v in pnl.items():
        rows.append({"month": k, "trades": cnt[k], "pnl": round(v, 2),
                     "pct": round(100 * v / eq, 2) if eq > 0 else None})
        eq += v
    full = [r["pnl"] for r in rows if FULL_MONTHS[0] <= r["month"] <= FULL_MONTHS[1]]
    summary = {}
    if full:
        summary = {"months": len(full), "median_usd": round(statistics.median(full), 2),
                   "worst_usd": round(min(full), 2), "best_usd": round(max(full), 2),
                   "profitable": sum(v > 0 for v in full),
                   "pct_profitable": round(100 * sum(v > 0 for v in full) / len(full), 1)}
    return {"by_exit_month_utc": rows, "full_months_summary": summary,
            "full_months": f"{FULL_MONTHS[0]} to {FULL_MONTHS[1]}"}


def load_15m() -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    packed = np.load(DATA)
    times, bid, ask, _ = _tradable(packed["time"], packed["bid"], packed["ask"])
    t15, b15, a15, _ = aggregate_bidask(times, bid, ask, "15m")
    return t15, b15, a15


def run(times: np.ndarray, bid: np.ndarray, ask: np.ndarray, commission: bool,
        start: datetime = DATA_START) -> dict[str, Any]:
    costs = dukascopy_assumption()
    if commission:
        costs = dataclasses.replace(costs, commission_per_side_per_lot=COMMISSION_ROUND_TURN / 2)
    return run_bidask_backtest(times, bid, ask, costs=costs, starting_balance=BALANCE,
                               entry_not_before=start, bar_minutes=BAR_MINUTES, entry_bar_breach="stop_out")


def headline(result: dict[str, Any]) -> dict[str, Any]:
    trades = [t for t in result["trade_list"] if isinstance(t, dict)]
    rs = [r_multiple(t) for t in trades]
    months = (DATA_END - DATA_START).total_seconds() / (86400 * 30.4375)
    return {"trades": len(trades), "trades_per_month": round(len(trades) / months, 1),
            "net_pnl": round(float(result["net_pnl"]), 2),
            "max_dd_pct": round(float(result["max_drawdown_pct_of_peak"]) * 100, 2),
            "win_rate": round(float(result["win_rate"]), 4),
            "avg_r": round(sum(rs) / len(rs), 3) if rs else None, "total_r": round(sum(rs), 2),
            "halted": bool(result["halted"]),
            "skipped": {k: result[k] for k in ("skipped_ema", "skipped_min_lot", "skipped_filter", "skipped_daily",
                                               "skipped_session", "skipped_other")},
            "counter_trend_opened": result["counter_trend_opened"], "ambiguous_bars": result["ambiguous_bars"]}


def check_reproduction(name: str, head: dict[str, Any]) -> dict[str, Any]:
    exp = EXPECTED[name]
    ok = (head["trades"] == exp["trades"] and abs(head["net_pnl"] - exp["net_pnl"]) < 0.5
          and abs(head["avg_r"] - exp["avg_r"]) < 0.0015)
    return {"expected": exp, "reproduced": ok}


def diagnostics(result: dict[str, Any], bid: np.ndarray, ask: np.ndarray, commission_rt: float) -> dict[str, Any]:
    trades = [t for t in result["trade_list"] if isinstance(t, dict)]
    return {
        "win_loss": win_loss(trades),
        "by_exit_reason": split_by(trades, lambda t: t["reason"]),
        "by_side": split_by(trades, lambda t: t["side"]),
        "by_counter_trend": split_by(trades, lambda t: "counter_trend_half" if t["counter_trend"] else "with_trend"),
        "by_entry_hour_block_utc": split_by(trades, lambda t: hour_block(entry_hour(t))),
        "by_entry_hour_utc": split_by(trades, lambda t: f"{entry_hour(t):02d}"),
        "holding_time": holding(trades),
        "cost_per_trade_r": cost_in_r(trades, bid, ask, commission_rt),
        "monthly": monthly(trades, float(BALANCE)),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args()
    times, bid, ask = load_15m()
    out: dict[str, Any] = {"task": "P1", "assumptions": ASSUMPTIONS, "orders_sent": False, "runs": {}}
    for name, commission in (("no_commission", False), ("commission_7", True)):
        result = run(times, bid, ask, commission)
        head = headline(result)
        repro = check_reproduction(name, head)
        print(name, head, "reproduced:", repro["reproduced"])
        if not repro["reproduced"]:
            raise SystemExit(f"{name}: headline does not reproduce {repro['expected']}; refusing to report splits")
        starts = []
        for days in START_OFFSETS_DAYS:
            h = headline(run(times, bid, ask, commission, DATA_START + timedelta(days=days)))
            starts.append({"start_offset_days": days, **{k: h[k] for k in
                                                         ("trades", "net_pnl", "max_dd_pct", "avg_r", "total_r",
                                                          "halted")}})
        out["runs"][name] = {"headline": head, "reproduction": repro,
                             **diagnostics(result, bid, ask, COMMISSION_ROUND_TURN if commission else 0.0),
                             "start_dates": starts}
    args.out.write_text(json.dumps(out, indent=1) + "\n")
    print("wrote", args.out)


if __name__ == "__main__":
    main()
