# Default-bot reconfiguration log (indicators on the NWE snapshot-band bot)

Backtests only; no orders sent. Protocol: Dukascopy XAUUSD bid/ask, $2,000, $7/lot round trip, tune Nov 9 2025 - Jul 9 2026
(median of 7 starts), held-out Jul 9 - Nov 8 2026 (7 starts), 4 walk-forward test folds. Pass = beats the default on tune,
held-out, >=5/7 starts and >=3/4 folds. A backtest pass is not evidence that a setting will do the same in future.

**Before picking an experiment, also check the open pull requests and `claude/bot-config-*` branches.** On Dec 8 2026,
PRs #43-#74 were not yet merged, so their entries are not in this file: Choppiness Index, Kaufman efficiency ratio,
Squeeze Momentum, Hull MA slope, Stochastic RSI, Williams %R, Vortex, Fisher Transform, Donchian position, Chandelier
Exit, QQE, WaveTrend, Mass Index, Aroon, Average Daily Range, Connors RSI, TD Sequential, candlestick patterns, linear
regression R-squared, RSI divergence, Schaff Trend Cycle, Heikin Ashi, Nasdaq intermarket filter, Elder Impulse /
Elder Ray, Williams Alligator / Awesome Oscillator, KAMA / McGinley Dynamic, Random Walk Index, Even Better Sinewave,
session range (none passed), Parabolic SAR (#53), variance ratio (#63), True Strength Index (#65) and UT Bot / Range
Filter (#70) (each of these four had at least one setting pass on thin evidence). Do not repeat them. Several hundred
settings have been scored on the same year of data, so some are expected to pass by chance.

## Round-number price levels as an entry gate or exit (`bot_config/round_levels/`, 2026-12-08)

Mid prices on 15m bars. Levels = every multiple of S dollars; S = 10, 25, 50, 100. "Near" = within 0.2 x S. Buy side
shown, sell mirrors it, using the last closed bar: `into` = reduce a buy while the close is near the next level above;
`nofloor` = reduce a buy while no level is near at or below the close; `broke` = reduce a buy while the close is under a
level that the close 1h earlier was above; `half` = half size, `skip` = no trade; `exit` = close a long at the 15m close
that has just crossed below a level (SL and TP stay). Grid: 4 steps x (3 modes x 2 sizes + 1 exit) = 28, whole grid,
repo engine only (TradingView and Trader_MCP not used). Net figures are dollars. Levels are measured on Dukascopy mid
prices; another broker's quotes would put some crossings on different bars.

| Setting | Tune median | Held-out | Held-out max DD % | Starts beat | Folds beat | Folds (net $) | Trades tune/held | Pass |
|---|---|---|---|---|---|---|---|---|
| default | 1,440 | 639 | 17.51 | - | - | 533 / 478 / 421 / 183 | 288/128 | - |
| $10 into_half | 940 | 556 | 18.59 | 0/7 | 1/4 | 329 / 393 / 469 / 93 | 195/125 | no |
| $10 into_skip | 838 | 460 | 18.67 | 0/7 | 1/4 | 167 / 558 / 402 / 68 | 173/111 | no |
| $10 nofloor_half | 353 | 165 | 14.14 | 0/7 | 0/4 | 100 / 185 / 142 / 9 | 219/109 | no |
| $10 nofloor_skip | 190 | 350 | 9.44 | 0/7 | 1/4 | -101 / 36 / 89 / 324 | 87/58 | no |
| $10 broke_half | 275 | 175 | 14.28 | 0/7 | 0/4 | 149 / 231 / 190 / -7 | 140/101 | no |
| $10 broke_skip | -76 | -70 | 14.75 | 0/7 | 0/4 | 77 / 105 / 50 / -50 | 63/29 | no |
| $10 exit | 809 | -28 | 15.48 | 0/7 | 0/4 | 399 / 182 / 107 / -104 | 337/147 | no |
| $25 into_half | 879 | 678 | 15.52 | 1/7 | 2/4 | 416 / 275 / 472 / 208 | 273/125 | no |
| $25 into_skip | 1,171 | 660 | 15.66 | 4/7 | 2/4 | 312 / 675 / 390 / 261 | 265/122 | no |
| $25 nofloor_half | 145 | 217 | 10.22 | 0/7 | 0/4 | 98 / -14 / 177 / 24 | 224/110 | no |
| $25 nofloor_skip | -155 | -143 | 8.8 | 0/7 | 0/4 | -68 / -143 / -81 / -79 | 86/39 | no |
| $25 broke_half | -135 | 464 | 15.08 | 0/7 | 0/4 | 365 / 214 / 295 / 135 | 101/110 | no |
| $25 broke_skip | -179 | 531 | 12.37 | 0/7 | 1/4 | 161 / 82 / 310 / 220 | 97/73 | no |
| $25 exit | 1,185 | 707 | 16.04 | 5/7 | 1/4 | 384 / 393 / 408 / 261 | 310/137 | no |
| $50 into_half | 781 | 568 | 16.06 | 0/7 | 1/4 | 236 / 329 / 376 / 190 | 177/123 | no |
| $50 into_skip | 826 | 503 | 14.12 | 0/7 | 1/4 | 103 / 444 / 280 / 244 | 256/111 | no |
| $50 nofloor_half | 406 | 405 | 12.53 | 0/7 | 0/4 | 107 / 196 / 308 / 23 | 222/111 | no |
| $50 nofloor_skip | 139 | -18 | 11.93 | 0/7 | 0/4 | 77 / 66 / 68 / -35 | 88/37 | no |
| $50 broke_half | -115 | 560 | 16.43 | 2/7 | 0/4 | 199 / 399 / 384 / 137 | 137/114 | no |
| $50 broke_skip | -210 | 627 | 14.76 | 3/7 | 1/4 | 114 / 398 / 345 / 283 | 125/96 | no |
| $50 exit | 1,329 | 496 | 16.47 | 0/7 | 1/4 | 473 / 407 / 434 / 121 | 302/132 | no |
| $100 into_half | 821 | 638 | 14.82 | 0/7 | 1/4 | 439 / 370 / 458 / 164 | 156/123 | no |
| $100 into_skip | -218 | 422 | 14.87 | 0/7 | 0/4 | 189 / 298 / 279 / 160 | 133/110 | no |
| $100 nofloor_half | 148 | 432 | 12.34 | 0/7 | 0/4 | -12 / 150 / 289 / 54 | 210/116 | no |
| $100 nofloor_skip | -70 | 313 | 9.69 | 0/7 | 0/4 | -170 / -87 / 218 / 122 | 70/41 | no |
| $100 broke_half | 892 | 686 | 17.66 | 4/7 | 2/4 | 554 / 440 / 525 / 150 | 148/122 | no |
| $100 broke_skip | -31 | 681 | 17.69 | 1/7 | 1/4 | 441 / 361 / 545 / 115 | 153/112 | no |
| $100 exit | 1,814 | 391 | 15.09 | 1/7 | 3/4 | 648 / 511 / 159 / 293 | 300/119 | no |

Verdict: **FAIL, 0 of 28 pass.** The default is unchanged and nothing was added to `src/`.

- `$25 exit` made more than the default held-out ($707 against $639) and on 5/7 starts, but less on tune ($1,185 against
  $1,440) and beat only 1/4 folds.
- `$100 exit` made more on tune ($1,814) and 3/4 folds, but $391 held-out against $639.
- `$25 into_skip` ($660), `$25 into_half` ($678), `$100 broke_half` ($686) and `$100 broke_skip` ($681) were ahead
  held-out only; all four made less than the default on tune.
- No setting beat the default on both tune and held-out.

Reproduce: `PYTHONPATH=src python3 reports/strategy_loop/bot_config/round_levels/run_round_levels.py` (about 6 minutes
on 2 cores; raw numbers in `round_levels.json`). The script checks that level flags do not change when later bars are
removed.
