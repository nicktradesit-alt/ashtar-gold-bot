"""Parsers and a read-only collector for TradeLocker account, instrument and market data.

Field names follow the public API reference (public-api.tradelocker.com):
``/trade/config`` panels with ``columns[].id`` plus ``rateLimits``/``limits``;
``/trade/accounts/{id}/instruments`` rows with ``tradableInstrumentId`` and
``routes[]`` of ``{id, type}`` (INFO or TRADE); ``/trade/instruments/{id}``
details; ``/trade/quotes`` with ``ap``/``bp``; ``/trade/history`` bars with
``t`` in UTC milliseconds.

Every parser fails closed with a named reason. Nothing here writes to a broker.
"""

from __future__ import annotations

import math
import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from ashtar_bot.broker import HISTORY_RESOLUTIONS, AccountCheck, check_demo_account, parse_history
from ashtar_bot.risk import InstrumentSpec, parse_instrument, tick_band_report
from ashtar_bot.tl_client import ReadClient, UpstreamError

M5_MS = 5 * 60 * 1000
PANELS = ("positionsConfig", "ordersConfig", "ordersHistoryConfig", "filledOrdersConfig", "accountDetailsConfig")
HISTORY_LOOKBACK = timedelta(days=75)
MAX_HISTORY_BARS = 20_000


@dataclass(frozen=True)
class RateLimit:
    kind: str
    measure: str
    interval: int
    limit: int

    def min_spacing_seconds(self) -> float:
        span = self.interval * (60 if self.measure == "MINUTES" else 1)
        return span / self.limit


@dataclass(frozen=True)
class TradeConfig:
    columns: dict[str, tuple[str, ...]]
    rate_limits: tuple[RateLimit, ...]
    limits: dict[str, int]


@dataclass(frozen=True)
class MarketInstrument:
    tradable_instrument_id: str
    name: str
    info_route_id: str
    trade_route_id: str
    bar_source: str | None
    instrument_type: str


@dataclass(frozen=True)
class Quote:
    bid: float
    ask: float
    received_at: datetime

    def age(self, now: datetime) -> timedelta:
        return now - self.received_at


@dataclass(frozen=True)
class ClosedBars:
    bars: tuple[dict[str, object], ...]
    dropped_forming: int
    gaps: int


class DataRefused(ValueError):
    """A payload could not be used. ``reason`` is a stable name for reports and tests."""

    def __init__(self, reason: str, detail: str = "") -> None:
        super().__init__(reason if not detail else f"{reason}: {detail}")
        self.reason = reason


def parse_config(payload: object) -> TradeConfig:
    body = _ok_body(payload, "config")
    if not isinstance(body, dict):
        raise DataRefused("config_unreadable")
    columns: dict[str, tuple[str, ...]] = {}
    for panel in PANELS:
        raw = body.get(panel)
        if raw is None:
            continue
        if not isinstance(raw, dict) or not isinstance(raw.get("columns"), list):
            raise DataRefused("config_unreadable", panel)
        ids: list[str] = []
        for column in raw["columns"]:
            if not isinstance(column, dict) or not isinstance(column.get("id"), str) or not column["id"]:
                raise DataRefused("config_unreadable", panel)
            ids.append(column["id"])
        if len(set(ids)) != len(ids):
            raise DataRefused("config_duplicate_column", panel)
        columns[panel] = tuple(ids)
    for needed in ("positionsConfig", "ordersConfig", "accountDetailsConfig"):
        if needed not in columns:
            raise DataRefused("config_panel_missing", needed)
    rate_limits: list[RateLimit] = []
    for row in _one_or_many(body.get("rateLimits")):
        try:
            limit = RateLimit(
                kind=str(row["rateLimitType"]),
                measure=str(row["measure"]),
                interval=_positive_int(row["intervalNum"]),
                limit=_positive_int(row["limit"]),
            )
        except (KeyError, TypeError, ValueError):
            raise DataRefused("config_rate_limit_unreadable") from None
        if limit.measure not in ("SECONDS", "MINUTES"):
            raise DataRefused("config_rate_limit_unreadable", limit.measure)
        rate_limits.append(limit)
    limits: dict[str, int] = {}
    for row in _one_or_many(body.get("limits")):
        try:
            limits[str(row["limitType"])] = _positive_int(row["limit"])
        except (KeyError, TypeError, ValueError):
            raise DataRefused("config_limit_unreadable") from None
    return TradeConfig(columns=columns, rate_limits=tuple(rate_limits), limits=limits)


def strictest_spacing_seconds(config: TradeConfig, default: float = 1.0) -> float:
    """Seconds to leave between requests so the tightest published rate limit is respected."""

    spacings = [limit.min_spacing_seconds() for limit in config.rate_limits]
    return max([default, *spacings])


MARKETS: dict[str, tuple[tuple[str, ...], tuple[str, ...]]] = {
    # market: (exact normalized names, normalized prefixes)
    "gold": (("GOLD",), ("XAUUSD",)),
    "nasdaq": (("NASDAQ", "NDX", "USTEC", "USTECH"), ("NAS100", "US100", "USTEC", "NDX100", "USTECH100")),
}
REFUSED_TYPES = ("FUTURES", "OPTIONS")


def matches_market(name: str, market: str) -> bool:
    exact, prefixes = MARKETS[market]
    normalized = _normalize(name)
    return normalized in exact or any(normalized.startswith(prefix) for prefix in prefixes)


def find_instrument(payload: object, market: str = "gold", preferred_name: str | None = None) -> MarketInstrument:
    """Pick the account's CFD for ``market``. Ambiguity is refused rather than guessed."""

    if market not in MARKETS:
        raise DataRefused("market_unknown", market)

    body = _ok_body(payload, "instruments")
    rows = body.get("instruments") if isinstance(body, dict) else None
    if not isinstance(rows, list):
        raise DataRefused("instruments_unreadable")
    candidates: list[Mapping[str, object]] = []
    for row in rows:
        if not isinstance(row, Mapping) or not isinstance(row.get("name"), str):
            continue
        name = str(row["name"])
        if preferred_name is not None:
            if name == preferred_name:
                candidates.append(row)
        elif matches_market(name, market):
            candidates.append(row)
    if not candidates:
        raise DataRefused("symbol_not_found", preferred_name or market)
    if len(candidates) > 1:
        names = ", ".join(sorted(str(row["name"]) for row in candidates))
        raise DataRefused("symbol_ambiguous", f"pick one by name: {names}")
    row = candidates[0]
    kind = row.get("type")
    if kind in REFUSED_TYPES:
        raise DataRefused("symbol_is_futures", f"{row.get('name')} is {kind}")
    instrument_id = row.get("tradableInstrumentId")
    if isinstance(instrument_id, bool) or not isinstance(instrument_id, (int, str)) or not str(instrument_id).isdigit():
        raise DataRefused("symbol_id_missing")
    routes = row.get("routes")
    route_ids: dict[str, str] = {}
    if isinstance(routes, list):
        for route in routes:
            if isinstance(route, Mapping) and route.get("type") in ("INFO", "TRADE"):
                route_id = route.get("id")
                if not isinstance(route_id, bool) and isinstance(route_id, (int, str)) and str(route_id).isdigit():
                    route_ids.setdefault(str(route["type"]), str(route_id))
    if "INFO" not in route_ids or "TRADE" not in route_ids:
        raise DataRefused("symbol_route_missing", "need both INFO and TRADE routes")
    bar_source = row.get("barSource")
    return MarketInstrument(
        tradable_instrument_id=str(instrument_id),
        name=str(row["name"]),
        info_route_id=route_ids["INFO"],
        trade_route_id=route_ids["TRADE"],
        bar_source=bar_source if isinstance(bar_source, str) else None,
        instrument_type=str(kind),
    )


def parse_market_spec(
    payload: object, gold: MarketInstrument, *, price: Decimal, account_currency: str, source: str
) -> InstrumentSpec:
    spec, reason = parse_instrument(payload, price=price, account_currency=account_currency, source=source)
    if spec is None:
        raise DataRefused(reason)
    return replace(spec, tradable_instrument_id=gold.tradable_instrument_id, route_id=gold.trade_route_id)


def parse_quote(payload: object, received_at: datetime) -> Quote:
    body = _ok_body(payload, "quote")
    if not isinstance(body, dict):
        raise DataRefused("quote_unreadable")
    bid = _finite(body.get("bp"))
    ask = _finite(body.get("ap"))
    if bid is None or ask is None:
        raise DataRefused("quote_side_missing")
    if bid <= 0 or ask < bid:
        raise DataRefused("quote_crossed_or_nonpositive")
    if received_at.tzinfo is None:
        raise DataRefused("quote_time_naive")
    return Quote(bid=bid, ask=ask, received_at=received_at.astimezone(UTC))


def confirm_closed_bars(payload: object, now: datetime, resolution: str = "5m") -> ClosedBars:
    """Keep only bars that are certainly closed at ``now``.

    ``resolution`` is a TradeLocker spelling (5m, 15m, 1H, 4H). The reference
    doesn't say whether ``t`` is the bar's open or close. A bar is kept only
    once ``t + period`` has passed, which is safe either way: if ``t`` is the
    close, the newest closed bar simply arrives one bar later. Timestamps must
    sit on the UTC grid for that period.
    """

    period = HISTORY_RESOLUTIONS.get(resolution)
    if period is None:
        raise DataRefused("resolution_unsupported", resolution)
    parsed = parse_history(payload, resolution)
    if not parsed.get("ok"):
        raise DataRefused(str(parsed.get("reason")))
    raw = parsed.get("bars")
    rows = raw if isinstance(raw, list) else []
    now_ms = int(now.astimezone(UTC).timestamp() * 1000)
    kept: list[dict[str, object]] = []
    dropped = 0
    gaps = 0
    previous: int | None = None
    grid_reason = "bar_off_m5_grid" if resolution == "5m" else "bar_off_grid"
    for bar in rows:
        stamp = bar["t"]
        if not isinstance(stamp, int) or stamp % period != 0:
            raise DataRefused(grid_reason, str(stamp))
        if previous is not None:
            if stamp <= previous:
                raise DataRefused("bar_order_or_duplicate", str(stamp))
            if stamp - previous > period:
                gaps += 1
        previous = stamp
        prices = [bar["o"], bar["h"], bar["l"], bar["c"]]
        if not all(isinstance(p, float) and math.isfinite(p) and p > 0 for p in prices):
            raise DataRefused("bar_price_invalid", str(stamp))
        o, h, low, c = (float(p) for p in prices)
        if h < max(o, c, low) or low > min(o, c, h):
            raise DataRefused("bar_range_invalid", str(stamp))
        if stamp + period > now_ms:
            dropped += 1
            continue
        kept.append({**bar, "complete": True, "source": "tradelocker_history_closed_by_time"})
    return ClosedBars(bars=tuple(kept), dropped_forming=dropped, gaps=gaps)


@dataclass(frozen=True)
class AccountRead:
    """Everything a preflight needs, as raw broker payloads plus the parsed pieces."""

    raw: dict[str, object]
    account: AccountCheck
    acc_num: str
    config: TradeConfig | None
    instrument: MarketInstrument | None
    market: str
    spec: InstrumentSpec | None
    quote: Quote | None
    closed_bars: ClosedBars | None
    problems: tuple[str, ...]
    spec_problem: str | None = None
    spec_diagnostics: dict[str, object] | None = None

    def signal_only_ready(self) -> bool:
        """True when everything but the contract spec is usable: enough for shadow signals, never for orders."""

        return (
            self.spec is None
            and self.spec_problem is not None
            and set(self.problems) == {self.spec_problem}
            and self.account.ok
            and self.instrument is not None
            and self.quote is not None
            and self.closed_bars is not None
        )


def read_account(
    client: ReadClient,
    *,
    account_id: str | None = None,
    symbol_name: str | None = None,
    market: str = "gold",
    clock: Callable[[], datetime] | None = None,
) -> AccountRead:
    """Run the read-only sequence once, collecting every problem rather than stopping at the first."""

    now = clock or (lambda: datetime.now(UTC))
    raw: dict[str, object] = {}
    problems: list[str] = []
    all_accounts = client.get("/auth/jwt/all-accounts")
    raw["all_accounts"] = all_accounts
    rows = all_accounts.get("accounts") if isinstance(all_accounts, dict) else None
    listed = [row for row in rows if isinstance(row, dict)] if isinstance(rows, list) else []
    if account_id is None and len(listed) == 1:
        account_id = str(listed[0].get("id"))
    match = [row for row in listed if str(row.get("id")) == str(account_id)]
    if len(match) != 1 or not str(match[0].get("accNum", "")).isdigit():
        reason = "account_choice_needed" if account_id is None else "unknown_account"
        empty = AccountCheck(False, reason)
        return AccountRead(raw, empty, "", None, None, market, None, None, None, (reason,))
    acc_num = str(match[0]["accNum"])
    client.select_account(acc_num)
    try:
        accounts = client.get("/trade/accounts")
    except UpstreamError as exc:
        accounts = None
        problems.append(_reason(exc))
    raw["account"] = accounts
    account = check_demo_account(accounts, str(account_id))
    if not account.ok:
        problems.append(account.reason)

    config: TradeConfig | None = None
    try:
        raw["config"] = client.get("/trade/config")
        config = parse_config(raw["config"])
    except (DataRefused, UpstreamError) as exc:
        problems.append(_reason(exc))

    gold: MarketInstrument | None = None
    try:
        raw["instruments"] = client.get(f"/trade/accounts/{account_id}/instruments")
        gold = find_instrument(raw["instruments"], market, symbol_name)
    except (DataRefused, UpstreamError) as exc:
        problems.append(_reason(exc))

    spec: InstrumentSpec | None = None
    spec_problem: str | None = None
    spec_diagnostics: dict[str, object] | None = None
    quote: Quote | None = None
    closed: ClosedBars | None = None
    if gold is not None:
        ids = {"tradableInstrumentId": gold.tradable_instrument_id, "routeId": gold.info_route_id}
        try:
            raw["quote"] = client.get("/trade/quotes", ids)
            quote = parse_quote(raw["quote"], now())
        except (DataRefused, UpstreamError) as exc:
            problems.append(_reason(exc))
        try:
            details_path = f"/trade/instruments/{gold.tradable_instrument_id}"
            raw["instrument"] = client.get(details_path, {"routeId": gold.info_route_id})
            if quote is None:
                problems.append("instrument_needs_price")
            elif account.currency is None:
                problems.append("account_currency_unknown")
            else:
                try:
                    spec = parse_market_spec(
                        raw["instrument"],
                        gold,
                        price=Decimal(str(quote.ask)),
                        account_currency=account.currency,
                        source="tradelocker_instrument_details",
                    )
                except DataRefused as exc:
                    spec_problem = exc.reason
                    spec_diagnostics = tick_band_report(raw["instrument"], Decimal(str(quote.ask)))
                    raise
        except (DataRefused, UpstreamError) as exc:
            problems.append(_reason(exc))
        end = now()
        start = end - HISTORY_LOOKBACK
        history_params: dict[str, str | int] = {
            **ids,
            "resolution": "5m",
            "from": int(start.timestamp() * 1000),
            "to": int(end.timestamp() * 1000),
        }
        try:
            raw["history"] = client.get("/trade/history", history_params)
            closed = confirm_closed_bars(raw["history"], end)
        except (DataRefused, UpstreamError) as exc:
            problems.append(_reason(exc))
    return AccountRead(
        raw, account, acc_num, config, gold, market, spec, quote, closed, tuple(problems),
        spec_problem=spec_problem, spec_diagnostics=spec_diagnostics,
    )


def _reason(exc: DataRefused | UpstreamError) -> str:
    if isinstance(exc, DataRefused):
        return exc.reason
    return f"http_{exc.status}_{exc.path}"


def _ok_body(payload: object, label: str) -> object:
    if not isinstance(payload, dict) or payload.get("s") != "ok":
        raise DataRefused(f"{label}_unreadable")
    return payload.get("d")


def _one_or_many(value: object) -> list[Mapping[str, object]]:
    if value is None:
        return []
    items = value if isinstance(value, list) else [value]
    if not all(isinstance(item, Mapping) for item in items):
        raise DataRefused("config_unreadable", "limits")
    return list(items)


def _positive_int(value: object) -> int:
    if isinstance(value, bool) or not isinstance(value, (int, str)):
        raise ValueError("not an integer")
    number = int(value)
    if number <= 0:
        raise ValueError("not positive")
    return number


def _finite(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        return None
    try:
        number = float(value)
    except ValueError:
        return None
    return number if math.isfinite(number) else None


def _normalize(name: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", name.upper())
