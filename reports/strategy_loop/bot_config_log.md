# Default-bot reconfiguration log (indicators on the NWE snapshot-band bot)

Backtests only; no orders sent. Protocol: Dukascopy XAUUSD bid/ask, $2,000, $7/lot round trip, tune Nov 9 2025 - Jul 9 2026
(median of 7 starts), held-out Jul 9 - Nov 8 2026 (7 starts), 4 walk-forward test folds. Pass = beats the default on tune,
held-out, >=5/7 starts and >=3/4 folds. A backtest pass is not evidence that a setting will do the same in future.

**Before picking an experiment, also check the open pull requests and `claude/bot-config-*` branches.** On Dec 8 2026,
PRs #43-#67 were not yet merged, so their entries are not in this file: Choppiness Index, Kaufman efficiency ratio,
Squeeze Momentum, Hull MA slope, Stochastic RSI, Williams %R, Vortex, Fisher Transform, Donchian position, Chandelier
Exit, QQE, WaveTrend, Mass Index, Aroon, Average Daily Range, Connors RSI, TD Sequential, candlestick patterns, linear
regression R-squared, RSI divergence, Schaff Trend Cycle, Heikin Ashi, Nasdaq intermarket filter (none passed), Parabolic
SAR (#53), variance ratio (#63) and True Strength Index (#65) (each had one setting pass on thin evidence). Do not repeat
them. Several hundred settings have been scored on the same year of data, so some are expected to pass by chance.

## Elder Impulse System and Elder Ray as an entry gate or exit (`bot_config/elder/`, 2026-12-08)

Mid OHLC on 15m or 1h bars; EMA13, MACD(12,26,9) histogram, Wilder ATR(14). Impulse is green when EMA13 and the histogram
both rose, red when both fell. Elder Ray: bull = high - EMA13, bear = low - EMA13. Buy side shown, sell mirrors it, using
the last closed bar: `impulse` = reduce a buy while red; `reverse` = reduce while green (reverse control); `turn` = reduce
while bear power is not rising; `stretch2` = reduce while bear power < -2 ATR; `classic` = reduce unless EMA13 rose and
bear power is below zero and rising; `half` = half size, `skip` = no trade. `exit_red` = close at the 15m close when a
newly closed bar turns red (longs); `exit_fade` = close when green has just ended; SL and TP stay. Grid: 2 timeframes x 5
modes x 2 sizes, plus 4 exits = 24 settings, whole grid, repo engine only (TradingView and Trader_MCP not used).

| Setting | Tune median | Held-out | Held-out max DD % | Starts beat | Folds beat | Folds (net $) | Trades tune/held | Pass |
|---|---|---|---|---|---|---|---|---|
| default | 1,440 | 639 | 17.51 | - | - | 533 / 478 / 421 / 183 | 288/128 | - |
| 15m impulse_half | 630 | 178 | 13.39 | 0/7 | 0/4 | 201 / 327 / 149 / 28 | 220/105 | no |
| 15m impulse_skip | 195 | 309 | 8.01 | 0/7 | 1/4 | 62 / 250 / 129 / 212 | 88/38 | no |
| 15m reverse_half | 1,513 | 656 | 17.46 | 6/7 | 2/4 | 519 / 371 / 456 / 208 | 290/127 | no |
| 15m reverse_skip | 1,487 | 541 | 17.16 | 3/7 | 1/4 | 494 / 319 / 339 / 189 | 289/125 | no |
| 15m turn_half | 1,040 | 232 | 14.61 | 0/7 | 0/4 | 279 / 359 / 186 / 69 | 256/109 | no |
| 15m turn_skip | 494 | 145 | 16.14 | 0/7 | 0/4 | 123 / 305 / 220 / 9 | 126/57 | no |
| 15m stretch2_half | 91 | 704 | 16.08 | 1/7 | 2/4 | 381 / 361 / 479 / 284 | 189/113 | no |
| 15m stretch2_skip | 949 | 845 | 12.4 | 4/7 | 3/4 | 362 / 565 / 442 / 426 | 188/84 | no |
| 15m classic_half | 318 | 105 | 10.84 | 0/7 | 0/4 | 73 / 190 / 83 / 47 | 183/93 | no |
| 15m classic_skip | 57 | -58 | 3.5 | 0/7 | 0/4 | 119 / 40 / -58 / 0 | 4/2 | no |
| 60m impulse_half | 880 | 186 | 15.64 | 0/7 | 0/4 | 447 / 359 / 170 / 92 | 103/106 | no |
| 60m impulse_skip | 39 | 8 | 14.36 | 0/7 | 0/4 | 269 / 476 / 71 / 7 | 91/47 | no |
| 60m reverse_half | 1,570 | 729 | 16.31 | 7/7 | 2/4 | 544 / 374 / 392 / 370 | 272/127 | no |
| 60m reverse_skip | 549 | 786 | 17.23 | 7/7 | 3/4 | 545 / 365 / 468 / 376 | 193/121 | no |
| 60m turn_half | 977 | 330 | 9.48 | 0/7 | 0/4 | 391 / 190 / 218 / 81 | 229/103 | no |
| 60m turn_skip | 594 | 268 | 4.99 | 0/7 | 1/4 | 187 / 72 / 120 / 229 | 81/18 | no |
| 60m stretch2_half | 1,529 | 508 | 17.53 | 0/7 | 2/4 | 478 / 481 / 315 / 207 | 161/115 | no |
| 60m stretch2_skip | 1,645 | 481 | 17.1 | 0/7 | 1/4 | 512 / 695 / 278 / 168 | 161/106 | no |
| 60m classic_half | 399 | 139 | 10.29 | 0/7 | 0/4 | 92 / 292 / 135 / 2 | 190/96 | no |
| 60m classic_skip | 82 | -95 | 5.63 | 0/7 | 0/4 | 9 / 77 / 0 / -95 | 15/2 | no |
| 15m exit_red | 1,084 | 404 | 16.05 | 0/7 | 0/4 | 266 / 477 / 312 / 36 | 296/129 | no |
| 15m exit_fade | 1,293 | 714 | 18.2 | 1/7 | 1/4 | 323 / 441 / 538 / 142 | 288/128 | no |
| 60m exit_red | 1,198 | 666 | 17.81 | 2/7 | 2/4 | 549 / 364 / 468 / 127 | 297/132 | no |
| 60m exit_fade | 1,397 | 678 | 17.63 | 7/7 | 2/4 | 555 / 452 / 402 / 306 | 289/128 | no |

Verdict: **FAIL, 0 of 24 pass.** The default is unchanged and nothing was added to `src/`.

- Elder's own rules (no buying on a red impulse bar, the Elder Ray entry rule, bear power turning) were below the default
  on tune and held-out in every setting. The default bot fades stretched moves, so these gates remove its own entries.
- The closest were the reverse controls at half size: `15m reverse_half` (tune $1,513, held-out $656, 6/7 starts) and
  `60m reverse_half` (tune $1,570, held-out $729, 7/7 starts) beat the default on tune, held-out and starts but only 2 of
  4 folds. They are the opposite of the indicator's intended use, and a near miss is not a pass.
- `60m reverse_skip` beat held-out, 7/7 starts and 3/4 folds, but its tune median was far below the default ($549 against
  $1,440).

Reproduce: `PYTHONPATH=src python3 reports/strategy_loop/bot_config/elder/run_elder.py` (raw numbers in `elder.json`).
