"""Tests for the research-only EMA grid features in reports/ema_grid/emafeat.py."""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "reports" / "ema_grid"))
import emafeat  # noqa: E402

T0 = 1_767_571_200  # Mon 2026-01-05 00:00 UTC


def _bars(n: int, slope: float) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    mid = 2000 + slope * np.arange(n, dtype=float)
    ohlc = np.stack([mid, mid + 0.2, mid - 0.2, mid], axis=1)
    return T0 + 300 * np.arange(n, dtype=np.int64), ohlc - 0.1, ohlc + 0.1


def test_uptrend_conditions_favour_buys() -> None:
    t, b, a = _bars(3000, 0.05)
    F = emafeat.Features(t, b, a, t)
    buy, sell = F.cond("side|5|50|with")
    assert buy[-1] and not sell[-1]
    buy, sell = F.cond("pair|15|20-50|with")
    assert buy[-1] and not sell[-1]
    assert F.score[5][-1] > 0.9
    buy, sell = F.cond("score|5|ge|0.8&slope|5|21|with")
    assert buy[-1] and not sell[-1]


def test_no_look_ahead_on_entry_bar() -> None:
    t, b, a = _bars(1200, 0.0)
    b2, a2 = b.copy(), a.copy()
    b2[-1] += 50  # change only the last (entry) bar
    a2[-1] += 50
    F1 = emafeat.Features(t, b, a, t)
    F2 = emafeat.Features(t, b2, a2, t)
    for key in ((5, 21), (15, 50), (60, 8)):
        assert np.allclose(F1.dist[key][-1], F2.dist[key][-1], equal_nan=True)


def test_undefined_feature_passes() -> None:
    t, b, a = _bars(200, 0.05)
    F = emafeat.Features(t, b, a, t)
    buy, sell = F.cond("side|240|1585|with")
    assert buy.all() and sell.all()
    assert not F.defined("side|240|1585|with").any()
    assert len(emafeat.all_conditions()) == 840
