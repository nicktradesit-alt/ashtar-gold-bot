"""EMA pullback entries as a standalone, additional entry source (backtest research only; no orders).

Signal at entry bar i (known at its open, closed bars only): the last closed entry-timeframe bar
dipped to EMA L and closed back on the trend side (low <= EMA <= close for buys, mirror for sells),
EMA L slopes the trade's way on the entry timeframe, and the EMA alignment score on a higher timeframe
is >= 0.8 for buys (<= 0.2 for sells). Simulated with reports/m1_confluence/sim.py: market entry at
the bar open (buy at ask, sell at bid), stop = k x ATR(15m), target = R x stop, stop checked first
inside a bar, gaps fill at the open, max hold 8 hours, hour block and news skip as the default,
$2,000, 3.5% risk, 27% halt, 10% daily cap, 0.01-lot minimum, $7/lot (and $0 for the top rows).
Gold only. Usage: python reports/ema_grid/triggers.py
"""

from __future__ import annotations

# ruff: noqa: E501
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "m1_confluence"))
import emafeat  # noqa: E402
import engine as E  # noqa: E402
import sim  # noqa: E402
import ta  # noqa: E402
from run_m1 import _release_block  # noqa: E402

LS = (20, 21, 34, 50, 55, 89, 100, 144, 200)
ALIGN = (15, 60)
STOPS = (1.5, 2.0)
TARGETS = (1.0, 1.5)
_C: dict[int, dict] = {}


def _ctx(tf: int) -> dict:
    if tf not in _C:
        d = E.data("gold")
        t5, b5, a5, _ = d[5]
        t, b, a, F = d[tf]
        mid = (b5 + a5) / 2
        kt, _, kh, kl, kc = emafeat._resample(t5, mid[:, 0], mid[:, 1], mid[:, 2], mid[:, 3], 15)
        atr15 = ta.atr(kh, kl, kc, 14)
        j = np.searchsorted(kt + 900, t, side="right") - 1
        atr = np.where(j >= 0, atr15[np.maximum(j, 0)], np.nan)
        hours = (t // 3600) % 24
        allowed = ~np.isin(hours, E.HOURS) & ~_release_block(t)
        _C[tf] = {"t": t, "b": b, "a": a, "F": F, "atr": atr, "allowed": allowed}
    return _C[tf]


def signal(F: emafeat.Features, tf: int, L: int, align: int) -> np.ndarray:
    bull, bear = F.bounce[(tf, L)]
    sl = F.slope[(tf, L)]
    sc = F.score[align]
    buy = bull & (sl > 0) & (sc >= 0.8)
    sell = bear & (sl < 0) & (sc <= 0.2)
    return np.where(buy & ~sell, 1, np.where(sell & ~buy, -1, 0))


def job(spec: dict) -> dict:
    tf = spec["tf"]
    c = _ctx(tf)
    lo, hi = E.window(spec["window"])
    t = c["t"]
    s = slice(int(np.searchsorted(t, lo.timestamp())), int(np.searchsorted(t, (hi or E.DATA_END).timestamp())))
    sig = signal(c["F"], tf, spec["L"], spec["align"])
    cfg = sim.SimConfig(stop_k=spec["stop_k"], target_r=spec["target_r"], commission_rt=spec["commission"],
                        max_hold=8 * 60 // tf, cooldown=30 // tf)  # fmt: skip
    r = sim.simulate(t[s], c["b"][s], c["a"][s], sig[s], c["atr"][s], c["allowed"][s], cfg)
    pn = [float(x["pnl"]) for x in r["trades"]]
    rv = [float(x["pnl"]) / (float(x["stop_distance"]) * float(x["lots"]) * 100) for x in r["trades"]]
    mo = E.months(lo, hi or E.DATA_END)
    return {**spec, "trades": len(pn), "trades_per_month": round(len(pn) / mo, 1), "net_pnl": round(r["net_pnl"], 2),
            "win_rate": round(sum(p > 0 for p in pn) / len(pn), 4) if pn else None, "max_dd_pct": round(100 * r["max_dd"], 2),
            "avg_r": round(float(np.mean(rv)), 3) if rv else None, "halted": r["halted"], "orders_sent": False}  # fmt: skip


def main() -> None:
    specs = [{"tf": tf, "L": L, "align": al, "stop_k": s, "target_r": r, "window": w, "commission": 7.0}
             for tf in (15, 5) for L in LS for al in ALIGN for s in STOPS for r in TARGETS for w in ("tune", "oos")]  # fmt: skip
    with ProcessPoolExecutor(8) as pool:
        rows = list(pool.map(job, specs, chunksize=4))
        extra = []
        for tf in (15, 5):
            top = sorted([r for r in rows if r["tf"] == tf and r["window"] == "tune"], key=lambda r: -r["net_pnl"])[:5]
            extra += [{**{k: r[k] for k in ("tf", "L", "align", "stop_k", "target_r")}, "window": w, "commission": 0.0}
                      for r in top for w in ("tune", "oos")]  # fmt: skip
        rows += list(pool.map(job, extra, chunksize=2))
    out = {"generated": datetime.now().astimezone().isoformat(timespec="seconds"), "n_combos": len(specs) // 2, "rows": rows,
           "orders_sent": False}  # fmt: skip
    (HERE / "triggers.json").write_text(json.dumps(out, indent=1))
    for tf in (15, 5):
        tu = sorted(
            [r for r in rows if r["tf"] == tf and r["window"] == "tune" and r["commission"] == 7.0],
            key=lambda r: -r["net_pnl"],
        )
        print(tf, "tune positive", sum(r["net_pnl"] > 0 for r in tu), "/", len(tu))
        for r in tu[:5]:
            o = next(x for x in rows if x["window"] == "oos" and x["commission"] == 7.0
                     and all(x[k] == r[k] for k in ("tf", "L", "align", "stop_k", "target_r")))  # fmt: skip
            print(
                "  ",
                r["L"],
                r["align"],
                r["stop_k"],
                r["target_r"],
                r["trades"],
                r["net_pnl"],
                "| oos",
                o["trades"],
                o["net_pnl"],
                o["halted"],
            )


if __name__ == "__main__":
    main()
