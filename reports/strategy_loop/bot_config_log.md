# Default-bot reconfiguration log (indicators on the NWE snapshot-band bot)

Backtests only; no orders sent. Protocol: Dukascopy XAUUSD bid/ask, $2,000, $7/lot round trip, tune Nov 9 2025 - Jul 9 2026
(median of 7 starts), held-out Jul 9 - Nov 8 2026 (7 starts), 4 walk-forward test folds. Pass = beats the default on tune,
held-out, >=5/7 starts and >=3/4 folds. A backtest pass is not evidence that a setting will do the same in future.

**Before picking an experiment, also check the open pull requests and `claude/bot-config-*` branches.** On Dec 8 2026,
PRs #43-#76 were not yet merged, so their entries are not in this file: Choppiness Index, Kaufman efficiency ratio,
Squeeze Momentum, Hull MA slope, Stochastic RSI, Williams %R, Vortex, Fisher Transform, Donchian position, Chandelier
Exit, QQE, WaveTrend, Mass Index, Aroon, Average Daily Range, Connors RSI, TD Sequential, candlestick patterns, linear
regression R-squared, RSI divergence, Schaff Trend Cycle, Heikin Ashi, Nasdaq intermarket filter, Elder Impulse /
Elder Ray, Williams Alligator / Awesome Oscillator, KAMA / McGinley Dynamic, Random Walk Index, Even Better Sinewave,
session range, round-number levels, HalfTrend (none passed), Parabolic SAR (#53), variance ratio (#63), True Strength
Index (#65), UT Bot / Range Filter (#70) and Laguerre RSI (#76) (each of these five had at least one setting pass on thin
evidence). Do not repeat them. Several hundred settings have been scored on the same year of data, so some are expected
to pass by chance.

## Ultimate Oscillator and Relative Vigor Index as an entry gate or exit (`bot_config/uo_rvi/`, 2026-12-08)

Mid prices, 15m or 1h bars. Ultimate Oscillator 7/14/28, level L 35 or 45: `need` = reduce a buy unless the value is
below L; `knife` = reduce a buy while it is below L; `exit` = close a long when the value crosses back below 65 or 70.
Relative Vigor Index 10 with its 4-bar weighted signal: `against` = reduce a buy while RVI is below signal; `with_half` =
half size while it is above; `exit` = close when it crosses below signal; `exit_above0` = same, only while RVI > 0.
Sells mirror buys; `half` = half size, `skip` = no trade; SL and TP stay on exits. Grid: UO 16 gates + 4 exits, RVI 10,
total 30, whole grid, repo engine only (TradingView and Trader_MCP not used). Net figures are dollars.

| Setting | Tune median | Held-out | Held-out max DD % | Starts beat | Folds beat | Folds (net $) | Trades tune/held | Pass |
|---|---|---|---|---|---|---|---|---|
| default | 1,440 | 639 | 17.51 | - | - | 533 / 478 / 421 / 183 | 288/128 | - |
| UO L35 15m need_half | 550 | 430 | 11.99 | 0/7 | 0/4 | 163 / 316 / 203 / 137 | 225/111 | no |
| UO L35 15m need_skip | 396 | 175 | 9.87 | 0/7 | 1/4 | 114 / 227 / 11 / 227 | 79/56 | no |
| UO L35 15m knife_half | 948 | 483 | 16.18 | 0/7 | 0/4 | 413 / 211 / 377 / 113 | 271/117 | no |
| UO L35 15m knife_skip | -81 | 366 | 16.95 | 0/7 | 0/4 | 286 / 119 / 362 / 33 | 153/96 | no |
| UO L35 1h need_half | 307 | 355 | 9.46 | 0/7 | 0/4 | 19 / 244 / 231 / 55 | 194/109 | no |
| UO L35 1h need_skip | 0 | 184 | 3.5 | 0/7 | 0/4 | -57 / 104 / 192 / 18 | 12/17 | no |
| UO L35 1h knife_half | 1,496 | 517 | 16.72 | 0/7 | 1/4 | 571 / 435 / 308 / 162 | 287/117 | no |
| UO L35 1h knife_skip | 1,594 | 437 | 17.01 | 0/7 | 2/4 | 609 / 490 / 246 / 152 | 283/112 | no |
| UO L45 15m need_half | 1,610 | 508 | 15.82 | 0/7 | 0/4 | 512 / 356 / 372 / 69 | 279/121 | no |
| UO L45 15m need_skip | 1,676 | 251 | 14.87 | 0/7 | 0/4 | 417 / 306 / 184 / 87 | 222/102 | no |
| UO L45 15m knife_half | 274 | 259 | 13.92 | 0/7 | 0/4 | 53 / 268 / 165 / 118 | 99/103 | no |
| UO L45 15m knife_skip | -121 | 162 | 9.19 | 0/7 | 0/4 | -63 / 196 / 43 / 180 | 77/45 | no |
| UO L45 1h need_half | 553 | 715 | 12.0 | 6/7 | 1/4 | 241 / 137 / 334 / 308 | 240/124 | no |
| UO L45 1h need_skip | 280 | 880 | 7.43 | 7/7 | 1/4 | 222 / -139 / 257 / 599 | 91/66 | no |
| UO L45 1h knife_half | 998 | 193 | 19.32 | 0/7 | 0/4 | 185 / 445 / 224 / -7 | 147/106 | no |
| UO L45 1h knife_skip | 229 | -36 | 17.83 | 0/7 | 1/4 | 129 / 544 / 115 / -81 | 137/71 | no |
| UO L65 15m exit | 1,712 | 616 | 19.3 | 1/7 | 2/4 | 561 / 574 / 421 / 148 | 291/128 | no |
| UO L65 1h exit | 1,440 | 576 | 17.53 | 2/7 | 1/4 | 533 / 478 / 389 / 213 | 288/126 | no |
| UO L70 15m exit | 1,657 | 681 | 17.61 | 7/7 | 3/4 | 559 / 579 / 421 / 302 | 289/128 | PASS |
| UO L70 1h exit | 1,443 | 639 | 17.51 | 0/7 | 0/4 | 533 / 478 / 421 / 183 | 288/128 | no |
| RVI10 15m against_half | 531 | 393 | 9.61 | 0/7 | 0/4 | 187 / 198 / 227 / 139 | 219/114 | no |
| RVI10 15m against_skip | 111 | 359 | 5.11 | 0/7 | 1/4 | -53 / 139 / 133 / 315 | 79/36 | no |
| RVI10 15m with_half | 1,493 | 539 | 15.78 | 3/7 | 0/4 | 411 / 432 / 337 / 167 | 278/122 | no |
| RVI10 15m exit | 847 | 372 | 18.81 | 0/7 | 0/4 | 196 / 422 / 344 / -6 | 295/129 | no |
| RVI10 15m exit_above0 | 1,145 | 478 | 17.66 | 0/7 | 2/4 | 548 / 581 / 379 / 97 | 207/127 | no |
| RVI10 1h against_half | 341 | 387 | 15.97 | 0/7 | 0/4 | 29 / 359 / 265 / 145 | 148/101 | no |
| RVI10 1h against_skip | 263 | 209 | 14.95 | 0/7 | 0/4 | 65 / 362 / 160 / 115 | 98/48 | no |
| RVI10 1h with_half | 1,032 | 441 | 15.05 | 0/7 | 0/4 | 391 / 251 / 344 / 46 | 266/122 | no |
| RVI10 1h exit | 1,550 | 640 | 16.52 | 1/7 | 2/4 | 470 / 402 / 449 / 251 | 301/135 | no |
| RVI10 1h exit_above0 | 1,204 | 677 | 15.34 | 5/7 | 1/4 | 470 / 432 / 407 / 272 | 299/131 | no |

Verdict: **1 of 30 passes the written protocol (`UO L70 15m exit`), on very thin evidence. Treat it as unproven.**
No Relative Vigor Index setting and no entry gate passed.

| | Tune median | Held-out | Held-out max DD % | Starts beat | Folds beat | Exits fired tune / held-out / full year |
|---|---|---|---|---|---|---|
| default | 1,440 | 639 | 17.51 | - | - | - |
| UO 70 exit | 1,657 (+217) | 681 (+42) | 17.61 | 7/7 | 3/4 | 2 / 2 / 4 |

**The exit almost never fires**: 4 times in a year of 420 trades. Held-out, one exit gained $85.17 and the other lost
$13.47 against the default's same trade. Over the full year, without its three best exits the matched trades are
-$40. Dollar totals also include knock-on effects such as compounding.

**It is not independent of the earlier exit passes.** 3 of its 4 full-year exits are on the same trades as the Laguerre
RSI exit (#76) and the UT Bot exit (#70) (entries 2026-04-13, 2026-05-28, 2026-09-29).

Robustness checks (`robust_uo.py`, raw `robust.json`; run after the grid, not used to pick another setting):

| Check | Result |
|---|---|
| Neighbouring settings (short length 5-10 x level 66-74) | 3 of 25 pass; 6 of 25 beat the default on both tune and held-out |
| Cost $0 / $14 / $30 per lot | passes all three |
| Exit read 1 / 2 bars late | both still pass (held-out $665 / $665 against $639) |
| 40 time-shifted copies of the same flags | **2 of 40 pass by themselves**; 4 match or beat it on tune, 7 held-out, none on both |
| NAS100 (research spec) | **fails** (tune -$425 vs -$375, held-out -$16 vs $57, 0/7 starts) |
| Full year (not part of the rule; default $2,953) | $3,422 |

**What was implemented:** `run_bidask_backtest(ultimate_oscillator_exit=70.0)`, default `None` (off). The engine default
was **not** switched and the option is **not** wired into the live trader or the settings file; either needs the owner's
review. Recommendation: do not turn it on. A sensible bar before going further: the same setting, unchanged, on a year of
data not used here. `verify_option.py` checks that the option gives the same trades as the research run on all protocol
windows and the full year (19 runs, all identical).

Reproduce: `PYTHONPATH=src python3 reports/strategy_loop/bot_config/uo_rvi/run_uo_rvi.py` (about 6 minutes on 2 cores;
raw `uo_rvi.json`), then `robust_uo.py` (about 30 minutes) and `verify_option.py`.
