# Default-bot reconfiguration log (indicators on the NWE snapshot-band bot)

Backtests only; no orders sent. Protocol: Dukascopy XAUUSD bid/ask, $2,000, $7/lot round trip, tune Nov 9 2025 - Jul 9 2026
(median of 7 starts), held-out Jul 9 - Nov 8 2026 (7 starts), 4 walk-forward test folds. Pass = beats the default on tune,
held-out, >=5/7 starts and >=3/4 folds. A backtest pass is not evidence that a setting will do the same in future.

**Before picking an experiment, also check the open pull requests.** On Dec 7 2026, PRs #43-#54 were not yet merged, so
their entries are not in this file: Choppiness Index, Kaufman efficiency ratio, Squeeze Momentum, Hull MA slope,
Stochastic RSI, Williams %R, Vortex, Fisher Transform, Donchian position, Chandelier Exit, QQE, WaveTrend (none passed)
and Parabolic SAR (#53: 1 of 20 settings passed on very thin evidence). Do not repeat them. Several hundred settings have
been scored on the same year of data, so some are expected to pass by chance.

## Mass Index as an entry gate (`bot_config/mass_index/`, 2026-12-07)

Dorsey's Mass Index (25-bar sum of EMA(range, 9) / EMA(EMA(range, 9), 9)) on 15m or 1h mid bars, closed bars only. It has
no direction; it rises when ranges widen. `avoid26.5` / `avoid27` = reduce when MI is at or above the level; `need25` /
`need26` = reduce unless MI is at or above the level; `bulge8` / `bulge24` = reduce unless a reversal bulge (above 27,
then back below 26.5) completed in the last 8 / 24 indicator bars. `half` = half size, `skip` = no trade. 24 settings,
whole grid, repo engine only (TradingView and Trader_MCP not used).

| Setting | Tune median | Held-out | Held-out max DD % | Starts beat | Folds beat | Folds (net $) | Trades tune/held | Pass |
|---|---|---|---|---|---|---|---|---|
| default | 1,440 | 639 | 17.51 | - | - | 533 / 478 / 421 / 183 | 288/128 | - |
| 15m avoid26.5_half | 1,298 | 508 | 19.35 | 1/7 | 1/4 | 394 / 495 / 343 / 173 | 151/109 | no |
| 15m avoid26.5_skip | 1,661 | 504 | 18.42 | 0/7 | 1/4 | 220 / 704 / 372 / 117 | 145/92 | no |
| 15m avoid27_half | 1,236 | 655 | 17.68 | 5/7 | 2/4 | 398 / 518 / 387 / 325 | 156/113 | no |
| 15m avoid27_skip | 161 | 677 | 17.3 | 6/7 | 2/4 | 363 / 663 / 389 / 325 | 156/107 | no |
| 15m need25_half | 471 | 646 | 12.19 | 6/7 | 1/4 | 145 / 216 / 325 / 286 | 228/131 | no |
| 15m need25_skip | -131 | 749 | 7.76 | 7/7 | 1/4 | 24 / -174 / 310 / 446 | 118/98 | no |
| 15m need26_half | 441 | 577 | 8.3 | 0/7 | 1/4 | 73 / 216 / 278 / 245 | 245/124 | no |
| 15m need26_skip | 216 | 631 | 5.53 | 0/7 | 1/4 | -7 / -5 / 313 / 315 | 126/66 | no |
| 15m bulge8_half | 608 | 176 | 11.46 | 0/7 | 0/4 | -34 / 257 / 135 / 22 | 205/96 | no |
| 15m bulge8_skip | 268 | -11 | 4.65 | 0/7 | 0/4 | -81 / 157 / 46 / -67 | 14/3 | no |
| 15m bulge24_half | 978 | 257 | 12.88 | 0/7 | 0/4 | 226 / 311 / 157 / 24 | 220/101 | no |
| 15m bulge24_skip | 934 | -42 | 11.94 | 0/7 | 0/4 | 191 / 319 / -40 / 53 | 46/16 | no |
| 60m avoid26.5_half | 1,011 | 576 | 17.35 | 2/7 | 0/4 | 307 / 398 / 389 / 173 | 269/123 | no |
| 60m avoid26.5_skip | 982 | 623 | 16.22 | 3/7 | 1/4 | 283 / 367 / 389 / 269 | 248/120 | no |
| 60m avoid27_half | 1,069 | 578 | 17.22 | 1/7 | 0/4 | 307 / 478 / 389 / 163 | 272/124 | no |
| 60m avoid27_skip | 1,037 | 567 | 17.55 | 0/7 | 0/4 | 283 / 478 / 389 / 160 | 266/123 | no |
| 60m need25_half | 1,358 | 644 | 13.4 | 1/7 | 2/4 | 430 / 484 / 469 / 139 | 263/119 | no |
| 60m need25_skip | 1,718 | 725 | 8.62 | 1/7 | 3/4 | 490 / 483 / 446 / 270 | 154/70 | no |
| 60m need26_half | 1,061 | 246 | 12.43 | 0/7 | 0/4 | 320 / 322 / 171 / 25 | 237/108 | no |
| 60m need26_skip | 784 | 66 | 7.28 | 0/7 | 0/4 | 284 / 172 / 74 / 11 | 62/18 | no |
| 60m bulge8_half | 316 | 283 | 8.79 | 0/7 | 0/4 | 81 / 190 / 158 / 63 | 190/97 | no |
| 60m bulge8_skip | 31 | -76 | 7.26 | 0/7 | 0/4 | 48 / 41 / -54 / -5 | 10/4 | no |
| 60m bulge24_half | 99 | 356 | 8.27 | 0/7 | 0/4 | 36 / 141 / 203 / 94 | 193/100 | no |
| 60m bulge24_skip | -103 | 163 | 6.32 | 0/7 | 0/4 | -17 / 6 / 81 / 47 | 36/7 | no |

Verdict: **FAIL, 0 of 24 pass.** The default is unchanged and nothing was added to `src/`.

- `60m need25_skip` is the nearest on three tests (tune 1,718 vs 1,440, held-out 725 vs 639, folds 3/4) but beats the
  default on only 1 of 7 held-out starts: from the other six it makes 314-562 against the default's 514-907. The
  headline held-out figure depends on the start date.
- `15m need25_skip` beats the default on 7/7 held-out starts but loses money on all 7 tune starts (-323 to -40).
- `15m avoid27_half` / `_skip` beat it on 5/7 and 6/7 held-out starts but fail tune (median 1,236 and 161) and 2/4 folds.
  Their tune results swing widely with the start date (skip: -137 to 1,719).
- Waiting for a reversal bulge is worse than the default on tune and held-out in all 8 settings.

Reproduce: `PYTHONPATH=src python3 reports/strategy_loop/bot_config/mass_index/run_mi.py`; raw output `mass_index.json`.
