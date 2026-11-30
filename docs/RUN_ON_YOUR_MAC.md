# Running ASHTAR on your Mac (read-only for now)

Nothing in these steps places an order. The bot signs in, reads your demo account and prices, and writes logs.

## One-time setup

Open Terminal, go to the repo folder, and run:

```bash
python3 -m venv .venv && .venv/bin/pip install -e ".[dev]"
```

## Each session: give it your demo login

```bash
export TL_EMAIL="you@example.com"
export TL_SERVER="the server name shown on your broker's TradeLocker login"
read -s TL_PASSWORD && export TL_PASSWORD
```

`read -s` lets you type the password without it showing or being saved in your history.

## 1. Check the login works

```bash
.venv/bin/ashtar accounts
```

You should see your demo account listed. If you have more than one, note the `id` of the demo one.

## 2. Run the full read-only check

```bash
.venv/bin/ashtar preflight --live --record data/runtime/gatesfx
```

Add `--account-id <id>` if you have several accounts, or `--symbol <name>` if it says `symbol_ambiguous`.
For Nasdaq, add `--market nasdaq` (to this command and to `ashtar shadow`).
The report's `problems` list should be empty. It also shows your broker's contract details for the market and how much
the smallest trade would lose at a normal stop. The saved files in `data/runtime/gatesfx` have no password in them;
they're what lets the next tasks be built against your broker's real responses.

## 3. Shadow mode: watch what it would trade

```bash
.venv/bin/ashtar shadow
```

It runs until you press Ctrl-C (or add `--minutes 60`). Each line it prints is something it would have done.
Everything is also saved to `data/runtime/shadow-<date>.jsonl`. Leave it running during market hours for about a week.

## 4. Compare your broker's prices with the backtest data

The 5-minute gold file is already in `data/dukascopy/xauusd_m5_bidask.npz` (see `docs/DUKASCOPY_DATA.md`). You can skip the download unless you want to refresh it:

```bash
.venv/bin/python scripts/run_broker_parity.py data/runtime/gatesfx/history.json
```

This writes `reports/broker_parity.md`.

## 5. Nasdaq backtest (research only, no broker)

The 5-minute Nasdaq and gold files are already in `data/dukascopy/` (`nas100_m5_bidask.npz` and `xauusd_m5_bidask.npz`). You can skip the downloads unless you want to refresh them:

```bash
.venv/bin/python scripts/run_nas100_backtest.py
```

This writes `reports/nas100_backtest.md` with the results and a pass/fail verdict.

## 6. Compare every bot (gold, backtest only)

The 5-minute gold file is already in `data/dukascopy/xauusd_m5_bidask.npz`. The 1-minute gold file is not in the repository yet; download it if you need the scalper bots:

```bash
.venv/bin/python scripts/download_dukascopy_m1.py        # 1-minute gold prices, for the scalper bots (slow)
.venv/bin/python scripts/run_bot_zoo.py                  # backtests every bot and ranks them
.venv/bin/python scripts/refine_bots.py --rounds 0       # keeps trying small changes until nothing improves
.venv/bin/python scripts/run_bot_zoo.py                  # again, so the new bots show on the leaderboard
```

Results are in `reports/bot_zoo/leaderboard.md`, including why the main bots miss trades. New bots that
the refinement finds are added to `reports/bot_zoo/discovered.json`; nothing is ever deleted.

## Send back

Paste the output of step 2 (it contains no password), and after a week, the shadow log and `reports/broker_parity.md`.
Those are what unlock the next stage: placing real demo orders.

## 7. Live chart (read-only)

This signs in to the TradeLocker **demo** host only, reads XAUUSD quotes and candles, and opens a
local page. It does not place orders.

```bash
export TL_EMAIL="your-demo-email"
export TL_PASSWORD="your-demo-password"
export TL_SERVER="GATESFX"   # the server name on the TradeLocker login screen
.venv/bin/ashtar chart --account-id 1937926 --port 8765
```

Then open `http://127.0.0.1:8765`. The page shows 15-minute candles, NWE snapshot bands
(h=8, mult=2.5), 1-hour EMA 25 and 50, and a 1-hour plus 4-hour HyperTrend bias label.
If the quote or bar feed goes stale, or sign-in is lost, the page reports that and stops
treating the feed as healthy. To print one snapshot as JSON and exit:

```bash
.venv/bin/ashtar chart --account-id 1937926 --once
```

