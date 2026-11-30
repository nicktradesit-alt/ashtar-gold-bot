# Gold bot: loss / profit attribution and indicator research

**Backtest research only. No orders were sent and no broker was contacted. These are one-year backtests on one Dukascopy file under the assumptions below, not a forecast and not a live result.**

Assumptions (every number in this file):

- Data: Dukascopy XAUUSD M5 bid/ask, Nov 9 2025 – Nov 8 2026 UTC (`data/dukascopy/xauusd_m5_bidask.npz`), aggregated to 15m except the 5m-entry candidates. The file has download gaps (see its meta.json), several of them in Jul–Oct 2026.
- $2000 start; `$7/lot` round-turn commission assumption ($3.50 per side) on top of the file's spread; contract assumption 100 oz per lot, 0.01 lot min/step, 1:100 (not a GatesFX specification).
- `entry_bar_breach="stop_out"`, 27% trailing halt, half-risk soft throttle, 10% daily cap (the baseline's settings).
- Baseline = current engine default: 15m entries, NWE mult 2.5, near-touch 0.15 x ATR, E4 (EMA 25/50 on closed 1h), counter-trend half size, 3.5% risk, 1h+4h HyperTrend bias, news skip 0/+15 min.
- Indicators are computed in `ta.py` / `features.py` from closed bars only (value used for an entry on bar i comes from bars before i). The data has no traded volume, so 'VWAP' is a UTC-day TWAP of the typical price.

## Summary (backtest, assumptions below)

Where the losses come from (full year, baseline, after $7/lot):
- The payoff is lopsided: average win 0.62 R vs average loss -1.02 R, so about 62% wins are needed to break even and the baseline runs at 66.6%.
- 32 entry-bar stop-outs cost -$1,657 (~25% of losing dollars).
- UTC hours [0, 2, 8, 20]: 52 trades, -$1,180.
- Entries where the 15m Supertrend already pointed the trade's way: 103 trades, -$534 (WR 59.2%).
- Full-size with-trend entries: 253 trades, -$58, avg R +0.046.

Where the profit comes from:
- Half-size counter-trend entries: 151 trades, +$586, avg R +0.117.
- London/NY overlap 12-17 UTC: 176 trades, +$826.
- Stretched entries: 15m Supertrend against the side 301 trades +$1,062; RSI(14) 20-30 at entry 36 trades, WR 88.9%, +$526.

Out-of-sample verdict (Jul 9 – Nov 8 2026, $2,000, after $7/lot):
- Baseline +$84 at 29.2 trades/mo.
- `block-is-worst-hours` (no new entries in UTC hours [0, 2, 8, 20], chosen in-sample): +$639 at 31.9 trades/mo, OOS DD 17.5%, beats the baseline on 7/7 OOS starts and 7/7 full-year starts.
- `swing-stop-20` (stop beyond the 20-bar swing + 0.25 ATR when that is at least 0.75 ATR away, capped 3 ATR): +$328 at 33.2 trades/mo; 7/7 OOS starts.
- Most indicator filters that looked good in-sample (Supertrend-against, RSI, Keltner, TWAP, ADX) did not hold out of sample; most exits (breakeven, trailing, midline, time stops) cut winners. Full tables below.

## 1. Why the baseline wins and loses

Assumptions: Baseline = current default; full window Nov 9 2025 – Nov 8 2026 UTC; $2,000 start; $7/lot round-turn commission assumption plus file spread; stop_out accounting; Dukascopy bid/ask; contract assumption 100 oz/lot (not a GatesFX specification). Backtest only, no orders.

- 404 trades: 269 wins (gross +$7,197), 135 losses (gross -$6,669). Net +$528.
- Average win +$27 = 0.62 R; average loss -$49 = -1.02 R. The target is margin-based and sits at a median 0.57 R, so the rule needs a win rate near 62% just to break even.
- 32 trades were stopped on their entry bar (-$1,657), about a quarter of all losing dollars.
- Losers rarely went our way first: only 46 of 135 reached +0.25 R and 11 reached +0.5 R before the stop. 55 winners went at least 0.5 R against us first. So breakeven / tight-trail exits mostly cut winners. MFE / MAE use interior bars only (entry and exit bars excluded); trades held under 2 bars count 0.

### Session (UTC)

| Bucket | Trades | WR | $ after $7 | Sum R | Avg R |
|---|---:|---:|---:|---:|---:|
| Asia 00-07 UTC | 103 | 66.0% | -$117 | +5.70 | +0.055 |
| London 07-12 UTC | 47 | 63.8% | +$5 | +2.81 | +0.060 |
| London/NY overlap 12-17 UTC | 176 | 70.5% | +$826 | +21.90 | +0.124 |
| NY late 17-24 UTC | 78 | 60.3% | -$186 | -1.05 | -0.013 |

### Hour of entry (UTC)

| Bucket | Trades | WR | $ after $7 | Sum R | Avg R |
|---|---:|---:|---:|---:|---:|
| 0 | 18 | 38.9% | -$388 | -6.54 | -0.363 |
| 1 | 35 | 80.0% | +$167 | +9.48 | +0.271 |
| 2 | 12 | 41.7% | -$244 | -3.94 | -0.328 |
| 3 | 8 | 100.0% | +$204 | +4.11 | +0.513 |
| 4 | 4 | 75.0% | +$67 | +0.75 | +0.188 |
| 5 | 11 | 54.5% | -$14 | -0.95 | -0.086 |
| 6 | 15 | 73.3% | +$91 | +2.79 | +0.186 |
| 7 | 12 | 75.0% | +$108 | +2.25 | +0.188 |
| 8 | 12 | 41.7% | -$259 | -3.45 | -0.287 |
| 9 | 6 | 66.7% | +$42 | +0.50 | +0.083 |
| 10 | 2 | 50.0% | -$17 | -0.21 | -0.104 |
| 11 | 15 | 73.3% | +$131 | +3.71 | +0.247 |
| 12 | 18 | 66.7% | +$86 | +2.41 | +0.134 |
| 13 | 46 | 69.6% | +$208 | +8.43 | +0.183 |
| 14 | 51 | 66.7% | +$93 | +4.06 | +0.080 |
| 15 | 33 | 75.8% | +$129 | +3.30 | +0.100 |
| 16 | 28 | 75.0% | +$310 | +3.70 | +0.132 |
| 17 | 14 | 71.4% | +$86 | +0.26 | +0.018 |
| 18 | 9 | 44.4% | -$160 | -3.16 | -0.351 |
| 19 | 12 | 58.3% | +$23 | +1.00 | +0.083 |
| 20 | 10 | 60.0% | -$289 | -3.86 | -0.386 |
| 21 | 3 | 100.0% | +$61 | +1.34 | +0.446 |
| 22 | 14 | 64.3% | +$73 | +2.77 | +0.198 |
| 23 | 16 | 50.0% | +$20 | +0.61 | +0.038 |

### Weekday

| Bucket | Trades | WR | $ after $7 | Sum R | Avg R |
|---|---:|---:|---:|---:|---:|
| Fri | 71 | 71.8% | +$210 | +9.55 | +0.134 |
| Mon | 64 | 70.3% | +$282 | +5.68 | +0.089 |
| Sun | 17 | 47.1% | -$118 | -3.43 | -0.202 |
| Thu | 83 | 69.9% | +$429 | +12.42 | +0.150 |
| Tue | 82 | 59.8% | -$489 | -1.28 | -0.016 |
| Wed | 87 | 66.7% | +$214 | +6.42 | +0.074 |

### Month (entry)

| Bucket | Trades | WR | $ after $7 | Sum R | Avg R |
|---|---:|---:|---:|---:|---:|
| 2025-11 | 3 | 66.7% | +$81 | +1.30 | +0.432 |
| 2025-12 | 62 | 61.3% | -$122 | -0.77 | -0.012 |
| 2026-01 | 44 | 65.9% | +$204 | +4.23 | +0.096 |
| 2026-02 | 29 | 72.4% | +$129 | +2.27 | +0.078 |
| 2026-03 | 32 | 68.8% | +$14 | +2.04 | +0.064 |
| 2026-04 | 29 | 72.4% | +$26 | +3.69 | +0.127 |
| 2026-05 | 37 | 62.2% | -$149 | +1.46 | +0.040 |
| 2026-06 | 32 | 75.0% | +$92 | +5.53 | +0.173 |
| 2026-07 | 36 | 58.3% | -$83 | -1.37 | -0.038 |
| 2026-08 | 27 | 77.8% | +$172 | +7.32 | +0.271 |
| 2026-09 | 35 | 77.1% | +$469 | +7.23 | +0.207 |
| 2026-10 | 26 | 57.7% | -$56 | +0.19 | +0.007 |
| 2026-11 | 12 | 41.7% | -$250 | -3.77 | -0.314 |

### Side

| Bucket | Trades | WR | $ after $7 | Sum R | Avg R |
|---|---:|---:|---:|---:|---:|
| buy | 205 | 65.9% | +$101 | +12.42 | +0.061 |
| sell | 199 | 67.3% | +$428 | +16.94 | +0.085 |

### With vs counter to the 1h+4h HyperTrend

| Bucket | Trades | WR | $ after $7 | Sum R | Avg R |
|---|---:|---:|---:|---:|---:|
| counter-trend (half size) | 151 | 66.9% | +$586 | +17.63 | +0.117 |
| with 1h+4h trend | 253 | 66.4% | -$58 | +11.73 | +0.046 |

### ATR(14) percentile, last 10 days

| Bucket | Trades | WR | $ after $7 | Sum R | Avg R |
|---|---:|---:|---:|---:|---:|
| 0–20 | 39 | 51.3% | +$106 | -0.00 | -0.000 |
| 20–40 | 69 | 56.5% | -$593 | -3.43 | -0.050 |
| 40–60 | 75 | 74.7% | +$577 | +17.29 | +0.231 |
| 60–80 | 83 | 73.5% | +$302 | +12.67 | +0.153 |
| 80–101 | 138 | 67.4% | +$136 | +2.83 | +0.020 |

### ADX(14) 15m

| Bucket | Trades | WR | $ after $7 | Sum R | Avg R |
|---|---:|---:|---:|---:|---:|
| 0–15 | 42 | 61.9% | +$165 | +3.17 | +0.075 |
| 15–20 | 88 | 59.1% | -$245 | -4.60 | -0.052 |
| 20–25 | 102 | 70.6% | +$399 | +14.74 | +0.145 |
| 25–30 | 68 | 63.2% | -$153 | +1.10 | +0.016 |
| 30–40 | 72 | 73.6% | +$382 | +13.58 | +0.189 |
| 40–100 | 32 | 71.9% | -$19 | +1.38 | +0.043 |

### ADX(14) 1h

| Bucket | Trades | WR | $ after $7 | Sum R | Avg R |
|---|---:|---:|---:|---:|---:|
| 0–15 | 35 | 65.7% | +$102 | +4.34 | +0.124 |
| 15–20 | 83 | 63.9% | +$80 | +6.05 | +0.073 |
| 20–25 | 83 | 63.9% | +$259 | +4.23 | +0.051 |
| 25–30 | 79 | 64.6% | -$15 | -0.39 | -0.005 |
| 30–40 | 58 | 75.9% | +$317 | +13.48 | +0.232 |
| 40–100 | 66 | 68.2% | -$214 | +1.66 | +0.025 |

### RSI(14) 15m at entry

| Bucket | Trades | WR | $ after $7 | Sum R | Avg R |
|---|---:|---:|---:|---:|---:|
| 0–20 | 7 | 85.7% | +$94 | +2.61 | +0.372 |
| 20–30 | 36 | 88.9% | +$526 | +12.37 | +0.344 |
| 30–40 | 72 | 65.3% | +$36 | +3.94 | +0.055 |
| 40–60 | 173 | 63.6% | -$109 | +8.87 | +0.051 |
| 60–70 | 69 | 60.9% | -$61 | -2.75 | -0.040 |
| 70–80 | 35 | 68.6% | +$52 | +3.48 | +0.099 |
| 80–101 | 12 | 66.7% | -$10 | +0.83 | +0.069 |

### Supertrend(10,3) 15m vs trade side

| Bucket | Trades | WR | $ after $7 | Sum R | Avg R |
|---|---:|---:|---:|---:|---:|
| against | 301 | 69.1% | +$1,062 | +35.41 | +0.118 |
| with | 103 | 59.2% | -$534 | -6.06 | -0.059 |

### Supertrend(10,3) 1h vs trade side

| Bucket | Trades | WR | $ after $7 | Sum R | Avg R |
|---|---:|---:|---:|---:|---:|
| against | 119 | 69.7% | +$523 | +16.27 | +0.137 |
| with | 285 | 65.3% | +$6 | +13.09 | +0.046 |

### Distance of fill from UTC-day TWAP, ATR (positive = stretched away)

| Bucket | Trades | WR | $ after $7 | Sum R | Avg R |
|---|---:|---:|---:|---:|---:|
| -1–0 | 16 | 75.0% | +$74 | +2.31 | +0.144 |
| -2–-1 | 4 | 75.0% | -$236 | -1.94 | -0.486 |
| -99–-2 | 10 | 60.0% | -$28 | +0.45 | +0.045 |
| 0–1 | 42 | 64.3% | -$120 | -1.09 | -0.026 |
| 1–2 | 70 | 67.1% | +$169 | +1.80 | +0.026 |
| 2–99 | 262 | 66.4% | +$669 | +27.83 | +0.106 |

### EMA 25/50 1h vs side

| Bucket | Trades | WR | $ after $7 | Sum R | Avg R |
|---|---:|---:|---:|---:|---:|
| against | 1 | 100.0% | +$11 | +0.69 | +0.685 |
| with | 403 | 66.5% | +$517 | +28.67 | +0.071 |

### Spread at entry bar open ($)

| Bucket | Trades | WR | $ after $7 | Sum R | Avg R |
|---|---:|---:|---:|---:|---:|
| 0.2–0.3 | 1 | 100.0% | +$11 | +0.61 | +0.613 |
| 0.3–0.4 | 11 | 54.5% | +$56 | -0.39 | -0.035 |
| 0.4–0.6 | 104 | 72.1% | +$532 | +18.00 | +0.173 |
| 0.6–1 | 230 | 65.7% | +$191 | +14.33 | +0.062 |
| 1–99 | 58 | 62.1% | -$261 | -3.19 | -0.055 |

### Minutes from nearest scheduled release

| Bucket | Trades | WR | $ after $7 | Sum R | Avg R |
|---|---:|---:|---:|---:|---:|
| 0–30 | 1 | 100.0% | +$44 | +0.83 | +0.835 |
| 120–240 | 22 | 81.8% | +$199 | +5.64 | +0.257 |
| 240–1e+09 | 331 | 65.0% | -$41 | +15.88 | +0.048 |
| 30–60 | 21 | 71.4% | +$238 | +3.95 | +0.188 |
| 60–120 | 29 | 69.0% | +$87 | +3.05 | +0.105 |

### Exit reason

| Bucket | Trades | WR | $ after $7 | Sum R | Avg R |
|---|---:|---:|---:|---:|---:|
| end_of_data | 1 | 0.0% | -$12 | -0.55 | -0.552 |
| entry_bar_stop | 32 | 0.0% | -$1,657 | -32.11 | -1.003 |
| stop | 101 | 0.0% | -$4,729 | -101.41 | -1.004 |
| stop_gap | 1 | 0.0% | -$271 | -3.50 | -3.503 |
| target | 226 | 100.0% | +$5,585 | +124.32 | +0.550 |
| target_gap | 43 | 100.0% | +$1,612 | +42.61 | +0.991 |

### Holding time (15m bars)

| Bucket | Trades | WR | $ after $7 | Sum R | Avg R |
|---|---:|---:|---:|---:|---:|
| 0–1 | 32 | 0.0% | -$1,657 | -32.11 | -1.003 |
| 16–32 | 24 | 79.2% | +$523 | +8.98 | +0.374 |
| 1–2 | 148 | 81.1% | +$1,743 | +48.30 | +0.326 |
| 2–4 | 94 | 66.0% | +$46 | +3.26 | +0.035 |
| 32–1e+06 | 7 | 28.6% | -$151 | -4.10 | -0.586 |
| 4–8 | 55 | 78.2% | +$578 | +13.28 | +0.242 |
| 8–16 | 44 | 52.3% | -$555 | -8.26 | -0.188 |

### Losers: best favourable move before the stop (R, interior bars)

| Bucket | Trades | WR | $ after $7 | Sum R | Avg R |
|---|---:|---:|---:|---:|---:|
| 0.1–0.25 | 7 | 0.0% | -$438 | -9.52 | -1.360 |
| 0.25–0.5 | 35 | 0.0% | -$1,666 | -34.69 | -0.991 |
| 0.5–0.75 | 10 | 0.0% | -$508 | -10.05 | -1.005 |
| 0.75–99 | 1 | 0.0% | -$75 | -1.00 | -1.005 |
| 0–0.1 | 82 | 0.0% | -$3,981 | -82.30 | -1.004 |

### Winners: worst adverse move before the target (R, interior bars)

| Bucket | Trades | WR | $ after $7 | Sum R | Avg R |
|---|---:|---:|---:|---:|---:|
| 0.25–0.5 | 35 | 100.0% | +$898 | +20.56 | +0.587 |
| 0.5–0.75 | 36 | 100.0% | +$1,111 | +25.73 | +0.715 |
| 0.75–1 | 19 | 100.0% | +$430 | +9.61 | +0.506 |
| 0–0.25 | 179 | 100.0% | +$4,758 | +111.03 | +0.620 |

## 2. Protocol (out-of-sample check)

- In-sample (IS): entries 2025-11-09 to 2026-07-09 UTC; selection score = median IS $7 over 7 start offsets.
- Out-of-sample (OOS): entries 2026-07-09 to 2026-11-08 UTC, fresh $2,000. Never used to pick or combine anything.
- Hour / weekday blocks were chosen from IS trades only: hours with sum R < -1 over at least 5 IS trades (→ [0, 2, 8, 20] UTC), weekdays with sum R < 0 (→ [4], 0 = Monday).
- Combinations: greedy forward selection on the IS median (one change per family, stop when IS stops improving). A second greedy track only accepts steps that keep IS trades/month >= 1.15 x baseline.
- **A change counts as better only if:** OOS $7 > baseline; OOS 7-start median > baseline and beats it on >= 5/7; full-year $7 > baseline and beats it on >= 4/7 full-year starts; never halted, DD <= 27% everywhere.
- Full-year starts: offsets [0, 10, 20, 30, 40, 50, 60] days from Nov 9 2025. OOS starts: [0, 7, 14, 21, 28, 35, 42] days from Jul 9 2026.
- Walk-forward caveat: one year of data gives one IS/OOS split, OOS is ~4 months (~110 trades), and the full-year numbers include the in-sample months, so they flatter anything tuned on IS.

## 3. Finalists vs baseline (chosen on IS, judged on OOS)

All $ are after the $7/lot assumption unless the column says $0.

| Candidate | IS t/mo | IS $ | IS WR | IS DD | IS avg R | OOS t/mo | OOS $ | OOS WR | OOS DD | OOS avg R | OOS 7-start median (beats base) | Full-year $0 | Full-year $7 | Full DD | Full 7-start median (beats base) | Beats baseline? |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| `baseline` | 34.7 | +$215 | 66.7% | 16.5% | 0.069 | 29.2 | +$84 | 65.0% | 18.1% | 0.065 | +$386 (0/7) | +$813 | +$528 | 16.9% | +$528 (0/7) | no |
| `swing-stop-20 + htf-1h + block-is-worst-hours` | 39.9 | +$2,800 | 67.5% | 13.6% | 0.117 | 32.9 | +$505 | 63.6% | 22.4% | 0.069 | +$748 (7/7) | +$6,160 | +$4,924 | 23.4% | +$3,643 (7/7) | **yes** |
| `block-is-worst-hours` | 36.2 | +$1,439 | 69.1% | 10.7% | 0.106 | 31.9 | +$639 | 68.0% | 17.5% | 0.098 | +$622 (7/7) | +$2,984 | +$2,953 | 18.8% | +$2,953 (7/7) | **yes** |
| `swing-stop-20 + htf-1h` | 42.9 | +$1,792 | 66.0% | 15.8% | 0.091 | 34.2 | +$208 | 64.2% | 17.4% | 0.088 | +$513 (7/7) | +$2,783 | +$2,526 | 19.7% | +$2,477 (7/7) | **yes** |
| `htf-1h` | 31.9 | +$379 | 66.1% | 17.9% | 0.048 | 31.9 | +$89 | 65.6% | 18.7% | 0.071 | +$512 (7/7) | +$647 | +$712 | 18.1% | +$1,341 (6/7) | **yes** |
| `swing-stop-20` | 41.3 | +$1,120 | 65.8% | 14.4% | 0.099 | 33.2 | +$328 | 63.9% | 18.4% | 0.089 | +$400 (7/7) | +$1,697 | +$1,671 | 19.6% | +$1,680 (7/7) | **yes** |
| `band-mult-2.0` | 44.4 | +$440 | 66.3% | 23.8% | 0.052 | 46.4 | +$136 | 63.4% | 14.5% | 0.031 | +$598 (7/7) | +$420 | +$232 (halted) | 27.1% | +$232 (2/7) | no |
| `block-late-ny-18-21` | 22.3 | -$178 | 65.5% | 21.8% | 0.065 | 27.4 | +$164 | 66.4% | 18.1% | 0.088 | +$449 (7/7) | +$1,015 | +$126 | 21.8% | +$1,272 (5/7) | no |
| `near-touch-0.2` | 35.6 | +$559 | 69.3% | 16.4% | 0.105 | 28.7 | -$28 | 63.5% | 16.5% | 0.046 | +$382 (1/7) | +$834 | +$700 | 16.8% | +$887 (6/7) | no |
| `block-is-worst-hours + supertrend-15m-against` | 32.8 | +$2,627 | 72.0% | 11.9% | 0.132 | 27.9 | +$312 | 67.9% | 14.6% | 0.066 | +$370 (4/7) | +$3,675 | +$3,616 | 16.4% | +$2,745 (7/7) | no |
| `swing-stop-5` | 40.6 | +$1,181 | 66.9% | 14.3% | 0.109 | 32.7 | +$240 | 64.1% | 20.2% | 0.079 | +$349 (4/7) | +$1,719 | +$1,471 | 21.3% | +$1,471 (7/7) | no |
| `block-is-worst-hours + supertrend-15m-against + near-touch-0.2 + htf-1h` | 35.2 | +$3,860 | 72.5% | 13.6% | 0.129 | 23.0 | -$307 | 64.1% | 19.8% | 0.014 | +$317 (2/7) | +$3,345 | +$3,303 | 19.1% | +$2,517 (7/7) | no |
| `with-trend-x0.75` | 38.0 | +$1,111 | 67.9% | 13.3% | 0.085 | 31.4 | +$46 | 64.3% | 13.7% | 0.055 | +$310 (2/7) | +$1,673 | +$1,602 | 16.5% | +$1,602 (7/7) | no |
| `macd-1h-against` | 29.2 | +$1,176 | 70.7% | 15.1% | 0.114 | 29.2 | +$167 | 66.7% | 13.9% | 0.082 | +$300 (3/7) | +$1,700 | +$1,681 | 15.2% | +$1,681 (7/7) | no |
| `twap-revert-k1.0` | 28.2 | +$1,166 | 70.5% | 15.6% | 0.113 | 25.9 | -$56 | 64.4% | 14.1% | 0.055 | +$296 (1/7) | +$986 | +$974 | 17.9% | +$974 (7/7) | no |
| `block-is-worst-hours + supertrend-15m-against + near-touch-0.2` | 35.0 | +$2,999 | 72.3% | 13.1% | 0.129 | 27.7 | +$161 | 64.9% | 14.6% | 0.014 | +$296 (3/7) | +$3,981 | +$3,433 | 18.6% | +$3,023 (7/7) | no |
| `keltner-stretch-k0.5` | 33.0 | +$1,186 | 70.2% | 17.8% | 0.089 | 23.5 | -$171 | 66.0% | 15.7% | 0.032 | +$288 (2/7) | +$1,281 | +$993 | 19.2% | +$854 (6/7) | no |
| `half-size-if-st15-with` | 40.0 | +$1,168 | 67.9% | 13.6% | 0.069 | 22.7 | -$227 | 60.4% | 16.3% | -0.002 | +$243 (0/7) | +$1,479 | +$1,259 | 17.4% | +$730 (6/7) | no |
| `supertrend-15m-against` | 35.5 | +$1,605 | 70.6% | 15.7% | 0.108 | 23.0 | -$219 | 62.0% | 15.0% | -0.031 | +$239 (0/7) | +$1,477 | +$1,218 | 18.4% | +$689 (5/7) | no |
| `adx-15m>=20` | 29.4 | +$954 | 70.5% | 18.1% | 0.108 | 24.7 | +$36 | 64.6% | 17.8% | 0.031 | +$80 (2/7) | +$754 | +$743 | 19.6% | +$743 (6/7) | no |

Greedy (profit) path: block-is-worst-hours → block-is-worst-hours + supertrend-15m-against → block-is-worst-hours + supertrend-15m-against + near-touch-0.2 → block-is-worst-hours + supertrend-15m-against + near-touch-0.2 + htf-1h.
Greedy (more trades) path: swing-stop-20 → swing-stop-20 + htf-1h → swing-stop-20 + htf-1h + block-is-worst-hours.

## 4. Every candidate (IS vs OOS, after $7/lot)

Baseline: IS +$215 at 34.7 trades/mo (IS median of 7 starts +$232); OOS +$84 at 29.2 trades/mo.

| Candidate | Family | IS t/mo | IS $ | IS median (7 starts) | IS WR | IS DD | IS avg R | OOS t/mo | OOS $ | OOS WR | OOS DD | OOS avg R |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `block-is-worst-hours` | greedy-profit | 36.2 | +$1,439 | +$1,440 | 69.1% | 10.7% | 0.106 | 31.9 | +$639 | 68.0% | 17.5% | 0.098 |
| `swing-stop-20` | greedy-trades | 41.3 | +$1,120 | +$1,215 | 65.8% | 14.4% | 0.099 | 33.2 | +$328 | 63.9% | 18.4% | 0.089 |
| `htf-1h` | more_trades | 31.9 | +$379 | +$1,185 | 66.1% | 17.9% | 0.048 | 31.9 | +$89 | 65.6% | 18.7% | 0.071 |
| `swing-stop-5` | stop | 40.6 | +$1,181 | +$1,181 | 66.9% | 14.3% | 0.109 | 32.7 | +$240 | 64.1% | 20.2% | 0.079 |
| `with-trend-x0.75` | sizing | 38.0 | +$1,111 | +$1,099 | 67.9% | 13.3% | 0.085 | 31.4 | +$46 | 64.3% | 13.7% | 0.055 |
| `twap-revert-k1.0` | levels | 28.2 | +$1,166 | +$1,048 | 70.5% | 15.6% | 0.113 | 25.9 | -$56 | 64.4% | 14.1% | 0.055 |
| `macd-1h-against` | trend | 29.2 | +$1,176 | +$1,031 | 70.7% | 15.1% | 0.114 | 29.2 | +$167 | 66.7% | 13.9% | 0.082 |
| `block-late-ny-18-21` | session | 22.3 | -$178 | +$1,028 | 65.5% | 21.8% | 0.065 | 27.4 | +$164 | 66.4% | 18.1% | 0.088 |
| `keltner-stretch-k0.5` | bands | 33.0 | +$1,186 | +$1,009 | 70.2% | 17.8% | 0.089 | 23.5 | -$171 | 66.0% | 15.7% | 0.032 |
| `supertrend-15m-against` | trend | 35.5 | +$1,605 | +$998 | 70.6% | 15.7% | 0.108 | 23.0 | -$219 | 62.0% | 15.0% | -0.031 |
| `adx-15m>=20` | adx | 29.4 | +$954 | +$954 | 70.5% | 18.1% | 0.108 | 24.7 | +$36 | 64.6% | 17.8% | 0.031 |
| `near-touch-0.2` | band | 35.6 | +$559 | +$885 | 69.3% | 16.4% | 0.105 | 28.7 | -$28 | 63.5% | 16.5% | 0.046 |
| `half-size-if-st15-with` | sizing | 40.0 | +$1,168 | +$792 | 67.9% | 13.6% | 0.069 | 22.7 | -$227 | 60.4% | 16.3% | -0.002 |
| `twap-revert-k0.0` | levels | 32.8 | +$898 | +$772 | 69.3% | 16.2% | 0.091 | 26.2 | +$2 | 64.8% | 16.7% | 0.026 |
| `cci<= -50` | oscillator | 35.1 | +$863 | +$743 | 67.7% | 18.3% | 0.067 | 27.2 | -$145 | 64.2% | 17.8% | 0.017 |
| `block-is-worst-weekdays` | calendar | 19.9 | -$127 | +$690 | 63.9% | 18.8% | 0.048 | 18.5 | -$375 | 56.8% | 18.8% | -0.072 |
| `RSI14-15m<= 45` | oscillator | 33.2 | +$976 | +$630 | 69.3% | 17.4% | 0.083 | 25.7 | -$174 | 66.0% | 14.6% | 0.038 |
| `RSI7-15m<= 45` | oscillator | 36.2 | +$838 | +$611 | 68.1% | 16.8% | 0.074 | 28.4 | +$38 | 64.9% | 18.6% | 0.028 |
| `twap-revert-k2.0` | levels | 20.1 | +$1,193 | +$597 | 72.5% | 16.5% | 0.139 | 20.5 | +$285 | 67.1% | 10.8% | 0.082 |
| `risk-progress-half_after_2_losses` | sizing | 13.8 | -$128 | +$582 | 66.4% | 17.9% | 0.077 | 26.4 | +$65 | 61.3% | 15.0% | 0.011 |
| `atr-pct-40-101` | volatility | 30.7 | +$573 | +$573 | 68.8% | 13.1% | 0.071 | 27.4 | +$176 | 68.2% | 17.1% | 0.048 |
| `adx-1h>=20` | adx | 26.8 | +$573 | +$573 | 70.4% | 14.4% | 0.102 | 17.2 | -$111 | 60.9% | 16.2% | 0.004 |
| `RSI14-15m<= 40` | oscillator | 28.8 | +$932 | +$524 | 69.9% | 18.2% | 0.080 | 23.2 | -$226 | 65.6% | 15.8% | 0.022 |
| `keltner-stretch-k1.0` | bands | 31.8 | +$498 | +$498 | 67.6% | 20.8% | 0.062 | 27.4 | -$22 | 64.5% | 16.3% | 0.019 |
| `ichimoku-1h-against` | trend | 6.7 | +$481 | +$481 | 75.5% | 6.7% | 0.212 | 9.2 | +$219 | 73.0% | 7.9% | 0.156 |
| `risk-0.025` | sizing | 30.4 | +$465 | +$465 | 65.3% | 14.4% | 0.064 | 30.9 | +$63 | 63.7% | 13.5% | 0.047 |
| `RSI7-15m<= 40` | oscillator | 32.1 | +$461 | +$461 | 67.5% | 21.7% | 0.058 | 22.2 | -$379 | 60.7% | 19.0% | -0.047 |
| `adx-1h>=15` | adx | 34.1 | +$426 | +$456 | 67.9% | 17.9% | 0.076 | 26.2 | -$90 | 63.8% | 17.6% | 0.039 |
| `vol-size-cut_high` | sizing | 30.6 | +$446 | +$446 | 66.7% | 17.7% | 0.072 | 22.0 | -$252 | 58.0% | 16.9% | -0.028 |
| `time-stop-16` | exit | 35.5 | +$236 | +$443 | 66.7% | 16.7% | 0.074 | 28.7 | -$51 | 63.5% | 19.5% | 0.026 |
| `news-off` | news | 22.8 | -$201 | +$437 | 64.1% | 22.1% | 0.032 | 32.9 | +$58 | 62.1% | 18.4% | 0.034 |
| `target-x0.75` | exit | 38.2 | +$419 | +$419 | 72.0% | 16.1% | 0.066 | 34.7 | +$145 | 69.8% | 19.4% | 0.036 |
| `pivot-revert` | levels | 22.8 | +$339 | +$414 | 67.4% | 16.9% | 0.075 | 22.7 | -$57 | 62.6% | 17.3% | -0.021 |
| `bollinger-stretch-k1.0` | bands | 31.9 | +$534 | +$411 | 66.5% | 17.9% | 0.055 | 26.2 | +$6 | 64.8% | 18.2% | 0.026 |
| `breakeven-0.7` | exit | 36.0 | +$402 | +$402 | 59.1% | 16.7% | 0.082 | 32.7 | +$132 | 54.2% | 18.8% | 0.038 |
| `keltner-stretch-k0.0` | bands | 27.2 | +$1,009 | +$390 | 70.4% | 17.1% | 0.081 | 23.5 | +$72 | 64.9% | 14.7% | 0.004 |
| `RSI14-15m<= 30` | oscillator | 11.8 | +$510 | +$388 | 73.4% | 15.2% | 0.137 | 13.2 | -$192 | 58.5% | 18.7% | -0.081 |
| `adx-15m<40` | adx | 33.2 | +$384 | +$384 | 66.3% | 16.5% | 0.072 | 27.4 | +$129 | 65.5% | 14.4% | 0.072 |
| `block-asia-0-3` | session | 31.1 | +$380 | +$380 | 67.2% | 18.2% | 0.075 | 25.4 | +$364 | 67.7% | 16.7% | 0.113 |
| `time-stop-8` | exit | 36.9 | +$372 | +$372 | 64.5% | 18.5% | 0.063 | 29.4 | -$50 | 59.3% | 15.1% | 0.042 |
| `with-trend-x0.5` | sizing | 34.6 | +$368 | +$368 | 66.2% | 8.2% | 0.054 | 35.4 | +$31 | 63.4% | 12.1% | 0.031 |
| `stoch<= 30` | oscillator | 26.2 | +$398 | +$360 | 69.2% | 20.4% | 0.074 | 19.5 | -$304 | 62.8% | 16.3% | -0.021 |
| `bollinger-stretch-k0.0` | bands | 23.6 | +$695 | +$359 | 70.7% | 16.4% | 0.089 | 17.2 | -$307 | 59.4% | 16.8% | -0.090 |
| `htf-1h+2h` | more_trades | 35.6 | +$357 | +$357 | 67.5% | 16.1% | 0.079 | 26.4 | -$121 | 61.3% | 17.9% | 0.016 |
| `atr-pct-20-90` | volatility | 22.8 | +$451 | +$342 | 69.1% | 17.9% | 0.094 | 20.5 | -$330 | 59.8% | 17.7% | -0.052 |
| `swing-stop-10` | stop | 36.9 | +$327 | +$327 | 64.8% | 16.3% | 0.103 | 32.4 | +$326 | 64.6% | 17.1% | 0.097 |
| `ct-scale-1.0` | sizing | 33.6 | +$326 | +$326 | 66.3% | 18.7% | 0.060 | 34.7 | -$150 | 63.3% | 20.7% | 0.028 |
| `RSI14-1h<= 45` | oscillator | 13.2 | +$449 | +$316 | 70.5% | 12.8% | 0.092 | 17.2 | +$369 | 69.6% | 9.5% | 0.123 |
| `donchian-stretch-k1.0` | bands | 25.8 | +$296 | +$314 | 66.3% | 16.2% | 0.074 | 22.2 | -$320 | 61.8% | 17.3% | -0.029 |
| `htf-none` | more_trades | 34.6 | +$312 | +$312 | 66.5% | 18.5% | 0.058 | 34.7 | -$150 | 63.3% | 20.7% | 0.028 |
| `supertrend-4h-with` | trend | 29.8 | +$307 | +$307 | 67.1% | 17.4% | 0.070 | 23.5 | -$182 | 62.8% | 18.8% | 0.023 |
| `bb-width-pct>=20` | bands | 32.6 | +$363 | +$306 | 68.3% | 17.3% | 0.074 | 33.2 | +$447 | 66.9% | 15.7% | 0.076 |
| `bollinger-stretch-k0.5` | bands | 28.8 | +$457 | +$304 | 67.2% | 19.1% | 0.052 | 22.7 | -$145 | 64.8% | 15.6% | 0.010 |
| `RSI7-15m<= 30` | oscillator | 26.3 | +$601 | +$301 | 69.4% | 18.1% | 0.054 | 19.0 | -$176 | 63.2% | 15.7% | -0.017 |
| `adx-1h<40` | adx | 29.7 | +$294 | +$267 | 65.2% | 18.9% | 0.055 | 27.2 | +$430 | 67.9% | 13.6% | 0.114 |
| `stoch<= 20` | oscillator | 18.4 | +$264 | +$262 | 69.2% | 21.2% | 0.058 | 20.2 | -$53 | 65.4% | 14.6% | 0.018 |
| `atr-pct-20-101` | volatility | 24.4 | -$1 | +$259 | 63.9% | 22.4% | 0.011 | 25.9 | -$52 | 65.4% | 16.3% | 0.022 |
| `macd-15m-with` | trend | 4.2 | +$253 | +$253 | 63.6% | 10.5% | 0.208 | 2.5 | +$197 | 80.0% | 3.0% | 0.355 |
| `vol-size-boost_low` | sizing | 20.2 | -$435 (halted) | +$246 | 60.9% | 27.1% | -0.005 | 27.9 | +$8 | 64.3% | 17.3% | 0.058 |
| `band-mult-3.0` | band | 22.5 | +$97 | +$245 | 63.7% | 19.3% | 0.038 | 19.7 | -$149 | 62.0% | 14.8% | 0.000 |
| `ema-25/100-1h` | ema | 33.8 | +$234 | +$234 | 66.5% | 17.6% | 0.068 | 29.2 | +$27 | 66.7% | 20.9% | 0.086 |
| `baseline` | baseline | 34.7 | +$215 | +$232 | 66.7% | 16.5% | 0.069 | 29.2 | +$84 | 65.0% | 18.1% | 0.065 |
| `rsi-exit-70` | exit | 34.7 | +$215 | +$232 | 66.7% | 16.5% | 0.069 | 29.2 | +$84 | 65.0% | 18.1% | 0.065 |
| `overlap-only-12-17` | session | 16.2 | +$281 | +$220 | 67.4% | 15.0% | 0.051 | 16.2 | +$599 | 73.9% | 15.1% | 0.209 |
| `spread-ratio<1.5` | spread | 20.5 | -$184 | +$195 | 64.4% | 20.3% | 0.041 | 29.7 | +$92 | 65.5% | 18.4% | 0.039 |
| `ema-replica-25/50-1h` | ema | 34.5 | +$192 | +$193 | 66.4% | 17.1% | 0.064 | 29.2 | +$84 | 65.0% | 18.1% | 0.065 |
| `adx-1h-ct-only-if<25` | adx | 28.3 | +$192 | +$192 | 66.7% | 20.2% | 0.073 | 24.7 | +$36 | 65.7% | 18.8% | 0.077 |
| `ema-9/21-4h` | ema | 32.6 | +$192 | +$192 | 66.4% | 17.7% | 0.069 | 30.9 | +$85 | 66.1% | 16.5% | 0.060 |
| `band-mult-2.0` | band | 44.4 | +$440 | +$189 | 66.3% | 23.8% | 0.052 | 46.4 | +$136 | 63.4% | 14.5% | 0.031 |
| `time-stop-32` | exit | 23.3 | -$139 | +$185 | 64.3% | 19.8% | 0.046 | 29.2 | +$129 | 65.0% | 18.4% | 0.072 |
| `rsi-ct-only-if<=40` | oscillator | 30.1 | +$181 | +$181 | 67.0% | 20.6% | 0.062 | 27.2 | -$14 | 66.1% | 19.0% | 0.030 |
| `ema-50/100-1h` | ema | 33.2 | +$175 | +$176 | 65.9% | 19.9% | 0.053 | 27.7 | +$86 | 67.6% | 16.4% | 0.117 |
| `risk-0.03` | sizing | 31.1 | +$172 | +$174 | 64.0% | 16.8% | 0.043 | 28.2 | +$45 | 64.6% | 16.8% | 0.056 |
| `stop-2.5atr` | stop | 26.4 | +$163 | +$163 | 69.0% | 19.6% | 0.044 | 20.0 | -$220 | 63.7% | 17.3% | -0.023 |
| `ema-E2-stack` | ema | 21.1 | -$216 | +$157 | 64.9% | 22.5% | 0.036 | 24.9 | +$56 | 66.0% | 18.4% | 0.077 |
| `cci<= -100` | oscillator | 29.1 | +$324 | +$156 | 67.5% | 19.9% | 0.037 | 23.2 | -$23 | 65.6% | 15.7% | 0.022 |
| `adx-15m>=15` | adx | 30.4 | +$155 | +$155 | 66.9% | 18.6% | 0.070 | 32.4 | +$370 | 66.9% | 16.4% | 0.078 |
| `bb-width-pct>=50` | bands | 26.7 | +$146 | +$146 | 66.5% | 17.9% | 0.026 | 24.0 | -$215 | 61.5% | 18.2% | -0.086 |
| `supertrend-1h-with` | trend | 22.0 | +$138 | +$138 | 67.4% | 15.9% | 0.094 | 17.0 | -$314 | 54.4% | 21.6% | -0.105 |
| `trail-0.5atr-from-0.3` | exit | 28.4 | -$327 | +$116 | 59.3% | 22.5% | -0.008 | 37.7 | +$210 | 67.5% | 13.3% | 0.060 |
| `near-touch-0.0` | band | 23.5 | +$112 | +$112 | 65.2% | 17.6% | 0.069 | 27.7 | -$148 | 60.4% | 18.5% | -0.018 |
| `ema-50/200-1h` | ema | 33.3 | +$110 | +$108 | 64.9% | 19.7% | 0.040 | 30.2 | +$163 | 67.8% | 19.1% | 0.100 |
| `ct-scale-0.75` | sizing | 30.4 | +$35 | +$94 | 65.7% | 19.9% | 0.060 | 34.2 | +$122 | 63.5% | 19.1% | 0.036 |
| `time-stop-4` | exit | 37.1 | +$94 | +$94 | 62.4% | 18.5% | 0.039 | 33.4 | -$48 | 58.2% | 14.7% | 0.034 |
| `breakeven-0.3` | exit | 31.3 | -$129 | +$91 | 46.2% | 20.8% | 0.028 | 37.2 | +$173 | 41.6% | 15.6% | 0.056 |
| `trail-1.0atr-from-0.3` | exit | 28.3 | -$366 | +$82 | 54.2% | 24.7% | 0.001 | 36.4 | -$34 | 47.9% | 14.1% | 0.022 |
| `midline-exit` | exit | 22.6 | -$167 | +$79 | 66.1% | 20.5% | 0.044 | 29.2 | -$29 | 62.4% | 17.2% | 0.031 |
| `half-size-adx15-25-30` | sizing | 31.4 | +$36 | +$71 | 64.8% | 17.6% | 0.035 | 29.4 | +$133 | 65.2% | 16.4% | 0.070 |
| `supertrend-4h-against` | trend | 3.6 | -$244 | +$69 | 55.2% | 15.1% | -0.105 | 6.7 | +$80 | 63.0% | 5.4% | 0.053 |
| `ichimoku-1h-not_inside` | trend | 18.9 | -$143 | +$64 | 63.3% | 21.9% | 0.016 | 27.9 | +$22 | 64.3% | 17.3% | 0.031 |
| `vol-size-inverse` | sizing | 16.1 | -$439 (halted) | +$59 | 60.9% | 27.2% | 0.011 | 24.0 | -$129 | 61.5% | 17.6% | 0.033 |
| `RSI14-1h<= 30` | oscillator | 0.9 | +$43 | +$43 | 85.7% | 3.7% | 0.245 | 2.0 | +$6 | 62.5% | 2.7% | -0.032 |
| `donchian-stretch-k0.5` | bands | 16.0 | +$129 | +$31 | 66.1% | 19.4% | 0.005 | 21.5 | +$100 | 65.1% | 15.7% | 0.006 |
| `macd-15m-against` | trend | 25.7 | +$13 | +$13 | 65.2% | 18.9% | 0.042 | 27.7 | -$6 | 64.0% | 19.8% | 0.011 |
| `donchian-stretch-k0.0` | bands | 0.0 | +$0 | +$0 | — | 0.0% | — | 0.0 | +$0 | — | 0.0% | — |
| `stop-3.0atr` | stop | 22.3 | -$9 | -$9 | 72.3% | 16.4% | 0.028 | 21.7 | -$45 | 69.0% | 15.1% | 0.006 |
| `supertrend-1h-against` | trend | 12.3 | -$20 | -$20 | 65.3% | 16.6% | 0.037 | 15.7 | +$416 | 73.0% | 8.4% | 0.166 |
| `twap-trend` | levels | 5.5 | -$294 | -$22 | 52.3% | 18.9% | -0.165 | 6.2 | -$180 | 56.0% | 13.9% | -0.139 |
| `breakeven-0.5` | exit | 22.8 | -$337 | -$52 | 48.6% | 24.7% | 0.004 | 32.4 | +$129 | 46.9% | 15.3% | 0.069 |
| `ema-50/200-15m` | ema | 24.9 | -$71 | -$71 | 63.6% | 19.6% | 0.035 | 23.0 | -$280 | 58.7% | 17.4% | -0.045 |
| `RSI14-1h<= 40` | oscillator | 6.8 | -$73 | -$73 | 64.8% | 14.4% | -0.012 | 9.5 | +$256 | 73.7% | 5.7% | 0.165 |
| `adx-15m<30` | adx | 25.3 | -$59 | -$79 | 63.2% | 15.4% | 0.035 | 23.5 | -$17 | 63.8% | 15.8% | 0.046 |
| `atr-pct-0-80` | volatility | 16.6 | -$88 | -$88 | 61.4% | 20.2% | 0.033 | 20.7 | -$72 | 62.6% | 15.7% | 0.058 |
| `trail-1.5atr-from-0.0` | exit | 28.0 | -$302 | -$93 | 56.5% | 22.6% | 0.016 | 37.7 | -$200 | 48.3% | 16.1% | -0.031 |
| `adx-15m-ct-only-if<25` | adx | 19.9 | -$180 | -$118 | 64.6% | 21.1% | 0.029 | 24.2 | -$225 | 63.9% | 18.5% | 0.048 |
| `near-touch-0.3` | band | 25.9 | -$126 | -$126 | 63.6% | 21.0% | 0.015 | 29.2 | -$243 | 60.7% | 16.8% | 0.012 |
| `atr-pct-40-90` | volatility | 12.8 | -$129 | -$129 | 64.7% | 19.0% | 0.032 | 21.7 | +$150 | 67.8% | 17.5% | 0.069 |
| `risk-0.04` | sizing | 27.0 | -$258 | -$139 | 63.3% | 26.6% | 0.023 | 31.4 | +$133 | 65.9% | 18.9% | 0.076 |
| `max-positions-2` | more_trades | 25.8 | -$140 | -$140 | 64.4% | 22.0% | 0.042 | 35.9 | +$7 | 61.1% | 20.5% | -0.005 |
| `adx-1h<20` | adx | 7.3 | -$149 | -$146 | 56.9% | 17.1% | -0.022 | 12.2 | +$167 | 67.3% | 8.3% | 0.117 |
| `partial-50@0.5+be` | exit | 26.0 | -$155 | -$147 | 69.1% | 18.0% | 0.053 | 32.9 | -$110 | 74.2% | 15.3% | 0.069 |
| `adx-15m<25` | adx | 16.4 | -$127 | -$154 | 60.0% | 19.2% | -0.007 | 21.5 | +$138 | 63.9% | 13.4% | 0.049 |
| `target-x1.25` | exit | 21.4 | -$170 | -$154 | 60.0% | 23.9% | 0.039 | 27.7 | +$158 | 60.4% | 16.4% | 0.078 |
| `risk-progress-equity_ma20` | sizing | 13.3 | -$147 | -$160 | 63.2% | 15.4% | 0.039 | 18.0 | -$89 | 62.5% | 14.3% | 0.038 |
| `band-mult-2.25` | band | 26.8 | -$169 | -$169 | 63.4% | 22.4% | 0.005 | 30.7 | -$289 | 61.0% | 18.4% | 0.013 |
| `news-30/30` | news | 22.4 | -$169 | -$169 | 64.6% | 21.4% | 0.035 | 29.2 | +$84 | 65.0% | 18.1% | 0.065 |
| `target-x1.5` | exit | 20.8 | -$170 | -$170 | 55.8% | 24.4% | 0.033 | 24.2 | +$101 | 55.7% | 16.1% | 0.088 |
| `adx-15m<20` | adx | 8.2 | -$163 | -$172 | 55.4% | 20.0% | -0.062 | 12.2 | -$26 | 59.2% | 11.4% | -0.007 |
| `risk-0.045` | sizing | 28.7 | -$175 | -$175 | 64.9% | 24.3% | 0.067 | 33.2 | +$244 | 64.7% | 20.3% | 0.052 |
| `near-touch-0.25` | band | 23.5 | -$199 | -$175 | 64.2% | 23.7% | 0.027 | 30.9 | -$72 | 63.7% | 15.5% | 0.046 |
| `ema-25/50-4h` | ema | 23.1 | -$177 | -$177 | 65.2% | 22.1% | 0.032 | 29.7 | +$53 | 66.4% | 17.5% | 0.051 |
| `spread-ratio<2.0` | spread | 21.4 | -$184 | -$179 | 64.1% | 20.4% | 0.019 | 29.7 | +$92 | 65.5% | 18.4% | 0.039 |
| `ichimoku-1h-with` | trend | 16.7 | -$183 | -$186 | 63.9% | 22.6% | 0.013 | 17.5 | -$285 | 55.7% | 17.2% | -0.102 |
| `adx-1h<25` | adx | 13.7 | -$113 | -$187 | 61.5% | 17.2% | 0.026 | 18.2 | +$108 | 63.0% | 13.6% | 0.055 |
| `ema-20/50-4h` | ema | 23.0 | -$188 | -$188 | 65.0% | 22.1% | 0.028 | 28.9 | -$208 | 64.7% | 19.0% | 0.026 |
| `ct-skip` | sizing | 18.0 | -$189 | -$189 | 65.0% | 21.4% | 0.007 | 18.7 | +$46 | 64.0% | 17.1% | 0.043 |
| `ct-scale-0.25` | sizing | 19.5 | -$192 | -$192 | 64.5% | 21.3% | 0.023 | 23.7 | +$50 | 64.2% | 18.0% | 0.065 |
| `news-60/60` | news | 21.6 | -$210 | -$210 | 63.4% | 20.9% | 0.015 | 24.0 | -$249 | 61.5% | 17.2% | 0.009 |
| `same-bar-reentry` | more_trades | 31.3 | -$214 | -$214 | 61.9% | 26.4% | -0.006 | 32.7 | -$77 | 62.6% | 19.0% | 0.003 |
| `ema-20/50-1h` | ema | 22.0 | -$220 | -$220 | 62.9% | 23.3% | 0.008 | 28.9 | -$28 | 62.9% | 17.7% | 0.031 |
| `pivot-trend` | levels | 11.7 | -$215 | -$234 | 62.4% | 23.2% | -0.016 | 14.0 | +$181 | 66.1% | 11.8% | 0.058 |
| `near-touch-0.1` | band | 20.4 | -$279 | -$235 | 61.1% | 23.7% | -0.013 | 28.4 | +$147 | 64.9% | 18.3% | 0.066 |
| `ema-10/30-1h` | ema | 19.1 | -$233 | -$244 | 61.8% | 23.6% | -0.011 | 19.7 | -$369 | 55.7% | 20.6% | -0.098 |
| `ema-12/26-1h` | ema | 18.9 | -$238 | -$248 | 61.3% | 22.6% | -0.021 | 19.7 | -$369 | 55.7% | 20.6% | -0.098 |
| `swing-stop-10-buf0.5` | stop | 29.9 | -$250 | -$250 | 56.3% | 23.9% | -0.013 | 32.2 | -$23 | 61.2% | 18.4% | 0.052 |
| `ema-9/21-1h` | ema | 17.7 | -$244 | -$255 | 61.7% | 22.6% | -0.021 | 17.5 | -$374 | 52.9% | 20.9% | -0.144 |
| `target-x2.0` | exit | 19.5 | -$98 | -$257 | 45.8% | 21.2% | -0.011 | 28.4 | +$906 | 52.6% | 15.8% | 0.170 |
| `ema-off` | ema | 29.8 | -$310 (halted) | -$264 | 56.1% | 27.4% | -0.071 | 38.7 | -$386 | 58.1% | 22.1% | -0.078 |
| `ema-9/21-15m` | ema | 6.4 | -$273 | -$273 | 49.0% | 20.5% | -0.204 | 10.5 | -$211 | 57.1% | 13.8% | -0.088 |
| `macd-1h-with` | trend | 7.8 | -$274 | -$274 | 53.2% | 21.3% | -0.158 | 7.5 | -$159 | 53.3% | 13.1% | -0.139 |
| `adx-1h<30` | adx | 18.7 | -$238 | -$280 | 59.7% | 24.7% | -0.045 | 23.2 | +$280 | 63.4% | 14.9% | 0.070 |
| `stop-1.5atr` | stop | 35.7 | -$296 | -$294 | 57.0% | 25.6% | 0.025 | 33.2 | -$223 | 56.4% | 17.4% | 0.019 |
| `band-mult-2.75` | band | 17.5 | -$314 | -$295 | 60.4% | 24.1% | -0.028 | 24.4 | -$113 | 63.3% | 16.7% | 0.041 |
| `swing-stop-20-buf0.5` | stop | 28.8 | -$275 | -$309 | 55.0% | 26.1% | -0.033 | 35.2 | +$397 | 61.7% | 19.4% | 0.060 |
| `supertrend-15m-with` | trend | 6.7 | -$313 | -$314 | 47.2% | 24.3% | -0.226 | 6.7 | +$160 | 70.4% | 6.7% | 0.131 |
| `trail-1.0atr-from-0.5` | exit | 22.1 | -$339 | -$339 | 56.2% | 24.8% | 0.011 | 27.7 | -$249 | 52.2% | 17.1% | 0.025 |
| `ema-20/50-15m` | ema | 10.3 | -$420 (halted) | -$379 | 50.0% | 27.4% | -0.202 | 16.0 | -$399 | 46.9% | 21.5% | -0.255 |
| `ema-25/50-15m` | ema | 10.3 | -$412 (halted) | -$412 | 51.2% | 27.0% | -0.188 | 21.2 | -$328 | 52.9% | 20.4% | -0.153 |
| `ema-E4-15m-source` | ema | 10.3 | -$412 (halted) | -$412 | 51.2% | 27.0% | -0.188 | 21.2 | -$328 | 52.9% | 20.4% | -0.153 |
| `entries-5m` | more_trades | 10.4 | -$531 (halted) | -$491 | 38.6% | 27.3% | -0.259 | 45.7 | -$414 (halted) | 45.4% | 27.2% | -0.118 |
| `entries-5m-mult3` | more_trades | 39.6 | -$717 (halted) | -$744 | 54.0% | 42.5% | -0.028 | 45.2 | -$489 (halted) | 46.4% | 27.4% | -0.123 |

Candidate descriptions:

- `RSI14-15m<= 30`: RSI14-15m: buys need <= 30, sells >= 70.
- `RSI14-15m<= 40`: RSI14-15m: buys need <= 40, sells >= 60.
- `RSI14-15m<= 45`: RSI14-15m: buys need <= 45, sells >= 55.
- `RSI14-1h<= 30`: RSI14-1h: buys need <= 30, sells >= 70.
- `RSI14-1h<= 40`: RSI14-1h: buys need <= 40, sells >= 60.
- `RSI14-1h<= 45`: RSI14-1h: buys need <= 45, sells >= 55.
- `RSI7-15m<= 30`: RSI7-15m: buys need <= 30, sells >= 70.
- `RSI7-15m<= 40`: RSI7-15m: buys need <= 40, sells >= 60.
- `RSI7-15m<= 45`: RSI7-15m: buys need <= 45, sells >= 55.
- `adx-15m-ct-only-if<25`: Counter-trend entries only when ADX 15m < 25.
- `adx-15m<20`: Skip entries when ADX(14) 15m >= 20.
- `adx-15m<25`: Skip entries when ADX(14) 15m >= 25.
- `adx-15m<30`: Skip entries when ADX(14) 15m >= 30.
- `adx-15m<40`: Skip entries when ADX(14) 15m >= 40.
- `adx-15m>=15`: Only enter when ADX(14) 15m >= 15.
- `adx-15m>=20`: Only enter when ADX(14) 15m >= 20.
- `adx-1h-ct-only-if<25`: Counter-trend entries only when ADX 1h < 25.
- `adx-1h<20`: Skip entries when ADX(14) 1h >= 20.
- `adx-1h<25`: Skip entries when ADX(14) 1h >= 25.
- `adx-1h<30`: Skip entries when ADX(14) 1h >= 30.
- `adx-1h<40`: Skip entries when ADX(14) 1h >= 40.
- `adx-1h>=15`: Only enter when ADX(14) 1h >= 15.
- `adx-1h>=20`: Only enter when ADX(14) 1h >= 20.
- `atr-pct-0-80`: Only enter when the ATR percentile (10 days) is in [0, 80).
- `atr-pct-20-101`: Only enter when the ATR percentile (10 days) is in [20, 101).
- `atr-pct-20-90`: Only enter when the ATR percentile (10 days) is in [20, 90).
- `atr-pct-40-101`: Only enter when the ATR percentile (10 days) is in [40, 101).
- `atr-pct-40-90`: Only enter when the ATR percentile (10 days) is in [40, 90).
- `band-mult-2.0`: NWE band multiplier 2.0.
- `band-mult-2.25`: NWE band multiplier 2.25.
- `band-mult-2.75`: NWE band multiplier 2.75.
- `band-mult-3.0`: NWE band multiplier 3.0.
- `baseline`: Current default (15m, NWE 2.5, near 0.15, E4 1h, CT half, 3.5%, 1h+4h, news 0/+15).
- `bb-width-pct>=20`: Bollinger width percentile (10 days) >= 20 (no squeeze).
- `bb-width-pct>=50`: Bollinger width percentile (10 days) >= 50 (no squeeze).
- `block-asia-0-3`: Block 00-03 UTC.
- `block-is-worst-hours`: Block UTC hours that lost in-sample: [0, 2, 8, 20].
- `block-is-worst-weekdays`: Block weekdays that lost in-sample: [4] (0=Mon).
- `block-late-ny-18-21`: Block 18-21 UTC.
- `bollinger-stretch-k0.0`: Previous close within 0.0 x ATR of (or beyond) Bollinger(20,2) band.
- `bollinger-stretch-k0.5`: Previous close within 0.5 x ATR of (or beyond) Bollinger(20,2) band.
- `bollinger-stretch-k1.0`: Previous close within 1.0 x ATR of (or beyond) Bollinger(20,2) band.
- `breakeven-0.3`: Stop to entry after 0.3 of the way to target.
- `breakeven-0.5`: Stop to entry after 0.5 of the way to target.
- `breakeven-0.7`: Stop to entry after 0.7 of the way to target.
- `cci<= -100`: CCI(20): buys need <= -100, sells >= 100.
- `cci<= -50`: CCI(20): buys need <= -50, sells >= 50.
- `ct-scale-0.25`: Counter-trend risk x 0.25.
- `ct-scale-0.75`: Counter-trend risk x 0.75.
- `ct-scale-1.0`: Counter-trend risk x 1.0.
- `ct-skip`: Skip counter-trend entries.
- `donchian-stretch-k0.0`: Previous close within 0.0 x ATR of the 20-bar Donchian low/high.
- `donchian-stretch-k0.5`: Previous close within 0.5 x ATR of the 20-bar Donchian low/high.
- `donchian-stretch-k1.0`: Previous close within 1.0 x ATR of the 20-bar Donchian low/high.
- `ema-10/30-1h`: Replace E4 with EMA 10/30 on 1h (buys need fast > slow).
- `ema-12/26-1h`: Replace E4 with EMA 12/26 on 1h (buys need fast > slow).
- `ema-20/50-15m`: Replace E4 with EMA 20/50 on 15m (buys need fast > slow).
- `ema-20/50-1h`: Replace E4 with EMA 20/50 on 1h (buys need fast > slow).
- `ema-20/50-4h`: Replace E4 with EMA 20/50 on 4h (buys need fast > slow).
- `ema-25/100-1h`: Replace E4 with EMA 25/100 on 1h (buys need fast > slow).
- `ema-25/50-15m`: Replace E4 with EMA 25/50 on 15m (buys need fast > slow).
- `ema-25/50-4h`: Replace E4 with EMA 25/50 on 4h (buys need fast > slow).
- `ema-50/100-1h`: Replace E4 with EMA 50/100 on 1h (buys need fast > slow).
- `ema-50/200-15m`: Replace E4 with EMA 50/200 on 15m (buys need fast > slow).
- `ema-50/200-1h`: Replace E4 with EMA 50/200 on 1h (buys need fast > slow).
- `ema-9/21-15m`: Replace E4 with EMA 9/21 on 15m (buys need fast > slow).
- `ema-9/21-1h`: Replace E4 with EMA 9/21 on 1h (buys need fast > slow).
- `ema-9/21-4h`: Replace E4 with EMA 9/21 on 4h (buys need fast > slow).
- `ema-E2-stack`: Engine E2 stack 25>50>100 on 1h.
- `ema-E4-15m-source`: Engine E4 on 15m EMAs.
- `ema-off`: No EMA filter at all (more trades).
- `ema-replica-25/50-1h`: E4 rebuilt as a gate (sanity check: should match baseline closely).
- `entries-5m`: 5-minute entry bars (bands, ATR and stops on 5m).
- `entries-5m-mult3`: 5-minute entries with mult 3.0.
- `half-size-adx15-25-30`: Half risk when ADX 15m in [25, 30).
- `half-size-if-st15-with`: Half risk when 15m Supertrend agrees with the side.
- `htf-1h`: Higher-timeframe bias mode 1h.
- `htf-1h+2h`: Higher-timeframe bias mode 1h+2h.
- `htf-none`: Higher-timeframe bias mode none.
- `ichimoku-1h-against`: Ichimoku 1h cloud: against.
- `ichimoku-1h-not_inside`: Ichimoku 1h cloud: not_inside.
- `ichimoku-1h-with`: Ichimoku 1h cloud: with.
- `keltner-stretch-k0.0`: Previous close within 0.0 x ATR of Keltner(20, 1.5 ATR) band.
- `keltner-stretch-k0.5`: Previous close within 0.5 x ATR of Keltner(20, 1.5 ATR) band.
- `keltner-stretch-k1.0`: Previous close within 1.0 x ATR of Keltner(20, 1.5 ATR) band.
- `macd-15m-against`: MACD histogram 15m sign against the side.
- `macd-15m-with`: MACD(12,26,9) histogram 15m sign with the side.
- `macd-1h-against`: MACD histogram 1h sign against the side.
- `macd-1h-with`: MACD(12,26,9) histogram 1h sign with the side.
- `max-positions-2`: Up to 2 same-side positions (second at half risk).
- `midline-exit`: Close when the bar closes past the NWE midline.
- `near-touch-0.0`: Near-touch tolerance 0.0 x ATR.
- `near-touch-0.1`: Near-touch tolerance 0.1 x ATR.
- `near-touch-0.2`: Near-touch tolerance 0.2 x ATR.
- `near-touch-0.25`: Near-touch tolerance 0.25 x ATR.
- `near-touch-0.3`: Near-touch tolerance 0.3 x ATR.
- `news-30/30`: Skip 30 min before to 30 min after every release.
- `news-60/60`: Skip 60 min before to 60 min after every release.
- `news-off`: No release skip.
- `overlap-only-12-17`: Only 12-17 UTC (London/NY overlap).
- `partial-50@0.5+be`: Take 50% at 0.5 of target, stop to entry on the rest.
- `pivot-revert`: Buys only below the daily floor pivot, sells above.
- `pivot-trend`: Buys only above the daily pivot, sells below.
- `risk-0.025`: Risk 2.5% per trade.
- `risk-0.03`: Risk 3% per trade.
- `risk-0.04`: Risk 4% per trade.
- `risk-0.045`: Risk 4.5% per trade.
- `risk-progress-equity_ma20`: Risk progression equity_ma20.
- `risk-progress-half_after_2_losses`: Risk progression half_after_2_losses.
- `rsi-ct-only-if<=40`: Counter-trend entries need RSI14 15m <= 40 (sells >= 60).
- `rsi-exit-70`: Close buys when RSI14 >= 70 (sells <= 30) at a bar close.
- `same-bar-reentry`: Allow re-entry on the bar a trade closed (optimistic).
- `spread-ratio<1.5`: Skip when the last bar's spread is >= 1.5 x its 1-day average.
- `spread-ratio<2.0`: Skip when the last bar's spread is >= 2.0 x its 1-day average.
- `stoch<= 20`: Stochastic(14,3) %K: buys need <= 20, sells >= 80.
- `stoch<= 30`: Stochastic(14,3) %K: buys need <= 30, sells >= 70.
- `stop-1.5atr`: Stop 1.5 x ATR instead of 2.0.
- `stop-2.5atr`: Stop 2.5 x ATR instead of 2.0.
- `stop-3.0atr`: Stop 3.0 x ATR instead of 2.0.
- `supertrend-15m-against`: Supertrend(10,3) 15m must point AGAINST the side (stretched).
- `supertrend-15m-with`: Supertrend(10,3) 15m must agree with the side.
- `supertrend-1h-against`: Supertrend(10,3) 1h must point AGAINST the side (stretched).
- `supertrend-1h-with`: Supertrend(10,3) 1h must agree with the side.
- `supertrend-4h-against`: Supertrend(10,3) 4h must point AGAINST the side (stretched).
- `supertrend-4h-with`: Supertrend(10,3) 4h must agree with the side.
- `swing-stop-10`: Stop beyond the 10-bar swing low/high + 0.25 ATR, clipped 0.75-3 ATR.
- `swing-stop-10-buf0.5`: Stop beyond the 10-bar swing + 0.5 ATR, clipped 0.75-3 ATR.
- `swing-stop-20`: Stop beyond the 20-bar swing low/high + 0.25 ATR, clipped 0.75-3 ATR.
- `swing-stop-20-buf0.5`: Stop beyond the 20-bar swing + 0.5 ATR, clipped 0.75-3 ATR.
- `swing-stop-5`: Stop beyond the 5-bar swing low/high + 0.25 ATR, clipped 0.75-3 ATR.
- `target-x0.75`: Margin target x 0.75.
- `target-x1.25`: Margin target x 1.25.
- `target-x1.5`: Margin target x 1.5.
- `target-x2.0`: Margin target x 2.0.
- `time-stop-16`: Close at bar close after 16 bars (x15m).
- `time-stop-32`: Close at bar close after 32 bars (x15m).
- `time-stop-4`: Close at bar close after 4 bars (x15m).
- `time-stop-8`: Close at bar close after 8 bars (x15m).
- `trail-0.5atr-from-0.3`: Trail stop 0.5 x ATR after 0.3 of the way to target.
- `trail-1.0atr-from-0.3`: Trail stop 1.0 x ATR after 0.3 of the way to target.
- `trail-1.0atr-from-0.5`: Trail stop 1.0 x ATR after 0.5 of the way to target.
- `trail-1.5atr-from-0.0`: Trail stop 1.5 x ATR after 0.0 of the way to target.
- `twap-revert-k0.0`: Buys only 0.0 x ATR below the UTC-day TWAP (VWAP stand-in), sells above.
- `twap-revert-k1.0`: Buys only 1.0 x ATR below the UTC-day TWAP (VWAP stand-in), sells above.
- `twap-revert-k2.0`: Buys only 2.0 x ATR below the UTC-day TWAP (VWAP stand-in), sells above.
- `twap-trend`: Buys only above the day TWAP, sells below.
- `vol-size-boost_low`: ATR-based size scaling boost_low.
- `vol-size-cut_high`: ATR-based size scaling cut_high.
- `vol-size-inverse`: ATR-based size scaling inverse.
- `with-trend-x0.5`: With-trend entries at 0.5 x risk (counter-trend unchanged half).
- `with-trend-x0.75`: With-trend entries at 0.75 x risk (counter-trend unchanged half).

## 5. Sensitivity of the hour block (reported only, not used for selection)

| Blocked UTC hours | IS $ | OOS $ | OOS 7-start median | Full-year $ | Full DD | Full t/mo |
|---|---:|---:|---:|---:|---:|---:|
| none (baseline) | +$215 | +$84 | +$386 | +$528 | 16.9% | 33.8 |
| 0,2,8,20 (IS choice) | +$1,439 | +$639 | +$622 | +$2,953 | 18.8% | 35.0 |
| 2,8,20 | +$1,157 | +$149 | +$476 | +$1,743 | 20.4% | 35.9 |
| 0,8,20 | -$78 | +$527 | +$454 | +$524 | 16.6% | 25.6 |
| 0,2,20 | +$1,490 | +$250 | +$499 | +$2,144 | 18.5% | 35.2 |
| 0,2,8 | -$162 | +$619 | +$619 | +$399 | 23.7% | 23.3 |
| 0,1,2,8,20 | -$92 | +$694 | +$712 | +$489 | 16.9% | 21.1 |
| 23,0,2,8,20 | +$1,204 | +$668 | +$668 | +$2,681 | 17.2% | 33.8 |
| 0,2,8,18,20 | +$1,642 | +$780 | +$739 | +$3,636 | 19.0% | 34.3 |
| 0,2,8,9,20,21 | +$1,563 | +$689 | +$685 | +$3,314 | 18.9% | 34.0 |

Every variant beats the baseline OOS, but the IS dollars swing wildly between neighbours (the $2,000 account hits the 0.01-lot minimum after drawdowns, see section 6), so the size of the gain is not stable.

## 6. Account size and the 0.01-lot minimum

At $2,000 the risk budget (3.5%, half for counter-trend, halved again by the soft throttle) is often too small for a 0.01-lot trade with a 2 x ATR stop, so setups are skipped (`skipped_min_lot`). That is the main reason the baseline trades less than it could, and it makes results path-dependent. % = net / start, after $7/lot.

| Candidate | Start | IS t/mo | IS % | OOS t/mo | OOS % | OOS DD | OOS avg R | Full t/mo | Full % | Full DD | Min-lot skips (full) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `baseline` | $2,000 | 34.7 | +10.8% | 29.2 | +4.2% | 18.1% | 0.065 | 33.8 | +26.4% | 16.9% | 240 |
| `baseline` | $5,000 | 40.5 | +5.9% | 36.2 | +3.0% | 18.8% | 0.037 | 39.1 | +19.6% | 19.3% | 93 |
| `baseline` | $20,000 | 43.9 | +30.7% | 35.9 | +7.6% | 18.7% | 0.030 | 41.1 | +48.3% | 19.2% | 0 |
| `block-is-worst-hours` | $2,000 | 36.2 | +72.0% | 31.9 | +32.0% | 17.5% | 0.098 | 35.0 | +147.7% | 18.8% | 89 |
| `block-is-worst-hours` | $5,000 | 39.9 | +77.9% | 32.7 | +34.6% | 19.1% | 0.084 | 37.4 | +152.2% | 19.7% | 22 |
| `block-is-worst-hours` | $20,000 | 39.4 | +87.3% | 32.4 | +32.2% | 19.8% | 0.077 | 37.0 | +166.6% | 19.9% | 0 |
| `htf-1h` | $2,000 | 31.9 | +19.0% | 31.9 | +4.5% | 18.7% | 0.071 | 32.3 | +35.6% | 18.1% | 277 |
| `htf-1h` | $5,000 | 43.6 | +55.3% | 36.2 | +8.7% | 17.8% | 0.037 | 41.1 | +81.3% | 19.9% | 35 |
| `htf-1h` | $20,000 | 45.0 | +27.4% | 36.2 | +8.3% | 20.2% | 0.037 | 42.0 | +50.1% | 20.9% | 0 |
| `swing-stop-20` | $2,000 | 41.3 | +56.0% | 33.2 | +16.4% | 18.4% | 0.089 | 39.6 | +83.5% | 19.6% | 123 |
| `swing-stop-20` | $5,000 | 43.9 | +26.7% | 36.9 | +9.8% | 19.7% | 0.046 | 41.6 | +42.7% | 21.7% | 65 |
| `swing-stop-20` | $20,000 | 46.2 | +53.8% | 36.7 | +11.3% | 18.7% | 0.048 | 42.9 | +82.7% | 18.0% | 0 |
| `swing-stop-20 + htf-1h` | $2,000 | 42.9 | +89.6% | 34.2 | +10.4% | 17.4% | 0.088 | 40.8 | +126.3% | 19.7% | 84 |
| `swing-stop-20 + htf-1h` | $5,000 | 43.4 | +27.1% | 36.9 | +2.9% | 20.6% | 0.046 | 41.2 | +44.5% | 20.9% | 65 |
| `swing-stop-20 + htf-1h` | $20,000 | 45.7 | +46.1% | 36.4 | +10.6% | 19.8% | 0.045 | 42.6 | +71.6% | 19.7% | 0 |
| `swing-stop-20 + htf-1h + block-is-worst-hours` | $2,000 | 39.9 | +140.0% | 32.9 | +25.2% | 22.4% | 0.069 | 37.8 | +246.2% | 23.4% | 55 |
| `swing-stop-20 + htf-1h + block-is-worst-hours` | $5,000 | 42.3 | +134.8% | 33.7 | +38.0% | 23.2% | 0.087 | 39.4 | +242.4% | 23.9% | 4 |
| `swing-stop-20 + htf-1h + block-is-worst-hours` | $20,000 | 40.4 | +96.2% | 33.7 | +18.8% | 23.9% | 0.070 | 38.1 | +145.8% | 24.1% | 0 |


## 7. Caveats

- One year, one instrument file, one IS/OOS split. OOS is about 4 months and contains several missing days in the download.
- Results are path-dependent: the soft throttle, the min-lot skip and the 27% halt make small rule changes move dollars a lot. That is why every finalist is also shown over 7 start dates.
- Hour / weekday blocks are data-mined from IS; holding up OOS is encouraging but is a small sample.
- Full-year figures include IS and so are optimistic for tuned candidates; use the OOS columns to judge.
- Bar-close exits (`time_stop`, `signal_exit`) fill at the bar close; the structural stop uses the swing low/high of bars before the entry.
- Start offsets 0 and 10 days give identical runs: the 500-bar NWE window and the higher-timeframe indicators are still warming up during the first ~10 days, so no trade is possible there.
- `donchian-stretch-k0.0` takes no trades (a close at or below the 20-bar low including that bar almost never happens); it is listed for completeness.
- The time stop here closes at the bar close; Task P6 specifies the next bar's open, so this is not a P6 verdict.
- Same-bar re-entry is optimistic (intrabar order unknown).
- Contract size, commission and leverage are assumptions, not GatesFX data; a broker's real spread/commission will differ.
- No result here is a profit claim. Shadow and demo runs come before any change goes live.

## 8. Note on the first pass

A first pass ranked candidates by a single IS path (start offset 0). Its greedy combination started with `supertrend-15m-against` (IS +$1,605 vs baseline +$215), which lost OOS (-$219 vs +$84): an in-sample overfit. The protocol was then changed to rank by the IS median over 7 start dates. Pass-1 results are kept in `research_pass1.json` for transparency.
