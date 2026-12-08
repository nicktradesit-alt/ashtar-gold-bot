"""Check that run_bidask_backtest(ultimate_oscillator_exit=70) matches the research exit_signal run. Research only."""

from __future__ import annotations

import run_uo_rvi as u
from run_uo_rvi import engine


def main() -> None:
    windows = [("tune", o) for o in engine.TUNE_OFFSETS] + [("oos", o) for o in engine.OFFSETS]
    windows += [(f"wf{i}test", 0) for i in (1, 2, 3, 4)] + [("full", 0)]
    hooked = u.hooks(("uo", 70, 15, "exit"))
    for win, offset in windows:
        rows = [
            engine.run({"window": win, "offset": offset, "commission": True, "kw": kw, "keep": True})
            for kw in (hooked, {"ultimate_oscillator_exit": 70.0})
        ]
        assert rows[0]["net_pnl"] == rows[1]["net_pnl"], (win, offset)
        assert rows[0]["trade_rows"] == rows[1]["trade_rows"], (win, offset)
        print(win, offset, rows[1]["net_pnl"], rows[1]["trades"])
    print("option matches the research exit on", len(windows), "runs")


if __name__ == "__main__":
    main()
