"""Backtest S2 with the strategy-loop protocol. Research only, no orders.

Reproduce: PYTHONPATH=src python3 reports/strategy_loop/S2/run_s2.py
"""

from __future__ import annotations

import itertools
import json
import statistics
import sys
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import engine  # noqa: E402
import ict  # noqa: E402
import run_ict  # noqa: E402
import s2  # noqa: E402  (also puts the study folders on sys.path)

GRID = [s2.Cfg(*v) for v in itertools.product((3.0, 6.0), (0.5, 1.0, 1.5), (1.0, 1.5), (12.0, 15.5))]


def evaluate(M: ict.Market, outs: list, risk: float) -> dict:
    idx = run_ict.idx
    return {
        "tune_median": statistics.median(ict.equity_run(M, outs, s, run_ict.TUNE_END, risk=risk)["net"]
                                         for s in run_ict.TUNE_STARTS),
        "tune_first": ict.equity_run(M, outs, run_ict.TUNE_STARTS[0], run_ict.TUNE_END, risk=risk),
        "held_out": ict.equity_run(M, outs, idx(engine.window("oos")[0]), M.n, risk=risk),
        "held_out_starts": [ict.equity_run(M, outs, idx(engine.window("oos", k)[0]), M.n, risk=risk)["net"]
                            for k in engine.OFFSETS],
        "wf_test": [ict.equity_run(M, outs, idx(f[2]), idx(f[3]), risk=risk)["net"] for f in engine.FOLDS],
        "full": ict.equity_run(M, outs, 0, M.n, risk=risk),
    }


def main() -> None:
    t, b, a, _ = engine.data("gold")[15]
    M = ict.Market(t, b, a)
    run_ict.M = M
    run_ict.TUNE_STARTS = [run_ict.idx(engine.window("tune", o)[0]) for o in engine.TUNE_OFFSETS]
    run_ict.TUNE_END = run_ict.idx(engine.window("tune")[1])
    base = run_ict.baseline()
    print("baseline default (3.5%)", base["tune_median"], base["held_out"]["net_pnl"], base["wf_test"], flush=True)
    rows = []
    for cfg in GRID:
        outs = s2.find_trades(M, cfg)
        r35 = evaluate(M, outs, 0.035)
        r1 = evaluate(M, outs, 0.01)
        rows.append({"settings": asdict(cfg), "signals": len(outs), "at_3_5pct": r35, "at_1pct": r1,
                     "checks_3_5pct": run_ict.passes(r35, base)})
        print(asdict(cfg), len(outs), round(r35["tune_median"]), r35["held_out"]["net"], r1["held_out"]["net"],
              rows[-1]["checks_3_5pct"], flush=True)
    rows.sort(key=lambda r: -r["at_3_5pct"]["tune_median"])
    out = {"orders_sent": False, "finished": datetime.now(UTC).isoformat(), "grid_size": len(rows),
           "baseline_default_3_5pct": {"tune_median": base["tune_median"], "held_out": base["held_out"]["net_pnl"],
                                       "held_out_starts": base["held_out_starts"], "wf_test": base["wf_test"],
                                       "full": base["full"]},
           "passed": sum(r["checks_3_5pct"]["pass"] for r in rows), "rows": rows}
    (HERE / "s2.json").write_text(json.dumps(out, indent=1, default=str))
    print("passed", out["passed"], "of", len(rows))


if __name__ == "__main__":
    main()
