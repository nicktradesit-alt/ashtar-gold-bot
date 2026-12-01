# Indicator research (backtest only)

`reports/indicator_research/` holds a win/loss attribution of the current gold default and a sweep of
about 150 one-change candidates (EMA pairs and timeframes, Supertrend, MACD, ADX, RSI, Stochastic, CCI,
Bollinger, Keltner, Donchian, Ichimoku, session TWAP, daily pivots, ATR percentile, spread, hours,
weekdays, news windows, band settings, 5m entries, extra positions, exits, stops and sizing), plus
greedy combinations.

- Results and every assumption: `reports/indicator_research/README.md`.
- Rerun (about 15 minutes on 4 cores):

```bash
.venv/bin/python reports/indicator_research/attribution.py
.venv/bin/python reports/indicator_research/run_research.py --workers 4
.venv/bin/python reports/indicator_research/sensitivity.py
.venv/bin/python reports/indicator_research/account_size.py
.venv/bin/python reports/indicator_research/make_report.py
```

Protocol: changes are chosen on entries Nov 9 2025 – Jul 9 2026 (median of 7 start dates) and judged
on Jul 9 – Nov 8 2026 with a fresh $2,000, after a $7/lot commission assumption. One year of data
gives a single split, so treat the out-of-sample check as a screen, not proof.

The engine hooks the sweep uses (`entry_gate`, `stop_level_at`, `exit_signal`, `time_stop_bars` on
`run_bidask_backtest`) are off by default and do not change the default backtest. Nothing here
touches the shadow or broker path, and no orders are sent.

## 1-minute moving-average confluence (Task R7)

`reports/m1_confluence/` tests EMA/SMA/NWE-midline stacks on 1m, 5m, 15m and 1h as (a) a filter on the
default 15m entries and (b) standalone 1-minute entries, on the partial 1-minute cache (164 weekdays,
2025-11-10 to 2026-09-02) and on a full-year 5-minute proxy, plus an NWE band-multiplier sweep. No variant
beat the hour-block default out of sample; standalone 1-minute entries lost money after spread. Re-run
(Task R7b) on the finished 1-minute file (189 weekdays, 2025-11-10 to 2026-11-06; held-out 76 days from
2026-05-04): same conclusion. Results and assumptions: `reports/m1_confluence/README.md`.

## EMA grid on 5m and 15m (Task R8)

`reports/ema_grid/` screens 840 EMA rules (18 lengths from 8 to 1585 on 5m, 15m, 1h and 4h), 300 pairs,
72 EMA-score sizing schemes and 144 EMA pullback-entry settings against the 15m and 5m default, with a
permutation null, 7 tune and 7 held-out start dates, a 4-fold walk-forward and a NAS100 check. Nothing
passed. The 1h EMA 25/50 rule already in the bot is the EMA that matters (removing it cuts the full year
from +$2,953 to +$582 after $7/lot). No default change. Results and assumptions:
`reports/ema_grid/README.md`.
