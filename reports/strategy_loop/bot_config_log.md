# Bot reconfiguration log (indicators on the default NWE bot)

Backtest only; no orders sent. Protocol: Dukascopy gold M5 bid/ask, $2,000, $7/lot round trip, tune Nov 9 2025 - Jul 9 2026
(median of 7 starts), held-out Jul 9 - Nov 8 2026 (7 starts), 4 walk-forward test folds. Pass = beat the default on tune,
held-out, >=5/7 starts and >=3/4 folds. Default = current engine default (tune median +$1,440, held-out +$639).
Nothing here is a profit claim or a forecast.

## 1. Kaufman efficiency ratio and Choppiness Index regime gates (er_chop) - FAIL

- Indicators: Kaufman ER (n 10/20) and Choppiness Index (14) on closed 15m or 1h bars (own numpy code in
  `bot_config/er_chop/run_er_chop.py`). Not tried before in this repo.
- Rule: via `engine.run` `entry_gate` on the default bot's own entries. Trending regime (ER > threshold, or CI < threshold)
  = skip the entry or half size; the bot is mean-reversion, so the idea was to stand aside in trends.
- Grid (32, all reported): ER n {10,20} x tf {15m,1h} x threshold {0.3,0.4,0.5} x {skip,half} = 24; CI tf {15m,1h} x
  threshold {38.2,45} x {skip,half} = 8. Full table: `bot_config/er_chop/grid_table.md`, raw: `er_chop.json`.
- Tune: only 2 of 32 beat the default (ER10 1h >0.4 skip +$1,728; same, half size +$1,653). Both failed held-out
  (+$425, +$448 vs +$639), starts 2/7 and 0/7, folds 1/4 each.
- Held-out: only 6 of 32 beat the default's +$639 on that window alone (four ER10 15m variants and both CI 15m < 45 variants), and all 6 lost tune. The best,
  CI(14) 15m < 45 skip, +$1,055 held-out and 7/7 starts, but only +$549 on tune (default +$1,440), 2/4 folds.
  CI(14) 15m < 45 half: +$906, 6/7 starts, tune +$738, 2/4 folds. Both fail tune, so neither passes.
- Passes: 0 of 32. Verdict: **FAIL**. Regime gates from ER/CI mostly cut good trades in tune. The CI 15m held-out
  gain is a lead only if a tune-consistent form shows up; do not treat it as a result.
- No code in `src/` changed; engine default unchanged.
