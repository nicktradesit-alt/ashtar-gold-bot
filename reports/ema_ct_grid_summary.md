# EMA / counter-trend / band-mult / timeframe grid (offline, Dukascopy XAUUSD, $2,000, Nov 9 2025 - Nov 8 2026)
Script: reports/run_ema_ct_grid.py -> reports/ema_ct_grid.json (print with reports/print_ema_ct.py)
Engine options added to run_bidask_backtest (defaults unchanged): band_mult, counter_trend {skip,half},
counter_trend_risk_scale, ema_mode {none,E1,E2,E3}, ema_source {entry,1h}, ema_near_atr. Tests: tests/test_ema_counter_trend_options.py
Engine backup before edit: reports/historical_backtest.py.bak_pre_ema_ct
Baseline reproduced exactly: 15m/m3/ct-skip/none 3.5%/25%/half = 162 trades, +$1,248.63, 21.9% DD, PF 1.34.
Best by profit (DD<=25%, not halted): 15m/m2.5/ct-half/E2-1h +$2,371 (18.8% DD) - but independent 2nd-half restart -$23.
Best that is positive in both independent halves: 15m/m2.5/ct-half/E1-1h +$1,256 (20.7% DD), H1 +$1,160, H2 +$109.
Baseline H2 restart: -$276. Nearly every variant was weaker May-Nov 2026.
