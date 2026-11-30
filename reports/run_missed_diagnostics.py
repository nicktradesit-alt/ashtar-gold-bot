"""Where does the baseline miss trades? Count and simulate setups it did not take.

Baseline = current engine default (15m / mult 2.5 / counter-trend half / E2 on 1h EMAs /
3.5% risk / 27% trailing halt / half-risk on / 1h+4h bias). Real Dukascopy XAUUSD bid/ask.
Each missed setup is played forward with the engine's own sizing, 2xATR stop, margin target,
and exit rules, as if it were the only position (raw), plus a de-overlapped version that
takes setups one at a time. No orders, no broker.
"""
from __future__ import annotations

import dataclasses
import json
import sys
from collections import Counter, defaultdict
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from run_adaptive_grid import BALANCE, ENTRY_START, _PACK, _init  # noqa: E402

from ashtar_bot.historical_backtest import (  # noqa: E402
    dukascopy_assumption,
    hypothetical_trade,
    run_bidask_backtest,
)

OUT = Path("/workspace/ashtar/extracted/reports/missed_trades_diag.json")
COMMISSION_ROUND_TURN = 7.0


def _group_stats(setups, times, bid, ask, costs, costs7, force_min_lot=False) -> dict:
    sims = []
    for setup in setups:
        free = hypothetical_trade(setup, times, bid, ask, costs, force_min_lot=force_min_lot)
        if free is None:
            continue
        net7 = hypothetical_trade(setup, times, bid, ask, costs7, force_min_lot=force_min_lot)
        free["pnl7"] = None if net7 is None else net7["pnl"]
        sims.append(free)
    return _summarize(len(setups), sims)


def _summarize(count: int, sims: list[dict]) -> dict:
    def stats(rows: list[dict]) -> dict:
        n = len(rows)
        wins = sum(1 for r in rows if r["pnl"] > 0)
        return {
            "simulated": n,
            "win_rate": None if n == 0 else round(wins / n, 4),
            "avg_r": None if n == 0 else round(sum(r["r"] for r in rows) / n, 3),
            "total_pnl": round(sum(r["pnl"] for r in rows), 2),
            "total_pnl_7": round(sum((r["pnl7"] if r.get("pnl7") is not None else r["pnl"]) for r in rows), 2),
        }

    sims_sorted = sorted(sims, key=lambda r: r["index"])
    picked, last_exit = [], -1
    for row in sims_sorted:
        if row["index"] > last_exit:
            picked.append(row)
            last_exit = row["exit_index"]
    return {"setups": count, "raw": stats(sims), "one_at_a_time": stats(picked)}


def main() -> None:
    # "old" = the previous default (exact touch + E2), which the user's question was about.
    # "new" = the current engine default, to see what is still missed after the change.
    which = sys.argv[1] if len(sys.argv) > 1 else "old"
    pinned = {"near_touch_atr": 0.0, "ema_mode": "E2", "entry_bar_breach": "skip", "release_times": ()} if which == "old" else {"near_touch_atr": 0.1, "entry_bar_breach": "skip", "release_times": ()}  # "new" = cycle-0 default
    out_path = OUT if which == "old" else OUT.with_name("missed_trades_diag_new_default.json")
    _init()
    times, bid, ask = _PACK["t15"], _PACK["b15"], _PACK["a15"]
    costs = dukascopy_assumption()
    costs7 = dataclasses.replace(costs, commission_per_side_per_lot=COMMISSION_ROUND_TURN / 2)
    result = run_bidask_backtest(
        times, bid, ask, costs=costs, starting_balance=BALANCE, entry_not_before=ENTRY_START, record_missed=True, **pinned
    )
    trades = result["trade_list"]
    missed = result["missed_setups"]
    diag = result["entry_diag"]

    def r_of(trade: dict) -> float:
        risk_cash = float(trade["stop_distance"]) * float(trade["lots"]) * costs.contract_oz
        return float(trade["pnl"]) / risk_cash if risk_cash > 0 else 0.0

    def trade_stats(rows: list[dict]) -> dict:
        n = len(rows)
        wins = sum(1 for t in rows if float(t["pnl"]) > 0)
        return {
            "trades": n,
            "win_rate": None if n == 0 else round(wins / n, 4),
            "avg_r": None if n == 0 else round(sum(r_of(t) for t in rows) / n, 3),
            "total_pnl": round(sum(float(t["pnl"]) for t in rows), 2),
        }

    # Baseline trades per month (by entry month, UTC).
    per_month: Counter = Counter()
    for t in trades:
        per_month[str(t["entry_time"])[:7]] += 1
    days = (datetime.fromtimestamp(int(times[-1]), tz=UTC) - ENTRY_START).days + 1
    months = days / 30.4375
    baseline = {
        **trade_stats(trades),
        "net_pnl": round(float(result["net_pnl"]), 2),
        "max_dd_pct": round(result["max_drawdown_pct_of_peak"] * 100, 2),
        "window_days": days,
        "window_months": round(months, 2),
        "trades_per_month": round(len(trades) / months, 2),
        "trades_by_entry_month": dict(sorted(per_month.items())),
    }
    # Baseline split: trend-agreeing vs counter-trend (the half-size trades).
    ct = [t for t in trades if t.get("counter_trend")]
    tr = [t for t in trades if not t.get("counter_trend")]
    baseline["trend_agreeing"] = trade_stats(tr)
    baseline["counter_trend_half_size"] = trade_stats(ct)

    by_kind: dict[str, list[dict]] = defaultdict(list)
    for m in missed:
        by_kind[str(m["kind"])].append(m)

    groups: dict[str, dict] = {}
    # (a) near misses that would also pass the baseline filters, and all of them.
    for level in (0.1, 0.2, 0.3):
        rows = [m for m in by_kind["near_miss"] if m["near_x"] == level]
        passing = [m for m in rows if m["filters_pass"]]
        groups[f"a_near_miss_{int(level*100)}pct_atr_passing_filters"] = _group_stats(passing, times, bid, ask, costs, costs7)
        groups[f"a_near_miss_{int(level*100)}pct_atr_all_incl_filter_blocked"] = _group_stats(rows, times, bid, ask, costs, costs7)
    # (b) EMA filter blocks, split by trend-agreeing vs counter-trend.
    ema_rows = by_kind["ema_blocked"]
    groups["b_ema_blocked_all"] = _group_stats(ema_rows, times, bid, ask, costs, costs7)
    groups["b_ema_blocked_trend_agreeing"] = _group_stats([m for m in ema_rows if not m["is_counter"]], times, bid, ask, costs, costs7)
    groups["b_ema_blocked_counter_trend"] = _group_stats([m for m in ema_rows if m["is_counter"]], times, bid, ask, costs, costs7)
    # (c) bias blocks: at the default counter-trend is allowed at half size, so only missing bias blocks.
    groups["c_bias_blocked_missing_htf"] = _group_stats(by_kind["bias_blocked"], times, bid, ask, costs, costs7)
    # (d) cap / throttle / open position
    groups["d_daily_cap"] = _group_stats(by_kind["daily_cap"], times, bid, ask, costs, costs7)
    groups["d_min_lot_skips_force_0.01_lot"] = _group_stats(by_kind["min_lot"], times, bid, ask, costs, costs7, force_min_lot=True)
    op = by_kind["open_position"]
    groups["d_touch_while_position_open_passing_filters"] = _group_stats([m for m in op if m["filters_pass"]], times, bid, ask, costs, costs7)
    sb = by_kind["same_bar_after_close"]
    groups["d_touch_on_bar_a_position_just_closed_passing_filters"] = _group_stats([m for m in sb if m["filters_pass"]], times, bid, ask, costs, costs7)
    groups["d_entry_bar_already_through_stop_or_other"] = {"setups": len(by_kind["stop_breach_or_other"]), "note": "engine refuses; not simulated"}
    groups["d_both_band_touches_same_bar"] = {"setups": len(by_kind["ambiguous_both_sides"]), "note": "ambiguous side; not simulated"}

    # (e) engine does NOT require a close beyond the band. How many baseline entries closed back inside?
    confirmed = [t for t in trades if diag.get(int(t["entry_index"]), {}).get("closed_beyond_band") is True]
    reversed_ = [t for t in trades if diag.get(int(t["entry_index"]), {}).get("closed_beyond_band") is False]
    e_group = {
        "engine_requires_close": False,
        "note": "Entries fill intrabar at the band price. 'Reversed' = entry bar closed back inside the band.",
        "baseline_entry_bar_closed_beyond_band": trade_stats(confirmed),
        "baseline_entry_bar_reversed_before_close": trade_stats(reversed_),
    }

    # How half-risk rule and daily cap bite: rerun with half-risk rule off for context.
    off = run_bidask_backtest(
        times, bid, ask, costs=costs, starting_balance=BALANCE, entry_not_before=ENTRY_START, soft_throttle=False, **pinned
    )
    context = {
        "half_risk_rule_off": {
            "trades": off["trades"], "net_pnl": round(float(off["net_pnl"]), 2),
            "max_dd_pct": round(off["max_drawdown_pct_of_peak"] * 100, 2), "halted": off["halted"],
        },
        "baseline_skips": {
            "filter": result["skipped_filter"], "ema": result["skipped_ema"], "min_lot": result["skipped_min_lot"],
            "daily": result["skipped_daily"], "other": result["skipped_other"], "ambiguous": result["ambiguous_bars"],
        },
        "missed_kind_counts": {k: len(v) for k, v in by_kind.items()},
    }
    payload = {
        "orders_sent": False,
        "broker_connection": False,
        "data_kind": "historical",
        "which_baseline": which,
        "window": "Nov 9 2025 - Nov 8 2026 (UTC bars), $2,000 start",
        "baseline": baseline,
        "groups": groups,
        "e_close_confirmation": e_group,
        "context": context,
        "method": (
            "Each missed setup is played forward with the engine's sizing at the equity recorded at that bar, "
            "2xATR stop, margin-based target (50/40/30/25% by completed-trade count), same exit rules. 'raw' treats every "
            "setup as standalone (overlaps double count); 'one_at_a_time' takes setups sequentially and skips any that "
            "start before the previous hypothetical trade exits. Near-miss fills are a resting limit at band +/- k x ATR."
        ),
        "commission": f"${COMMISSION_ROUND_TURN}/lot round turn (assumed)",
    }
    out_path.write_text(json.dumps(payload, indent=2, default=str))
    print(json.dumps({"baseline": {k: v for k, v in baseline.items() if k != "trades_by_entry_month"}}, indent=1))
    print(json.dumps(baseline["trades_by_entry_month"]))
    for name, g in groups.items():
        if "raw" in g:
            print(f"{name:62} setups={g['setups']:5} sim={g['raw']['simulated']:5} WR={g['raw']['win_rate']} avgR={g['raw']['avg_r']} "
                  f"raw$={g['raw']['total_pnl']:9} raw$7={g['raw']['total_pnl_7']:9} | 1at1 n={g['one_at_a_time']['simulated']} "
                  f"WR={g['one_at_a_time']['win_rate']} R={g['one_at_a_time']['avg_r']} ${g['one_at_a_time']['total_pnl']}")
        else:
            print(name, g)
    print(json.dumps(e_group, indent=1))
    print(json.dumps(context, indent=1))


if __name__ == "__main__":
    main()
