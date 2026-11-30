"""Adaptive / 2h-bias / NY-open / risk-progression grid on Dukascopy XAUUSD.

Real on-disk bid/ask file only. No orders, no broker. Defaults are the
recommended 15m / mult 2.5 / CT-half / E2-1h / 3.5% / 27% halt / half-risk ON
setup with 1h+4h HyperTrend unless a variant overrides them.
"""
from __future__ import annotations

import dataclasses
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

from ashtar_bot.historical_backtest import (  # noqa: E402
    DEFAULT_BACKTEST_HALT_FRACTION,
    DEFAULT_BACKTEST_RISK_FRACTION,
    dukascopy_assumption,
    run_bidask_backtest,
)
from ashtar_bot.htf import aggregate_closed  # noqa: E402
from ashtar_bot.historical_backtest import _mid_candles  # noqa: E402
from ashtar_bot.timeframes import aggregate_bidask  # noqa: E402

DATA = Path("/workspace/ashtar/extracted/data/dukascopy/xauusd_m5_bidask.npz")
META = Path("/workspace/ashtar/extracted/data/dukascopy/xauusd_m5_bidask.meta.json")
OUT = Path("/workspace/ashtar/extracted/reports/adaptive_grid.json")
BALANCE = Decimal("2000")
ENTRY_START = datetime(2025, 11, 9, tzinfo=UTC)
SPLIT = datetime(2026, 5, 10, tzinfo=UTC)
COMMISSION_ROUND_TURN = 7.0
_PACK: dict[str, object] = {}

# Single-change variants on top of the new default. The default itself is included.
VARIANTS: list[dict] = [
    {"id": "default", "group": "baseline"},
    {"id": "halt-25-check", "group": "baseline", "halt_fraction": Decimal("0.25")},
    {"id": "htf-1h+2h", "group": "htf", "mode": "1h+2h"},
    {"id": "htf-2h", "group": "htf", "mode": "2h"},
    {"id": "htf-vol", "group": "htf", "htf_select": "vol"},
    {"id": "htf-ema-stack", "group": "htf", "htf_select": "ema_stack"},
    {"id": "htf-agree", "group": "htf", "htf_select": "agree"},
    {"id": "ny-skip-930-1000", "group": "ny", "ny_open_mode": "skip_930_1000"},
    {"id": "ny-skip-800-1000", "group": "ny", "ny_open_mode": "skip_800_1000"},
    {"id": "ny-flow-1h", "group": "ny", "ny_open_mode": "flow_1h"},
    {"id": "ny-flow-open15", "group": "ny", "ny_open_mode": "flow_open15"},
    {"id": "reg-vol-skip-ct", "group": "regime", "regime_mode": "vol_skip_ct"},
    {"id": "reg-vol-half-size", "group": "regime", "regime_mode": "vol_half_size"},
    {"id": "reg-vol-wider-stop", "group": "regime", "regime_mode": "vol_wider_stop"},
    {"id": "risk-add-after-loss", "group": "risk", "risk_progress": "add_after_loss"},
    {"id": "risk-add-after-win", "group": "risk", "risk_progress": "add_after_win"},
    {"id": "risk-half-after-2-losses", "group": "risk", "risk_progress": "half_after_2_losses"},
    {"id": "risk-equity-ma20", "group": "risk", "risk_progress": "equity_ma20"},
]


def _init() -> None:
    packed = np.load(DATA)
    times, bid, ask, removed = _tradable(packed["time"], packed["bid"], packed["ask"])
    t15, b15, a15, dropped15 = aggregate_bidask(times, bid, ask, "15m")
    candles = _mid_candles(t15, b15, a15)
    bars_2h = aggregate_closed(candles, 120, 15)
    bars_1h = aggregate_closed(candles, 60, 15)
    def expected(minutes: int) -> int:
        seen: set[int] = set()
        span = minutes * 60
        for stamp in t15.tolist():
            seen.add(int(stamp) - (int(stamp) % span))
        return len(seen)

    _PACK.update(
        t15=t15, b15=b15, a15=a15, dropped15=int(dropped15), removed=removed,
        n_1h=len(bars_1h), n_2h=len(bars_2h),
        dropped_2h=expected(120) - len(bars_2h),
        dropped_1h=expected(60) - len(bars_1h),
    )


def _metrics(result: dict, start: float) -> dict:
    trades = [t for t in result["trade_list"] if isinstance(t, dict)]
    pnls = [float(t["pnl"]) for t in trades]
    wins = [p for p in pnls if p >= 0.005]
    losses = [p for p in pnls if p <= -0.005]
    gw, gl = sum(wins), abs(sum(losses))
    net = float(result["net_pnl"])
    largest_loss = 0.0 if not pnls else min(pnls)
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
        "skipped_filter": int(result["skipped_filter"]),
        "skipped_ema": int(result["skipped_ema"]),
        "skipped_min_lot": int(result["skipped_min_lot"]),
        "skipped_daily": int(result["skipped_daily"]),
        "skipped_session": int(result["skipped_session"]),
        "skipped_flow": int(result.get("skipped_flow") or 0),
        "max_consecutive_losses": _losing_streak(pnls),
        "largest_single_loss": round(largest_loss, 2),
        "counter_trend_trades": sum(1 for t in trades if t.get("counter_trend")),
        "orders_sent": False,
    }


def _call(spec: dict) -> dict:
    times, bid, ask = _PACK["t15"], _PACK["b15"], _PACK["a15"]
    costs = dukascopy_assumption()
    if spec.get("commission"):
        costs = dataclasses.replace(
            costs,
            commission_per_side_per_lot=COMMISSION_ROUND_TURN / 2,
            label=costs.label + f" OVERRIDE: commission ${COMMISSION_ROUND_TURN}/lot round turn (assumed).",
        )
    window = spec.get("window", "full")
    not_before = ENTRY_START if window in {"full", "h1"} else SPLIT
    not_after = SPLIT if window == "h1" else None
    kwargs = dict(
        mode=spec.get("mode", "1h+4h"),
        costs=costs,
        starting_balance=BALANCE,
        entry_not_before=not_before,
        entry_not_after=not_after,
        bar_minutes=15,
        risk_fraction=Decimal(str(spec.get("risk_fraction", DEFAULT_BACKTEST_RISK_FRACTION))),
        trailing_halt=True,
        soft_throttle=True,
        daily_cap_fraction=Decimal("0.10"),
        precheck_daily_stop=True,
        skip_ny_open=False,
        halt_fraction=Decimal(str(spec.get("halt_fraction", DEFAULT_BACKTEST_HALT_FRACTION))),
        band_mult=2.5,
        counter_trend="half",
        ema_mode="E2",
        ema_source="1h",
        near_touch_atr=0.0,
        entry_bar_breach="skip",  # reports before refinement cycle 2 used the optimistic rule
        release_times=(),  # and had no release skip (pinned off)
        ny_open_mode=spec.get("ny_open_mode", "off"),
        htf_select=spec.get("htf_select", "fixed"),
        regime_mode=spec.get("regime_mode", "off"),
        risk_progress=spec.get("risk_progress", "off"),
    )
    result = run_bidask_backtest(times, bid, ask, **kwargs)
    row = {k: spec[k] for k in ("id", "group") if k in spec}
    row.update({"window": window, "commission": bool(spec.get("commission")), "overrides": {
        k: str(spec[k]) for k in spec if k not in {"id", "group", "window", "commission"}
    }})
    row.update(_metrics(result, float(BALANCE)))
    return row


def _expand(variants: list[dict]) -> list[dict]:
    specs = []
    for variant in variants:
        specs.append(dict(variant, window="full"))
        specs.append(dict(variant, window="full", commission=True))
        specs.append(dict(variant, window="h1"))
        specs.append(dict(variant, window="h2"))
    return specs


def _bundle(rows: list[dict], variants: list[dict]) -> list[dict]:
    by: dict[str, dict] = {}
    for row in rows:
        bucket = by.setdefault(row["id"], {"id": row["id"], "group": row.get("group"), "overrides": row.get("overrides")})
        if row["window"] == "full" and not row["commission"]:
            bucket["full"] = row
        elif row["window"] == "full" and row["commission"]:
            bucket["with_commission"] = row
        elif row["window"] == "h1":
            bucket["first_half"] = row
        elif row["window"] == "h2":
            bucket["second_half"] = row
    return [by[item["id"]] for item in variants]


def main() -> None:
    started = time.perf_counter()
    _init()
    with ProcessPoolExecutor(max_workers=6, initializer=_init) as pool:
        main_rows = list(pool.map(_call, _expand(VARIANTS)))
        bundled = _bundle(main_rows, VARIANTS)

        def h1_score(item: dict) -> tuple:
            h1 = item["first_half"]
            full = item["full"]
            # Prefer H1 profit, then not-halted, then lower H1 DD.
            return (
                not h1["halted"],
                not full["halted"],
                h1["net_pnl"] or 0,
                -(h1["max_drawdown_pct_of_peak"] or 99),
            )

        # Choose at most one idea from each group using H1 only (except baseline).
        picks: dict[str, str] = {}
        for group in ("htf", "ny", "regime", "risk"):
            candidates = [item for item in bundled if item["group"] == group]
            default = next(item for item in bundled if item["id"] == "default")
            better = [
                item for item in candidates
                if (item["first_half"]["net_pnl"] > default["first_half"]["net_pnl"]
                    and not item["first_half"]["halted"]
                    and item["first_half"]["max_drawdown_pct_of_peak"] <= 27)
            ]
            if better:
                better.sort(key=h1_score, reverse=True)
                picks[group] = better[0]["id"]
        combo_overrides: dict = {"id": "combo-h1-picks", "group": "combo"}
        mapping = {
            "htf-1h+2h": {"mode": "1h+2h"},
            "htf-2h": {"mode": "2h"},
            "htf-vol": {"htf_select": "vol"},
            "htf-ema-stack": {"htf_select": "ema_stack"},
            "htf-agree": {"htf_select": "agree"},
            "ny-skip-930-1000": {"ny_open_mode": "skip_930_1000"},
            "ny-skip-800-1000": {"ny_open_mode": "skip_800_1000"},
            "ny-flow-1h": {"ny_open_mode": "flow_1h"},
            "ny-flow-open15": {"ny_open_mode": "flow_open15"},
            "reg-vol-skip-ct": {"regime_mode": "vol_skip_ct"},
            "reg-vol-half-size": {"regime_mode": "vol_half_size"},
            "reg-vol-wider-stop": {"regime_mode": "vol_wider_stop"},
            "risk-add-after-loss": {"risk_progress": "add_after_loss"},
            "risk-add-after-win": {"risk_progress": "add_after_win"},
            "risk-half-after-2_losses": {"risk_progress": "half_after_2_losses"},
            "risk-half-after-2-losses": {"risk_progress": "half_after_2_losses"},
            "risk-equity-ma20": {"risk_progress": "equity_ma20"},
        }
        for picked in picks.values():
            combo_overrides.update(mapping[picked])
        combos = [combo_overrides] if picks else []
        # A conservative pre-declared combo (not chosen from full-year results):
        # skip counter-trend in high vol, follow 1h only at the NY open, cut risk after two losses.
        combos.append({
            "id": "combo-conservative",
            "group": "combo",
            "regime_mode": "vol_skip_ct",
            "ny_open_mode": "flow_1h",
            "risk_progress": "half_after_2_losses",
        })
        combo_rows = list(pool.map(_call, _expand(combos))) if combos else []

    combo_bundled = _bundle(combo_rows, combos) if combos else []
    all_items = bundled + combo_bundled
    t15 = _PACK["t15"]
    meta = json.loads(META.read_text())
    default = next(item for item in bundled if item["id"] == "default")
    payload = {
        "orders_sent": False,
        "broker_connection": False,
        "data_kind": "historical",
        "source": meta.get("source"),
        "instrument": "XAUUSD",
        "starting_balance": float(BALANCE),
        "entry_start": ENTRY_START.isoformat(),
        "split_at_utc": SPLIT.isoformat(),
        "first_bar_15m": datetime.fromtimestamp(int(t15[0]), tz=UTC).isoformat(),
        "last_bar_15m": datetime.fromtimestamp(int(t15[-1]), tz=UTC).isoformat(),
        "entry_bars_15m": int(t15.shape[0]),
        "incomplete_15m_dropped": _PACK["dropped15"],
        "closed_1h_bars": _PACK["n_1h"],
        "incomplete_1h_dropped": _PACK["dropped_1h"],
        "closed_2h_bars": _PACK["n_2h"],
        "incomplete_2h_dropped": _PACK["dropped_2h"],
        "default": {
            "entries": "15m",
            "band_mult": 2.5,
            "counter_trend": "half",
            "ema": "E2 on closed 1h bars",
            "risk": "3.5%",
            "halt": "27% trailing peak, half-risk ON after 12.5% drop",
            "bias": "closed 1h+4h HyperTrend",
        },
        "h1_picks": picks,
        "commission": f"${COMMISSION_ROUND_TURN}/lot round turn (assumed, not a GatesFX quote)",
        "assumptions": dukascopy_assumption().label,
        "elapsed_seconds": round(time.perf_counter() - started, 1),
        "rows": all_items,
    }
    OUT.write_text(json.dumps(payload, indent=2, default=str))
    print("wrote", OUT, "in", payload["elapsed_seconds"], "s; h1_picks", picks)
    for item in all_items:
        f, c, h1, h2 = item["full"], item["with_commission"], item["first_half"], item["second_half"]
        print(
            f"{item['id']:28} n={f['trades']:3} {f['wins']}/{f['losses']} wr={f['win_rate']} "
            f"net={f['net_pnl']:9} dd={f['max_drawdown_pct_of_peak']}% ${f['max_drawdown']} "
            f"pf={f['profit_factor']} halt={f['halted_at']} cl={f['max_consecutive_losses']} "
            f"worst={f['largest_single_loss']} comm={c['net_pnl']} "
            f"H1={h1['net_pnl']}({h1['trades']},dd={h1['max_drawdown_pct_of_peak']}) "
            f"H2={h2['net_pnl']}({h2['trades']},dd={h2['max_drawdown_pct_of_peak']})",
            flush=True,
        )


if __name__ == "__main__":
    main()
