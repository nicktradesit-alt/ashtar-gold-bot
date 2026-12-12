"""MetaTrader 5 as a `broker_api.Broker`, through MetaQuotes' official `MetaTrader5` Python package.

Works with any broker's MT5 server (offshore brokers included): the package talks to the MT5
terminal installed on the same Windows computer or Windows VPS. The terminal must be running,
logged in (or given login/password/server here) and have "Algo Trading" switched on.

Facts are read from the terminal, never assumed:
- contract size, lot step, min/max lot, tick size and tick value come from `symbol_info`;
- account currency, leverage and demo/real come from `account_info`;
- MT5 times are the broker server's clock, so the UTC offset is measured from a fresh tick
  (rounded to 30 minutes) and bars are converted to UTC before the strategy sees them.

Orders: one `order_check` (validation, sends nothing), then one `order_send` with absolute SL/TP.
`order_send` is never repeated. No answer, a timeout or a lost connection is "unknown".
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from types import ModuleType
from typing import Any

import numpy as np

from ashtar_bot.broker_api import (
    BrokerError,
    OrderResult,
    Position,
    closed_only,
    dec,
    pick_gold_symbol,
    server_offset,
)
from ashtar_bot.live_signal import MIN_15M_BARS
from ashtar_bot.risk import InstrumentSpec
from ashtar_bot.tl_reader import Quote

MAGIC = 260_4271  # marks ASHTAR's orders in the terminal
COMMENT = "ashtar"
DEVIATION_POINTS = 30
_ACCEPTED = (10008, 10009, 10010)  # PLACED, DONE, DONE_PARTIAL
_UNKNOWN = (10012, 10031)  # TIMEOUT, CONNECTION: the order may or may not exist


def load_module() -> ModuleType:
    try:
        import MetaTrader5  # type: ignore[import-not-found]
    except ImportError as exc:  # not Windows, or the package is missing
        raise BrokerError("MetaTrader 5 support needs Windows and the MetaTrader5 package "
                          "(pip install MetaTrader5); run ASHTAR on the same PC or VPS as MT5") from exc
    return MetaTrader5


class MT5Broker:
    platform = "mt5"

    def __init__(self, mt5: Any, symbol: str, account_id: str, spec: InstrumentSpec) -> None:
        self.mt5, self.symbol, self.account_id, self.spec = mt5, symbol, account_id, spec
        self._offset: int | None = None

    # ---------------------------------------------------------------- reads
    def positions(self) -> list[Position]:
        rows = self.mt5.positions_get(symbol=self.symbol)
        if rows is None:
            raise BrokerError(f"MT5 positions unavailable: {self.mt5.last_error()}")
        return [
            Position(
                id=str(p.ticket), instrument_id=self.symbol, side="buy" if int(p.type) == 0 else "sell",
                qty=dec(p.volume), avg_price=dec(p.price_open),
                stop_loss_id=str(p.sl) if float(p.sl) > 0 else None,
                take_profit_id=str(p.tp) if float(p.tp) > 0 else None,
            )
            for p in rows
        ]

    def equity(self) -> Decimal:
        info = self.mt5.account_info()
        if info is None:
            raise BrokerError(f"MT5 account unavailable: {self.mt5.last_error()}")
        return dec(info.equity)

    def quote(self, now: datetime) -> Quote:
        tick = self.mt5.symbol_info_tick(self.symbol)
        if tick is None:
            raise BrokerError(f"no MT5 price for {self.symbol}: {self.mt5.last_error()}")
        server_ms = float(getattr(tick, "time_msc", 0) or tick.time * 1000)
        offset = server_offset(server_ms / 1000, now.timestamp())
        if offset is None:  # market closed or quiet: report the quote as old so nothing trades
            return Quote(float(tick.bid), float(tick.ask), now - timedelta(hours=1))
        self._offset = offset
        return Quote(float(tick.bid), float(tick.ask), datetime.fromtimestamp(server_ms / 1000 - offset, UTC))

    def closed_bars_15m(self, now: datetime, days: int) -> tuple[np.ndarray, np.ndarray]:
        if self._offset is None:
            self.quote(now)
        if self._offset is None:
            raise BrokerError("MT5 server time unknown (market closed?)")
        rates = self.mt5.copy_rates_from_pos(self.symbol, self.mt5.TIMEFRAME_M15, 0, days * 96)
        if rates is None or len(rates) < MIN_15M_BARS:
            raise BrokerError(f"MT5 gave {0 if rates is None else len(rates)} 15m bars; open a 15m chart of "
                              f"{self.symbol} and scroll back so the terminal downloads history")
        t = np.asarray(rates["time"], dtype=np.int64) - self._offset
        px = np.column_stack([rates["open"], rates["high"], rates["low"], rates["close"]]).astype(float)
        return closed_only(t, px, now)

    # ---------------------------------------------------------------- writes (never retried)
    def _filling(self) -> int:
        info = self.mt5.symbol_info(self.symbol)
        mode = int(getattr(info, "filling_mode", 0)) if info is not None else 0
        if mode & 1:
            return int(self.mt5.ORDER_FILLING_FOK)
        if mode & 2:
            return int(self.mt5.ORDER_FILLING_IOC)
        return int(self.mt5.ORDER_FILLING_RETURN)

    def place_market(self, side: str, lots: Decimal, stop_loss: Decimal, take_profit: Decimal) -> OrderResult:
        if side not in ("buy", "sell") or lots <= 0:
            return OrderResult("rejected", None, "bad side or size")
        if (side == "buy" and not stop_loss < take_profit) or (side == "sell" and not take_profit < stop_loss):
            return OrderResult("rejected", None, "stop and target are on the wrong sides")
        tick = self.mt5.symbol_info_tick(self.symbol)
        if tick is None:
            return OrderResult("rejected", None, "no price")
        mt5 = self.mt5
        request = {
            "action": mt5.TRADE_ACTION_DEAL, "symbol": self.symbol, "volume": float(lots),
            "type": mt5.ORDER_TYPE_BUY if side == "buy" else mt5.ORDER_TYPE_SELL,
            "price": float(tick.ask if side == "buy" else tick.bid),
            "sl": float(stop_loss), "tp": float(take_profit), "deviation": DEVIATION_POINTS,
            "magic": MAGIC, "comment": COMMENT, "type_time": mt5.ORDER_TIME_GTC, "type_filling": self._filling(),
        }
        check = mt5.order_check(request)
        if check is None or int(check.retcode) != 0:
            why = mt5.last_error() if check is None else f"{check.retcode} {getattr(check, 'comment', '')}"
            return OrderResult("rejected", None, f"order_check: {why}")
        result = mt5.order_send(request)  # sent once
        if result is None:
            return OrderResult("unknown", None, f"order_send gave no answer: {mt5.last_error()}")
        code = int(result.retcode)
        detail = f"retcode {code} {getattr(result, 'comment', '')}".strip()
        if code in _ACCEPTED:
            return OrderResult("accepted", str(getattr(result, "order", "") or getattr(result, "deal", "")), detail)
        if code in _UNKNOWN:
            return OrderResult("unknown", None, detail)
        return OrderResult("rejected", None, detail)

    def close_position(self, position_id: str) -> str:
        mt5 = self.mt5
        rows = mt5.positions_get(ticket=int(position_id))
        if rows is None:
            return "unknown"
        if not rows:
            return "not_found"
        p = rows[0]
        tick = mt5.symbol_info_tick(p.symbol)
        if tick is None:
            return "unknown"
        buy = int(p.type) == 0
        request = {
            "action": mt5.TRADE_ACTION_DEAL, "symbol": p.symbol, "volume": float(p.volume),
            "type": mt5.ORDER_TYPE_SELL if buy else mt5.ORDER_TYPE_BUY, "position": int(p.ticket),
            "price": float(tick.bid if buy else tick.ask), "deviation": DEVIATION_POINTS,
            "magic": MAGIC, "comment": COMMENT, "type_time": mt5.ORDER_TIME_GTC, "type_filling": self._filling(),
        }
        result = mt5.order_send(request)
        if result is None or int(result.retcode) in _UNKNOWN:
            return "unknown"
        return "close_requested" if int(result.retcode) in _ACCEPTED else "rejected"


def connect_mt5(*, live: bool, symbol: str = "", login: str = "", password: str = "", server: str = "",
                terminal_path: str = "", mt5: Any = None) -> MT5Broker:
    """Attach to the MT5 terminal (logging in if login details are given) and read the gold spec."""

    mt5 = mt5 or load_module()
    kwargs: dict[str, Any] = {"timeout": 60_000}
    if terminal_path:
        kwargs["path"] = terminal_path
    if login:
        if not login.isdigit():
            raise BrokerError("the MT5 login is the account number (digits only)")
        kwargs.update(login=int(login), password=password, server=server)
    if not mt5.initialize(**kwargs):
        raise BrokerError(f"could not start or log in to MetaTrader 5: {mt5.last_error()}")
    terminal = mt5.terminal_info()
    if terminal is None or not terminal.connected:
        raise BrokerError("MetaTrader 5 is not connected to the broker")
    if not terminal.trade_allowed:
        raise BrokerError('switch on "Algo Trading" in MetaTrader 5 (toolbar button) and start again')
    account = mt5.account_info()
    if account is None:
        raise BrokerError(f"no MT5 account: {mt5.last_error()}")
    is_real = int(account.trade_mode) == int(getattr(mt5, "ACCOUNT_TRADE_MODE_REAL", 2))
    if is_real != live:
        raise BrokerError(f"settings mode is {'live' if live else 'demo'} but this MT5 account is "
                          f"{'real' if is_real else 'demo'}")
    if not account.trade_expert:
        raise BrokerError("this MT5 account does not allow automated trading (ask the broker)")
    names = [s.name for s in (mt5.symbols_get() or [])]
    name = pick_gold_symbol(names, symbol)
    if not mt5.symbol_select(name, True):
        raise BrokerError(f"could not show {name} in Market Watch: {mt5.last_error()}")
    info = mt5.symbol_info(name)
    if info is None:
        raise BrokerError(f"no symbol details for {name}")
    if int(info.trade_mode) != int(getattr(mt5, "SYMBOL_TRADE_MODE_FULL", 4)):
        raise BrokerError(f"{name} is not fully open for trading at this broker")
    tick_cost = float(getattr(info, "trade_tick_value_loss", 0) or 0) or float(info.trade_tick_value)
    for field_name, value in (("contract size", info.trade_contract_size), ("tick size", info.trade_tick_size),
                              ("tick value", tick_cost), ("lot step", info.volume_step)):
        if not float(value) > 0:
            raise BrokerError(f"broker gave no {field_name} for {name}; refusing to guess")
    spec = InstrumentSpec(
        name=name, lot_size=dec(info.trade_contract_size), lot_step=dec(info.volume_step),
        min_lot=dec(info.volume_min), max_lot=dec(info.volume_max), tick_size=dec(info.trade_tick_size),
        tick_cost=dec(tick_cost), leverage=dec(account.leverage), quoting_currency=str(info.currency_profit),
        account_currency=str(account.currency), symbol_status="FULLY_OPEN", instrument_type="CFD",
        source="mt5_symbol_info", tradable_instrument_id=name, route_id=None,
    )
    return MT5Broker(mt5, name, str(account.login), spec)
