"""Indicator / filter / exit / sizing research for the gold bot (backtest only, no broker, no orders).

Protocol (labelled in the report):
  in-sample (IS)       entries Nov 9 2025 - Jul 9 2026 UTC  -> used to choose and combine changes
  out-of-sample (OOS)  entries Jul 9 2026 - Nov 8 2026 UTC  -> fresh $2,000, judged only at the end
  Every result is after a $7/lot round-turn commission assumption plus the file's bid/ask spread,
  stop_out accounting, $2,000 start, 27% trailing halt (the baseline's settings).

Usage: python reports/indicator_research/run_research.py [--workers 4]
Writes research.json next to this file; make_report.py turns it into README.md.
"""
from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import attribution  # noqa: E402
import candidates  # noqa: E402
import common  # noqa: E402
import hooks  # noqa: E402

GREEDY_STEPS = 4
SHORTLIST = 30
MORE_TRADES = 1.15  # "more trades" track: IS trades/month >= 1.15 x baseline


def kwargs_for(cand: dict) -> dict:
    kw = {**common.BASELINE, **cand["kw"]}
    _, _, _, F = common.bars(int(kw.get("bar_minutes", 15)))
    kw.update(hooks.hooks(cand, F))
    return kw


def _job(args: tuple[dict, str, bool, int]) -> dict:
    cand, win, commission, offset = args
    row = common.run(kwargs_for(cand), win, commission, offset)
    row["id"] = cand["id"]
    return row


def _init() -> None:
    common.bars(15)


def merge(*cands: dict) -> dict:
    out = {"id": " + ".join(c["id"] for c in cands if c["id"] != "baseline") or "baseline",
           "family": "combo", "desc": " | ".join(c["desc"] for c in cands if c["id"] != "baseline"),
           "kw": {}, "gates": [], "exit": None, "stop": None, "parts": [c["id"] for c in cands]}
    for c in cands:
        out["kw"].update(c["kw"])
        out["gates"] = out["gates"] + c["gates"]
        out["exit"] = c["exit"] or out["exit"]
        out["stop"] = c["stop"] or out["stop"]
    return out


def eligible(row: dict) -> bool:
    return not row["halted"] and row["max_dd_pct"] <= common.DD_LIMIT


def run_many(pool: ProcessPoolExecutor, jobs: list[tuple]) -> list[dict]:
    return list(pool.map(_job, jobs, chunksize=1))


def screen(pool, cands: list[dict]) -> dict[str, dict]:
    """IS at 7 start offsets (selection score = their median, after $7) plus OOS at offset 0 (reported)."""
    jobs = [(c, "is", True, o) for c in cands for o in common.FULL_OFFSETS] + [(c, "oos", True, 0) for c in cands]
    rows = run_many(pool, jobs)
    out: dict[str, dict] = {c["id"]: {"cand": c, "is_starts": []} for c in cands}
    for r in rows:
        d = out[r["id"]]
        if r["window"] == "is":
            d["is_starts"].append(r)
            if r["offset"] == 0:
                d["is"] = r
        else:
            d["oos"] = r
    for d in out.values():
        d["is_starts"].sort(key=lambda r: r["offset"])
        d["is_median"] = round(statistics.median(r["net_pnl"] for r in d["is_starts"]), 2)
        d["is_ok"] = all(eligible(r) for r in d["is_starts"])
    return out


def robustness(pool, cands: list[dict]) -> dict[str, dict]:
    jobs = []
    for c in cands:
        jobs.append((c, "full", False, 0))
        jobs += [(c, "full", True, o) for o in common.FULL_OFFSETS]
        jobs += [(c, "oos", True, o) for o in common.OOS_OFFSETS if o]
    rows = run_many(pool, jobs)
    out: dict[str, dict] = {c["id"]: {"full_starts": [], "oos_starts": []} for c in cands}
    for r in rows:
        d = out[r["id"]]
        if r["window"] == "full" and not r["commission"]:
            d["full_0"] = r
        elif r["window"] == "full":
            d["full_starts"].append(r)
            if r["offset"] == 0:
                d["full_7"] = r
        else:
            d["oos_starts"].append(r)
    return out


def greedy(pool, base: dict, pool_cands: list[dict], scores: dict[str, dict], min_tpm: float | None,
           label: str) -> list[dict]:
    """In-sample forward selection: add the single change that most improves IS $ (after $7),
    one per family, while it still improves IS and stays eligible. OOS is not looked at."""
    chosen = [base]
    best_is = scores["baseline"]["is_median"]
    used_families: set[str] = set()
    steps = []
    ranked = sorted((c for c in pool_cands if c["id"] != "baseline"),
                    key=lambda c: scores[c["id"]]["is_median"], reverse=True)
    shortlist = [c for c in ranked if scores[c["id"]]["is_ok"]
                 and scores[c["id"]]["is_median"] > scores["baseline"]["is_median"]][:SHORTLIST]
    for _ in range(GREEDY_STEPS):
        trial = [merge(*chosen, c) for c in shortlist if c["family"] not in used_families]
        if not trial:
            break
        res = screen(pool, trial)
        ok = [t for t in trial if res[t["id"]]["is_ok"]
              and (min_tpm is None or res[t["id"]]["is"]["trades_per_month"] >= min_tpm)]
        if not ok:
            break
        top = max(ok, key=lambda t: res[t["id"]]["is_median"])
        if res[top["id"]]["is_median"] <= best_is:
            break
        best_is = res[top["id"]]["is_median"]
        added = next(c for c in shortlist if c["id"] == top["parts"][-1])
        used_families.add(added["family"])
        chosen.append(added)
        top["family"] = f"greedy-{label}"
        scores[top["id"]] = res[top["id"]]
        steps.append(top)
        print(f"  greedy[{label}] +{added['id']}: IS median {best_is:+.2f}  OOS {res[top['id']]['oos']['net_pnl']:+.2f}",
              flush=True)
    return steps


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=4)
    args = ap.parse_args()
    t0 = time.perf_counter()
    # In-sample-only hour / weekday choices (so the OOS check stays clean).
    is_rows = [r for r in attribution.trade_rows("is")]
    by_hour: dict[int, list[float]] = {}
    by_day: dict[int, list[float]] = {}
    for r in is_rows:
        by_hour.setdefault(r["hour"], []).append(r["r"])
        by_day.setdefault(r["weekday"], []).append(r["r"])
    bad_hours = sorted(h for h, v in by_hour.items() if len(v) >= 5 and sum(v) < -1.0)
    bad_days = sorted(d for d, v in by_day.items() if len(v) >= 5 and sum(v) < 0.0)
    print("IS bad hours", bad_hours, "bad days", bad_days, flush=True)
    cands = candidates.stage1(bad_hours, bad_days)
    with ProcessPoolExecutor(max_workers=args.workers, initializer=_init) as pool:
        scores = screen(pool, cands)
        print(f"stage 1: {len(cands)} candidates in {time.perf_counter() - t0:.0f}s", flush=True)
        base = cands[0]
        base_is = scores["baseline"]["is"]
        steps_profit = greedy(pool, base, cands, scores, None, "profit")
        steps_trades = greedy(pool, base, cands, scores, round(base_is["trades_per_month"] * MORE_TRADES, 1), "trades")
        # Finalists chosen on IS only: baseline, top IS singles, every greedy step.
        singles = sorted((c for c in cands if c["id"] != "baseline" and scores[c["id"]]["is_ok"]),
                         key=lambda c: scores[c["id"]]["is_median"], reverse=True)[:12]
        more = sorted((c for c in cands if scores[c["id"]]["is_ok"]
                       and scores[c["id"]]["is"]["trades_per_month"] >= base_is["trades_per_month"] * MORE_TRADES),
                      key=lambda c: scores[c["id"]]["is_median"], reverse=True)[:6]
        finalists: list[dict] = [base]
        for c in singles + more + steps_profit + steps_trades:
            if c["id"] not in {f["id"] for f in finalists}:
                finalists.append(c)
        rob = robustness(pool, finalists)
    base_rob = rob["baseline"]
    for c in finalists:
        d = rob[c["id"]]
        d["full_starts"].sort(key=lambda r: r["offset"])
        d["oos_starts"] = sorted([scores[c["id"]]["oos"], *d["oos_starts"]], key=lambda r: r["offset"])
        for key in ("full_starts", "oos_starts"):
            base_map = {r["offset"]: r["net_pnl"] for r in base_rob[key]}
            pn = [r["net_pnl"] for r in d[key]]
            d[f"{key}_median"] = round(statistics.median(pn), 2)
            d[f"{key}_beat_baseline"] = sum(r["net_pnl"] > base_map[r["offset"]] for r in d[key])
            d[f"{key}_any_halt_or_dd"] = any(not eligible(r) for r in d[key])
        scores[c["id"]]["robust"] = d
    b_oos = scores["baseline"]["oos"]
    b_full = rob["baseline"]["full_7"]
    for c in finalists:
        s = scores[c["id"]]
        d = s["robust"]
        s["beats_baseline_oos"] = bool(
            c["id"] != "baseline"
            and eligible(s["oos"]) and eligible(d["full_7"]) and not d["oos_starts_any_halt_or_dd"]
            and s["oos"]["net_pnl"] > b_oos["net_pnl"]
            and d["oos_starts_median"] > scores["baseline"]["robust"]["oos_starts_median"]
            and d["oos_starts_beat_baseline"] >= 5
            and d["full_7"]["net_pnl"] > b_full["net_pnl"]
            and d["full_starts_beat_baseline"] >= 4
        )
    payload = {
        "generated": datetime.now().astimezone().isoformat(timespec="seconds"),
        "elapsed_seconds": round(time.perf_counter() - t0, 1),
        "protocol": {
            "in_sample": "entries 2025-11-09 to 2026-07-09 UTC; selection score = median IS $7 over 7 start offsets", "out_of_sample": "entries 2026-07-09 to 2026-11-08 UTC",
            "full_offsets_days": list(common.FULL_OFFSETS), "oos_offsets_days": list(common.OOS_OFFSETS),
            "dd_limit_pct": common.DD_LIMIT, "commission_round_turn_per_lot": common.COMMISSION_ROUND_TURN,
            "starting_balance": str(common.BALANCE),
            "beats_rule": "OOS $7 > baseline; OOS 7-start median > baseline and beats it on >= 5/7; full-year $7 > "
                          "baseline and beats it on >= 4/7 full-year starts; never halted, DD <= 27% everywhere.",
        },
        "is_bad_hours": bad_hours, "is_bad_weekdays": bad_days,
        "finalists": [c["id"] for c in finalists],
        "greedy_profit": [c["id"] for c in steps_profit], "greedy_trades": [c["id"] for c in steps_trades],
        "results": {k: {**{kk: vv for kk, vv in v.items() if kk != "cand"},
                        "family": v["cand"]["family"] if "cand" in v else None,
                        "desc": v["cand"]["desc"] if "cand" in v else None} for k, v in scores.items()},
        "candidates": {c["id"]: c for c in cands + steps_profit + steps_trades},
        "orders_sent": False,
    }
    (common.HERE / "research.json").write_text(json.dumps(payload, indent=1, default=str))
    print(f"done in {payload['elapsed_seconds']}s", flush=True)


if __name__ == "__main__":
    main()
