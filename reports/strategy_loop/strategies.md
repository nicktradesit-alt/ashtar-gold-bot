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
| S1 | Keltner squeeze release (1h) | Volatility compression then expansion | Pine coded (pine/S1_keltner_squeeze.pine). First TradingView run had 0 trades: 98 releases and 19 signals were found but sizing floored to 0 oz on a $2k account. Fixed to fractional oz (2 dp). Re-run pending |
| S2 | London-to-NY session continuation (15m, time exit) | Intraday momentum: an unusually large London-morning move continues through the NY session | Backtested, FAILED the protocol: 0 of 24 settings passed (reports/strategy_loop/S2/). Not a winner |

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

## S2 - London-to-NY session continuation (15m, time exit)

Why: "market intraday momentum" (Gao, Han, Li, Zhou, Journal of Financial Economics 2018) found that
the return early in a session predicts the return later in the same session on index ETFs, which they
tie to late informed trading and hedging flows. Time-series momentum (Moskowitz, Ooi, Pedersen 2012)
says moves scaled by their own volatility tend to persist. S2 transfers that to gold's session
structure: a London-morning move that is large for that time of day is followed into the NY session.
It trades the clock and the size of the move, not a band, a level, a sweep or a compression, so it is
not NWE, ICT, structure, liquidity, EMA, Keltner or the earlier fast-move momentum bot.

Timeframe: 15m bars, New York clock (DST-aware). At most one trade a day, Monday-Friday.

Signal (all from bars closed before entry):
- r = mid close of the 09:15 NY bar minus mid open of the `start_h` NY bar (default 03:00).
- norm = mean of |r| over the previous 20 days (needs at least 10 days).
- z = |r| / norm.

Long entry: at the open of the 09:30 NY bar, if r > 0 and z >= k. Buy at the ask.
Short entry: same with r < 0 and z >= k. Sell at the bid. Otherwise no trade that day.

Stop loss (set at open): entry -/+ sl_mult x ATR(14) on closed 1h bars (default 1.5).
Take profit (set at open): entry +/- 2.5 x stop distance.
Time exit: at the open of the `exit_h` NY bar (default 15:30; 12:00 also tested), whichever comes first.
No trailing, no break-even, no re-entry the same day.

Risk: 1% of equity per trade (size = risk / stop distance, rounded down to 0.01 lot); also run at the
default bot's 3.5% for the like-for-like test. Account rules from the repo apply (27% trailing halt,
daily loss limit). Filters: skip a day with a data gap inside the signal-to-exit window; skip if the
entry-bar spread is more than 3x the median of the previous 20 days.

Expected trade count: about 4 (k=1.5) to 11 (k=0.5) a month.

Parameters swept (24 settings, whole grid kept in `S2/s2.json`): start_h 03:00/06:00; k 0.5/1.0/1.5;
sl_mult 1.0/1.5; exit 12:00/15:30.

Known risks: US data releases at 08:30 NY land inside the signal window and can reverse the move; London
moves may already be priced by the NY open (reversal rather than continuation); few trades, so wide error
bars; one year of data.

Status: BACKTESTED, FAILED. Code: `S2/s2.py`, runner `S2/run_s2.py`, write-up `S2/README.md`.

Result (Dukascopy XAUUSD M15 bid/ask, $2,000, $7/lot round trip, protocol above; at the default's 3.5% risk):
- Passed all four tests: 0 of 24. Default bot for reference: tune median +$1,440, held-out +$639, full year +$2,953.
- Tune (Nov 9 2025 - Jul 9 2026, median of 7 starts): 9 of 24 settings above zero, best +$496
  (03:00 start, k 0.5, 1.5 ATR stop, 12:00 exit); none beat the default's +$1,440.
- Held-out (Jul 9 - Nov 8 2026): 3 of 24 above zero (+$150 best); median setting -$181. The best tune
  setting lost -$171 held-out and was negative in 3 of 4 folds.
- Settings positive in both tune and held-out: 2 of 24, both tiny. This is not a profitable edge on this data.
- At 1% risk the picture is the same (held-out above zero in 6 of 24, all within a few dollars to +$63).
