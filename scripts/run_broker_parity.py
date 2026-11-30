"""Compare recorded broker M5 history with the Dukascopy download.

Usage, after ``ashtar preflight --live --record data/runtime/gatesfx`` and the Dukascopy download:

    .venv/bin/python scripts/run_broker_parity.py data/runtime/gatesfx/history.json [bid|ask]

The broker side defaults to the instrument's barSource if it was recorded, else bid.
Writes reports/broker_parity.json and reports/broker_parity.md.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

from ashtar_bot.parity import compare_m5

DATA = Path("data/dukascopy/xauusd_m5_bidask.npz")


def main() -> None:
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    history_path = Path(sys.argv[1])
    payload = json.loads(history_path.read_text())
    bars = payload.get("d", {}).get("barDetails", [])
    side = sys.argv[2] if len(sys.argv) > 2 else _bar_source(history_path.parent)
    if side not in ("bid", "ask"):
        raise SystemExit("side must be bid or ask")
    if not DATA.exists():
        raise SystemExit(f"{DATA} is missing; run scripts/download_dukascopy_xauusd.py first")
    packed = np.load(DATA)
    result = compare_m5(bars, packed["time"], packed[side])
    result.update(broker_file=str(history_path), dukascopy_side=side, broker_bars=len(bars))
    Path("reports").mkdir(exist_ok=True)
    Path("reports/broker_parity.json").write_text(json.dumps(result, indent=2))
    Path("reports/broker_parity.md").write_text(_markdown(result))
    keys = ("ok", "stamp_meaning", "matched", "median_close_gap", "touch_agreement")
    print(json.dumps({key: result.get(key) for key in keys}))


def _bar_source(folder: Path) -> str:
    instruments = folder / "instruments.json"
    if instruments.exists():
        rows = json.loads(instruments.read_text()).get("d", {}).get("instruments", [])
        for row in rows:
            source = str(row.get("barSource", "")).lower()
            if source in ("bid", "ask"):
                return source
    return "bid"


def _markdown(result: dict[str, object]) -> str:
    if not result.get("ok"):
        return f"# Broker vs Dukascopy M5 parity\n\nNo overlapping bars: {result.get('reason')}.\n"
    lines = [
        "# Broker vs Dukascopy M5 parity",
        "",
        f"- Broker bars: {result['broker_bars']}, matched to Dukascopy {result['dukascopy_side']}: {result['matched']}",
        f"- Bar stamp `t` looks like the bar's **{str(result['stamp_meaning']).removeprefix('t_is_')}**"
        + ("" if result.get("stamp_confident") else " (not conclusive)"),
        f"- Close gap: median {result['median_close_gap']} ({result['median_close_gap_ticks']} ticks), "
        f"95th percentile {result['p95_close_gap']}, mean signed {result['mean_signed_close_gap']}",
    ]
    if "touch_agreement" in result:
        lines.append(
            f"- Snapshot touches: broker {result['broker_touches']}, Dukascopy {result['reference_touches']}, "
            f"same bar and side {result['same_bar_same_side']} (agreement {result['touch_agreement']})"
        )
    else:
        lines.append(f"- Touches: {result.get('touch_check')}")
    lines += ["", "Different feeds never match exactly. Review this before arming any orders."]
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    main()
