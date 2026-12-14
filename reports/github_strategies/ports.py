"""Ports of published open-source strategies (Task R22). Research only, no orders.

Sources (read Dec 13 2026, default parameters as published; neither repo claims these are profitable):
- jesse-ai/example-strategies: TurtleRules (S1), Donchian, MACD_EMA, SimpleBollinger, DUAL_THRUST
- freqtrade/freqtrade-strategies: Supertrend (hyperopted buy/sell params as published), hlhb (4h)
Changes needed to fit ASHTAR's rules, applied the same way to every strategy:
- one position at a time (Turtle pyramiding dropped); size = 3% risk to the stop;
- every trade has a protective stop at entry: the strategy's own ATR stop, else 3 x ATR(14) of the signal timeframe;
  and a far take-profit at 10 x ATR(14) so the order always carries both;
- signals use closed bars of the signal timeframe; orders fill at the next 15m bar's open (ask to buy, bid to sell);
  stops and targets are checked on 15m bid/ask; a signal exit fills at the next 15m open after the bar closes.
"""

from __future__ import annotations

import ict
import numpy as np
from five import HTF


# ---------------------------------------------------------------- indicators (closed bars only)
def ema(x: np.ndarray, n: int) -> np.ndarray:
    out = np.empty_like(x, dtype=float)
    a = 2 / (n + 1)
    out[0] = x[0]
    for i in range(1, len(x)):
        out[i] = a * x[i] + (1 - a) * out[i - 1]
    return out


def sma(x: np.ndarray, n: int) -> np.ndarray:
    c = np.cumsum(np.insert(x.astype(float), 0, 0.0))
    out = np.full(len(x), np.nan)
    out[n - 1:] = (c[n:] - c[:-n]) / n
    return out


def wilder(x: np.ndarray, n: int) -> np.ndarray:
    out = np.full(len(x), np.nan)
    if len(x) < n:
        return out
    out[n - 1] = np.nanmean(x[:n])
    for i in range(n, len(x)):
        out[i] = (out[i - 1] * (n - 1) + x[i]) / n
    return out


def atr(h: np.ndarray, lo: np.ndarray, c: np.ndarray, n: int = 14) -> np.ndarray:
    pc = np.roll(c, 1)
    pc[0] = c[0]
    tr = np.maximum(h - lo, np.maximum(abs(h - pc), abs(lo - pc)))
    return wilder(tr, n)


def rsi(x: np.ndarray, n: int) -> np.ndarray:
    d = np.diff(x, prepend=x[0])
    up, dn = wilder(np.maximum(d, 0), n), wilder(np.maximum(-d, 0), n)
    return 100 - 100 / (1 + up / np.maximum(dn, 1e-12))


def adx(h: np.ndarray, lo: np.ndarray, c: np.ndarray, n: int = 14) -> np.ndarray:
    uh, dl = np.diff(h, prepend=h[0]), -np.diff(lo, prepend=lo[0])
    pdm = np.where((uh > dl) & (uh > 0), uh, 0.0)
    mdm = np.where((dl > uh) & (dl > 0), dl, 0.0)
    a = atr(h, lo, c, n)
    pdi = 100 * wilder(pdm, n) / a
    mdi = 100 * wilder(mdm, n) / a
    dx = 100 * abs(pdi - mdi) / np.maximum(pdi + mdi, 1e-12)
    return wilder(np.nan_to_num(dx), n)


def supertrend_up(h: np.ndarray, lo: np.ndarray, c: np.ndarray, period: int, mult: float) -> np.ndarray:
    a = atr(h, lo, c, period)
    hl2 = (h + lo) / 2
    ub, lb = hl2 + mult * a, hl2 - mult * a
    fu, fl = ub.copy(), lb.copy()
    up = np.zeros(len(c), dtype=bool)
    for i in range(1, len(c)):
        if not np.isfinite(a[i]):
            continue
        fu[i] = ub[i] if (ub[i] < fu[i - 1] or c[i - 1] > fu[i - 1] or not np.isfinite(fu[i - 1])) else fu[i - 1]
        fl[i] = lb[i] if (lb[i] > fl[i - 1] or c[i - 1] < fl[i - 1] or not np.isfinite(fl[i - 1])) else fl[i - 1]
        if up[i - 1]:
            up[i] = not c[i] < fl[i]
        else:
            up[i] = c[i] > fu[i]
    return up


def roll_max(x: np.ndarray, n: int) -> np.ndarray:
    out = np.full(len(x), np.nan)
    for i in range(n - 1, len(x)):
        out[i] = x[i - n + 1: i + 1].max()
    return out


def roll_min(x: np.ndarray, n: int) -> np.ndarray:
    out = np.full(len(x), np.nan)
    for i in range(n - 1, len(x)):
        out[i] = x[i - n + 1: i + 1].min()
    return out


def prev(x: np.ndarray) -> np.ndarray:
    out = np.roll(x, 1).astype(float)
    out[0] = np.nan
    return out


def crossed_above(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    return (a > b) & (prev(a) <= prev(b))


# ---------------------------------------------------------------- execution
def run_signals(m: ict.Market, H: HTF, el: np.ndarray, es: np.ndarray, xl: np.ndarray, xs: np.ndarray,
                stop_dist: np.ndarray, tp_mult: float = 10.0, tp_base: np.ndarray | None = None,
                skip_after_win: bool = False) -> list[ict.Outcome]:
    """el/es: enter long/short on bar i's close; xl/xs: exit long/short on bar i's close (all HTF arrays).
    Reversal: an entry signal against an open position closes it at the same open and enters the other side."""
    n = len(H.c)
    outs: list[ict.Outcome] = []
    if tp_base is None:
        raise ValueError("tp_base (ATR for the far take-profit) is required")
    last_win = False
    i = 1
    while i < n - 1:
        s = 1 if el[i] else -1 if es[i] else 0
        if s == 0 or not np.isfinite(stop_dist[i]) or stop_dist[i] <= 0:
            i += 1
            continue
        e = int(H.entry[i])
        if e >= m.n - 1:
            break
        if skip_after_win and last_win:
            last_win = False  # Turtle S1: skip the signal after a winner (the skipped trade's result is not tracked)
            i += 1
            continue
        fp = float(m.ask[e, 0] if s > 0 else m.bid[e, 0])
        sp = fp - s * stop_dist[i]
        tp = fp + s * tp_mult * tp_base[i]
        # signal exit: first later HTF bar whose close says exit (or reverse)
        k = i + 1
        while k < n - 1 and not ((xl[k] or es[k]) if s > 0 else (xs[k] or el[k])):
            k += 1
        x_e = int(H.entry[k]) if k < n - 1 else m.n - 1
        x_e = min(max(x_e, e), m.n - 1)
        out = None
        for j in range(e, x_e):
            lo_x = m.bid[j, 2] if s > 0 else m.ask[j, 2]
            hi_x = m.bid[j, 1] if s > 0 else m.ask[j, 1]
            if (s > 0 and lo_x <= sp) or (s < 0 and hi_x >= sp):
                out = ict.Outcome(s, e, 0, e, j, fp, stop_dist[i], sp)
                break
            if j > e and ((s > 0 and hi_x >= tp) or (s < 0 and lo_x <= tp)):
                out = ict.Outcome(s, e, 0, e, j, fp, stop_dist[i], tp)
                break
        if out is None:
            xp = float(m.bid[x_e, 0] if s > 0 else m.ask[x_e, 0])
            out = ict.Outcome(s, e, 0, e, x_e, fp, stop_dist[i], xp)
        outs.append(out)
        last_win = (out.exit_price - out.entry) * s > 0
        # continue from the HTF bar during which the trade ended (a reversal re-enters on that same bar)
        exit_t = m.t[out.exit]
        i = max(i + 1, int(np.searchsorted(H.t + (H.t[1] - H.t[0]), exit_t, side="left")))
    return outs


# ---------------------------------------------------------------- the strategies
def turtle_s1(m: ict.Market, H: HTF) -> list[ict.Outcome]:
    h, lo, c = H.h, H.lo, H.c
    up20, dn20 = prev(roll_max(h, 20)), prev(roll_min(lo, 20))
    up10, dn10 = prev(roll_max(h, 10)), prev(roll_min(lo, 10))
    a = atr(h, lo, c, 20)
    return run_signals(m, H, h > up20, lo < dn20, lo < dn10, h > up10, 2 * a, tp_base=atr(h, lo, c, 14),
                       skip_after_win=True)


def donchian_long(m: ict.Market, H: HTF) -> list[ict.Outcome]:
    h, lo, c = H.h, H.lo, H.c
    up, dn = prev(roll_max(h, 20)), prev(roll_min(lo, 20))
    trend = c > sma(c, 200)
    z = np.zeros(len(c), bool)
    a = atr(h, lo, c, 14)
    return run_signals(m, H, (c > up) & trend, z, c < dn, z, 3 * a, tp_base=a)


def macd_ema(m: ict.Market, H: HTF) -> list[ict.Outcome]:
    h, lo, c = H.h, H.lo, H.c
    macd = ema(c, 12) - ema(c, 26)
    sig = ema(macd, 9)
    e100 = ema(c, 100)
    z = np.zeros(len(c), bool)
    a = atr(h, lo, c, 14)
    return run_signals(m, H, (c > e100) & (macd > sig), z, (macd < sig) & (c < e100), z, 3 * a, tp_base=a)


def simple_bollinger(m: ict.Market, H: HTF) -> list[ict.Outcome]:
    h, lo, c = H.h, H.lo, H.c
    src = (h + lo) / 2
    mid = sma(src, 20)
    sd = np.array([src[max(0, i - 19): i + 1].std() for i in range(len(src))])
    upper = mid + 2 * sd
    tenkan = (roll_max(h, 9) + roll_min(lo, 9)) / 2
    kijun = (roll_max(h, 26) + roll_min(lo, 26)) / 2
    span_a = np.roll((tenkan + kijun) / 2, 26)
    span_b = np.roll((roll_max(h, 52) + roll_min(lo, 52)) / 2, 26)
    span_a[:26] = np.nan
    span_b[:26] = np.nan
    z = np.zeros(len(c), bool)
    a = atr(h, lo, c, 14)
    return run_signals(m, H, (c > upper) & (c > span_a) & (c > span_b), z, c < mid, z, 3 * a, tp_base=a)


def dual_thrust(m: ict.Market, H: HTF, anchor_mult: int = 4) -> list[ict.Outcome]:
    """jesse DUAL_THRUST defaults: 21-bar range, coeff 0.71 up / 0.67 down, stop 2 x ATR(14); anchor = the
    higher timeframe jesse pairs with the trading one (4x, e.g. 1h -> 4h), using that anchor bar's open."""
    h, lo, c, o = H.h, H.lo, H.c, H.o
    n = len(c)
    rng = np.maximum(roll_max(c, 21) - roll_min(lo, 21), roll_max(h, 21) - roll_min(c, 21))
    span = H.t[1] - H.t[0]
    anchor_open = np.full(n, np.nan)
    cur = np.nan
    for i in range(n):
        if (H.t[i] // (span * anchor_mult)) * (span * anchor_mult) == H.t[i] or np.isnan(cur):
            cur = o[i]
        anchor_open[i] = cur
    up = anchor_open + 0.71 * rng
    dn = anchor_open - 0.67 * rng
    el, es = c > up, c < dn
    a = atr(h, lo, c, 14)
    return run_signals(m, H, el, es, es, el, 2 * a, tp_base=a)


def supertrend_ft(m: ict.Market, H: HTF) -> list[ict.Outcome]:
    h, lo, c = H.h, H.lo, H.c
    buy = supertrend_up(h, lo, c, 8, 4) & supertrend_up(h, lo, c, 9, 7) & supertrend_up(h, lo, c, 8, 1)
    sell = ~supertrend_up(h, lo, c, 16, 1) & ~supertrend_up(h, lo, c, 18, 3) & ~supertrend_up(h, lo, c, 18, 6)
    z = np.zeros(len(c), bool)
    a = atr(h, lo, c, 14)
    return run_signals(m, H, buy, z, sell, z, 3 * a, tp_base=a)


def hlhb(m: ict.Market, H: HTF) -> list[ict.Outcome]:
    h, lo, c, o = H.h, H.lo, H.c, H.o
    r = rsi((c + o) / 2, 10)
    e5, e10 = ema(c, 5), ema(c, 10)
    ax = adx(h, lo, c, 14)
    fifty = np.full(len(c), 50.0)
    entry = crossed_above(r, fifty) & crossed_above(e5, e10) & (ax > 25)
    exit_ = crossed_above(fifty, r) & crossed_above(e10, e5) & (ax > 25)
    z = np.zeros(len(c), bool)
    a = atr(h, lo, c, 14)
    return run_signals(m, H, entry, z, exit_, z, 3 * a, tp_base=a)


STRATEGIES = {"turtle_s1": turtle_s1, "donchian_long": donchian_long, "macd_ema": macd_ema,
              "simple_bollinger": simple_bollinger, "dual_thrust": dual_thrust, "supertrend_ft": supertrend_ft,
              "hlhb": hlhb}
