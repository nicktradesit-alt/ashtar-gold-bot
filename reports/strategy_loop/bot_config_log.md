# Default-bot reconfiguration log (indicators on the NWE snapshot-band bot)

Backtests only; no orders sent. Protocol: Dukascopy XAUUSD bid/ask, $2,000, $7/lot round trip, tune Nov 9 2025 - Jul 9 2026
(median of 7 starts), held-out Jul 9 - Nov 8 2026 (7 starts), 4 walk-forward test folds. Pass = beats the default on tune,
held-out, >=5/7 starts and >=3/4 folds. A backtest pass is not evidence that a setting will do the same in future.

**Before picking an experiment, also check the open pull requests and `claude/bot-config-*` branches.** On Dec 8 2026,
PRs #43-#70 were not yet merged, so their entries are not in this file: Choppiness Index, Kaufman efficiency ratio,
Squeeze Momentum, Hull MA slope, Stochastic RSI, Williams %R, Vortex, Fisher Transform, Donchian position, Chandelier
Exit, QQE, WaveTrend, Mass Index, Aroon, Average Daily Range, Connors RSI, TD Sequential, candlestick patterns, linear
regression R-squared, RSI divergence, Schaff Trend Cycle, Heikin Ashi, Nasdaq intermarket filter, Elder Impulse /
Elder Ray, Williams Alligator / Awesome Oscillator (none passed), Parabolic SAR (#53), variance ratio (#63), True
Strength Index (#65) and UT Bot / Range Filter (#70) (each had one or two settings pass on thin evidence). Do not repeat
them. Several hundred settings have been scored on the same year of data, so some are expected to pass by chance.

## Kaufman Adaptive MA and McGinley Dynamic as an entry gate or exit (`bot_config/kama_mcginley/`, 2026-12-08)

Mid OHLC on 15m or 1h bars. KAMA(10, 2, 30) and McGinley Dynamic(14), fixed lengths; distance = (close - line) / ATR(14).
Buy side shown, sell mirrors it, using the last closed bar: `against` = reduce a buy while the line is falling; `with` =
reduce while it is rising (reverse control); `near` = reduce unless close is at least 1 ATR below the line; `far` =
reduce while close is more than 3 ATR below it; `half` = half size, `skip` = no trade; `exit` = close at the 15m close
when close has just crossed back above the line (SL and TP stay). Grid: 2 timeframes x 2 lines x (4 modes x 2 sizes + 1
exit) = 36, whole grid, repo engine only (TradingView and Trader_MCP not used). Net figures are dollars.

| Setting | Tune median | Held-out | Held-out max DD % | Starts beat | Folds beat | Folds (net $) | Trades tune/held | Pass |
|---|---|---|---|---|---|---|---|---|
| default | 1,440 | 639 | 17.51 | - | - | 533 / 478 / 421 / 183 | 288/128 | - |
| 15m kama against_half | 237 | 90 | 11.67 | 0/7 | 0/4 | -25 / 274 / 66 / 35 | 182/94 | no |
| 15m kama against_skip | 43 | -129 | 7.41 | 0/7 | 0/4 | -103 / 174 / -96 / -1 | 20/7 | no |
| 15m kama with_half | 1,613 | 639 | 17.55 | 5/7 | 3/4 | 542 / 290 / 470 / 189 | 290/127 | no |
| 15m kama with_skip | 1,382 | 522 | 17.33 | 3/7 | 0/4 | 463 / 92 / 339 / 179 | 283/125 | no |
| 15m kama near_half | 1,306 | 434 | 17.5 | 0/7 | 0/4 | 510 / -61 / 358 / 74 | 281/121 | no |
| 15m kama near_skip | 970 | 354 | 17.16 | 0/7 | 0/4 | 225 / -100 / 187 / 69 | 237/105 | no |
| 15m kama far_half | 1,352 | 687 | 16.8 | 7/7 | 2/4 | 514 / 420 / 428 / 243 | 282/127 | no |
| 15m kama far_skip | 1,289 | 573 | 17.68 | 3/7 | 0/4 | 521 / 377 / 411 / 153 | 276/124 | no |
| 15m kama exit | 1,338 | 528 | 16.95 | 0/7 | 1/4 | 343 / 551 / 363 / 117 | 291/127 | no |
| 15m mcg against_half | 13 | 207 | 12.11 | 0/7 | 0/4 | 29 / 320 / 140 / 76 | 120/99 | no |
| 15m mcg against_skip | 35 | 16 | 3.78 | 0/7 | 0/4 | 3 / 290 / 6 / 59 | 33/11 | no |
| 15m mcg with_half | 1,628 | 571 | 17.45 | 0/7 | 2/4 | 568 / 284 / 408 / 185 | 285/126 | no |
| 15m mcg with_skip | 1,513 | 390 | 17.49 | 0/7 | 0/4 | 373 / 266 / 191 / 177 | 277/120 | no |
| 15m mcg near_half | 1,386 | 420 | 16.39 | 0/7 | 0/4 | 424 / 56 / 335 / 46 | 284/126 | no |
| 15m mcg near_skip | 1,640 | 166 | 14.45 | 0/7 | 0/4 | 188 / -24 / 114 / 124 | 242/105 | no |
| 15m mcg far_half | 1,266 | 556 | 14.9 | 0/7 | 1/4 | 513 / 416 / 348 / 185 | 274/118 | no |
| 15m mcg far_skip | 1,410 | 404 | 16.1 | 0/7 | 1/4 | 609 / 407 / 277 / 158 | 253/100 | no |
| 15m mcg exit | 1,152 | 732 | 15.13 | 6/7 | 2/4 | 374 / 487 / 412 / 308 | 288/130 | no |
| 60m kama against_half | 385 | 197 | 12.19 | 0/7 | 0/4 | -59 / 380 / 136 / 96 | 205/103 | no |
| 60m kama against_skip | -22 | 172 | 7.06 | 0/7 | 0/4 | -184 / 356 / 66 / 159 | 90/37 | no |
| 60m kama with_half | 1,375 | 530 | 17.38 | 1/7 | 1/4 | 574 / 220 / 403 / 99 | 274/123 | no |
| 60m kama with_skip | 1,605 | 578 | 18.47 | 1/7 | 1/4 | 417 / 176 / 519 / 131 | 193/102 | no |
| 60m kama near_half | 311 | 559 | 13.24 | 0/7 | 1/4 | 64 / 48 / 434 / 86 | 233/117 | no |
| 60m kama near_skip | -167 | 351 | 13.75 | 0/7 | 1/4 | 24 / -127 / 452 / -79 | 79/61 | no |
| 60m kama far_half | 1,440 | 619 | 17.44 | 4/7 | 0/4 | 533 / 478 / 414 / 183 | 288/122 | no |
| 60m kama far_skip | 1,440 | 609 | 17.5 | 4/7 | 0/4 | 533 / 478 / 404 / 183 | 288/121 | no |
| 60m kama exit | 1,490 | 581 | 19.02 | 0/7 | 1/4 | 559 / 475 / 421 / 132 | 291/127 | no |
| 60m mcg against_half | -110 | 183 | 15.37 | 0/7 | 0/4 | 218 / 449 / 196 / -6 | 114/101 | no |
| 60m mcg against_skip | -63 | 18 | 13.82 | 0/7 | 1/4 | 52 / 519 / 111 / -53 | 98/50 | no |
| 60m mcg with_half | 999 | 618 | 13.81 | 1/7 | 1/4 | 359 / 143 / 401 / 191 | 261/123 | no |
| 60m mcg with_skip | 663 | 579 | 13.87 | 0/7 | 1/4 | 37 / 40 / 398 / 194 | 151/88 | no |
| 60m mcg near_half | 331 | 583 | 10.15 | 1/7 | 0/4 | 83 / 127 / 370 / 153 | 225/119 | no |
| 60m mcg near_skip | 9 | 354 | 9.67 | 0/7 | 0/4 | -18 / -120 / 314 / 67 | 64/51 | no |
| 60m mcg far_half | 1,417 | 576 | 17.63 | 4/7 | 0/4 | 533 / 468 / 392 / 183 | 287/119 | no |
| 60m mcg far_skip | 1,417 | 575 | 17.39 | 3/7 | 0/4 | 533 / 468 / 382 / 183 | 287/118 | no |
| 60m mcg exit | 1,492 | 526 | 18.54 | 0/7 | 1/4 | 533 / 433 / 439 / 89 | 294/127 | no |

Verdict: **FAIL, 0 of 36 pass.** The default is unchanged and nothing was added to `src/`.

- Closest was `15m kama with_half`: tune $1,612.58 (default $1,440.18), 5/7 starts, 3/4 folds, but held-out $638.53
  against $639.32, $0.79 short. It is a miss. It is also the reverse-control mode, and it changed held-out results by
  very little on the first start date.
- `15m mcg exit` (held-out $732, 6/7 starts) and `15m kama far_half` (held-out $687, 7/7 starts) both made less than
  the default on tune and beat it in only 2 of 4 folds.
- Reducing entries against the line's slope (`against`) was far below the default on tune and held-out in all 8
  settings.

Reproduce: `PYTHONPATH=src python3 reports/strategy_loop/bot_config/kama_mcginley/run_kama.py` (about 6 minutes on 2
cores; raw numbers in `kama_mcginley.json`). The script checks that indicator values do not change when later bars are
removed.
