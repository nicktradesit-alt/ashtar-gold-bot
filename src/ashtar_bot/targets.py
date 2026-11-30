"""Per-trade profit targets from margin committed at entry.

The schedule is 50%, 40%, 30%, then 25% for every later completed trade.
The index advances once when a trade is fully closed, whether it won or lost.
Partial fills, cancels, rejects, and quotes do not advance it. The rate and the
margin baseline freeze when the entry is confirmed and do not follow later
schedule changes. Currency target = frozen rate × frozen margin.

Margin has to be a verified broker figure or an explicitly labelled example.
This module does not invent leverage.
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from decimal import ROUND_HALF_EVEN, Decimal
from pathlib import Path

SCHEDULE: tuple[Decimal, ...] = (
    Decimal("0.50"),
    Decimal("0.40"),
    Decimal("0.30"),
    Decimal("0.25"),
)


def rate_for_completed_count(completed: int) -> Decimal:
    if completed < 0:
        raise ValueError("completed trade count cannot be negative")
    if completed >= len(SCHEDULE):
        return SCHEDULE[-1]
    return SCHEDULE[completed]


def money(amount: Decimal) -> Decimal:
    return amount.quantize(Decimal("0.01"), rounding=ROUND_HALF_EVEN)


@dataclass(frozen=True)
class FrozenTarget:
    entry_id: str
    completed_before: int
    rate: Decimal
    margin: Decimal
    target_pnl: Decimal
    basis: str = "committed_margin"

    def to_dict(self) -> dict[str, object]:
        return {
            "entry_id": self.entry_id,
            "completed_before": self.completed_before,
            "rate": format(self.rate, "f"),
            "margin": format(self.margin, "f"),
            "target_pnl": format(self.target_pnl, "f"),
            "basis": self.basis,
            "guarantee": False,
        }


def freeze_target(completed_before: int, entry_id: str, margin: Decimal | None) -> FrozenTarget | None:
    if margin is None or margin <= 0:
        return None
    rate = rate_for_completed_count(completed_before)
    return FrozenTarget(
        entry_id=entry_id,
        completed_before=completed_before,
        rate=rate,
        margin=margin,
        target_pnl=money(rate * margin),
    )


def exit_price_for_net_target(
    *,
    side: int,
    entry: Decimal,
    qty: Decimal | None,
    target: FrozenTarget,
    fees: Decimal | None,
) -> Decimal | None:
    """Price at which net P&L equals the frozen currency target.

    Unknown quantity or unknown fees means the price is not available. The
    currency target itself can still stand. A stop or loss limit is allowed to
    exit before this price; this function does not widen risk to reach it.
    """

    if qty is None or qty <= 0 or fees is None or fees < 0 or entry <= 0:
        return None
    gross_needed = target.target_pnl + fees
    move = gross_needed / qty
    if side > 0:
        return money(entry + move)
    if side < 0:
        price = entry - move
        if price <= 0:
            return None
        return money(price)
    return None


class TargetLedger:
    """Persists the schedule. Reopening the same file does not reset the index."""

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(self.path)
        self._conn.execute(
            """
            CREATE TABLE IF NOT EXISTS schedule (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                completed_count INTEGER NOT NULL
            )
            """
        )
        self._conn.execute(
            """
            CREATE TABLE IF NOT EXISTS completed_trade (
                trade_id TEXT PRIMARY KEY,
                rate TEXT NOT NULL
            )
            """
        )
        self._conn.execute(
            """
            CREATE TABLE IF NOT EXISTS frozen_entry (
                entry_id TEXT PRIMARY KEY,
                completed_before INTEGER NOT NULL,
                rate TEXT NOT NULL,
                margin TEXT NOT NULL,
                target_pnl TEXT NOT NULL
            )
            """
        )
        self._conn.execute("INSERT OR IGNORE INTO schedule (id, completed_count) VALUES (1, 0)")
        self._conn.commit()

    def close(self) -> None:
        self._conn.close()

    @property
    def completed_count(self) -> int:
        row = self._conn.execute("SELECT completed_count FROM schedule WHERE id = 1").fetchone()
        return 0 if row is None else int(row[0])

    def freeze(self, entry_id: str, margin: Decimal | None) -> FrozenTarget | None:
        existing = self._conn.execute(
            "SELECT completed_before, rate, margin, target_pnl FROM frozen_entry WHERE entry_id = ?",
            (entry_id,),
        ).fetchone()
        if existing is not None:
            return FrozenTarget(
                entry_id=entry_id,
                completed_before=int(existing[0]),
                rate=Decimal(str(existing[1])),
                margin=Decimal(str(existing[2])),
                target_pnl=Decimal(str(existing[3])),
            )
        frozen = freeze_target(self.completed_count, entry_id, margin)
        if frozen is None:
            return None
        with self._conn:
            self._conn.execute(
                """
                INSERT INTO frozen_entry (entry_id, completed_before, rate, margin, target_pnl)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    frozen.entry_id,
                    frozen.completed_before,
                    format(frozen.rate, "f"),
                    format(frozen.margin, "f"),
                    format(frozen.target_pnl, "f"),
                ),
            )
        return frozen

    def note_partial(self, trade_id: str) -> str:
        del trade_id
        return "ignored_partial"

    def complete(self, trade_id: str, *, fully_closed: bool, won: bool | None = None) -> str:
        """Advance once per fully closed trade. `won` does not affect the index."""

        del won
        if not fully_closed:
            return "ignored_not_complete"
        existing = self._conn.execute(
            "SELECT 1 FROM completed_trade WHERE trade_id = ?",
            (trade_id,),
        ).fetchone()
        if existing is not None:
            return "duplicate"
        rate = rate_for_completed_count(self.completed_count)
        with self._conn:
            self._conn.execute(
                "INSERT INTO completed_trade (trade_id, rate) VALUES (?, ?)",
                (trade_id, format(rate, "f")),
            )
            self._conn.execute("UPDATE schedule SET completed_count = completed_count + 1 WHERE id = 1")
        return "advanced"
