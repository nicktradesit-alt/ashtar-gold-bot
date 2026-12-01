"""Render tables for README.md from m1_confluence.json (prints Markdown to stdout)."""

from __future__ import annotations

import json
from pathlib import Path

# ruff: noqa: E501  (Markdown table rows)

D = json.loads((Path(__file__).resolve().parent / "m1_confluence.json").read_text())
COLS = ("trades", "trades_per_month", "net_pnl", "win_rate", "max_dd_pct", "avg_r")


def cell(r: dict) -> str:
    wr = "-" if r["win_rate"] is None else f"{100 * r['win_rate']:.1f}%"
    ar = "-" if r["avg_r"] is None else f"{r['avg_r']:+.3f}"
    h = " HALT" if r["halted"] else ""
    return f"{r['trades']} / {r['trades_per_month']} / ${r['net_pnl']:+,.0f} / {wr} / {r['max_dd_pct']:.1f}% / {ar}{h}"


def find(rows: list[dict], **kw: object) -> dict:
    return next(r for r in rows if all(r.get(k) == v for k, v in kw.items()))


def filters(tf: str) -> None:
    rows = D[f"filter_{tf}"]
    print("| gate | hour block | in-sample $7 | held-out $7 | held-out $0 |\n|---|---|---|---|---|")
    order = sorted(
        {(r["gate"] or "", r["hours"]) for r in rows},
        key=lambda k: (-find(rows, gate=k[0] or None, hours=k[1], window="is", commission=7.0)["net_pnl"], k),
    )
    for g, h in order:
        q = {"gate": g or None, "hours": h}
        print(
            f"| {g or '**none (default entries)**'} | {'yes' if h else 'no'} | {cell(find(rows, **q, window='is', commission=7.0))} | "
            f"{cell(find(rows, **q, window='oos', commission=7.0))} | ${find(rows, **q, window='oos', commission=0.0)['net_pnl']:+,.0f} |"
        )


def standalone(tf: str) -> None:
    rows = D[f"standalone_{tf}"]
    print(
        "| trigger | stop xATR | target R | session | in-sample $7 | held-out $7 | held-out $0 |\n|---|---|---|---|---|---|---|"
    )
    for tr, s, t, se in D[f"standalone_{tf}_top_is"]:
        q = {"trigger": tr, "stop_k": s, "target_r": t, "session": se}
        print(
            f"| {tr} | {s} | {t} | {se} | {cell(find(rows, **q, window='is', commission=7.0))} | "
            f"{cell(find(rows, **q, window='oos', commission=7.0))} | ${find(rows, **q, window='oos', commission=0.0)['net_pnl']:+,.0f} |"
        )
    for w in ("is", "oos"):
        rr = [r for r in rows if r["window"] == w and r["commission"] == 7.0]
        print(
            f"\n{'In-sample' if w == 'is' else 'Held-out'}: {sum(r['net_pnl'] > 0 for r in rr)} of {len(rr)} grid cells made money after $7.",
            end="",
        )
    print()


def mult() -> None:
    rows = D["band_mult"]
    print("| NWE mult | hour block | in-sample $7 | held-out $7 | held-out $0 |\n|---|---|---|---|---|")
    for m in ("2.0", "2.25", "2.5", "2.75", "3.0", "3.5"):
        for h in (False, True):
            q = {"kw": {"band_mult": m}, "hours": h}
            print(
                f"| {m} | {'yes' if h else 'no'} | {cell(find(rows, **q, window='is', commission=7.0))} | "
                f"{cell(find(rows, **q, window='oos', commission=7.0))} | ${find(rows, **q, window='oos', commission=0.0)['net_pnl']:+,.0f} |"
            )


if __name__ == "__main__":
    print(
        "Cells: trades / trades per month / net $ / win rate / max drawdown % of peak / avg R. HALT = 27% trailing halt hit.\n"
    )
    for title, fn in (
        ("### B. 1-minute filters on the 15m default (M1-covered weekdays only)", lambda: filters("m1")),
        ("### A. 1-minute standalone entries: top 10 by in-sample $7", lambda: standalone("m1")),
        ("### C1. 5-minute proxy filters (full year)", lambda: filters("m5")),
        ("### C2. 5-minute proxy standalone: top 10 by in-sample $7", lambda: standalone("m5")),
        ("### D. NWE band multiplier sweep (15m default, full year)", mult),
    ):
        print(title + "\n")
        fn()
        print()
