"""Run the locked snapshot rules on the downloaded Dukascopy XAUUSD file.

Refuses to run if the file is missing or marked synthetic. Does not connect
to a broker.
"""

from __future__ import annotations

import argparse
import json
from collections import Counter
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import numpy as np

from ashtar_bot.historical_backtest import dukascopy_assumption, run_bidask_backtest

DATA = Path("data/dukascopy/xauusd_m5_bidask.npz")
META = Path("data/dukascopy/xauusd_m5_bidask.meta.json")


def main() -> None:
    parser = argparse.ArgumentParser(description="Unarmed Dukascopy XAUUSD snapshot backtest")
    parser.add_argument("--balance", default="100", help="Starting cash. Daily cap is 3 percent of this.")
    args = parser.parse_args()
    balance = Decimal(args.balance)
    daily_cap = (balance * Decimal("0.03")).quantize(Decimal("0.01"))
    suffix = "" if balance == Decimal("100") else f"_{balance}"
    summary_path = Path(f"reports/xauusd_dukascopy_backtest{suffix}.json")
    png_path = Path(f"/opt/cursor/artifacts/xauusd_equity_curve{suffix}.png")
    report_png = Path(f"reports/xauusd_equity_curve{suffix}.png")
    if not DATA.exists() or not META.exists():
        raise SystemExit("No Dukascopy file is present. Nothing was simulated.")
    meta = json.loads(META.read_text())
    if meta.get("synthetic_fill") is not False or "dukascopy.com" not in str(meta.get("source")):
        raise SystemExit("Refusing to run: the file is not labeled as real Dukascopy data.")
    if int(meta.get("m5_bars", 0)) < 1000:
        raise SystemExit("Refusing to run: the download does not contain enough real bars.")
    packed = np.load(DATA)
    raw_times = packed["time"]
    raw_bid = packed["bid"]
    raw_ask = packed["ask"]
    if np.any(raw_bid <= 0) or np.any(raw_ask <= 0):
        raise SystemExit("Refusing to run: bid/ask prices failed a sanity check.")
    crossed = int(np.sum(raw_ask[:, 3] < raw_bid[:, 3]))
    if crossed:
        raise SystemExit(f"Refusing to run: {crossed} bars have an ask close below the bid close.")
    times, bid, ask, removed = _tradable(raw_times, raw_bid, raw_ask)
    costs = dukascopy_assumption()
    modes: dict[str, dict[str, object]] = {}
    curves: dict[str, list[float]] = {}
    for mode in ("1h", "1h+4h"):
        result = run_bidask_backtest(
            times,
            bid,
            ask,
            mode=mode,
            costs=costs,
            starting_balance=balance,
            daily_loss_cap=daily_cap,
        )
        curve = result.pop("equity_curve")
        trades = result.pop("trade_list")
        if not isinstance(curve, list) or not isinstance(trades, list):
            raise SystemExit("backtest result was incomplete")
        result.update(_performance(trades, balance))
        modes[mode] = result
        curves[mode] = [float(value) for value in curve]
        print(mode, {key: result[key] for key in ("trades", "win_rate", "net_pnl", "max_drawdown", "skipped_min_lot")})
    spread = ask[:, 3] - bid[:, 3]
    gaps = _gaps_from_times(times)
    gap_kinds = Counter(str(gap.get("kind")) for gap in gaps)
    unexpected = [gap for gap in gaps if gap.get("kind") == "unexpected"]
    summary = {
        "orders_sent": False,
        "broker_connection": False,
        "source": meta.get("source"),
        "instrument": "XAUUSD",
        "requested_start": meta.get("start"),
        "requested_end": meta.get("end"),
        "first_bar": str(np.datetime64(int(times[0]), "s")),
        "last_bar": str(np.datetime64(int(times[-1]), "s")),
        "raw_m5_bars": int(raw_times.shape[0]),
        "bars_used": int(times.shape[0]),
        "removed_weekend_close": removed["weekend_close"],
        "removed_repeated_quote": removed["repeated_quote"],
        "incomplete_m5_buckets_dropped": meta.get("incomplete_m5_buckets_dropped"),
        "download_failures_remaining": len(meta.get("download_errors", [])),
        "gap_kinds": dict(gap_kinds),
        "unexpected_gaps": unexpected[:30],
        "unexpected_gap_count": len(unexpected),
        "spread_usd": {
            "min": round(float(spread.min()), 4),
            "median": round(float(np.median(spread)), 4),
            "max": round(float(spread.max()), 4),
        },
        "flat_m5_bars": int(np.sum((bid[:, 1] == bid[:, 2]) & (ask[:, 1] == ask[:, 2]))),
        "price_range_bid_close": {"min": float(bid[:, 3].min()), "max": float(bid[:, 3].max())},
        "assumptions": costs.label,
        "strategy": {
            "bands": "snapshot NWE h=8 mult=3",
            "buy": "red lower touch, filled at the ask",
            "sell": "teal upper touch, filled at the bid",
            "filters": ["1h HyperTrend", "1h+4h HyperTrend"],
            "position": "one at a time; opposite touch ignored",
            "stop": "2 x ATR(14) of the previous closed mid bar",
            "risk": "1% of equity",
            "targets": "50/40/30/25 percent of assumed margin",
            "start": float(balance),
            "drawdown_cap_fraction": 0.30,
            "drawdown_cap_dollars": float(balance * Decimal("0.30")),
            "daily_cap_dollars": float(daily_cap),
            "same_bar_rule": (
                "If one 5-minute bar contains both the stop and the target, the stop is filled. "
                "That is the conservative choice. A gap through one level at the open is not ambiguous."
            ),
            "min_lot": 0.01,
            "sizing_note": (
                "Under the labeled contract, 0.01 lot loses $1 for each $1 of stop distance. "
                "The order is skipped when 2×ATR(14) would lose more than 1% of equity at that minimum lot."
            ),
        },
        "modes": modes,
        "caveat": (
            "This is a historical simulation on Dukascopy bid/ask candles, not a GatesFX "
            "account and not a forecast. Weekend-close bars and repeated no-trade quotes "
            "were removed and left as gaps, not filled. Same-bar stop and target order "
            "uses the stop when that 5-minute bar contains both the stop and the target. "
            "A past result is not a prediction."
        ),
    }
    summary_path.parent.mkdir(parents=True, exist_ok=True)
    summary_path.write_text(json.dumps(summary, indent=2))
    _plot(times, curves, modes, float(balance), png_path, report_png)
    png_path.parent.mkdir(parents=True, exist_ok=True)
    print(f"wrote {summary_path} and {png_path}")


def _tradable(
    times: np.ndarray, bid: np.ndarray, ask: np.ndarray
) -> tuple[np.ndarray, np.ndarray, np.ndarray, dict[str, int]]:
    """Drop the weekend close and repeated no-trade quotes. Do not invent replacements."""

    session = np.fromiter((_in_gold_session(int(stamp)) for stamp in times), dtype=bool, count=times.shape[0])
    flat = (bid[:, 1] == bid[:, 2]) & (ask[:, 1] == ask[:, 2])
    same = np.zeros(times.shape[0], dtype=bool)
    same[1:] = (bid[1:, 3] == bid[:-1, 3]) & (ask[1:, 3] == ask[:-1, 3])
    repeated = session & flat & same
    keep = session & ~repeated
    return times[keep], bid[keep], ask[keep], {
        "weekend_close": int((~session).sum()),
        "repeated_quote": int(repeated.sum()),
    }


def _in_gold_session(stamp: int) -> bool:
    moment = datetime.fromtimestamp(stamp, tz=UTC)
    weekday = moment.weekday()
    minute = moment.hour * 60 + moment.minute
    if weekday == 5:
        return False
    if weekday == 6 and minute < 22 * 60:
        return False
    if weekday == 4 and minute >= 22 * 60:
        return False
    return True


def _gaps_from_times(times: np.ndarray) -> list[dict[str, object]]:
    gaps: list[dict[str, object]] = []
    for prev, nxt in zip(times.tolist(), times[1:].tolist(), strict=False):
        if int(nxt) - int(prev) == 300:
            continue
        start = datetime.fromtimestamp(int(prev), tz=UTC)
        end = datetime.fromtimestamp(int(nxt), tz=UTC)
        gaps.append(_classify_gap({"from": start.isoformat(), "to": end.isoformat(), "seconds": int(nxt) - int(prev)}))
    return gaps


def _classify_gap(gap: object) -> dict[str, object]:
    if not isinstance(gap, dict):
        return {"kind": "unexpected"}
    start = datetime.fromisoformat(str(gap["from"]))
    end = datetime.fromisoformat(str(gap["to"]))
    seconds = int(gap.get("seconds", (end - start).total_seconds()))
    kind = "unexpected"
    if seconds <= 3 * 3600 and start.hour >= 20:
        kind = "daily_break"
    elif start.weekday() >= 4 and (end - start) <= timedelta(days=3) and end.weekday() in {0, 6}:
        kind = "weekend"
    return {"from": gap["from"], "to": gap["to"], "seconds": seconds, "kind": kind}


def _performance(trades: list[object], balance: Decimal) -> dict[str, object]:
    rows = [trade for trade in trades if isinstance(trade, dict)]
    pnls = [float(trade["pnl"]) for trade in rows]
    wins = [pnl for pnl in pnls if pnl >= 0.005]
    losses = [pnl for pnl in pnls if pnl <= -0.005]
    breakeven = len(pnls) - len(wins) - len(losses)
    gross_win = sum(wins)
    gross_loss = abs(sum(losses))
    start = float(balance)
    net = sum(pnls)

    def count_reason(names: set[str]) -> int:
        return sum(1 for trade in rows if str(trade["reason"]) in names)

    ambiguous = [trade for trade in rows if trade.get("ambiguous_path")]
    schedule: dict[str, dict[str, object]] = {}
    for label, rate in (("50%", 0.50), ("40%", 0.40), ("30%", 0.30), ("25%", 0.25)):
        group = [trade for trade in rows if abs(float(trade["target_rate"]) - rate) < 1e-9]
        group_pnl = [float(trade["pnl"]) for trade in group]
        schedule[label] = {
            "trades": len(group),
            "net_pnl": round(sum(group_pnl), 2),
            "target_exits": sum(1 for trade in group if str(trade["reason"]) in {"target", "target_gap"}),
            "stop_exits": sum(1 for trade in group if str(trade["reason"]) in {"stop", "stop_gap"}),
            "other_exits": sum(
                1 for trade in group if str(trade["reason"]) not in {"target", "target_gap", "stop", "stop_gap"}
            ),
        }
    return {
        "exit_reasons": dict(Counter(str(trade["reason"]) for trade in rows)),
        "ambiguous_exit_bars": len(ambiguous),
        "ambiguous_resolved_stop_first": sum(1 for trade in ambiguous if trade.get("resolution") == "stop_first_same_bar"),
        "ambiguous_path_would_have_been_target": sum(
            1 for trade in ambiguous if trade.get("path_kind_before_rule") == "target"
        ),
        "breakeven": breakeven,
        "wins": len(wins),
        "losses": len(losses),
        "win_rate": (len(wins) / len(rows)) if rows else None,
        "net_pnl": net,
        "return_pct": (net / start * 100.0) if start else None,
        "profit_factor": (gross_win / gross_loss) if gross_loss else None,
        "average_win": (gross_win / len(wins)) if wins else None,
        "average_loss": (sum(losses) / len(losses)) if losses else None,
        "target_exits": count_reason({"target", "target_gap"}),
        "stop_exits": count_reason({"stop", "stop_gap"}),
        "target_schedule": schedule,
    }


def _plot(
    times: np.ndarray,
    curves: dict[str, list[float]],
    modes: dict[str, dict[str, object]],
    start: float,
    png_path: Path,
    report_png: Path,
) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    figure, axis = plt.subplots(figsize=(11, 5.2))
    stamps = [np.datetime64(int(stamp), "s") for stamp in times]
    notes: list[str] = []
    plotted: list[float] = [start]
    for mode, curve in curves.items():
        result = modes[mode]
        axis.plot(stamps[: len(curve)], curve, label=mode, linewidth=1.2)
        plotted.extend(curve)
        net = float(result["net_pnl"])
        ret = result.get("return_pct")
        ret_text = f"{float(ret):.1f}%" if isinstance(ret, (int, float)) else "n/a"
        notes.append(f"{mode}: {result['trades']} trades, net ${net:.2f} ({ret_text})")
    cutoff = start * 0.70
    axis.axhline(cutoff, color="#a33", linewidth=0.8, linestyle="--", label="30% drawdown cap")
    low = min(min(plotted), cutoff)
    high = max(plotted)
    pad = max((high - low) * 0.12, start * 0.02)
    axis.set_ylim(low - pad, high + pad)
    axis.set_title(f"XAUUSD snapshot backtest — Dukascopy bid/ask, ${start:,.0f} start, orders not sent")
    axis.set_ylabel("Equity, USD")
    axis.legend(loc="best")
    axis.text(
        0.02,
        0.04,
        "\n".join(notes),
        transform=axis.transAxes,
        fontsize=9,
        va="bottom",
        bbox={"facecolor": "white", "edgecolor": "none", "alpha": 0.9},
    )
    figure.tight_layout()
    png_path.parent.mkdir(parents=True, exist_ok=True)
    figure.savefig(png_path, dpi=140)
    figure.savefig(report_png, dpi=140)


if __name__ == "__main__":
    main()
