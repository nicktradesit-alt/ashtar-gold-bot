"""Keep refining: try small changes to the best bots and keep the ones that hold up out of sample.

    .venv/bin/python scripts/run_bot_zoo.py          # first, to have a leaderboard
    .venv/bin/python scripts/refine_bots.py --rounds 3

Each round takes the top bots of each engine, builds neighbours (one setting changed at a time),
picks the best neighbours on the FIRST half only, then keeps a neighbour only if it also beats its
parent on the SECOND half, has both halves profitable and drawdown <= 27%. Kept bots are appended to
reports/bot_zoo/discovered.json under new names; nothing is overwritten or deleted. The next
run_bot_zoo.py includes them. A log of every round is appended to reports/bot_zoo/refine_log.md.
Backtest only.
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import replace
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from run_bot_zoo import M1, M5, load_market  # noqa: E402

from ashtar_bot.bot_zoo import Bot, add_discovered, all_bots, run_bot, score, signature  # noqa: E402


def neighbours(bot: Bot) -> list[Bot]:
    o = dict(bot.options)
    out: list[tuple[str, dict[str, object]]] = []

    def vary(key: str, values: list[object]) -> None:
        for value in values:
            if o.get(key) != value:
                out.append((f"{key}={value}", {**o, key: value}))

    if bot.engine == "nwe":
        near = float(str(o.get("near_touch_atr", 0.15)))
        mult = float(str(o.get("band_mult", 2.5)))
        atr = float(str(o.get("atr_multiple", 2.0)))
        vary("near_touch_atr", [round(near + d, 2) for d in (-0.1, -0.05, 0.05, 0.1) if near + d >= 0])
        vary("band_mult", [round(mult + d, 2) for d in (-0.5, -0.25, 0.25, 0.5) if mult + d >= 1.0])
        vary("atr_multiple", [round(atr + d, 2) for d in (-0.5, 0.5, 1.0) if atr + d >= 1.0])
        vary("breakeven_at", [0.0, 0.4, 0.6])
        vary("counter_trend", ["skip", "half"])
        vary("mode", ["1h", "1h+4h", "1h+2h"])
        vary("target_scale", [0.8, 1.2])
    elif bot.engine == "nick_hft":
        rr = float(str(o.get("reward_risk", 1.5)))
        stop = float(str(o.get("stop_atr", 1.5)))
        vary("reward_risk", [round(rr + d, 2) for d in (-0.5, -0.25, 0.25, 0.5) if rr + d >= 0.5])
        vary("stop_atr", [round(stop + d, 2) for d in (-0.5, 0.5, 1.0) if stop + d >= 0.5])
        vary("structure", [(15, 5), (5,), (60, 15, 5), (15,)])
        vary("session_utc", [None, (7, 20), (12, 20)])
        vary("max_hold_minutes", [60, 120, 240])
        vary("pullback_to_average_atr", [0.0, 0.5, 1.0])
    elif bot.engine == "ht_flip":
        vary("htf_mode", [None, "1h", "1h+4h"])
        vary("exit_on_opposite_flip", [True, False])
    return [
        replace(bot, name=f"{bot.name}~{label}", description=f"{bot.description}; {label}", options=opts,
                parent=bot.name)
        for label, opts in out
    ]


def half_metric(row: dict[str, object], half: str) -> float:
    block = row[half]
    assert isinstance(block, dict)
    pnl = float(str(block["net_pnl"]))
    dd = max(float(str(block.get("max_drawdown") or 0)), 1.0)
    return pnl / dd


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--rounds", type=int, default=1, help="0 = keep going until a round keeps nothing")
    parser.add_argument("--parents", type=int, default=2, help="top bots per engine to refine each round")
    parser.add_argument("--keep", type=int, default=3, help="neighbours per parent tested on the second half")
    parser.add_argument("--leaderboard", default=None, help="default: <out>/leaderboard.json")
    parser.add_argument("--commission", type=float, default=0.0)
    parser.add_argument("--m5", default=str(M5))
    parser.add_argument("--m1", default=str(M1))
    parser.add_argument("--out", default="reports/bot_zoo")
    args = parser.parse_args()
    log_path = Path(args.out) / "refine_log.md"
    board = json.loads(Path(args.leaderboard or Path(args.out) / "leaderboard.json").read_text())
    balance = Decimal(str(board.get("start_balance", "2000")))
    market = load_market(Path(args.m5), Path(args.m1), args.commission, balance)
    split = datetime.fromisoformat(board["data"]["split"])
    by_name = {bot.name: bot for bot in all_bots(Path(args.out) / "discovered.json")}
    known = {signature(bot) for bot in by_name.values()}
    ranking = [row for row in board["ranking"] if not row.get("skipped")]
    log_path.parent.mkdir(parents=True, exist_ok=True)
    round_number = 0
    while args.rounds == 0 or round_number < args.rounds:
        round_number += 1
        log = [f"\n## Round {round_number} ({datetime.now(UTC):%Y-%m-%d %H:%M} UTC)\n"]
        parents: list[dict[str, object]] = []
        for engine in ("nwe", "nick_hft", "ht_flip"):
            usable = [row for row in ranking if row["engine"] == engine and not row.get("uses_future_data")]
            parents += usable[: args.parents]
        kept_any = False
        for parent_row in parents:
            parent = by_name.get(str(parent_row["bot"]))
            if parent is None or parent.uses_future_data:
                continue
            tried = []
            for child in neighbours(parent):
                if child.name in by_name or signature(child) in known:
                    continue
                tried.append(score(child, run_bot(child, market), market, split))
            tried.sort(key=lambda row: -half_metric(row, "first_half"))
            log.append(f"- **{parent.name}**: {len(tried)} neighbours tried on the first half")
            for row in tried[: args.keep]:
                beats = half_metric(row, "second_half") > half_metric(parent_row, "second_half")
                ok = bool(row["eligible"]) and beats
                log.append(
                    f"  - {row['bot']}: H1 {row['first_half']['net_pnl']}, H2 {row['second_half']['net_pnl']} "
                    f"(H2 P/L per drawdown {half_metric(row, 'second_half'):.2f} vs parent "
                    f"{half_metric(parent_row, 'second_half'):.2f}) "
                    f"(parent H2 {parent_row['second_half']['net_pnl']}), DD {row['max_drawdown_pct']}% -> "
                    f"{'KEPT' if ok else 'not kept'}"
                )
                if ok:
                    child = next(c for c in neighbours(parent) if c.name == row["bot"])
                    found = {k: row[k] for k in ("full", "first_half", "second_half", "max_drawdown_pct")}
                    add_discovered(child, found, path=Path(args.out) / "discovered.json")
                    by_name[child.name] = child
                    known.add(signature(child))
                    ranking.append(row)
                    kept_any = True
        ranking.sort(key=lambda row: -float(str(row["return_per_drawdown"])))
        log.append("" if kept_any else "- Nothing passed this round.")
        with log_path.open("a") as handle:
            handle.write("\n".join(log) + "\n")
        print("\n".join(log), flush=True)
        if args.rounds == 0 and not kept_any:
            break
    print("Run scripts/run_bot_zoo.py again to see kept bots on the leaderboard.")


if __name__ == "__main__":
    main()
