# Default-bot reconfiguration log (indicators on the NWE snapshot-band bot)

Backtests only; no orders sent. Protocol: Dukascopy XAUUSD bid/ask, $2,000, $7/lot round trip, tune Nov 9 2025 - Jul 9 2026
(median of 7 starts), held-out Jul 9 - Nov 8 2026 (7 starts), 4 walk-forward test folds. Pass = beats the default on tune,
held-out, >=5/7 starts and >=3/4 folds. A backtest pass is not evidence that a setting will do the same in future.

**Before picking an experiment, also check the open pull requests and `claude/bot-config-*` branches.** On Dec 8 2026,
PRs #43-#60 were not yet merged, so their entries are not in this file: Choppiness Index, Kaufman efficiency ratio,
Squeeze Momentum, Hull MA slope, Stochastic RSI, Williams %R, Vortex, Fisher Transform, Donchian position, Chandelier
Exit, QQE, WaveTrend, Mass Index, Aroon, Average Daily Range, Connors RSI, TD Sequential, candlestick patterns (none
passed) and Parabolic SAR (#53: 1 of 20 settings passed on very thin evidence). Do not repeat them. Several hundred
settings have been scored on the same year of data, so some are expected to pass by chance.

## Linear regression slope and R-squared as an entry gate (`bot_config/linreg_r2/`, 2026-12-08)

Mid close of the last n closed 15m or 1h bars regressed on the bar number. A trend is "clean" when R-squared >= the
threshold. `against` = reduce when a clean trend points against the trade (negative slope for a buy); `with` = reduce when
a clean trend points the trade's way; `half` = half size, `skip` = no trade. Grid: 15m/1h x n 20/50 x R-squared 0.5/0.8 x
4 rules = 32 settings, whole grid, repo engine only (TradingView and Trader_MCP not used).

| Setting | Tune median | Held-out | Held-out max DD % | Starts beat | Folds beat | Folds (net $) | Trades tune/held | Pass |
|---|---|---|---|---|---|---|---|---|
| default | 1,440 | 639 | 17.51 | - | - | 533 / 478 / 421 / 183 | 288/128 | - |
| 15m n20 r2>=0.5 against_half | 1,084 | 413 | 16.77 | 0/7 | 0/4 | 452 / 354 / 280 / 165 | 262/114 | no |
| 15m n20 r2>=0.5 against_skip | 954 | 349 | 15.9 | 0/7 | 0/4 | 452 / 421 / 219 / 162 | 141/82 | no |
| 15m n20 r2>=0.5 with_half | 1,510 | 633 | 16.06 | 1/7 | 2/4 | 569 / 388 / 401 / 192 | 287/128 | no |
| 15m n20 r2>=0.5 with_skip | 1,515 | 525 | 17.38 | 0/7 | 1/4 | 579 / 431 / 352 / 174 | 280/123 | no |
| 15m n20 r2>=0.8 against_half | 1,190 | 463 | 17.46 | 0/7 | 0/4 | 463 / 441 / 342 / 103 | 277/122 | no |
| 15m n20 r2>=0.8 against_skip | 1,081 | 402 | 16.99 | 0/7 | 0/4 | 428 / 436 / 331 / 80 | 266/116 | no |
| 15m n20 r2>=0.8 with_half | 1,485 | 639 | 17.51 | 0/7 | 0/4 | 533 / 467 / 421 / 183 | 289/128 | no |
| 15m n20 r2>=0.8 with_skip | 1,443 | 639 | 17.51 | 0/7 | 0/4 | 533 / 478 / 421 / 183 | 289/128 | no |
| 15m n50 r2>=0.5 against_half | 971 | 438 | 16.85 | 0/7 | 1/4 | 276 / 468 / 239 / 185 | 267/119 | no |
| 15m n50 r2>=0.5 against_skip | 954 | 358 | 15.58 | 0/7 | 2/4 | 143 / 482 / 168 / 187 | 250/105 | no |
| 15m n50 r2>=0.5 with_half | 1,519 | 471 | 16.1 | 0/7 | 0/4 | 390 / 360 / 362 / 116 | 274/125 | no |
| 15m n50 r2>=0.5 with_skip | 1,347 | 499 | 13.19 | 0/7 | 0/4 | 204 / 225 / 367 / 137 | 245/112 | no |
| 15m n50 r2>=0.8 against_half | 1,256 | 528 | 17.72 | 0/7 | 0/4 | 486 / 478 / 345 / 162 | 288/127 | no |
| 15m n50 r2>=0.8 against_skip | 1,440 | 463 | 19.14 | 0/7 | 0/4 | 323 / 478 / 309 / 159 | 287/120 | no |
| 15m n50 r2>=0.8 with_half | 1,552 | 619 | 16.13 | 1/7 | 1/4 | 492 / 386 / 376 / 256 | 284/128 | no |
| 15m n50 r2>=0.8 with_skip | 1,321 | 610 | 16.24 | 2/7 | 1/4 | 492 / 387 / 366 / 298 | 272/127 | no |
| 60m n20 r2>=0.5 against_half | 1,021 | 477 | 17.47 | 0/7 | 0/4 | 318 / 394 / 321 / 131 | 277/122 | no |
| 60m n20 r2>=0.5 against_skip | 848 | 398 | 17.31 | 0/7 | 0/4 | 138 / 354 / 312 / 93 | 252/105 | no |
| 60m n20 r2>=0.5 with_half | 1,020 | 558 | 15.2 | 0/7 | 1/4 | 347 / 348 / 382 / 248 | 268/124 | no |
| 60m n20 r2>=0.5 with_skip | 772 | 586 | 12.64 | 1/7 | 1/4 | 114 / 95 / 337 / 255 | 192/102 | no |
| 60m n20 r2>=0.8 against_half | 1,415 | 523 | 16.69 | 0/7 | 0/4 | 499 / 419 / 293 / 183 | 289/123 | no |
| 60m n20 r2>=0.8 against_skip | 1,206 | 524 | 16.68 | 0/7 | 0/4 | 476 / 402 / 277 / 183 | 283/119 | no |
| 60m n20 r2>=0.8 with_half | 1,031 | 669 | 15.1 | 4/7 | 1/4 | 267 / 416 / 379 / 292 | 280/126 | no |
| 60m n20 r2>=0.8 with_skip | 884 | 620 | 14.84 | 1/7 | 1/4 | 218 / 437 / 319 / 364 | 266/117 | no |
| 60m n50 r2>=0.5 against_half | 1,443 | 594 | 17.58 | 0/7 | 0/4 | 533 / 478 / 421 / 152 | 290/128 | no |
| 60m n50 r2>=0.5 against_skip | 1,492 | 578 | 16.94 | 0/7 | 0/4 | 533 / 478 / 421 / 120 | 290/126 | no |
| 60m n50 r2>=0.5 with_half | 875 | 688 | 16.04 | 2/7 | 2/4 | 136 / 444 / 505 / 198 | 241/122 | no |
| 60m n50 r2>=0.5 with_skip | 1,044 | 699 | 14.07 | 1/7 | 2/4 | -80 / 625 / 516 / 171 | 148/76 | no |
| 60m n50 r2>=0.8 against_half | 1,440 | 639 | 17.51 | 0/7 | 0/4 | 533 / 478 / 421 / 183 | 288/128 | no |
| 60m n50 r2>=0.8 against_skip | 1,440 | 639 | 17.51 | 0/7 | 0/4 | 533 / 478 / 421 / 183 | 288/128 | no |
| 60m n50 r2>=0.8 with_half | 848 | 637 | 15.31 | 2/7 | 1/4 | 256 / 334 / 401 / 250 | 258/126 | no |
| 60m n50 r2>=0.8 with_skip | 475 | 709 | 13.87 | 3/7 | 1/4 | 256 / 216 / 374 / 334 | 191/120 | no |

Verdict: **FAIL, 0 of 32 pass.** The default is unchanged and nothing was added to `src/`.

- No setting beats the default on both tune and held-out.
- Reducing trades against a clean 15m or 1h trend (`against`) mostly lowered both figures; where it changed few trades the
  result is the default or close to it.
- Several `with` settings beat the default on one window only. `15m n50 r2>=0.8 with_half` has tune $1,552 vs $1,440 but
  held-out $619 vs $639; `60m n50 r2>=0.5 with_skip` has held-out $699 vs $639 but tune $1,044.

Reproduce: `PYTHONPATH=src python3 reports/strategy_loop/bot_config/linreg_r2/run_linreg.py` (about 4 minutes on 2
cores); raw output `linreg_r2.json`. The script checks values against `np.polyfit`/`np.corrcoef` and that values on
truncated data match the full series (no lookahead).
