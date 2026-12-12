"""Five new XAUUSD strategies (Task R19; research only, no orders).

All run on closed 15m Dukascopy bid/ask bars. Entry at the next 15m bar's open (ask for buys,
bid for sells). Stop and target are fixed when the trade opens; an optional time exit closes at
the bar close. One position at a time. No martingale, averaging down or grid. Same-bar stop and
target count as a stop (conservative).

1. level   - multi-touch level bounce (owner's idea). Levels = clusters of >= `touches` confirmed
             15m swing points (k=3) within `tol` x ATR, from the last `days` days. The point of
             interest is a level; the model is the confirmation: after a bar trades into the level
             (or sweeps through it by up to 1.5 ATR), either "reclaim" (a 15m close back on the
             original side within `window` bars) or "mss" (a 15m close beyond the latest 15m swing
             in the bounce direction within `window` bars). Stop beyond the sweep extreme + buf ATR.
2. london  - Asian range (20:00-00:00 NY) breakout on the first 15m close outside it 02:00-06:00 NY.
3. squeeze - 1h Bollinger-inside-Keltner squeeze release with 1h EMA50 slope (strategy S1).
4. rsi2    - 1h RSI(2) pullback with the 1h EMA200 trend.
5. momo    - intraday time-series momentum: move from the 18:00 NY session open to a fixed NY
             time, scaled by ATR x sqrt(bars); join it with a fixed stop/target, exit 15:45 NY.
"""

from __future__ import annotations

from dataclasses import dataclass

import ict
import numpy as np


def _out(e: int, side: int, fp: float, dist: float, j: int, xp: float) -> ict.Outcome:
    # day=e makes every trade its own (day, kz) key so equity_run does not cap trades per day
    return ict.Outcome(side, e, 0, e, j, fp, dist, float(xp))


def walk(m: ict.Market, e: int, side: int, sp: float, tp: float, last: int) -> ict.Outcome | None:
    fp = float(m.ask[e, 0] if side > 0 else m.bid[e, 0])
    dist = (fp - sp) * side
    if dist <= 0:
        return None
    if (tp - fp) * side <= 0:
        return None
    last = min(last, m.n - 1)
    for j in range(e, last + 1):
        lo_x = m.bid[j, 2] if side > 0 else m.ask[j, 2]
        hi_x = m.bid[j, 1] if side > 0 else m.ask[j, 1]
        if (side > 0 and lo_x <= sp) or (side < 0 and hi_x >= sp):
            return _out(e, side, fp, dist, j, sp)
        if (side > 0 and hi_x >= tp) or (side < 0 and lo_x <= tp):
            return _out(e, side, fp, dist, j, tp)
    xp = m.bid[last, 3] if side > 0 else m.ask[last, 3]
    return _out(e, side, fp, dist, last, xp)


def ema(x: np.ndarray, n: int) -> np.ndarray:
    out = np.empty_like(x)
    a = 2 / (n + 1)
    out[0] = x[0]
    for i in range(1, len(x)):
        out[i] = a * x[i] + (1 - a) * out[i - 1]
    return out


class HTF:
    """Higher-timeframe bars; entry index = first 15m bar opening at/after the bar's close."""

    def __init__(self, m: ict.Market, mins: int) -> None:
        kt, o, h, lo, c = ict._resample(m.t, m.o, m.h, m.lo, m.c, mins)
        self.t, self.o, self.h, self.lo, self.c = kt, o, h, lo, c
        self.entry = np.searchsorted(m.t, kt + mins * 60)
        self.atr = ict._atr(h, lo, c)


# ---------------------------------------------------------------- 1. level bounce
@dataclass(frozen=True)
class LevelCfg:
    touches: int = 3
    tol: float = 0.3
    days: int = 5
    confirm: str = "reclaim"
    window: int = 4
    buf: float = 0.2
    target: str = "r2"
    bias: str = "none"


def level_trades(m: ict.Market, cfg: LevelCfg) -> list[ict.Outcome]:
    n, k = m.n, 3
    h, lo, c, atr = m.h, m.lo, m.c, m.atr
    piv_t: list[int] = []
    piv_p: list[float] = []
    bias = None if cfg.bias == "none" else m.bias[cfg.bias]
    look = cfg.days * 96
    outs: list[ict.Outcome] = []
    pending: list[dict] = []
    busy = -1
    cool: dict[int, int] = {}
    for i in range(60, n - 1):
        j = i - k  # pivot j confirmed at close of bar i
        if h[j] == h[j - k : j + k + 1].max():
            piv_t.append(j)
            piv_p.append(float(h[j]))
        if lo[j] == lo[j - k : j + k + 1].min():
            piv_t.append(j)
            piv_p.append(float(lo[j]))
        while piv_t and piv_t[0] < i - look:
            piv_t.pop(0)
            piv_p.pop(0)
        a = atr[i]
        if not np.isfinite(a) or a <= 0:
            continue
        # new touches of strong levels on bar i (levels from pivots formed before this bar)
        if len(piv_p) >= cfg.touches:
            arr = np.sort(np.array(piv_p))
            tol = cfg.tol * a
            lo_b, hi_b = np.searchsorted(arr, [lo[i] - 1.5 * a, h[i] + 1.5 * a])
            best: dict[int, tuple[int, float]] = {}
            for p in arr[lo_b:hi_b]:
                cnt = int(np.searchsorted(arr, p + tol, "right") - np.searchsorted(arr, p - tol))
                if cnt < cfg.touches:
                    continue
                L = float(np.median(arr[np.searchsorted(arr, p - tol): np.searchsorted(arr, p + tol, "right")]))
                key = int(round(L / max(tol, 1e-9)))
                if c[i - 1] > L + 0.1 * a and lo[i] <= L + 0.1 * a and lo[i] >= L - 1.5 * a:
                    side = 1  # support touched from above
                elif c[i - 1] < L - 0.1 * a and h[i] >= L - 0.1 * a and h[i] <= L + 1.5 * a:
                    side = -1
                else:
                    continue
                if cool.get(key * side, -10**9) > i:
                    continue
                if key * side not in best or cnt > best[key * side][0]:
                    best[key * side] = (cnt, L)
            for ks, (cnt, L) in best.items():
                side = 1 if c[i - 1] > L else -1
                cool[ks] = i + 16
                pending.append({"side": side, "L": L, "ext": lo[i] if side > 0 else h[i], "start": i,
                                "ref": m.ph[i - 1] if side > 0 else m.pl[i - 1], "pool": arr})
        keep, fired = [], None
        for p in pending:
            s = p["side"]
            p["ext"] = min(p["ext"], lo[i]) if s > 0 else max(p["ext"], h[i])
            if i - p["start"] > cfg.window or (p["L"] - p["ext"]) * s > 1.5 * a:
                continue
            if cfg.confirm == "reclaim":
                ok = (c[i] > p["L"]) if s > 0 else (c[i] < p["L"])
            else:
                ref = p["ref"]
                ok = np.isfinite(ref) and ((c[i] > ref) if s > 0 else (c[i] < ref))
            if ok and fired is None:
                fired = p
            elif not ok:
                keep.append(p)
        pending = keep
        if fired is None or i + 1 <= busy:
            continue
        s = fired["side"]
        if bias is not None and bias[i + 1] != s:
            continue
        e = i + 1
        fp = float(m.ask[e, 0] if s > 0 else m.bid[e, 0])
        sp = fired["ext"] - s * cfg.buf * a
        dist = (fp - sp) * s
        if dist < 0.5 * a or dist > 5 * a:
            continue
        if cfg.target == "opp":
            pool = fired["pool"]
            cand = pool[(pool - fp) * s >= 1.5 * dist]
            if cand.size == 0:
                continue
            tp = float(cand[np.argmin(np.abs(cand - fp))])
        else:
            tp = fp + s * float(cfg.target[1:]) * dist
        o = walk(m, e, s, sp, tp, e + 2 * 96)
        if o is not None:
            outs.append(o)
            busy = o.exit
    return outs


# ---------------------------------------------------------------- 2. London breakout
@dataclass(frozen=True)
class LondonCfg:
    stop: str = "mid"
    rr: float = 2.0
    wmax: float = 8.0
    buf: float = 0.1
    bias: str = "none"


def london_trades(m: ict.Market, cfg: LondonCfg) -> list[ict.Outcome]:
    outs: list[ict.Outcome] = []
    done_day = None
    busy = -1
    bias = None if cfg.bias == "none" else m.bias[cfg.bias]
    for i in range(50, m.n - 1):
        hr = m.nyh[i]
        if not (2.0 <= hr < 6.0) or m.day[i] == done_day or i + 1 <= busy:
            continue
        ah, al, a = m.asia_hi[i], m.asia_lo[i], m.atr[i]
        if not (np.isfinite(ah) and np.isfinite(a)) or ah - al > cfg.wmax * a or ah - al < 1.0 * a:
            continue
        if m.c[i] > ah + cfg.buf * a:
            s = 1
        elif m.c[i] < al - cfg.buf * a:
            s = -1
        else:
            continue
        done_day = m.day[i]
        if bias is not None and bias[i + 1] != s:
            continue
        e = i + 1
        fp = float(m.ask[e, 0] if s > 0 else m.bid[e, 0])
        sp = (ah + al) / 2 if cfg.stop == "mid" else (al if s > 0 else ah)
        dist = (fp - sp) * s
        if dist <= 0.3 * a:
            continue
        last = e
        while last < m.n - 1 and m.day[last] == m.day[e] and m.nyh[last] < 12.0:
            last += 1
        o = walk(m, e, s, sp, fp + s * cfg.rr * dist, last)
        if o is not None:
            outs.append(o)
            busy = o.exit
    return outs


# ---------------------------------------------------------------- 3. Keltner squeeze (1h)
@dataclass(frozen=True)
class SqueezeCfg:
    min_sq: int = 6
    kc: float = 1.5
    rr: float = 2.0


def squeeze_trades(m: ict.Market, H: HTF, cfg: SqueezeCfg) -> list[ict.Outcome]:
    c, h, lo, atr = H.c, H.h, H.lo, H.atr
    n = len(c)
    sma = np.convolve(c, np.ones(20) / 20, "full")[:n]
    sd = np.array([c[max(0, i - 19): i + 1].std() for i in range(n)])
    e20, e50 = ema(c, 20), ema(c, 50)
    outs: list[ict.Outcome] = []
    run = 0
    busy = -1
    for i in range(60, n - 1):
        sq = sma[i] + 2 * sd[i] < e20[i] + cfg.kc * atr[i] and sma[i] - 2 * sd[i] > e20[i] - cfg.kc * atr[i]
        prev = run
        run = run + 1 if sq else 0
        if sq or prev < cfg.min_sq:
            continue
        e = int(H.entry[i])
        if e >= m.n - 1 or e <= busy:
            continue
        hr = m.nyh[e]
        if not (1.0 <= hr < 12.0):
            continue
        slope = e50[i] - e50[i - 5]
        hh, ll = h[i - 6:i].max(), lo[i - 6:i].min()
        if c[i] > e20[i] and c[i] > hh and slope > 0:
            s = 1
        elif c[i] < e20[i] and c[i] < ll and slope < 0:
            s = -1
        else:
            continue
        a = atr[i]
        fp = float(m.ask[e, 0] if s > 0 else m.bid[e, 0])
        wl, wh = lo[i - prev:i].min(), h[i - prev:i].max()
        d = min((fp - wl) if s > 0 else (wh - fp), 1.5 * a)
        d = min(max(d, 0.5 * a), 2.5 * a)
        o = walk(m, e, s, fp - s * d, fp + s * cfg.rr * d, e + 96)
        if o is not None:
            outs.append(o)
            busy = o.exit
    return outs


# ---------------------------------------------------------------- 4. RSI(2) pullback (1h)
@dataclass(frozen=True)
class RsiCfg:
    th: float = 10.0
    trend: int = 200
    sl: float = 2.0
    rr: float = 1.0


def _rsi(c: np.ndarray, n: int) -> np.ndarray:
    d = np.diff(c, prepend=c[0])
    up, dn = ema(np.maximum(d, 0), 2 * n - 1), ema(np.maximum(-d, 0), 2 * n - 1)
    return 100 - 100 / (1 + up / np.maximum(dn, 1e-12))


def rsi2_trades(m: ict.Market, H: HTF, cfg: RsiCfg) -> list[ict.Outcome]:
    c, atr = H.c, H.atr
    r = _rsi(c, 2)
    tr = ema(c, cfg.trend)
    outs: list[ict.Outcome] = []
    busy = -1
    for i in range(cfg.trend, len(c) - 1):
        e = int(H.entry[i])
        if e >= m.n - 1 or e <= busy:
            continue
        if c[i] > tr[i] and r[i] < cfg.th:
            s = 1
        elif c[i] < tr[i] and r[i] > 100 - cfg.th:
            s = -1
        else:
            continue
        fp = float(m.ask[e, 0] if s > 0 else m.bid[e, 0])
        d = cfg.sl * atr[i]
        o = walk(m, e, s, fp - s * d, fp + s * cfg.rr * d, e + 96)
        if o is not None:
            outs.append(o)
            busy = o.exit
    return outs


# ---------------------------------------------------------------- 5. intraday momentum
@dataclass(frozen=True)
class MomoCfg:
    at: float = 10.0
    th: float = 1.0
    sl: float = 3.0
    rr: float = 1.5


def momo_trades(m: ict.Market, cfg: MomoCfg) -> list[ict.Outcome]:
    outs: list[ict.Outcome] = []
    day_open: dict[int, int] = {}
    for i in range(m.n):
        day_open.setdefault(int(m.day[i]), i)
    busy = -1
    for i in range(50, m.n - 1):
        if not (cfg.at <= m.nyh[i] < cfg.at + 0.25) or i <= busy:
            continue
        o0 = day_open[int(m.day[i])]
        nb = i - o0 + 1
        a = m.atr[i]
        if nb < 20 or not np.isfinite(a):
            continue
        z = (m.c[i] - m.o[o0]) / (a * np.sqrt(nb))
        if abs(z) < cfg.th:
            continue
        s = 1 if z > 0 else -1
        e = i + 1
        fp = float(m.ask[e, 0] if s > 0 else m.bid[e, 0])
        d = cfg.sl * a
        last = e
        while last < m.n - 1 and m.day[last] == m.day[e] and m.nyh[last] < 15.75:
            last += 1
        o = walk(m, e, s, fp - s * d, fp + s * cfg.rr * d, last)
        if o is not None:
            outs.append(o)
            busy = o.exit
    return outs
