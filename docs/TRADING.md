# Running ASHTAR's automatic trading

ASHTAR places real orders on a TradeLocker account (demo or live). Every trade is sent with its
stop loss and take profit attached, so the broker closes it even if your computer turns off.
Backtest results are not a promise of future results; only trade money you can afford to lose.

## 1. Settings (once)

```
.venv/bin/ashtar settings                                   # show settings, tested values, warnings
.venv/bin/ashtar settings --set account_id 1937926          # your account id (from `ashtar accounts`)
.venv/bin/ashtar settings --set mode live                   # demo (default) or live
.venv/bin/ashtar settings --set risk_per_trade_pct 2        # any change prints a warning
.venv/bin/ashtar settings --reset                           # back to the tested defaults
```

| Setting | Default | What it does |
|---|---|---|
| risk_per_trade_pct | 3.5 (tested) | % of equity lost if the stop is hit |
| max_drawdown_pct | 25 (tested at 27) | close everything and stop after this drop from the peak |
| daily_loss_limit_pct | 10 (tested) | close everything and stop for the rest of the UTC day |
| soft_drawdown_pct | 12.5 (tested) | half risk while this far below the peak |
| counter_trend_risk_scale | 0.5 (tested) | size of trades against the 1h/4h trend (0 = skip) |
| profit_target_scale | 1.0 (tested) | multiplies the tested take-profit distance |
| stop_atr_multiple | 2.0 (tested) | stop distance in 15-minute ATRs |
| max_lots_per_trade | 0 = off | hard cap on lots |
| news_skip | on (tested) | no new entries for 15 min after US data releases |
| blocked_entry_hours_utc | 0,2,8,20 (tested) | no new entries in these UTC hours |

## 2. Trade

Set TL_EMAIL, TL_PASSWORD and TL_SERVER in the terminal (see the setup guide), then:

```
.venv/bin/ashtar trade                                              # demo
.venv/bin/ashtar trade --accept-live-risk "I ACCEPT REAL MONEY RISK" # live
```

Keep the window open and the computer awake. Every event is written to
`data/runtime/trades-<date>.jsonl`.

## 3. Control

- `ashtar kill`: closes the bot's positions within seconds and stops new trades.
- `ashtar resume`: allows trading again after a kill, a max-drawdown halt or an unconfirmed order.
- `ashtar status`: shows the saved state (peak, today's start, open positions, halts).

## What the bot does by itself

- **One position at a time.** It won't trade while any gold position is open, including one you opened by hand.
- **Confirms every order** from the account's positions.
  - If the size came back in units instead of lots, or the stop or target is missing, it closes that position and halts.
  - If an order's result is unknown, it never resends it. It waits, adopts the position if one appears, and otherwise stays halted until you check and run `ashtar resume`.
- **Remembers its state after a restart:** the equity peak, today's starting equity, open positions and the take-profit schedule.
- **Refuses to start** if the broker doesn't report the gold contract details (tick size and tick value). Run `ashtar preflight --live` and send the result.
