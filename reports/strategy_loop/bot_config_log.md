# Default-bot reconfiguration log (indicators on the NWE snapshot-band bot)

Backtests only; no orders sent. Protocol: Dukascopy XAUUSD bid/ask, $2,000, $7/lot round trip, tune Nov 9 2025 - Jul 9 2026
(median of 7 starts), held-out Jul 9 - Nov 8 2026 (7 starts), 4 walk-forward test folds. Pass = beats the default on tune,
held-out, >=5/7 starts and >=3/4 folds. A backtest pass is not evidence that a setting will do the same in future.

**Before picking an experiment, also check the open pull requests.** On Dec 7 2026, PRs #43-#53 were not yet merged, so
their entries are not in this file: Choppiness Index, Kaufman efficiency ratio, Squeeze Momentum, Hull MA slope,
Stochastic RSI, Williams %R, Vortex, Fisher Transform, Donchian position, Chandelier Exit, QQE (none passed) and
Parabolic SAR (#53: 1 of 20 settings passed on very thin evidence). Do not repeat them. Several hundred settings have
been scored on the same year of data, so some are expected to pass by chance.

## WaveTrend Oscillator as a gate or exit (`bot_config/wavetrend/`, 2026-12-07)

LazyBear's WaveTrend (`ap` = hlc3, `wt1` = EMA of the channel index, `wt2` = 4-bar SMA of `wt1`) on 15m or 1h mid bars,
closed bars only. Settings (channel/average): 10/21 (the script default) and 9/12. Overbought / oversold level 53.
`stretch_half` / `stretch_skip` = half size / skip unless `wt1` is stretched against the trade (buy: `wt1` <= -53).
`turn_half` / `turn_skip` = half size / skip unless `wt1` has turned the trade's way (buy: `wt1` > `wt2`).
`exit` = close at the 15m close on an opposite cross in the extreme zone (SL and TP stay). 20 settings, whole grid, repo
engine only (TradingView and Trader_MCP not used).

| Setting | Tune median | Held-out | Held-out max DD % | Starts beat | Folds beat | Folds (net $) | Trades tune/held | Pass |
|---|---|---|---|---|---|---|---|---|
| default | 1,440 | 639 | 17.51 | - | - | 533 / 478 / 421 / 183 | 288/128 | - |
| 10/21 15m stretch_half | 686 | 311 | 13.13 | 0/7 | 0/4 | 226 / 216 / 245 / 69 | 229/111 | no |
| 10/21 15m stretch_skip | 538 | 114 | 13.69 | 0/7 | 0/4 | 230 / 73 / 207 / -108 | 62/43 | no |
| 10/21 15m turn_half | 407 | 184 | 11.09 | 0/7 | 0/4 | 74 / 300 / 148 / 46 | 202/103 | no |
| 10/21 15m turn_skip | 83 | -55 | 9.98 | 0/7 | 0/4 | -46 / 272 / -1 / -19 | 42/18 | no |
| 10/21 15m exit | 1,440 | 639 | 17.51 | 0/7 | 0/4 | 533 / 478 / 421 / 183 | 288/128 | no |
| 10/21 60m stretch_half | 316 | 268 | 10.17 | 0/7 | 0/4 | 56 / 180 / 172 / 47 | 189/100 | no |
| 10/21 60m stretch_skip | 0 | -20 | 4.06 | 0/7 | 0/4 | 0 / 0 / -51 / 63 | 0/6 | no |
| 10/21 60m turn_half | 381 | 365 | 9.68 | 0/7 | 0/4 | -43 / 351 / 254 / 59 | 202/105 | no |
| 10/21 60m turn_skip | 326 | 248 | 5.26 | 0/7 | 0/4 | -228 / 341 / 205 / 37 | 63/26 | no |
| 10/21 60m exit | 1,371 | 639 | 17.51 | 0/7 | 1/4 | 545 / 471 / 421 / 183 | 289/128 | no |
| 9/12 15m stretch_half | 824 | 379 | 14.68 | 0/7 | 0/4 | 159 / 63 / 303 / -3 | 259/117 | no |
| 9/12 15m stretch_skip | 997 | 113 | 13.77 | 0/7 | 0/4 | 252 / -53 / 88 / 86 | 139/65 | no |
| 9/12 15m turn_half | 435 | 317 | 11.39 | 0/7 | 0/4 | 98 / 307 / 244 / 44 | 213/111 | no |
| 9/12 15m turn_skip | -148 | 144 | 8.35 | 0/7 | 0/4 | -62 / 138 / 156 / 60 | 54/27 | no |
| 9/12 15m exit | 1,451 | 639 | 17.51 | 0/7 | 0/4 | 533 / 478 / 421 / 183 | 290/128 | no |
| 9/12 60m stretch_half | 403 | 280 | 12.75 | 0/7 | 0/4 | 127 / 263 / 260 / -21 | 200/102 | no |
| 9/12 60m stretch_skip | 300 | 110 | 6.49 | 0/7 | 0/4 | 44 / 211 / 157 / 23 | 21/18 | no |
| 9/12 60m turn_half | 499 | 403 | 7.82 | 0/7 | 0/4 | 146 / 348 / 270 / 83 | 208/107 | no |
| 9/12 60m turn_skip | 420 | 353 | 5.29 | 0/7 | 0/4 | -61 / 396 / 221 / 103 | 61/26 | no |
| 9/12 60m exit | 1,535 | 639 | 17.51 | 0/7 | 1/4 | 556 / 471 / 421 / 183 | 288/128 | no |

Verdict: **FAIL, 0 of 20 pass.** The default is unchanged and nothing was added to `src/`.

- All 16 gates are below the default on held-out. Those that beat it on drawdown do so while giving up most of the net.
- The extreme-zone exit almost never closes a trade before the SL or TP does: over the full year it closed 0 to 3 trades
  (10/21 15m: 0, 9/12 15m: 1, 10/21 1h: 2, 9/12 1h: 3), and the held-out net is identical to the default in all four.
  `9/12 60m exit` is above the default on tune (1,535 vs 1,440) but ties held-out, so it fails; 3 trades say nothing.
- `stretch_skip` on 1h leaves very few trades (5 to 28 of the default's 419 full-year entries pass the gate).

Reproduce: `PYTHONPATH=src python3 reports/strategy_loop/bot_config/wavetrend/run_wt.py`; raw output `wavetrend.json`.
