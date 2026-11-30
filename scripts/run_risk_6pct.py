"""Compare 6% risk with a 25% trailing halt against the previous 7% / 30% default.

Real Dukascopy bars only. No orders are sent. Each window is a fresh $2,000 book.
Indicators may use earlier bars in the same file. Entries start at the window.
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
SUMMARY = Path("reports/xauusd_risk_6pct_backtest.json")
PNG = Path("/opt/cursor/artifacts/xauusd_risk_6pct_1y_equity.png")
REPORT_PNG = Path("reports/xauusd_risk_6pct_1y_equity.png")
BALANCE = Decimal("2000")
YEAR_START = datetime(2025, 11, 9, tzinfo=UTC)
THREE_MONTH = datetime(2026, 8, 9, tzinfo=UTC)
TWO_MONTH = datetime(2026, 9, 9, tzinfo=UTC)
WINDOW_END = datetime(2026, 11, 9, tzinfo=UTC)


def main() -> None:
    for path in (RECENT, RECENT_META):
        if not path.exists():
            raise SystemExit(f"Missing {path}. Nothing was simulated.")
    meta = json.loads(RECENT_META.read_text())
    if meta.get("synthetic_fill") is not False or "dukascopy.com" not in str(meta.get("source")):
        raise SystemExit("Refusing to run: the file is not labeled as real Dukascopy data.")
    loader = _load_runner()
    times, bid, ask, removed = loader._tradable(np.load(RECENT)["time"], np.load(RECENT)["bid"], np.load(RECENT)["ask"])
    packed = np.load(RECENT)
    raw_gaps = loader._gaps_from_times(packed["time"])
    costs = dukascopy_assumption()
    charged = replace(costs, commission_per_side_per_lot=3.5)
    windows = (
        ("1 year", YEAR_START),
        ("3 months", THREE_MONTH),
        ("2 months", TWO_MONTH),
    )
    variants = (
        (
            "previous 7/30 half",
            dict(
                risk_fraction=Decimal("0.07"),
                halt_fraction=Decimal("0.30"),
                soft_drawdown_fraction=Decimal("0.15"),
                soft_throttle=True,
            ),
        ),
        (
            "new 6/25 half",
            dict(
                risk_fraction=Decimal("0.06"),
                halt_fraction=Decimal("0.25"),
                soft_drawdown_fraction=Decimal("0.125"),
                soft_throttle=True,
            ),
        ),
        (
            "new 6/25 no half",
            dict(
                risk_fraction=Decimal("0.06"),
                halt_fraction=Decimal("0.25"),
                soft_drawdown_fraction=Decimal("0.125"),
                soft_throttle=False,
            ),
        ),
    )
    rows = []
    curves: dict[str, list[float]] = {}
    stamps: dict[str, np.ndarray] = {}
    for window, start in windows:
        for name, options in variants:
            for commission, cost in ((False, costs), (True, charged)):
                suffix = " $7/lot" if commission else ""
                label = f"{name} {window}{suffix}"
                keep = window == "1 year" and not commission
                rows.append(_one(label, times, bid, ask, cost, start, options, curves, stamps, keep))
    coverage = {
        window: _coverage(raw_gaps, start, int(times[0]), int(times[-1]), removed)
        for window, start in windows
    }
    SUMMARY.parent.mkdir(parents=True, exist_ok=True)
    SUMMARY.write_text(
        json.dumps(
            {
                "orders_sent": False,
                "source": meta.get("source"),
                "file_start": meta.get("start"),
                "file_end": meta.get("end"),
                "synthetic_fill": False,
                "coverage": coverage,
                "rows": rows,
            },
            indent=2,
        )
    )
    _plot(stamps, curves)
    print(f"wrote {SUMMARY}")
    for window, info in coverage.items():
        print(window, "unexpected", info["unexpected_gap_count"], "largest_hours", info["largest_unexpected_hours"])


def _one(label, times, bid, ask, cost, start, options, curves, stamps, keep_curve: bool):
    bars_t, bars_b, bars_a, dropped = aggregate_bidask(times, bid, ask, "15m")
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
    if keep_curve and label in {"previous 7/30 half 1 year", "new 6/25 half 1 year"}:
        curves[label] = [float(value) for value in result["equity_curve"]]  # type: ignore[index]
        stamps[label] = bars_t
    row = _row(label, result, int(bars_t[-1]), int(dropped))
    print(
        label,
        {
            k: row[k]
            for k in (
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
        },
    )
    return row


def _coverage(gaps: list[dict[str, object]], start: datetime, first: int, last: int, removed: dict[str, int]):
    unexpected = []
    counts = {"unexpected": 0, "weekend": 0, "daily_break": 0}
    for gap in gaps:
        begin = datetime.fromisoformat(str(gap["from"]))
        end = datetime.fromisoformat(str(gap["to"]))
        if end <= start or begin >= WINDOW_END:
            continue
        kind = str(gap.get("kind"))
        counts[kind] = counts.get(kind, 0) + 1
        if kind == "unexpected":
            unexpected.append(
                {
                    "from": gap["from"],
                    "to": gap["to"],
                    "hours": round(int(gap["seconds"]) / 3600.0, 1),
                }
            )
    unexpected.sort(key=lambda item: float(item["hours"]), reverse=True)
    return {
        "entry_from": start.isoformat(),
        "entry_until": WINDOW_END.isoformat(),
        "first_bar": datetime.fromtimestamp(first, tz=UTC).isoformat(),
        "last_bar": datetime.fromtimestamp(last, tz=UTC).isoformat(),
        "session_bars_removed": removed,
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
    end = datetime.fromtimestamp(end_stamp, tz=UTC)
    return round(max(0.0, (end - halt).total_seconds() / 86400.0), 1)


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
        "return_pct": net / 2000.0 * 100.0,
        "max_drawdown": result["max_drawdown"],
        "max_drawdown_pct_of_peak": result["max_drawdown_pct_of_peak"],
        "profit_factor": (gross_win / gross_loss) if gross_loss else None,
        "halted": result["halted"],
        "halted_at": result.get("halted_at"),
        "days_halted": _days(result.get("halted_at"), end_stamp),
        "skipped_min_lot": result.get("skipped_min_lot"),
        "skipped_daily": result.get("skipped_daily"),
        "incomplete_15m_buckets_dropped": dropped,
        "orders_sent": False,
    }


def _plot(stamps, curves):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    figure, axis = plt.subplots(figsize=(11.5, 6.0))
    shown = {
        "previous 7/30 half 1 year": "Previous default: 7% risk, 30% trail, half at 15%",
        "new 6/25 half 1 year": "New default: 6% risk, 25% trail, half at 12.5%",
    }
    for label, title in shown.items():
        curve = curves[label]
        clock = stamps[label]
        axis.plot([np.datetime64(int(item), "s") for item in clock[: len(curve)]], curve, label=title, linewidth=1.2)
    axis.set_title("XAUUSD $2,000 — one year, previous 7%/30% versus new 6%/25%")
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
