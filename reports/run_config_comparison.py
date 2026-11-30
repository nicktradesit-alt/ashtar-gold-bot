"""Unified realistic-test comparison of historical gold-bot configurations.

Re-runs every named configuration under identical conditions:
  - entry_bar_breach="stop_out" (a same-bar stop is booked as a loss)
  - real Dukascopy XAUUSD bid/ask, Nov 9 2025 – Nov 8 2026
  - $2,000 starting balance
  - costs at $0 and $7/lot round turn (assumed; not a GatesFX specification)

Backtest research only. No orders, no broker.

Usage: python reports/run_config_comparison.py
"""
from __future__ import annotations

import dataclasses
import json
import os
import statistics
import sys
import time
from collections import OrderedDict
from concurrent.futures import ProcessPoolExecutor
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from run_explorer_grid import _losing_streak, _tradable  # noqa: E402

from ashtar_bot.historical_backtest import dukascopy_assumption, run_bidask_backtest  # noqa: E402
from ashtar_bot.releases import HIGH_IMPACT, load_release_times  # noqa: E402
from ashtar_bot.timeframes import aggregate_bidask  # noqa: E402

REPORTS = Path(__file__).resolve().parent
ROOT = REPORTS.parent
BALANCE = Decimal("2000")
ENTRY_START = datetime(2025, 11, 9, tzinfo=UTC)
SPLIT = datetime(2026, 5, 10, tzinfo=UTC)
COMMISSION_ROUND_TURN = 7.0
MONTHS = 11.99  # Nov 9 2025 - Nov 8 2026
OFFSETS = (0, 10, 20, 30, 40, 50, 60)
DD_LIMIT = 27.0
CURRENT_ID = "current-default"
_PACK: dict[str, object] = {}

# Settings shared by every run unless a config overrides them. entry_bar_breach is
# always stop_out in this study, even for configs that were originally reported
# under the optimistic "skip" convention.
COMMON: dict[str, object] = {
    "mode": "1h+4h",
    "bar_minutes": 15,
    "band_mult": 2.5,
    "counter_trend": "half",
    "counter_trend_risk_scale": Decimal("0.5"),
    "ema_mode": "E4",
    "ema_source": "1h",
    "ema_near_atr": 0.5,
    "near_touch_atr": 0.15,
    "risk_fraction": Decimal("0.035"),
    "halt_fraction": Decimal("0.27"),
    "soft_throttle": True,
    "daily_cap_fraction": Decimal("0.10"),
    "precheck_daily_stop": True,
    "trailing_halt": True,
    "skip_ny_open": False,
    "ny_open_mode": "off",
    "htf_select": "fixed",
    "regime_mode": "off",
    "risk_progress": "off",
    "risk_progress_step": Decimal("0.01"),
    "risk_progress_cap": Decimal("0.065"),
    "atr_multiple": 2.0,
    "entry_bar_breach": "stop_out",
    "max_positions": 1,
    "same_bar_reentry": False,
    "breakeven_at": 0.0,
    "trail_start": 0.0,
    "trail_atr": 0.0,
    "partial_tp_fraction": 0.0,
    "partial_tp_at": 0.5,
    "partial_move_breakeven": False,
    "target_scale": 1.0,
    "vol_size": "off",
    "max_prior_range_atr": 0.0,
    "max_atr_spike": 0.0,
    "cooldown_range_atr": 0.0,
    "cooldown_bars": 0,
    "skip_after_gap_bars": 0,
    "release_times": (),
    "release_before_minutes": 0,
    "release_after_minutes": 15,
    "strong_setup_risk_bonus": Decimal("0"),
    # Pinned to the behaviour before the UTC hour block became the engine default (Task R6), so the
    # published config_comparison and indicator_research numbers reproduce. "current-default" here
    # therefore means the pre-R6 default.
    "block_entry_hours_utc": (),
}

# Strategy shared by the original explorer / snapshot-default family.
_EXPLORER = {
    "band_mult": 3.0,
    "counter_trend": "skip",
    "ema_mode": "none",
    "ema_source": "entry",
    "near_touch_atr": 0.0,
    "soft_throttle": False,
    "release_times": (),
}

# Pre-near-touch engine default used by the EMA / adaptive studies.
_E2 = {
    "ema_mode": "E2",
    "ema_source": "1h",
    "near_touch_atr": 0.0,
    "release_times": (),
}

# Cycle-0 / cycle-1 family (E4 on 1h). News skip is off unless a config adds it.
_E4 = {
    "ema_mode": "E4",
    "ema_source": "1h",
    "release_times": (),
}


def _data_path() -> Path:
    env = os.environ.get("ASHTAR_DUKASCOPY_NPZ")
    if env:
        return Path(env)
    candidates = [
        Path("/workspace/ashtar/extracted/data/dukascopy/xauusd_m5_bidask.npz"),
        ROOT / "data" / "dukascopy" / "xauusd_m5_bidask.npz",
    ]
    for path in candidates:
        if path.is_file():
            return path
    raise FileNotFoundError("Dukascopy XAUUSD npz not found; set ASHTAR_DUKASCOPY_NPZ")


def _rel(kind: str, before: int, after: int) -> dict[str, object]:
    times = load_release_times(HIGH_IMPACT) if kind == "high" else load_release_times()
    return {
        "release_times": times,
        "release_before_minutes": before,
        "release_after_minutes": after,
        "_release_label": f"{kind} -{before}/+{after}min",
    }


# (id, group, one-line description, overrides). Overrides are merged onto COMMON.
CONFIGS: list[tuple[str, str, str, dict]] = [
    (
        "orig-default-mult3-1h+4h",
        "explorer",
        "Original snapshot default: 15m, NWE mult 3, 1h+4h bias, CT skip, no EMA, exact touch, 2.5% risk, 25% halt, half-risk off, no news skip.",
        {**_EXPLORER, "risk_fraction": Decimal("0.025"), "halt_fraction": Decimal("0.25")},
    ),
    (
        "explorer-6/20/full",
        "explorer",
        "Explorer grid: same snapshot rules as orig-default, 6% risk, 20% halt, half-risk off. Previously reported ~75% win rate under skip accounting.",
        {**_EXPLORER, "risk_fraction": Decimal("0.06"), "halt_fraction": Decimal("0.20")},
    ),
    (
        "explorer-6/25/full",
        "explorer",
        "Explorer grid: same snapshot rules as orig-default, 6% risk, 25% halt, half-risk off. Previously reported ~75% win rate under skip accounting.",
        {**_EXPLORER, "risk_fraction": Decimal("0.06"), "halt_fraction": Decimal("0.25")},
    ),
    (
        "explorer-7/25/full",
        "explorer",
        "Explorer grid: same snapshot rules as orig-default, 7% risk, 25% halt, half-risk off. Previously reported ~75% win rate under skip accounting.",
        {**_EXPLORER, "risk_fraction": Decimal("0.07"), "halt_fraction": Decimal("0.25")},
    ),
    (
        "m2.5-ct-half-E2-1h",
        "ema",
        "Pre-near-touch engine default: mult 2.5, CT half, E2 (25>50>100) on closed 1h EMAs, exact touch, 3.5% risk, 27% halt, half-risk on, 1h+4h, no news skip.",
        {**_E2},
    ),
    (
        "m2.5-ct-half-E1-1h",
        "ema",
        "E1 variant on the E2 default base: buy only if fill > EMA250, sell only if fill < EMA250, EMAs on closed 1h bars.",
        {**_E2, "ema_mode": "E1"},
    ),
    (
        "m2.5-ct-half-E3-1h",
        "ema",
        "E3 variant on the E2 default base: trend touches unchanged; counter-trend only if fill is within 0.5x ATR of the 1h EMA stack.",
        {**_E2, "ema_mode": "E3"},
    ),
    (
        "m2.5-ct-half-E2-15m",
        "ema-source",
        "E2 stack computed on closed 15m (entry) bars instead of 1h, otherwise the E2 default base.",
        {**_E2, "ema_source": "15m"},
    ),
    (
        "m2.5-ct-half-E2-30m",
        "ema-source",
        "E2 stack computed on closed 30m bars instead of 1h, otherwise the E2 default base.",
        {**_E2, "ema_source": "30m"},
    ),
    (
        "htf-1h+2h-always",
        "htf",
        "Always use 1h+2h HyperTrend bias, on the E2 default base.",
        {**_E2, "mode": "1h+2h"},
    ),
    (
        "htf-dynamic-vol",
        "htf",
        "Dynamic 1h+2h: use 1h+2h when the last closed 1h ATR is at/above the 70th percentile of the last 50 1h ATRs, else 1h+4h. E2 default base.",
        {**_E2, "htf_select": "vol"},
    ),
    (
        "htf-dynamic-ema-stack",
        "htf",
        "Dynamic 1h+2h: use 1h+2h when 2h HyperTrend agrees with the 1h EMA 25/50/100 stack, else 1h+4h. E2 default base.",
        {**_E2, "htf_select": "ema_stack"},
    ),
    (
        "htf-dynamic-agree",
        "htf",
        "Dynamic 1h+2h: use 1h+2h when 1h and 2h HyperTrend already agree, else 1h+4h. E2 default base.",
        {**_E2, "htf_select": "agree"},
    ),
    (
        "ny-skip-930-1000",
        "ny",
        "Skip new entries 9:30–10:00 America/New_York, on the E2 default base.",
        {**_E2, "ny_open_mode": "skip_930_1000"},
    ),
    (
        "ny-skip-800-1000",
        "ny",
        "Skip new entries 8:00–10:00 America/New_York, on the E2 default base.",
        {**_E2, "ny_open_mode": "skip_800_1000"},
    ),
    (
        "ny-flow-1h",
        "ny",
        "9:30 flow: skip counter-trend touches 9:30–10:30 ET, on the E2 default base.",
        {**_E2, "ny_open_mode": "flow_1h"},
    ),
    (
        "ny-flow-open15",
        "ny",
        "9:30 flow: wait for the 9:30 ET 15-minute bar to close, then 9:45–10:30 ET only trade in that bar's direction. E2 default base.",
        {**_E2, "ny_open_mode": "flow_open15"},
    ),
    (
        "reg-vol-skip-ct",
        "regime",
        "High-vol skip counter-trend (1h ATR at/above the 70th percentile of the last 50), on the E2 default base.",
        {**_E2, "regime_mode": "vol_skip_ct"},
    ),
    (
        "reg-vol-half-size",
        "regime",
        "High-vol half size (same high-vol definition), on the E2 default base.",
        {**_E2, "regime_mode": "vol_half_size"},
    ),
    (
        "risk-add-after-loss",
        "risk",
        "Raise risk by 1% after each loss, cap 6.5%, reset after a win. E2 default base.",
        {**_E2, "risk_progress": "add_after_loss"},
    ),
    (
        "risk-add-after-win",
        "risk",
        "Raise risk by 1% after each win, cap 6.5%, reset after a loss. E2 default base.",
        {**_E2, "risk_progress": "add_after_win"},
    ),
    (
        "risk-half-after-2-losses",
        "risk",
        "Cut risk in half after two consecutive losses until a win. E2 default base.",
        {**_E2, "risk_progress": "half_after_2_losses"},
    ),
    (
        "risk-equity-ma20",
        "risk",
        "Equity-curve filter: halve risk when cash equity is below the average equity of the last 20 closed trades. E2 default base.",
        {**_E2, "risk_progress": "equity_ma20"},
    ),
    (
        "combo-ema-stack+add-after-loss",
        "combo",
        "Adaptive-grid H1 combo: dynamic ema-stack HTF plus +1% risk after each loss (cap 6.5%). E2 default base.",
        {**_E2, "htf_select": "ema_stack", "risk_progress": "add_after_loss"},
    ),
    (
        "near-0.1-E4",
        "near",
        "Cycle-0/1 default: near-touch 0.10 x ATR, E4 (EMA25>50 buys, reverse sells) on 1h, no news skip, otherwise modern risk (3.5%/27%/half-on, CT half, mult 2.5, 1h+4h).",
        {**_E4, "near_touch_atr": 0.1},
    ),
    (
        "near-0.15-E4",
        "near",
        "Cycle-1 adopted setting: near-touch 0.15 x ATR, E4 on 1h, no news skip.",
        {**_E4, "near_touch_atr": 0.15},
    ),
    (
        "near-0.2-E4",
        "near",
        "Wider near-touch 0.20 x ATR, E4 on 1h, no news skip.",
        {**_E4, "near_touch_atr": 0.2},
    ),
    (
        "partial-50pct-at-0.5",
        "exit",
        "Take 50% of the position off once price has travelled 0.5 of the way to the target. Base: near 0.15 + E4, no news skip.",
        {**_E4, "near_touch_atr": 0.15, "partial_tp_fraction": 0.5, "partial_tp_at": 0.5},
    ),
    (
        "current-default",
        "default",
        "Current engine default: near-touch 0.15 x ATR, E4 on 1h, news skip all-releases 0/+15 min, mult 2.5, CT half, 3.5% risk, 27% halt, half-risk on, 1h+4h, stop_out.",
        {**_E4, "near_touch_atr": 0.15, **_rel("all", 0, 15)},
    ),
    (
        "current+partial-50pct-at-0.5",
        "exit",
        "Current default plus 50% partial take-profit at 0.5 of the way to the target.",
        {**_E4, "near_touch_atr": 0.15, **_rel("all", 0, 15), "partial_tp_fraction": 0.5, "partial_tp_at": 0.5},
    ),
    (
        "release-all-0/+15",
        "release",
        "Same as current-default (all scheduled US releases, 0 minutes before / 15 after). Included so the release family is complete.",
        {**_E4, "near_touch_atr": 0.15, **_rel("all", 0, 15)},
    ),
    (
        "release-all-15/+30",
        "release",
        "News skip all-releases, 15 minutes before / 30 after, on the near-0.15 + E4 base.",
        {**_E4, "near_touch_atr": 0.15, **_rel("all", 15, 30)},
    ),
    (
        "release-all-15/+60",
        "release",
        "News skip all-releases, 15 minutes before / 60 after, on the near-0.15 + E4 base.",
        {**_E4, "near_touch_atr": 0.15, **_rel("all", 15, 60)},
    ),
    (
        "release-all-30/+90",
        "release",
        "News skip all-releases, 30 minutes before / 90 after, on the near-0.15 + E4 base.",
        {**_E4, "near_touch_atr": 0.15, **_rel("all", 30, 90)},
    ),
    (
        "release-high-0/+15",
        "release",
        "News skip high-impact only (NFP, CPI, FOMC, PPI, retail sales), 0/+15 min, on the near-0.15 + E4 base.",
        {**_E4, "near_touch_atr": 0.15, **_rel("high", 0, 15)},
    ),
    (
        "release-high-15/+60",
        "release",
        "News skip high-impact only, 15/+60 min, on the near-0.15 + E4 base.",
        {**_E4, "near_touch_atr": 0.15, **_rel("high", 15, 60)},
    ),
    (
        "release-high-30/+90",
        "release",
        "News skip high-impact only, 30/+90 min, on the near-0.15 + E4 base.",
        {**_E4, "near_touch_atr": 0.15, **_rel("high", 30, 90)},
    ),
]


SETTING_KEYS = [
    "mode",
    "bar_minutes",
    "band_mult",
    "counter_trend",
    "ema_mode",
    "ema_source",
    "near_touch_atr",
    "risk_fraction",
    "halt_fraction",
    "soft_throttle",
    "ny_open_mode",
    "htf_select",
    "regime_mode",
    "risk_progress",
    "atr_multiple",
    "entry_bar_breach",
    "partial_tp_fraction",
    "partial_tp_at",
    "release_label",
    "release_before_minutes",
    "release_after_minutes",
]


def _merged(overrides: dict) -> dict[str, object]:
    kw = {**COMMON, **overrides}
    return kw


def _settings_public(overrides: dict) -> dict[str, object]:
    kw = _merged(overrides)
    label = kw.pop("_release_label", None)
    times = kw.get("release_times")
    if label:
        release_label = str(label)
    elif times:
        release_label = f"custom ({len(times)} timestamps)"  # type: ignore[arg-type]
    else:
        release_label = "off"
    out: dict[str, object] = {}
    for key in SETTING_KEYS:
        if key == "release_label":
            out[key] = release_label
            continue
        value = kw[key]
        out[key] = str(value) if isinstance(value, Decimal) else value
    return out


def _backtest_kwargs(overrides: dict) -> dict[str, object]:
    kw = _merged(overrides)
    kw.pop("_release_label", None)
    return kw


def _init() -> None:
    packed = np.load(_data_path())
    times, bid, ask, removed = _tradable(packed["time"], packed["bid"], packed["ask"])
    t15, b15, a15, dropped = aggregate_bidask(times, bid, ask, "15m")
    _PACK["15m"] = (t15, b15, a15)
    _PACK["removed"] = removed
    _PACK["dropped15"] = int(dropped)
    _PACK["raw"] = int(packed["time"].shape[0])
    _PACK["tradable"] = int(times.shape[0])


def _r_list(trades: list[dict]) -> list[float]:
    out = []
    for trade in trades:
        risk_cash = float(trade["stop_distance"]) * float(trade["lots"]) * 100.0
        out.append(float(trade["pnl"]) / risk_cash if risk_cash > 0 else 0.0)
    return out


FULL_MONTHS = ["2025-12"] + [f"2026-{month:02d}" for month in range(1, 11)]
# Alias configs are listed for completeness but omitted from the top-10 / award lines
# so the same settings are not ranked twice.
ALIASES = {"release-all-0/+15": "current-default"}

def _monthly(trades: list[dict], start: float) -> dict[str, object]:
    pnl: OrderedDict[str, float] = OrderedDict()
    count: dict[str, int] = {}
    for trade in sorted(trades, key=lambda item: str(item["exit_time"])):
        key = str(trade["exit_time"])[:7]
        pnl[key] = pnl.get(key, 0.0) + float(trade["pnl"])
        count[key] = count.get(key, 0) + 1
    months = list(pnl.keys())
    for key in FULL_MONTHS:
        if key not in pnl:
            months.append(key)
    months = sorted(set(months))
    rows = []
    equity = start
    for key in months:
        value = pnl.get(key, 0.0)
        rows.append(
            {
                "month": key,
                "trades": count.get(key, 0),
                "pnl": round(value, 2),
                "start_equity": round(equity, 2),
                "pct": round(100 * value / equity, 2) if equity > 0 else None,
            }
        )
        equity += value
    values = [float(pnl.get(key, 0.0)) for key in FULL_MONTHS]
    stats = {
        "months": len(values),
        "median": round(statistics.median(values), 2),
        "worst": round(min(values), 2),
        "best": round(max(values), 2),
        "pct_profitable": round(100 * sum(value > 0 for value in values) / len(values), 1),
    }
    return {"rows": rows, "full11": stats}


def _metrics(result: dict, start: float) -> dict[str, object]:
    trades = [trade for trade in result["trade_list"] if isinstance(trade, dict)]
    pnls = [float(trade["pnl"]) for trade in trades]
    wins = [pnl for pnl in pnls if pnl >= 0.005]
    losses = [pnl for pnl in pnls if pnl <= -0.005]
    gross_win, gross_loss = sum(wins), abs(sum(losses))
    net = float(result["net_pnl"])
    r_values = _r_list(trades)
    return {
        "trades": len(trades),
        "trades_per_month": round(len(trades) / MONTHS, 1),
        "wins": len(wins),
        "losses": len(losses),
        "win_rate": None if not trades else round(len(wins) / len(trades), 4),
        "net_pnl": round(net, 2),
        "net_return_pct": round(net / start * 100, 2),
        "ending_equity": round(float(result["ending_equity"]), 2),
        "max_drawdown": round(float(result["max_drawdown"]), 2),
        "max_drawdown_pct_of_peak": round(float(result["max_drawdown_pct_of_peak"]) * 100, 2),
        "profit_factor": None if gross_loss == 0 else round(gross_win / gross_loss, 3),
        "avg_r": None if not r_values else round(sum(r_values) / len(r_values), 3),
        "total_r": round(sum(r_values), 1),
        "worst_loss": round(min(pnls), 2) if pnls else 0.0,
        "halted": bool(result["halted"]),
        "halted_at": result.get("halted_at"),
        "skipped_min_lot": int(result.get("skipped_min_lot") or 0),
        "skipped_ema": int(result.get("skipped_ema") or 0),
        "skipped_filter": int(result.get("skipped_filter") or 0),
        "skipped_daily": int(result.get("skipped_daily") or 0),
        "max_consecutive_losses": _losing_streak(pnls),
        "monthly": _monthly(trades, start),
        "orders_sent": False,
    }


def run_one(spec: dict) -> dict:
    times, bid, ask = _PACK["15m"]  # type: ignore[misc]
    costs = dukascopy_assumption()
    if spec["commission"]:
        costs = dataclasses.replace(costs, commission_per_side_per_lot=COMMISSION_ROUND_TURN / 2)
    start = ENTRY_START + timedelta(days=spec["offset"])
    end = None
    if spec["window"] == "h1":
        end = SPLIT
    elif spec["window"] == "h2":
        start = SPLIT
    result = run_bidask_backtest(
        times,  # type: ignore[arg-type]
        bid,  # type: ignore[arg-type]
        ask,  # type: ignore[arg-type]
        costs=costs,
        starting_balance=BALANCE,
        entry_not_before=start,
        entry_not_after=end,
        **_backtest_kwargs(spec["kw"]),
    )
    row = {
        "id": spec["id"],
        "window": spec["window"],
        "commission": bool(spec["commission"]),
        "offset": spec["offset"],
    }
    row.update(_metrics(result, float(BALANCE)))
    return row


def _expand() -> list[dict]:
    specs: list[dict] = []
    for config_id, _group, _desc, overrides in CONFIGS:
        for commission in (False, True):
            specs.append(
                {"id": config_id, "kw": overrides, "window": "full", "commission": commission, "offset": 0}
            )
        for window in ("h1", "h2"):
            specs.append(
                {"id": config_id, "kw": overrides, "window": window, "commission": True, "offset": 0}
            )
        for offset in OFFSETS:
            if offset == 0:
                continue
            specs.append(
                {"id": config_id, "kw": overrides, "window": "full", "commission": True, "offset": offset}
            )
    return specs


def _bundle(rows: list[dict]) -> list[dict]:
    by: dict[str, dict] = {}
    for config_id, group, desc, overrides in CONFIGS:
        by[config_id] = {
            "id": config_id,
            "group": group,
            "description": desc,
            "settings": _settings_public(overrides),
            "starts": [],
        }
    for row in rows:
        item = by[row["id"]]
        if row["window"] == "full" and not row["commission"] and row["offset"] == 0:
            item["full_0"] = row
        elif row["window"] == "full" and row["commission"] and row["offset"] == 0:
            item["full_7"] = row
        elif row["window"] == "h1":
            item["h1_7"] = row
        elif row["window"] == "h2":
            item["h2_7"] = row
        if row["window"] == "full" and row["commission"]:
            item["starts"].append(
                {
                    "offset": row["offset"],
                    "net_pnl": row["net_pnl"],
                    "max_drawdown_pct_of_peak": row["max_drawdown_pct_of_peak"],
                    "halted": row["halted"],
                    "trades": row["trades"],
                }
            )
    current_starts = {s["offset"]: s["net_pnl"] for s in by[CURRENT_ID]["starts"]}
    out = []
    for config_id, _group, _desc, _overrides in CONFIGS:
        item = by[config_id]
        item["starts"] = sorted(item["starts"], key=lambda s: s["offset"])
        pnls = [s["net_pnl"] for s in item["starts"]]
        item["start_median_7"] = round(statistics.median(pnls), 2) if pnls else None
        item["starts_beating_current"] = sum(
            1 for s in item["starts"] if s["net_pnl"] > current_starts.get(s["offset"], float("-inf"))
        )
        item["eligible"] = (
            not item["full_7"]["halted"] and item["full_7"]["max_drawdown_pct_of_peak"] <= DD_LIMIT
        )
        # Drop bulky per-run copies of trade-month rows from the start-0 objects we already keep;
        # monthly detail stays on full_0 / full_7 only.
        out.append(item)
    return out


def _money(value: object) -> str:
    if value is None:
        return "—"
    number = float(value)
    sign = "+" if number > 0 else ""
    return f"{sign}${number:,.0f}" if abs(number) >= 100 else f"{sign}${number:,.2f}"


def _pct(value: object, digits: int = 1) -> str:
    if value is None:
        return "—"
    return f"{float(value):.{digits}f}%"


def _wr(value: object) -> str:
    if value is None:
        return "—"
    return f"{float(value) * 100:.1f}%"


def _halt(row: dict) -> str:
    if not row.get("halted"):
        return "no"
    when = row.get("halted_at") or ""
    return f"yes ({when[:10]})" if when else "yes"


def _write_markdown(items: list[dict], payload: dict) -> str:
    unique = [item for item in items if item["id"] not in ALIASES]
    eligible = [item for item in unique if item["eligible"]]
    by_profit = sorted(eligible, key=lambda item: item["full_7"]["net_pnl"], reverse=True)
    by_steady = sorted(
        eligible,
        key=lambda item: (
            item["full_7"]["monthly"]["full11"]["pct_profitable"] or 0,
            item["full_7"]["net_pnl"],
        ),
        reverse=True,
    )
    by_r = sorted(
        [item for item in eligible if item["full_7"]["avg_r"] is not None],
        key=lambda item: (item["full_7"]["avg_r"], item["full_7"]["net_pnl"]),
        reverse=True,
    )
    winner = by_profit[0] if by_profit else None
    current = next(item for item in items if item["id"] == CURRENT_ID)

    lines: list[str] = []
    a = lines.append
    a("# Gold-bot configuration comparison (realistic backtest)")
    a("")
    a("Backtest research only. No orders were sent and no broker was contacted.")
    a("")
    a("## Conditions (identical for every config)")
    a("")
    a("- Instrument / data: real Dukascopy XAUUSD bid/ask, requested window Nov 9 2025 – Nov 8 2026 UTC.")
    a("- Starting balance: $2,000.")
    a("- Accounting: `entry_bar_breach=\"stop_out\"` (if the entry bar already reaches the stop, the trade is booked as a loss at the stop). Earlier explorer / EMA / adaptive reports used the optimistic `skip` convention; those published numbers will not match this file.")
    a("- Costs: $0, and a **$7/lot round-turn commission assumption** (charged $3.50 per side per lot) on top of the file's own bid/ask spread.")
    a("- Contract-size assumption (labelled, **not** a GatesFX specification): 1:100 leverage, 100 oz per 1.0 lot, 0.01 minimum lot, tick 0.01 worth $1 per 1.0 lot. See `dukascopy_assumption()` in `src/ashtar_bot/historical_backtest.py`.")
    a("- Daily loss cap: 10% of equity at the start of each UTC day (a new entry is skipped if its stop would use more than the remainder).")
    a("- Year split for H1/H2: May 10 2026 00:00 UTC. H1 and H2 figures below are after the $7/lot assumption.")
    a("- 7 start dates: entries begin 0, 10, 20, 30, 40, 50 and 60 days after Nov 9 2025; median and beat-count use the $7/lot full-window run at each start.")
    a("- Monthly stats use the 11 full UTC exit months Dec 2025 – Oct 2026 (Nov 2025 and Nov 2026 are partial and are excluded from the median / worst / % profitable figures).")
    a("- Trades/month = closed trades in the full window divided by 11.99.")
    a("")
    a("## Ranking rules")
    a("")
    a(f"- **Overall (this study):** highest full-window backtest profit after the $7/lot assumption, among configs with peak drawdown ≤ {DD_LIMIT:.0f}% and not halted.")
    a("- **Best by steadiness:** highest share of those 11 full months with profit after $7/lot, among the same eligible set (ties broken by $7 profit).")
    a("- **Best by avg R:** highest average R after $7/lot, among the same eligible set (ties broken by $7 profit).")
    a("- These are one-year backtest ranks on this file, not a forecast and not a live result.")
    a("")

    if winner is None:
        a("No configuration was eligible (every run halted or exceeded the 27% drawdown cap).")
        a("")
    else:
        w7 = winner["full_7"]
        c7 = current["full_7"]
        a("## Overall winner on this backtest")
        a("")
        a(
            f"**`{winner['id']}`** was first among eligible configs, with backtest profit after $7/lot of "
            f"{_money(w7['net_pnl'])} (win rate {_wr(w7['win_rate'])}, {w7['trades_per_month']} trades/month, "
            f"max DD {w7['max_drawdown_pct_of_peak']:.1f}%, avg R {w7['avg_r']}, "
            f"{w7['monthly']['full11']['pct_profitable']}% of full months profitable after $7/lot)."
        )
        a("")
        if winner["id"] == CURRENT_ID:
            a("That is the current engine default.")
            near02 = next((item for item in items if item["id"] == "near-0.2-E4"), None)
            if near02 is not None:
                a(
                    f"`near-0.2-E4` was the next unique eligible config ({_money(near02['full_7']['net_pnl'])} after $7/lot, "
                    f"{near02['full_7']['trades_per_month']} trades/month). Its 7-start median after $7/lot was "
                    f"{_money(near02['start_median_7'])} and it beat the current default on {near02['starts_beating_current']} of 7 starts. "
                    f"It is not adopted here."
                )
        else:
            a(
                f"The current engine default (`{CURRENT_ID}`) backtested at "
                f"{_money(c7['net_pnl'])} after $7/lot, max DD {c7['max_drawdown_pct_of_peak']:.1f}%, "
                f"halted={c7['halted']}. This study does **not** change the engine default."
            )
        a("")
        if by_steady:
            s = by_steady[0]
            a(
                f"**Best by steadiness:** `{s['id']}` — {s['full_7']['monthly']['full11']['pct_profitable']}% of "
                f"full months profitable after $7/lot (median month {_money(s['full_7']['monthly']['full11']['median'])}, "
                f"worst month {_money(s['full_7']['monthly']['full11']['worst'])})."
            )
        if by_r:
            r = by_r[0]
            a(
                f"**Best by avg R:** `{r['id']}` — average R {r['full_7']['avg_r']} after $7/lot "
                f"(total R {r['full_7']['total_r']})."
            )
        a("")

    a("## Top 10 eligible configs (ranked by backtest profit after $7/lot)")
    a("")
    a(
        "| Rank | Config | Trades/mo | WR | Profit $0 | Profit $7 | Max DD | Halted | PF | Avg R | Worst loss | "
        "Mo. median $7 | Worst month $7 | % profitable months $7 | H1 $7 | H2 $7 | 7-start median $7 | Starts > current |"
    )
    a("|---:|---|---:|---:|---:|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    top = by_profit[:10]
    for index, item in enumerate(top, start=1):
        a(_table_row(index, item))
    if not top:
        a("| — | *(none eligible)* | | | | | | | | | | | | | | | | |")
    a("")
    n_unique = sum(1 for item in items if item["id"] not in ALIASES)
    a(f"{len(eligible)} of {n_unique} unique configs were eligible (not halted, max DD ≤ {DD_LIMIT:.0f}%). `release-all-0/+15` is an alias of `current-default` and is omitted from this table.")
    a("")
    notable = [item for item in items if (not item["eligible"]) and item["group"] == "explorer"]
    if notable:
        a("### Notable ineligible explorer runs")
        a("")
        a("These are the old 6–7% risk explorer settings that previously showed ~75% win rates under optimistic `skip` accounting. Under `stop_out` they still print a large dollar P&L on this file, but each one hits its trailing halt, so they are excluded from the ranks.")
        a("")
        for item in notable:
            f7 = item["full_7"]
            a(
                f"- `{item['id']}`: backtest profit after $7/lot {_money(f7['net_pnl'])}, "
                f"max DD {f7['max_drawdown_pct_of_peak']:.1f}%, halted {_halt(f7)}, "
                f"{f7['trades_per_month']} trades/month, WR {_wr(f7['win_rate'])}."
            )
        a("")

    a("## All configurations")
    a("")
    a("Rows are ordered as in the script (not by rank). Ineligible rows are marked in the Halted / Max DD columns; they are excluded from the ranks above.")
    a("")
    a(
        "| Config | Group | Trades/mo | WR | Profit $0 | Profit $7 | Max DD | Halted | PF | Avg R | Worst loss | "
        "Mo. median $7 | Worst month $7 | % profitable months $7 | H1 $7 | H2 $7 | 7-start median $7 | Starts > current | Eligible |"
    )
    a("|---|---|---:|---:|---:|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|")
    for item in items:
        a(_table_row(None, item, extra=item["eligible"]))
    a("")

    a("## Pinned settings")
    a("")
    a("Every run also has `entry_bar_breach=stop_out`, 15-minute entries, daily cap 10%, trailing halt, and the Dukascopy contract-size assumption above. Only the fields that define the strategy are listed here.")
    a("")
    for item in items:
        s = item["settings"]
        a(f"### `{item['id']}` ({item['group']})")
        a("")
        a(item["description"])
        a("")
        a(
            f"- bias `{s['mode']}` / htf_select `{s['htf_select']}`; NWE mult {s['band_mult']}; "
            f"counter-trend `{s['counter_trend']}`; EMA `{s['ema_mode']}` on `{s['ema_source']}`; "
            f"near-touch {s['near_touch_atr']} x ATR"
        )
        a(
            f"- risk {float(s['risk_fraction'])*100:.1f}% of equity, halt {float(s['halt_fraction'])*100:.0f}%, "
            f"half-risk after 12.5% peak drop `{'on' if s['soft_throttle'] else 'off'}`; "
            f"stop {s['atr_multiple']} x ATR"
        )
        extras = []
        if s["ny_open_mode"] != "off":
            extras.append(f"ny_open_mode `{s['ny_open_mode']}`")
        if s["regime_mode"] != "off":
            extras.append(f"regime_mode `{s['regime_mode']}`")
        if s["risk_progress"] != "off":
            extras.append(f"risk_progress `{s['risk_progress']}`")
        if float(s["partial_tp_fraction"]) > 0:
            extras.append(f"partial TP {float(s['partial_tp_fraction'])*100:.0f}% at {s['partial_tp_at']} of the way to target")
        extras.append(f"news skip `{s['release_label']}`")
        a("- " + "; ".join(extras))
        a("")

    a("## NAS100 and scalper results")
    a("")
    a("Placeholder: the NAS100 CFD backtest and the 1-minute / 5-minute gold scalper comparison are being run in separate worktrees. Append their labelled backtest numbers here when those reports land. They are not part of this gold 15-minute ranking.")
    a("")

    a("## Caveats")
    a("")
    a("- One year of XAUUSD data (with 26 unexpected gaps in the Dukascopy file). Results can change on other years and other start dates; the 7-start column is a first check, not a walk-forward over multiple years.")
    a("- Spread is the file's bid and ask. The $7/lot commission is an assumption, not a verified GatesFX fee. Live fills, slippage and contract specs will differ.")
    a("- Near-touch entries assume a limit resting just inside the band is filled when the bar's ask/bid reaches that level.")
    a("- `release-all-0/+15` is the same settings as `current-default` and is listed so the release-skip family is complete; it is omitted from the top-10 table.")
    a("- Adding a per-lot commission changes cash equity and therefore lot size, the daily cap and the half-risk / halt path. A few rows (for example `release-high-15/+60` and `orig-default-mult3-1h+4h`) have a higher full-window P&L after the $7/lot assumption than at $0. That is path dependence, not a fee rebate.")
    a("- This task does not change the engine default or arm the bot.")
    a("")
    a("## How to reproduce")
    a("")
    a("```bash")
    a("python reports/run_config_comparison.py")
    a("```")
    a("")
    a(
        f"Elapsed {payload['elapsed_seconds']}s. "
        f"{payload['n_configs']} configs, {payload['n_runs']} backtest runs. "
        f"First 15m bar {payload['first_bar_15m']}, last 15m bar {payload['last_bar_15m']}."
    )
    a("")
    return "\n".join(lines)


def _table_row(rank: int | None, item: dict, extra: bool | None = None) -> str:
    f0, f7 = item["full_0"], item["full_7"]
    month = f7["monthly"]["full11"]
    cells = [
        str(rank) if rank is not None else item["id"],
    ]
    if rank is not None:
        cells.append(f"`{item['id']}`")
    else:
        cells.append(item["group"])
        cells[0] = f"`{item['id']}`"
    cells.extend(
        [
            f"{f7['trades_per_month']:.1f}",
            _wr(f7["win_rate"]),
            _money(f0["net_pnl"]),
            _money(f7["net_pnl"]),
            f"{f7['max_drawdown_pct_of_peak']:.1f}%",
            _halt(f7),
            "—" if f7["profit_factor"] is None else f"{f7['profit_factor']:.2f}",
            "—" if f7["avg_r"] is None else f"{f7['avg_r']:.3f}",
            _money(f7["worst_loss"]),
            _money(month["median"]),
            _money(month["worst"]),
            _pct(month["pct_profitable"]),
            _money(item["h1_7"]["net_pnl"]),
            _money(item["h2_7"]["net_pnl"]),
            _money(item["start_median_7"]),
            str(item["starts_beating_current"]),
        ]
    )
    if extra is not None:
        cells.append("yes" if extra else "no")
    return "| " + " | ".join(cells) + " |"


def _slim_run(row: dict) -> dict:
    keep = dict(row)
    monthly = keep.get("monthly")
    if isinstance(monthly, dict):
        keep["monthly"] = {"full11": monthly.get("full11"), "rows": monthly.get("rows")}
    return keep


def main() -> None:
    ids = [config_id for config_id, *_ in CONFIGS]
    if len(ids) != len(set(ids)):
        raise SystemExit(f"duplicate config ids: {ids}")
    if CURRENT_ID not in ids:
        raise SystemExit(f"missing {CURRENT_ID}")
    t0 = time.perf_counter()
    _init()
    specs = _expand()
    workers = min(8, os.cpu_count() or 4)
    with ProcessPoolExecutor(max_workers=workers, initializer=_init) as pool:
        results = list(pool.map(run_one, specs, chunksize=2))
    items = _bundle(results)
    times, bid, ask = _PACK["15m"]  # type: ignore[misc]
    payload = {
        "orders_sent": False,
        "broker_connection": False,
        "data_kind": "historical",
        "source": "https://datafeed.dukascopy.com/datafeed/XAUUSD",
        "instrument": "XAUUSD",
        "window": "Nov 9 2025 - Nov 8 2026, $2,000 start",
        "convention": "stop_out",
        "commission_round_turn_usd": COMMISSION_ROUND_TURN,
        "commission_note": "ASSUMPTION, not a verified GatesFX fee: $7/lot round turn ($3.50 per side).",
        "assumptions": dukascopy_assumption().label,
        "starting_balance": float(BALANCE),
        "split_at_utc": SPLIT.isoformat(),
        "offsets_days": list(OFFSETS),
        "months_divisor": MONTHS,
        "dd_limit_pct": DD_LIMIT,
        "ranking": (
            "Among configs with max DD <= 27% and not halted on the full-window $7 run: "
            "overall = highest net_pnl after $7/lot; steadiness = highest % of 11 full months profitable after $7; "
            "avg_r = highest average R after $7. All figures are backtests."
        ),
        "first_bar_15m": datetime.fromtimestamp(int(times[0]), tz=UTC).isoformat(),
        "last_bar_15m": datetime.fromtimestamp(int(times[-1]), tz=UTC).isoformat(),
        "raw_m5_bars": _PACK["raw"],
        "session_bars_used": _PACK["tradable"],
        "entry_bars_15m": int(times.shape[0]),
        "incomplete_15m_dropped": _PACK["dropped15"],
        "n_configs": len(CONFIGS),
        "n_runs": len(specs),
        "elapsed_seconds": round(time.perf_counter() - t0, 1),
        "nas100_placeholder": "Append separately; not run in this script.",
        "scalper_placeholder": "Append separately; not run in this script.",
        "rows": [
            {
                **{k: v for k, v in item.items() if k not in {"full_0", "full_7", "h1_7", "h2_7"}},
                "full_0": _slim_run(item["full_0"]),
                "full_7": _slim_run(item["full_7"]),
                "h1_7": {k: item["h1_7"][k] for k in ("trades", "win_rate", "net_pnl", "max_drawdown_pct_of_peak", "halted", "avg_r") if k in item["h1_7"]},
                "h2_7": {k: item["h2_7"][k] for k in ("trades", "win_rate", "net_pnl", "max_drawdown_pct_of_peak", "halted", "avg_r") if k in item["h2_7"]},
            }
            for item in items
        ],
    }
    (REPORTS / "config_comparison.json").write_text(json.dumps(payload, indent=1, default=str))
    (REPORTS / "config_comparison.md").write_text(_write_markdown(items, payload))
    print(f"wrote config_comparison.md/.json in {payload['elapsed_seconds']}s "
          f"configs={payload['n_configs']} runs={payload['n_runs']}")
    eligible = [item for item in items if item["eligible"] and item["id"] not in ALIASES]
    by_profit = sorted(eligible, key=lambda item: item["full_7"]["net_pnl"], reverse=True)
    print("top eligible after $7/lot:")
    for item in by_profit[:10]:
        f7 = item["full_7"]
        print(f"  {item['id']:40} {_money(f7['net_pnl']):>10}  DD {f7['max_drawdown_pct_of_peak']:.1f}%  "
              f"WR {_wr(f7['win_rate'])}  t/mo {f7['trades_per_month']}")


if __name__ == "__main__":
    main()
