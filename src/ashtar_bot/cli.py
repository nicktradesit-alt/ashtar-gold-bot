"""Local commands. ``accounts``, ``preflight --live``, ``shadow`` and ``chart`` contact a broker.

``trade`` places real orders (demo or live, from the settings file); every other command is
GET-only aside from sign-in.
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import TextIO

from ashtar_bot.broker import EndpointRejected, demo_rest_base, redact
from ashtar_bot.chart_server import serve
from ashtar_bot.models import Candle, FillModel, ModificationFlags, StrategyParams
from ashtar_bot.preflight import live_preflight, preflight
from ashtar_bot.report import build_report
from ashtar_bot.research_report import build_research_report
from ashtar_bot.session import PaperBook
from ashtar_bot.shadow import run_shadow
from ashtar_bot.simulate import prepare
from ashtar_bot.synthetic import SYNTHETIC_BARS, synthetic_candles
from ashtar_bot.tl_client import AuthLost, Credentials, ReadClient, Transport, UpstreamError
from ashtar_bot.tl_feed import LiveFeed
from ashtar_bot.tl_reader import DataRefused, read_account
from ashtar_bot.trade_cli import add_commands
from ashtar_bot.trade_cli import run as run_trade_command


def main(
    argv: Sequence[str] | None = None,
    stdin: TextIO | None = None,
    stdout: TextIO | None = None,
    transport: Transport | None = None,
) -> int:
    parser = argparse.ArgumentParser(prog="ashtar", description="Gold M5 research commands")
    sub = parser.add_subparsers(dest="command", required=True)
    simulate = sub.add_parser("simulate")
    simulate.add_argument("--stdin-json", action="store_true")
    validate = sub.add_parser("validate-url")
    validate.add_argument("url")
    session = sub.add_parser("paper-session")
    session.add_argument("--stdin-json", action="store_true")
    check = sub.add_parser("preflight")
    check.add_argument("--stdin-json", action="store_true")
    check.add_argument("--live", action="store_true", help="sign in read-only and check the real account")
    check.add_argument("--url", default="https://demo.tradelocker.com")
    check.add_argument("--account-id", default=None)
    check.add_argument("--market", default="gold", choices=["gold", "nasdaq"])
    check.add_argument("--symbol", "--gold-name", dest="symbol_name", default=None, help="exact symbol name")
    check.add_argument("--record", default=None, help="folder to save redacted broker responses for offline tests")
    sub.add_parser("install-ea", help="copy the AshtarBridge EA into MetaTrader 4/5 (for MT4, and MT5 on a Mac)")
    shadow = sub.add_parser("shadow", help="log what the rule would do on live quotes")
    shadow.add_argument("--url", default="https://demo.tradelocker.com")
    shadow.add_argument("--account-id", default=None)
    shadow.add_argument("--market", default="gold", choices=["gold", "nasdaq"])
    shadow.add_argument("--symbol", "--gold-name", dest="symbol_name", default=None)
    shadow.add_argument("--entry-timeframe", default="15m", choices=["5m", "15m"])
    shadow.add_argument("--minutes", type=float, default=None, help="stop after N minutes (default: Ctrl-C)")
    shadow.add_argument("--log", default=None, help="JSONL log path (default: data/runtime/shadow-<date>.jsonl)")
    accounts = sub.add_parser("accounts", help="read-only sign-in with TL_EMAIL, TL_PASSWORD, TL_SERVER")
    accounts.add_argument("--url", default="https://demo.tradelocker.com")
    chart = sub.add_parser("chart", help="read-only live XAUUSD chart from TradeLocker demo data")
    chart.add_argument("--url", default="https://demo.tradelocker.com")
    chart.add_argument("--account-id", default="1937926")
    chart.add_argument(
        "--symbol", dest="symbol_name", default=None,
        help="exact symbol name if more than one gold CFD exists",
    )
    chart.add_argument("--timeframe", default="15m", choices=["5m", "15m", "1H", "4H"])
    chart.add_argument("--host", default="127.0.0.1")
    chart.add_argument("--port", type=int, default=8765)
    chart.add_argument("--once", action="store_true", help="print one JSON snapshot and exit (no web server)")
    add_commands(sub)
    args = parser.parse_args(list(argv) if argv is not None else None)
    out = stdout or sys.stdout
    incoming = stdin or sys.stdin
    try:
        if args.command == "validate-url":
            base = demo_rest_base(args.url)
            json.dump({"accepted": True, "rest_base": base, "contacted": False}, out)
            out.write("\n")
            return 0
        if args.command in ("settings", "trade", "kill", "resume", "status"):
            return run_trade_command(args, out, transport)
        if args.command == "install-ea":
            from ashtar_bot.mt_bridge import install_ea

            copied = install_ea()
            for path in copied:
                out.write(f"copied {path}\n")
            out.write("Restart MetaTrader, then attach AshtarBridge to the gold chart.\n" if copied else
                      "No MetaTrader installation found. Copy the files from ashtar_bot/resources/mql by hand "
                      "(see docs/METATRADER.md).\n")
            return 0
        if args.command == "accounts":
            return _accounts(args.url, out, transport)
        if args.command == "shadow":
            return _shadow(args, out, transport)
        if args.command == "chart":
            return _chart(args, out, transport)
        if args.command == "preflight" and args.live:
            return _live_preflight(args, out, transport)
        payload = _read_payload(incoming) if args.stdin_json else {}
        if args.command == "preflight":
            raw_fixture = payload.get("fixture")
            fixture = raw_fixture if isinstance(raw_fixture, dict) else None
            report = preflight(fixture)
        elif args.command == "simulate":
            report = _simulate_payload(payload)
        else:
            report = _session_payload(payload)
    except (ValueError, EndpointRejected, json.JSONDecodeError) as exc:
        json.dump({"ok": False, "error": str(exc)}, out)
        out.write("\n")
        return 2
    json.dump(report, out)
    out.write("\n")
    return 0


def _accounts(url: str, out: TextIO, transport: Transport | None) -> int:
    demo_rest_base(url)
    contacted = False
    try:
        client = ReadClient(url, Credentials.from_env(), transport=transport)
        contacted = True
        client.login()
        payload = client.get("/auth/jwt/all-accounts")
    except (AuthLost, UpstreamError) as exc:
        json.dump({"ok": False, "contacted": contacted, "orders_sent": False, "error": str(exc)}, out)
        out.write("\n")
        return 1
    rows = payload.get("accounts") if isinstance(payload, dict) else None
    if not isinstance(rows, list):
        json.dump({"ok": False, "contacted": True, "orders_sent": False, "error": "accounts list unreadable"}, out)
        out.write("\n")
        return 1
    keep = ("id", "name", "currency", "status", "accNum")
    listed = [{key: row.get(key) for key in keep} for row in rows if isinstance(row, dict)]
    report = {"ok": True, "contacted": True, "orders_sent": False, "rest_base": client.base_url, "accounts": listed}
    json.dump(report, out)
    out.write("\n")
    return 0


def _live_preflight(args: argparse.Namespace, out: TextIO, transport: Transport | None) -> int:
    demo_rest_base(args.url)
    contacted = False
    try:
        client = ReadClient(args.url, Credentials.from_env(), transport=transport)
        contacted = True
        client.login()
        read = read_account(
            client, account_id=args.account_id, symbol_name=args.symbol_name, market=args.market
        )
    except (AuthLost, UpstreamError) as exc:
        json.dump({"ok": False, "contacted": contacted, "orders_sent": False, "error": str(exc)}, out)
        out.write("\n")
        return 1
    report = live_preflight(read, client.base_url)
    report["orders_sent"] = False
    if args.record:
        folder = Path(args.record)
        folder.mkdir(parents=True, exist_ok=True)
        for name, payload in read.raw.items():
            (folder / f"{name}.json").write_text(json.dumps(redact(payload), indent=1))
        report["recorded_to"] = str(folder)
    json.dump(report, out)
    out.write("\n")
    return 0 if report["checks_passing_except_contact"] else 1


def _shadow(args: argparse.Namespace, out: TextIO, transport: Transport | None) -> int:
    demo_rest_base(args.url)
    try:
        client = ReadClient(args.url, Credentials.from_env(), transport=transport)
        client.login()
        read = read_account(
            client, account_id=args.account_id, symbol_name=args.symbol_name, market=args.market
        )
    except (AuthLost, UpstreamError) as exc:
        json.dump({"ok": False, "orders_sent": False, "error": str(exc)}, out)
        out.write("\n")
        return 1
    log_path = args.log or f"data/runtime/shadow-{args.market}-{datetime.now(UTC):%Y%m%d}.jsonl"

    def echo(line: str) -> None:
        print(line, file=sys.stderr, flush=True)

    summary = run_shadow(
        client, read, log_path=log_path, entry_timeframe=args.entry_timeframe, max_minutes=args.minutes, echo=echo
    )
    json.dump(summary, out)
    out.write("\n")
    return 0 if summary.get("ok") else 1


def _chart(args: argparse.Namespace, out: TextIO, transport: Transport | None) -> int:
    demo_rest_base(args.url)
    try:
        client = ReadClient(args.url, Credentials.from_env(), transport=transport)
        client.login()
        feed = LiveFeed.connect(
            client,
            account_id=args.account_id,
            symbol_name=args.symbol_name,
            chart_timeframe=args.timeframe,
        )
    except (AuthLost, UpstreamError, DataRefused) as exc:
        json.dump({"ok": False, "orders_sent": False, "error": str(exc)}, out)
        out.write("\n")
        return 1
    if args.once:
        json.dump(feed.snapshot(), out)
        out.write("\n")
        return 0 if feed.health().ok else 1
    message = None

    def ready(host: str, port: int) -> None:
        nonlocal message
        message = f"http://{host}:{port}"
        print(f"Read-only chart at {message}  (Ctrl-C to stop; no orders are sent)", file=sys.stderr, flush=True)

    server, service = serve(feed, host=args.host, port=args.port, ready=ready)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        service.stop()
        server.shutdown()
        server.server_close()
    json.dump({"ok": True, "orders_sent": False, "stopped": True, "url": message}, out)
    out.write("\n")
    return 0


def _read_payload(stdin: TextIO) -> dict[str, object]:
    raw = stdin.read()
    if not raw.strip():
        return {}
    parsed = json.loads(raw)
    if not isinstance(parsed, dict):
        raise ValueError("request must be a JSON object")
    return parsed


def _params(payload: dict[str, object]) -> StrategyParams:
    raw = payload.get("params") or {}
    if not isinstance(raw, dict):
        raise ValueError("params must be an object")
    return StrategyParams(
        h=float(raw.get("h", 11)),
        mult=float(raw.get("mult", 1)),
        buffer_points=float(raw.get("buffer_points", 2)),
        stop_loss_pct=float(raw.get("stop_loss_pct", 5)),
        qty_percent=float(raw.get("qty_percent", 100)),
        initial_capital=float(raw.get("initial_capital", 50_000)),
    )


def _fill(payload: dict[str, object]) -> FillModel:
    raw = payload.get("fill") or {}
    if not isinstance(raw, dict):
        raise ValueError("fill must be an object")
    return FillModel(
        spread_price=float(raw.get("spread_price", 0)),
        slippage_price=float(raw.get("slippage_price", 0)),
        commission_per_side_per_unit=float(raw.get("commission_per_side_per_unit", 0)),
    )


def _flags(payload: dict[str, object]) -> ModificationFlags:
    raw = payload.get("modifications") or {}
    if not isinstance(raw, dict):
        raise ValueError("modifications must be an object")
    return ModificationFlags(
        enabled=bool(raw.get("enabled", False)),
        ema170_side=bool(raw.get("ema170_side", False)),
        hypertrend_alignment=bool(raw.get("hypertrend_alignment", False)),
    )


def _candles_from_payload(payload: dict[str, object]) -> tuple[list[Candle], str, str]:
    origin = str(payload.get("origin") or "synthetic")
    if origin == "gatesfx" or "gatesfx" in origin.lower():
        raise ValueError("this build does not accept a GatesFX data origin")
    if origin == "synthetic" and payload.get("candles") in (None, []):
        bars_raw = payload.get("bars")
        bars = SYNTHETIC_BARS if not isinstance(bars_raw, int) else bars_raw
        entry = str(payload.get("entry_timeframe") or "15m")
        if entry == "1m":
            return (
                synthetic_candles(min(bars, 1500), minutes=1),
                "synthetic",
                "SYNTHETIC fictional 1-minute path. Not GatesFX, not a market quote, not Dukascopy.",
            )
        if entry == "1h":
            return (
                synthetic_candles(min(max(bars, 1200), 1500), minutes=60),
                "synthetic",
                "SYNTHETIC fictional 1-hour path. Not GatesFX, not a market quote, not Dukascopy.",
            )
        return (
            synthetic_candles(bars),
            "synthetic",
            "SYNTHETIC fictional M5 path. Not GatesFX, not a market quote, not current.",
        )
    if origin != "user_csv":
        raise ValueError("origin must be synthetic or user_csv")
    rows = payload.get("candles")
    if not isinstance(rows, list) or not rows:
        raise ValueError("user_csv requires candles")
    if len(rows) > 5000:
        raise ValueError("candle import is capped at 5000 bars")
    candles: list[Candle] = []
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("candle row must be an object")
        stamp = datetime.fromisoformat(str(row["time"]))
        if stamp.tzinfo is None:
            stamp = stamp.replace(tzinfo=UTC)
        candles.append(
            Candle(
                open_time=stamp.astimezone(UTC),
                open=float(row["open"]),
                high=float(row["high"]),
                low=float(row["low"]),
                close=float(row["close"]),
                complete=True,
            )
        )
    return (
        candles,
        "user_csv",
        "USER CSV. Not verified as GatesFX, not verified as current market data.",
    )


def _simulate_payload(payload: dict[str, object]) -> dict[str, object]:
    candles, origin, label = _candles_from_payload(payload)
    if payload.get("view") == "pine_reference":
        entries_allowed = bool(payload.get("entries_allowed", True))
        report = build_report(
            candles,
            origin=origin,
            label=label,
            params=_params(payload),
            fill=_fill(payload),
            modifications=_flags(payload),
            entries_allowed=entries_allowed,
        )
        report["inactive_reference_requested"] = True
        return report
    raw = payload.get("params") if isinstance(payload.get("params"), dict) else {}
    h = float(raw.get("h", 8)) if isinstance(raw, dict) else 8.0
    mult = float(raw.get("mult", 3)) if isinstance(raw, dict) else 3.0
    entry_timeframe = str(payload.get("entry_timeframe") or "15m")
    return build_research_report(
        candles, origin=origin, label=label, h=h, mult=mult, entry_timeframe=entry_timeframe
    )


def _session_payload(payload: dict[str, object]) -> dict[str, object]:
    candles, origin, label = _candles_from_payload(payload)
    params = _params(payload)
    fill = _fill(payload)
    prepared = prepare(candles, params, _flags(payload))
    connection = str(payload.get("connection") or "offline")
    kill_switch = bool(payload.get("kill_switch", True))
    path = Path(tempfile.mkdtemp(prefix="ashtar-session-")) / "state.sqlite"
    book = PaperBook(path, params, fill)
    results: list[dict[str, object]] = []
    try:
        for index, candle in enumerate(prepared.candles):
            now = candle.close_time + timedelta(seconds=1)
            outcome = book.on_candle(
                candle,
                now=now,
                connection=connection,
                kill_switch=kill_switch,
                upper=float(prepared.upper[index]),
                lower=float(prepared.lower[index]),
                buy=bool(prepared.buy[index]),
                sell=bool(prepared.sell[index]),
            )
            results.append(
                {
                    "time": candle.open_time.isoformat(),
                    "status": outcome["status"],
                    "reason": outcome["reason"],
                }
            )
        state = book.load_state()
    finally:
        book.close()
    blocked = sum(1 for event in state.events if event.get("type") == "entry_blocked")
    return {
        "ok": True,
        "origin": origin,
        "label": label,
        "connection": connection,
        "kill_switch": kill_switch,
        "orders_disarmed": True,
        "bars": len(results),
        "applied": sum(1 for item in results if item["status"] == "applied"),
        "entry_gates": blocked,
        "halted": state.halted,
        "event_count": len(state.events),
        "last_bar_index": state.last_bar_index,
        "checkpoint": str(path),
    }


if __name__ == "__main__":
    raise SystemExit(main())
