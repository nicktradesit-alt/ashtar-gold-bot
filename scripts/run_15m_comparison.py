"""Compare the 15-minute band default with the 5-minute baseline. Real Dukascopy bars only."""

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

DATA = Path("data/dukascopy/xauusd_m5_bidask.npz")
META = Path("data/dukascopy/xauusd_m5_bidask.meta.json")
SUMMARY = Path("reports/xauusd_15m_vs_5m_backtest.json")
PNG = Path("/opt/cursor/artifacts/xauusd_15m_vs_5m_equity.png")
REPORT_PNG = Path("reports/xauusd_15m_vs_5m_equity.png")
BALANCE = Decimal("2000")
DAILY = Decimal("60")
SPLIT = datetime(2026, 7, 9, tzinfo=UTC)


def main() -> None:
    loader = _load_runner()
    meta = json.loads(META.read_text())
    if meta.get("synthetic_fill") is not False or "dukascopy.com" not in str(meta.get("source")):
        raise SystemExit("Refusing to run: the file is not labeled as real Dukascopy data.")
    packed = np.load(DATA)
    times, bid, ask, _removed = loader._tradable(packed["time"], packed["bid"], packed["ask"])
    m15_t, m15_b, m15_a, dropped = aggregate_bidask(times, bid, ask, "15m")
    costs = dukascopy_assumption()
    charged = replace(costs, commission_per_side_per_lot=3.5)
    specs = (
        ("15m full", m15_t, m15_b, m15_a, 15, costs, None, None),
        ("15m IS", m15_t, m15_b, m15_a, 15, costs, None, SPLIT),
        ("15m OOS", m15_t, m15_b, m15_a, 15, costs, SPLIT, None),
        ("15m full $7/lot", m15_t, m15_b, m15_a, 15, charged, None, None),
        ("5m full", times, bid, ask, 5, costs, None, None),
        ("5m IS", times, bid, ask, 5, costs, None, SPLIT),
        ("5m OOS", times, bid, ask, 5, costs, SPLIT, None),
        ("5m full $7/lot", times, bid, ask, 5, charged, None, None),
    )
    rows = []
    curves = {}
    for label, t, b, a, minutes, cost, start, end in specs:
        result = run_bidask_backtest(
            t, b, a, costs=cost, starting_balance=BALANCE, daily_loss_cap=DAILY,
            entry_not_before=start, entry_not_after=end, bar_minutes=minutes,
        )
        if label in {"15m full", "5m full"}:
            curves[label] = [float(value) for value in result["equity_curve"]]  # type: ignore[index]
            curves[label + "_time"] = t
        rows.append(_row(label, result))
        print(label, {key: rows[-1][key] for key in ("trades", "win_rate", "net_pnl", "max_drawdown", "profit_factor")})
    summary = {
        "orders_sent": False,
        "source": meta.get("source"),
        "entry": "snapshot NWE h=8 mult=3 touch, red lower buy at ask, teal upper sell at bid",
        "bias": "closed 1h and closed 4h HyperTrend must both agree",
        "m15_bars": int(m15_t.shape[0]),
        "m15_incomplete_buckets_dropped": dropped,
        "m5_bars": int(times.shape[0]),
        "split": SPLIT.isoformat(),
        "rows": rows,
        "same_fill_note": "The $7 rows re-simulate with the fee inside the daily cap, so the trade list can change.",
        "caveat": "Dukascopy bid/ask only. 15-minute bars are complete 5-minute groups. Missing groups were dropped, not filled. Not a forecast. No order was sent.",
    }
    SUMMARY.parent.mkdir(parents=True, exist_ok=True)
    SUMMARY.write_text(json.dumps(summary, indent=2))
    _plot(curves["15m full_time"], curves["15m full"], curves["5m full_time"], curves["5m full"])
    print(f"wrote {SUMMARY} dropped {dropped} m15 bars {m15_t.shape[0]}")


def _row(label: str, result: dict[str, object]) -> dict[str, object]:
    trades = result.pop("trade_list")
    result.pop("equity_curve", None)
    items = [trade for trade in trades if isinstance(trade, dict)] if isinstance(trades, list) else []
    pnls = [float(trade["pnl"]) for trade in items]
    wins = [pnl for pnl in pnls if pnl >= 0.005]
    losses = [pnl for pnl in pnls if pnl <= -0.005]
    gross_win = sum(wins)
    gross_loss = abs(sum(losses))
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
        "halted": result["halted"],
        "orders_sent": False,
    }


def _plot(t15: np.ndarray, e15: list[float], t5: np.ndarray, e5: list[float]) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    figure, axis = plt.subplots(figsize=(11.5, 6.0))
    axis.plot([np.datetime64(int(s), "s") for s in t15[: len(e15)]], e15, label="15m 1h+4h", linewidth=1.3)
    axis.plot([np.datetime64(int(s), "s") for s in t5[: len(e5)]], e5, label="5m 1h+4h", linewidth=1.1)
    axis.axvline(np.datetime64(int(SPLIT.timestamp()), "s"), color="#444444", linewidth=1.0, linestyle=":")
    axis.axhline(1400, color="#a33", linewidth=0.8, linestyle="--", label="drawdown cap $1,400")
    axis.set_title("XAUUSD $2,000 — 15-minute vs 5-minute band entries, orders not sent")
    axis.set_ylabel("Equity, USD")
    axis.legend(loc="upper left")
    figure.tight_layout()
    PNG.parent.mkdir(parents=True, exist_ok=True)
    figure.savefig(PNG, dpi=140)
    figure.savefig(REPORT_PNG, dpi=140)


def _load_runner() -> object:
    spec = importlib.util.spec_from_file_location("xau_runner", Path("scripts/run_xauusd_backtest.py"))
    if spec is None or spec.loader is None:
        raise SystemExit("backtest runner is missing")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


if __name__ == "__main__":
    main()
