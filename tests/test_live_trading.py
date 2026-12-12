"""Live trading: settings, order client, and the trading loop against a fake TradeLocker."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import numpy as np
import pytest

from ashtar_bot import live_trader
from ashtar_bot import settings as cfg
from ashtar_bot.live_signal import Signal
from ashtar_bot.live_trader import Journal, LiveState, Trader
from ashtar_bot.risk import InstrumentSpec
from ashtar_bot.tl_client import Credentials
from ashtar_bot.tl_reader import MarketInstrument
from ashtar_bot.tl_trade import TradeClient, TradeLockerBroker

NOW = datetime(2026, 12, 7, 15, 3, tzinfo=UTC)
POS_COLS = ["id", "tradableInstrumentId", "routeId", "side", "qty", "avgPrice", "stopLossId", "takeProfitId"]
STATE_COLS = ["balance", "projectedBalance"]


class FakeBroker:
    """Just enough TradeLocker: token, positions, state, orders, close, quotes, history."""

    def __init__(self) -> None:
        self.equity = 2000.0
        self.positions: list[list[object]] = []
        self.calls: list[tuple[str, str, object]] = []
        self.order_status = 200
        self.fill_qty_factor = 1.0
        self.protect = True
        self.raise_on_post = False
        self.next_id = 100

    def __call__(self, method: str, url: str, headers: dict, body: bytes | None, timeout: float):
        path = url.split("/backend-api", 1)[1].split("?", 1)[0]
        payload = json.loads(body) if body else None
        self.calls.append((method, path, payload))
        if path == "/auth/jwt/token":
            exp = (datetime.now(UTC) + timedelta(days=3650)).isoformat()
            return 200, json.dumps({"accessToken": "a", "refreshToken": "r", "expireDate": exp}).encode()
        if path.endswith("/positions") and method == "GET":
            return 200, json.dumps({"s": "ok", "d": {"positions": self.positions}}).encode()
        if path.endswith("/state"):
            return 200, json.dumps({"s": "ok", "d": {"accountDetailsData": [self.equity, self.equity]}}).encode()
        if path.endswith("/orders") and method == "POST":
            if self.raise_on_post:
                from ashtar_bot.tl_client import TransportError

                raise TransportError("timeout")
            if self.order_status != 200:
                return self.order_status, b"{}"
            self.next_id += 1
            qty = payload["qty"] * self.fill_qty_factor
            sl, tp = (str(self.next_id + 1000), str(self.next_id + 2000)) if self.protect else (None, None)
            self.positions.append([str(self.next_id), "13660", "1", payload["side"], qty, 4000.0, sl, tp])
            return 200, json.dumps({"s": "ok", "d": {"orderId": "9"}}).encode()
        if path.startswith("/trade/positions/") and method == "DELETE":
            pid = path.rsplit("/", 1)[1]
            self.positions = [p for p in self.positions if p[0] != pid]
            return 200, json.dumps({"s": "ok"}).encode()
        raise AssertionError(f"unexpected {method} {path}")


def spec() -> InstrumentSpec:
    return InstrumentSpec(
        name="XAUUSD", lot_size=Decimal("100"), lot_step=Decimal("0.01"), min_lot=Decimal("0.01"),
        max_lot=Decimal("100"), tick_size=Decimal("0.01"), tick_cost=Decimal("1"), leverage=Decimal("100"),
        quoting_currency="USD", account_currency="USD", symbol_status="FULLY_OPEN", instrument_type="CFD",
        source="test", tradable_instrument_id="13660", route_id="2",
    )


def make_trader(tmp_path: Path, broker: FakeBroker, settings: cfg.TradingSettings | None = None) -> Trader:
    client = TradeClient("https://demo.tradelocker.com", Credentials("e", "p", "s"), transport=broker)
    client.login()
    client.select_account("2")
    gold = MarketInstrument("13660", "XAUUSD", "1", "2", None, "CFD")
    tl = TradeLockerBroker(client, "1937926", gold, spec(),
                           {"positionsConfig": tuple(POS_COLS), "accountDetailsConfig": tuple(STATE_COLS)})
    return Trader(
        broker=tl,
        settings=settings or cfg.TradingSettings(), state=LiveState(), journal=Journal(tmp_path),
        clock=lambda: NOW, sleep=lambda _s: None, state_path=tmp_path / "state.json", kill_path=tmp_path / "KILL",
    )


@pytest.fixture
def signal(monkeypatch: pytest.MonkeyPatch) -> Signal:
    sig = Signal("buy", 4000.0, 20.0, 20.0, False, NOW.replace(minute=0))
    monkeypatch.setattr(live_trader, "decide_15m", lambda *a, **k: sig)
    monkeypatch.setattr(TradeLockerBroker, "quote", lambda *a, **k: type("Q", (), {
        "bid": 3999.7, "ask": 4000.0, "age": lambda self, now: timedelta(0)})())
    monkeypatch.setattr(Trader, "_bars_15m", lambda self, now: (np.zeros(1), np.zeros((1, 4))))
    return sig


# ---------------------------------------------------------------- settings
def test_settings_defaults_have_no_warnings_and_changes_warn() -> None:
    s = cfg.TradingSettings()
    s.validate()
    assert s.max_drawdown_pct == 25.0
    assert s.warnings() == []
    changed = cfg.update(s, {"risk_per_trade_pct": "5", "profit_target_scale": "2"})
    text = " ".join(changed.warnings())
    assert "risk_per_trade_pct" in text and "profit_target_scale" in text and "not been tested" in text


def test_settings_bounds_refuse_reckless_values(tmp_path: Path) -> None:
    with pytest.raises(cfg.SettingsError):
        cfg.update(cfg.TradingSettings(), {"risk_per_trade_pct": "25"})
    with pytest.raises(cfg.SettingsError):
        cfg.update(cfg.TradingSettings(), {"mode": "yolo"})
    path = tmp_path / "s.json"
    cfg.save(cfg.update(cfg.TradingSettings(), {"mode": "live"}), path)
    assert cfg.load(path).mode == "live"
    assert any("LIVE MODE" in w for w in cfg.load(path).warnings())


# ---------------------------------------------------------------- loop
def test_signal_places_order_with_stop_and_target_and_adopts_position(tmp_path: Path, signal: Signal) -> None:
    broker = FakeBroker()
    trader = make_trader(tmp_path, broker)
    assert trader.step() == "opened"
    posts = [c for c in broker.calls if c[0] == "POST" and c[1].endswith("/orders")]
    assert len(posts) == 1
    body = posts[0][2]
    assert body["side"] == "buy" and body["stopLossType"] == "absolute" and body["takeProfitType"] == "absolute"
    assert body["stopLoss"] == 3980.0 and body["takeProfit"] == 4020.0
    assert body["qty"] == 0.03  # 3.5% of 2000 = $70 / ($20 x 100 oz) = 0.035 -> 0.03
    assert len(trader.state.open_positions) == 1
    assert trader.step() == "in_position"
    broker.positions.clear()  # stop or target hit at the broker
    trader.state.last_entry_bar = int(NOW.timestamp()) // 900 * 900
    assert trader.step() == "already_traded_this_bar"
    assert trader.state.completed_trades == 1 and not trader.state.open_positions


def test_max_drawdown_closes_and_halts(tmp_path: Path, signal: Signal) -> None:
    broker = FakeBroker()
    trader = make_trader(tmp_path, broker)
    trader.step()
    broker.equity = 1490.0  # 25.5% below the 2000 peak
    assert trader.step() == "halted"
    assert not broker.positions
    assert trader.state.halted.startswith("max_drawdown")
    broker.equity = 1600.0
    assert trader.step() == "halted"  # stays halted until `ashtar resume`


def test_daily_loss_limit_blocks_for_the_day(tmp_path: Path, signal: Signal) -> None:
    broker = FakeBroker()
    trader = make_trader(tmp_path, broker)
    trader.step()
    broker.equity = 1790.0  # -10.5% today, but only -10.5% from peak
    assert trader.step() == "daily_limit"
    assert not broker.positions and not trader.state.halted


def test_unprotected_position_is_closed(tmp_path: Path, signal: Signal) -> None:
    broker = FakeBroker()
    broker.protect = False
    trader = make_trader(tmp_path, broker)
    assert trader.step() == "halted"
    assert not broker.positions
    assert trader.state.halted == "position_without_stop_and_target"


def test_quantity_in_units_instead_of_lots_is_closed(tmp_path: Path, signal: Signal) -> None:
    broker = FakeBroker()
    broker.fill_qty_factor = 100.0
    trader = make_trader(tmp_path, broker)
    assert trader.step() == "halted"
    assert not broker.positions and trader.state.halted == "size_mismatch_lots_vs_units"


def test_network_failure_on_order_is_not_retried_and_reconciles_later(tmp_path: Path, signal: Signal) -> None:
    broker = FakeBroker()
    broker.raise_on_post = True
    trader = make_trader(tmp_path, broker)
    assert trader.step() == "halted"
    assert sum(1 for c in broker.calls if c[0] == "POST" and c[1].endswith("/orders")) == 1
    assert trader.state.pending and trader.state.halted == "order_not_confirmed"
    # The order actually went through: after a restart the position is adopted, not duplicated.
    broker.positions.append(["555", "13660", "1", "buy", 0.03, 4000.0, "1", "2"])
    restarted = make_trader(tmp_path, broker)
    restarted.state = LiveState.load(tmp_path / "state.json")
    restarted.step()
    assert "555" in restarted.state.open_positions and not restarted.state.pending


def test_rejected_order_is_logged_and_not_retried(tmp_path: Path, signal: Signal) -> None:
    broker = FakeBroker()
    broker.order_status = 400
    trader = make_trader(tmp_path, broker)
    assert trader.step() == "rejected"
    assert trader.step() == "already_traded_this_bar"
    assert sum(1 for c in broker.calls if c[0] == "POST" and c[1].endswith("/orders")) == 1


def test_kill_switch_closes_and_halts(tmp_path: Path, signal: Signal) -> None:
    broker = FakeBroker()
    trader = make_trader(tmp_path, broker)
    trader.step()
    (tmp_path / "KILL").write_text("now")
    assert trader.step() == "halted"
    assert not broker.positions and trader.state.halted == "kill_switch"


def test_counter_trend_and_soft_throttle_cut_size(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    sig = Signal("sell", 4000.0, 20.0, 20.0, True, NOW)
    monkeypatch.setattr(live_trader, "decide_15m", lambda *a, **k: sig)
    monkeypatch.setattr(TradeLockerBroker, "quote", lambda *a, **k: type("Q", (), {
        "bid": 4000.0, "ask": 4000.3, "age": lambda self, now: timedelta(0)})())
    monkeypatch.setattr(Trader, "_bars_15m", lambda self, now: (np.zeros(1), np.zeros((1, 4))))
    broker = FakeBroker()
    broker.equity = 4000.0
    trader = make_trader(tmp_path, broker)
    trader.state.peak_equity = 4800.0  # 16.7% below peak -> soft throttle
    trader.step()
    body = [c for c in broker.calls if c[0] == "POST" and c[1].endswith("/orders")][0][2]
    # 3.5% x 0.5 (counter-trend) x 0.5 (throttle) of 4000 = $35 / $2000 per lot = 0.0175 -> 0.01
    assert body["qty"] == 0.01 and body["side"] == "sell" and body["stopLoss"] == 4020.0


def test_connect_builds_a_trader_from_broker_data_and_checks_mode(monkeypatch: pytest.MonkeyPatch) -> None:
    from ashtar_bot.trade_cli import connect
    from test_tl_reader import Broker, healthy_routes

    monkeypatch.setenv("TL_EMAIL", "e")
    monkeypatch.setenv("TL_PASSWORD", "p")
    monkeypatch.setenv("TL_SERVER", "s")
    trader = connect(cfg.TradingSettings(platform="tradelocker"), Broker(healthy_routes()))
    assert trader.account_id == "77" and trader.spec.route_id == "452" and trader.spec.lot_size == 100
    with pytest.raises(ValueError, match="mode is live"):
        connect(cfg.TradingSettings(platform="tradelocker", mode="live"), Broker(healthy_routes()))
