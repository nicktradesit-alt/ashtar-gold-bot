# Default-bot reconfiguration log (indicators on the NWE snapshot-band bot)

Backtests only; no orders sent. Protocol: Dukascopy XAUUSD bid/ask, $2,000, $7/lot round trip, tune Nov 9 2025 - Jul 9 2026
(median of 7 starts), held-out Jul 9 - Nov 8 2026 (7 starts), 4 walk-forward test folds. Pass = beats the default on tune,
held-out, >=5/7 starts and >=3/4 folds. Nothing below is a winner unless marked PASS.

**Before picking an experiment, also check the open pull requests.** On Dec 7 2026, studies in PRs #43-#50 were not yet merged,
so their entries are not in this file: Choppiness Index, Kaufman efficiency ratio, Squeeze Momentum, Hull MA slope,
Stochastic RSI, Williams %R, Vortex, Fisher Transform and Donchian position. Each of those PRs reports no pass.
Do not repeat them.

## Chandelier Exit as a stop or exit change (`bot_config/chandelier/`, 2026-12-07)

15m bars, mid prices. Common TradingView version: long line = highest(close, n) - k x ATR(n), short line mirrored, ratcheting.
`stop`: initial stop at the last closed bar's line when that is 0.75 ATR or more beyond the fill (capped at 3 ATR), else the
default ATR stop; target unchanged. `exit`: close at the bar close when the close crosses the line against the position;
SL and TP stay. 12 settings, whole grid, repo engine only (TradingView and Trader_MCP not used).

| Setting | Tune median | Held-out | Held-out max DD % | Starts beat | Folds beat | Folds (net $) |
|---|---|---|---|---|---|---|
| default | 1,440 | 639 | 17.5 | - | - | 533 / 478 / 421 / 183 |
| stop n11 k3 | 1,395 | 639 | 17.5 | 0/7 | 0/4 | 533 / 478 / 421 / 183 |
| stop n11 k4 | 986 | 664 | 18.0 | 6/7 | 3/4 | 583 / 393 / 460 / 257 |
| stop n11 k5 | 2,135 | 575 | 17.0 | 4/7 | 2/4 | 709 / 476 / 271 / 434 |
| stop n22 k3 | 1,440 | 639 | 17.5 | 0/7 | 0/4 | 533 / 478 / 421 / 183 |
| stop n22 k4 | 1,118 | 647 | 17.7 | 7/7 | 1/4 | 533 / 167 / 456 / 171 |
| stop n22 k5 | 1,890 | 607 | 20.2 | 0/7 | 2/4 | 897 / 373 / 584 / 55 |
| exit n11 k3 | 1,047 | 636 | 14.8 | 5/7 | 1/4 | 237 / 431 / 251 / 330 |
| exit n11 k4 | 1,521 | 405 | 15.1 | 0/7 | 1/4 | 463 / 503 / 356 / 82 |
| exit n11 k5 | 1,216 | 350 | 15.4 | 0/7 | 1/4 | 603 / 307 / 162 / 111 |
| exit n22 k3 | 1,332 | 710 | 13.2 | 7/7 | 1/4 | 324 / 401 / 397 / 255 |
| exit n22 k4 | 1,066 | 548 | 16.6 | 1/7 | 0/4 | 476 / 387 / 365 / 103 |
| exit n22 k5 | 1,514 | 370 | 16.4 | 0/7 | 1/4 | 588 / 427 / 313 / 81 |

Verdict: **FAIL, none pass.** No setting beats the default on both tune and held-out. `stop n11 k4` clears held-out,
starts and folds but loses tune; `exit n22 k3` had a lower held-out drawdown and higher held-out net but loses tune and 3 of 4
folds. With k=3 the line is mostly too close to the fill to replace the ATR stop. Default unchanged, no engine change.
Reproduce: `PYTHONPATH=src python3 reports/strategy_loop/bot_config/chandelier/run_ce.py`; raw output `chandelier.json`.
