"""Account-size check: min-lot skips at $2,000 vs larger balances, and whether the finalists still beat
the baseline at $20,000 where the 0.01-lot minimum no longer binds (less path dependence).
Backtest only, no broker. $ figures are after the $7/lot assumption; % = net / starting balance."""
from __future__ import annotations

import dataclasses
import json
import sys
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common  # noqa: E402
import run_research as rr  # noqa: E402

from ashtar_bot.historical_backtest import dukascopy_assumption, run_bidask_backtest  # noqa: E402

IDS = ["baseline", "block-is-worst-hours", "swing-stop-20", "htf-1h", "swing-stop-20 + htf-1h",
       "swing-stop-20 + htf-1h + block-is-worst-hours"]


def main() -> None:
    research = json.loads((common.HERE / "research.json").read_text())
    cands = research["candidates"]
    times, bid, ask, _ = common.bars(15)
    costs = dataclasses.replace(dukascopy_assumption(), commission_per_side_per_lot=common.COMMISSION_ROUND_TURN / 2)
    out: dict[str, dict] = {}
    for cid in IDS:
        cand = cands[cid]
        for key in ("gates",):
            cand[key] = [tuple(g) for g in cand[key]]
        kw = {k: v for k, v in rr.kwargs_for(cand).items() if not k.startswith("_")}
        for k in ("risk_fraction", "counter_trend_risk_scale", "second_position_risk_scale", "risk_progress_step",
                  "risk_progress_cap", "halt_fraction", "strong_setup_risk_bonus", "daily_cap_fraction"):
            if k in kw and isinstance(kw[k], str):
                kw[k] = Decimal(kw[k])
        for bal in ("2000", "5000", "20000"):
            for win in ("is", "oos", "full"):
                start, end, months = common.window(win)
                r = run_bidask_backtest(times, bid, ask, costs=costs, starting_balance=Decimal(bal),
                                        entry_not_before=start, entry_not_after=end, **kw)
                trades = [t for t in r["trade_list"] if isinstance(t, dict)]
                rv = common.r_values(trades)
                out[f"{cid}|{bal}|{win}"] = {
                    "id": cid, "balance": bal, "window": win, "trades": len(trades),
                    "trades_per_month": round(len(trades) / months, 1),
                    "net_pnl": round(float(r["net_pnl"]), 2),
                    "net_pct": round(100 * float(r["net_pnl"]) / float(bal), 1),
                    "max_dd_pct": round(100 * float(r["max_drawdown_pct_of_peak"]), 2),
                    "avg_r": round(sum(rv) / len(rv), 3) if rv else None,
                    "win_rate": round(sum(float(t["pnl"]) >= 0.005 for t in trades) / len(trades), 4) if trades else None,
                    "skipped_min_lot": int(r["skipped_min_lot"]), "halted": bool(r["halted"]),
                }
                print(cid, bal, win, out[f"{cid}|{bal}|{win}"], flush=True)
    (common.HERE / "account_size.json").write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
