"""Read-only TradeLocker quote poller, multi-timeframe closed-bar feed and health.

This module only issues GET requests through ``ReadClient``. Auth failures and
stale quotes or bars fail closed: the feed stops being healthy and never
invents a price. Nothing here places an order.
"""

from __future__ import annotations

import math
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

import numpy as np

from ashtar_bot.broker import HISTORY_RESOLUTIONS, redact
from ashtar_bot.htf import HtfBar, direction_series
from ashtar_bot.indicators import ema
from ashtar_bot.nwe import newest_bar_snapshot
from ashtar_bot.tl_client import AuthLost, ReadClient, UpstreamError
from ashtar_bot.tl_reader import (
    HISTORY_LOOKBACK,
    MAX_HISTORY_BARS,
    ClosedBars,
    DataRefused,
    MarketInstrument,
    Quote,
    TradeConfig,
    confirm_closed_bars,
    parse_quote,
    read_account,
    strictest_spacing_seconds,
)

# Quotes are polled about once a second; tighter than session.STALE_AFTER (10 minutes).
QUOTE_STALE_AFTER = timedelta(seconds=15)
BAR_STALE_SLACK = timedelta(seconds=60)
DEFAULT_QUOTE_INTERVAL = 1.0
CHART_TIMEFRAMES = ("5m", "15m", "1H", "4H")
DEFAULT_CHART_TIMEFRAME = "15m"
# Current research default (labelled as such on the chart, not a performance claim).
DEFAULT_BAND_H = 8.0
DEFAULT_BAND_MULT = 2.5
EMA_FAST = 25
EMA_SLOW = 50


@dataclass(frozen=True)
class FeedHealth:
    ok: bool
    reason: str
    quote_age_seconds: float | None
    last_closed_bar_age_seconds: float | None
    last_error: str | None = None
    session_guess: str | None = None

    def as_dict(self) -> dict[str, object]:
        return {
            "ok": self.ok,
            "reason": self.reason,
            "quote_age_seconds": self.quote_age_seconds,
            "last_closed_bar_age_seconds": self.last_closed_bar_age_seconds,
            "last_error": self.last_error,
            "session_guess": self.session_guess,
        }


class Pace:
    """Leave at least ``interval`` seconds between broker calls."""

    def __init__(
        self,
        interval: float,
        *,
        clock: Callable[[], datetime] | None = None,
        sleeper: Callable[[float], None] | None = None,
    ) -> None:
        self.interval = max(0.0, interval)
        self._clock = clock or (lambda: datetime.now(UTC))
        self._sleeper = sleeper or time.sleep
        self._last: datetime | None = None

    def wait(self) -> None:
        if self._last is not None and self.interval > 0:
            gap = (self._clock() - self._last).total_seconds()
            remaining = self.interval - gap
            if remaining > 0:
                self._sleeper(remaining)
        self._last = self._clock()


def likely_gold_session_closed(now: datetime) -> bool:
    """Rough FX-metals weekend window. Not broker session metadata; only a label."""

    moment = now.astimezone(UTC)
    weekday = moment.weekday()
    if weekday == 5:
        return True
    if weekday == 6 and moment.hour < 21:
        return True
    return bool(weekday == 4 and moment.hour >= 21)


def evaluate_live_feed(
    *,
    now: datetime,
    quote: Quote | None,
    closed: ClosedBars | None,
    resolution: str,
    auth_error: str | None = None,
    last_error: str | None = None,
    quote_stale_after: timedelta = QUOTE_STALE_AFTER,
) -> FeedHealth:
    """Fail closed on a lost session, a stale quote, or a stale last closed bar."""

    period_ms = HISTORY_RESOLUTIONS.get(resolution)
    session_guess = "closed" if likely_gold_session_closed(now) else "open"
    if auth_error:
        return FeedHealth(False, "auth_lost", None, None, auth_error, session_guess)
    if last_error:
        return FeedHealth(False, last_error, None, None, last_error, session_guess)
    if period_ms is None:
        return FeedHealth(False, "resolution_unsupported", None, None, resolution, session_guess)

    quote_age: float | None = None
    if quote is None:
        return FeedHealth(False, "quote_missing", None, None, None, session_guess)
    quote_age = quote.age(now).total_seconds()
    if quote.age(now) > quote_stale_after:
        reason = "session_closed" if session_guess == "closed" else "stale_quote"
        return FeedHealth(False, reason, quote_age, None, None, session_guess)

    if closed is None or not closed.bars:
        return FeedHealth(False, "bars_missing", quote_age, None, None, session_guess)
    last = closed.bars[-1]
    stamp = last["t"]
    if not isinstance(stamp, int):
        return FeedHealth(False, "bar_stamp_unreadable", quote_age, None, None, session_guess)
    close_time = datetime.fromtimestamp((stamp + period_ms) / 1000, tz=UTC)
    bar_age = (now - close_time).total_seconds()
    allowed = timedelta(milliseconds=period_ms) + BAR_STALE_SLACK
    if now - close_time > allowed:
        reason = "session_closed" if session_guess == "closed" else "stale_bars"
        return FeedHealth(False, reason, quote_age, bar_age, None, session_guess)
    return FeedHealth(True, "ok", quote_age, bar_age, None, session_guess)



def _number(value: object, label: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise DataRefused("bar_price_invalid", label)
    number = float(value)
    if not math.isfinite(number):
        raise DataRefused("bar_price_invalid", label)
    return number


def period_ms(resolution: str) -> int:
    value = HISTORY_RESOLUTIONS.get(resolution)
    if value is None:
        raise DataRefused("resolution_unsupported", resolution)
    return value


def fetch_closed_bars(
    client: ReadClient,
    instrument: MarketInstrument,
    resolution: str,
    now: datetime,
    *,
    lookback: timedelta = HISTORY_LOOKBACK,
) -> ClosedBars:
    """GET /trade/history for one resolution and keep only certainly closed bars."""

    period = period_ms(resolution)
    end = now.astimezone(UTC)
    start = end - lookback
    # Stay under the documented 20,000-bar request cap even if the broker allows 30,000.
    max_span = timedelta(milliseconds=period * (MAX_HISTORY_BARS - 1))
    if lookback > max_span:
        start = end - max_span
    payload = client.get(
        "/trade/history",
        {
            "tradableInstrumentId": instrument.tradable_instrument_id,
            "routeId": instrument.info_route_id,
            "resolution": resolution,
            "from": int(start.timestamp() * 1000),
            "to": int(end.timestamp() * 1000),
        },
    )
    return confirm_closed_bars(payload, end, resolution)


def fetch_quote(client: ReadClient, instrument: MarketInstrument, now: datetime) -> Quote:
    payload = client.get(
        "/trade/quotes",
        {
            "tradableInstrumentId": instrument.tradable_instrument_id,
            "routeId": instrument.info_route_id,
        },
    )
    return parse_quote(payload, now)


@dataclass
class LiveFeed:
    """Polls bid/ask and closed bars for 15m/1H/4H (and optional 5m). Fail-closed health."""

    client: ReadClient
    account_id: str
    instrument: MarketInstrument
    config: TradeConfig | None
    spec_fields: dict[str, object]
    quote: Quote | None = None
    bars: dict[str, ClosedBars] = field(default_factory=dict)
    auth_error: str | None = None
    last_error: str | None = None
    chart_timeframe: str = DEFAULT_CHART_TIMEFRAME
    _pace: Pace | None = None
    _clock: Callable[[], datetime] = field(default_factory=lambda: (lambda: datetime.now(UTC)))

    @classmethod
    def connect(
        cls,
        client: ReadClient,
        *,
        account_id: str,
        symbol_name: str | None = None,
        market: str = "gold",
        chart_timeframe: str = DEFAULT_CHART_TIMEFRAME,
        clock: Callable[[], datetime] | None = None,
        sleeper: Callable[[float], None] | None = None,
        load_history: bool = True,
    ) -> LiveFeed:
        if chart_timeframe not in HISTORY_RESOLUTIONS:
            raise DataRefused("resolution_unsupported", chart_timeframe)
        now_fn = clock or (lambda: datetime.now(UTC))
        read = read_account(client, account_id=account_id, symbol_name=symbol_name, market=market, clock=now_fn)
        if read.instrument is None:
            problem = read.problems[0] if read.problems else "symbol_not_found"
            raise DataRefused(problem)
        config = read.config
        spacing = strictest_spacing_seconds(config) if config is not None else DEFAULT_QUOTE_INTERVAL
        # Quotes may be faster than the tightest all-endpoint limit; still honour it.
        pace = Pace(max(spacing, DEFAULT_QUOTE_INTERVAL), clock=now_fn, sleeper=sleeper)
        spec_fields = _spec_fields(read)
        feed = cls(
            client=client,
            account_id=account_id,
            instrument=read.instrument,
            config=config,
            spec_fields=spec_fields,
            quote=read.quote,
            chart_timeframe=chart_timeframe,
            _pace=pace,
            _clock=now_fn,
        )
        if read.quote is None and read.problems:
            feed.last_error = next((p for p in read.problems if p.startswith("quote") or p.startswith("http_")), None)
        if load_history:
            needed = {chart_timeframe, "1H", "4H"}
            if chart_timeframe == "5m":
                needed.add("15m")
            for resolution in ("15m", "1H", "4H", "5m"):
                if resolution not in needed:
                    continue
                pace.wait()
                try:
                    feed.bars[resolution] = fetch_closed_bars(client, read.instrument, resolution, now_fn())
                except (DataRefused, UpstreamError, AuthLost) as exc:
                    feed._record_error(exc)
                    break
        return feed

    def poll_quote(self) -> Quote | None:
        if self.auth_error:
            return None
        assert self._pace is not None
        self._pace.wait()
        try:
            self.quote = fetch_quote(self.client, self.instrument, self._clock())
            self.last_error = None
            return self.quote
        except (DataRefused, UpstreamError, AuthLost) as exc:
            self._record_error(exc)
            return None

    def poll_bars(self, resolution: str | None = None) -> ClosedBars | None:
        if self.auth_error:
            return None
        chosen = resolution or self.chart_timeframe
        assert self._pace is not None
        self._pace.wait()
        try:
            closed = fetch_closed_bars(self.client, self.instrument, chosen, self._clock())
            self.bars[chosen] = closed
            self.last_error = None
            return closed
        except (DataRefused, UpstreamError, AuthLost) as exc:
            self._record_error(exc)
            return None

    def health(self, now: datetime | None = None) -> FeedHealth:
        moment = now or self._clock()
        return evaluate_live_feed(
            now=moment,
            quote=self.quote,
            closed=self.bars.get(self.chart_timeframe),
            resolution=self.chart_timeframe,
            auth_error=self.auth_error,
            last_error=None if self.auth_error else self.last_error,
        )

    def snapshot(self, now: datetime | None = None) -> dict[str, object]:
        moment = now or self._clock()
        health = self.health(moment)
        closed = self.bars.get(self.chart_timeframe)
        bars_1h = self.bars.get("1H")
        bars_4h = self.bars.get("4H")
        overlays = build_overlays(closed, bars_1h, bars_4h) if closed is not None else empty_overlays()
        quote = None
        if self.quote is not None:
            quote = {
                "bid": self.quote.bid,
                "ask": self.quote.ask,
                "received_at": self.quote.received_at.isoformat(),
            }
        last_bar = None
        if closed is not None and closed.bars:
            last = closed.bars[-1]
            last_bar = {
                "t": last["t"],
                "open_time": _iso_ms(last["t"]),
                "o": last["o"],
                "h": last["h"],
                "l": last["l"],
                "c": last["c"],
            }
        return {
            "ok": health.ok,
            "orders_sent": False,
            "contacted": True,
            "health": health.as_dict(),
            "instrument": {
                "name": self.instrument.name,
                "tradable_instrument_id": self.instrument.tradable_instrument_id,
                "info_route_id": self.instrument.info_route_id,
                "bar_source": self.instrument.bar_source,
                "instrument_type": self.instrument.instrument_type,
                "source": "broker-reported",
                **self.spec_fields,
            },
            "account_id": self.account_id,
            "timeframe": self.chart_timeframe,
            "quote": quote,
            "last_closed_bar": last_bar,
            "candles": _candles(closed) if closed is not None else [],
            "overlays": overlays,
            "now": moment.isoformat(),
        }

    def _record_error(self, exc: DataRefused | UpstreamError | AuthLost) -> None:
        if isinstance(exc, AuthLost):
            self.auth_error = "auth_lost"
            self.last_error = "auth_lost"
            return
        if isinstance(exc, DataRefused):
            self.last_error = exc.reason
            return
        self.last_error = f"http_{exc.status}_{exc.path}"


def _spec_fields(read: object) -> dict[str, object]:
    spec = getattr(read, "spec", None)
    if spec is None:
        diagnostics = getattr(read, "spec_diagnostics", None)
        problem = getattr(read, "spec_problem", None)
        return {
            "spec_ok": False,
            "spec_problem": problem,
            "spec_diagnostics": redact(diagnostics) if diagnostics is not None else None,
        }
    return {
        "spec_ok": True,
        "lot_size": str(spec.lot_size),
        "lot_step": str(spec.lot_step),
        "min_lot": str(spec.min_lot),
        "max_lot": str(spec.max_lot),
        "leverage": str(spec.leverage),
        "tick_size": str(spec.tick_size),
        "tick_cost": str(spec.tick_cost),
        "quoting_currency": spec.quoting_currency,
        "symbol_status": spec.symbol_status,
    }


def _iso_ms(stamp: object) -> str | None:
    if not isinstance(stamp, int):
        return None
    return datetime.fromtimestamp(stamp / 1000, tz=UTC).isoformat()


def _candles(closed: ClosedBars) -> list[dict[str, object]]:
    out: list[dict[str, object]] = []
    for bar in closed.bars:
        stamp = bar["t"]
        if not isinstance(stamp, int):
            continue
        out.append(
            {
                "time": stamp // 1000,
                "open": bar["o"],
                "high": bar["h"],
                "low": bar["l"],
                "close": bar["c"],
            }
        )
    return out


def empty_overlays() -> dict[str, object]:
    return {
        "nwe_mid": [],
        "nwe_upper": [],
        "nwe_lower": [],
        "ema25_1h": [],
        "ema50_1h": [],
        "bias": {"1h": None, "4h": None, "label": "unknown", "ema_e4": "unknown"},
        "band_h": DEFAULT_BAND_H,
        "band_mult": DEFAULT_BAND_MULT,
        "ema_lengths": [EMA_FAST, EMA_SLOW],
        "ema_source": "1h",
    }


def build_overlays(
    entry: ClosedBars,
    bars_1h: ClosedBars | None,
    bars_4h: ClosedBars | None,
    *,
    band_h: float = DEFAULT_BAND_H,
    band_mult: float = DEFAULT_BAND_MULT,
) -> dict[str, object]:
    """NWE snapshot bands on the chart timeframe, 1h EMA 25/50, and 1h+4h HyperTrend bias."""

    result = empty_overlays()
    result["band_h"] = band_h
    result["band_mult"] = band_mult
    times = [int(bar["t"]) // 1000 for bar in entry.bars if isinstance(bar["t"], int)]
    closes = [_number(bar["c"], "c") for bar in entry.bars]
    if times and len(closes) == len(times):
        bands = newest_bar_snapshot(np.asarray(closes, dtype=np.float64), band_h, band_mult)
        result["nwe_mid"] = _line(times, bands.estimate)
        result["nwe_upper"] = _line(times, bands.upper)
        result["nwe_lower"] = _line(times, bands.lower)

    h1 = _htf_bars(bars_1h, "1H") if bars_1h is not None else []
    h4 = _htf_bars(bars_4h, "4H") if bars_4h is not None else []
    series_1h = direction_series(h1) if h1 else []
    series_4h = direction_series(h4) if h4 else []
    dir_1h = series_1h[-1] if series_1h else None
    dir_4h = series_4h[-1] if series_4h else None
    result["bias"] = {
        "1h": dir_1h,
        "4h": dir_4h,
        "label": _bias_label(dir_1h, dir_4h),
        "ema_e4": _ema_e4_label(h1),
    }
    if h1 and times:
        close_1h = np.array([bar.close for bar in h1], dtype=np.float64)
        ema25 = ema(close_1h, EMA_FAST)
        ema50 = ema(close_1h, EMA_SLOW)
        opens_1h = [int(bar.open_time.timestamp()) for bar in h1]
        period = HISTORY_RESOLUTIONS["1H"] // 1000
        result["ema25_1h"] = _step_line(opens_1h, ema25, times, period)
        result["ema50_1h"] = _step_line(opens_1h, ema50, times, period)
    return result


def _htf_bars(closed: ClosedBars, resolution: str) -> list[HtfBar]:
    period = timedelta(milliseconds=period_ms(resolution))
    out: list[HtfBar] = []
    for bar in closed.bars:
        stamp = bar["t"]
        if not isinstance(stamp, int):
            continue
        start = datetime.fromtimestamp(stamp / 1000, tz=UTC)
        out.append(
            HtfBar(
                open_time=start,
                close_time=start + period,
                open=_number(bar["o"], "o"),
                high=_number(bar["h"], "h"),
                low=_number(bar["l"], "l"),
                close=_number(bar["c"], "c"),
            )
        )
    return out


def _bias_label(dir_1h: int | None, dir_4h: int | None) -> str:
    if dir_1h is None or dir_4h is None:
        return "unknown"
    if dir_1h == 1 and dir_4h == 1:
        return "long"
    if dir_1h == -1 and dir_4h == -1:
        return "short"
    return "mixed"


def _ema_e4_label(bars_1h: list[HtfBar]) -> str:
    if len(bars_1h) < EMA_SLOW:
        return "unknown"
    close = np.array([bar.close for bar in bars_1h], dtype=np.float64)
    fast = ema(close, EMA_FAST)
    slow = ema(close, EMA_SLOW)
    a = float(fast[-1])
    b = float(slow[-1])
    if not math.isfinite(a) or not math.isfinite(b):
        return "unknown"
    if a > b:
        return "bullish"
    if a < b:
        return "bearish"
    return "flat"


def _line(times: list[int], values: np.ndarray) -> list[dict[str, float | int]]:
    out: list[dict[str, float | int]] = []
    for stamp, value in zip(times, values, strict=True):
        number = float(value)
        if math.isfinite(number):
            out.append({"time": stamp, "value": number})
    return out


def _step_line(
    source_opens: list[int],
    values: np.ndarray,
    target_times: list[int],
    period_seconds: int,
) -> list[dict[str, float | int]]:
    """Hold each closed higher-timeframe value across its own bar only."""

    points: list[tuple[int, float]] = []
    for open_ts, value in zip(source_opens, values, strict=True):
        number = float(value)
        if math.isfinite(number):
            points.append((open_ts, number))
    if not points:
        return []
    out: list[dict[str, float | int]] = []
    index = -1
    for stamp in target_times:
        while index + 1 < len(points) and points[index + 1][0] <= stamp:
            index += 1
        if index < 0:
            continue
        open_ts, number = points[index]
        if stamp >= open_ts + period_seconds:
            continue
        out.append({"time": stamp, "value": number})
    return out
