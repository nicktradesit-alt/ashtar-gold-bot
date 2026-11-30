# E2 EMA timeframe compare: 15m vs 30m vs 1h

Fixed variant: 15-minute entries, NWE multiplier 2.5, counter-trend half-size,
E2 stack (buy only if EMA25>EMA50>EMA100, sell only if reversed). Half-risk ON.
EMAs from the last *closed* bar of each timeframe. Incomplete 30m/1h buckets dropped.

Data: Dukascopy XAUUSD bid/ask, $2,000 start, entries from 2025-11-09 through 2026-11-08.
20,968 complete 15m bars (4 incomplete dropped). 10,481 complete 30m bars (6 incomplete
dropped). 5,236 complete 1h bars (10 incomplete dropped). No orders, no broker.

Split: independent $2,000 restarts. H1 entries before 2026-05-10 00:00 UTC;
H2 entries from that stamp. Commission is an assumed $7/lot round turn, not a GatesFX quote.

Script: reports/run_ema_tf_compare.py -> reports/ema_tf_compare.json
30m EMA source added to run_bidask_backtest (ema_source="30m"); aggregate_closed also
accepts 30-minute buckets. Tests in tests/test_ema_counter_trend_options.py. 94 passed.

## Main profile: 3.5% risk / 25% trailing halt / half-risk ON

| EMA TF | Trades (W/L) | WR | Net | Max DD | PF | Halted | Skips f/EMA/min/daily | Max LS | $7/lot | H1 | H2 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 15m | 142 (80/62) | 56.3% | **−$354 (−17.7%)** | 23.6% ($509) | 0.79 | no | 2/1746/229/0 | 5 | −$309 | −$268 (71 trades) | −$140 (105) |
| 30m | 283 (195/88) | 68.9% | +$1,030 (+51.5%) | 18.6% ($681) | 1.19 | no | 2/1575/62/7 | 5 | +$879 | +$1,191 (145, 74.5%) | −$44 (134, 62.7%) |
| **1h** | **340 (236/104)** | **69.4%** | **+$2,371 (+118.6%)** | **18.8% ($1,002)** | **1.31** | no | 2/1439/67/0 | 4 | **+$2,330** | +$2,136 (176, 74.4%) | −$23 (148, 64.2%) |

## 2.5% risk / 20% halt / half-on

| EMA TF | Trades (W/L) | WR | Net | Max DD | PF | Halted | $7/lot | H1 | H2 |
|---|---|---|---|---|---|---|---|---|---|
| 15m | 87 (45/42) | 51.7% | −$295 (−14.8%) | 19.4% ($409) | 0.73 | no | −$312 (halted Jul 9) | −$262 | −$129 |
| 30m | 260 (173/87) | 66.5% | +$734 (+36.7%) | 14.2% ($451) | 1.20 | no | +$673 | +$749 | −$113 |
| 1h | 280 (188/92) | 67.1% | +$967 (+48.3%) | 17.5% ($624) | 1.27 | no | +$881 | +$1,109 | **+$60** |

## 5% risk / 30% halt / half-on

| EMA TF | Trades (W/L) | WR | Net | Max DD | PF | Halted | $7/lot | H1 | H2 |
|---|---|---|---|---|---|---|---|---|---|
| 15m | 176 (104/72) | 59.1% | −$451 (−22.6%) | 30.1% ($667) | 0.82 | **Nov 3, 2026 8:45 AM ET** | −$451 | −$354 | −$356 |
| 30m | 287 (196/91) | 68.3% | +$979 (+48.9%) | 23.8% ($911) | 1.14 | no | +$895 | +$1,460 | −$244 |
| 1h | **350 (243/107)** | **69.4%** | +$3,164 (+158.2%) | 25.6% ($1,675) | 1.25 | no | +$3,059 | +$3,293 | −$89 |

1h at 5%/30% (the previously missing trade count/win rate): 350 trades, 243 wins / 107 losses, 69.43% win rate, +$3,163.62, 25.61% max DD. Not halted. $7/lot: same 350 trades, +$3,059.25, 25.77% DD.

## Which EMA timeframe is best

**Closed 1-hour EMAs are best.** They take the most trades, keep a ~69% win rate, and make the most money at every risk level, with drawdown similar to 30m at 3.5% (18.8% vs 18.6%). 15-minute EMAs fail: they over-filter (1,746 EMA skips vs 1,439 on 1h), win only 51–59%, and lose money in both halves. 30-minute EMAs are a middle ground: clearly better than 15m, but about half the 1h profit at 3.5% (+$1,030 vs +$2,371) and still slightly negative in the second-half restart.

The 1h stack also has the only clearly helpful counter-trend book at 3.5% (130 trades, 71.5% wins, +$945). 30m counter-trend also helped (+$741), 15m did not (−$47).

Caveats: almost all profit is still in Nov 2025–May 2026; H2 independent restarts are about break-even or worse except 1h at 2.5% (+$60). Dukascopy spreads and assumed costs, not GatesFX. Known gaps left unfilled. 5% 1h goes slightly over a 25% drawdown cap (25.6%).
