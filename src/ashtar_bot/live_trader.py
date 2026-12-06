"""The live trading loop: signals, sizing, orders, confirmation, risk halts, restart recovery.

One position at a time on the chosen gold symbol, like the backtest. Every order carries its
stop and target at the broker, so the broker closes trades even if this program stops.

Safety behaviour:
- Max drawdown from the equity peak (setting, default 25%): close our positions, halt until
  the owner runs `ashtar resume`.
- Daily loss limit (default 10% of the day's opening equity, UTC day like the backtest):
  close our positions, no new entries until the next UTC day.
- Soft throttle: half risk while equity is soft_drawdown_pct below its peak.
- An order whose result is unknown, a position without a stop and target, or a size that
  doesn't match what was sent halts new entries (and closes the bad position).
- Kill switch: the file data/runtime/KILL (made by `ashtar kill`) closes our positions and halts.
- State (peak, day anchor, completed trades for the target schedule, our position ids) is saved
  after every change, so a restart picks up where it left off.
"""

from __future__ import annotations

import json
import logging
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime, timedelta
from decimal import ROUND_DOWN, ROUND_HALF_UP, Decimal
from pathlib import Path

import numpy as np

from ashtar_bot.live_signal import Signal, decide_15m
from ashtar_bot.risk import InstrumentSpec, size_by_risk
from ashtar_bot.settings import TradingSettings
from ashtar_bot.tl_client import UpstreamError
from ashtar_bot.tl_feed import fetch_closed_bars, fetch_quote
from ashtar_bot.tl_reader import DataRefused, MarketInstrument, Quote
from ashtar_bot.tl_trade import Position, TradeClient

log = logging.getLogger(__name__)
RUNTIME = Path("data/runtime")
STATE_PATH = RUNTIME / "live_state.json"
KILL_PATH = RUNTIME / "KILL"
HISTORY_DAYS = 140  # ~9,000 15m bars; the live check matched the backtest from ~7,000 bars
MAX_QUOTE_AGE = timedelta(seconds=10)
CONFIRM_SECONDS = 20.0


@dataclass
class LiveState:
    peak_equity: float = 0.0
    day_key: str = ""
    day_anchor: float = 0.0
    completed_trades: int = 0
    halted: str = ""  # non-empty: no new entries until `ashtar resume`
    day_blocked: str = ""  # UTC date on which the daily limit was hit
    open_positions: dict[str, dict] = field(default_factory=dict)
    last_entry_bar: int = 0
    pending: dict = field(default_factory=dict)  # an order sent but not yet seen as a position

    @classmethod
    def load(cls, path: Path = STATE_PATH) -> LiveState:
        if not path.exists():
            return cls()
        return cls(**json.loads(path.read_text()))

    def save(self, path: Path = STATE_PATH) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(asdict(self), indent=1))
        tmp.replace(path)


class Journal:
    def __init__(self, folder: Path = RUNTIME) -> None:
        self.folder = folder

    def write(self, event: str, **data: object) -> None:
        now = datetime.now(UTC)
        self.folder.mkdir(parents=True, exist_ok=True)
        row = {"time": now.isoformat(), "event": event, **data}
        with (self.folder / f"trades-{now:%Y-%m-%d}.jsonl").open("a") as handle:
            handle.write(json.dumps(row, default=str) + "\n")
        log.info("%s %s", event, data)


def round_to_tick(price: float, tick: Decimal, *, up: bool) -> Decimal:
    if tick <= 0 or tick == 1:
        tick = Decimal("0.01")
    steps = (Decimal(str(price)) / tick).quantize(Decimal("1"), rounding=ROUND_HALF_UP if up else ROUND_DOWN)
    return steps * tick


@dataclass
class Trader:
    client: TradeClient
    account_id: str
    instrument: MarketInstrument
    spec: InstrumentSpec
    columns: dict[str, tuple[str, ...]]
    settings: TradingSettings
    state: LiveState = field(default_factory=LiveState)
    journal: Journal = field(default_factory=Journal)
    clock: Callable[[], datetime] = lambda: datetime.now(UTC)
    sleep: Callable[[float], None] = time.sleep
    state_path: Path = STATE_PATH
    kill_path: Path = KILL_PATH
    _bars: tuple[np.ndarray, np.ndarray, int] | None = None  # times, closes-as-bars, fetched bar
    last_equity: float = 0.0
    last_status: str = ""

    # ---------------------------------------------------------------- helpers
    def _positions(self) -> list[Position]:
        mine = [
            p for p in self.client.positions(self.account_id, list(self.columns["positionsConfig"]))
            if p.instrument_id == str(self.instrument.tradable_instrument_id)
        ]
        return mine

    def _equity(self) -> Decimal:
        return self.client.equity(self.account_id, list(self.columns["accountDetailsConfig"]))

    def _close_ours(self, why: str, positions: list[Position]) -> None:
        for p in positions:
            if p.id in self.state.open_positions:
                outcome = self.client.close_position(p.id)
                self.journal.write("close_requested", position=p.id, reason=why, outcome=outcome)

    def _halt(self, why: str, positions: list[Position], close: bool = True) -> None:
        if close:
            self._close_ours(why, positions)
        if not self.state.halted:
            self.state.halted = why
            self.journal.write("halted", reason=why)
        self.state.save(self.state_path)

    # ---------------------------------------------------------------- one cycle
    def step(self) -> str:
        now = self.clock()
        positions = self._positions()
        ids = {p.id for p in positions}
        # Reconcile: our positions that are gone have closed at the broker.
        for pid in list(self.state.open_positions):
            if pid not in ids:
                info = self.state.open_positions.pop(pid)
                self.state.completed_trades += 1
                self.journal.write("position_closed", position=pid, **info)
        # A pending order: adopt the new position if it appears, else stay halted.
        if self.state.pending:
            new = [p for p in positions if p.id not in self.state.open_positions]
            if len(new) == 1 and new[0].side == self.state.pending.get("side"):
                self._adopt(new[0], self.state.pending)
                self.state.pending = {}
            elif len(new) > 1:
                self._halt("unexpected_positions_after_order", positions, close=False)
        for p in positions:
            if p.id in self.state.open_positions and not p.protected:
                self._halt("position_without_stop_and_target", positions)
                return "halted"
        equity = float(self._equity())
        self.last_equity = equity
        day = now.strftime("%Y-%m-%d")
        if day != self.state.day_key:
            self.state.day_key, self.state.day_anchor = day, equity
        self.state.peak_equity = max(self.state.peak_equity, equity)
        self.state.save(self.state_path)
        if self.kill_path.exists():
            self._halt("kill_switch", positions)
            return "halted"
        if equity <= self.state.peak_equity * (1 - self.settings.max_drawdown_pct / 100):
            self._halt(f"max_drawdown_{self.settings.max_drawdown_pct:g}pct", positions)
            return "halted"
        if self.state.halted:
            return "halted"
        if equity - self.state.day_anchor <= -self.state.day_anchor * self.settings.daily_loss_limit_pct / 100:
            if self.state.day_blocked != day:
                self.state.day_blocked = day
                self._close_ours("daily_loss_limit", positions)
                self.journal.write("daily_limit", equity=equity, anchor=self.state.day_anchor)
                self.state.save(self.state_path)
            return "daily_limit"
        if self.state.pending:
            return "waiting_for_order"
        if positions:
            return "in_position"  # one position at a time (ours or a manual one)
        return self._maybe_enter(now, Decimal(str(equity)))

    def _bars_15m(self, now: datetime) -> tuple[np.ndarray, np.ndarray]:
        bar_open = int(now.timestamp()) // 900 * 900
        if self._bars is None or self._bars[2] != bar_open:
            closed = fetch_closed_bars(self.client, self.instrument, "15m", now, lookback=timedelta(days=HISTORY_DAYS))
            t = np.array([int(str(b["t"])) // 1000 for b in closed.bars], dtype=np.int64)
            px = np.array([[float(str(b[k])) for k in ("o", "h", "l", "c")] for b in closed.bars])
            self._bars = (t, px, bar_open)
        return self._bars[0], self._bars[1]

    def _maybe_enter(self, now: datetime, equity: Decimal) -> str:
        quote: Quote = fetch_quote(self.client, self.instrument, now)
        if quote.age(self.clock()) > MAX_QUOTE_AGE:
            return "stale_quote"
        t, px = self._bars_15m(now)
        bar_open = int(now.timestamp()) // 900 * 900
        if bar_open == self.state.last_entry_bar:
            return "already_traded_this_bar"
        spread = quote.ask - quote.bid
        sig = decide_15m(t, px, px + spread, quote.bid, quote.ask, bar_open, now, self.settings,
                         self.state.completed_trades)
        if sig is None:
            return "no_signal"
        return self._enter(sig, equity, bar_open)

    def _enter(self, sig: Signal, equity: Decimal, bar_open: int) -> str:
        risk = Decimal(str(self.settings.risk_per_trade_pct)) / 100
        if sig.counter_trend:
            risk *= Decimal(str(self.settings.counter_trend_risk_scale))
        soft_line = self.state.peak_equity * (1 - self.settings.soft_drawdown_pct / 100)
        if self.state.peak_equity and float(equity) <= soft_line:
            risk /= 2
        sign = 1 if sig.side == "buy" else -1
        stop = round_to_tick(sig.price - sign * sig.stop_distance, self.spec.tick_size, up=sig.side == "sell")
        target = round_to_tick(sig.price + sign * sig.target_distance, self.spec.tick_size, up=sig.side == "buy")
        size = size_by_risk(
            equity=equity, entry=Decimal(str(sig.price)), stop=stop, spec=self.spec,
            risk_fraction=risk, max_notional_fraction=self.spec.leverage,
        )
        self.state.last_entry_bar = bar_open
        if not size.accepted or size.lots is None:
            self.journal.write("signal_skipped", side=sig.side, reason=size.reason, price=sig.price)
            self.state.save(self.state_path)
            return "skipped_size"
        lots = size.lots
        if self.settings.max_lots_per_trade > 0:
            lots = min(lots, Decimal(str(self.settings.max_lots_per_trade)))
        plan = {"side": sig.side, "lots": str(lots), "price": sig.price, "stop": str(stop), "target": str(target),
                "counter_trend": sig.counter_trend, "bar": sig.bar_time.isoformat()}
        self.state.pending = plan
        self.state.save(self.state_path)  # saved before sending, so a crash can't forget it
        result = self.client.place_market(
            self.account_id, instrument_id=str(self.instrument.tradable_instrument_id),
            route_id=str(self.instrument.trade_route_id), side=sig.side, lots=lots,
            stop_loss=stop, take_profit=target,
        )
        self.journal.write("order_sent", outcome=result.outcome, order_id=result.order_id, detail=result.detail, **plan)
        if result.outcome == "rejected":
            self.state.pending = {}
            self.state.save(self.state_path)
            return "rejected"
        return self._confirm(plan)

    def _confirm(self, plan: dict) -> str:
        for _ in range(int(CONFIRM_SECONDS)):
            positions = self._positions()
            new = [p for p in positions if p.id not in self.state.open_positions]
            if len(new) == 1 and new[0].side == plan["side"]:
                return self._adopt(new[0], plan)
            if len(new) > 1:
                self._halt("unexpected_positions_after_order", positions, close=False)
                return "halted"
            self.sleep(1.0)
        self._halt("order_not_confirmed", [], close=False)  # stays pending; adopted if it appears
        return "halted"

    def _adopt(self, pos: Position, plan: dict) -> str:
        self.state.open_positions[pos.id] = {**plan, "fill": str(pos.avg_price), "qty": str(pos.qty)}
        self.state.pending = {}
        self.state.save(self.state_path)
        self.journal.write("position_opened", position=pos.id, fill=str(pos.avg_price), qty=str(pos.qty),
                           protected=pos.protected)
        if pos.qty != Decimal(plan["lots"]):
            self._halt("size_mismatch_lots_vs_units", [pos])
            return "halted"
        if not pos.protected:
            self.sleep(2.0)
            again = [p for p in self._positions() if p.id == pos.id]
            if not again or not again[0].protected:
                self._halt("position_without_stop_and_target", again or [pos])
                return "halted"
        return "opened"

    # ---------------------------------------------------------------- run forever
    def run(self, interval: float = 2.0, should_stop: Callable[[], bool] = lambda: False) -> None:
        for w in self.settings.warnings():
            self.journal.write("settings_warning", text=w)
        self.journal.write("started", mode=self.settings.mode, account=self.account_id,
                           symbol=self.instrument.name, state=asdict(self.state))
        last = ""
        while not should_stop():
            try:
                status = self.step()
            except (UpstreamError, DataRefused) as exc:
                status = f"broker_error:{exc}"
            self.last_status = status
            if status != last:
                self.journal.write("status", status=status)
                last = status
            self.sleep(interval)
