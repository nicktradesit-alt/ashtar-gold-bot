"""Run Task R1 (backtest only): stage 1 grid, in-sample screen, stage 2 pairs, verdicts -> results.json.

Usage: .venv/bin/python reports/more_trades_r1/run_study.py
The prior-year rows run only when the prior-year file exists (ASHTAR_PRIOR_NPZ or the default path).
"""
from __future__ import annotations

import itertools
import json
import sys
from datetime import datetime
from decimal import Decimal
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import study  # noqa: E402

OUT = HERE / "results.json"


def _starts(res: dict, ref: dict, prefix: str, offsets: tuple[int, ...], first: str) -> int:
    wins = 0
    for o in offsets:
        tag = first if o == 0 else f"{prefix}_s{o}"
        wins += res[tag]["total_r"] > ref[tag]["total_r"]
    return wins


def _avg(row: dict) -> float:
    return float(row["avg_r"]) if row["avg_r"] is not None else -9.0


def screen(res: dict, ref: dict) -> bool:
    r, b = res["is"], ref["is"]
    return (r["trades_per_month"] > b["trades_per_month"] and r["net_pnl"] > b["net_pnl"]
            and r["max_dd_pct"] <= 27.0 and not r["halted"])


def verdict(res: dict, ref: dict, prior: bool) -> dict:
    is_, bis = res["is"], ref["is"]
    oos, boos = res["oos"], ref["oos"]
    checks = {
        "is_more_trades": is_["trades_per_month"] > bis["trades_per_month"],
        "is_avg_r_higher": _avg(is_) > _avg(bis),
        "is_profit_higher": is_["net_pnl"] > bis["net_pnl"],
        "is_dd_ok_no_halt": is_["max_dd_pct"] <= 27.0 and not is_["halted"],
        "full_h2_not_worse": res["full"]["h2_pnl"] >= ref["full"]["h2_pnl"],
        "is_starts_6_of_7": _starts(res, ref, "is", study.IS_OFFSETS, "is") >= 6,
        "oos_more_trades": oos["trades_per_month"] > boos["trades_per_month"],
        "oos_avg_r_higher": _avg(oos) > _avg(boos),
        "oos_profit_higher": oos["net_pnl"] > boos["net_pnl"],
        "oos_no_halt": not oos["halted"],
        "oos_starts_4_of_7": _starts(res, ref, "oos", study.OOS_OFFSETS, "oos") >= 4,
        "wf_avg_r_not_lower_3_of_4": sum(_avg(res[f"wf{i}_test"]) >= _avg(ref[f"wf{i}_test"]) for i in range(4)) >= 3,
    }
    if prior:
        checks["prior_avg_r_not_lower"] = _avg(res["prior"]) >= _avg(ref["prior"])
        checks["prior_no_halt"] = not res["prior"]["halted"]
    return {
        "is_starts_won": _starts(res, ref, "is", study.IS_OFFSETS, "is"),
        "oos_starts_won": _starts(res, ref, "oos", study.OOS_OFFSETS, "oos"),
        "wf_tests_avg_r_not_lower": sum(_avg(res[f"wf{i}_test"]) >= _avg(ref[f"wf{i}_test"]) for i in range(4)),
        "checks": checks,
        "passes": all(checks.values()),
    }


def walk_forward(results: dict) -> list[dict]:
    """Clean walk-forward: in each fold pick the best variant (reference included) by tune-window $7 profit."""
    folds = []
    for i in range(4):
        pick = max(results, key=lambda n: results[n][f"wf{i}_tune"]["net_pnl"])
        folds.append({
            "fold": i, "tune": [d.date().isoformat() for d in study.FOLDS[i][:2]],
            "test": [d.date().isoformat() for d in study.FOLDS[i][2:]],
            "pick": pick,
            "pick_test": results[pick][f"wf{i}_test"],
            "reference_test": results["reference"][f"wf{i}_test"],
        })
    return folds


def _jsonable(obj: object) -> object:
    if isinstance(obj, Decimal):
        return str(obj)
    if isinstance(obj, tuple):
        return list(obj)
    raise TypeError(type(obj))


def main() -> None:
    prior = study.data_path("prior").is_file()
    stage1 = {"reference": study.REFERENCE, **{n: {**study.REFERENCE, **kw} for n, kw in study.STAGE1.items()}}
    results = study.run_all(stage1, prior)
    ref = results["reference"]
    passers = sorted((n for n in study.STAGE1 if screen(results[n], ref)),
                     key=lambda n: -results[n]["is"]["net_pnl"])
    top = passers[:3]
    stage2_defs: dict[str, dict[str, object]] = {}
    for a, b in itertools.combinations(top, 2):
        merged = {**study.STAGE1[a], **study.STAGE1[b]}
        if len(merged) == len(study.STAGE1[a]) + len(study.STAGE1[b]):  # skip two values of one knob
            stage2_defs[f"{a} + {b}"] = merged
    stage2_defs = dict(list(stage2_defs.items())[: study.STAGE2_MAX])
    if stage2_defs:
        results.update(study.run_all({n: {**study.REFERENCE, **kw} for n, kw in stage2_defs.items()}, prior))
    variants = [n for n in results if n != "reference"]
    out = {
        "task": "R1",
        "generated": datetime.now().astimezone().isoformat(timespec="seconds"),
        "assumptions": "Backtest only. Dukascopy XAUUSD M5 bid/ask -> 15m; $2,000 start ($20,000 check); "
                       "$7/lot round-turn commission assumption plus file spread; stop_out; 27% trailing halt; "
                       "half-risk throttle; 10% daily cap; 100 oz/lot, 0.01 lot min/step, 1:100 research spec "
                       "(not broker metadata). No orders sent.",
        "windows": {"in_sample": ["2025-11-09", "2026-07-09"], "held_out": ["2026-07-09", "2026-11-08"],
                    "prior_year": ["2024-11-09", "2025-11-08"] if prior else "not available (download incomplete)"},
        "prior_year_available": prior,
        "variants_tried": len(variants),
        "stage1": list(study.STAGE1),
        "stage1_screen_passers": passers,
        "stage2": {n: {k: str(v) for k, v in kw.items()} for n, kw in stage2_defs.items()},
        "walk_forward": walk_forward(results),
        "verdicts": {n: verdict(results[n], ref, prior) for n in variants},
        "results": results,
    }
    OUT.write_text(json.dumps(out, indent=1, default=_jsonable))
    print(json.dumps({"variants": len(variants), "screen": passers,
                      "passes": [n for n in variants if out["verdicts"][n]["passes"]]}))


if __name__ == "__main__":
    main()
