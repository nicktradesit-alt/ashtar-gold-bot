"""Robustness of the freqtrade Supertrend port on Nasdaq (Task R22): nudge every published parameter and count
how many neighbours still make money in each year; and pair it with Simple Bollinger 4h in one account."""

from __future__ import annotations

import itertools
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "ten_bots")]
import harness as h  # noqa: E402

h.MKT = h.NASDAQ
import ports  # noqa: E402
from five import HTF  # noqa: E402

YEARS = ("2021-2022", "2022-2023", "2023-2024", "2024-2025", "2025-2026")


def st(m, H, bm, bp, sm, sp):  # noqa: ANN001, ANN201
    hh, lo, c = H.h, H.lo, H.c
    buy = np.ones(len(c), bool)
    for mult, per in zip(bm, bp, strict=True):
        buy &= ports.supertrend_up(hh, lo, c, per, mult)
    sell = np.ones(len(c), bool)
    for mult, per in zip(sm, sp, strict=True):
        sell &= ~ports.supertrend_up(hh, lo, c, per, mult)
    z = np.zeros(len(c), bool)
    a = ports.atr(hh, lo, c, 14)
    return ports.run_signals(m, H, buy, z, sell, z, 3 * a, tp_base=a)


def main() -> None:
    D = h.Data()
    have = [y for y in YEARS if D.idx(h.YEARS[y][1]) - D.idx(h.YEARS[y][0]) > 10000]
    H = HTF(D.M, 60)
    base = dict(bm=(4, 7, 1), bp=(8, 9, 8), sm=(1, 3, 6), sp=(16, 18, 18))
    rows = []
    # one parameter at a time, -/+ 1 (multipliers) and -/+ 2 (periods)
    variants = [("published", base)]
    for key, step in (("bm", 1), ("bp", 2), ("sm", 1), ("sp", 2)):
        for idx, d in itertools.product(range(3), (-step, step)):
            v = {k: list(x) for k, x in base.items()}
            v[key][idx] = max(1, v[key][idx] + d)
            variants.append((f"{key}[{idx}]{d:+d}", {k: tuple(x) for k, x in v.items()}))
    for name, v in variants:
        o = st(D.M, H, **v)
        nets = [h.combine([h.bot_trades(D, o, *h.YEARS[y], risk=0.03)], *h.YEARS[y])["net"] for y in have]
        rows.append((name, nets))
        print(f"{name:14s}", [round(x) for x in nets], "positive", sum(x > 0 for x in nets), "/", len(nets),
              "total", round(sum(nets)), flush=True)
    pos = [sum(x > 0 for x in n) for _, n in rows]
    print("neighbours:", len(rows) - 1, "| all years positive:", sum(p == len(have) for p in pos[1:]),
          "| total > 0:", sum(sum(n) > 0 for _, n in rows[1:]))
    # pair with Simple Bollinger 4h, 3% each, one account
    o1 = st(D.M, H, **base)
    o2 = ports.simple_bollinger(D.M, HTF(D.M, 240))
    pair = {}
    for y in have:
        w = h.YEARS[y]
        r = h.combine([h.bot_trades(D, o1, *w, risk=0.03), h.bot_trades(D, o2, *w, risk=0.03)], *w, keep=True)
        pair[y] = {k: r[k] for k in ("net", "trades", "pf", "win_rate", "max_dd_pct", "losing_months", "months",
                                     "halted")}
        print("PAIR", y, pair[y], flush=True)
    (HERE / "robust_nasdaq.json").write_text(json.dumps({"years": have, "variants": rows, "pair": pair}, indent=1,
                                                         default=str))


if __name__ == "__main__":
    main()
