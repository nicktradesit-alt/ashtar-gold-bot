# Default-bot reconfiguration log (indicators on the NWE snapshot-band bot)

Backtests only; no orders sent. Protocol: Dukascopy XAUUSD bid/ask, $2,000, $7/lot round trip, tune Nov 9 2025 - Jul 9 2026
(median of 7 starts), held-out Jul 9 - Nov 8 2026 (7 starts), 4 walk-forward test folds. Pass = beats the default on tune,
held-out, >=5/7 starts and >=3/4 folds. A backtest pass is not evidence that a setting will do the same in future.

**Before picking an experiment, also check the open pull requests.** On Dec 7 2026, PRs #43-#58 were not yet merged, so
their entries are not in this file: Choppiness Index, Kaufman efficiency ratio, Squeeze Momentum, Hull MA slope,
Stochastic RSI, Williams %R, Vortex, Fisher Transform, Donchian position, Chandelier Exit, QQE, WaveTrend, Mass Index,
Aroon, Average Daily Range, Connors RSI (none passed) and Parabolic SAR (#53: 1 of 20 settings passed on very thin
evidence). Do not repeat them. Several hundred settings have been scored on the same year of data, so some are expected to
pass by chance.

## TD Sequential setup count as an entry gate or exit (`bot_config/td_sequential/`, 2026-12-07)

Sell setup count = consecutive mid closes above the close 4 bars earlier; buy setup count = consecutive closes below it
(not reset at 9), on 15m or 1h bars, closed bars only. "Exhausted" = buy setup count >= n for a buy, sell setup count >= n
for a sell (n = 6 or 9). `need` = reduce unless exhausted; `avoid` = reduce when exhausted; `half` = half size, `skip` = no
trade. `exit L` = close at the 15m close when the opposite count reaches L (7 or 9; SL and TP stay). The 13-bar countdown
phase was not tested. 20 settings, whole grid, repo engine only (TradingView and Trader_MCP not used).

| Setting | Tune median | Held-out | Held-out max DD % | Starts beat | Folds beat | Folds (net $) | Trades tune/held | Pass |
|---|---|---|---|---|---|---|---|---|
| default | 1,440 | 639 | 17.51 | - | - | 533 / 478 / 421 / 183 | 288/128 | - |
| 15m n6 need_half | 760 | 579 | 9.64 | 1/7 | 1/4 | 366 / 133 / 275 / 272 | 240/117 | no |
| 15m n6 need_skip | 993 | 792 | 8.2 | 6/7 | 1/4 | 365 / 212 / 202 / 575 | 111/60 | no |
| 15m n6 avoid_half | 772 | 305 | 18.76 | 0/7 | 1/4 | 167 / 500 / 295 / 59 | 160/115 | no |
| 15m n6 avoid_skip | 676 | 199 | 18.55 | 0/7 | 1/4 | 134 / 482 / 243 / 7 | 144/86 | no |
| 15m n9 need_half | 368 | 391 | 10.3 | 0/7 | 1/4 | 60 / 265 / 176 / 193 | 209/109 | no |
| 15m n9 need_skip | 224 | 541 | 6.38 | 0/7 | 1/4 | 230 / 146 / 183 / 238 | 46/30 | no |
| 15m n9 avoid_half | 1,199 | 436 | 17.89 | 0/7 | 0/4 | 480 / 353 / 358 / 119 | 169/119 | no |
| 15m n9 avoid_skip | 1,352 | 320 | 17.53 | 0/7 | 0/4 | 471 / 478 / 317 / 3 | 163/106 | no |
| 60m n6 need_half | 447 | 135 | 14.28 | 0/7 | 0/4 | 160 / 228 / 173 / -18 | 203/97 | no |
| 60m n6 need_skip | 110 | -213 | 11.27 | 0/7 | 0/4 | 147 / 79 / -18 / -228 | 9/19 | no |
| 60m n6 avoid_half | 1,216 | 602 | 14.52 | 4/7 | 1/4 | 428 / 467 / 324 / 292 | 283/125 | no |
| 60m n6 avoid_skip | 1,153 | 710 | 13.93 | 7/7 | 1/4 | 167 / 467 / 287 / 367 | 280/109 | no |
| 60m n9 need_half | 321 | 205 | 9.82 | 0/7 | 0/4 | 97 / 180 / 135 / 53 | 190/96 | no |
| 60m n9 need_skip | 51 | -55 | 3.93 | 0/7 | 0/4 | 51 / 0 / 0 / -55 | 1/2 | no |
| 60m n9 avoid_half | 1,256 | 616 | 17.46 | 4/7 | 1/4 | 486 / 478 / 421 / 185 | 288/128 | no |
| 60m n9 avoid_skip | 1,440 | 622 | 17.42 | 4/7 | 1/4 | 323 / 478 / 421 / 192 | 287/126 | no |
| 15m exit 7 | 1,671 | 813 | 17.84 | 1/7 | 3/4 | 559 / 549 / 594 / 169 | 291/130 | no |
| 15m exit 9 | 1,634 | 818 | 17.94 | 1/7 | 2/4 | 533 / 542 / 590 / 183 | 289/130 | no |
| 60m exit 7 | 1,319 | 669 | 16.59 | 7/7 | 2/4 | 558 / 397 / 421 / 283 | 291/129 | no |
| 60m exit 9 | 1,316 | 669 | 16.59 | 7/7 | 2/4 | 558 / 397 / 421 / 283 | 291/129 | no |

Verdict: **FAIL, 0 of 20 pass.** The default is unchanged and nothing was added to `src/`.

- No gate setting beats the default on tune (`60m n9 avoid_skip` ties it). `60m n6 avoid_skip` is above it held-out
  ($710 vs $639, 7/7 starts) but tune is $1,153 vs $1,440 and only 1/4 folds.
- `15m exit 7` is above the default on tune ($1,671 vs $1,440), held-out ($813 vs $639) and 3/4 folds, but only 1/7
  starts. The whole held-out gain is in the Jul 9 start: from the six later starts it is slightly to moderately lower
  than the default ($0.30 to $52). The gain depends on trades near the start of the window, so it is not a stable edge.
- `60m exit 7` and `60m exit 9` beat the default held-out on 7/7 starts but are lower on tune ($1,319 / $1,316) and
  reach only 2/4 folds.

Reproduce: `PYTHONPATH=src python3 reports/strategy_loop/bot_config/td_sequential/run_td.py` (about 3 minutes on 2
cores); raw output `td.json`. The script checks that counts on truncated data match the full series (no lookahead).
