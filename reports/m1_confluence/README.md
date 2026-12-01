# Moving-average confluence on the 1-minute chart (research, Tasks R7 and R7b)

Backtest only. Nothing here sends orders or contacts a broker; `orders_sent` is `false` in every row.
No engine default is changed. Numbers are simulated on historical Dukascopy XAUUSD bid/ask and are not
a promise of future results.

## What was asked and how it was read

User: "use the moving average multiple in the bot and if there is confluence on the one minute i want it
to take a trade and see how that works". Read as (interpretation, not the user's words):

1. Stack several moving averages across timeframes: EMA 25/50 on 1h (the bot's existing bias), and on
   15m, 5m and 1m an EMA 9/21/50 stack, an SMA 20/50/100 stack and the Nadaraya-Watson (NWE) midline.
2. Take a trade when the 1-minute chart confirms the higher timeframes.
3. Test it two ways: **(B) as a confirmation filter** on the bot's existing 15m entries, and **(A) as a
   standalone entry** that could add trades.
4. Also sweep the NWE band multiplier (**D**), in case "moving average multiple" meant that setting.

## Data actually used (exact)

This is the second run. The first run (Task R7, Nov 30 2026) used a partial snapshot of the download
(164 weekdays, 2025-11-10 to 2026-09-02); its results are kept in `m1_confluence_partial.json`. This run
uses the finished file committed in PR #21: `data/dukascopy/xauusd_m1_bidask.npz` (393,120 raw bars;
106 day-side downloads failed on 92 days, which are missing; nothing is filled). The first 164 days load
bar-for-bar identically from both sources (checked).

- After the session filter and removal of repeated flat quotes: 260,005 tradable 1-minute bars.
- **189 covered weekdays from 2025-11-10 to 2026-11-06** (a day counts when it has both bid and ask and at least
  600 tradable bars). By month: Nov 2025 15, Dec 2025 22, Jan 2026 21, Feb 2026 20, Mar 2026 20, Apr 2026 15, May 2026 14, Jun 2026 15, Jul 2026 13, Aug 2026 7, Sep 2026 11, Oct 2026 12, Nov 2026 4. The full list is `m1_covered_weekdays` in `m1_confluence.json`.
- 71 weekdays between 2025-11-10 and 2026-11-06 have no usable 1-minute data: 2025-12-25, 2026-01-01, 2026-03-02, 2026-03-25, 2026-04-03, 2026-04-06, 2026-04-07, 2026-04-09, 2026-04-17, 2026-04-20, 2026-04-29, 2026-05-01, 2026-05-13, 2026-05-14, 2026-05-15, 2026-05-19, 2026-05-21, 2026-05-27, 2026-06-03, 2026-06-09, 2026-06-10, 2026-06-11, 2026-06-17, 2026-06-25, 2026-06-29, 2026-07-03, 2026-07-07, 2026-07-08, 2026-07-13, 2026-07-14, 2026-07-20, 2026-07-23, 2026-07-24, 2026-07-29, 2026-07-31, 2026-08-03, 2026-08-04, 2026-08-05, 2026-08-07, 2026-08-11, 2026-08-17, 2026-08-18, 2026-08-20, 2026-08-21, 2026-08-25, 2026-08-26, 2026-08-27, 2026-08-28, 2026-08-31, 2026-09-03, 2026-09-04, 2026-09-08, 2026-09-11, 2026-09-14, 2026-09-17, 2026-09-22, 2026-09-24, 2026-09-25, 2026-09-28, 2026-09-29, 2026-10-01, 2026-10-02, 2026-10-05, 2026-10-06, 2026-10-14, 2026-10-15, 2026-10-16, 2026-10-23, 2026-10-27, 2026-10-28, 2026-11-04.
- **Split (unchanged from the first run, so the tuning set is the same):**
  - in-sample = 113 covered days before 2026-05-01 (2025-11-10 to 2026-04-30);
  - **held-out = 76 covered days from 2026-05-04 to 2026-11-06** (up from 51);
  - inside it, **25 days from 2026-09-07 to 2026-11-06 were not in the first run at all**, so they are reported
    separately ("Sep 3 - Nov 6 only"; that column starts a fresh $2,000 account on Sep 3).
- 5-minute proxy (C): the complete M5 file for the full year, Nov 9 2025 to Nov 8 2026, held-out from Jul 9
  2026 (same as Task R5). It uses 5-minute bars as the "fast" chart, so the 1m and 5m stacks coincide there.

## Assumptions (labelled)

- $2,000 start, 3.5% risk per trade, stop_out accounting, 27% trailing halt, 10% daily loss cap, risk
  halved below 87.5% of peak. Fills at bid/ask from the file (buy at ask, sell at bid). Commission $0 or
  $7 per lot round turn, on top of the spread. 0.01-lot minimum; setups that would size below it are skipped.
- **B (filters)** run the real engine (`run_bidask_backtest`, default settings: 15m NWE mult 2.5 touches,
  E4 EMA 25/50 on 1h, near-touch 0.15, counter-trend half size, news skip 0/+15). A gate reads the last
  1-minute bar that closed before the 15m entry bar opens (no look-ahead; must be at most 10 minutes old,
  otherwise the entry is blocked). On the 1-minute test **every row, the baseline included, may only open
  trades on the 164 covered weekdays**, so all rows use the same dates. "Hour block" = no new entries in UTC
  hours 0, 2, 8 and 20 (the backtest default since PR #18 was merged; applied here through the research gate with the engine parameter pinned off, which gives identical results). "none, no hour block" is the old rule.
- **A (standalone)** uses a simple research simulator (`sim.py`), not the engine: market entry at the next
  bar's open after the signal; stop = k x ATR(15m); target = R x stop; stop checked before target inside a
  bar; gaps fill at the open; max hold 240 min (48 bars on 5m); 15-minute cooldown; same news skip; no
  trades across data gaps over 3 hours. All triggers also require the 15m stack to agree with the 1h bias
  and the 5m stack to agree. Triggers: `stack_all_new` (1m EMA 9/21/50 stack just aligned), `ema9_21_cross`,
  `pullback_ema21` (1m dip to EMA21 and close back above, in trend), `nwe_mid_cross` (1m close crosses the
  NWE midline). Grid: stop 1.0/1.5/2.0 x ATR, target 1.0/1.5/2.0 R, session all / hour block / 12-17 UTC.
- Trades per month on the 1-minute windows = trades / (covered weekdays / 21.75). On the 5-minute windows
  it is trades / calendar months.
- Choice rule: the best row by in-sample $ after $7 is the "pick"; held-out is only looked at afterwards.
- Start-date check: the hour-block default and the top 3 in-sample filter rows are re-run with the
  held-out start moved by 0, 7, 14, ..., 42 days (tables B2 and C1b), because results move with the start
  date (0.01-lot minimum at $2,000). The standalone grid and the band sweep use one start date.

## Results

Cells: trades / trades per month / net $ / win rate / max drawdown % of peak / avg R. HALT = 27% trailing halt hit.

### B. 1-minute filters on the 15m default (M1-covered weekdays only)

| gate | hour block | in-sample $7 | held-out $7 | held-out $0 | Sep 3 - Nov 6 only $7 |
|---|---|---|---|---|---|
| fast_stack_against | yes | 139 / 26.8 / $+938 / 70.5% / 12.4% / +0.107 | 86 / 24.6 / $-281 / 60.5% / 17.9% / -0.042 | $-270 | 27 / 23.5 / $-144 / 51.8% / 15.8% / -0.096 |
| **none (default entries)** | yes | 166 / 32.0 / $+759 / 69.3% / 12.4% / +0.109 | 120 / 34.3 / $+273 / 67.5% / 18.0% / +0.087 | $+303 | 29 / 25.2 / $-125 / 55.2% / 17.2% / -0.043 |
| fast_stack_against | no | 158 / 30.4 / $+650 / 69.0% / 13.1% / +0.080 | 81 / 23.2 / $-332 / 59.3% / 20.4% / -0.059 | $-335 | 28 / 24.4 / $-133 / 53.6% / 15.6% / -0.068 |
| **none (default entries)** | no | 174 / 33.5 / $+540 / 66.7% / 13.0% / +0.075 | 131 / 37.5 / $-13 / 64.9% / 15.8% / +0.043 | $-13 | 30 / 26.1 / $-78 / 56.7% / 15.4% / -0.018 |
| fast_above_nwe_mid | no | 85 / 16.4 / $+518 / 69.4% / 10.6% / +0.099 | 39 / 11.2 / $-438 / 43.6% / 21.9% / -0.339 | $-414 | 11 / 9.6 / $-284 / 27.3% / 15.4% / -0.587 |
| fast_above_nwe_mid | yes | 75 / 14.4 / $+511 / 72.0% / 12.2% / +0.149 | 38 / 10.9 / $-384 / 50.0% / 19.2% / -0.246 | $-403 | 11 / 9.6 / $-284 / 27.3% / 15.4% / -0.587 |
| fast_turn_with | yes | 69 / 13.3 / $+47 / 68.1% / 12.5% / +0.055 | 38 / 10.9 / $-369 / 50.0% / 18.4% / -0.244 | $-365 | 13 / 11.3 / $-286 / 38.5% / 15.5% / -0.388 |
| fast_ema9_21_with | yes | 40 / 7.7 / $+2 / 67.5% / 11.4% / +0.032 | 29 / 8.3 / $+86 / 72.4% / 11.9% / +0.101 | $+90 | 4 / 3.5 / $+116 / 100.0% / 2.1% / +0.739 |
| all_tf_stack_with | no | 4 / 0.8 / $-73 / 50.0% / 7.2% / -0.124 | 1 / 0.3 / $-60 / 0.0% / 4.8% / -1.004 | $-60 | 0 / 0.0 / $+0 / - / 0.0% / - |
| all_tf_stack_with | yes | 4 / 0.8 / $-73 / 50.0% / 7.2% / -0.124 | 1 / 0.3 / $-60 / 0.0% / 4.8% / -1.004 | $-60 | 0 / 0.0 / $+0 / - / 0.0% / - |
| fast_and_5m_stack_with | no | 6 / 1.2 / $-168 / 33.3% / 13.2% / -0.438 | 1 / 0.3 / $-60 / 0.0% / 4.8% / -1.004 | $-60 | 0 / 0.0 / $+0 / - / 0.0% / - |
| fast_and_5m_stack_with | yes | 6 / 1.2 / $-168 / 33.3% / 13.2% / -0.438 | 1 / 0.3 / $-60 / 0.0% / 4.8% / -1.004 | $-60 | 0 / 0.0 / $+0 / - / 0.0% / - |
| fast_sma_stack_with | no | 10 / 1.9 / $-171 / 40.0% / 12.1% / -0.413 | 5 / 1.4 / $-109 / 40.0% / 7.9% / -0.274 | $-108 | 0 / 0.0 / $+0 / - / 0.0% / - |
| fast_stack_with | no | 16 / 3.1 / $-182 / 56.2% / 12.4% / -0.150 | 7 / 2.0 / $-0 / 57.1% / 3.0% / +0.009 | $+1 | 1 / 0.9 / $+62 / 100.0% / 0.4% / +1.152 |
| fast_stack_with | yes | 16 / 3.1 / $-182 / 56.2% / 12.4% / -0.150 | 6 / 1.7 / $+59 / 66.7% / 1.6% / +0.178 | $+60 | 1 / 0.9 / $+62 / 100.0% / 0.4% / +1.152 |
| fast_sma_stack_with | yes | 9 / 1.7 / $-183 / 33.3% / 12.1% / -0.521 | 4 / 1.1 / $-49 / 50.0% / 5.7% / -0.092 | $-49 | 0 / 0.0 / $+0 / - / 0.0% / - |
| fast_turn_with | no | 54 / 10.4 / $-188 / 61.1% / 15.6% / -0.043 | 38 / 10.9 / $-429 / 44.7% / 21.4% / -0.321 | $-425 | 13 / 11.3 / $-286 / 38.5% / 15.5% / -0.388 |
| fast_ema9_21_with | no | 32 / 6.2 / $-196 / 59.4% / 15.3% / -0.060 | 25 / 7.2 / $-260 / 56.0% / 15.4% / -0.141 | $-257 | 4 / 3.5 / $+116 / 100.0% / 2.1% / +0.739 |
| fast_turn_and_15m_1h_with | no | 15 / 2.9 / $-281 / 40.0% / 14.8% / -0.402 | 10 / 2.9 / $-41 / 60.0% / 6.2% / -0.060 | $-40 | 3 / 2.6 / $-79 / 33.3% / 5.4% / -0.381 |
| fast_turn_and_15m_1h_with | yes | 14 / 2.7 / $-297 / 42.9% / 14.9% / -0.359 | 8 / 2.3 / $-63 / 50.0% / 6.2% / -0.190 | $-61 | 3 / 2.6 / $-79 / 33.3% / 5.4% / -0.381 |

### B2. 1-minute held-out, start-date check ($7; held-out starts May 1 + N days)

| gate | hour block | +0d | +7d | +14d | +21d | +28d | +35d | +42d |
|---|---|---|---|---|---|---|---|---|
| **none (default entries)** | yes | $+273 | $+306 | $+87 | $+245 | $+402 | $+377 | $+382 |
| fast_stack_against | no | $-332 | $+95 | $-40 | $-35 | $+309 | $+236 | $+211 |
| fast_stack_against | yes | $-281 | $+42 | $-52 | $-10 | $+308 | $+206 | $+211 |

### A. 1-minute standalone entries: top 10 by in-sample $7

| trigger | stop xATR | target R | session | in-sample $7 | held-out $7 | held-out $0 | Sep 3 - Nov 6 only $7 |
|---|---|---|---|---|---|---|---|
| pullback_ema21 | 2.0 | 2.0 | hour_block | 325 / 62.6 / $+208 / 44.6% / 25.9% / +0.072 | 102 / 29.2 / $-527 / 34.3% / 27.0% / -0.183 HALT | $-526 | 76 / 66.1 / $-256 / 40.8% / 22.6% / -0.000 |
| stack_all_new | 2.0 | 1.5 | overlap_12_17 | 112 / 21.6 / $+59 / 43.8% / 23.4% / +0.037 | 77 / 22.0 / $-278 / 41.6% / 24.7% / -0.037 | $-271 | 22 / 19.1 / $+146 / 50.0% / 13.8% / +0.110 |
| pullback_ema21 | 1.0 | 1.0 | overlap_12_17 | 231 / 44.5 / $-125 / 52.4% / 22.2% / +0.037 | 58 / 16.6 / $-542 / 37.9% / 27.1% / -0.248 HALT | $-543 | 37 / 32.2 / $+440 / 59.5% / 12.4% / +0.181 |
| pullback_ema21 | 1.0 | 1.5 | overlap_12_17 | 197 / 37.9 / $-126 / 42.1% / 26.1% / +0.042 | 48 / 13.7 / $-541 / 27.1% / 27.1% / -0.308 HALT | $-541 | 32 / 27.8 / $+74 / 46.9% / 17.1% / +0.143 |
| stack_all_new | 2.0 | 1.0 | overlap_12_17 | 127 / 24.4 / $-136 / 47.2% / 23.0% / -0.010 | 81 / 23.2 / $-417 / 43.2% / 27.0% / -0.126 | $-530 | 23 / 20.0 / $-9 / 47.8% / 13.0% / -0.011 |
| stack_all_new | 2.0 | 2.0 | overlap_12_17 | 105 / 20.2 / $-138 / 37.1% / 23.6% / +0.019 | 73 / 20.9 / $-267 / 39.7% / 23.9% / -0.025 | $-259 | 21 / 18.3 / $+237 / 47.6% / 13.5% / +0.183 |
| stack_all_new | 1.0 | 1.0 | overlap_12_17 | 202 / 38.9 / $-188 / 51.0% / 26.1% / +0.008 | 48 / 13.7 / $-522 / 33.3% / 27.1% / -0.325 HALT | $-520 | 35 / 30.5 / $-31 / 51.4% / 16.5% / +0.049 |
| ema9_21_cross | 1.0 | 1.0 | overlap_12_17 | 143 / 27.5 / $-215 / 51.7% / 24.2% / +0.026 | 43 / 12.3 / $-525 / 32.6% / 27.1% / -0.348 HALT | $-525 | 27 / 23.5 / $+64 / 51.8% / 11.9% / +0.066 |
| nwe_mid_cross | 1.0 | 2.0 | hour_block | 36 / 6.9 / $-230 / 25.0% / 27.2% / -0.257 HALT | 31 / 8.9 / $-384 / 22.6% / 27.0% / -0.366 HALT | $-367 | 77 / 67.0 / $-516 / 33.8% / 27.1% / -0.120 HALT |
| pullback_ema21 | 1.0 | 1.0 | all | 69 / 13.3 / $-255 / 44.9% / 27.7% / -0.122 HALT | 36 / 10.3 / $-370 / 33.3% / 27.0% / -0.290 HALT | $-365 | 100 / 87.0 / $-483 / 45.0% / 27.1% / -0.075 HALT |

In-sample: 2 of 108 grid cells made money after $7.
Held-out: 0 of 108 grid cells made money after $7.
Sep 3 - Nov 6 only: 34 of 108 grid cells made money after $7.

### C1. 5-minute proxy filters (full year)

| gate | hour block | in-sample $7 | held-out $7 | held-out $0 |
|---|---|---|---|---|
| **none (default entries)** | yes | 288 / 36.2 / $+1,439 / 69.1% / 10.7% / +0.106 | 128 / 31.9 / $+639 / 68.0% / 17.5% / +0.098 | $+659 |
| fast_stack_against | yes | 166 / 20.9 / $+373 / 68.7% / 21.5% / +0.067 | 98 / 24.4 / $+559 / 68.4% / 14.4% / +0.108 | $+590 |
| fast_stack_against | no | 187 / 23.5 / $+337 / 67.4% / 21.2% / +0.046 | 95 / 23.7 / $+340 / 66.3% / 13.9% / +0.078 | $+359 |
| **none (default entries)** | no | 276 / 34.7 / $+215 / 66.7% / 16.5% / +0.069 | 117 / 29.2 / $+84 / 65.0% / 18.1% / +0.065 | $+119 |
| fast_above_nwe_mid | no | 37 / 4.7 / $+146 / 67.6% / 9.3% / +0.127 | 12 / 3.0 / $+86 / 75.0% / 5.7% / +0.214 | $+88 |
| fast_above_nwe_mid | yes | 37 / 4.7 / $+146 / 67.6% / 9.3% / +0.127 | 12 / 3.0 / $+86 / 75.0% / 5.7% / +0.214 | $+88 |
| fast_sma_stack_with | no | 39 / 4.9 / $+125 / 66.7% / 8.3% / +0.061 | 10 / 2.5 / $+192 / 80.0% / 3.4% / +0.272 | $+193 |
| fast_sma_stack_with | yes | 38 / 4.8 / $+115 / 65.8% / 8.3% / +0.051 | 10 / 2.5 / $+192 / 80.0% / 3.4% / +0.272 | $+193 |
| fast_turn_with | no | 45 / 5.7 / $+21 / 66.7% / 13.0% / +0.071 | 15 / 3.7 / $+196 / 80.0% / 4.0% / +0.268 | $+198 |
| fast_turn_with | yes | 45 / 5.7 / $+21 / 66.7% / 13.0% / +0.071 | 15 / 3.7 / $+196 / 80.0% / 4.0% / +0.268 | $+198 |
| all_tf_stack_with | no | 9 / 1.1 / $-34 / 55.6% / 9.1% / -0.034 | 1 / 0.2 / $+64 / 100.0% / 0.9% / +1.186 | $+64 |
| all_tf_stack_with | yes | 9 / 1.1 / $-34 / 55.6% / 9.1% / -0.034 | 1 / 0.2 / $+64 / 100.0% / 0.9% / +1.186 | $+64 |
| fast_turn_and_15m_1h_with | no | 7 / 0.9 / $-57 / 57.1% / 7.2% / -0.079 | 0 / 0.0 / $+0 / - / 0.0% / - | $+0 |
| fast_turn_and_15m_1h_with | yes | 7 / 0.9 / $-57 / 57.1% / 7.2% / -0.079 | 0 / 0.0 / $+0 / - / 0.0% / - | $+0 |
| fast_ema9_21_with | no | 15 / 1.9 / $-176 / 40.0% / 17.0% / -0.240 | 4 / 1.0 / $+142 / 100.0% / 0.4% / +0.875 | $+142 |
| fast_ema9_21_with | yes | 15 / 1.9 / $-176 / 40.0% / 17.0% / -0.240 | 4 / 1.0 / $+142 / 100.0% / 0.4% / +0.875 | $+142 |
| fast_and_5m_stack_with | no | 14 / 1.8 / $-206 / 35.7% / 17.0% / -0.396 | 2 / 0.5 / $+130 / 100.0% / 0.9% / +1.091 | $+131 |
| fast_and_5m_stack_with | yes | 14 / 1.8 / $-206 / 35.7% / 17.0% / -0.396 | 2 / 0.5 / $+130 / 100.0% / 0.9% / +1.091 | $+131 |
| fast_stack_with | no | 14 / 1.8 / $-206 / 35.7% / 17.0% / -0.396 | 2 / 0.5 / $+130 / 100.0% / 0.9% / +1.091 | $+131 |
| fast_stack_with | yes | 14 / 1.8 / $-206 / 35.7% / 17.0% / -0.396 | 2 / 0.5 / $+130 / 100.0% / 0.9% / +1.091 | $+131 |

### C1b. 5-minute held-out, start-date check ($7; held-out starts Jul 9 + N days)

| gate | hour block | +0d | +7d | +14d | +21d | +28d | +35d | +42d |
|---|---|---|---|---|---|---|---|---|
| **none (default entries)** | yes | $+639 | $+907 | $+514 | $+623 | $+609 | $+622 | $+522 |
| fast_stack_against | no | $+340 | $+439 | $+170 | $+612 | $+625 | $+649 | $+655 |
| fast_stack_against | yes | $+559 | $+789 | $+408 | $+625 | $+584 | $+608 | $+614 |

### C2. 5-minute proxy standalone: top 10 by in-sample $7

| trigger | stop xATR | target R | session | in-sample $7 | held-out $7 | held-out $0 |
|---|---|---|---|---|---|---|
| stack_all_new | 1.5 | 1.5 | overlap_12_17 | 143 / 18.0 / $+401 / 44.8% / 24.7% / +0.067 | 50 / 12.5 / $-383 / 38.0% / 24.4% / -0.134 | $-352 |
| stack_all_new | 1.5 | 2.0 | overlap_12_17 | 142 / 17.9 / $+366 / 40.8% / 25.9% / +0.089 | 50 / 12.5 / $-316 / 34.0% / 22.9% / -0.169 | $-364 |
| stack_all_new | 1.0 | 2.0 | overlap_12_17 | 154 / 19.4 / $+344 / 37.0% / 26.6% / +0.070 | 57 / 14.2 / $-387 / 29.8% / 27.2% / -0.159 HALT | $-323 |
| ema9_21_cross | 1.5 | 1.5 | overlap_12_17 | 65 / 8.2 / $+137 / 44.6% / 19.1% / +0.102 | 27 / 6.7 / $+73 / 51.8% / 13.7% / +0.131 | $+83 |
| nwe_mid_cross | 1.0 | 1.0 | overlap_12_17 | 165 / 20.8 / $+129 / 52.1% / 22.3% / +0.038 | 62 / 15.5 / $-297 / 46.8% / 25.2% / -0.084 | $-281 |
| pullback_ema21 | 2.0 | 1.5 | hour_block | 340 / 42.8 / $+97 / 42.9% / 26.6% / +0.013 | 112 / 27.9 / $-391 / 38.4% / 27.0% / -0.103 HALT | $-313 |
| ema9_21_cross | 1.5 | 2.0 | overlap_12_17 | 64 / 8.0 / $+70 / 40.6% / 21.9% / +0.105 | 27 / 6.7 / $+41 / 48.1% / 16.6% / +0.140 | $+36 |
| nwe_mid_cross | 1.5 | 1.5 | overlap_12_17 | 130 / 16.4 / $+65 / 43.1% / 25.8% / +0.054 | 45 / 11.2 / $-267 / 42.2% / 19.8% / -0.100 | $-260 |
| stack_all_new | 1.0 | 1.0 | overlap_12_17 | 153 / 19.2 / $+36 / 49.7% / 23.3% / -0.009 | 57 / 14.2 / $-284 / 45.6% / 23.6% / -0.095 | $-256 |
| stack_all_new | 2.0 | 1.0 | overlap_12_17 | 128 / 16.1 / $+15 / 49.2% / 22.5% / +0.016 | 46 / 11.5 / $-366 / 41.3% / 21.5% / -0.188 | $-375 |

In-sample: 10 of 108 grid cells made money after $7.
Held-out: 12 of 108 grid cells made money after $7.

### D. NWE band multiplier sweep (15m default, full year)

| NWE mult | hour block | in-sample $7 | held-out $7 | held-out $0 |
|---|---|---|---|---|
| 2.0 | no | 353 / 44.4 / $+440 / 66.3% / 23.8% / +0.052 | 186 / 46.4 / $+136 / 63.4% / 14.5% / +0.031 | $+226 |
| 2.0 | yes | 358 / 45.0 / $+665 / 68.2% / 16.9% / +0.082 | 162 / 40.4 / $-85 / 63.6% / 17.6% / +0.027 | $+307 |
| 2.25 | no | 213 / 26.8 / $-169 / 63.4% / 22.4% / +0.005 | 123 / 30.7 / $-289 / 61.0% / 18.4% / +0.013 | $-256 |
| 2.25 | yes | 206 / 25.9 / $-77 / 63.6% / 19.8% / +0.027 | 143 / 35.7 / $+265 / 65.7% / 15.7% / +0.077 | $+144 |
| 2.5 | no | 276 / 34.7 / $+215 / 66.7% / 16.5% / +0.069 | 117 / 29.2 / $+84 / 65.0% / 18.1% / +0.065 | $+119 |
| 2.5 | yes | 288 / 36.2 / $+1,439 / 69.1% / 10.7% / +0.106 | 128 / 31.9 / $+639 / 68.0% / 17.5% / +0.098 | $+659 |
| 2.75 | no | 139 / 17.5 / $-314 / 60.4% / 24.1% / -0.028 | 98 / 24.4 / $-113 / 63.3% / 16.7% / +0.041 | $-67 |
| 2.75 | yes | 180 / 22.6 / $+325 / 66.7% / 14.7% / +0.093 | 101 / 25.2 / $+431 / 67.3% / 16.8% / +0.095 | $+451 |
| 3.0 | no | 179 / 22.5 / $+97 / 63.7% / 19.3% / +0.038 | 79 / 19.7 / $-149 / 62.0% / 14.8% / +0.000 | $-123 |
| 3.0 | yes | 174 / 21.9 / $+295 / 66.7% / 15.3% / +0.083 | 76 / 19.0 / $+129 / 65.8% / 14.8% / +0.049 | $+144 |
| 3.5 | no | 155 / 19.5 / $+256 / 65.8% / 11.9% / +0.070 | 39 / 9.7 / $-310 / 53.8% / 17.4% / -0.240 | $-305 |
| 3.5 | yes | 147 / 18.5 / $+617 / 67.3% / 11.3% / +0.100 | 45 / 11.2 / $-298 / 55.6% / 16.4% / -0.211 | $-284 |


## What this says (plain words)

- **The larger 1-minute held-out window (76 days) confirms the first run: no 1-minute MA-confluence variant
  beats the hour-block default out of sample.**
- Hour-block default on the 1-minute days: in-sample +$759 (32.0 trades/mo, 69.3% WR, 12.4% DD,
  +0.109 R); held-out **+$273** after $7 (120 trades, 34.3/mo, 67.5% WR, 18.0% DD, +0.087 R). The old
  rule (no hour block) made -$13 held-out on the same days.
- Literal "confluence" (only trade when the 1-minute stack points the same way as the trade) cuts trading
  to about 2-3 trades a month and lost $182 in-sample. The bot buys at the lower band, when short-term
  averages still point down, so this filter removes almost all of its trades.
- The best in-sample filter, `fast_stack_against` with the hour block (+$938 in-sample), made **-$281**
  held-out vs +$273 for the default, and did worse than the default at all 7 held-out start dates (B2).
  On the full-year 5-minute proxy it trailed the default at 5 of 7 start dates (C1b).
- **Standalone 1-minute entries:** 0 of 108 grid cells made money over the whole held-out window after $7.
  The in-sample pick (`pullback_ema21`, 2x ATR stop, 2R target, hour block) lost $527 and hit the 27% halt.
  On the 25 new days alone (Sep 7 - Nov 6), 34 of 108 cells were positive, but the in-sample pick still
  lost $256. Some other cells were positive there (best of the top 10: +$440 on 37 trades), but those were
  not chosen in-sample and every one of them lost money over the full held-out window ($267 to $542).
- Not every window is positive for the default either: on the 25 new days alone the hour-block default lost
  $125 (29 trades), and the old rule lost $78. The 25-day sample is small.
- **NWE band multiplier (5-minute proxy, unchanged): keep 2.5.** 2.5 with the hour block was best both
  in-sample (+$1,439) and held-out (+$639 after $7).

## Recommendation

No default change, so there is no separate default-change PR: nothing beat the default out of sample after
$7/lot on the larger window, let alone at several start dates. Keep the current default (15m entries,
hour block from PR #18, NWE mult 2.5). Do not add a 1-minute MA-confluence filter or 1-minute standalone
entries.

## Reproduce

```bash
# uses data/dukascopy/xauusd_m1_bidask.npz; set ASHTAR_M1_DIR=<folder of day files> to use a day-file cache
.venv/bin/python reports/m1_confluence/run_m1.py --workers 4   # ~2 minutes, writes m1_confluence.json
.venv/bin/python reports/m1_confluence/make_report.py          # prints the tables above
```

Files: `m1data.py` (load + coverage), `confluence.py` (features, triggers, gates), `sim.py` (standalone
simulator, tested in `tests/test_m1_confluence_sim.py`), `run_m1.py`, `make_report.py`, `m1_confluence.json` (this run), `m1_confluence_partial.json` (first run).
