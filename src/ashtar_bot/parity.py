"""Compare a broker's M5 bars with Dukascopy M5 bars for the same window.

Answers three questions before the bot is trusted on a broker's feed:
1. Is the broker's bar stamp ``t`` the bar's open or its close? (Whichever shift
   lines the closes up better.)
2. How far apart are the prices? (Median and 95th percentile of the close gap.)
3. Do the strategy's snapshot touches land on the same bars?
"""

from __future__ import annotations

import numpy as np

from ashtar_bot.touch import snapshot_touches

M5_SECONDS = 300


def compare_m5(
    broker_bars: list[dict[str, object]],
    reference_time: np.ndarray,
    reference_ohlc: np.ndarray,
    *,
    tick: float = 0.01,
) -> dict[str, object]:
    broker_time = np.array([int(str(bar["t"])) // 1000 for bar in broker_bars], dtype=np.int64)
    broker_ohlc = np.array(
        [[float(str(bar[key])) for key in ("o", "h", "l", "c")] for bar in broker_bars], dtype=np.float64
    )
    reference_time = np.asarray(reference_time, dtype=np.int64)
    reference_ohlc = np.asarray(reference_ohlc, dtype=np.float64)
    fits: dict[str, dict[str, object]] = {}
    for label, shift in (("t_is_open", 0), ("t_is_close", -M5_SECONDS)):
        fits[label] = _fit(broker_time + shift, broker_ohlc, reference_time, reference_ohlc, tick)
    usable = [label for label, fit in fits.items() if int(str(fit["matched"])) > 0]
    if not usable:
        return {"ok": False, "reason": "no_overlapping_bars", "fits": fits}
    best = min(usable, key=lambda label: float(str(fits[label]["median_close_gap"])))
    chosen = fits[best]
    return {
        "ok": True,
        "stamp_meaning": best,
        "stamp_confident": len(usable) == 2
        and float(str(fits[best]["median_close_gap"])) * 2 < float(str(fits[_other(best)]["median_close_gap"])),
        **{key: value for key, value in chosen.items() if key != "_aligned"},
        "fits": {label: {k: v for k, v in fit.items() if k != "_aligned"} for label, fit in fits.items()},
    }


def _other(label: str) -> str:
    return "t_is_close" if label == "t_is_open" else "t_is_open"


def _fit(
    broker_time: np.ndarray,
    broker_ohlc: np.ndarray,
    reference_time: np.ndarray,
    reference_ohlc: np.ndarray,
    tick: float,
) -> dict[str, object]:
    common, broker_index, reference_index = np.intersect1d(broker_time, reference_time, return_indices=True)
    matched = int(common.shape[0])
    if matched == 0:
        return {"matched": 0, "median_close_gap": float("inf")}
    b = broker_ohlc[broker_index]
    r = reference_ohlc[reference_index]
    close_gap = np.abs(b[:, 3] - r[:, 3])
    result: dict[str, object] = {
        "matched": matched,
        "broker_only": int(broker_time.shape[0] - matched),
        "median_close_gap": round(float(np.median(close_gap)), 4),
        "p95_close_gap": round(float(np.percentile(close_gap, 95)), 4),
        "median_close_gap_ticks": round(float(np.median(close_gap)) / tick, 1),
        "mean_signed_close_gap": round(float(np.mean(b[:, 3] - r[:, 3])), 4),
    }
    if matched > 1100:
        broker_touches = {t.index: t.kind for t in snapshot_touches(b[:, 1], b[:, 2], b[:, 3])}
        reference_touches = {t.index: t.kind for t in snapshot_touches(r[:, 1], r[:, 2], r[:, 3])}
        both = {i for i in broker_touches if reference_touches.get(i) == broker_touches[i]}
        result.update(
            broker_touches=len(broker_touches),
            reference_touches=len(reference_touches),
            same_bar_same_side=len(both),
            touch_agreement=round(len(both) / max(1, len(set(broker_touches) | set(reference_touches))), 3),
        )
    else:
        result["touch_check"] = "needs more than 1100 overlapping bars"
    return result
