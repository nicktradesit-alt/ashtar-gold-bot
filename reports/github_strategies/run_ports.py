"""Backtest the GitHub strategy ports on gold and Nasdaq, every year, 1h and 4h (Task R22). Research only.
Same accounting as reports/ten_bots: $2,000 each year, 3% risk to the stop, 27% halt, real bid/ask."""

from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "ten_bots")]
import harness as h  # noqa: E402
import ports  # noqa: E402
from five import HTF  # noqa: E402

YEARS = ("2021-2022", "2022-2023", "2023-2024", "2024-2025", "2025-2026")


def main(market: str) -> None:
    h.MKT = h.NASDAQ if market == "nasdaq" else h.GOLD
    D = h.Data()
    out: dict = {}
    have = [y for y in YEARS if D.idx(h.YEARS[y][1]) - D.idx(h.YEARS[y][0]) > 10000]
    for mins in (60, 240):
        H = HTF(D.M, mins)
        for name, fn in ports.STRATEGIES.items():
            o = fn(D.M, H)
            res = {y: h.combine([h.bot_trades(D, o, *h.YEARS[y], risk=0.03)], *h.YEARS[y]) for y in have}
            key = f"{name}@{mins // 60}h"
            out[key] = {y: {k: r[k] for k in ("net", "trades", "pf", "win_rate", "max_dd_pct", "halted")}
                        for y, r in res.items()}
            print(market, f"{key:24s}", " ".join(f"{y[2:4]}:{res[y]['net']:>7.0f}{'H' if res[y]['halted'] else ' '}"
                                                  f"({res[y]['trades']})" for y in have),
                  " total", round(sum(r["net"] for r in res.values())), flush=True)
    (HERE / f"ports_{market}.json").write_text(json.dumps(out, indent=1, default=str))


if __name__ == "__main__":
    main(sys.argv[1])
