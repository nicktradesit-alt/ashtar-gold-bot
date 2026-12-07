# Bot reconfiguration log (indicator experiments on the default NWE bot)

Backtest only; no orders sent. One experiment per run. Protocol: gold M5 bid/ask (Dukascopy) aggregated to 15m, $2,000,
$7/lot round trip, tune Nov 9 2025 - Jul 9 2026 (median of 7 starts), held-out Jul 9 - Nov 8 2026 (7 starts), 4
walk-forward test folds. Pass = beats the default on tune median, held-out, >=5/7 held-out starts and >=3/4 folds.
Engine: `reports/ema_grid/engine.py` with `entry_gate`. Default baseline: tune +$1,440, held-out +$639, folds
[533, 478, 421, 183], full year +$2,953 (matches reports/ribbon_study). Backtests only, not forecasts.
Already covered elsewhere: EMA ribbon, Supertrend, RSI, Keltner, TWAP, ADX, ICT, ML filter, momentum/falling knife.

## 1. Kaufman efficiency ratio and Choppiness Index as regime gates - FAIL (Dec 7 2026)

Code and raw results: `reports/strategy_loop/bot_config/regime_er_chop/` (`run_regime.py`, `regime.json`).
Indicators on closed 15m and 1h mid bars (value for entry bar T uses bars closed by T). Each rule run as "skip" and "half size".

Grid (12 rules x 2 modes = 24; whole grid reported, all run through held-out and folds):
- skip when |ER(20)| >= 0.3 / 0.5 (trend too clean to fade), on 15m and 1h
- skip when Choppiness(14) <= 38.2 / 50 (trending), on 15m and 1h
- skip fading a very efficient move: buys when ER(10) <= -0.5 / -0.7, sells when ER(10) >= +0.5 / +0.7, on 15m and 1h

| Rule (mode) | Tune median | Held-out | Starts beaten | Folds beaten | Full year |
|---|---|---|---|---|---|
| default | +1,440 | +639 | | | +2,953 |
| 15m ER20<0.3 skip / half | 893 / 923 | 253 / 365 | 0 / 0 | 1 / 1 | 100 / 1,832 |
| 15m ER20<0.5 skip / half | 1,321 / 1,189 | 470 / 614 | 0 / 2 | 0 / 1 | 2,510 / 2,499 |
| 1h ER20<0.3 skip / half | 738 / 922 | 522 / 515 | 1 / 0 | 0 / 0 | 1,512 / 1,969 |
| 1h ER20<0.5 skip / half | 900 / 1,162 | 490 / 517 | 1 / 0 | 1 / 1 | 743 / 2,407 |
| 15m CHOP>38.2 skip / half | 976 / 1,283 | 519 / 596 | 0 / 0 | 1 / 1 | 536 / 2,116 |
| 15m CHOP>50 skip / half | 700 / 851 | 237 / 366 | 0 / 0 | 0 / 0 | 1,108 / 1,600 |
| 1h CHOP>38.2 skip / half | 977 / 992 | 604 / 605 | 3 / 1 | 2 / 1 | 2,111 / 2,081 |
| 1h CHOP>50 skip / half | 1,072 / 1,189 | 352 / 474 | 0 / 0 | 0 / 0 | 1,662 / 2,107 |
| 15m fade ER10 0.5 skip / half | 578 / 769 | 719 / 739 | 1 / 1 | 2 / 2 | 1,559 / 1,807 |
| 15m fade ER10 0.7 skip / half | 1,102 / 1,058 | 716 / 696 | 5 / 5 | 3 / 2 | 2,366 / 2,321 |
| 1h fade ER10 0.5 skip / half | 1,563 / 1,572 | 360 / 396 | 0 / 0 | 1 / 1 | 2,480 / 2,689 |
| 1h fade ER10 0.7 skip / half | 1,502 / 1,370 | 460 / 494 | 0 / 0 | 1 / 0 | 2,851 / 2,807 |

Verdict: **no rule passes.** The two 1h fade-ER rules beat the default in tune (+1,501 to +1,572) but lose held-out
(+360 to +494) and most starts. The 15m fade-ER 0.7 rules beat the held-out run and 5/7 starts (and 3/4 folds for
skip) but lose most of the tune profit (+1,058 to +1,102 vs +1,440), the same pattern as the earlier falling-knife
test: the bot makes its money buying sharp dips. Trend-strength gates (ER, Choppiness) cut profit in tune and held-out
alike. Engine default unchanged; nothing implemented.

### 1b. Same idea, second grid (a later run that did not see 1 first) - FAIL (Dec 7 2026)

Code and raw results: `bot_config/regime_er_chop_v2/` (`run.py`, `results.json`). 32 settings: ER(n) and Choppiness(n),
n in {14, 28}, 15m and 1h, thresholds ER 0.30/0.45 and CHOP 38.2/50, skip or half size. Same baseline and protocol.
**0 of 32 pass.** Only ER(28) 15m >0.45 skip beat the default in tune (+1,514) but made +536 held-out, 2/7 starts, 2/4 folds.
ER(14) 15m >0.45 skip had the best held-out (+818, 7/7 starts, 3/4 folds) but tune only +164. ER(28) 1h >0.30 skip:
tune +1,315, held-out +683, 6/7 starts, 2/4 folds, still fails tune and folds. All Choppiness settings lost.
Conclusion matches 1: regime gates of this kind are exhausted; do not retry other ER/CHOP thresholds.
Next untried ideas: Fisher Transform, Hull MA slope, Stochastic RSI, QQE, Vortex, Chandelier exit as a stop.
