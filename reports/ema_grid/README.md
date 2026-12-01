# EMA grid study: which EMAs matter for the gold bot on 5m vs 15m (research, Task R8)

Backtest research only. No orders were sent and no broker was contacted (`orders_sent: false` in every
row). No engine default is changed by this study. Every number is a simulation on one year of historical
Dukascopy bid/ask data, not a forecast and not a promise of profit.

## Short answer

- **The EMA that matters is the one the bot already uses: EMA 25 vs EMA 50 on the 1-hour chart (rule E4).**
  Removing it (15m entries, hour block, $7/lot) drops the tune median from +$1,440 to -$84, held-out from
  +$639 to +$211, and the full year from +$2,953 to +$582 (it takes more trades: 44.7 vs 35.0 a month, but
  worse ones: avg R +0.026 vs +0.104). Moving the same 25/50 check to the 15m chart loses money (-$215 full
  year). Stricter 1h versions (price vs EMA 250, or 25/50/100 fully stacked) take fewer trades and make less
  over the full year (+$270 and +$451).
- **No extra EMA condition reliably improved the 15m bot.** 840 single EMA rules (18 lengths x 5m/15m/1h/4h:
  price side, distance, slope, pair order, crosses, alignment score, stack order, compression, bounces),
  300 pairs and 72 score-sizing schemes were screened. None beat the permutation-null bar for that many
  tries. Of 63 rules run through the real engine, 42 beat the default in the tune window, only 2 of those
  also beat it held-out from Jul 9, by $3 and $10 (`comp|60|hi` +$642 and half size when `score|15|le|0.8` fails +$649, vs +$639), and **none** beat it at more than 3 of 7 held-out start dates. Picking the
  best rule fresh in each walk-forward fold lost to the default in all 4 test folds.
- Example of the trap: the best tune rule ("skip when the 5m EMAs are stacked 60%+ in the trade
  direction") lifted the tune median to +$2,124 but made +$415 held-out vs +$639 for the default and lost at
  7 of 7 start dates. On held-out trades the effect reversed.
- **The TradingView EMAs (100/170/610/1585 on 5m) do not help these entries.** As filters they all removed
  more good trades than bad ones in the tune window (for example, "price on the trade side of the 5m EMA 100"
  kept only 56 of 311 trades, at +0.041 R vs +0.105 R for the rest). The bot buys stretched dips at the lower
  NWE band, which is usually under the short and medium EMAs.
- **5m entries are worse than 15m.** The same rules on 5-minute bars lose money: the tune run from Nov 9 hits
  the 27% halt (-$555), and held-out is -$458 at 85 trades a month. EMA filters improve the 5m version a little,
  but none gets near the 15m default held-out (the best 5m candidate made -$90).
- **EMA pullback entries as extra trades do not work.** Only 5 of 72 settings made money in tune on each
  timeframe. Held-out, 3 of 72 made money on 15m and 0 of 72 on 5m, and every top tune pick lost held-out.
- **near_touch_atr 0.2** looks better in tune (median +$1,598 vs +$1,440) but worse held-out (+$523 vs +$639;
  median of 7 starts $517 vs $622). Keep 0.15.
- NAS100 (not tuned): the top gold 15m rule helped NAS100's held-out window (+$552 vs +$57, 6 of 7 starts)
  but hurt its tune window (-$502 vs -$352, both halted). That is mixed, not evidence that it works in general.

**How the bot should use EMAs:** keep the 1h EMA 25/50 trend filter as it is, keep 15m entries, and do not
add more EMA filters, EMA-score sizing or EMA pullback entries. **No default change, so there is no separate
default PR.**

## Method and assumptions (labelled)

- Data: `data/dukascopy/xauusd_m5_bidask.npz` (real Dukascopy XAUUSD bid/ask, Nov 9 2025 to Nov 8 2026;
  session filter and repeated flat quotes removed), 15m bars built from it. NAS100:
  `data/dukascopy/nas100_m5_bidask.npz`. The 1-minute file was not used: no question here needed 1-minute timing.
- Default = the current backtest default: 15m NWE mult 2.5 band touches, near-touch 0.15 ATR, E4 (EMA 25/50
  on 1h), counter-trend half size, 3.5% risk, 1h+4h bias, news skip 0/+15 min, no new entries in UTC hours
  0, 2, 8, 20. The 5m version is the same settings with `bar_minutes=5`.
- Accounting: $2,000 start, stop_out (an entry bar that reaches the stop is booked as a loss), 27% trailing
  halt, 10% daily cap, half risk below 87.5% of peak, bid/ask fills from the file, 0.01-lot minimum; $0 or
  **$7 per lot round turn** commission on top of the spread (an assumption, not a GatesFX fee). Gold contract
  100 oz/lot at 1:100; NAS100 $1/point/lot, 0.01 lot, 1:100 (research assumptions, not broker metadata).
- Windows: **tune = Nov 9 2025 to Jul 9 2026; held-out = Jul 9 to Nov 8 2026**. Tune start dates: +0, 10, ...,
  60 days; held-out start dates: +0, 7, ..., 42 days. Walk-forward: tune 4 months, test the next 2 months,
  rolled by 2 months (test windows Mar 9-May 9, May 9-Jul 9, Jul 9-Sep 9, Sep 9-Nov 8 2026; the first two are
  inside the main tune window, so they are not out of sample for rules chosen on the main tune window).
- Features: EMAs of length 8, 9, 13, 20, 21, 25, 34, 50, 55, 89, 100, 144, 170, 200, 233, 377, 610 and 1585 on
  5m, 15m, 1h and 4h mid prices. Each entry uses only bars that had closed before it opened. "With" means the
  feature points the way of the trade. EMA 1585 on 4h is never ready inside this year, and EMA 610 on 4h is
  ready for only 57% of bars. Rules that are not ready on at least 80% of tune trades were dropped from
  selection.
- Attribution population: the default's entries with the halt off and a $100,000 balance, so every setup is
  seen and the 0.01-lot minimum never skips one. R per trade (P&L / planned risk) does not depend on size.
  Trades/month and $ figures always come from the real $2,000 runs.
- Screen: a rule's tune gain = the total R of the trades it would remove, with the sign flipped. Eligible
  rules keep 30-97% of trades. Permutation null: R shuffled across tune trades 500 times; the 95th percentile
  of the best gain over every eligible rule is the bar a real effect has to clear.
- Engine pool per timeframe: the top 20 single rules (skip), the top 10 as half size instead of skip, the top
  15 pairs, the top 10 score-sizing schemes (full / half / skip by EMA alignment score), plus the 8
  TradingView-EMA rules forced in.
- **Pass rule (set before the held-out runs):** beat the same-timeframe default after $7/lot on the tune median of
  7 starts, the held-out run from Jul 9, at least 5 of 7 held-out starts, and at least 3 of 4 walk-forward
  test folds. A 5m candidate must also beat the 15m default held-out.
- Caveats: many EMA features are strongly correlated, so the share of features whose ranking held out (73%
  on 15m, 67% on 5m) overstates how much independent evidence there is. The tune-vs-held-out correlation of
  rule gains on 15m (+0.65) mostly reflects that rules removing more trades cost more R in both windows. One
  year of data only.

## Files

`emafeat.py` (features and rules), `engine.py` (data, windows, gates, engine runs), `study.py` (attribution,
screen, engine pool, walk-forward, null, NAS100), `triggers.py` (EMA pullback entries via
`reports/m1_confluence/sim.py`), `existing_ema.py` (the bot's own EMA rule swapped), `make_report.py`
(tables below). Outputs: `ema_grid.json`, `triggers.json`, `existing_ema.json`.

```bash
.venv/bin/python reports/ema_grid/study.py --workers 8     # ~10 minutes on 8 cores
.venv/bin/python reports/ema_grid/triggers.py
.venv/bin/python reports/ema_grid/existing_ema.py
.venv/bin/python reports/ema_grid/make_report.py           # prints the tables below
```

# Results

Cells: trades / trades per month / net $ / win rate / max drawdown % of peak / avg R. HALT = 27% trailing halt hit. $ is after $7/lot unless the column says $0.

Pass rule (set before looking at held-out results): a candidate beats the same-timeframe default (hour block) after $7/lot on: the tune median of 7 starts, the held-out run from Jul 9, at least 5 of 7 held-out start dates, and at least 3 of 4 walk-forward test folds; a 5m candidate must also beat the 15m default held-out.

## 15-minute entries

### Reference rules

| rule | tune $7 (offset 0) | tune $0 | tune median of 7 starts $7 | held-out $7 | held-out $0 | held-out 7 starts (min / median) | full year $7 |
|---|---|---|---|---|---|---|---|
| default | 288 / 36.2 / $+1,439 / 69.1% / 10.7% / +0.106 | $+1,419 | $+1,440 | 128 / 31.9 / $+639 / 68.0% / 17.5% / +0.098 | $+659 | $+514 / $+622 | 419 / 35.0 / $+2,953 / 69.0% / 18.8% / +0.104 |
| near_touch_0.2 | 307 / 38.6 / $+1,821 / 69.7% / 9.9% / +0.106 | $+1,590 | $+1,598 | 131 / 32.7 / $+523 / 66.4% / 16.6% / +0.070 | $+534 | $+404 / $+517 | 442 / 37.0 / $+3,230 / 69.0% / 18.7% / +0.097 |
| no_hour_block | 276 / 34.7 / $+215 / 66.7% / 16.5% / +0.069 | $+466 | $+232 | 117 / 29.2 / $+84 / 65.0% / 18.1% / +0.065 | $+119 | $-40 / $+386 | 404 / 33.8 / $+528 / 66.6% / 16.9% / +0.073 |

### 1. Which EMA conditions separate winners from losers (attribution)

148 numeric features had at least 80% of tune trades defined. For 108 of them (73%) the best tune quintile also beat the worst tune quintile on held-out trades (about 50% is what chance gives).

Quintiles are of the trade-direction-relative value (positive = with the trade). Cells: avg R (trades).

| feature | tune Q1 | Q2 | Q3 | Q4 | Q5 | tune spread | held-out Q1 | Q2 | Q3 | Q4 | Q5 | same order held-out |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| order|5 | +0.12 (59) | +0.09 (63) | +0.24 (49) | +0.23 (61) | -0.12 (79) | 0.36 | +0.17 (31) | +0.06 (32) | +0.08 (23) | -0.04 (24) | +0.10 (20) | no |
| slope|5|233 | +0.13 (62) | +0.12 (62) | +0.25 (62) | -0.09 (62) | +0.07 (63) | 0.34 | +0.07 (37) | +0.05 (26) | +0.18 (28) | +0.00 (21) | +0.05 (18) | yes |
| slope|15|1585 | +0.18 (59) | +0.08 (59) | -0.05 (59) | +0.28 (59) | -0.05 (59) | 0.33 | +0.09 (38) | +0.12 (28) | -0.00 (30) | +0.23 (12) | +0.03 (22) | yes |
| dist|60|21 | +0.07 (62) | +0.12 (62) | +0.27 (62) | +0.04 (62) | -0.03 (63) | 0.30 | +0.02 (38) | +0.16 (24) | +0.10 (24) | +0.12 (25) | -0.01 (19) | yes |
| slope|5|170 | +0.09 (62) | +0.14 (62) | +0.26 (62) | -0.04 (62) | +0.03 (63) | 0.30 | +0.08 (38) | +0.12 (26) | +0.05 (27) | +0.10 (22) | +0.01 (17) | no |
| dist|15|89 | +0.10 (62) | +0.04 (62) | +0.28 (62) | +0.06 (62) | -0.01 (63) | 0.30 | +0.09 (35) | +0.08 (34) | +0.10 (22) | +0.13 (21) | -0.04 (18) | yes |
| score|240 | +0.17 (60) | +0.09 (64) | +0.03 (60) | -0.12 (22) | +0.13 (105) | 0.29 | +0.15 (37) | +0.05 (35) | +0.24 (20) | -0.11 (7) | -0.05 (31) | yes |
| dist|5|50 | +0.09 (62) | +0.30 (62) | +0.01 (62) | +0.05 (62) | +0.03 (63) | 0.29 | -0.05 (33) | +0.19 (29) | +0.14 (21) | +0.10 (31) | +0.01 (16) | yes |
| dist|60|377 | +0.15 (59) | +0.04 (59) | +0.06 (59) | +0.24 (59) | -0.05 (60) | 0.29 | +0.11 (38) | +0.09 (35) | +0.03 (25) | +0.06 (11) | +0.06 (21) | yes |
| slope|15|13 | +0.04 (62) | +0.23 (62) | +0.14 (62) | -0.05 (62) | +0.11 (63) | 0.29 | +0.13 (34) | -0.06 (25) | -0.08 (21) | +0.17 (35) | +0.20 (15) | no |
| slope|5|200 | +0.09 (62) | +0.14 (62) | +0.24 (62) | -0.04 (62) | +0.05 (63) | 0.28 | +0.08 (38) | +0.08 (27) | +0.14 (29) | +0.02 (19) | +0.01 (17) | yes |
| slope|5|20 | +0.19 (62) | -0.04 (62) | +0.24 (62) | -0.01 (62) | +0.08 (63) | 0.28 | -0.07 (36) | +0.06 (24) | +0.27 (24) | +0.12 (26) | +0.08 (20) | yes |
| dist|60|20 | +0.07 (62) | +0.12 (62) | +0.21 (62) | +0.13 (62) | -0.06 (63) | 0.27 | +0.02 (38) | +0.14 (23) | +0.12 (25) | +0.08 (26) | +0.05 (18) | yes |
| slope|240|8 | +0.13 (61) | +0.15 (62) | -0.12 (63) | +0.15 (62) | +0.15 (63) | 0.27 | +0.05 (39) | +0.33 (18) | +0.13 (24) | -0.04 (37) | +0.03 (12) | no |
| slope|60|8 | +0.13 (62) | +0.25 (62) | +0.08 (62) | -0.02 (62) | +0.04 (63) | 0.27 | +0.04 (35) | +0.19 (26) | +0.21 (30) | -0.08 (22) | -0.07 (17) | yes |

Which EMA price was closest to at entry, on the 15m chart:

| nearest EMA | tune trades | tune WR | tune avg R | held-out trades | held-out WR | held-out avg R |
|---|---|---|---|---|---|---|
| 8 | 48 | 72.9% | +0.099 | 23 | 60.9% | -0.018 |
| 9 | 2 | 100.0% | +0.433 | - | - | - |
| 13 | 9 | 44.4% | -0.370 | 1 | 100.0% | +0.591 |
| 20 | 6 | 66.7% | -0.178 | 5 | 80.0% | +0.214 |
| 21 | 8 | 62.5% | -0.098 | - | - | - |
| 25 | 16 | 75.0% | +0.273 | 3 | 33.3% | -0.530 |
| 34 | 19 | 63.2% | +0.119 | 8 | 87.5% | +0.499 |
| 50 | 12 | 75.0% | +0.074 | 3 | 100.0% | +0.577 |
| 55 | 8 | 62.5% | -0.033 | 6 | 33.3% | -0.520 |
| 89 | 27 | 70.4% | +0.153 | 7 | 85.7% | +0.384 |
| 100 | 24 | 75.0% | +0.274 | 9 | 66.7% | +0.141 |
| 144 | 16 | 75.0% | +0.074 | 7 | 57.1% | -0.077 |
| 170 | 13 | 69.2% | +0.027 | 4 | 25.0% | -0.602 |
| 200 | 14 | 85.7% | +0.264 | 6 | 50.0% | -0.219 |
| 233 | 30 | 63.3% | +0.015 | 10 | 80.0% | +0.274 |
| 377 | 23 | 78.3% | +0.271 | 19 | 68.4% | +0.128 |
| 610 | 30 | 66.7% | -0.039 | 15 | 66.7% | +0.085 |
| 1585 | 6 | 66.7% | -0.001 | 4 | 100.0% | +0.409 |

Which EMA price was closest to at entry, on the 60m chart:

| nearest EMA | tune trades | tune WR | tune avg R | held-out trades | held-out WR | held-out avg R |
|---|---|---|---|---|---|---|
| 8 | 51 | 62.7% | +0.004 | 16 | 68.8% | +0.064 |
| 9 | 14 | 64.3% | +0.029 | 6 | 83.3% | +0.364 |
| 13 | 17 | 70.6% | +0.053 | 8 | 62.5% | -0.002 |
| 20 | 15 | 73.3% | +0.269 | 7 | 71.4% | +0.143 |
| 21 | 12 | 66.7% | -0.020 | 2 | 50.0% | -0.107 |
| 25 | 26 | 69.2% | +0.179 | 10 | 70.0% | +0.172 |
| 34 | 22 | 68.2% | -0.011 | 7 | 42.9% | -0.289 |
| 50 | 17 | 82.4% | +0.250 | 10 | 60.0% | -0.097 |
| 55 | 33 | 72.7% | +0.163 | 11 | 72.7% | +0.215 |
| 89 | 21 | 71.4% | +0.194 | 13 | 69.2% | +0.178 |
| 100 | 14 | 78.6% | +0.188 | 8 | 50.0% | -0.159 |
| 144 | 12 | 66.7% | -0.126 | 5 | 80.0% | +0.331 |
| 170 | 17 | 64.7% | -0.067 | 7 | 42.9% | -0.324 |
| 200 | 8 | 100.0% | +0.342 | 6 | 66.7% | +0.013 |
| 233 | 14 | 71.4% | +0.080 | 6 | 66.7% | +0.145 |
| 377 | 6 | 83.3% | +0.192 | 4 | 100.0% | +0.451 |
| 610 | 10 | 60.0% | -0.044 | 4 | 100.0% | +0.454 |
| 1585 | 2 | 100.0% | +0.620 | - | - | - |

### 2a. Trade-level screen of every rule

- Rules tried at trade level: 840 single conditions (389 eligible: defined on at least 80% of tune trades and keeping 30-97% of them), 300 pairs of the top 25 (300 eligible), 72 score-sizing schemes.
- Permutation null (500 shuffles of R across tune trades, max over every eligible rule): median best gain +6.4 R, 95th percentile +11.7 R.
- Rules whose tune gain beat that 95% bar: 0 singles, 0 pairs.
- Correlation between a rule's tune gain and its held-out gain, across eligible singles: +0.65.

| rule | tune: kept / trades | tune avg R kept vs removed | tune WR kept vs removed | t | tune gain (R) | held-out gain (R) | held-out avg R kept vs removed |
|---|---|---|---|---|---|---|---|
| `order|5|le|0.6` | 232 / 311 | +0.165 vs -0.116 | 75.0% vs 57.0% | 2.66 | +9.1 | -1.9 | +0.074 vs +0.095 |
| `pair|15|9-21|against` | 230 / 311 | +0.154 vs -0.077 | 74.3% vs 59.3% | 2.21 | +6.3 | -1.3 | +0.081 vs +0.058 |
| `pair|15|8-21|against` | 235 / 311 | +0.142 vs -0.055 | 73.6% vs 60.5% | 1.83 | +4.2 | -0.7 | +0.085 vs +0.036 |
| `score|15|le|0.8` | 285 / 311 | +0.113 vs -0.113 | 71.6% vs 57.7% | 1.31 | +3.0 | +2.0 | +0.099 vs -0.246 |
| `slope|5|200|against` | 196 / 311 | +0.162 vs -0.023 | 75.0% vs 62.6% | 1.96 | +2.6 | +0.6 | +0.112 vs -0.017 |
| `slope|240|20|with` | 298 / 311 | +0.106 vs -0.197 | 71.1% vs 53.8% | 1.36 | +2.6 | -1.0 | +0.070 vs +0.516 |
| `slope|5|55|against` | 259 / 311 | +0.121 vs -0.044 | 72.2% vs 61.5% | 1.33 | +2.3 | +0.2 | +0.086 vs -0.018 |
| `side|15|25|against` | 272 / 311 | +0.114 vs -0.049 | 71.7% vs 61.5% | 1.17 | +1.9 | -0.1 | +0.084 vs +0.008 |
| `slope|5|9|against` | 266 / 311 | +0.116 vs -0.039 | 71.4% vs 64.4% | 1.23 | +1.7 | +0.3 | +0.087 vs -0.031 |
| `slope|240|21|with` | 301 / 311 | +0.101 vs -0.121 | 70.8% vs 60.0% | 0.89 | +1.2 | -1.2 | +0.070 vs +0.250 |
| `slope|5|144|against` | 215 / 311 | +0.140 vs -0.010 | 74.0% vs 62.5% | 1.48 | +0.9 | -0.2 | +0.093 vs +0.010 |
| `slope|5|170|against` | 211 / 311 | +0.143 vs -0.009 | 73.9% vs 63.0% | 1.53 | +0.9 | +0.2 | +0.102 vs -0.006 |
| `slope|240|25|with` | 291 / 311 | +0.103 vs -0.044 | 71.1% vs 60.0% | 0.77 | +0.9 | -3.1 | +0.057 vs +0.389 |
| `pair|5|34-89|against` | 197 / 311 | +0.151 vs -0.005 | 74.6% vs 63.2% | 1.65 | +0.6 | -1.4 | +0.093 vs +0.038 |
| `side|15|20|against` | 282 / 311 | +0.105 vs -0.018 | 71.3% vs 62.1% | 0.75 | +0.5 | +0.9 | +0.091 vs -0.104 |

The user's TradingView EMAs (100/170/610/1585 on 5m) as filters:

| rule | tune kept / trades | tune avg R kept vs removed | tune gain (R) | held-out kept / trades | held-out gain (R) |
|---|---|---|---|---|---|
| `side|5|100|with` | 56 / 311 | +0.041 vs +0.105 | -26.9 | 14 / 130 | -11.6 |
| `side|5|100|against` | 255 / 311 | +0.105 vs +0.041 | -2.3 | 116 / 130 | +1.5 |
| `side|5|170|with` | 84 / 311 | +0.019 vs +0.122 | -27.6 | 24 / 130 | -8.9 |
| `side|5|170|against` | 227 / 311 | +0.122 vs +0.019 | -1.6 | 106 / 130 | -1.2 |
| `side|5|610|with` | 175 / 311 | +0.063 vs +0.133 | -18.1 | 58 / 130 | -10.4 |
| `side|5|610|against` | 136 / 311 | +0.133 vs +0.063 | -11.0 | 72 / 130 | +0.3 |
| `side|5|1585|with` | 243 / 311 | +0.102 vs +0.064 | -4.3 | 85 / 130 | -8.0 |
| `side|5|1585|against` | 68 / 311 | +0.064 vs +0.102 | -24.8 | 45 / 130 | -2.0 |

### 2b. Real-engine runs of the candidate pool (ranked by tune median)

| # | candidate | tune median $7 | tune $0 | held-out $7 (trades / per mo / $ / WR / DD / avg R) | held-out $0 | held-out starts beating default | WF folds beating default | full year $7 | passes |
|---|---|---|---|---|---|---|---|---|---|
| 1 | `filter:order|5|le|0.6&slope|240|25|with` | $+2,131 | $+2,380 | 108 / 26.9 / $+382 / 66.7% / 14.4% / +0.090 | $+398 | 0/7 | 0/4 | $+3,517 | no |
| 2 | `filter:order|5|le|0.6` | $+2,124 | $+2,611 | 115 / 28.7 / $+415 / 67.8% / 16.6% / +0.098 | $+422 | 0/7 | 0/4 | $+3,810 | no |
| 3 | `filter:order|5|le|0.6&slope|240|21|with` | $+2,064 | $+2,490 | 111 / 27.7 / $+410 / 67.6% / 16.6% / +0.098 | $+435 | 0/7 | 0/4 | $+3,792 | no |
| 4 | `filter:order|5|le|0.6&slope|240|20|with` | $+2,063 | $+2,350 | 113 / 28.2 / $+405 / 67.3% / 16.3% / +0.090 | $+418 | 0/7 | 0/4 | $+3,415 | no |
| 5 | `filter:order|5|le|0.6&comp|60|hi` | $+1,944 | $+2,411 | 113 / 28.2 / $+409 / 68.1% / 16.7% / +0.109 | $+419 | 0/7 | 0/4 | $+3,826 | no |
| 6 | `filter:order|5|le|0.6&score|15|le|0.8` | $+1,933 | $+2,480 | 114 / 28.4 / $+408 / 67.5% / 14.0% / +0.062 | $+395 | 0/7 | 0/4 | $+3,132 | no |
| 7 | `filter:order|5|le|0.6&score|5|le|0.8` | $+1,933 | $+2,480 | 114 / 28.4 / $+408 / 67.5% / 14.0% / +0.062 | $+395 | 0/7 | 0/4 | $+3,132 | no |
| 8 | `filter:order|5|le|0.6&pair|15|8-21|against` | $+1,900 | $+2,158 | 112 / 27.9 / $+332 / 67.9% / 15.2% / +0.074 | $+370 | 0/7 | 0/4 | $+2,883 | no |
| 9 | `filter:order|5|le|0.6&pair|15|9-21|against` | $+1,890 | $+2,112 | 112 / 27.9 / $+332 / 67.9% / 15.2% / +0.074 | $+370 | 0/7 | 0/4 | $+2,822 | no |
| 10 | `filter:order|5|le|0.6&pair|15|144-233|with` | $+1,839 | $+2,313 | 111 / 27.7 / $+405 / 67.6% / 15.9% / +0.091 | $+402 | 0/7 | 0/4 | $+3,099 | no |
| 11 | `filter:order|5|le|0.6&pair|5|21-55|against` | $+1,814 | $+2,117 | 110 / 27.4 / $+287 / 67.3% / 16.3% / +0.062 | $+342 | 0/7 | 0/4 | $+2,789 | no |
| 12 | `half:slope|5|55|against` | $+1,774 | $+1,976 | 127 / 31.7 / $+571 / 67.7% / 17.0% / +0.096 | $+584 | 0/7 | 2/4 | $+3,385 | no |
| 13 | `filter:score|15|le|0.8` | $+1,737 | $+2,358 | 124 / 30.9 / $+480 / 67.7% / 17.2% / +0.062 | $+515 | 0/7 | 1/4 | $+3,566 | no |
| 14 | `filter:comp|60|hi` | $+1,736 | $+1,792 | 126 / 31.4 / $+642 / 68.2% / 17.5% / +0.103 | $+736 | 1/7 | 3/4 | $+3,293 | no |
| 15 | `filter:order|5|le|0.6&slope|5|34|against` | $+1,734 | $+2,103 | 109 / 27.2 / $+278 / 67.0% / 15.9% / +0.053 | $+290 | 0/7 | 0/4 | $+2,878 | no |
| 16 | `half:side|15|25|against` | $+1,719 | $+1,770 | 126 / 31.4 / $+571 / 67.5% / 17.4% / +0.088 | $+634 | 0/7 | 2/4 | $+3,228 | no |
| 17 | `filter:pair|15|8-21|against&slope|5|9|against` | $+1,706 | $+1,982 | 108 / 26.9 / $+263 / 67.6% / 14.2% / +0.059 | $+253 | 0/7 | 0/4 | $+2,180 | no |
| 18 | `filter:order|5|le|0.6&slope|5|55|against` | $+1,706 | $+2,182 | 111 / 27.7 / $+332 / 67.6% / 16.2% / +0.069 | $+353 | 0/7 | 0/4 | $+2,850 | no |
| 19 | `half:order|5|le|0.6` | $+1,691 | $+2,216 | 127 / 31.7 / $+539 / 67.7% / 15.0% / +0.096 | $+609 | 0/7 | 0/4 | $+3,514 | no |
| 20 | `filter:pair|5|25-50|against` | $+1,655 | $+1,759 | 116 / 28.9 / $+392 / 68.1% / 16.0% / +0.074 | $+420 | 0/7 | 0/4 | $+2,635 | no |
| 21 | `filter:slope|240|20|with` | $+1,639 | $+1,715 | 125 / 31.2 / $+573 / 67.2% / 17.6% / +0.089 | $+632 | 2/7 | 1/4 | $+3,240 | no |
| 22 | `filter:slope|5|170|against` | $+1,621 | $+1,903 | 108 / 26.9 / $+216 / 65.7% / 13.8% / +0.029 | $+243 | 0/7 | 0/4 | $+1,946 | no |
| 23 | `half:score|15|le|0.8` | $+1,590 | $+1,749 | 128 / 31.9 / $+649 / 68.0% / 16.0% / +0.098 | $+674 | 2/7 | 3/4 | $+3,406 | no |
| 24 | `filter:slope|5|55|against` | $+1,578 | $+2,332 | 120 / 29.9 / $+385 / 66.7% / 18.7% / +0.052 | $+424 | 0/7 | 0/4 | $+2,845 | no |
| 25 | `filter:slope|5|34|against` | $+1,576 | $+1,920 | 120 / 29.9 / $+390 / 66.7% / 18.6% / +0.051 | $+432 | 0/7 | 0/4 | $+2,919 | no |
| 26 | `filter:pair|15|9-21|against&slope|5|34|against` | $+1,566 | $+1,938 | 109 / 27.2 / $+267 / 67.0% / 16.0% / +0.053 | $+275 | 0/7 | 0/4 | $+2,482 | no |
| 27 | `filter:side|15|25|against` | $+1,554 | $+2,181 | 120 / 29.9 / $+390 / 66.7% / 17.5% / +0.050 | $+433 | 0/7 | 0/4 | $+3,181 | no |
| 28 | `filter:side|15|20|against` | $+1,554 | $+2,121 | 122 / 30.4 / $+457 / 67.2% / 17.3% / +0.051 | $+464 | 0/7 | 0/4 | $+3,165 | no |
| 29 | `filter:side|15|21|against` | $+1,554 | $+2,121 | 121 / 30.2 / $+455 / 66.9% / 16.7% / +0.047 | $+460 | 0/7 | 0/4 | $+3,127 | no |
| 30 | `half:slope|5|9|against` | $+1,552 | $+1,613 | 125 / 31.2 / $+572 / 68.0% / 16.6% / +0.094 | $+628 | 3/7 | 0/4 | $+3,108 | no |
| 31 | `filter:slope|5|200|against` | $+1,550 | $+2,057 | 108 / 26.9 / $+300 / 66.7% / 12.9% / +0.054 | $+296 | 0/7 | 0/4 | $+2,455 | no |
| 32 | `filter:slope|5|9|against` | $+1,531 | $+1,816 | 120 / 29.9 / $+409 / 67.5% / 16.9% / +0.054 | $+442 | 0/7 | 0/4 | $+2,685 | no |
| 33 | `half:pair|15|8-21|against` | $+1,531 | $+1,742 | 127 / 31.7 / $+519 / 67.7% / 15.6% / +0.095 | $+495 | 0/7 | 0/4 | $+3,104 | no |
| 34 | `half:slope|240|20|with` | $+1,527 | $+1,653 | 125 / 31.2 / $+573 / 67.2% / 17.6% / +0.089 | $+632 | 2/7 | 1/4 | $+2,950 | no |
| 35 | `half:pair|15|9-21|against` | $+1,511 | $+1,935 | 127 / 31.7 / $+534 / 67.7% / 15.1% / +0.095 | $+518 | 0/7 | 0/4 | $+3,112 | no |
| 36 | `filter:pair|15|9-21|against` | $+1,507 | $+1,612 | 112 / 27.9 / $+310 / 67.9% / 15.7% / +0.073 | $+360 | 0/7 | 0/4 | $+2,192 | no |
| 37 | `filter:pair|5|34-89|against` | $+1,507 | $+1,750 | 101 / 25.2 / $+217 / 68.3% / 16.4% / +0.060 | $+279 | 0/7 | 0/4 | $+1,952 | no |
| 38 | `filter:side|5|170|against` | $+1,498 | $+2,163 | 112 / 27.9 / $+273 / 67.0% / 15.0% / +0.053 | $+277 | 0/7 | 0/4 | $+2,337 | no |
| 39 | `half:slope|240|21|with` | $+1,484 | $+1,508 | 123 / 30.7 / $+575 / 67.5% / 17.6% / +0.096 | $+633 | 2/7 | 2/4 | $+2,924 | no |
| 40 | `filter:pair|15|9-21|against&slope|5|9|against` | $+1,467 | $+1,855 | 107 / 26.7 / $+255 / 67.3% / 14.6% / +0.055 | $+255 | 0/7 | 0/4 | $+2,155 | no |
| 41 | `filter:pair|15|8-21|against` | $+1,464 | $+1,855 | 113 / 28.2 / $+333 / 68.1% / 14.8% / +0.077 | $+369 | 0/7 | 0/4 | $+2,553 | no |
| 42 | `filter:slope|5|144|against` | $+1,461 | $+1,815 | 110 / 27.4 / $+238 / 65.5% / 13.7% / +0.036 | $+255 | 0/7 | 0/4 | $+1,925 | no |
| 43 | `filter:slope|240|25|with` | $+1,440 | $+1,483 | 118 / 29.4 / $+527 / 67.0% / 17.0% / +0.081 | $+523 | 0/7 | 2/4 | $+187 | no |
| 44 | `filter:slope|240|21|with` | $+1,440 | $+1,482 | 122 / 30.4 / $+574 / 67.2% / 17.6% / +0.089 | $+608 | 1/7 | 2/4 | $+2,829 | no |
| 45 | `ssize:15|0.4|0.6|against` | $+1,382 | $+1,829 | 120 / 29.9 / $+418 / 66.7% / 12.7% / +0.053 | $+475 | 0/7 | 0/4 | $+2,583 | no |
| 46 | `ssize:5|0.2|0.8|against` | $+1,337 | $+1,794 | 124 / 30.9 / $+405 / 67.7% / 15.5% / +0.066 | $+413 | 0/7 | 0/4 | $+2,280 | no |
| 47 | `ssize:5|0.2|0.6|against` | $+1,324 | $+1,471 | 125 / 31.2 / $+433 / 68.0% / 17.2% / +0.063 | $+480 | 0/7 | 0/4 | $+1,939 | no |
| 48 | `ssize:5|0.4|0.8|against` | $+1,323 | $+1,972 | 124 / 30.9 / $+413 / 67.7% / 15.4% / +0.060 | $+434 | 0/7 | 0/4 | $+2,759 | no |
| 49 | `half:slope|5|200|against` | $+1,316 | $+1,716 | 127 / 31.7 / $+546 / 66.9% / 13.2% / +0.082 | $+570 | 0/7 | 1/4 | $+3,107 | no |
| 50 | `filter:side|5|100|against` | $+1,270 | $+1,639 | 120 / 29.9 / $+499 / 67.5% / 13.2% / +0.061 | $+503 | 0/7 | 1/4 | $+2,384 | no |
| 51 | `filter:slope|5|233|against` | $+1,256 | $+1,431 | 104 / 25.9 / $+344 / 68.3% / 14.2% / +0.066 | $+376 | 0/7 | 0/4 | $+1,561 | no |
| 52 | `ssize:5|0.4|0.6|against` | $+1,167 | $+1,399 | 125 / 31.2 / $+464 / 68.0% / 17.0% / +0.062 | $+475 | 0/7 | 1/4 | $+2,728 | no |
| 53 | `ssize:5|0.0|0.6|against` | $+1,126 | $+1,375 | 127 / 31.7 / $+613 / 67.7% / 16.1% / +0.091 | $+638 | 1/7 | 1/4 | $+2,732 | no |
| 54 | `ssize:15|0.2|0.6|against` | $+1,037 | $+1,525 | 125 / 31.2 / $+483 / 66.4% / 12.9% / +0.050 | $+506 | 0/7 | 0/4 | $+2,071 | no |
| 55 | `ssize:5|0.0|0.8|against` | $+845 | $+1,459 | 126 / 31.4 / $+558 / 67.5% / 14.5% / +0.089 | $+568 | 0/7 | 1/4 | $+2,596 | no |
| 56 | `ssize:15|0.2|0.8|against` | $+680 | $+1,348 | 120 / 29.9 / $+356 / 66.7% / 13.4% / +0.043 | $+416 | 0/7 | 0/4 | $+2,021 | no |
| 57 | `ssize:15|0.0|0.6|against` | $+647 | $+1,104 | 127 / 31.7 / $+623 / 66.9% / 13.1% / +0.088 | $+655 | 1/7 | 1/4 | $+2,104 | no |
| 58 | `filter:side|5|610|against` | $+582 | $+964 | 84 / 21.0 / $+550 / 71.4% / 9.2% / +0.110 | $+598 | 2/7 | 1/4 | $+1,595 | no |
| 59 | `filter:side|5|1585|with` | $+406 | $+15 | 78 / 19.5 / $+184 / 64.1% / 18.3% / +0.034 | $+172 | 0/7 | 0/4 | $+375 | no |
| 60 | `filter:side|5|1585|against` | $+92 | $+234 | 50 / 12.5 / $-118 / 64.0% / 13.5% / -0.018 | $-112 | 0/7 | 0/4 | $+369 | no |
| 61 | `filter:side|5|100|with` | $-25 | $-118 | 14 / 3.5 / $-48 / 57.1% / 7.7% / -0.108 | $-45 | 0/7 | 0/4 | $-198 | no |
| 62 | `filter:side|5|170|with` | $-76 | $-71 | 24 / 6.0 / $+87 / 66.7% / 10.2% / +0.065 | $+92 | 0/7 | 0/4 | $+16 | no |
| 63 | `filter:side|5|610|with` | $-94 | $-97 | 55 / 13.7 / $-13 / 60.0% / 16.0% / -0.036 | $-23 | 0/7 | 0/4 | $-153 | no |

### 3a. Clean walk-forward (rule chosen on each fold's tune window only)

| fold | tune window | test window | rule picked on tune | tune $7 | test $7 (trades / per mo / $ / WR / DD / avg R) | default test $7 |
|---|---|---|---|---|---|---|
| 1 | 2025-11-09 to 2026-03-09 | 2026-03-09 to 2026-05-09 | `order|5|le|0.6` | $+1,334 | 45 / 22.5 / $+178 / 71.1% / 8.2% / 0.148 | $+533 |
| 2 | 2026-01-09 to 2026-05-09 | 2026-05-09 to 2026-07-09 | `order|5|le|0.6` | $+1,478 | 69 / 34.4 / $+184 / 69.6% / 11.3% / 0.119 | $+478 |
| 3 | 2026-03-09 to 2026-07-09 | 2026-07-09 to 2026-09-09 | `slope|240|20|with` | $+1,027 | 63 / 30.9 / $+389 / 69.8% / 8.3% / 0.115 | $+421 |
| 4 | 2026-05-09 to 2026-09-09 | 2026-09-09 to 2026-11-08 | `far|15|377` | $+1,417 | 29 / 14.7 / $-122 / 55.2% / 21.3% / -0.116 | $+183 |

### 3b. Random-gate null

Best tune candidate `filter:order|5|le|0.6&slope|240|25|with` blocks 20.8% of held-out default entries. 40 random gates with the same block rate, held-out $7: min $+285, median $+448, max $+1,077. The candidate's held-out $+382 beats 13 of 40.

## 5-minute entries

### Reference rules

| rule | tune $7 (offset 0) | tune $0 | tune median of 7 starts $7 | held-out $7 | held-out $0 | held-out 7 starts (min / median) | full year $7 |
|---|---|---|---|---|---|---|---|
| default | 161 / 20.2 / $-555 / 46.0% / 27.8% / -0.071 HALT | $-540 | $-38 | 341 / 85.1 / $-458 / 48.7% / 24.4% / -0.037 | $-449 | $-458 / $-448 | 161 / 13.5 / $-555 / 46.0% / 27.8% / -0.071 HALT |
| near_touch_0.2 | 162 / 20.4 / $-541 / 46.3% / 27.1% / -0.066 HALT | $-543 | $-321 | 253 / 63.1 / $-540 / 47.4% / 27.0% / -0.084 HALT | $-542 | $-540 / $-448 | 162 / 13.5 / $-541 / 46.3% / 27.1% / -0.066 HALT |
| no_hour_block | 83 / 10.4 / $-531 / 38.6% / 27.3% / -0.259 HALT | $-528 | $-491 | 183 / 45.7 / $-414 / 45.4% / 27.2% / -0.118 HALT | $-407 | $-544 / $-433 | 83 / 6.9 / $-531 / 38.6% / 27.3% / -0.259 HALT |

### 1. Which EMA conditions separate winners from losers (attribution)

146 numeric features had at least 80% of tune trades defined. For 98 of them (67%) the best tune quintile also beat the worst tune quintile on held-out trades (about 50% is what chance gives).

Quintiles are of the trade-direction-relative value (positive = with the trade). Cells: avg R (trades).

| feature | tune Q1 | Q2 | Q3 | Q4 | Q5 | tune spread | held-out Q1 | Q2 | Q3 | Q4 | Q5 | same order held-out |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| slope|60|233 | -0.04 (163) | +0.05 (162) | +0.04 (163) | +0.21 (163) | -0.11 (163) | 0.32 | -0.09 (112) | +0.03 (65) | -0.06 (69) | +0.05 (58) | -0.13 (71) | yes |
| dist|60|200 | -0.07 (163) | +0.20 (163) | -0.11 (162) | +0.14 (163) | -0.01 (163) | 0.31 | -0.08 (102) | -0.03 (78) | +0.01 (59) | -0.02 (72) | -0.10 (64) | no |
| dist|240|55 | -0.07 (163) | +0.19 (163) | -0.11 (162) | +0.12 (163) | +0.03 (163) | 0.30 | -0.10 (104) | +0.01 (71) | +0.01 (55) | -0.09 (94) | -0.03 (51) | no |
| dist|5|34 | +0.00 (168) | -0.09 (168) | +0.20 (168) | -0.02 (168) | +0.03 (169) | 0.29 | -0.02 (82) | -0.01 (79) | +0.03 (78) | -0.13 (76) | -0.14 (60) | yes |
| slope|15|21 | +0.03 (167) | +0.14 (169) | -0.15 (168) | +0.05 (168) | +0.04 (169) | 0.29 | +0.02 (71) | -0.06 (83) | -0.01 (88) | -0.00 (69) | -0.21 (64) | no |
| dist|60|89 | +0.03 (167) | -0.07 (167) | +0.21 (167) | -0.02 (167) | -0.01 (168) | 0.28 | -0.03 (99) | -0.01 (93) | -0.15 (67) | -0.03 (56) | -0.06 (60) | no |
| slope|60|200 | +0.01 (161) | +0.04 (165) | +0.03 (160) | +0.18 (164) | -0.10 (164) | 0.28 | -0.10 (117) | +0.10 (60) | -0.07 (61) | +0.01 (70) | -0.14 (67) | yes |
| slope|240|144 | -0.01 (147) | -0.06 (147) | +0.21 (144) | +0.02 (150) | +0.06 (150) | 0.28 | -0.14 (82) | +0.00 (98) | +0.04 (96) | +0.10 (31) | -0.20 (68) | yes |
| slope|240|13 | -0.06 (167) | -0.06 (168) | +0.21 (169) | -0.03 (167) | +0.05 (170) | 0.27 | -0.09 (96) | +0.01 (81) | -0.00 (77) | -0.15 (62) | -0.03 (59) | yes |
| dist|15|9 | -0.07 (168) | +0.02 (168) | +0.18 (168) | -0.09 (168) | +0.08 (169) | 0.27 | -0.16 (76) | +0.04 (88) | -0.01 (83) | +0.03 (63) | -0.17 (65) | no |
| slope|240|100 | +0.01 (154) | -0.05 (156) | +0.21 (154) | -0.06 (155) | +0.10 (155) | 0.27 | -0.11 (90) | +0.06 (68) | -0.08 (107) | +0.10 (41) | -0.11 (69) | no |
| slope|15|20 | +0.03 (167) | +0.14 (169) | -0.12 (168) | +0.02 (168) | +0.05 (169) | 0.26 | +0.01 (72) | -0.04 (81) | -0.02 (92) | -0.03 (65) | -0.19 (65) | no |
| dist|60|233 | -0.06 (163) | +0.17 (163) | -0.09 (162) | +0.17 (163) | -0.04 (163) | 0.26 | -0.06 (101) | -0.00 (80) | -0.05 (65) | -0.06 (64) | -0.08 (65) | no |
| slope|60|377 | -0.01 (154) | -0.01 (156) | +0.11 (154) | +0.19 (156) | -0.07 (155) | 0.26 | -0.11 (86) | +0.07 (93) | -0.16 (73) | +0.06 (47) | -0.08 (76) | yes |
| slope|240|25 | -0.12 (166) | +0.14 (166) | +0.06 (166) | +0.04 (170) | +0.02 (167) | 0.26 | -0.16 (107) | +0.20 (73) | -0.09 (84) | -0.16 (44) | -0.03 (67) | yes |

Which EMA price was closest to at entry, on the 15m chart:

| nearest EMA | tune trades | tune WR | tune avg R | held-out trades | held-out WR | held-out avg R |
|---|---|---|---|---|---|---|
| 8 | 143 | 59.4% | +0.018 | 55 | 50.9% | -0.142 |
| 9 | 18 | 50.0% | -0.057 | 9 | 44.4% | -0.240 |
| 13 | 50 | 68.0% | +0.197 | 14 | 50.0% | -0.050 |
| 20 | 26 | 42.3% | -0.333 | 11 | 63.6% | +0.182 |
| 21 | 12 | 66.7% | +0.082 | 7 | 57.1% | +0.091 |
| 25 | 27 | 48.1% | +0.018 | 18 | 33.3% | -0.286 |
| 34 | 63 | 47.6% | -0.077 | 16 | 43.8% | -0.099 |
| 50 | 36 | 61.1% | +0.087 | 21 | 47.6% | +0.043 |
| 55 | 48 | 58.3% | +0.093 | 25 | 44.0% | -0.081 |
| 89 | 45 | 42.2% | -0.259 | 23 | 47.8% | -0.113 |
| 100 | 50 | 52.0% | -0.020 | 14 | 57.1% | +0.174 |
| 144 | 39 | 59.0% | +0.037 | 20 | 40.0% | -0.201 |
| 170 | 36 | 63.9% | +0.392 | 14 | 50.0% | +0.092 |
| 200 | 35 | 62.9% | +0.146 | 22 | 45.5% | -0.135 |
| 233 | 59 | 59.3% | +0.119 | 35 | 51.4% | +0.033 |
| 377 | 74 | 55.4% | -0.003 | 31 | 54.8% | +0.111 |
| 610 | 57 | 59.6% | -0.044 | 26 | 38.5% | -0.277 |
| 1585 | 23 | 60.9% | +0.021 | 14 | 78.6% | +0.420 |

Which EMA price was closest to at entry, on the 60m chart:

| nearest EMA | tune trades | tune WR | tune avg R | held-out trades | held-out WR | held-out avg R |
|---|---|---|---|---|---|---|
| 8 | 186 | 57.5% | +0.044 | 76 | 50.0% | -0.068 |
| 9 | 53 | 41.5% | -0.194 | 14 | 57.1% | +0.240 |
| 13 | 61 | 63.9% | +0.142 | 39 | 43.6% | -0.095 |
| 20 | 36 | 44.4% | -0.270 | 16 | 43.8% | -0.121 |
| 21 | 18 | 44.4% | -0.182 | 9 | 44.4% | -0.166 |
| 25 | 49 | 57.1% | +0.112 | 20 | 60.0% | +0.182 |
| 34 | 63 | 49.2% | -0.123 | 25 | 52.0% | +0.099 |
| 50 | 49 | 65.3% | +0.321 | 30 | 46.7% | -0.155 |
| 55 | 67 | 62.7% | +0.244 | 38 | 44.7% | -0.066 |
| 89 | 59 | 50.8% | -0.103 | 22 | 50.0% | +0.027 |
| 100 | 36 | 66.7% | +0.163 | 17 | 58.8% | +0.163 |
| 144 | 35 | 65.7% | +0.155 | 21 | 38.1% | -0.441 |
| 170 | 32 | 56.2% | -0.068 | 8 | 62.5% | +0.117 |
| 200 | 16 | 50.0% | -0.231 | 8 | 37.5% | -0.327 |
| 233 | 25 | 72.0% | +0.103 | 9 | 44.4% | -0.104 |
| 377 | 26 | 61.5% | -0.058 | 10 | 70.0% | +0.269 |
| 610 | 21 | 42.9% | -0.244 | 10 | 40.0% | -0.289 |
| 1585 | 9 | 66.7% | +0.123 | 3 | 66.7% | +0.067 |

### 2a. Trade-level screen of every rule

- Rules tried at trade level: 840 single conditions (399 eligible: defined on at least 80% of tune trades and keeping 30-97% of them), 300 pairs of the top 25 (293 eligible), 72 score-sizing schemes.
- Permutation null (500 shuffles of R across tune trades, max over every eligible rule): median best gain +24.4 R, 95th percentile +36.0 R.
- Rules whose tune gain beat that 95% bar: 0 singles, 0 pairs.
- Correlation between a rule's tune gain and its held-out gain, across eligible singles: +0.11.

| rule | tune: kept / trades | tune avg R kept vs removed | tune WR kept vs removed | t | tune gain (R) | held-out gain (R) | held-out avg R kept vs removed |
|---|---|---|---|---|---|---|---|
| `pair|60|55-144|with` | 709 / 841 | +0.052 vs -0.129 | 58.7% vs 46.2% | 1.92 | +17.0 | +10.6 | -0.025 vs -0.165 |
| `pair|15|200-610|with` | 714 / 841 | +0.051 vs -0.132 | 58.7% vs 45.7% | 1.9 | +16.7 | +22.0 | +0.011 vs -0.333 |
| `score|240|ge|0.2` | 767 / 841 | +0.047 vs -0.219 | 58.0% vs 43.2% | 2.31 | +16.2 | +6.1 | -0.038 vs -0.118 |
| `pair|5|610-1585|with` | 714 / 841 | +0.049 vs -0.121 | 58.5% vs 46.5% | 1.77 | +15.4 | +21.4 | +0.009 vs -0.329 |
| `pair|15|170-610|with` | 716 / 841 | +0.048 vs -0.118 | 58.5% vs 46.4% | 1.71 | +14.7 | +22.9 | +0.014 vs -0.364 |
| `slope|240|55|with` | 743 / 841 | +0.046 vs -0.147 | 58.4% vs 43.9% | 1.75 | +14.4 | +19.7 | +0.004 vs -0.352 |
| `pair|60|50-200|with` | 711 / 841 | +0.047 vs -0.107 | 58.4% vs 47.7% | 1.64 | +14.0 | +14.9 | -0.012 vs -0.175 |
| `slope|240|50|with` | 746 / 841 | +0.045 vs -0.145 | 58.3% vs 44.2% | 1.71 | +13.8 | +10.6 | -0.024 vs -0.221 |
| `order|60|ge|0.4` | 803 / 841 | +0.042 vs -0.360 | 57.7% vs 36.8% | 2.61 | +13.7 | -7.4 | -0.072 vs +0.410 |
| `pair|240|8-21|with` | 787 / 841 | +0.041 vs -0.225 | 57.8% vs 40.7% | 1.85 | +12.2 | -2.1 | -0.060 vs +0.062 |
| `slope|240|34|with` | 778 / 841 | +0.041 vs -0.191 | 58.0% vs 41.3% | 1.7 | +12.0 | +4.9 | -0.040 vs -0.123 |
| `far|5|233` | 567 / 841 | +0.056 vs -0.043 | 59.1% vs 51.8% | 1.37 | +11.9 | +11.6 | -0.030 vs -0.082 |
| `slope|240|25|with` | 792 / 841 | +0.040 vs -0.241 | 57.8% vs 38.8% | 1.82 | +11.8 | +1.8 | -0.048 vs -0.075 |
| `side|240|200|with` | 631 / 841 | +0.050 vs -0.055 | 58.3% vs 51.9% | 1.34 | +11.6 | +4.4 | -0.058 vs -0.034 |
| `pair|240|9-21|with` | 784 / 841 | +0.039 vs -0.196 | 57.8% vs 42.1% | 1.68 | +11.2 | -0.1 | -0.055 vs +0.002 |

The user's TradingView EMAs (100/170/610/1585 on 5m) as filters:

| rule | tune kept / trades | tune avg R kept vs removed | tune gain (R) | held-out kept / trades | held-out gain (R) |
|---|---|---|---|---|---|
| `side|5|100|with` | 231 / 841 | +0.032 vs +0.020 | -12.3 | 80 / 375 | +9.6 |
| `side|5|100|against` | 610 / 841 | +0.020 vs +0.032 | -7.4 | 295 / 375 | +8.9 |
| `side|5|170|with` | 319 / 841 | +0.006 vs +0.034 | -17.9 | 112 / 375 | +11.0 |
| `side|5|170|against` | 522 / 841 | +0.034 vs +0.006 | -1.8 | 263 / 375 | +7.4 |
| `side|5|610|with` | 535 / 841 | +0.017 vs +0.035 | -10.6 | 216 / 375 | +3.3 |
| `side|5|610|against` | 306 / 841 | +0.035 vs +0.017 | -9.1 | 159 / 375 | +15.2 |
| `side|5|1585|with` | 680 / 841 | +0.033 vs -0.017 | +2.8 | 278 / 375 | +11.0 |
| `side|5|1585|against` | 170 / 841 | -0.039 vs +0.039 | -26.4 | 97 / 375 | +7.4 |

### 2b. Real-engine runs of the candidate pool (ranked by tune median)

| # | candidate | tune median $7 | tune $0 | held-out $7 (trades / per mo / $ / WR / DD / avg R) | held-out $0 | held-out starts beating default | WF folds beating default | full year $7 | passes |
|---|---|---|---|---|---|---|---|---|---|
| 1 | `filter:score|240|ge|0.2&score|60|le|0.6` | $+1,069 | $+1,011 | 158 / 39.4 / $-328 / 49.4% / 17.9% / -0.026 | $-331 | 5/7 | 4/4 | $+879 | no |
| 2 | `filter:pair|15|200-610|with&far|60|610` | $+915 | $+371 | 251 / 62.6 / $-453 / 49.8% / 23.5% / +0.004 | $-449 | 2/7 | 3/4 | $+717 | no |
| 3 | `filter:pair|60|55-144|with&far|60|610` | $+892 | $+379 | 254 / 63.4 / $-457 / 49.6% / 23.6% / -0.021 | $-463 | 2/7 | 4/4 | $+612 | no |
| 4 | `filter:pair|5|610-1585|with&far|60|610` | $+841 | $+359 | 250 / 62.4 / $-452 / 49.6% / 23.5% / +0.000 | $-452 | 3/7 | 3/4 | $+497 | no |
| 5 | `filter:order|60|ge|0.6&far|60|610` | $+815 | $+818 | 231 / 57.6 / $-406 / 48.0% / 22.4% / -0.036 | $-394 | 5/7 | 3/4 | $+670 | no |
| 6 | `filter:pair|60|55-144|with&score|240|ge|0.2` | $+729 | $+757 | 281 / 70.1 / $-459 / 48.8% / 24.1% / -0.029 | $-453 | 2/7 | 1/4 | $+509 | no |
| 7 | `filter:pair|60|55-144|with` | $+682 | $+695 | 296 / 73.8 / $-468 / 49.7% / 23.9% / -0.020 | $-463 | 1/7 | 1/4 | $+306 | no |
| 8 | `filter:pair|15|200-610|with&score|240|ge|0.2` | $+651 | $+656 | 282 / 70.4 / $-455 / 49.3% / 23.3% / -0.019 | $-452 | 6/7 | 2/4 | $+431 | no |
| 9 | `filter:pair|60|50-200|with` | $+630 | $-547 | 281 / 70.1 / $-466 / 49.5% / 23.9% / -0.009 | $-465 | 2/7 | 1/4 | $-540 | no |
| 10 | `filter:side|5|610|against` | $+606 | $+393 | 175 / 43.7 / $-184 / 52.0% / 17.8% / -0.010 | $-104 | 7/7 | 2/4 | $+664 | no |
| 11 | `filter:pair|5|610-1585|with` | $+570 | $+530 | 298 / 74.3 / $-369 / 50.0% / 25.1% / +0.001 | $-328 | 4/7 | 2/4 | $+232 | no |
| 12 | `filter:pair|15|200-610|with` | $+558 | $+610 | 297 / 74.1 / $-365 / 50.2% / 24.6% / +0.003 | $-327 | 4/7 | 1/4 | $+283 | no |
| 13 | `filter:pair|15|170-610|with&far|60|610` | $+537 | $+351 | 251 / 62.6 / $-453 / 49.8% / 23.5% / +0.004 | $-449 | 2/7 | 3/4 | $+229 | no |
| 14 | `filter:side|240|200|with` | $+525 | $+615 | 168 / 41.9 / $-542 / 45.2% / 27.1% / -0.131 HALT | $-446 | 4/7 | 1/4 | $+382 | no |
| 15 | `filter:pair|240|9-21|with` | $+503 | $+245 | 312 / 77.8 / $-458 / 48.1% / 25.7% / -0.049 | $-455 | 4/7 | 0/4 | $-39 | no |
| 16 | `half:slope|240|50|with` | $+491 | $-542 | 316 / 78.8 / $-461 / 49.0% / 23.7% / -0.031 | $-454 | 3/7 | 2/4 | $-542 | no |
| 17 | `filter:pair|240|8-21|with` | $+486 | $+501 | 312 / 77.8 / $-458 / 48.1% / 25.7% / -0.049 | $-455 | 4/7 | 1/4 | $+105 | no |
| 18 | `filter:pair|60|50-100|with` | $+446 | $+446 | 294 / 73.3 / $-466 / 50.0% / 23.9% / +0.007 | $-451 | 2/7 | 1/4 | $+287 | no |
| 19 | `half:pair|15|170-610|with` | $+446 | $+349 | 319 / 79.6 / $-455 / 48.6% / 23.4% / -0.045 | $-452 | 4/7 | 2/4 | $+21 | no |
| 20 | `filter:order|60|ge|0.6` | $+434 | $+502 | 259 / 64.6 / $-399 / 48.3% / 24.6% / -0.034 | $-405 | 5/7 | 1/4 | $+439 | no |
| 21 | `ssize:15|0.2|0.6|against` | $+431 | $+238 | 294 / 73.3 / $-201 / 48.0% / 19.2% / -0.036 | $-210 | 7/7 | 3/4 | $+238 | no |
| 22 | `filter:score|240|ge|0.2&pair|240|8-21|with` | $+399 | $+306 | 297 / 74.1 / $-445 / 47.8% / 23.6% / -0.045 | $-457 | 3/7 | 3/4 | $+130 | no |
| 23 | `half:pair|5|610-1585|with` | $+376 | $+238 | 318 / 79.3 / $-453 / 48.4% / 23.3% / -0.048 | $-453 | 4/7 | 3/4 | $+22 | no |
| 24 | `filter:slope|240|55|with&far|60|610` | $+355 | $+550 | 259 / 64.6 / $-455 / 49.0% / 23.7% / -0.012 | $-451 | 2/7 | 4/4 | $-540 | no |
| 25 | `half:slope|240|55|with` | $+348 | $-542 | 318 / 79.3 / $-455 / 48.7% / 23.4% / -0.042 | $-451 | 3/7 | 2/4 | $-544 | no |
| 26 | `half:pair|60|50-200|with` | $+316 | $-550 | 296 / 73.8 / $-458 / 48.0% / 23.4% / -0.051 | $-466 | 3/7 | 3/4 | $-546 | no |
| 27 | `filter:score|240|ge|0.2&pair|240|9-21|with` | $+310 | $+360 | 297 / 74.1 / $-445 / 47.8% / 23.6% / -0.045 | $-457 | 3/7 | 3/4 | $+18 | no |
| 28 | `filter:order|240|ge|0.4` | $+296 | $-550 | 285 / 71.1 / $-411 / 48.1% / 24.2% / -0.046 | $-383 | 6/7 | 3/4 | $-541 | no |
| 29 | `ssize:240|0.4|0.8|with` | $+294 | $-542 | 231 / 57.6 / $-542 / 45.9% / 27.1% / -0.069 HALT | $-541 | 4/7 | 1/4 | $-550 | no |
| 30 | `ssize:15|0.0|0.6|against` | $+291 | $+376 | 295 / 73.6 / $-477 / 46.4% / 24.5% / -0.071 | $-447 | 6/7 | 3/4 | $+131 | no |
| 31 | `filter:slope|240|89|with` | $+289 | $-544 | 282 / 70.4 / $-367 / 48.6% / 22.9% / -0.037 | $-355 | 6/7 | 3/4 | $-540 | no |
| 32 | `filter:score|240|ge|0.2&far|60|610` | $+278 | $-541 | 262 / 65.4 / $-448 / 47.3% / 23.3% / -0.050 | $-454 | 4/7 | 2/4 | $-542 | no |
| 33 | `half:pair|60|55-144|with` | $+266 | $+261 | 301 / 75.1 / $-469 / 48.5% / 24.0% / -0.042 | $-462 | 0/7 | 1/4 | $-31 | no |
| 34 | `filter:pair|15|170-610|with` | $+264 | $+268 | 300 / 74.8 / $-365 / 50.3% / 24.9% / +0.006 | $-328 | 5/7 | 1/4 | $+54 | no |
| 35 | `ssize:240|0.2|0.8|with` | $+264 | $-332 | 247 / 61.6 / $-438 / 46.6% / 24.0% / -0.055 | $-449 | 5/7 | 1/4 | $-547 | no |
| 36 | `filter:score|240|ge|0.2` | $+250 | $-545 | 313 / 78.1 / $-484 / 48.2% / 25.2% / -0.037 | $-455 | 4/7 | 2/4 | $-541 | no |
| 37 | `filter:slope|240|25|with` | $+241 | $+290 | 322 / 80.3 / $-457 / 48.4% / 23.5% / -0.045 | $-450 | 4/7 | 2/4 | $-541 | no |
| 38 | `filter:score|240|ge|0.2&slope|240|25|with` | $+212 | $-541 | 302 / 75.3 / $-455 / 48.3% / 23.4% / -0.037 | $-452 | 4/7 | 3/4 | $-542 | no |
| 39 | `half:pair|15|200-610|with` | $+210 | $+250 | 316 / 78.8 / $-457 / 48.4% / 23.5% / -0.049 | $-454 | 4/7 | 3/4 | $+24 | no |
| 40 | `half:pair|240|8-21|with` | $+200 | $+255 | 321 / 80.1 / $-454 / 48.0% / 24.1% / -0.052 | $-451 | 4/7 | 2/4 | $+47 | no |
| 41 | `filter:slope|240|34|with` | $+191 | $-541 | 315 / 78.6 / $-463 / 49.2% / 23.8% / -0.030 | $-449 | 3/7 | 1/4 | $-541 | no |
| 42 | `half:score|240|ge|0.2` | $+189 | $-543 | 329 / 82.1 / $-469 / 48.3% / 25.1% / -0.048 | $-449 | 5/7 | 2/4 | $-541 | no |
| 43 | `filter:slope|240|50|with` | $+185 | $-541 | 312 / 77.8 / $-458 / 49.7% / 23.5% / -0.019 | $-453 | 3/7 | 1/4 | $-542 | no |
| 44 | `filter:slope|240|55|with` | $+177 | $-545 | 308 / 76.8 / $-360 / 49.7% / 24.3% / -0.003 | $-330 | 4/7 | 1/4 | $-540 | no |
| 45 | `filter:side|60|170|with` | $+125 | $-545 | 279 / 69.6 / $-451 / 49.1% / 23.1% / -0.019 | $-451 | 5/7 | 1/4 | $-541 | no |
| 46 | `filter:score|240|ge|0.2&slope|240|34|with` | $+85 | $-540 | 296 / 73.8 / $-459 / 48.3% / 23.5% / -0.036 | $-450 | 4/7 | 3/4 | $-542 | no |
| 47 | `filter:side|5|1585|with` | $+68 | $-540 | 276 / 68.9 / $-456 / 48.9% / 23.4% / -0.026 | $-445 | 4/7 | 3/4 | $-540 | no |
| 48 | `ssize:240|0.0|0.8|with` | $+39 | $-542 | 264 / 65.9 / $-438 / 47.7% / 23.9% / -0.052 | $-440 | 5/7 | 1/4 | $-548 | no |
| 49 | `ssize:240|0.4|0.6|with` | $+21 | $-546 | 258 / 64.4 / $-464 / 46.1% / 24.9% / -0.076 | $-468 | 3/7 | 1/4 | $-544 | no |
| 50 | `filter:side|5|1585|against` | $-25 | $-28 | 91 / 22.7 / $-202 / 51.6% / 19.6% / -0.032 | $-188 | 7/7 | 3/4 | $-54 | no |
| 51 | `filter:side|5|100|against` | $-34 | $-548 | 283 / 70.6 / $-476 / 47.3% / 24.4% / -0.056 | $-472 | 4/7 | 2/4 | $-548 | no |
| 52 | `ssize:240|0.2|0.6|with` | $-40 | $-544 | 269 / 67.1 / $-465 / 46.8% / 23.2% / -0.059 | $-396 | 4/7 | 2/4 | $-541 | no |
| 53 | `half:order|60|ge|0.4` | $-44 | $-501 | 336 / 83.8 / $-458 / 48.2% / 24.8% / -0.048 | $-448 | 2/7 | 3/4 | $-493 | no |
| 54 | `filter:order|60|ge|0.4` | $-68 | $-455 | 156 / 38.9 / $-542 / 44.2% / 27.1% / -0.166 HALT | $-544 | 2/7 | 2/4 | $-455 | no |
| 55 | `ssize:5|0.0|0.8|against` | $-101 | $-134 | 298 / 74.3 / $-465 / 46.6% / 24.0% / -0.069 | $-452 | 6/7 | 2/4 | $-155 | no |
| 56 | `filter:far|5|233` | $-121 | $-275 | 242 / 60.4 / $-411 / 49.2% / 26.3% / -0.036 | $-352 | 7/7 | 3/4 | $-430 | no |
| 57 | `ssize:5|0.0|0.6|with` | $-193 | $-244 | 295 / 73.6 / $-374 / 48.5% / 19.3% / -0.040 | $-364 | 7/7 | 3/4 | $-370 | no |
| 58 | `filter:side|5|170|against` | $-263 | $-334 | 264 / 65.9 / $-463 / 48.9% / 23.9% / -0.037 | $-238 | 6/7 | 3/4 | $-542 | no |
| 59 | `filter:side|5|170|with` | $-266 | $-194 | 117 / 29.2 / $-90 / 47.9% / 22.6% / -0.057 | $-78 | 6/7 | 3/4 | $-360 | no |
| 60 | `filter:side|5|610|with` | $-295 | $-447 | 209 / 52.1 / $-412 / 46.4% / 27.3% / -0.065 HALT | $-401 | 3/7 | 3/4 | $-437 | no |
| 61 | `filter:score|240|ge|0.2&far|5|233` | $-298 | $-351 | 217 / 54.1 / $-286 / 49.3% / 24.3% / -0.023 | $-271 | 7/7 | 3/4 | $-509 | no |
| 62 | `filter:side|5|100|with` | $-299 | $-227 | 86 / 21.5 / $-194 / 48.8% / 22.7% / -0.072 | $-190 | 5/7 | 4/4 | $-375 | no |
| 63 | `ssize:240|0.2|1.0|with` | $-328 | $-317 | 243 / 60.6 / $-330 / 46.9% / 21.9% / -0.040 | $-310 | 6/7 | 3/4 | $-544 | no |

### 3a. Clean walk-forward (rule chosen on each fold's tune window only)

| fold | tune window | test window | rule picked on tune | tune $7 | test $7 (trades / per mo / $ / WR / DD / avg R) | default test $7 |
|---|---|---|---|---|---|---|
| 1 | 2025-11-09 to 2026-03-09 | 2026-03-09 to 2026-05-09 | `order|60|ge|0.8` | $+1,545 | 54 / 26.9 / $-397 / 46.3% / 23.3% / -0.182 | $-132 |
| 2 | 2026-01-09 to 2026-05-09 | 2026-05-09 to 2026-07-09 | `order|5|ge|0.2` | $+1,328 | 167 / 83.3 / $-268 / 49.7% / 25.8% / -0.043 | $-47 |
| 3 | 2026-03-09 to 2026-07-09 | 2026-07-09 to 2026-09-09 | `side|15|1585|against` | $+825 | 54 / 26.5 / $-170 / 48.1% / 18.4% / -0.112 | $-396 |
| 4 | 2026-05-09 to 2026-09-09 | 2026-09-09 to 2026-11-08 | `near|15|8|1.0` | $+396 | 91 / 46.2 / $-211 / 49.5% / 17.9% / 0.019 | $-450 |

### 3b. Random-gate null

Best tune candidate `filter:score|240|ge|0.2&score|60|le|0.6` blocks 62.4% of held-out default entries. 40 random gates with the same block rate, held-out $7: min $-552, median $-427, max $+205. The candidate's held-out $-328 beats 27 of 40.

## The bot's existing EMA rule, swapped

| bot's EMA rule (15m entries, hour block) | tune median of 7 starts $7 | held-out $7 (trades / per mo / $ / WR / DD / avg R) | held-out median of 7 starts | walk-forward test folds $7 | full year $7 |
|---|---|---|---|---|---|
| E4 1h (current) | $+1,440 | 128 / 31.9 / $+639 / 68.0% / 17.5% / +0.098 | $+622 | $+533 / $+478 / $+421 / $+183 | 419 / 35.0 / $+2,953 / 69.0% / 18.8% / +0.104 |
| no EMA rule | $-84 | 228 / 56.9 / $+211 / 65.3% / 17.7% / +0.031 | $+509 | $+126 / $+617 / $+86 / $+145 | 534 / 44.7 / $+582 / 63.7% / 17.7% / +0.026 |
| E1 1h (price vs EMA 250) | $+419 | 85 / 21.2 / $+472 / 68.2% / 18.4% / +0.093 | $+554 | $+148 / $+313 / $+299 / $+190 | 234 / 19.6 / $+270 / 68.4% / 19.1% / +0.106 |
| E2 1h (25/50/100 stacked) | $+984 | 101 / 25.2 / $+646 / 70.3% / 17.3% / +0.138 | $+526 | $+492 / $+285 / $+437 / $+204 | 252 / 21.1 / $+451 / 67.9% / 16.9% / +0.103 |
| E4 15m | $-218 | 78 / 19.5 / $-1 / 60.3% / 17.5% / -0.033 | $-8 | $+53 / $+456 / $+137 / $-81 | 166 / 13.9 / $-215 / 59.0% / 24.3% / -0.046 |

## EMA pullback entries as an extra entry source (standalone)

144 combinations per run set (9 EMAs x 2 alignment timeframes x 2 stops x 2 targets x 2 entry timeframes).

**15m entries:** 5 of 72 combinations made money in tune after $7; 3 of 72 held-out.

| EMA | align tf | stop xATR | target R | tune $7 | held-out $7 | held-out $0 |
|---|---|---|---|---|---|---|
| 200 | 15m | 2.0 | 1.0 | 82 / 10.3 / $+109 / 52.4% / 24.2% / +0.065 | 52 / 13.0 / $-212 / 48.1% / 18.4% / -0.029 | $-189 |
| 89 | 15m | 2.0 | 1.0 | 109 / 13.7 / $+107 / 55.0% / 21.1% / +0.077 | 46 / 11.5 / $-339 / 43.5% / 23.5% / -0.145 | $-331 |
| 21 | 15m | 1.5 | 1.0 | 79 / 9.9 / $+79 / 46.8% / 27.4% / -0.046 HALT | 185 / 46.2 / $-408 / 48.6% / 28.1% / -0.024 HALT | $-414 |
| 20 | 15m | 1.5 | 1.0 | 81 / 10.2 / $+19 / 45.7% / 27.3% / -0.056 HALT | 189 / 47.2 / $-406 / 48.7% / 27.1% / -0.027 HALT | $-390 |
| 20 | 60m | 1.5 | 1.0 | 236 / 29.7 / $+13 / 50.0% / 27.2% / -0.003 HALT | 158 / 39.4 / $-513 / 46.8% / 27.1% / -0.058 HALT | $-394 |

**5m entries:** 5 of 72 combinations made money in tune after $7; 0 of 72 held-out.

| EMA | align tf | stop xATR | target R | tune $7 | held-out $7 | held-out $0 |
|---|---|---|---|---|---|---|
| 200 | 15m | 2.0 | 1.0 | 126 / 15.8 / $+1,004 / 56.4% / 19.6% / +0.127 | 40 / 10.0 / $-382 / 45.0% / 23.2% / -0.140 | $-376 |
| 200 | 15m | 2.0 | 1.5 | 113 / 14.2 / $+420 / 47.8% / 23.6% / +0.140 | 39 / 9.7 / $-374 / 35.9% / 22.3% / -0.167 | $-369 |
| 89 | 60m | 2.0 | 1.5 | 166 / 20.9 / $+215 / 45.2% / 27.0% / +0.034 HALT | 133 / 33.2 / $-156 / 39.1% / 25.0% / -0.082 | $-159 |
| 55 | 15m | 2.0 | 1.5 | 367 / 46.2 / $+71 / 45.0% / 25.6% / +0.069 | 49 / 12.2 / $-511 / 28.6% / 27.1% / -0.251 HALT | $-523 |
| 89 | 60m | 1.5 | 1.0 | 217 / 27.3 / $+18 / 48.9% / 27.0% / -0.007 HALT | 111 / 27.7 / $-510 / 44.1% / 27.0% / -0.122 HALT | $-506 |

## NAS100 check (not tuned on NAS100)

| entries | rule | tune $7 | held-out $7 | held-out 7 starts beating NAS100 default | full year $7 |
|---|---|---|---|---|---|
| 15m | NAS100 default (gold settings incl. hour block) | 118 / 14.8 / $-352 / 55.1% / 27.1% / -0.101 HALT | 153 / 38.2 / $+57 / 64.0% / 17.6% / +0.052 | - | 118 / 9.9 / $-352 / 55.1% / 27.1% / -0.101 HALT |
| 15m | `filter:order|5|le|0.6` | 112 / 14.1 / $-502 / 57.1% / 27.2% / -0.102 HALT | 126 / 31.4 / $+552 / 66.7% / 12.1% / +0.091 | 6/7 | 112 / 9.4 / $-502 / 57.1% / 27.2% / -0.102 HALT |
| 15m | `filter:order|5|le|0.6&slope|240|20|with` | 105 / 13.2 / $-499 / 55.2% / 27.0% / -0.133 HALT | 120 / 29.9 / $+607 / 67.5% / 12.2% / +0.106 | 6/7 | 105 / 8.8 / $-499 / 55.2% / 27.0% / -0.133 HALT |
| 15m | `filter:order|5|le|0.6&comp|60|hi` | 105 / 13.2 / $-502 / 56.2% / 27.2% / -0.114 HALT | 125 / 31.2 / $+484 / 66.4% / 12.2% / +0.086 | 6/7 | 105 / 8.8 / $-502 / 56.2% / 27.2% / -0.114 HALT |
| 15m | `filter:order|5|le|0.6&slope|240|21|with` | 105 / 13.2 / $-499 / 55.2% / 27.0% / -0.133 HALT | 117 / 29.2 / $+593 / 67.5% / 12.2% / +0.106 | 6/7 | 105 / 8.8 / $-499 / 55.2% / 27.0% / -0.133 HALT |
| 15m | `filter:order|5|le|0.6&slope|240|25|with` | 82 / 10.3 / $-506 / 51.2% / 27.4% / -0.162 HALT | 116 / 28.9 / $+640 / 68.1% / 12.2% / +0.116 | 6/7 | 82 / 6.9 / $-506 / 51.2% / 27.4% / -0.162 HALT |
| 5m | NAS100 default (gold settings incl. hour block) | 91 / 11.4 / $-395 / 46.2% / 27.3% / -0.152 HALT | 133 / 33.2 / $-546 / 49.6% / 27.6% / -0.114 HALT | - | 91 / 7.6 / $-395 / 46.2% / 27.3% / -0.152 HALT |
| 5m | `filter:pair|60|55-144|with&far|60|610` | 130 / 16.4 / $+7 / 46.9% / 27.1% / -0.072 HALT | 89 / 22.2 / $-526 / 48.3% / 27.2% / -0.105 HALT | 6/7 | 130 / 10.9 / $+7 / 46.9% / 27.1% / -0.072 HALT |
| 5m | `filter:order|60|ge|0.6&far|60|610` | 137 / 17.2 / $-390 / 45.3% / 27.1% / -0.120 HALT | 77 / 19.2 / $-549 / 46.8% / 27.5% / -0.132 HALT | 4/7 | 137 / 11.5 / $-390 / 45.3% / 27.1% / -0.120 HALT |
| 5m | `filter:pair|15|200-610|with&far|60|610` | 125 / 15.7 / $-16 / 46.4% / 27.2% / -0.082 HALT | 89 / 22.2 / $-526 / 48.3% / 27.2% / -0.105 HALT | 6/7 | 125 / 10.5 / $-16 / 46.4% / 27.2% / -0.082 HALT |
| 5m | `filter:score|240|ge|0.2&score|60|le|0.6` | 61 / 7.7 / $-497 / 37.7% / 27.1% / -0.348 HALT | 69 / 17.2 / $-472 / 44.9% / 27.2% / -0.179 HALT | 3/7 | 61 / 5.1 / $-497 / 37.7% / 27.1% / -0.348 HALT |
| 5m | `filter:pair|5|610-1585|with&far|60|610` | 161 / 20.2 / $+15 / 50.3% / 27.3% / -0.053 HALT | 89 / 22.2 / $-526 / 48.3% / 27.2% / -0.105 HALT | 6/7 | 161 / 13.5 / $+15 / 50.3% / 27.3% / -0.053 HALT |

- 15m: of the top 20 gold rules (by gold tune gain), 11 also added R on NAS100 tune-window trades (300 trades) and 7 on NAS100 held-out trades (153 trades). Gold tune gains ranged +0.3 to +9.1 R.
- 5m: of the top 20 gold rules (by gold tune gain), 15 also added R on NAS100 tune-window trades (751 trades) and 19 on NAS100 held-out trades (406 trades). Gold tune gains ranged +10.5 to +17.0 R.

## Verdicts

- 15m: 63 candidates in the engine; 42 beat the default's tune median; 2 of those also beat it held-out from Jul 9; passing the full rule: none.
- 5m: 63 candidates in the engine; 51 beat the default's tune median; 36 of those also beat it held-out from Jul 9; passing the full rule: none.
