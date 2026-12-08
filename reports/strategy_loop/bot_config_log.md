# Default-bot reconfiguration log (indicators on the NWE snapshot-band bot)

Backtests only; no orders sent. Protocol: Dukascopy XAUUSD bid/ask, $2,000, $7/lot round trip, tune Nov 9 2025 - Jul 9 2026
(median of 7 starts), held-out Jul 9 - Nov 8 2026 (7 starts), 4 walk-forward test folds. Pass = beats the default on tune,
held-out, >=5/7 starts and >=3/4 folds. A backtest pass is not evidence that a setting will do the same in future.

**Before picking an experiment, also check the open pull requests and `claude/bot-config-*` branches.** On Dec 8 2026,
PRs #43-#69 were not yet merged, so their entries are not in this file: Choppiness Index, Kaufman efficiency ratio,
Squeeze Momentum, Hull MA slope, Stochastic RSI, Williams %R, Vortex, Fisher Transform, Donchian position, Chandelier
Exit, QQE, WaveTrend, Mass Index, Aroon, Average Daily Range, Connors RSI, TD Sequential, candlestick patterns, linear
regression R-squared, RSI divergence, Schaff Trend Cycle, Heikin Ashi, Nasdaq intermarket filter, Elder Impulse /
Elder Ray, Williams Alligator / Awesome Oscillator (none passed), Parabolic SAR (#53), variance ratio (#63) and True
Strength Index (#65) (each had one setting pass on thin evidence). Do not repeat them. Several hundred settings have been
scored on the same year of data, so some are expected to pass by chance.

## UT Bot Alerts and Range Filter as an entry gate or exit (`bot_config/utbot_rangefilter/`, 2026-12-08)

Mid OHLC on 15m or 1h bars. UT Bot: ATR(n) trailing stop on close, distance key x ATR; "ut 10/2" is n=10, key=2. Range
Filter (DonovanWall): range = mult x EMA(EMA(|close change|, n), 2n-1); "rf 50/2" is n=50, mult=2. Buy side shown, sell
mirrors it, using the last closed bar: `against` = reduce a buy while the indicator points down; `with` = reduce while it
points up; `half` = half size, `skip` = no trade; `exit` = close at the 15m close when the indicator has just flipped
against the position (SL and TP stay). Grid: 2 timeframes x 4 settings x (2 modes x 2 sizes + 1 exit) = 40, whole grid,
repo engine only (TradingView and Trader_MCP not used). Net figures are dollars.

| Setting | Tune median | Held-out | Held-out max DD % | Starts beat | Folds beat | Folds (net $) | Trades tune/held | Pass |
|---|---|---|---|---|---|---|---|---|
| default | 1,440 | 639 | 17.51 | - | - | 533 / 478 / 421 / 183 | 288/128 | - |
| 15m ut 10/1 against_half | -98 | 210 | 11.92 | 0/7 | 0/4 | 99 / 246 / 142 / 66 | 127/103 | no |
| 15m ut 10/1 against_skip | -110 | -5 | 5.59 | 0/7 | 0/4 | 124 / 161 / -13 / 44 | 35/18 | no |
| 15m ut 10/1 with_half | 1,596 | 643 | 15.86 | 6/7 | 0/4 | 403 / 304 / 416 / 179 | 287/122 | no |
| 15m ut 10/1 with_skip | 1,691 | 461 | 17.13 | 0/7 | 0/4 | 318 / 267 / 269 / 177 | 272/118 | no |
| 15m ut 10/2 against_half | 328 | 162 | 13.39 | 0/7 | 0/4 | -112 / 331 / 172 / -8 | 189/96 | no |
| 15m ut 10/2 against_skip | -244 | 12 | 7.48 | 0/7 | 0/4 | -194 / 284 / 83 / -52 | 22/12 | no |
| 15m ut 10/2 with_half | 1,650 | 635 | 16.03 | 1/7 | 1/4 | 574 / 320 / 396 / 176 | 289/127 | no |
| 15m ut 10/2 with_skip | 1,870 | 455 | 15.97 | 0/7 | 0/4 | 455 / 304 / 184 / 174 | 284/118 | no |
| 15m rf 100/3 against_half | 308 | 143 | 13.16 | 0/7 | 0/4 | 1 / 202 / 145 / 18 | 94/94 | no |
| 15m rf 100/3 against_skip | -250 | -90 | 9.32 | 0/7 | 0/4 | -171 / 77 / -19 / -32 | 42/19 | no |
| 15m rf 100/3 with_half | 1,738 | 703 | 17.38 | 2/7 | 3/4 | 538 / 385 / 506 / 255 | 284/127 | no |
| 15m rf 100/3 with_skip | 1,616 | 487 | 16.09 | 1/7 | 1/4 | 377 / 473 / 190 / 275 | 261/116 | no |
| 15m rf 50/2 against_half | 182 | 354 | 12.45 | 0/7 | 0/4 | -49 / 306 / 264 / -12 | 145/103 | no |
| 15m rf 50/2 against_skip | -220 | 88 | 6.9 | 0/7 | 0/4 | -101 / 194 / 165 / -111 | 33/17 | no |
| 15m rf 50/2 with_half | 1,702 | 510 | 15.67 | 0/7 | 2/4 | 548 / 336 / 294 / 268 | 282/123 | no |
| 15m rf 50/2 with_skip | 1,717 | 358 | 17.05 | 0/7 | 1/4 | 317 / 306 / 147 / 262 | 269/117 | no |
| 60m ut 10/1 against_half | 925 | 203 | 13.41 | 0/7 | 0/4 | 138 / 370 / 254 / -15 | 219/100 | no |
| 60m ut 10/1 against_skip | -40 | 116 | 10.76 | 0/7 | 0/4 | 37 / 343 / 243 / -120 | 71/29 | no |
| 60m ut 10/1 with_half | 821 | 556 | 16.07 | 1/7 | 1/4 | 391 / 281 / 325 / 306 | 280/124 | no |
| 60m ut 10/1 with_skip | 793 | 477 | 16.33 | 1/7 | 1/4 | 93 / 183 / 232 / 297 | 201/104 | no |
| 60m ut 10/2 against_half | 598 | 499 | 13.35 | 0/7 | 0/4 | 128 / 402 / 270 / 163 | 108/111 | no |
| 60m ut 10/2 against_skip | -77 | 430 | 8.69 | 0/7 | 2/4 | -14 / 533 / 179 / 260 | 100/51 | no |
| 60m ut 10/2 with_half | 833 | 393 | 14.94 | 0/7 | 0/4 | 483 / 118 / 320 / 58 | 261/118 | no |
| 60m ut 10/2 with_skip | 930 | 336 | 14.28 | 0/7 | 0/4 | 282 / -0 / 355 / 8 | 159/87 | no |
| 60m rf 100/3 against_half | 997 | 323 | 15.65 | 0/7 | 0/4 | 258 / 431 / 167 / 109 | 245/110 | no |
| 60m rf 100/3 against_skip | 952 | 46 | 16.35 | 0/7 | 0/4 | 288 / 435 / 38 / 74 | 192/77 | no |
| 60m rf 100/3 with_half | 634 | 519 | 12.62 | 0/7 | 0/4 | 141 / 124 / 400 / 63 | 245/120 | no |
| 60m rf 100/3 with_skip | 203 | 305 | 10.73 | 0/7 | 0/4 | 46 / -31 / 362 / -29 | 100/59 | no |
| 60m rf 50/2 against_half | 830 | 406 | 13.93 | 0/7 | 0/4 | -20 / 389 / 238 / 142 | 225/108 | no |
| 60m rf 50/2 against_skip | 309 | 309 | 9.55 | 0/7 | 2/4 | -134 / 527 / 136 / 215 | 93/51 | no |
| 60m rf 50/2 with_half | 792 | 439 | 14.47 | 0/7 | 1/4 | 588 / 121 / 351 / 69 | 266/119 | no |
| 60m rf 50/2 with_skip | 991 | 388 | 15.0 | 0/7 | 0/4 | 403 / -16 / 375 / 30 | 166/90 | no |
| 15m ut 10/1 exit | 1,667 | 490 | 17.7 | 0/7 | 2/4 | 565 / 505 / 365 / 100 | 296/125 | no |
| 15m ut 10/2 exit | 1,531 | 670 | 17.67 | 7/7 | 3/4 | 542 / 529 / 421 / 210 | 291/128 | PASS |
| 15m rf 100/3 exit | 1,434 | 669 | 16.59 | 7/7 | 1/4 | 533 / 467 / 421 / 283 | 292/129 | no |
| 15m rf 50/2 exit | 1,614 | 671 | 17.34 | 6/7 | 3/4 | 542 / 565 / 421 / 211 | 290/128 | PASS |
| 60m ut 10/1 exit | 1,331 | 757 | 15.37 | 7/7 | 2/4 | 516 / 391 / 451 / 353 | 297/132 | no |
| 60m ut 10/2 exit | 1,458 | 636 | 18.58 | 0/7 | 2/4 | 596 / 326 / 595 / 79 | 294/132 | no |
| 60m rf 100/3 exit | 972 | 490 | 17.92 | 0/7 | 0/4 | 290 / 356 / 388 / 94 | 287/129 | no |
| 60m rf 50/2 exit | 859 | 724 | 16.73 | 3/7 | 1/4 | 531 / 309 / 585 / 104 | 285/133 | no |

Verdict: **2 of 40 pass the written protocol (`15m ut 10/2 exit`, `15m rf 50/2 exit`), both on very thin evidence.
Treat them as unproven.** None of the 32 entry gates passed.

| | Tune median | Held-out | Held-out max DD % | Starts beat | Folds beat | Exits fired tune / held-out / full year |
|---|---|---|---|---|---|---|
| default | 1,440 | 639 | 17.51 | - | - | - |
| 15m ut 10/2 exit | 1,531 (+91) | 670 (+31) | 17.67 | 7/7 | 3/4 | 3 / 1 / 4 |
| 15m rf 50/2 exit | 1,614 (+174) | 671 (+32) | 17.34 | 6/7 | 3/4 | 4 / 1 / 5 |

**The exit almost never fires.** The held-out gain comes from one trade, and the whole tune gain from three or four
(the dollar totals also include knock-on effects such as compounding). One year of data cannot tell this from luck.

Robustness checks (`robust_utrf.py`, raw `robust.json`; run after the grid, not used to pick another setting):

| Check | UT Bot 10/2 | Range Filter 50/2 |
|---|---|---|
| Neighbouring settings that pass | 16 of 20 (n 7/10/14/20 x key 1.5-2.5); all 20 beat default on tune and held-out | 9 of 25 (n 30-75 x mult 1.5-2.5) |
| Cost $0 / $14 / $30 per lot | passes all three | passes all three |
| Exit read 1 bar late | fails (held-out $573 vs $639, 2/4 folds) | fails (held-out $554, 2/4 folds) |
| Exit read 2 bars late | fails (tune $1,044 vs $1,440) | fails (tune $835) |
| 40 time-shifted copies of the same flags | 2 pass; 2 match or beat it on both tune and held-out | 1 passes; 2 match or beat on both |
| NAS100 (research spec) | fails (tune -$435 vs -$375, 3/7 starts) | fails (tune -$399 vs -$375) |
| Full year (not part of the rule; default $2,953) | $3,337 | $3,403 |

Neighbouring UT Bot settings share most of the same few exits, so 16 of 20 is not 16 independent confirmations.

**What was implemented:** `run_bidask_backtest(ut_bot_exit=(10, 2.0))`, default `None` (off). UT Bot was chosen over the
Range Filter because more of its neighbours pass; the Range Filter exit was not added. The engine default was **not**
switched and the option is **not** wired into the live trader or the settings file; either needs the owner's review.
Recommendation: do not turn it on. A sensible bar before going further: the same setting, unchanged, on a year of data
not used here. `verify_option.py` checks the option gives the same trades as the research run on all protocol windows and
the full year.

Reproduce: `PYTHONPATH=src python3 reports/strategy_loop/bot_config/utbot_rangefilter/run_utrf.py` (about 5 minutes on
2 cores; raw `utbot_rangefilter.json`), then `robust_utrf.py` (about 25 minutes) and `verify_option.py`.
