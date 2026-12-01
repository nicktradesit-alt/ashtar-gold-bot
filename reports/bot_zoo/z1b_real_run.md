# Task Z1b: real-data bot-zoo run (backtest only)

Re-ran the Task Z1 zoo on current `main` (after PR #15 committed M5 files, PR #18 made the UTC 0/2/8/20 entry-hour block the engine default, and PR #21 committed the 1-minute file). Nothing here is a forecast, a live result, or a profit claim. Broker transmission was not armed; no orders were sent (`orders_sent` is false in the leaderboard JSON).

## Commands (America/New_York, 2026-11-30)

```bash
.venv/bin/python scripts/run_bot_zoo.py --commission 3.5
.venv/bin/python scripts/refine_bots.py --rounds 0 --commission 3.5
.venv/bin/python scripts/run_bot_zoo.py --commission 3.5
```

`--commission 3.5` is dollars per side per lot ($7 per lot round trip), matching the existing zoo reports on `main` and the project's $7/lot cost assumption. Zoo 1 ran 22:44–22:45; refine 22:45–22:47; zoo 2 22:47–22:48 (all America/New_York).

## Data and assumptions

- Instrument: Dukascopy XAUUSD bid/ask. Dates 2025-11-09 to 2026-11-08, halves split at 2026-05-10. Start $2,000.
- M5: committed research file from PR #15, 92,448 five-minute bars.
- M1: the committed research file from PR #21 (Task D2), `data/dukascopy/xauusd_m1_bidask.npz`, 393,120 one-minute bars. The local file used for this run has the same SHA-256 as the committed file. `prices_are_real_feed` is true and `synthetic_fill` is false. The `m1_days` download cache is not in the PR.
- M1 gaps: 106 day-side files were not obtained (92 unique calendar days; 14 days missing both bid and ask, 78 missing one side). Errors were 88 SSL/EOF, 16 HTTP 502/503, 1 timeout (2026-05-31 BID), and 1 remote close (2026-05-19 ASK). No 404s. The missing days fall between 2026-01-24 and 2026-11-08 and include weekdays and weekends. Those minutes were left missing; prices were not invented. HFT (`nick_hft`) bots ran on this incomplete M1 file.
- Contract assumption (labelled in the leaderboard): 1:100 leverage, 100 oz per 1.0 lot, minimum 0.01 lot, tick 0.01 worth $1 per 1.0 lot. Spread is the file's bid and ask. Not a GatesFX specification.
- Engine default after PR #18: no new entries on bars that open in UTC hours 0, 2, 8 and 20, unless a bot pins `block_entry_hours_utc=()`. `entry_bar_breach` is `stop_out`.
- Eligible in the zoo means: 50+ trades, both halves profitable, max drawdown 27% or less, not halted, and not marked as using future data (the README-locked `skip` accounting bots are kept on the table but are never eligible). Ranked by backtest return per unit of drawdown.

## Refine and the two zoo runs

Refine `--rounds 0` stopped after one round: 74 neighbours were tried (top two parents per engine) and none were kept (none beat their parent on the second half with both halves profitable and drawdown ≤ 27%). `discovered.json` is unchanged (still the four bots from the earlier zoo on `main`).

Because nothing was added, the second zoo run used the same 34 bots and produced the same ranking and the same metrics as the first. Dated copies: `leaderboard-20261201-0345` (zoo 1) and `leaderboard-20261201-0348` (zoo 2).

## Leaderboard

See `leaderboard.md`. 16 of 34 bots were eligible. The 1-minute HFT variants all ran (they had been skipped on `main` for lack of M1 data); every one had a first-half loss, a ~20% drawdown, and no second-half trades. `readme_locked_1h` and `readme_locked_1h4h` are listed but not eligible because they use future-data (`skip`) accounting.

This is a historical simulation on one year of Dukascopy candles with the assumptions above. It is not a broker account and not a forecast.
