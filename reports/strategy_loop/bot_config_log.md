# Default-bot reconfiguration log (indicators on the NWE snapshot-band bot)

Backtests only; no orders sent. Protocol: Dukascopy XAUUSD bid/ask, $2,000, $7/lot round trip, tune Nov 9 2025 - Jul 9 2026
(median of 7 starts), held-out Jul 9 - Nov 8 2026 (7 starts), 4 walk-forward test folds. Pass = beats the default on tune,
held-out, >=5/7 starts and >=3/4 folds. Nothing below is a winner unless marked PASS.

**Before picking an experiment, also check the open pull requests.** On Dec 7 2026, PRs #43-#51 were not yet merged, so
their entries are not in this file: Choppiness Index, Kaufman efficiency ratio, Squeeze Momentum, Hull MA slope,
Stochastic RSI, Williams %R, Vortex, Fisher Transform, Donchian position and Chandelier Exit. Each reports no pass.
Do not repeat them.

## QQE as an entry gate or exit (`bot_config/qqe/`, 2026-12-07)

QQE: RsiMa = EMA(RSI(close, n), 5), trailing level at +/- factor x double-smoothed |change in RsiMa| (period 2n-1); the
state flips when RsiMa crosses the level. Settings: classic (14, 5, 4.236) and fast (6, 5, 3.0), on closed 15m or 1h mid
bars. `with` = skip/half when the state is against the trade side; `against` = skip/half when the state agrees with it;
`exit` = close at the 15m close when the state flips against the position (SL and TP stay). 20 settings, whole grid, repo
engine only (TradingView and Trader_MCP not used).

| Setting | Tune median | Held-out | Held-out max DD % | Starts beat | Folds beat | Folds (net $) |
|---|---|---|---|---|---|---|
| default | 1,440 | 639 | 17.5 | - | - | 533 / 478 / 421 / 183 |
| 14/4.236 15m with skip | 124 | 76 | 7.6 | 0/7 | 0/4 | 9 / 69 / -32 / 103 |
| 14/4.236 15m with half | 437 | 253 | 10.4 | 0/7 | 0/4 | 59 / 259 / 121 / 155 |
| 14/4.236 15m against skip | 1,042 | 300 | 20.7 | 0/7 | 0/4 | 454 / 322 / 166 / 140 |
| 14/4.236 15m against half | 1,350 | 580 | 17.9 | 0/7 | 2/4 | 545 / 394 / 455 / 99 |
| 14/4.236 15m exit | 1,183 | 670 | 17.7 | 7/7 | 3/4 | 542 / 505 / 421 / 210 |
| 14/4.236 1h with skip | -160 | 65 | 13.0 | 0/7 | 0/4 | -287 / 294 / 116 / 1 |
| 14/4.236 1h with half | 328 | 294 | 13.9 | 0/7 | 0/4 | -121 / 297 / 212 / 60 |
| 14/4.236 1h against skip | 1,264 | 672 | 13.2 | 2/7 | 1/4 | 492 / 114 / 342 / 343 |
| 14/4.236 1h against half | 1,524 | 476 | 16.1 | 0/7 | 2/4 | 635 / 245 / 326 / 207 |
| 14/4.236 1h exit | 1,349 | 636 | 16.5 | 1/7 | 3/4 | 559 / 181 / 477 / 242 |
| 6/3.0 15m with skip | -214 | 124 | 3.9 | 0/7 | 0/4 | -82 / 149 / 74 / 133 |
| 6/3.0 15m with half | 269 | 377 | 10.6 | 0/7 | 0/4 | -24 / 245 / 215 / 118 |
| 6/3.0 15m against skip | 1,588 | 458 | 16.1 | 3/7 | 2/4 | 588 / 225 / 221 / 209 |
| 6/3.0 15m against half | 1,635 | 505 | 16.1 | 0/7 | 1/4 | 585 / 362 / 331 / 119 |
| 6/3.0 15m exit | 1,648 | 610 | 17.6 | 2/7 | 3/4 | 545 / 567 / 350 / 260 |
| 6/3.0 1h with skip | -74 | 284 | 7.7 | 0/7 | 0/4 | -276 / 338 / 250 / 54 |
| 6/3.0 1h with half | -130 | 448 | 11.8 | 0/7 | 0/4 | -128 / 360 / 320 / 91 |
| 6/3.0 1h against skip | 1,786 | 209 | 16.8 | 0/7 | 0/4 | 460 / 179 / 165 / 41 |
| 6/3.0 1h against half | 1,409 | 422 | 14.9 | 0/7 | 0/4 | 503 / 271 / 228 / 91 |
| 6/3.0 1h exit | 1,667 | 644 | 14.8 | 7/7 | 2/4 | 537 / 350 / 352 / 343 |

Verdict: **FAIL, 0 of 20 pass.** The nearest is `6/3.0 1h exit`: above the default on tune and on 7/7 held-out starts, but
the held-out margin is $5 and it wins only 2 of 4 folds. `14/4.236 15m exit` clears held-out, starts and folds but loses
tune. With-state gates cut most trades and profit. Default unchanged, no engine change.
Reproduce: `PYTHONPATH=src python3 reports/strategy_loop/bot_config/qqe/run_qqe.py`; raw output `qqe.json`.
