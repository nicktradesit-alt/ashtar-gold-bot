# Default-bot reconfiguration log (indicators on the NWE snapshot-band bot)

Backtests only; no orders sent. Protocol: Dukascopy XAUUSD bid/ask, $2,000, $7/lot round trip, tune Nov 9 2025 - Jul 9 2026
(median of 7 starts), held-out Jul 9 - Nov 8 2026 (7 starts), 4 walk-forward test folds. Pass = beats the default on tune,
held-out, >=5/7 starts and >=3/4 folds. A backtest pass is not evidence that a setting will do the same in future.

**Before picking an experiment, also check the open pull requests and `claude/bot-config-*` branches.** On Dec 8 2026,
PRs #43-#61 were not yet merged, so their entries are not in this file: Choppiness Index, Kaufman efficiency ratio,
Squeeze Momentum, Hull MA slope, Stochastic RSI, Williams %R, Vortex, Fisher Transform, Donchian position, Chandelier
Exit, QQE, WaveTrend, Mass Index, Aroon, Average Daily Range, Connors RSI, TD Sequential, candlestick patterns, linear regression R-squared (none
passed) and Parabolic SAR (#53: 1 of 20 settings passed on very thin evidence). Do not repeat them. Several hundred
settings have been scored on the same year of data, so some are expected to pass by chance.

## RSI divergence as an entry gate or exit (`bot_config/rsi_divergence/`, 2026-12-08)

RSI(14) of the mid close on 15m or 1h bars, TradingView "RSI Divergence Indicator" style: pivots on the RSI, 5 bars each
side (so known 5 bars late), two pivots 5-60 bars apart. Bullish side (bearish mirrors it): `regular` = bar low lower and
RSI higher; `hidden` = bar low higher and RSI lower; both stay active for 10 bars from confirmation. `live` = the last
closed bar's low is below the low at the last confirmed RSI pivot low while its RSI is higher. `need` = reduce unless the
trade side's divergence is active; `against` = reduce when the opposite one is; `half` = half size, `skip` = no trade.
`exit` = close at the 15m close when the last closed bar confirms an opposite regular divergence (SL and TP stay).
Grid: 15m/1h x 3 kinds x 4 rules, plus 2 exits = 26 settings, whole grid, repo engine only (TradingView and Trader_MCP
not used).

| Setting | Tune median | Held-out | Held-out max DD % | Starts beat | Folds beat | Folds (net $) | Trades tune/held | Pass |
|---|---|---|---|---|---|---|---|---|
| default | 1,440 | 639 | 17.51 | - | - | 533 / 478 / 421 / 183 | 288/128 | - |
| 15m regular need_half | 389 | 286 | 9.35 | 0/7 | 0/4 | 56 / 272 / 158 / 66 | 191/97 | no |
| 15m regular need_skip | 88 | 123 | 2.45 | 0/7 | 0/4 | 0 / -1 / 69 / 55 | 6/3 | no |
| 15m regular against_half | 1,710 | 566 | 17.48 | 0/7 | 0/4 | 528 / 397 / 417 / 103 | 284/127 | no |
| 15m regular against_skip | 1,716 | 554 | 17.84 | 1/7 | 0/4 | 461 / 407 / 416 / 146 | 263/118 | no |
| 15m hidden need_half | 382 | 177 | 11.52 | 0/7 | 0/4 | 76 / 202 / 129 / -2 | 195/97 | no |
| 15m hidden need_skip | 134 | -68 | 5.02 | 0/7 | 0/4 | 79 / -45 / -37 / 1 | 22/7 | no |
| 15m hidden against_half | 1,035 | 475 | 17.48 | 0/7 | 0/4 | 431 / 390 / 298 / 140 | 279/126 | no |
| 15m hidden against_skip | 896 | 344 | 18.31 | 0/7 | 0/4 | 366 / 352 / 214 / 107 | 261/114 | no |
| 15m live need_half | 166 | 467 | 9.8 | 0/7 | 0/4 | 186 / -100 / 320 / 115 | 201/109 | no |
| 15m live need_skip | -78 | 332 | 4.56 | 0/7 | 1/4 | 12 / -87 / 180 / 194 | 36/26 | no |
| 15m live against_half | 1,413 | 621 | 17.48 | 2/7 | 2/4 | 562 / 408 / 435 / 172 | 291/128 | no |
| 15m live against_skip | 688 | 617 | 18.21 | 0/7 | 0/4 | 405 / 389 / 421 / 161 | 161/127 | no |
| 60m regular need_half | 316 | 211 | 9.8 | 0/7 | 0/4 | 56 / 180 / 135 / 47 | 189/96 | no |
| 60m regular need_skip | 0 | 0 | 0.0 | 0/7 | 0/4 | 0 / 0 / 0 / 0 | 0/0 | no |
| 60m regular against_half | 1,044 | 310 | 19.48 | 0/7 | 1/4 | 533 / 384 / 217 / 89 | 275/122 | no |
| 60m regular against_skip | 1,208 | 35 | 19.69 | 0/7 | 1/4 | 533 / 382 / 83 / 11 | 249/102 | no |
| 60m hidden need_half | 327 | 306 | 13.3 | 0/7 | 0/4 | -23 / 214 / 151 / 107 | 202/96 | no |
| 60m hidden need_skip | 132 | 126 | 10.41 | 0/7 | 0/4 | -116 / 116 / 6 / 169 | 57/25 | no |
| 60m hidden against_half | 1,490 | 639 | 17.51 | 0/7 | 0/4 | 533 / 478 / 421 / 183 | 289/128 | no |
| 60m hidden against_skip | 1,517 | 639 | 17.51 | 0/7 | 0/4 | 533 / 478 / 421 / 183 | 287/128 | no |
| 60m live need_half | 323 | 208 | 9.81 | 0/7 | 0/4 | 41 / 191 / 112 / 66 | 193/96 | no |
| 60m live need_skip | 42 | -19 | 5.41 | 0/7 | 0/4 | -31 / 45 / -40 / 47 | 13/4 | no |
| 60m live against_half | 1,509 | 521 | 19.36 | 1/7 | 1/4 | 610 / 390 / 408 / 169 | 277/122 | no |
| 60m live against_skip | 1,675 | 516 | 20.22 | 0/7 | 2/4 | 614 / 387 / 438 / 138 | 238/107 | no |
| 15m regular exit | 1,398 | 639 | 17.51 | 0/7 | 0/4 | 533 / 478 / 421 / 183 | 290/128 | no |
| 60m regular exit | 1,340 | 537 | 17.83 | 0/7 | 0/4 | 533 / 376 / 350 / 148 | 290/130 | no |

Verdict: **FAIL, 0 of 26 pass.** The default is unchanged and nothing was added to `src/`.

- No setting beats the default held-out; the best held-out figures only equal it ($639).
- `need` rules lost most of the profit. With `skip` they leave few or no trades (`60m regular need_skip`: none), so the
  divergence as defined here is rarely active on the side of a default-bot entry.
- Some `against` settings beat the default on tune only, e.g. `15m regular against_skip` $1,716 vs $1,440 tune but $554
  vs $639 held-out and 0/4 folds.

Reproduce: `PYTHONPATH=src python3 reports/strategy_loop/bot_config/rsi_divergence/run_rsidiv.py` (about 5 minutes on 2
cores); raw output `rsi_divergence.json`. The script checks that flags on truncated data match the full series (no
lookahead).
