"""First-script Nadaraya-Watson bands, h=8 and mult=3.

Two calculations are kept apart:

- The repainting curve uses prices on both sides of each bar. Extending the
  series changes values to the left. Those historical points are display-only.
- The newest-bar snapshot records only the right edge, using that bar and older
  bars. Once recorded, it does not change. It is not a silent rename of the
  repainting curve.

Entries are locked to the newest-bar snapshot. The repainting curve is display-only.
"""

from __future__ import annotations

import numpy as np

from ashtar_bot.indicators import Bands, FloatArray, nw_bands
from ashtar_bot.models import KERNEL_LENGTH

FIRST_SCRIPT_H = 8.0
FIRST_SCRIPT_MULT = 3.0
UPPER_COLOR = "teal"
LOWER_COLOR = "red"
ENTRY_BAND_SOURCE = "newest_bar_snapshot"


def repainting_curve(src: FloatArray, h: float = FIRST_SCRIPT_H, radius: int = KERNEL_LENGTH - 1) -> FloatArray:
    """Symmetric window. Index i can read bars after i, so the left side repaints."""

    values = np.asarray(src, dtype=np.float64)
    n = int(values.shape[0])
    out = np.full(n, np.nan, dtype=np.float64)
    if n == 0 or h < 0.1 or radius < 1:
        return out
    distances = np.arange(radius + 1, dtype=np.float64)
    weights = np.exp(-(distances * distances) / (h * h * 2.0))
    for index in range(n):
        left = max(0, index - radius)
        right = min(n, index + radius + 1)
        span = np.arange(left, right)
        used = weights[np.abs(span - index)]
        denominator = float(used.sum())
        if denominator == 0.0:
            continue
        out[index] = float(np.dot(used, values[left:right]) / denominator)
    return out


def bands_for_entries(
    src: FloatArray,
    h: float = FIRST_SCRIPT_H,
    mult: float = FIRST_SCRIPT_MULT,
    source: str = ENTRY_BAND_SOURCE,
) -> Bands:
    """Entry bands. Any source other than the fixed snapshot is rejected."""

    if source != ENTRY_BAND_SOURCE:
        raise ValueError("entries are locked to the non-repainting snapshot")
    return newest_bar_snapshot(src, h, mult)


def newest_bar_snapshot(src: FloatArray, h: float = FIRST_SCRIPT_H, mult: float = FIRST_SCRIPT_MULT) -> Bands:
    """Causal right edge and its mean-absolute-error bands. Historical values stay put."""

    return nw_bands(np.asarray(src, dtype=np.float64), h, mult)


def endpoint_from_weights(
    history: FloatArray,
    price: float,
    weights: FloatArray,
    denominator: float,
    prior_residual_sum: float,
    prior_residual_count: int,
    mult: float,
) -> tuple[float, float, float]:
    """Band at one new price. `history` is closed bars only. No later bar is read."""

    if prior_residual_count != KERNEL_LENGTH - 2:
        return (np.nan, np.nan, np.nan)
    if history.shape[0] < KERNEL_LENGTH - 1 or not np.isfinite(price):
        return (np.nan, np.nan, np.nan)
    segment = np.concatenate((history[-(KERNEL_LENGTH - 1) :], np.array([price], dtype=np.float64)))
    estimate = float(np.dot(segment, weights[::-1]) / denominator)
    residual = abs(price - estimate)
    mae = ((prior_residual_sum + residual) / float(KERNEL_LENGTH - 1)) * mult
    return estimate, estimate + mae, estimate - mae
