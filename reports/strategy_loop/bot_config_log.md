# Default-bot reconfiguration log (indicator gates on the NWE snapshot-band bot)

Backtests only; no orders sent. Protocol: Dukascopy XAUUSD bid/ask, $2,000, $7/lot round trip, tune Nov 9 2025 - Jul 9 2026
(median of 7 starts), held-out Jul 9 - Nov 8 2026 (7 starts), 4 walk-forward test folds. Pass = beats the default on tune,
held-out, >=5/7 starts and >=3/4 folds. Default (hour block in) = tune +$1,440, held-out +$639, folds
[533, 478, 421, 183]. Harness: `reports/ema_grid/engine.py` with `entry_gate`. Nothing below is a winner unless marked PASS.

## 1. Choppiness Index and Kaufman Efficiency Ratio regime gates (`bot_config/chop_er/`)

Gate on 15m entries, values from bars closed before the entry bar. "Trending" = CHOP below a threshold or ER above one
(the bot is a band-reversion bot, so trending regimes were hypothesised to hurt). Weight 0 = skip, 0.5 = half size.
Also the opposite hypothesis (skip CHOP14 > 61.8). 18 settings, whole grid (tune / held-out / starts beat / folds beat):

| Feature, trending if | Skip: tune / held / starts / folds | Half: tune / held / starts / folds |
|---|---|---|
| CHOP14 < 38.2 | 976 / 519 / 0/7 / 1/4 | 1283 / 596 / 0/7 / 1/4 |
| CHOP14 < 45 | 549 / 1055 / 7/7 / 2/4 | 738 / 906 / 6/7 / 2/4 |
| CHOP28 < 38.2 | 1374 / 448 / 0/7 / 0/4 | 1444 / 538 / 1/7 / 0/4 |
| CHOP28 < 45 | 472 / 279 / 0/7 / 1/4 | 1157 / 443 / 0/7 / 2/4 |
| ER10 > 0.40 | 329 / 660 / 2/7 / 1/4 | 524 / 792 / 1/7 / 2/4 |
| ER10 > 0.55 | 857 / 736 / 7/7 / 3/4 | 918 / 856 / 4/7 / 2/4 |
| ER20 > 0.30 | 893 / 253 / 0/7 / 1/4 | 923 / 365 / 0/7 / 1/4 |
| ER20 > 0.45 | 1537 / 425 / 0/7 / 1/4 | 1301 / 558 / 0/7 / 1/4 |
| CHOP14 > 61.8 (choppy) | 1051 / 408 / 0/7 / 0/4 | 1439 / 548 / 0/7 / 0/4 |

Verdict: **FAIL, none pass.** The only gates that beat the default held-out (CHOP14<45, ER10>0.55) lose 50-60% of tune
profit (tune is below the default), so the held-out gain is not consistent. Tune and held-out disagree, which is the
signature of noise. Default unchanged.
Reproduce: `PYTHONPATH=src python3 reports/strategy_loop/bot_config/chop_er/run_chop_er.py`; raw output `chop_er.json`.

## 2. Squeeze Momentum (TTM-style) and Hull MA slope gates (`bot_config/squeeze_hma/`)

Same harness and gate mechanics as study 1 (15m, indicator values from bars closed before the entry bar; weight 0 = skip,
0.5 = half size). Squeeze = Bollinger(20, 2) inside Keltner(20, 1.5 x SMA of true range); momentum = linreg(20) of close minus the
average of the Donchian midline and SMA20. HMA21 slope is in ATR14 per bar. 10 settings, whole grid
(tune / held-out / starts beat / folds beat; default is 1,440 / 639 / folds [533, 478, 421, 183]):

| Rule | Skip | Half |
|---|---|---|
| Squeeze on | 1745 / 658 / 7/7 / 1/4 | 1120 / 601 / 0/7 / 1/4 |
| Momentum still moving against the trade (buy: falling) | 140 / 21 / 0/7 / 0/4 | 541 / 269 / 0/7 / 0/4 |
| Momentum same sign as the trade's wrong side (buy while <0) | 14 / 326 / 0/7 / 1/4 | 129 / 458 / 0/7 / 0/4 |
| HMA21 slope against the fade > 0.10 ATR | 218 / 213 / 0/7 / 0/4 | 527 / 391 / 0/7 / 0/4 |
| HMA21 slope against the fade > 0.25 ATR | 521 / 360 / 0/7 / 0/4 | 676 / 425 / 0/7 / 0/4 |

Verdict: **FAIL, none pass.** Momentum and HMA-slope gates remove good trades (every one is worse than the default on tune
and held-out): the bot's profitable entries are the ones that fade a move, so confirming momentum or trend hurts. Skipping
entries during a squeeze beat the default on tune (+$305), held-out (+$19) and all 7 held-out starts, but only 1 of 4 folds, and
the held-out gain is small enough to be noise. Lead worth one follow-up only with a different squeeze definition fixed in advance
(do not tune on this result). Default unchanged, no engine change.
Reproduce: `PYTHONPATH=src python3 reports/strategy_loop/bot_config/squeeze_hma/run_sq.py`; raw output `squeeze_hma.json`.
Not tried yet (ideas): Vortex, Fisher Transform, Chandelier exit, QQE, StochRSI, Williams %R.

## 3. Stochastic RSI, Williams %R and Vortex gates (`bot_config/osc/`, 2026-12-07)

Same harness (15m, values from bars closed before the entry bar; weight 0 = skip, 0.5 = half). Stretched = oversold for a
buy (StochRSI(14,14,3) or Williams %R below lvl; sell mirrored). `require` = trade only when stretched; `avoid` = skip/half
when stretched. Vortex: "against" = VI- > VI+ for a buy (mirror for a sell). 20 settings, whole grid
(default 1,440 / 639 / folds [533, 478, 421, 183]). A first run had a NaN bug in StochRSI (it returned no signal); it was fixed
and the whole grid re-run, the table is from the fixed run.

| Gate | Tune median | Held-out | Starts beat | Folds beat |
|---|---|---|---|---|
| stochrsi n14 lvl20 require_skip | 607 | 76 | 0/7 | 0/4 |
| stochrsi n14 lvl20 require_half | 563 | 394 | 0/7 | 0/4 |
| stochrsi n14 lvl20 avoid_skip | 777 | 389 | 0/7 | 1/4 |
| stochrsi n14 lvl20 avoid_half | 857 | 398 | 0/7 | 0/4 |
| stochrsi n14 lvl30 require_skip | 1527 | 162 | 0/7 | 0/4 |
| stochrsi n14 lvl30 require_half | 951 | 407 | 0/7 | 0/4 |
| stochrsi n14 lvl30 avoid_skip | 471 | 400 | 0/7 | 0/4 |
| stochrsi n14 lvl30 avoid_half | 578 | 516 | 0/7 | 0/4 |
| willr n14 lvl20 require_skip | 1453 | -118 | 0/7 | 0/4 |
| willr n14 lvl20 require_half | 1710 | 410 | 0/7 | 0/4 |
| willr n14 lvl20 avoid_skip | -221 | 200 | 0/7 | 0/4 |
| willr n14 lvl20 avoid_half | -133 | 545 | 0/7 | 0/4 |
| willr n28 lvl20 require_skip | 551 | 327 | 1/7 | 1/4 |
| willr n28 lvl20 require_half | 901 | 502 | 0/7 | 0/4 |
| willr n28 lvl20 avoid_skip | -130 | 88 | 0/7 | 0/4 |
| willr n28 lvl20 avoid_half | 358 | 268 | 0/7 | 0/4 |
| vortex n14 lvl0 against_skip | -160 | 95 | 0/7 | 0/4 |
| vortex n14 lvl0 against_half | -81 | 209 | 0/7 | 0/4 |
| vortex n28 lvl0 against_skip | 334 | 148 | 0/7 | 0/4 |
| vortex n28 lvl0 against_half | 484 | 316 | 0/7 | 0/4 |

Verdict: **FAIL, none pass.** Three settings beat the default on tune (willr14 require skip/half, stochrsi30 require skip) but
lose held-out and win 0/7 starts and 0/4 folds. Requiring an already-stretched oscillator removes held-out winners; avoiding
stretch removes the bot's core fade entries. Vortex trend-against gates cut trade count sharply and lose everywhere. Default
unchanged. Not tried yet: Fisher Transform, Chandelier exit, QQE, 1h-timeframe oscillator gates.

## 4. Fisher Transform and Donchian range-position gates (`bot_config/fisher_donchian/`, 2026-12-07)

Same harness (15m, values from bars closed before the entry bar; weight 0 = skip, 0.5 = half). Fisher Transform on the
hl2 midpoint (n=9 or 18, standard 0.66/0.67 smoothing; a first run doubled the 0.66 term, found in review and re-run, table is from the fixed run); stretched = Fisher below -1.5 for a buy, above +1.5 for a sell.
Donchian position = (close - low_n) / (high_n - low_n) for n=20 or 50; stretched = below 0.2 for a buy, above 0.8 for a sell.
`require` = trade only when stretched; `avoid` = skip/half when stretched. 16 settings, whole grid, engine backtest only
(TradingView and Trader_MCP were not used). Default: tune 1,440 / held-out 639 / folds [533, 478, 421, 183].

| Gate | Tune median | Held-out | Starts beat | Folds beat |
|---|---|---|---|---|
| fisher9 require_skip | 757 | 322 | 0/7 | 0/4 |
| fisher9 require_half | 860 | 373 | 0/7 | 0/4 |
| fisher9 avoid_skip | 831 | 429 | 0/7 | 1/4 |
| fisher9 avoid_half | 834 | 433 | 0/7 | 0/4 |
| fisher18 require_skip | 213 | 261 | 0/7 | 0/4 |
| fisher18 require_half | 687 | 429 | 0/7 | 1/4 |
| fisher18 avoid_skip | 1006 | 288 | 0/7 | 1/4 |
| fisher18 avoid_half | 1153 | 396 | 0/7 | 1/4 |
| donch20 require_skip | 786 | -59 | 0/7 | 1/4 |
| donch20 require_half | 842 | 446 | 0/7 | 1/4 |
| donch20 avoid_skip | 428 | 171 | 0/7 | 0/4 |
| donch20 avoid_half | 408 | 479 | 0/7 | 0/4 |
| donch50 require_skip | 335 | 246 | 0/7 | 0/4 |
| donch50 require_half | 699 | 409 | 0/7 | 0/4 |
| donch50 avoid_skip | -63 | 250 | 0/7 | 0/4 |
| donch50 avoid_half | 785 | 497 | 0/7 | 1/4 |

Verdict: **FAIL, none pass.** Every setting is below the default on tune and held-out. Both "require stretched" and "avoid
stretched" cost profit, the same pattern as StochRSI and Williams %R: the default's own band-touch already captures the
stretch, and a second stretch measure only removes trades. Default unchanged, no engine change.
Reproduce: `PYTHONPATH=src python3 reports/strategy_loop/bot_config/fisher_donchian/run_fd.py`; raw output `fisher_donchian.json`.
Not tried yet: Chandelier exit as a stop/exit change (needs engine support), QQE, ZLEMA, 1h-timeframe oscillator gates.
