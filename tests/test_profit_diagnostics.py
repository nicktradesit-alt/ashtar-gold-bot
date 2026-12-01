"""Unit tests for the Task P1 diagnostics helpers (pure functions, no data file, no broker, no orders)."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "reports"))

import run_profit_diagnostics as pd  # noqa: E402


def _trade(pnl: float, stop: float = 10.0, lots: float = 0.1, *, entry_i: int = 0, exit_i: int = 2,
           hour: int = 13, month: str = "2026-01", side: str = "buy", ct: bool = False,
           reason: str = "target") -> dict:
    return {"pnl": pnl, "stop_distance": stop, "lots": lots, "entry_index": entry_i, "exit_index": exit_i,
            "entry_time": f"{month}-05T{hour:02d}:00:00+00:00", "exit_time": f"{month}-05T{hour:02d}:30:00+00:00",
            "side": side, "counter_trend": ct, "reason": reason}


def test_r_multiple_uses_cash_risk() -> None:
    assert pd.r_multiple(_trade(50.0)) == pytest.approx(0.5)  # risk = 10 x 0.1 x 100 = $100
    assert pd.r_multiple(_trade(-100.0)) == pytest.approx(-1.0)
    assert pd.r_multiple(_trade(5.0, stop=0.0)) == 0.0


def test_hour_blocks_cover_the_day() -> None:
    assert [pd.hour_block(h) for h in (0, 6, 7, 11, 12, 16, 17, 23)] == [
        "00-07", "00-07", "07-12", "07-12", "12-17", "12-17", "17-24", "17-24"]
    with pytest.raises(ValueError):
        pd.hour_block(24)


def test_win_loss_and_breakeven() -> None:
    trades = [_trade(60.0), _trade(60.0), _trade(-100.0)]
    wl = pd.win_loss(trades)
    assert wl["wins"] == 2 and wl["losses"] == 1
    assert wl["avg_win_r"] == pytest.approx(0.6) and wl["avg_loss_r"] == pytest.approx(-1.0)
    assert wl["breakeven_win_rate"] == pytest.approx(1.0 / 1.6, abs=1e-4)


def test_split_and_holding() -> None:
    trades = [_trade(50.0, side="buy", exit_i=0, reason="entry_bar_stop"), _trade(-100.0, side="sell", exit_i=20)]
    by_side = pd.split_by(trades, lambda t: t["side"])
    assert by_side["buy"]["avg_r"] == pytest.approx(0.5) and by_side["sell"]["total_r"] == pytest.approx(-1.0)
    h = pd.holding(trades)
    assert h["histogram"]["0"] == 1 and h["histogram"]["17+"] == 1 and h["max"] == 20


def test_cost_in_r_and_monthly() -> None:
    bid = np.array([[100.0, 101.0, 99.0, 100.0]])
    ask = bid + 0.5
    cost = pd.cost_in_r([_trade(10.0)], bid, ask, 7.0)
    assert cost["commission_r_mean"] == pytest.approx(0.007)  # $7 / ($10 x 100) per lot
    assert cost["spread_r_mean_approx"] == pytest.approx(0.05)
    rows = pd.monthly([_trade(100.0, month="2026-01"), _trade(-50.0, month="2026-02")], 2000.0)
    assert [r["pnl"] for r in rows["by_exit_month_utc"]] == [100.0, -50.0]
    assert rows["by_exit_month_utc"][1]["pct"] == pytest.approx(-50.0 / 2100.0 * 100, abs=0.01)
    assert rows["full_months_summary"]["profitable"] == 1


def test_reproduction_check() -> None:
    good = {"trades": 404, "net_pnl": 528.3, "avg_r": 0.073}
    assert pd.check_reproduction("commission_7", good)["reproduced"]
    assert not pd.check_reproduction("commission_7", {**good, "trades": 403})["reproduced"]
