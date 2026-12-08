# Default-bot reconfiguration log (indicators on the NWE snapshot-band bot)

Backtests only; no orders sent. Protocol: Dukascopy XAUUSD bid/ask, $2,000, $7/lot round trip, tune Nov 9 2025 - Jul 9 2026
(median of 7 starts), held-out Jul 9 - Nov 8 2026 (7 starts), 4 walk-forward test folds. Pass = beats the default on tune,
held-out, >=5/7 starts and >=3/4 folds. A backtest pass is not evidence that a setting will do the same in future.

**Before picking an experiment, also check the open pull requests and `claude/bot-config-*` branches.** On Dec 8 2026,
PRs #43-#68 were not yet merged, so their entries are not in this file: Choppiness Index, Kaufman efficiency ratio,
Squeeze Momentum, Hull MA slope, Stochastic RSI, Williams %R, Vortex, Fisher Transform, Donchian position, Chandelier
Exit, QQE, WaveTrend, Mass Index, Aroon, Average Daily Range, Connors RSI, TD Sequential, candlestick patterns, linear
regression R-squared, RSI divergence, Schaff Trend Cycle, Heikin Ashi, Nasdaq intermarket filter, Elder Impulse /
Elder Ray (none passed), Parabolic
SAR (#53), variance ratio (#63) and True Strength Index (#65) (each had one setting pass on thin evidence). Do not repeat
them. Several hundred settings have been scored on the same year of data, so some are expected to pass by chance.

## Williams Alligator and Awesome Oscillator as an entry gate or exit (`bot_config/alligator/`, 2026-12-08)

Mid OHLC on 15m or 1h bars, median price hl2. Alligator: jaw = SMMA13 shifted 8, teeth = SMMA8 shifted 5, lips = SMMA5
shifted 3. AO = SMA5 - SMA34. Buy side shown, sell mirrors it, using the last closed bar: `against` = reduce a buy while
the mouth is open downward (lips < teeth < jaw); `with` = reduce while open upward (reverse control); `sleeping` = reduce
while the lines are not in order; `awake` = reduce while they are (control); `aofall` = reduce a buy while AO is not
rising; `aorise` = reduce while it is (reverse control); `half` = half size, `skip` = no trade. `exit_cross` = close at
the 15m close when lips newly cross below teeth (longs); `exit_ao` = close when AO has just fallen two bars in a row;
SL and TP stay. Grid: 2 timeframes x 6 modes x 2 sizes, plus 4 exits = 28 settings, whole grid, repo engine only
(TradingView and Trader_MCP not used). Net figures are dollars.

| Setting | Tune median | Held-out | Held-out max DD % | Starts beat | Folds beat | Folds (net $) | Trades tune/held | Pass |
|---|---|---|---|---|---|---|---|---|
| default | 1,440 | 639 | 17.51 | - | - | 533 / 478 / 421 / 183 | 288/128 | - |
| 15m against_half | 941 | 588 | 11.54 | 4/7 | 1/4 | 84 / 448 / 291 / 245 | 252/113 | no |
| 15m against_skip | 313 | 570 | 12.13 | 1/7 | 1/4 | -161 / 383 / 158 / 432 | 174/75 | no |
| 15m with_half | 1,385 | 650 | 16.42 | 1/7 | 2/4 | 580 / 209 / 420 / 296 | 279/125 | no |
| 15m with_skip | 889 | 618 | 14.78 | 0/7 | 2/4 | 533 / 7 / 293 / 359 | 174/101 | no |
| 15m sleeping_half | 657 | 270 | 19.17 | 0/7 | 0/4 | 425 / 383 / 258 / 44 | 259/123 | no |
| 15m sleeping_skip | 949 | 37 | 17.01 | 0/7 | 0/4 | 363 / 353 / 79 / 22 | 224/106 | no |
| 15m awake_half | 832 | 634 | 8.77 | 3/7 | 1/4 | 146 / 249 / 243 / 303 | 234/111 | no |
| 15m awake_skip | 357 | 583 | 5.64 | 2/7 | 1/4 | -4 / 133 / -15 / 657 | 99/48 | no |
| 15m aofall_half | 525 | 287 | 10.74 | 0/7 | 0/4 | 114 / 298 / 148 / 143 | 204/102 | no |
| 15m aofall_skip | 240 | 48 | 5.45 | 0/7 | 0/4 | -15 / 278 / -6 / 130 | 49/21 | no |
| 15m aorise_half | 1,535 | 566 | 17.71 | 0/7 | 1/4 | 577 / 340 / 418 / 112 | 289/125 | no |
| 15m aorise_skip | 1,592 | 505 | 17.22 | 3/7 | 1/4 | 536 / 148 / 276 / 143 | 260/120 | no |
| 60m against_half | 1,342 | 406 | 18.07 | 0/7 | 0/4 | 433 / 394 / 310 / 101 | 278/123 | no |
| 60m against_skip | 1,146 | 333 | 16.9 | 0/7 | 0/4 | 354 / 354 / 287 / 83 | 256/107 | no |
| 60m with_half | 436 | 658 | 12.39 | 2/7 | 1/4 | 149 / 353 / 458 / 176 | 216/118 | no |
| 60m with_skip | 584 | 576 | 6.72 | 0/7 | 1/4 | -16 / 323 / 402 / 215 | 83/51 | no |
| 60m sleeping_half | 1,201 | 289 | 20.14 | 0/7 | 0/4 | 315 / 393 / 179 / 89 | 274/115 | no |
| 60m sleeping_skip | 1,176 | 252 | 16.84 | 0/7 | 0/4 | 251 / 334 / 114 / 118 | 245/94 | no |
| 60m awake_half | 378 | 491 | 11.72 | 0/7 | 0/4 | 149 / 281 / 378 / 77 | 203/113 | no |
| 60m awake_skip | 321 | 301 | 6.86 | 0/7 | 0/4 | 33 / 202 / 290 / 76 | 48/34 | no |
| 60m aofall_half | 415 | 404 | 10.71 | 0/7 | 0/4 | -15 / 356 / 261 / 103 | 205/107 | no |
| 60m aofall_skip | 349 | 340 | 7.45 | 0/7 | 0/4 | -150 / 325 / 233 / 140 | 77/33 | no |
| 60m aorise_half | 1,008 | 404 | 18.27 | 0/7 | 0/4 | 454 / 301 / 268 / 95 | 276/121 | no |
| 60m aorise_skip | 859 | 301 | 17.5 | 0/7 | 0/4 | 404 / 233 / 226 / 7 | 226/98 | no |
| 15m exit_cross | 1,233 | 514 | 13.26 | 2/7 | 2/4 | 537 / 373 / 217 / 267 | 299/136 | no |
| 15m exit_ao | 1,610 | 379 | 16.34 | 0/7 | 1/4 | 604 / 404 / 208 / 56 | 301/131 | no |
| 60m exit_cross | 1,334 | 487 | 20.52 | 0/7 | 2/4 | 517 / 614 / 467 / 94 | 282/126 | no |
| 60m exit_ao | 1,530 | 714 | 14.62 | 6/7 | 2/4 | 564 / 355 / 369 / 267 | 289/136 | no |

Verdict: **FAIL, 0 of 28 pass.** The default is unchanged and nothing was added to `src/`.

- Closest was `60m exit_ao` (tune $1,530, held-out $714, 6/7 starts) but it beat the default in only 2 of 4 folds. A near
  miss is not a pass.
- The trend-following uses (`against`, `sleeping`, `aofall`) were below the default on tune and held-out in every setting.
- Some gates lowered held-out drawdown (for example `15m awake_skip`, 5.64% against 17.51%), but they also traded far
  less and made much less on tune.

Reproduce: `PYTHONPATH=src python3 reports/strategy_loop/bot_config/alligator/run_alligator.py` (raw numbers in
`alligator.json`).
