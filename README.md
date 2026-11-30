# Gold M5 research console

Local research console for the original NWE, EMA, and HyperTrend context on GOLD 5-minute candles. The active bandwidth is h=8 and mult=3. A touch of the red lower band is a provisional buy. A touch of the teal upper band is a provisional sell. Those touches are not orders.

The older ASHTAR close-cross script (h=11, mult=1, 5% price stop, 100% of a 50,000 book) is still in the repository and is inactive. Request it with `"view": "pine_reference"`.

Logging into GatesFX does not start this program. TradeLocker Studio runs inside the desktop app. Public docs describe editing Backtrader-style Python there, and a seller API at `https://api.tradelocker.com/studio`. They do not document an import that loads this project. There is no Studio adapter. The entry point here is the external command `ashtar`, and it does not transmit.

The default run is a fictional price path. It is not a GatesFX quote, not a current market, and not a performance record. Broker order transmission is hard-disarmed: the process does not log in, does not place an order, and does not open a broker socket. There is no credential screen.

## Run the dashboard

```bash
python3 -m venv .venv
.venv/bin/pip install -e ".[dev]"
cd dashboard
npm install
npm run dev -- --port 8741 --hostname 0.0.0.0
```

Open `http://127.0.0.1:8741`. The page banner reads `SYNTHETIC DATA · OFFLINE · ORDERS DISARMED · NOT GATESFX · NOT A MARKET QUOTE`.

The engine can also be run without the page:

```bash
.venv/bin/ashtar simulate --stdin-json <<'JSON'
{"origin":"synthetic"}
JSON
.venv/bin/ashtar validate-url https://demo.tradelocker.com
.venv/bin/ashtar validate-url https://live.tradelocker.com
```

The live URL is rejected. The demo URL is recognized and still does not connect.

## Historical Dukascopy backtest

The 5-minute gold and Nasdaq 100 bid/ask files for 9 Nov 2025 through 8 Nov 2026 are committed under `data/dukascopy/` so backtests can run without a fresh download. They are public Dukascopy historical data, for research use. See `docs/DUKASCOPY_DATA.md`. The 1-minute gold file is not in the repository yet.

`scripts/download_dukascopy_xauusd.py` downloads public Dukascopy XAUUSD bid and ask 1-minute files and keeps only complete 5-minute buckets. It does not fill gaps. `scripts/run_xauusd_backtest.py` then runs the locked snapshot rules (h=8, mult=3, red lower buy at the ask, teal upper sell at the bid, one position, 2×ATR(14) stop, 1% risk, margin schedule 50/40/30/25). The default entry timeframe is 15 minutes, aggregated from complete 5-minute groups. Five minutes and one minute are options. One-minute entries use the Dukascopy minute bid and ask, not a split of the 5-minute bars. Direction bias stays `1h+4h`: both the closed 1-hour and the closed 4-hour HyperTrend must agree. It refuses to run if the file is not labeled as that feed.

The leverage, 100 oz contract, 0.01 minimum lot, and $0 commission are labeled assumptions. They are not GatesFX specifications. The run does not log in and does not send an order. A past result is not a forecast. The written summary is `reports/xauusd_dukascopy_backtest.json` and the equity chart is `reports/xauusd_equity_curve.png`.

On the Dukascopy file from 9 Nov 2025 through 8 Nov 2026 the run used 58,801 session bars (86,112 raw, with the weekend close and repeated quotes removed). The median close spread was $0.67. Both modes took 0 trades, so net P/L is $0 and max drawdown is $0. The 1-hour filter skipped 1,991 touches because 0.01 lot would have risked more than 1% at a 2×ATR stop, and blocked 2,168 others. The 1h+4h filter skipped 1,259 for the minimum lot and blocked 2,900. Under the labeled 100 oz contract, 0.01 lot loses $1 per $1 of stop distance, and those stops were wider than the $1 budget. Twenty-four gaps are download holes or holidays, not filled prices. 107 files still failed after a retry.

The same file and the same gap handling were also run from a $2,000 start. Risk stays 1% of equity. The drawdown cap is 30% of that start ($600) and the daily loss cap is 3% of that start ($60). If one 5-minute bar contains both the stop and the target, the fill is the stop. On this run that case did not occur. The 1-hour mode closed 568 trades, net +$736.33 (+36.8%), max drawdown $373.12 (17.6% of the equity peak). The 1h+4h mode closed 374 trades, net +$726.25 (+36.3%), max drawdown $314.59 (11.4% of the equity peak). Counts, the margin schedule, and the chart are in `reports/xauusd_dukascopy_backtest_2000.json` and `reports/xauusd_equity_curve_2000.png`. That result is not a forecast, and the contract is still the labeled assumption.

A separate backtest, not the bot's entry rule, replaces the band touch with a flip of the first script's HyperTrend average (multiplier 5, slope 14, width 0.8, ATR 200). Up is teal and buys on the next bar's ask. Down is red and sells on the next bar's bid. On the same $2,000 Dukascopy run, the unfiltered flip lost $601.32 and hit the $600 drawdown cap. Requiring 1h and 4h agreement made $192.33. Exiting that filtered flip on the opposite flip, instead of the margin target, made $470.30 with a 26.7% win rate. Details are in `reports/xauusd_hypertrend_flip_backtest.json`.

A separate backtest, not the bot's entry rule, buys or sells only after a snapshot-band touch closes back inside the band, with the 1-hour and 4-hour trend still required. It skips 08:00–09:59 New York, skips a rejection wider than twice the prior ATR, takes 1R when the lot can be split, and lets the rest exit on an opposite HyperTrend flip. On the Dukascopy $2,000 test it made $187.00 in-sample and $7.87 out of sample. The NWE 1h+4h baseline made $549.66 and $213.28 on those same splits. The rules were not searched, and the New York skip was suggested by the full-sample loss study, so the holdout is not a pure pre-registered test. See `reports/xauusd_pullback_backtest.json`.

## Tests

```bash
.venv/bin/pytest
.venv/bin/ruff check src tests
.venv/bin/mypy
cd dashboard && npx tsc --noEmit && npm run lint
```

## How to connect your GatesFX demo account

This build does not ask for those values and does not log in. When a later demo connection is switched on, use only these settings:

1. Demo base URL: `https://demo.tradelocker.com`. The client uses `https://demo.tradelocker.com/backend-api`. Do not use `https://live.tradelocker.com`.
2. Put the login in the environment, not in the page: `TL_EMAIL`, `TL_PASSWORD`, and `TL_SERVER`. `TL_SERVER` is the server name shown when you open the GatesFX demo in TradeLocker. Leave the password out of files and chats.
3. The account returned by `GET /trade/accounts` must have `type` equal to `demo` and `status` equal to `ACTIVE`.
4. Read the Gold instrument from that demo account: lot size, lot step, minimum lot, maximum lot, tick size, tick cost, and margin. Entries stay blocked until those are present.
5. Read closed 5-minute history with resolution `5m`. The snapshot needs 998 bars before a band exists. Do not trade the forming candle from that download until it has closed.
6. Run `ashtar preflight` first. It checks the host and, if you pass a saved response fixture, the account and instrument. It still sends nothing.

Until that demo check succeeds, arming stays off. The missing pieces are the demo account, margin, spread, fees, and minimum lot.

## Rules that are set

- Newest-bar snapshot bands use only the tested price and older closes. They do not wait for the candle close, and they are not close crosses.
- On a quote, buy compares the ask with the lower band and sell compares the bid with the upper band. Missing bid or ask blocks that check.
- Entries are locked to the fixed snapshot bands. The repainting curve is dashed and display-only.
- EMAs 100 aqua, 170 orange, 610 blue, 1585 red, and HyperTrend, do not filter entries.
- Simulation profile starts at $100. Proposed risk is 2.5% of equity per trade. Proposed stop distance is 2 × ATR(14). A 25% drop from the equity peak flattens and stays halted until a person re-arms. Risk stays at 2.5% until that halt. The daily cap is 10% of equity at the start of the UTC day, and a new entry is blocked when its stop would use more than the day has left. Gaps can exceed the halt. This is not an optimized or profitable result.
- Profit target is 50%, then 40%, then 30%, then 25% of the margin frozen at the confirmed entry. The index advances once per fully closed trade, win or loss, and is meant to persist. Partial fills do not advance it. Without verified margin the currency target is absent. An illustration of $10 margin is $5, $4, $3, then $2.50. That illustration is not GatesFX metadata.
- If the broker minimum lot would lose more than the $1 risk budget at the stop, the order is skipped. Gold on a $100 account may be too small. The size is then refused, not rounded up.

## Two profiles

**Pine reference.** This is the supplied strategy: 500 causal Gaussian weights, a 499-bar mean absolute error, cross under the lower band to queue a long, cross over the upper band to queue a short, 100% of equity in price units, and a stop 5% of the entry price away. Entries fill at the next candle open. The target is updated every closed bar in price units, not ticks. Costs default to zero because the strategy call sets none. Details and the places this can differ from TradingView are in [docs/REFERENCE_BEHAVIOR.md](docs/REFERENCE_BEHAVIOR.md).

**Guarded demo preview.** A separate, unapproved proposal: 0.25% of equity as cash risk and 20% notional, using contract size, tick size, tick cost, lot step, and leverage from an instrument payload. The shipped numbers are an example fixture named `EXAMPLE_ONLY_NOT_A_GATESFX_SPEC`. Missing metadata, a currency mismatch, a halted symbol, or a lot below the minimum refuses the size. The preview does not choose whether TradeLocker `qty` means lots or units, and it does not transmit.

EMA 1585, EMA 170, EMA 100, EMA 610, and HyperTrend are drawn and do not filter entries unless the switch labelled strategy modification is on. That switch leaves the reference.

## Pine source

`pine/ASHTAR_BOT_NWE_5M.pine` is a Pine v6 strategy with the reference logic, an explicit M5 stop, visual overlays, and modification toggles that default off. It was not executed inside TradingView in this build.

## What a real GatesFX demo would still require

Do these only with a demo account, and not from this build. This build will refuse them.

1. Confirm with GatesFX that the TradeLocker public API is enabled for that demo account. The public GatesFX TradeLocker page promotes the platform and Studio. API authorization for a particular account was not confirmed here.
2. Confirm the server name the demo login uses. The official client sends it to `POST /auth/jwt/token` and this repository does not guess it.
3. Confirm the demo REST host is still `https://demo.tradelocker.com/backend-api` (OpenAPI 2.11.0 and `tradelocker` 0.56.2). Any other host, including a white-label host, is rejected until the allowlist is changed from a documented source.
4. Read `GET /trade/accounts` and require `type` equal to `demo` and `status` equal to `ACTIVE`. The all-accounts list does not contain the type.
5. Read instrument details for the GOLD symbol and keep lot size, lot step, minimum and maximum lot, tick size bands, tick cost bands, leverage, quoting currency, route id, and `barSource`. Do not assume ounces equal lots.
6. Decide, from a demo platform ticket or a minimum-size demo experiment, whether order `qty` is lots or units. The OpenAPI text and the official client disagree.
7. Supply secrets through environment variables or a platform vault. Do not put them in the page, logs, fixtures, or source.
8. Compare closed M5 history with the GatesFX chart before treating a signal as the same signal. That comparison has not been done.
9. Keep the kill switch on until protective-stop placement, modification, and flat confirmation have been observed on the demo account. An order id is not a fill, and a close acknowledgement is not a flat position.

## Honest gaps

- No TradingView export was compared with this simulator.
- No GatesFX or TradeLocker account was contacted. Transmission cannot be enabled with a setting.
- Margin-call behavior inside Pine's default 100% margin is not simulated.
- The equal-distance intrabar tie uses a labelled stop-first rule that TradingView does not publish.
- HyperTrend skips the bar-0 `sign(na)` assignment so the overlay does not collapse. Reference entries do not use it.
- History timestamps from the broker are not treated as closed, and their alignment to the UTC 5-minute grid is not assumed.
- The synthetic path's virtual balance is accounting on a made-up series. It is not evidence the strategy makes money.
