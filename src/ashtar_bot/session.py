"""Local paper-session checkpointing. No broker I/O."""

from __future__ import annotations

import hashlib
import json
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

from ashtar_bot.models import Candle, FillModel, RunState, StrategyParams
from ashtar_bot.simulate import step_bar

STALE_AFTER = timedelta(minutes=10)
PAPER_CONNECTIONS = {"offline", "demo_disarmed"}
SCHEMA = 1


@dataclass(frozen=True)
class FeedDecision:
    status: str
    entries_allowed: bool
    reason: str


def evaluate_feed(
    candle: Candle,
    *,
    now: datetime,
    connection: str,
    last_open: datetime | None,
    kill_switch: bool,
    known_fingerprint: str | None,
    fingerprint: str,
) -> FeedDecision:
    if connection not in PAPER_CONNECTIONS:
        return FeedDecision("halt", False, "connection_fail_closed")
    if not candle.complete:
        return FeedDecision("halt", False, "incomplete_candle")
    try:
        candle.validate_shape()
    except ValueError:
        return FeedDecision("halt", False, "invalid_candle")
    if candle.close_time > now:
        return FeedDecision("halt", False, "incomplete_candle")
    if now - candle.close_time > STALE_AFTER:
        return FeedDecision("halt", False, "stale_feed")
    if last_open is not None:
        delta = (candle.open_time - last_open).total_seconds()
        if delta == 0:
            if known_fingerprint is not None and known_fingerprint != fingerprint:
                return FeedDecision("halt", False, "candle_conflict")
            return FeedDecision("duplicate", False, "duplicate_candle")
        if delta < 0:
            return FeedDecision("reject", False, "out_of_order")
        if delta != 300:
            return FeedDecision("halt", False, "feed_gap")
    if kill_switch:
        return FeedDecision("manage_only", False, "kill_switch")
    return FeedDecision("accept", True, "ok")


def candle_fingerprint(candle: Candle) -> str:
    raw = f"{candle.open_time.isoformat()}|{candle.open}|{candle.high}|{candle.low}|{candle.close}|{candle.complete}"
    return hashlib.sha256(raw.encode()).hexdigest()


class PaperBook:
    """One net paper position, checkpointed after each accepted candle."""

    def __init__(self, path: str | Path, params: StrategyParams | None = None, fill: FillModel | None = None) -> None:
        self.path = Path(path)
        self.params = params or StrategyParams()
        self.fill = fill or FillModel()
        self.params.validate()
        self.fill.validate()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(self.path)
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.execute(
            """
            CREATE TABLE IF NOT EXISTS checkpoint (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                state_json TEXT NOT NULL
            )
            """
        )
        self._conn.execute(
            """
            CREATE TABLE IF NOT EXISTS processed_bar (
                open_time TEXT PRIMARY KEY,
                fingerprint TEXT NOT NULL
            )
            """
        )
        self._conn.commit()

    def close(self) -> None:
        self._conn.close()

    def load_state(self) -> RunState:
        row = self._conn.execute("SELECT state_json FROM checkpoint WHERE id = 1").fetchone()
        if row is None:
            return RunState()
        payload = json.loads(str(row[0]))
        if not isinstance(payload, dict):
            raise ValueError("checkpoint is unreadable")
        return RunState.from_dict(payload)

    def fingerprint_for(self, open_time: datetime) -> str | None:
        row = self._conn.execute(
            "SELECT fingerprint FROM processed_bar WHERE open_time = ?",
            (open_time.isoformat(),),
        ).fetchone()
        return None if row is None else str(row[0])

    def last_open(self) -> datetime | None:
        row = self._conn.execute("SELECT open_time FROM processed_bar ORDER BY open_time DESC LIMIT 1").fetchone()
        if row is None:
            return None
        return datetime.fromisoformat(str(row[0]))

    def on_candle(
        self,
        candle: Candle,
        *,
        now: datetime,
        connection: str,
        kill_switch: bool,
        upper: float,
        lower: float,
        buy: bool,
        sell: bool,
        bar_index: int | None = None,
    ) -> dict[str, object]:
        state = self.load_state()
        if state.halted and candle.open_time != self.last_open():
            return {"status": "halted", "reason": state.halted, "state": state.to_dict()}
        fingerprint = candle_fingerprint(candle)
        decision = evaluate_feed(
            candle,
            now=now,
            connection=connection,
            last_open=self.last_open(),
            kill_switch=kill_switch,
            known_fingerprint=self.fingerprint_for(candle.open_time),
            fingerprint=fingerprint,
        )
        if decision.status == "duplicate":
            return {"status": "duplicate", "reason": decision.reason, "state": state.to_dict()}
        if decision.status in {"halt", "reject"}:
            halted = state
            if decision.status == "halt":
                halted = RunState.from_dict({**state.to_dict(), "halted": decision.reason})
                self._write(halted, None, None)
            return {"status": decision.status, "reason": decision.reason, "state": halted.to_dict()}
        index = 0 if state.last_bar_index is None else state.last_bar_index + 1
        if bar_index is not None and bar_index != index:
            return {"status": "reject", "reason": "bar_index_mismatch", "state": state.to_dict()}
        updated, status = step_bar(
            state,
            index,
            candle,
            upper,
            lower,
            buy,
            sell,
            self.params,
            self.fill,
            entries_allowed=decision.entries_allowed,
        )
        if status == "duplicate":
            return {"status": "duplicate", "reason": "duplicate_candle", "state": state.to_dict()}
        if status != "applied":
            halted = RunState.from_dict({**state.to_dict(), "halted": status})
            self._write(halted, None, None)
            return {"status": "halt", "reason": status, "state": halted.to_dict()}
        self._write(updated, candle.open_time.isoformat(), fingerprint)
        return {"status": "applied", "reason": decision.reason, "state": updated.to_dict()}

    def _write(self, state: RunState, open_time: str | None, fingerprint: str | None) -> None:
        with self._conn:
            self._conn.execute(
                """
                INSERT INTO checkpoint (id, state_json) VALUES (1, ?)
                ON CONFLICT(id) DO UPDATE SET state_json = excluded.state_json
                """,
                (json.dumps(state.to_dict()),),
            )
            if open_time is not None and fingerprint is not None:
                self._conn.execute(
                    "INSERT INTO processed_bar (open_time, fingerprint) VALUES (?, ?)",
                    (open_time, fingerprint),
                )
