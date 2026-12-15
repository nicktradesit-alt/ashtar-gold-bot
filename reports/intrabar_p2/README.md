# Task P2 (hypothesis H0): M1 intrabar resolution and limit-fill haircut

Backtest research only. Nothing here arms the bot, changes `BROKER_TRANSMISSION_ENABLED` or contacts a broker.
Every number is a **backtest**, not a forecast or a performance claim.

Run on 2026-12-14 (America/New_York) at origin/main `4db8bd2`.

## Assumptions

- Real Dukascopy XAUUSD M5 bid/ask (`data/dukascopy/xauusd_m5_bidask.npz`) aggregated to 15m. Entries from
  Nov 9 2025, data to Nov 8 2026 (UTC).
- Reference = the engine default on main: 15m, NWE mult 2.5, near-touch 0.15 x ATR, E4 on 1h EMAs, counter-trend
  half size, 3.5% risk, 27% trailing halt, half-risk on, bias 1h+4h, release skip -0/+15 min, **entry hours 00,
  02, 08, 20 UTC blocked (R6)**. `entry_bar_breach="stop_out"`.
- $2,000 start (headline), plus $20,000 to see past the 0.01 minimum lot. **$7 per lot round-turn commission is an
  assumption.** 100 oz/lot, 0.01 minimum lot, 1:100 leverage (assumed, `dukascopy_assumption()`).
- R per trade = net P&L / (stop distance x lots x 100): after spread and the $7 commission.
- 1-minute data: real Dukascopy XAUUSD 1-minute bid/ask. Headline file: `data/dukascopy/m1_p2/xauusd_m1_bidask.npz`
  (local, git-ignored; SHA-256 `7b0ce5d5…e2e7ff`; 357 calendar days, 514,080 minutes). It was assembled by
  `scripts/download_dukascopy_m1.py` from the day-side cache of an earlier attempt plus 13 day-sides fetched in
  this run at one request per 2 s. It is a strict superset of the committed Task D2 file (all 393,120 committed
  minutes are identical). 8 day-sides still failed (HTTP 503 / SSL EOF); weekdays without minutes: 2026-06-17,
  2026-08-11, 2026-08-20, 2026-09-14, 2026-10-15. Nothing was filled. 97.8% of the 15m bars in the window have
  minutes that reproduce the bar exactly; the rest keep the 15m rule and are counted.
- Cross-check on the committed D2 file (`results_committed_m1.json`, 74.4% of bars covered): same verdict.
- Tick = the data's own price grid, read by `infer_tick_size`: **0.001** (Dukascopy price scale 1000).

## Grid (declared before running; variants tried: 6 + 2 sensitivity = 8)

`intrabar` in (off, m1) x `fill_haircut_ticks` in (0, 1, 2). After the main grid showed that one data tick is
$0.001, a 10-tick ($0.01) haircut was added as a labelled sensitivity for both settings; it is not used for the
verdict.

## Results ($2,000 start, $7/lot, Nov 9 2025 - Nov 8 2026)

| Setting | Trades (per month) | Avg R after cost | Total R | Net after $7/lot | Max DD | Entry-bar stops (R) | Entry-bar targets | Profitable months (11) | Median month |
|---|---|---|---|---|---|---|---|---|---|
| off, 0 ticks (reference) | 419 (35.0) | 0.104 | 43.5 | +$2,953.48 | 18.77% | 33 (-33.0) | 0 | 8 | +$166.10 |
| off, 1 tick | 419 (35.0) | 0.104 | 43.5 | +$2,953.48 | 18.77% | 33 | 0 | 8 | +$166.10 |
| off, 2 ticks | 420 (35.1) | 0.106 | 44.5 | +$3,104.41 | 18.82% | 33 | 0 | 8 | +$166.10 |
| m1, 0 ticks | 296 (24.8) | 0.074 | 21.8 | +$433.21 | 17.06% | 25 (-25.0) | 46 | 5 | -$5.00 |
| **m1, 1 tick** | 296 (24.8) | **0.074** | 21.8 | +$433.21 | 17.06% | **25** | 46 | 5 | -$5.00 |
| m1, 2 ticks | 316 (26.4) | 0.070 | 22.0 | +$574.28 | 17.43% | 26 | 53 | 5 | -$8.00 |
| off, 10 ticks (sensitivity) | 420 (35.1) | 0.106 | 44.5 | +$3,091.51 | 18.86% | 33 | 0 | 8 | +$166.10 |
| m1, 10 ticks (sensitivity) | 316 (26.4) | 0.069 | 21.9 | +$574.28 | 17.43% | 26 | 53 | 5 | -$8.00 |

No run halted. Minimum-lot skips: 89 (reference) vs 379 (m1, 1 tick): the m1 run's equity stays lower early, so
more setups fall below the 0.01 lot. At $2,000 the dollar result is path-dependent, so read R first.

$20,000 start (no minimum-lot skips): reference 443 trades, avg R 0.095, DD 19.92%, 35 entry-bar stops, 9/11
profitable months; m1 with 1 tick 493 trades, avg R 0.076, DD 20.00%, 37 entry-bar stops (113 entry-bar
targets), 8/11 profitable months.

Total R by start date (0, 10, ..., 60 days after Nov 9 2025), $2,000: reference 43.5, 43.5, 42.4, 42.3, 41.0,
39.1, 40.3; m1 with 1 tick 21.8, 21.8, 40.0, 33.0, 37.2, 35.4, 35.2 (lower on 7 of 7; net +$433 to +$2,451).

### Same entries, entry bar re-read from minutes (no path effects)

The reference run's 419 entries; 406 have matching minutes for the entry bar (1-tick haircut gives the same table):

| 15m rule booked | M1: stop after the fill | M1: target after the fill | M1: neither |
|---|---|---|---|
| entry-bar stop (33) | 31 (4 with an ambiguous minute) | 2 | 0 |
| not stopped on the entry bar (373) | 0 | 80 (booked +39.6 R by the 15m rule) | 293 |

Under `stop_out` the 15m rule is already the pessimistic bound for entry-bar stops: a touch fill's stop lies
beyond the limit, so if the bar reached the stop, price passed the fill first. M1 can only turn such a stop into a
target (when the target came between the fill and the stop). Ambiguous minutes (stop and target in one minute,
or a touch fill and the target in one minute) were 18 of 406 entry bars; they are booked against the trade.

Where the 15m model is optimistic is the target side: 47 reference trades exit as `target_gap` at the next bar's
open (+44.9 R, about 0.95 R each). On minutes, most of these reached the target inside the entry bar and would
have filled at the target (about 0.55 R); with m1 only 3 `target_gap` exits remain. Closing those trades earlier
also frees the position slot, so the m1 runs take extra entries that the 15m model blocked; those add trades at
$20,000 (493 vs 443) at a lower average R.

## H0 verdict: not falsified (the edge is smaller)

Falsified if the reference's avg R after cost is <= 0 with a 1-tick haircut, or entry-bar stops rise sharply on M1.
- Avg R after cost with 1 tick: 0.104 on the 15m rule, **0.074 with m1** ($2,000), 0.076 ($20,000). Above 0.
- Entry-bar stops: 33 -> 25 (m1 run), 33 -> 31 on the same entries. They do not rise.

The measured edge survives the realism settings, but it is about 29% smaller in R, and the $2,000 result for the
Nov 9 start falls from +$2,953 to +$433 (5 of 11 months profitable instead of 8).

## Adoption rule

P2 is a realism measurement, not a strategy change. Applied to "m1, 1 tick" against the reference it fails
criterion 1 (avg R and profit lower, total R lower on 7 of 7 starts); criterion 2 (out-of-sample years) was not
run (needs P3/P4). **Default unchanged**: both options stay off in the engine. Suggested for the user at Checkpoint
A: use `intrabar="m1"` with `fill_haircut_ticks=1` as the Phase 0 fill-realism setting for later comparisons.

## Caveats

- One year of data that earlier grids were tuned on. 5 weekdays and 2.2% of 15m bars have no usable minutes and
  keep the 15m rule.
- One data tick ($0.001) is far below the spread and the 0.01 price step many brokers quote, so the 1- and 2-tick
  haircuts barely bind (0 touches blocked; 1 at 10 ticks). Queue position and partial fills are not modelled.
- Inside a minute, a stop or target hit fills at the level (no slippage), as in the 15m model.
- The headline M1 file is local and git-ignored; rebuild it with
  `python scripts/download_dukascopy_m1.py --out data/dukascopy/m1_p2 --min-interval 2`.

## Reproduce

```bash
.venv/bin/python reports/run_intrabar_p2.py --m1 data/dukascopy/m1_p2/xauusd_m1_bidask.npz   # -> results.json
.venv/bin/python reports/run_intrabar_p2.py --out reports/intrabar_p2/results_committed_m1.json   # committed D2 file
```
