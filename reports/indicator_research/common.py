"""Shared data loading, windows and metrics for the indicator research (backtest only, no broker)."""
from __future__ import annotations

import dataclasses
import os
import statistics
import sys
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "reports"))

import features  # noqa: E402
from run_config_comparison import COMMON, _rel  # noqa: E402
from run_explorer_grid import _tradable  # noqa: E402

from ashtar_bot.historical_backtest import dukascopy_assumption, run_bidask_backtest  # noqa: E402
from ashtar_bot.timeframes import aggregate_bidask  # noqa: E402

BALANCE = Decimal("2000")
COMMISSION_ROUND_TURN = 7.0
DATA_START = datetime(2025, 11, 9, tzinfo=UTC)
SPLIT = datetime(2026, 7, 9, tzinfo=UTC)  # in-sample before, out-of-sample from here
DATA_END = datetime(2026, 11, 8, tzinfo=UTC)
FULL_OFFSETS = (0, 10, 20, 30, 40, 50, 60)
OOS_OFFSETS = (0, 7, 14, 21, 28, 35, 42)
DD_LIMIT = 27.0
BASELINE: dict[str, object] = {**COMMON, "ema_mode": "E4", "ema_source": "1h", "near_touch_atr": 0.15,
                               **_rel("all", 0, 15)}
_CACHE: dict[int, tuple[np.ndarray, np.ndarray, np.ndarray, dict[str, np.ndarray]]] = {}


def data_path() -> Path:
    env = os.environ.get("ASHTAR_DUKASCOPY_NPZ")
    return Path(env) if env else ROOT / "data" / "dukascopy" / "xauusd_m5_bidask.npz"


def bars(minutes: int) -> tuple[np.ndarray, np.ndarray, np.ndarray, dict[str, np.ndarray]]:
    if minutes not in _CACHE:
        packed = np.load(data_path())
        times, bid, ask, _ = _tradable(packed["time"], packed["bid"], packed["ask"])
        if minutes == 15:
            times, bid, ask, _ = aggregate_bidask(times, bid, ask, "15m")
        _CACHE[minutes] = (times, bid, ask, features.build(times, bid, ask, minutes))
    return _CACHE[minutes]


def months(start: datetime, end: datetime) -> float:
    return (end - start).total_seconds() / (86400 * 30.4375)


def window(name: str, offset: int = 0) -> tuple[datetime, datetime | None, float]:
    if name == "is":
        start = DATA_START + timedelta(days=offset)
        return start, SPLIT, months(start, SPLIT)
    if name == "oos":
        start = SPLIT + timedelta(days=offset)
        return start, None, months(start, DATA_END)
    start = DATA_START + timedelta(days=offset)
    return start, None, months(start, DATA_END)


def r_values(trades: list[dict]) -> list[float]:
    out = []
    for trade in trades:
        risk = float(trade["stop_distance"]) * float(trade["lots"]) * 100.0
        out.append(float(trade["pnl"]) / risk if risk > 0 else 0.0)
    return out


def run(kw: dict, win: str, commission: bool = True, offset: int = 0, keep_trades: bool = False) -> dict:
    minutes = int(kw.get("bar_minutes", 15))  # type: ignore[call-overload]
    times, bid, ask, _ = bars(minutes)
    costs = dukascopy_assumption()
    if commission:
        costs = dataclasses.replace(costs, commission_per_side_per_lot=COMMISSION_ROUND_TURN / 2)
    start, end, n_months = window(win, offset)
    kw = {k: v for k, v in kw.items() if not k.startswith("_")}
    result = run_bidask_backtest(times, bid, ask, costs=costs, starting_balance=BALANCE,
                                 entry_not_before=start, entry_not_after=end, **kw)
    trades = [t for t in result["trade_list"] if isinstance(t, dict)]
    pnls = [float(t["pnl"]) for t in trades]
    rv = r_values(trades)
    gw = sum(p for p in pnls if p > 0)
    gl = -sum(p for p in pnls if p < 0)
    row = {
        "window": win, "offset": offset, "commission": commission,
        "trades": len(trades),
        "trades_per_month": round(len(trades) / n_months, 1),
        "win_rate": round(sum(p >= 0.005 for p in pnls) / len(pnls), 4) if pnls else None,
        "net_pnl": round(float(result["net_pnl"]), 2),
        "max_dd_pct": round(float(result["max_drawdown_pct_of_peak"]) * 100, 2),
        "avg_r": round(sum(rv) / len(rv), 3) if rv else None,
        "profit_factor": round(gw / gl, 3) if gl > 0 else None,
        "worst_loss": round(min(pnls), 2) if pnls else 0.0,
        "avg_loss": round(statistics.mean([p for p in pnls if p < 0]), 2) if gl > 0 else 0.0,
        "halted": bool(result["halted"]),
        "orders_sent": False,
    }
    if keep_trades:
        row["trade_list"] = trades
    return row
