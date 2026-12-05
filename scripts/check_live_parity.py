"""Check that the live decision (live_signal.decide_15m) opens the same trades as the backtest.

For a random sample of the default backtest's entries on the Dukascopy year, the live check is
given only the closed 15m bars before the entry bar (last N bars) and a quote at the backtest's
fill price. It must return the same side and the same stop distance. Backtest research data
only; no broker contact.

    PYTHONPATH=src python scripts/check_live_parity.py
Result when added (Dec 2026): 40/40 matched with 7,000+ bars of history; 32/40 with 5,000.
"""

from __future__ import annotations

import random
import sys
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "reports" / "ema_grid"), str(ROOT / "reports" / "indicator_research")]
import engine  # noqa: E402

from ashtar_bot.historical_backtest import run_bidask_backtest  # noqa: E402
from ashtar_bot.live_signal import decide_15m  # noqa: E402
from ashtar_bot.settings import TradingSettings  # noqa: E402


def main(history_bars: int = 9000, sample_size: int = 40) -> int:
    t, b, a, _ = engine.data("gold")[15]
    kw = {k: v for k, v in engine.DEFAULT_KW.items() if not k.startswith("_")}
    trades = run_bidask_backtest(t, b, a, costs=engine.costs("gold", True), starting_balance=engine.BALANCE,
                                 **kw)["trade_list"]
    pool = [x for x in trades if x["entry_index"] > history_bars]
    random.seed(2)
    sample = random.sample(pool, min(sample_size, len(pool)))
    ok = 0
    for x in sample:
        i, side, fill = x["entry_index"], x["side"], x["entry"]
        spread = float(a[i, 0] - b[i, 0])
        bid, ask = (fill - spread, fill) if side == "buy" else (fill, fill + spread)
        lo = i - history_bars
        sig = decide_15m(t[lo:i], b[lo:i], a[lo:i], bid, ask, int(t[i]), datetime.fromtimestamp(int(t[i]), UTC),
                         TradingSettings(), 3)
        good = sig is not None and sig.side == side and abs(sig.stop_distance - x["stop_distance"]) < 1e-6
        ok += good
        if not good:
            print("mismatch", x["entry_time"], side, None if sig is None else sig.side)
    print(f"matched {ok} of {len(sample)} with {history_bars} bars of history")
    return 0 if ok == len(sample) else 1


if __name__ == "__main__":
    raise SystemExit(main())
