"""MetaTrader 4 / MetaTrader 5 through the AshtarBridge expert advisor (EA) and shared files.

Why: MT4 has no Python API, and MetaQuotes' MT5 Python package only runs on Windows. The EA
(`mql/AshtarBridge.mq4`, `mql/AshtarBridge.mq5`) runs inside the terminal on the gold chart and
talks to ASHTAR through the terminal's shared "Common\\Files\\AshtarBridge" folder. That works with
any MT4/MT5 broker (offshore ones included), on Windows, a Windows VPS, or a Mac running
MetaTrader's own Mac app (which keeps the same folder inside its Wine bottle).

Protocol (plain `key=value` text, one item per line):
- state.txt   EA -> ASHTAR, rewritten every ~0.5 s: account, quote, symbol spec, positions.
- cmd_<id>.txt ASHTAR -> EA: action=open|close|bars, with an `expires` UTC time. The EA deletes
  the command file BEFORE acting, so a command can run at most once, and ignores expired ones.
- resp_<id>.txt / bars_<id>.csv EA -> ASHTAR: the answer.

If no answer comes, ASHTAR deletes its own command file. If that delete succeeds the EA never
saw it ("rejected"); if the file is already gone the EA took it and the outcome is "unknown",
so the trader reconciles from positions. A command is never written twice.
"""

from __future__ import annotations

import glob
import os
import sys
import time
import uuid
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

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

FOLDER = "AshtarBridge"
STATE_MAX_AGE = 10.0  # seconds; older means the EA is not running
ANSWER_WAIT = 15.0
PROTOCOL = "1"


def default_common_dirs() -> list[Path]:
    """Where MetaTrader keeps Common\\Files on this computer (Windows, or the Mac apps' Wine bottles)."""

    out: list[Path] = []
    if sys.platform == "win32" and os.environ.get("APPDATA"):
        out.append(Path(os.environ["APPDATA"]) / "MetaQuotes" / "Terminal" / "Common" / "Files")
    home = Path.home() / "Library" / "Application Support"
    for app in ("net.metaquotes.wine.metatrader5", "net.metaquotes.wine.metatrader4"):
        pattern = str(home / app / "drive_c" / "users" / "*" / "AppData" / "Roaming" / "MetaQuotes" / "Terminal"
                      / "Common" / "Files")
        out.extend(Path(p) for p in sorted(glob.glob(pattern)))
    return out


def find_bridge(files_dir: str = "") -> Path:
    """The AshtarBridge folder with a fresh state.txt, from settings or the usual places."""

    candidates = [Path(files_dir)] if files_dir else default_common_dirs()
    fresh = []
    for base in candidates:
        state = base / FOLDER / "state.txt"
        if state.exists() and time.time() - state.stat().st_mtime <= STATE_MAX_AGE:
            fresh.append(base / FOLDER)
    if len(fresh) == 1:
        return fresh[0]
    if len(fresh) > 1:
        raise BrokerError("AshtarBridge is running in more than one terminal; set mt_files_dir in settings")
    raise BrokerError("AshtarBridge EA is not running: open MetaTrader, attach AshtarBridge to the gold chart "
                      "and allow algo/auto trading (see docs/METATRADER.md)")


def parse_kv(text: str) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for line in text.splitlines():
        key, sep, value = line.strip().partition("=")
        if sep:
            out.setdefault(key.strip(), []).append(value.strip())
    return out


class BridgeBroker:
    """`broker_api.Broker` over the AshtarBridge files. `platform` is "mt4" or "mt5"."""

    def __init__(self, folder: Path, platform: str, symbol: str, account_id: str, spec: InstrumentSpec,
                 sleep: Callable[[float], None] = time.sleep, wait: float = ANSWER_WAIT) -> None:
        self.folder, self.platform, self.symbol, self.account_id, self.spec = folder, platform, symbol, account_id, spec
        self.sleep, self.wait = sleep, wait
        self._offset: int | None = None

    # ---------------------------------------------------------------- state
    def state(self) -> dict[str, list[str]]:
        return read_state(self.folder)

    def positions(self) -> list[Position]:
        out = []
        for row in self.state().get("pos", []):
            ticket, kind, lots, price, sl, tp = row.split("|")[:6]
            out.append(Position(
                id=ticket, instrument_id=self.symbol, side="buy" if kind in ("0", "buy") else "sell",
                qty=dec(lots), avg_price=dec(price), stop_loss_id=sl if float(sl) > 0 else None,
                take_profit_id=tp if float(tp) > 0 else None,
            ))
        return out

    def equity(self) -> Decimal:
        return dec(_one(self.state(), "equity"))

    def quote(self, now: datetime) -> Quote:
        st = self.state()
        bid, ask, tick = float(_one(st, "bid")), float(_one(st, "ask")), float(_one(st, "tick_time"))
        offset = server_offset(tick, now.timestamp())
        if offset is None:
            return Quote(bid, ask, now - timedelta(hours=1))
        self._offset = offset
        return Quote(bid, ask, datetime.fromtimestamp(tick - offset, UTC))

    def closed_bars_15m(self, now: datetime, days: int) -> tuple[np.ndarray, np.ndarray]:
        if self._offset is None:
            self.quote(now)
        if self._offset is None:
            raise BrokerError("broker server time unknown (market closed?)")
        answer, cid = self._ask({"action": "bars", "count": str(days * 96)})
        if answer is None or _one(answer, "result") != "done":
            raise BrokerError(f"EA did not send bars: {answer}")
        path = self.folder / f"bars_{cid}.csv"
        try:
            rows = np.loadtxt(path, delimiter=",", ndmin=2)
        finally:
            path.unlink(missing_ok=True)
        if rows.shape[0] < MIN_15M_BARS:
            raise BrokerError(f"MetaTrader gave {rows.shape[0]} 15m bars; open a 15m gold chart and scroll back "
                              "so the terminal downloads history")
        t = rows[:, 0].astype(np.int64) - self._offset
        return closed_only(t, rows[:, 1:5], now)

    # ---------------------------------------------------------------- commands
    def place_market(self, side: str, lots: Decimal, stop_loss: Decimal, take_profit: Decimal) -> OrderResult:
        if side not in ("buy", "sell") or lots <= 0:
            return OrderResult("rejected", None, "bad side or size")
        if (side == "buy" and not stop_loss < take_profit) or (side == "sell" and not take_profit < stop_loss):
            return OrderResult("rejected", None, "stop and target are on the wrong sides")
        answer, cid = self._ask({"action": "open", "side": side, "lots": str(lots), "sl": str(stop_loss),
                                 "tp": str(take_profit)})
        if answer is None:
            return OrderResult(cid, None, "no answer from the EA")  # cid holds rejected/unknown here
        result = _one(answer, "result")
        detail = f"{_first(answer, 'error')} {_first(answer, 'detail')}".strip()
        if result == "accepted":
            return OrderResult("accepted", _first(answer, "ticket") or None, detail)
        if result in ("rejected", "expired"):
            return OrderResult("rejected", None, f"{result} {detail}".strip())
        return OrderResult("unknown", None, detail)

    def close_position(self, position_id: str) -> str:
        if not position_id.isdigit():
            return "rejected"
        answer, cid = self._ask({"action": "close", "ticket": position_id})
        if answer is None:
            return cid
        return {"accepted": "close_requested", "rejected": "rejected", "expired": "rejected"}.get(
            _one(answer, "result"), "unknown")

    def _ask(self, fields: dict[str, str]) -> tuple[dict[str, list[str]] | None, str]:
        """Write one command, wait for its answer. Returns (answer, id) or (None, rejected|unknown)."""

        cid = uuid.uuid4().hex[:16]
        expires = int(time.time() + self.wait - 2)
        body = "\n".join([f"id={cid}", f"expires={expires}", *(f"{k}={v}" for k, v in fields.items())]) + "\n"
        tmp = self.folder / f"tmp_{cid}.txt"
        cmd = self.folder / f"cmd_{cid}.txt"
        resp = self.folder / f"resp_{cid}.txt"
        tmp.write_text(body, encoding="ascii")
        tmp.replace(cmd)  # appears whole, once
        steps = max(1, int(self.wait / 0.25))
        for _ in range(steps):
            if resp.exists():
                text = _read(resp)
                if text is not None and "end=1" in text:
                    resp.unlink(missing_ok=True)
                    return parse_kv(text), cid
            self.sleep(0.25)
        try:
            cmd.unlink()
            return None, "rejected"  # the EA never took it, and now never will
        except FileNotFoundError:
            return None, "unknown"  # the EA took it but did not answer in time


def read_state(folder: Path) -> dict[str, list[str]]:
    path = folder / "state.txt"
    try:
        age = time.time() - path.stat().st_mtime
    except FileNotFoundError:
        raise BrokerError("AshtarBridge state file missing; is the EA attached?") from None
    if age > STATE_MAX_AGE:
        raise BrokerError(f"AshtarBridge has not updated for {age:.0f}s; is MetaTrader running?")
    text = _read(path)
    if text is None or "end=1" not in text:
        raise BrokerError("AshtarBridge state file incomplete")
    return parse_kv(text)


def _read(path: Path) -> str | None:
    for _ in range(4):  # the EA may be replacing the file this instant (Windows sharing)
        try:
            raw = path.read_bytes()
            for enc in ("utf-8", "utf-16"):
                try:
                    return raw.decode(enc).lstrip("﻿")
                except UnicodeDecodeError:
                    continue
            return None
        except (PermissionError, FileNotFoundError):
            time.sleep(0.05)
    return None


def _one(d: dict[str, list[str]], key: str) -> str:
    vals = d.get(key)
    if not vals:
        raise BrokerError(f"AshtarBridge sent no {key}")
    return vals[-1]


def _first(d: dict[str, list[str]], key: str) -> str:
    vals = d.get(key)
    return vals[0] if vals else ""


def connect_bridge(*, platform: str, live: bool, symbol: str = "", files_dir: str = "") -> BridgeBroker:
    folder = find_bridge(files_dir)
    st = read_state(folder)
    if _first(st, "protocol") != PROTOCOL:
        raise BrokerError("AshtarBridge EA version does not match this app; install the EA that came with it")
    seen = _one(st, "platform")
    if seen != platform:
        raise BrokerError(f"settings say {platform} but the running EA is in {seen}")
    if _one(st, "connected") != "1":
        raise BrokerError("MetaTrader is not connected to the broker")
    if _one(st, "trade_allowed") != "1":
        raise BrokerError('allow automated trading: turn on "AutoTrading"/"Algo Trading" and tick '
                          '"Allow live trading"/"Allow Algo Trading" in the EA settings')
    demo = _one(st, "demo") == "1"
    if demo == live:
        raise BrokerError(f"settings mode is {'live' if live else 'demo'} but this account is "
                          f"{'demo' if demo else 'real'}")
    name = _one(st, "symbol")
    pick_gold_symbol([name], symbol)  # the EA's chart must be gold (or the symbol named in settings)
    if _one(st, "trade_mode") != "full":
        raise BrokerError(f"{name} is not fully open for trading at this broker")
    vals = {k: float(_one(st, k)) for k in ("lot_size", "lot_step", "min_lot", "max_lot", "tick_size",
                                             "tick_value", "leverage")}
    for k in ("lot_size", "lot_step", "tick_size", "tick_value", "leverage"):
        if not vals[k] > 0:
            raise BrokerError(f"broker gave no {k} for {name}; refusing to guess")
    spec = InstrumentSpec(
        name=name, lot_size=dec(vals["lot_size"]), lot_step=dec(vals["lot_step"]), min_lot=dec(vals["min_lot"]),
        max_lot=dec(vals["max_lot"]), tick_size=dec(vals["tick_size"]), tick_cost=dec(vals["tick_value"]),
        leverage=dec(vals["leverage"]), quoting_currency=_first(st, "profit_currency") or "USD",
        account_currency=_one(st, "currency"), symbol_status="FULLY_OPEN", instrument_type="CFD",
        source=f"{platform}_bridge_symbol_info", tradable_instrument_id=name, route_id=None,
    )
    return BridgeBroker(folder, platform, name, _one(st, "account"), spec)


def terminal_data_dirs() -> list[Path]:
    """MetaTrader terminal data folders (each holds MQL4/ or MQL5/) on Windows or in the Mac apps."""

    roots: list[Path] = []
    if sys.platform == "win32" and os.environ.get("APPDATA"):
        roots.append(Path(os.environ["APPDATA"]) / "MetaQuotes" / "Terminal")
    home = Path.home() / "Library" / "Application Support"
    for app in ("net.metaquotes.wine.metatrader5", "net.metaquotes.wine.metatrader4"):
        roots.extend(Path(p) for p in glob.glob(str(home / app / "drive_c" / "users" / "*" / "AppData" / "Roaming"
                                                       / "MetaQuotes" / "Terminal")))
        roots.extend(Path(p) for p in glob.glob(str(home / app / "drive_c" / "Program Files" / "*")))
    out = []
    for root in roots:
        for d in [root, *root.glob("*")] if root.exists() else []:
            if (d / "MQL4").is_dir() or (d / "MQL5").is_dir():
                out.append(d)
    return out


def install_ea(targets: list[Path] | None = None) -> list[Path]:
    """Copy AshtarBridge.mq4/.mq5 into each terminal's Experts folder. The terminal compiles it on start."""

    from importlib.resources import files

    src = files("ashtar_bot") / "resources" / "mql"
    done = []
    for d in targets if targets is not None else terminal_data_dirs():
        for lang, ext in (("MQL4", "mq4"), ("MQL5", "mq5")):
            experts = d / lang / "Experts"
            if (d / lang).is_dir():
                experts.mkdir(parents=True, exist_ok=True)
                dest = experts / f"AshtarBridge.{ext}"
                dest.write_bytes((src / f"AshtarBridge.{ext}").read_bytes())
                done.append(dest)
    return done
