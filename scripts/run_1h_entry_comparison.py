"""1-hour band entries on real Dukascopy hours, plus the prior year.

A complete hour is twelve contiguous 5-minute bars. Missing groups are dropped.
Each named window starts a fresh $2,000 book. The combined run is one book.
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
SUMMARY = Path("reports/xauusd_1h_entry_backtest.json")
PNG = Path("/opt/cursor/artifacts/xauusd_1h_entry_2y_equity.png")
REPORT_PNG = Path("reports/xauusd_1h_entry_2y_equity.png")
BALANCE = Decimal("2000")
DAILY = Decimal("60")
THREE_MONTH = datetime(2026, 8, 9, tzinfo=UTC)
YEAR_START = datetime(2025, 11, 9, tzinfo=UTC)


def main() -> None:
    if not PRIOR.exists() or not PRIOR_META.exists():
        raise SystemExit("The prior-year Dukascopy file is not present. Nothing was simulated.")
    recent_meta = json.loads(RECENT_META.read_text())
    prior_meta = json.loads(PRIOR_META.read_text())
    for meta in (recent_meta, prior_meta):
        if meta.get("synthetic_fill") is not False or "dukascopy.com" not in str(meta.get("source")):
            raise SystemExit("Refusing to run: a file is not labeled as real Dukascopy data.")
    loader = _load_runner()
    recent = _session(np.load(RECENT), loader)
    prior = _session(np.load(PRIOR), loader)
    both = _concat(prior, recent)
    costs = dukascopy_assumption()
    charged = replace(costs, commission_per_side_per_lot=3.5)
    jobs = [
        ("1h-A 3 months", recent, "4h", costs, THREE_MONTH, None),
        ("1h-B 3 months", recent, "none", costs, THREE_MONTH, None),
        ("5m 3 months", recent, "1h+4h", costs, THREE_MONTH, None),
        ("1h-A year", recent, "4h", costs, None, None),
        ("1h-B year", recent, "none", costs, None, None),
        ("5m year", recent, "1h+4h", costs, None, None),
        ("1h-A prior year", prior, "4h", costs, None, None),
        ("1h-B prior year", prior, "none", costs, None, None),
        ("5m prior year", prior, "1h+4h", costs, None, None),
        ("1h-A 2 years", both, "4h", costs, None, None),
        ("1h-B 2 years", both, "none", costs, None, None),
        ("5m 2 years", both, "1h+4h", costs, None, None),
        ("1h-A 2 years $7/lot", both, "4h", charged, None, None),
        ("1h-B 2 years $7/lot", both, "none", charged, None, None),
        ("5m 2 years $7/lot", both, "1h+4h", charged, None, None),
    ]
    rows = []
    curves: dict[str, list[float]] = {}
    stamps: dict[str, np.ndarray] = {}
    for label, pack, mode, cost, start, end in jobs:
        times, bid, ask, minutes = _bars(pack, label)
        result = run_bidask_backtest(
            times,
            bid,
            ask,
            mode=mode,
            costs=cost,
            starting_balance=BALANCE,
            daily_loss_cap=DAILY,
            entry_not_before=start,
            entry_not_after=end,
            bar_minutes=minutes,
        )
        if label in {"1h-A 2 years", "1h-B 2 years", "5m 2 years"}:
            curves[label] = [float(value) for value in result["equity_curve"]]  # type: ignore[index]
            stamps[label] = times
        rows.append(_row(label, result))
        print(label, {k: rows[-1][k] for k in ("trades", "win_rate", "net_pnl", "max_drawdown", "profit_factor", "skipped_min_lot")})
    summary = {
        "orders_sent": False,
        "broker_connection": False,
        "default_unchanged": "15m entry with 1h+4h bias",
        "entry": "1-hour snapshot NWE h=8 mult=3 touch. A complete hour is 12 contiguous 5-minute bars.",
        "variant_a": "closed 4h HyperTrend must agree",
        "variant_b": "no higher-timeframe bias",
        "windows": {
            "three_months": "2026-08-09 to 2026-11-08, fresh $2,000, earlier bars warm the indicators only",
            "year": "2025-11-09 to 2026-11-08",
            "prior_year": "2024-11-09 to 2025-11-08",
            "two_years": "2024-11-09 to 2026-11-08, one continuous book",
        },
        "prior_year": {
            "m5_bars": prior_meta.get("m5_bars"),
            "incomplete_m5_buckets_dropped": prior_meta.get("incomplete_m5_buckets_dropped"),
            "download_errors": len(prior_meta.get("download_errors", [])),
            "unexpected_gap_count": prior_meta.get("unexpected_gap_count"),
            "unexpected_gaps": prior_meta.get("unexpected_gaps", [])[:40],
        },
        "known_recent_gap": "2026-08-20 to 2026-09-10 was already a download hole in the later year",
        "rows": rows,
        "caveat": "Real Dukascopy bid/ask. Incomplete hours were dropped, not filled. The $7 fee is not a GatesFX commission. Not a forecast. No order was sent.",
    }
    SUMMARY.parent.mkdir(parents=True, exist_ok=True)
    SUMMARY.write_text(json.dumps(summary, indent=2))
    _plot(stamps, curves)
    print(f"wrote {SUMMARY}")


def _session(packed: np.lib.npyio.NpzFile, loader: object) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    times, bid, ask, _removed = loader._tradable(packed["time"], packed["bid"], packed["ask"])  # type: ignore[attr-defined]
    return times, bid, ask


def _concat(
    prior: tuple[np.ndarray, np.ndarray, np.ndarray],
    recent: tuple[np.ndarray, np.ndarray, np.ndarray],
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    times = np.concatenate([prior[0], recent[0]])
    order = np.argsort(times, kind="mergesort")
    times = times[order]
    bid = np.concatenate([prior[1], recent[1]])[order]
    ask = np.concatenate([prior[2], recent[2]])[order]
    keep = np.ones(times.shape[0], dtype=bool)
    keep[1:] = times[1:] != times[:-1]
    return times[keep], bid[keep], ask[keep]


def _bars(
    pack: tuple[np.ndarray, np.ndarray, np.ndarray], label: str
) -> tuple[np.ndarray, np.ndarray, np.ndarray, int]:
    times, bid, ask = pack
    if label.startswith("5m"):
        return times, bid, ask, 5
    hour_t, hour_b, hour_a, _dropped = aggregate_bidask(times, bid, ask, "1h")
    return hour_t, hour_b, hour_a, 60


def _row(label: str, result: dict[str, object]) -> dict[str, object]:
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
        "halted": result["halted"],
        "orders_sent": False,
    }


def _plot(stamps: dict[str, np.ndarray], curves: dict[str, list[float]]) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    figure, axis = plt.subplots(figsize=(11.5, 6.0))
    names = {"1h-A 2 years": "1h + 4h bias", "1h-B 2 years": "1h, no bias", "5m 2 years": "5m 1h+4h"}
    for label, title in names.items():
        curve = curves[label]
        clock = stamps[label]
        axis.plot([np.datetime64(int(s), "s") for s in clock[: len(curve)]], curve, label=title, linewidth=1.2)
    axis.axvline(np.datetime64(int(YEAR_START.timestamp()), "s"), color="#444444", linewidth=1.0, linestyle=":")
    axis.axhline(1400, color="#a33", linewidth=0.8, linestyle="--", label="drawdown cap $1,400")
    axis.set_title("XAUUSD $2,000 — two Dukascopy years, orders not sent")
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
