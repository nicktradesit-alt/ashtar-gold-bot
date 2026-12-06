"""S2 London-to-NY session continuation (research only, no orders).

One trade a day at most. Signal = how far gold moved from `start_h` NY to 09:30 NY, scaled by the mean
absolute size of that same move over the previous 20 days. If it is at least `k` times normal, trade the
same way from the 09:30 NY bar open to `exit_h` NY. Stop = sl_mult x 1h ATR(14); target = 2.5 x stop;
both fixed at entry. Prices: buys at the ask, sells at the bid, 15m bars. Only data closed before entry is used.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "ict_study"), str(ROOT / "ema_grid"), str(ROOT / "indicator_research")]
import ict  # noqa: E402

ENTRY_H = 9.5
TP_R = 2.5
LOOKBACK = 20


@dataclass(frozen=True)
class Cfg:
    start_h: float = 3.0
    k: float = 1.0
    sl_mult: float = 1.5
    exit_h: float = 15.5


def find_trades(m: ict.Market, cfg: Cfg) -> list[ict.Outcome]:
    kt, _, kh, kl, kc = ict._resample(m.t, m.o, m.h, m.lo, m.c, 60)
    atr1 = ict._atr(kh, kl, kc)
    close_t = kt + 3600
    # index of the bar at each (trading day, NY hour)
    where: dict[tuple[int, float], int] = {}
    for i in range(m.n):
        if m.nyh[i] < 17.0:
            where[(int(m.day[i]), float(m.nyh[i]))] = i
    days = sorted({d for d, _ in where})
    hist: list[float] = []
    spreads: list[float] = []
    outs: list[ict.Outcome] = []
    for d in days:
        i0 = where.get((d, cfg.start_h))
        ie = where.get((d, ENTRY_H))
        ix = where.get((d, cfg.exit_h))
        if ie is None or i0 is None or ix is None or ie < 1 or ix <= ie:
            continue
        gap_in = m.t[ie] - m.t[i0] != int((ENTRY_H - cfg.start_h) * 3600)
        gap_out = m.t[ix] - m.t[ie] != int((cfg.exit_h - ENTRY_H) * 3600)
        if gap_in or gap_out:
            continue  # a data gap inside the window: no trade, no history
        r = float(m.c[ie - 1] - m.o[i0])
        spr = float(m.ask[ie, 0] - m.bid[ie, 0])
        j = int(np.searchsorted(close_t, m.t[ie], side="right")) - 1
        a1 = atr1[j] if j >= 0 else np.nan
        ok_hist = len(hist) >= 10
        norm = float(np.mean(np.abs(hist[-LOOKBACK:]))) if ok_hist else 0.0
        spread_ok = len(spreads) < 10 or spr <= 3 * float(np.median(spreads[-LOOKBACK:]))
        hist.append(r)
        spreads.append(spr)
        if not ok_hist or norm <= 0 or not np.isfinite(a1) or not spread_ok or abs(r) < cfg.k * norm:
            continue
        side = 1 if r > 0 else -1
        fp = float(m.ask[ie, 0] if side > 0 else m.bid[ie, 0])
        dist = cfg.sl_mult * float(a1)
        sp = fp - side * dist
        tp = fp + side * TP_R * dist
        xp, xi = None, ix
        for jj in range(ie, ix):
            lo_x = m.bid[jj, 2] if side > 0 else m.ask[jj, 2]
            hi_x = m.bid[jj, 1] if side > 0 else m.ask[jj, 1]
            if (side > 0 and lo_x <= sp) or (side < 0 and hi_x >= sp):
                xp, xi = sp, jj
                break
            if jj > ie and ((side > 0 and hi_x >= tp) or (side < 0 and lo_x <= tp)):
                xp, xi = tp, jj
                break
        if xp is None:
            xp = float(m.bid[ix, 0] if side > 0 else m.ask[ix, 0])
        outs.append(ict.Outcome(side, d, 0, ie, xi, fp, dist, float(xp)))
    return outs
