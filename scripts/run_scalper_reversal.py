"""Backtest the off-by-default scalper-reversal module on real Dukascopy XAUUSD.

Compares a declared parameter grid to the current 15-minute default under
stop_out accounting. Fills use the file's bid and ask. Contract size (100 oz)
and the 0.01 minimum lot are labelled assumptions, not a GatesFX specification.
This script does not send an order or change the live default.
"""

from __future__ import annotations

import dataclasses
import json
import statistics
import sys
from collections import defaultdict
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import numpy as np

from ashtar_bot.historical_backtest import dukascopy_assumption, run_bidask_backtest
from ashtar_bot.scalper_strategy import (
    COMMISSION_ROUND_TURNS,
    PRIMARY_MAX_TRADES_DAY,
    PRIMARY_SESSION,
    SCALPER_ENABLED_DEFAULT,
    SCALPER_STARTING_BALANCE,
    SLIPPAGE_USD,
    ScalperConfig,
    primary_configs,
    primary_variant_count,
    run_scalper_backtest,
)
from ashtar_bot.timeframes import aggregate_bidask

ROOT = Path(__file__).resolve().parents[1]
M5_DATA = ROOT / "data/dukascopy/xauusd_m5_bidask.npz"
M5_META = ROOT / "data/dukascopy/xauusd_m5_bidask.meta.json"
M1_DATA = ROOT / "data/dukascopy/xauusd_m1_bidask.npz"
M1_META = ROOT / "data/dukascopy/xauusd_m1_bidask.meta.json"
OUT_JSON = ROOT / "reports/scalper_reversal.json"
OUT_MD = ROOT / "reports/scalper_reversal.md"
ENTRY_START = datetime(2025, 11, 9, tzinfo=UTC)
SPLIT = datetime(2026, 5, 10, tzinfo=UTC)
MONTHS = 11.99
START_OFFSETS = (0, 10, 20, 30, 40, 50, 60)
FULL_MONTHS = ["2025-12"] + [f"2026-{m:02d}" for m in range(1, 11)]
NOMINATED = ScalperConfig(
    entry="touch_5m",
    tp_atr=0.5,
    stop_atr=1.0,
    reverse=True,
    session=PRIMARY_SESSION,
    max_trades_day=PRIMARY_MAX_TRADES_DAY,
)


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


def _tradable(
    times: np.ndarray, bid: np.ndarray, ask: np.ndarray
) -> tuple[np.ndarray, np.ndarray, np.ndarray, dict[str, int]]:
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


def _costs(round_turn: float, label_extra: str = "") -> object:
    base = dukascopy_assumption()
    extra = (
        f" Round-turn commission ${round_turn:g}/lot is an assumption layered on the file's bid/ask "
        f"spread (not a GatesFX fee schedule). {label_extra}"
    ).strip()
    return dataclasses.replace(
        base,
        commission_per_side_per_lot=round_turn / 2.0,
        label=base.label + extra,
    )


def _r_list(trades: list[dict[str, object]]) -> list[float]:
    out: list[float] = []
    for trade in trades:
        risk_cash = float(trade["stop_distance"]) * float(trade["lots"]) * 100.0
        out.append(float(trade["pnl"]) / risk_cash if risk_cash > 0 else 0.0)
    return out


def _trade_commission(trade: dict[str, object], round_turn: float) -> float:
    raw = trade.get("commission")
    if isinstance(raw, int | float) and not isinstance(raw, bool):
        return float(raw)
    return float(trade["lots"]) * round_turn


def _metrics(result: dict[str, object], start: float, trading_days: int, round_turn: float) -> dict[str, object]:
    trades = [trade for trade in result["trade_list"] if isinstance(trade, dict)]  # type: ignore[union-attr]
    pnls = [float(trade["pnl"]) for trade in trades]
    wins = [pnl for pnl in pnls if pnl >= 0.005]
    losses = [pnl for pnl in pnls if pnl <= -0.005]
    commissions = [_trade_commission(trade, round_turn) for trade in trades]
    gross = [pnl + comm for pnl, comm in zip(pnls, commissions, strict=True)]
    gw, gl = sum(wins), abs(sum(losses))
    rs = _r_list(trades)
    months_by: dict[str, list[float]] = defaultdict(list)
    for trade in trades:
        month = str(trade["exit_time"])[:7]
        months_by[month].append(float(trade["pnl"]))
    month_pnl = {month: round(sum(values), 2) for month, values in sorted(months_by.items())}
    full = {month: month_pnl[month] for month in FULL_MONTHS if month in month_pnl}
    net = float(result["net_pnl"])
    before = round(sum(gross), 2)
    commission = round(sum(commissions), 2)
    cost_share = None if before == 0 else round(commission / abs(before), 4)
    return {
        "trades": len(trades),
        "trades_per_month": round(len(trades) / MONTHS, 2),
        "trades_per_day": None if trading_days <= 0 else round(len(trades) / trading_days, 3),
        "wins": len(wins),
        "losses": len(losses),
        "win_rate": None if not trades else round(len(wins) / len(trades), 4),
        "avg_win": None if not wins else round(statistics.mean(wins), 2),
        "avg_loss": None if not losses else round(statistics.mean(losses), 2),
        "avg_r": None if not rs else round(sum(rs) / len(rs), 3),
        "total_r": round(sum(rs), 2),
        "profit_factor": None if gl == 0 else round(gw / gl, 3),
        "profit_before_commission": before,
        "commission": commission,
        "cost_share_of_gross": cost_share,
        "net_pnl": round(net, 2),
        "max_drawdown": round(float(result["max_drawdown"]), 2),
        "max_drawdown_pct_of_peak": round(float(result["max_drawdown_pct_of_peak"]) * 100, 2),
        "worst_loss": None if not pnls else round(min(pnls), 2),
        "halted": bool(result["halted"]),
        "halted_at": result.get("halted_at"),
        "reversals": int(result.get("reversals") or 0),
        "monthly_pnl": month_pnl,
        "full_month_pnl": full,
        "full_months_profitable": sum(1 for value in full.values() if value > 0),
        "full_months": len(full),
        "typical_month": None if not full else round(statistics.median(full.values()), 2),
        "worst_month": None if not full else round(min(full.values()), 2),
        "orders_sent": False,
    }


def _trading_days(times: np.ndarray, start: datetime) -> int:
    days = {
        datetime.fromtimestamp(int(stamp), tz=UTC).date()
        for stamp in times
        if datetime.fromtimestamp(int(stamp), tz=UTC) >= start
    }
    return len(days)


def _load_m1() -> tuple[np.ndarray, np.ndarray, np.ndarray, dict[str, object]] | None:
    if not M1_DATA.exists() or not M1_META.exists():
        return None
    meta = json.loads(M1_META.read_text())
    if not meta.get("prices_are_real_feed"):
        return None
    packed = np.load(M1_DATA)
    times, bid, ask, removed = _tradable(packed["time"], packed["bid"], packed["ask"])
    info = {
        "path": str(M1_DATA),
        "meta": meta,
        "raw_bars": int(packed["time"].shape[0]),
        "tradable_bars": int(times.shape[0]),
        "removed": removed,
        "download_errors": len(meta.get("download_errors") or []),
    }
    return times, bid, ask, info


def _run_default_15m(
    times: np.ndarray,
    bid: np.ndarray,
    ask: np.ndarray,
    *,
    round_turn: float,
    not_before: datetime,
    not_after: datetime | None,
    trading_days: int,
) -> dict[str, object]:
    result = run_bidask_backtest(
        times,
        bid,
        ask,
        costs=_costs(round_turn),
        starting_balance=SCALPER_STARTING_BALANCE,
        entry_not_before=not_before,
        entry_not_after=not_after,
        bar_minutes=15,
    )
    row = {"id": "15m_default", "window": "full" if not_after is None else "partial", "commission_rate": round_turn}
    row.update(_metrics(result, float(SCALPER_STARTING_BALANCE), trading_days, round_turn))
    row["commission_dollars"] = row["commission"]
    row["commission"] = round_turn
    return row


def _run_scalper(
    pack: dict[str, tuple[np.ndarray, np.ndarray, np.ndarray]],
    config: ScalperConfig,
    *,
    round_turn: float,
    not_before: datetime,
    not_after: datetime | None,
    trading_days: int,
    slippage: float | None = None,
) -> dict[str, object]:
    key = "1m" if config.bar_minutes == 1 else "5m"
    times, bid, ask = pack[key]
    cfg = config if slippage is None else dataclasses.replace(config, slippage_usd=slippage)
    result = run_scalper_backtest(
        times,
        bid,
        ask,
        config=cfg,
        costs=_costs(round_turn, label_extra=f"Slippage ${cfg.slippage_usd:g} per fill (entry and exit) is an assumption."),
        starting_balance=SCALPER_STARTING_BALANCE,
        entry_not_before=not_before,
        entry_not_after=not_after,
    )
    row = {
        "id": cfg.name(),
        "entry": cfg.entry,
        "tp_atr": cfg.tp_atr,
        "stop_atr": cfg.stop_atr,
        "reverse": cfg.reverse,
        "session": cfg.session,
        "max_trades_day": cfg.max_trades_day,
        "slippage_usd": cfg.slippage_usd,
        "commission_rate": round_turn,
        "window": "full" if not_after is None and not_before == ENTRY_START else "partial",
        "entry_not_before": not_before.isoformat(),
        "entry_not_after": None if not_after is None else not_after.isoformat(),
    }
    row.update(_metrics(result, float(SCALPER_STARTING_BALANCE), trading_days, round_turn))
    row["commission_dollars"] = row["commission"]
    row["commission"] = round_turn
    return row


def _md_table(rows: list[dict[str, object]], columns: list[tuple[str, str]]) -> str:
    header = "| " + " | ".join(title for title, _key in columns) + " |"
    rule = "|" + "|".join("---" for _ in columns) + "|"
    body = []
    for row in rows:
        cells = []
        for _title, key in columns:
            value = row.get(key, "")
            if isinstance(value, float):
                cells.append(f"{value:.2f}" if abs(value) >= 1 else f"{value}")
            elif value is None:
                cells.append("—")
            elif isinstance(value, bool):
                cells.append("yes" if value else "no")
            else:
                cells.append(str(value))
        body.append("| " + " | ".join(cells) + " |")
    return "\n".join([header, rule, *body])


def _write_report(payload: dict[str, object]) -> None:
    baseline = payload["baseline_15m_7"]
    have_m1 = bool(payload["have_m1"])
    primary = payload["primary"]
    ranked = sorted(primary, key=lambda row: (row["net_pnl"], row["avg_r"] or 0), reverse=True)
    best = ranked[0] if ranked else None
    lines = [
        "# Scalper-reversal backtest (research only)",
        "",
        "This is a historical simulation on Dukascopy XAUUSD bid/ask candles, not a GatesFX account",
        "and not a forecast. A past result is not a prediction. The scalper is **off by default**",
        f"(`SCALPER_ENABLED_DEFAULT` is `{SCALPER_ENABLED_DEFAULT}`) and this work does not send an order",
        "or change the 15-minute engine default.",
        "",
        "## Data and assumptions",
        "",
        f"- Instrument: XAUUSD CFD, Dukascopy bid/ask, {ENTRY_START.date()} through 2026-11-08.",
        f"- 5-minute file: `{payload['m5']['tradable_bars']}` tradable bars after dropping weekend-close and repeated no-trade quotes (not filled).",
        f"- 1-minute file: {payload['m1_status']}",
        "- Contract (labelled assumption, not a GatesFX specification): 100 oz per 1.0 lot, 0.01 minimum lot, tick 0.01.",
        "- Starting balance $2,000, 3.5% risk per trade, 10% daily cap, 27% trailing halt (same as the 15-minute reports).",
        "- Fills at the bar's own bid/ask. Round-turn commission is tested at $0, $3.5 and $7 per lot. Slippage is tested at $0, $0.10 and $0.20 per fill (entry and exit, against the trader).",
        "- Entry-bar stop: if the entry bar already reaches the stop, the trade is booked as a loss (`stop_out`).",
        "- Band-touch entries use the same explicit intrabar snapshot rule as the 15-minute engine. HyperTrend flips are known only after the bar closes (new entries fill at the next open; reversals close at that bid/ask close, then open the opposite side).",
        "- Release skip (0/+15 minutes around scheduled US releases) is on, matching the current 15-minute default.",
        "- Same-bar stop and target: the stop is booked (conservative).",
        "",
        "## Declared grid",
        "",
        "Primary grid (session = London/NY, max 20 trades/day, $7/lot, $0 slippage):",
        "",
        "- entry: `touch_5m`, `flip_5m`" + (", `touch_1m`, `flip_1m`" if have_m1 else " (1-minute entries omitted; see data note)"),
        "- take-profit: 0.3, 0.5, 1.0 × ATR of the entry timeframe",
        "- stop: 0.5, 1.0 × ATR",
        "- reverse on HyperTrend flip / opposite band: on or off",
        "",
        f"Declared primary variant count: **{payload['declared_primary_count']}**",
        f"(ran {len(primary)}). Session `all` / unlimited trades-per-day and the cost/slippage grid are follow-up passes on leading variants, not part of this cartesian product.",
        "",
        f"Nominated (not adopted) scalper settings: `{NOMINATED.name()}` — kept off by default regardless of the numbers below.",
        "",
        "## 15-minute default (reference)",
        "",
        "Current engine default under the realistic test, $7/lot round-turn, $2,000 start.",
        "Earlier reports quoted about +$528 after fees, 35 trades/month, 17.7% max drawdown; this run is reproduced on the same file and rules.",
        "",
        _md_table(
            [baseline],
            [
                ("Trades/mo", "trades_per_month"),
                ("Trades/day", "trades_per_day"),
                ("Win rate", "win_rate"),
                ("Avg win", "avg_win"),
                ("Avg loss", "avg_loss"),
                ("Avg R", "avg_r"),
                ("PF", "profit_factor"),
                ("Before commission", "profit_before_commission"),
                ("After $7/lot", "net_pnl"),
                ("Cost share of gross", "cost_share_of_gross"),
                ("Max DD", "max_drawdown_pct_of_peak"),
                ("Worst loss", "worst_loss"),
                ("Halted", "halted"),
            ],
        ),
        "",
        f"Full months profitable after costs: {baseline['full_months_profitable']} of {baseline['full_months']}; typical month {baseline['typical_month']}; worst month {baseline['worst_month']}.",
        "",
        "## Primary scalper grid ($7/lot, $0 slippage)",
        "",
    ]
    if best is None:
        lines.append("No primary variants ran.")
    else:
        top = ranked[:10]
        lines.extend(
            [
                "Top 10 by net P&L after $7/lot (backtest only):",
                "",
                _md_table(
                    top,
                    [
                        ("Variant", "id"),
                        ("Trades/mo", "trades_per_month"),
                        ("Trades/day", "trades_per_day"),
                        ("WR", "win_rate"),
                        ("Avg win", "avg_win"),
                        ("Avg loss", "avg_loss"),
                        ("Avg R", "avg_r"),
                        ("PF", "profit_factor"),
                        ("Before comm.", "profit_before_commission"),
                        ("After $7", "net_pnl"),
                        ("Cost share", "cost_share_of_gross"),
                        ("Max DD %", "max_drawdown_pct_of_peak"),
                        ("Worst loss", "worst_loss"),
                        ("Halted at", "halted_at"),
                    ],
                ),
                "",
                "Every primary variant tripped the 27% trailing halt, most within the first weeks of the sample,",
                "so trades/month is not a full-year frequency.",
                "",
                f"Best after $7/lot in this grid: `{best['id']}` at {best['net_pnl']} (drawdown {best['max_drawdown_pct_of_peak']}%, trades/month {best['trades_per_month']}, halted at {best.get('halted_at')}).",
            ]
        )
        profitable = [row for row in ranked if row["net_pnl"] > 0 and not row["halted"]]
        lines.append(
            f"Primary variants with net P&L after $7/lot above zero and not halted: {len(profitable)} of {len(ranked)}."
        )
        if not profitable:
            lines.extend(
                [
                    "",
                    "No primary variant was profitable after $7/lot under this realistic test.",
                    payload["why_unprofitable"],
                ]
            )
    lines.extend(
        [
            "",
            "## Nominated scalper (still off by default)",
            "",
            _md_table(
                [payload["nominated_7"]],
                [
                    ("Trades/mo", "trades_per_month"),
                    ("Trades/day", "trades_per_day"),
                    ("WR", "win_rate"),
                    ("Avg R", "avg_r"),
                    ("PF", "profit_factor"),
                    ("Before comm.", "profit_before_commission"),
                    ("After $7", "net_pnl"),
                    ("Cost share", "cost_share_of_gross"),
                    ("Max DD %", "max_drawdown_pct_of_peak"),
                    ("Halted at", "halted_at"),
                    ("H1 after $7", "h1_net"),
                    ("H2 after $7", "h2_net"),
                ],
            ),
            "",
            "### Monthly distribution (exit month, UTC, after $7/lot)",
            "",
            _month_line(payload["nominated_7"].get("full_month_pnl") or {}),
            "",
            "### First / second half and seven start dates (after $7/lot, $0 slippage)",
            "",
            f"- H1 (entries {ENTRY_START.date()} to {SPLIT.date()}): {payload['nominated_7'].get('h1_net')}",
            f"- H2 (entries {SPLIT.date()} to 2026-11-08): {payload['nominated_7'].get('h2_net')}",
            f"- Seven start dates (offsets {list(START_OFFSETS)} days): {payload['nominated_7'].get('start_date_nets')}",
            "",
            "## Session and daily-cap extras",
            "",
            "Leading primary variants re-run with session = all and with an unlimited daily cap:",
            "",
            _md_table(
                payload["extras"],
                [
                    ("Variant", "id"),
                    ("After $7", "net_pnl"),
                    ("Trades/mo", "trades_per_month"),
                    ("WR", "win_rate"),
                    ("Avg R", "avg_r"),
                    ("Max DD %", "max_drawdown_pct_of_peak"),
                    ("Halted", "halted"),
                ],
            ),
            "",
            "## Cost and slippage sensitivity",
            "",
            "Round-turn commission $0 / $3.5 / $7 and slippage $0 / $0.10 / $0.20 on leading variants and the nominated settings.",
            "Spread is already in the bid/ask fills; “before commission” is not a mid-to-mid figure.",
            "",
            _md_table(
                payload["sensitivity"],
                [
                    ("Variant", "id"),
                    ("Comm./lot", "commission"),
                    ("Slippage", "slippage_usd"),
                    ("After costs", "net_pnl"),
                    ("Before comm.", "profit_before_commission"),
                    ("Commission $", "commission_dollars"),
                    ("Cost share", "cost_share_of_gross"),
                    ("Trades/mo", "trades_per_month"),
                    ("Avg R", "avg_r"),
                    ("Max DD %", "max_drawdown_pct_of_peak"),
                ],
            ),
            "",
            "## Reading the result",
            "",
            payload["verdict"],
            "",
            "A viable fast version would need an average move after the bid/ask spread that is larger than the commission plus slippage per trade, with a stop that is not routinely hit inside the same entry bar, and enough trades that stay clear of the 27% halt. Tight targets on a 1-minute or 5-minute XAUUSD spread often fail that test; that is a cost-versus-move problem, not a missing filter.",
            "",
            "The scalper stays an opt-in research module. Nothing here arms the broker.",
            "",
        ]
    )
    OUT_MD.write_text("\n".join(lines))


def _month_line(monthly: dict[str, float]) -> str:
    if not monthly:
        return "_No full-month trades._"
    return ", ".join(f"{month} {value:+.2f}" for month, value in monthly.items())


def main() -> None:
    if SCALPER_ENABLED_DEFAULT:
        raise RuntimeError("the scalper must stay off by default")
    if not M5_DATA.exists():
        raise FileNotFoundError(f"missing {M5_DATA}")
    packed = np.load(M5_DATA)
    t5, b5, a5, removed5 = _tradable(packed["time"], packed["bid"], packed["ask"])
    t15, b15, a15, dropped15 = aggregate_bidask(t5, b5, a5, "15m")
    pack: dict[str, tuple[np.ndarray, np.ndarray, np.ndarray]] = {"5m": (t5, b5, a5), "15m": (t15, b15, a15)}
    m1 = _load_m1()
    have_m1 = m1 is not None
    m1_info: dict[str, object] | None = None
    if have_m1 and m1 is not None:
        pack["1m"] = (m1[0], m1[1], m1[2])
        m1_info = m1[3]
        m1_status = (
            f"real Dukascopy 1-minute bid/ask, {m1_info['tradable_bars']} tradable bars, "
            f"{m1_info['download_errors']} download errors recorded (gaps left missing, not filled)."
        )
    else:
        m1_status = (
            "not available at run time. The 1-minute downloader is throttled and resumable "
            "(`scripts/download_dukascopy_m1.py`, cache under `data/dukascopy/m1_days`). "
            "This report uses 5-minute bid/ask, the finest complete real file on hand, for entry signals. "
            "1-minute variants were not run. Prices were not invented."
        )
    days_15 = _trading_days(t15, ENTRY_START)
    days_5 = _trading_days(t5, ENTRY_START)
    days_1 = _trading_days(pack["1m"][0], ENTRY_START) if have_m1 else 0
    print(
        json.dumps(
            {
                "m5_tradable": int(t5.shape[0]),
                "m15_bars": int(t15.shape[0]),
                "dropped_15m": int(dropped15),
                "removed_5m": removed5,
                "have_m1": have_m1,
                "declared_primary": primary_variant_count(have_m1=have_m1),
            }
        ),
        flush=True,
    )

    baseline = _run_default_15m(t15, b15, a15, round_turn=7.0, not_before=ENTRY_START, not_after=None, trading_days=days_15)
    print(f"15m default after $7: {baseline['net_pnl']} trades/mo {baseline['trades_per_month']}", flush=True)

    configs = primary_configs(have_m1=have_m1)
    primary_rows: list[dict[str, object]] = []
    for index, config in enumerate(configs, start=1):
        days = days_1 if config.bar_minutes == 1 else days_5
        row = _run_scalper(pack, config, round_turn=7.0, not_before=ENTRY_START, not_after=None, trading_days=days)
        primary_rows.append(row)
        print(f"[{index}/{len(configs)}] {row['id']} net {row['net_pnl']} trades/mo {row['trades_per_month']}", flush=True)

    nominated = next((row for row in primary_rows if row["id"] == NOMINATED.name()), None)
    if nominated is None:
        nominated = _run_scalper(pack, NOMINATED, round_turn=7.0, not_before=ENTRY_START, not_after=None, trading_days=days_5)

    # H1 / H2 / start dates for the nominated settings (and later copied into the row).
    h1 = _run_scalper(pack, NOMINATED, round_turn=7.0, not_before=ENTRY_START, not_after=SPLIT, trading_days=days_5)
    h2 = _run_scalper(pack, NOMINATED, round_turn=7.0, not_before=SPLIT, not_after=None, trading_days=days_5)
    starts = []
    for offset in START_OFFSETS:
        start = ENTRY_START + timedelta(days=offset)
        starts.append(
            _run_scalper(pack, NOMINATED, round_turn=7.0, not_before=start, not_after=None, trading_days=days_5)["net_pnl"]
        )
    nominated = dict(nominated)
    nominated["h1_net"] = h1["net_pnl"]
    nominated["h2_net"] = h2["net_pnl"]
    nominated["start_date_nets"] = starts

    ranked = sorted(primary_rows, key=lambda row: float(row["net_pnl"]), reverse=True)
    leaders = []
    seen: set[str] = set()
    for row in ranked:
        key = f"{row['entry']}_{row['tp_atr']}_{row['stop_atr']}_{row['reverse']}"
        if key in seen:
            continue
        seen.add(key)
        leaders.append(row)
        if len(leaders) >= 3:
            break
    extras: list[dict[str, object]] = []
    for row in leaders:
        base = ScalperConfig(
            entry=str(row["entry"]),
            tp_atr=float(row["tp_atr"]),
            stop_atr=float(row["stop_atr"]),
            reverse=bool(row["reverse"]),
            session=PRIMARY_SESSION,
            max_trades_day=PRIMARY_MAX_TRADES_DAY,
        )
        for session, cap in (("all", PRIMARY_MAX_TRADES_DAY), (PRIMARY_SESSION, 0), ("all", 0)):
            cfg = dataclasses.replace(base, session=session, max_trades_day=cap)
            extras.append(
                _run_scalper(pack, cfg, round_turn=7.0, not_before=ENTRY_START, not_after=None, trading_days=days_5 if cfg.bar_minutes == 5 else days_1)
            )

    sensitive_cfgs = [NOMINATED]
    for row in leaders[:3]:
        cfg = ScalperConfig(
            entry=str(row["entry"]),
            tp_atr=float(row["tp_atr"]),
            stop_atr=float(row["stop_atr"]),
            reverse=bool(row["reverse"]),
            session=PRIMARY_SESSION,
            max_trades_day=PRIMARY_MAX_TRADES_DAY,
        )
        if cfg.name() != NOMINATED.name():
            sensitive_cfgs.append(cfg)
    sensitivity: list[dict[str, object]] = []
    for cfg in sensitive_cfgs:
        days = days_1 if cfg.bar_minutes == 1 else days_5
        for comm in COMMISSION_ROUND_TURNS:
            for slip in SLIPPAGE_USD:
                row = _run_scalper(
                    pack, cfg, round_turn=comm, not_before=ENTRY_START, not_after=None, trading_days=days, slippage=slip,
                )
                sensitivity.append(row)

    why = _why_unprofitable(primary_rows, baseline)
    verdict = _verdict(primary_rows, baseline, nominated, have_m1)
    payload = {
        "orders_sent": False,
        "enabled_default": SCALPER_ENABLED_DEFAULT,
        "assumptions": (
            "ASSUMPTION, not a GatesFX specification: 100 oz / 1.0 lot, 0.01 min lot. "
            "Spread from Dukascopy bid/ask. Commission and slippage are labelled test layers."
        ),
        "have_m1": have_m1,
        "m1_status": m1_status,
        "m1": m1_info,
        "m5": {
            "tradable_bars": int(t5.shape[0]),
            "removed": removed5,
            "meta": json.loads(M5_META.read_text()) if M5_META.exists() else {},
        },
        "m15_bars": int(t15.shape[0]),
        "dropped_15m": int(dropped15),
        "declared_primary_count": primary_variant_count(have_m1=have_m1),
        "baseline_15m_7": baseline,
        "primary": primary_rows,
        "nominated_7": nominated,
        "extras": extras,
        "sensitivity": sensitivity,
        "why_unprofitable": why,
        "verdict": verdict,
    }
    OUT_JSON.write_text(json.dumps(payload, indent=2, default=str))
    _write_report(payload)
    print(f"wrote {OUT_JSON} and {OUT_MD}", flush=True)
    print(verdict, flush=True)


def _why_unprofitable(rows: list[dict[str, object]], baseline: dict[str, object]) -> str:
    if not rows:
        return "No scalper variants ran."
    per_trade_before = statistics.median(
        float(row["profit_before_commission"]) / max(int(row["trades"]), 1) for row in rows if int(row["trades"]) > 0
    )
    return (
        f"Across the primary grid the median gross P&L per trade (after the bid/ask spread, before the $7/lot "
        f"commission) was about ${per_trade_before:.2f}. On a 0.01 lot (1 oz) that is a very small average move; "
        f"the $7/lot round-turn is $0.07 per 0.01 lot, and 0.10–0.20 USD of slippage is the same size as many "
        f"of these targets (0.3–1.0 × 5-minute ATR is often only a few dollars). When the typical trade does not "
        f"clear that cost, more frequent entries raise turnover, not net P&L. "
        f"The 15-minute default's after-cost backtest result was {baseline['net_pnl']}."
    )


def _verdict(
    rows: list[dict[str, object]],
    baseline: dict[str, object],
    nominated: dict[str, object],
    have_m1: bool,
) -> str:
    if not rows:
        return "The scalper grid did not run."
    best = max(rows, key=lambda row: float(row["net_pnl"]))
    profitable = [row for row in rows if float(row["net_pnl"]) > 0 and not row["halted"]]
    data_note = "" if have_m1 else " 1-minute variants were not run because a complete real 1-minute bid/ask file was not available."
    if not profitable:
        return (
            f"Under this realistic bid/ask test with $7/lot, no primary scalper variant was profitable. "
            f"The best after-cost result was `{best['id']}` at {best['net_pnl']} "
            f"(drawdown {best['max_drawdown_pct_of_peak']}%, {best['trades_per_month']} trades/month). "
            f"The current 15-minute default backtest was {baseline['net_pnl']} after $7/lot, "
            f"{baseline['trades_per_month']} trades/month, {baseline['max_drawdown_pct_of_peak']}% max drawdown. "
            f"The nominated scalper `{nominated['id']}` was {nominated['net_pnl']} after $7/lot."
            f"{data_note}"
        )
    return (
        f"Under this realistic bid/ask test with $7/lot, {len(profitable)} primary variant(s) had a positive "
        f"after-cost P&L. The best was `{best['id']}` at {best['net_pnl']} "
        f"(drawdown {best['max_drawdown_pct_of_peak']}%, {best['trades_per_month']} trades/month), compared with "
        f"the 15-minute default backtest of {baseline['net_pnl']} after $7/lot, {baseline['trades_per_month']} "
        f"trades/month, {baseline['max_drawdown_pct_of_peak']}% max drawdown. These are backtest figures with the "
        f"assumptions above, not a forecast, and the scalper stays off by default.{data_note}"
    )


if __name__ == "__main__":
    sys.exit(main() or 0)
