"""Shadow mode: run the entry rule on live quotes and closed bars and log what it would do.

The rule was developed and backtested on gold (XAUUSD). On any other market (Nasdaq) every
row carries ``rule_untested_on_market`` until a backtest on that market exists.

The rule is the README's locked snapshot rule: NWE bands h=8, mult=3 on closed
entry-timeframe bars (15m by default, built from complete M5 groups); a buy when
the ask reaches the lower band, a sell when the bid reaches the upper band; both
the closed 1h and 4h HyperTrend must agree; stop 2 x ATR(14) of the entry
timeframe; one position at a time; profit target from the 50/40/30/25 margin
schedule. Nothing here sends an order. A "would_open" row is a log line.
"""

from __future__ import annotations

import json
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import numpy as np

from ashtar_bot.broker import AccountCheck, plan_demo_orders
from ashtar_bot.htf import aggregate_closed, direction_as_of, direction_series, entry_agrees
from ashtar_bot.indicators import gaussian_weights, nw_bands, rma, true_range
from ashtar_bot.models import KERNEL_LENGTH, Candle
from ashtar_bot.nwe import FIRST_SCRIPT_H, FIRST_SCRIPT_MULT, endpoint_from_weights
from ashtar_bot.risk import InstrumentSpec, size_by_risk
from ashtar_bot.targets import exit_price_for_net_target, freeze_target
from ashtar_bot.timeframes import aggregate_candles, minutes_for
from ashtar_bot.tl_client import AuthLost, ReadClient, UpstreamError
from ashtar_bot.tl_reader import (
    AccountRead,
    DataRefused,
    Quote,
    confirm_closed_bars,
    parse_quote,
    strictest_spacing_seconds,
)

RESIDUAL_WIDTH = KERNEL_LENGTH - 2
STOP_ATR_MULT = Decimal("2")
DEFAULT_RISK_FRACTION = Decimal("0.01")
MAX_NOTIONAL_FRACTION = Decimal("1000")  # leverage is bounded by margin, not by this cap
MAX_QUOTE_AGE = timedelta(seconds=10)
MAX_BAR_LAG = timedelta(minutes=20)


@dataclass
class VirtualPosition:
    side: str
    entry: float
    stop: float
    target: float | None
    lots: Decimal
    opened_at: datetime
    entry_bar: datetime


@dataclass
class ShadowEngine:
    """``spec`` None means signals-only: touches, filter and stop are logged, sizing and targets are not."""

    spec: InstrumentSpec | None
    account: AccountCheck
    base_url: str
    equity: Decimal
    entry_timeframe: str = "15m"
    market: str = "gold"
    htf_mode: str = "1h+4h"
    risk_fraction: Decimal = DEFAULT_RISK_FRACTION
    h: float = FIRST_SCRIPT_H
    mult: float = FIRST_SCRIPT_MULT
    candles: dict[datetime, Candle] = field(default_factory=dict)
    position: VirtualPosition | None = None
    completed_trades: int = 0
    last_signal_bar: datetime | None = None
    log: list[dict[str, object]] = field(default_factory=list)
    symbol: str = ""
    spec_problem: str | None = None

    def add_closed_bars(self, bars: tuple[dict[str, object], ...] | list[dict[str, object]]) -> int:
        added = 0
        for bar in bars:
            if not bar.get("complete"):
                continue
            stamp = bar["t"]
            if not isinstance(stamp, int):
                continue
            open_time = datetime.fromtimestamp(stamp / 1000, tz=UTC)
            if open_time in self.candles:
                continue
            self.candles[open_time] = Candle(
                open_time=open_time,
                open=float(str(bar["o"])),
                high=float(str(bar["h"])),
                low=float(str(bar["l"])),
                close=float(str(bar["c"])),
            )
            added += 1
        return added

    def on_quote(self, quote: Quote, now: datetime) -> dict[str, object]:
        row = self._evaluate(quote, now)
        row.setdefault("time", now.astimezone(UTC).isoformat())
        row.setdefault("bid", quote.bid)
        row.setdefault("ask", quote.ask)
        row["orders_sent"] = False
        row["symbol"] = self.symbol if self.spec is None else self.spec.name
        if self.spec is None:
            row["signals_only"] = self.spec_problem
        if self.market != "gold":
            row["rule_untested_on_market"] = True
        if row.get("event") != "none":
            self.log.append(row)
        return row

    def _evaluate(self, quote: Quote, now: datetime) -> dict[str, object]:
        if quote.age(now) > MAX_QUOTE_AGE:
            return {"event": "blocked", "reason": "quote_stale"}
        m5 = [self.candles[key] for key in sorted(self.candles)]
        if not m5:
            return {"event": "blocked", "reason": "no_closed_bars"}
        if now - (m5[-1].open_time + timedelta(minutes=5)) > MAX_BAR_LAG:
            return {"event": "blocked", "reason": "bars_stale"}
        if self.position is not None:
            return self._manage(quote, now)
        entry_bars, _ = aggregate_candles(m5, self.entry_timeframe)
        if len(entry_bars) <= RESIDUAL_WIDTH + KERNEL_LENGTH:
            return {"event": "blocked", "reason": "warming_up", "entry_bars": len(entry_bars)}
        closes = np.array([bar.close for bar in entry_bars], dtype=np.float64)
        lower, upper = self._snapshot_bands(closes, quote)
        if not (np.isfinite(lower) and np.isfinite(upper)):
            return {"event": "blocked", "reason": "bands_unavailable"}
        buy = quote.ask <= lower
        sell = quote.bid >= upper
        if not buy and not sell:
            return {"event": "none"}
        bands = {"lower_band": round(lower, 4), "upper_band": round(upper, 4)}
        if buy and sell:
            return {"event": "blocked", "reason": "ambiguous_touch", **bands}
        side = "buy" if buy else "sell"
        current_bar = entry_bars[-1].open_time + timedelta(minutes=minutes_for(self.entry_timeframe))
        if self.last_signal_bar == current_bar:
            return {"event": "none"}
        self.last_signal_bar = current_bar
        verdict = self._htf_verdict(m5, side, now)
        base: dict[str, object] = {"side": side, "htf": verdict, **bands}
        if verdict != "agree":
            return {"event": "touch_blocked", "reason": verdict, **base}
        return self._would_open(side, quote, now, entry_bars, current_bar, base)

    def _snapshot_bands(self, closes: np.ndarray, quote: Quote) -> tuple[float, float]:
        """Lower band at the ask and upper band at the bid, from closed history only (the touch rule)."""

        bands = nw_bands(closes, self.h, self.mult)
        residual = np.abs(closes - bands.estimate)[-RESIDUAL_WIDTH:]
        if residual.shape[0] != RESIDUAL_WIDTH or not np.isfinite(residual).all():
            return float("nan"), float("nan")
        weights = gaussian_weights(self.h, KERNEL_LENGTH)
        denominator = float(weights.sum())
        prior = float(residual.sum())
        _, _, lower = endpoint_from_weights(closes, quote.ask, weights, denominator, prior, RESIDUAL_WIDTH, self.mult)
        _, upper, _ = endpoint_from_weights(closes, quote.bid, weights, denominator, prior, RESIDUAL_WIDTH, self.mult)
        return lower, upper

    def _htf_verdict(self, m5: list[Candle], side: str, now: datetime) -> str:
        one_hour = aggregate_closed(m5, 60)
        four_hour = aggregate_closed(m5, 240)
        d1 = direction_as_of(one_hour, direction_series(one_hour), now)
        d4 = direction_as_of(four_hour, direction_series(four_hour), now)
        return entry_agrees(side, self.htf_mode, d1, d4)

    def _would_open(
        self,
        side: str,
        quote: Quote,
        now: datetime,
        entry_bars: list[Candle],
        current_bar: datetime,
        base: dict[str, object],
    ) -> dict[str, object]:
        highs = np.array([bar.high for bar in entry_bars])
        lows = np.array([bar.low for bar in entry_bars])
        closes = np.array([bar.close for bar in entry_bars])
        atr = float(rma(true_range(highs, lows, closes), 14)[-1])
        if not np.isfinite(atr) or atr <= 0:
            return {"event": "touch_blocked", "reason": "atr_unavailable", **base}
        entry = Decimal(str(quote.ask if side == "buy" else quote.bid))
        distance = STOP_ATR_MULT * Decimal(str(round(atr, 6)))
        stop = entry - distance if side == "buy" else entry + distance
        if self.spec is None:
            return {
                "event": "would_signal",
                **base,
                "entry": float(entry),
                "stop": float(stop),
                "atr14": round(atr, 4),
                "sizing": f"unavailable: {self.spec_problem}",
            }
        size = size_by_risk(
            equity=self.equity,
            entry=entry,
            stop=stop,
            spec=self.spec,
            risk_fraction=self.risk_fraction,
            max_notional_fraction=MAX_NOTIONAL_FRACTION,
        )
        details = {**base, "entry": float(entry), "stop": float(stop), "atr14": round(atr, 4)}
        if not size.accepted or size.lots is None:
            return {"event": "touch_blocked", "reason": f"size_{size.reason}", **details}
        margin = size.lots * self.spec.lot_size * entry / self.spec.leverage
        frozen = freeze_target(self.completed_trades, f"shadow-{current_bar.isoformat()}", margin)
        per_price = size.lots * self.spec.tick_cost / self.spec.tick_size
        target = (
            None
            if frozen is None
            else exit_price_for_net_target(
                side=1 if side == "buy" else -1, entry=entry, qty=per_price, target=frozen, fees=Decimal("0")
            )
        )
        if target is None:
            return {"event": "touch_blocked", "reason": "target_unavailable", **details}
        preview = plan_demo_orders(
            base_url=self.base_url,
            account=self.account,
            spec=self.spec,
            size=size,
            side=side,
            entry=entry,
            stop=stop,
            target=target,
        )
        self.position = VirtualPosition(side, float(entry), float(stop), float(target), size.lots, now, current_bar)
        blocked = preview.get("blocked")
        return {
            "event": "would_open",
            **details,
            "target": float(target),
            "lots": str(size.lots),
            "risk_cash": None if size.actual_risk_cash is None else str(size.actual_risk_cash),
            "margin": str(margin.quantize(Decimal("0.01"))),
            "target_rate": str(frozen.rate) if frozen else None,
            "preview_blocked": blocked if isinstance(blocked, list) else [],
        }

    def _manage(self, quote: Quote, now: datetime) -> dict[str, object]:
        position = self.position
        assert position is not None
        exit_price: float | None = None
        reason = ""
        if position.side == "buy":
            if quote.bid <= position.stop:
                exit_price, reason = quote.bid, "stop"
            elif position.target is not None and quote.bid >= position.target:
                exit_price, reason = quote.bid, "target"
        else:
            if quote.ask >= position.stop:
                exit_price, reason = quote.ask, "stop"
            elif position.target is not None and quote.ask <= position.target:
                exit_price, reason = quote.ask, "target"
        if exit_price is None:
            return {"event": "none"}
        direction = 1 if position.side == "buy" else -1
        assert self.spec is not None, "virtual positions exist only with a full spec"
        per_price = position.lots * self.spec.tick_cost / self.spec.tick_size
        pnl = Decimal(str(exit_price - position.entry)) * direction * per_price
        self.equity += pnl
        self.completed_trades += 1
        self.position = None
        return {
            "event": "would_close",
            "reason": reason,
            "side": position.side,
            "entry": position.entry,
            "exit": exit_price,
            "lots": str(position.lots),
            "pnl": str(pnl.quantize(Decimal("0.01"))),
            "equity": str(self.equity.quantize(Decimal("0.01"))),
            "held_minutes": round((now - position.opened_at).total_seconds() / 60, 1),
        }



def run_shadow(
    client: ReadClient,
    read: AccountRead,
    *,
    log_path: str,
    entry_timeframe: str = "15m",
    max_minutes: float | None = None,
    quote_every: float = 2.0,
    bars_every: float = 60.0,
    clock: Callable[[], datetime] | None = None,
    sleep: Callable[[float], None] | None = None,
    echo: Callable[[str], None] | None = None,
) -> dict[str, object]:
    """Poll quotes and closed bars, feed the engine, append every event to a JSONL log. Sends no orders."""

    now_fn = clock or (lambda: datetime.now(UTC))
    pause = sleep or time.sleep
    say = echo or (lambda text: None)
    full = read.spec is not None and not read.problems and read.account.ok and read.closed_bars is not None
    signals_only = read.signal_only_ready()
    if not (full or signals_only) or read.instrument is None or read.closed_bars is None:
        return {"ok": False, "reason": "preflight_not_ready", "problems": list(read.problems)}
    balance = _balance(read)
    if full and balance is None:
        return {"ok": False, "reason": "account_balance_unknown"}
    shadow = ShadowEngine(
        spec=read.spec if full else None,
        account=read.account,
        base_url=client.base_url,
        equity=balance if balance is not None else Decimal("0"),
        entry_timeframe=entry_timeframe,
        market=read.market,
        symbol=read.instrument.name,
        spec_problem=None if full else read.spec_problem,
    )
    if signals_only:
        say(f"signals-only shadow mode: contract spec unavailable ({read.spec_problem}); no sizing, no orders")
    shadow.add_closed_bars(read.closed_bars.bars)
    spacing = max(quote_every, strictest_spacing_seconds(read.config) if read.config else quote_every)
    gold = read.instrument
    ids: dict[str, str | int] = {"tradableInstrumentId": gold.tradable_instrument_id, "routeId": gold.info_route_id}
    path = Path(log_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    started = now_fn()
    last_bars = started
    counts: dict[str, int] = {}
    stop_reason = "max_minutes"
    with path.open("a", encoding="utf-8") as handle:
        while max_minutes is None or (now_fn() - started) < timedelta(minutes=max_minutes):
            try:
                now = now_fn()
                if (now - last_bars).total_seconds() >= bars_every:
                    recent: dict[str, str | int] = {
                        **ids,
                        "resolution": "5m",
                        "from": int((now - timedelta(hours=3)).timestamp() * 1000),
                        "to": int(now.timestamp() * 1000),
                    }
                    shadow.add_closed_bars(confirm_closed_bars(client.get("/trade/history", recent), now).bars)
                    last_bars = now
                quote = parse_quote(client.get("/trade/quotes", ids), now_fn())
                row = shadow.on_quote(quote, now_fn())
            except (DataRefused, UpstreamError) as exc:
                reason = exc.reason if isinstance(exc, DataRefused) else f"http_{exc.status}"
                row = {"event": "blocked", "reason": reason, "time": now_fn().isoformat(), "orders_sent": False}
            except AuthLost as exc:
                stop_reason = f"auth_lost: {exc}"
                break
            except KeyboardInterrupt:
                stop_reason = "stopped_by_user"
                break
            event = str(row.get("event"))
            if event != "none":
                counts[event] = counts.get(event, 0) + 1
                handle.write(json.dumps(row) + "\n")
                handle.flush()
                say(f"{row.get('time')} {event} {row.get('side', '')} {row.get('reason', '')}".strip())
            pause(spacing)
    return {
        "ok": True,
        "orders_sent": False,
        "stopped": stop_reason,
        "events": counts,
        "mode": "full" if full else "signals_only",
        "spec_problem": None if full else read.spec_problem,
        "completed_trades": shadow.completed_trades,
        "virtual_equity": str(shadow.equity.quantize(Decimal("0.01"))),
        "log": str(path),
    }


def _balance(read: AccountRead) -> Decimal | None:
    rows = read.raw.get("all_accounts", {})
    accounts = rows.get("accounts") if isinstance(rows, dict) else None
    for row in accounts if isinstance(accounts, list) else []:
        if isinstance(row, dict) and str(row.get("accNum")) == read.acc_num:
            value = row.get("aaccountBalance", row.get("accountBalance"))
            try:
                balance = Decimal(str(value))
            except Exception:
                return None
            return balance if balance.is_finite() and balance > 0 else None
    return None
