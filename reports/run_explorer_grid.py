"""Offline risk/shutoff grid on the on-disk Dukascopy XAUUSD file. No orders are sent."""
from __future__ import annotations

import json
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

import numpy as np

from ashtar_bot.historical_backtest import dukascopy_assumption, run_bidask_backtest
from ashtar_bot.timeframes import aggregate_bidask

DATA = Path("/workspace/ashtar/extracted/data/dukascopy/xauusd_m5_bidask.npz")
META = Path("/workspace/ashtar/extracted/data/dukascopy/xauusd_m5_bidask.meta.json")
OUT = Path("/workspace/ashtar/extracted/reports/explorer_grid.json")
BALANCE = Decimal("2000")
ENTRY_START = datetime(2025, 11, 9, tzinfo=UTC)
RISKS = ("0.01", "0.025", "0.03", "0.035", "0.05", "0.06", "0.07")
HALTS = ("0.20", "0.25", "0.30")
# Shared packed bars live in a module-level cache inside each worker after init.
_PACK: dict[str, object] = {}


def _in_gold_session(stamp: int) -> bool:
    moment = datetime.fromtimestamp(stamp, tz=UTC)
    weekday = moment.weekday()
    minute = moment.hour * 60 + moment.minute
    if weekday == 5:
        return False
    if weekday == 6 and minute < 22 * 60:
        return False
    if weekday == 4 and minute >= 22 * 60:
        return False
    return True


def _tradable(times, bid, ask):
    session = np.fromiter((_in_gold_session(int(stamp)) for stamp in times), dtype=bool, count=times.shape[0])
    flat = (bid[:, 1] == bid[:, 2]) & (ask[:, 1] == ask[:, 2])
    same = np.zeros(times.shape[0], dtype=bool)
    same[1:] = (bid[1:, 3] == bid[:-1, 3]) & (ask[1:, 3] == ask[:-1, 3])
    repeated = session & flat & same
    keep = session & ~repeated
    return times[keep], bid[keep], ask[keep], {
        "weekend_close": int((~session).sum()),
        "repeated_quote": int(repeated.sum()),
    }


def _init_worker() -> None:
    packed = np.load(DATA)
    times, bid, ask, removed = _tradable(packed["time"], packed["bid"], packed["ask"])
    bars_t, bars_b, bars_a, dropped = aggregate_bidask(times, bid, ask, "15m")
    _PACK["times"] = bars_t
    _PACK["bid"] = bars_b
    _PACK["ask"] = bars_a
    _PACK["removed"] = removed
    _PACK["dropped"] = int(dropped)
    _PACK["raw"] = int(packed["time"].shape[0])
    _PACK["tradable"] = int(times.shape[0])


def _pct_label(value: str) -> str:
    number = Decimal(value) * 100
    text = format(number, "f").rstrip("0").rstrip(".")
    return f"{text}%"


def _losing_streak(pnls: list[float]) -> int:
    streak = 0
    worst = 0
    for pnl in pnls:
        if pnl <= -0.005:
            streak += 1
            worst = max(worst, streak)
        else:
            streak = 0
    return worst


def _downsample(times: np.ndarray, curve: list[float], n: int = 40) -> list[dict[str, object]]:
    length = len(curve)
    if length == 0:
        return []
    if length <= n:
        idxs = list(range(length))
    else:
        idxs = [round(i * (length - 1) / (n - 1)) for i in range(n)]
        # keep first/last exact and unique, preserving order
        cleaned: list[int] = []
        for index in idxs:
            if not cleaned or index != cleaned[-1]:
                cleaned.append(index)
        if cleaned[0] != 0:
            cleaned[0] = 0
        if cleaned[-1] != length - 1:
            cleaned[-1] = length - 1
        idxs = cleaned
    label_at = {idxs[round(j * (len(idxs) - 1) / 5)] for j in range(6)}
    points = []
    for index in idxs:
        stamp = datetime.fromtimestamp(int(times[index]), tz=UTC)
        label = stamp.strftime("%b %-d, %Y") if index in label_at else ""
        points.append({"label": label, "value": round(float(curve[index]), 2)})
    return points


def _sample_trades(trades: list[dict[str, object]]) -> list[dict[str, object]]:
    if len(trades) <= 10:
        chosen = trades
    else:
        chosen = trades[:5] + trades[-5:]
    rows = []
    for trade in chosen:
        entry_time = str(trade.get("entry_time") or "")
        exit_time = str(trade.get("exit_time") or "")
        rows.append(
            {
                "side": str(trade.get("side")),
                "entry_time": entry_time,
                "exit_time": exit_time,
                "entry": round(float(trade["entry"]), 2),
                "exit": round(float(trade["exit"]), 2),
                "lots": round(float(trade["lots"]), 2),
                "pnl": round(float(trade["pnl"]), 2),
                "reason": str(trade.get("reason")),
            }
        )
    return rows


def run_combo(risk: str, halt: str, half: bool) -> dict[str, object]:
    times = _PACK["times"]
    result = run_bidask_backtest(
        times,  # type: ignore[arg-type]
        _PACK["bid"],  # type: ignore[arg-type]
        _PACK["ask"],  # type: ignore[arg-type]
        mode="1h+4h",
        costs=dukascopy_assumption(),
        starting_balance=BALANCE,
        entry_not_before=ENTRY_START,
        bar_minutes=15,
        risk_fraction=Decimal(risk),
        trailing_halt=True,
        soft_throttle=half,
        daily_cap_fraction=Decimal("0.10"),
        precheck_daily_stop=True,
        skip_ny_open=False,
        halt_fraction=Decimal(halt),
        band_mult=3.0,
        counter_trend="skip",
        ema_mode="none",
        ema_source="entry",
        near_touch_atr=0.0,
        entry_bar_breach="skip",  # reports before refinement cycle 2 used the optimistic rule
        release_times=(),  # and had no release skip (pinned off)
    )
    trades = [trade for trade in result["trade_list"] if isinstance(trade, dict)]  # type: ignore[index]
    pnls = [float(trade["pnl"]) for trade in trades]
    wins = [pnl for pnl in pnls if pnl >= 0.005]
    losses = [pnl for pnl in pnls if pnl <= -0.005]
    gross_win, gross_loss = sum(wins), abs(sum(losses))
    curve = [float(value) for value in result["equity_curve"]]  # type: ignore[union-attr]
    net = float(result["net_pnl"])  # type: ignore[arg-type]
    start = float(BALANCE)
    return {
        "id": f"{_pct_label(risk)}/{_pct_label(halt)}/{'half' if half else 'full'}",
        "risk": risk,
        "halt": halt,
        "half_risk": half,
        "risk_label": _pct_label(risk),
        "halt_label": _pct_label(halt),
        "trades": len(trades),
        "wins": int(result["wins"]),  # type: ignore[arg-type]
        "losses": int(result["losses"]),  # type: ignore[arg-type]
        "win_rate": None if not trades else round(len(wins) / len(trades), 4),
        "net_pnl": round(net, 2),
        "net_return_pct": round((net / start) * 100, 2),
        "ending_equity": round(float(result["ending_equity"]), 2),  # type: ignore[arg-type]
        "max_drawdown": round(float(result["max_drawdown"]), 2),  # type: ignore[arg-type]
        "max_drawdown_pct_of_peak": round(float(result["max_drawdown_pct_of_peak"]) * 100, 2),  # type: ignore[arg-type]
        "profit_factor": None if gross_loss == 0 else round(gross_win / gross_loss, 3),
        "halted": bool(result["halted"]),
        "halted_at": result.get("halted_at"),
        "skipped_min_lot": int(result.get("skipped_min_lot") or 0),  # type: ignore[arg-type]
        "skipped_filter": int(result.get("skipped_filter") or 0),  # type: ignore[arg-type]
        "skipped_daily": int(result.get("skipped_daily") or 0),  # type: ignore[arg-type]
        "max_consecutive_losses": _losing_streak(pnls),
        "orders_sent": False,
        "equity": _downsample(times, curve),  # type: ignore[arg-type]
        "sample_trades": _sample_trades(trades),
        "sample_note": "all trades" if len(trades) <= 10 else "first 5 and last 5 closed trades",
    }


def main() -> None:
    started = time.perf_counter()
    meta = json.loads(META.read_text())
    _init_worker()
    combos = [(risk, halt, half) for risk in RISKS for halt in HALTS for half in (False, True)]
    rows: list[dict[str, object]] = []
    with ProcessPoolExecutor(max_workers=4, initializer=_init_worker) as pool:
        futures = {pool.submit(run_combo, risk, halt, half): (risk, halt, half) for risk, halt, half in combos}
        for future in as_completed(futures):
            row = future.result()
            rows.append(row)
            print(row["id"], row["trades"], row["net_pnl"], row["max_drawdown_pct_of_peak"], row["halted"], flush=True)
    rows.sort(key=lambda item: (item["risk"], item["halt"], item["half_risk"]))
    times = _PACK["times"]
    bid = _PACK["bid"]
    ask = _PACK["ask"]
    spread = ask[:, 3] - bid[:, 3]  # type: ignore[index]
    payload = {
        "orders_sent": False,
        "broker_connection": False,
        "data_kind": "historical",
        "source": meta.get("source"),
        "instrument": "XAUUSD",
        "synthetic_fill": meta.get("synthetic_fill"),
        "requested_start": meta.get("start"),
        "requested_end": meta.get("end"),
        "first_bar_15m": datetime.fromtimestamp(int(times[0]), tz=UTC).isoformat(),  # type: ignore[index]
        "last_bar_15m": datetime.fromtimestamp(int(times[-1]), tz=UTC).isoformat(),  # type: ignore[index]
        "raw_m5_bars": _PACK["raw"],
        "session_bars_used": _PACK["tradable"],
        "removed": _PACK["removed"],
        "entry_bars_15m": int(times.shape[0]),  # type: ignore[union-attr]
        "incomplete_15m_dropped": _PACK["dropped"],
        "download_failures_remaining": len(meta.get("retry_still_failed") or meta.get("download_errors") or []),
        "unexpected_gap_count": meta.get("unexpected_gap_count"),
        "median_spread_usd": round(float(np.median(spread)), 4),
        "starting_balance": float(BALANCE),
        "mode": "1h+4h",
        "entry_timeframe": "15m",
        "bands": "fixed snapshot NWE h=8 mult=3 (do not redraw for entries)",
        "stop": "2 x ATR(14) of the previous closed mid bar",
        "targets": "50/40/30/25 percent of assumed margin",
        "daily_cap": "10% of equity at the start of each UTC day; a new entry is skipped if its stop would use more than the remainder",
        "half_risk_rule": "When on, risk is cut to half after a 12.5% drop from the equity peak",
        "assumptions": dukascopy_assumption().label,
        "elapsed_seconds": round(time.perf_counter() - started, 2),
        "rows": rows,
    }
    OUT.write_text(json.dumps(payload, indent=2))
    print(f"wrote {OUT} in {payload['elapsed_seconds']}s rows={len(rows)}")


if __name__ == "__main__":
    main()
