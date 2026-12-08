# Default-bot reconfiguration log (indicators on the NWE snapshot-band bot)

Backtests only; no orders sent. Protocol: Dukascopy XAUUSD bid/ask, $2,000, $7/lot round trip, tune Nov 9 2025 - Jul 9 2026
(median of 7 starts), held-out Jul 9 - Nov 8 2026 (7 starts), 4 walk-forward test folds. Pass = beats the default on tune,
held-out, >=5/7 starts and >=3/4 folds. A backtest pass is not evidence that a setting will do the same in future.

**Before picking an experiment, also check the open pull requests and `claude/bot-config-*` branches.** On Dec 8 2026,
PRs #43-#65 were not yet merged, so their entries are not in this file: Choppiness Index, Kaufman efficiency ratio,
Squeeze Momentum, Hull MA slope, Stochastic RSI, Williams %R, Vortex, Fisher Transform, Donchian position, Chandelier
Exit, QQE, WaveTrend, Mass Index, Aroon, Average Daily Range, Connors RSI, TD Sequential, candlestick patterns, linear
regression R-squared, RSI divergence, Schaff Trend Cycle (none passed), Parabolic SAR (#53), variance ratio (#63) and True
Strength Index (#65) (each had one setting pass on thin evidence). Do not repeat them. Several hundred settings have been
scored on the same year of data, so some are expected to pass by chance.

## Heikin Ashi candles as an entry gate or exit (`bot_config/heikin_ashi/`, 2026-12-08)

Heikin Ashi built from mid OHLC (average of the bid and ask bar values, an approximation for high and low) on 15m or 1h
bars. Buy side shown, sell mirrors it, using the last closed HA candle: `with` = reduce a buy while it is red; `counter` =
reduce while it is green (reverse control); `wickless` = reduce while it is red with no upper wick; `turn` = reduce while
it is red and its body is not shrinking; `run3`/`run5` = reduce after 3/5 or more red candles in a row; `half` = half
size, `skip` = no trade. `exit1`/`exit2` = close at the 15m close on the 1st/2nd red candle after a green one (longs); SL
and TP stay. Grid: 2 timeframes x 6 modes x 2 sizes, plus 4 exits = 28 settings, whole grid, repo engine only
(TradingView and Trader_MCP not used).

| Setting | Tune median | Held-out | Held-out max DD % | Starts beat | Folds beat | Folds (net $) | Trades tune/held | Pass |
|---|---|---|---|---|---|---|---|---|
| default | 1,440 | 639 | 17.51 | - | - | 533 / 478 / 421 / 183 | 288/128 | - |
| 15m with_half | 428 | 310 | 11.46 | 0/7 | 0/4 | 163 / 377 / 197 / 69 | 196/105 | no |
| 15m with_skip | 448 | -18 | 10.35 | 0/7 | 0/4 | 138 / 408 / 19 / -15 | 46/19 | no |
| 15m counter_half | 888 | 570 | 16.92 | 4/7 | 0/4 | 413 / 274 / 381 / 173 | 281/125 | no |
| 15m counter_skip | 537 | 418 | 16.84 | 0/7 | 0/4 | 339 / 79 / 264 / 131 | 273/120 | no |
| 15m wickless_half | 750 | 522 | 14.88 | 0/7 | 0/4 | 422 / 183 / 335 / 152 | 243/115 | no |
| 15m wickless_skip | 162 | 364 | 16.04 | 0/7 | 0/4 | 322 / 54 / 356 / 61 | 124/64 | no |
| 15m turn_half | 760 | 505 | 11.8 | 1/7 | 1/4 | 40 / 275 / 243 / 239 | 252/116 | no |
| 15m turn_skip | 236 | 563 | 13.12 | 2/7 | 1/4 | -96 / 368 / 385 / 211 | 146/70 | no |
| 15m run3_half | 1,394 | 330 | 15.49 | 0/7 | 1/4 | 344 / 531 / 269 / 52 | 241/107 | no |
| 15m run3_skip | 851 | 137 | 14.5 | 0/7 | 1/4 | 275 / 810 / 219 / -41 | 114/49 | no |
| 15m run5_half | 1,086 | 504 | 14.52 | 0/7 | 1/4 | 427 / 520 / 408 / 81 | 256/113 | no |
| 15m run5_skip | 929 | 361 | 12.8 | 0/7 | 1/4 | 380 / 907 / 362 / 90 | 159/75 | no |
| 60m with_half | 831 | 327 | 11.47 | 0/7 | 0/4 | 148 / 368 / 252 / 51 | 221/104 | no |
| 60m with_skip | 557 | 235 | 7.24 | 0/7 | 0/4 | -92 / 314 / 230 / 51 | 73/29 | no |
| 60m counter_half | 765 | 507 | 16.96 | 0/7 | 1/4 | 415 / 295 / 306 / 205 | 163/125 | no |
| 60m counter_skip | 509 | 410 | 18.33 | 0/7 | 1/4 | 376 / 261 / 223 / 214 | 174/107 | no |
| 60m wickless_half | 1,032 | 400 | 16.5 | 0/7 | 1/4 | 350 / 497 / 265 / 124 | 256/113 | no |
| 60m wickless_skip | 1,037 | 381 | 17.03 | 0/7 | 1/4 | 241 / 595 / 270 / 178 | 200/84 | no |
| 60m turn_half | 945 | 519 | 14.61 | 0/7 | 0/4 | 112 / 397 / 401 / 90 | 235/106 | no |
| 60m turn_skip | 1,015 | 446 | 13.18 | 0/7 | 1/4 | -112 / 698 / 374 / 110 | 135/52 | no |
| 60m run3_half | 1,068 | 382 | 15.83 | 0/7 | 0/4 | 500 / 313 / 230 / 107 | 260/114 | no |
| 60m run3_skip | 1,097 | 254 | 15.04 | 0/7 | 0/4 | 309 / 288 / 155 / 111 | 214/80 | no |
| 60m run5_half | 1,257 | 629 | 14.58 | 4/7 | 1/4 | 450 / 400 / 395 / 262 | 279/121 | no |
| 60m run5_skip | 1,146 | 651 | 14.2 | 6/7 | 1/4 | 276 / 414 / 338 / 340 | 269/104 | no |
| 15m exit1 | 1,781 | 689 | 14.37 | 1/7 | 2/4 | 520 / 530 / 462 / 109 | 299/132 | no |
| 15m exit2 | 1,722 | 426 | 15.23 | 0/7 | 1/4 | 491 / 480 / 257 / 72 | 306/135 | no |
| 60m exit1 | 1,262 | 684 | 16.25 | 6/7 | 3/4 | 568 / 494 / 382 / 364 | 291/132 | no |
| 60m exit2 | 1,164 | 637 | 13.98 | 0/7 | 1/4 | 371 / 416 / 540 / 106 | 303/136 | no |

Verdict: **FAIL, 0 of 28 pass.** The default is unchanged and nothing was added to `src/`.

- `15m exit1` beat the default on tune ($1,781 vs $1,440) and held-out ($689 vs $639), but only on 1/7 starts and 2/4
  folds.
- `60m exit1` beat it held-out ($684), on 6/7 starts and 3/4 folds, but lost on tune ($1,262).
- `60m run5_skip` beat it held-out ($651) and on 6/7 starts, but lost on tune ($1,146) and on 3 of 4 folds.
- No entry gate beat the default on tune.

Reproduce: `PYTHONPATH=src python3 reports/strategy_loop/bot_config/heikin_ashi/run_ha.py` (a few minutes on 2 cores); raw
output `ha.json`. The script checks that HA flags on truncated data match the full series (no lookahead).
