# Bot-config log (indicator gates on the default NWE bot)

Backtest only. Gold M5 bid/ask Dukascopy, $2,000, $7/lot round trip, engine default (hour block 0/2/8/20). Tune Nov 9 2025 - Jul 9 2026
(median of 7 starts), held-out Jul 9 - Nov 8 2026 (7 starts), 4 walk-forward test folds. Pass = beats default on tune median, held-out,
>= 5/7 starts and >= 3/4 folds. Engine run only; TradingView/Trader_MCP not used.
Default: tune median +$1,440, held-out +$639, folds +533 / +478 / +421 / +183.

## 1. Kaufman Efficiency Ratio and Choppiness Index regime gates (er_chop)
Rules: gate on the default's 15m entries, value from the last closed bar. ER(n) above threshold or CHOP(n) below threshold = "trending";
the band-reversal bot is skipped (0x) or half-sized (0.5x) in trending regimes.
Grid (26): ER n in {20,40,80} x thr {0.25,0.35,0.5} x {skip,half}; CHOP n in {14,28} x thr {45,55} x {skip,half}.
Result: **no setting passes.** Best tune medians: ER(40,0.5,skip) +$1,741 (blocks 2% of bars; held-out +$619, 0/7 starts, 2/4 folds);
CHOP(14,45,skip) held-out +$1,055 but tune +$549, 2/4 folds. Most settings lower the tune median. Full grid in
`bot_config/er_chop/er_chop.json`; code `run_er_chop.py`.
Verdict: FAIL. Regime gates on efficiency/choppiness add nothing over the default. Don't repeat.
