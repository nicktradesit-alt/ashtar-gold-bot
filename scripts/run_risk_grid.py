"""Grid of 2.5%, 3%, and 3.5% risk with a 20% or 25% trailing halt.

Half-risk is off. The current 5%/20% default is included as a reference.
Real Dukascopy bars only. No orders are sent.
"""

from __future__ import annotations

import importlib.util
import json
from dataclasses import replace
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

import numpy as np

from ashtar_bot.historical_backtest import dukascopy_assumption, run_bidask_backtest
from ashtar_bot.timeframes import aggregate_bidask

RECENT = Path("data/dukascopy/xauusd_m5_bidask.npz")
RECENT_META = Path("data/dukascopy/xauusd_m5_bidask.meta.json")
PRIOR = Path("data/dukascopy/xauusd_m5_2024_bidask.npz")
PRIOR_META = Path("data/dukascopy/xauusd_m5_2024_bidask.meta.json")
SUMMARY = Path("reports/xauusd_risk_grid_backtest.json")
PNG = Path("/opt/cursor/artifacts/xauusd_risk_grid_2y_equity.png")
REPORT_PNG = Path("reports/xauusd_risk_grid_2y_equity.png")
BALANCE = Decimal("2000")
SPAN_START = datetime(2024, 11, 9, tzinfo=UTC)
YEAR_SPLIT = datetime(2025, 11, 9, tzinfo=UTC)
SPAN_END = datetime(2026, 11, 9, tzinfo=UTC)


def main() -> None:
    for path in (RECENT, RECENT_META, PRIOR, PRIOR_META):
        if not path.exists():
            raise SystemExit(f"Missing {path}. Nothing was simulated.")
    for meta_path in (RECENT_META, PRIOR_META):
        meta = json.loads(meta_path.read_text())
        if meta.get("synthetic_fill") is not False or "dukascopy.com" not in str(meta.get("source")):
            raise SystemExit(f"Refusing to run: {meta_path} is not labeled as real Dukascopy data.")
    loader = _load_runner()
    recent_raw = np.load(RECENT)
    prior_raw = np.load(PRIOR)
    recent = loader._tradable(recent_raw["time"], recent_raw["bid"], recent_raw["ask"])
    prior = loader._tradable(prior_raw["time"], prior_raw["bid"], prior_raw["ask"])
    both = _concat(prior[:3], recent[:3])
    costs = dukascopy_assumption()
    charged = replace(costs, commission_per_side_per_lot=3.5)
    books = (
        ("2 years", both, SPAN_START),
        ("2024-2025", prior[:3], SPAN_START),
        ("2025-2026", recent[:3], YEAR_SPLIT),
    )
    variants = _variants()
    rows = []
    curves: dict[str, list[float]] = {}
    stamps: dict[str, np.ndarray] = {}
    for window, pack, start in books:
        for name, options in variants:
            for commission, cost in ((False, costs), (True, charged)):
                suffix = " $7/lot" if commission else ""
                label = f"{name} {window}{suffix}"
                keep = window == "2 years" and not commission
                rows.append(_one(label, name, pack, cost, start, options, curves, stamps, keep))
    payload = {"orders_sent": False, "synthetic_fill": False, "half_risk": False, "rows": rows}
    SUMMARY.parent.mkdir(parents=True, exist_ok=True)
    SUMMARY.write_text(json.dumps(payload, indent=2))
    _plot(stamps, curves)
    print(f"wrote {SUMMARY}")


def _variants() -> list[tuple[str, dict[str, Decimal | bool]]]:
    rows: list[tuple[str, dict[str, Decimal | bool]]] = []
    for risk in (Decimal("0.025"), Decimal("0.03"), Decimal("0.035")):
        for halt in (Decimal("0.20"), Decimal("0.25")):
            label = f"{_pct(risk)}/{_pct(halt)}"
            rows.append((label, _spec(risk, halt)))
    rows.append(("5%/20% reference", _spec(Decimal("0.05"), Decimal("0.20"))))
    return rows


def _spec(risk: Decimal, halt: Decimal) -> dict[str, Decimal | bool]:
    return {
        "risk_fraction": risk,
        "halt_fraction": halt,
        "soft_drawdown_fraction": Decimal("0.125"),
        "soft_throttle": False,
    }


def _pct(value: Decimal) -> str:
    text = format(value * 100, "f").rstrip("0").rstrip(".")
    return f"{text}%"


def _one(label, name, pack, cost, start, options, curves, stamps, keep_curve: bool):
    bars_t, bars_b, bars_a, dropped = aggregate_bidask(pack[0], pack[1], pack[2], "15m")
    result = run_bidask_backtest(
        bars_t,
        bars_b,
        bars_a,
        mode="1h+4h",
        costs=cost,
        starting_balance=BALANCE,
        entry_not_before=start,
        bar_minutes=15,
        risk_fraction=options["risk_fraction"],  # type: ignore[arg-type]
        trailing_halt=True,
        soft_throttle=bool(options["soft_throttle"]),
        daily_cap_fraction=Decimal("0.10"),
        precheck_daily_stop=True,
        skip_ny_open=False,
        halt_fraction=options["halt_fraction"],  # type: ignore[arg-type]
        soft_drawdown_fraction=options["soft_drawdown_fraction"],  # type: ignore[arg-type]
    )
    if keep_curve:
        curves[label] = [float(value) for value in result["equity_curve"]]  # type: ignore[index]
        stamps[label] = bars_t
    row = _row(label, name, options, result, int(bars_t[-1]), int(dropped))
    print(
        label,
        {
            key: row[key]
            for key in (
                "trades",
                "win_rate",
                "net_pnl",
                "profit_factor",
                "max_drawdown",
                "max_drawdown_pct_of_peak",
                "halted",
                "halted_at",
                "days_halted",
                "max_consecutive_losses",
            )
        },
    )
    return row


def _concat(prior, recent):
    times = np.concatenate([prior[0], recent[0]])
    order = np.argsort(times, kind="mergesort")
    series = times[order]
    mask = np.ones(series.shape[0], dtype=bool)
    mask[1:] = series[1:] != series[:-1]
    bid = np.concatenate([prior[1], recent[1]])[order][mask]
    ask = np.concatenate([prior[2], recent[2]])[order][mask]
    return series[mask], bid, ask


def _days(halted_at: object, end_stamp: int) -> float:
    if not isinstance(halted_at, str) or not halted_at:
        return 0.0
    halt = datetime.fromisoformat(halted_at)
    finish = datetime.fromtimestamp(end_stamp, tz=UTC)
    return round(max(0.0, (finish - halt).total_seconds() / 86400.0), 1)


def _losing_streak(pnls: list[float]) -> int:
    streak = 0
    worst = 0
    for pnl in pnls:
        if pnl <= -0.005:
            streak += 1
            worst = max(worst, streak)
        else:
            streak = 0
    return worst


def _row(label, name, options, result, end_stamp: int, dropped: int):
    trades = result.pop("trade_list")
    result.pop("equity_curve", None)
    items = [trade for trade in trades if isinstance(trade, dict)] if isinstance(trades, list) else []
    pnls = [float(trade["pnl"]) for trade in items]
    wins = [pnl for pnl in pnls if pnl >= 0.005]
    losses = [pnl for pnl in pnls if pnl <= -0.005]
    gross_win, gross_loss = sum(wins), abs(sum(losses))
    return {
        "label": label,
        "name": name,
        "risk_fraction": format(options["risk_fraction"], "f"),
        "halt_fraction": format(options["halt_fraction"], "f"),
        "soft_throttle": False,
        "trades": len(items),
        "win_rate": (len(wins) / len(items)) if items else None,
        "net_pnl": sum(pnls),
        "max_drawdown": result["max_drawdown"],
        "max_drawdown_pct_of_peak": result["max_drawdown_pct_of_peak"],
        "profit_factor": (gross_win / gross_loss) if gross_loss else None,
        "halted": result["halted"],
        "halted_at": result.get("halted_at"),
        "days_halted": _days(result.get("halted_at"), end_stamp),
        "max_consecutive_losses": _losing_streak(pnls),
        "skipped_min_lot": result.get("skipped_min_lot"),
        "incomplete_15m_buckets_dropped": dropped,
        "orders_sent": False,
    }


def _plot(stamps, curves):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    figure, axis = plt.subplots(figsize=(11.5, 6.2))
    for label in curves:
        curve = curves[label]
        clock = stamps[label]
        width = 1.8 if label.startswith("5%/20%") else 1.15
        axis.plot(
            [np.datetime64(int(item), "s") for item in clock[: len(curve)]],
            curve,
            label=label.replace(" 2 years", ""),
            linewidth=width,
        )
    axis.axvline(np.datetime64(int(YEAR_SPLIT.timestamp()), "s"), color="#444444", linewidth=1.0, linestyle=":")
    axis.set_title("XAUUSD $2,000 — two years, risk and trailing-halt grid")
    axis.set_ylabel("Equity, USD")
    axis.legend(loc="best", fontsize=8, ncol=2)
    figure.tight_layout()
    PNG.parent.mkdir(parents=True, exist_ok=True)
    figure.savefig(PNG, dpi=140)
    figure.savefig(REPORT_PNG, dpi=140)
    plt.close(figure)


def _load_runner():
    spec = importlib.util.spec_from_file_location("xau_runner", Path("scripts/run_xauusd_backtest.py"))
    if spec is None or spec.loader is None:
        raise SystemExit("backtest runner is missing")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


if __name__ == "__main__":
    main()
