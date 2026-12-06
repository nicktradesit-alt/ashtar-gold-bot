# S2 London-to-NY session continuation (research only, no orders)

Backtest only. No orders were sent and no broker was contacted. Not a profit claim: the strategy failed.

Rules are in `reports/strategy_loop/strategies.md` (section S2). Reproduce with
`PYTHONPATH=src python3 reports/strategy_loop/S2/run_s2.py` (a few minutes). Raw results: `s2.json`.

Assumptions: Dukascopy XAUUSD M5 bid/ask aggregated to 15m, Nov 9 2025 - Nov 8 2026 (the file has download gaps,
see its meta.json; days with a gap in the window are skipped), $2,000 start, $7/lot round trip, 100 oz/lot,
0.01 lot step, 1:100 margin, 27% trailing halt, buys at the ask, sells at the bid. Same `ict.equity_run` sizing
as the other studies; baseline is the engine default (`engine.run`).

Protocol: rank on tune (median of 7 starts), then held-out Jul 9 - Nov 8 2026 (7 starts), 4 walk-forward test folds.
A setting passes only if it beats the default on the tune median and held-out, in at least 5 of 7 held-out
starts and 3 of 4 folds. All 24 settings were run on every window (no pre-selection), so there is no
selection step to hide behind; results at both 3.5% (like for like with the default) and 1% risk.

Outcome: 0 of 24 passed. Default bot: tune median +$1,440, held-out +$639, full year +$2,953. Best S2 tune
setting +$496; median S2 held-out -$181.
