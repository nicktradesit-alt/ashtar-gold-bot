"""Build REPORT.md tables from ema_grid.json and triggers.json (prints Markdown to stdout).

Also prints the pass/fail verdict for each engine candidate under the pre-set rule (see PASS_RULE).
"""

from __future__ import annotations

import json
import os
import statistics
from pathlib import Path

# ruff: noqa: E501  (Markdown table rows)

HERE = Path(__file__).resolve().parent
D = json.loads((HERE / os.environ.get("EMA_GRID_JSON", "ema_grid.json")).read_text())
T = json.loads((HERE / "triggers.json").read_text())
PASS_RULE = (
    "beats the same-timeframe default (hour block) after $7/lot on: the tune median of 7 starts, the held-out run "
    "from Jul 9, at least 5 of 7 held-out start dates, and at least 3 of 4 walk-forward test folds; a 5m candidate "
    "must also beat the 15m default held-out"
)


def money(v: float | None) -> str:
    return "-" if v is None else f"${v:+,.0f}"


def pct(v: float | None) -> str:
    return "-" if v is None else f"{100 * v:.1f}%"


def cell(r: dict) -> str:
    h = " HALT" if r.get("halted") else ""
    ar = "-" if r.get("avg_r") is None else f"{r['avg_r']:+.3f}"
    return f"{r['trades']} / {r['trades_per_month']} / {money(r['net_pnl'])} / {pct(r['win_rate'])} / {r['max_dd_pct']:.1f}% / {ar}{h}"


def pick(rows: list[dict], **q: object) -> list[dict]:
    out = []
    for r in rows:
        ok = True
        for k, v in q.items():
            rv = r.get(k, True if k == "commission" else (0 if k == "offset" else None))
            if rv != v:
                ok = False
                break
        if ok:
            out.append(r)
    return out


def one(rows: list[dict], **q: object) -> dict:
    m = pick(rows, **q)
    assert m and len({r["net_pnl"] for r in m}) == 1, (q, len(m))  # duplicates (same run twice) must agree
    return m[0]


def summary(rows: list[dict]) -> dict:
    tune = list({r.get("offset", 0): r["net_pnl"] for r in pick(rows, window="tune", commission=True)}.values())
    oos = {r.get("offset", 0): r["net_pnl"] for r in pick(rows, window="oos", commission=True)}
    wf = {r["window"]: r["net_pnl"] for r in rows if r["window"].startswith("wf") and r["window"].endswith("test")}
    return {"tune_med": statistics.median(tune), "oos": oos, "wf": wf}


def refs_table(tf: int) -> None:
    R = D[f"tf{tf}"]["refs"]
    print(
        "| rule | tune $7 (offset 0) | tune $0 | tune median of 7 starts $7 | held-out $7 | held-out $0 | held-out 7 starts (min / median) | full year $7 |\n|---|---|---|---|---|---|---|---|"
    )
    for name in ("default", "near_touch_0.2", "no_hour_block"):
        rr = pick(R, ref=name)
        s = summary(rr)
        oo = list(s["oos"].values())
        print(
            f"| {name} | {cell(one(rr, window='tune', commission=True, offset=0))} | {money(one(rr, window='tune', commission=False)['net_pnl'])} | "
            f"{money(s['tune_med'])} | {cell(one(rr, window='oos', commission=True, offset=0))} | {money(one(rr, window='oos', commission=False)['net_pnl'])} | "
            f"{money(min(oo))} / {money(statistics.median(oo))} | {cell(one(rr, window='full', commission=True))} |"
        )


def verdicts(tf: int) -> list[dict]:
    res = D[f"tf{tf}"]
    base = summary(pick(res["refs"], ref="default"))
    base15 = summary(pick(D["tf15"]["refs"], ref="default"))
    out = []
    for ci, label in enumerate(res["pool"]):
        rr = [r for r in res["engine"] if r["ci"] == ci]
        s = summary(rr)
        oos0 = one(rr, window="oos", commission=True, offset=0)
        starts = sum(s["oos"][o] > base["oos"][o] for o in s["oos"])
        folds = sum(s["wf"][w] > base["wf"][w] for w in s["wf"])
        ok = (s["tune_med"] > base["tune_med"] and oos0["net_pnl"] > base["oos"][0] and starts >= 5 and folds >= 3
              and (tf == 15 or oos0["net_pnl"] > base15["oos"][0]))  # fmt: skip
        out.append({"ci": ci, "label": label, "tune_med": s["tune_med"], "tune0": one(rr, window="tune", commission=True, offset=0),
                    "tune_c0": one(rr, window="tune", commission=False), "oos": oos0, "oos_c0": one(rr, window="oos", commission=False),
                    "starts": starts, "folds": folds, "full": one(rr, window="full"), "pass": ok,
                    "tune_beats": s["tune_med"] > base["tune_med"], "oos_beats": oos0["net_pnl"] > base["oos"][0]})  # fmt: skip
    return out


def pool_table(tf: int) -> list[dict]:
    v = sorted(verdicts(tf), key=lambda r: -r["tune_med"])
    print(
        "| # | candidate | tune median $7 | tune $0 | held-out $7 (trades / per mo / $ / WR / DD / avg R) | held-out $0 | held-out starts beating default | WF folds beating default | full year $7 | passes |\n|---|---|---|---|---|---|---|---|---|---|"
    )
    for i, r in enumerate(v, 1):
        print(
            f"| {i} | `{r['label']}` | {money(r['tune_med'])} | {money(r['tune_c0']['net_pnl'])} | {cell(r['oos'])} | {money(r['oos_c0']['net_pnl'])} | {r['starts']}/7 | {r['folds']}/4 | {money(r['full']['net_pnl'])} | {'**yes**' if r['pass'] else 'no'} |"
        )
    return v


def attribution(tf: int, k: int = 15) -> None:
    A = D[f"tf{tf}"]["attribution"]["numeric"]
    n_same = sum(r["oos_same_sign"] for r in A)
    print(
        f"{len(A)} numeric features had at least 80% of tune trades defined. For {n_same} of them ({100 * n_same / len(A):.0f}%) the best tune quintile also beat the worst tune quintile on held-out trades (about 50% is what chance gives).\n"
    )
    print("Quintiles are of the trade-direction-relative value (positive = with the trade). Cells: avg R (trades).\n")
    print(
        "| feature | tune Q1 | Q2 | Q3 | Q4 | Q5 | tune spread | held-out Q1 | Q2 | Q3 | Q4 | Q5 | same order held-out |\n|---|---|---|---|---|---|---|---|---|---|---|---|---|"
    )
    for r in A[:k]:
        tq = " | ".join(f"{x['avg_r']:+.2f} ({x['n']})" if x["avg_r"] is not None else "-" for x in r["tune"])
        oq = " | ".join(f"{x['avg_r']:+.2f} ({x['n']})" if x["avg_r"] is not None else "-" for x in r["oos"])
        print(f"| {r['feature']} | {tq} | {r['tune_spread']:.2f} | {oq} | {'yes' if r['oos_same_sign'] else 'no'} |")


def nearest(tf: int, ema_tf: int) -> None:
    N = [r for r in D[f"tf{tf}"]["attribution"]["nearest"] if r["tf"] == ema_tf]
    Ls = sorted({r["ema"] for r in N})
    print(
        "| nearest EMA | tune trades | tune WR | tune avg R | held-out trades | held-out WR | held-out avg R |\n|---|---|---|---|---|---|---|"
    )
    for L in Ls:
        t = next((r for r in N if r["ema"] == L and r["window"] == "tune"), None)
        o = next((r for r in N if r["ema"] == L and r["window"] == "oos"), None)
        f = lambda r: ("-", "-", "-") if r is None else (r["n"], pct(r["wr"]), f"{r['avg_r']:+.3f}")  # noqa: E731
        print(f"| {L} | " + " | ".join(str(x) for x in f(t)) + " | " + " | ".join(str(x) for x in f(o)) + " |")


def screen(tf: int) -> None:
    S = D[f"tf{tf}"]["screen"]
    nl = S["null"]
    print(
        f"- Rules tried at trade level: {S['n_singles']} single conditions ({S['n_singles_eligible']} eligible: defined on at least 80% of tune trades and keeping 30-97% of them), "
        f"{S['n_pairs']} pairs of the top 25 ({S['n_pairs_eligible']} eligible), {S['n_sizing']} score-sizing schemes."
    )
    print(
        f"- Permutation null ({nl['n_perm']} shuffles of R across tune trades, max over every eligible rule): median best gain {nl['median_max_delta_r']:+.1f} R, 95th percentile {nl['p95_max_delta_r']:+.1f} R."
    )
    print(
        f"- Rules whose tune gain beat that 95% bar: {S['n_singles_above_null']} singles, {S['n_pairs_above_null']} pairs."
    )
    print(
        f"- Correlation between a rule's tune gain and its held-out gain, across eligible singles: {S['singles_oos_corr']:+.2f}.\n"
    )
    print(
        "| rule | tune: kept / trades | tune avg R kept vs removed | tune WR kept vs removed | t | tune gain (R) | held-out gain (R) | held-out avg R kept vs removed |\n|---|---|---|---|---|---|---|---|"
    )
    for s in S["singles_top"][:15]:
        o = s["oos"]
        print(
            f"| `{s['cond']}` | {s['kept']} / {s['n']} | {s['avg_r_kept']:+.3f} vs {s['avg_r_removed']:+.3f} | {pct(s['wr_kept'])} vs {pct(s['wr_removed'])} | {s['t']} | {s['delta_sum_r']:+.1f} | {o['delta_sum_r']:+.1f} | "
            f"{o['avg_r_kept'] if o['avg_r_kept'] is None else format(o['avg_r_kept'], '+.3f')} vs {o['avg_r_removed'] if o['avg_r_removed'] is None else format(o['avg_r_removed'], '+.3f')} |"
        )
    print("\nThe user's TradingView EMAs (100/170/610/1585 on 5m) as filters:\n")
    print(
        "| rule | tune kept / trades | tune avg R kept vs removed | tune gain (R) | held-out kept / trades | held-out gain (R) |\n|---|---|---|---|---|---|"
    )
    for s in S["forced"]:
        o = s["oos"]
        ar = lambda x: "-" if x is None else f"{x:+.3f}"  # noqa: E731
        print(
            f"| `{s['cond']}` | {s['kept']} / {s['n']} | {ar(s['avg_r_kept'])} vs {ar(s['avg_r_removed'])} | {s['delta_sum_r']:+.1f} | {o['kept']} / {o['n']} | {o['delta_sum_r']:+.1f} |"
        )


def wf_select(tf: int) -> None:
    base = summary(pick(D[f"tf{tf}"]["refs"], ref="default"))
    print(
        "| fold | tune window | test window | rule picked on tune | tune $7 | test $7 (trades / per mo / $ / WR / DD / avg R) | default test $7 |\n|---|---|---|---|---|---|---|"
    )
    for w in D[f"tf{tf}"]["wf_select"]:
        p = w["picked_test"]
        bt = base["wf"][f"wf{w['fold']}test"]
        print(
            f"| {w['fold']} | {w['tune'][0]} to {w['tune'][1]} | {w['test'][0]} to {w['test'][1]} | `{w['picked']}` | {money(w['picked_tune']['net_pnl'])} | "
            f"{p['trades']} / {p['trades_per_month']} / {money(p['net_pnl'])} / {pct(p['win_rate'])} / {p['max_dd_pct']:.1f}% / {p['avg_r']} | {money(bt)} |"
        )


def random_null(tf: int, v: list[dict]) -> None:
    rn = D[f"tf{tf}"]["random_null"]
    vals = sorted(r["net_pnl"] for r in rn["runs"])
    best = max(v, key=lambda r: r["tune_med"])
    x = best["oos"]["net_pnl"]
    rank = sum(y < x for y in vals)
    print(
        f"Best tune candidate `{rn['best_tune_candidate']}` blocks {pct(rn['block_rate'])} of held-out default entries. 40 random gates with the same block rate, held-out $7: "
        f"min {money(vals[0])}, median {money(statistics.median(vals))}, max {money(vals[-1])}. The candidate's held-out {money(x)} beats {rank} of 40."
    )


def triggers() -> None:
    rows = T["rows"]
    for tf in (15, 5):
        tu = sorted(
            [r for r in rows if r["tf"] == tf and r["window"] == "tune" and r["commission"] == 7.0],
            key=lambda r: -r["net_pnl"],
        )
        oo = [r for r in rows if r["tf"] == tf and r["window"] == "oos" and r["commission"] == 7.0]
        print(
            f"\n**{tf}m entries:** {sum(r['net_pnl'] > 0 for r in tu)} of {len(tu)} combinations made money in tune after $7; {sum(r['net_pnl'] > 0 for r in oo)} of {len(oo)} held-out.\n"
        )
        print(
            "| EMA | align tf | stop xATR | target R | tune $7 | held-out $7 | held-out $0 |\n|---|---|---|---|---|---|---|"
        )
        for r in tu[:5]:
            key = {k: r[k] for k in ("tf", "L", "align", "stop_k", "target_r")}
            o = one(rows, **key, window="oos", commission=7.0)
            o0 = one(rows, **key, window="oos", commission=0.0)
            print(
                f"| {r['L']} | {r['align']}m | {r['stop_k']} | {r['target_r']} | {cell(r)} | {cell(o)} | {money(o0['net_pnl'])} |"
            )


def existing() -> None:
    X = json.loads((HERE / "existing_ema.json").read_text())["rows"]
    print(
        "| bot's EMA rule (15m entries, hour block) | tune median of 7 starts $7 | held-out $7 (trades / per mo / $ / WR / DD / avg R) | held-out median of 7 starts | walk-forward test folds $7 | full year $7 |\n|---|---|---|---|---|---|"
    )
    for v in dict.fromkeys(r["variant"] for r in X):
        rr = [r for r in X if r["variant"] == v]
        tm = statistics.median(r["net_pnl"] for r in rr if r["window"] == "tune")
        oo = [r for r in rr if r["window"] == "oos"]
        o0 = next(r for r in oo if r.get("offset", 0) == 0)
        wf = " / ".join(money(r["net_pnl"]) for r in rr if r["window"].startswith("wf"))
        f = next(r for r in rr if r["window"] == "full")
        print(
            f"| {v} | {money(tm)} | {cell(o0)} | {money(statistics.median(r['net_pnl'] for r in oo))} | {wf} | {cell(f)} |"
        )


def nas100() -> None:
    N = D["nas100"]
    print(
        "| entries | rule | tune $7 | held-out $7 | held-out 7 starts beating NAS100 default | full year $7 |\n|---|---|---|---|---|---|"
    )
    for tf in (15, 5):
        rows = [r for r in N if r["tf"] == tf]
        base = [r for r in rows if r.get("ref") == "default"]
        bo = {r["offset"]: r["net_pnl"] for r in base if r["window"] == "oos"}
        print(
            f"| {tf}m | NAS100 default (gold settings incl. hour block) | {cell(one(base, window='tune'))} | {cell(one(base, window='oos', offset=0))} | - | {cell(one(base, window='full'))} |"
        )
        pool = D[f"tf{tf}"]["pool"]
        for ci in sorted({r["ci"] for r in rows if "ci" in r}):
            rr = [r for r in rows if r.get("ci") == ci]
            co = {r["offset"]: r["net_pnl"] for r in rr if r["window"] == "oos"}
            print(
                f"| {tf}m | `{pool[ci]}` | {cell(one(rr, window='tune'))} | {cell(one(rr, window='oos', offset=0))} | {sum(co[o] > bo[o] for o in co)}/7 | {cell(one(rr, window='full'))} |"
            )
    print()
    for tf in (15, 5):
        C = D["nas100_trade_check"][f"tf{tf}"]
        gold = {s["cond"]: s for s in D[f"tf{tf}"]["screen"]["singles_top"][:20]}
        same = sum((r["delta_sum_r"] > 0) for r in C["tune"]["rules"])
        same_o = sum((r["delta_sum_r"] > 0) for r in C["oos"]["rules"])
        print(
            f"- {tf}m: of the top 20 gold rules (by gold tune gain), {same} also added R on NAS100 tune-window trades ({C['tune']['trades']} trades) and {same_o} on NAS100 held-out trades ({C['oos']['trades']} trades). Gold tune gains ranged {min(g['delta_sum_r'] for g in gold.values()):+.1f} to {max(g['delta_sum_r'] for g in gold.values()):+.1f} R."
        )


if __name__ == "__main__":
    print(
        "Cells: trades / trades per month / net $ / win rate / max drawdown % of peak / avg R. HALT = 27% trailing halt hit. $ is after $7/lot unless the column says $0.\n"
    )
    print(f"Pass rule (set before looking at held-out results): a candidate {PASS_RULE}.\n")
    allv = {}
    for tf in (15, 5):
        print(f"## {tf}-minute entries\n")
        print("### Reference rules\n")
        refs_table(tf)
        print("\n### 1. Which EMA conditions separate winners from losers (attribution)\n")
        attribution(tf)
        for etf in (15, 60):
            print(f"\nWhich EMA price was closest to at entry, on the {etf}m chart:\n")
            nearest(tf, etf)
        print("\n### 2a. Trade-level screen of every rule\n")
        screen(tf)
        print("\n### 2b. Real-engine runs of the candidate pool (ranked by tune median)\n")
        allv[tf] = pool_table(tf)
        print("\n### 3a. Clean walk-forward (rule chosen on each fold's tune window only)\n")
        wf_select(tf)
        print("\n### 3b. Random-gate null\n")
        random_null(tf, allv[tf])
        print()
    print("## The bot's existing EMA rule, swapped\n")
    existing()
    print()
    print("## EMA pullback entries as an extra entry source (standalone)\n")
    print(
        f"{T['n_combos']} combinations per run set (9 EMAs x 2 alignment timeframes x 2 stops x 2 targets x 2 entry timeframes)."
    )
    triggers()
    print("\n## NAS100 check (not tuned on NAS100)\n")
    nas100()
    print("\n## Verdicts\n")
    for tf in (15, 5):
        p = [r["label"] for r in allv[tf] if r["pass"]]
        tb = sum(r["tune_beats"] for r in allv[tf])
        ob = sum(r["tune_beats"] and r["oos_beats"] for r in allv[tf])
        print(
            f"- {tf}m: {len(allv[tf])} candidates in the engine; {tb} beat the default's tune median; {ob} of those also beat it held-out from Jul 9; passing the full rule: {', '.join(f'`{x}`' for x in p) if p else 'none'}."
        )
