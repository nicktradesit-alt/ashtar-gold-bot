"""A registry of every bot variant, so they can all be backtested and compared side by side.

Nothing here changes an existing bot. Each entry is a named, frozen recipe that calls one of
the existing engines with fixed options:

- ``nwe``: the snapshot-band engine (``historical_backtest.run_bidask_backtest``) on M5 bid/ask
- ``ht_flip``: the Nick Trades HyperTrend flip backtest (``hypertrend_entries``) on M5 bid/ask
- ``nick_hft``: the HyperTrend 15m/5m-structure, 1m-entry scalper (``nick_hft``) on M1 bid/ask

New variants are only ever added (the refinement loop appends to ``reports/bot_zoo/discovered.json``).
Backtest only: no broker, no orders.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

import numpy as np

from ashtar_bot.historical_backtest import LEGACY_SNAPSHOT_OPTIONS, CostAssumptions, run_bidask_backtest
from ashtar_bot.hypertrend_entries import run_hypertrend_flip_backtest
from ashtar_bot.market_research import summarize
from ashtar_bot.nick_hft import HftConfig, run_nick_hft
from ashtar_bot.releases import load_release_times

DISCOVERED = Path("reports/bot_zoo/discovered.json")


@dataclass(frozen=True)
class Bot:
    name: str
    engine: str  # "nwe", "ht_flip" or "nick_hft"
    description: str
    options: dict[str, object] = field(default_factory=dict)
    parent: str | None = None

    @property
    def needs_m1(self) -> bool:
        return self.engine == "nick_hft"

    @property
    def uses_future_data(self) -> bool:
        """``entry_bar_breach="skip"`` drops trades whose entry bar later hits the stop: it peeks ahead."""

        return self.engine == "nwe" and self.options.get("entry_bar_breach") == "skip"


def _nwe(name: str, description: str, base: dict[str, object] | None = None, **options: object) -> Bot:
    merged = dict(base or {})
    merged.update(options)
    return Bot(name, "nwe", description, merged)


LEGACY = dict(LEGACY_SNAPSHOT_OPTIONS)

BUILT_IN: tuple[Bot, ...] = (
    # The original bots, unchanged.
    _nwe("readme_locked_1h", "README locked rule, 1h HyperTrend filter", LEGACY, mode="1h"),
    _nwe("readme_locked_1h4h", "README locked rule, 1h+4h HyperTrend filter", LEGACY, mode="1h+4h"),
    _nwe("default_1h", "Engine default (refined by Grok R2/R3), 1h filter", mode="1h"),
    _nwe("default_1h4h", "Engine default (refined by Grok R2/R3), 1h+4h filter", mode="1h+4h"),
    # The README rule with the realistic entry-bar rule (a stop hit inside the entry bar is a loss).
    _nwe("readme_locked_1h_real", "README locked rule, 1h filter, entry-bar stop counted as a loss", LEGACY,
         mode="1h", entry_bar_breach="stop_out"),
    _nwe("readme_locked_1h4h_real", "README locked rule, 1h+4h filter, entry-bar stop counted as a loss", LEGACY,
         mode="1h+4h", entry_bar_breach="stop_out"),
    Bot("ht_flip_1h4h", "ht_flip", "HyperTrend flip, 1h+4h filter, margin target",
        {"htf_mode": "1h+4h", "exit_on_opposite_flip": False}),
    Bot("ht_flip_1h4h_flip_exit", "ht_flip", "HyperTrend flip, 1h+4h filter, exit on opposite flip",
        {"htf_mode": "1h+4h", "exit_on_opposite_flip": True}),
    Bot("ht_flip_unfiltered", "ht_flip", "HyperTrend flip with no trend filter",
        {"htf_mode": None, "exit_on_opposite_flip": False}),
    # New NWE variants aimed at the trades the filters block.
    _nwe("nwe_1h2h", "Engine default with a 1h+2h filter instead of 1h+4h", mode="1h+2h"),
    _nwe("nwe_htf_agree", "Engine default; uses 1h+2h when 1h and 2h agree, else 1h+4h", htf_select="agree"),
    _nwe("nwe_5m_entries", "Engine default on 5-minute entry bars", bar_minutes=5),
    _nwe("nwe_near_0.3", "Engine default with a wider near-touch (0.3 x ATR): more fills", near_touch_atr=0.3),
    _nwe("nwe_mult_2.0", "Engine default with narrower bands (mult 2.0): more touches", band_mult=2.0),
    _nwe("nwe_ct_skip", "Engine default without counter-trend trades", counter_trend="skip"),
    _nwe("nwe_breakeven_0.5", "Engine default, stop to entry halfway to target", breakeven_at=0.5),
    _nwe("nwe_partial_half", "Engine default, take half off halfway, stop to entry",
         partial_tp_fraction=0.5, partial_tp_at=0.5, partial_move_breakeven=True),
    _nwe("nwe_two_positions", "Engine default, up to 2 same-side positions (2nd at half risk)",
         max_positions=2, second_position_risk_scale=Decimal("0.5")),
    _nwe("nwe_risk_2pct", "Engine default at 2% risk per trade", risk_fraction=Decimal("0.02")),
    # Task Z2 research picks. Superseded: once the hour block became the default they no longer beat it
    # (see reports/ribbon_study/README.md). Kept for comparison.
    _nwe("ashtar_v2", "Engine default with the 1h filter and a 0.2 x ATR near-touch (Z2 leader)",
         mode="1h", near_touch_atr=0.2),
    _nwe("ashtar_v2_safer", "ashtar_v2 at 2.5% risk per trade instead of 3.5%",
         mode="1h", near_touch_atr=0.2, risk_fraction=Decimal("0.025")),
    _nwe("ashtar_v2_target", "Engine default with the 1h filter and targets 20% further away (Z2 runner-up)",
         mode="1h", target_scale=1.2),
    # Nick Trades HyperTrend scalpers on 1-minute entries.
    Bot("hft_15_5_rr1.5", "nick_hft", "HT scalper: 15m+5m structure, 1m entries, 1.5R target",
        {"structure": (15, 5), "reward_risk": 1.5}),
    Bot("hft_15_5_rr1", "nick_hft", "HT scalper: 15m+5m structure, 1R target",
        {"structure": (15, 5), "reward_risk": 1.0}),
    Bot("hft_15_5_rr2", "nick_hft", "HT scalper: 15m+5m structure, 2R target",
        {"structure": (15, 5), "reward_risk": 2.0}),
    Bot("hft_5_only", "nick_hft", "HT scalper: 5m structure only, 1.5R", {"structure": (5,), "reward_risk": 1.5}),
    Bot("hft_60_15_5", "nick_hft", "HT scalper: 1h+15m+5m structure, 1.5R", {"structure": (60, 15, 5)}),
    Bot("hft_15_5_pullback", "nick_hft", "HT scalper: needs a pullback to the 5m HT average (0.5 ATR)",
        {"structure": (15, 5), "pullback_to_average_atr": 0.5}),
    Bot("hft_15_5_london_ny", "nick_hft", "HT scalper: new entries 07:00-20:00 UTC only",
        {"structure": (15, 5), "session_utc": (7, 20)}),
    Bot("hft_15_5_wide_stop", "nick_hft", "HT scalper: 2.5 x ATR stop, 1.5R", {"structure": (15, 5), "stop_atr": 2.5}),
)


def signature(bot: Bot) -> str:
    """Engine plus options, so two names for the same recipe are recognised as one bot."""

    return json.dumps([bot.engine, _encode(bot.options)], sort_keys=True, default=str)


def all_bots(discovered_path: Path = DISCOVERED) -> list[Bot]:
    bots = list(BUILT_IN)
    names = {bot.name for bot in bots}
    if discovered_path.exists():
        for row in json.loads(discovered_path.read_text()):
            if row["name"] not in names:
                options = _decode(row["options"])
                bots.append(Bot(row["name"], row["engine"], row["description"], options, row.get("parent")))
                names.add(row["name"])
    return bots


def add_discovered(bot: Bot, metrics: dict[str, object], path: Path = DISCOVERED) -> None:
    """Append a new variant. Existing entries are never removed or changed."""

    rows = json.loads(path.read_text()) if path.exists() else []
    if any(row["name"] == bot.name for row in rows) or any(b.name == bot.name for b in BUILT_IN):
        return
    rows.append({
        "name": bot.name, "engine": bot.engine, "description": bot.description,
        "options": _encode(bot.options), "parent": bot.parent, "found_with": metrics,
        "added": datetime.now(UTC).isoformat(),
    })
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(rows, indent=1))


@dataclass
class Market:
    """Price data a bot runs on. M1 is optional; scalpers are skipped without it."""

    m5: tuple[np.ndarray, np.ndarray, np.ndarray]
    m15: tuple[np.ndarray, np.ndarray, np.ndarray]
    costs: CostAssumptions
    m1: tuple[np.ndarray, np.ndarray, np.ndarray] | None = None
    units_per_lot: float = 100.0
    start_balance: Decimal = Decimal("2000")


def run_bot(bot: Bot, market: Market, *, record_missed: bool = False) -> dict[str, object]:
    options = dict(bot.options)
    start = market.start_balance
    if bot.engine == "nwe":
        minutes = int(str(options.pop("bar_minutes", 15)))
        times, bid, ask = market.m15 if minutes == 15 else market.m5
        return run_bidask_backtest(
            times, bid, ask, costs=market.costs, starting_balance=start, bar_minutes=minutes,
            record_missed=record_missed, **options,  # type: ignore[arg-type]
        )
    if bot.engine == "ht_flip":
        times, bid, ask = market.m5
        return run_hypertrend_flip_backtest(
            times, bid, ask, costs=market.costs, starting_balance=start,
            htf_mode=options.get("htf_mode"),  # type: ignore[arg-type]
            exit_on_opposite_flip=bool(options.get("exit_on_opposite_flip")),
        )
    if bot.engine == "nick_hft":
        if market.m1 is None:
            return {"skipped_bot": "no M1 data", "trade_list": []}
        times, bid, ask = market.m1
        options.setdefault("release_times", load_release_times())
        config = replace(HftConfig(), **options)  # type: ignore[arg-type]
        return run_nick_hft(times, bid, ask, costs=market.costs, config=config, starting_balance=float(start))
    raise ValueError(f"unknown engine {bot.engine}")


def score(bot: Bot, result: dict[str, object], market: Market, split: datetime) -> dict[str, object]:
    """Full-year and per-half numbers from one run. Halves split the trade list by entry time."""

    start = float(market.start_balance)
    trades = _rows(result.get("trade_list"))
    full = summarize({**result, "trade_list": trades}, start, market.units_per_lot)
    full.pop("months_detail", None)
    halves = {}
    for label, keep in (("first_half", lambda t: t < split), ("second_half", lambda t: t >= split)):
        subset = [row for row in trades if keep(_entry_time(row))]
        halves[label] = summarize({"trade_list": subset, "max_drawdown": _trade_drawdown(subset)}, start,
                                  market.units_per_lot)
    dd_raw = result.get("max_drawdown_pct_of_peak")
    dd_pct = float(str(dd_raw)) * 100 if dd_raw is not None else float(str(result.get("max_drawdown_pct", 0) or 0))
    h1 = float(str(halves["first_half"]["net_pnl"]))
    h2 = float(str(halves["second_half"]["net_pnl"]))
    eligible = (
        not bot.uses_future_data
        and not result.get("skipped_bot")
        and int(str(full["trades"])) >= 50
        and h1 > 0 and h2 > 0
        and dd_pct <= 27.0
        and not result.get("halted")
    )
    net_pct = float(str(full["net_pct"]))
    return {
        "bot": bot.name,
        "engine": bot.engine,
        "description": bot.description,
        "skipped": result.get("skipped_bot"),
        "uses_future_data": bot.uses_future_data,
        "full": full,
        **halves,
        "max_drawdown_pct": round(dd_pct, 2),
        "halted": bool(result.get("halted")),
        "return_per_drawdown": round(net_pct / max(dd_pct, 1.0), 3),
        "worst_half_pnl": round(min(h1, h2), 2),
        "eligible": eligible,
    }


def rank(rows: list[dict[str, object]]) -> list[dict[str, object]]:
    """Eligible bots first (both halves profitable, DD <= 27%, no halt, 50+ trades), by return per drawdown."""

    def key(row: dict[str, object]) -> tuple[int, float, float]:
        eligible = 0 if row["eligible"] else 1
        return (eligible, -float(str(row["return_per_drawdown"])), -float(str(row["worst_half_pnl"])))

    return sorted(rows, key=key)


def missed_trade_report(
    result: dict[str, object],
    hypothetical: Callable[[dict[str, object]], dict[str, object] | None] | None,
    limit: int = 3000,
) -> dict[str, object]:
    """Group the setups a run did not take by reason, and how they would have done on their own."""

    missed = _rows(result.get("missed_setups"))
    by_reason: dict[str, dict[str, float]] = {}
    for setup in missed[:limit]:
        why = setup.get("filter_reason") or ("filters_passed" if setup.get("filters_pass") else None)
        reason = f"{setup.get('kind', 'missed')}: {why}" if why else str(setup.get("kind", "missed"))
        bucket = by_reason.setdefault(reason, {"count": 0, "played": 0, "wins": 0, "pnl": 0.0})
        bucket["count"] += 1
        if hypothetical is None:
            continue
        trade = hypothetical(setup)
        if trade is None:
            continue
        pnl = float(str(trade.get("pnl", 0)))
        bucket["played"] += 1
        bucket["wins"] += pnl > 0
        bucket["pnl"] = round(bucket["pnl"] + pnl, 2)
    return {"missed_total": len(missed), "examined": min(len(missed), limit), "by_reason": by_reason}


def _rows(value: object) -> list[dict[str, object]]:
    return [row for row in value if isinstance(row, dict)] if isinstance(value, list) else []


def _entry_time(trade: dict[str, object]) -> datetime:
    raw = str(trade.get("entry_time") or trade.get("exit_time"))
    return datetime.fromisoformat(raw.replace("Z", "+00:00")).astimezone(UTC)


def _trade_drawdown(trades: list[dict[str, object]]) -> float:
    equity = peak = worst = 0.0
    for trade in sorted(trades, key=lambda t: str(t.get("exit_time"))):
        equity += float(str(trade["pnl"]))
        peak = max(peak, equity)
        worst = max(worst, peak - equity)
    return round(worst, 2)


def _encode(options: dict[str, object]) -> dict[str, object]:
    out: dict[str, object] = {}
    for key, value in options.items():
        if isinstance(value, Decimal):
            out[key] = {"decimal": str(value)}
        elif isinstance(value, tuple):
            out[key] = {"tuple": list(value)}
        else:
            out[key] = value
    return out


def _decode(options: dict[str, object]) -> dict[str, object]:
    out: dict[str, object] = {}
    for key, value in options.items():
        if isinstance(value, dict) and "decimal" in value:
            out[key] = Decimal(str(value["decimal"]))
        elif isinstance(value, dict) and "tuple" in value:
            out[key] = tuple(value["tuple"])
        else:
            out[key] = value
    return out
