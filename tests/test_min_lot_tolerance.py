"""Off-by-default minimum-lot rounding (Task R1). Prices are fixtures, not XAUUSD."""
from __future__ import annotations

import inspect
from datetime import UTC, datetime
from decimal import Decimal

import numpy as np
import pytest
from tests.test_missed_trade_options import _kw, _series  # noqa: F401

from ashtar_bot.historical_backtest import _build_position, dukascopy_assumption, run_bidask_backtest

STAMP = datetime(2026, 1, 5, 14, tzinfo=UTC)
# Stop distance 2 x 10 = 20; 0.01 lot x 100 oz x 20 = $20 of risk at the minimum lot.
BID = np.array([1999.8, 2001.0, 1995.0, 2000.0])
ASK = np.array([2000.0, 2001.2, 1995.2, 2000.2])


def _open(equity: float, tolerance: float) -> tuple[str, object]:
    return _build_position(
        5, STAMP, "buy", 2000.0, 10.0, equity, 0, Decimal("0.0175"), dukascopy_assumption(),
        BID, ASK, None, 2.0, False, min_lot_risk_tolerance=tolerance,
    )


def test_default_is_off() -> None:
    params = inspect.signature(run_bidask_backtest).parameters
    assert params["min_lot_risk_tolerance"].default == 0.0
    status, position = _open(1000.0, 0.0)  # intended risk $17.50 < $20 at the minimum lot
    assert status == "skipped_min_lot" and position is None


def test_rounds_up_only_within_the_tolerance() -> None:
    status, position = _open(1000.0, 1.5)  # $20 <= 1.5 x $17.50
    assert status == "opened" and position is not None
    assert position.lots == pytest.approx(0.01)  # type: ignore[attr-defined]
    assert position.min_lot_rounded_up  # type: ignore[attr-defined]
    status, position = _open(1000.0, 1.1)  # $20 > 1.1 x $17.50 = $19.25
    assert status == "skipped_min_lot" and position is None


def test_normal_sizing_is_not_marked() -> None:
    status, position = _open(20000.0, 1.5)
    assert status == "opened" and position is not None
    assert not position.min_lot_rounded_up  # type: ignore[attr-defined]


def test_off_matches_default_run_and_negative_is_refused() -> None:
    times, bid, ask = _series()
    base = run_bidask_backtest(times, bid, ask, **_kw())
    off = run_bidask_backtest(times, bid, ask, min_lot_risk_tolerance=0.0, **_kw())
    assert base["trade_list"] == off["trade_list"] and off["min_lot_rounded_up"] == 0
    with pytest.raises(ValueError):
        run_bidask_backtest(times, bid, ask, min_lot_risk_tolerance=-1.0, **_kw())
