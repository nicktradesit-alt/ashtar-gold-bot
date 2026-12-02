"""Task R1: rule changes that take more trades, judged out of sample (backtest only, no broker).

Assumptions (every number this writes): Dukascopy XAUUSD M5 bid/ask aggregated to 15m, $2,000 start
(and a $20,000 check), $7/lot round-turn commission assumption on top of the file's spread,
stop_out accounting, 27% trailing halt, half-risk throttle, 10% daily cap, contract assumption
100 oz/lot, 0.01 lot min/step, 1:100 (research spec, not broker metadata). No orders are sent.

The grid below is declared before any run (see tasks/todo.md, Task R1). Parameters are chosen on the
in-sample window only; the held-out window, the walk-forward test windows and the prior year are
used only to judge.
"""
from __future__ import annotations

import dataclasses
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "reports"))
from run_config_comparison import COMMON, _rel  # noqa: E402
from run_explorer_grid import _tradable  # noqa: E402

from ashtar_bot.historical_backtest import dukascopy_assumption, run_bidask_backtest  # noqa: E402
from ashtar_bot.timeframes import aggregate_bidask  # noqa: E402

COMMISSION_RT = 7.0
DATA_START = datetime(2025, 11, 9, tzinfo=UTC)
SPLIT = datetime(2026, 7, 9, tzinfo=UTC)
DATA_END = datetime(2026, 11, 8, tzinfo=UTC)
H2_START = datetime(2026, 5, 9, tzinfo=UTC)
IS_OFFSETS = (0, 10, 20, 30, 40, 50, 60)
OOS_OFFSETS = (0, 7, 14, 21, 28, 35, 42)


def _d(y: int, m: int, day: int = 9) -> datetime:
    return datetime(y, m, day, tzinfo=UTC)


# Walk-forward: 4-month tune, next 2-month test (same folds as reports/ema_grid).
FOLDS = (
    (_d(2025, 11), _d(2026, 3), _d(2026, 3), _d(2026, 5)),
    (_d(2026, 1), _d(2026, 5), _d(2026, 5), _d(2026, 7)),
    (_d(2026, 3), _d(2026, 7), _d(2026, 7), _d(2026, 9)),
    (_d(2026, 5), _d(2026, 9), _d(2026, 9), _d(2026, 11, 8)),
)

# Reference = engine default on main (hour block 0/2/8/20, release skip 0/+15, E4 1h, near 0.15 ...).
REFERENCE: dict[str, object] = {
    **COMMON,
    "ema_mode": "E4",
    "ema_source": "1h",
    "near_touch_atr": 0.15,
    **_rel("all", 0, 15),
    "block_entry_hours_utc": (0, 2, 8, 20),
}

# Declared grid (stage 1): single changes that can only add entries or add size to skipped setups.
STAGE1: dict[str, dict[str, object]] = {
    "near-touch-0.20": {"near_touch_atr": 0.20},
    "near-touch-0.25": {"near_touch_atr": 0.25},
    "mult-2.25": {"band_mult": 2.25},
    "mult-2.0": {"band_mult": 2.0},
    "htf-1h": {"mode": "1h"},
    "ema-E2ct": {"ema_mode": "E2ct"},
    "ema-none": {"ema_mode": "none"},
    "two-positions-half": {"max_positions": 2, "second_position_risk_scale": Decimal("0.5")},
    "same-bar-reentry": {"same_bar_reentry": True},
    "min-lot-tol-1.5": {"min_lot_risk_tolerance": 1.5},
    "min-lot-tol-2.0": {"min_lot_risk_tolerance": 2.0},
}
STAGE2_MAX = 3  # pairwise combinations of the top-3 in-sample screen passers (declared)

_BARS: dict[str, tuple[np.ndarray, np.ndarray, np.ndarray]] = {}


def data_path(name: str) -> Path:
    if name == "current":
        env = os.environ.get("ASHTAR_DUKASCOPY_NPZ")
        return Path(env) if env else ROOT / "data" / "dukascopy" / "xauusd_m5_bidask.npz"
    return Path(os.environ.get("ASHTAR_PRIOR_NPZ", "/workspace/ashtar/dukascopy_prior/xauusd_m5_y2425_bidask.npz"))


def bars(name: str) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    if name not in _BARS:
        packed = np.load(data_path(name))
        times, bid, ask, _ = _tradable(packed["time"], packed["bid"], packed["ask"])
        times, bid, ask, _ = aggregate_bidask(times, bid, ask, "15m")
        _BARS[name] = (times, bid, ask)
    return _BARS[name]


def months(start: datetime, end: datetime) -> float:
    return (end - start).total_seconds() / (86400 * 30.4375)


def run(kw: dict[str, object], start: datetime, end: datetime, data: str = "current",
        balance: str = "2000") -> dict[str, object]:
    times, bid, ask = bars(data)
    costs = dataclasses.replace(dukascopy_assumption(), commission_per_side_per_lot=COMMISSION_RT / 2)
    clean = {k: v for k, v in kw.items() if not k.startswith("_")}
    result = run_bidask_backtest(times, bid, ask, costs=costs, starting_balance=Decimal(balance),
                                 entry_not_before=start,
                                 # Open-ended at the file's end, as in reports/ema_grid (reproduces +$2,953.48).
                                 entry_not_after=None if end == DATA_END else end, **clean)
    trades = [t for t in result["trade_list"] if isinstance(t, dict)]  # type: ignore[union-attr]
    pnls = [float(t["pnl"]) for t in trades]
    rv = []
    for t in trades:
        risk = float(t["stop_distance"]) * float(t["lots"]) * 100.0
        rv.append(float(t["pnl"]) / risk if risk > 0 else 0.0)
    h2 = sum(float(t["pnl"]) for t in trades if str(t.get("exit_time", "")) >= H2_START.isoformat())
    by_month: dict[str, float] = {}
    for t in trades:
        key = str(t.get("exit_time", ""))[:7]
        by_month[key] = by_month.get(key, 0.0) + float(t["pnl"])
    n_months = months(start, min(end, DATA_END) if data == "current" else end)
    return {
        "trades": len(trades),
        "trades_per_month": round(len(trades) / n_months, 2),
        "win_rate": round(sum(p >= 0.005 for p in pnls) / len(pnls), 4) if pnls else None,
        "net_pnl": round(float(result["net_pnl"]), 2),  # type: ignore[arg-type]
        "total_r": round(sum(rv), 2),
        "avg_r": round(sum(rv) / len(rv), 4) if rv else None,
        "max_dd_pct": round(float(result["max_drawdown_pct_of_peak"]) * 100, 2),  # type: ignore[arg-type]
        "halted": bool(result["halted"]),
        "worst_loss": round(min(pnls), 2) if pnls else 0.0,
        "h2_pnl": round(h2, 2),
        "months": {k: round(v, 2) for k, v in sorted(by_month.items())},
        "skipped_min_lot": result.get("skipped_min_lot"),
        "min_lot_rounded_up": result.get("min_lot_rounded_up"),
        "orders_sent": False,
    }


def _job(args: tuple[str, dict[str, object], str, datetime, datetime, str, str]) -> tuple[str, str, dict[str, object]]:
    name, kw, tag, start, end, data, balance = args
    return name, tag, run(kw, start, end, data, balance)


def jobs_for(name: str, kw: dict[str, object], prior: bool) -> list[tuple]:
    out: list[tuple] = [
        (name, kw, "is", DATA_START, SPLIT, "current", "2000"),
        (name, kw, "full", DATA_START, DATA_END, "current", "2000"),
        (name, kw, "oos", SPLIT, DATA_END, "current", "2000"),
        (name, kw, "is_20k", DATA_START, SPLIT, "current", "20000"),
        (name, kw, "oos_20k", SPLIT, DATA_END, "current", "20000"),
    ]
    out += [(name, kw, f"is_s{o}", DATA_START + timedelta(days=o), SPLIT, "current", "2000") for o in IS_OFFSETS[1:]]
    out += [(name, kw, f"oos_s{o}", SPLIT + timedelta(days=o), DATA_END, "current", "2000") for o in OOS_OFFSETS[1:]]
    for i, (ts, te, vs, ve) in enumerate(FOLDS):
        out.append((name, kw, f"wf{i}_tune", ts, te, "current", "2000"))
        out.append((name, kw, f"wf{i}_test", vs, ve, "current", "2000"))
    if prior:
        ps, pe = datetime(2024, 11, 9, tzinfo=UTC), datetime(2025, 11, 8, tzinfo=UTC)
        out.append((name, kw, "prior", ps, pe, "prior", "2000"))
        out.append((name, kw, "prior_20k", ps, pe, "prior", "20000"))
    return out


def run_all(variants: dict[str, dict[str, object]], prior: bool) -> dict[str, dict[str, dict[str, object]]]:
    jobs = [j for name, kw in variants.items() for j in jobs_for(name, kw, prior)]
    res: dict[str, dict[str, dict[str, object]]] = {}
    with ProcessPoolExecutor(max_workers=int(os.environ.get("R1_WORKERS", "8"))) as pool:
        for name, tag, row in pool.map(_job, jobs, chunksize=1):
            res.setdefault(name, {})[tag] = row
    return res
