"""Write README.md for the indicator research from attribution.json and research.json."""
from __future__ import annotations

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent


def money(v) -> str:
    if v is None:
        return "—"
    return f"+${v:,.0f}" if v >= 0 else f"-${-v:,.0f}"


def pct(v) -> str:
    return "—" if v is None else f"{100 * v:.1f}%"


def r3(v) -> str:
    return "—" if v is None else f"{v:.3f}"


def halt(row) -> str:
    return " (halted)" if row.get("halted") else ""


def attribution_md(a: dict) -> list[str]:
    s = a["summary"]
    out = ["## 1. Why the baseline wins and loses", "",
           f"Assumptions: {a['assumptions']}", "",
           f"- {s['trades']} trades: {s['wins']} wins (gross {money(s['gross_win'])}), {s['losses']} losses "
           f"(gross {money(s['gross_loss'])}). Net {money(s['gross_win'] + s['gross_loss'])}.",
           f"- Average win {money(s['avg_win'])} = {s['avg_win_r']:.2f} R; average loss {money(s['avg_loss'])} = "
           f"{s['avg_loss_r']:.2f} R. The target is margin-based and sits at a median {s['median_target_r']:.2f} R, so "
           f"the rule needs a win rate near {1 / (1 + s['avg_win_r'] / -s['avg_loss_r']) * 100:.0f}% just to break even.",
           f"- {s['entry_bar_stops']} trades were stopped on their entry bar ({money(s['entry_bar_stop_pnl'])}), "
           "about a quarter of all losing dollars.",
           f"- Losers rarely went our way first: only {s['losers_reaching_0.25r_first']} of {s['losses']} reached "
           f"+0.25 R and {s['losers_reaching_0.5r_first']} reached +0.5 R before the stop. {s['winners_with_mae_over_0.5r']} "
           "winners went at least 0.5 R against us first. So breakeven / tight-trail exits mostly cut winners. "
           f"MFE / MAE use {s['mfe_mae_note']}.", ""]
    titles = {
        "session": "Session (UTC)", "hour_utc": "Hour of entry (UTC)", "weekday": "Weekday", "month": "Month (entry)",
        "side": "Side", "trend": "With vs counter to the 1h+4h HyperTrend", "atr_percentile": "ATR(14) percentile, last 10 days",
        "adx_15m": "ADX(14) 15m", "adx_1h": "ADX(14) 1h", "rsi_15m": "RSI(14) 15m at entry",
        "supertrend_15m_vs_side": "Supertrend(10,3) 15m vs trade side", "supertrend_1h_vs_side": "Supertrend(10,3) 1h vs trade side",
        "dist_from_session_twap_atr": "Distance of fill from UTC-day TWAP, ATR (positive = stretched away)",
        "ema25_50_1h_vs_side": "EMA 25/50 1h vs side",
        "spread_at_entry": "Spread at entry bar open ($)", "minutes_from_release": "Minutes from nearest scheduled release",
        "exit_reason": "Exit reason", "holding_bars_15m": "Holding time (15m bars)",
        "losers_mfe_r_before_stop": "Losers: best favourable move before the stop (R, interior bars)",
        "winners_mae_r_before_target": "Winners: worst adverse move before the target (R, interior bars)",
    }
    for key, title in titles.items():
        rows = a["breakdowns"][key]
        out += [f"### {title}", "", "| Bucket | Trades | WR | $ after $7 | Sum R | Avg R |", "|---|---:|---:|---:|---:|---:|"]
        for r in rows:
            out.append(f"| {r[key]} | {r['trades']} | {pct(r['win_rate'])} | {money(r['net_pnl'])} | {r['sum_r']:+.2f} | {r['avg_r']:+.3f} |")
        out.append("")
    return out


def _b(a: dict, table: str, key: str, value) -> dict:
    return next(r for r in a["breakdowns"][table] if r[table] == value)


def findings_md(a: dict, d: dict) -> list[str]:
    R = d["results"]
    b, bh, ss = R["baseline"], R["block-is-worst-hours"], R["swing-stop-20"]
    s = a["summary"]
    ct = _b(a, "trend", "trend", "counter-trend (half size)")
    wt = _b(a, "trend", "trend", "with 1h+4h trend")
    stw = _b(a, "supertrend_15m_vs_side", "", "with")
    sta = _b(a, "supertrend_15m_vs_side", "", "against")
    ov = _b(a, "session", "", "London/NY overlap 12-17 UTC")
    hrs = [r for r in a["breakdowns"]["hour_utc"] if r["hour_utc"] in d["is_bad_hours"]]
    rsi = _b(a, "rsi_15m", "", "20–30")
    return [
        "## Summary (backtest, assumptions below)", "",
        "Where the losses come from (full year, baseline, after $7/lot):",
        f"- The payoff is lopsided: average win {s['avg_win_r']:.2f} R vs average loss {s['avg_loss_r']:.2f} R, so about 62% wins are needed to break even and the baseline runs at {pct(b['robust']['full_7']['win_rate'])}.",
        f"- {s['entry_bar_stops']} entry-bar stop-outs cost {money(s['entry_bar_stop_pnl'])} (~25% of losing dollars).",
        f"- UTC hours {d['is_bad_hours']}: {sum(r['trades'] for r in hrs)} trades, {money(sum(r['net_pnl'] for r in hrs))}.",
        f"- Entries where the 15m Supertrend already pointed the trade's way: {stw['trades']} trades, {money(stw['net_pnl'])} (WR {pct(stw['win_rate'])}).",
        f"- Full-size with-trend entries: {wt['trades']} trades, {money(wt['net_pnl'])}, avg R {wt['avg_r']:+.3f}.",
        "",
        "Where the profit comes from:",
        f"- Half-size counter-trend entries: {ct['trades']} trades, {money(ct['net_pnl'])}, avg R {ct['avg_r']:+.3f}.",
        f"- London/NY overlap 12-17 UTC: {ov['trades']} trades, {money(ov['net_pnl'])}.",
        f"- Stretched entries: 15m Supertrend against the side {sta['trades']} trades {money(sta['net_pnl'])}; RSI(14) 20-30 at entry {rsi['trades']} trades, WR {pct(rsi['win_rate'])}, {money(rsi['net_pnl'])}.",
        "",
        "Out-of-sample verdict (Jul 9 – Nov 8 2026, $2,000, after $7/lot):",
        f"- Baseline {money(b['oos']['net_pnl'])} at {b['oos']['trades_per_month']} trades/mo.",
        f"- `block-is-worst-hours` (no new entries in UTC hours {d['is_bad_hours']}, chosen in-sample): {money(bh['oos']['net_pnl'])} at {bh['oos']['trades_per_month']} trades/mo, OOS DD {bh['oos']['max_dd_pct']:.1f}%, beats the baseline on {bh['robust']['oos_starts_beat_baseline']}/7 OOS starts and {bh['robust']['full_starts_beat_baseline']}/7 full-year starts.",
        f"- `swing-stop-20` (stop beyond the 20-bar swing + 0.25 ATR when that is at least 0.75 ATR away, capped 3 ATR): {money(ss['oos']['net_pnl'])} at {ss['oos']['trades_per_month']} trades/mo; {ss['robust']['oos_starts_beat_baseline']}/7 OOS starts.",
        "- Most indicator filters that looked good in-sample (Supertrend-against, RSI, Keltner, TWAP, ADX) did not hold out of sample; most exits (breakeven, trailing, midline, time stops) cut winners. Full tables below.",
        "",
    ]


def row_line(cid: str, v: dict) -> str:
    i, o = v["is"], v["oos"]
    fam = str(v.get("family"))
    return (f"| `{cid}` | {fam} | {i['trades_per_month']} | {money(i['net_pnl'])}{halt(i)} | "
            f"{money(v.get('is_median'))} | {pct(i['win_rate'])} | {i['max_dd_pct']:.1f}% | {r3(i['avg_r'])} | "
            f"{o['trades_per_month']} | {money(o['net_pnl'])}{halt(o)} | {pct(o['win_rate'])} | {o['max_dd_pct']:.1f}% | {r3(o['avg_r'])} |")


def main() -> None:
    a = json.loads((HERE / "attribution.json").read_text())
    d = json.loads((HERE / "research.json").read_text())
    R = d["results"]
    p = d["protocol"]
    out = ["# Gold bot: loss / profit attribution and indicator research", "",
           "**Backtest research only. No orders were sent and no broker was contacted. These are one-year backtests on "
           "one Dukascopy file under the assumptions below, not a forecast and not a live result.**", "",
           "Assumptions (every number in this file):", "",
           "- Data: Dukascopy XAUUSD M5 bid/ask, Nov 9 2025 – Nov 8 2026 UTC (`data/dukascopy/xauusd_m5_bidask.npz`), "
           "aggregated to 15m except the 5m-entry candidates. The file has download gaps (see its meta.json), several of them in Jul–Oct 2026.",
           f"- ${p['starting_balance']} start; `$7/lot` round-turn commission assumption ($3.50 per side) on top of the file's spread; "
           "contract assumption 100 oz per lot, 0.01 lot min/step, 1:100 (not a GatesFX specification).",
           "- `entry_bar_breach=\"stop_out\"`, 27% trailing halt, half-risk soft throttle, 10% daily cap (the baseline's settings).",
           "- Baseline = current engine default: 15m entries, NWE mult 2.5, near-touch 0.15 x ATR, E4 (EMA 25/50 on closed 1h), "
           "counter-trend half size, 3.5% risk, 1h+4h HyperTrend bias, news skip 0/+15 min.",
           "- Indicators are computed in `ta.py` / `features.py` from closed bars only (value used for an entry on bar i comes from bars before i). "
           "The data has no traded volume, so 'VWAP' is a UTC-day TWAP of the typical price.", ""]
    out += findings_md(a, d)
    out += attribution_md(a)
    out += ["## 2. Protocol (out-of-sample check)", "",
            f"- In-sample (IS): {p['in_sample']}.",
            f"- Out-of-sample (OOS): {p['out_of_sample']}, fresh $2,000. Never used to pick or combine anything.",
            "- Hour / weekday blocks were chosen from IS trades only: hours with sum R < -1 over at least 5 IS trades "
            f"(→ {d['is_bad_hours']} UTC), weekdays with sum R < 0 (→ {d['is_bad_weekdays']}, 0 = Monday).",
            "- Combinations: greedy forward selection on the IS median (one change per family, stop when IS stops improving). "
            "A second greedy track only accepts steps that keep IS trades/month >= 1.15 x baseline.",
            f"- **A change counts as better only if:** {p['beats_rule']}",
            f"- Full-year starts: offsets {p['full_offsets_days']} days from Nov 9 2025. OOS starts: {p['oos_offsets_days']} days from Jul 9 2026.",
            "- Walk-forward caveat: one year of data gives one IS/OOS split, OOS is ~4 months (~110 trades), and the "
            "full-year numbers include the in-sample months, so they flatter anything tuned on IS.", ""]
    fins = d["finalists"]
    b = R["baseline"]
    out += ["## 3. Finalists vs baseline (chosen on IS, judged on OOS)", "",
            "All $ are after the $7/lot assumption unless the column says $0.", "",
            "| Candidate | IS t/mo | IS $ | IS WR | IS DD | IS avg R | OOS t/mo | OOS $ | OOS WR | OOS DD | OOS avg R | OOS 7-start median (beats base) | Full-year $0 | Full-year $7 | Full DD | Full 7-start median (beats base) | Beats baseline? |",
            "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|"]
    order = sorted(fins, key=lambda k: (k != "baseline", not R[k].get("beats_baseline_oos"), -R[k]["robust"]["oos_starts_median"]))
    for k in order:
        v = R[k]
        i, o, rb = v["is"], v["oos"], v["robust"]
        f0, f7 = rb["full_0"], rb["full_7"]
        out.append(
            f"| `{k}` | {i['trades_per_month']} | {money(i['net_pnl'])}{halt(i)} | {pct(i['win_rate'])} | {i['max_dd_pct']:.1f}% | {r3(i['avg_r'])} | "
            f"{o['trades_per_month']} | {money(o['net_pnl'])}{halt(o)} | {pct(o['win_rate'])} | {o['max_dd_pct']:.1f}% | {r3(o['avg_r'])} | "
            f"{money(rb['oos_starts_median'])} ({rb['oos_starts_beat_baseline']}/7) | {money(f0['net_pnl'])} | {money(f7['net_pnl'])}{halt(f7)} | "
            f"{f7['max_dd_pct']:.1f}% | {money(rb['full_starts_median'])} ({rb['full_starts_beat_baseline']}/7) | "
            f"{'**yes**' if v.get('beats_baseline_oos') else 'no'} |")
    out += ["", f"Greedy (profit) path: {' → '.join(d['greedy_profit']) or 'none'}.",
            f"Greedy (more trades) path: {' → '.join(d['greedy_trades']) or 'none'}.", ""]
    out += ["## 4. Every candidate (IS vs OOS, after $7/lot)", "",
            f"Baseline: IS {money(b['is']['net_pnl'])} at {b['is']['trades_per_month']} trades/mo (IS median of 7 starts {money(b['is_median'])}); "
            f"OOS {money(b['oos']['net_pnl'])} at {b['oos']['trades_per_month']} trades/mo.", "",
            "| Candidate | Family | IS t/mo | IS $ | IS median (7 starts) | IS WR | IS DD | IS avg R | OOS t/mo | OOS $ | OOS WR | OOS DD | OOS avg R |",
            "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    singles = [k for k, v in R.items() if "is_median" in v and " + " not in k]
    for k in sorted(singles, key=lambda k: -R[k]["is_median"]):
        out.append(row_line(k, R[k]))
    out += ["", "Candidate descriptions:", ""]
    for k in sorted(singles):
        out.append(f"- `{k}`: {R[k].get('desc')}")
    sens_path, acct_path = HERE / "sensitivity.json", HERE / "account_size.json"
    if sens_path.exists():
        sens = json.loads(sens_path.read_text())
        out += ["", "## 5. Sensitivity of the hour block (reported only, not used for selection)", "",
                "| Blocked UTC hours | IS $ | OOS $ | OOS 7-start median | Full-year $ | Full DD | Full t/mo |",
                "|---|---:|---:|---:|---:|---:|---:|"]
        for name, v in sens.items():
            out.append(f"| {name} | {money(v['is']['net_pnl'])} | {money(v['oos']['net_pnl'])} | {money(v['oos_starts_median'])} | "
                       f"{money(v['full']['net_pnl'])} | {v['full']['max_dd_pct']:.1f}% | {v['full']['trades_per_month']} |")
        out += ["", "Every variant beats the baseline OOS, but the IS dollars swing wildly between neighbours "
                "(the $2,000 account hits the 0.01-lot minimum after drawdowns, see section 6), so the size of the gain is not stable.", ""]
    if acct_path.exists():
        acct = json.loads(acct_path.read_text())
        out += ["## 6. Account size and the 0.01-lot minimum", "",
                "At $2,000 the risk budget (3.5%, half for counter-trend, halved again by the soft throttle) is often too small for a 0.01-lot "
                "trade with a 2 x ATR stop, so setups are skipped (`skipped_min_lot`). That is the main reason the baseline trades less "
                "than it could, and it makes results path-dependent. % = net / start, after $7/lot.", "",
                "| Candidate | Start | IS t/mo | IS % | OOS t/mo | OOS % | OOS DD | OOS avg R | Full t/mo | Full % | Full DD | Min-lot skips (full) |",
                "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
        ids = sorted({v["id"] for v in acct.values()}, key=lambda k: (k != "baseline", k))
        for cid in ids:
            for bal in ("2000", "5000", "20000"):
                i, o, f = (acct[f"{cid}|{bal}|{w}"] for w in ("is", "oos", "full"))
                out.append(f"| `{cid}` | ${int(bal):,} | {i['trades_per_month']} | {i['net_pct']:+.1f}% | {o['trades_per_month']} | "
                           f"{o['net_pct']:+.1f}% | {o['max_dd_pct']:.1f}% | {r3(o['avg_r'])} | {f['trades_per_month']} | {f['net_pct']:+.1f}% | "
                           f"{f['max_dd_pct']:.1f}% | {f['skipped_min_lot']} |")
        out.append("")
    out += ["", "## 7. Caveats", "",
            "- One year, one instrument file, one IS/OOS split. OOS is about 4 months and contains several missing days in the download.",
            "- Results are path-dependent: the soft throttle, the min-lot skip and the 27% halt make small rule changes move dollars a lot. "
            "That is why every finalist is also shown over 7 start dates.",
            "- Hour / weekday blocks are data-mined from IS; holding up OOS is encouraging but is a small sample.",
            "- Full-year figures include IS and so are optimistic for tuned candidates; use the OOS columns to judge.",
            "- Bar-close exits (`time_stop`, `signal_exit`) fill at the bar close; the structural stop uses the swing low/high of bars before the entry.",
            "- Start offsets 0 and 10 days give identical runs: the 500-bar NWE window and the higher-timeframe indicators are still warming up during the first ~10 days, so no trade is possible there.",
            "- `donchian-stretch-k0.0` takes no trades (a close at or below the 20-bar low including that bar almost never happens); it is listed for completeness.",
            "- The time stop here closes at the bar close; Task P6 specifies the next bar's open, so this is not a P6 verdict.",
            "- Same-bar re-entry is optimistic (intrabar order unknown).",
            "- Contract size, commission and leverage are assumptions, not GatesFX data; a broker's real spread/commission will differ.",
            "- No result here is a profit claim. Shadow and demo runs come before any change goes live.", ""]
    if (HERE / "research_pass1.json").exists():
        p1 = json.loads((HERE / "research_pass1.json").read_text())["results"]
        st, bs = p1["supertrend-15m-against"], p1["baseline"]
        out += ["## 8. Note on the first pass", "",
                "A first pass ranked candidates by a single IS path (start offset 0). Its greedy combination started with "
                f"`supertrend-15m-against` (IS {money(st['is']['net_pnl'])} vs baseline {money(bs['is']['net_pnl'])}), which lost OOS "
                f"({money(st['oos']['net_pnl'])} vs {money(bs['oos']['net_pnl'])}): an in-sample overfit. "
                "The protocol was then changed to rank by the IS median over 7 start dates. Pass-1 results are kept in "
                "`research_pass1.json` for transparency.", ""]
    (HERE / "README.md").write_text("\n".join(out))
    print("wrote README.md", len(out), "lines")


if __name__ == "__main__":
    main()
