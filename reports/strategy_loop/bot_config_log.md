# Default-bot reconfiguration log (indicators on the NWE snapshot-band bot)

Backtests only; no orders sent. Protocol: Dukascopy XAUUSD bid/ask, $2,000, $7/lot round trip, tune Nov 9 2025 - Jul 9 2026
(median of 7 starts), held-out Jul 9 - Nov 8 2026 (7 starts), 4 walk-forward test folds. Pass = beats the default on tune,
held-out, >=5/7 starts and >=3/4 folds. A backtest pass is not evidence that a setting will do the same in future.

**Before picking an experiment, also check the open pull requests and `claude/bot-config-*` branches.** On Dec 8 2026,
PRs #43-#71 were not yet merged, so their entries are not in this file: Choppiness Index, Kaufman efficiency ratio,
Squeeze Momentum, Hull MA slope, Stochastic RSI, Williams %R, Vortex, Fisher Transform, Donchian position, Chandelier
Exit, QQE, WaveTrend, Mass Index, Aroon, Average Daily Range, Connors RSI, TD Sequential, candlestick patterns, linear
regression R-squared, RSI divergence, Schaff Trend Cycle, Heikin Ashi, Nasdaq intermarket filter, Elder Impulse /
Elder Ray, Williams Alligator / Awesome Oscillator, KAMA / McGinley Dynamic (none passed), Parabolic SAR (#53),
variance ratio (#63), True Strength Index (#65) and UT Bot / Range Filter (#70) (each of these four had at least one
setting pass on thin evidence). Do not repeat them. Several hundred settings have been scored on the same year of data,
so some are expected to pass by chance.

## Random Walk Index as an entry gate or exit (`bot_config/rwi/`, 2026-12-08)

Mid OHLC on 15m or 1h bars, Random Walk Index (Poulos), fixed length 14. A side "trends" when its RWI is above 1 and
above the other side's. Buy side shown, sell mirrors it, using the last closed bar: `against` = reduce a buy while the
down side trends; `with` = reduce while the up side trends (reverse control); `random` = reduce while neither RWI is
above 1; `strong` = reduce while either is above 2; `half` = half size, `skip` = no trade; `exit` = close a long at the
15m close when the down side has just started to trend (SL and TP stay). Grid: 2 timeframes x (4 modes x 2 sizes + 1
exit) = 18, whole grid, repo engine only (TradingView and Trader_MCP not used). Net figures are dollars.

| Setting | Tune median | Held-out | Held-out max DD % | Starts beat | Folds beat | Folds (net $) | Trades tune/held | Pass |
|---|---|---|---|---|---|---|---|---|
| default | 1,440 | 639 | 17.51 | - | - | 533 / 478 / 421 / 183 | 288/128 | - |
| 15m rwi against_half | 776 | 256 | 11.28 | 0/7 | 0/4 | 378 / 308 / 137 / 117 | 202/102 | no |
| 15m rwi against_skip | 277 | 97 | 4.07 | 0/7 | 0/4 | 350 / 295 / 17 / 156 | 50/17 | no |
| 15m rwi with_half | 1,018 | 656 | 17.43 | 6/7 | 1/4 | 363 / 342 / 460 / 179 | 286/126 | no |
| 15m rwi with_skip | 792 | 509 | 17.03 | 0/7 | 0/4 | 148 / 338 / 319 / 177 | 270/122 | no |
| 15m rwi random_half | 1,017 | 516 | 17.0 | 0/7 | 0/4 | 322 / 442 / 341 / 151 | 288/127 | no |
| 15m rwi random_skip | 1,038 | 462 | 17.33 | 0/7 | 0/4 | 306 / 406 / 293 / 120 | 286/121 | no |
| 15m rwi strong_half | 1,200 | 570 | 15.27 | 2/7 | 1/4 | 654 / 347 / 386 / 166 | 172/122 | no |
| 15m rwi strong_skip | 917 | 298 | 17.42 | 0/7 | 1/4 | 566 / 426 / 227 / 111 | 206/111 | no |
| 15m rwi exit | 1,474 | 574 | 17.05 | 0/7 | 2/4 | 526 / 514 / 498 / 107 | 297/128 | no |
| 60m rwi against_half | 892 | 549 | 10.59 | 0/7 | 0/4 | 275 / 330 / 340 / 172 | 234/108 | no |
| 60m rwi against_skip | 470 | 564 | 9.16 | 0/7 | 1/4 | 43 / 259 / 304 / 251 | 117/42 | no |
| 60m rwi with_half | 990 | 490 | 17.63 | 0/7 | 0/4 | 419 / 247 / 320 / 128 | 273/124 | no |
| 60m rwi with_skip | 833 | 437 | 18.98 | 0/7 | 1/4 | 313 / 166 / 256 / 246 | 184/104 | no |
| 60m rwi random_half | 1,155 | 518 | 17.41 | 0/7 | 1/4 | 324 / 538 / 339 / 129 | 276/126 | no |
| 60m rwi random_skip | 1,244 | 524 | 18.19 | 0/7 | 1/4 | 288 / 543 / 397 / 108 | 252/121 | no |
| 60m rwi strong_half | 1,147 | 578 | 17.27 | 0/7 | 1/4 | 466 / 354 / 384 / 190 | 262/116 | no |
| 60m rwi strong_skip | 656 | 624 | 15.37 | 0/7 | 1/4 | 469 / 293 / 306 / 317 | 155/106 | no |
| 60m rwi exit | 983 | 567 | 18.29 | 0/7 | 1/4 | 424 / 402 / 433 / 130 | 295/136 | no |

Verdict: **FAIL, 0 of 18 pass.** The default is unchanged and nothing was added to `src/`.

- No setting beat the default in more than 2 of 4 folds.
- `15m rwi with_half` beat it held-out ($656 against $639, 6/7 starts) but made $422 less on tune and beat 1/4 folds.
- `15m rwi exit` beat it on tune ($1,474 against $1,440) but made less held-out ($574) and beat 0/7 starts.
- Skipping entries against a trending side (`15m against_skip`) lowered held-out drawdown to 4.07% mostly by trading
  far less (17 held-out trades against 128), with much lower net.

Reproduce: `PYTHONPATH=src python3 reports/strategy_loop/bot_config/rwi/run_rwi.py` (about 4 minutes on 2 cores; raw
numbers in `rwi.json`). The script checks that indicator values do not change when later bars are removed.
