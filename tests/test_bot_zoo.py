"""Bot zoo and Nick Trades scalper tests on made-up prices. Not market data, not results."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

import numpy as np
import pytest

from ashtar_bot.bot_zoo import BUILT_IN, Bot, Market, add_discovered, all_bots, rank, run_bot, score, signature
from ashtar_bot.historical_backtest import dukascopy_assumption
from ashtar_bot.nick_hft import HftConfig, closed_bars, run_nick_hft
from ashtar_bot.timeframes import aggregate_bidask

START = int(datetime(2026, 3, 2, tzinfo=UTC).timestamp())  # a Monday


def m1_path(days: int = 30, seed: int = 5) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    rng = np.random.default_rng(seed)
    times = []
    stamp = START
    while len(times) < days * 1380:
        moment = datetime.fromtimestamp(stamp, tz=UTC)
        if not (moment.weekday() == 5 or (moment.weekday() == 6 and moment.hour < 22) or
                (moment.weekday() == 4 and moment.hour >= 22)):
            times.append(stamp)
        stamp += 60
    t = np.array(times, dtype=np.int64)
    n = t.shape[0]
    drift = np.repeat(rng.normal(0, 0.05, n // 600 + 1), 600)[:n]
    close = 2600 + np.cumsum(drift + rng.normal(0, 0.35, n))
    open_ = np.r_[close[0], close[:-1]]
    bid = np.c_[open_, np.maximum(open_, close) + 0.15, np.minimum(open_, close) - 0.15, close]
    return t, bid, bid + 0.3


@pytest.fixture(scope="module")
def m1() -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    return m1_path()


@pytest.fixture(scope="module")
def market(m1: tuple[np.ndarray, np.ndarray, np.ndarray]) -> Market:
    t, b, a = m1
    t5, b5, a5, _ = _m5(t, b, a)
    t15, b15, a15, _ = aggregate_bidask(t5, b5, a5, "15m")
    return Market(m5=(t5, b5, a5), m15=(t15, b15, a15), m1=m1, costs=dukascopy_assumption())


def _m5(t: np.ndarray, b: np.ndarray, a: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray, int]:
    close_b, bars_b = closed_bars(t, b, 5)
    close_a, bars_a = closed_bars(t, a, 5)
    assert np.array_equal(close_b, close_a)
    return close_b - 300, bars_b, bars_a, 0


def test_closed_bars_keep_only_complete_groups() -> None:
    t = START + 60 * np.array([0, 1, 2, 3, 4, 5, 6, 8, 9], dtype=np.int64)
    ohlc = np.column_stack([np.arange(9.0), np.arange(9.0) + 1, np.arange(9.0) - 1, np.arange(9.0) + 0.5])
    closes, bars = closed_bars(t, ohlc, 5)
    assert closes.tolist() == [START + 300]
    assert bars.tolist() == [[0.0, 5.0, -1.0, 4.5]]


def test_scalper_trades_are_consistent(m1: tuple[np.ndarray, np.ndarray, np.ndarray]) -> None:
    t, b, a = m1
    result = run_nick_hft(t, b, a, costs=dukascopy_assumption(), config=HftConfig(reward_risk=1.5))
    trades = result["trade_list"]
    assert isinstance(trades, list) and len(trades) > 20
    for trade in trades:
        assert trade["reason"] in {"stop", "target", "structure_flip", "time", "end_of_data"}
        risk = float(trade["stop_distance"]) * float(trade["lots"]) * 100.0
        if trade["reason"] == "target":
            assert float(trade["pnl"]) == pytest.approx(1.5 * risk, rel=1e-6, abs=0.02)
        if trade["reason"] == "stop":
            assert float(trade["pnl"]) == pytest.approx(-risk, rel=1e-6, abs=0.02)
        assert trade["entry_time"] < trade["exit_time"]


def test_scalper_is_causal(m1: tuple[np.ndarray, np.ndarray, np.ndarray]) -> None:
    """Changing prices after a cut-off must not change any trade that entered before it."""

    t, b, a = m1
    cut = t.shape[0] // 2
    full = run_nick_hft(t, b, a, costs=dukascopy_assumption())["trade_list"]
    b2, a2 = b.copy(), a.copy()
    b2[cut:] += 50.0
    a2[cut:] += 50.0
    changed = run_nick_hft(t, b2, a2, costs=dukascopy_assumption())["trade_list"]
    boundary = datetime.fromtimestamp(int(t[cut - 1]), tz=UTC).isoformat()
    early = [x for x in full if x["exit_time"] < boundary]  # type: ignore[union-attr,index,operator]
    assert early and early == [x for x in changed if x["exit_time"] < boundary]  # type: ignore[union-attr,index,operator]


def test_stop_wins_when_both_levels_are_in_one_bar() -> None:
    t = START + 60 * np.arange(6000, dtype=np.int64)
    rng = np.random.default_rng(1)
    close = 2600 + np.cumsum(rng.normal(0.02, 0.3, t.shape[0]))
    open_ = np.r_[close[0], close[:-1]]
    bid = np.c_[open_, np.maximum(open_, close) + 50, np.minimum(open_, close) - 50, close]  # every bar spans both
    result = run_nick_hft(t, bid, bid + 0.3, costs=dukascopy_assumption(), config=HftConfig(structure=(5,)))
    trades = result["trade_list"]
    assert isinstance(trades, list)
    assert all(trade["reason"] in {"stop", "end_of_data"} for trade in trades)


def test_tiny_account_skips_for_minimum_lot(m1: tuple[np.ndarray, np.ndarray, np.ndarray]) -> None:
    t, b, a = m1
    result = run_nick_hft(t, b, a, costs=dukascopy_assumption(), starting_balance=10.0)
    assert result["trade_list"] == [] and result["skipped_min_lot"] > 0  # type: ignore[operator]


def test_every_built_in_bot_runs_and_scores(market: Market) -> None:
    split = datetime.fromtimestamp(int(market.m5[0][market.m5[0].shape[0] // 2]), tz=UTC)
    names = [bot.name for bot in BUILT_IN]
    assert len(names) == len(set(names))
    assert len({signature(bot) for bot in BUILT_IN}) == len(BUILT_IN)
    rows = []
    for bot in BUILT_IN:
        result = run_bot(bot, market)
        assert result.get("orders_sent", False) is False
        rows.append(score(bot, result, market, split))
    ranked = rank(rows)
    eligible = [row["eligible"] for row in ranked]
    assert eligible == sorted(eligible, reverse=True)


def test_scalpers_are_skipped_without_m1(market: Market) -> None:
    no_m1 = Market(m5=market.m5, m15=market.m15, costs=market.costs, m1=None)
    bot = next(b for b in BUILT_IN if b.engine == "nick_hft")
    assert run_bot(bot, no_m1)["skipped_bot"] == "no M1 data"


def test_discovered_bots_are_only_appended(tmp_path: Path) -> None:
    path = tmp_path / "discovered.json"
    first = Bot("x1", "nick_hft", "one", {"structure": (15, 5), "reward_risk": 2.0}, parent="hft_15_5_rr1.5")
    add_discovered(first, {"note": 1}, path)
    add_discovered(first, {"note": 2}, path)  # same name: ignored
    add_discovered(Bot("readme_locked_1h", "nwe", "clash"), {}, path)  # built-in name: ignored
    add_discovered(Bot("x2", "nwe", "two", {"risk_fraction": Decimal("0.01")}), {}, path)
    rows = json.loads(path.read_text())
    assert [row["name"] for row in rows] == ["x1", "x2"] and rows[0]["found_with"] == {"note": 1}
    loaded = {bot.name: bot for bot in all_bots(path)}
    assert loaded["x1"].options["structure"] == (15, 5)
    assert loaded["x2"].options["risk_fraction"] == Decimal("0.01")
    assert all(bot.name in loaded for bot in BUILT_IN)


def test_bots_that_peek_at_the_future_are_never_eligible(market: Market) -> None:
    peeking = [bot for bot in BUILT_IN if bot.uses_future_data]
    assert {bot.name for bot in peeking} == {"readme_locked_1h", "readme_locked_1h4h"}
    assert all(not bot.uses_future_data for bot in BUILT_IN if bot.name.endswith("_real"))
    split = datetime.fromtimestamp(int(market.m5[0][market.m5[0].shape[0] // 2]), tz=UTC)
    fake = {"trade_list": [
        {"pnl": 50.0, "stop_distance": 1.0, "lots": 0.1, "entry_time": "2026-03-03T00:00:00+00:00",
         "exit_time": "2026-03-03T01:00:00+00:00"},
    ] * 60 + [
        {"pnl": 50.0, "stop_distance": 1.0, "lots": 0.1, "entry_time": "2026-04-20T00:00:00+00:00",
         "exit_time": "2026-04-20T01:00:00+00:00"},
    ] * 60, "max_drawdown_pct_of_peak": 0.05, "halted": False}
    row = score(peeking[0], fake, market, split)
    assert row["uses_future_data"] is True and row["eligible"] is False
