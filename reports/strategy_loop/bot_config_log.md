# Default-bot reconfiguration log (indicators on the NWE snapshot-band bot)

Backtests only; no orders sent. Protocol: Dukascopy XAUUSD bid/ask, $2,000, $7/lot round trip, tune Nov 9 2025 - Jul 9 2026
(median of 7 starts), held-out Jul 9 - Nov 8 2026 (7 starts), 4 walk-forward test folds. Pass = beats the default on tune,
held-out, >=5/7 starts and >=3/4 folds. A backtest pass is not evidence that a setting will do the same in future.

**Before picking an experiment, also check the open pull requests and `claude/bot-config-*` branches.** On Dec 8 2026,
PRs #43-#59 were not yet merged, so their entries are not in this file: Choppiness Index, Kaufman efficiency ratio,
Squeeze Momentum, Hull MA slope, Stochastic RSI, Williams %R, Vortex, Fisher Transform, Donchian position, Chandelier
Exit, QQE, WaveTrend, Mass Index, Aroon, Average Daily Range, Connors RSI, TD Sequential (none passed) and Parabolic SAR
(#53: 1 of 20 settings passed on very thin evidence). Do not repeat them. Several hundred settings have been scored on
the same year of data, so some are expected to pass by chance.

## Candlestick patterns as an entry gate or exit (`bot_config/candles/`, 2026-12-08)

Mid OHLC of the last closed 15m or 1h bar. For a buy (mirrored for a sell): `wick` = lower wick at least 50% of the bar's
range; `engulf` = bullish body covering the previous bearish body; `clv` = close in the top 30% of the range. `need` =
reduce unless the pattern is there; `avoid` = reduce when it is there; `half` = half size, `skip` = no trade. `engulf
exit` = close at the 15m close when the last closed bar shows the opposite engulfing (SL and TP stay). 26 settings, whole
grid, repo engine only (TradingView and Trader_MCP not used).

| Setting | Tune median | Held-out | Held-out max DD % | Starts beat | Folds beat | Folds (net $) | Trades tune/held | Pass |
|---|---|---|---|---|---|---|---|---|
| default | 1,440 | 639 | 17.51 | - | - | 533 / 478 / 421 / 183 | 288/128 | - |
| 15m wick need_half | -254 | 132 | 10.77 | 0/7 | 0/4 | 71 / 104 / 143 / 7 | 122/107 | no |
| 15m wick need_skip | -170 | -141 | 14.89 | 0/7 | 0/4 | -11 / -64 / 124 / -239 | 52/31 | no |
| 15m wick avoid_half | 1,592 | 661 | 18.27 | 7/7 | 1/4 | 523 / 466 / 401 / 356 | 235/125 | no |
| 15m wick avoid_skip | 1,417 | 745 | 18.41 | 7/7 | 2/4 | 536 / 461 / 414 / 399 | 267/123 | no |
| 15m engulf need_half | 217 | 109 | 10.82 | 0/7 | 0/4 | 56 / 78 / 87 / 47 | 187/93 | no |
| 15m engulf need_skip | -74 | -14 | 4.04 | 0/7 | 0/4 | 0 / -52 / -14 / 0 | 13/4 | no |
| 15m engulf avoid_half | 1,656 | 769 | 18.01 | 1/7 | 2/4 | 533 / 526 / 556 / 183 | 285/130 | no |
| 15m engulf avoid_skip | 1,545 | 816 | 17.95 | 1/7 | 2/4 | 533 / 490 / 588 / 183 | 285/129 | no |
| 15m clv need_half | 345 | 18 | 10.68 | 0/7 | 0/4 | 106 / 125 / 16 / 27 | 220/102 | no |
| 15m clv need_skip | 174 | -174 | 14.37 | 0/7 | 0/4 | -149 / 45 / 44 / -186 | 79/34 | no |
| 15m clv avoid_half | 1,324 | 683 | 17.3 | 6/7 | 2/4 | 472 / 428 / 444 / 249 | 282/123 | no |
| 15m clv avoid_skip | 1,022 | 607 | 17.77 | 4/7 | 1/4 | 460 / 389 / 392 / 279 | 274/120 | no |
| 60m wick need_half | 785 | 76 | 15.11 | 0/7 | 0/4 | 187 / 209 / 142 / -79 | 215/98 | no |
| 60m wick need_skip | 236 | -219 | 14.91 | 0/7 | 0/4 | 27 / 123 / 18 / -199 | 44/20 | no |
| 60m wick avoid_half | 954 | 710 | 14.68 | 7/7 | 2/4 | 388 / 440 / 426 / 311 | 277/124 | no |
| 60m wick avoid_skip | 1,044 | 717 | 13.89 | 7/7 | 1/4 | 304 / 395 / 342 / 373 | 258/113 | no |
| 60m engulf need_half | 362 | 89 | 11.68 | 0/7 | 0/4 | 56 / 242 / 147 / -34 | 191/95 | no |
| 60m engulf need_skip | 153 | -154 | 8.74 | 0/7 | 0/4 | 0 / -27 / -29 / -125 | 4/4 | no |
| 60m engulf avoid_half | 1,340 | 670 | 17.38 | 7/7 | 1/4 | 533 / 396 / 409 / 341 | 286/126 | no |
| 60m engulf avoid_skip | 1,204 | 737 | 16.33 | 7/7 | 2/4 | 533 / 385 / 444 / 364 | 281/128 | no |
| 60m clv need_half | 802 | -86 | 15.37 | 0/7 | 0/4 | 126 / 282 / 95 / -144 | 215/95 | no |
| 60m clv need_skip | 441 | -336 | 16.79 | 0/7 | 0/4 | 6 / 75 / -80 / -339 | 42/17 | no |
| 60m clv avoid_half | 826 | 847 | 14.54 | 7/7 | 2/4 | 426 / 372 / 450 / 446 | 274/125 | no |
| 60m clv avoid_skip | 885 | 1,315 | 11.67 | 7/7 | 2/4 | 377 / 464 / 603 / 676 | 247/117 | no |
| 15m engulf exit | 1,427 | 642 | 13.1 | 3/7 | 1/4 | 519 / 459 / 374 / 217 | 299/136 | no |
| 60m engulf exit | 960 | 525 | 17.53 | 0/7 | 1/4 | 459 / 529 / 338 / 162 | 284/129 | no |

Verdict: **FAIL, 0 of 26 pass.** The default is unchanged and nothing was added to `src/`.

- Requiring a confirming pattern (`need`) is far below the default on tune and held-out in every setting.
- `15m wick avoid_half` is the nearest: tune $1,592 vs $1,440, held-out $661 vs $639, 7/7 starts, but only 1/4 folds.
  The held-out margin is small.
- `15m engulf avoid_half` / `avoid_skip` beat the default on tune and held-out but from only 1/7 starts and in 2/4 folds.
- `60m clv avoid_skip` has the highest held-out figure ($1,315 vs $639, 7/7 starts) but tune is $885 vs $1,440 and 2/4
  folds. Picking it would be choosing on the held-out data.

Reproduce: `PYTHONPATH=src python3 reports/strategy_loop/bot_config/candles/run_candles.py` (about 3 minutes on 2
cores); raw output `candles.json`. The script checks that flags on truncated data match the full series (no lookahead).
