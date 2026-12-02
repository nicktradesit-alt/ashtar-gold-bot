"""High-frequency structure bot (Task R12; research, backtest only, no orders).

Direction from 1-hour structure, entries from 15-minute structure, executed on 5-minute bid/ask
bars. Everything is decided at a closed 15m bar and filled at the next 5m bar's open (buys at
the ask, sells at the bid).

1h direction (`dirn`): h1_flow (close beyond the latest confirmed 1h swing), ht (Nick Trades
HyperTrend on 1h), both (the two agree), or none.
15m trigger (`trig`), in the 1h direction:
  bos  - a 15m close breaks the latest confirmed 15m swing high (low for sells)
  hl   - a new confirmed 15m higher low (lower high for sells), price still above it
  flip - 15m order flow turns to the 1h direction
  any  - any of the three
Stop (`stop`): swing (beyond the latest 15m swing, kept between 0.5 and 3 x 15m ATR), or
1.0 / 1.5 x 15m ATR.
Exit (`exit`): fixed 1R / 1.5R / 2R target, `flip` (hold until 15m flow or the 1h direction
turns against the trade), or `flip2r` (whichever of flip or 2R comes first). Every trade also
closes after 24 hours. One position at a time; optional block of entries in UTC hours
0, 2, 8, 20 like the default bot.
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ict_study"))
import ict  # noqa: E402

BLOCKED = (0, 2, 8, 20)
MAX_HOLD_5M = 288


def _pivots(h: np.ndarray, lo: np.ndarray, k: int = 2):
    """Latest confirmed swing high/low known at each bar's close, plus the previous swing low/high."""

    n = h.shape[0]
    sh = np.full(n, np.nan)
    sl = np.full(n, np.nan)
    psl = np.full(n, np.nan)
    psh = np.full(n, np.nan)
    new_low = np.zeros(n, bool)
    new_high = np.zeros(n, bool)
    a = b = pa = pb = np.nan
    for i in range(n):
        j = i - k
        if j >= k:
            if h[j] == h[j - k : j + k + 1].max():
                pa, a = a, h[j]
                new_high[i] = True
            if lo[j] == lo[j - k : j + k + 1].min():
                pb, b = b, lo[j]
                new_low[i] = True
        sh[i], sl[i], psh[i], psl[i] = a, b, pa, pb
    return sh, sl, psh, psl, new_high, new_low


class Frames:
    def __init__(self, m: ict.Market) -> None:
        from ashtar_bot.indicators import hypertrend

        self.m = m
        kt, o, h, lo, c = ict._resample(m.t, m.o, m.h, m.lo, m.c, 15)
        self.kt, self.o, self.h, self.lo, self.c = kt, o, h, lo, c
        self.atr = ict._atr(h, lo, c)
        self.sh, self.sl, self.psh, self.psl, self.new_high, self.new_low = _pivots(h, lo)
        self.flow = ict._flow(h, lo, c)
        close_t = kt + 900
        # 5m bar that opens right when each 15m bar closes (the entry bar).
        self.entry5 = np.searchsorted(m.t, close_t, side="left")
        # 1h direction known at each 15m close (only fully closed 1h bars).
        ht_, _, hh, hl, hc = ict._resample(m.t, m.o, m.h, m.lo, m.c, 60)
        j = np.searchsorted(ht_ + 3600, close_t, side="right") - 1
        jj = np.maximum(j, 0)
        flow1 = np.where(j >= 0, ict._flow(hh, hl, hc)[jj], 0.0)
        ht1 = np.where(j >= 0, hypertrend(hh, hl, hc).direction.astype(float)[jj], 0.0)
        self.dirn = {"h1_flow": flow1, "ht": ht1, "both": np.where(flow1 == ht1, flow1, 0.0),
                     "none": np.ones_like(flow1)}
        self.hour = ((close_t // 3600) % 24).astype(int)
        # Map each 5m bar to the 15m bar that contains it (for structure exits at 15m closes).
        self.k_of5 = np.searchsorted(kt, m.t, side="right") - 1


def signals(F: Frames, *, dirn: str, trig: str, stop: str, block: bool) -> list[tuple[int, int, float, int]]:
    """(5m entry index, side, stop price, 15m index) for every trigger."""

    out = []
    d = F.dirn[dirn]
    n = F.kt.shape[0]
    for k in range(30, n - 1):
        e = F.entry5[k]
        if e >= F.m.n - 1 or not np.isfinite(F.atr[k]):
            continue
        if block and F.hour[k] in BLOCKED:
            continue
        sides = (1, -1) if dirn == "none" else ((int(d[k]),) if d[k] != 0 else ())
        for side in sides:
            hit = False
            if trig in ("bos", "any"):
                lvl = F.sh[k - 1] if side > 0 else F.sl[k - 1]
                prev = F.c[k - 1]
                if np.isfinite(lvl) and ((side > 0 and F.c[k] > lvl >= prev) or (side < 0 and F.c[k] < lvl <= prev)):
                    hit = True
            if trig in ("hl", "any") and not hit:
                if side > 0 and F.new_low[k] and F.sl[k] > F.psl[k] and F.c[k] > F.sl[k]:
                    hit = True
                if side < 0 and F.new_high[k] and F.sh[k] < F.psh[k] and F.c[k] < F.sh[k]:
                    hit = True
            if trig in ("flip", "any") and not hit:
                if F.flow[k] == side and F.flow[k - 1] != side:
                    hit = True
            if not hit:
                continue
            a = F.atr[k]
            if stop == "swing":
                lvl = F.sl[k] if side > 0 else F.sh[k]
                dist = (F.c[k] - lvl) * side + 0.1 * a if np.isfinite(lvl) else 1.5 * a
                dist = min(max(dist, 0.5 * a), 3.0 * a)
            else:
                dist = float(stop) * a
            sp = F.c[k] - side * dist
            out.append((int(e), side, float(sp), k))
    return out


def resolve(F: Frames, sig: tuple[int, int, float, int], exit_: str, dirn: str) -> ict.Outcome | None:
    m = F.m
    e, side, sp, k = sig
    fp = m.ask[e, 0] if side > 0 else m.bid[e, 0]
    dist = (fp - sp) * side
    if dist <= 0:
        return None
    rr = {"r1": 1.0, "r1.5": 1.5, "r2": 2.0, "flip2r": 2.0}.get(exit_)
    tp = fp + side * rr * dist if rr else None
    use_flip = exit_ in ("flip", "flip2r")
    d = F.dirn[dirn]
    end = min(e + MAX_HOLD_5M, m.n - 1)
    j = e
    while j <= end:
        lo_x = m.bid[j, 2] if side > 0 else m.ask[j, 2]
        hi_x = m.bid[j, 1] if side > 0 else m.ask[j, 1]
        if (side > 0 and lo_x <= sp) or (side < 0 and hi_x >= sp):
            return ict.Outcome(side, e, 0, e, j, float(fp), float(dist), float(sp))
        if tp is not None and ((side > 0 and hi_x >= tp) or (side < 0 and lo_x <= tp)):
            return ict.Outcome(side, e, 0, e, j, float(fp), float(dist), float(tp))
        if use_flip and j + 1 < m.n:
            kk = F.k_of5[j]
            closes_15m = j + 1 < m.n and F.k_of5[j + 1] != kk  # bar j is the last 5m bar of 15m bar kk
            if closes_15m and kk > k and (F.flow[kk] == -side or (dirn != "none" and d[kk] == -side)):
                xp = m.bid[j + 1, 0] if side > 0 else m.ask[j + 1, 0]
                return ict.Outcome(side, e, 0, e, j + 1, float(fp), float(dist), float(xp))
        j += 1
    xp = m.bid[end, 3] if side > 0 else m.ask[end, 3]
    return ict.Outcome(side, e, 0, e, end, float(fp), float(dist), float(xp))
