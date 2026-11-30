# Reference behavior

This note is the execution model used by the local simulator. It is not a TradingView strategy-tester certificate and it is not a GatesFX backtest. Chart and feed parity with an authenticated GatesFX demo remains unverified.

## What the strategy does

The source is the close. On each completed 5-minute bar the estimate is a causal Nadaraya-Watson mean:

`weight(i) = exp(-i^2 / (2 * h^2))` for `i = 0..499`, with `h = 11`.

`i = 0` is the current bar. Future bars are not read. In Pine this has to be `math.pow`. The `^` operator is bitwise XOR and would not build a Gaussian kernel.

The mean absolute error is the 499-bar simple moving average of `abs(close - estimate)`, multiplied by `mult` (default 1). The upper band is estimate plus that error. The lower band is estimate minus it. The upper band is drawn red, the lower band green, the estimate gray, with a translucent blue fill.

Warmup, counting the first bar as index 0:

- The estimate is first finite at index 499.
- The band is first finite at index 997, which is 1-based bar 998.
- A cross also needs the previous band, so the first bar that can signal is index 998, 1-based bar 999.

`ta.crossunder(close, lower)` queues a long. `ta.crossover(close, upper)` queues a short. Same-direction signals do not add. An opposite signal reverses the one net position. That is Pine's default pyramiding of 0.

## Order timing

The supplied `strategy()` call does not set `process_orders_on_close` or `calc_on_every_tick`. Both default to false. On historical bars, TradingView's published behavior is that the script runs at the bar close and a market order fills at the next available tick, which is the next bar's open. The simulator follows that rule.

`strategy.exit` runs at a bar close only when the position is already open. The stop and limit become active on later bars. The entry bar itself is not protected in the reference profile. A broker that attaches the stop to the entry order can protect that bar. The disarmed demo preview shows that difference and does not send it.

While a reversal is pending, it fills at the next open and the previous protective order is cancelled before the intrabar path is walked. The new position is unprotected until the close of its entry bar arms a new exit.

The stop is `entry * (1 - 5/100)` for a long and `entry * (1 + 5/100)` for a short. It stays anchored to the fill price. It is five percent of price, not five percent of the account. The target is recomputed every closed bar as `upper - bufferPoints` or `lower + bufferPoints`. `bufferPoints` is subtracted in price units. It is not multiplied by a tick size.

## Intrabar fills

Published TradingView broker-emulator rule, without bar magnifier:

- If the high is strictly closer to the open than the low, the path is open, high, low, close.
- If the low is strictly closer, the path is open, low, high, close.
- A level that the open has already passed fills at the open.

If both the stop and the target sit inside the bar, the fill is marked ambiguous even when the path picks one of them. If the open is equally far from the high and the low and both levels are inside the bar, this emulator fills the stop and labels the tie-break. That tie-break is not a published TradingView rule. If the stop and target are not on opposite sides of the market, no fill is invented.

## Quantity and costs

Reference quantity is equity at the signal close, including open profit, times the percent, divided by that close. The default percent is 100. The simulator assumes one quote-currency unit of profit per one price unit per one quantity. It does not convert that quantity into broker lots. Pine's current strategy FAQ describes the default margin as 100. This emulator does not model margin calls, because the reduction rule was not verified here.

The supplied strategy sets no commission and no slippage. The reference fill model is therefore zero spread, zero slippage, and zero commission. Any non-zero cost is labelled as an adjustment on top of the reference logic.

## Overlays

EMA 1585 (red), EMA 170 (orange), EMA 100 (aqua), and EMA 610 (blue) use Pine's EMA: the first value is the first close, then `alpha = 2 / (length + 1)`. HyperTrend uses ATR(200) as Wilder's RMA with `nz(..., 0)` before the seed. Its state starts at average = close, hold = 0, direction = 1. The ordered update starts on the second bar, because a literal `sign(na)` assignment on the first bar would erase the series. Direction changes hide the average and the zone fill. These overlays do not change entries unless the strategy-modification switch is on. A shorter loaded history will not match a TradingView chart that started earlier. That difference is acknowledged and it does not affect reference signals.

## Where a TradeLocker demo would differ

Documented REST base for demo: `https://demo.tradelocker.com/backend-api`. The official Python client is given `https://demo.tradelocker.com` and appends `/backend-api`. Live is `live.tradelocker.com` and is rejected. Account type has to be the lowercase `demo` value from `GET /trade/accounts`, and the account must be `ACTIVE`. The all-accounts list does not carry the type field.

An accepted order id is not a fill. A position is protected only when a snapshot shows a stop id and a target id whose prices match. A modify acknowledgement is not proof. A close acknowledgement is not proof the position is flat. Unknown responses fail closed and do not retry into a second order.

`GET /trade/history` documents resolution `5m`. Its bars are not marked closed by the parser, because a request that ends in the future can include the forming bar, and the schema does not by itself prove whether `t` is the open. `barSource` may be ask, bid, or trade. None of that has been compared with a GatesFX chart.

Order `qty` is described as units in the OpenAPI text. The official Python client compares quantity with a hardcoded 0.01 lot minimum and its example passes 0.01. This build calculates both candidates from instrument metadata and submits neither.
