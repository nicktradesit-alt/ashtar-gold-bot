# Default-bot reconfiguration log (indicators on the NWE snapshot-band bot)

Backtests only; no orders sent. Protocol: Dukascopy XAUUSD bid/ask, $2,000, $7/lot round trip, tune Nov 9 2025 - Jul 9 2026
(median of 7 starts), held-out Jul 9 - Nov 8 2026 (7 starts), 4 walk-forward test folds. Pass = beats the default on tune,
held-out, >=5/7 starts and >=3/4 folds. A backtest pass is not evidence that a setting will do the same in future.

**Before picking an experiment, also check the open pull requests and `claude/bot-config-*` branches.** On Dec 8 2026,
PRs #43-#63 were not yet merged, so their entries are not in this file: Choppiness Index, Kaufman efficiency ratio,
Squeeze Momentum, Hull MA slope, Stochastic RSI, Williams %R, Vortex, Fisher Transform, Donchian position, Chandelier
Exit, QQE, WaveTrend, Mass Index, Aroon, Average Daily Range, Connors RSI, TD Sequential, candlestick patterns, linear
regression R-squared, RSI divergence (none passed), Parabolic SAR (#53) and variance ratio (#63) (each had one setting
pass on thin evidence). Do not repeat them. Several hundred settings have been scored on the same year of data, so some
are expected to pass by chance.

## Schaff Trend Cycle as an entry gate or exit (`bot_config/schaff/`, 2026-12-08)

STC of the mid close on 15m or 1h bars: EMA(fast) - EMA(slow), then two rounds of stochastic over `cycle` bars, each
smoothed with factor 0.5. Lengths 23/50/10 and 12/26/10. Buy side shown, sell mirrors it: `with` = reduce a buy while STC
is falling; `counter` = reduce while it is rising (reverse control); `chase` = reduce while STC >= 75; `need` = reduce
unless STC <= 25; `half` = half size, `skip` = no trade. `exit` = close at the 15m close when a newly closed bar crosses
down through 75 (longs) or up through 25 (shorts); SL and TP stay. Grid: 2 timeframes x 2 lengths x 4 modes x 2 sizes,
plus 4 exits = 36 settings, whole grid, repo engine only (TradingView and Trader_MCP not used).

| Setting | Tune median | Held-out | Held-out max DD % | Starts beat | Folds beat | Folds (net $) | Trades tune/held | Pass |
|---|---|---|---|---|---|---|---|---|
| default | 1,440 | 639 | 17.51 | - | - | 533 / 478 / 421 / 183 | 288/128 | - |
| 15m 23/50/10 with_half | 683 | 257 | 10.17 | 0/7 | 0/4 | 53 / 260 / 152 / 56 | 204/100 | no |
| 15m 23/50/10 with_skip | 294 | 15 | 4.33 | 0/7 | 0/4 | 45 / 81 / -5 / 64 | 16/6 | no |
| 15m 23/50/10 counter_half | 1,212 | 582 | 17.66 | 0/7 | 1/4 | 547 / 383 / 407 / 176 | 287/125 | no |
| 15m 23/50/10 counter_skip | 1,244 | 521 | 16.34 | 5/7 | 1/4 | 537 / 302 / 288 / 174 | 285/124 | no |
| 15m 23/50/10 chase_half | 966 | 522 | 19.29 | 0/7 | 1/4 | 577 / 412 / 408 / 138 | 275/126 | no |
| 15m 23/50/10 chase_skip | 536 | 412 | 19.61 | 0/7 | 1/4 | 536 / 330 / 307 / 105 | 214/119 | no |
| 15m 23/50/10 need_half | 895 | 462 | 17.65 | 0/7 | 0/4 | 434 / 315 / 309 / 94 | 276/122 | no |
| 15m 23/50/10 need_skip | 952 | 121 | 21.15 | 0/7 | 0/4 | 434 / 317 / 130 / 38 | 243/100 | no |
| 15m 12/26/10 with_half | 453 | 294 | 10.07 | 0/7 | 0/4 | 63 / 279 / 203 / 57 | 205/105 | no |
| 15m 12/26/10 with_skip | 214 | 30 | 5.22 | 0/7 | 0/4 | -108 / 168 / 23 / 39 | 29/12 | no |
| 15m 12/26/10 counter_half | 1,633 | 579 | 17.0 | 5/7 | 2/4 | 555 / 325 / 354 / 183 | 285/125 | no |
| 15m 12/26/10 counter_skip | 1,443 | 447 | 16.95 | 4/7 | 1/4 | 475 / 347 / 214 / 183 | 276/120 | no |
| 15m 12/26/10 chase_half | 1,075 | 508 | 19.46 | 0/7 | 1/4 | 562 / 397 / 376 / 157 | 277/124 | no |
| 15m 12/26/10 chase_skip | 1,392 | 356 | 20.36 | 0/7 | 1/4 | 553 / 393 / 252 / 82 | 271/114 | no |
| 15m 12/26/10 need_half | 883 | 503 | 18.09 | 0/7 | 0/4 | 338 / 158 / 394 / 47 | 276/123 | no |
| 15m 12/26/10 need_skip | 786 | 387 | 20.07 | 1/7 | 0/4 | 238 / 33 / 294 / 82 | 233/105 | no |
| 60m 23/50/10 with_half | 635 | 129 | 14.26 | 0/7 | 0/4 | 240 / 336 / 159 / -11 | 208/99 | no |
| 60m 23/50/10 with_skip | 328 | -21 | 10.2 | 0/7 | 0/4 | 57 / 239 / 68 / -83 | 66/29 | no |
| 60m 23/50/10 counter_half | 1,021 | 576 | 15.87 | 0/7 | 1/4 | 381 / 326 / 380 / 210 | 272/125 | no |
| 60m 23/50/10 counter_skip | 1,023 | 545 | 14.37 | 1/7 | 1/4 | 130 / 158 / 359 / 256 | 218/107 | no |
| 60m 23/50/10 chase_half | 1,065 | 615 | 16.07 | 0/7 | 1/4 | 442 / 293 / 412 / 249 | 267/126 | no |
| 60m 23/50/10 chase_skip | 867 | 706 | 13.52 | 4/7 | 1/4 | 228 / 148 / 408 / 303 | 198/110 | no |
| 60m 23/50/10 need_half | 857 | 430 | 13.78 | 0/7 | 0/4 | 290 / 330 / 363 / 100 | 251/115 | no |
| 60m 23/50/10 need_skip | 384 | 452 | 12.83 | 0/7 | 0/4 | 116 / 46 / 382 / 135 | 144/84 | no |
| 60m 12/26/10 with_half | 543 | 269 | 11.73 | 0/7 | 0/4 | 52 / 357 / 232 / 36 | 199/104 | no |
| 60m 12/26/10 with_skip | 465 | 182 | 6.62 | 0/7 | 0/4 | -87 / 339 / 171 / -6 | 60/28 | no |
| 60m 12/26/10 counter_half | 965 | 504 | 18.34 | 0/7 | 1/4 | 371 / 263 / 327 / 217 | 279/124 | no |
| 60m 12/26/10 counter_skip | 1,051 | 486 | 17.36 | 0/7 | 1/4 | 220 / 183 / 278 / 248 | 238/107 | no |
| 60m 12/26/10 chase_half | 1,569 | 485 | 15.53 | 0/7 | 1/4 | 655 / 341 / 324 / 108 | 269/125 | no |
| 60m 12/26/10 chase_skip | 1,861 | 510 | 15.87 | 0/7 | 1/4 | 718 / 335 / 365 / 150 | 215/105 | no |
| 60m 12/26/10 need_half | 1,075 | 433 | 14.92 | 0/7 | 1/4 | 311 / 315 / 242 / 194 | 253/113 | no |
| 60m 12/26/10 need_skip | 563 | 216 | 13.7 | 0/7 | 0/4 | 212 / 104 / 121 / 155 | 150/66 | no |
| 15m 23/50/10 exit | 1,071 | 537 | 16.88 | 0/7 | 1/4 | 553 / 419 / 351 / 159 | 282/128 | no |
| 15m 12/26/10 exit | 1,213 | 519 | 16.73 | 3/7 | 3/4 | 556 / 502 / 255 / 286 | 284/127 | no |
| 60m 23/50/10 exit | 798 | 615 | 17.22 | 0/7 | 1/4 | 371 / 252 / 512 / 136 | 290/131 | no |
| 60m 12/26/10 exit | 1,405 | 553 | 17.23 | 0/7 | 2/4 | 581 / 381 / 334 / 279 | 294/129 | no |

Verdict: **FAIL, 0 of 36 pass.** The default is unchanged and nothing was added to `src/`.

- Only one setting beat the default held-out: `60m 23/50/10 chase_skip` ($706 vs $639), and it lost on tune ($867 vs
  $1,440), starts (4/7) and folds (1/4).
- The best tune figure, `60m 12/26/10 chase_skip` ($1,861), was below the default held-out ($510) with 0/7 starts.
- `with` rules removed most trades or halved most of them: default-bot entries usually come while STC is moving against
  the trade, as expected for a band reversal.
- `15m 12/26/10 exit` won 3/4 folds but lost on tune, held-out and starts.

Reproduce: `PYTHONPATH=src python3 reports/strategy_loop/bot_config/schaff/run_stc.py` (about 5 minutes on 2 cores); raw
output `stc.json`. The script checks that STC on truncated data matches the full series (no lookahead).
