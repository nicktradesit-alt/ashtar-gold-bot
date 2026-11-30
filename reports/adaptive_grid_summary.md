# Adaptive / 2h bias / NY-open / risk-progression grid

Data: Dukascopy XAUUSD bid/ask, $2,000 start, entries 2025-11-09 through 2026-11-08.
20,968 complete 15m bars (4 incomplete dropped). 5,236 complete 1h bars (10 dropped).
2,502 complete 2h bars (237 incomplete UTC 2h buckets dropped, not filled — session
gaps at week edges make 2h buckets miss bars more often than 1h).
No orders, no broker. Split: independent $2,000 restarts at 2026-05-10 00:00 UTC.
$7/lot is an assumed round-turn commission, not a GatesFX quote.

Engine defaults are now the winning setup from the EMA-timeframe study, with the
halt moved from 25% to 27%. Other ideas are options; none was promoted to default
(see below). Tests: 102 passed. Script: reports/run_adaptive_grid.py -> adaptive_grid.json.

## What the default changed

| Setting | Previous backtest default | New default |
|---|---|---|
| Entries | 15m | 15m (unchanged) |
| NWE band multiplier | 3.0 | **2.5** |
| Counter-trend touches | skip | **half size** |
| EMA confluence | off | **E2 (25>50>100 buys, reverse sells) on closed 1h bars** |
| Risk per trade | 2.5% | **3.5%** |
| Trailing peak halt | 25% | **27%** |
| Half-risk after 12.5% peak drop | off | **on** |
| Higher-timeframe bias | closed 1h+4h HyperTrend | **unchanged (1h+4h)** |

The $100 risk-profile proposal (2.5% / 25%) in risk_profile.py is unchanged.
Pass LEGACY_SNAPSHOT_OPTIONS to restore the older snapshot backtest rules.

Reproduction: the new default matches the earlier 15m / m2.5 / CT-half / E2-1h /
3.5% / 25% / half-on row exactly (340 trades, +$2,371.48, 18.82% DD). Widening
the halt to 27% did not change this year's path, because drawdown never reached 25%.

## Main table (3.5% / 27% / half-risk ON unless noted)

| Variant | Trades (W/L) | WR | Net | Max DD | PF | Halted | Max LS | Worst loss | $7/lot | H1 | H2 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| **default (new)** | 340 (236/104) | 69.4% | **+$2,371 (+118.6%)** | 18.8% ($1,002) | 1.31 | no | 4 | −$506 | +$2,330 | +$2,136 (176, 14.5%) | −$23 (148, 18.6%) |
| halt 25% check | 340 (236/104) | 69.4% | +$2,371 | 18.8% | 1.31 | no | 4 | −$506 | +$2,330 | same | same |
| 1h+2h bias | 343 (238/105) | 69.4% | +$2,240 | 19.0% ($923) | 1.28 | no | 4 | −$506 | +$2,053 | +$2,245 | **+$6** |
| 2h only | 350 (245/105) | 70.0% | +$2,179 | 20.2% | 1.25 | no | 4 | −$506 | +$2,152 | +$2,360 | −$174 |
| dynamic vol (high ATR→1h+2h) | 344 (239/105) | 69.5% | +$2,168 | 19.8% | 1.28 | no | 4 | −$506 | +$1,999 | +$2,376 | −$365 |
| dynamic ema-stack / agree | 347 (240/107) | 69.2% | +$2,263 | 19.7% ($1,015) | 1.26 | no | 4 | −$569 | +$1,972 | +$2,467 | **+$62** |
| skip 9:30–10:00 ET | 327 (228/99) | 69.7% | +$1,933 | 18.8% | 1.28 | no | 4 | −$506 | +$1,944 | +$2,134 | −$40 |
| skip 8:00–10:00 ET | 268 (187/81) | 69.8% | +$1,194 | 23.0% | 1.27 | no | 7 | −$443 | +$1,175 | +$1,543 | −$325 |
| flow 9:30–10:30 (no CT) | 332 (230/102) | 69.3% | +$1,928 | 19.1% | 1.29 | no | 4 | −$506 | +$1,876 | +$2,109 | −$31 |
| flow open 15m move | 321 (223/98) | 69.5% | +$1,963 | 20.4% | 1.30 | no | 4 | −$506 | +$1,910 | +$2,010 | −$110 |
| high-vol skip CT | 300 (207/93) | 69.0% | +$1,973 | 18.8% | 1.28 | no | 4 | −$506 | +$1,797 | +$1,961 | −$55 |
| high-vol half size | 288 (198/90) | 68.8% | +$1,138 | 19.0% ($728) | 1.22 | no | 4 | **−$190** | +$1,111 | +$1,252 | **+$41** |
| high-vol wider stop (3xATR) | 299 (212/87) | 70.9% | +$1,199 | 22.7% | 1.24 | no | 4 | −$253 | +$1,180 | +$1,478 | −$36 |
| +1% after each loss, cap 6.5% | 341 (237/104) | 69.5% | +$2,495 | 19.7% ($1,076) | 1.29 | no | 4 | −$506 | **+$1,878** | +$2,193 | −$23 |
| +1% after each win, cap 6.5% | 178 (126/52) | 70.8% | +$1,960 | **27.1% ($1,470)** | 1.38 | **May 28, 2026 12:30 PM ET** | 4 | **−$1,075** | +$2,060 (also halted) | +$2,169 | −$399 |
| half risk after 2 losses | 324 (225/99) | 69.4% | +$1,831 | 20.1% | 1.28 | no | 5 | −$506 | +$1,796 | +$2,087 | **+$27** |
| half risk if equity < 20-trade MA | 260 (180/80) | 69.2% | +$1,363 | **15.0% ($591)** | 1.31 | no | 4 | −$379 | +$910 | +$1,076 | −$53 |
| combo H1 picks (ema-stack + add-after-loss) | 347 (240/107) | 69.2% | +$2,330 | 21.6% ($1,149) | 1.24 | no | 4 | −$569 | +$2,163 | +$2,426 | −$164 |
| combo conservative (vol skip CT + flow 1h + half after 2 losses) | 257 (175/82) | 68.1% | +$969 | 18.5% | 1.22 | no | 4 | −$379 | +$935 | +$1,084 | −$339 |

## Recommendations

Keep the step-1 default. The H1-tuned combo (ema-stack + add-after-loss) did **not**
beat the default on the full year (+$2,330 vs +$2,371) or on H2 (−$164 vs −$23),
and it had a larger drawdown. The pre-declared conservative combo was worse still.

- **1h+2h bias, or a dynamic switch to 1h+2h when 2h agrees with the 1h EMA stack
  (same path this year as "when 1h and 2h already agree")**: slightly less full-year
  profit, but the only bias variants with a positive independent H2 (+$6 and +$62).
  Worth keeping as options and watching on demo. $7/lot hurts the dynamic switch
  more (+$1,972 vs default +$2,330).
- **9:30 ET "go with the flow" did not help this year.** Skipping 8:00–10:00 ET was
  harmful. Skipping only 9:30–10:00, or blocking counter-trend / following the first
  15m open bar from 9:45–10:30, all cut about $400–$450 of profit and did not fix H2.
- **Do not raise risk after losses or wins.** Add-after-loss looks best before costs
  (+$2,495) but *worse* than the default after $7/lot (+$1,878 vs +$2,330) and does
  not improve H2. Add-after-win halted in May at 27% DD with a −$1,075 single loss.
- **To shrink the worst loss**, the clean levers are high-vol half size (worst loss
  −$190, H2 +$41, but profit falls to +$1,138) or the 20-trade equity-curve filter
  (DD 15%, worst −$379, profit +$1,363). Half-after-two-losses is a milder middle
  ground (H2 +$27, profit +$1,831). None of these beat the default on both profit
  and drawdown.

Caveats: most of the edge is still in Nov 2025–May 2026. Dukascopy spreads and
assumed costs, not GatesFX. Known gaps left unfilled. 2h HyperTrend has a long
warmup (same family as 4h) and many incomplete 2h buckets at session edges.
