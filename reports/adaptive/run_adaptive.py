"""Can the bot learn from its own losses month by month? (Task R13; research only, no orders.)

Two "self-learning" schemes are replayed month by month on Dukascopy gold 2025-11 .. 2026-11.
Each month they may only use trades that had already closed before that month started.

A. Pick-the-best-recent-settings: at the start of each month, look at how 10 candidate
   rule sets (the default, small changes to it, and the 1h/15m structure bot) did over the
   last k months, switch to the best one, then trade it for the month. Optionally switch only
   if the leader beats the default by a margin.
B. Learn-from-losses: at the start of each month, block every entry hour (UTC) and side whose
   trades lost more than `cut` R in total over the last k months (with at least 4 trades),
   then trade the default without those hours/sides for the month.

Results are in R (profit divided by the amount risked), so months are comparable however the
balance grew; $ figures assume a flat $70 risk per trade (3.5% of $2,000). Trades are each
candidate's own full-year run without the drawdown halt, so removing a trade doesn't change
later ones (a small approximation).
"""

from __future__ import annotations

import collections
import itertools
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[0] / "ema_grid"), str(HERE.parents[0] / "indicator_research"),
                str(HERE.parents[0] / "ict_study"), str(HERE.parents[0] / "hft_structure")]
import engine  # noqa: E402

CANDIDATES: dict[str, dict] = {
    "default": {},
    "band_2.0": {"band_mult": 2.0},
    "band_3.0": {"band_mult": 3.0},
    "touch_0.0": {"near_touch_atr": 0.0},
    "touch_0.3": {"near_touch_atr": 0.3},
    "stop_1.5atr": {"atr_multiple": 1.5},
    "stop_2.5atr": {"atr_multiple": 2.5},
    "no_hour_block": {"block_entry_hours_utc": ()},
    "no_counter_trend": {"counter_trend": "skip"},
}
USD_PER_R = 70.0


def month(ts: str | float) -> str:
    if isinstance(ts, str):
        return ts[:7]
    return datetime.fromtimestamp(ts, UTC).strftime("%Y-%m")


def structure_bot_trades() -> list[dict]:
    import hft
    import ict
    import numpy as np

    t, b, a, _ = engine.data("gold")[5]
    M = ict.Market(t, b, a)
    F = hft.Frames(M)
    sigs = hft.signals(F, dirn="both", trig="bos", stop="1.0", block=False)
    outs = sorted((o for o in (hft.resolve(F, s, "flip", "both") for s in sigs) if o is not None),
                  key=lambda o: o.fill)
    rows, busy = [], -1
    for z in outs:
        if z.fill <= busy:
            continue
        busy = z.exit
        # same $7/lot cost as elsewhere, expressed in R at 1% of $2,000 risk
        lots = max(0.01, float(np.floor(20.0 / (z.stop_dist * 100) / 0.01) * 0.01))
        r = ((z.exit_price - z.entry) * z.side * lots * 100 - 7 * lots) / (z.stop_dist * lots * 100)
        rows.append({"time": float(M.t[z.fill]), "r": r, "side": z.side})
    return rows


def main() -> None:
    trades: dict[str, list[dict]] = {}
    for name, kw in CANDIDATES.items():
        res = engine.run({"window": "full", "commission": True, "keep": True, "halt": False, "kw": kw})
        trades[name] = res["trade_rows"]
        print(name, res["trades"], res["avg_r"], flush=True)
    trades["structure_bot"] = structure_bot_trades()
    monthly: dict[str, collections.Counter] = {}
    for name, rows in trades.items():
        c: collections.Counter = collections.Counter()
        for x in rows:
            c[month(x["time"])] += x["r"]
        monthly[name] = c
    months = sorted({m for c in monthly.values() for m in c})
    months = [m for m in months if "2025-12" <= m <= "2026-10"]  # whole months only
    out: dict[str, object] = {"orders_sent": False, "usd_per_r": USD_PER_R, "months": months,
                              "monthly_r": {n: {m: round(c[m], 2) for m in months} for n, c in monthly.items()}}

    def static(name: str, eval_months: list[str]) -> float:
        return sum(monthly[name][m] for m in eval_months)

    # A. pick the best recent rule set.
    a_rows = []
    pool_all = list(monthly)
    pool_same_bot = [n for n in monthly if n != "structure_bot"]
    pools = ("same_bot_variants", "with_structure_bot")
    for pool, k, margin in itertools.product(pools, (1, 2, 3, 6), (0.0, 3.0)):
        names = pool_same_bot if pool == "same_bot_variants" else pool_all
        eval_months = months[k:]
        total, picks = 0.0, []
        for i in range(k, len(months)):
            past = months[i - k : i]
            score = {n: sum(monthly[n][m] for m in past) for n in names}
            best = max(score, key=lambda n: score[n])
            if score[best] < score["default"] + margin:
                best = "default"
            picks.append(best)
            total += monthly[best][months[i]]
        a_rows.append({"candidates": pool, "lookback_months": k, "switch_margin_r": margin,
                       "adaptive_r": round(total, 2),
                       "default_r": round(static("default", eval_months), 2),
                       "best_single_in_hindsight": max(names, key=lambda n: static(n, eval_months)),
                       "best_single_r_in_hindsight": round(max(static(n, eval_months) for n in names), 2),
                       "picks": picks, "first_month": eval_months[0]})
        print("A", a_rows[-1], flush=True)
    out["A_pick_best_recent"] = a_rows

    # B. learn from losses: block hour/side buckets that lost recently.
    d = trades["default"]
    for x in d:
        x["hour"] = int(x["time"][11:13])
        x["m"] = month(x["time"])
    b_rows = []
    for k, cut in itertools.product((2, 3, 6), (2.0, 4.0)):
        kept_r = default_r = 0.0
        blocked_log = {}
        for i in range(k, len(months)):
            past = set(months[i - k : i])
            agg: collections.defaultdict = collections.defaultdict(lambda: [0.0, 0])
            for x in d:
                if x["m"] in past:
                    agg[(x["hour"], x["side"])][0] += x["r"]
                    agg[(x["hour"], x["side"])][1] += 1
            blocked = {key for key, (s, n) in agg.items() if s <= -cut and n >= 4}
            blocked_log[months[i]] = sorted(f"{h:02d}h {'buy' if s > 0 else 'sell'}" for h, s in blocked)
            for x in d:
                if x["m"] == months[i]:
                    default_r += x["r"]
                    if (x["hour"], x["side"]) not in blocked:
                        kept_r += x["r"]
        b_rows.append({"lookback_months": k, "block_if_lost_r": cut, "learned_r": round(kept_r, 2),
                       "default_r": round(default_r, 2), "blocked": blocked_log})
        print("B", {k_: v for k_, v in b_rows[-1].items() if k_ != "blocked"}, flush=True)
    out["B_learn_from_losses"] = b_rows
    (HERE / "adaptive.json").write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
