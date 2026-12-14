"""The best gold bots on the Nasdaq 100 CFD, then a small set of Nasdaq tweaks (Task R21). Research only.

Data: Dukascopy USATECHIDXUSD 5m bid/ask, Nov 2021 - Nov 2026, rolled up to 15m. Contract (RESEARCH ASSUMPTION,
typical offshore NAS100/US100 CFD): $1 per index point per lot, 0.01 lot steps, 1:20 leverage, no commission, the
real Dukascopy bid/ask spread. Each year starts from $2,000; the 27% trailing halt applies.
Tweaks are chosen on the choose years (Nov 2021-22, Nov 2023-24) only and judged on the check years (Nov 2024-26);
Nov 2022-23 is held back as a final exam.
"""

from __future__ import annotations

import itertools
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "ten_bots"))
import harness as h  # noqa: E402

h.MKT = h.NASDAQ
import bot9  # noqa: E402
import bot10  # noqa: E402
import bots  # noqa: E402
from five import HTF  # noqa: E402

CHOOSE = ("2021-2022", "2023-2024")
CHECK = ("2024-2025", "2025-2026")  # 2022-23 is held back as the final exam
YEARS = CHOOSE + CHECK


def gate(D: h.Data, vol: float | None, long_only: bool) -> dict[str, np.ndarray] | None:
    if vol is None and not long_only:
        return None
    ok = h.daily_range_gate(D, vol)["buy"] if vol is not None else np.ones(len(D.t15))
    return {"buy": ok, "sell": ok * (0.0 if long_only else 1.0)}


def row(r: dict) -> dict:
    return {k: r[k] for k in ("net", "trades", "pf", "win_rate", "max_dd_pct", "losing_months", "months", "halted")}


def main() -> None:
    D = h.Data()
    H = HTF(D.M, 60)
    out: dict = {"assumptions": __doc__, "base": {}, "default_tweaks": {}, "zone_tweaks": {}}
    zones = bots.zone_trades(D.M, H, bot9.ZONES)
    for y in YEARS:
        w = h.YEARS[y]
        out["base"][y] = {"default": row(h.default_run(D, *w)),
                          "bot5": row(h.combine([h.bot_trades(D, zones, *w)], *w)),
                          "bot9": row(bot9.run(D, *w)), "bot10": row(bot10.run(D, *w))}
        print(y, {k: (v["net"], v["halted"]) for k, v in out["base"][y].items()}, flush=True)
    for session, long_only, vol, tscale in itertools.product(("all", "rth"), (False, True), (None, 1.5),
                                                              (1.0, 0.5, 0.25)):
        name = f"{session}|{'long' if long_only else 'both'}|vol{vol}|target x{tscale}"
        g = gate(D, vol, long_only)
        res = {}
        for y in YEARS:
            w = h.YEARS[y]
            kw: dict = {"entry_session": session, "target_scale": tscale}
            if g is not None:
                kw["entry_gate"] = g
            res[y] = row(h.default_run(D, *w, **kw))
        out["default_tweaks"][name] = res
        print("default", name, [(res[y]["net"], res[y]["halted"]) for y in YEARS], flush=True)
    for trend, long_only, vol in itertools.product(("ht", "none"), (False, True), (None, 1.5)):
        name = f"trend {trend}|{'long' if long_only else 'both'}|vol{vol}"
        cfg = bots.ZoneCfg(trend=trend, buf=0.5, kinds=("RBR", "DBR", "DBD") if not long_only else ("RBR", "DBR"))
        o = bots.zone_trades(D.M, H, cfg)
        if vol is not None:
            gz = h.daily_range_gate(D, vol)["buy"]
            o = [z for z in o if gz[z.fill] > 0]
        res = {y: row(h.combine([h.bot_trades(D, o, *h.YEARS[y])], *h.YEARS[y])) for y in YEARS}
        out["zone_tweaks"][name] = res
        print("zones", name, [(res[y]["net"], res[y]["halted"]) for y in YEARS], flush=True)
    (HERE / "nasdaq.json").write_text(json.dumps(out, indent=1, default=str))


if __name__ == "__main__":
    main()
