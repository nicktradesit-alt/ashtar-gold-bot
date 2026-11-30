"""Compare 5% risk and a 20% trailing halt with the previous 6% / 25% rules.

Real Dukascopy bars only. No orders are sent. The two-year row is one book.
Each single year is a fresh $2,000 book.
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
SUMMARY = Path("reports/xauusd_risk_5pct_backtest.json")
PNG = Path("/opt/cursor/artifacts/xauusd_risk_5pct_2y_equity.png")
REPORT_PNG = Path("reports/xauusd_risk_5pct_2y_equity.png")
BALANCE = Decimal("2000")
SPAN_START = datetime(2024, 11, 9, tzinfo=UTC)
YEAR_SPLIT = datetime(2025, 11, 9, tzinfo=UTC)
SPAN_END = datetime(2026, 11, 9, tzinfo=UTC)


def main() -> None:
    for path in (RECENT, RECENT_META, PRIOR, PRIOR_META):
        if not path.exists():
            raise SystemExit(f"Missing {path}. Nothing was simulated.")
    loader = _load_runner()
    recent_raw = np.load(RECENT)
    prior_raw = np.load(PRIOR)
    for meta_path in (RECENT_META, PRIOR_META):
        meta = json.loads(meta_path.read_text())
        if meta.get("synthetic_fill") is not False or "dukascopy.com" not in str(meta.get("source")):
            raise SystemExit(f"Refusing to run: {meta_path} is not labeled as real Dukascopy data.")
    recent = loader._tradable(recent_raw["time"], recent_raw["bid"], recent_raw["ask"])
    prior = loader._tradable(prior_raw["time"], prior_raw["bid"], prior_raw["ask"])
    both = _concat(prior[:3], recent[:3])
    gaps = {
        "2024-2025": loader._gaps_from_times(prior_raw["time"]),
        "2025-2026": loader._gaps_from_times(recent_raw["time"]),
    }
    costs = dukascopy_assumption()
    charged = replace(costs, commission_per_side_per_lot=3.5)
    books = (
        ("2 years", both, SPAN_START),
        ("2024-2025", prior[:3], SPAN_START),
        ("2025-2026", recent[:3], YEAR_SPLIT),
    )
    half = dict(
        risk_fraction=Decimal("0.06"),
        halt_fraction=Decimal("0.25"),
        soft_drawdown_fraction=Decimal("0.125"),
        soft_throttle=True,
    )
    plain = dict(half)
    plain["soft_throttle"] = False
    newer = dict(plain)
    newer["risk_fraction"] = Decimal("0.05")
    newer["halt_fraction"] = Decimal("0.20")
    variants = (
        ("previous 6/25 half", half),
        ("previous 6/25 no half", plain),
        ("new 5/20", newer),
    )
    rows = []
    curves: dict[str, list[float]] = {}
    stamps: dict[str, np.ndarray] = {}
    for window, pack, start in books:
        for name, options in variants:
            for commission, cost in ((False, costs), (True, charged)):
                suffix = " $7/lot" if commission else ""
                label = f"{name} {window}{suffix}"
                keep = window == "2 years" and not commission and name in {"previous 6/25 half", "new 5/20"}
                rows.append(_one(label, pack, cost, start, options, curves, stamps, keep))
    coverage = {
        "2 years": _coverage(gaps["2024-2025"] + gaps["2025-2026"], SPAN_START, SPAN_END, both[0]),
        "2024-2025": _coverage(gaps["2024-2025"], SPAN_START, YEAR_SPLIT, prior[0]),
        "2025-2026": _coverage(gaps["2025-2026"], YEAR_SPLIT, SPAN_END, recent[0]),
    }
    SUMMARY.parent.mkdir(parents=True, exist_ok=True)
    payload = {"orders_sent": False, "synthetic_fill": False, "coverage": coverage, "rows": rows}
    SUMMARY.write_text(json.dumps(payload, indent=2))
    _plot(stamps, curves)
    print(f"wrote {SUMMARY}")
    for window, info in coverage.items():
        print(window, "unexpected", info["unexpected_gap_count"], "largest_hours", info["largest_unexpected_hours"])


def _one(label, pack, cost, start, options, curves, stamps, keep_curve: bool):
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
        risk_fraction=options["risk_fraction"],
        trailing_halt=True,
        soft_throttle=options["soft_throttle"],
        daily_cap_fraction=Decimal("0.10"),
        precheck_daily_stop=True,
        skip_ny_open=False,
        halt_fraction=options["halt_fraction"],
        soft_drawdown_fraction=options["soft_drawdown_fraction"],
    )
    if keep_curve:
        curves[label] = [float(value) for value in result["equity_curve"]]  # type: ignore[index]
        stamps[label] = bars_t
    row = _row(label, result, int(bars_t[-1]), int(dropped))
    shown = (
        "trades",
        "win_rate",
        "net_pnl",
        "profit_factor",
        "max_drawdown",
        "max_drawdown_pct_of_peak",
        "halted",
        "halted_at",
        "days_halted",
    )
    print(label, {key: row[key] for key in shown})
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


def _coverage(gaps: list[dict[str, object]], start: datetime, end: datetime, times: np.ndarray):
    unexpected = []
    counts = {"unexpected": 0, "weekend": 0, "daily_break": 0}
    for gap in gaps:
        begin = datetime.fromisoformat(str(gap["from"]))
        finish = datetime.fromisoformat(str(gap["to"]))
        if finish <= start or begin >= end:
            continue
        kind = str(gap.get("kind"))
        counts[kind] = counts.get(kind, 0) + 1
        if kind == "unexpected":
            unexpected.append({"from": gap["from"], "to": gap["to"], "hours": round(int(gap["seconds"]) / 3600.0, 1)})
    unexpected.sort(key=lambda item: float(item["hours"]), reverse=True)
    return {
        "entry_from": start.isoformat(),
        "entry_until": end.isoformat(),
        "first_bar": datetime.fromtimestamp(int(times[0]), tz=UTC).isoformat(),
        "last_bar": datetime.fromtimestamp(int(times[-1]), tz=UTC).isoformat(),
        "unexpected_gap_count": counts.get("unexpected", 0),
        "weekend_gap_count": counts.get("weekend", 0),
        "daily_break_count": counts.get("daily_break", 0),
        "largest_unexpected_hours": unexpected[0]["hours"] if unexpected else 0,
        "unexpected_gaps": unexpected,
    }


def _days(halted_at: object, end_stamp: int) -> float:
    if not isinstance(halted_at, str) or not halted_at:
        return 0.0
    halt = datetime.fromisoformat(halted_at)
    finish = datetime.fromtimestamp(end_stamp, tz=UTC)
    return round(max(0.0, (finish - halt).total_seconds() / 86400.0), 1)


def _row(label, result, end_stamp: int, dropped: int):
    trades = result.pop("trade_list")
    result.pop("equity_curve", None)
    items = [trade for trade in trades if isinstance(trade, dict)] if isinstance(trades, list) else []
    pnls = [float(trade["pnl"]) for trade in items]
    wins = [pnl for pnl in pnls if pnl >= 0.005]
    losses = [pnl for pnl in pnls if pnl <= -0.005]
    gross_win, gross_loss = sum(wins), abs(sum(losses))
    net = sum(pnls)
    return {
        "label": label,
        "trades": len(items),
        "win_rate": (len(wins) / len(items)) if items else None,
        "net_pnl": net,
        "max_drawdown": result["max_drawdown"],
        "max_drawdown_pct_of_peak": result["max_drawdown_pct_of_peak"],
        "profit_factor": (gross_win / gross_loss) if gross_loss else None,
        "halted": result["halted"],
        "halted_at": result.get("halted_at"),
        "days_halted": _days(result.get("halted_at"), end_stamp),
        "skipped_min_lot": result.get("skipped_min_lot"),
        "incomplete_15m_buckets_dropped": dropped,
        "orders_sent": False,
    }


def _plot(stamps, curves):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    figure, axis = plt.subplots(figsize=(11.5, 6.0))
    shown = {
        "previous 6/25 half 2 years": "Previous default: 6% risk, 25% trail, half at 12.5%",
        "new 5/20 2 years": "New default: 5% risk, 20% trail, no half-risk",
    }
    for label, title in shown.items():
        curve = curves[label]
        clock = stamps[label]
        axis.plot([np.datetime64(int(item), "s") for item in clock[: len(curve)]], curve, label=title, linewidth=1.2)
    axis.axvline(np.datetime64(int(YEAR_SPLIT.timestamp()), "s"), color="#444444", linewidth=1.0, linestyle=":")
    axis.set_title("XAUUSD $2,000 — two years, previous 6%/25% versus new 5%/20%")
    axis.set_ylabel("Equity, USD")
    axis.legend(loc="best", fontsize=8)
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
