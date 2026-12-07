# Default-bot reconfiguration log (indicators on the NWE snapshot-band bot)

Backtests only; no orders sent. Protocol: Dukascopy XAUUSD bid/ask, $2,000, $7/lot round trip, tune Nov 9 2025 - Jul 9 2026
(median of 7 starts), held-out Jul 9 - Nov 8 2026 (7 starts), 4 walk-forward test folds. Pass = beats the default on tune,
held-out, >=5/7 starts and >=3/4 folds. A backtest pass is not evidence that a setting will do the same in future.

**Before picking an experiment, also check the open pull requests.** On Dec 7 2026, PRs #43-#52 were not yet merged, so
their entries are not in this file: Choppiness Index, Kaufman efficiency ratio, Squeeze Momentum, Hull MA slope,
Stochastic RSI, Williams %R, Vortex, Fisher Transform, Donchian position, Chandelier Exit and QQE. Each reports no pass.
Do not repeat them. Counting this study, several hundred settings have now been scored on the same year of data, so
some are expected to pass by chance.

## Parabolic SAR as a gate, exit or stop (`bot_config/psar/`, 2026-12-07)

SAR is Wilder's recursion as in TradingView `ta.sar(step, step, max)`, on 15m or 1h mid bars, closed bars only. Settings:
0.02/0.2 (TradingView default) and 0.01/0.1 (slower). `with_half` = half size when SAR points against the trade side;
`against_half` / `against_skip` = half size / skip when SAR already points the trade's way; `exit` = close at the 15m close
when SAR flips against the position (SL and TP stay); `stop` = SAR as the stop when on the stop side and 0.5-4 ATR away.
20 settings, whole grid, repo engine only (TradingView and Trader_MCP not used).

| Setting | Tune median | Held-out | Held-out max DD % | Starts beat | Folds beat | Folds (net $) | Trades tune/held | Pass |
|---|---|---|---|---|---|---|---|---|
| default | 1,440 | 639 | 17.51 | - | - | 533 / 478 / 421 / 183 | 288/128 | - |
| 0.02/0.2 15m with_half | 474 | 336 | 9.52 | 0/7 | 0/4 | 57 / 276 / 214 / 76 | 201/101 | no |
| 0.02/0.2 15m against_half | 1,338 | 527 | 16.57 | 0/7 | 0/4 | 531 / 319 / 323 / 166 | 283/127 | no |
| 0.02/0.2 15m against_skip | 913 | 378 | 17.64 | 0/7 | 0/4 | 415 / 300 / 148 / 163 | 268/118 | no |
| 0.02/0.2 15m exit | 1,214 | 570 | 17.07 | 3/7 | 3/4 | 555 / 507 / 353 / 212 | 283/128 | no |
| 0.02/0.2 15m stop | 1,716 | 515 | 16.73 | 0/7 | 0/4 | 487 / 478 / 284 / 183 | 295/126 | no |
| 0.02/0.2 60m with_half | 608 | 299 | 11.89 | 0/7 | 0/4 | 174 / 352 / 157 / 124 | 100/105 | no |
| 0.02/0.2 60m against_half | 1,044 | 506 | 16.35 | 0/7 | 0/4 | 422 / 310 / 390 / 55 | 273/123 | no |
| 0.02/0.2 60m against_skip | 1,668 | 489 | 17.43 | 0/7 | 0/4 | 184 / 238 / 408 / 134 | 188/96 | no |
| 0.02/0.2 60m exit | 1,381 | 685 | 16.71 | 3/7 | 1/4 | 285 / 267 / 513 / 138 | 293/135 | no |
| 0.02/0.2 60m stop | 2,283 | 429 | 17.56 | 0/7 | 2/4 | 568 / 513 / 366 / 32 | 302/129 | no |
| 0.01/0.1 15m with_half | 469 | 279 | 11.67 | 0/7 | 0/4 | 5 / 317 / 174 / 70 | 195/101 | no |
| 0.01/0.1 15m against_half | 1,009 | 519 | 17.35 | 0/7 | 1/4 | 569 / 267 / 373 / 153 | 286/124 | no |
| 0.01/0.1 15m against_skip | 1,393 | 321 | 16.78 | 0/7 | 0/4 | 411 / 320 / 139 / 149 | 275/113 | no |
| 0.01/0.1 15m exit | 1,768 | 814 | 17.84 | 6/7 | 4/4 | 568 / 531 / 551 / 209 | 291/130 | PASS |
| 0.01/0.1 15m stop | 1,538 | 621 | 17.43 | 2/7 | 2/4 | 538 / 478 / 433 / 183 | 295/128 | no |
| 0.01/0.1 60m with_half | 769 | 350 | 14.43 | 0/7 | 0/4 | 137 / 322 / 229 / 94 | 232/104 | no |
| 0.01/0.1 60m against_half | 972 | 505 | 13.56 | 0/7 | 0/4 | 472 / 251 / 349 / 131 | 260/120 | no |
| 0.01/0.1 60m against_skip | 486 | 425 | 13.4 | 0/7 | 0/4 | 127 / 104 / 382 / 90 | 153/91 | no |
| 0.01/0.1 60m exit | 894 | 468 | 17.13 | 0/7 | 1/4 | 245 / 339 / 447 / 32 | 288/130 | no |
| 0.01/0.1 60m stop | 1,020 | 338 | 15.35 | 0/7 | 0/4 | 489 / 357 / 318 / 41 | 286/127 | no |

Verdict: **1 of 20 passes the protocol: `0.01/0.1 15m exit`. The evidence for it is very thin.** Read this before using it:

- **It rests on 4 trades.** Over the full year the exit fired 4 times (3 times in the tune window, 2 in the held-out window;
  the windows are run separately). Each of those trades did better than under the default, together +$167.50, and one or
  more of the top three account for all but $16 of that. The rest of the gap in the table is knock-on: compounding and
  different later entries after a slot freed up.
- **Timing matters.** Exiting one 15m bar later fails: tune $1,437 (default $1,440), held-out $687, folds 1/4.
- Neighbouring settings (`robust_psar.py`): step 0.01-0.015 with max 0.08-0.2 all pass (12 of 12); step 0.0075 reaches only
  4/7 starts; step 0.005 is worse than the default held-out. These share most of the same few trades, so they are not
  independent confirmation.
- Cost: still passes at $0, $14 and $30 per lot round trip, each against the default at the same cost.
- NAS100 (second instrument, research spec): does **not** pass; tune -$454 vs -$375, held-out +$95 vs +$57, folds 2/4.
- Held-out max drawdown is slightly higher than the default (17.8% vs 17.5%).

**What was implemented:** `run_bidask_backtest(psar_exit=(0.01, 0.1))`, default `None` (off). The engine default was not
switched, and it is **not** wired into the live trader or the settings file. That needs the owner's review.
A sensible bar before going further: the same setting on a year of data not used here (the prior year).

Reproduce: `PYTHONPATH=src python3 reports/strategy_loop/bot_config/psar/run_psar.py` and `.../robust_psar.py`;
raw output `psar.json` and `robust.json`.
