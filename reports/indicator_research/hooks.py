"""Turn a candidate's gate / exit / stop description into run_bidask_backtest research hooks.

A gate is a list of (kind, params) pairs; their per-bar risk multipliers are multiplied together.
All inputs come from features.build(), which only uses bars that closed before the entry bar.
"""
from __future__ import annotations

import numpy as np

ONE = 1.0


def _sides(buy: np.ndarray, sell: np.ndarray) -> dict[str, np.ndarray]:
    return {"buy": np.where(buy, ONE, 0.0), "sell": np.where(sell, ONE, 0.0)}


def _finite(*arrays: np.ndarray) -> np.ndarray:
    ok = np.ones(arrays[0].shape[0], dtype=bool)
    for a in arrays:
        ok &= np.isfinite(a)
    return ok


def one_gate(kind: str, p: dict, F: dict[str, np.ndarray]) -> dict[str, np.ndarray]:
    n = F["close"].shape[0]
    ones = np.ones(n)
    c, atr = F["close"], F["atr"]
    if kind == "ema":  # fast > slow for buys, fast < slow for sells
        v = F[f"ema{p['f']}_{p['s']}_{p['tf']}"]
        return _sides(v > 0, v < 0)
    if kind == "trend_agree":  # Supertrend / MACD histogram sign with (or against) the side
        v = F[p["key"]]
        sign = 1 if p.get("with", True) else -1
        return _sides(sign * v > 0, sign * v < 0)
    if kind == "max":  # allow when key < thr (both sides)
        ok = (F[p["key"]] < p["thr"]) | ~np.isfinite(F[p["key"]]) if p.get("pass_nan") else F[p["key"]] < p["thr"]
        return _sides(ok, ok)
    if kind == "min":
        ok = F[p["key"]] >= p["thr"]
        return _sides(ok, ok)
    if kind == "range":
        v = F[p["key"]]
        ok = (v >= p["lo"]) & (v < p["hi"])
        return _sides(ok, ok)
    if kind == "osc":  # oscillator confirmation: buys need v <= lo, sells v >= hi
        v = F[p["key"]]
        return _sides(v <= p["lo"], v >= p["hi"])
    if kind == "stretch":  # previous close beyond a level by k x ATR (buys below `lo_key`, sells above `hi_key`)
        k = p.get("k", 0.0)
        return _sides(c <= F[p["lo_key"]] + k * atr, c >= F[p["hi_key"]] - k * atr)
    if kind == "side_of":  # buys below level, sells above (mean reversion), or the reverse with trend=True
        lvl = F[p["key"]]
        k = p.get("k", 0.0)
        if p.get("trend"):
            return _sides(c >= lvl + k * atr, c <= lvl - k * atr)
        return _sides(c <= lvl - k * atr, c >= lvl + k * atr)
    if kind == "ichimoku":
        top, bot, hc = F[f"ichi_top_{p['tf']}"], F[f"ichi_bot_{p['tf']}"], F[f"close_{p['tf']}"]
        ok = _finite(top, bot, hc)
        if p["mode"] == "with":
            return _sides(ok & (hc > top), ok & (hc < bot))
        if p["mode"] == "not_inside":
            out = ok & ((hc > top) | (hc < bot))
            return _sides(out, out)
        return _sides(ok & (hc < bot), ok & (hc > top))  # against: buy below cloud
    if kind == "block_hours":
        ok = ~np.isin(F["hour"], np.array(p["hours"], dtype=float))
        return _sides(ok, ok)
    if kind == "block_weekdays":
        ok = ~np.isin(F["weekday"], np.array(p["days"], dtype=float))
        return _sides(ok, ok)
    if kind == "news":
        ok = (F["min_to_next_release"] >= p["before"]) & (F["min_since_release"] >= p["after"])
        return _sides(ok, ok)
    if kind == "ct_only_if":  # counter-trend entries need the condition, with-trend unchanged
        inner = one_gate(p["gate"][0], p["gate"][1], F)
        return {"buy": ones, "sell": ones, "buy_ct": inner["buy"], "sell_ct": inner["sell"]}
    if kind == "trend_only_if":  # with-trend entries need the condition, counter-trend unchanged
        inner = one_gate(p["gate"][0], p["gate"][1], F)
        return {"buy": inner["buy"], "sell": inner["sell"], "buy_ct": ones, "sell_ct": ones}
    if kind == "scale_if":  # risk x scale when the inner gate passes, else x 1 (or else_scale)
        inner = one_gate(p["gate"][0], p["gate"][1], F)
        s, e = p["scale"], p.get("else", ONE)
        out = {k: np.where(v > 0, s, e) for k, v in inner.items()}
        return out
    if kind == "trend_scale":  # with-trend risk multiplier (counter-trend keeps the engine's half)
        return {"buy": ones * p["scale"], "sell": ones * p["scale"], "buy_ct": ones, "sell_ct": ones}
    raise ValueError(f"unknown gate {kind}")


def gate_arrays(gates: list, F: dict[str, np.ndarray]) -> dict[str, np.ndarray] | None:
    if not gates:
        return None
    n = F["close"].shape[0]
    out = {k: np.ones(n) for k in ("buy", "sell", "buy_ct", "sell_ct")}
    for kind, params in gates:
        g = one_gate(kind, params, F)
        out["buy"] *= g["buy"]
        out["sell"] *= g["sell"]
        out["buy_ct"] *= g.get("buy_ct", g["buy"])
        out["sell_ct"] *= g.get("sell_ct", g["sell"])
    return out


def exit_arrays(spec: dict | None, F: dict[str, np.ndarray]) -> tuple[np.ndarray, np.ndarray] | None:
    if not spec:
        return None
    c = F["now_close"]
    if spec["kind"] == "midline":  # NWE causal midline reached at the bar close
        mid = F["now_mid"]
        return (np.isfinite(mid) & (c >= mid)), (np.isfinite(mid) & (c <= mid))
    if spec["kind"] == "rsi":
        r = F["now_rsi"]
        return r >= spec["hi"], r <= 100 - spec["hi"]
    raise ValueError(spec["kind"])


def stop_arrays(spec: dict | None, F: dict[str, np.ndarray]) -> tuple[np.ndarray, np.ndarray] | None:
    if not spec:
        return None
    n, buf = spec["n"], spec.get("buffer", 0.25)
    return F[f"swing_lo{n}"] - buf * F["atr"], F[f"swing_hi{n}"] + buf * F["atr"]


def hooks(cand: dict, F: dict[str, np.ndarray]) -> dict[str, object]:
    out: dict[str, object] = {}
    g = gate_arrays(cand.get("gates", []), F)
    if g is not None:
        out["entry_gate"] = g
    e = exit_arrays(cand.get("exit"), F)
    if e is not None:
        out["exit_signal"] = e
    s = stop_arrays(cand.get("stop"), F)
    if s is not None:
        out["stop_level_at"] = s
        out["stop_clip_atr"] = tuple(cand["stop"].get("clip", (0.75, 3.0)))
    return out
