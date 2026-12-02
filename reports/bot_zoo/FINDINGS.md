# What makes ASHTAR win and lose, and the improved bot (Task Z2)

> **Correction (Task R9, Dec 1 2026):** since Grok made the hour block part of the engine default
> (no new entries in UTC hours 0, 2, 8, 20), the default makes **+$2,953** on the full year and `ashtar_v2`
> makes **+$1,938**; held-out (Jul 9 - Nov 8) the default makes +$639 and `ashtar_v2` +$243. Under the stricter
> protocol in `reports/ribbon_study` neither of `ashtar_v2`'s changes passes. **The current engine default is
> the best bot.** Sections 1-3 below still hold; section 4 compared against the default before the hour block.

Backtest only: gold (XAUUSD) M5 bid/ask from Dukascopy, 2025-11-09 to 2026-11-08, $2,000 start,
$7 per lot round-trip cost, the engine's 3.5% risk and 27% drawdown halt. Not a broker account and not a
forecast. Every number here is reproducible with `scripts/run_bot_zoo.py --commission 3.5` and
`scripts/robustness_check.py`.

## 1. The README rule's profits came from peeking at the future

The original locked rule skipped any trade whose entry bar later touched the stop (`entry_bar_breach="skip"`).
A live bot can't know that when it enters, so those backtests threw away losers they would really have taken.
Counted honestly (`stop_out`), the README rule makes **-$197** (1h filter) and **+$141** (1h+4h), against
+$937 and +$570 with the peek. Those two bots stay in the zoo for comparison but can never rank as eligible.
`ashtar shadow` still runs the README rule, so it should be switched to the winning rule before any demo trades.

## 2. Why the current bot loses trades and misses winners

From the missed-setup analysis of `default_1h4h` (each missed setup played on its own, so this overstates
what's gettable):

| What happened | Count | If taken |
|---|---|---|
| Price came close to the band but didn't touch it (filters passed) | 184 | +$1,636 |
| A good setup arrived while a trade was already open | 307 | +$1,018 |
| The EMA trend filter blocked it | 1,509 | **-$2,260** |
| Account too small for the minimum lot | 240 | n/a |

The EMA filter is doing its job: it blocks far more losers than winners. The money left on the table is near
misses, which is what a slightly wider near-touch catches. Simply allowing two open positions lost money.

## 3. What didn't help

HyperTrend-flip entries (all versions lose), 5-minute entries, a 0.3 x ATR near-touch, narrower bands
(mult 2.0), no counter-trend trades, breakeven stops, taking half profit early, and two positions all did worse
than the current bot after costs.

## 4. The improved bot: `ashtar_v2`

Same engine and EMA filter as the current default, with two changes found by the refinement loop (chosen on
the first half of the year, confirmed on the second):

- trend filter on the **1-hour HyperTrend only** (instead of 1h + 4h), and
- a **0.2 x ATR near-touch** (instead of 0.15), so price coming within 0.2 ATR of the band fills.

| Bot | Trades | Net | Max drawdown | First half | Second half | Months profitable |
|---|---|---|---|---|---|---|
| Current (`default_1h4h`) | 404 | +$528 | 16.9% | +$155 | +$374 | 62% |
| **`ashtar_v2`** | **481** | **+$2,315** | **17.2%** | **+$551** | **+$1,764** | **77%** |
| `ashtar_v2_safer` (2.5% risk) | 460 | +$1,642 | 15.4% | +$570 | +$1,072 | 69% |
| `ashtar_v2_target` (1h, targets x1.2) | 442 | +$1,919 | 17.3% | +$413 | +$1,506 | 69% |

Stress tests for `ashtar_v2`:

- **Seven start dates**, a month apart: profitable from all 7 (median +$1,429). The current bot: 7 of 7, median +$601.
- **Higher costs**: +$2,234 at $10/lot and +$1,624 at $14/lot. The current bot drops to +$50 and -$202.
- **Neighbours** (one setting nudged): all 4 profitable, but the result is sensitive. Near-touch 0.15 gives
  +$712 and 0.25 gives +$1,006, so the +$2,315 sits on a peak. Expect live results well below the headline.

## 5. Honest caveats

- One year of data. Dozens of variants were tried, so some of the improvement is luck. The second-half check,
  start dates, costs and neighbours reduce that risk but can't remove it.
- Combining the winning changes didn't stack (near-touch 0.2 + 1h + targets x1.2 made only +$755), another sign
  the results are noisy.
- The 1-minute Nick Trades scalpers weren't tested: there's no 1-minute gold file in the repo yet.

## Next steps

1. Point `ashtar shadow` at `ashtar_v2`'s rule (it currently runs the README rule, which loses money counted honestly).
2. Shadow-run `ashtar_v2` on the GatesFX demo for a few weeks and compare with this backtest.
3. Test on an earlier year (`scripts/download_dukascopy_m5_prior_year.py`) as a true out-of-sample check.


## ICT bot (Task R11, Dec 2 2026)

A separate ICT-model bot was added as research (`reports/ict_study/`). It did not beat the default bot on held-out months or walk-forward folds; see that README.
