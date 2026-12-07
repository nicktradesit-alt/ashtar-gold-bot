# Bot reconfiguration log (indicators on the existing default bot)

Backtest only; no orders, no broker. Default bot = NWE snapshot-band strategy with the engine defaults
(hour block 0/2/8/20). Data: Dukascopy XAUUSD M5 bid/ask, $2,000 start, $7/lot round trip, repo engine
(`reports/ema_grid/engine.py`), `entry_gate` hook. Tune Nov 9 2025 - Jul 9 2026 (median of 7 starts),
held-out Jul 9 - Nov 8 2026 (7 starts), 4 walk-forward test folds. Pass = beats the default on tune,
held-out, >= 5/7 starts and >= 3/4 folds. TradingView/Trader_MCP backtests were not used in this run.

Default baseline: tune median +$1,440; held-out +$639; held-out starts
[639, 907, 514, 623, 609, 622, 522]; fold tests [533, 478, 421, 183].

## C1 - Choppiness Index regime gate (2026-12-07) - FAILED

Indicator: CHOP(n) = 100 * log10(sum TR(n) / (HH(n) - LL(n))) / log10(n), computed on closed 15m or 1h bars
(last bar closed before the entry bar). Rules: `skip_trend` (skip when CHOP < thr), `half_trend` (half size
when CHOP < thr), `skip_chop` (skip when CHOP > thr). Grid (36, all reported): timeframe {15m, 1h} x
n {14, 28} x thr {38.2, 50, 61.8} x rule above. Code and full JSON: `reports/strategy_loop/bot_config/chop/`.

Result: 0 of 36 pass. Only 3 beat the default on tune: 15m n28 thr38.2 half_trend (+$1,444, held-out +$517,
1/7 starts, 0/4 folds); 1h n28 thr61.8 skip_chop (+$1,616, held-out +$573, 0/7 starts, 3/4 folds). The one
setting that beat the default held-out (1h n28 thr50 skip_trend, +$749) made only +$421 on tune and beat 1/7
starts, 1/4 folds. Most settings lose a large share of the default's profit, consistent with earlier
studies: the bot's edge comes from buying stretched dips, and regime filters remove winners as often as losers.

Verdict: no change. Default stays.
