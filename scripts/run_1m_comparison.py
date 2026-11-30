"""1-minute band entries with 1h+4h bias, against the 5m and 15m baselines.

Uses the Dukascopy 1-minute bid and ask files. Does not invent prices and
does not send an order. The default entry timeframe stays 15 minutes.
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
from ashtar_bot.indicators import atr_nz
from ashtar_bot.timeframes import aggregate_bidask

M1 = Path("data/dukascopy/xauusd_m1_bidask.npz")
M1_META = Path("data/dukascopy/xauusd_m1_bidask.meta.json")
M5 = Path("data/dukascopy/xauusd_m5_bidask.npz")
M5_META = Path("data/dukascopy/xauusd_m5_bidask.meta.json")
SUMMARY = Path("reports/xauusd_1m_1h4h_backtest.json")
PNG = Path("/opt/cursor/artifacts/xauusd_1m_5m_15m_equity.png")
REPORT_PNG = Path("reports/xauusd_1m_5m_15m_equity.png")
BALANCE = Decimal("2000")
DAILY = Decimal("60")
SPLIT = datetime(2026, 7, 9, tzinfo=UTC)


def main() -> None:
    if not M1.exists() or not M1_META.exists():
        raise SystemExit("No Dukascopy 1-minute file is present. Nothing was simulated.")
    meta = json.loads(M1_META.read_text())
    m5_meta = json.loads(M5_META.read_text())
    if meta.get("synthetic_fill") is not False or "dukascopy.com" not in str(meta.get("source")):
        raise SystemExit("Refusing to run: the 1-minute file is not labeled as real Dukascopy data.")
    loader = _load_runner()
    packed = np.load(M1)
    raw_t, raw_b, raw_a = packed["time"], packed["bid"], packed["ask"]
    times, bid, ask, removed = loader._tradable(raw_t, raw_b, raw_a)
    five = np.load(M5)
    m5_t, m5_b, m5_a, _m5_removed = loader._tradable(five["time"], five["bid"], five["ask"])
    m15_t, m15_b, m15_a, dropped15 = aggregate_bidask(m5_t, m5_b, m5_a, "15m")
    costs = dukascopy_assumption()
    charged = replace(costs, commission_per_side_per_lot=3.5)
    specs = (
        ("1m full", times, bid, ask, 1, costs, None, None),
        ("1m IS", times, bid, ask, 1, costs, None, SPLIT),
        ("1m OOS", times, bid, ask, 1, costs, SPLIT, None),
        ("1m full $7/lot", times, bid, ask, 1, charged, None, None),
        ("5m full", m5_t, m5_b, m5_a, 5, costs, None, None),
        ("15m full", m15_t, m15_b, m15_a, 15, costs, None, None),
    )
    rows = []
    curves: dict[str, list[float]] = {}
    stamps: dict[str, np.ndarray] = {}
    for label, t, b, a, minutes, cost, start, end in specs:
        result = run_bidask_backtest(
            t,
            b,
            a,
            costs=cost,
            starting_balance=BALANCE,
            daily_loss_cap=DAILY,
            entry_not_before=start,
            entry_not_after=end,
            bar_minutes=minutes,
        )
        if label in {"1m full", "5m full", "15m full"}:
            curves[label] = [float(value) for value in result["equity_curve"]]  # type: ignore[index]
            stamps[label] = t
        rows.append(_row(label, result))
        print(label, {k: rows[-1][k] for k in ("trades", "win_rate", "net_pnl", "max_drawdown", "profit_factor", "skipped_min_lot")})
    summary = {
        "orders_sent": False,
        "broker_connection": False,
        "source": meta.get("source"),
        "native_timeframe": "1 minute",
        "bias": "closed 1h and closed 4h HyperTrend, both required",
        "default_unchanged": "15m entry with 1h+4h bias",
        "raw_m1_bars": int(raw_t.shape[0]),
        "m1_bars_used": int(times.shape[0]),
        "removed": removed,
        "download_errors": len(meta.get("download_errors", [])),
        "m1_issues": _issues(times, bid, ask),
        "split": SPLIT.isoformat(),
        "rows": rows,
        "caveat": (
            "Real Dukascopy 1-minute bid and ask. Weekend-close minutes and repeated no-trade quotes "
            "were removed, not filled. The $7 fee is not a GatesFX commission. Not a forecast. No order was sent."
        ),
    }
    SUMMARY.parent.mkdir(parents=True, exist_ok=True)
    SUMMARY.write_text(json.dumps(summary, indent=2))
    _plot(stamps, curves)
    print(f"wrote {SUMMARY} m15_dropped {dropped15}")


def _issues(times: np.ndarray, bid: np.ndarray, ask: np.ndarray) -> dict[str, object]:
    del times
    spread = ask[:, 3] - bid[:, 3]
    mid_h = (bid[:, 1] + ask[:, 1]) / 2.0
    mid_l = (bid[:, 2] + ask[:, 2]) / 2.0
    mid_c = (bid[:, 3] + ask[:, 3]) / 2.0
    atr = atr_nz(mid_h, mid_l, mid_c, 14)
    finite = atr[np.isfinite(atr) & (atr > 0)]
    stop = finite * 2.0
    return {
        "median_spread_usd": float(np.median(spread)),
        "median_atr14_usd": float(np.median(finite)) if finite.size else None,
        "median_stop_2atr_usd": float(np.median(stop)) if stop.size else None,
        "bars_where_stop_is_inside_the_spread": int(np.sum(stop <= np.median(spread))) if stop.size else 0,
        "note": (
            "0.01 lot loses $1 per $1 of stop distance. A 1-minute stop near the spread "
            "is often smaller than the 1% budget, so fewer trades are skipped for minimum lot, "
            "but the spread can consume the stop."
        ),
    }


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
        "skipped_min_lot": result.get("skipped_min_lot"),
        "halted": result["halted"],
        "orders_sent": False,
    }


def _plot(stamps: dict[str, np.ndarray], curves: dict[str, list[float]]) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    figure, axis = plt.subplots(figsize=(11.5, 6.0))
    for label in ("1m full", "5m full", "15m full"):
        curve = curves[label]
        clock = stamps[label]
        axis.plot([np.datetime64(int(s), "s") for s in clock[: len(curve)]], curve, label=label.replace(" full", " 1h+4h"), linewidth=1.2)
    axis.axvline(np.datetime64(int(SPLIT.timestamp()), "s"), color="#444444", linewidth=1.0, linestyle=":")
    axis.axhline(1400, color="#a33", linewidth=0.8, linestyle="--", label="drawdown cap $1,400")
    axis.set_title("XAUUSD $2,000 — 1m, 5m, and 15m band entries, 1h+4h bias, orders not sent")
    axis.set_ylabel("Equity, USD")
    axis.legend(loc="best")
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
