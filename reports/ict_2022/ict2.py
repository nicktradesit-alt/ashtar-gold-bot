"""ICT pieces not covered by R11/R14/R15 (Task R16; research only, no orders).

- 2022 Mentorship London range: the high/low from NY midnight to 03:00 NY is the liquidity
  to raid (liquidity "mid_lon", usable from 03:00 to 17:00 NY that day).
- Macros: trades only when the sweep happens in one of the commonly listed macro windows
  (NY time): 02:33-03:00, 04:03-04:30, 08:50-09:10, 09:50-10:10, 10:50-11:10, 11:50-12:10,
  13:10-13:40, 15:15-15:45 (killzone "macro").
- Premium / discount: buys only below and sells only above a reference - the NY midnight
  opening price ("mo") or the middle of the last 20 / 40 / 60 completed days' range
  (IPDA data ranges, "ipda20/40/60").
- Unicorn: the entry zone is where the FVG overlaps the breaker (the last up-close candle
  before the swing high that the sweep leg came from, for buys; mirrored for sells). Setups
  without an overlap are dropped.

Everything is read from closed bars only.
"""

from __future__ import annotations

import ict
import numpy as np

ict.KILLZONES["macro"] = ((2.55, 3.0), (4.05, 4.5), (8.8333, 9.1667), (9.8333, 10.1667), (10.8333, 11.1667),
                          (11.8333, 12.1667), (13.1667, 13.6667), (15.25, 15.75))


def add_levels(m: ict.Market) -> None:
    n = m.n
    # NY calendar date (midnight-based) for each bar.
    cal = m.day - np.where(m.nyh >= 17.0, 1, 0)
    m.mid_open = np.full(n, np.nan)
    m.ml_hi = np.full(n, np.nan)
    m.ml_lo = np.full(n, np.nan)
    cur, mo, hi, lo = None, np.nan, -np.inf, np.inf
    for i in range(n):
        if cal[i] != cur and m.nyh[i] < 17.0:
            cur, mo, hi, lo = cal[i], np.nan, -np.inf, np.inf
        h = m.nyh[i]
        if h < 17.0:
            if np.isnan(mo):
                mo = m.o[i]
            if h < 3.0:
                hi, lo = max(hi, m.h[i]), min(lo, m.lo[i])
            elif np.isfinite(hi):
                m.ml_hi[i], m.ml_lo[i] = hi, lo
            m.mid_open[i] = mo
    days, first = np.unique(m.day, return_index=True)
    dh = np.maximum.reduceat(m.h, first)
    dl = np.minimum.reduceat(m.lo, first)
    di = np.searchsorted(days, m.day)
    m.ipda_mid = {}
    for look in (20, 40, 60):
        mids = np.full(len(days), np.nan)
        for k in range(look, len(days)):
            mids[k] = (dh[k - look : k].max() + dl[k - look : k].min()) / 2
        m.ipda_mid[look] = mids[di]


def find_setups(m: ict.Market, *, bias: str, kz: str, liq: str, unicorn: bool, pd: str,
                disp: float = 0.8) -> list[ict.Setup]:
    kzi = m.kz_index(kz)
    b = m.bias[bias]
    h, lo, c, o = m.h, m.lo, m.c, m.o
    setups: list[ict.Setup] = []
    for side in (1, -1):
        taken: set = set()
        i = 30
        while i < m.n - 2:
            if kzi[i] < 0 or not np.isfinite(m.atr[i]) or (b is not None and b[i] != side):
                i += 1
                continue
            levels = []
            if liq in ("mid_lon", "all"):
                levels.append(("ml", m.ml_lo[i] if side > 0 else m.ml_hi[i]))
            if liq == "all":
                levels.append(("asia", m.asia_lo[i] if side > 0 else m.asia_hi[i]))
                levels.append(("pd", m.pdl[i] if side > 0 else m.pdh[i]))
                pi = m.pl_i[i - 1] if side > 0 else m.ph_i[i - 1]
                if pi >= i - 36:
                    levels.append((f"sw{pi}", m.pl[i - 1] if side > 0 else m.ph[i - 1]))
            hit = None
            for kind, lvl in levels:
                if not np.isfinite(lvl) or (m.day[i], kind) in taken:
                    continue
                if (lo[i] < lvl) if side > 0 else (h[i] > lvl):
                    taken.add((m.day[i], kind))
                    hit = lvl
                    break
            if hit is None:
                i += 1
                continue
            s = i
            ref = m.ph[s - 1] if side > 0 else m.pl[s - 1]
            ref_i = m.ph_i[s - 1] if side > 0 else m.pl_i[s - 1]
            if not np.isfinite(ref) or ref_i < s - 48:
                i += 1
                continue
            extreme = lo[s] if side > 0 else h[s]
            found = None
            for mm in range(s + 1, min(s + 1 + ict.SWEEP_WINDOW, m.n - 1)):
                extreme = min(extreme, lo[mm]) if side > 0 else max(extreme, h[mm])
                if m.day[mm] != m.day[s]:
                    break
                if not ((c[mm] > ref) if side > 0 else (c[mm] < ref)):
                    continue
                for x in range(mm, s + 1, -1):
                    gap = (lo[x] - h[x - 2]) if side > 0 else (lo[x - 2] - h[x])
                    body = abs(c[x - 1] - o[x - 1])
                    if not (gap > 0.05 * m.atr[mm] and body >= disp * m.atr[mm] and (c[x - 1] - o[x - 1]) * side > 0):
                        continue
                    near = lo[x] if side > 0 else h[x]
                    far = h[x - 2] if side > 0 else lo[x - 2]
                    if unicorn:
                        # breaker: last candle closing in the trade direction at or before the swing
                        bk = None
                        for q in range(ref_i, max(ref_i - 8, 0), -1):
                            if (c[q] - o[q]) * side > 0:
                                bk = q
                                break
                        if bk is None:
                            break
                        z_lo, z_hi = min(lo[x], h[x - 2]), max(lo[x], h[x - 2])
                        b_lo, b_hi = lo[bk], h[bk]
                        ov_lo, ov_hi = max(z_lo, b_lo), min(z_hi, b_hi)
                        if ov_lo >= ov_hi:
                            break
                        near, far = (ov_hi, ov_lo) if side > 0 else (ov_lo, ov_hi)
                    px = (near + far) / 2
                    ref_px = {"none": None, "mo": m.mid_open[mm], "ipda20": m.ipda_mid[20][mm],
                              "ipda40": m.ipda_mid[40][mm], "ipda60": m.ipda_mid[60][mm]}[pd]
                    if ref_px is not None and (not np.isfinite(ref_px) or (px - ref_px) * side > 0):
                        break
                    leg = h[s : mm + 1].max() if side > 0 else lo[s : mm + 1].min()
                    draw = m.pdh[mm] if side > 0 else m.pdl[mm]
                    found = ict.Setup(side, int(m.day[mm]), int(kzi[s]), mm, float(extreme), float(leg),
                                      float(near), float(far), float(draw), float(m.atr[mm]))
                    break
                break
            if found is not None:
                setups.append(found)
                i = found.confirm + 1
            else:
                i += 1
    setups.sort(key=lambda z: z.confirm)
    return setups


# Trade management variants: (label, resolve kwargs)
MANAGEMENT = {
    "intraday_ce_2r": {"entry": "ce", "stop": "sweep", "target": "2"},
    "intraday_ce_3r": {"entry": "ce", "stop": "sweep", "target": "3"},
    "intraday_ce_dol": {"entry": "ce", "stop": "sweep", "target": "dol"},
    "swing_ce_1pct": {"entry": "ce", "stop": "sweep", "target": "2", "stop_pct": 0.0025, "target_pct": 0.01,
                      "eod_exit": False, "max_hold": 864},
    "swing_ce_2pct": {"entry": "ce", "stop": "sweep", "target": "2", "stop_pct": 0.0025, "target_pct": 0.02,
                      "eod_exit": False, "max_hold": 864},
    "swing_ote_2pct": {"entry": "ote", "stop": "sweep", "target": "2", "stop_pct": 0.0025, "target_pct": 0.02,
                       "eod_exit": False, "max_hold": 864},
}
