"""Backtest every bot in the zoo on the same year of gold data and rank them.

    .venv/bin/python scripts/download_dukascopy_xauusd.py     # M5 bid/ask (needed)
    .venv/bin/python scripts/download_dukascopy_m1.py         # M1 bid/ask (needed for the 1-minute scalpers)
    .venv/bin/python scripts/run_bot_zoo.py                   # all bots
    .venv/bin/python scripts/run_bot_zoo.py --only hft        # names containing "hft"
    .venv/bin/python scripts/run_bot_zoo.py --commission 3.5  # $ per side per lot cost stress

Writes reports/bot_zoo/leaderboard.md and .json, one JSON per bot in reports/bot_zoo/runs/, and the
missed-trade analysis for the main bots. Nothing is deleted: earlier runs are kept under a dated name.
Backtest only. No broker, no orders. A past result is not a forecast.
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import sys
import time
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from ashtar_bot.bot_zoo import Market, all_bots, missed_trade_report, rank, run_bot, score  # noqa: E402
from ashtar_bot.historical_backtest import dukascopy_assumption, hypothetical_trade  # noqa: E402
from ashtar_bot.market_research import clean_session  # noqa: E402
from ashtar_bot.timeframes import aggregate_bidask  # noqa: E402

M5 = Path("data/dukascopy/xauusd_m5_bidask.npz")
M1 = Path("data/dukascopy/xauusd_m1_bidask.npz")
OUT = Path("reports/bot_zoo")
MISSED_FOR = ("default_1h4h", "readme_locked_1h4h", "default_1h")


def load_market(m5_path: Path, m1_path: Path | None, commission: float, balance: Decimal) -> Market:
    packed = np.load(m5_path)
    times, bid, ask = clean_session(packed["time"], packed["bid"], packed["ask"])
    t15, b15, a15, _ = aggregate_bidask(times, bid, ask, "15m")
    m1 = None
    if m1_path is not None and m1_path.exists():
        one = np.load(m1_path)
        m1 = clean_session(one["time"], one["bid"], one["ask"])
    costs = dataclasses.replace(dukascopy_assumption(), commission_per_side_per_lot=commission)
    return Market(m5=(times, bid, ask), m15=(t15, b15, a15), m1=m1, costs=costs, start_balance=balance)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--only", default=None, help="run bots whose name contains this text")
    parser.add_argument("--commission", type=float, default=0.0, help="$ per side per lot (stress test)")
    parser.add_argument("--balance", default="2000")
    parser.add_argument("--m5", default=str(M5))
    parser.add_argument("--m1", default=str(M1))
    parser.add_argument("--out", default=str(OUT))
    parser.add_argument("--no-missed", action="store_true", help="skip the missed-trade analysis (faster)")
    args = parser.parse_args()
    if not Path(args.m5).exists():
        raise SystemExit(f"{args.m5} is missing. Run scripts/download_dukascopy_xauusd.py first. Nothing was run.")
    market = load_market(Path(args.m5), Path(args.m1), args.commission, Decimal(args.balance))
    times = market.m5[0]
    first = datetime.fromtimestamp(int(times[0]), tz=UTC)
    last = datetime.fromtimestamp(int(times[-1]), tz=UTC)
    split = first + (last - first) / 2
    out = Path(args.out)
    (out / "runs").mkdir(parents=True, exist_ok=True)
    bots = [bot for bot in all_bots(out / "discovered.json") if args.only is None or args.only in bot.name]
    rows = []
    missed: dict[str, object] = {}
    for bot in bots:
        began = time.time()
        wants_missed = bot.engine == "nwe" and bot.name in MISSED_FOR and not args.no_missed
        result = run_bot(bot, market, record_missed=wants_missed)
        row = score(bot, result, market, split)
        row["seconds"] = round(time.time() - began, 1)
        rows.append(row)
        (out / "runs" / f"{bot.name}.json").write_text(json.dumps(
            {**row, "trades_list": result.get("trade_list"), "skipped": result.get("skipped")}, default=str, indent=1
        ))
        if wants_missed:
            def play(setup: dict[str, object], m15: tuple = market.m15) -> dict[str, object] | None:
                return hypothetical_trade(setup, *m15, market.costs)

            missed[bot.name] = missed_trade_report(result, play)
        full = row["full"]
        print(f"{bot.name:28s} trades {full['trades']:>4} net {full['net_pnl']:>10} DD% {row['max_drawdown_pct']:>6} "
              f"H1 {row['first_half']['net_pnl']:>9} H2 {row['second_half']['net_pnl']:>9} "
              f"{'eligible' if row['eligible'] else ''} ({row['seconds']}s)", flush=True)
    ranked = rank(rows)
    report = {
        "orders_sent": False,
        "data": {"first_bar": first.isoformat(), "last_bar": last.isoformat(), "split": split.isoformat(),
                 "m1_available": market.m1 is not None},
        "costs": market.costs.label, "commission_per_side_per_lot": args.commission,
        "start_balance": args.balance,
        "ranking": ranked, "missed_trades": missed,
    }
    stamp = datetime.now(UTC).strftime("%Y%m%d-%H%M")
    for name in ("leaderboard", f"leaderboard-{stamp}"):
        (out / f"{name}.json").write_text(json.dumps(report, default=str, indent=1))
        (out / f"{name}.md").write_text(markdown(report))
    print(f"wrote {out / 'leaderboard.md'}")


def markdown(report: dict[str, object]) -> str:
    data = report["data"]
    assert isinstance(data, dict)
    lines = [
        "# Bot zoo leaderboard (backtest only)",
        "",
        f"Gold M5{' and M1' if data['m1_available'] else ''} bid/ask, {data['first_bar'][:10]} to "
        f"{data['last_bar'][:10]}. Halves split at {data['split'][:10]}. Start ${report['start_balance']}, "
        f"commission ${report['commission_per_side_per_lot']} per side per lot.",
        "",
        "**Eligible** = 50+ trades, profitable in both halves, max drawdown 27% or less, never halted, and no "
        "peeking at the future (bots marked *future data* skip trades whose entry bar later hits the stop, "
        "which a live bot can't know; they are kept for comparison but never ranked eligible). "
        "Ranked by return per unit of drawdown. With this many bots tried on one year, the top of the table "
        "is partly luck; treat it as a shortlist for shadow mode, not a verdict.",
        "",
        "| # | Bot | Engine | Trades | Net $ | Net % | Win % | Avg R | PF | Max DD % | H1 $ | H2 $ | Eligible |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    ranking = report["ranking"]
    assert isinstance(ranking, list)
    for i, row in enumerate(ranking, 1):
        full = row["full"]
        if row.get("skipped"):
            lines.append(f"| {i} | {row['bot']} | {row['engine']} | skipped: {row['skipped']} |||||||||| |")
            continue
        lines.append(
            f"| {i} | {row['bot']} | {row['engine']} | {full['trades']} | {full['net_pnl']} | {full['net_pct']} | "
            f"{full['win_rate']} | {full['avg_r']} | {full['profit_factor']} | {row['max_drawdown_pct']} | "
            f"{row['first_half']['net_pnl']} | {row['second_half']['net_pnl']} | "
            f"{'yes' if row['eligible'] else ('no (future data)' if row.get('uses_future_data') else 'no')} |"
        )
    missed = report["missed_trades"]
    if isinstance(missed, dict) and missed:
        lines += ["", "## Why trades are missed", "",
                  "Setups each bot saw but did not take, grouped by reason. \"If taken\" plays each one alone "
                  "with the engine's own sizing, stop and target, so it ignores the one-position limit and "
                  "overstates what could have been gained.", ""]
        for bot, block in missed.items():
            lines += [f"### {bot} ({block['missed_total']} missed)", "",
                      "| Reason | Count | Playable | Wins | P/L if taken |", "|---|---|---|---|---|"]
            for reason, stats in sorted(block["by_reason"].items(), key=lambda kv: -kv[1]["pnl"]):
                lines.append(f"| {reason} | {stats['count']} | {stats['played']} | {stats['wins']} | {stats['pnl']} |")
            lines.append("")
    lines += ["", "Historical simulation on Dukascopy candles with labelled contract assumptions "
              f"({report['costs']}). Not a broker account and not a forecast."]
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    main()
