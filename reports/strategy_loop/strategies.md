# XAUUSD strategy research loop: record of strategies produced

Rule: every cycle adds ONE new strategy whose core idea is not in this list or in the
studies already run (NWE bands, ICT x6, 1h/15m structure, 1h liquidity reversals, EMA
ribbons, momentum, ML filters, self-learning, take-profit variants).
No martingale, averaging down, grid recovery or unlimited losses. SL and TP are fixed
when the trade opens. Nothing here is a profit claim; "status" says what has been tested.

Backtest protocol for the coder: repo engine, Dukascopy bid/ask, $7/lot round trip,
tune Nov 9 2025 - Jul 9 2026, held-out Jul 9 - Nov 8 2026, 7 starts, 4 folds. Pass only
if it beats the default bot on tune, held-out, >=5/7 starts and >=3/4 folds.

| # | Name | Core idea | Status |
|---|------|-----------|--------|
| S1 | Keltner squeeze release (1h) | Volatility compression then expansion | Pine coded (pine/S1_keltner_squeeze.pine). First TradingView run had 0 trades: 98 releases and 19 signals were found but sizing floored to 0 oz on a $2k account. Fixed to fractional oz (2 dp). Repo engine R19: under 2 trades/month in all 27 settings, not viable |
| S2 | Multi-touch level bounce (15m) | Clustered swing levels, sweep + reclaim/MSS | Backtested R19: FAILED (tune +$489, held-out -$575) |
| S3 | Asian range London breakout | Session range breakout | Backtested R19: FAILED (held-out +$176 to +$527, below default) |
| S4 | RSI(2) pullback in 1h trend | Short-term mean reversion with trend | Backtested R19: FAILED (held-out -$506) |
| S5 | Intraday momentum (NY morning) | Time-series momentum | Backtested R19: FAILED (held-out -$122) |

## S1 - Keltner squeeze release (1h)

Why: volatility clusters; a tight range (Bollinger bands inside Keltner channel) is
followed by a larger move more often than chance (Mandelbrot-style clustering; John
Carter's "squeeze"). It trades the expansion, not a level, so it is different from
band-touch reversals and ICT sweeps.

Timeframe: 1h bars, UTC. Trade only 07:00-17:00 UTC entries. One position at a time.

Indicators (all on closed bars):
- BB = SMA(close,20) +/- 2.0 * stdev(close,20)
- KC = EMA(close,20) +/- 1.5 * ATR(14)
- squeeze_on = BB_upper < KC_upper AND BB_lower > KC_lower
- squeeze_len = consecutive bars with squeeze_on
- trend = EMA(close,50) slope over 5 bars (EMA50[t] - EMA50[t-5])

Setup: squeeze_on was true for >= 6 consecutive bars and the latest closed bar is the
first with squeeze_on false ("release").

Long entry: at the open of the bar after the release bar, if release-bar close > EMA(close,20)
AND release-bar close > highest high of the last 6 bars (excluding itself) AND trend > 0.
Short entry: mirror (close < EMA20, close < lowest low of last 6 bars, trend < 0).
Skip if no condition matches; the setup expires after that one bar.

Stop loss (set at open): long = min(low of the squeeze window) or entry - 1.5*ATR, whichever
is closer to entry; short mirror. Never wider than 2.5*ATR(14).
Take profit (set at open): entry +/- 2.0 * stop distance (reward:risk 2:1).
Time stop: close at market after 24 bars if neither hit. Optional: move stop to break-even
after +1R (test with and without).

Risk: 1% of equity per trade (size = risk / stop distance, rounded down to lot step).
Daily loss limit 3%, halt at the account's max-drawdown rule. Skip entries 30 min before
and after high-impact US releases (repo calendar). Skip if spread > 2x its 20-day median.

Expected trade count: roughly 2-6 a month. Low frequency is the main risk; test it
alongside the default bot, since a squeeze breakout should be uncorrelated with band reversals.

Parameters to sweep (small grid only, to avoid fitting): min squeeze bars 4/6/8; KC mult
1.25/1.5/2.0; R:R 1.5/2/3. Report the whole grid, not only the winner.
Known risks: false breakouts on news spikes; few trades means wide error bars.
