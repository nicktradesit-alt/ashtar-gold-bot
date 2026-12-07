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
