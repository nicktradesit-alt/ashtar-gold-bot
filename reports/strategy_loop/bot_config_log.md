# Default-bot reconfiguration log (indicators on the NWE snapshot-band bot)

Backtests only; no orders sent. Protocol: Dukascopy XAUUSD bid/ask, $2,000, $7/lot round trip, tune Nov 9 2025 - Jul 9 2026
(median of 7 starts), held-out Jul 9 - Nov 8 2026 (7 starts), 4 walk-forward test folds. Pass = beats the default on tune,
held-out, >=5/7 starts and >=3/4 folds. A backtest pass is not evidence that a setting will do the same in future.

**Before picking an experiment, also check the open pull requests.** On Dec 7 2026, PRs #43-#57 were not yet merged, so
their entries are not in this file: Choppiness Index, Kaufman efficiency ratio, Squeeze Momentum, Hull MA slope,
Stochastic RSI, Williams %R, Vortex, Fisher Transform, Donchian position, Chandelier Exit, QQE, WaveTrend, Mass Index,
Aroon, Average Daily Range (none passed) and Parabolic SAR (#53: 1 of 20 settings passed on very thin evidence). Do not
repeat them. Several hundred settings have been scored on the same year of data, so some are expected to pass by chance.

## Connors RSI as an entry gate or exit (`bot_config/connors_rsi/`, 2026-12-07)

CRSI (TradingView default 3, 2, 100) = mean of RSI(close, 3), RSI(up/down streak, 2) and percent rank of the 1-bar change
over 100 bars, on 15m or 1h mid closes, closed bars only. "Stretched" = CRSI <= x for a buy, >= 100 - x for a sell
(x = 10 or 20). `need` = reduce unless stretched; `avoid` = reduce when stretched; `half` = half size, `skip` = no trade.
`exit L` = close at the 15m close when CRSI >= L for a buy or <= 100 - L for a sell (L = 70 or 90; SL and TP stay).
20 settings, whole grid, repo engine only (TradingView and Trader_MCP not used).

| Setting | Tune median | Held-out | Held-out max DD % | Starts beat | Folds beat | Folds (net $) | Trades tune/held | Pass |
|---|---|---|---|---|---|---|---|---|
| default | 1,440 | 639 | 17.51 | - | - | 533 / 478 / 421 / 183 | 288/128 | - |
| 15m x10 need_half | 865 | 149 | 13.37 | 0/7 | 0/4 | -24 / 315 / 122 / 3 | 231/102 | no |
| 15m x10 need_skip | 992 | 145 | 9.15 | 0/7 | 0/4 | -93 / 284 / 26 / 175 | 104/42 | no |
| 15m x10 avoid_half | 1,044 | 560 | 16.88 | 0/7 | 0/4 | 514 / 342 / 388 / 152 | 276/124 | no |
| 15m x10 avoid_skip | 1,084 | 608 | 15.88 | 0/7 | 1/4 | 285 / 472 / 486 / 87 | 181/114 | no |
| 15m x20 need_half | 1,252 | 465 | 14.69 | 0/7 | 0/4 | 361 / 203 / 267 / 98 | 276/116 | no |
| 15m x20 need_skip | 1,053 | 126 | 16.27 | 0/7 | 1/4 | 155 / 108 / 7 / 248 | 214/89 | no |
| 15m x20 avoid_half | 635 | 328 | 13.65 | 0/7 | 0/4 | 137 / 367 / 202 / 119 | 239/114 | no |
| 15m x20 avoid_skip | 2 | 190 | 13.35 | 0/7 | 0/4 | 114 / 398 / 269 / -1 | 170/74 | no |
| 60m x10 need_half | 616 | 175 | 11.91 | 0/7 | 0/4 | 59 / 264 / 183 / -10 | 217/104 | no |
| 60m x10 need_skip | 305 | 39 | 4.97 | 0/7 | 0/4 | 28 / 93 / 108 / -40 | 44/20 | no |
| 60m x10 avoid_half | 1,192 | 654 | 17.12 | 1/7 | 1/4 | 494 / 420 / 387 / 204 | 274/122 | no |
| 60m x10 avoid_skip | 1,127 | 685 | 17.45 | 4/7 | 1/4 | 517 / 410 / 362 / 370 | 235/112 | no |
| 60m x20 need_half | 444 | 386 | 14.15 | 0/7 | 0/4 | 139 / 169 / 243 / 89 | 228/116 | no |
| 60m x20 need_skip | 87 | 159 | 14.68 | 0/7 | 0/4 | 20 / 46 / 164 / 25 | 121/62 | no |
| 60m x20 avoid_half | 1,153 | 491 | 16.21 | 0/7 | 0/4 | 397 / 427 / 339 / 118 | 156/110 | no |
| 60m x20 avoid_skip | 367 | 378 | 14.68 | 0/7 | 0/4 | 245 / 415 / 284 / 101 | 137/78 | no |
| 15m exit 70 | 1,177 | 383 | 15.75 | 0/7 | 0/4 | 316 / 370 / 248 / 103 | 302/134 | no |
| 15m exit 90 | 1,451 | 669 | 17.68 | 5/7 | 2/4 | 555 / 478 / 415 / 297 | 288/128 | no |
| 60m exit 70 | 1,572 | 459 | 18.72 | 0/7 | 2/4 | 552 / 521 / 289 / 144 | 291/128 | no |
| 60m exit 90 | 1,440 | 639 | 17.51 | 0/7 | 0/4 | 533 / 478 / 421 / 183 | 288/128 | no |

Verdict: **FAIL, 0 of 20 pass.** The default is unchanged and nothing was added to `src/`.

- No gate setting beats the default on tune. `60m x10 avoid_skip` is above it held-out ($685 vs $639) but reaches only
  4/7 starts and 1/4 folds, with tune $1,127 vs $1,440.
- Nearest is `15m exit 90`: tune $1,451 vs $1,440, held-out $669 vs $639, 5/7 starts, but only 2/4 folds (one fold ties,
  one is lower). The margins are small.
- `60m exit 90` gives the same results as the default in every run, so it had no effect.

Reproduce: `PYTHONPATH=src python3 reports/strategy_loop/bot_config/connors_rsi/run_crsi.py` (under 10 minutes on 2
cores); raw output `crsi.json`. The script checks that CRSI on truncated data matches the full series (no lookahead).
