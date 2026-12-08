# Default-bot reconfiguration log (indicators on the NWE snapshot-band bot)

Backtests only; no orders sent. Protocol: Dukascopy XAUUSD bid/ask, $2,000, $7/lot round trip, tune Nov 9 2025 - Jul 9 2026
(median of 7 starts), held-out Jul 9 - Nov 8 2026 (7 starts), 4 walk-forward test folds. Pass = beats the default on tune,
held-out, >=5/7 starts and >=3/4 folds. A backtest pass is not evidence that a setting will do the same in future.

**Before picking an experiment, also check the open pull requests and `claude/bot-config-*` branches.** On Dec 8 2026,
PRs #43-#66 were not yet merged, so their entries are not in this file: Choppiness Index, Kaufman efficiency ratio,
Squeeze Momentum, Hull MA slope, Stochastic RSI, Williams %R, Vortex, Fisher Transform, Donchian position, Chandelier
Exit, QQE, WaveTrend, Mass Index, Aroon, Average Daily Range, Connors RSI, TD Sequential, candlestick patterns, linear
regression R-squared, RSI divergence, Schaff Trend Cycle, Heikin Ashi (none passed), Parabolic SAR (#53), variance ratio
(#63) and True Strength Index (#65) (each had one setting pass on thin evidence). Do not repeat them. Several hundred
settings have been scored on the same year of data, so some are expected to pass by chance.

## Nasdaq 100 intermarket filter: correlation and momentum (`bot_config/intermarket/`, 2026-12-08)

1h mid closes of XAUUSD and the Nasdaq 100 CFD (both Dukascopy), on the hours both have bars; the last 1h bar closed by
the 15m entry open (gate off if it is more than 3 hours old). `corr24`/`corr120` = correlation of the last 24/120 1h log
returns: `pos` reduce while > +0.3, `neg` while < -0.3, `coupled` while |corr| > 0.3, `decoupled` while |corr| < 0.1.
`mom4`/`mom24` = 4/24-bar Nasdaq change scaled by its 120-bar volatility (z): `headwind` reduce a gold buy while z > 1
(sell while z < -1), `tailwind` the reverse control, `shock` reduce both sides while |z| > 2. `half` = half size, `skip` =
no trade. Thresholds fixed in advance. Grid: (2 x 4 + 2 x 3) x 2 sizes = 28 settings, whole grid, repo engine only
(TradingView and Trader_MCP not used). The Nasdaq data only filters gold entries; no Nasdaq trades.

| Setting | Tune median | Held-out | Held-out max DD % | Starts beat | Folds beat | Folds (net $) | Trades tune/held | Pass |
|---|---|---|---|---|---|---|---|---|
| default | 1,440 | 639 | 17.51 | - | - | 533 / 478 / 421 / 183 | 288/128 | - |
| corr24 pos_half | 835 | 325 | 15.62 | 0/7 | 0/4 | 76 / 361 / 274 / 18 | 237/101 | no |
| corr24 pos_skip | 127 | 165 | 13.26 | 0/7 | 0/4 | -41 / 322 / 239 / -66 | 88/44 | no |
| corr24 neg_half | 1,396 | 566 | 17.0 | 0/7 | 0/4 | 533 / 478 / 354 / 160 | 282/127 | no |
| corr24 neg_skip | 1,522 | 528 | 17.2 | 0/7 | 0/4 | 533 / 478 / 332 / 173 | 268/125 | no |
| corr24 coupled_half | 678 | 218 | 15.66 | 0/7 | 0/4 | 76 / 361 / 218 / 26 | 232/99 | no |
| corr24 coupled_skip | 442 | 98 | 13.25 | 0/7 | 0/4 | -41 / 322 / 172 / -65 | 125/44 | no |
| corr24 decoupled_half | 1,516 | 527 | 16.22 | 0/7 | 2/4 | 574 / 502 / 376 / 139 | 283/123 | no |
| corr24 decoupled_skip | 1,369 | 457 | 16.61 | 0/7 | 1/4 | 532 / 562 / 330 / 130 | 261/113 | no |
| corr120 pos_half | 703 | 182 | 15.01 | 0/7 | 0/4 | 188 / 279 / 141 / 5 | 235/99 | no |
| corr120 pos_skip | 366 | -106 | 15.32 | 0/7 | 0/4 | 55 / 97 / 29 / -103 | 129/39 | no |
| corr120 neg_half | 1,399 | 639 | 17.51 | 0/7 | 0/4 | 533 / 478 / 421 / 183 | 281/128 | no |
| corr120 neg_skip | 1,560 | 639 | 17.51 | 0/7 | 0/4 | 533 / 478 / 421 / 183 | 274/128 | no |
| corr120 coupled_half | 618 | 182 | 15.01 | 0/7 | 0/4 | 188 / 279 / 141 / 5 | 226/99 | no |
| corr120 coupled_skip | 400 | -106 | 15.32 | 0/7 | 0/4 | 55 / 97 / 29 / -103 | 117/39 | no |
| corr120 decoupled_half | 1,255 | 625 | 17.97 | 4/7 | 0/4 | 533 / 478 / 421 / 161 | 285/128 | no |
| corr120 decoupled_skip | 978 | 631 | 17.77 | 0/7 | 0/4 | 533 / 478 / 421 / 171 | 264/125 | no |
| mom4 headwind_half | 1,066 | 499 | 17.32 | 0/7 | 0/4 | 473 / 349 / 316 / 127 | 277/119 | no |
| mom4 headwind_skip | 1,007 | 481 | 15.54 | 1/7 | 0/4 | 346 / 311 / 257 / 167 | 239/108 | no |
| mom4 tailwind_half | 1,767 | 371 | 18.35 | 0/7 | 0/4 | 291 / 470 / 258 / 96 | 274/117 | no |
| mom4 tailwind_skip | 2,207 | 248 | 20.7 | 0/7 | 1/4 | 289 / 574 / 198 / 33 | 243/103 | no |
| mom4 shock_half | 1,713 | 518 | 18.04 | 0/7 | 0/4 | 483 / 431 / 345 / 165 | 275/125 | no |
| mom4 shock_skip | 2,070 | 489 | 17.84 | 0/7 | 1/4 | 487 / 681 / 294 / 151 | 256/121 | no |
| mom24 headwind_half | 841 | 509 | 14.87 | 1/7 | 1/4 | 276 / 319 / 260 / 200 | 264/120 | no |
| mom24 headwind_skip | 512 | 532 | 13.33 | 4/7 | 1/4 | 113 / 239 / 221 / 359 | 232/100 | no |
| mom24 tailwind_half | 1,150 | 480 | 17.11 | 0/7 | 0/4 | 370 / 326 / 374 / 135 | 273/125 | no |
| mom24 tailwind_skip | 1,382 | 352 | 16.26 | 0/7 | 0/4 | 393 / 285 / 318 / 71 | 233/108 | no |
| mom24 shock_half | 1,413 | 532 | 17.0 | 0/7 | 1/4 | 521 / 533 / 378 / 147 | 280/126 | no |
| mom24 shock_skip | 1,309 | 491 | 15.6 | 0/7 | 1/4 | 509 / 529 / 345 / 139 | 272/112 | no |

Verdict: **FAIL, 0 of 28 pass.** The default is unchanged and nothing was added to `src/`.

- No setting beat the default held-out ($639). `corr120 neg` equals it there because the rule barely ever fires.
- The highest tune medians (`mom4 tailwind_skip` $2,207, `mom4 shock_skip` $2,070) fell to $248 and $489 held-out.
- No setting beat the default on 5/7 held-out starts or on 3/4 folds.

Reproduce: `PYTHONPATH=src python3 reports/strategy_loop/bot_config/intermarket/run_intermarket.py` (about 4 minutes on 2
cores); raw output `intermarket.json`. The script checks that features on truncated data match the full series (no lookahead).
