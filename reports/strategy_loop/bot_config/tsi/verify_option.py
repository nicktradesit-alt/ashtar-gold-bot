"""Check that the opt-in engine setting reproduces the research gate on every protocol run. Research only."""

from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import run_tsi  # noqa: E402
from run_tsi import engine  # noqa: E402


def main() -> None:
    research = run_tsi.hooks(("gate", 15, (13, 7, 7), "chase_half"))
    option = {"tsi_stretch_half": (13, 7, 25.0)}
    runs = [("tune", o) for o in engine.TUNE_OFFSETS] + [("oos", o) for o in engine.OFFSETS]
    runs += [(f"wf{i}test", 0) for i in (1, 2, 3, 4)] + [("full", 0)]
    for window, offset in runs:
        a, b = (engine.run({"window": window, "offset": offset, "keep": True, "kw": kw}) for kw in (research, option))
        assert a["trade_rows"] == b["trade_rows"], (window, offset)
        print(window, offset, a["net_pnl"], b["net_pnl"], "same trades")


if __name__ == "__main__":
    main()
