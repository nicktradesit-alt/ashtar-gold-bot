# Bot zoo leaderboard (backtest only)

Gold M5 and M1 bid/ask, 2025-11-09 to 2026-11-08. Halves split at 2026-05-10. Start $2000, commission $3.5 per side per lot.

**Eligible** = 50+ trades, profitable in both halves, max drawdown 27% or less, never halted, and no peeking at the future (bots marked *future data* skip trades whose entry bar later hits the stop, which a live bot can't know; they are kept for comparison but never ranked eligible). Ranked by return per unit of drawdown. With this many bots tried on one year, the top of the table is partly luck; treat it as a shortlist for shadow mode, not a verdict.

| # | Bot | Engine | Trades | Net $ | Net % | Win % | Avg R | PF | Max DD % | H1 $ | H2 $ | Eligible |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | default_1h4h~near_touch_atr=0.2 | nwe | 442 | 3229.77 | 161.49 | 69.0 | 0.097 | 1.31 | 18.71 | 886.24 | 2343.53 | yes |
| 2 | default_1h4h | nwe | 419 | 2953.48 | 147.67 | 69.0 | 0.104 | 1.31 | 18.77 | 730.59 | 2222.88 | yes |
| 3 | ashtar_v2_safer | nwe | 425 | 2290.63 | 114.53 | 68.9 | 0.106 | 1.29 | 16.03 | 872.19 | 1418.44 | yes |
| 4 | ashtar_v2_target | nwe | 362 | 2496.52 | 124.83 | 65.2 | 0.116 | 1.28 | 18.28 | 171.54 | 2324.98 | yes |
| 5 | default_1h~target_scale=1.2 | nwe | 362 | 2496.52 | 124.83 | 65.2 | 0.116 | 1.28 | 18.28 | 171.54 | 2324.98 | yes |
| 6 | nwe_1h2h | nwe | 418 | 2323.0 | 116.15 | 69.1 | 0.106 | 1.25 | 18.26 | 656.55 | 1666.45 | yes |
| 7 | nwe_two_positions | nwe | 561 | 2640.87 | 132.04 | 69.0 | 0.084 | 1.24 | 21.48 | 852.35 | 1788.51 | yes |
| 8 | nwe_htf_agree | nwe | 422 | 2447.33 | 122.37 | 69.0 | 0.103 | 1.24 | 20.57 | 704.88 | 1742.45 | yes |
| 9 | ashtar_v2 | nwe | 423 | 1938.08 | 96.9 | 68.6 | 0.092 | 1.19 | 20.06 | 613.25 | 1324.83 | yes |
| 10 | default_1h4h~near_touch_atr=0.2~mode=1h | nwe | 423 | 1938.08 | 96.9 | 68.6 | 0.092 | 1.19 | 20.06 | 613.25 | 1324.83 | yes |
| 11 | default_1h | nwe | 379 | 1929.33 | 96.47 | 67.8 | 0.091 | 1.23 | 20.15 | 209.22 | 1720.11 | yes |
| 12 | nwe_risk_2pct~mode=1h | nwe | 389 | 1201.0 | 60.05 | 67.9 | 0.094 | 1.25 | 13.01 | 388.4 | 812.6 | yes |
| 13 | nwe_risk_2pct | nwe | 335 | 884.77 | 44.24 | 67.2 | 0.103 | 1.25 | 13.16 | 297.96 | 586.8 | yes |
| 14 | nwe_mult_2.0 | nwe | 553 | 1087.19 | 54.36 | 66.4 | 0.059 | 1.11 | 20.23 | 695.74 | 391.44 | yes |
| 15 | nwe_partial_half | nwe | 381 | 431.95 | 21.6 | 73.2 | 0.055 | 1.1 | 13.51 | 160.11 | 271.84 | yes |
| 16 | readme_locked_1h_real | nwe | 225 | 341.05 | 17.05 | 64.4 | 0.039 | 1.1 | 17.03 | 236.84 | 104.21 | yes |
| 17 | readme_locked_1h | nwe | 214 | 1152.5 | 57.63 | 69.2 | 0.11 | 1.33 | 13.35 | 760.22 | 392.29 | no (future data) |
| 18 | readme_locked_1h4h | nwe | 138 | 733.16 | 36.66 | 68.8 | 0.133 | 1.33 | 16.99 | 695.15 | 38.01 | no (future data) |
| 19 | nwe_breakeven_0.5 | nwe | 323 | 467.9 | 23.4 | 50.8 | 0.079 | 1.14 | 15.16 | -229.19 | 697.1 | no |
| 20 | readme_locked_1h4h_real | nwe | 147 | 367.56 | 18.38 | 64.6 | 0.063 | 1.15 | 18.57 | 431.19 | -63.63 | no |
| 21 | nwe_ct_skip | nwe | 201 | 355.65 | 17.78 | 68.7 | 0.096 | 1.11 | 18.35 | -123.3 | 478.95 | no |
| 22 | nwe_near_0.3 | nwe | 294 | -129.12 | -6.46 | 63.9 | 0.043 | 0.96 | 20.3 | -100.28 | -28.85 | no |
| 23 | ht_flip_1h4h | ht_flip | 144 | -214.34 | -10.72 | 25.7 | -0.038 | 0.91 | 25.89 | -120.46 | -93.88 | no |
| 24 | ht_flip_1h4h_flip_exit | ht_flip | 66 | -501.48 | -25.07 | 9.1 | -0.19 | 0.52 | 43.88 | -474.66 | -26.82 | no |
| 25 | ht_flip_unfiltered | ht_flip | 143 | -500.71 | -25.04 | 32.2 | -0.094 | 0.78 | 37.42 | -500.71 | 0 | no |
| 26 | hft_15_5_wide_stop | nick_hft | 323 | -344.59 | -17.23 | 34.7 | -0.138 | 0.78 | 20.23 | -344.59 | 0 | no |
| 27 | hft_15_5_rr2 | nick_hft | 219 | -366.67 | -18.33 | 26.5 | -0.219 | 0.7 | 20.04 | -366.67 | 0 | no |
| 28 | hft_15_5_rr1.5 | nick_hft | 267 | -369.14 | -18.46 | 33.3 | -0.184 | 0.73 | 20.0 | -369.14 | 0 | no |
| 29 | hft_60_15_5 | nick_hft | 186 | -380.67 | -19.03 | 29.6 | -0.282 | 0.62 | 20.28 | -380.67 | 0 | no |
| 30 | hft_15_5_pullback | nick_hft | 248 | -390.78 | -19.54 | 33.1 | -0.189 | 0.7 | 20.07 | -390.78 | 0 | no |
| 31 | hft_15_5_london_ny | nick_hft | 187 | -400.81 | -20.04 | 30.5 | -0.261 | 0.6 | 20.08 | -400.81 | 0 | no |
| 32 | hft_15_5_rr1 | nick_hft | 255 | -400.35 | -20.02 | 40.4 | -0.209 | 0.65 | 20.02 | -400.35 | 0 | no |
| 33 | hft_5_only | nick_hft | 144 | -401.77 | -20.09 | 26.4 | -0.348 | 0.51 | 20.09 | -401.77 | 0 | no |
| 34 | nwe_5m_entries | nwe | 161 | -554.98 | -27.75 | 46.0 | -0.071 | 0.71 | 27.75 | -554.98 | 0 | no |

## Why trades are missed

Setups each bot saw but did not take, grouped by reason. "If taken" plays each one alone with the engine's own sizing, stop and target, so it ignores the one-position limit and overstates what could have been gained.

### readme_locked_1h4h (2196 missed)

| Reason | Count | Playable | Wins | P/L if taken |
|---|---|---|---|---|
| near_miss: blocked_1h | 518 | 476 | 356 | 3161.93 |
| near_miss: pass | 157 | 121 | 103 | 2081.32 |
| near_miss: blocked_4h | 142 | 129 | 114 | 1612.9 |
| same_bar_after_close: blocked_4h | 32 | 29 | 26 | 513.73 |
| bias_blocked: blocked_4h | 163 | 149 | 104 | 318.52 |
| open_position: blocked_4h | 2 | 2 | 2 | 114.98 |
| open_position: blocked_1h | 5 | 5 | 4 | 27.25 |
| ambiguous_both_sides: ambiguous | 2 | 0 | 0 | 0.0 |
| stop_breach_or_other: pass | 9 | 0 | 0 | 0.0 |
| min_lot: pass | 22 | 0 | 0 | 0.0 |
| open_position: pass | 113 | 113 | 73 | -42.33 |
| same_bar_after_close: blocked_1h | 164 | 143 | 87 | -477.92 |
| same_bar_after_close: pass | 86 | 65 | 36 | -696.68 |
| bias_blocked: blocked_1h | 781 | 649 | 412 | -1109.57 |

### default_1h (2696 missed)

| Reason | Count | Playable | Wins | P/L if taken |
|---|---|---|---|---|
| near_miss: blocked_ema | 298 | 220 | 155 | 1762.06 |
| near_miss: pass | 157 | 117 | 90 | 1341.07 |
| open_position: pass | 290 | 289 | 204 | 848.08 |
| ema_blocked: blocked_ema | 1215 | 854 | 534 | 696.98 |
| ambiguous_both_sides: ambiguous | 6 | 2 | 2 | 208.71 |
| same_bar_after_close: missing_htf | 2 | 2 | 2 | 207.48 |
| daily_cap: pass | 2 | 2 | 2 | 66.27 |
| min_lot: pass | 177 | 0 | 0 | 0.0 |
| open_position: blocked_ema | 17 | 17 | 12 | -87.78 |
| same_bar_after_close: blocked_ema | 284 | 184 | 108 | -412.92 |
| same_bar_after_close: pass | 248 | 192 | 110 | -2448.74 |

### default_1h4h (2639 missed)

| Reason | Count | Playable | Wins | P/L if taken |
|---|---|---|---|---|
| open_position: pass | 321 | 311 | 222 | 2338.77 |
| near_miss: pass | 148 | 129 | 99 | 1913.14 |
| near_miss: blocked_ema | 294 | 263 | 187 | 1361.3 |
| same_bar_after_close: missing_htf | 2 | 2 | 2 | 207.48 |
| ambiguous_both_sides: ambiguous | 6 | 2 | 2 | 196.76 |
| daily_cap: pass | 2 | 2 | 2 | 66.27 |
| near_miss: missing_htf | 1 | 1 | 1 | 33.42 |
| bias_blocked: missing_htf | 1 | 1 | 1 | 33.41 |
| min_lot: pass | 89 | 0 | 0 | 0.0 |
| open_position: blocked_ema | 17 | 17 | 12 | -116.81 |
| same_bar_after_close: blocked_ema | 284 | 234 | 137 | -453.37 |
| ema_blocked: blocked_ema | 1215 | 1024 | 643 | -1155.42 |
| same_bar_after_close: pass | 259 | 213 | 129 | -2731.18 |


Historical simulation on Dukascopy candles with labelled contract assumptions (ASSUMPTION, not a GatesFX specification: 1:100 leverage, 100 oz per 1.0 lot, minimum 0.01 lot, tick 0.01 worth $1 per 1.0 lot. Commission is $0 because the Dukascopy candle files do not contain a fee. Spread is the file's bid and ask. Notional is allowed up to equity times this leverage. Stop size uses the configured fraction of equity.). Not a broker account and not a forecast.
