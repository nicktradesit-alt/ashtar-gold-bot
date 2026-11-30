"""Variants that should add trades: near-touch tolerance, smaller mult, 5m entries, second
position, same-bar re-entry, relaxed filters, and combinations. Real Dukascopy XAUUSD only.
Baseline = engine default (15m / 2.5 / CT half / E2-1h / 3.5% / 27% / half-on / 1h+4h).
No orders, no broker."""
from __future__ import annotations

import dataclasses
import itertools
import json
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from run_explorer_grid import _losing_streak, _tradable  # noqa: E402

from ashtar_bot.historical_backtest import dukascopy_assumption, run_bidask_backtest  # noqa: E402
from ashtar_bot.timeframes import aggregate_bidask  # noqa: E402

DATA = Path("/workspace/ashtar/extracted/data/dukascopy/xauusd_m5_bidask.npz")
OUT = Path("/workspace/ashtar/extracted/reports/more_trades_grid.json")
BALANCE = Decimal("2000")
ENTRY_START = datetime(2025, 11, 9, tzinfo=UTC)
SPLIT = datetime(2026, 5, 10, tzinfo=UTC)
COMMISSION_ROUND_TURN = 7.0
MONTHS = 11.99  # Nov 9 2025 - Nov 8 2026
_PACK: dict[str, tuple] = {}

# The PREVIOUS engine default, pinned explicitly so this study stays reproducible after the default changed.
BASE_KW = {"near_touch_atr": 0.0, "ema_mode": "E2", "entry_bar_breach": "skip", "release_times": ()}

# (id, conflict-group, overrides). tf="5m" switches entry bars. Everything else is a run_bidask_backtest kwarg.
SINGLES = [
    ("near-0.1", "near", {"near_touch_atr": 0.1}),
    ("near-0.2", "near", {"near_touch_atr": 0.2}),
    ("near-0.3", "near", {"near_touch_atr": 0.3}),
    ("near-0.5", "near", {"near_touch_atr": 0.5}),
    ("mult-2.25", "mult", {"band_mult": 2.25}),
    ("mult-2.0", "mult", {"band_mult": 2.0}),
    ("5m-entries", "tf", {"tf": "5m"}),
    ("2pos-full-risk", "second", {"max_positions": 2}),
    ("2pos-half-risk", "second", {"max_positions": 2, "second_position_risk_scale": 0.5}),
    ("same-bar-reentry", "reentry", {"same_bar_reentry": True}),
    ("bias-1h-only", "mode", {"mode": "1h"}),
    ("bias-1h+2h", "mode", {"mode": "1h+2h"}),
    ("ema-E2ct", "ema", {"ema_mode": "E2ct"}),
    ("ema-E4-25>50", "ema", {"ema_mode": "E4"}),
    ("ema-E1-250", "ema", {"ema_mode": "E1"}),
    ("ema-none", "ema", {"ema_mode": "none"}),
]


def _init() -> None:
    packed = np.load(DATA)
    times, bid, ask, _removed = _tradable(packed["time"], packed["bid"], packed["ask"])
    t15, b15, a15, _ = aggregate_bidask(times, bid, ask, "15m")
    _PACK["15m"] = (t15, b15, a15)
    _PACK["5m"] = (times, bid, ask)


def _r_list(trades: list[dict]) -> list[float]:
    out = []
    for t in trades:
        risk_cash = float(t["stop_distance"]) * float(t["lots"]) * 100.0
        out.append(float(t["pnl"]) / risk_cash if risk_cash > 0 else 0.0)
    return out


def _avg_r(trades: list[dict]) -> float | None:
    rs = _r_list(trades)
    return None if not rs else round(sum(rs) / len(rs), 3)


def _total_r(trades: list[dict]) -> float:
    return round(sum(_r_list(trades)), 1)


def _metrics(result: dict, start: float) -> dict:
    trades = [t for t in result["trade_list"] if isinstance(t, dict)]
    pnls = [float(t["pnl"]) for t in trades]
    wins = [p for p in pnls if p >= 0.005]
    losses = [p for p in pnls if p <= -0.005]
    gw, gl = sum(wins), abs(sum(losses))
    net = float(result["net_pnl"])
    return {
        "trades": len(trades),
        "wins": len(wins),
        "losses": len(losses),
        "win_rate": None if not trades else round(len(wins) / len(trades), 4),
        "net_pnl": round(net, 2),
        "net_return_pct": round(net / start * 100, 2),
        "max_drawdown": round(float(result["max_drawdown"]), 2),
        "max_drawdown_pct_of_peak": round(float(result["max_drawdown_pct_of_peak"]) * 100, 2),
        "profit_factor": None if gl == 0 else round(gw / gl, 3),
        "halted": bool(result["halted"]),
        "halted_at": result.get("halted_at"),
        "skipped_min_lot": int(result["skipped_min_lot"]),
        "skipped_ema": int(result["skipped_ema"]),
        "skipped_filter": int(result["skipped_filter"]),
        "skipped_daily": int(result["skipped_daily"]),
        "max_consecutive_losses": _losing_streak(pnls),
        "largest_single_loss": round(min(pnls), 2) if pnls else 0.0,
        "counter_trend_trades": sum(1 for t in trades if t.get("counter_trend")),
        "avg_r": _avg_r(trades),
        "total_r": _total_r(trades),
        "orders_sent": False,
    }


def _call(spec: dict) -> dict:
    kw = {} if spec["kw"].get("__engine_default") else dict(BASE_KW)
    kw.update(spec["kw"])
    kw.pop("__engine_default", None)
    tf = kw.pop("tf", "15m")
    times, bid, ask = _PACK[tf]
    costs = dukascopy_assumption()
    if spec.get("commission"):
        costs = dataclasses.replace(costs, commission_per_side_per_lot=COMMISSION_ROUND_TURN / 2)
    window = spec["window"]
    if "second_position_risk_scale" in kw:
        kw["second_position_risk_scale"] = Decimal(str(kw["second_position_risk_scale"]))
    result = run_bidask_backtest(
        times, bid, ask,
        costs=costs,
        starting_balance=BALANCE,
        entry_not_before=ENTRY_START if window in {"full", "h1"} else SPLIT,
        entry_not_after=SPLIT if window == "h1" else None,
        bar_minutes=15 if tf == "15m" else 5,
        **kw,
    )
    row = {"id": spec["id"], "window": window, "commission": bool(spec.get("commission"))}
    row.update(_metrics(result, float(BALANCE)))
    return row


def _expand(variants: list[dict]) -> list[dict]:
    specs = []
    for v in variants:
        for window, commission in (("full", False), ("full", True), ("h1", False), ("h2", False)):
            specs.append({"id": v["id"], "kw": v["kw"], "window": window, "commission": commission})
    return specs


def _bundle(rows: list[dict], variants: list[dict]) -> list[dict]:
    by: dict[str, dict] = {v["id"]: {"id": v["id"], "group": v.get("group"), "overrides": {k: str(x) for k, x in v["kw"].items()}} for v in variants}
    for r in rows:
        b = by[r["id"]]
        if r["window"] == "full" and not r["commission"]:
            b["full"] = r
            b["trades_per_month"] = round(r["trades"] / MONTHS, 1)
        elif r["window"] == "full":
            b["with_commission"] = r
        elif r["window"] == "h1":
            b["first_half"] = r
        else:
            b["second_half"] = r
    return [by[v["id"]] for v in variants]


def _promising(item: dict, base: dict) -> bool:
    f, c, h2 = item["full"], item["with_commission"], item["second_half"]
    return (
        not f["halted"]
        and f["max_drawdown_pct_of_peak"] <= 27.0
        and c["net_pnl"] > base["with_commission"]["net_pnl"]
        and h2["net_pnl"] >= base["second_half"]["net_pnl"]
    )


def main() -> None:
    started = time.perf_counter()
    _init()
    variants = [
        {"id": "baseline", "group": "baseline", "kw": {}},
        {"id": "NEW-ENGINE-DEFAULT", "group": "default", "kw": {"__engine_default": True, "near_touch_atr": 0.1, "entry_bar_breach": "skip", "release_times": ()}},  # pinned: the cycle-0 default (near 0.1 + E4)
    ] + [{"id": i, "group": g, "kw": kw} for i, g, kw in SINGLES]
    with ProcessPoolExecutor(max_workers=6, initializer=_init) as pool:
        singles = _bundle(list(pool.map(_call, _expand(variants))), variants)
        base = singles[0]
        ok = [s for s in singles[2:] if _promising(s, base)]
        ok.sort(key=lambda s: s["with_commission"]["net_pnl"], reverse=True)
        print("promising singles:", [s["id"] for s in ok], flush=True)
        # Combinations: pairs from different conflict groups among the top promising singles, plus top-3/top-4 stacks.
        top = ok[:7]
        meta = {i: (g, kw) for i, g, kw in SINGLES}
        combos: list[dict] = []
        seen: set[tuple] = set()

        def add(ids: tuple[str, ...]) -> None:
            groups = [meta[i][0] for i in ids]
            if len(set(groups)) != len(groups) or tuple(sorted(ids)) in seen:
                return
            seen.add(tuple(sorted(ids)))
            kw: dict = {}
            for i in ids:
                kw.update(meta[i][1])
            combos.append({"id": "+".join(ids), "group": "combo", "kw": kw})

        names = [s["id"] for s in top]
        for a, b in itertools.combinations(names, 2):
            add((a, b))
        for trio in itertools.combinations(names[:5], 3):
            add(trio)
        if len(names) >= 4:
            add(tuple(names[:4]))
        combo_items = _bundle(list(pool.map(_call, _expand(combos))), combos) if combos else []
    all_items = singles + combo_items
    payload = {
        "orders_sent": False,
        "broker_connection": False,
        "data_kind": "historical",
        "window": "Nov 9 2025 - Nov 8 2026, $2,000 start",
        "months": MONTHS,
        "split_at_utc": SPLIT.isoformat(),
        "commission": f"${COMMISSION_ROUND_TURN}/lot round turn (assumed)",
        "baseline_rules": "15m / mult 2.5 / counter-trend half / E2 on 1h EMAs / 3.5% risk / 27% halt / half-risk on / 1h+4h bias",
        "promising_singles": [s["id"] for s in ok],
        "elapsed_seconds": round(time.perf_counter() - started, 1),
        "rows": all_items,
    }
    OUT.write_text(json.dumps(payload, indent=2, default=str))
    print("wrote", OUT, payload["elapsed_seconds"], "s")


if __name__ == "__main__":
    main()
