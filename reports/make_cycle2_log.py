"""Builds the cycle-2 tables of reports/refinement_log.md from the saved JSON (no new numbers)."""
import json
import sys
from pathlib import Path

R = Path("/workspace/ashtar/extracted/reports")
HEAD = ("| Idea | t/mo | Trades | WR | Profit | $7 profit | DD% | PF | Worst loss | H1 | H2 | "
        "Starts beating default ($7) | Min $7 over starts | Avg R | Entry-bar stops |")


def grid(stage: str) -> str:
    d = json.load(open(R / f"cycle2_grid_{stage}.json"))
    out = [HEAD, "|" + "---|" * 15]
    for r in d["rows"]:
        if r["convention"] != "stop_out":
            continue
        f = r["full"]
        halt = " HALT" if r["halted_any_start"] or f["halted"] else ""
        out.append(
            f"| {r['variant']}{' ✔' if r['adoptable'] else ''} | {r['trades_per_month']} | {f['trades']} | "
            f"{f['win_rate']*100:.1f}% | {f['net_pnl']:,.0f} | {r['full_7']['net_pnl']:,.0f} | "
            f"{f['max_drawdown_pct_of_peak']:.1f}{halt} | {f['profit_factor']} | {f['largest_single_loss']:,.0f} | "
            f"{r['h1']['net_pnl']:,.0f} | {r['h2']['net_pnl']:,.0f} | {r['starts_beating_default_net7']}/7 | "
            f"{r['min_net_7']:,.0f} | {f['avg_r']} | {f['entry_bar_stops']} |")
    return "\n".join(out)


def edge() -> str:
    d = json.load(open(R / "cycle2_edge_check.json"))
    rows = sorted(d["rows"], key=lambda r: -r["median_total_r"])
    out = ["| Idea | Median trades | Median WR | Median avg R | Median total R | Min total R | Median profit | "
           "Median $7 profit | Min $7 profit | Max DD% |", "|" + "---|" * 10]
    for r in rows:
        out.append(f"| {r['variant']} | {r['median_trades']:.0f} | {r['median_wr']*100:.1f}% | {r['median_avg_r']} | "
                   f"{r['median_total_r']} | {r['min_total_r']} | {r['median_net_0']:,.0f} | {r['median_net_7']:,.0f} | "
                   f"{r['min_net_7']:,.0f} | {r['max_dd_any']} |")
    return "\n".join(out)


def monthly() -> str:
    d = json.load(open(R / "monthly_breakdown.json"))
    out = ["| Case | Costs | Total P&L | Median month | Worst month | Best month | % profitable months | "
           "Median month % | Worst month % |", "|" + "---|" * 9]
    for key, v in d.items():
        case, costs = key.split(" | ")
        u, p = v["usd"]["full11"], v["pct"]["full11"]
        out.append(f"| {case} | {costs} | {v['total']:,.0f} | {u['median']:,.0f} | {u['worst']:,.0f} | {u['best']:,.0f} | "
                   f"{u['pct_profitable']}% | {p['median']}% | {p['worst']}% |")
    months = sorted({r["month"] for v in d.values() for r in v["rows"]})
    out += ["", "| Month (exit month, UTC) | " + " | ".join(k.replace(" | ", " / ") for k in d) + " |", "|" + "---|" * (len(d) + 1)]
    for m in months:
        cells = []
        for v in d.values():
            hit = [r for r in v["rows"] if r["month"] == m]
            cells.append(f"{hit[0]['pnl']:+,.0f} ({hit[0]['trades']})" if hit else "-")
        out.append(f"| {m} | " + " | ".join(cells) + " |")
    return "\n".join(out)


if __name__ == "__main__":
    which = sys.argv[1]
    print({"edge": edge, "monthly": monthly}.get(which, lambda: grid(which))())
