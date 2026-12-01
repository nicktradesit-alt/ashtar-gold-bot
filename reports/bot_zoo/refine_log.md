
## Round 1 (2026-11-30 22:56 UTC)

- **nwe_risk_2pct**: 21 neighbours tried on the first half
  - nwe_risk_2pct~atr_multiple=2.5: H1 172.04, H2 -190.81 (H2 P/L per drawdown -0.73 vs parent 1.30) (parent H2 385.53), DD 14.67% -> not kept
  - nwe_risk_2pct~mode=1h: H1 185.79, H2 481.39 (H2 P/L per drawdown 1.32 vs parent 1.30) (parent H2 385.53), DD 12.76% -> KEPT
  - nwe_risk_2pct~band_mult=3.0: H1 156.11, H2 -224.7 (H2 P/L per drawdown -0.95 vs parent 1.30) (parent H2 385.53), DD 15.78% -> not kept
  - nwe_risk_2pct~atr_multiple=1.5: H1 200.23, H2 -101.75 (H2 P/L per drawdown -0.50 vs parent 1.30) (parent H2 385.53), DD 17.07% -> not kept
- **default_1h4h**: 18 neighbours tried on the first half
  - default_1h4h~target_scale=0.8: H1 413.96, H2 174.61 (H2 P/L per drawdown 0.31 vs parent 0.77) (parent H2 373.79), DD 18.14% -> not kept
  - default_1h4h~band_mult=2.0: H1 449.41, H2 -217.81 (H2 P/L per drawdown -0.73 vs parent 0.77) (parent H2 373.79), DD 27.07% -> not kept
  - default_1h4h~near_touch_atr=0.2: H1 249.53, H2 450.67 (H2 P/L per drawdown 0.88 vs parent 0.77) (parent H2 373.79), DD 16.8% -> KEPT
  - default_1h4h~band_mult=3.0: H1 177.52, H2 -147.73 (H2 P/L per drawdown -0.64 vs parent 0.77) (parent H2 373.79), DD 19.29% -> not kept
- **nwe_htf_agree**: 21 neighbours tried on the first half
  - nwe_htf_agree~atr_multiple=2.5: H1 244.9, H2 -124.43 (H2 P/L per drawdown -0.41 vs parent 0.52) (parent H2 273.18), DD 22.78% -> not kept
  - nwe_htf_agree~breakeven_at=0.0: H1 243.06, H2 273.18 (H2 P/L per drawdown 0.52 vs parent 0.52) (parent H2 273.18), DD 18.85% -> not kept
  - nwe_htf_agree~counter_trend=half: H1 243.06, H2 273.18 (H2 P/L per drawdown 0.52 vs parent 0.52) (parent H2 273.18), DD 18.85% -> not kept
  - nwe_htf_agree~mode=1h: H1 243.06, H2 273.18 (H2 P/L per drawdown 0.52 vs parent 0.52) (parent H2 273.18), DD 18.85% -> not kept
- **ht_flip_1h4h**: 1 neighbours tried on the first half
  - ht_flip_1h4h~htf_mode=1h: H1 -510.72, H2 0 (H2 P/L per drawdown 0.00 vs parent -0.26) (parent H2 -93.88), DD 28.59% -> not kept
- **ht_flip_1h4h_flip_exit**: 2 neighbours tried on the first half
  - ht_flip_1h4h_flip_exit~htf_mode=None: H1 -516.02, H2 0 (H2 P/L per drawdown 0.00 vs parent -1.00) (parent H2 -26.82), DD 47.24% -> not kept
  - ht_flip_1h4h_flip_exit~htf_mode=1h: H1 -506.34, H2 0 (H2 P/L per drawdown 0.00 vs parent -1.00) (parent H2 -26.82), DD 44.03% -> not kept
- **ht_flip_unfiltered**: 2 neighbours tried on the first half
  - ht_flip_unfiltered~exit_on_opposite_flip=True: H1 -516.02, H2 0 (H2 P/L per drawdown 0.00 vs parent 0.00) (parent H2 0), DD 47.24% -> not kept
  - ht_flip_unfiltered~htf_mode=1h: H1 -510.72, H2 0 (H2 P/L per drawdown 0.00 vs parent 0.00) (parent H2 0), DD 28.59% -> not kept


## Round 2 (2026-11-30 22:58 UTC)

- **nwe_risk_2pct~mode=1h**: 20 neighbours tried on the first half
  - nwe_risk_2pct~mode=1h~atr_multiple=2.5: H1 252.11, H2 119.33 (H2 P/L per drawdown 0.44 vs parent 1.32) (parent H2 481.39), DD 11.22% -> not kept
  - nwe_risk_2pct~mode=1h~band_mult=2.0: H1 537.96, H2 428.94 (H2 P/L per drawdown 1.00 vs parent 1.32) (parent H2 481.39), DD 15.14% -> not kept
  - nwe_risk_2pct~mode=1h~atr_multiple=1.5: H1 449.19, H2 -240.76 (H2 P/L per drawdown -0.47 vs parent 1.32) (parent H2 481.39), DD 20.01% -> not kept
  - nwe_risk_2pct~mode=1h~atr_multiple=3.0: H1 117.02, H2 -46.26 (H2 P/L per drawdown -0.17 vs parent 1.32) (parent H2 481.39), DD 11.86% -> not kept
- **default_1h4h~near_touch_atr=0.2**: 20 neighbours tried on the first half
  - default_1h4h~near_touch_atr=0.2~mode=1h: H1 550.61, H2 1764.08 (H2 P/L per drawdown 2.18 vs parent 0.88) (parent H2 450.67), DD 17.17% -> KEPT
  - default_1h4h~near_touch_atr=0.2~mode=1h+2h: H1 476.73, H2 297.69 (H2 P/L per drawdown 0.44 vs parent 0.88) (parent H2 450.67), DD 21.14% -> not kept
  - default_1h4h~near_touch_atr=0.2~breakeven_at=0.6: H1 545.31, H2 382.95 (H2 P/L per drawdown 0.61 vs parent 0.88) (parent H2 450.67), DD 17.9% -> not kept
  - default_1h4h~near_touch_atr=0.2~target_scale=0.8: H1 364.75, H2 -43.11 (H2 P/L per drawdown -0.08 vs parent 0.88) (parent H2 450.67), DD 18.96% -> not kept
- **default_1h**: 17 neighbours tried on the first half
  - default_1h~target_scale=1.2: H1 412.74, H2 1506.46 (H2 P/L per drawdown 1.96 vs parent 1.42) (parent H2 770.5), DD 17.3% -> KEPT
  - default_1h~atr_multiple=2.5: H1 317.6, H2 -167.47 (H2 P/L per drawdown -0.52 vs parent 1.42) (parent H2 770.5), DD 21.74% -> not kept
  - default_1h~near_touch_atr=0.25: H1 290.0, H2 716.15 (H2 P/L per drawdown 1.00 vs parent 1.42) (parent H2 770.5), DD 21.15% -> not kept
  - default_1h~atr_multiple=3.0: H1 204.48, H2 -135.16 (H2 P/L per drawdown -0.44 vs parent 1.42) (parent H2 770.5), DD 21.06% -> not kept
- **ht_flip_1h4h**: 1 neighbours tried on the first half
  - ht_flip_1h4h~htf_mode=1h: H1 -510.72, H2 0 (H2 P/L per drawdown 0.00 vs parent -0.26) (parent H2 -93.88), DD 28.59% -> not kept
- **ht_flip_1h4h_flip_exit**: 2 neighbours tried on the first half
  - ht_flip_1h4h_flip_exit~htf_mode=None: H1 -516.02, H2 0 (H2 P/L per drawdown 0.00 vs parent -1.00) (parent H2 -26.82), DD 47.24% -> not kept
  - ht_flip_1h4h_flip_exit~htf_mode=1h: H1 -506.34, H2 0 (H2 P/L per drawdown 0.00 vs parent -1.00) (parent H2 -26.82), DD 44.03% -> not kept
- **ht_flip_unfiltered**: 2 neighbours tried on the first half
  - ht_flip_unfiltered~exit_on_opposite_flip=True: H1 -516.02, H2 0 (H2 P/L per drawdown 0.00 vs parent 0.00) (parent H2 0), DD 47.24% -> not kept
  - ht_flip_unfiltered~htf_mode=1h: H1 -510.72, H2 0 (H2 P/L per drawdown 0.00 vs parent 0.00) (parent H2 0), DD 28.59% -> not kept


## Round 3 (2026-11-30 23:00 UTC)

- **default_1h4h~near_touch_atr=0.2~mode=1h**: 19 neighbours tried on the first half
  - default_1h4h~near_touch_atr=0.2~mode=1h~breakeven_at=0.0: H1 550.61, H2 1764.08 (H2 P/L per drawdown 2.18 vs parent 2.18) (parent H2 1764.08), DD 17.17% -> not kept
  - default_1h4h~near_touch_atr=0.2~mode=1h~counter_trend=half: H1 550.61, H2 1764.08 (H2 P/L per drawdown 2.18 vs parent 2.18) (parent H2 1764.08), DD 17.17% -> not kept
  - default_1h4h~near_touch_atr=0.2~mode=1h~mode=1h+2h: H1 476.73, H2 297.69 (H2 P/L per drawdown 0.44 vs parent 2.18) (parent H2 1764.08), DD 21.14% -> not kept
  - default_1h4h~near_touch_atr=0.2~mode=1h~counter_trend=skip: H1 421.98, H2 496.09 (H2 P/L per drawdown 0.87 vs parent 2.18) (parent H2 1764.08), DD 17.92% -> not kept
- **default_1h~target_scale=1.2**: 19 neighbours tried on the first half
  - default_1h~target_scale=1.2~band_mult=3.0: H1 488.3, H2 -229.05 (H2 P/L per drawdown -0.73 vs parent 1.96) (parent H2 1506.46), DD 21.02% -> not kept
  - default_1h~target_scale=1.2~counter_trend=skip: H1 369.91, H2 1333.15 (H2 P/L per drawdown 1.79 vs parent 1.96) (parent H2 1506.46), DD 17.81% -> not kept
  - default_1h~target_scale=1.2~breakeven_at=0.0: H1 412.74, H2 1506.46 (H2 P/L per drawdown 1.96 vs parent 1.96) (parent H2 1506.46), DD 17.3% -> not kept
  - default_1h~target_scale=1.2~counter_trend=half: H1 412.74, H2 1506.46 (H2 P/L per drawdown 1.96 vs parent 1.96) (parent H2 1506.46), DD 17.3% -> not kept
- **nwe_risk_2pct~mode=1h**: 20 neighbours tried on the first half
  - nwe_risk_2pct~mode=1h~atr_multiple=2.5: H1 252.11, H2 119.33 (H2 P/L per drawdown 0.44 vs parent 1.32) (parent H2 481.39), DD 11.22% -> not kept
  - nwe_risk_2pct~mode=1h~band_mult=2.0: H1 537.96, H2 428.94 (H2 P/L per drawdown 1.00 vs parent 1.32) (parent H2 481.39), DD 15.14% -> not kept
  - nwe_risk_2pct~mode=1h~atr_multiple=1.5: H1 449.19, H2 -240.76 (H2 P/L per drawdown -0.47 vs parent 1.32) (parent H2 481.39), DD 20.01% -> not kept
  - nwe_risk_2pct~mode=1h~atr_multiple=3.0: H1 117.02, H2 -46.26 (H2 P/L per drawdown -0.17 vs parent 1.32) (parent H2 481.39), DD 11.86% -> not kept
- **ht_flip_1h4h**: 1 neighbours tried on the first half
  - ht_flip_1h4h~htf_mode=1h: H1 -510.72, H2 0 (H2 P/L per drawdown 0.00 vs parent -0.26) (parent H2 -93.88), DD 28.59% -> not kept
- **ht_flip_1h4h_flip_exit**: 2 neighbours tried on the first half
  - ht_flip_1h4h_flip_exit~htf_mode=None: H1 -516.02, H2 0 (H2 P/L per drawdown 0.00 vs parent -1.00) (parent H2 -26.82), DD 47.24% -> not kept
  - ht_flip_1h4h_flip_exit~htf_mode=1h: H1 -506.34, H2 0 (H2 P/L per drawdown 0.00 vs parent -1.00) (parent H2 -26.82), DD 44.03% -> not kept
- **ht_flip_unfiltered**: 2 neighbours tried on the first half
  - ht_flip_unfiltered~exit_on_opposite_flip=True: H1 -516.02, H2 0 (H2 P/L per drawdown 0.00 vs parent 0.00) (parent H2 0), DD 47.24% -> not kept
  - ht_flip_unfiltered~htf_mode=1h: H1 -510.72, H2 0 (H2 P/L per drawdown 0.00 vs parent 0.00) (parent H2 0), DD 28.59% -> not kept
- Nothing passed this round.

## Round 1 (2026-12-01 03:45 UTC)

- **default_1h4h~near_touch_atr=0.2**: 19 neighbours tried on the first half
  - default_1h4h~near_touch_atr=0.2~target_scale=0.8: H1 870.5, H2 1805.85 (H2 P/L per drawdown 1.66 vs parent 2.15) (parent H2 2343.53), DD 19.24% -> not kept
  - default_1h4h~near_touch_atr=0.2~breakeven_at=0.0: H1 886.24, H2 2343.53 (H2 P/L per drawdown 2.15 vs parent 2.15) (parent H2 2343.53), DD 18.71% -> not kept
  - default_1h4h~near_touch_atr=0.2~counter_trend=half: H1 886.24, H2 2343.53 (H2 P/L per drawdown 2.15 vs parent 2.15) (parent H2 2343.53), DD 18.71% -> not kept
- **default_1h4h**: 17 neighbours tried on the first half
  - default_1h4h~atr_multiple=2.5: H1 959.98, H2 35.14 (H2 P/L per drawdown 0.06 vs parent 2.16) (parent H2 2222.88), DD 17.47% -> not kept
  - default_1h4h~target_scale=0.8: H1 903.09, H2 1966.84 (H2 P/L per drawdown 1.67 vs parent 2.16) (parent H2 2222.88), DD 19.86% -> not kept
  - default_1h4h~breakeven_at=0.0: H1 730.59, H2 2222.88 (H2 P/L per drawdown 2.16 vs parent 2.16) (parent H2 2222.88), DD 18.77% -> not kept
- **hft_15_5_wide_stop**: 18 neighbours tried on the first half
  - hft_15_5_wide_stop~reward_risk=2.0: H1 -319.85, H2 0 (H2 P/L per drawdown 0.00 vs parent 0.00) (parent H2 0), DD 20.05% -> not kept
  - hft_15_5_wide_stop~structure=(15,): H1 -323.31, H2 0 (H2 P/L per drawdown 0.00 vs parent 0.00) (parent H2 0), DD 20.02% -> not kept
  - hft_15_5_wide_stop~stop_atr=3.5: H1 -300.05, H2 -35.6 (H2 P/L per drawdown -1.00 vs parent 0.00) (parent H2 0), DD 20.19% -> not kept
- **hft_15_5_rr2**: 17 neighbours tried on the first half
  - hft_15_5_rr2~reward_risk=2.5: H1 -318.4, H2 0 (H2 P/L per drawdown 0.00 vs parent 0.00) (parent H2 0), DD 20.07% -> not kept
  - hft_15_5_rr2~stop_atr=2.5: H1 -319.85, H2 0 (H2 P/L per drawdown 0.00 vs parent 0.00) (parent H2 0), DD 20.05% -> not kept
  - hft_15_5_rr2~stop_atr=2.0: H1 -331.55, H2 0 (H2 P/L per drawdown 0.00 vs parent 0.00) (parent H2 0), DD 20.1% -> not kept
- **ht_flip_1h4h**: 1 neighbours tried on the first half
  - ht_flip_1h4h~htf_mode=1h: H1 -510.72, H2 0 (H2 P/L per drawdown 0.00 vs parent -0.26) (parent H2 -93.88), DD 28.59% -> not kept
- **ht_flip_1h4h_flip_exit**: 2 neighbours tried on the first half
  - ht_flip_1h4h_flip_exit~htf_mode=None: H1 -516.02, H2 0 (H2 P/L per drawdown 0.00 vs parent -1.00) (parent H2 -26.82), DD 47.24% -> not kept
  - ht_flip_1h4h_flip_exit~htf_mode=1h: H1 -506.34, H2 0 (H2 P/L per drawdown 0.00 vs parent -1.00) (parent H2 -26.82), DD 44.03% -> not kept
- Nothing passed this round.
