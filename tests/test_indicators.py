from __future__ import annotations

import math

import numpy as np
import pytest

from ashtar_bot.indicators import (
    apply_signal_filters,
    atr_nz,
    causal_nw,
    crossunder,
    ema,
    gaussian_weights,
    hypertrend,
    nw_bands,
    rma,
    true_range,
)
from ashtar_bot.models import FIRST_BAND_INDEX, FIRST_CROSS_INDEX, KERNEL_LENGTH


def test_gaussian_weights_match_the_stated_formula() -> None:
    weights = gaussian_weights(11)
    assert weights.shape == (500,)
    assert weights[0] == 1.0
    assert weights[1] == math.exp(-1.0 / (11.0**2 * 2.0))
    assert weights[11] == math.exp(-0.5)


def test_causal_nw_matches_a_hand_dot_product() -> None:
    src = np.arange(500, dtype=np.float64)
    weights = gaussian_weights(11)
    out = causal_nw(src, weights)
    assert math.isnan(out[498])
    manual = float(np.dot(src, weights[::-1]) / weights.sum())
    assert out[499] == manual


def test_constant_series_warmup_bars() -> None:
    src = np.full(1000, 100.0)
    bands = nw_bands(src, h=11, mult=1)
    assert math.isnan(bands.estimate[KERNEL_LENGTH - 2])
    assert bands.estimate[KERNEL_LENGTH - 1] == pytest.approx(100.0)
    assert math.isnan(bands.upper[FIRST_BAND_INDEX - 1])
    assert bands.upper[FIRST_BAND_INDEX] == pytest.approx(100.0)
    assert bands.lower[FIRST_BAND_INDEX] == pytest.approx(100.0)
    assert FIRST_BAND_INDEX == 997
    assert FIRST_CROSS_INDEX == 998


def test_cross_requires_previous_and_current_bands() -> None:
    close = np.full(999, 100.0)
    close[-1] = 90.0
    bands = nw_bands(close, h=11, mult=1)
    buys = crossunder(close, bands.lower)
    assert not bool(buys[997])
    assert bool(buys[998])
    assert not bool(buys[:998].any())


def test_closed_bars_do_not_repaint_when_future_bars_change() -> None:
    base = np.linspace(100.0, 130.0, 1100)
    extended = np.concatenate([base, np.full(100, 80.0)])
    weights = gaussian_weights(11)
    original = causal_nw(base, weights)
    later = causal_nw(extended, weights)
    assert np.allclose(original, later[:1100], equal_nan=True)

    def centered(src: np.ndarray) -> np.ndarray:
        out = np.full(src.shape[0], np.nan)
        width = 21
        half = width // 2
        kernel = gaussian_weights(11, width)
        den = float(kernel.sum())
        for index in range(half, src.shape[0] - half):
            window = src[index - half : index + half + 1]
            out[index] = float(np.dot(window, kernel[::-1]) / den)
        return out

    changed = base.copy()
    changed[1005] = 1000.0
    assert centered(base)[1000] != pytest.approx(centered(changed)[1000])


def test_ema_seeds_with_the_first_value() -> None:
    src = np.array([10.0, 13.0, 12.0])
    length = 3
    alpha = 2.0 / (length + 1.0)
    out = ema(src, length)
    assert out[0] == 10.0
    assert out[1] == alpha * 13.0 + (1.0 - alpha) * 10.0


def test_wilder_atr_uses_sma_seed_and_nz_zero_before_it() -> None:
    close = np.arange(210, dtype=np.float64)
    high = close + 1.0
    low = close - 1.0
    tr = true_range(high, low, close)
    assert tr[0] == 2.0
    smoothed = rma(tr, 200)
    assert math.isnan(smoothed[198])
    assert smoothed[199] == 2.0
    warmed = atr_nz(high, low, close, 200)
    assert warmed[198] == 0.0
    assert warmed[199] == 2.0


def test_hypertrend_initial_state_and_direction_hide() -> None:
    close = np.array([100.0, 101.0, 99.0, 99.0])
    high = close + 0.4
    low = close - 0.4
    trend = hypertrend(high, low, close)
    assert trend.average[0] == 100.0
    assert trend.direction[0] == 1.0
    assert trend.upper[0] == 100.0
    assert not bool(trend.hide[0])
    assert trend.average[1] == 100.5
    assert trend.direction[1] == 1.0
    assert not bool(trend.hide[1])
    assert trend.direction[2] == -1.0
    assert bool(trend.hide[2])


def test_hypertrend_does_not_use_future_bars() -> None:
    rng = np.random.default_rng(3)
    close = 100 + np.cumsum(rng.normal(0, 0.4, 250))
    high = close + 0.5
    low = close - 0.5
    first = hypertrend(high[:220], low[:220], close[:220])
    second = hypertrend(high, low, close)
    assert np.allclose(first.average, second.average[:220], equal_nan=True)


def test_modification_filters_default_off_and_can_block_when_enabled() -> None:
    buy = np.array([False, True, False])
    sell = np.array([False, False, True])
    close = np.array([10.0, 9.0, 12.0])
    ema170 = np.array([10.0, 10.0, 10.0])
    direction = np.array([1.0, -1.0, 1.0])
    plain_buy, plain_sell = apply_signal_filters(
        buy, sell, close, ema170, direction, enabled=False, ema170_side=True, hypertrend_alignment=True
    )
    assert np.array_equal(plain_buy, buy)
    assert np.array_equal(plain_sell, sell)
    filtered_buy, filtered_sell = apply_signal_filters(
        buy, sell, close, ema170, direction, enabled=True, ema170_side=True, hypertrend_alignment=False
    )
    assert not bool(filtered_buy[1])
    assert not bool(filtered_sell[2])
