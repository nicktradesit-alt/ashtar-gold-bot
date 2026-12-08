# Default-bot reconfiguration log (indicators on the NWE snapshot-band bot)

Backtests only; no orders sent. Protocol: Dukascopy XAUUSD bid/ask, $2,000, $7/lot round trip, tune Nov 9 2025 - Jul 9 2026
(median of 7 starts), held-out Jul 9 - Nov 8 2026 (7 starts), 4 walk-forward test folds. Pass = beats the default on tune,
held-out, >=5/7 starts and >=3/4 folds. A backtest pass is not evidence that a setting will do the same in future.

**Before picking an experiment, also check the open pull requests and `claude/bot-config-*` branches.** On Dec 8 2026,
PRs #43-#64 were not yet merged, so their entries are not in this file: Choppiness Index, Kaufman efficiency ratio,
Squeeze Momentum, Hull MA slope, Stochastic RSI, Williams %R, Vortex, Fisher Transform, Donchian position, Chandelier
Exit, QQE, WaveTrend, Mass Index, Aroon, Average Daily Range, Connors RSI, TD Sequential, candlestick patterns, linear
regression R-squared, RSI divergence, Schaff Trend Cycle (none passed), Parabolic SAR (#53) and variance ratio (#63)
(each had one setting pass on thin evidence). Do not repeat them. Several hundred settings have been scored on the same
year of data, so some are expected to pass by chance.

## True Strength Index as an entry gate or exit (`bot_config/tsi/`, 2026-12-08)

TSI of the mid close on 15m or 1h bars: 100 x EMA(EMA(change, long), short) / EMA(EMA(|change|, long), short); signal =
EMA(TSI, signal). Lengths long/short/signal 25/13/13 and 13/7/7. Buy side shown, sell mirrors it: `with` = reduce a buy
while TSI is below its signal; `counter` = reduce while above (reverse control); `chase` = reduce while TSI >= 25;
`need` = reduce unless TSI <= -25; `half` = half size, `skip` = no trade. `exit` = close at the 15m close when a newly
closed bar crosses below its signal (longs) or above (shorts); SL and TP stay. Grid: 2 timeframes x 2 lengths x 4 modes
x 2 sizes, plus 4 exits = 36 settings, whole grid, repo engine only (TradingView and Trader_MCP not used).

| Setting | Tune median | Held-out | Held-out max DD % | Starts beat | Folds beat | Folds (net $) | Trades tune/held | Pass |
|---|---|---|---|---|---|---|---|---|
| default | 1,440 | 639 | 17.51 | - | - | 533 / 478 / 421 / 183 | 288/128 | - |
| 15m 25/13/13 with_half | 447 | 374 | 8.33 | 0/7 | 1/4 | 35 / 231 / 182 / 191 | 204/102 | no |
| 15m 25/13/13 with_skip | 287 | 245 | 5.46 | 0/7 | 0/4 | -27 / 221 / 65 / 170 | 32/15 | no |
| 15m 25/13/13 counter_half | 1,068 | 508 | 17.11 | 0/7 | 1/4 | 565 / 362 / 378 / 96 | 171/125 | no |
| 15m 25/13/13 counter_skip | 779 | 436 | 17.63 | 0/7 | 1/4 | 513 / 357 / 232 / 189 | 157/118 | no |
| 15m 25/13/13 chase_half | 1,333 | 652 | 15.97 | 3/7 | 2/4 | 560 / 368 / 398 / 208 | 284/128 | no |
| 15m 25/13/13 chase_skip | 1,306 | 621 | 16.35 | 3/7 | 2/4 | 560 / 344 / 387 / 294 | 276/127 | no |
| 15m 25/13/13 need_half | 351 | 257 | 12.96 | 0/7 | 0/4 | 126 / 210 / 199 / 57 | 216/111 | no |
| 15m 25/13/13 need_skip | 34 | 23 | 11.37 | 0/7 | 0/4 | -15 / 55 / 128 / -56 | 48/41 | no |
| 15m 13/7/7 with_half | 463 | 273 | 11.51 | 0/7 | 0/4 | 65 / 279 / 200 / 40 | 202/107 | no |
| 15m 13/7/7 with_skip | 185 | 33 | 6.07 | 0/7 | 0/4 | 73 / 262 / 28 / 56 | 30/17 | no |
| 15m 13/7/7 counter_half | 1,520 | 535 | 16.44 | 3/7 | 0/4 | 524 / 354 / 328 / 156 | 289/123 | no |
| 15m 13/7/7 counter_skip | 1,531 | 475 | 15.91 | 5/7 | 1/4 | 491 / 274 / 210 / 205 | 280/117 | no |
| 15m 13/7/7 chase_half | 1,487 | 643 | 17.53 | 5/7 | 3/4 | 580 / 467 / 443 / 208 | 287/128 | PASS |
| 15m 13/7/7 chase_skip | 1,667 | 543 | 17.15 | 4/7 | 2/4 | 589 / 478 / 342 / 189 | 288/127 | no |
| 15m 13/7/7 need_half | 799 | 393 | 13.85 | 0/7 | 0/4 | 350 / 167 / 249 / 23 | 279/121 | no |
| 15m 13/7/7 need_skip | 975 | 273 | 10.93 | 0/7 | 1/4 | 276 / -51 / 32 / 298 | 179/90 | no |
| 60m 25/13/13 with_half | 354 | 181 | 14.22 | 0/7 | 0/4 | -18 / 304 / 187 / 20 | 210/102 | no |
| 60m 25/13/13 with_skip | 152 | 22 | 13.21 | 0/7 | 0/4 | -125 / 288 / 147 / -43 | 95/30 | no |
| 60m 25/13/13 counter_half | 1,386 | 512 | 16.28 | 0/7 | 1/4 | 573 / 279 / 352 / 144 | 273/123 | no |
| 60m 25/13/13 counter_skip | 1,070 | 495 | 14.51 | 0/7 | 1/4 | 224 / 124 / 329 / 201 | 193/107 | no |
| 60m 25/13/13 chase_half | 1,056 | 633 | 13.03 | 3/7 | 1/4 | 387 / 335 / 383 / 206 | 263/125 | no |
| 60m 25/13/13 chase_skip | 480 | 747 | 13.02 | 7/7 | 1/4 | 131 / 142 / 387 / 361 | 206/105 | no |
| 60m 25/13/13 need_half | 316 | 268 | 9.66 | 0/7 | 0/4 | 56 / 180 / 158 / 47 | 189/99 | no |
| 60m 25/13/13 need_skip | 0 | 22 | 0.0 | 0/7 | 0/4 | 0 / 0 / 22 / 0 | 0/1 | no |
| 60m 13/7/7 with_half | 384 | 364 | 11.03 | 0/7 | 0/4 | -29 / 359 / 234 / 101 | 195/104 | no |
| 60m 13/7/7 with_skip | 286 | 189 | 7.38 | 0/7 | 0/4 | -201 / 348 / 135 / 74 | 63/24 | no |
| 60m 13/7/7 counter_half | 1,166 | 429 | 18.06 | 0/7 | 0/4 | 481 / 283 / 306 / 112 | 280/126 | no |
| 60m 13/7/7 counter_skip | 1,248 | 435 | 17.66 | 0/7 | 0/4 | 405 / 173 / 298 / 150 | 238/111 | no |
| 60m 13/7/7 chase_half | 1,081 | 582 | 16.05 | 0/7 | 0/4 | 415 / 326 / 417 / 138 | 273/122 | no |
| 60m 13/7/7 chase_skip | 972 | 627 | 14.99 | 2/7 | 2/4 | 145 / 272 / 445 / 211 | 219/105 | no |
| 60m 13/7/7 need_half | 321 | 461 | 8.55 | 0/7 | 0/4 | 95 / 130 / 271 / 121 | 201/110 | no |
| 60m 13/7/7 need_skip | 61 | 273 | 5.62 | 0/7 | 1/4 | 70 / 7 / 79 / 226 | 31/25 | no |
| 15m 25/13/13 exit | 997 | 673 | 17.66 | 7/7 | 2/4 | 542 / 438 / 421 / 212 | 178/128 | no |
| 15m 13/7/7 exit | 1,698 | 449 | 19.01 | 0/7 | 2/4 | 547 / 502 / 345 / 115 | 295/126 | no |
| 60m 25/13/13 exit | 963 | 530 | 17.44 | 0/7 | 2/4 | 542 / 175 / 484 / 50 | 291/128 | no |
| 60m 13/7/7 exit | 1,295 | 648 | 16.24 | 4/7 | 2/4 | 571 / 349 / 373 / 292 | 299/132 | no |

Verdict: **1 of 36 passes, by a very small margin: `15m 13/7/7 chase_half`. Treat it as unproven.**

- Against the default: tune median $1,487 vs $1,440 (+$47), held-out $643 vs $639 (**+$4**), 5/7 starts, 3/4 folds.
  Held-out trade count is the same (128) and max drawdown is about the same (17.53% vs 17.51%).
- Full year (not part of the pass rule): $3,222 with the setting (`verify_option.py`).

Robustness checks (`robust_tsi.py`, raw `robust.json`; run after the grid, not used to pick another setting):

| Check | Result |
|---|---|
| 20 neighbours (lengths 11/6, 13/7, 15/8, 18/9 x level 20, 22.5, 25, 27.5, 30) | 5 pass (4 of them at 13/7); 11 beat the default on both tune and held-out; held-out differences range from -$2 to +$30 |
| Cost $0 / $14 / $30 per lot round trip | all three fail (4/7, 4/7, 3/7 starts) |
| Flag read 1 or 2 bars late | both fail (2 bars late: held-out $581 vs $639) |
| 40 time-shifted copies of the same flags | 0 pass; 5 match or beat it on tune, 8 on held-out, 2 on both |

The shifted-flag check is mildly in its favour; the cost, delay and neighbour checks are not. A $4 held-out gain is
noise-sized. Recommendation: do not turn it on.

Because the written protocol was met, it is available as an opt-in backtest setting,
`run_bidask_backtest(..., tsi_stretch_half=(13, 7, 25.0))`, default `None` (off). It is not wired into live trading and
the engine default was **not** switched; any change to that needs the owner's review. `verify_option.py` checks that the
option gives the same trades as the research gate on all protocol runs and the full year.

Reproduce: `PYTHONPATH=src python3 reports/strategy_loop/bot_config/tsi/run_tsi.py` (about 4 minutes on 2 cores); raw
output `tsi.json`. The script checks that TSI on truncated data matches the full series (no lookahead).
