# ICT scalper: small targets, even smaller stops (Task R14) — research only, no orders

**Question:** take the ICT setups (higher-timeframe bias, killzone, liquidity sweep, market
structure shift with displacement and a fair value gap) and manage them as scalps: a tight
stop, a small quick target, break-even early, get out fast. Does that make money on gold?

**Answer: no.** 9,216 settings were tried. Of the 162 that averaged at least 3 trades a month,
**none made money in the tune months**, and none passed held-out / walk-forward. The default
bot stays the default.

Backtests on Dukascopy XAUUSD 5m bid/ask (Nov 9 2025 – Nov 8 2026), $2,000 start, 3.5% risk,
$7/lot round trip, buys at the ask and sells at the bid. Not a promise of future results.

## What was varied

- **Stop:** tight (0.05 ATR past the far edge of the FVG) or normal (0.25 ATR past it).
- **Target:** 1R, 1.5R or 2R.
- **Break-even:** move the stop to entry after 0.5R or 1R, or never.
- **Time exit:** after 30 minutes, 1 hour or 4 hours, or none.
- **Setup:** bias, killzone and liquidity choices as in `reports/ict_study`.

## Why it loses

- **Costs eat tight stops.** The median gold spread in this data is about $0.75 an ounce,
  plus $0.07 commission. With the median scalp stop of about $6.40, every trade starts about
  14% of its risk in the hole. With the tighter stop it's worse, and tight stops also get
  tagged by normal wiggle before price moves.
- **The knobs that "cut it shorter" made it worse on average** (median tune result across
  ranked settings):
  - tight stop −$484 vs normal −$392;
  - never moving to break-even −$488 vs 0.5R −$356.
  The 1R target lost least, but every version still lost.
- **ICT entries alone have no edge here.** The same finding as Task R11: there is no edge to
  start with, and scalping can't create one. It only adds costs.

## What does fit "cut losses short"

- **The default bot** wins about 70% of trades with a fixed 2 × ATR stop.
- **The 1h/15m structure bot** (Task R12) is the opposite style: it cuts losers at 1 ATR and
  lets winners run.

Running those two together was the best risk result so far (`reports/hft_structure/README.md`).

```bash
PYTHONPATH=src python reports/ict_scalp/run_scalp.py   # ~9 minutes, writes scalp.json
```
