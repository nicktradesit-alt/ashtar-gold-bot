# NAS100 CFD backtest of the current default (research)

Backtest research only. No orders were sent and no broker was contacted. 
This is a historical simulation on Dukascopy bid/ask candles, not a GatesFX or TradeLocker result, 
and not a forecast. A past path is not a prediction.

## Conditions (aligned with `reports/config_comparison.md`)

- Data: real Dukascopy bid/ask, requested window Nov 9 2025 – Nov 8 2026 UTC.
- Starting balance: $2,000.
- Accounting: `entry_bar_breach="stop_out"`.
- Costs: $0, and a **$7/lot round-turn commission assumption** (charged $3.50 per side per lot) 
on top of the file's own bid/ask spread. Index CFDs are often spread-only; the $7/lot figure is used 
so this file can be ranked against the gold comparison, not because it is a verified index-CFD fee.
- Year split for H1/H2: May 10 2026 00:00 UTC. H1 and H2 figures below are after the $7/lot assumption.
- 7 start dates: entries begin 0, 10, 20, 30, 40, 50 and 60 days after Nov 9 2025; the median uses the $7/lot full-window run at each start.
- Monthly stats use the 11 full UTC exit months Dec 2025 – Oct 2026.
- Trades/month = closed trades in the full window divided by 11.99.
- Strategy (every run unless a session variant says otherwise): current engine default — near-touch 0.15×ATR, 
E4 on closed 1h EMAs, band mult 2.5, counter-trend half, 3.5% risk, 27% halt, half-risk on, 1h+4h bias, 
release skip all-releases 0/+15 min.

## Assumed NAS100 CFD specs (not broker metadata)

These are **research assumptions** for a Nasdaq 100 index CFD (brokers list this as NAS100, US100, USTEC and similar). 
They are not GatesFX, TradeLocker or Dukascopy live-account metadata and must be replaced by the broker's 
instrument specification before any demo or live use. This is a CFD, not a futures contract.

| Input | Repo research default (`nas100_assumption()`) | Sensitivity |
|---|---|---|
| Contract size | 1.0 lot = $1 per index point | same |
| Minimum lot / lot step | 0.1 / 0.1 | 0.01 / 0.01 |
| Tick size (tick cost per lot) | 0.1 ($0.10) | 0.01 ($0.01) |
| Leverage | 1:20 | 1:100 |

The repo default (0.1 lot, 1:20) is the labelled nas100_assumption() already in the tree. The 0.01 lot / 1:100 row, and that spec limited to US cash hours, are sensitivity / session checks.

## Data

- Gold: `https://datafeed.dukascopy.com/datafeed/XAUUSD`. M5 bars in file: 92448; 15-minute bars used: 20968; 
bid close 3870.37–5530.40; 
median 15-minute spread 0.67. First bar 2025-11-09T23:00:00+00:00, last bar 2026-11-08T23:45:00+00:00.
- NAS100 (USATECHIDXUSD): `https://datafeed.dukascopy.com/datafeed/USATECHIDXUSD`. M5 bars in file: 105120; 15-minute bars used: 22710; 
bid close 22830.81–31360.75; 
median 15-minute spread 1.172 (p90 1.514, max 33.454). 
Download errors remaining: 0; unexpected gaps recorded by the downloader: 0. 
First bar 2025-11-09T23:00:00+00:00, last bar 2026-11-08T23:45:00+00:00.
- Weekend-close and repeated no-trade quotes were dropped and left as gaps, not filled. Incomplete 5-minute buckets were dropped. 
NAS100 prices were scaled by 1000, the same factor verified on XAUUSD and recorded in the meta file.

## Headline comparison

P&L columns are the backtest's net result after the stated commission assumption. Spread is already in the bid/ask path in every row. 
`Starts > gold $7` is the number of the 7 start dates where that row's $7 P&L beats `gold-current-default` at the same start.

| Config | Trades/mo | WR | Profit $0 | Profit $7 | Max DD | Halted | PF | Avg R | Worst loss | Mo. median $7 | Worst month $7 | % profitable months $7 | H1 $7 | H2 $7 | 7-start median $7 | Starts > gold $7 |
|---|---:|---:|---:|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `gold-current-default` | 33.7 | 66.6% | +$813.40 | +$528.30 | 16.9% | no | 1.079 | 0.073 | $-270.78 | +$26.14 | $-149.15 | 63.6% | +$154.51 | +$742.55 | +$528.30 | — |
| `nas100-current-default` | 5.9 | 21.1% | $-275.83 | $-284.84 | 27.3% | yes | 0.793 | -0.136 | $-81.57 | $0.00 | $-320.44 | 9.1% | $-284.84 | $-329.12 | $-388.18 | 0 |
| `nas100-spec-0.01-lev100` | 12.3 | 57.1% | +$1,410.87 | $-338.30 | 27.1% | yes | 0.844 | -0.084 | $-97.95 | $0.00 | $-370.01 | 9.1% | $-338.30 | $-2.25 | $-360.28 | 0 |
| `nas100-rth-9:30-16:00` | 3.5 | 21.4% | $-35.61 | $-87.98 | 27.9% | yes | 0.907 | -0.286 | $-88.15 | $0.00 | $-228.01 | 9.1% | $-87.98 | +$487.44 | $-308.08 | 1 |
| `nas100-skip-930-1030` | 4.3 | 21.6% | $-400.35 | $-404.60 | 27.5% | yes | 0.498 | -0.225 | $-64.68 | $0.00 | $-216.13 | 0.0% | $-404.60 | $-309.06 | $-404.60 | 0 |
| `nas100-rth-skip-930-1000` | 2.8 | 18.2% | $-250.43 | $-260.93 | 27.5% | yes | 0.512 | -0.389 | $-75.46 | $0.00 | $-168.73 | 0.0% | $-260.93 | $-288.93 | $-335.36 | 0 |
| `nas100-spec-0.01-lev100-rth` | 25.2 | 69.2% | +$3,132.91 | +$424.98 | 24.0% | no | 1.099 | 0.091 | $-101.60 | +$19.83 | $-337.16 | 63.6% | +$165.39 | +$899.93 | +$312.08 | 1 |

On this one-year backtest, gold `current-default` made +$528.30 after the $7/lot assumption (33.7 trades/month, max DD 16.9%). 
NAS100 `nas100-current-default` (repo research spec, 0.1 lot, 1:20) made $-284.84 after the same $7/lot assumption (5.9 trades/month, max DD 27.3%, halted). It is not eligible under the config-comparison rule (drawdown <= 27% and not halted).

The only NAS100 row that meets that eligibility rule in this file is `nas100-spec-0.01-lev100-rth` (0.01 lot, 1:100, US cash hours 9:30-16:00 ET): +$424.98 after $7/lot, 25.2 trades/month, max DD 24.0%, halted=no, so it is eligible. Both halves were positive after $7/lot. That is still below gold `current-default` on the same $7/lot footing. The cash-hours filter was added after looking at the same year's hour-of-entry breakdown on the 0.01-lot $0 run, so it is a same-sample observation, not an adopted default.

## Monthly distribution (exit month, UTC)

### Gold current default, assumed $7/lot

Median full month (Dec 2025–Oct 2026), assumed $7/lot: +$26.14 (worst $-149.15, best +$469.28); 63.6% of those months had positive P&L in this backtest.

| Month (exit, UTC) | Trades | P&L | Start equity | Month % |
|---|---:|---:|---:|---:|
| 2025-11 | 3 | +$81.34 | +$2,000.00 | 4.07% |
| 2025-12 | 62 | $-121.52 | +$2,081.34 | -5.84% |
| 2026-01 | 44 | +$204.49 | +$1,959.82 | 10.43% |
| 2026-02 | 29 | +$129.15 | +$2,164.31 | 5.97% |
| 2026-03 | 32 | +$13.65 | +$2,293.46 | 0.60% |
| 2026-04 | 29 | +$26.14 | +$2,307.11 | 1.13% |
| 2026-05 | 37 | $-149.15 | +$2,333.25 | -6.39% |
| 2026-06 | 32 | +$92.02 | +$2,184.10 | 4.21% |
| 2026-07 | 36 | $-82.67 | +$2,276.12 | -3.63% |
| 2026-08 | 27 | +$172.04 | +$2,193.44 | 7.84% |
| 2026-09 | 35 | +$469.28 | +$2,365.49 | 19.84% |
| 2026-10 | 26 | $-56.44 | +$2,834.76 | -1.99% |
| 2026-11 | 12 | $-250.02 | +$2,778.32 | -9.00% |

### NAS100 current default (repo research spec), assumed $7/lot

Median full month (Dec 2025–Oct 2026), assumed $7/lot: $0.00 (worst $-320.44, best +$151.69); 9.1% of those months had positive P&L in this backtest.

| Month (exit, UTC) | Trades | P&L | Start equity | Month % |
|---|---:|---:|---:|---:|
| 2025-11 | 2 | +$61.93 | +$2,000.00 | 3.10% |
| 2025-12 | 16 | $-160.17 | +$2,061.93 | -7.77% |
| 2026-01 | 18 | +$151.69 | +$1,901.76 | 7.98% |
| 2026-02 | 27 | $-320.44 | +$2,053.45 | -15.60% |
| 2026-03 | 8 | $-17.85 | +$1,733.02 | -1.03% |
| 2026-04 | 0 | $0.00 | +$1,715.16 | 0.00% |
| 2026-05 | 0 | $0.00 | +$1,715.16 | 0.00% |
| 2026-06 | 0 | $0.00 | +$1,715.16 | 0.00% |
| 2026-07 | 0 | $0.00 | +$1,715.16 | 0.00% |
| 2026-08 | 0 | $0.00 | +$1,715.16 | 0.00% |
| 2026-09 | 0 | $0.00 | +$1,715.16 | 0.00% |
| 2026-10 | 0 | $0.00 | +$1,715.16 | 0.00% |

### NAS100 current default (repo research spec), $0 commission

Median full month (Dec 2025–Oct 2026), $0 commission: $0.00 (worst $-292.95, best +$117.37); 9.1% of those months had positive P&L in this backtest.

| Month (exit, UTC) | Trades | P&L | Start equity | Month % |
|---|---:|---:|---:|---:|
| 2025-11 | 2 | +$66.13 | +$2,000.00 | 3.31% |
| 2025-12 | 16 | $-111.70 | +$2,066.13 | -5.41% |
| 2026-01 | 18 | +$117.37 | +$1,954.43 | 6.01% |
| 2026-02 | 27 | $-292.95 | +$2,071.80 | -14.14% |
| 2026-03 | 30 | $-54.67 | +$1,778.85 | -3.07% |
| 2026-04 | 0 | $0.00 | +$1,724.17 | 0.00% |
| 2026-05 | 0 | $0.00 | +$1,724.17 | 0.00% |
| 2026-06 | 0 | $0.00 | +$1,724.17 | 0.00% |
| 2026-07 | 0 | $0.00 | +$1,724.17 | 0.00% |
| 2026-08 | 0 | $0.00 | +$1,724.17 | 0.00% |
| 2026-09 | 0 | $0.00 | +$1,724.17 | 0.00% |
| 2026-10 | 0 | $0.00 | +$1,724.17 | 0.00% |

### NAS100 0.01 lot / 1:100 / RTH, assumed $7/lot

Median full month (Dec 2025–Oct 2026), assumed $7/lot: +$19.83 (worst $-337.16, best +$724.56); 63.6% of those months had positive P&L in this backtest.

| Month (exit, UTC) | Trades | P&L | Start equity | Month % |
|---|---:|---:|---:|---:|
| 2025-11 | 2 | $-13.13 | +$2,000.00 | -0.66% |
| 2025-12 | 31 | +$724.56 | +$1,986.87 | 36.47% |
| 2026-01 | 14 | $-337.16 | +$2,711.43 | -12.43% |
| 2026-02 | 35 | $-237.03 | +$2,374.27 | -9.98% |
| 2026-03 | 30 | $-63.63 | +$2,137.25 | -2.98% |
| 2026-04 | 26 | +$84.93 | +$2,073.61 | 4.10% |
| 2026-05 | 26 | +$88.77 | +$2,158.54 | 4.11% |
| 2026-06 | 35 | +$7.06 | +$2,247.31 | 0.31% |
| 2026-07 | 28 | +$19.83 | +$2,254.37 | 0.88% |
| 2026-08 | 20 | +$199.53 | +$2,274.20 | 8.77% |
| 2026-09 | 30 | $-113.29 | +$2,473.73 | -4.58% |
| 2026-10 | 20 | +$160.05 | +$2,360.44 | 6.78% |
| 2026-11 | 5 | $-95.50 | +$2,520.48 | -3.79% |

## Seven start dates (P&L after assumed $7/lot)

### Gold current default

| Start (days after Nov 9 2025) | Trades | Win rate | P&L $7 | Max DD | PF | Avg R | Worst loss | Halted |
|---:|---:|---:|---:|---:|---:|---:|---:|:---:|
| 0 | 404 | 66.6% | +$528.30 | 16.9% | 1.079 | 0.073 | $-270.78 | no |
| 10 | 404 | 66.6% | +$528.30 | 16.9% | 1.079 | 0.073 | $-270.78 | no |
| 20 | 284 | 64.8% | $-31.31 | 20.5% | 0.991 | 0.042 | $-79.07 | no |
| 30 | 386 | 67.1% | +$517.34 | 16.6% | 1.081 | 0.076 | $-270.78 | no |
| 40 | 366 | 66.9% | +$523.36 | 16.6% | 1.085 | 0.071 | $-270.78 | no |
| 50 | 372 | 68.0% | +$894.48 | 17.9% | 1.139 | 0.082 | $-338.47 | no |
| 60 | 348 | 68.4% | +$688.46 | 17.7% | 1.117 | 0.094 | $-338.47 | no |

### NAS100 current default (repo research spec)

| Start (days after Nov 9 2025) | Trades | Win rate | P&L $7 | Max DD | PF | Avg R | Worst loss | Halted |
|---:|---:|---:|---:|---:|---:|---:|---:|:---:|
| 0 | 71 | 21.1% | $-284.84 | 27.3% | 0.793 | -0.136 | $-81.57 | yes |
| 10 | 71 | 21.1% | $-284.84 | 27.3% | 0.793 | -0.136 | $-81.57 | yes |
| 20 | 60 | 16.7% | $-399.41 | 27.2% | 0.608 | -0.288 | $-64.68 | yes |
| 30 | 66 | 19.7% | $-509.80 | 27.4% | 0.621 | -0.205 | $-72.29 | yes |
| 40 | 54 | 18.5% | $-479.25 | 27.4% | 0.576 | -0.200 | $-74.16 | yes |
| 50 | 48 | 18.8% | $-388.18 | 27.1% | 0.615 | -0.153 | $-74.16 | yes |
| 60 | 50 | 22.0% | $-355.31 | 27.1% | 0.696 | -0.175 | $-77.26 | yes |

### NAS100 sensitivity (0.01 lot, 1:100, tick 0.01)

| Start (days after Nov 9 2025) | Trades | Win rate | P&L $7 | Max DD | PF | Avg R | Worst loss | Halted |
|---:|---:|---:|---:|---:|---:|---:|---:|:---:|
| 0 | 147 | 57.1% | $-338.30 | 27.1% | 0.844 | -0.084 | $-97.95 | yes |
| 10 | 147 | 57.1% | $-338.30 | 27.1% | 0.844 | -0.084 | $-97.95 | yes |
| 20 | 145 | 57.2% | $-303.03 | 27.1% | 0.861 | -0.078 | $-100.12 | yes |
| 30 | 127 | 56.7% | $-360.28 | 27.2% | 0.794 | -0.094 | $-96.50 | yes |
| 40 | 72 | 48.6% | $-468.23 | 27.2% | 0.537 | -0.203 | $-83.07 | yes |
| 50 | 109 | 55.0% | $-391.78 | 27.1% | 0.723 | -0.117 | $-94.68 | yes |
| 60 | 109 | 56.9% | $-467.07 | 27.1% | 0.637 | -0.148 | $-69.53 | yes |

### NAS100 0.01 lot / 1:100 / RTH

| Start (days after Nov 9 2025) | Trades | Win rate | P&L $7 | Max DD | PF | Avg R | Worst loss | Halted |
|---:|---:|---:|---:|---:|---:|---:|---:|:---:|
| 0 | 302 | 69.2% | +$424.98 | 24.0% | 1.099 | 0.091 | $-101.60 | no |
| 10 | 302 | 69.2% | +$424.98 | 24.0% | 1.099 | 0.091 | $-101.60 | no |
| 20 | 299 | 69.2% | +$889.60 | 24.2% | 1.190 | 0.094 | $-109.02 | no |
| 30 | 288 | 69.1% | +$209.77 | 24.1% | 1.055 | 0.091 | $-93.44 | no |
| 40 | 273 | 67.8% | +$271.82 | 24.0% | 1.080 | 0.063 | $-85.54 | no |
| 50 | 271 | 67.5% | $-126.50 | 22.5% | 0.961 | 0.059 | $-80.09 | no |
| 60 | 264 | 68.2% | +$312.08 | 22.1% | 1.093 | 0.062 | $-87.22 | no |

## Session variants and assumed-spec sensitivity

US cash hours are 9:30–16:00 America/New_York. The cash open, including the window through 10:30 ET, 
is a common volatility burst for this index. Session variants only block new entries; indicators still see every bar. 
The engine default is unchanged.

The repo-default $0 hour table is truncated because that run halted in March 2026. The more complete breakdown below is `nas100-spec-0.01-lev100` at $0 commission (the run that finished the year). Cash hours 9:30-16:00 ET were the strongest cluster on that same-year sample, which is why the RTH variant was tested.

| Hour ET | Trades | P&L | Win rate |
|---:|---:|---:|---:|
| 00 | 4 | $-209.69 | 25.0% |
| 01 | 8 | $-108.10 | 50.0% |
| 02 | 4 | $-104.57 | 50.0% |
| 03 | 17 | $-79.53 | 58.8% |
| 04 | 14 | $-199.57 | 35.7% |
| 05 | 8 | +$79.78 | 50.0% |
| 06 | 8 | +$141.48 | 62.5% |
| 07 | 11 | +$66.32 | 54.5% |
| 08 | 19 | +$111.90 | 52.6% |
| 09 | 87 | +$785.89 | 65.5% |
| 10 | 91 | +$850.88 | 68.1% |
| 11 | 50 | +$358.18 | 74.0% |
| 12 | 23 | +$8.13 | 65.2% |
| 13 | 20 | $-40.97 | 70.0% |
| 14 | 16 | +$130.02 | 75.0% |
| 15 | 24 | +$347.08 | 83.3% |
| 16 | 6 | +$68.01 | 83.3% |
| 18 | 29 | $-173.83 | 58.6% |
| 19 | 11 | +$14.00 | 63.6% |
| 20 | 14 | +$96.43 | 71.4% |
| 21 | 12 | $-334.07 | 25.0% |
| 22 | 6 | $-333.12 | 16.7% |
| 23 | 6 | $-63.78 | 50.0% |

## Caveats

This is a historical simulation on Dukascopy bid/ask candles, not a GatesFX or TradeLocker account and not a forecast. NAS100 contract size, lot step, minimum lot, tick value and leverage are ASSUMED CFD specifications, to be replaced by broker instrument metadata. The instrument is a CFD, not a futures contract. Commission figures are assumed; index CFDs are often spread-only and the file already includes bid/ask spread. A past result is not a prediction.

One year of data. The seven start dates overlap, so they test path noise rather than independent samples. 
Same-bar stop and target resolution is conservative (the stop is booked when both are inside the bar). 
The release calendar is the listed US releases already used on gold. 
A $7/lot cash commission is a much larger fraction of a $1-per-point NAS100 CFD trade than of a 100 oz gold lot of the same dollar risk, because the NAS100 lot size in the backtest is typically larger. 
Raw Dukascopy day files are not in git.

JSON for this write-up: `reports/nas100_backtest.json`. Runner: `reports/run_nas100_comparison.py`.
