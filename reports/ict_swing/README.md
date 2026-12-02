# ICT swing trades: wide stops, percentage targets, multi-day holds (Task R15) — research only

**Question:** take the ICT setups but don't scalp. Use a wide stop (at least 0.25% / 0.5% /
0.75% of price), a real profit target (0.5% / 1% / 1.5% / 2% of price), no break-even and no
same-day exit, and hold for up to 1, 3 or 5 days. Does that make money on gold?

**Answer: it looked great in the months it was tuned on and lost in the months it wasn't.**
6,912 settings; 3,477 averaged at least 2 trades a month and 1,352 of those made money in
tune. The best tune median was **+$2,002**, above the default's +$1,440, which no earlier ICT
version managed. But all of the top 10 **lost money in the held-out months** (−$134 to −$538,
0 of 7 start dates beating the default), and none passed. The default bot stays the default.

Backtests on Dukascopy XAUUSD 5m bid/ask (Nov 9 2025 – Nov 8 2026), $2,000 start, 3.5% risk,
$7/lot round trip, bid/ask fills, 27% drawdown stop. Not a promise of future results.

## Best tune setting and what happened next

- **Setting:** 1h order-flow bias, NY killzone, any liquidity sweep, entry at the FVG midpoint,
  stop at least 0.25% away (median about $12/oz), 2% target, hold up to 3 days.
- **Tune median:** +$2,002.
- **Walk-forward folds:** +$1,368, +$507, −$177, −$240.
- **Held-out Jul 9 – Nov 8:** −$385, from 7 trades, none of which reached the 2% target.
- **Full year:** +$1,830 at ~3 trades a month, with a 21.5% worst drop. Nearly all of the
  profit came before July.

## Why

- **Big targets need big trends.** A 2% target only gets hit when gold trends hard. Gold
  trended strongly in the first half of this data, so the 2% targets were hit; in the
  held-out months, they mostly weren't.
- **The knobs that won in tune are exactly the "catch the trend" ones** (median tune result
  across ranked settings):
  - 2% target +$88 vs 1% −$170;
  - OTE entry +$63 vs FVG midpoint −$128.
  They describe the first half of the year, not a lasting edge.
- **Too few trades to judge.** About 3 trades a month means a handful of trades decide each
  period. Two or three more years of history are needed before a swing ICT bot could be
  trusted.

```bash
PYTHONPATH=src python reports/ict_swing/run_swing.py   # ~7 minutes, writes swing.json
```
