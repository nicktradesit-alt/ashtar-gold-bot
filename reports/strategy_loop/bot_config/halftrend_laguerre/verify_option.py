"""Check that run_bidask_backtest(laguerre_rsi_exit=(0.7, 0.8)) matches the research exit_signal run. Research only."""

from __future__ import annotations

import run_htlr as h
from run_htlr import engine


def main() -> None:
    windows = [("tune", o) for o in engine.TUNE_OFFSETS] + [("oos", o) for o in engine.OFFSETS]
    windows += [(f"wf{i}test", 0) for i in (1, 2, 3, 4)] + [("full", 0)]
    hooked = h.hooks(("lrsi", 0.7, 15, "exit"))
    for win, offset in windows:
        rows = [
            engine.run({"window": win, "offset": offset, "commission": True, "kw": kw, "keep": True})
            for kw in (hooked, {"laguerre_rsi_exit": (0.7, 0.8)})
        ]
        assert rows[0]["net_pnl"] == rows[1]["net_pnl"], (win, offset)
        assert rows[0]["trade_rows"] == rows[1]["trade_rows"], (win, offset)
        print(win, offset, rows[1]["net_pnl"], rows[1]["trades"])
    print("option matches the research exit on", len(windows), "runs")


if __name__ == "__main__":
    main()
