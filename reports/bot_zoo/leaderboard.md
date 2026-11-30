# Bot zoo leaderboard (backtest only)

Gold M5 bid/ask, 2025-11-09 to 2026-11-08. Halves split at 2026-05-10. Start $2000, commission $3.5 per side per lot.

**Eligible** = 50+ trades, profitable in both halves, max drawdown 27% or less, never halted, and no peeking at the future (bots marked *future data* skip trades whose entry bar later hits the stop, which a live bot can't know; they are kept for comparison but never ranked eligible). Ranked by return per unit of drawdown. With this many bots tried on one year, the top of the table is partly luck; treat it as a shortlist for shadow mode, not a verdict.

| # | Bot | Engine | Trades | Net $ | Net % | Win % | Avg R | PF | Max DD % | H1 $ | H2 $ | Eligible |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | ashtar_v2 | nwe | 481 | 2314.69 | 115.73 | 67.8 | 0.071 | 1.19 | 17.17 | 550.61 | 1764.08 | yes |
| 2 | default_1h4h~near_touch_atr=0.2~mode=1h | nwe | 481 | 2314.69 | 115.73 | 67.8 | 0.071 | 1.19 | 17.17 | 550.61 | 1764.08 | yes |
| 3 | ashtar_v2_target | nwe | 442 | 1919.2 | 95.96 | 64.7 | 0.089 | 1.17 | 17.3 | 412.74 | 1506.46 | yes |
| 4 | default_1h~target_scale=1.2 | nwe | 442 | 1919.2 | 95.96 | 64.7 | 0.089 | 1.17 | 17.3 | 412.74 | 1506.46 | yes |
| 5 | ashtar_v2_safer | nwe | 460 | 1642.0 | 82.1 | 67.4 | 0.077 | 1.2 | 15.36 | 569.81 | 1072.19 | yes |
| 6 | nwe_risk_2pct~mode=1h | nwe | 411 | 667.18 | 33.36 | 65.9 | 0.061 | 1.13 | 12.76 | 185.79 | 481.39 | yes |
| 7 | default_1h4h~near_touch_atr=0.2 | nwe | 415 | 700.21 | 35.01 | 67.7 | 0.086 | 1.1 | 16.8 | 249.53 | 450.67 | yes |
| 8 | nwe_risk_2pct | nwe | 354 | 421.02 | 21.05 | 65.5 | 0.075 | 1.11 | 11.98 | 35.49 | 385.53 | yes |
| 9 | default_1h4h | nwe | 404 | 528.3 | 26.42 | 66.6 | 0.073 | 1.08 | 16.86 | 154.51 | 373.79 | yes |
| 10 | nwe_htf_agree | nwe | 415 | 516.24 | 25.81 | 67.0 | 0.078 | 1.07 | 18.85 | 243.06 | 273.18 | yes |
| 11 | nwe_1h2h | nwe | 401 | 316.79 | 15.84 | 66.8 | 0.077 | 1.05 | 19.73 | 220.28 | 96.51 | yes |
| 12 | readme_locked_1h | nwe | 239 | 937.0 | 46.85 | 68.6 | 0.097 | 1.22 | 21.91 | 853.38 | 83.62 | no (future data) |
| 13 | default_1h | nwe | 386 | 711.71 | 35.59 | 66.1 | 0.054 | 1.11 | 18.12 | -58.8 | 770.5 | no |
| 14 | readme_locked_1h4h | nwe | 152 | 569.63 | 28.48 | 67.1 | 0.103 | 1.21 | 21.08 | 787.61 | -217.98 | no (future data) |
| 15 | nwe_mult_2.0 | nwe | 400 | 231.6 | 11.58 | 64.8 | 0.027 | 1.04 | 27.07 | 449.41 | -217.81 | no |
| 16 | readme_locked_1h4h_real | nwe | 161 | 141.26 | 7.06 | 62.7 | 0.027 | 1.05 | 24.33 | 386.8 | -245.55 | no |
| 17 | hft_15_5_rr1.5 | nick_hft | skipped: no M1 data |||||||||| |
| 18 | hft_15_5_rr1 | nick_hft | skipped: no M1 data |||||||||| |
| 19 | hft_15_5_rr2 | nick_hft | skipped: no M1 data |||||||||| |
| 20 | hft_5_only | nick_hft | skipped: no M1 data |||||||||| |
| 21 | hft_60_15_5 | nick_hft | skipped: no M1 data |||||||||| |
| 22 | hft_15_5_pullback | nick_hft | skipped: no M1 data |||||||||| |
| 23 | hft_15_5_london_ny | nick_hft | skipped: no M1 data |||||||||| |
| 24 | hft_15_5_wide_stop | nick_hft | skipped: no M1 data |||||||||| |
| 25 | nwe_ct_skip | nwe | 218 | -57.9 | -2.89 | 65.6 | 0.029 | 0.98 | 21.36 | -267.76 | 209.87 | no |
| 26 | nwe_two_positions | nwe | 324 | -139.19 | -6.96 | 63.0 | 0.021 | 0.96 | 22.01 | -211.56 | 72.36 | no |
| 27 | readme_locked_1h_real | nwe | 193 | -196.72 | -9.84 | 62.7 | -0.01 | 0.94 | 25.1 | 190.27 | -386.99 | no |
| 28 | ht_flip_1h4h | ht_flip | 144 | -214.34 | -10.72 | 25.7 | -0.038 | 0.91 | 25.89 | -120.46 | -93.88 | no |
| 29 | nwe_near_0.3 | nwe | 318 | -197.81 | -9.89 | 62.6 | 0.011 | 0.94 | 21.12 | -243.79 | 45.98 | no |
| 30 | ht_flip_1h4h_flip_exit | ht_flip | 66 | -501.48 | -25.07 | 9.1 | -0.19 | 0.52 | 43.88 | -474.66 | -26.82 | no |
| 31 | nwe_breakeven_0.5 | nwe | 275 | -328.6 | -16.43 | 46.2 | 0.002 | 0.86 | 24.68 | -431.93 | 103.33 | no |
| 32 | ht_flip_unfiltered | ht_flip | 143 | -500.71 | -25.04 | 32.2 | -0.094 | 0.78 | 37.42 | -500.71 | 0 | no |
| 33 | nwe_partial_half | nwe | 306 | -254.49 | -12.72 | 69.6 | 0.04 | 0.92 | 18.35 | -169.97 | -84.52 | no |
| 34 | nwe_5m_entries | nwe | 83 | -530.84 | -26.54 | 38.6 | -0.259 | 0.55 | 27.33 | -530.84 | 0 | no |

## Why trades are missed

Setups each bot saw but did not take, grouped by reason. "If taken" plays each one alone with the engine's own sizing, stop and target, so it ignores the one-position limit and overstates what could have been gained.

### readme_locked_1h4h (2335 missed)

| Reason | Count | Playable | Wins | P/L if taken |
|---|---|---|---|---|
| near_miss: blocked_1h | 630 | 583 | 424 | 3274.42 |
| near_miss: pass | 185 | 143 | 119 | 2246.16 |
| near_miss: blocked_4h | 154 | 144 | 127 | 1708.26 |
| bias_blocked: blocked_4h | 194 | 178 | 130 | 722.25 |
| open_position: blocked_4h | 2 | 2 | 2 | 114.98 |
| same_bar_after_close: blocked_4h | 1 | 1 | 1 | 75.7 |
| near_miss: missing_htf | 1 | 1 | 1 | 62.25 |
| open_position: blocked_1h | 5 | 5 | 4 | 38.56 |
| same_bar_after_close: blocked_1h | 6 | 4 | 3 | 28.35 |
| stop_breach_or_other: pass | 11 | 0 | 0 | 0.0 |
| ambiguous_both_sides: ambiguous | 2 | 0 | 0 | 0.0 |
| min_lot: pass | 27 | 0 | 0 | 0.0 |
| same_bar_after_close: pass | 58 | 46 | 29 | -219.2 |
| open_position: pass | 120 | 120 | 75 | -325.01 |
| bias_blocked: blocked_1h | 939 | 795 | 501 | -1315.55 |

### default_1h (2865 missed)

| Reason | Count | Playable | Wins | P/L if taken |
|---|---|---|---|---|
| near_miss: pass | 192 | 129 | 100 | 1660.68 |
| near_miss: blocked_ema | 371 | 211 | 144 | 1173.68 |
| open_position: pass | 304 | 292 | 197 | 428.93 |
| bias_blocked: missing_htf | 3 | 3 | 3 | 290.46 |
| ambiguous_both_sides: ambiguous | 6 | 2 | 2 | 164.58 |
| daily_cap: pass | 4 | 4 | 4 | 120.9 |
| min_lot: pass | 277 | 0 | 0 | 0.0 |
| same_bar_after_close: blocked_ema | 35 | 19 | 11 | -33.11 |
| open_position: blocked_ema | 7 | 7 | 3 | -112.69 |
| same_bar_after_close: pass | 149 | 120 | 81 | -114.2 |
| ema_blocked: blocked_ema | 1517 | 827 | 489 | -1323.96 |

### default_1h4h (2838 missed)

| Reason | Count | Playable | Wins | P/L if taken |
|---|---|---|---|---|
| near_miss: pass | 184 | 131 | 102 | 1636.29 |
| open_position: pass | 307 | 296 | 206 | 1017.79 |
| near_miss: blocked_ema | 370 | 275 | 189 | 637.76 |
| bias_blocked: missing_htf | 4 | 4 | 4 | 323.87 |
| same_bar_after_close: pass | 159 | 122 | 82 | 228.34 |
| ambiguous_both_sides: ambiguous | 6 | 2 | 2 | 148.49 |
| near_miss: missing_htf | 1 | 1 | 1 | 33.42 |
| min_lot: pass | 240 | 0 | 0 | 0.0 |
| open_position: blocked_ema | 12 | 12 | 8 | -38.03 |
| same_bar_after_close: blocked_ema | 37 | 24 | 12 | -111.77 |
| daily_cap: pass | 9 | 8 | 3 | -213.56 |
| ema_blocked: blocked_ema | 1509 | 1008 | 601 | -2259.84 |


Historical simulation on Dukascopy candles with labelled contract assumptions (ASSUMPTION, not a GatesFX specification: 1:100 leverage, 100 oz per 1.0 lot, minimum 0.01 lot, tick 0.01 worth $1 per 1.0 lot. Commission is $0 because the Dukascopy candle files do not contain a fee. Spread is the file's bid and ask. Notional is allowed up to equity times this leverage. Stop size uses the configured fraction of equity.). Not a broker account and not a forecast.
