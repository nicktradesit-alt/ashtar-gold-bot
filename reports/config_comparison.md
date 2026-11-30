# Gold-bot configuration comparison (realistic backtest)

Backtest research only. No orders were sent and no broker was contacted.

## Conditions (identical for every config)

- Instrument / data: real Dukascopy XAUUSD bid/ask, requested window Nov 9 2025 – Nov 8 2026 UTC.
- Starting balance: $2,000.
- Accounting: `entry_bar_breach="stop_out"` (if the entry bar already reaches the stop, the trade is booked as a loss at the stop). Earlier explorer / EMA / adaptive reports used the optimistic `skip` convention; those published numbers will not match this file.
- Costs: $0, and a **$7/lot round-turn commission assumption** (charged $3.50 per side per lot) on top of the file's own bid/ask spread.
- Contract-size assumption (labelled, **not** a GatesFX specification): 1:100 leverage, 100 oz per 1.0 lot, 0.01 minimum lot, tick 0.01 worth $1 per 1.0 lot. See `dukascopy_assumption()` in `src/ashtar_bot/historical_backtest.py`.
- Daily loss cap: 10% of equity at the start of each UTC day (a new entry is skipped if its stop would use more than the remainder).
- Year split for H1/H2: May 10 2026 00:00 UTC. H1 and H2 figures below are after the $7/lot assumption.
- 7 start dates: entries begin 0, 10, 20, 30, 40, 50 and 60 days after Nov 9 2025; median and beat-count use the $7/lot full-window run at each start.
- Monthly stats use the 11 full UTC exit months Dec 2025 – Oct 2026 (Nov 2025 and Nov 2026 are partial and are excluded from the median / worst / % profitable figures).
- Trades/month = closed trades in the full window divided by 11.99.

## Ranking rules

- **Overall (this study):** highest full-window backtest profit after the $7/lot assumption, among configs with peak drawdown ≤ 27% and not halted.
- **Best by steadiness:** highest share of those 11 full months with profit after $7/lot, among the same eligible set (ties broken by $7 profit).
- **Best by avg R:** highest average R after $7/lot, among the same eligible set (ties broken by $7 profit).
- These are one-year backtest ranks on this file, not a forecast and not a live result.

## Overall winner on this backtest

**`current-default`** was first among eligible configs, with backtest profit after $7/lot of +$528 (win rate 66.6%, 33.7 trades/month, max DD 16.9%, avg R 0.073, 63.6% of full months profitable after $7/lot).

That is the current engine default.
`near-0.2-E4` was the next unique eligible config (+$465 after $7/lot, 36.7 trades/month). Its 7-start median after $7/lot was +$822 and it beat the current default on 3 of 7 starts. It is not adopted here.

**Best by steadiness:** `orig-default-mult3-1h+4h` — 72.7% of full months profitable after $7/lot (median month +$35.38, worst month $-408).
**Best by avg R:** `current-default` — average R 0.073 after $7/lot (total R 29.4).

## Top 10 eligible configs (ranked by backtest profit after $7/lot)

| Rank | Config | Trades/mo | WR | Profit $0 | Profit $7 | Max DD | Halted | PF | Avg R | Worst loss | Mo. median $7 | Worst month $7 | % profitable months $7 | H1 $7 | H2 $7 | 7-start median $7 | Starts > current |
|---:|---|---:|---:|---:|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | `current-default` | 33.7 | 66.6% | +$813 | +$528 | 16.9% | no | 1.08 | 0.073 | $-271 | +$26.14 | $-149 | 63.6% | +$155 | +$743 | +$528 | 0 |
| 2 | `near-0.2-E4` | 36.7 | 66.1% | +$833 | +$465 | 17.8% | no | 1.07 | 0.060 | $-341 | +$70.50 | $-154 | 63.6% | +$365 | +$513 | +$822 | 3 |
| 3 | `release-high-15/+60` | 33.0 | 66.4% | $-242 | +$413 | 17.7% | no | 1.06 | 0.073 | $-271 | +$36.52 | $-128 | 63.6% | +$238 | +$642 | +$415 | 2 |
| 4 | `ny-flow-open15` | 25.8 | 64.1% | +$298 | +$295 | 25.5% | no | 1.06 | 0.036 | $-317 | +$57.05 | $-346 | 54.5% | +$512 | $-339 | +$152 | 1 |
| 5 | `orig-default-mult3-1h+4h` | 13.4 | 62.7% | $-38.15 | +$141 | 24.3% | no | 1.05 | 0.027 | $-63.25 | +$35.38 | $-408 | 72.7% | +$387 | $-216 | +$36.41 | 1 |
| 6 | `combo-ema-stack+add-after-loss` | 26.4 | 63.7% | $-5.67 | +$111 | 23.0% | no | 1.02 | 0.035 | $-253 | +$47.23 | $-357 | 54.5% | +$207 | $-394 | +$149 | 1 |
| 7 | `near-0.15-E4` | 25.1 | 64.1% | +$729 | +$33.82 | 22.1% | no | 1.01 | 0.044 | $-79.07 | $-31.50 | $-187 | 36.4% | $-257 | +$523 | +$814 | 3 |
| 8 | `reg-vol-half-size` | 21.0 | 59.9% | $-5.60 | $-42.07 | 23.0% | no | 0.99 | -0.014 | $-127 | +$1.17 | $-251 | 54.5% | +$146 | $-303 | $-10.63 | 0 |
| 9 | `reg-vol-skip-ct` | 20.4 | 61.6% | $-173 | $-92.10 | 22.4% | no | 0.97 | 0.020 | $-253 | +$21.69 | $-249 | 63.6% | +$19.89 | $-374 | $-92.10 | 0 |
| 10 | `htf-dynamic-ema-stack` | 23.1 | 61.7% | $-114 | $-104 | 23.1% | no | 0.97 | 0.015 | $-253 | +$8.06 | $-305 | 63.6% | +$36.97 | $-335 | $-104 | 0 |

27 of 36 unique configs were eligible (not halted, max DD ≤ 27%). `release-all-0/+15` is an alias of `current-default` and is omitted from this table.

### Notable ineligible explorer runs

These are the old 6–7% risk explorer settings that previously showed ~75% win rates under optimistic `skip` accounting. Under `stop_out` they still print a large dollar P&L on this file, but each one hits its trailing halt, so they are excluded from the ranks.

- `explorer-6/20/full`: backtest profit after $7/lot +$538, max DD 22.2%, halted yes (2026-03-09), 5.4 trades/month, WR 66.1%.
- `explorer-6/25/full`: backtest profit after $7/lot +$403, max DD 26.3%, halted yes (2026-05-20), 7.3 trades/month, WR 65.9%.
- `explorer-7/25/full`: backtest profit after $7/lot +$806, max DD 26.6%, halted yes (2026-05-20), 6.7 trades/month, WR 67.5%.

## All configurations

Rows are ordered as in the script (not by rank). Ineligible rows are marked in the Halted / Max DD columns; they are excluded from the ranks above.

| Config | Group | Trades/mo | WR | Profit $0 | Profit $7 | Max DD | Halted | PF | Avg R | Worst loss | Mo. median $7 | Worst month $7 | % profitable months $7 | H1 $7 | H2 $7 | 7-start median $7 | Starts > current | Eligible |
|---|---|---:|---:|---:|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| `orig-default-mult3-1h+4h` | explorer | 13.4 | 62.7% | $-38.15 | +$141 | 24.3% | no | 1.05 | 0.027 | $-63.25 | +$35.38 | $-408 | 72.7% | +$387 | $-216 | +$36.41 | 1 | yes |
| `explorer-6/20/full` | explorer | 5.4 | 66.1% | $-259 | +$538 | 22.2% | yes (2026-03-09) | 1.18 | 0.090 | $-196 | $0.00 | $-684 | 27.3% | +$538 | $-422 | +$538 | 6 | no |
| `explorer-6/25/full` | explorer | 7.3 | 65.9% | +$546 | +$403 | 26.3% | yes (2026-05-20) | 1.09 | 0.059 | $-196 | $0.00 | $-491 | 36.4% | +$545 | $-523 | +$425 | 3 | no |
| `explorer-7/25/full` | explorer | 6.7 | 67.5% | +$863 | +$806 | 26.6% | yes (2026-05-20) | 1.16 | 0.097 | $-265 | $0.00 | $-614 | 36.4% | +$892 | $-525 | +$806 | 6 | no |
| `m2.5-ct-half-E2-1h` | ema | 21.4 | 62.6% | $-89.90 | $-105 | 22.4% | no | 0.97 | 0.030 | $-253 | +$14.65 | $-293 | 63.6% | +$27.75 | $-390 | $-105 | 0 | yes |
| `m2.5-ct-half-E1-1h` | ema | 16.3 | 59.2% | $-393 | $-390 | 25.2% | no | 0.82 | -0.043 | $-190 | $-11.78 | $-261 | 45.5% | $-256 | $-144 | $-291 | 0 | yes |
| `m2.5-ct-half-E3-1h` | ema | 12.8 | 59.1% | $-430 | $-434 | 27.3% | yes (2026-07-23) | 0.78 | -0.055 | $-190 | $-15.66 | $-236 | 18.2% | $-362 | $-157 | $-457 | 0 | no |
| `m2.5-ct-half-E2-15m` | ema-source | 8.8 | 50.9% | $-435 | $-442 | 27.6% | yes (2026-07-30) | 0.68 | -0.181 | $-68.02 | $-12.81 | $-293 | 18.2% | $-396 | $-407 | $-460 | 0 | no |
| `m2.5-ct-half-E2-30m` | ema-source | 18.9 | 62.6% | $-420 | $-165 | 20.4% | no | 0.95 | 0.032 | $-190 | $-11.28 | $-242 | 45.5% | +$113 | $-340 | $-165 | 0 | yes |
| `htf-1h+2h-always` | htf | 19.3 | 58.4% | $-459 | $-402 | 26.6% | no | 0.85 | -0.045 | $-71.29 | $-17.51 | $-179 | 36.4% | $-269 | $-332 | $-402 | 0 | yes |
| `htf-dynamic-vol` | htf | 21.4 | 60.7% | $-222 | $-246 | 27.1% | yes (2026-11-05) | 0.93 | -0.000 | $-253 | +$18.66 | $-293 | 54.5% | +$42.48 | $-396 | $-242 | 0 | no |
| `htf-dynamic-ema-stack` | htf | 23.1 | 61.7% | $-114 | $-104 | 23.1% | no | 0.97 | 0.015 | $-253 | +$8.06 | $-305 | 63.6% | +$36.97 | $-335 | $-104 | 0 | yes |
| `htf-dynamic-agree` | htf | 23.1 | 61.7% | $-114 | $-104 | 23.1% | no | 0.97 | 0.015 | $-253 | +$8.06 | $-305 | 63.6% | +$36.97 | $-335 | $-104 | 0 | yes |
| `ny-skip-930-1000` | ny | 10.2 | 60.7% | +$141 | $-412 | 27.2% | yes (2026-05-28) | 0.78 | -0.019 | $-190 | $0.00 | $-163 | 9.1% | $-326 | $-383 | +$1.34 | 1 | no |
| `ny-skip-800-1000` | ny | 19.2 | 62.2% | +$9.24 | $-72.83 | 27.0% | yes (2026-10-15) | 0.98 | -0.010 | $-253 | +$10.15 | $-288 | 54.5% | +$252 | $-390 | $-72.83 | 0 | no |
| `ny-flow-1h` | ny | 20.4 | 61.5% | $-99.64 | $-180 | 23.8% | no | 0.94 | 0.011 | $-253 | +$15.44 | $-293 | 63.6% | +$5.27 | $-366 | $-177 | 0 | yes |
| `ny-flow-open15` | ny | 25.8 | 64.1% | +$298 | +$295 | 25.5% | no | 1.06 | 0.036 | $-317 | +$57.05 | $-346 | 54.5% | +$512 | $-339 | +$152 | 1 | yes |
| `reg-vol-skip-ct` | regime | 20.4 | 61.6% | $-173 | $-92.10 | 22.4% | no | 0.97 | 0.020 | $-253 | +$21.69 | $-249 | 63.6% | +$19.89 | $-374 | $-92.10 | 0 | yes |
| `reg-vol-half-size` | regime | 21.0 | 59.9% | $-5.60 | $-42.07 | 23.0% | no | 0.99 | -0.014 | $-127 | +$1.17 | $-251 | 54.5% | +$146 | $-303 | $-10.63 | 0 | yes |
| `risk-add-after-loss` | risk | 22.6 | 62.4% | $-60.33 | $-136 | 25.9% | no | 0.96 | 0.025 | $-253 | +$35.90 | $-419 | 63.6% | $-81.61 | $-454 | +$1.26 | 1 | yes |
| `risk-add-after-win` | risk | 10.3 | 59.4% | +$107 | $-251 | 27.2% | yes (2026-05-28) | 0.89 | -0.000 | $-443 | $0.00 | $-320 | 27.3% | $-148 | $-425 | +$70.76 | 0 | no |
| `risk-half-after-2-losses` | risk | 6.3 | 48.7% | $-384 | $-393 | 25.4% | no | 0.66 | -0.149 | $-68.02 | $-15.00 | $-280 | 18.2% | $-280 | $-335 | $-393 | 0 | yes |
| `risk-equity-ma20` | risk | 5.5 | 50.0% | $-252 | $-369 | 24.2% | no | 0.65 | -0.152 | $-190 | $-14.94 | $-207 | 9.1% | $-270 | $-274 | $-369 | 0 | yes |
| `combo-ema-stack+add-after-loss` | combo | 26.4 | 63.7% | $-5.67 | +$111 | 23.0% | no | 1.02 | 0.035 | $-253 | +$47.23 | $-357 | 54.5% | +$207 | $-394 | +$149 | 1 | yes |
| `near-0.1-E4` | near | 21.4 | 60.7% | $-247 | $-312 | 24.8% | no | 0.89 | -0.004 | $-69.00 | $-30.21 | $-213 | 36.4% | $-298 | +$404 | $-60.79 | 0 | yes |
| `near-0.15-E4` | near | 25.1 | 64.1% | +$729 | +$33.82 | 22.1% | no | 1.01 | 0.044 | $-79.07 | $-31.50 | $-187 | 36.4% | $-257 | +$523 | +$814 | 3 | yes |
| `near-0.2-E4` | near | 36.7 | 66.1% | +$833 | +$465 | 17.8% | no | 1.07 | 0.060 | $-341 | +$70.50 | $-154 | 63.6% | +$365 | +$513 | +$822 | 3 | yes |
| `partial-50pct-at-0.5` | exit | 24.6 | 62.0% | +$451 | $-294 | 23.9% | no | 0.91 | 0.010 | $-203 | $-32.29 | $-146 | 36.4% | $-340 | +$460 | +$731 | 4 | yes |
| `current-default` | default | 33.7 | 66.6% | +$813 | +$528 | 16.9% | no | 1.08 | 0.073 | $-271 | +$26.14 | $-149 | 63.6% | +$155 | +$743 | +$528 | 0 | yes |
| `current+partial-50pct-at-0.5` | exit | 23.4 | 63.3% | +$999 | $-294 | 22.6% | no | 0.91 | 0.021 | $-203 | $-32.29 | $-170 | 36.4% | $-333 | +$642 | +$876 | 4 | yes |
| `release-all-0/+15` | release | 33.7 | 66.6% | +$813 | +$528 | 16.9% | no | 1.08 | 0.073 | $-271 | +$26.14 | $-149 | 63.6% | +$155 | +$743 | +$528 | 0 | yes |
| `release-all-15/+30` | release | 22.1 | 63.4% | +$4.38 | $-268 | 20.9% | no | 0.92 | 0.022 | $-68.02 | $-46.71 | $-154 | 36.4% | $-284 | +$790 | $-85.56 | 0 | yes |
| `release-all-15/+60` | release | 22.1 | 63.8% | +$151 | $-216 | 21.4% | no | 0.94 | 0.021 | $-76.65 | $-28.18 | $-173 | 36.4% | $-294 | +$579 | $-216 | 0 | yes |
| `release-all-30/+90` | release | 20.4 | 62.3% | $-341 | $-277 | 19.9% | no | 0.90 | -0.003 | $-68.02 | $-35.72 | $-204 | 36.4% | $-286 | +$494 | $-277 | 0 | yes |
| `release-high-0/+15` | release | 24.0 | 62.5% | +$526 | $-241 | 22.4% | no | 0.93 | 0.002 | $-70.78 | $-41.84 | $-154 | 36.4% | $-249 | +$568 | +$394 | 0 | yes |
| `release-high-15/+60` | release | 33.0 | 66.4% | $-242 | +$413 | 17.7% | no | 1.06 | 0.073 | $-271 | +$36.52 | $-128 | 63.6% | +$238 | +$642 | +$415 | 2 | yes |
| `release-high-30/+90` | release | 22.4 | 62.3% | $-249 | $-242 | 22.5% | no | 0.92 | 0.003 | $-70.78 | $-35.72 | $-197 | 36.4% | $-268 | +$529 | $-144 | 0 | yes |

## Pinned settings

Every run also has `entry_bar_breach=stop_out`, 15-minute entries, daily cap 10%, trailing halt, and the Dukascopy contract-size assumption above. Only the fields that define the strategy are listed here.

### `orig-default-mult3-1h+4h` (explorer)

Original snapshot default: 15m, NWE mult 3, 1h+4h bias, CT skip, no EMA, exact touch, 2.5% risk, 25% halt, half-risk off, no news skip.

- bias `1h+4h` / htf_select `fixed`; NWE mult 3.0; counter-trend `skip`; EMA `none` on `entry`; near-touch 0.0 x ATR
- risk 2.5% of equity, halt 25%, half-risk after 12.5% peak drop `off`; stop 2.0 x ATR
- news skip `off`

### `explorer-6/20/full` (explorer)

Explorer grid: same snapshot rules as orig-default, 6% risk, 20% halt, half-risk off. Previously reported ~75% win rate under skip accounting.

- bias `1h+4h` / htf_select `fixed`; NWE mult 3.0; counter-trend `skip`; EMA `none` on `entry`; near-touch 0.0 x ATR
- risk 6.0% of equity, halt 20%, half-risk after 12.5% peak drop `off`; stop 2.0 x ATR
- news skip `off`

### `explorer-6/25/full` (explorer)

Explorer grid: same snapshot rules as orig-default, 6% risk, 25% halt, half-risk off. Previously reported ~75% win rate under skip accounting.

- bias `1h+4h` / htf_select `fixed`; NWE mult 3.0; counter-trend `skip`; EMA `none` on `entry`; near-touch 0.0 x ATR
- risk 6.0% of equity, halt 25%, half-risk after 12.5% peak drop `off`; stop 2.0 x ATR
- news skip `off`

### `explorer-7/25/full` (explorer)

Explorer grid: same snapshot rules as orig-default, 7% risk, 25% halt, half-risk off. Previously reported ~75% win rate under skip accounting.

- bias `1h+4h` / htf_select `fixed`; NWE mult 3.0; counter-trend `skip`; EMA `none` on `entry`; near-touch 0.0 x ATR
- risk 7.0% of equity, halt 25%, half-risk after 12.5% peak drop `off`; stop 2.0 x ATR
- news skip `off`

### `m2.5-ct-half-E2-1h` (ema)

Pre-near-touch engine default: mult 2.5, CT half, E2 (25>50>100) on closed 1h EMAs, exact touch, 3.5% risk, 27% halt, half-risk on, 1h+4h, no news skip.

- bias `1h+4h` / htf_select `fixed`; NWE mult 2.5; counter-trend `half`; EMA `E2` on `1h`; near-touch 0.0 x ATR
- risk 3.5% of equity, halt 27%, half-risk after 12.5% peak drop `on`; stop 2.0 x ATR
- news skip `off`

### `m2.5-ct-half-E1-1h` (ema)

E1 variant on the E2 default base: buy only if fill > EMA250, sell only if fill < EMA250, EMAs on closed 1h bars.

- bias `1h+4h` / htf_select `fixed`; NWE mult 2.5; counter-trend `half`; EMA `E1` on `1h`; near-touch 0.0 x ATR
- risk 3.5% of equity, halt 27%, half-risk after 12.5% peak drop `on`; stop 2.0 x ATR
- news skip `off`

### `m2.5-ct-half-E3-1h` (ema)

E3 variant on the E2 default base: trend touches unchanged; counter-trend only if fill is within 0.5x ATR of the 1h EMA stack.

- bias `1h+4h` / htf_select `fixed`; NWE mult 2.5; counter-trend `half`; EMA `E3` on `1h`; near-touch 0.0 x ATR
- risk 3.5% of equity, halt 27%, half-risk after 12.5% peak drop `on`; stop 2.0 x ATR
- news skip `off`

### `m2.5-ct-half-E2-15m` (ema-source)

E2 stack computed on closed 15m (entry) bars instead of 1h, otherwise the E2 default base.

- bias `1h+4h` / htf_select `fixed`; NWE mult 2.5; counter-trend `half`; EMA `E2` on `15m`; near-touch 0.0 x ATR
- risk 3.5% of equity, halt 27%, half-risk after 12.5% peak drop `on`; stop 2.0 x ATR
- news skip `off`

### `m2.5-ct-half-E2-30m` (ema-source)

E2 stack computed on closed 30m bars instead of 1h, otherwise the E2 default base.

- bias `1h+4h` / htf_select `fixed`; NWE mult 2.5; counter-trend `half`; EMA `E2` on `30m`; near-touch 0.0 x ATR
- risk 3.5% of equity, halt 27%, half-risk after 12.5% peak drop `on`; stop 2.0 x ATR
- news skip `off`

### `htf-1h+2h-always` (htf)

Always use 1h+2h HyperTrend bias, on the E2 default base.

- bias `1h+2h` / htf_select `fixed`; NWE mult 2.5; counter-trend `half`; EMA `E2` on `1h`; near-touch 0.0 x ATR
- risk 3.5% of equity, halt 27%, half-risk after 12.5% peak drop `on`; stop 2.0 x ATR
- news skip `off`

### `htf-dynamic-vol` (htf)

Dynamic 1h+2h: use 1h+2h when the last closed 1h ATR is at/above the 70th percentile of the last 50 1h ATRs, else 1h+4h. E2 default base.

- bias `1h+4h` / htf_select `vol`; NWE mult 2.5; counter-trend `half`; EMA `E2` on `1h`; near-touch 0.0 x ATR
- risk 3.5% of equity, halt 27%, half-risk after 12.5% peak drop `on`; stop 2.0 x ATR
- news skip `off`

### `htf-dynamic-ema-stack` (htf)

Dynamic 1h+2h: use 1h+2h when 2h HyperTrend agrees with the 1h EMA 25/50/100 stack, else 1h+4h. E2 default base.

- bias `1h+4h` / htf_select `ema_stack`; NWE mult 2.5; counter-trend `half`; EMA `E2` on `1h`; near-touch 0.0 x ATR
- risk 3.5% of equity, halt 27%, half-risk after 12.5% peak drop `on`; stop 2.0 x ATR
- news skip `off`

### `htf-dynamic-agree` (htf)

Dynamic 1h+2h: use 1h+2h when 1h and 2h HyperTrend already agree, else 1h+4h. E2 default base.

- bias `1h+4h` / htf_select `agree`; NWE mult 2.5; counter-trend `half`; EMA `E2` on `1h`; near-touch 0.0 x ATR
- risk 3.5% of equity, halt 27%, half-risk after 12.5% peak drop `on`; stop 2.0 x ATR
- news skip `off`

### `ny-skip-930-1000` (ny)

Skip new entries 9:30–10:00 America/New_York, on the E2 default base.

- bias `1h+4h` / htf_select `fixed`; NWE mult 2.5; counter-trend `half`; EMA `E2` on `1h`; near-touch 0.0 x ATR
- risk 3.5% of equity, halt 27%, half-risk after 12.5% peak drop `on`; stop 2.0 x ATR
- ny_open_mode `skip_930_1000`; news skip `off`

### `ny-skip-800-1000` (ny)

Skip new entries 8:00–10:00 America/New_York, on the E2 default base.

- bias `1h+4h` / htf_select `fixed`; NWE mult 2.5; counter-trend `half`; EMA `E2` on `1h`; near-touch 0.0 x ATR
- risk 3.5% of equity, halt 27%, half-risk after 12.5% peak drop `on`; stop 2.0 x ATR
- ny_open_mode `skip_800_1000`; news skip `off`

### `ny-flow-1h` (ny)

9:30 flow: skip counter-trend touches 9:30–10:30 ET, on the E2 default base.

- bias `1h+4h` / htf_select `fixed`; NWE mult 2.5; counter-trend `half`; EMA `E2` on `1h`; near-touch 0.0 x ATR
- risk 3.5% of equity, halt 27%, half-risk after 12.5% peak drop `on`; stop 2.0 x ATR
- ny_open_mode `flow_1h`; news skip `off`

### `ny-flow-open15` (ny)

9:30 flow: wait for the 9:30 ET 15-minute bar to close, then 9:45–10:30 ET only trade in that bar's direction. E2 default base.

- bias `1h+4h` / htf_select `fixed`; NWE mult 2.5; counter-trend `half`; EMA `E2` on `1h`; near-touch 0.0 x ATR
- risk 3.5% of equity, halt 27%, half-risk after 12.5% peak drop `on`; stop 2.0 x ATR
- ny_open_mode `flow_open15`; news skip `off`

### `reg-vol-skip-ct` (regime)

High-vol skip counter-trend (1h ATR at/above the 70th percentile of the last 50), on the E2 default base.

- bias `1h+4h` / htf_select `fixed`; NWE mult 2.5; counter-trend `half`; EMA `E2` on `1h`; near-touch 0.0 x ATR
- risk 3.5% of equity, halt 27%, half-risk after 12.5% peak drop `on`; stop 2.0 x ATR
- regime_mode `vol_skip_ct`; news skip `off`

### `reg-vol-half-size` (regime)

High-vol half size (same high-vol definition), on the E2 default base.

- bias `1h+4h` / htf_select `fixed`; NWE mult 2.5; counter-trend `half`; EMA `E2` on `1h`; near-touch 0.0 x ATR
- risk 3.5% of equity, halt 27%, half-risk after 12.5% peak drop `on`; stop 2.0 x ATR
- regime_mode `vol_half_size`; news skip `off`

### `risk-add-after-loss` (risk)

Raise risk by 1% after each loss, cap 6.5%, reset after a win. E2 default base.

- bias `1h+4h` / htf_select `fixed`; NWE mult 2.5; counter-trend `half`; EMA `E2` on `1h`; near-touch 0.0 x ATR
- risk 3.5% of equity, halt 27%, half-risk after 12.5% peak drop `on`; stop 2.0 x ATR
- risk_progress `add_after_loss`; news skip `off`

### `risk-add-after-win` (risk)

Raise risk by 1% after each win, cap 6.5%, reset after a loss. E2 default base.

- bias `1h+4h` / htf_select `fixed`; NWE mult 2.5; counter-trend `half`; EMA `E2` on `1h`; near-touch 0.0 x ATR
- risk 3.5% of equity, halt 27%, half-risk after 12.5% peak drop `on`; stop 2.0 x ATR
- risk_progress `add_after_win`; news skip `off`

### `risk-half-after-2-losses` (risk)

Cut risk in half after two consecutive losses until a win. E2 default base.

- bias `1h+4h` / htf_select `fixed`; NWE mult 2.5; counter-trend `half`; EMA `E2` on `1h`; near-touch 0.0 x ATR
- risk 3.5% of equity, halt 27%, half-risk after 12.5% peak drop `on`; stop 2.0 x ATR
- risk_progress `half_after_2_losses`; news skip `off`

### `risk-equity-ma20` (risk)

Equity-curve filter: halve risk when cash equity is below the average equity of the last 20 closed trades. E2 default base.

- bias `1h+4h` / htf_select `fixed`; NWE mult 2.5; counter-trend `half`; EMA `E2` on `1h`; near-touch 0.0 x ATR
- risk 3.5% of equity, halt 27%, half-risk after 12.5% peak drop `on`; stop 2.0 x ATR
- risk_progress `equity_ma20`; news skip `off`

### `combo-ema-stack+add-after-loss` (combo)

Adaptive-grid H1 combo: dynamic ema-stack HTF plus +1% risk after each loss (cap 6.5%). E2 default base.

- bias `1h+4h` / htf_select `ema_stack`; NWE mult 2.5; counter-trend `half`; EMA `E2` on `1h`; near-touch 0.0 x ATR
- risk 3.5% of equity, halt 27%, half-risk after 12.5% peak drop `on`; stop 2.0 x ATR
- risk_progress `add_after_loss`; news skip `off`

### `near-0.1-E4` (near)

Cycle-0/1 default: near-touch 0.10 x ATR, E4 (EMA25>50 buys, reverse sells) on 1h, no news skip, otherwise modern risk (3.5%/27%/half-on, CT half, mult 2.5, 1h+4h).

- bias `1h+4h` / htf_select `fixed`; NWE mult 2.5; counter-trend `half`; EMA `E4` on `1h`; near-touch 0.1 x ATR
- risk 3.5% of equity, halt 27%, half-risk after 12.5% peak drop `on`; stop 2.0 x ATR
- news skip `off`

### `near-0.15-E4` (near)

Cycle-1 adopted setting: near-touch 0.15 x ATR, E4 on 1h, no news skip.

- bias `1h+4h` / htf_select `fixed`; NWE mult 2.5; counter-trend `half`; EMA `E4` on `1h`; near-touch 0.15 x ATR
- risk 3.5% of equity, halt 27%, half-risk after 12.5% peak drop `on`; stop 2.0 x ATR
- news skip `off`

### `near-0.2-E4` (near)

Wider near-touch 0.20 x ATR, E4 on 1h, no news skip.

- bias `1h+4h` / htf_select `fixed`; NWE mult 2.5; counter-trend `half`; EMA `E4` on `1h`; near-touch 0.2 x ATR
- risk 3.5% of equity, halt 27%, half-risk after 12.5% peak drop `on`; stop 2.0 x ATR
- news skip `off`

### `partial-50pct-at-0.5` (exit)

Take 50% of the position off once price has travelled 0.5 of the way to the target. Base: near 0.15 + E4, no news skip.

- bias `1h+4h` / htf_select `fixed`; NWE mult 2.5; counter-trend `half`; EMA `E4` on `1h`; near-touch 0.15 x ATR
- risk 3.5% of equity, halt 27%, half-risk after 12.5% peak drop `on`; stop 2.0 x ATR
- partial TP 50% at 0.5 of the way to target; news skip `off`

### `current-default` (default)

Current engine default: near-touch 0.15 x ATR, E4 on 1h, news skip all-releases 0/+15 min, mult 2.5, CT half, 3.5% risk, 27% halt, half-risk on, 1h+4h, stop_out.

- bias `1h+4h` / htf_select `fixed`; NWE mult 2.5; counter-trend `half`; EMA `E4` on `1h`; near-touch 0.15 x ATR
- risk 3.5% of equity, halt 27%, half-risk after 12.5% peak drop `on`; stop 2.0 x ATR
- news skip `all -0/+15min`

### `current+partial-50pct-at-0.5` (exit)

Current default plus 50% partial take-profit at 0.5 of the way to the target.

- bias `1h+4h` / htf_select `fixed`; NWE mult 2.5; counter-trend `half`; EMA `E4` on `1h`; near-touch 0.15 x ATR
- risk 3.5% of equity, halt 27%, half-risk after 12.5% peak drop `on`; stop 2.0 x ATR
- partial TP 50% at 0.5 of the way to target; news skip `all -0/+15min`

### `release-all-0/+15` (release)

Same as current-default (all scheduled US releases, 0 minutes before / 15 after). Included so the release family is complete.

- bias `1h+4h` / htf_select `fixed`; NWE mult 2.5; counter-trend `half`; EMA `E4` on `1h`; near-touch 0.15 x ATR
- risk 3.5% of equity, halt 27%, half-risk after 12.5% peak drop `on`; stop 2.0 x ATR
- news skip `all -0/+15min`

### `release-all-15/+30` (release)

News skip all-releases, 15 minutes before / 30 after, on the near-0.15 + E4 base.

- bias `1h+4h` / htf_select `fixed`; NWE mult 2.5; counter-trend `half`; EMA `E4` on `1h`; near-touch 0.15 x ATR
- risk 3.5% of equity, halt 27%, half-risk after 12.5% peak drop `on`; stop 2.0 x ATR
- news skip `all -15/+30min`

### `release-all-15/+60` (release)

News skip all-releases, 15 minutes before / 60 after, on the near-0.15 + E4 base.

- bias `1h+4h` / htf_select `fixed`; NWE mult 2.5; counter-trend `half`; EMA `E4` on `1h`; near-touch 0.15 x ATR
- risk 3.5% of equity, halt 27%, half-risk after 12.5% peak drop `on`; stop 2.0 x ATR
- news skip `all -15/+60min`

### `release-all-30/+90` (release)

News skip all-releases, 30 minutes before / 90 after, on the near-0.15 + E4 base.

- bias `1h+4h` / htf_select `fixed`; NWE mult 2.5; counter-trend `half`; EMA `E4` on `1h`; near-touch 0.15 x ATR
- risk 3.5% of equity, halt 27%, half-risk after 12.5% peak drop `on`; stop 2.0 x ATR
- news skip `all -30/+90min`

### `release-high-0/+15` (release)

News skip high-impact only (NFP, CPI, FOMC, PPI, retail sales), 0/+15 min, on the near-0.15 + E4 base.

- bias `1h+4h` / htf_select `fixed`; NWE mult 2.5; counter-trend `half`; EMA `E4` on `1h`; near-touch 0.15 x ATR
- risk 3.5% of equity, halt 27%, half-risk after 12.5% peak drop `on`; stop 2.0 x ATR
- news skip `high -0/+15min`

### `release-high-15/+60` (release)

News skip high-impact only, 15/+60 min, on the near-0.15 + E4 base.

- bias `1h+4h` / htf_select `fixed`; NWE mult 2.5; counter-trend `half`; EMA `E4` on `1h`; near-touch 0.15 x ATR
- risk 3.5% of equity, halt 27%, half-risk after 12.5% peak drop `on`; stop 2.0 x ATR
- news skip `high -15/+60min`

### `release-high-30/+90` (release)

News skip high-impact only, 30/+90 min, on the near-0.15 + E4 base.

- bias `1h+4h` / htf_select `fixed`; NWE mult 2.5; counter-trend `half`; EMA `E4` on `1h`; near-touch 0.15 x ATR
- risk 3.5% of equity, halt 27%, half-risk after 12.5% peak drop `on`; stop 2.0 x ATR
- news skip `high -30/+90min`

## NAS100 and scalper results

These rows are not part of the gold 15-minute ranking above. They are historical backtests with the assumptions stated here and in the source reports, not forecasts and not live results.

### NAS100 CFD (`reports/nas100_backtest.md`)

Current gold-bot default on real Dukascopy USATECHIDXUSD bid/ask, Nov 9 2025 – Nov 8 2026, `stop_out`, $2,000 start, $0 and assumed $7/lot. Contract size, lot step, minimum lot, tick value and leverage are **labelled research assumptions**, not broker metadata. This is a CFD, not a futures contract.

| Config | Trades/mo | WR | Profit $0 | Profit $7 | Max DD | Halted | PF | Avg R | Worst loss | Mo. median $7 | Worst month $7 | % profitable months $7 | H1 $7 | H2 $7 | 7-start median $7 |
|---|---:|---:|---:|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `gold-current-default` (reference) | 33.7 | 66.6% | +$813.40 | +$528.30 | 16.9% | no | 1.079 | 0.073 | $-270.78 | +$26.14 | $-149.15 | 63.6% | +$154.51 | +$742.55 | +$528.30 |
| `nas100-current-default` (0.1 lot, 1:20) | 5.9 | 21.1% | $-275.83 | $-284.84 | 27.3% | yes | 0.793 | -0.136 | $-81.57 | $0.00 | $-320.44 | 9.1% | $-284.84 | $-329.12 | $-388.18 |
| `nas100-spec-0.01-lev100` | 12.3 | 57.1% | +$1,410.87 | $-338.30 | 27.1% | yes | 0.844 | -0.084 | $-97.95 | $0.00 | $-370.01 | 9.1% | $-338.30 | $-2.25 | $-360.28 |
| `nas100-spec-0.01-lev100-rth` | 25.2 | 69.2% | +$3,132.91 | +$424.98 | 24.0% | no | 1.099 | 0.091 | $-101.60 | +$19.83 | $-337.16 | 63.6% | +$165.39 | +$899.93 | +$312.08 |

Under the same eligibility rule used above (max DD ≤ 27% and not halted), the repo `nas100_assumption()` default (0.1 lot, 1:20) halted in March 2026 and is not eligible. The only eligible NAS100 row in that file is `nas100-spec-0.01-lev100-rth` (0.01 lot, 1:100, entries only in the US cash session 9:30–16:00 ET) at +$424.98 after $7/lot (25.2 trades/month, 24.0% max DD). That is below gold `current-default` (+$528.30 after $7/lot, 33.7 trades/month, 16.9% max DD). The cash-hours filter was chosen after looking at the same year's hour-of-entry breakdown, so it is a same-sample observation, not an adopted default.

### Gold 5-minute scalper (PR #10, `reports/scalper_reversal.md`)

Best after $7/lot in that grid: `flip_5m_tp1_sl0.5_norev_london_ny_max20_slip0` at −$227.34 (3.0 trades/month, 28.5% drawdown, halted 2025-12-10 09:05 UTC). It is not eligible under the rule above. An all-session setting of the same flip rule was +$9.15 after $7/lot but still tripped the 27% halt.


## Caveats

- One year of XAUUSD data (with 26 unexpected gaps in the Dukascopy file). Results can change on other years and other start dates; the 7-start column is a first check, not a walk-forward over multiple years.
- Spread is the file's bid and ask. The $7/lot commission is an assumption, not a verified GatesFX fee. Live fills, slippage and contract specs will differ.
- Near-touch entries assume a limit resting just inside the band is filled when the bar's ask/bid reaches that level.
- `release-all-0/+15` is the same settings as `current-default` and is listed so the release-skip family is complete; it is omitted from the top-10 table.
- Adding a per-lot commission changes cash equity and therefore lot size, the daily cap and the half-risk / halt path. A few rows (for example `release-high-15/+60` and `orig-default-mult3-1h+4h`) have a higher full-window P&L after the $7/lot assumption than at $0. That is path dependence, not a fee rebate.
- This task does not change the engine default or arm the bot.

## How to reproduce

```bash
python reports/run_config_comparison.py
```

Elapsed 45.8s. 37 configs, 370 backtest runs. First 15m bar 2025-11-09T23:00:00+00:00, last 15m bar 2026-11-08T23:45:00+00:00.
