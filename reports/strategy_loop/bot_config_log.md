# Default-bot reconfiguration log (indicators on the NWE snapshot-band bot)

Backtests only; no orders sent. Protocol: Dukascopy XAUUSD bid/ask, $2,000, $7/lot round trip, tune Nov 9 2025 - Jul 9 2026
(median of 7 starts), held-out Jul 9 - Nov 8 2026 (7 starts), 4 walk-forward test folds. Pass = beats the default on tune,
held-out, >=5/7 starts and >=3/4 folds. A backtest pass is not evidence that a setting will do the same in future.

**Before picking an experiment, also check the open pull requests.** On Dec 7 2026, PRs #43-#55 were not yet merged, so
their entries are not in this file: Choppiness Index, Kaufman efficiency ratio, Squeeze Momentum, Hull MA slope,
Stochastic RSI, Williams %R, Vortex, Fisher Transform, Donchian position, Chandelier Exit, QQE, WaveTrend, Mass Index
(none passed) and Parabolic SAR (#53: 1 of 20 settings passed on very thin evidence). Do not repeat them. Several hundred
settings have been scored on the same year of data, so some are expected to pass by chance.

## Aroon as an entry gate (`bot_config/aroon/`, 2026-12-07)

Aroon up/down (TradingView definition, n = 14 or 25) on 15m or 1h mid bars, closed bars only. For a buy, "with" = up and
"against" = down (mirrored for a sell). `trend` = reduce when with - against <= -50; `need` = reduce unless with - against
<= -50; `fresh` = reduce when against = 100 (the last closed bar made the adverse n-bar extreme). `half` = half size,
`skip` = no trade. 24 settings, whole grid, repo engine only (TradingView and Trader_MCP not used).

| Setting | Tune median | Held-out | Held-out max DD % | Starts beat | Folds beat | Folds (net $) | Trades tune/held | Pass |
|---|---|---|---|---|---|---|---|---|
| default | 1,440 | 639 | 17.51 | - | - | 533 / 478 / 421 / 183 | 288/128 | - |
| 15m n14 trend_half | 235 | 691 | 10.37 | 1/7 | 1/4 | 32 / 463 / 460 / 144 | 230/115 | no |
| 15m n14 trend_skip | 192 | 548 | 9.37 | 0/7 | 2/4 | -29 / 587 / 332 / 201 | 132/57 | no |
| 15m n14 need_half | 871 | 303 | 17.88 | 0/7 | 0/4 | 479 / 189 / 153 / 156 | 258/118 | no |
| 15m n14 need_skip | 993 | 32 | 16.05 | 0/7 | 0/4 | 201 / 120 / -12 / 85 | 173/85 | no |
| 15m n14 fresh_half | 737 | 874 | 11.15 | 4/7 | 2/4 | 183 / 320 / 454 / 362 | 249/120 | no |
| 15m n14 fresh_skip | 469 | 1,220 | 8.97 | 7/7 | 2/4 | 86 / 440 / 653 / 476 | 178/75 | no |
| 15m n25 trend_half | 822 | 558 | 13.47 | 0/7 | 1/4 | 193 / 359 / 304 / 203 | 243/111 | no |
| 15m n25 trend_skip | 596 | 528 | 12.19 | 0/7 | 1/4 | 139 / 359 / 214 / 339 | 121/73 | no |
| 15m n25 need_half | 1,074 | 262 | 16.56 | 0/7 | 0/4 | 232 / 256 / 252 / -10 | 258/113 | no |
| 15m n25 need_skip | 994 | -12 | 16.17 | 0/7 | 0/4 | 135 / 76 / 23 / -1 | 138/67 | no |
| 15m n25 fresh_half | 805 | 639 | 13.41 | 0/7 | 1/4 | 156 / 372 / 400 / 272 | 256/118 | no |
| 15m n25 fresh_skip | 518 | 860 | 14.01 | 4/7 | 3/4 | 162 / 660 / 545 / 316 | 141/86 | no |
| 60m n14 trend_half | 769 | 621 | 15.66 | 3/7 | 1/4 | 235 / 308 / 343 / 245 | 144/117 | no |
| 60m n14 trend_skip | 365 | 743 | 11.53 | 5/7 | 1/4 | 164 / 201 / 297 / 385 | 132/83 | no |
| 60m n14 need_half | 1,052 | 189 | 13.57 | 0/7 | 0/4 | 314 / 344 / 227 / -4 | 235/107 | no |
| 60m n14 need_skip | 770 | -31 | 13.79 | 0/7 | 0/4 | 41 / 154 / 137 / -128 | 83/53 | no |
| 60m n14 fresh_half | 961 | 526 | 16.49 | 0/7 | 0/4 | 349 / 448 / 345 / 173 | 144/110 | no |
| 60m n14 fresh_skip | 922 | 465 | 15.08 | 0/7 | 2/4 | 194 / 559 / 282 / 187 | 141/80 | no |
| 60m n25 trend_half | 1,139 | 452 | 16.18 | 0/7 | 0/4 | 524 / 321 / 215 / 164 | 277/120 | no |
| 60m n25 trend_skip | 1,049 | 388 | 15.46 | 0/7 | 1/4 | 518 / 149 / 158 / 215 | 242/97 | no |
| 60m n25 need_half | 333 | 358 | 12.2 | 0/7 | 0/4 | -47 / 308 / 300 / 16 | 203/106 | no |
| 60m n25 need_skip | 400 | -21 | 9.48 | 0/7 | 0/4 | -182 / 394 / 129 / -211 | 49/29 | no |
| 60m n25 fresh_half | 1,352 | 523 | 16.33 | 0/7 | 1/4 | 429 / 519 / 303 / 159 | 271/113 | no |
| 60m n25 fresh_skip | 1,488 | 494 | 16.9 | 1/7 | 2/4 | 438 / 638 / 273 / 256 | 159/94 | no |

Verdict: **FAIL, 0 of 24 pass.** The default is unchanged and nothing was added to `src/`.

- No setting beats the default on both tune and held-out. Only
  `60m n25 fresh_skip` beats the default's tune median ($1,488 vs $1,440), and it loses held-out ($494 vs $639). Its tune
  runs range from -$72 to $1,546 depending on the start date.
- `15m n14 fresh_skip` (skip the entry right after a new 14-bar extreme against the trade) is far above the default
  held-out ($1,220 vs $639, 7/7 starts, max DD 9.0% vs 17.5%) but far below it on tune ($469 vs $1,440) and on 2 of 4
  folds. It is not a pass and should not be picked from the held-out figure.
- Requiring Aroon to point against the trade (`need`) is worse than the default on tune and held-out in all 8 settings.

Reproduce: `PYTHONPATH=src python3 reports/strategy_loop/bot_config/aroon/run_aroon.py`; raw output `aroon.json`.
