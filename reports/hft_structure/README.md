# 1h/15m structure "high-frequency" bot (Task R12) — research only, no orders

**Question:** can a bot that takes many trades, using 1-hour structure for direction and
15-minute structure for entries, make money on gold? Can it improve the default bot?

All numbers are backtests on Dukascopy XAUUSD 5-minute bid/ask data (Nov 9 2025 – Nov 8 2026).
They assume a $2,000 start, $7/lot round trip, buys at the ask and sells at the bid, 0.01 lot
steps, 1:100 margin and a stop after a 27% drop from peak. They are not a promise of future results.

## The bot (`hft.py`)

- **1h direction:** 1h order flow, HyperTrend 1h, both agreeing, or none.
- **15m trigger in that direction:** break of the last 15m swing (bos), a new higher low /
  lower high (hl), a 15m order-flow flip, or any of them.
- **Stop:** beyond the 15m swing, or 1.0 / 1.5 × 15m ATR.
- **Exit:** 1R / 1.5R / 2R, or ride the trend until 15m flow or the 1h direction turns
  (`flip`), or flip-or-2R. Max 24 hours.
- **Execution:** at the next 5m bar after a closed 15m bar. One position at a time.

480 settings tried (`run_hft.py`); 418 averaged at least 15 trades a month in tune.

## Results

- **Risk per trade matters.** At the default's 3.5% risk, almost every busy setting hit the
  27% drawdown stop. These bots win only about 20–30% of trades and have long losing streaks,
  so they were tested at 1% risk.
- **On its own, nothing beats the default** on the strict four-test rule. The default makes
  held-out +$639; the best structure bots make +$430 to +$515 there (at 1% risk).
- **Best family:** 1h order flow and HyperTrend agree, 15m break of structure, 1.0 × ATR stop,
  hold until structure turns. It has about 34 trades a month, a 22% win rate and winners much
  bigger than losers. It made money in held-out (+$475) and in all 4 test folds (at 1%). Close
  neighbours (with the hour block, or "any" trigger) were also positive held-out, so it isn't a
  single lucky setting.

## The useful finding: run it next to the default (`combine.py`)

The two bots' daily results are almost uncorrelated (about 0.0 held-out, 0.03 full year). One
buys dips into the band; the other rides breakouts. Each was run on its own $2,000 and the
results were added together, compared with the default alone on $4,000:

| Window | Default ×2 ($4k) | Default + structure bot ($4k) |
|---|---|---|
| Full year | +$5,907, worst drop $2,059 | +$5,631, worst drop $1,107 |
| Held-out Jul–Nov | +$1,279, worst drop $1,004 | +$1,114, worst drop $548 |

About the same profit with roughly **half the worst drawdown**, and about twice the number of
trades. Caveats:
- The structure bot's setting was picked on the tune window. Only held-out and folds 3–4 are
  truly unseen.
- This is two separate $2,000 accounts. The live app would need both bots sharing one account,
  which is not built yet.
- One year of data only.

## Next

Run the structure bot in shadow mode next to the default on the demo, and rerun on more years
of history when Grok adds them.

```bash
PYTHONPATH=src python reports/hft_structure/run_hft.py   # writes hft.json (~3 min)
PYTHONPATH=src python reports/hft_structure/combine.py   # writes combine.json
```
