"""Does the bot's existing EMA filter help? 15m default (hour block) with its EMA rule swapped.

E4 = EMA 25 above/below EMA 50 on 1h in the trade direction (current default). E1 = price above/below
EMA 250; E2 = 25/50/100 fully stacked; none = no EMA rule. Same windows and costs as study.py.
Backtest only; no orders. Usage: python reports/ema_grid/existing_ema.py
"""

from __future__ import annotations

import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import engine as E  # noqa: E402

VARIANTS = {
    "E4 1h (current)": {},
    "no EMA rule": {"ema_mode": "none"},
    "E1 1h (price vs EMA 250)": {"ema_mode": "E1"},
    "E2 1h (25/50/100 stacked)": {"ema_mode": "E2"},
    "E4 15m": {"ema_source": "15m"},
}


def main() -> None:
    specs = []
    for name, kw in VARIANTS.items():
        specs += [{"variant": name, "kw": kw, "window": "tune", "offset": o} for o in E.TUNE_OFFSETS]
        specs += [{"variant": name, "kw": kw, "window": "oos", "offset": o} for o in E.OFFSETS]
        specs += [{"variant": name, "kw": kw, "window": f"wf{k}test"} for k in range(1, 5)]
        specs += [{"variant": name, "kw": kw, "window": "full"}]
    with ProcessPoolExecutor(8) as pool:
        rows = list(pool.map(E.run, specs, chunksize=2))
    (HERE / "existing_ema.json").write_text(json.dumps({"rows": rows, "orders_sent": False}, indent=1, default=str))


if __name__ == "__main__":
    main()
