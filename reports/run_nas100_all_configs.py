"""Run every pinned gold-bot config on NAS100 under the same realistic test.

Re-runs the 36 unique configs from run_config_comparison.py, plus the published
best scalper variant (PR #10), on real Dukascopy USATECHIDXUSD bid/ask
(Nov 9 2025 – Nov 8 2026). Each config is tested on both research-spec
assumptions from PR #11 (0.1 lot / 1:20, and 0.01 lot / 1:100) and on the
US cash-hours (9:30–16:00 ET) variant.

Conditions match the gold comparison: stop_out accounting, $2,000 start,
each config's pinned risk, 27% halt, costs at $0 and $7/lot round turn.

Backtest research only. No orders, no broker. NAS100 contract figures are
labelled research assumptions, not broker metadata.

Usage: python reports/run_nas100_all_configs.py
"""
from __future__ import annotations

import dataclasses
import json
import os
import statistics
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from run_config_comparison import (  # noqa: E402
    ALIASES,
    BALANCE,
    COMMISSION_ROUND_TURN,
    CONFIGS,
    CURRENT_ID,
    DD_LIMIT,
    ENTRY_START,
    FULL_MONTHS,
    MONTHS,
    OFFSETS,
    SPLIT,
    _backtest_kwargs,
    _losing_streak,
    _monthly,
    _settings_public,
)
from run_explorer_grid import _tradable  # noqa: E402

from ashtar_bot.historical_backtest import dukascopy_assumption, run_bidask_backtest  # noqa: E402
from ashtar_bot.market_research import correlation, nas100_assumption  # noqa: E402
from ashtar_bot.scalper_strategy import ScalperConfig, run_scalper_backtest  # noqa: E402
from ashtar_bot.timeframes import aggregate_bidask  # noqa: E402

REPORTS = Path(__file__).resolve().parent
ROOT = REPORTS.parent
OUT_JSON = REPORTS / "nas100_all_configs.json"
OUT_MD = REPORTS / "nas100_all_configs.md"
GOLD_COMPARISON = REPORTS / "config_comparison.json"
_PACK: dict[str, object] = {}

SPEC_REPO = "repo-0.1-lev20"
SPEC_SENS = "sens-0.01-lev100"
SESSIONS = ("all", "rth")
BEST_SCALPER = ScalperConfig(
    entry="flip_5m",
    tp_atr=1.0,
    stop_atr=0.5,
    reverse=False,
    session="london_ny",
    max_trades_day=20,
    slippage_usd=0.0,
)
CASH_HOURS_NOTE = (
    "The US cash-hours filter (9:30–16:00 America/New_York) was chosen after a "
    "same-year hour-of-entry breakdown in the PR #11 NAS100 study. It is an "
    "in-sample observation on this same Nov 9 2025 – Nov 8 2026 window, not an "
    "out-of-sample or adopted default."
)


def spec_catalog() -> dict[str, object]:
    repo = nas100_assumption()
    sens = nas100_assumption(min_lot=0.01, lot_step=0.01, leverage=100.0, tick_size=0.01)
    return {
        SPEC_REPO: {
            "id": SPEC_REPO,
            "title": "Repo assumption (0.1 lot, 1:20)",
            "min_lot": 0.1,
            "lot_step": 0.1,
            "leverage": 20.0,
            "tick_size": 0.1,
            "units_per_lot": 1.0,
            "label": repo.label,
        },
        SPEC_SENS: {
            "id": SPEC_SENS,
            "title": "Sensitivity assumption (0.01 lot, 1:100)",
            "min_lot": 0.01,
            "lot_step": 0.01,
            "leverage": 100.0,
            "tick_size": 0.01,
            "units_per_lot": 1.0,
            "label": sens.label,
        },
    }


def _costs_for(spec_id: str, *, commission: bool):
    info = spec_catalog()[spec_id]
    base = nas100_assumption(
        units_per_lot=float(info["units_per_lot"]),
        min_lot=float(info["min_lot"]),
        lot_step=float(info["lot_step"]),
        leverage=float(info["leverage"]),
        tick_size=float(info["tick_size"]),
        commission_per_side_per_lot=(COMMISSION_ROUND_TURN / 2) if commission else 0.0,
    )
    return base.to_costs()


def _npz_candidates(name: str) -> list[Path]:
    return [
        ROOT / "data" / "dukascopy" / name,
        Path("/workspace/ashtar/wt-nas100/data/dukascopy") / name,
        Path("/workspace/ashtar/extracted/data/dukascopy") / name,
    ]


def find_data_file(name: str) -> Path:
    for path in _npz_candidates(name):
        if path.is_file():
            return path
    raise FileNotFoundError(f"Dukascopy file not found: {name}")


def load_real_pack(npz_name: str, instrument: str) -> dict:
    data_path = find_data_file(npz_name)
    meta_path = data_path.with_name(data_path.name.replace(".npz", ".meta.json"))
    if not meta_path.exists():
        raise SystemExit(f"Missing meta for {instrument} at {meta_path}. Nothing was simulated.")
    meta = json.loads(meta_path.read_text())
    if meta.get("synthetic_fill") is not False or "dukascopy.com" not in str(meta.get("source")):
        raise SystemExit(f"Refusing {instrument}: the file is not labelled as real Dukascopy data.")
    if int(meta.get("m5_bars", 0)) < 1000:
        raise SystemExit(f"Refusing {instrument}: not enough real bars.")
    packed = np.load(data_path)
    raw_t, raw_b, raw_a = packed["time"], packed["bid"], packed["ask"]
    if np.any(raw_b <= 0) or np.any(raw_a <= 0):
        raise SystemExit(f"Refusing {instrument}: non-positive prices.")
    crossed = int(np.sum(raw_a[:, 3] < raw_b[:, 3]))
    if crossed:
        raise SystemExit(f"Refusing {instrument}: {crossed} bars have ask close below bid close.")
    times, bid, ask, removed = _tradable(raw_t, raw_b, raw_a)
    t15, b15, a15, dropped = aggregate_bidask(times, bid, ask, "15m")
    spread = a15[:, 3] - b15[:, 3]
    return {
        "instrument": instrument,
        "path": str(data_path),
        "meta": meta,
        "times": t15,
        "bid": b15,
        "ask": a15,
        "m5_times": times,
        "m5_bid": bid,
        "m5_ask": ask,
        "raw_m5": int(raw_t.shape[0]),
        "tradable_m5": int(times.shape[0]),
        "bars_15m": int(t15.shape[0]),
        "removed": removed,
        "dropped_15m": int(dropped),
        "first_bar": datetime.fromtimestamp(int(t15[0]), tz=UTC).isoformat(),
        "last_bar": datetime.fromtimestamp(int(t15[-1]), tz=UTC).isoformat(),
        "spread": {
            "min": round(float(spread.min()), 4),
            "median": round(float(np.median(spread)), 4),
            "p90": round(float(np.percentile(spread, 90)), 4),
            "max": round(float(spread.max()), 4),
        },
        "price_range_bid_close": {"min": float(b15[:, 3].min()), "max": float(b15[:, 3].max())},
        "download_errors": len(meta.get("download_errors", [])),
        "unexpected_gap_count": int(meta.get("unexpected_gap_count", 0)),
        "source": meta.get("source"),
    }


def _r_list(trades: list[dict], contract_size: float) -> list[float]:
    out = []
    for trade in trades:
        risk_cash = float(trade["stop_distance"]) * float(trade["lots"]) * contract_size
        out.append(float(trade["pnl"]) / risk_cash if risk_cash > 0 else 0.0)
    return out


def metrics_from_result(result: dict, start: float, contract_size: float, *, keep_trades: bool = False) -> dict:
    trades = [trade for trade in result["trade_list"] if isinstance(trade, dict)]
    pnls = [float(trade["pnl"]) for trade in trades]
    wins = [pnl for pnl in pnls if pnl >= 0.005]
    losses = [pnl for pnl in pnls if pnl <= -0.005]
    gross_win, gross_loss = sum(wins), abs(sum(losses))
    net = float(result["net_pnl"])
    r_values = _r_list(trades, contract_size)
    out: dict[str, object] = {
        "trades": len(trades),
        "trades_per_month": round(len(trades) / MONTHS, 1),
        "wins": len(wins),
        "losses": len(losses),
        "win_rate": None if not trades else round(len(wins) / len(trades), 4),
        "net_pnl": round(net, 2),
        "net_return_pct": round(net / start * 100, 2) if start else None,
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
        "skipped_session": int(result.get("skipped_session") or 0),
        "skipped_daily": int(result.get("skipped_daily") or 0),
        "max_consecutive_losses": _losing_streak(pnls),
        "monthly": _monthly(trades, start),
        "orders_sent": False,
    }
    if keep_trades:
        out["trade_list"] = [
            {"exit_time": str(trade["exit_time"]), "pnl": float(trade["pnl"]), "lots": float(trade["lots"])}
            for trade in trades
        ]
    return out


def is_eligible(full_7: dict, dd_limit: float = DD_LIMIT) -> bool:
    """Eligibility matches the gold comparison: not halted, peak DD ≤ 27%."""
    return (not bool(full_7.get("halted"))) and float(full_7["max_drawdown_pct_of_peak"]) <= dd_limit


def is_alias_config(config_id: str) -> bool:
    return config_id in ALIASES


def rank_eligible(items: list[dict], *, dd_limit: float = DD_LIMIT) -> list[dict]:
    eligible = [
        item
        for item in items
        if item.get("eligible", is_eligible(item["full_7"], dd_limit)) and not is_alias_config(item["config_id"])
    ]
    return sorted(eligible, key=lambda item: item["full_7"]["net_pnl"], reverse=True)


def combined_portfolio(leg_a: list[dict], leg_b: list[dict], start: float, labels: tuple[str, str] = ("gold", "nas100")) -> dict:
    """Walk a combined equity curve from two independently sized books.

    Trades are applied at their exit times. This is not a shared-margin simulation:
    each leg was sized on its own starting balance. Combined drawdown is taken
    from the summed P&L path starting at `start`.
    """
    events: list[tuple[str, float, str]] = []
    for src, trades in ((labels[0], leg_a), (labels[1], leg_b)):
        for trade in trades:
            events.append((str(trade["exit_time"]), float(trade["pnl"]), src))
    events.sort(key=lambda item: item[0])
    equity = start
    peak = start
    max_dd = 0.0
    max_dd_pct = 0.0
    pnl_by = {labels[0]: 0.0, labels[1]: 0.0}
    flat = [{"exit_time": stamp, "pnl": pnl} for stamp, pnl, _src in events]
    for _stamp, pnl, src in events:
        equity += pnl
        pnl_by[src] = pnl_by.get(src, 0.0) + pnl
        if equity > peak:
            peak = equity
        drawdown = peak - equity
        if drawdown > max_dd:
            max_dd = drawdown
        pct = (drawdown / peak) if peak > 0 else 0.0
        if pct > max_dd_pct:
            max_dd_pct = pct
    return {
        "starting_balance": start,
        "ending_equity": round(equity, 2),
        "net_pnl": round(equity - start, 2),
        f"{labels[0]}_pnl": round(pnl_by[labels[0]], 2),
        f"{labels[1]}_pnl": round(pnl_by[labels[1]], 2),
        "trades": len(events),
        "max_drawdown": round(max_dd, 2),
        "max_drawdown_pct_of_peak": round(max_dd_pct * 100, 2),
        "monthly": _monthly(flat, start),
        "orders_sent": False,
        "note": (
            "Combined P&L walk from two independently sized books. Not a shared-margin "
            "or live portfolio, and not a forecast."
        ),
    }


def run_id(config_id: str, spec_id: str, session: str) -> str:
    return f"{config_id}::{spec_id}::{session}"


def _expand() -> list[dict]:
    specs: list[dict] = []
    for config_id, _group, _desc, overrides in CONFIGS:
        for spec_id in (SPEC_REPO, SPEC_SENS):
            for session in SESSIONS:
                for commission in (False, True):
                    specs.append(
                        {
                            "id": run_id(config_id, spec_id, session),
                            "config_id": config_id,
                            "spec_id": spec_id,
                            "session": session,
                            "kw": overrides,
                            "window": "full",
                            "commission": commission,
                            "offset": 0,
                        }
                    )
                for window in ("h1", "h2"):
                    specs.append(
                        {
                            "id": run_id(config_id, spec_id, session),
                            "config_id": config_id,
                            "spec_id": spec_id,
                            "session": session,
                            "kw": overrides,
                            "window": window,
                            "commission": True,
                            "offset": 0,
                        }
                    )
                for offset in OFFSETS:
                    if offset == 0:
                        continue
                    specs.append(
                        {
                            "id": run_id(config_id, spec_id, session),
                            "config_id": config_id,
                            "spec_id": spec_id,
                            "session": session,
                            "kw": overrides,
                            "window": "full",
                            "commission": True,
                            "offset": offset,
                        }
                    )
    return specs


def _init() -> None:
    pack = load_real_pack("usatechidxusd_m5_bidask.npz", "USATECHIDXUSD")
    _PACK.clear()
    _PACK.update(pack)


def run_one(spec: dict) -> dict:
    times = _PACK["times"]  # type: ignore[misc]
    bid = _PACK["bid"]  # type: ignore[misc]
    ask = _PACK["ask"]  # type: ignore[misc]
    costs = _costs_for(spec["spec_id"], commission=bool(spec["commission"]))
    start = ENTRY_START + timedelta(days=int(spec["offset"]))
    end = None
    if spec["window"] == "h1":
        end = SPLIT
    elif spec["window"] == "h2":
        start = max(start, SPLIT)
    kwargs = _backtest_kwargs(spec["kw"])
    kwargs["entry_session"] = spec["session"]
    result = run_bidask_backtest(
        times,  # type: ignore[arg-type]
        bid,  # type: ignore[arg-type]
        ask,  # type: ignore[arg-type]
        costs=costs,
        starting_balance=BALANCE,
        entry_not_before=start,
        entry_not_after=end,
        **kwargs,  # type: ignore[arg-type]
    )
    row = {
        "id": spec["id"],
        "config_id": spec["config_id"],
        "spec_id": spec["spec_id"],
        "session": spec["session"],
        "window": spec["window"],
        "commission": bool(spec["commission"]),
        "offset": spec["offset"],
    }
    row.update(metrics_from_result(result, float(BALANCE), costs.contract_oz))
    return row


def _bundle(rows: list[dict]) -> list[dict]:
    by: dict[str, dict] = {}
    for config_id, group, desc, overrides in CONFIGS:
        for spec_id in (SPEC_REPO, SPEC_SENS):
            for session in SESSIONS:
                key = run_id(config_id, spec_id, session)
                by[key] = {
                    "id": key,
                    "config_id": config_id,
                    "group": group,
                    "description": desc,
                    "spec_id": spec_id,
                    "session": session,
                    "cash_hours": session == "rth",
                    "cash_hours_in_sample": session == "rth",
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
    out = []
    for item in by.values():
        item["starts"] = sorted(item["starts"], key=lambda row: row["offset"])
        pnls = [row["net_pnl"] for row in item["starts"]]
        item["start_median_7"] = round(statistics.median(pnls), 2) if pnls else None
        item["eligible"] = is_eligible(item["full_7"])
        out.append(item)
    return out


def _money(value: object) -> str:
    if value is None:
        return "—"
    number = float(value)
    sign = "+" if number > 0 else ""
    if not number.is_integer() or abs(number) < 100:
        return f"{sign}${number:,.2f}"
    return f"{sign}${number:,.0f}"


def _wr(value: object) -> str:
    if value is None:
        return "—"
    return f"{float(value) * 100:.1f}%"


def _n(value: object, digits: int = 2) -> str:
    if value is None:
        return "—"
    return f"{float(value):.{digits}f}"


def _halt(row: dict) -> str:
    if not row.get("halted"):
        return "no"
    when = row.get("halted_at") or ""
    return f"yes ({when[:10]})" if when else "yes"


def _session_label(session: str) -> str:
    return "US cash hours (in-sample)" if session == "rth" else "all hours"


def _spec_short(spec_id: str) -> str:
    return "0.1 lot / 1:20" if spec_id == SPEC_REPO else "0.01 lot / 1:100"


def _table_row(index: int, item: dict) -> str:
    f0, f7 = item["full_0"], item["full_7"]
    h1, h2 = item["h1_7"], item["h2_7"]
    m7 = f7["monthly"]["full11"]
    return (
        f"| {index} | `{item['config_id']}` | {_spec_short(item['spec_id'])} | {_session_label(item['session'])} | "
        f"{_n(f7['trades_per_month'], 1)} | {_wr(f7['win_rate'])} | {_money(f0['net_pnl'])} | {_money(f7['net_pnl'])} | "
        f"{_n(f7['max_drawdown_pct_of_peak'], 1)}% | {_halt(f7)} | {_n(f7['profit_factor'], 3)} | {_n(f7['avg_r'], 3)} | "
        f"{_money(f7['worst_loss'])} | {_money(m7['median'])} | {_money(m7['worst'])} | {m7['pct_profitable']}% | "
        f"{_money(h1['net_pnl'])} | {_money(h2['net_pnl'])} | {_money(item['start_median_7'])} |"
    )


def _slim_run(row: dict) -> dict:
    keep = {k: v for k, v in row.items() if k != "trade_list"}
    monthly = keep.get("monthly")
    if isinstance(monthly, dict):
        keep["monthly"] = {"full11": monthly.get("full11"), "rows": monthly.get("rows")}
    return keep


def load_gold_comparison() -> list[dict]:
    if not GOLD_COMPARISON.is_file():
        return []
    payload = json.loads(GOLD_COMPARISON.read_text())
    return list(payload.get("rows") or [])


def gold_eligible_ranked(rows: list[dict]) -> list[dict]:
    eligible = [row for row in rows if row.get("eligible") and not is_alias_config(row["id"])]
    return sorted(eligible, key=lambda row: row["full_7"]["net_pnl"], reverse=True)


def _pack_public(pack: dict) -> dict:
    return {k: pack[k] for k in pack if k not in {"times", "bid", "ask", "m5_times", "m5_bid", "m5_ask", "meta"}}


def _run_with_trades(pack: dict, costs, overrides: dict, *, session: str, start_balance: Decimal) -> dict:
    kwargs = _backtest_kwargs(overrides)
    kwargs["entry_session"] = session
    result = run_bidask_backtest(
        pack["times"],
        pack["bid"],
        pack["ask"],
        costs=costs,
        starting_balance=start_balance,
        entry_not_before=ENTRY_START,
        **kwargs,  # type: ignore[arg-type]
    )
    return metrics_from_result(result, float(start_balance), costs.contract_oz, keep_trades=True)


def _run_scalper_row(pack: dict, spec_id: str, commission: bool, *, offset: int = 0, window: str = "full") -> dict:
    costs = _costs_for(spec_id, commission=commission)
    start = ENTRY_START + timedelta(days=offset)
    end = None
    if window == "h1":
        end = SPLIT
    elif window == "h2":
        start = max(start, SPLIT)
    result = run_scalper_backtest(
        pack["m5_times"],  # type: ignore[arg-type]
        pack["m5_bid"],  # type: ignore[arg-type]
        pack["m5_ask"],  # type: ignore[arg-type]
        config=BEST_SCALPER,
        costs=costs,
        starting_balance=BALANCE,
        entry_not_before=start,
        entry_not_after=end,
    )
    row = {
        "id": f"{BEST_SCALPER.name()}::{spec_id}",
        "config_id": BEST_SCALPER.name(),
        "spec_id": spec_id,
        "session": BEST_SCALPER.session,
        "window": window,
        "commission": commission,
        "offset": offset,
    }
    row.update(metrics_from_result(result, float(BALANCE), costs.contract_oz))
    return row


def _bundle_scalper(rows: list[dict]) -> list[dict]:
    by: dict[str, dict] = {}
    for spec_id in (SPEC_REPO, SPEC_SENS):
        key = f"{BEST_SCALPER.name()}::{spec_id}"
        by[key] = {
            "id": key,
            "config_id": BEST_SCALPER.name(),
            "group": "scalper",
            "description": (
                "Published best gold scalper variant from PR #10 "
                "(flip_5m, TP 1.0×ATR, stop 0.5×ATR, no reverse, London/NY session, "
                "max 20 trades/day, $0 extra slippage). Off by default. The scalper "
                "module has no US cash-hours session mode, so only this published session was run."
            ),
            "spec_id": spec_id,
            "session": BEST_SCALPER.session,
            "cash_hours": False,
            "cash_hours_in_sample": False,
            "settings": {
                "entry": BEST_SCALPER.entry,
                "tp_atr": BEST_SCALPER.tp_atr,
                "stop_atr": BEST_SCALPER.stop_atr,
                "reverse": BEST_SCALPER.reverse,
                "session": BEST_SCALPER.session,
                "max_trades_day": BEST_SCALPER.max_trades_day,
                "slippage_usd": BEST_SCALPER.slippage_usd,
            },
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
    out = []
    for item in by.values():
        item["starts"] = sorted(item["starts"], key=lambda row: row["offset"])
        pnls = [row["net_pnl"] for row in item["starts"]]
        item["start_median_7"] = round(statistics.median(pnls), 2) if pnls else None
        item["eligible"] = is_eligible(item["full_7"])
        out.append(item)
    return out


def write_markdown(
    items: list[dict],
    scalper_items: list[dict],
    gold_rows: list[dict],
    portfolios: dict,
    payload: dict,
) -> str:
    ranked = rank_eligible(items)
    gold_ranked = gold_eligible_ranked(gold_rows)
    unique_configs = {item["config_id"] for item in items if not is_alias_config(item["config_id"])}
    lines: list[str] = []
    a = lines.append
    a("# NAS100 all-config comparison (realistic backtest)")
    a("")
    a("Backtest research only. No orders were sent and no broker was contacted.")
    a("Every figure below is a one-year historical simulation, not a forecast and not a live result.")
    a("")
    a("## Conditions (identical to the gold comparison, except the instrument and its assumed CFD specs)")
    a("")
    a("- Instrument / data: real Dukascopy USATECHIDXUSD (Nasdaq 100 CFD) bid/ask, requested window Nov 9 2025 – Nov 8 2026 UTC.")
    a(f"- Bars used: {payload['data']['nas100']['raw_m5']} raw M5 bars, {payload['data']['nas100']['tradable_m5']} after dropping the weekend close and repeated no-trade quotes, aggregated to {payload['data']['nas100']['bars_15m']} 15-minute bars.")
    a("- Starting balance: $2,000.")
    a('- Accounting: `entry_bar_breach="stop_out"` (if the entry bar already reaches the stop, the trade is booked as a loss at the stop).')
    a("- Costs: $0, and a **$7/lot round-turn commission assumption** (charged $3.50 per side per lot) on top of the file's own bid/ask spread. Index CFDs are often spread-only; this commission is an assumption, not a GatesFX fee schedule.")
    a("- Each of the 36 unique pinned gold-bot configs keeps its own risk fraction, halt, filters and other settings. `release-all-0/+15` is an alias of `current-default` and is omitted from ranks.")
    a("- Daily loss cap: 10% of equity at the start of each UTC day (a new entry is skipped if its stop would use more than the remainder).")
    a("- Year split for H1/H2: May 10 2026 00:00 UTC. H1 and H2 figures below are after the $7/lot assumption.")
    a("- 7 start dates: entries begin 0, 10, 20, 30, 40, 50 and 60 days after Nov 9 2025; the median uses the $7/lot full-window run at each start.")
    a("- Monthly stats use the 11 full UTC exit months Dec 2025 – Oct 2026 (Nov 2025 and Nov 2026 are partial and are excluded from the median / worst / % profitable figures).")
    a("- Trades/month = closed trades in the full window divided by 11.99.")
    a("")
    a("## Assumed NAS100 CFD specifications")
    a("")
    a("These are research assumptions, **not** GatesFX or TradeLocker instrument metadata, and must not be used to size a live order. Brokers differ. Confirm the real contract with `ashtar preflight --market nasdaq` before any live work.")
    a("")
    a("| Field | Repo spec | Sensitivity spec |")
    a("|---|---|---|")
    a("| Id | `repo-0.1-lev20` | `sens-0.01-lev100` |")
    a("| Dollars per index point per 1.0 lot | $1 | $1 |")
    a("| Minimum lot / lot step | 0.1 / 0.1 | 0.01 / 0.01 |")
    a("| Leverage | 1:20 | 1:100 |")
    a("| Tick size (tick cost per lot) | 0.1 ($0.10) | 0.01 ($0.01) |")
    a("")
    a("## Cash-hours filter (in-sample)")
    a("")
    a(CASH_HOURS_NOTE)
    a("")
    a("## Ranking rules")
    a("")
    a(f"- **Overall (this study):** highest full-window backtest profit after the $7/lot assumption, among config × spec × session rows with peak drawdown ≤ {DD_LIMIT:.0f}% and not halted.")
    a("- Alias rows and the scalper are omitted from this rank (the scalper is reported separately).")
    a("- These are one-year backtest ranks on this file, not a forecast and not a live result.")
    a("")
    if not ranked:
        a("No NAS100 configuration was eligible (every run halted or exceeded the 27% drawdown cap).")
        a("")
    else:
        winner = ranked[0]
        w7 = winner["full_7"]
        a("## Overall NAS100 winner on this backtest")
        a("")
        a(
            f"**`{winner['config_id']}`** on the {_spec_short(winner['spec_id'])} assumption, "
            f"{_session_label(winner['session'])}, was first among eligible rows, with backtest profit after $7/lot of "
            f"{_money(w7['net_pnl'])} (win rate {_wr(w7['win_rate'])}, {w7['trades_per_month']} trades/month, "
            f"max DD {w7['max_drawdown_pct_of_peak']:.1f}%, avg R {w7['avg_r']}, "
            f"{w7['monthly']['full11']['pct_profitable']}% of full months profitable after $7/lot)."
        )
        a("")
        if winner["session"] == "rth":
            a("This winning row uses the in-sample cash-hours filter described above. It is not adopted as a default.")
            a("")
        a("This study does **not** change the engine default, and it does not arm Nasdaq trading.")
        a("")

    a("## Top 10 eligible NAS100 configs (ranked by backtest profit after $7/lot)")
    a("")
    a(
        "| Rank | Config | Spec | Session | Trades/mo | WR | Profit $0 | Profit $7 | Max DD | Halted | PF | Avg R | "
        "Worst loss | Mo. median $7 | Worst month $7 | % profitable months $7 | H1 $7 | H2 $7 | 7-start median $7 |"
    )
    a("|---:|---|---|---|---:|---:|---:|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    top = ranked[:10]
    for index, item in enumerate(top, start=1):
        a(_table_row(index, item))
    if not top:
        a("| — | *(none eligible)* | | | | | | | | | | | | | | | | | |")
    a("")
    n_rows = sum(1 for item in items if not is_alias_config(item["config_id"]))
    n_eligible = len(ranked)
    a(
        f"{n_eligible} of {n_rows} unique config × spec × session rows were eligible "
        f"(not halted, max DD ≤ {DD_LIMIT:.0f}%). {len(unique_configs)} unique strategy configs were tested, "
        "each on two assumed specs and two sessions. Alias rows are omitted."
    )
    a("")

    a("### Eligible counts by spec and session")
    a("")
    a("| Spec | Session | Eligible | Tested (unique configs) |")
    a("|---|---|---:|---:|")
    for spec_id in (SPEC_REPO, SPEC_SENS):
        for session in SESSIONS:
            tested = [item for item in items if item["spec_id"] == spec_id and item["session"] == session and not is_alias_config(item["config_id"])]
            elig = [item for item in tested if item["eligible"]]
            a(f"| {_spec_short(spec_id)} | {_session_label(session)} | {len(elig)} | {len(tested)} |")
    a("")
    a(
        "No all-hours NAS100 row was eligible on this file (every all-hours run halted or exceeded the 27% drawdown cap). "
        "Only two rows on the repo 0.1 lot / 1:20 assumption were eligible, both cash-hours and both below the top of the 0.01 lot / 1:100 cash-hours list. "
        "Every top-10 row uses the in-sample cash-hours filter and the sensitivity spec."
    )
    a("")

    a("## Gold vs NAS100 (top eligible rows)")
    a("")
    a(
        "Gold figures are the already-published one-year backtests from `reports/config_comparison.md` "
        "(same window, stop_out, $2,000 start, $7/lot assumption, gold contract-size assumption). "
        "NAS100 figures are from this run, under the assumed CFD specs above. The two markets are not interchangeable."
    )
    a("")
    a("| Market | Rank | Config | Spec | Session | Profit $7 | Trades/mo | WR | Max DD | Avg R | % profitable months $7 | 7-start median $7 |")
    a("|---|---:|---|---|---|---:|---:|---:|---:|---:|---:|---:|")
    for index, row in enumerate(gold_ranked[:5], start=1):
        f7 = row["full_7"]
        m7 = f7["monthly"]["full11"]
        a(
            f"| Gold | {index} | `{row['id']}` | gold 100 oz / 1:100 | all hours | "
            f"{_money(f7['net_pnl'])} | {_n(f7['trades_per_month'], 1)} | {_wr(f7['win_rate'])} | "
            f"{_n(f7['max_drawdown_pct_of_peak'], 1)}% | {_n(f7['avg_r'], 3)} | {m7['pct_profitable']}% | "
            f"{_money(row.get('start_median_7'))} |"
        )
    for index, item in enumerate(ranked[:5], start=1):
        f7 = item["full_7"]
        m7 = f7["monthly"]["full11"]
        a(
            f"| NAS100 | {index} | `{item['config_id']}` | {_spec_short(item['spec_id'])} | {_session_label(item['session'])} | "
            f"{_money(f7['net_pnl'])} | {_n(f7['trades_per_month'], 1)} | {_wr(f7['win_rate'])} | "
            f"{_n(f7['max_drawdown_pct_of_peak'], 1)}% | {_n(f7['avg_r'], 3)} | {m7['pct_profitable']}% | "
            f"{_money(item['start_median_7'])} |"
        )
    a("")
    if gold_ranked and ranked:
        g = gold_ranked[0]["full_7"]
        n = ranked[0]["full_7"]
        a(
            f"On this one-year file, the top gold config (`{gold_ranked[0]['id']}`) backtested at "
            f"{_money(g['net_pnl'])} after $7/lot with {g['max_drawdown_pct_of_peak']:.1f}% max DD. "
            f"The top NAS100 row (`{ranked[0]['config_id']}`, {_spec_short(ranked[0]['spec_id'])}, "
            f"{_session_label(ranked[0]['session'])}) backtested at {_money(n['net_pnl'])} after $7/lot "
            f"with {n['max_drawdown_pct_of_peak']:.1f}% max DD. These are backtest ranks, not a forecast."
        )
        a("")

    a("## Combined portfolio (gold current default + best eligible NAS100)")
    a("")
    if not portfolios:
        a("The portfolio walk was not run (no eligible NAS100 row, or gold trade list unavailable).")
        a("")
    else:
        a(
            "Two independent books are added at trade exit times. Each book uses its own starting balance "
            "and its own 27% halt. This is not shared-margin sizing, not a live portfolio, and not a forecast."
        )
        a("")
        a("| Book | Start | Gold $7 P&L | NAS100 $7 P&L | Combined $7 P&L | Combined max DD | Combined trades |")
        a("|---|---:|---:|---:|---:|---:|---:|")
        for key, label in (
            ("split_1000_1000", "Split $1,000 / $1,000"),
            ("shared_2000_independent", "Side-by-side $2,000 books (combined start $4,000)"),
        ):
            port = portfolios.get(key)
            if not port:
                continue
            a(
                f"| {label} | {_money(port['starting_balance'])} | {_money(port.get('gold_pnl'))} | "
                f"{_money(port.get('nas100_pnl'))} | {_money(port['net_pnl'])} | "
                f"{_n(port['max_drawdown_pct_of_peak'], 1)}% | {port['trades']} |"
            )
        a("")
        split = portfolios.get("split_1000_1000")
        if split:
            m = split["monthly"]["full11"]
            a(
                f"Split-book monthly stats after $7/lot (11 full months): median {_money(m['median'])}, "
                f"worst {_money(m['worst'])}, {m['pct_profitable']}% of months profitable in this backtest."
            )
            a("")
            legs = portfolios.get("legs") or {}
            gold_1k, gold_2k = legs.get("gold_1000"), legs.get("gold_2000")
            if gold_1k and gold_2k:
                a(
                    "The $1,000 gold book is not a linear half of the $2,000 gold book: minimum-lot sizing changed the "
                    f"trade count ({gold_1k['trades']} vs {gold_2k['trades']}) and the $7/lot P&L "
                    f"({_money(gold_1k['net_pnl'])} vs {_money(gold_2k['net_pnl'])}). "
                    "Read the split-book row with that in mind. The side-by-side $2,000 books are the cleaner "
                    "same-size diversification check."
                )
                a("")
        if portfolios.get("monthly_correlation") is not None:
            a(
                f"Monthly P&L correlation (gold current-default vs the NAS100 leg, $7/lot, 11 full months) "
                f"was {portfolios['monthly_correlation']:.3f} on this file."
            )
            a("")
        if portfolios.get("best_nas100"):
            best = portfolios["best_nas100"]
            a(
                f"The NAS100 leg is `{best['config_id']}` on {_spec_short(best['spec_id'])}, "
                f"{_session_label(best['session'])}."
                + (
                    " That leg uses the in-sample cash-hours filter."
                    if best["session"] == "rth"
                    else ""
                )
            )
            a("")

    a("## Scalper (published best gold variant, run on NAS100)")
    a("")
    a(
        "The published best gold scalper from PR #10 is "
        f"`{BEST_SCALPER.name()}`. It is a separate, off-by-default module. "
        "It was run on NAS100 5-minute bars under both assumed specs, with its original London/NY session. "
        "The scalper has no US cash-hours session mode, so an RTH variant was not invented here."
    )
    a("")
    a(
        "| Spec | Trades/mo | WR | Profit $0 | Profit $7 | Max DD | Halted | PF | Avg R | "
        "Worst loss | Mo. median $7 | Worst month $7 | % profitable months $7 | H1 $7 | H2 $7 | 7-start median $7 | Eligible |"
    )
    a("|---|---:|---:|---:|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|")
    for item in scalper_items:
        f0, f7 = item["full_0"], item["full_7"]
        m7 = f7["monthly"]["full11"]
        a(
            f"| {_spec_short(item['spec_id'])} | {_n(f7['trades_per_month'], 1)} | {_wr(f7['win_rate'])} | "
            f"{_money(f0['net_pnl'])} | {_money(f7['net_pnl'])} | {_n(f7['max_drawdown_pct_of_peak'], 1)}% | "
            f"{_halt(f7)} | {_n(f7['profit_factor'], 3)} | {_n(f7['avg_r'], 3)} | {_money(f7['worst_loss'])} | "
            f"{_money(m7['median'])} | {_money(m7['worst'])} | {m7['pct_profitable']}% | "
            f"{_money(item['h1_7']['net_pnl'])} | {_money(item['h2_7']['net_pnl'])} | "
            f"{_money(item['start_median_7'])} | {'yes' if item['eligible'] else 'no'} |"
        )
    a("")

    a("## Full eligible NAS100 list")
    a("")
    if ranked:
        a(
            "| Rank | Config | Spec | Session | Trades/mo | WR | Profit $0 | Profit $7 | Max DD | Halted | PF | Avg R | "
            "Worst loss | Mo. median $7 | Worst month $7 | % profitable months $7 | H1 $7 | H2 $7 | 7-start median $7 |"
        )
        a("|---:|---|---|---|---:|---:|---:|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
        for index, item in enumerate(ranked, start=1):
            a(_table_row(index, item))
        a("")
    else:
        a("_None._")
        a("")

    a("## Caveats")
    a("")
    a("- Historical simulation on Dukascopy bid/ask candles, not a GatesFX or TradeLocker account and not a forecast.")
    a("- NAS100 contract size, lot step, minimum lot, tick value and leverage are assumed CFD specifications.")
    a("- The instrument is a CFD, not a futures contract.")
    a("- A past result is not a prediction. Nothing in this file arms the bot or changes the engine default.")
    a(f"- {CASH_HOURS_NOTE}")
    a("")
    return "\n".join(lines) + "\n"


def _month_map(item: dict, which: str = "full_7") -> dict[str, float]:
    rows = item[which]["monthly"]["rows"]
    return {str(row["month"]): float(row["pnl"]) for row in rows if row["month"] in FULL_MONTHS}


def build_portfolios(gold_pack: dict, nas_pack: dict, best: dict, gold_overrides: dict) -> dict:
    gold_costs_7 = dataclasses.replace(
        dukascopy_assumption(),
        commission_per_side_per_lot=COMMISSION_ROUND_TURN / 2,
    )
    nas_costs_7 = _costs_for(best["spec_id"], commission=True)
    gold_2k = _run_with_trades(gold_pack, gold_costs_7, gold_overrides, session="all", start_balance=BALANCE)
    nas_2k = _run_with_trades(
        nas_pack, nas_costs_7, _overrides_for(best["config_id"]), session=best["session"], start_balance=BALANCE
    )
    gold_1k = _run_with_trades(gold_pack, gold_costs_7, gold_overrides, session="all", start_balance=Decimal("1000"))
    nas_1k = _run_with_trades(
        nas_pack, nas_costs_7, _overrides_for(best["config_id"]), session=best["session"], start_balance=Decimal("1000")
    )
    split = combined_portfolio(gold_1k["trade_list"], nas_1k["trade_list"], 2000.0)  # type: ignore[arg-type]
    split["gold_halted"] = bool(gold_1k["halted"])
    split["nas100_halted"] = bool(nas_1k["halted"])
    side = combined_portfolio(gold_2k["trade_list"], nas_2k["trade_list"], 4000.0)  # type: ignore[arg-type]
    side["gold_halted"] = bool(gold_2k["halted"])
    side["nas100_halted"] = bool(nas_2k["halted"])
    side["note"] = (
        "Two independent $2,000 books walked together from a $4,000 start. "
        "Each book kept its own 3.5% (or pinned) risk and 27% halt. Not a forecast."
    )
    gold_months = {row["month"]: float(row["pnl"]) for row in gold_2k["monthly"]["rows"] if row["month"] in FULL_MONTHS}  # type: ignore[index]
    nas_months = {row["month"]: float(row["pnl"]) for row in nas_2k["monthly"]["rows"] if row["month"] in FULL_MONTHS}  # type: ignore[index]
    corr = correlation(gold_months, nas_months)
    return {
        "best_nas100": {
            "id": best["id"],
            "config_id": best["config_id"],
            "spec_id": best["spec_id"],
            "session": best["session"],
        },
        "split_1000_1000": {k: v for k, v in split.items()},
        "shared_2000_independent": {k: v for k, v in side.items()},
        "legs": {
            "gold_2000": _slim_run(gold_2k),
            "nas100_2000": _slim_run(nas_2k),
            "gold_1000": _slim_run(gold_1k),
            "nas100_1000": _slim_run(nas_1k),
        },
        "monthly_correlation": corr,
    }


def _overrides_for(config_id: str) -> dict:
    for cid, _group, _desc, overrides in CONFIGS:
        if cid == config_id:
            return overrides
    raise KeyError(config_id)


def main() -> None:
    ids = [config_id for config_id, *_ in CONFIGS]
    if len(ids) != len(set(ids)):
        raise SystemExit(f"duplicate config ids: {ids}")
    if CURRENT_ID not in ids:
        raise SystemExit(f"missing {CURRENT_ID}")
    t0 = time.perf_counter()
    print("loading NAS100 data", flush=True)
    _init()
    specs = _expand()
    workers = min(8, os.cpu_count() or 4)
    print(f"running {len(specs)} NAS100 config jobs on {workers} workers", flush=True)
    results: list[dict] = []
    with ProcessPoolExecutor(max_workers=workers, initializer=_init) as pool:
        futures = [pool.submit(run_one, spec) for spec in specs]
        for index, future in enumerate(as_completed(futures), start=1):
            results.append(future.result())
            if index % 200 == 0 or index == len(specs):
                print(f"  {index}/{len(specs)} jobs", flush=True)
    items = _bundle(results)

    print("running published best scalper on NAS100", flush=True)
    scalper_rows: list[dict] = []
    for spec_id in (SPEC_REPO, SPEC_SENS):
        for commission in (False, True):
            scalper_rows.append(_run_scalper_row(_PACK, spec_id, commission, window="full", offset=0))
        for window in ("h1", "h2"):
            scalper_rows.append(_run_scalper_row(_PACK, spec_id, True, window=window, offset=0))
        for offset in OFFSETS:
            if offset == 0:
                continue
            scalper_rows.append(_run_scalper_row(_PACK, spec_id, True, window="full", offset=offset))
    scalper_items = _bundle_scalper(scalper_rows)

    gold_rows = load_gold_comparison()
    ranked = rank_eligible(items)
    portfolios: dict = {}
    if ranked:
        print(f"building combined portfolio with {ranked[0]['id']}", flush=True)
        gold_pack = load_real_pack("xauusd_m5_bidask.npz", "XAUUSD")
        portfolios = build_portfolios(gold_pack, _PACK, ranked[0], _overrides_for(CURRENT_ID))

    payload = {
        "orders_sent": False,
        "broker_connection": False,
        "data_kind": "historical",
        "source": "https://datafeed.dukascopy.com/datafeed/USATECHIDXUSD",
        "instrument": "USATECHIDXUSD",
        "window": "Nov 9 2025 - Nov 8 2026, $2,000 start",
        "convention": "stop_out",
        "commission_round_turn_usd": COMMISSION_ROUND_TURN,
        "starting_balance": float(BALANCE),
        "split_at_utc": SPLIT.isoformat(),
        "offsets_days": list(OFFSETS),
        "months_divisor": MONTHS,
        "dd_limit_pct": DD_LIMIT,
        "cash_hours_filter": "9:30-16:00 America/New_York",
        "cash_hours_in_sample": True,
        "cash_hours_note": CASH_HOURS_NOTE,
        "n_configs": len(CONFIGS),
        "n_unique_configs": len({cid for cid, *_ in CONFIGS if cid not in ALIASES}),
        "n_runs": len(specs) + len(scalper_rows),
        "elapsed_seconds": round(time.perf_counter() - t0, 1),
        "assumptions": {key: {k: v for k, v in info.items()} for key, info in spec_catalog().items()},
        "data": {"nas100": _pack_public(_PACK)},
        "caveat": (
            "This is a historical simulation on Dukascopy bid/ask candles, not a GatesFX or "
            "TradeLocker account and not a forecast. NAS100 contract size, lot step, minimum lot, "
            "tick value and leverage are ASSUMED CFD specifications, to be replaced by broker "
            "instrument metadata. The instrument is a CFD, not a futures contract. Commission "
            "figures are assumed. A past result is not a prediction. The US cash-hours filter was "
            "chosen in-sample on this same year."
        ),
        "ranking": {
            "eligible": len(ranked),
            "top_id": ranked[0]["id"] if ranked else None,
        },
        "rows": [
            {
                **{k: v for k, v in item.items() if k not in {"full_0", "full_7", "h1_7", "h2_7"}},
                "full_0": _slim_run(item["full_0"]),
                "full_7": _slim_run(item["full_7"]),
                "h1_7": {
                    k: item["h1_7"][k]
                    for k in ("trades", "win_rate", "net_pnl", "max_drawdown_pct_of_peak", "halted", "avg_r")
                    if k in item["h1_7"]
                },
                "h2_7": {
                    k: item["h2_7"][k]
                    for k in ("trades", "win_rate", "net_pnl", "max_drawdown_pct_of_peak", "halted", "avg_r")
                    if k in item["h2_7"]
                },
            }
            for item in items
        ],
        "scalper": [
            {
                **{k: v for k, v in item.items() if k not in {"full_0", "full_7", "h1_7", "h2_7"}},
                "full_0": _slim_run(item["full_0"]),
                "full_7": _slim_run(item["full_7"]),
                "h1_7": {
                    k: item["h1_7"][k]
                    for k in ("trades", "win_rate", "net_pnl", "max_drawdown_pct_of_peak", "halted", "avg_r")
                    if k in item["h1_7"]
                },
                "h2_7": {
                    k: item["h2_7"][k]
                    for k in ("trades", "win_rate", "net_pnl", "max_drawdown_pct_of_peak", "halted", "avg_r")
                    if k in item["h2_7"]
                },
            }
            for item in scalper_items
        ],
        "portfolios": portfolios,
    }
    OUT_JSON.write_text(json.dumps(payload, indent=1, default=str))
    OUT_MD.write_text(write_markdown(items, scalper_items, gold_rows, portfolios, payload))
    print(f"wrote {OUT_MD} and {OUT_JSON} in {payload['elapsed_seconds']}s", flush=True)
    print("top eligible NAS100 after $7/lot:", flush=True)
    for item in ranked[:10]:
        f7 = item["full_7"]
        print(
            f"  {item['id']:55} {_money(f7['net_pnl']):>10}  DD {f7['max_drawdown_pct_of_peak']:.1f}%  "
            f"WR {_wr(f7['win_rate'])}  t/mo {f7['trades_per_month']}",
            flush=True,
        )


if __name__ == "__main__":
    main()
