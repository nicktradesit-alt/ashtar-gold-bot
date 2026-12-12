# Five new strategies vs the default bot (Task R19, research only)

Same protocol as R8-R18: Dukascopy 15m bid/ask gold, Nov 9 2025 - Nov 8 2026, $2,000 start,
$7/lot round trip, **3.5% risk per trade for every strategy and the default** (risk is never cut in
drawdown). Tune = median of 7 starts Nov 2025 - Jul 2026; held-out = Jul 9 - Nov 8 2026 (7 starts);
4 walk-forward folds. Pass = beat the default on tune, held-out, >=5/7 held-out starts and >=3/4 folds.

Default bot: tune median +$1,440, held-out +$639, folds +$533 / +$478 / +$421 / +$183.

| # | Strategy | Settings tried | Best tune median | Held-out (best tune setting) | Folds beaten | Pass |
|---|----------|---------------:|-----------------:|------------------------------:|-------------:|------|
| 1 | Multi-touch level bounce, 15m (owner's idea: levels price keeps bouncing off; wait for a sweep + reclaim or structure shift, then trade the bounce) | 144 | +$489 | -$575 | 0/4 | no |
| 2 | Asian range London breakout | 64 | +$559 | +$176 | 0/4 | no |
| 3 | Keltner squeeze release 1h (S1) | 27 | - | - | - | no: under 2 trades a month in every setting |
| 4 | RSI(2) pullback in 1h trend | 36 | +$927 | -$506 | 0/4 | no |
| 5 | Intraday momentum (NY morning) | 54 | +$236 | -$122 | 0/4 | no |

Best held-out of all: London breakout with HyperTrend bias, 3R target (+$527 held-out, PF 1.62 full
year, 4 trades a month), still below the default on held-out and 1/4 folds.

**Result: none of the five beats the default. The default stays.** The level-bounce idea looked good
in the first eight months (+$489) and then lost in the held-out four (-$575): the same pattern as the
ICT and 1h liquidity studies. On one year of data, settings that look best in the past do not hold.

Files: `five.py` (rules), `run_five.py` (runner), `five.json` (every number, incl. top 3 per strategy
and month-by-month P&L). Run: `PYTHONPATH=src python3 reports/five_strategies/run_five.py`.
