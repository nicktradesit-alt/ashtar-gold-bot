"""Commands for live trading: settings, trade, kill, resume, status."""

from __future__ import annotations

import argparse
import json
import logging
import os
import sys
from dataclasses import asdict
from datetime import UTC, datetime
from decimal import Decimal
from typing import TextIO

from ashtar_bot import settings as cfg
from ashtar_bot.broker_api import BrokerError
from ashtar_bot.live_trader import KILL_PATH, STATE_PATH, LiveState, Trader
from ashtar_bot.tl_client import AuthLost, Credentials, Transport, UpstreamError
from ashtar_bot.tl_reader import DataRefused, find_instrument, parse_config, parse_market_spec, parse_quote
from ashtar_bot.tl_trade import TradeClient, TradeLockerBroker

LIVE_PHRASE = "I ACCEPT REAL MONEY RISK"


def add_commands(sub: argparse._SubParsersAction) -> None:
    s = sub.add_parser("settings", help="show or change risk and profit settings")
    s.add_argument("--set", nargs=2, action="append", metavar=("NAME", "VALUE"), default=[],
                   help="e.g. --set risk_per_trade_pct 2  --set mode live")
    s.add_argument("--reset", action="store_true", help="go back to the tested defaults")
    t = sub.add_parser("trade", help="trade automatically on the account in settings (demo or live)")
    t.add_argument("--accept-live-risk", default="", help=f'for live mode, type exactly: "{LIVE_PHRASE}"')
    t.add_argument("--interval", type=float, default=2.0)
    sub.add_parser("kill", help="stop trading and close the bot's positions (the running bot obeys within seconds)")
    sub.add_parser("resume", help="clear a halt (after max drawdown, kill switch or an unconfirmed order)")
    sub.add_parser("status", help="show the saved trading state")


def run(args: argparse.Namespace, out: TextIO, transport: Transport | None = None) -> int:
    if args.command == "settings":
        return _settings(args, out)
    if args.command == "kill":
        KILL_PATH.parent.mkdir(parents=True, exist_ok=True)
        KILL_PATH.write_text(datetime.now(UTC).isoformat())
        out.write("Kill switch ON. The running bot will close its positions and stop opening trades.\n"
                  "Run `ashtar resume` to allow trading again.\n")
        return 0
    if args.command == "resume":
        state = LiveState.load()
        if state.pending:
            out.write("An order was sent but never confirmed. Check your positions at the broker first.\n"
                      "Resuming clears the pending order record.\n")
        state.halted, state.pending, state.day_blocked = "", {}, ""
        state.save()
        KILL_PATH.unlink(missing_ok=True)
        out.write("Halt cleared. The next `ashtar trade` run may open trades.\n")
        return 0
    if args.command == "status":
        state = LiveState.load()
        json.dump({"state": asdict(state), "kill_switch": KILL_PATH.exists(), "state_file": str(STATE_PATH)},
                  out, indent=1)
        out.write("\n")
        return 0
    return _trade(args, out, transport)


def _settings(args: argparse.Namespace, out: TextIO) -> int:
    try:
        current = cfg.TradingSettings() if args.reset else cfg.load()
        if args.set:
            current = cfg.update(current, dict(args.set))
        if args.set or args.reset:
            cfg.save(current)
    except cfg.SettingsError as exc:
        out.write(f"Not saved: {exc}\n")
        return 2
    out.write(json.dumps(asdict(current), indent=1) + "\n")
    tested = {k: v[0] for k, v in cfg.BOUNDS.items()}
    out.write(f"Tested values: {json.dumps(tested)}\n")
    for w in current.warnings():
        out.write(w + "\n")
    return 0


def _trade(args: argparse.Namespace, out: TextIO, transport: Transport | None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", stream=sys.stderr)
    try:
        settings = cfg.load()
    except cfg.SettingsError as exc:
        out.write(f"Settings problem: {exc}\n")
        return 2
    live = settings.mode == "live"
    if live and args.accept_live_risk != LIVE_PHRASE:
        out.write(f'Live mode trades real money. Re-run with --accept-live-risk "{LIVE_PHRASE}"\n')
        return 2
    for w in settings.warnings():
        out.write(w + "\n")
    try:
        trader = connect(settings, transport)
    except (AuthLost, UpstreamError, DataRefused, ValueError, BrokerError) as exc:
        out.write(f"Could not start trading: {exc}\n")
        return 2
    out.write(f"Trading {trader.broker.symbol} on {trader.broker.platform} account {trader.account_id} "
              f"({settings.mode}). "
              "Ctrl+C stops the program; open trades keep their stop and target at the broker.\n")
    try:
        trader.run(interval=args.interval)
    except KeyboardInterrupt:
        out.write("Stopped. Open positions still have their stop loss and take profit at the broker.\n")
    except AuthLost as exc:
        out.write(f"Signed out by the broker ({exc}). Open positions keep their stop and target. "
                  "Restart to continue.\n")
        return 1
    return 0


def connect(settings: cfg.TradingSettings, transport: Transport | None = None,
            credentials: Credentials | None = None, mt5_module: object = None) -> Trader:
    """Build the trader for the platform in settings (TradeLocker, MetaTrader 5 or MetaTrader 4)."""

    live = settings.mode == "live"
    state = LiveState.load()
    if settings.platform == "mt4":
        from ashtar_bot.mt_bridge import connect_bridge

        broker = connect_bridge(platform="mt4", live=live, symbol=settings.symbol, files_dir=settings.mt_files_dir)
        return Trader(broker=broker, settings=settings, state=state)
    if settings.platform == "mt5":
        return Trader(broker=_connect_mt5(settings, credentials, mt5_module), settings=settings, state=state)
    return _connect_tradelocker(settings, transport, credentials)


def _connect_mt5(settings: cfg.TradingSettings, credentials: Credentials | None, mt5_module: object):  # type: ignore[no-untyped-def]
    from ashtar_bot import mt5_broker
    from ashtar_bot.mt_bridge import connect_bridge

    live = settings.mode == "live"
    use_python = settings.mt5_connection == "python" or (
        settings.mt5_connection == "auto" and (mt5_module is not None or sys.platform == "win32"))
    if use_python:
        try:
            module = mt5_module or mt5_broker.load_module()
        except BrokerError:
            if settings.mt5_connection == "python":
                raise
            module = None
        if module is not None:
            password = credentials.password if credentials else os.environ.get("MT5_PASSWORD", "")
            return mt5_broker.connect_mt5(live=live, symbol=settings.symbol, login=settings.mt5_login,
                                          password=password, server=settings.mt5_server,
                                          terminal_path=settings.mt5_terminal_path, mt5=module)
    return connect_bridge(platform="mt5", live=live, symbol=settings.symbol, files_dir=settings.mt_files_dir)


def _connect_tradelocker(settings: cfg.TradingSettings, transport: Transport | None,
                         credentials: Credentials | None) -> Trader:
    live = settings.mode == "live"
    creds = credentials or Credentials.from_env()
    client = TradeClient("https://demo.tradelocker.com", creds, transport=transport, live=live)
    client.login()
    listed = client.get("/auth/jwt/all-accounts")
    rows = [r for r in listed.get("accounts", []) if isinstance(r, dict)] if isinstance(listed, dict) else []
    account_id = settings.account_id or (str(rows[0].get("id")) if len(rows) == 1 else "")
    match = [r for r in rows if str(r.get("id")) == account_id]
    if len(match) != 1:
        raise ValueError("choose the account: ashtar settings --set account_id <id> (see `ashtar accounts`)")
    client.select_account(str(match[0]["accNum"]))
    accounts = client.get("/trade/accounts")
    row = next((r for r in accounts.get("d", []) if str(r.get("id")) == account_id), None) \
        if isinstance(accounts, dict) else None
    if not isinstance(row, dict) or row.get("status") != "ACTIVE":
        raise ValueError("account is not ACTIVE")
    if (row.get("type") == "demo") != (not live):
        raise ValueError(f"settings mode is {settings.mode} but the account type is {row.get('type')}")
    currency = row.get("currency")
    if not isinstance(currency, str):
        raise ValueError("account currency unknown")
    config = parse_config(client.get("/trade/config"))
    instruments = client.get(f"/trade/accounts/{account_id}/instruments")
    gold = find_instrument(instruments, "gold", settings.symbol or None)
    ids = {"tradableInstrumentId": gold.tradable_instrument_id, "routeId": gold.info_route_id}
    quote = parse_quote(client.get("/trade/quotes", ids), datetime.now(UTC))
    details = client.get(f"/trade/instruments/{gold.tradable_instrument_id}", {"routeId": gold.info_route_id})
    spec = parse_market_spec(details, gold, price=Decimal(str(quote.ask)), account_currency=currency,
                             source="tradelocker_instrument_details")
    broker = TradeLockerBroker(client, account_id, gold, spec, config.columns)
    return Trader(broker=broker, settings=settings, state=LiveState.load())
