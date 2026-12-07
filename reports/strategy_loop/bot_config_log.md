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
Not tried yet (ideas): Vortex, Fisher Transform, Hull MA slope, Squeeze Momentum, Chandelier exit, QQE, StochRSI, Williams %R.

## 2. Vortex(14) and Hull MA(21) slope directional gates (`bot_config/vortex_hma/`)

Gate on 15m entries from the last closed 15m or 1h bar: a buy needs Vortex VI+ > VI- (or HMA(21) above its value 3 bars ago),
a sell needs the opposite; otherwise skip or half size. 8 settings, whole grid (tune median / held-out / starts beat / folds beat),
default = 1,440 / 639:

| Gate | Skip | Half |
|---|---|---|
| Vortex 15m | -160 / 95 / 0/7 / 0/4 | -81 / 209 / 0/7 / 0/4 |
| Vortex 1h | 366 / 334 / 0/7 / 0/4 | 555 / 387 / 0/7 / 0/4 |
| HMA slope 15m | 4 / 309 / 0/7 / 1/4 | 400 / 425 / 0/7 / 1/4 |
| HMA slope 1h | 372 / -13 / 0/7 / 0/4 | 635 / 192 / 0/7 / 0/4 |

Verdict: **FAIL, all 8 far below the default** on every test. The default's profit leans on counter-trend (half-size) reversions,
so with-trend direction gates remove the edge. Default unchanged. Raw: `bot_config/vortex_hma/vortex_hma.json`.
Not tried yet: Fisher Transform, Squeeze Momentum, Chandelier exit, QQE, StochRSI, Williams %R.
