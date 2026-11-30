"""Risk design for a later $100 start. It is a proposal, not a profit claim.

Two and a half percent of equity is the risk budget for a trade ($2.50 when
equity is $100). The protective stop distance is a multiple of ATR. If the
broker minimum lot would lose more than that budget at the stop, the order is
skipped.

The operating rule is a trailing halt: equity 25% below its peak flattens and
stays halted until a person re-arms. Risk stays at 2.5% until that halt. The
daily cap is 10% of equity at the start of the UTC day, and a new entry is
blocked when its stop would use more than the day has left. Gaps can pass the
halt. None of this is a GatesFX setting. When no peak is supplied, the same 25%
is measured from the starting balance.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from ashtar_bot.risk import InstrumentSpec, SizeDecision, size_by_risk
from ashtar_bot.targets import FrozenTarget

STARTING_BALANCE = Decimal("100")
RISK_FRACTION = Decimal("0.025")
DRAWDOWN_CUTOFF_FRACTION = Decimal("0.25")
SOFT_DRAWDOWN_FRACTION = Decimal("0.125")
PROPOSED_DAILY_LOSS_CAP = Decimal("3")
ATR_MULTIPLE = Decimal("2")


@dataclass(frozen=True)
class Protection:
    stop_distance: Decimal | None
    long_stop: Decimal | None
    short_stop: Decimal | None
    size: SizeDecision | None
    reason: str


def atr_distance(atr: Decimal | None, multiple: Decimal = ATR_MULTIPLE) -> Decimal | None:
    if atr is None or atr <= 0:
        return None
    return atr * multiple


def protective_prices(entry: Decimal, distance: Decimal | None) -> tuple[Decimal | None, Decimal | None]:
    if distance is None or distance <= 0 or entry <= 0 or distance >= entry:
        return None, None
    return entry - distance, entry + distance


def size_for_stop(
    *,
    equity: Decimal,
    entry: Decimal,
    distance: Decimal | None,
    spec: InstrumentSpec | None,
    target: FrozenTarget | None,
) -> Protection:
    """Size from the stop. The profit target does not increase the size."""

    del target
    long_stop, short_stop = protective_prices(entry, distance)
    if distance is None or long_stop is None or spec is None:
        return Protection(distance, long_stop, short_stop, None, "stop_or_metadata_unavailable")
    decision = size_by_risk(
        equity=equity,
        entry=entry,
        stop=long_stop,
        spec=spec,
        risk_fraction=RISK_FRACTION,
        max_notional_fraction=Decimal("1"),
    )
    reason = "sized" if decision.accepted else decision.reason
    return Protection(distance, long_stop, short_stop, decision, reason)


def entries_allowed(
    *,
    equity: Decimal,
    baseline: Decimal = STARTING_BALANCE,
    daily_pnl: Decimal = Decimal("0"),
    daily_cap: Decimal = PROPOSED_DAILY_LOSS_CAP,
    peak: Decimal | None = None,
    halt_fraction: Decimal = DRAWDOWN_CUTOFF_FRACTION,
) -> tuple[bool, str]:
    """Mark-to-market equity includes realized, unrealized, and fees before this call.

    Without `peak`, the halt is `halt_fraction` below the starting baseline. With
    `peak`, it is the same fraction below the equity high-water mark. That halt is
    permanent until a person re-arms it. The daily cap is applied to the loss
    already on the book. It does not, by itself, preview the next trade's stop.
    """

    if baseline <= 0 or halt_fraction <= 0 or halt_fraction >= 1:
        return False, "baseline_unavailable"
    keep = Decimal("1") - halt_fraction
    if peak is not None:
        if peak <= 0:
            return False, "baseline_unavailable"
        if equity <= peak * keep:
            return False, "trailing_drawdown_halt"
    elif equity <= baseline * keep:
        return False, "emergency_drawdown_cutoff"
    if daily_pnl <= -daily_cap:
        return False, "daily_loss_cap"
    return True, "allowed"


def flatten_required(reason: str) -> bool:
    return reason in {"emergency_drawdown_cutoff", "trailing_drawdown_halt", "daily_loss_cap"}


def stop_fits_daily_allowance(planned_loss: Decimal, daily_pnl: Decimal, daily_cap: Decimal) -> bool:
    """False when a full stop from here would go through the remaining daily allowance."""

    remaining = daily_cap + daily_pnl
    return planned_loss <= remaining
