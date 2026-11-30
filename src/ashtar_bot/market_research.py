"""Research-only helpers for backtesting the strategy on markets other than gold.

Every contract number here is a labelled assumption for a backtest. Nothing in this
module is broker metadata, and ``ResearchSpec`` is a different type from
``risk.InstrumentSpec`` on purpose, so it can't be handed to live sizing.
"""

from __future__ import annotations

import math
import statistics
from collections import OrderedDict
from dataclasses import dataclass
from datetime import UTC, datetime

import numpy as np

from ashtar_bot.historical_backtest import CostAssumptions

PRICE_SCALES = (1000.0, 100.0, 10.0, 1.0)


@dataclass(frozen=True)
class ResearchSpec:
    """Backtest-only contract assumptions. Not an ``InstrumentSpec``; never used for live orders."""

    market: str
    units_per_lot: float
    min_lot: float
    lot_step: float
    tick_size: float
    leverage: float
    commission_per_side_per_lot: float
    label: str

    def to_costs(self) -> CostAssumptions:
        return CostAssumptions(
            leverage=self.leverage,
            contract_oz=self.units_per_lot,
            min_lot=self.min_lot,
            lot_step=self.lot_step,
            tick_size=self.tick_size,
            tick_cost_per_lot=self.tick_size * self.units_per_lot,
            max_lot=1000.0,
            commission_per_side_per_lot=self.commission_per_side_per_lot,
            label=self.label,
        )


def nas100_assumption(
    *, units_per_lot: float = 1.0, min_lot: float = 0.1, lot_step: float = 0.1, leverage: float = 20.0,
    tick_size: float = 0.1, commission_per_side_per_lot: float = 0.0,
) -> ResearchSpec:
    return ResearchSpec(
        market="nasdaq",
        units_per_lot=units_per_lot,
        min_lot=min_lot,
        lot_step=lot_step,
        tick_size=tick_size,
        leverage=leverage,
        commission_per_side_per_lot=commission_per_side_per_lot,
        label=(
            f"RESEARCH ASSUMPTION, not any broker's specification: Nasdaq 100 CFD, ${units_per_lot:g} per index point "
            f"per 1.0 lot, minimum {min_lot:g} lot in steps of {lot_step:g}, 1:{leverage:g} leverage, commission "
            f"${commission_per_side_per_lot:g} per side per lot. Spread is the Dukascopy bid and ask. Brokers differ "
            "(some use $10 or $20 per point); check the real contract with ashtar preflight --market nasdaq."
        ),
    )


def pick_price_scale(raw_closes: list[int], low: float, high: float) -> float | None:
    """Choose the divisor that puts the feed's raw integers inside the expected price range."""

    if not raw_closes:
        return None
    middle = statistics.median(raw_closes)
    fits = [scale for scale in PRICE_SCALES if low <= middle / scale <= high]
    return fits[0] if len(fits) == 1 else None


def r_multiples(trades: list[dict[str, object]], units_per_lot: float) -> list[float]:
    out: list[float] = []
    for trade in trades:
        risk = float(str(trade["stop_distance"])) * float(str(trade["lots"])) * units_per_lot
        out.append(float(str(trade["pnl"])) / risk if risk > 0 else 0.0)
    return out


def monthly_rows(trades: list[dict[str, object]], start: float) -> list[dict[str, object]]:
    pnl: OrderedDict[str, float] = OrderedDict()
    count: dict[str, int] = {}
    for trade in sorted(trades, key=lambda row: str(row["exit_time"])):
        month = str(trade["exit_time"])[:7]
        pnl[month] = pnl.get(month, 0.0) + float(str(trade["pnl"]))
        count[month] = count.get(month, 0) + 1
    rows: list[dict[str, object]] = []
    equity = start
    for month, value in pnl.items():
        rows.append({
            "month": month,
            "trades": count[month],
            "pnl": round(value, 2),
            "pct": round(100 * value / equity, 2) if equity > 0 else None,
        })
        equity += value
    return rows


def month_stats(rows: list[dict[str, object]]) -> dict[str, object]:
    values = [float(str(row["pct"])) for row in rows if row["pct"] is not None]
    if not values:
        return {"months": 0}
    return {
        "months": len(values),
        "median_pct": round(statistics.median(values), 2),
        "worst_pct": round(min(values), 2),
        "best_pct": round(max(values), 2),
        "pct_profitable": round(100 * sum(value > 0 for value in values) / len(values), 1),
    }


def correlation(a: dict[str, float], b: dict[str, float]) -> float | None:
    months = sorted(set(a) & set(b))
    if len(months) < 4:
        return None
    x = [a[m] for m in months]
    y = [b[m] for m in months]
    mx, my = statistics.fmean(x), statistics.fmean(y)
    sx = math.sqrt(sum((v - mx) ** 2 for v in x))
    sy = math.sqrt(sum((v - my) ** 2 for v in y))
    if sx == 0 or sy == 0:
        return None
    return round(sum((p - mx) * (q - my) for p, q in zip(x, y, strict=True)) / (sx * sy), 3)


def summarize(result: dict[str, object], start: float, units_per_lot: float) -> dict[str, object]:
    raw = result.get("trade_list")
    trades = [row for row in raw if isinstance(row, dict)] if isinstance(raw, list) else []
    pnls = [float(str(row["pnl"])) for row in trades]
    rs = r_multiples(trades, units_per_lot)
    gains = sum(p for p in pnls if p > 0)
    losses = -sum(p for p in pnls if p < 0)
    rows = monthly_rows(trades, start)
    return {
        "trades": len(trades),
        "net_pnl": round(sum(pnls), 2),
        "net_pct": round(100 * sum(pnls) / start, 2),
        "win_rate": round(100 * sum(p > 0 for p in pnls) / len(pnls), 1) if pnls else None,
        "profit_factor": round(gains / losses, 2) if losses > 0 else None,
        "avg_r": round(statistics.fmean(rs), 3) if rs else None,
        "total_r": round(sum(rs), 1),
        "max_drawdown": _round(result.get("max_drawdown")),
        "halted": result.get("halted"),
        "skipped_min_lot": result.get("skipped_min_lot"),
        "months": rows,
        "month_stats": month_stats(rows),
    }


def verdict(full: dict[str, object], second_half: dict[str, object], corr: float | None) -> dict[str, object]:
    """Task P11's rule (avg R after cost > 0, correlation with gold <= 0.5) plus a positive second half."""

    avg_r = full.get("avg_r")
    late_r = second_half.get("avg_r")
    checks = {
        "avg_r_positive": isinstance(avg_r, float) and avg_r > 0,
        "second_half_avg_r_positive": isinstance(late_r, float) and late_r > 0,
        "enough_trades": int(str(full.get("trades", 0))) >= 100,
        "low_correlation_with_gold": None if corr is None else corr <= 0.5,
    }
    decided = [value for value in checks.values() if value is not None]
    return {"passes": all(decided), "checks": checks}


def _round(value: object) -> float | None:
    try:
        return round(float(str(value)), 2)
    except ValueError:
        return None


def clean_session(
    times: np.ndarray, bid: np.ndarray, ask: np.ndarray
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Drop weekend bars and repeated no-trade quotes (market closed). Never fills anything."""

    moments = [datetime.fromtimestamp(int(t), tz=UTC) for t in times]
    weekend = np.array(
        [m.weekday() == 5 or (m.weekday() == 6 and m.hour < 22) or (m.weekday() == 4 and m.hour >= 22)
         for m in moments],
        dtype=bool,
    )
    flat = (bid[:, 1] == bid[:, 2]) & (ask[:, 1] == ask[:, 2])
    same = np.zeros(times.shape[0], dtype=bool)
    same[1:] = (bid[1:, 3] == bid[:-1, 3]) & (ask[1:, 3] == ask[:-1, 3])
    keep = ~weekend & ~(flat & same)
    return times[keep], bid[keep], ask[keep]
