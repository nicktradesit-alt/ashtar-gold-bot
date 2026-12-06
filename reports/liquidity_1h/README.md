# 1-hour liquidity reversal bot (Task R17) — research only, no orders

**Owner's idea:** look at where the 1-hour chart reversed (1h swing highs and lows). Treat those
turning points as liquidity. When price runs through one and turns back, take the reversal and
aim for a bigger take profit. More trades.

**Answer: it does make many more trades, but it lost money in the months it wasn't tuned on.**
The default bot stays the default.

Backtests on Dukascopy XAUUSD 15m bid/ask (Nov 9 2025 – Nov 8 2026), $2,000 start, 1% risk per
trade (also run at 3.5%), $7/lot, bid/ask fills, entries on the next 15m open. Not a promise of
future results.

## What was tested (`liq.py`, 720 settings)

- **Swing size:** 1h swings 2 or 3 bars each side.
- **Liquidity age:** untouched for up to 3, 5 or 10 days.
- **Sweep:** price trades through an untouched 1h swing.
- **Confirmation within 1 or 2 hours:**
  - a 15m close back on the right side of the swept level, or
  - a 15m structure break.
- **Stop:** beyond the sweep extreme, plus 0.2 or 0.5 ATR.
- **Take profit:**
  - 2R, 3R or 4R;
  - the opposite 1h liquidity (at least 1.5R);
  - or trail: hold until the 1h structure breaks against the trade.
- **Bias filter:** none, 4h order flow, or 1h+4h HyperTrend.

## Results

| | |
|---|---|
| Settings averaging 6+ trades a month in tune | 341 (most 10–30 trades a month) |
| Made money in tune | 195 |
| **Made money in the held-out months** | **17 of 341** |
| Median held-out result (1% risk) | **−$362** |
| Best tune setting (4h flow, trail exit): tune / held-out | +$1,494 / −$449, worst drop 27.7% |
| Passed the four-test rule | 0 |

Median held-out result by take-profit type:

| 2R | 3R | 4R | Opposite liquidity | Trail |
|---|---|---|---|---|
| −$167 | −$353 | −$387 | −$454 | −$403 |

**Bigger targets did worse** in the unseen months, not better.

## Do 1h reversals happen at liquidity?

Yes: 81% of 1h swing points (1,157 of 1,423) came after price had taken out an older 1h swing
in the same direction within 5 days. But most sweeps don't reverse; price usually keeps going.
Knowing afterwards that a turn came from a sweep doesn't tell you which sweep will turn in real
time.

## Conclusion

Same finding as the ICT studies (R11, R14–R16): on gold, fading 1h liquidity sweeps had no lasting
edge in this year of data, and the settings that looked best in the first months lost afterwards.

```bash
PYTHONPATH=src python reports/liquidity_1h/run_liq.py   # ~2 minutes, writes liq.json
```
