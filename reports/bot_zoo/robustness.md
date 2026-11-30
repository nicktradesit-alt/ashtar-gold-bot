# Robustness check (backtest only)

Gold M5 bid/ask, one year, $2,000 start, $7 per lot round trip unless stated. Start dates are 30 days apart; each run keeps the earlier data for indicator warm-up.

## default_1h4h

Full year: 404 trades, net $528.3, win rate 66.6%, avg R 0.073, profit factor 1.08, max drawdown 16.86%, 61.5% of months profitable (worst month -9.0%).

**Start dates:** profitable from 7 of 7 starts, median $600.81.

| Start | Trades | Net $ | Max DD % | Halted |
|---|---|---|---|---|
| data start | 404 | 528.3 | 16.86 | no |
| 2025-12-09 | 398 | 728.77 | 18.49 | no |
| 2026-01-08 | 333 | 600.81 | 17.48 | no |
| 2026-02-07 | 284 | 617.13 | 17.45 | no |
| 2026-03-09 | 258 | 600.34 | 17.48 | no |
| 2026-04-08 | 197 | 12.39 | 16.92 | no |
| 2026-05-08 | 222 | 742.55 | 17.81 | no |

**Costs:** $7/lot: $528.3 (DD 16.86%), $10/lot: $49.83 (DD 21.5%), $14/lot: $-201.79 (DD 21.98%)

**Neighbours** (1 of 2 profitable):

| Variant | Trades | Net $ | Max DD % |
|---|---|---|---|
| default_1h4h [target_scale=0.9] | 292 | -241.74 | 19.7 |
| default_1h4h [target_scale=1.1] | 274 | 8.27 | 22.53 |

## ashtar_v2

Full year: 481 trades, net $2314.69, win rate 67.8%, avg R 0.071, profit factor 1.19, max drawdown 17.17%, 76.9% of months profitable (worst month -11.78%).

**Start dates:** profitable from 7 of 7 starts, median $1428.58.

| Start | Trades | Net $ | Max DD % | Halted |
|---|---|---|---|---|
| data start | 481 | 2314.69 | 17.17 | no |
| 2025-12-09 | 454 | 2212.12 | 20.23 | no |
| 2026-01-08 | 405 | 2309.39 | 17.19 | no |
| 2026-02-07 | 349 | 1428.58 | 21.21 | no |
| 2026-03-09 | 302 | 1214.49 | 19.11 | no |
| 2026-04-08 | 273 | 902.35 | 20.62 | no |
| 2026-05-08 | 233 | 902.46 | 20.62 | no |

**Costs:** $7/lot: $2314.69 (DD 17.17%), $10/lot: $2234.0 (DD 17.47%), $14/lot: $1624.38 (DD 20.63%)

**Neighbours** (4 of 4 profitable):

| Variant | Trades | Net $ | Max DD % |
|---|---|---|---|
| ashtar_v2 [near_touch_atr=0.15] | 386 | 711.71 | 18.12 |
| ashtar_v2 [near_touch_atr=0.25] | 481 | 1006.14 | 21.15 |
| ashtar_v2 [target_scale=0.9] | 472 | 872.86 | 19.47 |
| ashtar_v2 [target_scale=1.1] | 454 | 1342.83 | 19.66 |

## ashtar_v2_safer

Full year: 460 trades, net $1642.0, win rate 67.4%, avg R 0.077, profit factor 1.2, max drawdown 15.36%, 69.2% of months profitable (worst month -9.62%).

**Start dates:** profitable from 7 of 7 starts, median $898.06.

| Start | Trades | Net $ | Max DD % | Halted |
|---|---|---|---|---|
| data start | 460 | 1642.0 | 15.36 | no |
| 2025-12-09 | 434 | 1688.35 | 15.33 | no |
| 2026-01-08 | 380 | 1592.21 | 15.57 | no |
| 2026-02-07 | 328 | 810.17 | 14.57 | no |
| 2026-03-09 | 284 | 895.17 | 14.53 | no |
| 2026-04-08 | 268 | 784.46 | 14.62 | no |
| 2026-05-08 | 231 | 898.06 | 12.99 | no |

**Costs:** $7/lot: $1642.0 (DD 15.36%), $10/lot: $1614.54 (DD 15.5%), $14/lot: $1583.09 (DD 13.22%)

**Neighbours** (4 of 4 profitable):

| Variant | Trades | Net $ | Max DD % |
|---|---|---|---|
| ashtar_v2_safer [near_touch_atr=0.15] | 437 | 1588.74 | 13.67 |
| ashtar_v2_safer [near_touch_atr=0.25] | 452 | 641.12 | 17.57 |
| ashtar_v2_safer [target_scale=0.9] | 463 | 1359.35 | 14.7 |
| ashtar_v2_safer [target_scale=1.1] | 450 | 1866.14 | 16.51 |

## ashtar_v2_target

Full year: 442 trades, net $1919.2, win rate 64.7%, avg R 0.089, profit factor 1.17, max drawdown 17.3%, 69.2% of months profitable (worst month -12.65%).

**Start dates:** profitable from 7 of 7 starts, median $1387.78.

| Start | Trades | Net $ | Max DD % | Halted |
|---|---|---|---|---|
| data start | 442 | 1919.2 | 17.3 | no |
| 2025-12-09 | 388 | 1280.23 | 17.9 | no |
| 2026-01-08 | 348 | 1303.28 | 17.8 | no |
| 2026-02-07 | 306 | 1288.09 | 18.72 | no |
| 2026-03-09 | 280 | 1994.78 | 18.59 | no |
| 2026-04-08 | 261 | 1754.68 | 17.71 | no |
| 2026-05-08 | 225 | 1387.78 | 16.72 | no |

**Costs:** $7/lot: $1919.2 (DD 17.3%), $10/lot: $1978.08 (DD 18.54%), $14/lot: $1888.24 (DD 17.68%)

**Neighbours** (2 of 2 profitable):

| Variant | Trades | Net $ | Max DD % |
|---|---|---|---|
| ashtar_v2_target [target_scale=1.1] | 437 | 1167.23 | 18.04 |
| ashtar_v2_target [target_scale=1.3] | 364 | 789.57 | 17.27 |

One year of history only. Passing these checks makes a bot worth shadow-testing, not proven.
