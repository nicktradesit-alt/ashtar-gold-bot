# Default-bot reconfiguration log (indicators on the NWE snapshot-band bot)

Backtests only; no orders sent. Protocol: Dukascopy XAUUSD bid/ask, $2,000, $7/lot round trip, tune Nov 9 2025 - Jul 9 2026
(median of 7 starts), held-out Jul 9 - Nov 8 2026 (7 starts), 4 walk-forward test folds. Pass = beats the default on tune,
held-out, >=5/7 starts and >=3/4 folds. A backtest pass is not evidence that a setting will do the same in future.

**Before picking an experiment, also check the open pull requests and `claude/bot-config-*` branches.** On Dec 8 2026,
PRs #43-#73 were not yet merged, so their entries are not in this file: Choppiness Index, Kaufman efficiency ratio,
Squeeze Momentum, Hull MA slope, Stochastic RSI, Williams %R, Vortex, Fisher Transform, Donchian position, Chandelier
Exit, QQE, WaveTrend, Mass Index, Aroon, Average Daily Range, Connors RSI, TD Sequential, candlestick patterns, linear
regression R-squared, RSI divergence, Schaff Trend Cycle, Heikin Ashi, Nasdaq intermarket filter, Elder Impulse /
Elder Ray, Williams Alligator / Awesome Oscillator, KAMA / McGinley Dynamic, Random Walk Index, Even Better Sinewave
(none passed), Parabolic SAR (#53), variance ratio (#63), True Strength Index (#65) and UT Bot / Range Filter (#70)
(each of these four had at least one setting pass on thin evidence). Do not repeat them. Several hundred settings have
been scored on the same year of data, so some are expected to pass by chance.

## Session range: Asian range and London opening hour as an entry gate or exit (`bot_config/session_range/`, 2026-12-08)

Mid prices on 15m bars. Range = high/low of 00:00-07:00 UTC (`asia`) or 07:00-08:00 UTC (`london`), fixed UTC, used from
the window's end to the end of that UTC day. Buy side shown, sell mirrors it, using the last closed bar: `below` = reduce
a buy while the close is under the range low; `above` = while it is over the range high; `inside` = while it is inside the
range; `unswept` = while the range low has not been traded through yet; `wide` / `narrow` = reduce either side when the
range is / is not wider than the median of the previous 20; `half` = half size, `skip` = no trade; `exit` = close a long
at the 15m close that has just crossed below the range low (SL and TP stay). Grid: 2 windows x (6 modes x 2 sizes + 1
exit) = 26, whole grid, repo engine only (TradingView and Trader_MCP not used). Net figures are dollars. The ICT study
used the Asian range for sweep entries; this is the first use here as a filter on the default bot.

| Setting | Tune median | Held-out | Held-out max DD % | Starts beat | Folds beat | Folds (net $) | Trades tune/held | Pass |
|---|---|---|---|---|---|---|---|---|
| default | 1,440 | 639 | 17.51 | - | - | 533 / 478 / 421 / 183 | 288/128 | - |
| asia below_half | 928 | 379 | 18.45 | 0/7 | 1/4 | 275 / 480 / 240 / 75 | 143/110 | no |
| asia below_skip | 843 | 256 | 18.9 | 0/7 | 1/4 | 144 / 558 / 204 / 69 | 133/80 | no |
| asia above_half | 818 | 534 | 16.81 | 0/7 | 0/4 | 376 / 195 / 387 / 153 | 277/127 | no |
| asia above_skip | 770 | 480 | 17.18 | 0/7 | 0/4 | 274 / 114 / 352 / 137 | 269/120 | no |
| asia inside_half | 896 | 518 | 18.16 | 0/7 | 0/4 | 524 / 421 / 388 / 171 | 245/119 | no |
| asia inside_skip | 1,075 | 461 | 17.02 | 0/7 | 0/4 | 402 / 313 / 369 / 124 | 192/92 | no |
| asia unswept_half | 925 | 372 | 17.95 | 0/7 | 0/4 | 382 / 389 / 286 / 110 | 262/121 | no |
| asia unswept_skip | 606 | 206 | 17.59 | 0/7 | 0/4 | 312 / 215 / 252 / 13 | 189/96 | no |
| asia wide_half | 807 | 362 | 18.45 | 0/7 | 0/4 | 229 / 453 / 266 / 125 | 168/115 | no |
| asia wide_skip | 788 | 144 | 18.96 | 0/7 | 1/4 | 167 / 517 / 190 / 27 | 137/87 | no |
| asia narrow_half | 1,085 | 452 | 16.37 | 0/7 | 0/4 | 485 / 341 / 346 / 106 | 273/112 | no |
| asia narrow_skip | 931 | 301 | 17.44 | 0/7 | 0/4 | 484 / 339 / 310 / 2 | 185/70 | no |
| asia exit | 1,218 | 508 | 16.07 | 0/7 | 1/4 | 543 / 382 / 295 / 181 | 290/130 | no |
| london below_half | 992 | 404 | 17.34 | 0/7 | 1/4 | 417 / 509 / 191 / 162 | 229/103 | no |
| london below_skip | 287 | 164 | 18.06 | 0/7 | 1/4 | 350 / 716 / 86 / 130 | 122/62 | no |
| london above_half | 735 | 530 | 16.83 | 0/7 | 0/4 | 352 / 305 / 383 / 153 | 272/127 | no |
| london above_skip | 670 | 510 | 17.36 | 0/7 | 0/4 | 174 / 36 / 353 / 140 | 263/119 | no |
| london inside_half | 1,508 | 449 | 16.91 | 0/7 | 0/4 | 508 / 374 / 324 / 113 | 284/125 | no |
| london inside_skip | 1,565 | 479 | 15.65 | 0/7 | 2/4 | 538 / 493 / 366 / 121 | 271/117 | no |
| london unswept_half | 998 | 516 | 16.73 | 0/7 | 0/4 | 315 / 378 / 405 / 111 | 278/127 | no |
| london unswept_skip | 840 | 528 | 15.24 | 0/7 | 0/4 | 319 / 322 / 409 / 97 | 265/120 | no |
| london wide_half | 643 | 226 | 16.67 | 0/7 | 0/4 | 317 / 163 / 168 / 52 | 168/112 | no |
| london wide_skip | 474 | 52 | 16.57 | 0/7 | 0/4 | 147 / 34 / 85 / -7 | 134/81 | no |
| london narrow_half | 1,319 | 464 | 16.98 | 0/7 | 2/4 | 431 / 517 / 283 / 198 | 142/112 | no |
| london narrow_skip | 1,643 | 369 | 16.95 | 0/7 | 1/4 | 289 / 715 / 234 / 102 | 191/78 | no |
| london exit | 1,396 | 631 | 17.05 | 0/7 | 2/4 | 543 / 409 / 431 / 169 | 287/128 | no |

Verdict: **FAIL, 0 of 26 pass.** The default is unchanged and nothing was added to `src/`.

- No setting made more than the default on the full held-out window, and none beat it on any of the 7 held-out starts.
- `london exit` was closest held-out ($631 against $639), but made less on tune ($1,396 against $1,440) and beat 2/4 folds.
- `london narrow_skip` ($1,643), `london inside_skip` ($1,565) and `london inside_half` ($1,508) beat the default on tune
  only; held-out they made $369, $479 and $449.

Reproduce: `PYTHONPATH=src python3 reports/strategy_loop/bot_config/session_range/run_session_range.py` (a few minutes on
2 cores; raw numbers in `session_range.json`). The script checks that range values do not change when later bars are removed.
