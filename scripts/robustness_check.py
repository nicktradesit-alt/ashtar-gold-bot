"""Stress-test the leading bots before anyone trusts them. Backtest only.

    .venv/bin/python scripts/robustness_check.py default_1h4h "default_1h4h~near_touch_atr=0.2~mode=1h"

For each named bot (and its close neighbours) it reports:
- seven different start dates, one month apart (does it only work from one lucky start?)
- higher trading costs ($7, $10 and $14 per lot round trip)
- the share of months that made money
- neighbours: the same bot with one setting nudged up and down (a real edge shouldn't fall off a cliff)

Writes reports/bot_zoo/robustness.md and .json.
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import sys
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from run_bot_zoo import M1, M5, load_market  # noqa: E402

from ashtar_bot.bot_zoo import Bot, Market, all_bots, run_bot  # noqa: E402
from ashtar_bot.market_research import summarize  # noqa: E402

NUDGES = {
    "near_touch_atr": (-0.05, 0.05),
    "target_scale": (-0.1, 0.1),
    "band_mult": (-0.25, 0.25),
    "atr_multiple": (-0.25, 0.25),
}


def run_from(bot: Bot, market: Market, start: datetime | None) -> dict[str, object]:
    options = dict(bot.options)
    if start is not None:
        options["entry_not_before"] = start
    result = run_bot(replace(bot, options=options), market)
    summary = summarize(result, float(market.start_balance), market.units_per_lot)
    dd = result.get("max_drawdown_pct_of_peak")
    summary["max_drawdown_pct"] = round(float(str(dd)) * 100, 2) if dd is not None else None
    summary["halted"] = bool(result.get("halted"))
    return summary


def neighbours(bot: Bot) -> list[Bot]:
    out = []
    for key, (down, up) in NUDGES.items():
        base = bot.options.get(key)
        if base is None and key == "target_scale":
            base = 1.0
        if base is None:
            continue
        for delta in (down, up):
            value = round(float(str(base)) + delta, 3)
            if value > 0:
                out.append(replace(bot, name=f"{bot.name} [{key}={value}]", options={**bot.options, key: value}))
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("bots", nargs="+")
    parser.add_argument("--out", default="reports/bot_zoo")
    args = parser.parse_args()
    by_name = {bot.name: bot for bot in all_bots(Path(args.out) / "discovered.json")}
    missing = [name for name in args.bots if name not in by_name]
    if missing:
        raise SystemExit(f"unknown bots: {missing}")
    base = load_market(M5, M1, 3.5, Decimal("2000"))
    first = datetime.fromtimestamp(int(base.m5[0][0]), tz=UTC)
    starts = [None] + [first + timedelta(days=30 * k) for k in range(1, 7)]
    report: dict[str, object] = {"orders_sent": False, "bots": {}}
    for name in args.bots:
        bot = by_name[name]
        if bot.engine != "nwe":
            continue
        starts_rows = []
        for start in starts:
            s = run_from(bot, base, start)
            starts_rows.append({"start": "data start" if start is None else start.date().isoformat(),
                                "trades": s["trades"], "net": s["net_pnl"], "dd_pct": s["max_drawdown_pct"],
                                "halted": s["halted"]})
        costs = []
        for per_side in (3.5, 5.0, 7.0):
            priced = dataclasses.replace(base.costs, commission_per_side_per_lot=per_side)
            market = dataclasses.replace(base, costs=priced)
            s = run_from(bot, market, None)
            costs.append({"round_trip": per_side * 2, "net": s["net_pnl"], "dd_pct": s["max_drawdown_pct"]})
        full = run_from(bot, base, None)
        nearby = []
        for other in neighbours(bot):
            s = run_from(other, base, None)
            nearby.append({"bot": other.name, "net": s["net_pnl"], "dd_pct": s["max_drawdown_pct"],
                           "trades": s["trades"]})
        nets = [float(str(r["net"])) for r in starts_rows]
        report["bots"][name] = {  # type: ignore[index]
            "full": {k: full[k] for k in ("trades", "net_pnl", "win_rate", "avg_r", "profit_factor",
                                          "max_drawdown_pct", "month_stats")},
            "starts": starts_rows,
            "starts_profitable": sum(n > 0 for n in nets),
            "starts_median_net": sorted(nets)[len(nets) // 2],
            "costs": costs,
            "neighbours": nearby,
            "neighbours_profitable": sum(float(str(r["net"])) > 0 for r in nearby),
        }
        good_nearby = sum(float(str(r["net"])) > 0 for r in nearby)
        print(name, "starts profitable", sum(n > 0 for n in nets), "/", len(nets),
              "median", sorted(nets)[len(nets) // 2], "neighbours profitable", good_nearby, "/", len(nearby),
              flush=True)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "robustness.json").write_text(json.dumps(report, indent=1, default=str))
    (out / "robustness.md").write_text(markdown(report))
    print(f"wrote {out / 'robustness.md'}")


def markdown(report: dict[str, object]) -> str:
    lines = ["# Robustness check (backtest only)", "",
             "Gold M5 bid/ask, one year, $2,000 start, $7 per lot round trip unless stated. "
             "Start dates are 30 days apart; each run keeps the earlier data for indicator warm-up.", ""]
    bots = report["bots"]
    assert isinstance(bots, dict)
    for name, block in bots.items():
        full = block["full"]
        ms = full["month_stats"]
        lines += [f"## {name}", "",
                  f"Full year: {full['trades']} trades, net ${full['net_pnl']}, win rate {full['win_rate']}%, "
                  f"avg R {full['avg_r']}, profit factor {full['profit_factor']}, "
                  f"max drawdown {full['max_drawdown_pct']}%, "
                  f"{ms.get('pct_profitable')}% of months profitable (worst month {ms.get('worst_pct')}%).", "",
                  f"**Start dates:** profitable from {block['starts_profitable']} of {len(block['starts'])} starts, "
                  f"median ${block['starts_median_net']}.", "",
                  "| Start | Trades | Net $ | Max DD % | Halted |", "|---|---|---|---|---|"]
        lines += [f"| {r['start']} | {r['trades']} | {r['net']} | {r['dd_pct']} | {'yes' if r['halted'] else 'no'} |"
                  for r in block["starts"]]
        lines += ["", "**Costs:** " + ", ".join(f"${c['round_trip']:g}/lot: ${c['net']} (DD {c['dd_pct']}%)"
                                                for c in block["costs"]), "",
                  f"**Neighbours** ({block['neighbours_profitable']} of {len(block['neighbours'])} profitable):", "",
                  "| Variant | Trades | Net $ | Max DD % |", "|---|---|---|---|"]
        lines += [f"| {r['bot']} | {r['trades']} | {r['net']} | {r['dd_pct']} |" for r in block["neighbours"]]
        lines.append("")
    lines.append("One year of history only. Passing these checks makes a bot worth shadow-testing, not proven.")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    main()
