"""Check that run_bidask_backtest(variance_ratio_skip=...) reproduces the research gate's numbers."""

from __future__ import annotations

import json
import statistics
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from run_vr import engine  # noqa: E402

kw = {"variance_ratio_skip": (200, 4, 0.8)}


def run(win: str, offset: int = 0) -> float:
    return engine.run({"window": win, "offset": offset, "kw": kw})["net_pnl"]


got = {
    "tune_median": statistics.median(run("tune", o) for o in engine.TUNE_OFFSETS),
    "held_out": run("oos"),
    "held_out_starts": [run("oos", o) for o in engine.OFFSETS],
    "folds": [run(f"wf{i}test") for i in (1, 2, 3, 4)],
}
grid = json.loads((HERE / "variance_ratio.json").read_text())["grid"]
want = next(r for r in grid if r["setting"] == "60m n200 q4 thr1.25 revert_skip")
print(got)
assert got["tune_median"] == want["tune_median"]
assert got["held_out"] == want["held_out"]["net_pnl"]
assert got["held_out_starts"] == want["held_out_starts"]
assert got["folds"] == want["folds"]
print("matches the research gate")
