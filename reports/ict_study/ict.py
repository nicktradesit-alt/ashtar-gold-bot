"""ICT model bot for gold (research, backtest only; no orders).

The model, in the order an ICT trader runs it (all on closed bars, nothing from the future):

1. Higher-timeframe bias (draw on liquidity). One of:
   - none     : trade both ways
   - pd_close : yesterday closed above the day before's high -> bullish; below its low -> bearish;
                inside -> no trade that day
   - pd_mid   : yesterday closed in the top half of its range -> bullish, bottom half -> bearish
   - h4_flow  : 4h order flow: last 4h close beyond a confirmed 4h swing high/low sets the side
   - h1_flow  : the same on 1h
   - ht       : Nick Trades HyperTrend 1h and 4h agree
2. Time: only inside a killzone (New York time, daylight saving handled):
   lon 02:00-05:00, ny 07:00-10:00, both, or the three Silver Bullet hours 03-04, 10-11, 14-15.
3. Liquidity sweep: price trades through resting liquidity - the Asian range (20:00-00:00 NY),
   the previous day's high/low, or the latest 5m swing - for the first time that day.
   Optional: the sweep candle (or the next) must close back inside.
4. Market structure shift with displacement: within 12 bars (1 hour) of the sweep a 5m candle
   closes back through the swing that started the sweep leg, and the move leaves a fair value gap
   whose middle candle has a body of at least `disp` x ATR(14).
5. Entry on the retracement: a limit order at the FVG edge, the FVG midpoint (consequent
   encroachment) or the 70.5% OTE level of the displacement leg, live for 12 bars.
   Optional premium/discount check: buys only in the lower half of the leg, sells in the upper.
6. Stop beyond the sweep extreme (or beyond the FVG); target a fixed R multiple or the opposite
   draw on liquidity (previous day's high for buys / low for sells). Any trade still open at
   16:00 NY is closed. One trade per killzone per day, one position at a time.

Costs and sizing follow the rest of the research: buys fill at the ask and exit at the bid
(sells the reverse), $7 per lot round trip, 100 oz per lot, 0.01 lot steps, 1:100 margin,
$2,000 start, trading stops after a 27% drop from the equity peak. When one bar touches both
the stop and the target the stop is taken; on the bar the limit fills only the stop is checked.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

import numpy as np

NY = ZoneInfo("America/New_York")
CONTRACT = 100.0
COMMISSION_RT = 7.0
KILLZONES = {
    "lon": ((2.0, 5.0),),
    "ny": ((7.0, 10.0),),
    "lon_ny": ((2.0, 5.0), (7.0, 10.0)),
    "sb": ((3.0, 4.0), (10.0, 11.0), (14.0, 15.0)),
}
SWEEP_WINDOW = 12  # bars after a sweep in which the shift must happen
PENDING = 12  # bars a limit order stays live
EXIT_NY_HOUR = 16.0


def _atr(h: np.ndarray, lo: np.ndarray, c: np.ndarray, n: int = 14) -> np.ndarray:
    pc = np.concatenate([[c[0]], c[:-1]])
    tr = np.maximum(h - lo, np.maximum(abs(h - pc), abs(lo - pc)))
    out = np.full_like(tr, np.nan)
    out[n - 1] = tr[:n].mean()
    for i in range(n, tr.shape[0]):
        out[i] = (out[i - 1] * (n - 1) + tr[i]) / n
    return out


def _resample(t: np.ndarray, o, h, lo, c, minutes: int):
    sec = minutes * 60
    bucket = t - t % sec
    keys, first = np.unique(bucket, return_index=True)
    last = np.append(first[1:], t.shape[0]) - 1
    return keys, o[first], np.maximum.reduceat(h, first), np.minimum.reduceat(lo, first), c[last]


def _flow(h: np.ndarray, lo: np.ndarray, c: np.ndarray, k: int = 2) -> np.ndarray:
    """Order flow per bar (known at that bar's close): +1 after a close above the latest
    confirmed swing high, -1 after a close below the latest confirmed swing low."""

    n = h.shape[0]
    out = np.zeros(n)
    sh = sl = np.nan
    state = 0.0
    for i in range(n):
        j = i - k  # a pivot at j is confirmed once k bars after it have closed
        if j >= k:
            if h[j] == h[j - k : j + k + 1].max():
                sh = h[j]
            if lo[j] == lo[j - k : j + k + 1].min():
                sl = lo[j]
        if np.isfinite(sh) and c[i] > sh:
            state = 1.0
        elif np.isfinite(sl) and c[i] < sl:
            state = -1.0
        out[i] = state
    return out


def _align(kt: np.ndarray, minutes: int, vals: np.ndarray, t: np.ndarray) -> np.ndarray:
    """Value of the last higher-timeframe bar that had fully closed by each 5m bar's open."""

    j = np.searchsorted(kt + minutes * 60, t, side="right") - 1
    return np.where(j >= 0, vals[np.maximum(j, 0)], 0.0)


@dataclass
class Setup:
    side: int
    day: int
    kz: int
    confirm: int  # bar index whose close completed the setup
    sweep_extreme: float
    leg_far: float  # displacement leg end (high for buys, low for sells)
    fvg_near: float  # FVG edge nearest to price (top for buys)
    fvg_far: float
    draw: float  # opposite liquidity (previous day high for buys)
    atr: float


class Market:
    """Precomputed 5m gold series, New York clock, levels and bias arrays."""

    def __init__(self, t: np.ndarray, bid: np.ndarray, ask: np.ndarray) -> None:
        from ashtar_bot.indicators import hypertrend

        self.t, self.bid, self.ask = t, bid, ask
        mid = (bid + ask) / 2
        self.o, self.h, self.lo, self.c = mid[:, 0], mid[:, 1], mid[:, 2], mid[:, 3]
        n = t.shape[0]
        self.n = n
        self.atr = _atr(self.h, self.lo, self.c)
        ny = [datetime.fromtimestamp(int(x), UTC).astimezone(NY) for x in t]
        self.nyh = np.array([d.hour + d.minute / 60 for d in ny])
        # Trading day starts 17:00 NY (broker rollover); Asian range 20:00-00:00 NY.
        self.day = np.array([(d.toordinal() + (1 if d.hour >= 17 else 0)) for d in ny])
        days, first = np.unique(self.day, return_index=True)
        last = np.append(first[1:], n) - 1
        dh = np.maximum.reduceat(self.h, first)
        dl = np.minimum.reduceat(self.lo, first)
        dc = self.c[last]
        di = np.searchsorted(days, self.day)
        prev = di - 1
        ok = prev >= 0
        self.pdh = np.where(ok, dh[np.maximum(prev, 0)], np.nan)
        self.pdl = np.where(ok, dl[np.maximum(prev, 0)], np.nan)
        # Daily bias from completed days only.
        pd_close = np.zeros(len(days))
        pd_mid = np.zeros(len(days))
        for k in range(2, len(days)):
            y, yy = k - 1, k - 2
            pd_close[k] = 1.0 if dc[y] > dh[yy] else (-1.0 if dc[y] < dl[yy] else 0.0)
            pd_mid[k] = 1.0 if dc[y] > (dh[y] + dl[y]) / 2 else -1.0
        self.bias = {"none": None, "pd_close": pd_close[di], "pd_mid": pd_mid[di]}
        for name, mins in (("h4_flow", 240), ("h1_flow", 60)):
            kt, ko, kh, kl, kc = _resample(t, self.o, self.h, self.lo, self.c, mins)
            self.bias[name] = _align(kt, mins, _flow(kh, kl, kc), t)
        hts = []
        for mins in (60, 240):
            kt, ko, kh, kl, kc = _resample(t, self.o, self.h, self.lo, self.c, mins)
            hts.append(_align(kt, mins, hypertrend(kh, kl, kc).direction.astype(float), t))
        self.bias["ht"] = np.where(hts[0] == hts[1], hts[0], 0.0)
        # Asian range of the current trading day, usable once it has finished (after 00:00 NY).
        self.asia_hi = np.full(n, np.nan)
        self.asia_lo = np.full(n, np.nan)
        cur_day, hi, lo_, done = None, -np.inf, np.inf, False
        for i in range(n):
            if self.day[i] != cur_day:
                cur_day, hi, lo_, done = self.day[i], -np.inf, np.inf, False
            hr = self.nyh[i]
            if hr >= 20.0 or hr < 0.0:
                hi, lo_ = max(hi, self.h[i]), min(lo_, self.lo[i])
            elif hr < 17.0 and np.isfinite(hi):
                done = True
            if done:
                self.asia_hi[i], self.asia_lo[i] = hi, lo_
        # Confirmed 5m pivots (k=2): latest pivot high/low known at each bar's close, and its index.
        self.ph = np.full(n, np.nan)
        self.pl = np.full(n, np.nan)
        self.ph_i = np.full(n, -1)
        self.pl_i = np.full(n, -1)
        sh = sl = np.nan
        shi = sli = -1
        for i in range(n):
            j = i - 2
            if j >= 2:
                if self.h[j] == self.h[j - 2 : j + 3].max():
                    sh, shi = self.h[j], j
                if self.lo[j] == self.lo[j - 2 : j + 3].min():
                    sl, sli = self.lo[j], j
            self.ph[i], self.pl[i], self.ph_i[i], self.pl_i[i] = sh, sl, shi, sli

    def kz_index(self, kz: str) -> np.ndarray:
        out = np.full(self.n, -1)
        for k, (a, b) in enumerate(KILLZONES[kz]):
            out[(self.nyh >= a) & (self.nyh < b)] = k
        return out


def find_setups(m: Market, *, bias: str, kz: str, liq: str, closeback: bool, disp: float) -> list[Setup]:
    """All ICT setups (sweep -> shift with displacement + FVG) known at a bar's close."""

    kzi = m.kz_index(kz)
    b = m.bias[bias]
    setups: list[Setup] = []
    h, lo, c, o = m.h, m.lo, m.c, m.o
    for side in (1, -1):
        taken: set[tuple[int, int]] = set()  # (day, level kind) already swept that day
        i = 30
        while i < m.n - 2:
            if kzi[i] < 0 or not np.isfinite(m.atr[i]):
                i += 1
                continue
            if b is not None and b[i] != side:
                i += 1
                continue
            # 3. Sweep of sell-side (buys) / buy-side (sells) liquidity at bar i.
            levels = []
            if liq in ("asia", "all"):
                levels.append(("asia", m.asia_lo[i] if side > 0 else m.asia_hi[i]))
            if liq in ("pd", "all"):
                levels.append(("pd", m.pdl[i] if side > 0 else m.pdh[i]))
            if liq in ("swing", "all"):
                pi = m.pl_i[i - 1] if side > 0 else m.ph_i[i - 1]
                if pi >= i - 36:
                    levels.append((f"sw{pi}", m.pl[i - 1] if side > 0 else m.ph[i - 1]))
            hit = None
            for kind, lvl in levels:
                if not np.isfinite(lvl) or (m.day[i], kind) in taken:
                    continue
                through = lo[i] < lvl if side > 0 else h[i] > lvl
                if not through:
                    continue
                taken.add((m.day[i], kind))
                if closeback:
                    back = (c[i] > lvl or c[i + 1] > lvl) if side > 0 else (c[i] < lvl or c[i + 1] < lvl)
                    if not back:
                        continue
                hit = lvl
                break
            if hit is None:
                i += 1
                continue
            s = i
            # The swing that started the sweep leg: latest confirmed pivot before the sweep.
            ref = m.ph[s - 1] if side > 0 else m.pl[s - 1]
            if not np.isfinite(ref):
                ref = h[s - 12 : s].max() if side > 0 else lo[s - 12 : s].min()
            extreme = lo[s] if side > 0 else h[s]
            found = None
            for mm in range(s + 1, min(s + 1 + SWEEP_WINDOW, m.n - 1)):
                extreme = min(extreme, lo[mm]) if side > 0 else max(extreme, h[mm])
                if m.day[mm] != m.day[s]:
                    break
                shifted = c[mm] > ref if side > 0 else c[mm] < ref
                if not shifted:
                    continue
                # Most recent FVG formed between the sweep and the shift, with displacement.
                for x in range(mm, s + 1, -1):
                    gap = (lo[x] - h[x - 2]) if side > 0 else (lo[x - 2] - h[x])
                    body = abs(c[x - 1] - o[x - 1])
                    if gap > 0.05 * m.atr[mm] and body >= disp * m.atr[mm] and (c[x - 1] - o[x - 1]) * side > 0:
                        near = lo[x] if side > 0 else h[x]
                        far = h[x - 2] if side > 0 else lo[x - 2]
                        leg = h[s : mm + 1].max() if side > 0 else lo[s : mm + 1].min()
                        draw = m.pdh[mm] if side > 0 else m.pdl[mm]
                        found = Setup(side, int(m.day[mm]), int(kzi[s]), mm, float(extreme), float(leg),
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


@dataclass
class Outcome:
    side: int
    day: int
    kz: int
    fill: int
    exit: int
    entry: float
    stop_dist: float
    exit_price: float


def resolve(m: Market, st: Setup, *, entry: str, stop: str, target: str, pd_filter: bool,
            be_at: float | None = None, max_hold: int | None = None, stop_pct: float | None = None,
            target_pct: float | None = None, eod_exit: bool = True) -> Outcome | None:
    """Play one setup forward: limit fill, then stop / target / 16:00 NY exit.

    Scalping options (Task R14): stop "tight" sits 0.05 ATR beyond the far edge of the FVG;
    be_at moves the stop to the fill price once price has gone be_at x the risk in favour
    (checked from the bar after it happens); max_hold closes the trade at the close of that
    many bars after the fill.
    Swing options (Task R15): stop_pct makes the stop at least that fraction of the entry price
    away; target_pct sets the target at that fraction of the entry price; eod_exit=False keeps
    the trade open past 16:00 NY and across days (max_hold still applies)."""

    side = st.side
    lo_leg, hi_leg = (st.sweep_extreme, st.leg_far) if side > 0 else (st.leg_far, st.sweep_extreme)
    if entry == "edge":
        px = st.fvg_near
    elif entry == "ce":
        px = (st.fvg_near + st.fvg_far) / 2
    else:  # ote: 70.5% retracement of the displacement leg
        px = st.leg_far - side * 0.705 * abs(st.leg_far - st.sweep_extreme)
    if pd_filter:
        eq = (lo_leg + hi_leg) / 2
        if (side > 0 and px > eq) or (side < 0 and px < eq):
            return None
    if stop == "sweep" or entry == "ote":
        sp = st.sweep_extreme - side * 0.1 * st.atr
    elif stop == "tight":
        sp = st.fvg_far - side * 0.05 * st.atr
    else:
        sp = st.fvg_far - side * 0.25 * st.atr
    if stop_pct is not None and (px - sp) * side < stop_pct * px:
        sp = px - side * stop_pct * px
    dist = (px - sp) * side
    if dist <= 0.2 * st.atr or (stop_pct is None and dist > 6 * st.atr):
        return None
    if target_pct is not None:
        tp = px + side * target_pct * px
    elif target == "dol":
        if not np.isfinite(st.draw) or (st.draw - px) * side < 1.0 * dist:
            return None
        tp = st.draw
    else:
        tp = px + side * float(target) * dist
    bid, ask = m.bid, m.ask
    end = min(st.confirm + 1 + PENDING, m.n - 1)
    fill = None
    for j in range(st.confirm + 1, end):
        if m.nyh[j] >= EXIT_NY_HOUR and m.nyh[j] < 17.0:
            return None
        if side > 0:
            if bid[j, 1] >= tp and ask[j, 2] > px:  # ran to target without us
                return None
            if ask[j, 2] <= px:
                fill = (j, min(px, ask[j, 0]))
                break
        else:
            if ask[j, 2] <= tp and bid[j, 1] < px:
                return None
            if bid[j, 1] >= px:
                fill = (j, max(px, bid[j, 0]))
                break
    if fill is None:
        return None
    j0, fp = fill
    if (fp - sp) * side <= 0:
        return None
    dist = (fp - sp) * side
    be_px = fp + side * be_at * dist if be_at else None
    armed = False
    j = j0
    while j < m.n:
        if max_hold is not None and j - j0 >= max_hold:
            xp = bid[j - 1, 3] if side > 0 else ask[j - 1, 3]
            return Outcome(side, st.day, st.kz, j0, j - 1, fp, dist, float(xp))
        eod = eod_exit and j > j0 and (EXIT_NY_HOUR <= m.nyh[j] < 17.0 or m.day[j] != m.day[j0])
        if eod or (j == m.n - 1):
            xp = bid[j - 1, 3] if side > 0 else ask[j - 1, 3]
            return Outcome(side, st.day, st.kz, j0, j - 1, fp, dist, float(xp))
        lo_x = bid[j, 2] if side > 0 else ask[j, 2]
        hi_x = bid[j, 1] if side > 0 else ask[j, 1]
        if (side > 0 and lo_x <= sp) or (side < 0 and hi_x >= sp):
            return Outcome(side, st.day, st.kz, j0, j, fp, dist, float(sp))
        if j > j0 and ((side > 0 and hi_x >= tp) or (side < 0 and lo_x <= tp)):
            return Outcome(side, st.day, st.kz, j0, j, fp, dist, float(tp))
        reached = be_px is not None and ((side > 0 and hi_x >= be_px) or (side < 0 and lo_x <= be_px))
        if not armed and reached and j > j0:
            armed = True
            sp = fp  # applies from the next bar
        j += 1
    return None


def equity_run(m: Market, outs: list[Outcome], start: int, end: int, *, risk: float = 0.035,
               balance: float = 2000.0) -> dict[str, float]:
    equity = peak = balance
    max_dd = 0.0
    busy_until = -1
    used: set[tuple[int, int]] = set()
    pnls: list[float] = []
    rs: list[float] = []
    for z in outs:
        if z.fill < start or z.fill >= end or z.fill <= busy_until or (z.day, z.kz) in used:
            continue
        if equity <= peak * 0.73:
            break
        lots = np.floor(equity * risk / (z.stop_dist * CONTRACT) / 0.01) * 0.01
        lots = min(lots, np.floor(equity * 0.9 / z.entry / 0.01) * 0.01)  # 1:100 margin
        if lots < 0.01:
            continue
        pnl = (z.exit_price - z.entry) * z.side * lots * CONTRACT - COMMISSION_RT * lots
        equity += pnl
        peak = max(peak, equity)
        max_dd = max(max_dd, (peak - equity) / peak)
        pnls.append(pnl)
        rs.append(pnl / (z.stop_dist * lots * CONTRACT))
        busy_until = z.exit
        used.add((z.day, z.kz))
    t = m.t
    months = (t[min(end, m.n) - 1] - t[min(start, m.n - 1)]) / (86400 * 30.4375)
    wins = [p for p in pnls if p > 0]
    losses = [-p for p in pnls if p <= 0]
    return {
        "trades": len(pnls),
        "trades_per_month": round(len(pnls) / months, 1) if months > 0 else 0.0,
        "net": round(sum(pnls), 2),
        "win_rate": round(len(wins) / len(pnls), 3) if pnls else 0.0,
        "avg_r": round(float(np.mean(rs)), 3) if rs else 0.0,
        "profit_factor": round(sum(wins) / sum(losses), 2) if losses and sum(losses) > 0 else None,
        "max_dd_pct": round(100 * max_dd, 2),
    }
