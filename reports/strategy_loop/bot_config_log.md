# Default-bot reconfiguration log (indicators on the NWE snapshot-band bot)

Backtests only; no orders sent. Protocol: Dukascopy XAUUSD bid/ask, $2,000, $7/lot round trip, tune Nov 9 2025 - Jul 9 2026
(median of 7 starts), held-out Jul 9 - Nov 8 2026 (7 starts), 4 walk-forward test folds. Pass = beats the default on tune,
held-out, >=5/7 starts and >=3/4 folds. A backtest pass is not evidence that a setting will do the same in future.

**Before picking an experiment, also check the open pull requests.** On Dec 7 2026, PRs #43-#56 were not yet merged, so
their entries are not in this file: Choppiness Index, Kaufman efficiency ratio, Squeeze Momentum, Hull MA slope,
Stochastic RSI, Williams %R, Vortex, Fisher Transform, Donchian position, Chandelier Exit, QQE, WaveTrend, Mass Index,
Aroon (none passed) and Parabolic SAR (#53: 1 of 20 settings passed on very thin evidence). Do not repeat them. Several
hundred settings have been scored on the same year of data, so some are expected to pass by chance.

## Average Daily Range used, as an entry gate (`bot_config/adr/`, 2026-12-07)

`used` = today's high-low so far (15m mid bars closed before the entry bar, UTC day) / ADR(n), the mean high-low of the
previous n UTC days (n = 10 or 20; days with under 48 15m bars left out). `cap` = reduce when used >= x (day already
stretched); `need` = reduce when used < x (fade only a stretched day); x = 0.75 or 1.0. `half` = half size, `skip` = no
trade. Both sides are gated alike. 16 settings, whole grid, repo engine only (TradingView and Trader_MCP not used).

| Setting | Tune median | Held-out | Held-out max DD % | Starts beat | Folds beat | Folds (net $) | Trades tune/held | Pass |
|---|---|---|---|---|---|---|---|---|
| default | 1,440 | 639 | 17.51 | - | - | 533 / 478 / 421 / 183 | 288/128 | - |
| adr10 x0.75 cap_half | -93 | 200 | 16.31 | 0/7 | 0/4 | 352 / 272 / 107 / 183 | 126/104 | no |
| adr10 x0.75 cap_skip | -75 | 66 | 13.48 | 0/7 | 0/4 | 202 / 234 / -22 / 159 | 106/76 | no |
| adr10 x0.75 need_half | 791 | 521 | 12.93 | 0/7 | 1/4 | 211 / 358 / 421 / -11 | 266/121 | no |
| adr10 x0.75 need_skip | 695 | 450 | 10.92 | 0/7 | 1/4 | 25 / 234 / 430 / 39 | 149/57 | no |
| adr10 x1.00 cap_half | 842 | 523 | 18.21 | 0/7 | 0/4 | 239 / 470 / 352 / 174 | 173/110 | no |
| adr10 x1.00 cap_skip | 5 | 480 | 17.58 | 1/7 | 1/4 | 170 / 569 / 314 / 174 | 147/105 | no |
| adr10 x1.00 need_half | 784 | 253 | 10.38 | 0/7 | 0/4 | 316 / 151 / 175 / 30 | 252/115 | no |
| adr10 x1.00 need_skip | 831 | 72 | 7.14 | 0/7 | 0/4 | 260 / 41 / 55 / 39 | 86/26 | no |
| adr20 x0.75 cap_half | 333 | 196 | 16.34 | 0/7 | 0/4 | 245 / 309 / 103 / 183 | 218/104 | no |
| adr20 x0.75 cap_skip | -140 | -1 | 13.87 | 0/7 | 0/4 | 102 / 331 / -78 / 159 | 119/75 | no |
| adr20 x0.75 need_half | 1,155 | 516 | 13.74 | 0/7 | 1/4 | 234 / 307 / 431 / -11 | 279/118 | no |
| adr20 x0.75 need_skip | 1,183 | 461 | 10.87 | 0/7 | 1/4 | 195 / 141 / 441 / 39 | 149/58 | no |
| adr20 x1.00 cap_half | 500 | 495 | 18.45 | 0/7 | 0/4 | 320 / 475 / 327 / 174 | 202/107 | no |
| adr20 x1.00 cap_skip | -82 | 460 | 17.7 | 0/7 | 1/4 | 320 / 556 / 277 / 174 | 151/101 | no |
| adr20 x1.00 need_half | 663 | 267 | 11.52 | 0/7 | 0/4 | 269 / 144 / 212 / 28 | 260/120 | no |
| adr20 x1.00 need_skip | 791 | 80 | 6.84 | 0/7 | 0/4 | 191 / 54 / 52 / 50 | 93/30 | no |

Verdict: **FAIL, 0 of 16 pass.** The default is unchanged and nothing was added to `src/`.

- Every setting is below the default on both the tune median and the held-out run.
- Capping entries once the day has travelled far (`cap`) is the worse direction on tune (-$140 to $842 vs $1,440).
- `need_skip` at x = 1.0 has the lowest held-out drawdown (about 7% vs 17.5%) but takes only 26-30 held-out trades and
  nets $72-80 vs $639, so it is not a pass.

Reproduce: `PYTHONPATH=src python3 reports/strategy_loop/bot_config/adr/run_adr.py` (about 12 minutes on 2 cores); raw
output `adr.json`.
