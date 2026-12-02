"""Print the Task R1 tables (markdown) from results.json. Backtest numbers only."""
from __future__ import annotations

import json
import statistics
from pathlib import Path

HERE = Path(__file__).resolve().parent


def main() -> None:
    d = json.loads((HERE / "results.json").read_text())
    res, ver = d["results"], d["verdicts"]
    print("| Variant | IS t/mo | IS $ after $7 | IS avg R | IS DD% | Held-out t/mo | Held-out $ | Held-out avg R | "
          "Held-out DD% | Full-year $ | IS starts won | Held-out starts won | WF tests avg R >= ref | "
          "$20k IS / held-out | Pass |")
    print("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|")
    for name, r in res.items():
        v = ver.get(name)
        cells = [
            f"`{name}`", r["is"]["trades_per_month"], f"{r['is']['net_pnl']:+,.0f}", f"{r['is']['avg_r']:.3f}",
            r["is"]["max_dd_pct"], r["oos"]["trades_per_month"], f"{r['oos']['net_pnl']:+,.0f}",
            f"{r['oos']['avg_r']:.3f}", r["oos"]["max_dd_pct"], f"{r['full']['net_pnl']:+,.0f}",
            "-" if v is None else f"{v['is_starts_won']}/7", "-" if v is None else f"{v['oos_starts_won']}/7",
            "-" if v is None else f"{v['wf_tests_avg_r_not_lower']}/4",
            f"{r['is_20k']['net_pnl']:+,.0f} / {r['oos_20k']['net_pnl']:+,.0f}",
            "reference" if v is None else ("yes" if v["passes"] else "no"),
        ]
        print("| " + " | ".join(str(c) for c in cells) + " |")
    print()
    print("| Fold | Tune | Test | Pick (best tune $) | Pick test $ / avg R | Reference test $ / avg R |")
    print("|---|---|---|---|---:|---:|")
    for f in d["walk_forward"]:
        print(f"| {f['fold']} | {' - '.join(f['tune'])} | {' - '.join(f['test'])} | `{f['pick']}` | "
              f"{f['pick_test']['net_pnl']:+,.0f} / {f['pick_test']['avg_r']:.3f} | "
              f"{f['reference_test']['net_pnl']:+,.0f} / {f['reference_test']['avg_r']:.3f} |")
    print()
    print("| Variant | Full-year median month | Worst month | Profitable months (Dec-Oct) |")
    print("|---|---:|---:|---:|")
    for name, r in res.items():
        vals = [v for k, v in r["full"]["months"].items() if "2025-12" <= k <= "2026-10"]
        wins = sum(v > 0 for v in vals)
        print(f"| `{name}` | {statistics.median(vals):+,.0f} | {min(vals):+,.0f} | {wins}/{len(vals)} |")
    print()
    for name, v in ver.items():
        failed = [k for k, ok in v["checks"].items() if not ok]
        print(f"- `{name}`: failed {', '.join(failed) if failed else 'none'}")


if __name__ == "__main__":
    main()
