"""MetaTrader 5 (official package, faked) and the AshtarBridge EA protocol (EA faked) end to end."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from ashtar_bot import live_trader
from ashtar_bot import settings as cfg
from ashtar_bot.broker_api import BrokerError, pick_gold_symbol, server_offset
from ashtar_bot.live_signal import Signal
from ashtar_bot.live_trader import Journal, LiveState, Trader
from ashtar_bot.mt5_broker import MAGIC, connect_mt5
from ashtar_bot.mt_bridge import BridgeBroker, connect_bridge, parse_kv

NOW = datetime(2026, 12, 7, 15, 3, tzinfo=UTC)
OFFSET = 2 * 3600  # broker server clock = UTC+2, common for offshore MT brokers


# ---------------------------------------------------------------- shared helpers
def test_gold_symbol_names_from_offshore_brokers() -> None:
    assert pick_gold_symbol(["EURUSD", "XAUUSD.m", "XAGUSD.m"]) == "XAUUSD.m"
    assert pick_gold_symbol(["XAUUSDm", "EURUSDm"]) == "XAUUSDm"
    assert pick_gold_symbol(["GOLD", "SILVER"]) == "GOLD"
    assert pick_gold_symbol(["XAUUSD", "XAUUSD.pro"]) == "XAUUSD"
    assert pick_gold_symbol(["XAUUSD+", "XAUEUR+"]) == "XAUUSD+"
    with pytest.raises(BrokerError, match="several"):
        pick_gold_symbol(["XAUUSD.a", "XAUUSD.b"])
    with pytest.raises(BrokerError, match="no gold"):
        pick_gold_symbol(["EURUSD", "XAGUSD"])
    with pytest.raises(BrokerError, match="not found"):
        pick_gold_symbol(["XAUUSD"], "GOLD.x")
    assert pick_gold_symbol(["XAUUSD.a", "XAUUSD.b"], "XAUUSD.b") == "XAUUSD.b"


def test_server_offset_is_only_trusted_on_a_fresh_tick() -> None:
    now = NOW.timestamp()
    assert server_offset(now + OFFSET + 3, now) == OFFSET
    assert server_offset(now - 5 * 3600 - 1, now) == -5 * 3600
    assert server_offset(now + OFFSET - 600, now) is None  # tick 10 minutes old
    assert server_offset(now - 2 * 86400, now) is None  # weekend


# ---------------------------------------------------------------- fake MetaTrader5 package
class FakeMT5:
    TIMEFRAME_M15 = 15
    TRADE_ACTION_DEAL = 1
    ORDER_TYPE_BUY, ORDER_TYPE_SELL = 0, 1
    ORDER_TIME_GTC = 0
    ORDER_FILLING_FOK, ORDER_FILLING_IOC, ORDER_FILLING_RETURN = 0, 1, 2
    ACCOUNT_TRADE_MODE_DEMO, ACCOUNT_TRADE_MODE_REAL = 0, 2
    SYMBOL_TRADE_MODE_FULL = 4

    def __init__(self) -> None:
        self.real = False
        self.algo = True
        self.sent: list[dict] = []
        self.checked: list[dict] = []
        self.pos: list[SimpleNamespace] = []
        self.send_answer: str = "done"  # done | none | reject
        self.protect = True
        self.equity = 2000.0
        self.next = 500

    def initialize(self, **kw: object) -> bool:
        self.init_kw = kw
        return True

    def last_error(self) -> tuple[int, str]:
        return (1, "fake")

    def terminal_info(self) -> SimpleNamespace:
        return SimpleNamespace(connected=True, trade_allowed=self.algo)

    def account_info(self) -> SimpleNamespace:
        return SimpleNamespace(login=777, trade_mode=2 if self.real else 0, trade_expert=True, leverage=500,
                               currency="USD", equity=self.equity)

    def symbols_get(self) -> list[SimpleNamespace]:
        return [SimpleNamespace(name=n) for n in ("EURUSD.m", "XAUUSD.m", "XAGUSD.m")]

    def symbol_select(self, name: str, on: bool) -> bool:
        return True

    def symbol_info(self, name: str) -> SimpleNamespace:
        return SimpleNamespace(trade_contract_size=100.0, volume_step=0.01, volume_min=0.01, volume_max=50.0,
                               trade_tick_size=0.01, trade_tick_value=1.0, trade_tick_value_loss=1.0,
                               currency_profit="USD", trade_mode=4, filling_mode=2)

    def symbol_info_tick(self, name: str) -> SimpleNamespace:
        t = NOW.timestamp() + OFFSET
        return SimpleNamespace(bid=3999.7, ask=4000.0, time=int(t), time_msc=int(t * 1000))

    def copy_rates_from_pos(self, name: str, tf: int, start: int, count: int) -> np.ndarray:
        n = 700
        server_open = (int(NOW.timestamp()) // 900 * 900) + OFFSET  # includes the forming bar
        times = server_open - 900 * np.arange(n)[::-1]
        rates = np.zeros(n, dtype=[("time", "i8"), ("open", "f8"), ("high", "f8"), ("low", "f8"), ("close", "f8")])
        rates["time"] = times
        rates["open"] = rates["high"] = rates["low"] = rates["close"] = 4000.0
        return rates

    def positions_get(self, symbol: str | None = None, ticket: int | None = None) -> list[SimpleNamespace]:
        if ticket is not None:
            return [p for p in self.pos if p.ticket == ticket]
        return list(self.pos)

    def order_check(self, req: dict) -> SimpleNamespace:
        self.checked.append(req)
        return SimpleNamespace(retcode=0, comment="ok")

    def order_send(self, req: dict) -> SimpleNamespace | None:
        self.sent.append(req)
        if "position" in req:
            self.pos = [p for p in self.pos if p.ticket != req["position"]]
            return SimpleNamespace(retcode=10009, order=1, comment="closed")
        if self.send_answer == "none":
            return None
        if self.send_answer == "reject":
            return SimpleNamespace(retcode=10019, order=0, comment="no money")
        self.next += 1
        self.pos.append(SimpleNamespace(ticket=self.next, symbol=req["symbol"], type=req["type"],
                                        volume=req["volume"], price_open=req["price"],
                                        sl=req["sl"] if self.protect else 0.0, tp=req["tp"] if self.protect else 0.0))
        return SimpleNamespace(retcode=10009, order=self.next, comment="done")


@pytest.fixture
def signal(monkeypatch: pytest.MonkeyPatch) -> Signal:
    sig = Signal("buy", 4000.0, 20.0, 20.0, False, NOW.replace(minute=0))
    monkeypatch.setattr(live_trader, "decide_15m", lambda *a, **k: sig)
    return sig


def trader_for(broker: object, tmp_path: Path) -> Trader:
    return Trader(broker=broker, settings=cfg.TradingSettings(), state=LiveState(),  # type: ignore[arg-type]
                  journal=Journal(tmp_path), clock=lambda: NOW, sleep=lambda _s: None,
                  state_path=tmp_path / "state.json", kill_path=tmp_path / "KILL")


def test_mt5_spec_comes_from_the_terminal_and_modes_must_match() -> None:
    fake = FakeMT5()
    b = connect_mt5(live=False, login="12345", password="pw", server="Broker-Demo", mt5=fake)
    assert b.symbol == "XAUUSD.m" and b.account_id == "777"
    assert b.spec.lot_size == Decimal("100") and b.spec.tick_cost == Decimal("1") and b.spec.lot_step == Decimal("0.01")
    assert fake.init_kw["login"] == 12345 and fake.init_kw["server"] == "Broker-Demo"
    with pytest.raises(BrokerError, match="mode is live"):
        connect_mt5(live=True, mt5=fake)
    fake.algo = False
    with pytest.raises(BrokerError, match="Algo Trading"):
        connect_mt5(live=False, mt5=fake)


def test_mt5_bars_are_converted_to_utc_and_the_forming_bar_dropped() -> None:
    b = connect_mt5(live=False, mt5=FakeMT5())
    t, px = b.closed_bars_15m(NOW, 140)
    current_open = int(NOW.timestamp()) // 900 * 900
    assert int(t[-1]) == current_open - 900 and px.shape == (699, 4)
    assert b.quote(NOW).age(NOW) == timedelta(0)


def test_mt5_trade_opens_once_with_stop_target_and_magic(tmp_path: Path, signal: Signal,
                                                         monkeypatch: pytest.MonkeyPatch) -> None:
    fake = FakeMT5()
    trader = trader_for(connect_mt5(live=False, mt5=fake), tmp_path)
    monkeypatch.setattr(Trader, "_bars_15m", lambda self, now: (np.zeros(1), np.zeros((1, 4))))
    assert trader.step() == "opened"
    assert len(fake.sent) == 1
    req = fake.sent[0]
    assert req["sl"] == 3980.0 and req["tp"] == 4020.0 and req["magic"] == MAGIC and req["volume"] == 0.03
    assert req["type_filling"] == FakeMT5.ORDER_FILLING_IOC
    assert trader.step() == "in_position"


def test_mt5_no_answer_is_unknown_and_never_resent(tmp_path: Path, signal: Signal,
                                                   monkeypatch: pytest.MonkeyPatch) -> None:
    fake = FakeMT5()
    fake.send_answer = "none"
    trader = trader_for(connect_mt5(live=False, mt5=fake), tmp_path)
    monkeypatch.setattr(Trader, "_bars_15m", lambda self, now: (np.zeros(1), np.zeros((1, 4))))
    assert trader.step() == "halted" and trader.state.halted == "order_not_confirmed"
    assert len(fake.sent) == 1 and trader.state.pending


def test_mt5_unprotected_fill_is_closed(tmp_path: Path, signal: Signal, monkeypatch: pytest.MonkeyPatch) -> None:
    fake = FakeMT5()
    fake.protect = False
    trader = trader_for(connect_mt5(live=False, mt5=fake), tmp_path)
    monkeypatch.setattr(Trader, "_bars_15m", lambda self, now: (np.zeros(1), np.zeros((1, 4))))
    assert trader.step() == "halted" and not fake.pos


# ---------------------------------------------------------------- AshtarBridge (EA faked)
class FakeEA:
    """Writes state.txt like the EA and answers commands when the bridge waits (its sleep)."""

    def __init__(self, folder: Path, platform: str = "mt4") -> None:
        self.folder = folder
        folder.mkdir(parents=True, exist_ok=True)
        self.platform, self.demo, self.pos, self.next = platform, True, [], 900
        self.mode = "answer"  # answer | silent (never looks) | swallow (takes it, no answer)
        self.seen: list[dict] = []
        self.write_state()

    def write_state(self) -> None:
        tick = int(NOW.timestamp()) + OFFSET
        lines = ["protocol=1", f"platform={self.platform}", "account=4242", f"demo={1 if self.demo else 0}",
                 "connected=1", "trade_allowed=1", "currency=USD", "leverage=500", "equity=2000.00",
                 "symbol=GOLD", "bid=3999.70", "ask=4000.00", f"tick_time={tick}", "lot_size=100",
                 "lot_step=0.01", "min_lot=0.01", "max_lot=50", "tick_size=0.01", "tick_value=1.0",
                 "profit_currency=USD", "trade_mode=full", *self.pos, "end=1"]
        (self.folder / "state.txt").write_text("\n".join(lines) + "\n")

    def sleep(self, _s: float) -> None:
        for cmd in sorted(self.folder.glob("cmd_*.txt")):
            if self.mode == "silent":
                return
            kv = {k: v[0] for k, v in parse_kv(cmd.read_text()).items()}
            cmd.unlink()  # the EA deletes before acting
            self.seen.append(kv)
            if self.mode == "swallow":
                continue
            cid = kv["id"]
            if kv["action"] == "open":
                self.next += 1
                kind = "0" if kv["side"] == "buy" else "1"
                self.pos.append(f"pos={self.next}|{kind}|{kv['lots']}|4000.00|{kv['sl']}|{kv['tp']}")
                self.write_state()
                body = f"id={cid}\nresult=accepted\nticket={self.next}\nerror=0\ndetail=\nend=1\n"
            elif kv["action"] == "close":
                self.pos = [p for p in self.pos if not p.startswith(f"pos={kv['ticket']}|")]
                self.write_state()
                body = f"id={cid}\nresult=accepted\nticket={kv['ticket']}\nerror=0\ndetail=\nend=1\n"
            else:
                server_open = (int(NOW.timestamp()) // 900 * 900) + OFFSET
                rows = [f"{server_open - 900 * k},4000,4001,3999,4000.5" for k in range(700)][::-1]
                (self.folder / f"bars_{cid}.csv").write_text("\n".join(rows) + "\n")
                body = f"id={cid}\nresult=done\nticket=0\nerror=0\ndetail=700\nend=1\n"
            (self.folder / f"resp_{cid}.txt").write_text(body)


def bridge(tmp_path: Path, platform: str = "mt4") -> tuple[BridgeBroker, FakeEA]:
    ea = FakeEA(tmp_path / "AshtarBridge", platform)
    b = connect_bridge(platform=platform, live=False, files_dir=str(tmp_path))
    b.sleep, b.wait = ea.sleep, 2.0
    return b, ea


def test_bridge_reads_spec_and_refuses_wrong_mode_or_platform(tmp_path: Path) -> None:
    b, ea = bridge(tmp_path)
    assert b.symbol == "GOLD" and b.spec.tick_cost == Decimal("1") and b.account_id == "4242"
    with pytest.raises(BrokerError, match="mode is live"):
        connect_bridge(platform="mt4", live=True, files_dir=str(tmp_path))
    with pytest.raises(BrokerError, match="running EA is in mt4"):
        connect_bridge(platform="mt5", live=False, files_dir=str(tmp_path))


def test_bridge_stale_state_means_not_running(tmp_path: Path) -> None:
    import os

    b, ea = bridge(tmp_path)
    old = NOW.timestamp() - 3600
    os.utime(ea.folder / "state.txt", (old, old))
    with pytest.raises(BrokerError):
        b.equity()


def test_bridge_bars_in_utc(tmp_path: Path) -> None:
    b, ea = bridge(tmp_path, "mt5")
    t, px = b.closed_bars_15m(NOW, 140)
    assert int(t[-1]) == int(NOW.timestamp()) // 900 * 900 - 900 and px.shape == (699, 4)
    assert not list(ea.folder.glob("bars_*"))  # cleaned up


def test_bridge_trade_end_to_end(tmp_path: Path, signal: Signal, monkeypatch: pytest.MonkeyPatch) -> None:
    b, ea = bridge(tmp_path)
    monkeypatch.setattr(Trader, "_bars_15m", lambda self, now: (np.zeros(1), np.zeros((1, 4))))
    trader = trader_for(b, tmp_path)
    assert trader.step() == "opened"
    opens = [c for c in ea.seen if c["action"] == "open"]
    assert len(opens) == 1 and opens[0]["lots"] == "0.03"
    assert opens[0]["sl"] == "3980.00" and opens[0]["tp"] == "4020.00"
    assert trader.step() == "in_position"
    (tmp_path / "KILL").write_text("x")
    assert trader.step() == "halted" and not ea.pos  # kill switch closed it through the EA


def test_bridge_command_never_taken_is_rejected_and_removed(tmp_path: Path) -> None:
    b, ea = bridge(tmp_path)
    ea.mode = "silent"
    r = b.place_market("buy", Decimal("0.01"), Decimal("3990"), Decimal("4010"))
    assert r.outcome == "rejected" and not list(ea.folder.glob("cmd_*"))


def test_bridge_command_taken_without_answer_is_unknown_not_resent(tmp_path: Path) -> None:
    b, ea = bridge(tmp_path)
    ea.mode = "swallow"
    r = b.place_market("buy", Decimal("0.01"), Decimal("3990"), Decimal("4010"))
    assert r.outcome == "unknown" and len(ea.seen) == 1


def test_bridge_refuses_orders_without_proper_stops(tmp_path: Path) -> None:
    b, ea = bridge(tmp_path)
    assert b.place_market("buy", Decimal("0.01"), Decimal("4010"), Decimal("3990")).outcome == "rejected"
    assert not ea.seen


def test_settings_accept_platforms_and_refuse_bad_login() -> None:
    s = cfg.update(cfg.TradingSettings(), {"platform": "mt5", "mt5_login": "123456", "mt5_server": "X-Live"})
    assert s.platform == "mt5"
    with pytest.raises(cfg.SettingsError):
        cfg.update(cfg.TradingSettings(), {"platform": "tradovate"})
    with pytest.raises(cfg.SettingsError):
        cfg.update(cfg.TradingSettings(), {"mt5_login": "abc"})


def test_connect_dispatches_mt5_with_injected_package(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    from ashtar_bot.trade_cli import connect

    monkeypatch.chdir(tmp_path)
    trader = connect(cfg.TradingSettings(platform="mt5"), mt5_module=FakeMT5())
    assert trader.broker.platform == "mt5" and trader.broker.symbol == "XAUUSD.m"
