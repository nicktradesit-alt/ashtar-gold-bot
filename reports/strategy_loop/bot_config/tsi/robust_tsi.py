"""Robustness checks for the one passing TSI setting (15m 13/7/7 chase_half). Research only.

Neighbouring lengths and thresholds, other costs, a late reading, and time-shifted copies of the same flags
(same share and clustering, unrelated timing).
"""

from __future__ import annotations

import itertools
import json
import statistics
import sys
from multiprocessing import Pool
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import run_tsi  # noqa: E402
from run_tsi import engine  # noqa: E402

LENGTHS = (13, 7, 7)
LEVEL = 25.0
_DEFAULT: dict[float, dict] = {}


def flags(lengths: tuple, level: float, lag: int = 0) -> tuple[np.ndarray, np.ndarray]:
    """(reduce buy, reduce sell) from the last 15m bar closed before each 15m open, minus `lag` bars."""
    _, now, _, _, _ = run_tsi.closed_values(15, lengths, -900 * lag)
    return now >= level, now <= -level


def score(job: dict) -> dict:
    buy, sell = flags(tuple(job.get("lengths", LENGTHS)), job.get("level", LEVEL), job.get("lag", 0))
    if "shift" in job:
        buy, sell = np.roll(buy, job["shift"]), np.roll(sell, job["shift"])
    gated = {"entry_gate": {"buy": np.where(buy, 0.5, 1.0), "sell": np.where(sell, 0.5, 1.0)}}
    commission = job.get("commission_rt", 7.0)

    def collect(kw: dict) -> dict:
        def run(win: str, offset: int = 0) -> float:
            engine.COMMISSION_RT = commission
            return engine.run({"window": win, "offset": offset, "kw": kw})["net_pnl"]

        return {
            "tune": statistics.median(run("tune", o) for o in engine.TUNE_OFFSETS),
            "held": run("oos"),
            "starts": [run("oos", o) for o in engine.OFFSETS],
            "folds": [run(f"wf{i}test") for i in (1, 2, 3, 4)],
        }

    if commission not in _DEFAULT:  # per worker process
        _DEFAULT[commission] = collect({})
    d, g = _DEFAULT[commission], collect(gated)
    starts = sum(a > b for a, b in zip(g["starts"], d["starts"], strict=True))
    folds = sum(a > b for a, b in zip(g["folds"], d["folds"], strict=True))
    return {
        **job,
        "default_tune": d["tune"], "tune": g["tune"], "default_held": d["held"], "held": g["held"],
        "starts_beat": starts, "folds_beat": folds, "folds": g["folds"],
        "pass": bool(g["tune"] > d["tune"] and g["held"] > d["held"] and starts >= 5 and folds >= 3),
    }


def main() -> None:
    jobs = [{"check": "neighbour", "lengths": ln, "level": lv} for ln, lv in itertools.product(
        ((11, 6, 6), (13, 7, 7), (15, 8, 8), (18, 9, 9)), (20.0, 22.5, 25.0, 27.5, 30.0))]
    jobs += [{"check": f"cost ${c}", "commission_rt": c} for c in (0.0, 14.0, 30.0)]
    jobs += [{"check": f"late {k} bars", "lag": k} for k in (1, 2)]
    rng = np.random.default_rng(1)
    size = engine.data("gold")[15][0].size
    jobs += [{"check": "shifted flag", "shift": int(s)} for s in rng.integers(2000, size - 2000, 40)]
    with Pool(2) as pool:
        rows = pool.map(score, jobs, chunksize=1)
    (HERE / "robust.json").write_text(json.dumps({"orders_sent": False, "checks": rows}, indent=1) + "\n")
    for r in rows:
        if r["check"] != "shifted flag":
            print(r["check"], r.get("lengths", ""), r.get("level", ""),
                  f"tune {r['tune']:,.0f}/{r['default_tune']:,.0f}",
                  f"held {r['held']:,.0f}/{r['default_held']:,.0f}", f"{r['starts_beat']}/7 {r['folds_beat']}/4",
                  "PASS" if r["pass"] else "no")
    near = [r for r in rows if r["check"] == "neighbour"]
    both = sum(r["tune"] > r["default_tune"] and r["held"] > r["default_held"] for r in near)
    print("neighbours passing", sum(r["pass"] for r in near), "/", len(near), "beat tune+held", both)
    sh = [r for r in rows if r["check"] == "shifted flag"]
    real = next(r for r in near if tuple(r["lengths"]) == LENGTHS and r["level"] == LEVEL)
    print("shifted: pass", sum(r["pass"] for r in sh), "of", len(sh),
          "tune>=real", sum(r["tune"] >= real["tune"] for r in sh),
          "held>=real", sum(r["held"] >= real["held"] for r in sh),
          "both>=real", sum(r["tune"] >= real["tune"] and r["held"] >= real["held"] for r in sh))


if __name__ == "__main__":
    main()
