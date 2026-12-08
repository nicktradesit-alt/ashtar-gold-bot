# Default-bot reconfiguration log (indicators on the NWE snapshot-band bot)

Backtests only; no orders sent. Protocol: Dukascopy XAUUSD bid/ask, $2,000, $7/lot round trip, tune Nov 9 2025 - Jul 9 2026
(median of 7 starts), held-out Jul 9 - Nov 8 2026 (7 starts), 4 walk-forward test folds. Pass = beats the default on tune,
held-out, >=5/7 starts and >=3/4 folds. A backtest pass is not evidence that a setting will do the same in future.

**Before picking an experiment, also check the open pull requests and `claude/bot-config-*` branches.** On Dec 8 2026,
PRs #43-#62 were not yet merged, so their entries are not in this file: Choppiness Index, Kaufman efficiency ratio,
Squeeze Momentum, Hull MA slope, Stochastic RSI, Williams %R, Vortex, Fisher Transform, Donchian position, Chandelier
Exit, QQE, WaveTrend, Mass Index, Aroon, Average Daily Range, Connors RSI, TD Sequential, candlestick patterns, linear
regression R-squared, RSI divergence (none passed) and Parabolic SAR (#53: 1 of 20 settings passed on very thin
evidence). Do not repeat them. Several hundred settings have been scored on the same year of data, so some are expected
to pass by chance.

## Variance ratio (Hurst-style) regime gate (`bot_config/variance_ratio/`, 2026-12-08)

VR = variance of q-bar log returns / (q x variance of 1-bar log returns) over the last n closed 15m or 1h mid returns.
Above 1 = moves tended to persist; below 1 = they tended to reverse. `trend` = reduce when VR > thr; `revert` = reduce
when VR < 1/thr (included as the reverse control); `half` = half size, `skip` = no trade. Grid: 15m/1h x n 100/200 x
q 4/16 x thr 1.0/1.25 x 4 rules = 64 settings, whole grid, repo engine only (TradingView and Trader_MCP not used).

| Setting | Bars flagged | Tune median | Held-out | Held-out max DD % | Starts beat | Folds beat | Folds (net $) | Trades tune/held | Pass |
|---|---|---|---|---|---|---|---|---|---|
| default | - | 1,440 | 639 | 17.51 | - | - | 533 / 478 / 421 / 183 | 288/128 | - |
| 15m n100 q4 thr1.0 trend_half | 32% | 1,317 | 544 | 16.01 | 0/7 | 1/4 | 405 / 461 / 435 / 123 | 274/116 | no |
| 15m n100 q4 thr1.0 trend_skip | 32% | 1,130 | 440 | 15.28 | 0/7 | 1/4 | 191 / 506 / 366 / 76 | 225/84 | no |
| 15m n100 q4 thr1.0 revert_half | 67% | 298 | 291 | 13.19 | 0/7 | 0/4 | 67 / 197 / 184 / 111 | 207/107 | no |
| 15m n100 q4 thr1.0 revert_skip | 67% | 91 | 35 | 13.18 | 0/7 | 0/4 | 30 / 18 / 86 / -6 | 69/51 | no |
| 15m n100 q4 thr1.25 trend_half | 7% | 1,255 | 645 | 17.77 | 1/7 | 1/4 | 474 / 455 / 454 / 183 | 289/122 | no |
| 15m n100 q4 thr1.25 trend_skip | 7% | 1,162 | 665 | 17.98 | 1/7 | 1/4 | 438 / 412 / 477 / 183 | 283/118 | no |
| 15m n100 q4 thr1.25 revert_half | 29% | 1,040 | 534 | 15.04 | 5/7 | 1/4 | 329 / 223 / 188 / 360 | 281/117 | no |
| 15m n100 q4 thr1.25 revert_skip | 29% | 617 | 521 | 14.47 | 5/7 | 1/4 | 179 / 21 / 61 / 528 | 180/83 | no |
| 15m n100 q16 thr1.0 trend_half | 24% | 1,461 | 658 | 14.83 | 2/7 | 2/4 | 433 / 491 / 472 / 168 | 286/116 | no |
| 15m n100 q16 thr1.0 trend_skip | 24% | 1,488 | 662 | 15.12 | 1/7 | 3/4 | 333 / 500 / 487 / 225 | 252/94 | no |
| 15m n100 q16 thr1.0 revert_half | 75% | 373 | 95 | 17.07 | 0/7 | 0/4 | 164 / 91 / 127 / 10 | 204/101 | no |
| 15m n100 q16 thr1.0 revert_skip | 75% | -67 | -224 | 15.17 | 0/7 | 0/4 | 164 / -5 / -26 / -99 | 50/32 | no |
| 15m n100 q16 thr1.25 trend_half | 13% | 1,302 | 729 | 16.2 | 2/7 | 3/4 | 402 / 512 / 483 / 281 | 287/126 | no |
| 15m n100 q16 thr1.25 trend_skip | 13% | 1,138 | 743 | 15.05 | 5/7 | 2/4 | 330 / 444 / 435 / 311 | 274/117 | no |
| 15m n100 q16 thr1.25 revert_half | 59% | 446 | 31 | 15.59 | 0/7 | 0/4 | 262 / 290 / 3 / 69 | 211/103 | no |
| 15m n100 q16 thr1.25 revert_skip | 59% | -9 | -321 | 16.03 | 0/7 | 0/4 | 213 / 78 / -286 / 98 | 54/32 | no |
| 15m n200 q4 thr1.0 trend_half | 33% | 1,430 | 648 | 16.53 | 1/7 | 1/4 | 375 / 460 / 541 / 69 | 213/112 | no |
| 15m n200 q4 thr1.0 trend_skip | 33% | 826 | 581 | 16.08 | 0/7 | 2/4 | 167 / 521 / 546 / 52 | 183/82 | no |
| 15m n200 q4 thr1.0 revert_half | 66% | -158 | 209 | 13.21 | 0/7 | 0/4 | 77 / 128 / 91 / 105 | 196/109 | no |
| 15m n200 q4 thr1.0 revert_skip | 66% | -93 | 40 | 10.35 | 0/7 | 0/4 | 18 / -53 / -25 / 130 | 47/53 | no |
| 15m n200 q4 thr1.25 trend_half | 3% | 1,297 | 666 | 17.37 | 1/7 | 1/4 | 510 / 468 / 465 / 183 | 288/126 | no |
| 15m n200 q4 thr1.25 trend_skip | 3% | 1,359 | 611 | 17.49 | 0/7 | 0/4 | 486 / 458 / 406 / 183 | 286/122 | no |
| 15m n200 q4 thr1.25 revert_half | 19% | 1,657 | 574 | 15.05 | 1/7 | 1/4 | 483 / 386 / 335 / 274 | 287/121 | no |
| 15m n200 q4 thr1.25 revert_skip | 19% | 1,935 | 560 | 14.68 | 0/7 | 2/4 | 449 / 485 / 308 / 287 | 237/96 | no |
| 15m n200 q16 thr1.0 trend_half | 28% | 833 | 685 | 15.53 | 1/7 | 1/4 | 153 / 280 / 481 / 150 | 270/115 | no |
| 15m n200 q16 thr1.0 trend_skip | 28% | 518 | 670 | 14.91 | 1/7 | 1/4 | 94 / 228 / 478 / 175 | 226/86 | no |
| 15m n200 q16 thr1.0 revert_half | 71% | 749 | 167 | 13.96 | 0/7 | 0/4 | 384 / 326 / 145 / 66 | 215/101 | no |
| 15m n200 q16 thr1.0 revert_skip | 71% | 420 | -148 | 14.47 | 0/7 | 0/4 | 331 / 170 / 2 / -89 | 63/37 | no |
| 15m n200 q16 thr1.25 trend_half | 12% | 1,177 | 530 | 17.46 | 0/7 | 1/4 | 460 / 456 / 343 / 216 | 285/120 | no |
| 15m n200 q16 thr1.25 trend_skip | 12% | 1,129 | 563 | 17.45 | 0/7 | 1/4 | 424 / 421 / 345 / 246 | 271/111 | no |
| 15m n200 q16 thr1.25 revert_half | 46% | 373 | 156 | 15.64 | 0/7 | 0/4 | 215 / 306 / 162 / 64 | 146/107 | no |
| 15m n200 q16 thr1.25 revert_skip | 46% | 193 | -61 | 13.62 | 0/7 | 0/4 | 116 / 170 / 22 / -33 | 114/60 | no |
| 60m n100 q4 thr1.0 trend_half | 38% | 872 | 556 | 14.12 | 0/7 | 0/4 | 349 / 294 / 385 / 135 | 268/117 | no |
| 60m n100 q4 thr1.0 trend_skip | 38% | 805 | 451 | 11.16 | 0/7 | 0/4 | 125 / 213 / 288 / 162 | 215/70 | no |
| 60m n100 q4 thr1.0 revert_half | 60% | 686 | 375 | 16.33 | 0/7 | 0/4 | 229 / 344 / 263 / 74 | 219/105 | no |
| 60m n100 q4 thr1.0 revert_skip | 60% | 418 | 116 | 16.99 | 0/7 | 0/4 | 133 / 365 / 140 / 65 | 71/54 | no |
| 60m n100 q4 thr1.25 trend_half | 6% | 1,202 | 517 | 16.54 | 0/7 | 0/4 | 496 / 391 / 296 / 173 | 284/125 | no |
| 60m n100 q4 thr1.25 trend_skip | 6% | 1,181 | 408 | 17.06 | 0/7 | 0/4 | 496 / 395 / 183 / 173 | 280/119 | no |
| 60m n100 q4 thr1.25 revert_half | 24% | 818 | 446 | 16.86 | 0/7 | 1/4 | 345 / 339 / 236 / 251 | 259/115 | no |
| 60m n100 q4 thr1.25 revert_skip | 24% | 564 | 405 | 15.77 | 0/7 | 1/4 | 242 / 118 / 159 / 315 | 158/90 | no |
| 60m n100 q16 thr1.0 trend_half | 21% | 1,040 | 499 | 14.88 | 0/7 | 0/4 | 351 / 371 / 315 / 135 | 272/121 | no |
| 60m n100 q16 thr1.0 trend_skip | 21% | 1,108 | 370 | 14.56 | 0/7 | 0/4 | 409 / 338 / 238 / 114 | 247/91 | no |
| 60m n100 q16 thr1.0 revert_half | 77% | 635 | 441 | 12.29 | 0/7 | 0/4 | 241 / 252 / 273 / 163 | 214/106 | no |
| 60m n100 q16 thr1.0 revert_skip | 77% | 39 | 294 | 8.18 | 0/7 | 0/4 | 114 / 125 / 196 / 113 | 39/38 | no |
| 60m n100 q16 thr1.25 trend_half | 11% | 1,206 | 469 | 17.02 | 0/7 | 0/4 | 497 / 467 / 344 / 87 | 278/123 | no |
| 60m n100 q16 thr1.25 trend_skip | 11% | 1,198 | 394 | 17.15 | 0/7 | 0/4 | 485 / 477 / 327 / 24 | 269/107 | no |
| 60m n100 q16 thr1.25 revert_half | 60% | 740 | 426 | 13.45 | 0/7 | 0/4 | 334 / 327 / 280 / 143 | 224/109 | no |
| 60m n100 q16 thr1.25 revert_skip | 60% | 446 | 360 | 9.2 | 0/7 | 1/4 | 249 / 296 / 209 / 225 | 90/63 | no |
| 60m n200 q4 thr1.0 trend_half | 39% | 687 | 582 | 14.78 | 0/7 | 0/4 | 355 / 192 / 410 / 147 | 263/109 | no |
| 60m n200 q4 thr1.0 trend_skip | 39% | 538 | 631 | 14.81 | 0/7 | 1/4 | 385 / -130 / 402 / 213 | 207/63 | no |
| 60m n200 q4 thr1.0 revert_half | 57% | 761 | 189 | 16.51 | 0/7 | 0/4 | 184 / 457 / 170 / 85 | 218/111 | no |
| 60m n200 q4 thr1.0 revert_skip | 57% | 527 | -56 | 15.98 | 0/7 | 0/4 | 130 / 452 / 25 / 7 | 80/58 | no |
| 60m n200 q4 thr1.25 trend_half | 1% | 1,440 | 619 | 17.45 | 0/7 | 0/4 | 533 / 478 / 421 / 173 | 288/126 | no |
| 60m n200 q4 thr1.25 trend_skip | 1% | 1,440 | 619 | 17.45 | 0/7 | 0/4 | 533 / 478 / 421 / 173 | 288/126 | no |
| 60m n200 q4 thr1.25 revert_half | 11% | 1,517 | 688 | 16.74 | 7/7 | 2/4 | 526 / 508 / 421 / 255 | 273/127 | no |
| 60m n200 q4 thr1.25 revert_skip | 11% | 1,687 | 793 | 17.21 | 7/7 | 3/4 | 553 / 570 / 421 / 398 | 231/125 | PASS |
| 60m n200 q16 thr1.0 trend_half | 31% | 756 | 484 | 13.9 | 0/7 | 0/4 | 254 / 26 / 335 / 94 | 256/110 | no |
| 60m n200 q16 thr1.0 trend_skip | 31% | 286 | 223 | 13.21 | 0/7 | 0/4 | 254 / 99 / 180 / 12 | 211/73 | no |
| 60m n200 q16 thr1.0 revert_half | 65% | 1,028 | 354 | 15.16 | 0/7 | 0/4 | 338 / 368 / 221 / 132 | 227/111 | no |
| 60m n200 q16 thr1.0 revert_skip | 65% | 978 | 138 | 15.36 | 0/7 | 0/4 | 223 / 414 / 194 / 38 | 68/51 | no |
| 60m n200 q16 thr1.25 trend_half | 8% | 1,543 | 576 | 16.78 | 0/7 | 1/4 | 533 / 472 / 375 / 173 | 284/119 | no |
| 60m n200 q16 thr1.25 trend_skip | 8% | 1,599 | 500 | 16.58 | 0/7 | 1/4 | 533 / 466 / 273 / 173 | 272/108 | no |
| 60m n200 q16 thr1.25 revert_half | 44% | 1,051 | 539 | 16.27 | 2/7 | 1/4 | 469 / 385 / 371 / 212 | 234/119 | no |
| 60m n200 q16 thr1.25 revert_skip | 44% | 800 | 405 | 16.14 | 0/7 | 1/4 | 411 / 467 / 261 / 208 | 124/84 | no |

Verdict: **1 of 64 passes the protocol: `60m n200 q4 thr1.25 revert_skip` (skip entries while the 1h VR is below 0.8).
Treat it as most likely chance, not a finding to trade on.**

| | Tune median | Held-out | Held-out max DD % | Starts beat | Folds beat | Folds (net $) |
|---|---|---|---|---|---|---|
| default | 1,440 | 639 | 17.51 | - | - | 533 / 478 / 421 / 183 |
| VR(200, 4) < 0.8 skip | 1,687 | 793 | 17.21 | 7/7 | 3/4 | 553 / 570 / 421 / 398 |

Reasons not to trust it (`robust_vr.py`, `robust.json`):

- **It is an isolated spike.** Of 36 settings around it (n 150/200/250/300 x q 3/4/6 x floor 0.85/0.8/0.75) only the
  setting itself passes, and only it beats the default on both tune and held-out.
- **Wrong direction for the idea.** It skips entries when prices had been reversing most, which is where a band-reversal
  bot would be expected to do better. It was in the grid as the control.
- **The removed trades were not losers in the tune window.** On the default bot's own trades, the 59 flagged tune-window
  entries summed to +3.55 R (average 0.06 R against 0.12 R for the rest), so the dollar gain there comes largely from
  knock-on effects (compounding, which later trades got taken).
- **Held-out rests on 4 trades** of the default bot's held-out run that the gate flags (sum -2.74 R).
- **Reading the value 1, 2 or 4 hours late** still beats the default on tune and held-out, but wins only 2/4 folds, so
  each fails.

Checks in its favour: it still passes at $0, $14 and $30 per lot round trip; the same setting passes on NAS100 (research
spec; tune -$316 vs -$375 default, held-out $400 vs $57, 7/7 starts, 3/4 folds; both tune medians are losses); and none
of 40 time-shifted copies of the same flag passes or matches it on both tune and held-out. The shifted-copy test does not
correct for having picked the best of 64.

**What was implemented:** `run_bidask_backtest(variance_ratio_skip=(200, 4, 0.8))`, default `None` (off). The engine
default was not switched, and it is **not** wired into the live trader or the settings file. That needs the owner's
review. A sensible bar before going further: the same setting, unchanged, on a year of data not used here.

Reproduce: `PYTHONPATH=src python3 reports/strategy_loop/bot_config/variance_ratio/run_vr.py`, then `robust_vr.py` and
`verify_option.py` (the option reproduces the research numbers); raw output `variance_ratio.json` and `robust.json`.
