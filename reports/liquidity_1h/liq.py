"""1-hour liquidity reversal bot (Task R17; research only, no orders).

Idea (owner): find where the 1h chart reversed (1h swing highs/lows). Those turning points are
liquidity: stops sit just beyond them. When price runs through one and turns back, trade the
reversal and aim for a bigger target.

All on closed bars, executed on 15m bid/ask bars:
1. 1h swing highs/lows (fractal, k bars each side), usable once confirmed, still untouched,
   and no older than `lookback_days`.
2. Sweep: a 15m bar trades above an untouched 1h swing high (sell idea) or below an untouched
   1h swing low (buy idea). The level is then used up. The sweep extreme keeps updating.
3. Confirmation within `window` 15m bars:
   - reclaim: a 15m close back on the other side of the swept level, or
   - mss: a 15m close beyond the latest confirmed 15m swing in the reversal direction.
4. Entry at the next 15m bar's open. Stop beyond the sweep extreme + buf x 15m ATR.
5. Target: 2R / 3R / 4R, or the nearest untouched 1h liquidity on the other side (at least
   1.5R), or `trail`: hold until a 1h close breaks the latest 1h swing against the trade.
   Max hold 5 days.
6. Optional bias: only trade with the 4h order flow, or with the 1h+4h HyperTrend.
"""

from __future__ import annotations

from dataclasses import dataclass

import ict
import numpy as np

MAX_HOLD = 5 * 96


@dataclass(frozen=True)
class Cfg:
    k: int = 2
    lookback_days: int = 5
    confirm: str = "reclaim"
    window: int = 8
    buf: float = 0.2
    target: str = "r3"
    bias: str = "none"


class H1:
    """1h bars and pivots mapped onto the 15m series."""

    def __init__(self, m: ict.Market, k: int) -> None:
        kt, o, h, lo, c = ict._resample(m.t, m.o, m.h, m.lo, m.c, 60)
        self.kt, self.h, self.lo, self.c = kt, h, lo, c
        n = kt.shape[0]
        # pivot j confirmed when bar j+k closes -> usable from the 15m bar opening at kt[j+k]+3600
        self.highs: list[tuple[int, float, int]] = []  # (usable_from_t, level, pivot_t)
        self.lows: list[tuple[int, float, int]] = []
        for j in range(k, n - k):
            if h[j] == h[j - k : j + k + 1].max():
                self.highs.append((int(kt[j + k] + 3600), float(h[j]), int(kt[j])))
            if lo[j] == lo[j - k : j + k + 1].min():
                self.lows.append((int(kt[j + k] + 3600), float(lo[j]), int(kt[j])))
        # 1h structure break flags known at each 1h close (for trailing exits)
        self.flow = ict._flow(h, lo, c, k)
        self.close_t = kt + 3600


def pivots15(m: ict.Market) -> tuple[np.ndarray, np.ndarray]:
    return m.ph, m.pl  # latest confirmed 15m swing (k=2) known at each bar's close


def find_trades(m: ict.Market, h1: H1, cfg: Cfg) -> list[ict.Outcome]:
    t, n = m.t, m.n
    bias = None if cfg.bias == "none" else m.bias[cfg.bias]
    look = cfg.lookback_days * 86400
    hi_i = lo_i = 0
    live_hi: list[tuple[float, int]] = []  # (level, pivot_t) untouched
    live_lo: list[tuple[float, int]] = []
    # h1 flow known at a 15m bar's open: last 1h bar closed by then
    j1 = np.searchsorted(h1.close_t, t, side="right") - 1
    flow1 = np.where(j1 >= 0, h1.flow[np.maximum(j1, 0)], 0.0)
    outs: list[ict.Outcome] = []
    pending: list[dict] = []
    busy_until = -1
    i = 50
    while i < n - 1:
        while hi_i < len(h1.highs) and h1.highs[hi_i][0] <= t[i]:
            live_hi.append((h1.highs[hi_i][1], h1.highs[hi_i][2]))
            hi_i += 1
        while lo_i < len(h1.lows) and h1.lows[lo_i][0] <= t[i]:
            live_lo.append((h1.lows[lo_i][1], h1.lows[lo_i][2]))
            lo_i += 1
        live_hi = [x for x in live_hi if t[i] - x[1] <= look]
        live_lo = [x for x in live_lo if t[i] - x[1] <= look]
        a = m.atr[i]
        # sweeps on this bar (bar i closed): sell idea above highs, buy idea below lows
        swept_hi = [x for x in live_hi if m.h[i] > x[0]]
        if swept_hi:
            live_hi = [x for x in live_hi if m.h[i] <= x[0]]
            pending.append({"side": -1, "level": max(x[0] for x in swept_hi), "ext": m.h[i], "start": i})
        swept_lo = [x for x in live_lo if m.lo[i] < x[0]]
        if swept_lo:
            live_lo = [x for x in live_lo if m.lo[i] >= x[0]]
            pending.append({"side": 1, "level": min(x[0] for x in swept_lo), "ext": m.lo[i], "start": i})
        # confirmations at bar i close
        keep = []
        fired = None
        for p in pending:
            side = p["side"]
            p["ext"] = max(p["ext"], m.h[i]) if side < 0 else min(p["ext"], m.lo[i])
            if i - p["start"] > cfg.window:
                continue
            if cfg.confirm == "reclaim":
                ok = (m.c[i] < p["level"]) if side < 0 else (m.c[i] > p["level"])
            else:
                ref = m.pl[i - 1] if side < 0 else m.ph[i - 1]
                ok = np.isfinite(ref) and ((m.c[i] < ref) if side < 0 else (m.c[i] > ref))
            if ok and fired is None:
                fired = p
            elif not ok:
                keep.append(p)
        pending = keep
        if fired is None or i + 1 <= busy_until or not np.isfinite(a):
            i += 1
            continue
        side = fired["side"]
        if bias is not None and bias[i + 1] != side:
            i += 1
            continue
        e = i + 1
        fp = float(m.ask[e, 0] if side > 0 else m.bid[e, 0])
        sp = fired["ext"] - side * cfg.buf * a
        dist = (fp - sp) * side
        if dist <= 0.3 * a or dist > 6 * a:
            i += 1
            continue
        tp = None
        if cfg.target.startswith("r"):
            tp = fp + side * float(cfg.target[1:]) * dist
        elif cfg.target == "opp":
            pool = [x[0] for x in (live_lo if side < 0 else live_hi)]
            cands = [lv for lv in pool if (lv - fp) * side >= 1.5 * dist]
            if not cands:
                i += 1
                continue
            tp = min(cands, key=lambda lv: abs(lv - fp))
        out = _walk(m, e, side, fp, sp, dist, tp, cfg.target == "trail", flow1)
        if out is not None:
            outs.append(out)
            busy_until = out.exit
        i += 1
    return outs


def _walk(m: ict.Market, e: int, side: int, fp: float, sp: float, dist: float, tp: float | None,
          trail: bool, flow1: np.ndarray) -> ict.Outcome | None:
    end = min(e + MAX_HOLD, m.n - 1)
    for j in range(e, end + 1):
        lo_x = m.bid[j, 2] if side > 0 else m.ask[j, 2]
        hi_x = m.bid[j, 1] if side > 0 else m.ask[j, 1]
        if (side > 0 and lo_x <= sp) or (side < 0 and hi_x >= sp):
            return ict.Outcome(side, e, 0, e, j, fp, dist, sp)
        if tp is not None and j > e and ((side > 0 and hi_x >= tp) or (side < 0 and lo_x <= tp)):
            return ict.Outcome(side, e, 0, e, j, fp, dist, tp)
        if trail and j > e and j + 1 <= end and flow1[j + 1] == -side and flow1[j] != -side:
            xp = m.bid[j + 1, 0] if side > 0 else m.ask[j + 1, 0]
            return ict.Outcome(side, e, 0, e, j + 1, fp, dist, float(xp))
    xp = m.bid[end, 3] if side > 0 else m.ask[end, 3]
    return ict.Outcome(side, e, 0, e, end, fp, dist, float(xp))
