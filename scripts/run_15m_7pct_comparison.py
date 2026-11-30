"""15-minute entries at 7% risk, with the 3% daily cap and with a 7% daily cap.

The 7% daily cap is 7% of the starting $2,000, a fixed $140, not 7% of the
running equity. Comparison rows keep the old 1% risk. Real Dukascopy bars only.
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
SUMMARY = Path("reports/xauusd_15m_7pct_backtest.json")
PNG = Path("/opt/cursor/artifacts/xauusd_15m_7pct_2y_equity.png")
REPORT_PNG = Path("reports/xauusd_15m_7pct_2y_equity.png")
BALANCE = Decimal("2000")
DAILY_3 = Decimal("60")
DAILY_7 = Decimal("140")
RISK_7 = Decimal("0.07")
RISK_1 = Decimal("0.01")
THREE_MONTH = datetime(2026, 8, 9, tzinfo=UTC)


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
        ("15m 7% V1", 15, RISK_7, DAILY_3, costs),
        ("15m 7% V2", 15, RISK_7, DAILY_7, costs),
        ("15m 1%", 15, RISK_1, DAILY_3, costs),
        ("5m 1%", 5, RISK_1, DAILY_3, costs),
    )
    rows = []
    curves: dict[str, list[float]] = {}
    stamps: dict[str, np.ndarray] = {}
    for window, pack, start in windows:
        for name, minutes, risk, daily, cost in variants:
            label = f"{name} {window}"
            rows.append(_one(label, pack, minutes, risk, daily, cost, start, curves, stamps))
    for name, minutes, risk, daily in (
        ("15m 7% V1", 15, RISK_7, DAILY_3),
        ("15m 7% V2", 15, RISK_7, DAILY_7),
        ("15m 1%", 15, RISK_1, DAILY_3),
        ("5m 1%", 5, RISK_1, DAILY_3),
    ):
        label = f"{name} 2 years $7/lot"
        rows.append(_one(label, both, minutes, risk, daily, charged, None, curves, stamps))
    summary = {
        "orders_sent": False,
        "broker_connection": False,
        "default_config": {
            "entry": "15m",
            "bias": "1h+4h",
            "risk_fraction": "0.07",
            "drawdown_halt": "30% of the starting balance",
            "daily_cap_v1": "3% of the starting balance, $60 on this $2,000 book",
            "daily_cap_v2": "7% of the starting balance, $140 on this $2,000 book, fixed, not 7% of running equity",
        },
        "daily_cap_behavior": (
            "The engine does not look at the planned stop before the entry. It allows the trade. "
            "On each later bar it fills a stop or target first. Then it marks equity at the close. "
            "If that mark-to-market day is already through the daily cap and the position is still open, "
            "it flattens at the close and blocks new entries until the next UTC day. "
            "If the stop filled first, that full stop is kept even when it is larger than the daily cap, "
            "and only later entries that day are blocked. A 30% drop from the start blocks new entries for the rest of the test. "
            "A gap can pass both limits."
        ),
        "rows": rows,
        "caveat": "Real Dukascopy bid/ask. Incomplete 15-minute groups were dropped. The $7 fee is not a GatesFX commission. Not a forecast. No order was sent.",
    }
    SUMMARY.parent.mkdir(parents=True, exist_ok=True)
    SUMMARY.write_text(json.dumps(summary, indent=2))
    _plot(stamps, curves)
    print(f"wrote {SUMMARY}")


def _one(label, pack, minutes, risk, daily, cost, start, curves, stamps):
    times, bid, ask = pack
    if minutes == 15:
        times, bid, ask, _dropped = aggregate_bidask(times, bid, ask, "15m")
    result = run_bidask_backtest(
        times,
        bid,
        ask,
        mode="1h+4h",
        costs=cost,
        starting_balance=BALANCE,
        daily_loss_cap=daily,
        entry_not_before=start,
        bar_minutes=minutes,
        risk_fraction=risk,
    )
    if label in {"15m 7% V1 2 years", "15m 7% V2 2 years", "15m 1% 2 years", "5m 1% 2 years"}:
        curves[label] = [float(value) for value in result["equity_curve"]]  # type: ignore[index]
        stamps[label] = times
    row = _row(label, result)
    print(label, {k: row[k] for k in ("trades", "net_pnl", "max_drawdown", "profit_factor", "skipped_min_lot", "halted")})
    return row


def _session(packed, loader):
    times, bid, ask, _removed = loader._tradable(packed["time"], packed["bid"], packed["ask"])
    return times, bid, ask


def _concat(prior, recent):
    times = np.concatenate([prior[0], recent[0]])
    order = np.argsort(times, kind="mergesort")
    times = times[order]
    bid = np.concatenate([prior[1], recent[1]])[order]
    ask = np.concatenate([prior[2], recent[2]])[order]
    keep = np.ones(times.shape[0], dtype=bool)
    keep[1:] = times[1:] != times[:-1]
    return times[keep], bid[keep], ask[keep]


def _row(label, result):
    trades = result.pop("trade_list")
    result.pop("equity_curve", None)
    items = [trade for trade in trades if isinstance(trade, dict)] if isinstance(trades, list) else []
    pnls = [float(trade["pnl"]) for trade in items]
    wins = [pnl for pnl in pnls if pnl >= 0.005]
    losses = [pnl for pnl in pnls if pnl <= -0.005]
    gross_win, gross_loss = sum(wins), abs(sum(losses))
    net = sum(pnls)
    daily_exits = sum(1 for trade in items if trade.get("reason") == "daily_loss_cap")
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
        "daily_cap_exits": daily_exits,
        "halted": result["halted"],
        "halted_at": result.get("halted_at"),
        "orders_sent": False,
    }


def _plot(stamps, curves):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    figure, axis = plt.subplots(figsize=(11.5, 6.0))
    for label in ("15m 7% V1 2 years", "15m 7% V2 2 years", "15m 1% 2 years", "5m 1% 2 years"):
        curve = curves[label]
        clock = stamps[label]
        axis.plot([np.datetime64(int(s), "s") for s in clock[: len(curve)]], curve, label=label.replace(" 2 years", ""), linewidth=1.15)
    axis.axvline(np.datetime64(int(datetime(2025, 11, 9, tzinfo=UTC).timestamp()), "s"), color="#444444", linewidth=1.0, linestyle=":")
    axis.axhline(1400, color="#a33", linewidth=0.8, linestyle="--", label="30% halt $1,400")
    axis.set_title("XAUUSD $2,000 — two years, 7% risk on 15m vs old 1% books")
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
    main()
