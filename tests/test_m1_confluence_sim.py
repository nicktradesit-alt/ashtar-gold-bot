"""Unit tests for the research-only 1-minute simulator in reports/m1_confluence/sim.py."""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "reports" / "m1_confluence"))
import sim  # noqa: E402

T0 = 1_767_607_200  # Mon 2026-01-05 10:00 UTC


def _bars(mids: list[float], spread: float = 0.2) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    mid = np.array(mids, dtype=float)
    ohlc = np.stack([mid, mid + 0.05, mid - 0.05, mid], axis=1)
    times = T0 + 60 * np.arange(len(mids), dtype=np.int64)
    return times, ohlc - spread / 2, ohlc + spread / 2


def _run(mids: list[float], side: int, **cfg: float) -> dict:
    times, bid, ask = _bars(mids)
    sig = np.zeros(len(mids), dtype=int)
    sig[1] = side
    atr = np.full(len(mids), 2.0)
    conf = sim.SimConfig(**{"halt": 1.0, "daily_cap": 1.0, **cfg})
    return sim.simulate(times, bid, ask, sig, atr, np.ones(len(mids), dtype=bool), conf)


def test_buy_hits_target_at_ask_entry() -> None:
    res = _run([2000.0, 2000.0, 2000.8, 2001.6, 2002.0, 2002.2, 2002.2], 1, stop_k=1.0, target_r=1.0, commission_rt=0.0)
    (t,) = res["trades"]
    assert t["side"] == "buy" and t["reason"].startswith("target")
    assert abs(t["entry"] - 2000.1) < 1e-9  # filled at the ask of the signal bar's open
    assert t["pnl"] > 0 and res["orders_sent"] is False


def test_sell_stop_and_commission() -> None:
    free = _run(
        [2000.0, 2000.0, 2001.0, 2001.5, 2001.9, 2002.2, 2002.2], -1, stop_k=1.0, target_r=1.0, commission_rt=0.0
    )
    paid = _run(
        [2000.0, 2000.0, 2001.0, 2001.5, 2001.9, 2002.2, 2002.2], -1, stop_k=1.0, target_r=1.0, commission_rt=7.0
    )
    assert free["trades"][0]["reason"] in ("stop", "stop_gap") and free["trades"][0]["pnl"] < 0
    lots = paid["trades"][0]["lots"]
    assert abs((free["net_pnl"] - paid["net_pnl"]) - 7.0 * lots) < 1e-6


def test_no_entry_when_not_allowed_or_min_lot() -> None:
    times, bid, ask = _bars([2000.0] * 5)
    sig = np.array([0, 1, 0, 0, 0])
    res = sim.simulate(times, bid, ask, sig, np.full(5, 2.0), np.zeros(5, dtype=bool), sim.SimConfig())
    assert res["trades"] == []
    tiny = sim.simulate(times, bid, ask, sig, np.full(5, 2.0), np.ones(5, dtype=bool), sim.SimConfig(risk=1e-6))
    assert tiny["trades"] == [] and tiny["min_lot_skips"] == 1
