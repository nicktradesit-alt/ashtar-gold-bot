# Take profit and losing months (Task R18) — research only, no orders

**Owner's goal:** change the take profit to what makes sense, and have no losing months.

**Short answer:**
- No take-profit setting removes losing months. The best had 1 losing month out of 11.
- A **smaller** take profit reliably gives steadier months, at the cost of some total profit.
- One setting (break-even at 70% of the way to the target) passed the four-test rule, but
  only that exact value works; its neighbours do much worse, so it looks like luck. **The
  default stays unchanged.**

Backtests on Dukascopy XAUUSD (Nov 9 2025 – Nov 8 2026), default bot entries and stop, $2,000
start, 3.5% risk, $7/lot, bid/ask fills. Losing months are counted over the 11 whole months
Dec 2025 – Oct 2026, by entry month. Not a promise of future results.

## What was tried (`run_tp.py`, 72 settings)

- **Target size:** × 0.5, 0.75, 1, 1.25, 1.5 or 2 of the tested target.
- **Break-even:** move the stop to entry at 50% or 70% of the way to the target, or never.
- **Partial take profit:** close half at 50% of the way and move the rest to break-even.
- **Trailing stop:** 1.5 ATR behind price, after 60% of the way.

## Results

**Target size alone:**

| Target | Losing months (of 11) | Full year | Worst drop | Tune | Held-out |
|---|---|---|---|---|---|
| × 0.5 | 1 | +$1,442 | 14.8% | +$828 | +$483 |
| × 0.75 | 1 | +$2,852 | 19.8% | +$1,635 | +$622 |
| **× 1 (default)** | **3** | **+$2,953** | **18.8%** | **+$1,439** | **+$639** |
| × 1.25 | 4 | +$777 | 15.8% | −$5 | +$740 |

- Smaller targets mean more winners and steadier months, but less profit; bigger targets mean
  fewer, bigger wins and more losing months.
- × 0.75 kept nearly all the profit with 1 losing month instead of 3, but did slightly worse
  held-out (+$622 vs +$639) and in fold 4, so it doesn't pass the rule. It's available as
  the profit target size setting (0.75), with the untested-setting warning.

**Break-even at 70% (target × 1):**
- It passed: tune +$1,702, held-out +$753, 3 of 4 folds better, 1 losing month, full year
  +$3,385.
- But break-even at 50% made only +$468 for the year, and break-even at 70% with targets ×
  0.75 or × 1.25 made +$1,439 and +$1,181. A real edge wouldn't vanish with small changes, so
  this isn't adopted. It also needs stop-moving support in the live bot, which isn't built.

**Running the structure bot alongside** (R12) more than doubles profit with about the same
worst drop, but had 4 losing months, not fewer.

## Why "no losing months" can't be promised

The bot wins roughly 70% of trades. Losses come in clusters (for example, a fast trending week
against the band entries), and a cluster can make any month negative. Fewer losing months come
from smaller risk and smaller targets, which also means smaller profits. No setting tested
removed losing months entirely, and a backtest with zero losing months on one year of data
would mostly mean it was fitted to that year.

```bash
PYTHONPATH=src python reports/take_profit/run_tp.py   # ~10 minutes, writes tp.json
```
