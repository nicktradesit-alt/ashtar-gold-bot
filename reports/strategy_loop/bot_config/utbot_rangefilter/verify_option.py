"""Check that run_bidask_backtest(ut_bot_exit=(10, 2.0)) matches the research exit_signal run. Research only."""

from __future__ import annotations

import robust_utrf as r
from run_utrf import engine


def main() -> None:
    windows = [("tune", o) for o in engine.TUNE_OFFSETS] + [("oos", o) for o in engine.OFFSETS]
    windows += [(f"wf{i}test", 0) for i in (1, 2, 3, 4)] + [("full", 0)]
    hooked = {"exit_signal": r.exit_arrays("gold", ("ut", 10, 2.0))}
    for win, offset in windows:
        rows = [
            engine.run({"window": win, "offset": offset, "commission": True, "kw": kw, "keep": True})
            for kw in (hooked, {"ut_bot_exit": (10, 2.0)})
        ]
        assert rows[0]["net_pnl"] == rows[1]["net_pnl"], (win, offset)
        assert rows[0]["trade_rows"] == rows[1]["trade_rows"], (win, offset)
        print(win, offset, rows[1]["net_pnl"], rows[1]["trades"])
    print("option matches the research gate on", len(windows), "runs")


if __name__ == "__main__":
    main()
