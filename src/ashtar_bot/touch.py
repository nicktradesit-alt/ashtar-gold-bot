"""Intrabar band touches against the newest-bar snapshot only.

A buy is a touch of the geometric lower band. A sell is a touch of the geometric
upper band. Color names follow that geometry: lower is red, upper is teal.
This is not a close cross. The band is rebuilt at the price being tested, so the
eventual close of the bar is not an input.

Both sides can be true on one OHLC bar. Which print happened first is unknown,
so the result is ambiguous and is not an order.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from ashtar_bot.indicators import gaussian_weights, nw_bands
from ashtar_bot.models import KERNEL_LENGTH
from ashtar_bot.nwe import FIRST_SCRIPT_H, FIRST_SCRIPT_MULT, endpoint_from_weights


@dataclass(frozen=True)
class Touch:
    index: int
    kind: str
    price: float
    band: float
    order: bool = False

    def to_dict(self) -> dict[str, object]:
        return {
            "bar_index": self.index,
            "kind": self.kind,
            "price": self.price,
            "band": self.band,
            "order": self.order,
            "band_source": "newest_bar_snapshot",
            "confirmation": "intrabar_touch",
        }


def snapshot_touches(
    high: np.ndarray,
    low: np.ndarray,
    close: np.ndarray,
    h: float = FIRST_SCRIPT_H,
    mult: float = FIRST_SCRIPT_MULT,
) -> list[Touch]:
    """Illustrative OHLC touches. Not broker prints and not orders."""

    closes = np.asarray(close, dtype=np.float64)
    highs = np.asarray(high, dtype=np.float64)
    lows = np.asarray(low, dtype=np.float64)
    bands = nw_bands(closes, h, mult)
    residual = np.abs(closes - bands.estimate)
    weights = gaussian_weights(h, KERNEL_LENGTH)
    denominator = float(weights.sum())
    found: list[Touch] = []
    width = KERNEL_LENGTH - 2
    for index in range(width, closes.shape[0]):
        start = index - width
        window = residual[start:index]
        if window.shape[0] != width or not np.isfinite(window).all():
            continue
        history = closes[:index]
        kind, price, band = _touch_pair(
            history,
            float(highs[index]),
            float(lows[index]),
            weights,
            denominator,
            float(window.sum()),
            mult,
        )
        if kind is None:
            continue
        found.append(Touch(index=index, kind=kind, price=price, band=band))
    return found


def quote_touch(
    closed_closes: np.ndarray,
    closed_residual_sum: float,
    closed_residual_count: int,
    bid: float | None,
    ask: float | None,
    h: float = FIRST_SCRIPT_H,
    mult: float = FIRST_SCRIPT_MULT,
) -> dict[str, object]:
    """Buy if the ask reaches the lower band. Sell if the bid reaches the upper band.

    Missing bid or ask does not fall back to a last price. The touch is unavailable.
    """

    if bid is None or ask is None or not np.isfinite(bid) or not np.isfinite(ask) or ask < bid:
        return {"status": "spread_unknown", "buy": False, "sell": False, "order": False}
    weights = gaussian_weights(h, KERNEL_LENGTH)
    denominator = float(weights.sum())
    history = np.asarray(closed_closes, dtype=np.float64)
    buy = _reaches_lower(history, float(ask), weights, denominator, closed_residual_sum, closed_residual_count, mult)
    sell = _reaches_upper(history, float(bid), weights, denominator, closed_residual_sum, closed_residual_count, mult)
    if buy and sell:
        return {"status": "ambiguous", "buy": True, "sell": True, "order": False}
    if buy:
        return {"status": "buy_touch", "buy": True, "sell": False, "order": False}
    if sell:
        return {"status": "sell_touch", "buy": False, "sell": True, "order": False}
    return {"status": "none", "buy": False, "sell": False, "order": False}


def _touch_pair(
    history: np.ndarray,
    high: float,
    low: float,
    weights: np.ndarray,
    denominator: float,
    prior_sum: float,
    mult: float,
) -> tuple[str | None, float, float]:
    buy_band = _lower_at(history, low, weights, denominator, prior_sum, mult)
    sell_band = _upper_at(history, high, weights, denominator, prior_sum, mult)
    buy = np.isfinite(buy_band) and low <= buy_band
    sell = np.isfinite(sell_band) and high >= sell_band
    if buy and sell:
        return "ambiguous", low, float(buy_band)
    if buy:
        return "buy", low, float(buy_band)
    if sell:
        return "sell", high, float(sell_band)
    return None, 0.0, 0.0


def _lower_at(
    history: np.ndarray,
    price: float,
    weights: np.ndarray,
    denominator: float,
    prior_sum: float,
    mult: float,
) -> float:
    _estimate, _upper, lower = endpoint_from_weights(
        history, price, weights, denominator, prior_sum, KERNEL_LENGTH - 2, mult
    )
    return lower


def _upper_at(
    history: np.ndarray,
    price: float,
    weights: np.ndarray,
    denominator: float,
    prior_sum: float,
    mult: float,
) -> float:
    _estimate, upper, _lower = endpoint_from_weights(
        history, price, weights, denominator, prior_sum, KERNEL_LENGTH - 2, mult
    )
    return upper


def _reaches_lower(
    history: np.ndarray,
    price: float,
    weights: np.ndarray,
    denominator: float,
    prior_sum: float,
    prior_count: int,
    mult: float,
) -> bool:
    _estimate, _upper, lower = endpoint_from_weights(history, price, weights, denominator, prior_sum, prior_count, mult)
    return bool(np.isfinite(lower) and price <= lower)


def _reaches_upper(
    history: np.ndarray,
    price: float,
    weights: np.ndarray,
    denominator: float,
    prior_sum: float,
    prior_count: int,
    mult: float,
) -> bool:
    _estimate, upper, _lower = endpoint_from_weights(history, price, weights, denominator, prior_sum, prior_count, mult)
    return bool(np.isfinite(upper) and price >= upper)
