"""Refinement cycle 2: attack the news-spike entry-bar stop-outs. Judged on stop_out only (the engine
default since cycle 2). Default = near-touch 0.15 + E4 + the rest of the cycle-1 default. Same adoption rule
as cycle 1 (beats default after $7/lot, DD <= 27%, H2 not worse, beats default on all 7 start dates, no halt).
Real Dukascopy XAUUSD bid/ask only. No orders, no broker.

Usage: run_cycle2_grid.py stage1 | stage2
"""
from __future__ import annotations

import json
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import run_more_trades_grid as g  # noqa: E402
import run_refinement_grid as rg  # noqa: E402

from ashtar_bot.releases import HIGH_IMPACT, load_release_times  # noqa: E402

rg.CONVENTIONS = ("stop_out",)
rg.BASE_KW = {"release_times": ()}  # the pre-addendum default (release skip off) is the baseline

ALL = "all"
HIGH = "high"

SINGLES: list[tuple[str, str, dict]] = [
    ("default", "default", {}),
    ("cycle1-default(near0.1)", "reference", {"near_touch_atr": 0.1}),
    ("stop-2.15xATR(stop>=2ATR beyond band)", "stop", {"atr_multiple": 2.15}),
    ("prior-range>1.5ATR", "range", {"max_prior_range_atr": 1.5}),
    ("prior-range>2.0ATR", "range", {"max_prior_range_atr": 2.0}),
    ("prior-range>2.5ATR", "range", {"max_prior_range_atr": 2.5}),
    ("prior-range>3.0ATR", "range", {"max_prior_range_atr": 3.0}),
    ("atr-spike>1.2x", "spike", {"max_atr_spike": 1.2}),
    ("atr-spike>1.4x", "spike", {"max_atr_spike": 1.4}),
    ("atr-spike>1.6x", "spike", {"max_atr_spike": 1.6}),
    ("cooldown R2.0 K2", "cooldown", {"cooldown_range_atr": 2.0, "cooldown_bars": 2}),
    ("cooldown R2.0 K4", "cooldown", {"cooldown_range_atr": 2.0, "cooldown_bars": 4}),
    ("cooldown R2.5 K2", "cooldown", {"cooldown_range_atr": 2.5, "cooldown_bars": 2}),
    ("cooldown R2.5 K4", "cooldown", {"cooldown_range_atr": 2.5, "cooldown_bars": 4}),
    ("cooldown R2.5 K8", "cooldown", {"cooldown_range_atr": 2.5, "cooldown_bars": 8}),
    ("cooldown R3.0 K4", "cooldown", {"cooldown_range_atr": 3.0, "cooldown_bars": 4}),
    ("after-gap K2", "gap", {"skip_after_gap_bars": 2}),
    ("after-gap K4", "gap", {"skip_after_gap_bars": 4}),
    ("release-all -0/+15min", "release", {"_releases": (ALL, 0, 15)}),
    ("release-all -15/+30min", "release", {"_releases": (ALL, 15, 30)}),
    ("release-all -15/+60min", "release", {"_releases": (ALL, 15, 60)}),
    ("release-all -30/+90min", "release", {"_releases": (ALL, 30, 90)}),
    ("release-high -0/+15min", "release", {"_releases": (HIGH, 0, 15)}),
    ("release-high -15/+60min", "release", {"_releases": (HIGH, 15, 60)}),
    ("release-high -30/+90min", "release", {"_releases": (HIGH, 30, 90)}),
]


def run_one(spec: dict) -> dict:
    kw = dict(spec["kw"])
    if "_releases" in kw:
        which, before, after = kw.pop("_releases")
        kinds = HIGH_IMPACT if which == HIGH else None
        kw.update(
            release_times=load_release_times(kinds) if kinds else load_release_times(),
            release_before_minutes=before, release_after_minutes=after,
        )
    return rg.run_one(dict(spec, kw=kw))


_REL = {"_releases": (ALL, 0, 15)}
STRONG: list[tuple[str, str, dict]] = [
    ("default", "default", {}),
    ("strong-1h +0.5% risk", "strong", {"strong_setup_risk_bonus": Decimal("0.005")}),
    ("strong-1h +1.0% risk", "strong", {"strong_setup_risk_bonus": Decimal("0.01")}),
]
STAGE2: list[tuple[str, str, dict]] = [
    ("default", "default", {}),
    ("release-all -0/+15 + prior-range>2.5ATR", "combo", {**_REL, "max_prior_range_atr": 2.5}),
    ("release-all -0/+15 + atr-spike>1.6x", "combo", {**_REL, "max_atr_spike": 1.6}),
    ("release-all -0/+15 + after-gap K4", "combo", {**_REL, "skip_after_gap_bars": 4}),
    ("release-all -0/+15 + atr-spike>1.6x + after-gap K4", "combo",
     {**_REL, "max_atr_spike": 1.6, "skip_after_gap_bars": 4}),
    ("atr-spike>1.6x + prior-range>2.5ATR", "combo", {"max_atr_spike": 1.6, "max_prior_range_atr": 2.5}),
]


def stage_variants(stage: str) -> list[tuple[str, str, dict]]:
    return {"stage1": SINGLES, "stage2": STAGE2, "strong": STRONG}[stage]


def main() -> None:
    stage = sys.argv[1] if len(sys.argv) > 1 else "stage1"
    variants = stage_variants(stage)
    t0 = time.perf_counter()
    g._init()
    specs = rg.build_specs(variants)
    with ProcessPoolExecutor(max_workers=8, initializer=g._init) as pool:
        results = list(pool.map(run_one, specs, chunksize=4))
    rows = rg.summarise(variants, results)
    out = {
        "orders_sent": False, "broker_connection": False, "data_kind": "real Dukascopy XAUUSD bid/ask",
        "window": "Nov 9 2025 - Nov 8 2026, $2,000 start", "convention": "stop_out",
        "offsets_days": list(rg.OFFSETS), "commission_round_turn": g.COMMISSION_ROUND_TURN,
        "release_schedule": "data/releases/us_releases_2025_2026.csv (official public schedules)",
        "elapsed_seconds": round(time.perf_counter() - t0, 1), "rows": rows,
    }
    (rg.REPORTS / f"cycle2_grid_{stage}.json").write_text(json.dumps(out, indent=1, default=str))
    print(f"{stage}: {len(variants)} variants, {len(specs)} runs, {out['elapsed_seconds']}s")


if __name__ == "__main__":
    main()
