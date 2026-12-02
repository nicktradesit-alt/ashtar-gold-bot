# ICT study (Task R11) — research only, no orders

**Question:** does an ICT-style bot (Inner Circle Trader concepts) on gold beat the current
default bot? Does using ICT ideas as confluence on the default bot help it?

**Answer: no on both counts, on the year of data we have.** The default bot stays the default.

All numbers are backtests on Dukascopy XAUUSD 5-minute bid/ask data (Nov 9 2025 – Nov 8 2026).
They assume $2,000 start, $7/lot round trip, 100 oz/lot, 0.01 lot steps, 1:100 margin, the same
3.5% risk and 27% drawdown stop as the default. They are not a promise of future results.

## The ICT model that was built (`ict.py`)

Every step uses only candles that had closed at that moment.

1. **Higher-timeframe bias / draw on liquidity:** one of: none; yesterday closed beyond the day
   before's range (`pd_close`); yesterday closed in the top/bottom half of its range (`pd_mid`);
   4h order flow (`h4_flow`); 1h order flow (`h1_flow`); Nick Trades HyperTrend 1h+4h (`ht`).
2. **Killzones (New York time, DST handled):** London 02–05, New York 07–10, both, or the three
   Silver Bullet hours (03–04, 10–11, 14–15).
3. **Liquidity sweep:** first run that day through the Asian range (20:00–00:00 NY), the
   previous day's high/low, or the latest 5m swing; optionally the sweep must close back inside.
4. **Market structure shift with displacement:** within an hour of the sweep, a 5m close back
   through the swing that started the sweep leg, leaving a fair value gap whose middle candle
   is at least 0.8 or 1.2 × ATR.
5. **Entry:** limit at the FVG edge, the FVG midpoint (consequent encroachment) or the 70.5%
   OTE of the leg, live for one hour; optional premium/discount check.
6. **Stop** beyond the sweep (or the FVG); **target** 2R, 3R, or the opposite draw on liquidity
   (previous day high/low). Flat by 16:00 NY. One trade per killzone per day.

11,520 combinations were tried (`run_ict.py`), using the same protocol as R8–R10: rank on the
tune window (median of 7 start dates), then run the top 10 on held-out months and 4
walk-forward test folds. To pass, a setting must beat the default on all four tests.

## Results

Default bot for comparison: tune median **+$1,440**, held-out **+$639**, folds +$533 / +$478 /
+$421 / +$183, full year +$2,953.

- **Ranked on everything:** the tune top 10 were all lucky settings with 1–3 held-out trades.
  All failed. (Kept in `ict.json` as `unfiltered_top10_tune_only`.)
- **Ranked only among settings with ≥3 trades a month (170 settings):** 26 made money in
  tune. The best tune median was +$580, well below the default's +$1,440. None passed: every
  one lost to the default on all 7 held-out starts.
- **Most consistent ICT setting:** 4h order flow bias, NY killzone, sweep of the latest 5m
  swing, FVG-edge entry, sweep stop, 2R target. It was positive in held-out (+$261) and in all 4
  folds (+$213 / +$149 / +$68 / +$192), at about 2.7 trades a month with profit factor 1.3 for
  the full year. That's smaller than the default in every window, and too few trades to trust.
  It's a candidate to watch in shadow mode, not a replacement.
- **ICT as confluence on the default bot** (skip or half-size trades against the ICT bias, or
  trade only in killzones): none passed. Two findings:
  - Killzones-only cut held-out profit from +$639 to +$376.
  - The previous-day-close bias changed nothing in held-out because the default bot already
    almost never trades against it. Its 1h+4h HyperTrend filter already does that job.

## Why it didn't win (plain language)

- ICT waits for a very specific sequence, so on gold it gives about 2–4 trades a month. One year
  holds only 30–45 of them, so a few lucky trades decide which setting looks best. That is
  exactly what the first ranking showed.
- The current bot already does the main ICT ideas in its own way. It buys stretched dips and
  sells stretched rallies (liquidity runs into the band) and only follows the higher-timeframe
  trend (bias). Adding ICT rules on top mostly removes good trades.

## What would give ICT a fair second chance

More history (2–3 more years of 5m/1m gold) so each setting has hundreds of trades, then rerun
`run_ict.py` unchanged and test the year before as a fully unseen period.

```bash
PYTHONPATH=src python reports/ict_study/run_ict.py   # ~5 minutes on 2 cores, writes ict.json
```
