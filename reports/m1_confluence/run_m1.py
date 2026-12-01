"""Moving-average confluence research: 1-minute (partial data) and 5-minute proxy (full year).

Backtest only: no orders, no broker. Every $ figure is after the stated commission assumption
($0 or $7/lot round turn) on top of the file's bid/ask spread, $2,000 start, stop_out
convention, 27% trailing halt.

Parts
  A  M1 standalone entries (MA-stack / cross / pullback / NWE-midline triggers), small grid.
  B  M1 confirmation filters on the 15m default (current rule and hour-block rule), entries
     restricted to the M1-covered weekdays for EVERY row so the comparison uses the same dates.
  C  The same two tests on 5m bars over the full year (proxy; M5 file has no 1-minute gaps).
  D  NWE band multiplier sweep (in case "moving average multiple" meant the band mult).

Splits: M1 in-sample = covered weekdays before 2026-05-01, held-out = 2026-05-01 onward.
M5/15m in-sample = Nov 9 2025 - Jul 9 2026, held-out = Jul 9 - Nov 8 2026 (same as Task R5).
Usage: python reports/m1_confluence/run_m1.py [--workers 4]
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "indicator_research"))
import common  # noqa: E402
import confluence  # noqa: E402
import m1data  # noqa: E402
import sim  # noqa: E402

from ashtar_bot.historical_backtest import dukascopy_assumption, run_bidask_backtest  # noqa: E402
from ashtar_bot.releases import load_release_times  # noqa: E402

M1_SPLIT = datetime(2026, 5, 1, tzinfo=UTC)
# First day not in the partial snapshot used by the first run (Task R7): a never-seen window.
M1_NEW = datetime(2026, 9, 3, tzinfo=UTC)
OFFSETS = (0, 7, 14, 21, 28, 35, 42)  # held-out start offsets (days) for the robustness check
HOURS = [0, 2, 8, 20]  # the hour block proposed in PR #18 (chosen in Task R5's in-sample)
STOPS = (1.0, 1.5, 2.0)
TARGETS = (1.0, 1.5, 2.0)
SESSIONS = ("all", "hour_block", "overlap_12_17")
_W: dict[str, object] = {}
WINDOWS = {"m1": ("is", "oos", "new"), "m5": ("is", "oos")}


def _ts(dt: datetime) -> int:
    return int(dt.timestamp())


def _release_block(times: np.ndarray) -> np.ndarray:
    """Same release skip as the default: 0 min before to 15 min after each scheduled release."""
    rel = np.array(load_release_times(), dtype=np.int64)
    j = np.searchsorted(rel, times, side="right") - 1
    since = np.where(j >= 0, times - rel[np.maximum(j, 0)], 10**9)
    return (since >= 0) & (since < 15 * 60)


def init() -> None:
    t1, b1, a1, covered = m1data.load()
    _W["m1"] = (t1, b1, a1, confluence.build(t1, b1, a1, 1), covered)
    t5, b5, a5, F15 = common.bars(5)
    _W["m5"] = (t5, b5, a5, confluence.build(t5, b5, a5, 5))
    common.bars(15)


def _session(F: dict, name: str) -> np.ndarray:
    h = F["hour"]
    if name == "hour_block":
        return ~np.isin(h, HOURS)
    if name == "overlap_12_17":
        return (h >= 12) & (h < 17)
    return np.ones(h.shape[0], dtype=bool)


def metrics(trades: list[dict], net: float, dd: float, halted: bool, months: float) -> dict:
    pn = [float(t["pnl"]) for t in trades]
    rv = common.r_values(trades)
    gw, gl = sum(p for p in pn if p > 0), -sum(p for p in pn if p < 0)
    return {
        "trades": len(pn),
        "trades_per_month": round(len(pn) / months, 1) if months else None,
        "net_pnl": round(net, 2),
        "win_rate": round(sum(p >= 0.005 for p in pn) / len(pn), 4) if pn else None,
        "max_dd_pct": round(100 * dd, 2),
        "avg_r": round(sum(rv) / len(rv), 3) if rv else None,
        "profit_factor": round(gw / gl, 3) if gl > 0 else None,
        "halted": halted,
        "orders_sent": False,
    }


def _m1_windows(times: np.ndarray, covered: list[str], offset: int = 0) -> dict[str, tuple[int, int, float]]:
    cov_is = [d for d in covered if d < M1_SPLIT.date().isoformat()]
    o_start = M1_SPLIT + timedelta(days=offset)
    cov_oos = [d for d in covered if d >= o_start.date().isoformat()]
    cov_new = [d for d in covered if d >= M1_NEW.date().isoformat()]
    return {
        "is": (int(times[0]), _ts(M1_SPLIT), len(cov_is) / 21.75),
        "oos": (_ts(o_start), int(times[-1]) + 60, len(cov_oos) / 21.75),
        "new": (_ts(M1_NEW), int(times[-1]) + 60, len(cov_new) / 21.75),
    }


def _m5_windows(times: np.ndarray, offset: int = 0) -> dict[str, tuple[int, int, float]]:
    o_start = common.SPLIT + timedelta(days=offset)
    return {
        "is": (_ts(common.DATA_START), _ts(common.SPLIT), common.months(common.DATA_START, common.SPLIT)),
        "oos": (_ts(o_start), int(times[-1]) + 300, common.months(o_start, common.DATA_END)),
    }


def job_sim(spec: dict) -> dict:
    tf = spec["tf"]
    if tf == "m1":
        times, bid, ask, F, covered = _W["m1"]  # type: ignore[misc]
        wins = _m1_windows(times, covered)
    else:
        times, bid, ask, F = _W["m5"]  # type: ignore[misc]
        wins = _m5_windows(times)
    lo, hi, months = wins[spec["window"]]
    sl = slice(int(np.searchsorted(times, lo)), int(np.searchsorted(times, hi)))
    trig = confluence.triggers(F)[spec["trigger"]]
    allowed = _session(F, spec["session"]) & ~_release_block(times)
    atr = np.concatenate([[np.nan], F["atr_15m"][:-1]])
    cfg = sim.SimConfig(
        stop_k=spec["stop_k"],
        target_r=spec["target_r"],
        commission_rt=spec["commission"],
        max_hold=240 if tf == "m1" else 48,
        cooldown=15 if tf == "m1" else 3,
    )
    res = sim.simulate(times[sl], bid[sl], ask[sl], trig[sl], atr[sl], allowed[sl], cfg)
    row = metrics(res["trades"], res["net_pnl"], res["max_dd"], res["halted"], months)
    row["min_lot_skips"] = res["min_lot_skips"]
    return {**spec, **row}


def _engine_gate(
    times15: np.ndarray, Ffast: dict, tfast: np.ndarray, gate: str | None, covered: list[str] | None, hours: bool
) -> dict[str, np.ndarray] | None:
    n = times15.shape[0]
    buy = np.ones(n)
    sell = np.ones(n)
    if gate is not None:
        gb, gs = confluence.gates(Ffast)[gate]
        k = np.searchsorted(tfast, times15, side="left") - 1  # last fast bar opened before the 15m bar
        fresh = (k >= 0) & ((times15 - tfast[np.maximum(k, 0)]) <= 10 * 60)
        kk = np.maximum(k, 0)
        buy *= fresh & np.asarray(gb)[kk]
        sell *= fresh & np.asarray(gs)[kk]
    if covered is not None:
        days = set(covered)
        on = np.array([datetime.fromtimestamp(int(x), tz=UTC).date().isoformat() in days for x in times15])
        buy *= on
        sell *= on
    if hours:
        ok = ~np.isin((times15 // 3600) % 24, HOURS)
        buy *= ok
        sell *= ok
    if gate is None and covered is None and not hours:
        return None
    return {"buy": buy.astype(float), "sell": sell.astype(float)}


def job_engine(spec: dict) -> dict:
    times15, bid15, ask15, _ = common.bars(15)
    if spec["tf"] == "m1":
        tf_, _, _, Ff, covered = _W["m1"]  # type: ignore[misc]
        wins = _m1_windows(tf_, covered, spec.get("offset", 0))
        cov = covered
    else:
        tf_, _, _, Ff = _W["m5"]  # type: ignore[misc]
        wins = _m5_windows(times15, spec.get("offset", 0))
        cov = None
    lo, hi, months = wins[spec["window"]]
    kw = {k: v for k, v in common.BASELINE.items() if not k.startswith("_")}
    kw.update(spec.get("kw", {}))
    g = _engine_gate(times15, Ff, tf_, spec["gate"], cov, spec["hours"])
    if g is not None:
        kw["entry_gate"] = g
    costs = dukascopy_assumption()
    if spec["commission"]:
        costs = dataclasses.replace(costs, commission_per_side_per_lot=spec["commission"] / 2)
    end = datetime.fromtimestamp(hi, tz=UTC) if spec["window"] == "is" else None
    res = run_bidask_backtest(
        times15,
        bid15,
        ask15,
        costs=costs,
        starting_balance=Decimal("2000"),
        entry_not_before=datetime.fromtimestamp(lo, tz=UTC),
        entry_not_after=end,
        **kw,
    )
    trades = [t for t in res["trade_list"] if isinstance(t, dict)]
    row = metrics(trades, float(res["net_pnl"]), float(res["max_drawdown_pct_of_peak"]), bool(res["halted"]), months)
    row["min_lot_skips"] = int(res["skipped_min_lot"])
    return {
        **{k: v for k, v in spec.items() if k != "kw"},
        "kw": {k: str(v) for k, v in spec.get("kw", {}).items()},
        **row,
    }


def run(pool, fn, specs):
    return list(pool.map(fn, specs, chunksize=1))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=4)
    args = ap.parse_args()
    t0 = time.perf_counter()
    t1, _, _, covered = m1data.load()
    out: dict[str, object] = {
        "generated": datetime.now().astimezone().isoformat(timespec="seconds"),
        "m1_covered_weekdays": covered,
        "m1_split": M1_SPLIT.date().isoformat(),
        "m1_is_days": sum(d < M1_SPLIT.date().isoformat() for d in covered),
        "m1_oos_days": sum(d >= M1_SPLIT.date().isoformat() for d in covered),
        "m1_new": M1_NEW.date().isoformat(),
        "m1_new_days": sum(d >= M1_NEW.date().isoformat() for d in covered),
        "m1_source": "ASHTAR_M1_DIR day files"
        if os.environ.get("ASHTAR_M1_DIR")
        else str(m1data.M1_FILE.relative_to(m1data.ROOT)),
        "m1_bars": int(t1.shape[0]),
        "hours_block": HOURS,
        "orders_sent": False,
    }
    trig_names = list(
        confluence.triggers(
            {
                k: np.zeros(3)
                for k in (
                    "close",
                    "low",
                    "high",
                    "e9",
                    "e21",
                    "e50",
                    "nwe_mid_fast",
                    "stack_fast",
                    "stack_5m",
                    "stack_15m",
                    "bias_1h",
                    "e9_21_fast",
                )
            }
        )
    )
    gate_names = list(
        confluence.gates(
            {
                k: np.zeros(3)
                for k in (
                    "stack_fast",
                    "stack_5m",
                    "stack_15m",
                    "bias_1h",
                    "turn_fast",
                    "e9_21_fast",
                    "sma_stack_fast",
                    "close",
                    "nwe_mid_fast",
                )
            }
        )
    )
    with ProcessPoolExecutor(args.workers, initializer=init) as pool:
        for tf in ("m1", "m5"):
            specs = [
                {"tf": tf, "trigger": tr, "stop_k": s, "target_r": r, "session": se, "window": w, "commission": 7.0}
                for tr in trig_names
                for s in STOPS
                for r in TARGETS
                for se in SESSIONS
                for w in WINDOWS[tf]
            ]
            rows = run(pool, job_sim, specs)
            # $0 runs for the top 10 by in-sample $7
            key = lambda r: (r["trigger"], r["stop_k"], r["target_r"], r["session"])  # noqa: E731
            is7 = sorted((r for r in rows if r["window"] == "is"), key=lambda r: r["net_pnl"], reverse=True)[:10]
            extra = [
                {
                    **{k: r[k] for k in ("tf", "trigger", "stop_k", "target_r", "session")},
                    "window": w,
                    "commission": 0.0,
                }
                for r in is7
                for w in WINDOWS[tf]
            ]
            rows += run(pool, job_sim, extra)
            out[f"standalone_{tf}"] = rows
            out[f"standalone_{tf}_top_is"] = [key(r) for r in is7]
            print(f"{tf} standalone: {len(rows)} runs, {time.perf_counter() - t0:.0f}s", flush=True)
            especs = [
                {"tf": tf, "gate": g, "hours": h, "window": w, "commission": c}
                for g in [None, *gate_names]
                for h in (False, True)
                for w in WINDOWS[tf]
                for c in (0.0, 7.0)
            ]
            out[f"filter_{tf}"] = run(pool, job_engine, especs)
            # Held-out start-date robustness ($7): hour-block default vs the top 3 in-sample filter rows.
            is_rows = [r for r in out[f"filter_{tf}"] if r["window"] == "is" and r["commission"] == 7.0]
            top = sorted(is_rows, key=lambda r: -r["net_pnl"])[:3]
            cands = {(None, True), *((r["gate"], r["hours"]) for r in top)}
            rspecs = [
                {"tf": tf, "gate": g, "hours": h, "window": "oos", "commission": 7.0, "offset": o}
                for g, h in sorted(cands, key=str)
                for o in OFFSETS
            ]
            out[f"robust_{tf}"] = run(pool, job_engine, rspecs)
            print(f"{tf} filters done, {time.perf_counter() - t0:.0f}s", flush=True)
        mspecs = [
            {"tf": "m5", "gate": None, "hours": h, "window": w, "commission": c, "kw": {"band_mult": m}}
            for m in (2.0, 2.25, 2.5, 2.75, 3.0, 3.5)
            for h in (False, True)
            for w in ("is", "oos")
            for c in (0.0, 7.0)
        ]
        out["band_mult"] = run(pool, job_engine, mspecs)
    out["elapsed_seconds"] = round(time.perf_counter() - t0, 1)
    (HERE / "m1_confluence.json").write_text(json.dumps(out, indent=1, default=str))
    print("done", out["elapsed_seconds"], flush=True)


if __name__ == "__main__":
    main()
