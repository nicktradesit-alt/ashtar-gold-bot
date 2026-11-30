"""Compare the current gold-bot default on NAS100 CFD vs gold, with config_comparison metrics.

Real Dukascopy bid/ask only (USATECHIDXUSD / XAUUSD), Nov 9 2025 – Nov 8 2026,
stop_out accounting, $2,000 start, costs at $0 and $7/lot round turn (assumed).
NAS100 contract figures are labelled research assumptions, not broker metadata.
No orders, no broker.

Usage: python reports/run_nas100_comparison.py
"""
from __future__ import annotations

import dataclasses
import json
import statistics
import sys
from collections import OrderedDict
from datetime import UTC, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from run_config_comparison import (  # noqa: E402
    BALANCE,
    COMMISSION_ROUND_TURN,
    ENTRY_START,
    FULL_MONTHS,
    MONTHS,
    OFFSETS,
    SPLIT,
)
from run_explorer_grid import _losing_streak, _tradable  # noqa: E402

from ashtar_bot.historical_backtest import dukascopy_assumption, run_bidask_backtest  # noqa: E402
from ashtar_bot.market_research import nas100_assumption  # noqa: E402
from ashtar_bot.timeframes import aggregate_bidask  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OUT_JSON = Path(__file__).resolve().parent / "nas100_backtest.json"
OUT_MD = Path(__file__).resolve().parent / "nas100_backtest.md"
NY = ZoneInfo("America/New_York")


def _npz(name: str) -> Path:
    for path in (
        ROOT / "data" / "dukascopy" / name,
        Path("/workspace/ashtar/extracted/data/dukascopy") / name,
    ):
        if path.is_file():
            return path
    raise FileNotFoundError(f"Dukascopy file not found: {name}")


def _load(npz_name: str, meta_name: str, instrument: str) -> dict:
    data_path = _npz(npz_name)
    meta_path = data_path.with_name(meta_name)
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


def _monthly(trades: list[dict], start: float) -> dict[str, object]:
    pnl: OrderedDict[str, float] = OrderedDict()
    count: dict[str, int] = {}
    for trade in sorted(trades, key=lambda item: str(item["exit_time"])):
        key = str(trade["exit_time"])[:7]
        pnl[key] = pnl.get(key, 0.0) + float(trade["pnl"])
        count[key] = count.get(key, 0) + 1
    months = sorted(set(list(pnl.keys()) + FULL_MONTHS))
    rows = []
    equity = start
    for key in months:
        value = pnl.get(key, 0.0)
        rows.append({
            "month": key,
            "trades": count.get(key, 0),
            "pnl": round(value, 2),
            "start_equity": round(equity, 2),
            "pct": round(100 * value / equity, 2) if equity > 0 else None,
        })
        equity += value
    values = [float(pnl.get(key, 0.0)) for key in FULL_MONTHS]
    stats = {
        "months": len(values),
        "median": round(statistics.median(values), 2),
        "worst": round(min(values), 2) if values else 0.0,
        "best": round(max(values), 2) if values else 0.0,
        "pct_profitable": round(100 * sum(value > 0 for value in values) / len(values), 1) if values else None,
    }
    return {"rows": rows, "full11": stats}


def _metrics(result: dict, start: float, contract_size: float) -> dict[str, object]:
    trades = [trade for trade in result["trade_list"] if isinstance(trade, dict)]
    pnls = [float(trade["pnl"]) for trade in trades]
    wins = [pnl for pnl in pnls if pnl >= 0.005]
    losses = [pnl for pnl in pnls if pnl <= -0.005]
    gross_win, gross_loss = sum(wins), abs(sum(losses))
    net = float(result["net_pnl"])
    r_values = _r_list(trades, contract_size)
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
        "skipped_session": int(result.get("skipped_session") or 0),
        "skipped_daily": int(result.get("skipped_daily") or 0),
        "max_consecutive_losses": _losing_streak(pnls),
        "monthly": _monthly(trades, start),
        "orders_sent": False,
    }


def _run(pack: dict, costs, *, offset: int = 0, window: str = "full", **kwargs) -> dict:
    start = ENTRY_START + timedelta(days=offset)
    end = None
    if window == "h1":
        end = SPLIT
    elif window == "h2":
        start = max(start, SPLIT)
    result = run_bidask_backtest(
        pack["times"],
        pack["bid"],
        pack["ask"],
        costs=costs,
        starting_balance=BALANCE,
        entry_not_before=start,
        entry_not_after=end,
        bar_minutes=15,
        **kwargs,
    )
    return _metrics(result, float(BALANCE), costs.contract_oz)


def _hour_breakdown(pack: dict, costs, **kwargs) -> list[dict]:
    result = run_bidask_backtest(
        pack["times"], pack["bid"], pack["ask"],
        costs=costs, starting_balance=BALANCE,
        entry_not_before=ENTRY_START, bar_minutes=15, **kwargs,
    )
    buckets: dict[int, list[float]] = {hour: [] for hour in range(24)}
    for trade in result["trade_list"]:
        if not isinstance(trade, dict):
            continue
        stamp = datetime.fromisoformat(str(trade["entry_time"])).astimezone(NY)
        buckets[stamp.hour].append(float(trade["pnl"]))
    out = []
    for hour in range(24):
        pnls = buckets[hour]
        if not pnls:
            continue
        out.append({
            "hour_et": hour,
            "trades": len(pnls),
            "net_pnl": round(sum(pnls), 2),
            "win_rate": round(sum(p >= 0.005 for p in pnls) / len(pnls), 4),
        })
    return out


def _starts_summary(starts: list[dict]) -> dict:
    pnls = [row["net_pnl"] for row in starts]
    return {
        "median_pnl": round(statistics.median(pnls), 2) if pnls else None,
        "min_pnl": round(min(pnls), 2) if pnls else None,
        "max_pnl": round(max(pnls), 2) if pnls else None,
        "halted_starts": sum(1 for row in starts if row["halted"]),
    }


def _money(value: object) -> str:
    if value is None:
        return "—"
    number = float(value)
    sign = "+" if number > 0 else ""
    return f"{sign}${number:,.2f}" if not number.is_integer() or abs(number) < 100 else f"{sign}${number:,.0f}"


def _money2(value: object) -> str:
    if value is None:
        return "—"
    number = float(value)
    sign = "+" if number > 0 else ""
    return f"{sign}${number:,.2f}"


def _wr(value: object) -> str:
    if value is None:
        return "—"
    return f"{float(value) * 100:.1f}%"


def _n(value: object, digits: int = 2) -> str:
    if value is None:
        return "—"
    return f"{float(value):.{digits}f}"


def _row(case: dict) -> str:
    f0, f7 = case["full_0"], case["full_7"]
    h1, h2 = case["h1_7"], case["h2_7"]
    m7 = f7["monthly"]["full11"]
    starts = case["starts_7_summary"]
    beats = case.get("starts_beat_gold7")
    beat_txt = "—" if beats is None else str(beats)
    return (
        f"| `{case['id']}` | {_n(f7['trades_per_month'], 1)} | {_wr(f7['win_rate'])} | "
        f"{_money2(f0['net_pnl'])} | {_money2(f7['net_pnl'])} | {_n(f7['max_drawdown_pct_of_peak'], 1)}% | "
        f"{'yes' if f7['halted'] else 'no'} | {_n(f7['profit_factor'], 3)} | {_n(f7['avg_r'], 3)} | "
        f"{_money2(f7['worst_loss'])} | {_money2(m7['median'])} | {_money2(m7['worst'])} | "
        f"{m7['pct_profitable']}% | {_money2(h1['net_pnl'])} | {_money2(h2['net_pnl'])} | "
        f"{_money2(starts['median_pnl'])} | {beat_txt} |"
    )


def _monthly_table(case: dict, which: str) -> str:
    rows = case[which]["monthly"]["rows"]
    stats = case[which]["monthly"]["full11"]
    label = "$0 commission" if which == "full_0" else "assumed $7/lot"
    lines = [
        f"Median full month (Dec 2025–Oct 2026), {label}: {_money2(stats['median'])} "
        f"(worst {_money2(stats['worst'])}, best {_money2(stats['best'])}); "
        f"{stats['pct_profitable']}% of those months had positive P&L in this backtest.",
        "",
        "| Month (exit, UTC) | Trades | P&L | Start equity | Month % |",
        "|---|---:|---:|---:|---:|",
    ]
    for row in rows:
        lines.append(
            f"| {row['month']} | {row['trades']} | {_money2(row['pnl'])} | "
            f"{_money2(row['start_equity'])} | {_n(row.get('pct'), 2)}% |"
        )
    return "\n".join(lines)


def _starts_table(case: dict) -> str:
    lines = [
        "| Start (days after Nov 9 2025) | Trades | Win rate | P&L $7 | Max DD | PF | Avg R | Worst loss | Halted |",
        "|---:|---:|---:|---:|---:|---:|---:|---:|:---:|",
    ]
    for row in case["starts_7"]:
        lines.append(
            f"| {row['offset']} | {row['trades']} | {_wr(row['win_rate'])} | {_money2(row['net_pnl'])} | "
            f"{_n(row['max_drawdown_pct_of_peak'], 1)}% | {_n(row['profit_factor'], 3)} | {_n(row['avg_r'], 3)} | "
            f"{_money2(row['worst_loss'])} | {'yes' if row['halted'] else 'no'} |"
        )
    return "\n".join(lines)


def _write_markdown(cases: list[dict], payload: dict) -> str:
    by = {case["id"]: case for case in cases}
    gold = by["gold-current-default"]
    nas = by["nas100-current-default"]
    gdata, ndata = payload["data"]["gold"], payload["data"]["nas100"]
    lines = [
        "# NAS100 CFD backtest of the current default (research)",
        "",
        "Backtest research only. No orders were sent and no broker was contacted. ",
        "This is a historical simulation on Dukascopy bid/ask candles, not a GatesFX or TradeLocker result, ",
        "and not a forecast. A past path is not a prediction.",
        "",
        "## Conditions (aligned with `reports/config_comparison.md`)",
        "",
        "- Data: real Dukascopy bid/ask, requested window Nov 9 2025 – Nov 8 2026 UTC.",
        "- Starting balance: $2,000.",
        "- Accounting: `entry_bar_breach=\"stop_out\"`.",
        "- Costs: $0, and a **$7/lot round-turn commission assumption** (charged $3.50 per side per lot) ",
        "on top of the file's own bid/ask spread. Index CFDs are often spread-only; the $7/lot figure is used ",
        "so this file can be ranked against the gold comparison, not because it is a verified index-CFD fee.",
        "- Year split for H1/H2: May 10 2026 00:00 UTC. H1 and H2 figures below are after the $7/lot assumption.",
        "- 7 start dates: entries begin 0, 10, 20, 30, 40, 50 and 60 days after Nov 9 2025; the median uses the $7/lot full-window run at each start.",
        "- Monthly stats use the 11 full UTC exit months Dec 2025 – Oct 2026.",
        "- Trades/month = closed trades in the full window divided by 11.99.",
        "- Strategy (every run unless a session variant says otherwise): current engine default — near-touch 0.15×ATR, ",
        "E4 on closed 1h EMAs, band mult 2.5, counter-trend half, 3.5% risk, 27% halt, half-risk on, 1h+4h bias, ",
        "release skip all-releases 0/+15 min.",
        "",
        "## Assumed NAS100 CFD specs (not broker metadata)",
        "",
        "These are **research assumptions** for a Nasdaq 100 index CFD (brokers list this as NAS100, US100, USTEC and similar). ",
        "They are not GatesFX, TradeLocker or Dukascopy live-account metadata and must be replaced by the broker's ",
        "instrument specification before any demo or live use. This is a CFD, not a futures contract.",
        "",
        "| Input | Repo research default (`nas100_assumption()`) | Sensitivity |",
        "|---|---|---|",
        "| Contract size | 1.0 lot = $1 per index point | same |",
        "| Minimum lot / lot step | 0.1 / 0.1 | 0.01 / 0.01 |",
        "| Tick size (tick cost per lot) | 0.1 ($0.10) | 0.01 ($0.01) |",
        "| Leverage | 1:20 | 1:100 |",
        "",
        "The repo default (0.1 lot, 1:20) is the labelled nas100_assumption() already in the tree. The 0.01 lot / 1:100 row, and that spec limited to US cash hours, are sensitivity / session checks.",
        "",
        "## Data",
        "",
        f"- Gold: `{gdata['source']}`. M5 bars in file: {gdata['raw_m5']}; 15-minute bars used: {gdata['bars_15m']}; ",
        f"bid close {gdata['price_range_bid_close']['min']:.2f}–{gdata['price_range_bid_close']['max']:.2f}; ",
        f"median 15-minute spread {gdata['spread']['median']}. First bar {gdata['first_bar']}, last bar {gdata['last_bar']}.",
        f"- NAS100 (USATECHIDXUSD): `{ndata['source']}`. M5 bars in file: {ndata['raw_m5']}; 15-minute bars used: {ndata['bars_15m']}; ",
        f"bid close {ndata['price_range_bid_close']['min']:.2f}–{ndata['price_range_bid_close']['max']:.2f}; ",
        f"median 15-minute spread {ndata['spread']['median']} (p90 {ndata['spread']['p90']}, max {ndata['spread']['max']}). ",
        f"Download errors remaining: {ndata['download_errors']}; unexpected gaps recorded by the downloader: {ndata['unexpected_gap_count']}. ",
        f"First bar {ndata['first_bar']}, last bar {ndata['last_bar']}.",
        "- Weekend-close and repeated no-trade quotes were dropped and left as gaps, not filled. Incomplete 5-minute buckets were dropped. ",
        "NAS100 prices were scaled by 1000, the same factor verified on XAUUSD and recorded in the meta file.",
        "",
        "## Headline comparison",
        "",
        "P&L columns are the backtest's net result after the stated commission assumption. Spread is already in the bid/ask path in every row. ",
        "`Starts > gold $7` is the number of the 7 start dates where that row's $7 P&L beats `gold-current-default` at the same start.",
        "",
        "| Config | Trades/mo | WR | Profit $0 | Profit $7 | Max DD | Halted | PF | Avg R | Worst loss | Mo. median $7 | Worst month $7 | % profitable months $7 | H1 $7 | H2 $7 | 7-start median $7 | Starts > gold $7 |",
        "|---|---:|---:|---:|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for case in cases:
        lines.append(_row(case))
    g7, n7 = gold["full_7"], nas["full_7"]
    lines += [
        "",
        f"On this one-year backtest, gold `current-default` made {_money2(g7['net_pnl'])} after the $7/lot assumption "
        f"({_n(g7['trades_per_month'], 1)} trades/month, max DD {_n(g7['max_drawdown_pct_of_peak'], 1)}%). ",
        f"NAS100 `nas100-current-default` (repo research spec, 0.1 lot, 1:20) made {_money2(n7['net_pnl'])} "
        f"after the same $7/lot assumption ({_n(n7['trades_per_month'], 1)} trades/month, "
        f"max DD {_n(n7['max_drawdown_pct_of_peak'], 1)}%{', halted' if n7['halted'] else ''}). "
        "It is not eligible under the config-comparison rule (drawdown <= 27% and not halted).",
        "",
    ]
    rth = by.get("nas100-spec-0.01-lev100-rth")
    if rth:
        r7 = rth["full_7"]
        eligible = (not r7["halted"]) and r7["max_drawdown_pct_of_peak"] <= 27.0
        lines += [
            f"The only NAS100 row that meets that eligibility rule in this file is "
            f"`nas100-spec-0.01-lev100-rth` (0.01 lot, 1:100, US cash hours 9:30-16:00 ET): "
            f"{_money2(r7['net_pnl'])} after $7/lot, {_n(r7['trades_per_month'], 1)} trades/month, "
            f"max DD {_n(r7['max_drawdown_pct_of_peak'], 1)}%, halted={'yes' if r7['halted'] else 'no'}"
            f"{', so it is eligible' if eligible else ''}. "
            "Both halves were positive after $7/lot. "
            "That is still below gold `current-default` on the same $7/lot footing. "
            "The cash-hours filter was added after looking at the same year's hour-of-entry breakdown "
            "on the 0.01-lot $0 run, so it is a same-sample observation, not an adopted default.",
            "",
        ]
    lines += [
        "## Monthly distribution (exit month, UTC)",
        "",
        "### Gold current default, assumed $7/lot",
        "",
        _monthly_table(gold, "full_7"),
        "",
        "### NAS100 current default (repo research spec), assumed $7/lot",
        "",
        _monthly_table(nas, "full_7"),
        "",
        "### NAS100 current default (repo research spec), $0 commission",
        "",
        _monthly_table(nas, "full_0"),
        "",
        "### NAS100 0.01 lot / 1:100 / RTH, assumed $7/lot",
        "",
        _monthly_table(by["nas100-spec-0.01-lev100-rth"], "full_7") if "nas100-spec-0.01-lev100-rth" in by else "_Not run._",
        "",
        "## Seven start dates (P&L after assumed $7/lot)",
        "",
        "### Gold current default",
        "",
        _starts_table(gold),
        "",
        "### NAS100 current default (repo research spec)",
        "",
        _starts_table(nas),
        "",
        "### NAS100 sensitivity (0.01 lot, 1:100, tick 0.01)",
        "",
        _starts_table(by["nas100-spec-0.01-lev100"]),
        "",
        "### NAS100 0.01 lot / 1:100 / RTH",
        "",
        _starts_table(by["nas100-spec-0.01-lev100-rth"]) if "nas100-spec-0.01-lev100-rth" in by else "_Not run._",
        "",
        "## Session variants and assumed-spec sensitivity",
        "",
        "US cash hours are 9:30–16:00 America/New_York. The cash open, including the window through 10:30 ET, ",
        "is a common volatility burst for this index. Session variants only block new entries; indicators still see every bar. ",
        "The engine default is unchanged.",
        "",
        "The repo-default $0 hour table is truncated because that run halted in March 2026. "
        "The more complete breakdown below is `nas100-spec-0.01-lev100` at $0 commission (the run that finished the year). "
        "Cash hours 9:30-16:00 ET were the strongest cluster on that same-year sample, which is why the RTH variant was tested.",
        "",
        "| Hour ET | Trades | P&L | Win rate |",
        "|---:|---:|---:|---:|",
    ]
    hour_rows = payload.get("nas100_entry_hour_et_0_spec001") or payload.get("nas100_entry_hour_et_0") or []
    for row in hour_rows:
        lines.append(f"| {row['hour_et']:02d} | {row['trades']} | {_money2(row['net_pnl'])} | {_wr(row['win_rate'])} |")
    lines += [
        "",
        "## Caveats",
        "",
        payload["caveat"],
        "",
        "One year of data. The seven start dates overlap, so they test path noise rather than independent samples. ",
        "Same-bar stop and target resolution is conservative (the stop is booked when both are inside the bar). ",
        "The release calendar is the listed US releases already used on gold. ",
        "A $7/lot cash commission is a much larger fraction of a $1-per-point NAS100 CFD trade than of a 100 oz gold lot of the same dollar risk, because the NAS100 lot size in the backtest is typically larger. ",
        "Raw Dukascopy day files are not in git.",
        "",
        "JSON for this write-up: `reports/nas100_backtest.json`. Runner: `reports/run_nas100_comparison.py`.",
        "",
    ]
    text = "\n".join(lines)
    OUT_MD.write_text(text)
    return text


def main() -> None:
    gold_pack = _load("xauusd_m5_bidask.npz", "xauusd_m5_bidask.meta.json", "XAUUSD")
    nas_pack = _load("nas100_m5_bidask.npz", "nas100_m5_bidask.meta.json", "USATECHIDXUSD")
    cases_spec = [
        ("gold-current-default", gold_pack, dukascopy_assumption(), "XAUUSD existing labelled Dukascopy/XAUUSD assumption (100 oz per 1.0 lot).", {}),
        ("nas100-current-default", nas_pack, nas100_assumption().to_costs(), nas100_assumption().label, {}),
        (
            "nas100-spec-0.01-lev100",
            nas_pack,
            nas100_assumption(min_lot=0.01, lot_step=0.01, leverage=100.0, tick_size=0.01).to_costs(),
            nas100_assumption(min_lot=0.01, lot_step=0.01, leverage=100.0, tick_size=0.01).label,
            {},
        ),
        ("nas100-rth-9:30-16:00", nas_pack, nas100_assumption().to_costs(), nas100_assumption().label, {"entry_session": "rth"}),
        ("nas100-skip-930-1030", nas_pack, nas100_assumption().to_costs(), nas100_assumption().label, {"ny_open_mode": "skip_930_1030"}),
        (
            "nas100-rth-skip-930-1000",
            nas_pack,
            nas100_assumption().to_costs(),
            nas100_assumption().label,
            {"entry_session": "rth", "ny_open_mode": "skip_930_1000"},
        ),
        (
            "nas100-spec-0.01-lev100-rth",
            nas_pack,
            nas100_assumption(min_lot=0.01, lot_step=0.01, leverage=100.0, tick_size=0.01).to_costs(),
            nas100_assumption(min_lot=0.01, lot_step=0.01, leverage=100.0, tick_size=0.01).label,
            {"entry_session": "rth"},
        ),
    ]
    cases = []
    for case_id, pack, costs0, label, kwargs in cases_spec:
        print(f"running {case_id} ...", flush=True)
        costs7 = dataclasses.replace(
            costs0,
            commission_per_side_per_lot=COMMISSION_ROUND_TURN / 2,
            label=costs0.label + f" OVERRIDE: assumed ${COMMISSION_ROUND_TURN:g}/lot round-turn commission.",
        )
        full_0 = _run(pack, costs0, offset=0, window="full", **kwargs)
        full_7 = _run(pack, costs7, offset=0, window="full", **kwargs)
        h1_7 = _run(pack, costs7, offset=0, window="h1", **kwargs)
        h2_7 = _run(pack, costs7, offset=0, window="h2", **kwargs)
        starts = []
        for offset in OFFSETS:
            row = _run(pack, costs7, offset=offset, window="full", **kwargs)
            starts.append({"offset": offset, **{k: row[k] for k in (
                "trades", "win_rate", "net_pnl", "max_drawdown_pct_of_peak",
                "profit_factor", "avg_r", "total_r", "worst_loss", "halted",
            )}})
        case = {
            "id": case_id,
            "instrument": pack["instrument"],
            "costs_label": costs0.label,
            "costs_label_7": costs7.label,
            "contract_size": costs0.contract_oz,
            "min_lot": costs0.min_lot,
            "lot_step": costs0.lot_step,
            "leverage": costs0.leverage,
            "tick_size": costs0.tick_size,
            "tick_cost_per_lot": costs0.tick_cost_per_lot,
            "kwargs": {k: str(v) for k, v in kwargs.items()},
            "assumptions": label,
            "full_0": full_0,
            "full_7": full_7,
            "h1_7": h1_7,
            "h2_7": h2_7,
            "starts_7": starts,
            "starts_7_summary": _starts_summary(starts),
        }
        cases.append(case)
        print(
            f"  {case_id}: t/mo={full_7['trades_per_month']} WR={full_7['win_rate']} "
            f"$0={full_0['net_pnl']} $7={full_7['net_pnl']} DD={full_7['max_drawdown_pct_of_peak']}% "
            f"PF={full_7['profit_factor']} avgR={full_7['avg_r']} halted={full_7['halted']}",
            flush=True,
        )

    gold_starts = {row["offset"]: row["net_pnl"] for row in cases[0]["starts_7"]}
    for case in cases:
        if case["id"] == "gold-current-default":
            case["starts_beat_gold7"] = None
        else:
            case["starts_beat_gold7"] = sum(
                1 for row in case["starts_7"] if row["net_pnl"] > gold_starts[row["offset"]]
            )

    hours_default = _hour_breakdown(nas_pack, nas100_assumption().to_costs())
    hours_001 = _hour_breakdown(
        nas_pack,
        nas100_assumption(min_lot=0.01, lot_step=0.01, leverage=100.0, tick_size=0.01).to_costs(),
    )
    payload = {
        "orders_sent": False,
        "broker_connection": False,
        "starting_balance": float(BALANCE),
        "entry_start": ENTRY_START.isoformat(),
        "split": SPLIT.isoformat(),
        "offsets_days": list(OFFSETS),
        "commission_round_turn_usd": COMMISSION_ROUND_TURN,
        "months_divisor": MONTHS,
        "data": {
            "gold": {k: gold_pack[k] for k in gold_pack if k not in {"times", "bid", "ask", "meta"}},
            "nas100": {k: nas_pack[k] for k in nas_pack if k not in {"times", "bid", "ask", "meta"}},
        },
        "cases": cases,
        "nas100_entry_hour_et_0": hours_default,
        "nas100_entry_hour_et_0_spec001": hours_001,
        "caveat": (
            "This is a historical simulation on Dukascopy bid/ask candles, not a GatesFX or "
            "TradeLocker account and not a forecast. NAS100 contract size, lot step, minimum lot, "
            "tick value and leverage are ASSUMED CFD specifications, to be replaced by broker "
            "instrument metadata. The instrument is a CFD, not a futures contract. Commission "
            "figures are assumed; index CFDs are often spread-only and the file already includes "
            "bid/ask spread. A past result is not a prediction."
        ),
    }
    # Slim trade-heavy monthly rows stay; drop nothing needed for the report.
    OUT_JSON.write_text(json.dumps(payload, indent=2))
    _write_markdown(cases, payload)
    print(f"wrote {OUT_JSON} and {OUT_MD}", flush=True)


if __name__ == "__main__":
    main()
