"""Take-profit study on the default bot, scored on losing months (Task R18). Research only.

Owner's goal: change the take profit to what makes sense and avoid negative months. Every
setting keeps the default's entries and stop and changes only the exit:
- target_scale: the tested target distance x 0.5 ... 2
- breakeven_at: move the stop to entry once price has gone this share of the way to the target
- partial_tp: close half at 50% of the way to the target and move the rest to break-even
- trail: after 60% of the way, trail the stop 1.5 ATR behind price

Each setting is run on the full year (monthly P&L by entry month), the tune window, the held-out
months and the 4 walk-forward test folds. It also checks running the 1h/15m structure bot (R12)
next to the default, month by month.
"""

from __future__ import annotations

import collections
import itertools
import json
import sys
from datetime import UTC, datetime
from multiprocessing import Pool
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[0] / "ema_grid"), str(HERE.parents[0] / "indicator_research"),
                str(HERE.parents[0] / "ict_study"), str(HERE.parents[0] / "hft_structure")]
import engine  # noqa: E402

GRID = list(itertools.product((0.5, 0.75, 1.0, 1.25, 1.5, 2.0), (0.0, 0.5, 0.7), (False, True), (False, True)))


def kw_for(scale: float, be: float, partial: bool, trail: bool) -> dict:
    kw: dict[str, object] = {"target_scale": scale}
    if be:
        kw["breakeven_at"] = be
    if partial:
        kw.update(partial_tp_fraction=0.5, partial_tp_at=0.5, partial_move_breakeven=True)
    if trail:
        kw.update(trail_start=0.6, trail_atr=1.5)
    return kw


def monthly(rows: list[dict]) -> dict[str, float]:
    c: collections.Counter = collections.Counter()
    for x in rows:
        c[x["time"][:7]] += x["pnl"]
    return {k: round(v, 2) for k, v in sorted(c.items())}


def one(g: tuple) -> dict:
    kw = kw_for(*g)
    full = engine.run({"window": "full", "commission": True, "keep": True, "kw": kw})
    m = monthly(full["trade_rows"])
    whole = {k: v for k, v in m.items() if "2025-12" <= k <= "2026-10"}
    held = engine.run({"window": "oos", "commission": True, "keep": True, "kw": kw})
    hm = {k: v for k, v in monthly(held["trade_rows"]).items() if "2026-08" <= k <= "2026-10"}
    return {
        "settings": {"target_scale": g[0], "breakeven_at": g[1], "partial_tp": g[2], "trail": g[3]},
        "full_net": full["net_pnl"], "full_max_dd_pct": full["max_dd_pct"], "full_trades": full["trades"],
        "losing_months_dec_oct": sum(v < 0 for v in whole.values()), "worst_month": min(whole.values()),
        "monthly": m,
        "tune": engine.run({"window": "tune", "commission": True, "kw": kw})["net_pnl"],
        "held_out": held["net_pnl"], "held_out_losing_whole_months_aug_oct": sum(v < 0 for v in hm.values()),
        "wf_test": [engine.run({"window": f"wf{k}test", "commission": True, "kw": kw})["net_pnl"]
                    for k in (1, 2, 3, 4)],
    }


def with_structure_bot() -> dict:
    import combine  # reports/hft_structure
    import hft
    import ict
    import numpy as np

    t, b, a, _ = engine.data("gold")[5]
    M = ict.Market(t, b, a)
    F = hft.Frames(M)
    dirn, trig, stop, block, ex = combine.SETTING
    sigs = hft.signals(F, dirn=dirn, trig=trig, stop=stop, block=block)
    outs = sorted((o for o in (hft.resolve(F, s, ex, dirn) for s in sigs) if o is not None), key=lambda o: o.fill)
    he = combine.hft_events(M, outs, 0, M.n)
    rows = engine.run({"window": "full", "commission": True, "keep": True})["trade_rows"]
    d: collections.Counter = collections.Counter()
    s: collections.Counter = collections.Counter()
    for x in rows:
        d[x["time"][:7]] += x["pnl"]
    for ts, p in he:
        s[datetime.fromtimestamp(ts, UTC).strftime("%Y-%m")] += p
    months = [k for k in sorted(set(d) | set(s)) if "2025-12" <= k <= "2026-10"]
    both = {k: round(d[k] + s[k], 2) for k in months}
    _ = np
    return {"default_monthly_2000": {k: round(d[k], 2) for k in months},
            "structure_monthly_2000": {k: round(s[k], 2) for k in months},
            "together_4000": both, "together_losing_months": sum(v < 0 for v in both.values()),
            "default_losing_months": sum(d[k] < 0 for k in months)}


def main() -> None:
    with Pool(2) as pool:
        rows = pool.map(one, GRID)
    base = next(r for r in rows if r["settings"] == {"target_scale": 1.0, "breakeven_at": 0.0, "partial_tp": False,
                                                    "trail": False})
    for r in rows:
        r["beats_default_on"] = {
            "tune": r["tune"] > base["tune"], "held_out": r["held_out"] > base["held_out"],
            "folds": sum(x > y for x, y in zip(r["wf_test"], base["wf_test"], strict=True)),
        }
        r["passes"] = (r["tune"] > base["tune"] and r["held_out"] > base["held_out"]
                       and r["beats_default_on"]["folds"] >= 3
                       and r["losing_months_dec_oct"] <= base["losing_months_dec_oct"])
    rows.sort(key=lambda r: (r["losing_months_dec_oct"], -r["tune"]))
    out = {"orders_sent": False, "default": base, "settings_tried": len(rows),
           "passing": [r for r in rows if r["passes"]], "all": rows, "with_structure_bot": with_structure_bot()}
    (HERE / "tp.json").write_text(json.dumps(out, indent=1, default=float))
    print("default", base["losing_months_dec_oct"], base["full_net"], base["tune"], base["held_out"], base["wf_test"])
    for r in rows[:12]:
        print(r["settings"], "lose", r["losing_months_dec_oct"], "worst", round(r["worst_month"]),
              "full", round(r["full_net"]),
              "dd", r["full_max_dd_pct"], "tune", round(r["tune"]), "held", round(r["held_out"]),
              [round(x) for x in r["wf_test"]], "PASS" if r["passes"] else "")
    print("passing", len(out["passing"]))
    w = out["with_structure_bot"]
    print("with structure bot: losing months", w["together_losing_months"], "vs default", w["default_losing_months"])
    print(w["together_4000"])


if __name__ == "__main__":
    main()
