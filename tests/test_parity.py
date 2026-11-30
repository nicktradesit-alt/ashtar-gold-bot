from __future__ import annotations

import numpy as np

from ashtar_bot.parity import compare_m5

BASE = 1_760_000_100  # a multiple of 300


def reference(count: int, seed: int = 3) -> tuple[np.ndarray, np.ndarray]:
    rng = np.random.default_rng(seed)
    close = 2600 + np.cumsum(rng.normal(0, 0.8, count))
    open_ = np.concatenate(([close[0]], close[:-1]))
    high = np.maximum(open_, close) + 0.2
    low = np.minimum(open_, close) - 0.2
    times = BASE - BASE % 300 + np.arange(count, dtype=np.int64) * 300
    return times, np.column_stack([open_, high, low, close])


def as_broker(times: np.ndarray, ohlc: np.ndarray, shift: int = 0, noise: float = 0.0) -> list[dict[str, object]]:
    return [
        {"t": int((t + shift) * 1000), "o": o + noise, "h": h + noise, "l": low + noise, "c": c + noise}
        for t, (o, h, low, c) in zip(times, ohlc, strict=True)
    ]


def test_open_stamped_bars_are_recognized() -> None:
    times, ohlc = reference(400)
    result = compare_m5(as_broker(times, ohlc, noise=0.05), times, ohlc)
    assert result["ok"] and result["stamp_meaning"] == "t_is_open" and result["stamp_confident"]
    assert result["matched"] == 400 and result["median_close_gap"] == 0.05


def test_close_stamped_bars_are_recognized() -> None:
    times, ohlc = reference(400)
    result = compare_m5(as_broker(times, ohlc, shift=300), times, ohlc)
    assert result["stamp_meaning"] == "t_is_close"


def test_touch_agreement_on_identical_feeds() -> None:
    times, ohlc = reference(1500)
    result = compare_m5(as_broker(times, ohlc), times, ohlc)
    assert result["touch_agreement"] == 1.0 or result["broker_touches"] == 0


def test_no_overlap_is_reported() -> None:
    times, ohlc = reference(10)
    result = compare_m5(as_broker(times + 10_000_000, ohlc), times, ohlc)
    assert result == {**result, "ok": False, "reason": "no_overlapping_bars"}
