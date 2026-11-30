"""Compare trailing risk controls with the previous fixed-floor 15-minute runs.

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
SUMMARY = Path("reports/xauusd_risk_controls_backtest.json")
PNG = Path("/opt/cursor/artifacts/xauusd_risk_controls_2y_equity.png")
REPORT_PNG = Path("reports/xauusd_risk_controls_2y_equity.png")
BALANCE = Decimal("2000")
THREE_MONTH = datetime(2026, 8, 9, tzinfo=UTC)
YEAR_MARK = datetime(2025, 11, 9, tzinfo=UTC)


def main() -> None:
    for path in (RECENT, RECENT_META, PRIOR, PRIOR_META):
        if not path.exists():
            raise SystemExit(f"Missing {path}. Nothing was simulated.")
    for meta_path in (RECENT_META, PRIOR_META):
        meta = json.loads(meta_path.read_text())
        if meta.get("synthetic_fill") is not False or "dukascopy.com" not in str(meta.get("source")):
            raise SystemExit("Refusing to run: a file is not labeled as real Dukascopy data.")
    loader = _load_runner()
    recent = _session(np.load(RECENT), loader)
    prior = _session(np.load(PRIOR), loader)
    both = _concat(prior, recent)
    costs = dukascopy_assumption()
    charged = replace(costs, commission_per_side_per_lot=3.5)
    windows = (
        ("3 months", recent, THREE_MONTH),
        ("year", recent, None),
        ("prior year", prior, None),
        ("2 years", both, None),
    )
    variants = (
        ("old V1", dict(trailing_halt=False, soft_throttle=False, daily_cap_fraction=None, daily_loss_cap=Decimal("60"), precheck_daily_stop=False, skip_ny_open=False)),
        ("old V2", dict(trailing_halt=False, soft_throttle=False, daily_cap_fraction=None, daily_loss_cap=Decimal("140"), precheck_daily_stop=False, skip_ny_open=False)),
        ("trail 7% day", dict(trailing_halt=True, soft_throttle=False, daily_cap_fraction=Decimal("0.07"), precheck_daily_stop=True, skip_ny_open=False)),
        ("trail 10% day", dict(trailing_halt=True, soft_throttle=False, daily_cap_fraction=Decimal("0.10"), precheck_daily_stop=True, skip_ny_open=False)),
        ("trail 7% day soft", dict(trailing_halt=True, soft_throttle=True, daily_cap_fraction=Decimal("0.07"), precheck_daily_stop=True, skip_ny_open=False)),
        ("trail 10% day soft", dict(trailing_halt=True, soft_throttle=True, daily_cap_fraction=Decimal("0.10"), precheck_daily_stop=True, skip_ny_open=False)),
        ("trail 7% day NY", dict(trailing_halt=True, soft_throttle=False, daily_cap_fraction=Decimal("0.07"), precheck_daily_stop=True, skip_ny_open=True)),
        ("trail 10% day NY", dict(trailing_halt=True, soft_throttle=False, daily_cap_fraction=Decimal("0.10"), precheck_daily_stop=True, skip_ny_open=True)),
        ("trail 7% day soft NY", dict(trailing_halt=True, soft_throttle=True, daily_cap_fraction=Decimal("0.07"), precheck_daily_stop=True, skip_ny_open=True)),
        ("trail 10% day soft NY", dict(trailing_halt=True, soft_throttle=True, daily_cap_fraction=Decimal("0.10"), precheck_daily_stop=True, skip_ny_open=True)),
    )
    rows = []
    curves: dict[str, list[float]] = {}
    stamps: dict[str, np.ndarray] = {}
    for window, pack, start in windows:
        for name, options in variants:
            label = f"{name} {window}"
            rows.append(_one(label, pack, costs, start, options, curves, stamps, False))
    for name, options in variants:
        if name not in {"old V1", "old V2", "trail 7% day", "trail 10% day", "trail 7% day soft", "trail 10% day soft"}:
            continue
        label = f"{name} 2 years $7/lot"
        rows.append(_one(label, both, charged, None, options, curves, stamps, True))
    SUMMARY.parent.mkdir(parents=True, exist_ok=True)
    SUMMARY.write_text(json.dumps({"orders_sent": False, "rows": rows}, indent=2))
    _plot(stamps, curves)
    print(f"wrote {SUMMARY}")


def _one(label, pack, cost, start, options, curves, stamps, commission: bool):
    times, bid, ask, _dropped = aggregate_bidask(pack[0], pack[1], pack[2], "15m")
    result = run_bidask_backtest(
        times,
        bid,
        ask,
        mode="1h+4h",
        costs=cost,
        starting_balance=BALANCE,
        daily_loss_cap=options["daily_loss_cap"] if "daily_loss_cap" in options else Decimal("60"),
        entry_not_before=start,
        bar_minutes=15,
        risk_fraction=Decimal("0.07"),
        halt_fraction=Decimal("0.30"),
        soft_drawdown_fraction=Decimal("0.15"),
        trailing_halt=options["trailing_halt"],
        soft_throttle=options["soft_throttle"],
        daily_cap_fraction=options["daily_cap_fraction"],
        precheck_daily_stop=options["precheck_daily_stop"],
        skip_ny_open=options["skip_ny_open"],
    )
    keep = label.replace(" $7/lot", "") if commission else label
    if keep in {"old V2 2 years", "trail 7% day 2 years", "trail 10% day 2 years", "trail 7% day soft 2 years", "trail 10% day soft 2 years"}:
        curves[label] = [float(value) for value in result["equity_curve"]]  # type: ignore[index]
        stamps[label] = times
    row = _row(label, result, int(times[-1]))
    print(label, {k: row[k] for k in ("trades", "net_pnl", "max_drawdown_pct_of_peak", "profit_factor", "halted", "days_halted", "skipped_min_lot")})
    return row


def _session(packed, loader):
    times, bid, ask, _removed = loader._tradable(packed["time"], packed["bid"], packed["ask"])
    return times, bid, ask


def _concat(prior, recent):
    times = np.concatenate([prior[0], recent[0]])
    order = np.argsort(times, kind="mergesort")
    keep = np.empty(times.shape[0], dtype=bool)
    ordered = times[order]
    keep[0] = True
    keep[1:] = ordered[1:] != ordered[:-1]
    chosen = order[keep] if False else order
    # apply uniqueness on the sorted series
    series = times[order]
    mask = np.ones(series.shape[0], dtype=bool)
    mask[1:] = series[1:] != series[:-1]
    return series[mask], np.concatenate([prior[1], recent[1]])[order][mask], np.concatenate([prior[2], recent[2]])[order][mask]


def _days(halted_at: object, end_stamp: int) -> float:
    if not isinstance(halted_at, str) or not halted_at:
        return 0.0
    halt = datetime.fromisoformat(halted_at)
    end = datetime.fromtimestamp(end_stamp, tz=UTC)
    return round(max(0.0, (end - halt).total_seconds() / 86400.0), 1)


def _row(label, result, end_stamp: int):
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
        "average_win": (gross_win / len(wins)) if wins else None,
        "average_loss": (sum(losses) / len(losses)) if losses else None,
        "skipped_min_lot": result.get("skipped_min_lot"),
        "skipped_daily": result.get("skipped_daily"),
        "halted": result["halted"],
        "halted_at": result.get("halted_at"),
        "days_halted": _days(result.get("halted_at"), end_stamp),
        "orders_sent": False,
    }


def _plot(stamps, curves):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    figure, axis = plt.subplots(figsize=(11.5, 6.0))
    shown = {
        "old V2 2 years": "Old V2, fixed floor, $140 day",
        "trail 10% day soft 2 years": "New default: trail 30%, 10% day, half risk at 15%",
    }
    for label, title in shown.items():
        curve = curves[label]
        clock = stamps[label]
        axis.plot([np.datetime64(int(item), "s") for item in clock[: len(curve)]], curve, label=title, linewidth=1.2)
    axis.axvline(np.datetime64(int(YEAR_MARK.timestamp()), "s"), color="#444444", linewidth=1.0, linestyle=":")
    axis.set_title("XAUUSD $2,000 — two years, old V2 versus trailing risk controls")
    axis.set_ylabel("Equity, USD")
    axis.legend(loc="best", fontsize=8)
    figure.tight_layout()
    PNG.parent.mkdir(parents=True, exist_ok=True)
    figure.savefig(PNG, dpi=140)
    figure.savefig(REPORT_PNG, dpi=140)


def _load_runner():
    spec = importlib.util.spec_from_file_location("xau_runner", Path("scripts/run_xauusd_backtest.py"))
    if spec is None or spec.loader is None:
        raise SystemExit("backtest runner is missing")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


if __name__ == "__main__":
    loader = _load_runner()
    recent = _session(np.load(RECENT), loader)
    prior = _session(np.load(PRIOR), loader)
    both = _concat(prior, recent)
    # main expects to build these itself; call the runner body by rebinding through main's loader.
    main()
