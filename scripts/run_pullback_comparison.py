"""In-sample and out-of-sample test of the rejection pullback. Backtest only."""

from __future__ import annotations

import importlib.util
import json
from dataclasses import replace
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

import numpy as np

from ashtar_bot.historical_backtest import dukascopy_assumption, run_bidask_backtest
from ashtar_bot.pullback_strategy import run_pullback_backtest

DATA = Path("data/dukascopy/xauusd_m5_bidask.npz")
META = Path("data/dukascopy/xauusd_m5_bidask.meta.json")
SUMMARY = Path("reports/xauusd_pullback_backtest.json")
PNG = Path("/opt/cursor/artifacts/xauusd_pullback_vs_nwe_equity.png")
REPORT_PNG = Path("reports/xauusd_pullback_vs_nwe_equity.png")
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
    costs = dukascopy_assumption()
    charged = replace(
        costs,
        commission_per_side_per_lot=3.5,
        label=costs.label + " Sensitivity: $7 round turn per 1.0 lot.",
    )
    pull_full = _pull(times, bid, ask, costs)
    nwe_full = _nwe(times, bid, ask, costs)
    pull_curve = [float(value) for value in pull_full["equity_curve"]]  # type: ignore[index]
    nwe_curve = [float(value) for value in nwe_full["equity_curve"]]  # type: ignore[index]
    same_fill_drag = {
        "pullback_full_usd": _round_turn_drag(pull_full),
        "nwe_full_usd": _round_turn_drag(nwe_full),
        "note": (
            "$7 times the lots on the zero-commission fills. Re-simulating can change the trade list "
            "because the daily cap sees a different equity, so that rerun is not the cost of the fee."
        ),
    }
    rows = [
        _row("Pullback IS", _pull(times, bid, ask, costs, entry_not_after=SPLIT)),
        _row("Pullback OOS", _pull(times, bid, ask, costs, entry_not_before=SPLIT)),
        _row("Pullback full", pull_full),
        _row("Pullback full $7/lot", _pull(times, bid, ask, costs, commission=7.0)),
        _row("NWE 1h+4h IS", _nwe(times, bid, ask, costs, entry_not_after=SPLIT)),
        _row("NWE 1h+4h OOS", _nwe(times, bid, ask, costs, entry_not_before=SPLIT)),
        _row("NWE 1h+4h full", nwe_full),
        _row("NWE 1h+4h full $7/lot", _nwe(times, bid, ask, charged)),
    ]
    for row in rows:
        print(row["label"], {key: row[key] for key in ("trades", "win_rate", "net_pnl", "max_drawdown", "profit_factor")})
    summary = {
        "orders_sent": False,
        "broker_connection": False,
        "source": meta.get("source"),
        "split": SPLIT.isoformat(),
        "in_sample": "entries before 2026-07-09 00:00 UTC",
        "out_of_sample": "entries on or after 2026-07-09 00:00 UTC, fresh $2,000, indicators warmed on earlier bars",
        "rules": {
            "trend": "closed 1h and 4h HyperTrend must both agree",
            "entry": (
                "Closed M5 bar touches the snapshot NWE band (h=8, mult=3) and closes back inside it "
                "in the trend direction. Fill is the next bar open, buy at ask, sell at bid."
            ),
            "session": "no entry from 08:00 through 09:59 America/New_York",
            "volatility": "skip a rejection whose bar range is more than 2 times the prior ATR(14)",
            "stop": "2 x ATR(14). If the bar also reaches +1R, the stop is filled.",
            "after_1r": (
                "At +1R, close half when the size is at least 0.02 lot and move the rest to the entry-side "
                "bid or ask. A 0.01 lot is not split. The rest exits on the next open after an opposite "
                "M5 HyperTrend flip, or at that stop."
            ),
            "why": (
                "The NWE 1h+4h study had a target closer than the stop, losses clustered at the New York open, "
                "and the flip-exit variant made more on winners. Those observations used the full sample, "
                "so this out-of-sample test is not a pure pre-registered holdout. The thresholds were not "
                "searched, and they were not changed after the holdout was run."
            ),
        },
        "rows": rows,
        "same_fill_commission_drag": same_fill_drag,
        "caveat": (
            "Historical Dukascopy bid/ask simulation. Not the bot's entry rule. No order was sent. "
            "A past result is not a forecast. The $7 commission is a sensitivity, not a GatesFX fee."
        ),
    }
    SUMMARY.parent.mkdir(parents=True, exist_ok=True)
    SUMMARY.write_text(json.dumps(summary, indent=2))
    _plot(times, nwe_curve, pull_curve)
    print(f"wrote {SUMMARY}")


def _pull(times: np.ndarray, bid: np.ndarray, ask: np.ndarray, costs: object, **kwargs: object) -> dict[str, object]:
    return run_pullback_backtest(
        times,
        bid,
        ask,
        costs=costs,  # type: ignore[arg-type]
        starting_balance=BALANCE,
        daily_loss_cap=DAILY,
        entry_not_before=kwargs.get("entry_not_before"),  # type: ignore[arg-type]
        entry_not_after=kwargs.get("entry_not_after"),  # type: ignore[arg-type]
        commission_per_lot_round_turn=float(kwargs.get("commission", 0.0)),  # type: ignore[arg-type]
    )


def _nwe(times: np.ndarray, bid: np.ndarray, ask: np.ndarray, costs: object, **kwargs: object) -> dict[str, object]:
    return run_bidask_backtest(
        times,
        bid,
        ask,
        mode="1h+4h",
        costs=costs,  # type: ignore[arg-type]
        starting_balance=BALANCE,
        daily_loss_cap=DAILY,
        entry_not_before=kwargs.get("entry_not_before"),  # type: ignore[arg-type]
        entry_not_after=kwargs.get("entry_not_after"),  # type: ignore[arg-type]
    )


def _round_turn_drag(result: dict[str, object]) -> float:
    trades = result.get("trade_list")
    if not isinstance(trades, list):
        return 0.0
    return sum(7.0 * float(trade["lots"]) for trade in trades if isinstance(trade, dict))


def _row(label: str, result: dict[str, object]) -> dict[str, object]:
    trades = result.pop("trade_list")
    result.pop("equity_curve", None)
    rows = [trade for trade in trades if isinstance(trade, dict)] if isinstance(trades, list) else []
    pnls = [float(trade["pnl"]) for trade in rows]
    wins = [pnl for pnl in pnls if pnl >= 0.005]
    losses = [pnl for pnl in pnls if pnl <= -0.005]
    gross_win = sum(wins)
    gross_loss = abs(sum(losses))
    net = sum(pnls)
    return {
        "label": label,
        "trades": len(rows),
        "win_rate": (len(wins) / len(rows)) if rows else None,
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


def _plot(times: np.ndarray, nwe: list[float], pull: list[float]) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    figure, axis = plt.subplots(figsize=(11.5, 6.0))
    stamps = [np.datetime64(int(stamp), "s") for stamp in times]
    axis.plot(stamps[: len(nwe)], nwe, label="NWE 1h+4h", linewidth=1.2)
    axis.plot(stamps[: len(pull)], pull, label="Rejection pullback", linewidth=1.2)
    axis.axhline(1400, color="#a33", linewidth=0.8, linestyle="--", label="drawdown cap $1,400")
    axis.axvline(np.datetime64(int(SPLIT.timestamp()), "s"), color="#444444", linewidth=1.0, linestyle=":")
    axis.text(np.datetime64(int(SPLIT.timestamp()), "s"), 0.02, "  OOS starts", transform=axis.get_xaxis_transform(), fontsize=9)
    plotted = nwe + pull + [1400.0]
    low, high = min(plotted), max(plotted)
    pad = max((high - low) * 0.08, 40)
    axis.set_ylim(low - pad, high + pad)
    axis.set_title("XAUUSD $2,000 — rejection pullback vs NWE 1h+4h, orders not sent")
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
