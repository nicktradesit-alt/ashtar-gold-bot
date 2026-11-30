"""Backtest the strategy on Nasdaq 100 (Task P11). Research only: no broker, no orders.

    .venv/bin/python scripts/download_dukascopy_symbol.py      # once, about 15 minutes
    .venv/bin/python scripts/run_nas100_backtest.py            # writes reports/nas100_backtest.md and .json

Runs two rule sets on the same data, each on the full year and on each half:
the engine's current default (the gold rule as refined by Tasks R2/R3) and the
README's original locked rule. Contract numbers are labelled research assumptions
(see --units-per-lot etc.). If the gold file is present, monthly returns are
correlated with gold's to see whether Nasdaq would diversify.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from ashtar_bot.historical_backtest import (  # noqa: E402
    LEGACY_SNAPSHOT_OPTIONS,
    dukascopy_assumption,
    run_bidask_backtest,
)
from ashtar_bot.market_research import correlation, nas100_assumption, summarize, verdict  # noqa: E402
from ashtar_bot.timeframes import aggregate_bidask  # noqa: E402

DATA = Path("data/dukascopy/nas100_m5_bidask.npz")
GOLD = Path("data/dukascopy/xauusd_m5_bidask.npz")
RULES = {
    "current_default": {},
    "readme_locked_rule": dict(LEGACY_SNAPSHOT_OPTIONS),
}


def clean(times: np.ndarray, bid: np.ndarray, ask: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Drop weekend bars and repeated no-trade quotes (session closed). Never fill."""

    moments = [datetime.fromtimestamp(int(t), tz=UTC) for t in times]
    weekend = np.array(
        [m.weekday() == 5 or (m.weekday() == 6 and m.hour < 22) or (m.weekday() == 4 and m.hour >= 22) for m in moments]
    )
    flat = (bid[:, 1] == bid[:, 2]) & (ask[:, 1] == ask[:, 2])
    same = np.zeros(times.shape[0], dtype=bool)
    same[1:] = (bid[1:, 3] == bid[:-1, 3]) & (ask[1:, 3] == ask[:-1, 3])
    keep = ~weekend & ~(flat & same)
    return times[keep], bid[keep], ask[keep]


def run(times: np.ndarray, bid: np.ndarray, ask: np.ndarray, rule: dict[str, object], costs: object,
        start: Decimal, not_before: datetime | None = None, not_after: datetime | None = None,
        units: float = 1.0) -> dict[str, object]:
    options = dict(rule)
    risk = options.pop("risk_fraction", None)
    kwargs: dict[str, object] = {"risk_fraction": risk} if risk is not None else {}
    result = run_bidask_backtest(
        times, bid, ask, costs=costs, starting_balance=start, bar_minutes=15,  # type: ignore[arg-type]
        entry_not_before=not_before, entry_not_after=not_after, **kwargs, **options,  # type: ignore[arg-type]
    )
    return summarize(result, float(start), units)


def gold_monthly(start: Decimal) -> dict[str, float] | None:
    if not GOLD.exists():
        return None
    packed = np.load(GOLD)
    t, b, a = clean(packed["time"], packed["bid"], packed["ask"])
    t15, b15, a15, _ = aggregate_bidask(t, b, a, "15m")
    summary = run(t15, b15, a15, {}, dukascopy_assumption(), start, units=100.0)
    rows = summary["months"]
    assert isinstance(rows, list)
    return {str(row["month"]): float(row["pct"]) for row in rows if row["pct"] is not None}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--balance", default="2000")
    parser.add_argument("--units-per-lot", type=float, default=1.0, help="$ per index point per 1.0 lot (assumption)")
    parser.add_argument("--min-lot", type=float, default=0.1)
    parser.add_argument("--lot-step", type=float, default=0.1)
    parser.add_argument("--leverage", type=float, default=20.0)
    parser.add_argument("--commission", type=float, default=0.0, help="$ per side per lot (assumption)")
    parser.add_argument("--data", default=str(DATA))
    parser.add_argument("--out", default="reports/nas100_backtest")
    parser.add_argument("--allow-synthetic", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    data = Path(args.data)
    meta_path = data.with_name(data.name.replace(".npz", ".meta.json"))
    if not data.exists() or not meta_path.exists():
        raise SystemExit(f"{data} is missing. Run scripts/download_dukascopy_symbol.py first. Nothing was simulated.")
    meta = json.loads(meta_path.read_text())
    if meta.get("synthetic_fill") is not False and not args.allow_synthetic:
        raise SystemExit("Refusing to run: the data file is not labelled as a real, unfilled feed.")
    start = Decimal(args.balance)
    spec = nas100_assumption(
        units_per_lot=args.units_per_lot, min_lot=args.min_lot, lot_step=args.lot_step,
        leverage=args.leverage, commission_per_side_per_lot=args.commission,
    )
    costs = spec.to_costs()
    packed = np.load(data)
    times, bid, ask = clean(packed["time"], packed["bid"], packed["ask"])
    t15, b15, a15, _ = aggregate_bidask(times, bid, ask, "15m")
    first = datetime.fromtimestamp(int(times[0]), tz=UTC)
    last = datetime.fromtimestamp(int(times[-1]), tz=UTC)
    middle = first + (last - first) / 2
    gold = gold_monthly(start)
    results: dict[str, object] = {}
    for name, rule in RULES.items():
        full = run(t15, b15, a15, rule, costs, start, units=args.units_per_lot)
        early = run(t15, b15, a15, rule, costs, start, not_after=middle, units=args.units_per_lot)
        late = run(t15, b15, a15, rule, costs, start, not_before=middle, units=args.units_per_lot)
        nas_months = {str(r["month"]): float(r["pct"]) for r in full["months"] if r["pct"] is not None}  # type: ignore[union-attr]
        corr = None if gold is None else correlation(nas_months, gold)
        results[name] = {
            "full_year": full, "first_half": early, "second_half": late,
            "monthly_correlation_with_gold": corr, "verdict": verdict(full, late, corr),
        }
        print(name, {k: full[k] for k in ("trades", "net_pnl", "win_rate", "avg_r", "max_drawdown")},
              "second half avg R", late["avg_r"], "corr", corr)
    report = {
        "orders_sent": False,
        "broker_connection": False,
        "instrument": meta.get("instrument"),
        "source": meta.get("source"),
        "price_scale": meta.get("price_scale"),
        "first_bar": first.isoformat(),
        "last_bar": last.isoformat(),
        "split": middle.isoformat(),
        "bars_used_m5": int(times.shape[0]),
        "spread_median": round(float(np.median(ask[:, 3] - bid[:, 3])), 3),
        "starting_balance": float(start),
        "assumptions": spec.label,
        "results": results,
        "caveat": "Historical simulation on Dukascopy bid/ask candles, not a broker account and not a forecast.",
    }
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.with_suffix(".json").write_text(json.dumps(report, indent=2))
    out.with_suffix(".md").write_text(markdown(report))
    print(f"wrote {out.with_suffix('.md')} and {out.with_suffix('.json')}")


def markdown(report: dict[str, object]) -> str:
    lines = [
        "# Nasdaq 100 backtest (research only)",
        "",
        f"Data: {report['instrument']} M5 bid/ask, {report['first_bar'][:10]} to {report['last_bar'][:10]}, "  # type: ignore[index]
        f"{report['bars_used_m5']} bars, median spread {report['spread_median']} points. "
        f"Start ${report['starting_balance']:,.0f}.",
        "",
        f"Assumptions: {report['assumptions']}",
        "",
        "Each period is a separate run from the same starting balance; a run stops early if it hits the drawdown halt.",
        "",
        "| Rule | Period | Trades | Net P/L | Win % | Avg R | Profit factor | Max DD $ | Halted | Months profitable |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    results = report["results"]
    assert isinstance(results, dict)
    for name, block in results.items():
        for period in ("full_year", "first_half", "second_half"):
            s = block[period]
            stats = s["month_stats"]
            lines.append(
                f"| {name} | {period.replace('_', ' ')} | {s['trades']} | ${s['net_pnl']:,.2f} | {s['win_rate']} | "
                f"{s['avg_r']} | {s['profit_factor']} | {s['max_drawdown']} | {'yes' if s['halted'] else 'no'} | "
                f"{stats.get('pct_profitable', '-')}% |"
            )
    lines += ["", "## Verdict (Task P11 rule plus a positive second half)", ""]
    for name, block in results.items():
        v = block["verdict"]
        lines.append(f"- **{name}: {'passes' if v['passes'] else 'does not pass'}** "
                     f"({', '.join(f'{k}={val}' for k, val in v['checks'].items())}); "
                     f"monthly correlation with gold: {block['monthly_correlation_with_gold']}")
    lines += ["", str(report["caveat"]), "Passing here means shadow mode next, not live trading."]
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    main()
