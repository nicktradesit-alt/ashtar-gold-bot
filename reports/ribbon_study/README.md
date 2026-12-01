# The owner's EMA ribbon (25/50/75/100/150/200) on the gold bot (research, Task R9)

Backtest only. No orders were sent and no broker was contacted (`orders_sent: false`). No engine default is
changed. Same engine, data, costs, windows and pass rule as the EMA grid study (`reports/ema_grid`, Task R8), so
the numbers line up with it. Reproduce with `PYTHONPATH=src python3 reports/ribbon_study/run_ribbon.py`
(about 10 minutes); raw results are in `ribbon.json`.

## Short answer

- **The ribbon doesn't make the bot better.** 66 ribbon rules were tested (11 rule types x 15m/1h/4h, each as
  "skip the trade" and "half size"). Only 2 beat the current bot in the tune window, and **none passed**:
  each did worse than the current bot on the held-out months and lost at most start dates.
- **Correction to `ashtar_v2` (Task Z2).** With Grok's hour block now in the default (no new entries in UTC
  hours 0, 2, 8 and 20), `ashtar_v2`'s changes no longer help. On the full year it makes **+$1,938** against
  **+$2,953** for the current default, and only +$243 against +$639 held-out. `near_touch_atr 0.2` alone looks
  better in tune but worse held-out (+$523). **The current engine default is the best bot.**

## Baseline (current engine default)

15m NWE entries, mult 2.5, near-touch 0.15 x ATR, E4 (EMA 25/50 on 1h), counter-trend half size, 3.5% risk,
1h+4h bias, news skip, hour block 0/2/8/20. $2,000 start, $7/lot round trip.

| Window | Net | Max DD | Trades/month |
|---|---|---|---|
| Tune, Nov 9 2025 - Jul 9 2026 (median of 7 starts) | +$1,440 | | 37 |
| Held-out, Jul 9 - Nov 8 2026 | +$639 | 17.5% | 31.9 |
| Full year | +$2,953 | 18.8% | 35 (419 trades) |

## Ribbon rules

Features for an entry bar opening at T use only bars closed by T. "With" means pointing the way of the trade.

| Rule | Meaning |
|---|---|
| stack_with | 25 > 50 > 75 > 100 > 150 > 200 for a buy (reversed for a sell) |
| not_stack_against | skip only when the ribbon is fully stacked against the trade |
| mostly_ordered_with | at least 4 of the 5 neighbouring pairs in the trade's order |
| price_side_200 / _against | price on the trade's side (or the other side) of the EMA 200 |
| not_beyond_ribbon_against | skip when price is beyond the whole ribbon on the wrong side |
| inside_ribbon / outside_ribbon | price between the fastest and slowest EMA, or outside it |
| slope200_with | EMA 200 rising for a buy, falling for a sell |
| not_compressed / not_wide | ribbon width (in ATR) not in its bottom 30% / top 30% over 10 days |

## Results

Tune median of the baseline: +$1,440. Only rules that beat it went on to the held-out checks.

| Rule | Tune median | Held-out | Held-out starts beaten | Walk-forward folds beaten | Full year | Passes |
|---|---|---|---|---|---|---|
| 1h mostly_ordered_with, half size | +$1,526 | +$589 | 0 / 7 | 1 / 4 | +$2,885 | no |
| 1h not_wide, skip | +$1,446 | +$394 | 0 / 7 | 1 / 4 | +$2,403 | no |
| near_touch 0.2 (ashtar_v2 setting) | +$1,598 | +$523 | 0 / 7 | 2 / 4 | +$3,230 | no |
| ashtar_v2 (1h filter + near 0.2) | +$1,952 | +$243 | 4 / 7 | 3 / 4 | +$1,938 | no |
| 1h filter only (ashtar_v2 setting) | +$941 | | | | | no (lost in tune) |

Every other ribbon rule made less than the baseline in tune, most of them much less: requiring the ribbon to be
stacked with the trade cut tune profit to +$315 (15m) / +$794 (1h) / +$583 (4h), because the bot buys stretched
dips at the lower band, which usually sit under the short EMAs. Full per-rule numbers are in `ribbon.json`.

Correction (Dec 1): the first run compared the ribbon-width percentile (0-100) with 0-1 thresholds, so the
`not_compressed` / `not_wide` rules were mis-specified and a "15m not_compressed, half size" row (+$3,582 full
year, 1 of 7 held-out starts) was reported. Rerun with the scale fixed, none of the 12 width rules passes; the
corrected rows are in `ribbon.json` (`rerun_after_scale_fix`).

## Other indicators

Already covered by Task R5 (`reports/indicator_research`) with the same protocol: RSI, MACD, ADX, Stochastic,
CCI, Supertrend, Ichimoku, Keltner, session VWAP/TWAP and daily pivots. None held out except the hour block
(now the default) and a swing-based stop. EMA pullback entries and 1-minute MA confluence (R7, R8) also failed
held-out.
