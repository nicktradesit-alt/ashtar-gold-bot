"""Held-back final exam (Task R22): every Nasdaq candidate on 2022-11-09 to 2023-11-09, never used to choose."""

from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "ten_bots")]
import harness as h  # noqa: E402

h.MKT = h.NASDAQ
import bot10  # noqa: E402
import ports  # noqa: E402
from five import HTF  # noqa: E402

W = h.YEARS["2022-2023"]
KEYS = ("net", "trades", "pf", "win_rate", "max_dd_pct", "losing_months", "months", "halted")


def summary(r: dict) -> dict:
    return {k: (float(r[k]) if not isinstance(r[k], bool) else r[k]) for k in KEYS if k in r}


def main() -> None:
    D = h.Data()
    assert D.idx(W[1]) - D.idx(W[0]) > 10000, "2022-23 Nasdaq data missing"
    out = {}
    for tf in (60, 240):
        H = HTF(D.M, tf)
        for name, fn in ports.STRATEGIES.items():
            o = fn(D.M, H)
            r = h.combine([h.bot_trades(D, o, *W, risk=0.03)], *W, keep=True)
            out[f"{name}@{tf // 60}h"] = summary(r)
            print(f"{name}@{tf // 60}h", out[f"{name}@{tf // 60}h"], flush=True)
    out["ashtar_default"] = summary(h.default_run(D, *W))
    out["bot10"] = summary(bot10.run(D, *W, keep=True))
    print("default", out["ashtar_default"], "\nbot10", out["bot10"])
    (HERE / "exam_2022.json").write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
