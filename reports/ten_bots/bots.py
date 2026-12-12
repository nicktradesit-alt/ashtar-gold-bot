"""The ten bots (Task R20). Each returns a list of ict.Outcome on the 15m bid/ask series. Research only.

Every bot: stop and target fixed when the trade opens, one position at a time, no averaging or martingale.
A limit fill and a stop on the same 15m bar count as a stop (conservative).
"""

from __future__ import annotations

from dataclasses import dataclass, field

import ict
import numpy as np
from five import HTF


def walk_from(m: ict.Market, j: int, side: int, fp: float, sp: float, tp: float, last: int) -> ict.Outcome | None:
    """Position opened at price fp during bar j (limit fill). Exits on bid for longs, ask for shorts."""
    dist = (fp - sp) * side
    if dist <= 0 or (tp - fp) * side <= 0:
        return None
    last = min(last, m.n - 1)
    for k in range(j, last + 1):
        lo_x = m.bid[k, 2] if side > 0 else m.ask[k, 2]
        hi_x = m.bid[k, 1] if side > 0 else m.ask[k, 1]
        if (side > 0 and lo_x <= sp) or (side < 0 and hi_x >= sp):
            return ict.Outcome(side, j, 0, j, k, fp, dist, sp)
        if k > j and ((side > 0 and hi_x >= tp) or (side < 0 and lo_x <= tp)):
            return ict.Outcome(side, j, 0, j, k, fp, dist, tp)
    xp = m.bid[last, 3] if side > 0 else m.ask[last, 3]
    return ict.Outcome(side, j, 0, j, last, fp, dist, float(xp))


@dataclass
class Zone:
    side: int          # +1 demand (buy), -1 supply (sell)
    prox: float
    dist: float
    born: int          # first 15m bar it may trade
    k: int             # 1h index of the leg-out candle
    kind: str          # RBR, DBR, DBD, RBD
    touches: int = 0
    meta: dict = field(default_factory=dict)


def find_zones(H: HTF, leg_atr: float = 1.0, max_base: int = 3, min_h: float = 0.2, max_h: float = 2.5) -> list[Zone]:
    o, h, lo, c, atr = H.o, H.h, H.lo, H.c, H.atr
    rng = np.maximum(h - lo, 1e-9)
    body = np.abs(c - o)
    boring = body <= 0.5 * rng
    out: list[Zone] = []
    for k in range(max_base + 2, len(c)):
        a = atr[k]
        if not np.isfinite(a) or body[k] < leg_atr * a or body[k] < 0.6 * rng[k]:
            continue
        n = 0
        while n < max_base and boring[k - 1 - n]:
            n += 1
        if n == 0:
            continue
        b0, b1 = k - n, k  # base = [b0, k)
        d = 1 if c[k] > o[k] else -1
        if d > 0 and c[k] <= h[b0:b1].max():
            continue
        if d < 0 and c[k] >= lo[b0:b1].min():
            continue
        tops, bots = np.maximum(o[b0:b1], c[b0:b1]), np.minimum(o[b0:b1], c[b0:b1])
        if d > 0:
            prox, dist = float(tops.max()), float(min(lo[b0:b1].min(), lo[k]))
        else:
            prox, dist = float(bots.min()), float(max(h[b0:b1].max(), h[k]))
        height = abs(prox - dist)
        if not (min_h * a <= height <= max_h * a):
            continue
        leg_in = c[b0 - 1] - o[b0 - 1]
        kind = ("RBR" if leg_in > 0 else "DBR") if d > 0 else ("DBD" if leg_in < 0 else "RBD")
        out.append(Zone(d, prox, dist, int(H.entry[k]), k, kind, meta={"leg": float(body[k] / a), "base": n}))
    return out


@dataclass
class ZoneCfg:
    rr: float = 2.0
    buf: float = 0.1          # stop beyond distal, in 15m ATR
    life_bars: int = 480      # 5 days of 15m bars
    max_hold: int = 192       # 2 days
    trend: str = "none"       # none | ht (1h+4h HyperTrend agree) | h4_flow
    kinds: tuple[str, ...] = ("RBR", "DBR", "DBD", "RBD")
    confirm: str = "limit"    # limit (set-and-wait at proximal) | close (15m close back outside after a touch)
    target: str = "rr"        # rr | opp (nearest opposing fresh zone, at least 1.5R)
    sessions: tuple[float, float] | None = None  # NY-hour window for entries
    min_leg: float = 1.0


def zone_trades(m: ict.Market, H: HTF, cfg: ZoneCfg) -> list[ict.Outcome]:
    zones = [z for z in find_zones(H, leg_atr=cfg.min_leg) if z.kind in cfg.kinds]
    zones.sort(key=lambda z: z.born)
    bias = None if cfg.trend == "none" else m.bias[cfg.trend]
    live: list[Zone] = []
    zi = 0
    outs: list[ict.Outcome] = []
    busy = -1
    armed: list[tuple[Zone, int]] = []  # for confirm=close: zone touched at bar, waiting for a close back out
    for j in range(50, m.n - 1):
        while zi < len(zones) and zones[zi].born <= j:
            live.append(zones[zi])
            zi += 1
        if not live and not armed:
            continue
        a = m.atr[j]
        keep = []
        fired = None
        for z in live:
            if j - z.born > cfg.life_bars:
                continue
            # invalidated: a 15m close beyond the distal line
            if (z.side > 0 and m.c[j] < z.dist) or (z.side < 0 and m.c[j] > z.dist):
                continue
            touched = (m.ask[j, 2] <= z.prox) if z.side > 0 else (m.bid[j, 1] >= z.prox)
            if not touched:
                keep.append(z)
                continue
            # first touch uses the zone (fresh zones only)
            if fired is None and j > busy:
                fired = z
        live = keep
        if cfg.confirm == "close":
            new_armed = []
            entry = None
            for z, t0 in armed:
                if j - t0 > 8 or ((z.side > 0 and m.c[j] < z.dist) or (z.side < 0 and m.c[j] > z.dist)):
                    continue
                if entry is None and j > busy and ((z.side > 0 and m.c[j] > z.prox) or (z.side < 0 and m.c[j] < z.prox)):
                    entry = z
                    continue
                new_armed.append((z, t0))
            armed = new_armed
            if fired is not None:
                armed.append((fired, j))
            fired = entry
        if fired is None or j <= busy or not np.isfinite(a):
            continue
        z = fired
        s = z.side
        if bias is not None and bias[j] != s:
            continue
        if cfg.sessions is not None and not (cfg.sessions[0] <= m.nyh[j] < cfg.sessions[1]):
            continue
        if cfg.confirm == "limit":
            op = m.ask[j, 0] if s > 0 else m.bid[j, 0]
            fp = float(min(op, z.prox)) if s > 0 else float(max(op, z.prox))
            if (s > 0 and fp <= z.dist) or (s < 0 and fp >= z.dist):
                continue
            j0 = j
        else:
            j0 = j + 1
            fp = float(m.ask[j0, 0] if s > 0 else m.bid[j0, 0])
        sp = z.dist - s * cfg.buf * a
        risk = (fp - sp) * s
        if risk <= 0.2 * a:
            continue
        if cfg.target == "opp":
            opp = [x.prox for x in live if x.side == -s and (x.prox - fp) * s >= 1.5 * risk]
            if not opp:
                continue
            tp = min(opp, key=lambda p: abs(p - fp))
        else:
            tp = fp + s * cfg.rr * risk
        o = walk_from(m, j0, s, fp, sp, tp, j0 + cfg.max_hold)
        if o is not None:
            o.meta = {"kind": z.kind}  # type: ignore[attr-defined]
            outs.append(o)
            busy = o.exit
    return outs
