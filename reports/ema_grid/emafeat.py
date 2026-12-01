"""EMA feature grid for the gold-bot research (backtest only, no broker).

Every feature is aligned to an entry bar that opens at time T and uses only bars that had fully
closed by T (no look-ahead). Features come from 5-minute mid prices (bid+ask)/2 resampled to
5m, 15m, 1h and 4h. "Price" is the close of the last closed 5-minute bar.

A condition is a named rule that returns (buy_ok, sell_ok) arrays over the entry bars. Direction
words are relative to the trade: "with" = the EMA feature points the way of the trade, "against"
= the opposite. When a feature is not yet defined (EMA warm-up) the condition passes (no filter).
"""

from __future__ import annotations

import sys
import warnings
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "indicator_research"))
import ta  # noqa: E402

warnings.filterwarnings("ignore", category=RuntimeWarning)

LENGTHS = (8, 9, 13, 20, 21, 25, 34, 50, 55, 89, 100, 144, 170, 200, 233, 377, 610, 1585)
TFS = (5, 15, 60, 240)
PAIRS = (
    (8, 21), (9, 21), (13, 34), (20, 50), (21, 55), (25, 50), (34, 89), (50, 100),
    (50, 200), (55, 144), (89, 233), (100, 170), (144, 233), (170, 610), (200, 610), (610, 1585),
)  # fmt: skip
NEAR = (0.5, 1.0)
FAR = 2.0
SCORE_T = (0.2, 0.4, 0.6, 0.8)
SLOPE_BARS = 5
CROSS_BARS = 3
COMPRESS_SET = (8, 9, 13, 20, 21, 25, 34, 50, 55)


def _resample(t5: np.ndarray, o: np.ndarray, h: np.ndarray, lo: np.ndarray, c: np.ndarray, minutes: int):
    if minutes == 5:
        return t5, o, h, lo, c
    sec = minutes * 60
    bucket = t5 - t5 % sec
    keys, first = np.unique(bucket, return_index=True)
    last = np.append(first[1:], t5.shape[0]) - 1
    return keys, o[first], np.maximum.reduceat(h, first), np.minimum.reduceat(lo, first), c[last]


def _shift(x: np.ndarray, k: int) -> np.ndarray:
    out = np.full_like(x, np.nan)
    out[k:] = x[:-k]
    return out


class Features:
    """Numeric EMA features for one instrument, aligned to a series of entry-bar open times."""

    def __init__(self, t5: np.ndarray, bid5: np.ndarray, ask5: np.ndarray, entry_times: np.ndarray) -> None:
        mid = (bid5 + ask5) / 2
        o, h, lo, c = mid[:, 0], mid[:, 1], mid[:, 2], mid[:, 3]
        T = entry_times.astype(np.int64)
        self.n = T.shape[0]
        i5 = np.searchsorted(t5 + 300, T, side="right") - 1
        self.price = np.where(i5 >= 0, c[np.maximum(i5, 0)], np.nan)
        self.ema: dict[tuple[int, int], np.ndarray] = {}
        self.dist: dict[tuple[int, int], np.ndarray] = {}
        self.slope: dict[tuple[int, int], np.ndarray] = {}
        self.bounce: dict[tuple[int, int], tuple[np.ndarray, np.ndarray]] = {}
        self.pair: dict[tuple[int, int, int], np.ndarray] = {}
        self.cross: dict[tuple[int, int, int], tuple[np.ndarray, np.ndarray]] = {}
        self.score: dict[int, np.ndarray] = {}
        self.order: dict[int, np.ndarray] = {}
        self.comp: dict[int, np.ndarray] = {}
        for tf in TFS:
            kt, ko, kh, kl, kc = _resample(t5, o, h, lo, c, tf)
            idx = np.searchsorted(kt + tf * 60, T, side="right") - 1
            ok = idx >= 0
            ii = np.maximum(idx, 0)

            def al(x: np.ndarray, ok: np.ndarray = ok, ii: np.ndarray = ii) -> np.ndarray:
                return np.where(ok, x[ii], np.nan)

            atr = ta.atr(kh, kl, kc, 14)
            atr_al = al(atr)
            E = {L: ta.ema(kc, L) for L in LENGTHS}
            for L, e in E.items():
                ea = al(e)
                self.ema[(tf, L)] = ea
                self.dist[(tf, L)] = (self.price - ea) / atr_al
                self.slope[(tf, L)] = al((e - _shift(e, SLOPE_BARS)) / atr)
                fin = np.isfinite(e)
                bull = fin & (kl <= e) & (kc > e)
                bear = fin & (kh >= e) & (kc < e)
                self.bounce[(tf, L)] = (al(bull.astype(float)) == 1, al(bear.astype(float)) == 1)
            for a, b in PAIRS:
                d = E[a] - E[b]
                self.pair[(tf, a, b)] = al(d)
                sg = np.sign(d)
                prev_neg = np.zeros_like(d, dtype=bool)
                prev_pos = np.zeros_like(d, dtype=bool)
                for k in range(1, CROSS_BARS + 1):
                    s = _shift(sg, k)
                    prev_neg |= s < 0
                    prev_pos |= s > 0
                self.cross[(tf, a, b)] = (al(((sg > 0) & prev_neg).astype(float)) == 1,
                                          al(((sg < 0) & prev_pos).astype(float)) == 1)  # fmt: skip
            above = np.stack([self.price > self.ema[(tf, L)] for L in LENGTHS], axis=1)
            valid = np.stack([np.isfinite(self.ema[(tf, L)]) for L in LENGTHS], axis=1)
            nv = valid.sum(axis=1)
            self.score[tf] = np.where(nv >= len(LENGTHS) // 2, (above & valid).sum(axis=1) / np.maximum(nv, 1), np.nan)
            ordered = np.stack([E[LENGTHS[j]] > E[LENGTHS[j + 1]] for j in range(len(LENGTHS) - 1)], axis=1)
            ovalid = np.stack([np.isfinite(E[LENGTHS[j + 1]]) for j in range(len(LENGTHS) - 1)], axis=1)
            onv = ovalid.sum(axis=1)
            frac = np.where(onv >= (len(LENGTHS) - 1) // 2, (ordered & ovalid).sum(axis=1) / np.maximum(onv, 1), np.nan)
            self.order[tf] = al(frac)
            stack = np.stack([E[L] for L in COMPRESS_SET], axis=1)
            spread = (np.nanmax(stack, axis=1) - np.nanmin(stack, axis=1)) / atr
            per_day = 24 * 60 // tf
            self.comp[tf] = al(ta.rolling_percentile(spread, max(10 * per_day, 30)))

    # ---- conditions ---------------------------------------------------------------------------
    def cond(self, name: str) -> tuple[np.ndarray, np.ndarray]:
        """(buy_ok, sell_ok) for a condition name. '&' joins conditions (all must pass)."""
        if "&" in name:
            parts = [self.cond(p) for p in name.split("&")]
            b = np.logical_and.reduce([p[0] for p in parts])
            s = np.logical_and.reduce([p[1] for p in parts])
            return b, s
        f = name.split("|")
        kind, tf = f[0], int(f[1])
        if kind in ("side", "slope"):
            L, pol = int(f[2]), f[3]
            v = self.dist[(tf, L)] if kind == "side" else self.slope[(tf, L)]
            return _signed(v, pol)
        if kind == "near":
            v = np.abs(self.dist[(tf, int(f[2]))])
            return _neutral(v, v <= float(f[3]))
        if kind == "far":
            v = np.abs(self.dist[(tf, int(f[2]))])
            return _neutral(v, v >= FAR)
        if kind == "pair":
            a, b = (int(x) for x in f[2].split("-"))
            return _signed(self.pair[(tf, a, b)], f[3])
        if kind == "cross":
            a, b = (int(x) for x in f[2].split("-"))
            bull, bear = self.cross[(tf, a, b)]
            return bull, bear
        if kind == "bounce":
            bull, bear = self.bounce[(tf, int(f[2]))]
            return bull, bear
        if kind in ("score", "order"):
            v = self.score[tf] if kind == "score" else self.order[tf]
            t = float(f[3])
            fin = np.isfinite(v)
            vb, vs = v, 1 - v
            if f[2] == "ge":
                return ~fin | (vb >= t), ~fin | (vs >= t)
            return ~fin | (vb <= t), ~fin | (vs <= t)
        if kind == "comp":
            v = self.comp[tf]
            return _neutral(v, v <= 0.3 if f[2] == "lo" else v >= 0.7)
        raise ValueError(name)

    def defined(self, name: str) -> np.ndarray:
        """True where every feature the condition reads is defined."""
        out = np.ones(self.n, dtype=bool)
        for part in name.split("&"):
            f = part.split("|")
            kind, tf = f[0], int(f[1])
            if kind in ("side", "near", "far", "bounce"):
                out &= np.isfinite(self.dist[(tf, int(f[2]))])
            elif kind == "slope":
                out &= np.isfinite(self.slope[(tf, int(f[2]))])
            elif kind in ("pair", "cross"):
                a, b = (int(x) for x in f[2].split("-"))
                out &= np.isfinite(self.pair[(tf, a, b)])
            elif kind == "score":
                out &= np.isfinite(self.score[tf])
            elif kind == "order":
                out &= np.isfinite(self.order[tf])
            elif kind == "comp":
                out &= np.isfinite(self.comp[tf])
        return out

    def nearest(self, tf: int) -> np.ndarray:
        """Length of the EMA closest to price on a timeframe (0 where undefined)."""
        d = np.stack([np.abs(self.dist[(tf, L)]) for L in LENGTHS], axis=1)
        d = np.where(np.isfinite(d), d, np.inf)
        j = np.argmin(d, axis=1)
        return np.where(np.isfinite(d.min(axis=1)), np.array(LENGTHS)[j], 0)


def _signed(v: np.ndarray, pol: str) -> tuple[np.ndarray, np.ndarray]:
    fin = np.isfinite(v)
    if pol == "with":
        return ~fin | (v > 0), ~fin | (v < 0)
    return ~fin | (v < 0), ~fin | (v > 0)


def _neutral(v: np.ndarray, mask: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    m = ~np.isfinite(v) | mask
    return m, m


def all_conditions() -> list[str]:
    out: list[str] = []
    for tf in TFS:
        for L in LENGTHS:
            out += [f"side|{tf}|{L}|with", f"side|{tf}|{L}|against", f"slope|{tf}|{L}|with", f"slope|{tf}|{L}|against"]
            out += [f"near|{tf}|{L}|{x}" for x in NEAR] + [f"far|{tf}|{L}", f"bounce|{tf}|{L}"]
        for a, b in PAIRS:
            out += [f"pair|{tf}|{a}-{b}|with", f"pair|{tf}|{a}-{b}|against", f"cross|{tf}|{a}-{b}"]
        for t in SCORE_T:
            out += [f"score|{tf}|ge|{t}", f"score|{tf}|le|{t}", f"order|{tf}|ge|{t}", f"order|{tf}|le|{t}"]
        out += [f"comp|{tf}|lo", f"comp|{tf}|hi"]
    return out
