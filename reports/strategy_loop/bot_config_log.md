# Default-bot reconfiguration log (indicators on the NWE snapshot-band bot)

Backtests only; no orders sent. Protocol: Dukascopy XAUUSD bid/ask, $2,000, $7/lot round trip, tune Nov 9 2025 - Jul 9 2026
(median of 7 starts), held-out Jul 9 - Nov 8 2026 (7 starts), 4 walk-forward test folds. Pass = beats the default on tune,
held-out, >=5/7 starts and >=3/4 folds. A backtest pass is not evidence that a setting will do the same in future.

**Before picking an experiment, also check the open pull requests and `claude/bot-config-*` branches.** On Dec 8 2026,
PRs #43-#75 were not yet merged, so their entries are not in this file: Choppiness Index, Kaufman efficiency ratio,
Squeeze Momentum, Hull MA slope, Stochastic RSI, Williams %R, Vortex, Fisher Transform, Donchian position, Chandelier
Exit, QQE, WaveTrend, Mass Index, Aroon, Average Daily Range, Connors RSI, TD Sequential, candlestick patterns, linear
regression R-squared, RSI divergence, Schaff Trend Cycle, Heikin Ashi, Nasdaq intermarket filter, Elder Impulse /
Elder Ray, Williams Alligator / Awesome Oscillator, KAMA / McGinley Dynamic, Random Walk Index, Even Better Sinewave,
session range, round-number levels (none passed), Parabolic SAR (#53), variance ratio (#63), True Strength Index (#65) and UT Bot / Range
Filter (#70) (each of these four had at least one setting pass on thin evidence). Do not repeat them. Several hundred
settings have been scored on the same year of data, so some are expected to pass by chance.

## HalfTrend and Ehlers Laguerre RSI as an entry gate or exit (`bot_config/halftrend_laguerre/`, 2026-12-08)

Mid prices. HalfTrend (after everget's public TradingView script), amplitude 2 or 4, on 15m or 1h bars: `against` =
reduce a buy while it points down; `with_half` = half size for a buy while it points up; `exit` = close when it flips
against the position. Laguerre RSI, gamma 0.5 / 0.7 / 0.85, 15m bars, value 0..1: `need` = reduce a buy unless the value
is below 0.2; `knife` = reduce a buy while it is below 0.2; `exit` = close a long when the value crosses back below 0.8.
Sells mirror buys; `half` = half size, `skip` = no trade; SL and TP stay on exits. Grid: HalfTrend 2 x 2 x 4 = 16,
Laguerre 3 x 5 = 15, total 31, whole grid, repo engine only (TradingView and Trader_MCP not used). Net figures are dollars.

| Setting | Tune median | Held-out | Held-out max DD % | Starts beat | Folds beat | Folds (net $) | Trades tune/held | Pass |
|---|---|---|---|---|---|---|---|---|
| default | 1,440 | 639 | 17.51 | - | - | 533 / 478 / 421 / 183 | 288/128 | - |
| HalfTrend A2 15m against_half | 252 | 279 | 13.22 | 0/7 | 0/4 | -25 / 231 / 229 / 40 | 188/98 | no |
| HalfTrend A2 15m against_skip | -266 | 76 | 10.77 | 0/7 | 0/4 | -146 / 191 / 144 / -1 | 45/25 | no |
| HalfTrend A2 15m with_half | 1,798 | 527 | 14.39 | 0/7 | 2/4 | 625 / 326 / 318 / 184 | 282/125 | no |
| HalfTrend A2 15m exit | 1,715 | 527 | 16.45 | 5/7 | 3/4 | 542 / 508 / 247 / 311 | 292/128 | no |
| HalfTrend A2 1h against_half | 783 | 519 | 14.25 | 0/7 | 0/4 | 169 / 408 / 369 / 70 | 244/107 | no |
| HalfTrend A2 1h against_skip | 603 | 406 | 12.99 | 0/7 | 1/4 | 102 / 514 / 327 / 89 | 172/58 | no |
| HalfTrend A2 1h with_half | 844 | 330 | 13.95 | 0/7 | 0/4 | 424 / 113 / 183 / 141 | 245/117 | no |
| HalfTrend A2 1h exit | 913 | 556 | 16.27 | 1/7 | 0/4 | 468 / 315 / 386 / 176 | 293/130 | no |
| HalfTrend A4 15m against_half | 307 | 269 | 15.04 | 0/7 | 0/4 | 22 / 212 / 273 / 8 | 204/101 | no |
| HalfTrend A4 15m against_skip | -194 | 80 | 14.67 | 0/7 | 0/4 | -205 / 164 / 242 / -76 | 72/37 | no |
| HalfTrend A4 15m with_half | 1,567 | 493 | 15.24 | 0/7 | 1/4 | 611 / 331 / 266 / 178 | 281/122 | no |
| HalfTrend A4 15m exit | 1,613 | 490 | 16.07 | 0/7 | 2/4 | 538 / 469 / 212 / 274 | 300/131 | no |
| HalfTrend A4 1h against_half | 864 | 321 | 16.21 | 0/7 | 0/4 | 317 / 467 / 207 / 61 | 143/109 | no |
| HalfTrend A4 1h against_skip | 441 | 81 | 15.29 | 0/7 | 0/4 | 253 / 433 / 98 / 19 | 115/67 | no |
| HalfTrend A4 1h with_half | 785 | 520 | 11.98 | 0/7 | 1/4 | 209 / 165 / 332 / 197 | 245/118 | no |
| HalfTrend A4 1h exit | 1,246 | 437 | 16.36 | 0/7 | 1/4 | 538 / 367 / 349 / 82 | 293/128 | no |
| LaguerreRSI g0.5 need_half | 1,058 | 390 | 15.77 | 0/7 | 0/4 | 262 / 103 / 251 / 70 | 275/118 | no |
| LaguerreRSI g0.5 need_skip | 929 | 373 | 15.34 | 1/7 | 0/4 | 166 / 90 / 252 / 125 | 206/95 | no |
| LaguerreRSI g0.5 knife_half | 639 | 360 | 13.93 | 0/7 | 0/4 | 152 / 433 / 257 / 81 | 224/106 | no |
| LaguerreRSI g0.5 knife_skip | 500 | 249 | 12.83 | 0/7 | 1/4 | -48 / 495 / 232 / 87 | 119/47 | no |
| LaguerreRSI g0.5 exit | 1,766 | 521 | 19.09 | 0/7 | 2/4 | 538 / 579 / 408 / 118 | 291/126 | no |
| LaguerreRSI g0.7 need_half | 773 | 416 | 14.51 | 0/7 | 0/4 | 180 / 167 / 240 / 127 | 250/116 | no |
| LaguerreRSI g0.7 need_skip | 238 | 267 | 13.1 | 0/7 | 0/4 | 91 / -140 / 164 / 110 | 134/74 | no |
| LaguerreRSI g0.7 knife_half | 999 | 400 | 14.23 | 0/7 | 0/4 | 421 / 370 / 260 / 125 | 143/111 | no |
| LaguerreRSI g0.7 knife_skip | 1,019 | 382 | 10.56 | 0/7 | 1/4 | 193 / 501 / 263 / 128 | 182/71 | no |
| LaguerreRSI g0.7 exit | 1,767 | 671 | 17.67 | 7/7 | 3/4 | 553 / 573 / 415 / 216 | 291/128 | PASS |
| LaguerreRSI g0.85 need_half | 875 | 483 | 12.98 | 0/7 | 0/4 | 334 / 215 / 365 / 107 | 231/114 | no |
| LaguerreRSI g0.85 need_skip | 701 | 416 | 7.25 | 0/7 | 0/4 | 119 / 88 / 338 / 126 | 72/51 | no |
| LaguerreRSI g0.85 knife_half | 860 | 279 | 18.12 | 0/7 | 0/4 | 214 / 419 / 210 / 50 | 258/111 | no |
| LaguerreRSI g0.85 knife_skip | 542 | 149 | 15.77 | 0/7 | 0/4 | 183 / 421 / 107 / 100 | 140/78 | no |
| LaguerreRSI g0.85 exit | 1,219 | 526 | 18.41 | 0/7 | 0/4 | 381 / 445 / 391 / 133 | 300/128 | no |

Verdict: **1 of 31 passes the written protocol (`LaguerreRSI g0.7 exit`), on very thin evidence. Treat it as unproven.**
No HalfTrend setting and no entry gate passed. `HalfTrend A2 15m exit` beat tune, 5/7 starts and 3/4 folds but made
$527 held-out against $639.

| | Tune median | Held-out | Held-out max DD % | Starts beat | Folds beat | Exits fired tune / held-out / full year |
|---|---|---|---|---|---|---|
| default | 1,440 | 639 | 17.51 | - | - | - |
| Laguerre g0.7 exit | 1,767 (+327) | 671 (+32) | 17.67 | 7/7 | 3/4 | 3 / 2 / 5 |

**The exit almost never fires**: 5 times in a year of 422 trades. Held-out, one exit gained $50.62 and the other lost
$6.04 against the default's same trade. The dollar totals also include knock-on effects such as compounding.

**It is not independent of the earlier exit passes.** 4 of its 5 full-year exits close the same trades as the UT Bot
exit in PR #70 (entries 2025-12-05, 2026-04-13, 2026-05-28, 2026-09-29). The two passes are largely one observation.

Robustness checks (`robust_lrsi.py`, raw `robust.json`; run after the grid, not used to pick another setting):

| Check | Result |
|---|---|
| Neighbouring settings (gamma 0.6-0.8 x level 0.7-0.9) | 6 of 25 pass; 18 of 25 beat the default on both tune and held-out |
| Cost $0 / $14 / $30 per lot | passes all three (at $30 the held-out margin is $4) |
| Exit read 1 / 2 bars late | both still pass (held-out $686 / $640 against $639) |
| 40 time-shifted copies of the same flags | 0 pass; 7 match or beat it on tune, 9 held-out, none on both |
| NAS100 (research spec) | **fails** (tune -$464 vs -$375, held-out -$20 vs $57, 0/7 starts) |
| Full year (not part of the rule; default $2,953) | $3,281 ($4,486 with the exit one bar late: a few trades move the total a lot) |

**What was implemented:** `run_bidask_backtest(laguerre_rsi_exit=(0.7, 0.8))`, default `None` (off). The engine default
was **not** switched and the option is **not** wired into the live trader or the settings file; either needs the owner's
review. Recommendation: do not turn it on. A sensible bar before going further: the same setting, unchanged, on a year of
data not used here. `verify_option.py` checks that the option gives the same trades as the research run on all protocol
windows and the full year (19 runs, all identical).

Reproduce: `PYTHONPATH=src python3 reports/strategy_loop/bot_config/halftrend_laguerre/run_htlr.py` (about 8 minutes on
2 cores; raw `halftrend_laguerre.json`), then `robust_lrsi.py` (about 20 minutes) and `verify_option.py`.
