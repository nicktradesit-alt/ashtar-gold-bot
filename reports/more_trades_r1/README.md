# Task R1: more trades that still beat the current rule out of sample

**Backtest research only. No orders were sent and no broker was contacted. These are backtests on one Dukascopy file under the assumptions below, not a forecast and not a live result.**

Assumptions (every number in this file): Dukascopy XAUUSD M5 bid/ask (`data/dukascopy/xauusd_m5_bidask.npz`, Nov 9 2025 – Nov 8 2026 UTC, with the download gaps listed in its meta.json) aggregated to 15m; $2,000 start (plus a $20,000 check); `$7/lot` round-turn commission assumption on top of the file's spread; `entry_bar_breach="stop_out"`; 27% trailing halt; half-risk throttle; 10% daily cap; contract assumption 100 oz/lot, 0.01 lot min/step, 1:100 (research spec, not broker metadata). Avg R = net trade P&L (after spread and commission) / stop risk.

Reference = the engine default on main: 15m, NWE mult 2.5, near-touch 0.15 x ATR, E4 on closed 1h EMAs, counter-trend half size, 3.5% risk, 1h+4h HyperTrend bias, release skip 0/+15 min, **UTC hour block 0/2/8/20** (Task R6). It reproduces the published numbers exactly: full year +$2,953.48 / 419 trades, held-out +$639.32 / 128 trades after $7/lot.

## Protocol (declared before running, see `tasks/todo.md` Task R1)

- In-sample (choosing): Nov 9 2025 – Jul 9 2026. Held-out: Jul 9 – Nov 8 2026. Walk-forward: 4 folds, 4-month tune then the next 2 months as test, picking the best variant (reference included) by tune-window profit.
- Prior year Nov 9 2024 – Nov 8 2025: **not available**. The throttled, resumable download (sequential, about 1 request per second, backoff on errors) got HTTP 503 or TLS resets from Dukascopy on most requests on 2026-12-01: 8 of about 730 day files (bid + ask) arrived in 5 minutes, roughly 40 seconds per file, so the year would have taken about 8 hours of retrying against a struggling server. It was stopped. No bars were invented. Prior-year checks were skipped.
- Caveat on the held-out window: it is out of sample for every variant here, but the reference's hour block was itself adopted after being judged on this window (Task R5/R6), so the reference is not a naive baseline there.
- Stage 1: 11 single changes. Stage 2: pairwise combinations of the top 3 in-sample screen passers; only 2 passed the screen, so 1 combination. **Variants tried: 12.**
- New engine option for this task: `min_lot_risk_tolerance` (off by default): when risk sizing is below 0.01 lot, take 0.01 lot if its stop risk is at most N x the intended risk.

## Result

**No variant passed. The default is unchanged.** Every change that adds trades either lost in-sample or, when it won in-sample, lost on the held-out window and in the walk-forward test windows. The clean walk-forward pick beat the reference in 1 of 4 test windows.

- `near-touch-0.20` was the best in-sample (+2.4 trades/mo, +$1,821 vs +$1,439, won 7/7 in-sample starts) but held out it made +$523 vs +$639, avg R 0.070 vs 0.098, and lost at 0/7 held-out starts. A textbook in-sample-only gain.
- `two-positions-half` (a second same-side position at half risk) adds the most trades (+11/mo in-sample, +6/mo held-out) but held out avg R falls to 0.084 and profit to +$356, DD 22%.
- Their combination: +15 trades/mo in-sample (+$2,689) but held-out +$188, avg R 0.060.
- `min-lot-tol-1.5/2.0` take 17-19 extra minimum-lot trades a year at $2,000 and lower profit in both windows (it does nothing at $20,000, as expected).
- `ema-E2ct` was the only change with a better held-out avg R (0.139) and profit (+$660), but it takes **fewer** trades and loses in-sample (-$85), so it is not a more-trades rule and it fails the rule. Noted as an idea only.
- Looser bands (mult 2.0/2.25), no EMA filter, same-bar re-entry and 1h-only bias all lower avg R in both windows.

## Tables (backtest, after $7/lot, $2,000 unless marked)

| Variant | IS t/mo | IS $ after $7 | IS avg R | IS DD% | Held-out t/mo | Held-out $ | Held-out avg R | Held-out DD% | Full-year $ | IS starts won | Held-out starts won | WF tests avg R >= ref | $20k IS / held-out | Pass |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| `reference` | 36.22 | +1,439 | 0.106 | 10.68 | 31.93 | +639 | 0.098 | 17.51 | +2,953 | - | - | - | +17,457 / +6,436 | reference |
| `near-touch-0.20` | 38.61 | +1,821 | 0.106 | 9.93 | 32.68 | +523 | 0.070 | 16.57 | +3,230 | 7/7 | 0/7 | 1/4 | +21,463 / +4,784 | no |
| `near-touch-0.25` | 25.15 | +111 | 0.061 | 18.42 | 28.44 | +4 | 0.061 | 16.71 | +204 | 2/7 | 0/7 | 2/4 | +12,080 / +981 | no |
| `mult-2.25` | 25.91 | -77 | 0.027 | 19.77 | 35.68 | +265 | 0.077 | 15.66 | -221 | 0/7 | 1/7 | 1/4 | +5,877 / +1,991 | no |
| `mult-2.0` | 45.03 | +665 | 0.082 | 16.86 | 40.42 | -85 | 0.027 | 17.59 | +1,087 | 0/7 | 1/7 | 0/4 | +6,495 / +577 | no |
| `htf-1h` | 31.57 | +941 | 0.089 | 17.05 | 31.19 | +412 | 0.091 | 18.81 | +1,929 | 1/7 | 6/7 | 2/4 | +26,104 / +3,776 | no |
| `ema-E2ct` | 22.89 | -85 | 0.052 | 19.2 | 26.7 | +660 | 0.139 | 16.77 | +697 | 0/7 | 6/7 | 3/4 | +8,335 / +7,517 | no |
| `ema-none` | 36.6 | +256 | 0.024 | 19.2 | 56.88 | +211 | 0.031 | 17.7 | +582 | 0/7 | 0/7 | 0/4 | -1,792 / -550 | no |
| `two-positions-half` | 47.54 | +1,739 | 0.103 | 14.15 | 37.92 | +356 | 0.084 | 22.01 | +2,641 | 6/7 | 6/7 | 2/4 | +16,626 / +3,167 | no |
| `same-bar-reentry` | 29.68 | -67 | 0.038 | 20.65 | 29.94 | +170 | 0.038 | 16.96 | +352 | 0/7 | 1/7 | 0/4 | -913 / +97 | no |
| `min-lot-tol-1.5` | 38.24 | +1,204 | 0.097 | 13.24 | 32.68 | +600 | 0.084 | 19.09 | +2,663 | 0/7 | 0/7 | 1/4 | +17,457 / +6,436 | no |
| `min-lot-tol-2.0` | 38.49 | +1,211 | 0.098 | 13.18 | 32.68 | +600 | 0.084 | 19.09 | +2,679 | 0/7 | 0/7 | 1/4 | +17,457 / +6,436 | no |
| `near-touch-0.20 + two-positions-half` | 51.69 | +2,689 | 0.124 | 14.36 | 36.92 | +188 | 0.060 | 22.79 | +3,308 | 7/7 | 5/7 | 2/4 | +37,885 / +1,601 | no |

| Fold | Tune | Test | Pick (best tune $) | Pick test $ / avg R | Reference test $ / avg R |
|---|---|---|---|---:|---:|
| 0 | 2025-11-09 - 2026-03-09 | 2026-03-09 - 2026-05-09 | `near-touch-0.20 + two-positions-half` | +455 / 0.132 | +533 / 0.209 |
| 1 | 2026-01-09 - 2026-05-09 | 2026-05-09 - 2026-07-09 | `mult-2.0` | -56 / 0.018 | +478 / 0.132 |
| 2 | 2026-03-09 - 2026-07-09 | 2026-07-09 - 2026-09-09 | `htf-1h` | +203 / 0.109 | +421 / 0.127 |
| 3 | 2026-05-09 - 2026-09-09 | 2026-09-09 - 2026-11-08 | `ema-E2ct` | +293 / 0.180 | +183 / 0.092 |

| Variant | Full-year median month | Worst month | Profitable months (Dec-Oct) |
|---|---:|---:|---:|
| `reference` | +166 | -131 | 8/11 |
| `near-touch-0.20` | +247 | -260 | 9/11 |
| `near-touch-0.25` | -5 | -234 | 5/11 |
| `mult-2.25` | -4 | -221 | 5/11 |
| `mult-2.0` | +156 | -246 | 6/11 |
| `htf-1h` | +3 | -320 | 6/11 |
| `ema-E2ct` | +42 | -161 | 7/11 |
| `ema-none` | +91 | -85 | 8/11 |
| `two-positions-half` | +279 | -340 | 8/11 |
| `same-bar-reentry` | +19 | -253 | 6/11 |
| `min-lot-tol-1.5` | +169 | -141 | 8/11 |
| `min-lot-tol-2.0` | +181 | -141 | 8/11 |
| `near-touch-0.20 + two-positions-half` | +379 | -304 | 7/11 |

- `near-touch-0.20`: failed oos_avg_r_higher, oos_profit_higher, oos_starts_4_of_7, wf_avg_r_not_lower_3_of_4
- `near-touch-0.25`: failed is_more_trades, is_avg_r_higher, is_profit_higher, full_h2_not_worse, is_starts_6_of_7, oos_more_trades, oos_avg_r_higher, oos_profit_higher, oos_starts_4_of_7, wf_avg_r_not_lower_3_of_4
- `mult-2.25`: failed is_more_trades, is_avg_r_higher, is_profit_higher, full_h2_not_worse, is_starts_6_of_7, oos_avg_r_higher, oos_profit_higher, oos_starts_4_of_7, wf_avg_r_not_lower_3_of_4
- `mult-2.0`: failed is_avg_r_higher, is_profit_higher, full_h2_not_worse, is_starts_6_of_7, oos_avg_r_higher, oos_profit_higher, oos_starts_4_of_7, wf_avg_r_not_lower_3_of_4
- `htf-1h`: failed is_more_trades, is_avg_r_higher, is_profit_higher, full_h2_not_worse, is_starts_6_of_7, oos_more_trades, oos_avg_r_higher, oos_profit_higher, wf_avg_r_not_lower_3_of_4
- `ema-E2ct`: failed is_more_trades, is_avg_r_higher, is_profit_higher, full_h2_not_worse, is_starts_6_of_7, oos_more_trades
- `ema-none`: failed is_avg_r_higher, is_profit_higher, full_h2_not_worse, is_starts_6_of_7, oos_avg_r_higher, oos_profit_higher, oos_starts_4_of_7, wf_avg_r_not_lower_3_of_4
- `two-positions-half`: failed is_avg_r_higher, full_h2_not_worse, oos_avg_r_higher, oos_profit_higher, wf_avg_r_not_lower_3_of_4
- `same-bar-reentry`: failed is_more_trades, is_avg_r_higher, is_profit_higher, full_h2_not_worse, is_starts_6_of_7, oos_more_trades, oos_avg_r_higher, oos_profit_higher, oos_starts_4_of_7, wf_avg_r_not_lower_3_of_4
- `min-lot-tol-1.5`: failed is_avg_r_higher, is_profit_higher, full_h2_not_worse, is_starts_6_of_7, oos_avg_r_higher, oos_profit_higher, oos_starts_4_of_7, wf_avg_r_not_lower_3_of_4
- `min-lot-tol-2.0`: failed is_avg_r_higher, is_profit_higher, full_h2_not_worse, is_starts_6_of_7, oos_avg_r_higher, oos_profit_higher, oos_starts_4_of_7, wf_avg_r_not_lower_3_of_4
- `near-touch-0.20 + two-positions-half`: failed full_h2_not_worse, oos_avg_r_higher, oos_profit_higher, wf_avg_r_not_lower_3_of_4

"Starts won" = total R above the reference at that start (in-sample starts 0-60 days after Nov 9 2025; held-out starts 0-42 days after Jul 9 2026). In walk-forward fold 0 the stage-2 combination was built from in-sample screen results that overlap the fold's test window, a small leak in its favour; it lost anyway.

## What to do instead

More trades from looser entry rules dilute the per-trade edge on this data; nothing here should be adopted. The checks that matter next are the plan's Phase 0 gates: realistic fills (P2) and the three earlier years (P3/P4). The prior-year download should be retried later (the cache under `/workspace/ashtar/dukascopy_prior/` on the box resumes it); until those exist, any "beats out of sample" result rests on one 4-month held-out window.

## Reproduce

```bash
.venv/bin/python reports/more_trades_r1/run_study.py   # ~30 s on 8 cores, writes results.json
.venv/bin/python reports/more_trades_r1/make_report.py # prints the tables above
```
