"""Compare HyperTrend-average flips with the NWE baselines on the Dukascopy file.

Backtest only. Does not change the bot's entry rule and does not send an order.
"""

from __future__ import annotations

import importlib.util
import json
from collections import Counter
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np

from ashtar_bot.historical_backtest import dukascopy_assumption, run_bidask_backtest
from ashtar_bot.hypertrend_entries import run_hypertrend_flip_backtest

DATA = Path("data/dukascopy/xauusd_m5_bidask.npz")
META = Path("data/dukascopy/xauusd_m5_bidask.meta.json")
SUMMARY = Path("reports/xauusd_hypertrend_flip_backtest.json")
PNG = Path("/opt/cursor/artifacts/xauusd_hypertrend_vs_nwe_equity.png")
REPORT_PNG = Path("reports/xauusd_hypertrend_vs_nwe_equity.png")
NY = ZoneInfo("America/New_York")
BALANCE = Decimal("2000")
DAILY = Decimal("60")


def main() -> None:
    loader = _load_runner()
    if not DATA.exists() or not META.exists():
        raise SystemExit("No Dukascopy file is present. Nothing was simulated.")
    meta = json.loads(META.read_text())
    if meta.get("synthetic_fill") is not False or "dukascopy.com" not in str(meta.get("source")):
        raise SystemExit("Refusing to run: the file is not labeled as real Dukascopy data.")
    packed = np.load(DATA)
    times, bid, ask, _removed = loader._tradable(packed["time"], packed["bid"], packed["ask"])
    costs = dukascopy_assumption()
    runs: list[tuple[str, dict[str, object], list[float]]] = []
    for mode in ("1h", "1h+4h"):
        result = run_bidask_backtest(
            times, bid, ask, mode=mode, costs=costs, starting_balance=BALANCE, daily_loss_cap=DAILY
        )
        runs.append((f"NWE {mode}", result, _curve(result)))
    variants = (
        ("A flip", None, False),
        ("B flip + 1h", "1h", False),
        ("C flip + 1h+4h", "1h+4h", False),
        ("D flip exit + 1h+4h", "1h+4h", True),
    )
    for label, htf_mode, flip_exit in variants:
        result = run_hypertrend_flip_backtest(
            times,
            bid,
            ask,
            costs=costs,
            htf_mode=htf_mode,
            exit_on_opposite_flip=flip_exit,
            starting_balance=BALANCE,
            daily_loss_cap=DAILY,
        )
        runs.append((label, result, _curve(result)))
    table = []
    curves: dict[str, list[float]] = {}
    nwe_trades: list[dict[str, object]] | None = None
    for label, result, curve in runs:
        trades = result.pop("trade_list")
        if not isinstance(trades, list):
            raise SystemExit("missing trades")
        stats = _stats(trades, BALANCE)
        stats["label"] = label
        stats["max_drawdown"] = result["max_drawdown"]
        stats["max_drawdown_pct_of_peak"] = result["max_drawdown_pct_of_peak"]
        stats["skipped_min_lot"] = result["skipped_min_lot"]
        stats["skipped_filter"] = result.get("skipped_filter", 0)
        stats["skipped_other"] = result.get("skipped_other", 0)
        stats["halted"] = result["halted"]
        stats["orders_sent"] = False
        table.append(stats)
        curves[label] = curve
        if label == "NWE 1h+4h":
            nwe_trades = [trade for trade in trades if isinstance(trade, dict)]
        print(label, {key: stats[key] for key in ("trades", "win_rate", "net_pnl", "max_drawdown", "profit_factor")})
    if nwe_trades is None:
        raise SystemExit("missing NWE 1h+4h trades")
    summary = {
        "orders_sent": False,
        "broker_connection": False,
        "source": meta.get("source"),
        "window": {"start": meta.get("start"), "end": meta.get("end"), "bars_used": int(times.shape[0])},
        "balance": 2000,
        "risk": "1% of equity",
        "drawdown_cap": 600,
        "daily_cap": 60,
        "hypertrend": {
            "average": "htAvg from the first script",
            "parameters": "multiplier 5, slope 14, width 0.8, ATR 200",
            "up": "sign of the average change is +1, drawn teal, buy on a flip to up",
            "down": "sign of the average change is -1, drawn red, sell on a flip to down",
            "fill": "next 5-minute open, buy at ask, sell at bid",
            "indicator_price": "mid of Dukascopy bid and ask",
        },
        "variants": table,
        "nwe_1h_4h_loss_analysis": _loss_analysis(nwe_trades, times, bid, ask),
        "caveat": (
            "Historical simulation on Dukascopy bid/ask. The HyperTrend flip is an alternate "
            "backtest entry, not the bot's entry rule. No order was sent. A past result is not a forecast."
        ),
    }
    SUMMARY.parent.mkdir(parents=True, exist_ok=True)
    SUMMARY.write_text(json.dumps(summary, indent=2))
    _plot(times, curves)
    print(f"wrote {SUMMARY} and {PNG}")


def _curve(result: dict[str, object]) -> list[float]:
    curve = result.pop("equity_curve")
    if not isinstance(curve, list):
        raise SystemExit("missing equity curve")
    return [float(value) for value in curve]


def _stats(trades: list[object], balance: Decimal) -> dict[str, object]:
    rows = [trade for trade in trades if isinstance(trade, dict)]
    pnls = [float(trade["pnl"]) for trade in rows]
    wins = [pnl for pnl in pnls if pnl >= 0.005]
    losses = [pnl for pnl in pnls if pnl <= -0.005]
    gross_win = sum(wins)
    gross_loss = abs(sum(losses))
    net = sum(pnls)
    start = float(balance)
    return {
        "trades": len(rows),
        "wins": len(wins),
        "losses": len(losses),
        "win_rate": (len(wins) / len(rows)) if rows else None,
        "net_pnl": net,
        "return_pct": (net / start * 100.0) if start else None,
        "profit_factor": (gross_win / gross_loss) if gross_loss else None,
        "average_win": (gross_win / len(wins)) if wins else None,
        "average_loss": (sum(losses) / len(losses)) if losses else None,
    }


def _loss_analysis(
    trades: list[dict[str, object]], times: np.ndarray, bid: np.ndarray, ask: np.ndarray
) -> dict[str, object]:
    del times
    losers = [trade for trade in trades if float(trade["pnl"]) <= -0.005]
    full_stop = [trade for trade in losers if trade["reason"] == "stop"]
    stop_gap = [trade for trade in losers if trade["reason"] == "stop_gap"]

    def cash_distance(trade: dict[str, object], key: str) -> float | None:
        raw = trade.get(key)
        if raw is None:
            return None
        return float(raw) * float(trade["lots"]) * 100.0

    def mean(values: list[float]) -> float | None:
        return sum(values) / len(values) if values else None

    stop_px = [float(trade["stop_distance"]) for trade in trades]
    target_px = [float(trade["target_distance"]) for trade in trades if trade.get("target_distance") is not None]
    stop_cash = [value for value in (cash_distance(trade, "stop_distance") for trade in trades) if value is not None]
    target_cash = [value for value in (cash_distance(trade, "target_distance") for trade in trades) if value is not None]
    by_hour: dict[str, int] = {f"{hour:02d}": 0 for hour in range(24)}
    by_session: Counter[str] = Counter()
    for trade in losers:
        moment = datetime.fromisoformat(str(trade["entry_time"])).astimezone(NY)
        by_hour[f"{moment.hour:02d}"] += 1
        by_session[_session(moment.hour)] += 1
    straight = {}
    for bars in (1, 3, 6, 12):
        count = sum(1 for trade in losers if _straight_to_stop(trade, bid, ask, bars))
        straight[f"within_{bars}_bars"] = count
    return {
        "losing_trades": len(losers),
        "losses_that_hit_the_stop_price": len(full_stop),
        "share_of_losses_that_hit_the_full_stop": (len(full_stop) / len(losers)) if losers else None,
        "losses_that_gapped_through_the_stop": len(stop_gap),
        "average_stop_distance_quote_usd": mean(stop_px),
        "average_target_distance_quote_usd": mean(target_px),
        "average_stop_distance_position_usd": mean(stop_cash),
        "average_target_distance_position_usd": mean(target_cash),
        "losses_by_entry_hour_new_york": by_hour,
        "losses_by_session_new_york": dict(by_session),
        "losers_straight_to_stop": straight,
        "straight_to_stop_means": (
            "A losing stop or stop-gap with no earlier bar trading beyond the entry in the favorable direction. "
            "N is the number of 5-minute bars from entry to exit."
        ),
    }


def _straight_to_stop(trade: dict[str, object], bid: np.ndarray, ask: np.ndarray, bars: int) -> bool:
    if trade["reason"] not in {"stop", "stop_gap"}:
        return False
    entry_index = int(trade["entry_index"])
    exit_index = int(trade["exit_index"])
    if exit_index < entry_index or exit_index - entry_index > bars:
        return False
    entry = float(trade["entry"])
    for index in range(entry_index + 1, exit_index):
        if trade["side"] == "buy" and float(bid[index, 1]) > entry:
            return False
        if trade["side"] == "sell" and float(ask[index, 2]) < entry:
            return False
    return True


def _session(hour: int) -> str:
    if hour >= 19 or hour < 3:
        return "Asia 19:00-02:59 ET"
    if hour < 8:
        return "London 03:00-07:59 ET"
    if hour < 17:
        return "New York 08:00-16:59 ET"
    return "Late US 17:00-18:59 ET"


def _plot(times: np.ndarray, curves: dict[str, list[float]]) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    figure, axis = plt.subplots(figsize=(11.5, 6.2))
    stamps = [np.datetime64(int(stamp), "s") for stamp in times]
    plotted: list[float] = []
    for label, curve in curves.items():
        axis.plot(stamps[: len(curve)], curve, label=label, linewidth=1.15)
        plotted.extend(curve)
    axis.axhline(1400, color="#a33", linewidth=0.8, linestyle="--", label="drawdown cap $1,400")
    low = min(min(plotted), 1400)
    high = max(plotted)
    pad = max((high - low) * 0.08, 40)
    axis.set_ylim(low - pad, high + pad)
    axis.set_title("XAUUSD $2,000 — NWE baselines and HyperTrend-average flips, orders not sent")
    axis.set_ylabel("Equity, USD")
    axis.legend(loc="upper left", fontsize=8)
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
