# Default-bot reconfiguration log (indicators on the NWE snapshot-band bot)

Backtests only; no orders sent. Protocol: Dukascopy XAUUSD bid/ask, $2,000, $7/lot round trip, tune Nov 9 2025 - Jul 9 2026
(median of 7 starts), held-out Jul 9 - Nov 8 2026 (7 starts), 4 walk-forward test folds. Pass = beats the default on tune,
held-out, >=5/7 starts and >=3/4 folds. A backtest pass is not evidence that a setting will do the same in future.

**Before picking an experiment, also check the open pull requests and `claude/bot-config-*` branches.** On Dec 8 2026,
PRs #43-#72 were not yet merged, so their entries are not in this file: Choppiness Index, Kaufman efficiency ratio,
Squeeze Momentum, Hull MA slope, Stochastic RSI, Williams %R, Vortex, Fisher Transform, Donchian position, Chandelier
Exit, QQE, WaveTrend, Mass Index, Aroon, Average Daily Range, Connors RSI, TD Sequential, candlestick patterns, linear
regression R-squared, RSI divergence, Schaff Trend Cycle, Heikin Ashi, Nasdaq intermarket filter, Elder Impulse /
Elder Ray, Williams Alligator / Awesome Oscillator, KAMA / McGinley Dynamic, Random Walk Index (none passed), Parabolic SAR (#53),
variance ratio (#63), True Strength Index (#65) and UT Bot / Range Filter (#70) (each of these four had at least one
setting pass on thin evidence). Do not repeat them. Several hundred settings have been scored on the same year of data,
so some are expected to pass by chance.

## Ehlers Even Better Sinewave as an entry gate or exit (`bot_config/ebsw/`, 2026-12-08)

Mid close on 15m or 1h bars, Even Better Sinewave (Ehlers), fixed high-pass duration 40 and SuperSmoother period 10;
the value runs from -1 to 1. Buy side shown, sell mirrors it, using the last closed bar: `falling` = reduce a buy while
the value is falling; `rising` = reduce while it is rising (reverse control); `upper` = reduce while it is above 0;
`pinned` = reduce while it is below -0.8; `half` = half size, `skip` = no trade; `exit` = close a long at the 15m close
when the value has just crossed below 0 (SL and TP stay). Grid: 2 timeframes x (4 modes x 2 sizes + 1 exit) = 18,
whole grid, repo engine only (TradingView and Trader_MCP not used). Net figures are dollars.

| Setting | Tune median | Held-out | Held-out max DD % | Starts beat | Folds beat | Folds (net $) | Trades tune/held | Pass |
|---|---|---|---|---|---|---|---|---|
| default | 1,440 | 639 | 17.51 | - | - | 533 / 478 / 421 / 183 | 288/128 | - |
| 15m ebsw falling_half | 437 | 180 | 13.62 | 0/7 | 0/4 | 143 / 188 / 135 / 66 | 230/109 | no |
| 15m ebsw falling_skip | 92 | -100 | 14.69 | 0/7 | 0/4 | -97 / 107 / 24 / -60 | 115/48 | no |
| 15m ebsw rising_half | 1,724 | 588 | 14.09 | 6/7 | 0/4 | 485 / 442 / 334 / 162 | 288/119 | no |
| 15m ebsw rising_skip | 1,334 | 398 | 16.94 | 1/7 | 0/4 | 251 / 387 / 225 / 150 | 242/103 | no |
| 15m ebsw upper_half | 1,509 | 407 | 18.32 | 0/7 | 1/4 | 608 / 284 / 368 / 10 | 282/126 | no |
| 15m ebsw upper_skip | 1,196 | 263 | 18.75 | 0/7 | 0/4 | 323 / 272 / 158 / 102 | 239/112 | no |
| 15m ebsw pinned_half | 144 | 477 | 12.33 | 0/7 | 1/4 | 107 / 481 / 257 / 150 | 156/105 | no |
| 15m ebsw pinned_skip | 3 | 267 | 9.79 | 0/7 | 1/4 | -140 / 541 / 167 / 153 | 94/37 | no |
| 15m ebsw exit | 1,440 | 524 | 16.23 | 5/7 | 3/4 | 558 / 494 / 280 / 264 | 291/129 | no |
| 60m ebsw falling_half | 612 | 519 | 12.35 | 0/7 | 1/4 | -8 / 382 / 428 / 60 | 211/114 | no |
| 60m ebsw falling_skip | 399 | 319 | 7.66 | 0/7 | 0/4 | -198 / 411 / 353 / 24 | 103/56 | no |
| 60m ebsw rising_half | 903 | 217 | 16.15 | 0/7 | 0/4 | 437 / 140 / 111 / 139 | 275/116 | no |
| 60m ebsw rising_skip | 1,371 | 169 | 17.04 | 0/7 | 0/4 | 389 / 111 / 62 / 170 | 213/82 | no |
| 60m ebsw upper_half | 1,073 | 605 | 12.22 | 1/7 | 1/4 | 354 / 239 / 357 / 183 | 240/119 | no |
| 60m ebsw upper_skip | 1,024 | 656 | 6.3 | 3/7 | 1/4 | 129 / 83 / 333 / 351 | 102/65 | no |
| 60m ebsw pinned_half | 841 | 292 | 17.52 | 0/7 | 0/4 | 203 / 402 / 226 / 12 | 263/112 | no |
| 60m ebsw pinned_skip | 547 | 55 | 16.59 | 0/7 | 0/4 | 115 / 375 / 135 / -16 | 125/75 | no |
| 60m ebsw exit | 994 | 558 | 16.65 | 0/7 | 0/4 | 413 / 339 / 389 / 128 | 290/128 | no |

Verdict: **FAIL, 0 of 18 pass.** The default is unchanged and nothing was added to `src/`.

- No setting beat the default both on tune and held-out.
- `15m ebsw exit` came closest: 5/7 starts and 3/4 folds, but its tune median only equalled the default ($1,440) and
  it made less on the full held-out window ($524 against $639).
- `15m ebsw rising_half` (the reverse control) made more on tune ($1,724) and beat 6/7 starts, but made less held-out
  ($588) and beat 0/4 folds.
- `60m ebsw upper_skip` made $656 held-out with 6.3% max drawdown, on about half the trades (65 against 128), but made
  $416 less on tune and beat 3/7 starts and 1/4 folds.

Reproduce: `PYTHONPATH=src python3 reports/strategy_loop/bot_config/ebsw/run_ebsw.py` (about 2 minutes on 2 cores; raw
numbers in `ebsw.json`). The script checks that indicator values do not change when later bars are removed.
