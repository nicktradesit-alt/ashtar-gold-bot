"""Builds the result tables of reports/refinement_log.md from the saved JSON (no new numbers)."""
import json
from pathlib import Path

R = Path("/workspace/ashtar/extracted/reports")


def table(stage: str, conv: str, only=None, skip=()) -> str:
    d = json.load(open(R / f"refinement_grid_{stage}.json"))
    rows = [r for r in d["rows"] if r["convention"] == conv and r["variant"] not in skip]
    if only:
        rows = [r for r in rows if r["variant"] in only]
    order = {r["variant"]: i for i, r in enumerate(d["rows"])}
    rows.sort(key=lambda r: order[r["variant"]])
    out = ["| Idea | t/mo | Trades | WR | Profit | $7 profit | DD% | PF | Worst loss | H1 | H2 | Starts beating default ($7) | Min $7 over starts | Avg R | Entry-bar stops |",
           "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        f = r["full"]
        halt = " HALT" if r["halted_any_start"] or f["halted"] else ""
        out.append(
            f"| {r['variant']}{' ✔' if r['adoptable'] else ''} | {r['trades_per_month']} | {f['trades']} | {f['win_rate']*100:.1f}% | "
            f"{f['net_pnl']:,.0f} | {r['full_7']['net_pnl']:,.0f} | {f['max_drawdown_pct_of_peak']:.1f}{halt} | {f['profit_factor']} | "
            f"{f['largest_single_loss']:,.0f} | {r['h1']['net_pnl']:,.0f} | {r['h2']['net_pnl']:,.0f} | "
            f"{r['starts_beating_default_net7']}/7 | {r['min_net_7']:,.0f} | {f['avg_r']} | {f['entry_bar_stops']} |")
    return "\n".join(out)


def edge_table(conv: str) -> str:
    d = json.load(open(R / "refinement_edge_check.json"))
    rows = sorted([r for r in d["rows"] if r["convention"] == conv], key=lambda r: -r["median_total_r"])
    out = ["| Idea | Median trades | Median WR | Median avg R | Median total R | Min total R | Median profit | Median $7 profit | Min $7 profit | Max DD% |",
           "|---|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        out.append(f"| {r['variant']} | {r['median_trades']:.0f} | {r['median_wr']*100:.1f}% | {r['median_avg_r']} | {r['median_total_r']} | "
                   f"{r['min_total_r']} | {r['median_net_0']:,.0f} | {r['median_net_7']:,.0f} | {r['min_net_7']:,.0f} | {r['max_dd_any']} |")
    return "\n".join(out)


if __name__ == "__main__":
    import sys
    which = sys.argv[1]
    if which == "edge":
        print(edge_table(sys.argv[2]))
    else:
        print(table(sys.argv[1], sys.argv[2]))
