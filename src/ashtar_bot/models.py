"""Shared value types for the reference simulator and the disarmed broker path."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal

M5 = timedelta(minutes=5)


def coerce_int(value: object) -> int:
    if isinstance(value, bool) or not isinstance(value, (int, str)):
        raise ValueError("expected an integer")
    return int(value)


def coerce_float(value: object) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        raise ValueError("expected a number")
    number = float(value)
    if not number == number:  # NaN
        raise ValueError("expected a finite number")
    return number


def coerce_dict(value: object, label: str) -> dict[str, object]:
    if not isinstance(value, dict):
        raise ValueError(f"{label} is unreadable")
    return {str(key): item for key, item in value.items()}


KERNEL_LENGTH = 500
MAE_LENGTH = 499
# 0-based index of the first finite band, and the first bar that can cross.
FIRST_BAND_INDEX = KERNEL_LENGTH - 1 + MAE_LENGTH - 1  # 997
FIRST_CROSS_INDEX = FIRST_BAND_INDEX + 1  # 998


@dataclass(frozen=True)
class StrategyParams:
    """Pine reference inputs. Kernel lengths are part of the stated strategy."""

    h: float = 11.0
    mult: float = 1.0
    buffer_points: float = 2.0
    stop_loss_pct: float = 5.0
    qty_percent: float = 100.0
    initial_capital: float = 50_000.0

    def validate(self) -> None:
        if self.h < 0.1:
            raise ValueError("h must be >= 0.1")
        if self.mult < 0.1:
            raise ValueError("mult must be >= 0.1")
        if self.buffer_points < 0:
            raise ValueError("buffer_points must be >= 0")
        if not 0 < self.stop_loss_pct < 100:
            raise ValueError("stop_loss_pct must be a price distance strictly between 0 and 100")
        if self.qty_percent <= 0:
            raise ValueError("qty_percent must be positive")
        if self.initial_capital <= 0:
            raise ValueError("initial_capital must be positive")


@dataclass(frozen=True)
class FillModel:
    """Transparent costs. The Pine reference profile uses zeros."""

    spread_price: float = 0.0
    slippage_price: float = 0.0
    commission_per_side_per_unit: float = 0.0

    def validate(self) -> None:
        if self.spread_price < 0 or self.slippage_price < 0 or self.commission_per_side_per_unit < 0:
            raise ValueError("fill costs must be >= 0")

    @property
    def is_zero_cost(self) -> bool:
        return self.spread_price == 0 and self.slippage_price == 0 and self.commission_per_side_per_unit == 0

    @property
    def label(self) -> str:
        if self.is_zero_cost:
            return "pine_default_zero_cost"
        return "reference_logic_with_user_fill_adjustments"


@dataclass(frozen=True)
class ModificationFlags:
    """Overlay filters. Off by default so they cannot change the reference signals."""

    enabled: bool = False
    ema170_side: bool = False
    hypertrend_alignment: bool = False

    @property
    def changes_signals(self) -> bool:
        return self.enabled and (self.ema170_side or self.hypertrend_alignment)


@dataclass(frozen=True)
class Candle:
    open_time: datetime
    open: float
    high: float
    low: float
    close: float
    complete: bool = True

    @property
    def close_time(self) -> datetime:
        return self.open_time + M5

    def validate_shape(self) -> None:
        for name, value in (
            ("open", self.open),
            ("high", self.high),
            ("low", self.low),
            ("close", self.close),
        ):
            if value <= 0 or value != value:  # NaN
                raise ValueError(f"{name} must be a positive finite price")
        if self.high < max(self.open, self.close) or self.low > min(self.open, self.close):
            raise ValueError("high/low do not contain the open and close")
        if self.open_time.tzinfo is None or self.open_time.utcoffset() != timedelta(0):
            raise ValueError("candle open_time must be timezone-aware UTC")
        if self.open_time.second != 0 or self.open_time.microsecond != 0:
            raise ValueError("candle open_time must be aligned to a whole minute")
        if self.open_time.minute % 5 != 0:
            raise ValueError("candle open_time is not on a 5-minute UTC boundary")


@dataclass(frozen=True)
class Position:
    side: int
    qty: float
    avg_price: float
    entry_bar: int
    entry_time: str
    trade_id: int

    def to_dict(self) -> dict[str, object]:
        return {
            "side": self.side,
            "qty": self.qty,
            "avg_price": self.avg_price,
            "entry_bar": self.entry_bar,
            "entry_time": self.entry_time,
            "trade_id": self.trade_id,
        }

    @classmethod
    def from_dict(cls, raw: dict[str, object]) -> Position:
        return cls(
            side=coerce_int(raw["side"]),
            qty=coerce_float(raw["qty"]),
            avg_price=coerce_float(raw["avg_price"]),
            entry_bar=coerce_int(raw["entry_bar"]),
            entry_time=str(raw["entry_time"]),
            trade_id=coerce_int(raw["trade_id"]),
        )


@dataclass(frozen=True)
class PendingEntry:
    side: int
    qty: float
    signal_bar: int
    signal_time: str
    trade_id: int
    signal_close: float

    def to_dict(self) -> dict[str, object]:
        return {
            "side": self.side,
            "qty": self.qty,
            "signal_bar": self.signal_bar,
            "signal_time": self.signal_time,
            "trade_id": self.trade_id,
            "signal_close": self.signal_close,
        }

    @classmethod
    def from_dict(cls, raw: dict[str, object]) -> PendingEntry:
        return cls(
            side=coerce_int(raw["side"]),
            qty=coerce_float(raw["qty"]),
            signal_bar=coerce_int(raw["signal_bar"]),
            signal_time=str(raw["signal_time"]),
            trade_id=coerce_int(raw["trade_id"]),
            signal_close=coerce_float(raw["signal_close"]),
        )


@dataclass(frozen=True)
class Protective:
    stop: float
    limit: float
    active_from_bar: int
    placed_bar: int

    def to_dict(self) -> dict[str, object]:
        return {
            "stop": self.stop,
            "limit": self.limit,
            "active_from_bar": self.active_from_bar,
            "placed_bar": self.placed_bar,
        }

    @classmethod
    def from_dict(cls, raw: dict[str, object]) -> Protective:
        return cls(
            stop=coerce_float(raw["stop"]),
            limit=coerce_float(raw["limit"]),
            active_from_bar=coerce_int(raw["active_from_bar"]),
            placed_bar=coerce_int(raw["placed_bar"]),
        )


@dataclass(frozen=True)
class RunState:
    realized: float = 0.0
    position: Position | None = None
    pending: PendingEntry | None = None
    protective: Protective | None = None
    events: tuple[dict[str, object], ...] = ()
    last_bar_index: int | None = None
    next_trade_id: int = 1
    equity_curve: tuple[float, ...] = ()
    halted: str | None = None

    def to_dict(self) -> dict[str, object]:
        return {
            "schema_version": 1,
            "realized": self.realized,
            "position": None if self.position is None else self.position.to_dict(),
            "pending": None if self.pending is None else self.pending.to_dict(),
            "protective": None if self.protective is None else self.protective.to_dict(),
            "events": list(self.events),
            "last_bar_index": self.last_bar_index,
            "next_trade_id": self.next_trade_id,
            "equity_curve": list(self.equity_curve),
            "halted": self.halted,
        }

    @classmethod
    def from_dict(cls, raw: dict[str, object]) -> RunState:
        if raw.get("schema_version") != 1:
            raise ValueError("checkpoint schema is not version 1; refusing to guess")
        position_raw = raw.get("position")
        pending_raw = raw.get("pending")
        protective_raw = raw.get("protective")
        events_raw = raw.get("events")
        curve_raw = raw.get("equity_curve")
        if not isinstance(events_raw, list) or not isinstance(curve_raw, list):
            raise ValueError("checkpoint events or equity curve is unreadable")
        events = tuple(item for item in events_raw if isinstance(item, dict))
        if len(events) != len(events_raw):
            raise ValueError("checkpoint event was not an object")
        last = raw.get("last_bar_index")
        return cls(
            realized=coerce_float(raw["realized"]),
            position=None if position_raw is None else Position.from_dict(coerce_dict(position_raw, "position")),
            pending=None if pending_raw is None else PendingEntry.from_dict(coerce_dict(pending_raw, "pending")),
            protective=None
            if protective_raw is None
            else Protective.from_dict(coerce_dict(protective_raw, "protective")),
            events=events,
            last_bar_index=None if last is None else coerce_int(last),
            next_trade_id=coerce_int(raw["next_trade_id"]),
            equity_curve=tuple(coerce_float(item) for item in curve_raw),
            halted=None if raw.get("halted") is None else str(raw.get("halted")),
        )


@dataclass(frozen=True)
class RiskCaps:
    """Proposed demo caps. They are not approved and they do not arm execution."""

    max_account_risk_fraction: Decimal = Decimal("0.0025")
    max_notional_fraction: Decimal = Decimal("0.20")
    approved: bool = False

    def __post_init__(self) -> None:
        if self.approved:
            raise ValueError("Risk caps cannot be marked user-approved in this build.")
        if not (Decimal("0") < self.max_account_risk_fraction <= Decimal("1")):
            raise ValueError("max_account_risk_fraction is out of range")
        if not (Decimal("0") < self.max_notional_fraction <= Decimal("5")):
            raise ValueError("max_notional_fraction is out of range")


REFERENCE_ASSUMPTIONS: tuple[str, ...] = (
    "Signals are evaluated only on completed 5-minute candles. A forming bar is not a signal.",
    "The estimate is a causal 500-weight Gaussian Nadaraya-Watson mean of the source. Weight i is exp(-i^2 / (2 h^2)). It does not read future bars, so a closed bar does not repaint.",
    "The mean absolute error is a 499-bar simple average of abs(source - estimate), multiplied by the MAE input. The first finite band is 0-based index 997, which is 1-based bar 998. A cross also needs the previous bar, so the first possible signal is 0-based index 998, 1-based bar 999.",
    "Market entries fill at the next candle open. That is the historical-bar behavior of Pine's default process_orders_on_close=false. This build did not replay a TradingView strategy tester export, so the fill model is documented rather than certified.",
    "strategy.exit is issued at the bar close once the position is already open, and the stop and limit can fill only on later bars. The entry candle itself is unprotected in the Pine reference profile.",
    "A pending opposite market entry fills at the next open and cancels the previous protective order before the intrabar path is walked. Same-direction signals do not add size. Pyramiding stays at the Pine default of 0.",
    "When the high is strictly closer to the open than the low, the intrabar path is open → high → low → close. When the low is strictly closer, the path is open → low → high → close. This is the published TradingView broker-emulator rule. Bar magnifier is not used.",
    "If the open is equally far from the high and the low and both the stop and the target sit inside the bar, this emulator fills the stop and labels the tie-break. That tie-break is not a published TradingView rule.",
    "If both the stop and the target sit inside one bar, the exit is marked intrabar-ambiguous even when the path rule selects one of them.",
    "If the dynamic target and the stop are not on opposite sides of the market, this emulator does not invent a fill.",
    "The reference fill model uses no spread, no slippage, and no commission, because the supplied strategy() call sets none of those. Non-zero costs are a separate labelled adjustment.",
    "Reference quantity is equity at the signal close, including open profit, multiplied by the percent and divided by that close. It assumes one quote-currency unit of P&L per one price unit per one quantity. It is not a broker lot.",
    "The stop input of 5 moves the stop 5 percent of the entry price. It is not 5 percent of the account.",
    "Default size is 100 percent of equity. That is the reference order, and it is not a recommendation or a broker risk model.",
    "The target is the active band minus or plus bufferPoints in price units. The code subtracts the input directly; it does not multiply by a tick size. The target is replaced on each closed bar. The stop stays anchored to the entry fill.",
    "EMA 1585, EMA 170, EMA 100, EMA 610, and HyperTrend are visual context. They do not change entries unless a switch labelled strategy modification is on.",
    "Pine's default margin_long and margin_short are 100 in the current strategy FAQ. This emulator does not model margin calls or order resizing, because that reduction rule was not verified here.",
    "Recursive overlays depend on the first loaded bar. A shorter history than a TradingView chart will not match those overlays. Trade signals do not use them in the reference profile.",
    "Nothing here is a TradingView parity certificate or a GatesFX backtest. Sample prices are synthetic.",
)


BROKER_DIFFERENCES: tuple[str, ...] = (
    "A TradeLocker order acknowledgement is not a fill. A position is open only after a position snapshot says so.",
    "The REST place-order body can attach an absolute stop and take-profit to the market order, so a demo broker could protect the position during the entry bar. The Pine reference profile cannot fill protection on the entry bar.",
    "Pine replaces the target by calling strategy.exit again. The broker equivalent is a position or order modify. A modify can be rejected, delayed, or unreadable, and the old order can fill during the replace.",
    "The OpenAPI text describes order qty as units. The official Python client compares qty with a hardcoded 0.01 lot minimum and its README example passes 0.01. This build does not choose which number GatesFX gold expects.",
    "Instrument lot size, lot step, tick size, tick cost, and leverage have to come from the instrument-details payload. They are not assumed from a spot ounce.",
    "Historical bars from GET /trade/history may be built from ask, bid, or trade prints (barSource). Chart parity with GatesFX is unverified, and the newest returned bar is not treated as closed by the parser.",
    "The documented M5 resolution string is 5m. Other resolutions are refused.",
    "Demo and live are different hosts. The only accepted host is demo.tradelocker.com. Account type must be the documented lowercase value demo on GET /trade/accounts. The all-accounts list does not carry that field.",
    "Close-position is documented as not guaranteed to flatten immediately. An acknowledgement leaves the state unconfirmed until a later snapshot shows the position gone.",
    "This build never transmits. A preview is not an order.",
)
