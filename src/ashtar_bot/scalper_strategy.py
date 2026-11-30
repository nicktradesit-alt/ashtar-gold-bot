"""Backtest-only 1-minute / 5-minute scalper with optional reverse-on-flip.

This is not the default 15-minute snapshot-band path and it does not send a
broker order. It is off by default (`SCALPER_ENABLED_DEFAULT`). Fills use the
bar's own bid and ask. Commission, slippage, contract size and the 0.01
minimum lot are passed in and must be labelled when they are not a verified
broker specification.

Signals use the Nick Trades causal Nadaraya-Watson bands and HyperTrend on the
entry timeframe. Band-touch fills follow the same explicit intrabar snapshot
rule as the 15-minute engine. A HyperTrend flip is known only after the bar
closes: a new entry fills at the next bar's open; a reversal closes the open
position at that bar's bid/ask close, then (if still allowed) opens the
opposite side at the same close.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

import numpy as np

from ashtar_bot.historical_backtest import (
    DEFAULT_BACKTEST_HALT_FRACTION,
    DEFAULT_BACKTEST_RISK_FRACTION,
    WIDTH,
    CostAssumptions,
    _buy_fill,
    _entry_block,
    _money,
    _Position,
    _sell_fill,
    _trade,
)
from ashtar_bot.indicators import atr_nz, gaussian_weights, hypertrend, nw_bands
from ashtar_bot.models import KERNEL_LENGTH
from ashtar_bot.nwe import ENTRY_BAND_SOURCE
from ashtar_bot.releases import load_release_times
from ashtar_bot.risk import InstrumentSpec, size_by_risk
from ashtar_bot.risk_profile import PROPOSED_DAILY_LOSS_CAP, stop_fits_daily_allowance
from ashtar_bot.simulate import resolve_protective

SCALPER_ENABLED_DEFAULT = False
SCALPER_ENTRIES = ("touch_5m", "flip_5m", "touch_1m", "flip_1m")
SCALPER_TP_ATR = (0.3, 0.5, 1.0)
SCALPER_STOP_ATR = (0.5, 1.0)
SCALPER_REVERSE = (True, False)
SCALPER_SESSIONS = ("all", "london_ny")
SCALPER_MAX_TRADES_DAY = (0, 20)
PRIMARY_SESSION = "london_ny"
PRIMARY_MAX_TRADES_DAY = 20
COMMISSION_ROUND_TURNS = (0.0, 3.5, 7.0)
SLIPPAGE_USD = (0.0, 0.1, 0.2)
# Research default for this study, matching the 15-minute reports. Not a live account size.
SCALPER_STARTING_BALANCE = Decimal("2000")

LONDON = ZoneInfo("Europe/London")
NEW_YORK = ZoneInfo("America/New_York")


@dataclass(frozen=True)
class ScalperConfig:
    """Parameters for one scalper backtest. The live path never reads this."""

    entry: str = "touch_5m"
    tp_atr: float = 0.5
    stop_atr: float = 1.0
    reverse: bool = True
    session: str = "london_ny"
    max_trades_day: int = 20
    near_touch_atr: float = 0.15
    band_h: float = 8.0
    band_mult: float = 3.0
    slippage_usd: float = 0.0
    release_skip: bool = True

    def validate(self) -> None:
        if self.entry not in SCALPER_ENTRIES:
            raise ValueError("entry must be touch_5m, flip_5m, touch_1m, or flip_1m")
        if self.tp_atr <= 0 or self.stop_atr <= 0:
            raise ValueError("tp_atr and stop_atr must be positive")
        if self.session not in SCALPER_SESSIONS:
            raise ValueError("session must be all or london_ny")
        if self.max_trades_day < 0:
            raise ValueError("max_trades_day must be >= 0 (0 means no cap)")
        if self.near_touch_atr < 0 or self.slippage_usd < 0 or self.band_h < 0.1 or self.band_mult < 0.1:
            raise ValueError("near_touch, slippage, band_h and band_mult are invalid")

    @property
    def bar_minutes(self) -> int:
        return 1 if self.entry.endswith("_1m") else 5

    @property
    def uses_touch(self) -> bool:
        return self.entry.startswith("touch_")

    @property
    def uses_flip(self) -> bool:
        return self.entry.startswith("flip_")

    def name(self) -> str:
        cap = "unl" if self.max_trades_day == 0 else str(self.max_trades_day)
        rev = "rev" if self.reverse else "norev"
        return (
            f"{self.entry}_tp{self.tp_atr:g}_sl{self.stop_atr:g}_{rev}_"
            f"{self.session}_max{cap}_slip{self.slippage_usd:g}"
        )


def primary_variant_count(*, have_m1: bool) -> int:
    """Declared primary grid: entry x TP x stop x reverse, with session and daily cap pinned."""

    entries = SCALPER_ENTRIES if have_m1 else tuple(item for item in SCALPER_ENTRIES if item.endswith("_5m"))
    return len(entries) * len(SCALPER_TP_ATR) * len(SCALPER_STOP_ATR) * len(SCALPER_REVERSE)


def primary_configs(*, have_m1: bool) -> list[ScalperConfig]:
    entries = SCALPER_ENTRIES if have_m1 else tuple(item for item in SCALPER_ENTRIES if item.endswith("_5m"))
    configs: list[ScalperConfig] = []
    for entry in entries:
        for tp_atr in SCALPER_TP_ATR:
            for stop_atr in SCALPER_STOP_ATR:
                for reverse in SCALPER_REVERSE:
                    configs.append(
                        ScalperConfig(
                            entry=entry,
                            tp_atr=tp_atr,
                            stop_atr=stop_atr,
                            reverse=reverse,
                            session=PRIMARY_SESSION,
                            max_trades_day=PRIMARY_MAX_TRADES_DAY,
                        )
                    )
    return configs


def in_london_ny_session(stamp: datetime) -> bool:
    """London 08:00-16:30 or New York 08:00-17:00, each in that city's local time (DST-aware)."""

    london = stamp.astimezone(LONDON)
    york = stamp.astimezone(NEW_YORK)
    london_minutes = london.hour * 60 + london.minute
    york_minutes = york.hour * 60 + york.minute
    in_london = 8 * 60 <= london_minutes < 16 * 60 + 30
    in_york = 8 * 60 <= york_minutes < 17 * 60
    return in_london or in_york


def _slip(side: str, price: float, slippage: float, *, opening: bool) -> float:
    """Move the price against the trader. Opening a buy (or closing a sell) pays a higher price."""

    if slippage <= 0:
        return price
    pay_up = (side == "buy" and opening) or (side == "sell" and not opening)
    return price + slippage if pay_up else price - slippage


def run_scalper_backtest(
    times: np.ndarray,
    bid: np.ndarray,
    ask: np.ndarray,
    *,
    config: ScalperConfig,
    costs: CostAssumptions,
    starting_balance: Decimal = SCALPER_STARTING_BALANCE,
    daily_loss_cap: Decimal = PROPOSED_DAILY_LOSS_CAP,
    risk_fraction: Decimal = DEFAULT_BACKTEST_RISK_FRACTION,
    halt_fraction: Decimal = DEFAULT_BACKTEST_HALT_FRACTION,
    daily_cap_fraction: Decimal | None = Decimal("0.10"),
    entry_not_before: datetime | None = None,
    entry_not_after: datetime | None = None,
    trailing_halt: bool = True,
    release_times: tuple[int, ...] | None = None,
    direction_override: np.ndarray | None = None,
) -> dict[str, object]:
    """Bid/ask scalper backtest. Never places an order.

    `direction_override` is a test hook that replaces HyperTrend direction.
    Production callers must leave it as None so direction comes from closed-bar HyperTrend.
    """

    config.validate()
    if bid.shape != ask.shape or bid.shape[0] != times.shape[0] or bid.shape[1] != 4:
        raise ValueError("bid and ask arrays must align")
    if direction_override is not None and direction_override.shape[0] != times.shape[0]:
        raise ValueError("direction_override must align with the bars")
    if ENTRY_BAND_SOURCE != "newest_bar_snapshot":
        raise RuntimeError("entries are locked to the snapshot")

    if config.release_skip and release_times is None:
        release_times = load_release_times()
    if not config.release_skip:
        release_times = ()

    mid_h = (bid[:, 1] + ask[:, 1]) / 2.0
    mid_l = (bid[:, 2] + ask[:, 2]) / 2.0
    mid_c = (bid[:, 3] + ask[:, 3]) / 2.0
    atr = atr_nz(mid_h, mid_l, mid_c, 14)
    bands = nw_bands(mid_c, config.band_h, config.band_mult)
    residual = np.abs(mid_c - bands.estimate)
    weights = gaussian_weights(config.band_h, KERNEL_LENGTH)
    denominator = float(weights.sum())
    if direction_override is None:
        direction = hypertrend(mid_h, mid_l, mid_c, multiplier=5.0, slope=14.0, width=0.8, atr_length=200).direction
    else:
        direction = np.asarray(direction_override, dtype=np.float64)
    entry_block = _entry_block(
        times, mid_h, mid_l, atr, config.bar_minutes, 0.0, 0.0, 0.0, 0, 0, release_times or (), 0, 15,
    )

    start_cash = float(starting_balance)
    realized = 0.0
    day_anchor = start_cash
    day_key = ""
    day_entries = 0
    previous_equity = start_cash
    peak = start_cash
    max_dd = 0.0
    max_dd_pct = 0.0
    halted = False
    halted_at: str | None = None
    position: _Position | None = None
    completed = 0
    trades: list[dict[str, object]] = []
    skipped_min_lot = 0
    skipped_session = 0
    skipped_daily = 0
    skipped_cap = 0
    skipped_filter = 0
    skipped_other = 0
    ambiguous = 0
    reversals = 0
    pending_side: str | None = None
    halt_keep = float(Decimal("1") - halt_fraction)
    curve: list[float] = []

    def cash_equity() -> float:
        return realized + start_cash

    def mark(index: int) -> float:
        if position is None:
            return cash_equity()
        if position.side == "buy":
            return cash_equity() + (float(bid[index, 3]) - position.entry) * position.ounces
        return cash_equity() + (position.entry - float(ask[index, 3])) * position.ounces

    def book(pnl: float, record: dict[str, object]) -> None:
        nonlocal realized, completed
        realized += pnl
        trades.append(record)
        completed += 1

    def note_skip(kind: str) -> None:
        nonlocal skipped_min_lot, skipped_daily, skipped_other
        if kind == "skipped_min_lot":
            skipped_min_lot += 1
        elif kind == "skipped_daily_precheck":
            skipped_daily += 1
        else:
            skipped_other += 1

    def try_open(
        side: str,
        index: int,
        stamp: datetime,
        intended_fill: float,
        equity: float,
        remaining_daily: float | None,
        trigger: str,
        bid_bar: np.ndarray,
        ask_bar: np.ndarray,
    ) -> _Position | None:
        nonlocal day_entries, position
        opened = _open_scalper(
            side, index, stamp, intended_fill, float(atr[index - 1]), equity, costs,
            risk_fraction, config, bid_bar, ask_bar, remaining_daily, trigger,
        )
        if opened[0] == "opened" and isinstance(opened[1], _Position):
            day_entries += 1
            held = opened[1]
            if held.stopped_on_entry:
                loss, record = _finish_at(
                    held, held.stop, "entry_bar_stop", index, stamp.isoformat(),
                    config.slippage_usd, "entry_bar_stop",
                )
                book(loss, record)
                return None
            return held
        note_skip(opened[0])
        return None

    def remaining_today(equity_now: float) -> float | None:
        if daily_cap_fraction is None:
            return None
        day_cap_cash = max(0.0, float(daily_cap_fraction) * day_anchor)
        return max(0.0, day_cap_cash - (day_anchor - equity_now))

    for index in range(int(times.shape[0])):
        stamp = datetime.fromtimestamp(int(times[index]), tz=UTC)
        key = stamp.date().isoformat()
        if key != day_key:
            day_key = key
            day_anchor = previous_equity
            day_entries = 0
        in_window = True
        if entry_not_before is not None and stamp < entry_not_before:
            in_window = False
        if entry_not_after is not None and stamp >= entry_not_after:
            if position is not None:
                forced = _close_market(
                    position, float(bid[index, 3]), float(ask[index, 3]), "end_of_window",
                    index, stamp.isoformat(), config.slippage_usd,
                )
                book(forced[0], forced[1])
                position = None
            curve.append(cash_equity())
            break

        closed_this_bar = False
        reverse_to: str | None = None
        reverse_fill: float | None = None
        if position is not None and index > position.entry_index:
            closed = _manage_open(
                position, bid[index], ask[index], index, stamp.isoformat(),
                mid_c[:index], residual, weights, denominator, config,
            )
            if closed is not None:
                book(closed[0], closed[1])
                if str(closed[1]["reason"]) == "reverse_band":
                    maybe_to = closed[1].get("reverse_to")
                    maybe_fill = closed[1].get("reverse_fill")
                    reverse_to = maybe_to if isinstance(maybe_to, str) else None
                    reverse_fill = maybe_fill if isinstance(maybe_fill, int | float) else None
                    reversals += 1
                position = None
                closed_this_bar = True
                pending_side = None

        equity = mark(index)
        if daily_cap_fraction is None:
            day_cap_cash = float(daily_loss_cap)
        else:
            day_cap_cash = max(0.0, float(daily_cap_fraction) * day_anchor)
        daily_pnl = equity - day_anchor
        allowed = (not halted) and daily_pnl > -day_cap_cash and equity > 0
        halt_reason = "emergency_drawdown_cutoff" if halted else "daily_loss_cap"
        if not allowed and position is not None:
            forced = _close_market(
                position, float(bid[index, 3]), float(ask[index, 3]), halt_reason,
                index, stamp.isoformat(), config.slippage_usd,
            )
            book(forced[0], forced[1])
            position = None
            closed_this_bar = True
            pending_side = None
            reverse_to = None
            equity = cash_equity()

        in_session = config.session == "all" or in_london_ny_session(stamp)
        under_day_cap = config.max_trades_day == 0 or day_entries < config.max_trades_day
        warm = index >= WIDTH and index > 0 and np.isfinite(atr[index - 1])
        blocked = bool(entry_block[index])
        can_reopen = in_window and allowed and in_session and under_day_cap and warm and not blocked and not halted

        if reverse_to is not None and reverse_fill is not None and position is None:
            if can_reopen:
                position = try_open(
                    reverse_to, index, stamp, float(reverse_fill), cash_equity(),
                    remaining_today(cash_equity()), "reverse_band", bid[index], ask[index],
                )
            elif not in_session:
                skipped_session += 1
            elif not under_day_cap:
                skipped_cap += 1
            elif blocked:
                skipped_filter += 1

        # pending_side was set at the previous bar's close. Consume it at this bar's open
        # before any flip that will only be known at this bar's close is recorded.
        can_enter = (
            position is None
            and not closed_this_bar
            and can_reopen
        )
        if can_enter:
            opened_side: str | None = None
            fill_price: float | None = None
            trigger = ""
            if config.uses_flip and pending_side is not None:
                opened_side = pending_side
                fill_price = float(ask[index, 0]) if opened_side == "buy" else float(bid[index, 0])
                trigger = "flip_next_open"
                pending_side = None
            elif config.uses_touch:
                window = _residual_window(residual, index)
                if window is not None:
                    near = config.near_touch_atr * float(atr[index - 1])
                    buy_fill = _buy_fill(
                        mid_c[:index], ask[index], weights, denominator, float(window.sum()),
                        config.band_mult, near,
                    )
                    sell_fill = _sell_fill(
                        mid_c[:index], bid[index], weights, denominator, float(window.sum()),
                        config.band_mult, near,
                    )
                    if buy_fill is not None and sell_fill is not None:
                        ambiguous += 1
                    elif buy_fill is not None:
                        opened_side, fill_price, trigger = "buy", buy_fill, "band_touch"
                    elif sell_fill is not None:
                        opened_side, fill_price, trigger = "sell", sell_fill, "band_touch"
            if opened_side is not None and fill_price is not None:
                position = try_open(
                    opened_side, index, stamp, fill_price, equity, remaining_today(equity),
                    trigger, bid[index], ask[index],
                )
        else:
            if pending_side is not None and not can_reopen:
                if not in_session:
                    skipped_session += 1
                elif not under_day_cap:
                    skipped_cap += 1
                elif blocked:
                    skipped_filter += 1
                pending_side = None
            elif not can_enter:
                pending_side = None

        # A HyperTrend flip is known only at this close. Reverse at bid/ask close, or
        # queue a next-bar open when flat. Never fill a same-bar open (that open already passed).
        flip_side = _flip_side(direction, index) if index > 0 else None
        opened_this_bar = position is not None and position.entry_index == index
        if (
            position is not None
            and not opened_this_bar
            and config.reverse
            and flip_side is not None
            and flip_side != position.side
        ):
            forced = _close_market(
                position, float(bid[index, 3]), float(ask[index, 3]), "reverse_flip",
                index, stamp.isoformat(), config.slippage_usd,
            )
            book(forced[0], forced[1])
            position = None
            closed_this_bar = True
            reversals += 1
            pending_side = None
            if can_reopen and np.isfinite(atr[index - 1]):
                fill = float(ask[index, 3]) if flip_side == "buy" else float(bid[index, 3])
                position = try_open(
                    flip_side, index, stamp, fill, cash_equity(), remaining_today(cash_equity()),
                    "reverse_flip", bid[index], ask[index],
                )
            elif not in_session:
                skipped_session += 1
            elif not under_day_cap:
                skipped_cap += 1
        elif position is None and flip_side is not None and config.uses_flip:
            pending_side = flip_side

        equity = mark(index)
        if equity > peak:
            peak = equity
        if trailing_halt and not halted and peak > 0 and equity <= peak * halt_keep:
            if position is not None:
                forced = _close_market(
                    position, float(bid[index, 3]), float(ask[index, 3]), "trailing_drawdown_halt",
                    index, stamp.isoformat(), config.slippage_usd,
                )
                book(forced[0], forced[1])
                position = None
                equity = cash_equity()
            if halted_at is None:
                halted_at = stamp.isoformat()
            halted = True
        drawdown = peak - equity
        if drawdown > max_dd:
            max_dd = drawdown
            max_dd_pct = (drawdown / peak) if peak > 0 else 0.0
        previous_equity = equity
        curve.append(equity)

    if position is not None:
        last_time = datetime.fromtimestamp(int(times[-1]), tz=UTC).isoformat()
        forced = _close_market(
            position, float(bid[-1, 3]), float(ask[-1, 3]), "end_of_data",
            int(times.shape[0]) - 1, last_time, config.slippage_usd,
        )
        book(forced[0], forced[1])
        if curve:
            curve[-1] = cash_equity()
    ending = curve[-1] if curve else start_cash
    wins = [trade for trade in trades if _as_pnl(trade) > 0]
    return {
        "strategy": "scalper_reversal",
        "enabled_default": SCALPER_ENABLED_DEFAULT,
        "config": config.name(),
        "entry": config.entry,
        "tp_atr": config.tp_atr,
        "stop_atr": config.stop_atr,
        "reverse": config.reverse,
        "session": config.session,
        "max_trades_day": config.max_trades_day,
        "near_touch_atr": config.near_touch_atr,
        "slippage_usd": config.slippage_usd,
        "entry_bar_minutes": config.bar_minutes,
        "entry_band_source": ENTRY_BAND_SOURCE,
        "repaint_used_for_entries": False,
        "orders_sent": False,
        "trades": len(trades),
        "wins": len(wins),
        "losses": len(trades) - len(wins),
        "win_rate": (len(wins) / len(trades)) if trades else None,
        "starting_balance": start_cash,
        "net_pnl": ending - start_cash,
        "ending_equity": ending,
        "max_drawdown": max_dd,
        "max_drawdown_pct_of_peak": max_dd_pct,
        "skipped_min_lot": skipped_min_lot,
        "skipped_session": skipped_session,
        "skipped_daily": skipped_daily,
        "skipped_cap": skipped_cap,
        "skipped_filter": skipped_filter,
        "skipped_other": skipped_other,
        "ambiguous_bars": ambiguous,
        "reversals": reversals,
        "halted": halted,
        "halted_at": halted_at,
        "risk_fraction": float(risk_fraction),
        "halt_fraction": float(halt_fraction),
        "equity_curve": curve,
        "cost_label": costs.label,
        "contract_assumption": (
            "ASSUMPTION, not a GatesFX specification: 100 oz per 1.0 lot, minimum 0.01 lot, "
            "tick 0.01. Commission and slippage are applied by the caller and labelled there. "
            "Spread is the file's bid and ask."
        ),
        "trade_list": trades,
        "direction_override_used": direction_override is not None,
    }


def _as_pnl(trade: dict[str, object]) -> float:
    value = trade["pnl"]
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise TypeError("expected a numeric pnl")
    return float(value)


def _residual_window(residual: np.ndarray, index: int) -> np.ndarray | None:
    if index < WIDTH:
        return None
    window = residual[index - WIDTH : index]
    if window.shape[0] != WIDTH or not np.isfinite(window).all():
        return None
    return window


def _flip_side(direction: np.ndarray, index: int) -> str | None:
    """Side implied by a HyperTrend flip that becomes known at the close of `index`."""

    if index < 1:
        return None
    now = float(direction[index])
    prev = float(direction[index - 1])
    if not np.isfinite(now) or not np.isfinite(prev) or now == 0 or now == prev:
        return None
    return "buy" if now > 0 else "sell"


def _open_scalper(
    side: str,
    index: int,
    stamp: datetime,
    intended_fill: float,
    atr: float,
    equity: float,
    costs: CostAssumptions,
    risk_fraction: Decimal,
    config: ScalperConfig,
    bid_bar: np.ndarray,
    ask_bar: np.ndarray,
    remaining_daily: float | None,
    trigger: str,
) -> tuple[str, _Position | None]:
    fill = _slip(side, intended_fill, config.slippage_usd, opening=True)
    distance = atr * float(config.stop_atr)
    if not np.isfinite(fill) or not np.isfinite(distance) or distance <= 0:
        return "skipped", None
    spec = InstrumentSpec(
        name="ASSUMED_XAUUSD_NOT_GATESFX",
        lot_size=_money(costs.contract_oz),
        lot_step=_money(costs.lot_step),
        min_lot=_money(costs.min_lot),
        max_lot=_money(costs.max_lot),
        tick_size=_money(costs.tick_size),
        tick_cost=_money(costs.tick_cost_per_lot),
        leverage=_money(costs.leverage),
        quoting_currency="USD",
        account_currency="USD",
        symbol_status="FULLY_OPEN",
        instrument_type="FOREX",
        source="ASSUMPTION_NOT_GATESFX",
    )
    stop_price = fill - distance if side == "buy" else fill + distance
    decision = size_by_risk(
        equity=_money(equity),
        entry=_money(fill),
        stop=_money(stop_price),
        spec=spec,
        risk_fraction=risk_fraction,
        max_notional_fraction=_money(costs.leverage),
    )
    if not decision.accepted or decision.lots is None:
        if decision.reason == "below_min_lot":
            return "skipped_min_lot", None
        return "skipped", None
    lots = float(decision.lots)
    planned_loss = Decimal(str(distance)) * decision.lots * _money(costs.contract_oz)
    allowance = None if remaining_daily is None else _money(remaining_daily)
    if allowance is not None and not stop_fits_daily_allowance(planned_loss, Decimal("0"), allowance):
        return "skipped_daily_precheck", None
    ounces = lots * costs.contract_oz
    margin = float(decision.margin or Decimal("0"))
    if margin <= 0:
        return "skipped", None
    target_distance = atr * float(config.tp_atr)
    target = fill + target_distance if side == "buy" else fill - target_distance
    breached = (side == "buy" and float(bid_bar[2]) <= stop_price) or (
        side == "sell" and float(ask_bar[1]) >= stop_price
    )
    position = _Position(
        side=side,
        lots=lots,
        ounces=ounces,
        entry=fill,
        stop=stop_price,
        target=target,
        entry_index=index,
        entry_time=stamp.isoformat(),
        rate=target_distance / distance if distance else 0.0,
        margin=margin,
        commission=2.0 * lots * costs.commission_per_side_per_lot,
        atr=atr,
        initial_stop=stop_price,
        max_favourable=fill,
        stopped_on_entry=breached,
        counter_trend=trigger.startswith("reverse"),
    )
    return "opened", position


def _manage_open(
    position: _Position,
    bid_bar: np.ndarray,
    ask_bar: np.ndarray,
    exit_index: int,
    exit_time: str,
    history: np.ndarray,
    residual: np.ndarray,
    weights: np.ndarray,
    denominator: float,
    config: ScalperConfig,
) -> tuple[float, dict[str, object]] | None:
    """Stop and target first (stop if both in the same bar). Opposite-band reverse only if still open."""

    prices = bid_bar if position.side == "buy" else ask_bar
    decision = resolve_protective(
        1 if position.side == "buy" else -1,
        float(prices[0]),
        float(prices[1]),
        float(prices[2]),
        float(prices[3]),
        position.stop,
        position.target,
    )
    if decision is not None and decision.kind != "invalid_geometry":
        reason = "stop" if decision.ambiguous else decision.kind
        price = position.stop if decision.ambiguous else decision.price
        price = _slip(position.side, price, config.slippage_usd, opening=False)
        pnl = _pnl_with_costs(position, price)
        resolution = "stop_first_same_bar" if decision.ambiguous else "bar_path"
        return pnl, _tagged_trade(
            position, price, reason, decision.ambiguous, pnl, resolution, decision.kind, exit_time, exit_index,
        )
    if not config.reverse:
        return None
    window = _residual_window(residual, history.shape[0])
    if window is None:
        return None
    near = config.near_touch_atr * position.atr
    if position.side == "buy":
        opposite = _sell_fill(
            history, bid_bar, weights, denominator, float(window.sum()), config.band_mult, near,
        )
        new_side = "sell"
    else:
        opposite = _buy_fill(
            history, ask_bar, weights, denominator, float(window.sum()), config.band_mult, near,
        )
        new_side = "buy"
    if opposite is None:
        return None
    price = _slip(position.side, opposite, config.slippage_usd, opening=False)
    pnl = _pnl_with_costs(position, price)
    record = _tagged_trade(
        position, price, "reverse_band", False, pnl, "band_touch", "reverse_band", exit_time, exit_index,
    )
    record["reverse_to"] = new_side
    record["reverse_fill"] = opposite
    return pnl, record


def _close_market(
    position: _Position,
    bid_close: float,
    ask_close: float,
    reason: str,
    exit_index: int,
    exit_time: str,
    slippage: float,
) -> tuple[float, dict[str, object]]:
    raw = bid_close if position.side == "buy" else ask_close
    price = _slip(position.side, raw, slippage, opening=False)
    pnl = _pnl_with_costs(position, price)
    return pnl, _tagged_trade(position, price, reason, False, pnl, "flatten_at_close", reason, exit_time, exit_index)


def _finish_at(
    position: _Position,
    raw_price: float,
    reason: str,
    exit_index: int,
    exit_time: str,
    slippage: float,
    resolution: str,
) -> tuple[float, dict[str, object]]:
    price = _slip(position.side, raw_price, slippage, opening=False)
    pnl = _pnl_with_costs(position, price)
    return pnl, _tagged_trade(position, price, reason, False, pnl, resolution, reason, exit_time, exit_index)


def _pnl_with_costs(position: _Position, exit_price: float) -> float:
    if position.side == "buy":
        gross = (exit_price - position.entry) * position.ounces
    else:
        gross = (position.entry - exit_price) * position.ounces
    return gross + position.partial_gross - position.commission


def _tagged_trade(
    position: _Position,
    exit_price: float,
    reason: str,
    ambiguous: bool,
    pnl: float,
    resolution: str,
    path_kind: str,
    exit_time: str,
    exit_index: int,
) -> dict[str, object]:
    record = _trade(position, exit_price, reason, ambiguous, pnl, resolution, path_kind, exit_time, exit_index)
    record["order_sent"] = False
    record["commission"] = position.commission
    record["gross_pnl"] = pnl + position.commission
    record["slippage_included"] = True
    return record
