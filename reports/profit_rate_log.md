# Profit-rate research log (plan: `tasks/plan-profit-rate.md`)

Backtest research only. Nothing here arms the bot, changes `BROKER_TRANSMISSION_ENABLED` or contacts a broker. Every number is a **backtest**, not a forecast or a performance claim.

Common assumptions unless an entry says otherwise: real Dukascopy XAUUSD M5 bid/ask aggregated to 15m, entries from Nov 9 2025, data to Nov 8 2026 (UTC); $2,000 start; `entry_bar_breach="stop_out"`; spread from the file's bid/ask; **$7 per lot round-turn commission is an assumption**; contract 100 oz/lot, 0.01 minimum lot, 1:100 leverage (assumed, `dukascopy_assumption()`). R per trade = net P&L / (stop distance x lots x 100), so it is after spread and, in the $7 run, after commission.

Variant counter (plan-wide, hypothesis variants tried so far): **8** (P2: 6 declared + 2 sensitivity; R1's 12 more-trade variants are counted in entry 2).

---

## Entry 1 — Task P1: diagnostics baseline (2026-11-30, 8:10 PM EST, America/New_York)

Branch `grok/profit-diagnostics`. Script `reports/run_profit_diagnostics.py` -> `reports/profit_diagnostics.json`. Runs the engine default (15m, NWE mult 2.5, near-touch 0.15 x ATR, E4 on 1h EMAs, counter-trend half size, 3.5% risk, 27% trailing halt, half-risk on, bias 1h+4h, release skip -0/+15 min). No parameters were chosen and no variants were tried (variants this entry: 0).

### Reproduction (checked by the script before any split is reported; it exits if they differ)

| Backtest run | Trades | Net P&L | Max DD | WR | Avg R | Total R | Halted | Matches cycle 2 addendum |
|---|---|---|---|---|---|---|---|---|
| no commission | 423 | +$813.40 | 17.70% | 66.9% | 0.076 | +32.2 | no | yes (423, +$813, 0.076) |
| $7/lot | 404 | +$528.30 | 16.86% | 66.6% | 0.073 | +29.4 | no | yes (404, +$528, 0.073) |

### Splits, $7/lot run (the headline per the plan's adoption rule)

| Split | Value |
|---|---|
| Average win / loss | +0.621 R / -1.019 R, WR 66.6%; break-even WR 62.2% (margin about 4.4 points) |
| Exits | target 226 (+0.55 R avg, +124.3 R), target gap 43 (+0.99 R, +42.6 R), stop 101 (-101.4 R), **entry-bar stop 32 (-32.1 R)**, stop gap 1 (-3.5 R), end of data 1 (-0.55 R) |
| Holding time (15m bars, entry bar to exit bar) | median 2, p75 5, p90 12.7, p95 19.9, max 83; 32 same-bar exits (all entry-bar stops), 148 exit on the next bar |
| Side | buy +0.061 R (205 trades), sell +0.085 R (199) |
| Counter-trend half size vs trend-agreeing | +0.117 R (151) vs +0.046 R (253) |
| Entry hour block (UTC) | 00-07 +0.055 R (103, +5.7 R); 07-12 +0.060 (47, +2.8 R); **12-17 +0.124 (176, +21.9 R)**; 17-24 -0.013 (78, -1.0 R) |
| Cost per trade in R | commission 0.0036 R (median; 1.45 R in total); spread about 0.035 R median / 0.046 R mean (approx., entry-bar open spread / stop; about 18.8 R in total) |
| Skipped setups | 1,509 EMA-blocked, 240 below the 0.01 minimum lot, 9 daily-cap, 4 filter |
| Months (by exit month, 11 full months Dec 2025 - Oct 2026) | median +$26.14, worst -$149.15 (May 2026), best +$469.28 (Sep 2026), 7/11 profitable (63.6%) |
| Months, no commission | median +$118.95, worst -$103.71, 6/11 profitable |
| 7 start dates (0, 10, ..., 60 days after Nov 9 2025), $7 | net +$528, +$528, -$31, +$517, +$523, +$894, +$688; total R 29.4, 29.4, 11.9, 29.5, 25.8, 30.3, 32.6; max DD 16.6-20.5%; no halts |

Per-hour, per-month and no-commission splits are in the JSON.

### Evidence table in the plan: confirmed

Every row of the plan's "Evidence" table (throwaway diagnostic) is reproduced exactly by the committed script: 404 trades, avg R 0.073, total +29.4 R, +$528; +0.62 / -1.02 R, WR 66.6%; exits 226 / 43 / 101 / 32 / 1; median hold 2 bars, p90 about 13; buy +0.061 (205), sell +0.085 (199); counter-trend +0.117 (151) vs +0.046 (253); hour blocks as listed; 1,509 EMA-blocked and 240 min-lot skips. The plan's "break-even WR about 62%" is 62.2%.

Two additions and one correction to how the evidence should be read:
1. **Commission is a small part of cost in R.** $7/lot is about 0.004 R per trade (1.45 R over the year) because a typical stop is about $15 (about $1,500 of risk per lot). The spread is roughly ten times larger (about 0.035-0.046 R per trade, about 19 R in total). The drop from +$813 to +$528 is mostly a different trade set (min-lot skips rise from 205 to 240, daily-cap skips from 2 to 9) and compounding, not the commission's direct R cost. This matters for H5 (Task P9): a "target >= k x cost" rule should be built on spread + commission, and the spread dominates.
2. **Start dates 0 and 10 give identical runs**, so the "7 starts" are effectively 6 distinct paths in this window; start 20 is a clear outlier (-$31 after $7, total R 11.9). The adoption rule's "6 of 7 starts" should be read with that in mind.
3. The 12-17 UTC block is the only block with a clear positive edge; 17-24 UTC is negative after $7. Small samples (47-176 trades per block); one year; a hypothesis for P7, not a result.

### Verdict
P1 done. No hypothesis tested; no default changed. This JSON is the frozen diagnostic for the current default until Phase 0 (P2-P4) sets `REFERENCE_DEFAULT`.

### Caveats
One year of data that earlier grids were tuned on; $2,000 with a 0.01 minimum lot makes dollars path-dependent; near-touch fills are resting-limit fills (optimistic, Task P2); spread-in-R is an approximation from the entry bar's opening spread.

## Entry 2 — Task R1: more-trade rule changes vs the hour-block default (2026-12-01, America/New_York)

Backtest only: Dukascopy XAUUSD 15m bid/ask, $2,000 start, `$7/lot` round-turn assumption, `stop_out`, 27% halt; in-sample Nov 9 2025 – Jul 9 2026, held-out Jul 9 – Nov 8 2026, 4 walk-forward folds. Reference = engine default (hour block 0/2/8/20): in-sample +$1,439 / 36.2 trades/mo / avg R 0.106; held-out +$639 / 31.9 trades/mo / avg R 0.098; full year +$2,953 / 419 trades.

**Variants tried: 12** (11 declared single changes + 1 declared pairwise combination). **None passed; default unchanged.** Best in-sample, `near_touch_atr 0.20`: +$1,821 in-sample but held-out +$523 (avg R 0.070, 0/7 held-out starts). `max_positions 2` at half risk: most extra trades (+6/mo held-out) but held-out +$356, avg R 0.084, DD 22%. Clean walk-forward pick beat the reference in 1 of 4 test windows. New off-by-default `min_lot_risk_tolerance` (1.5, 2.0) lowered profit in both windows. Prior three years not available (Dukascopy returned HTTP 503 on most requests; download stopped, no bars invented), so the plan's out-of-sample-years criterion could not be checked. Details: `reports/more_trades_r1/README.md`, `results.json`.

## Entry 3 — Task P2: M1 intrabar resolution and limit-fill haircut, hypothesis H0 (2026-12-14, America/New_York)

Backtest only, at origin/main `4db8bd2`: Dukascopy XAUUSD 15m bid/ask, Nov 9 2025 – Nov 8 2026, $2,000 start, `stop_out`, `$7/lot` round-turn assumed. Reference = engine default on main (includes the R6 hour block 00/02/08/20 UTC). New off-by-default options on `run_bidask_backtest`: `intrabar="m1"` (entry/stop/target order inside a 15m bar from real 1-minute bid/ask; ambiguous minutes counted and booked against the trade; bars without matching minutes keep the 15m rule) and `fill_haircut_ticks` (tick read from the price grid: 0.001). 1-minute file: 357 days, 97.8% of 15m bars covered (local superset of the D2 file; 5 weekdays still missing after HTTP 503 / SSL errors, never filled).

**Variants tried: 8** (declared grid intrabar off/m1 x haircut 0/1/2 ticks, plus a 10-tick sensitivity added afterwards and labelled as such).

| Setting | Trades/mo | Avg R after cost | Net after $7/lot | Max DD | Entry-bar stops | Profitable months |
|---|---|---|---|---|---|---|
| off, 0 (reference) | 35.0 | 0.104 | +$2,953 | 18.8% | 33 | 8/11 |
| off, 1 tick | 35.0 | 0.104 | +$2,953 | 18.8% | 33 | 8/11 |
| off, 2 ticks | 35.1 | 0.106 | +$3,104 | 18.8% | 33 | 8/11 |
| m1, 0 | 24.8 | 0.074 | +$433 | 17.1% | 25 | 5/11 |
| m1, 1 tick | 24.8 | 0.074 | +$433 | 17.1% | 25 | 5/11 |
| m1, 2 ticks | 26.4 | 0.070 | +$574 | 17.4% | 26 | 5/11 |

$20,000 start: reference avg R 0.095 (443 trades, 35 entry-bar stops); m1 + 1 tick avg R 0.076 (493 trades, 37 entry-bar stops). Same reference entries re-read on minutes: 33 entry-bar stops -> 31 stops + 2 targets; 80 of 373 other entries reached the target inside the entry bar. The 15m model's optimism is on the target side (47 next-bar `target_gap` exits, +44.9 R, fall to 3 with m1), not on entry-bar stops.

### Verdict
**H0 not falsified.** Avg R after cost with a 1-tick haircut stays above 0 (0.104 on the 15m rule, 0.074 with m1), and entry-bar stops do not rise on M1 (33 -> 25 in the run, 33 -> 31 on the same entries). The edge is about 29% smaller in R with m1, and the $2,000 Nov 9 start drops to +$433 (total R lower on 7 of 7 starts). Adoption rule: not a strategy change; "m1, 1 tick" fails criterion 1 against the reference and out-of-sample was not run, so **default unchanged** (options stay off). Suggested Phase 0 fill-realism setting for later comparisons: `intrabar="m1"`, `fill_haircut_ticks=1` (user decision at Checkpoint A). Checkpoint A not reached: H1 (P3/P4) is still open.

### Caveats
One year of data, already used for tuning; one data tick ($0.001) is far below the spread, so the haircut barely binds (0 touches blocked at 1–2 ticks); no queue/partial-fill model; in-minute fills at the level. Details: `reports/intrabar_p2/README.md`, `results.json`, `results_committed_m1.json` (committed D2 file, 74% coverage, same verdict).

