"""Offline research grid: counter-trend half size, band mult, EMA 25/50/100/250 confluence,
15m vs 1h entries. Real Dukascopy XAUUSD bid/ask file on disk only. No orders, no broker."""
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
from run_explorer_grid import _downsample, _losing_streak, _pct_label, _tradable  # noqa: E402

from ashtar_bot.historical_backtest import dukascopy_assumption, run_bidask_backtest  # noqa: E402
from ashtar_bot.timeframes import aggregate_bidask  # noqa: E402

DATA = Path("/workspace/ashtar/extracted/data/dukascopy/xauusd_m5_bidask.npz")
META = Path("/workspace/ashtar/extracted/data/dukascopy/xauusd_m5_bidask.meta.json")
OUT = Path("/workspace/ashtar/extracted/reports/ema_ct_grid.json")
BALANCE = Decimal("2000")
ENTRY_START = datetime(2025, 11, 9, tzinfo=UTC)
SPLIT = datetime(2026, 5, 10, tzinfo=UTC)  # ~half of the year; a Sunday before the 22:00 UTC open
COMMISSION_ROUND_TURN = 7.0  # $ per 1.0 lot round turn (3.50 per side) - assumption
_PACK: dict[str, object] = {}

EMA_VARIANTS = {
    "none": ("none", "entry"),
    "E1": ("E1", "entry"),
    "E2": ("E2", "entry"),
    "E3": ("E3", "entry"),
    "E1-1h": ("E1", "1h"),
    "E2-1h": ("E2", "1h"),
    "E3-1h": ("E3", "1h"),
}


def _init() -> None:
    packed = np.load(DATA)
    times, bid, ask, removed = _tradable(packed["time"], packed["bid"], packed["ask"])
    for tf in ("15m", "1h"):
        t, b, a, dropped = aggregate_bidask(times, bid, ask, tf)
        _PACK[tf] = (t, b, a, int(dropped))
    _PACK["removed"] = removed


def _metrics(result: dict, times: np.ndarray, start: float, with_curve: bool = False) -> dict:
    trades = [t for t in result["trade_list"] if isinstance(t, dict)]
    pnls = [float(t["pnl"]) for t in trades]
    wins = [p for p in pnls if p >= 0.005]
    losses = [p for p in pnls if p <= -0.005]
    gw, gl = sum(wins), abs(sum(losses))
    ct = [float(t["pnl"]) for t in trades if t.get("counter_trend")]
    net = float(result["net_pnl"])
    row = {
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
        "ambiguous_bars": int(result["ambiguous_bars"]),
        "max_consecutive_losses": _losing_streak(pnls),
        "counter_trend_trades": len(ct),
        "counter_trend_win_rate": None if not ct else round(sum(1 for p in ct if p >= 0.005) / len(ct), 4),
        "counter_trend_net": round(sum(ct), 2),
        "orders_sent": False,
    }
    if with_curve:
        row["equity"] = _downsample(times, [float(v) for v in result["equity_curve"]])
    return row


def run_one(spec: dict) -> dict:
    tf = spec["tf"]
    times, bid, ask, _ = _PACK[tf]
    mode_name, source = EMA_VARIANTS[spec["ema"]]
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
    result = run_bidask_backtest(
        times, bid, ask,
        mode="1h+4h" if tf == "15m" else "4h",
        costs=costs,
        starting_balance=BALANCE,
        entry_not_before=not_before,
        entry_not_after=not_after,
        bar_minutes=15 if tf == "15m" else 60,
        risk_fraction=Decimal(spec["risk"]),
        trailing_halt=True,
        soft_throttle=True,
        daily_cap_fraction=Decimal("0.10"),
        precheck_daily_stop=True,
        skip_ny_open=False,
        halt_fraction=Decimal(spec["halt"]),
        band_mult=float(spec["mult"]),
        counter_trend=spec["ct"],
        ema_mode=mode_name,
        ema_source=source,
        ema_near_atr=0.5,
        near_touch_atr=0.0,
        entry_bar_breach="skip",  # reports before refinement cycle 2 used the optimistic rule
        release_times=(),  # and had no release skip (pinned off)
    )
    row = dict(spec)
    row.update(_metrics(result, times, float(BALANCE), with_curve=spec.get("curve", False)))
    if window == "full" and not spec.get("commission"):
        # Same run, P&L split by entry time (equity carries over; not an independent restart).
        h1 = h2 = 0.0
        n1 = n2 = 0
        for t in result["trade_list"]:
            if datetime.fromisoformat(str(t["entry_time"])) < SPLIT:
                h1 += float(t["pnl"]); n1 += 1
            else:
                h2 += float(t["pnl"]); n2 += 1
        row["in_run_split"] = {"first_half_trades": n1, "first_half_net": round(h1, 2),
                               "second_half_trades": n2, "second_half_net": round(h2, 2)}
    return row


def _vid(s: dict) -> str:
    return f"{s['tf']}/m{s['mult']}/{'ct-half' if s['ct'] == 'half' else 'ct-skip'}/{s['ema']}"


def main() -> None:
    started = time.perf_counter()
    _init()
    grid = []
    for tf in ("15m", "1h"):
        emas = list(EMA_VARIANTS) if tf == "15m" else ["none", "E1", "E2", "E3"]
        for mult in ("3", "2.5"):
            for ct in ("skip", "half"):
                for e in emas:
                    if e.startswith("E3") and ct == "skip":
                        continue  # E3 only gates counter-trend trades; with skip it equals "none"
                    grid.append({"tf": tf, "mult": mult, "ct": ct, "ema": e, "risk": "0.035", "halt": "0.25"})
    for s in grid:
        s["variant"] = _vid(s)
    with ProcessPoolExecutor(max_workers=6, initializer=_init) as pool:
        main_rows = list(pool.map(run_one, [dict(s, curve=True) for s in grid]))
        # Commission and independent half-year restarts for every grid row (cheap).
        extra_specs = []
        for s in grid:
            extra_specs.append(dict(s, commission=True))
            extra_specs.append(dict(s, window="h1"))
            extra_specs.append(dict(s, window="h2"))
            for risk, halt in (("0.025", "0.20"), ("0.05", "0.30")):
                extra_specs.append(dict(s, risk=risk, halt=halt))
                extra_specs.append(dict(s, risk=risk, halt=halt, commission=True))
        extra_rows = list(pool.map(run_one, extra_specs))
    by_key: dict[str, dict] = {r["variant"]: r for r in main_rows}
    for r in main_rows:
        r["profiles"] = {}
    for r in extra_rows:
        base = by_key[r["variant"]]
        prof = f"{_pct_label(r['risk'])}/{_pct_label(r['halt'])}/half-on"
        if r.get("window") in {"h1", "h2"}:
            base.setdefault("split", {})["first_half" if r["window"] == "h1" else "second_half"] = r
        elif r.get("commission") and r["risk"] == "0.035":
            base["with_commission"] = r
        else:
            entry = base["profiles"].setdefault(prof, {})
            entry["with_commission" if r.get("commission") else "no_commission"] = r
    baseline = by_key["15m/m3/ct-skip/none"]
    elig = [r for r in main_rows if not r["halted"] and r["max_drawdown_pct_of_peak"] <= 25.0
            and r["variant"] != baseline["variant"]]
    elig.sort(key=lambda r: r["net_pnl"], reverse=True)
    top3 = [r["variant"] for r in elig[:3]]
    robust = [r for r in elig if r.get("split")
              and r["split"]["first_half"]["net_pnl"] > 0 and r["split"]["second_half"]["net_pnl"] > 0
              and not r["split"]["first_half"]["halted"] and not r["split"]["second_half"]["halted"]]
    t15, b15, a15, d15 = _PACK["15m"]
    t1h, b1h, a1h, d1h = _PACK["1h"]
    payload = {
        "orders_sent": False, "broker_connection": False, "data_kind": "historical",
        "source": json.loads(META.read_text()).get("source"),
        "instrument": "XAUUSD",
        "entry_bars": {"15m": int(t15.shape[0]), "1h": int(t1h.shape[0])},
        "incomplete_dropped": {"15m": d15, "1h": d1h},
        "first_bar": datetime.fromtimestamp(int(t15[0]), tz=UTC).isoformat(),
        "last_bar_15m": datetime.fromtimestamp(int(t15[-1]), tz=UTC).isoformat(),
        "split_at_utc": SPLIT.isoformat(),
        "starting_balance": float(BALANCE),
        "definitions": {
            "bias": "15m entries: closed 1h+4h HyperTrend. 1h entries: closed 4h HyperTrend only (mode '4h').",
            "ct-half": "touch against the bias taken at 0.5x the current risk (after half-risk throttle); missing bias still skipped",
            "mult": "NWE snapshot band multiplier for entry touches (h=8)",
            "E1": "buy only if fill > EMA250, sell only if fill < EMA250 (last closed entry-TF bar)",
            "E2": "buy only if EMA25>EMA50>EMA100, sell only if EMA25<EMA50<EMA100 (last closed entry-TF bar)",
            "E3": "trend touches unchanged; counter-trend touch only if fill within 0.5x ATR(14, entry TF) of EMA 25/50/100/250",
            "-1h suffix": "same rule but EMAs computed on closed 1h bars (used for 15m entries)",
            "ema_ready": "an EMA of length L is unusable until L bars of its timeframe exist; unready blocks the entry",
            "split": "independent restarts at $2,000: first half entries before split, flattened at split; second half entries from split",
            "in_run_split": "P&L of the single full-year run split by entry time",
            "commission": f"${COMMISSION_ROUND_TURN}/lot round turn (assumed, not a GatesFX quote)",
        },
        "baseline_variant": baseline["variant"],
        "top3_by_profit_dd_le_25_not_halted": top3,
        "robust_both_halves_by_profit": [r["variant"] for r in robust],
        "assumptions": dukascopy_assumption().label,
        "elapsed_seconds": round(time.perf_counter() - started, 1),
        "rows": main_rows,
    }
    OUT.write_text(json.dumps(payload, indent=2, default=str))
    print("wrote", OUT, payload["elapsed_seconds"], "s; rows", len(main_rows))


if __name__ == "__main__":
    main()
