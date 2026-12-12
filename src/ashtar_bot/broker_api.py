"""What the live trader needs from any broker platform (TradeLocker, MetaTrader 5, MetaTrader 4).

Every platform adapter gives the same seven things for one account and one gold symbol:
positions, equity, a quote, closed 15m bid bars in UTC, a market order with an absolute stop
and target, a close, and the instrument spec read from the broker (never invented).

Rules every adapter keeps (AGENTS.md): an order is sent once and never retried; an unknown
outcome is reported as "unknown" so the trader reconciles from positions; nothing here sizes
or decides trades.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Protocol

import numpy as np

from ashtar_bot.risk import InstrumentSpec
from ashtar_bot.tl_reader import Quote

PLATFORMS = ("tradelocker", "mt5", "mt4")


class BrokerError(RuntimeError):
    """The broker or terminal could not answer (not connected, stale, refused). Fail closed."""


@dataclass(frozen=True)
class OrderResult:
    outcome: str  # accepted | rejected | unknown
    order_id: str | None
    detail: str = ""


@dataclass(frozen=True)
class Position:
    id: str
    instrument_id: str
    side: str
    qty: Decimal
    avg_price: Decimal
    stop_loss_id: str | None
    take_profit_id: str | None

    @property
    def protected(self) -> bool:
        return bool(self.stop_loss_id) and bool(self.take_profit_id)


class Broker(Protocol):
    platform: str
    account_id: str
    symbol: str
    spec: InstrumentSpec

    def positions(self) -> list[Position]: ...

    def equity(self) -> Decimal: ...

    def quote(self, now: datetime) -> Quote: ...

    def closed_bars_15m(self, now: datetime, days: int) -> tuple[np.ndarray, np.ndarray]:
        """(open times in UTC seconds, bid OHLC rows) of closed 15m bars, oldest first."""
        ...

    def place_market(self, side: str, lots: Decimal, stop_loss: Decimal, take_profit: Decimal) -> OrderResult: ...

    def close_position(self, position_id: str) -> str: ...


# ---------------------------------------------------------------- shared helpers
GOLD_PATTERN = re.compile(r"^(XAUUSD|GOLD)([^A-Z].*|[A-Z]?)$", re.IGNORECASE)


def pick_gold_symbol(names: list[str], wanted: str = "") -> str:
    """Find the gold symbol among a broker's names (XAUUSD, XAUUSD.m, XAUUSDm, GOLD, GOLD#, ...).

    An explicit `wanted` name must exist. Otherwise exactly one best match is required: an
    exact XAUUSD or GOLD wins, then the shortest name. Ambiguity is refused, not guessed."""

    if wanted:
        if wanted in names:
            return wanted
        raise BrokerError(f"symbol {wanted!r} not found at this broker")
    hits = [n for n in names if GOLD_PATTERN.match(n) and "EUR" not in n.upper()[3:]]
    if not hits:
        raise BrokerError("no gold symbol (XAUUSD/GOLD) found; set it in settings: symbol")
    for exact in ("XAUUSD", "GOLD"):
        if exact in hits:
            return exact
    hits.sort(key=lambda n: (len(n), n))
    if len(hits) > 1 and len(hits[0]) == len(hits[1]):
        raise BrokerError(f"several gold symbols {hits[:5]}; choose one in settings: symbol")
    return hits[0]


def server_offset(server_epoch: float, utc_epoch: float, max_lag: float = 120.0) -> int | None:
    """MetaTrader times are broker-server clock time. Offset to UTC, rounded to 30 minutes.

    Only trusted when the server time is within max_lag of a whole half hour from UTC now
    (i.e. the tick is fresh). Returns None when the market is closed or the tick is stale."""

    diff = server_epoch - utc_epoch
    offset = round(diff / 1800) * 1800
    if abs(offset) > 14 * 3600 or abs(diff - offset) > max_lag:
        return None
    return int(offset)


def closed_only(t_utc: np.ndarray, rows: np.ndarray, now: datetime) -> tuple[np.ndarray, np.ndarray]:
    """Drop the forming bar (and anything not yet closed) and sort oldest first."""

    current_open = int(now.timestamp()) // 900 * 900
    keep = t_utc < current_open  # a bar that opened before the current one has closed
    order = np.argsort(t_utc[keep])
    return t_utc[keep][order].astype(np.int64), rows[keep][order].astype(float)


def stale(received: datetime, now: datetime, limit: timedelta) -> bool:
    return now - received > limit


def dec(value: float | int | str) -> Decimal:
    """Broker floats to Decimal without binary noise (0.03 stays 0.03)."""

    return Decimal(repr(round(float(value), 8)))
