"""Compare E2 EMA timeframe (15m vs 30m vs 1h) on one locked 15m entry variant.

Fixed rules: 15m entries, NWE mult 2.5, counter-trend half size, E2 stack
(EMA25>50>100 for buys, reverse for sells). EMAs are read from the last closed
bar of each timeframe. Real Dukascopy XAUUSD bid/ask file only. No orders, no broker.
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
from run_explorer_grid import _losing_streak, _pct_label, _tradable  # noqa: E402

from ashtar_bot.historical_backtest import dukascopy_assumption, run_bidask_backtest  # noqa: E402
from ashtar_bot.htf import aggregate_closed  # noqa: E402
from ashtar_bot.timeframes import aggregate_bidask  # noqa: E402

DATA = Path("/workspace/ashtar/extracted/data/dukascopy/xauusd_m5_bidask.npz")
META = Path("/workspace/ashtar/extracted/data/dukascopy/xauusd_m5_bidask.meta.json")
OUT = Path("/workspace/ashtar/extracted/reports/ema_tf_compare.json")
BALANCE = Decimal("2000")
ENTRY_START = datetime(2025, 11, 9, tzinfo=UTC)
SPLIT = datetime(2026, 5, 10, tzinfo=UTC)
COMMISSION_ROUND_TURN = 7.0
EMA_SOURCES = ("15m", "30m", "1h")
PROFILES = (("0.035", "0.25"), ("0.025", "0.20"), ("0.05", "0.30"))
_PACK: dict[str, object] = {}


def _init() -> None:
    packed = np.load(DATA)
    times, bid, ask, removed = _tradable(packed["time"], packed["bid"], packed["ask"])
    t15, b15, a15, dropped15 = aggregate_bidask(times, bid, ask, "15m")
    _PACK["t15"] = t15
    _PACK["b15"] = b15
    _PACK["a15"] = a15
    _PACK["dropped15"] = int(dropped15)
    _PACK["removed"] = removed
    _PACK["raw"] = int(packed["time"].shape[0])
    mid_o = (b15[:, 0] + a15[:, 0]) / 2.0
    mid_h = (b15[:, 1] + a15[:, 1]) / 2.0
    mid_l = (b15[:, 2] + a15[:, 2]) / 2.0
    mid_c = (b15[:, 3] + a15[:, 3]) / 2.0
    from ashtar_bot.historical_backtest import _mid_candles

    candles = _mid_candles(t15, b15, a15)
    bars_30 = aggregate_closed(candles, 30, 15)
    bars_1h = aggregate_closed(candles, 60, 15)
    _PACK["n_30m"] = len(bars_30)
    _PACK["n_1h"] = len(bars_1h)
    # Count 15m bars that could not form a complete 30m/1h bucket.
    # aggregate_closed already dropped incomplete groups; report those counts by
    # comparing expected buckets from session 15m stamps vs built bars.
    def expected_buckets(minutes: int) -> int:
        seen: set[int] = set()
        span = minutes * 60
        for stamp in t15.tolist():
            seen.add(int(stamp) - (int(stamp) % span))
        return len(seen)

    _PACK["dropped_30m"] = expected_buckets(30) - len(bars_30)
    _PACK["dropped_1h"] = expected_buckets(60) - len(bars_1h)


def _metrics(result: dict, start: float) -> dict:
    trades = [t for t in result["trade_list"] if isinstance(t, dict)]
    pnls = [float(t["pnl"]) for t in trades]
    wins = [p for p in pnls if p >= 0.005]
    losses = [p for p in pnls if p <= -0.005]
    gw, gl = sum(wins), abs(sum(losses))
    ct = [float(t["pnl"]) for t in trades if t.get("counter_trend")]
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


def run_one(spec: dict) -> dict:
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
    result = run_bidask_backtest(
        times,
        bid,
        ask,
        mode="1h+4h",
        costs=costs,
        starting_balance=BALANCE,
        entry_not_before=not_before,
        entry_not_after=not_after,
        bar_minutes=15,
        risk_fraction=Decimal(spec["risk"]),
        trailing_halt=True,
        soft_throttle=True,
        daily_cap_fraction=Decimal("0.10"),
        precheck_daily_stop=True,
        skip_ny_open=False,
        halt_fraction=Decimal(spec["halt"]),
        band_mult=2.5,
        counter_trend="half",
        ema_mode="E2",
        ema_source=spec["ema_source"],
        ema_near_atr=0.5,
        near_touch_atr=0.0,
        entry_bar_breach="skip",  # reports before refinement cycle 2 used the optimistic rule
        release_times=(),  # and had no release skip (pinned off)
    )
    row = {
        "ema_source": spec["ema_source"],
        "risk": spec["risk"],
        "halt": spec["halt"],
        "profile": f"{_pct_label(spec['risk'])}/{_pct_label(spec['halt'])}/half-on",
        "window": window,
        "commission": bool(spec.get("commission")),
        "id": f"E2-{spec['ema_source']} {_pct_label(spec['risk'])}/{_pct_label(spec['halt'])}"
        + (" $7/lot" if spec.get("commission") else "")
        + ("" if window == "full" else f" {window}"),
    }
    row.update(_metrics(result, float(BALANCE)))
    if window == "full" and not spec.get("commission"):
        h1 = h2 = 0.0
        n1 = n2 = w1 = w2 = 0
        for t in result["trade_list"]:
            if datetime.fromisoformat(str(t["entry_time"])) < SPLIT:
                h1 += float(t["pnl"])
                n1 += 1
                w1 += int(float(t["pnl"]) >= 0.005)
            else:
                h2 += float(t["pnl"])
                n2 += 1
                w2 += int(float(t["pnl"]) >= 0.005)
        row["in_run_split"] = {
            "first_half_trades": n1,
            "first_half_wins": w1,
            "first_half_net": round(h1, 2),
            "second_half_trades": n2,
            "second_half_wins": w2,
            "second_half_net": round(h2, 2),
        }
    return row


def main() -> None:
    started = time.perf_counter()
    _init()
    specs: list[dict] = []
    for source in EMA_SOURCES:
        for risk, halt in PROFILES:
            specs.append({"ema_source": source, "risk": risk, "halt": halt})
            specs.append({"ema_source": source, "risk": risk, "halt": halt, "commission": True})
        # Independent half-year restarts at the main 3.5%/25% profile only,
        # and also at the other profiles so every row has H1/H2.
        for risk, halt in PROFILES:
            specs.append({"ema_source": source, "risk": risk, "halt": halt, "window": "h1"})
            specs.append({"ema_source": source, "risk": risk, "halt": halt, "window": "h2"})
    with ProcessPoolExecutor(max_workers=6, initializer=_init) as pool:
        rows = list(pool.map(run_one, specs))
    grouped: dict[str, dict] = {}
    for row in rows:
        key = f"{row['ema_source']}|{row['profile']}"
        bucket = grouped.setdefault(
            key,
            {"ema_source": row["ema_source"], "profile": row["profile"], "risk": row["risk"], "halt": row["halt"]},
        )
        if row["window"] == "full" and not row["commission"]:
            bucket["full"] = row
        elif row["window"] == "full" and row["commission"]:
            bucket["with_commission"] = row
        elif row["window"] == "h1":
            bucket["first_half"] = row
        elif row["window"] == "h2":
            bucket["second_half"] = row
    t15 = _PACK["t15"]
    meta = json.loads(META.read_text())
    payload = {
        "orders_sent": False,
        "broker_connection": False,
        "data_kind": "historical",
        "source": meta.get("source"),
        "instrument": "XAUUSD",
        "variant": "15m entries / NWE mult 2.5 / counter-trend half / E2 (EMA25>50>100 buys, reverse sells) / half-risk ON",
        "bias": "closed 1h+4h HyperTrend; counter-trend touches against that bias at 0.5x current risk",
        "ema_rule": "Last closed bar of the EMA timeframe. Not-ready EMAs block the entry. Incomplete 30m/1h buckets dropped, not filled.",
        "starting_balance": float(BALANCE),
        "entry_start": ENTRY_START.isoformat(),
        "split_at_utc": SPLIT.isoformat(),
        "first_bar_15m": datetime.fromtimestamp(int(t15[0]), tz=UTC).isoformat(),
        "last_bar_15m": datetime.fromtimestamp(int(t15[-1]), tz=UTC).isoformat(),
        "entry_bars_15m": int(t15.shape[0]),
        "incomplete_15m_dropped": _PACK["dropped15"],
        "closed_30m_bars": _PACK["n_30m"],
        "incomplete_30m_dropped": _PACK["dropped_30m"],
        "closed_1h_bars": _PACK["n_1h"],
        "incomplete_1h_dropped": _PACK["dropped_1h"],
        "commission": f"${COMMISSION_ROUND_TURN}/lot round turn (assumed, not a GatesFX quote)",
        "assumptions": dukascopy_assumption().label,
        "elapsed_seconds": round(time.perf_counter() - started, 1),
        "rows": list(grouped.values()),
    }
    OUT.write_text(json.dumps(payload, indent=2, default=str))
    print("wrote", OUT, payload["elapsed_seconds"], "s")
    for item in payload["rows"]:
        f, c, h1, h2 = item["full"], item["with_commission"], item["first_half"], item["second_half"]
        print(
            f"{item['ema_source']:4} {item['profile']:16} n={f['trades']} {f['wins']}/{f['losses']} "
            f"wr={f['win_rate']} net={f['net_pnl']} dd={f['max_drawdown_pct_of_peak']}% "
            f"pf={f['profit_factor']} halt={f['halted_at']} "
            f"sk={f['skipped_filter']}/{f['skipped_ema']}/{f['skipped_min_lot']}/{f['skipped_daily']} "
            f"cl={f['max_consecutive_losses']} comm={c['net_pnl']} H1={h1['net_pnl']} H2={h2['net_pnl']}",
            flush=True,
        )


if __name__ == "__main__":
    main()
