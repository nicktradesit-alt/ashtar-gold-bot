"""Score one bot (Task R20): design and latest years, month by month, plus where it wins and loses."""

from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import diag  # noqa: E402
import harness as h  # noqa: E402

_D: dict = {}


def data(files: list[str] | None = None) -> h.Data:
    key = tuple(files or [])
    if key not in _D:
        _D[key] = h.Data(files)
    return _D[key]


def score(name: str, outs: list, D: h.Data, periods: tuple[str, ...] = ("design", "latest"), save: bool = True) -> dict:
    res = {p: h.bot_run(D, outs, *h.PERIODS[p], keep=True) for p in periods}
    res["diag_design"] = diag.breakdown(D, outs, *h.PERIODS["design"])
    if save:
        (HERE / "results").mkdir(exist_ok=True)
        (HERE / "results" / f"{name}.json").write_text(json.dumps(res, indent=1, default=str))
    for p in periods:
        r = res[p]
        print(f"{name:10s} {p:7s} net {r['net']:>9.2f}  trades {r['trades']:4d} ({r['per_month']}/mo)  PF {r['pf']}  "
              f"DD {r['max_dd_pct']}%  win {r['win_rate']}  losing months {r['losing_months']}/{r['months']}"
              f"{'  HALTED' if r['halted'] else ''}")
    return res
