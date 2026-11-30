# NAS100 all-config comparison (realistic backtest)

Backtest research only. No orders were sent and no broker was contacted.
Every figure below is a one-year historical simulation, not a forecast and not a live result.

## Conditions (identical to the gold comparison, except the instrument and its assumed CFD specs)

- Instrument / data: real Dukascopy USATECHIDXUSD (Nasdaq 100 CFD) bid/ask, requested window Nov 9 2025 – Nov 8 2026 UTC.
- Bars used: 105120 raw M5 bars, 68140 after dropping the weekend close and repeated no-trade quotes, aggregated to 22710 15-minute bars.
- Starting balance: $2,000.
- Accounting: `entry_bar_breach="stop_out"` (if the entry bar already reaches the stop, the trade is booked as a loss at the stop).
- Costs: $0, and a **$7/lot round-turn commission assumption** (charged $3.50 per side per lot) on top of the file's own bid/ask spread. Index CFDs are often spread-only; this commission is an assumption, not a GatesFX fee schedule.
- Each of the 36 unique pinned gold-bot configs keeps its own risk fraction, halt, filters and other settings. `release-all-0/+15` is an alias of `current-default` and is omitted from ranks.
- Daily loss cap: 10% of equity at the start of each UTC day (a new entry is skipped if its stop would use more than the remainder).
- Year split for H1/H2: May 10 2026 00:00 UTC. H1 and H2 figures below are after the $7/lot assumption.
- 7 start dates: entries begin 0, 10, 20, 30, 40, 50 and 60 days after Nov 9 2025; the median uses the $7/lot full-window run at each start.
- Monthly stats use the 11 full UTC exit months Dec 2025 – Oct 2026 (Nov 2025 and Nov 2026 are partial and are excluded from the median / worst / % profitable figures).
- Trades/month = closed trades in the full window divided by 11.99.

## Assumed NAS100 CFD specifications

These are research assumptions, **not** GatesFX or TradeLocker instrument metadata, and must not be used to size a live order. Brokers differ. Confirm the real contract with `ashtar preflight --market nasdaq` before any live work.

| Field | Repo spec | Sensitivity spec |
|---|---|---|
| Id | `repo-0.1-lev20` | `sens-0.01-lev100` |
| Dollars per index point per 1.0 lot | $1 | $1 |
| Minimum lot / lot step | 0.1 / 0.1 | 0.01 / 0.01 |
| Leverage | 1:20 | 1:100 |
| Tick size (tick cost per lot) | 0.1 ($0.10) | 0.01 ($0.01) |

## Cash-hours filter (in-sample)

The US cash-hours filter (9:30–16:00 America/New_York) was chosen after a same-year hour-of-entry breakdown in the PR #11 NAS100 study. It is an in-sample observation on this same Nov 9 2025 – Nov 8 2026 window, not an out-of-sample or adopted default.

## Ranking rules

- **Overall (this study):** highest full-window backtest profit after the $7/lot assumption, among config × spec × session rows with peak drawdown ≤ 27% and not halted.
- Alias rows and the scalper are omitted from this rank (the scalper is reported separately).
- These are one-year backtest ranks on this file, not a forecast and not a live result.

## Overall NAS100 winner on this backtest

**`near-0.2-E4`** on the 0.01 lot / 1:100 assumption, US cash hours (in-sample), was first among eligible rows, with backtest profit after $7/lot of +$1,221.92 (win rate 69.6%, 26.4 trades/month, max DD 23.0%, avg R 0.097, 72.7% of full months profitable after $7/lot).

This winning row uses the in-sample cash-hours filter described above. It is not adopted as a default.

This study does **not** change the engine default, and it does not arm Nasdaq trading.

## Top 10 eligible NAS100 configs (ranked by backtest profit after $7/lot)

| Rank | Config | Spec | Session | Trades/mo | WR | Profit $0 | Profit $7 | Max DD | Halted | PF | Avg R | Worst loss | Mo. median $7 | Worst month $7 | % profitable months $7 | H1 $7 | H2 $7 | 7-start median $7 |
|---:|---|---|---|---:|---:|---:|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | `near-0.2-E4` | 0.01 lot / 1:100 | US cash hours (in-sample) | 26.4 | 69.6% | +$2,191.84 | +$1,221.92 | 23.0% | no | 1.229 | 0.097 | $-120.76 | +$86.91 | $-340.15 | 72.7% | +$300.83 | +$581.48 | +$1,030.76 |
| 2 | `release-high-15/+60` | 0.01 lot / 1:100 | US cash hours (in-sample) | 24.6 | 69.2% | +$2,278 | +$1,159.40 | 24.8% | no | 1.245 | 0.085 | $-119.08 | +$73.47 | $-344.60 | 72.7% | +$182.42 | +$639.89 | +$914.86 |
| 3 | `release-all-15/+60` | 0.01 lot / 1:100 | US cash hours (in-sample) | 24.3 | 69.4% | +$1,623.35 | +$753.21 | 21.7% | no | 1.179 | 0.079 | $-103.99 | +$84.45 | $-315.38 | 63.6% | +$68.03 | +$558.81 | +$662.81 |
| 4 | `release-all-15/+30` | 0.01 lot / 1:100 | US cash hours (in-sample) | 25.1 | 69.1% | +$2,997.37 | +$672.87 | 24.0% | no | 1.147 | 0.085 | $-101.60 | +$75.61 | $-337.16 | 54.5% | +$166.12 | +$446.44 | +$299.55 |
| 5 | `near-0.1-E4` | 0.01 lot / 1:100 | US cash hours (in-sample) | 24.5 | 69.4% | +$2,249.59 | +$671.02 | 22.2% | no | 1.162 | 0.089 | $-100.63 | +$63.56 | $-291.45 | 63.6% | $-90.42 | +$615.51 | +$654.43 |
| 6 | `current+partial-50pct-at-0.5` | 0.01 lot / 1:100 | US cash hours (in-sample) | 25.2 | 69.2% | +$2,247.78 | +$625.68 | 23.8% | no | 1.162 | 0.071 | $-100.45 | +$57.03 | $-314.30 | 72.7% | +$107.28 | +$723.09 | +$449.05 |
| 7 | `m2.5-ct-half-E2-30m` | 0.01 lot / 1:100 | US cash hours (in-sample) | 16.3 | 69.9% | +$1,840.79 | +$605.59 | 16.2% | no | 1.163 | 0.106 | $-95.60 | +$31.81 | $-113.23 | 63.6% | +$168.01 | +$443.29 | +$691.10 |
| 8 | `release-all-30/+90` | 0.01 lot / 1:100 | US cash hours (in-sample) | 21.9 | 69.8% | +$1,646.04 | +$553.96 | 19.0% | no | 1.141 | 0.084 | $-100.12 | +$34.88 | $-268.80 | 54.5% | +$287.60 | +$596.32 | +$553.96 |
| 9 | `current-default` | 0.01 lot / 1:100 | US cash hours (in-sample) | 25.2 | 69.2% | +$3,132.91 | +$424.98 | 24.0% | no | 1.099 | 0.091 | $-101.60 | +$19.83 | $-337.16 | 63.6% | +$165.39 | +$899.93 | +$312.08 |
| 10 | `release-high-0/+15` | 0.01 lot / 1:100 | US cash hours (in-sample) | 25.2 | 69.2% | +$3,132.91 | +$424.98 | 24.0% | no | 1.099 | 0.091 | $-101.60 | +$19.83 | $-337.16 | 63.6% | +$165.39 | +$899.93 | +$312.08 |

29 of 144 unique config × spec × session rows were eligible (not halted, max DD ≤ 27%). 36 unique strategy configs were tested, each on two assumed specs and two sessions. Alias rows are omitted.

### Eligible counts by spec and session

| Spec | Session | Eligible | Tested (unique configs) |
|---|---|---:|---:|
| 0.1 lot / 1:20 | all hours | 0 | 36 |
| 0.1 lot / 1:20 | US cash hours (in-sample) | 2 | 36 |
| 0.01 lot / 1:100 | all hours | 0 | 36 |
| 0.01 lot / 1:100 | US cash hours (in-sample) | 27 | 36 |

No all-hours NAS100 row was eligible on this file (every all-hours run halted or exceeded the 27% drawdown cap). Only two rows on the repo 0.1 lot / 1:20 assumption were eligible, both cash-hours and both below the top of the 0.01 lot / 1:100 cash-hours list. Every top-10 row uses the in-sample cash-hours filter and the sensitivity spec.

## Gold vs NAS100 (top eligible rows)

Gold figures are the already-published one-year backtests from `reports/config_comparison.md` (same window, stop_out, $2,000 start, $7/lot assumption, gold contract-size assumption). NAS100 figures are from this run, under the assumed CFD specs above. The two markets are not interchangeable.

| Market | Rank | Config | Spec | Session | Profit $7 | Trades/mo | WR | Max DD | Avg R | % profitable months $7 | 7-start median $7 |
|---|---:|---|---|---|---:|---:|---:|---:|---:|---:|---:|
| Gold | 1 | `current-default` | gold 100 oz / 1:100 | all hours | +$528.30 | 33.7 | 66.6% | 16.9% | 0.073 | 63.6% | +$528.30 |
| Gold | 2 | `near-0.2-E4` | gold 100 oz / 1:100 | all hours | +$465.39 | 36.7 | 66.1% | 17.8% | 0.060 | 63.6% | +$822.15 |
| Gold | 3 | `release-high-15/+60` | gold 100 oz / 1:100 | all hours | +$413.12 | 33.0 | 66.4% | 17.7% | 0.073 | 63.6% | +$414.80 |
| Gold | 4 | `ny-flow-open15` | gold 100 oz / 1:100 | all hours | +$294.67 | 25.8 | 64.1% | 25.5% | 0.036 | 54.5% | +$151.64 |
| Gold | 5 | `orig-default-mult3-1h+4h` | gold 100 oz / 1:100 | all hours | +$141.26 | 13.4 | 62.7% | 24.3% | 0.027 | 72.7% | +$36.41 |
| NAS100 | 1 | `near-0.2-E4` | 0.01 lot / 1:100 | US cash hours (in-sample) | +$1,221.92 | 26.4 | 69.6% | 23.0% | 0.097 | 72.7% | +$1,030.76 |
| NAS100 | 2 | `release-high-15/+60` | 0.01 lot / 1:100 | US cash hours (in-sample) | +$1,159.40 | 24.6 | 69.2% | 24.8% | 0.085 | 72.7% | +$914.86 |
| NAS100 | 3 | `release-all-15/+60` | 0.01 lot / 1:100 | US cash hours (in-sample) | +$753.21 | 24.3 | 69.4% | 21.7% | 0.079 | 63.6% | +$662.81 |
| NAS100 | 4 | `release-all-15/+30` | 0.01 lot / 1:100 | US cash hours (in-sample) | +$672.87 | 25.1 | 69.1% | 24.0% | 0.085 | 54.5% | +$299.55 |
| NAS100 | 5 | `near-0.1-E4` | 0.01 lot / 1:100 | US cash hours (in-sample) | +$671.02 | 24.5 | 69.4% | 22.2% | 0.089 | 63.6% | +$654.43 |

On this one-year file, the top gold config (`current-default`) backtested at +$528.30 after $7/lot with 16.9% max DD. The top NAS100 row (`near-0.2-E4`, 0.01 lot / 1:100, US cash hours (in-sample)) backtested at +$1,221.92 after $7/lot with 23.0% max DD. These are backtest ranks, not a forecast.

## Combined portfolio (gold current default + best eligible NAS100)

Two independent books are added at trade exit times. Each book uses its own starting balance and its own 27% halt. This is not shared-margin sizing, not a live portfolio, and not a forecast.

| Book | Start | Gold $7 P&L | NAS100 $7 P&L | Combined $7 P&L | Combined max DD | Combined trades |
|---|---:|---:|---:|---:|---:|---:|
| Split $1,000 / $1,000 | +$2,000 | $-154.79 | +$606.32 | +$451.54 | 15.7% | 447 |
| Side-by-side $2,000 books (combined start $4,000) | +$4,000 | +$528.30 | +$1,221.92 | +$1,750.22 | 10.6% | 720 |

Split-book monthly stats after $7/lot (11 full months): median $-3.86, worst $-144.55, 45.5% of months profitable in this backtest.

The $1,000 gold book is not a linear half of the $2,000 gold book: minimum-lot sizing changed the trade count (131 vs 404) and the $7/lot P&L ($-154.79 vs +$528.30). Read the split-book row with that in mind. The side-by-side $2,000 books are the cleaner same-size diversification check.

Monthly P&L correlation (gold current-default vs the NAS100 leg, $7/lot, 11 full months) was -0.292 on this file.

The NAS100 leg is `near-0.2-E4` on 0.01 lot / 1:100, US cash hours (in-sample). That leg uses the in-sample cash-hours filter.

## Scalper (published best gold variant, run on NAS100)

The published best gold scalper from PR #10 is `flip_5m_tp1_sl0.5_norev_london_ny_max20_slip0`. It is a separate, off-by-default module. It was run on NAS100 5-minute bars under both assumed specs, with its original London/NY session. The scalper has no US cash-hours session mode, so an RTH variant was not invented here.

| Spec | Trades/mo | WR | Profit $0 | Profit $7 | Max DD | Halted | PF | Avg R | Worst loss | Mo. median $7 | Worst month $7 | % profitable months $7 | H1 $7 | H2 $7 | 7-start median $7 | Eligible |
|---|---:|---:|---:|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 0.1 lot / 1:20 | 1.8 | 14.3% | $-535.72 | $-588.02 | 29.4% | yes (2025-11-21) | 0.173 | -0.963 | $-56.86 | $0.00 | $0.00 | 0.0% | $-588.02 | $-544.09 | $-543.19 | no |
| 0.01 lot / 1:100 | 0.6 | 0.0% | $-578.21 | $-604.84 | 30.2% | yes (2025-11-14) | 0.000 | -1.554 | $-105.02 | $0.00 | $0.00 | 0.0% | $-604.84 | $-574.23 | $-552.85 | no |

## Full eligible NAS100 list

| Rank | Config | Spec | Session | Trades/mo | WR | Profit $0 | Profit $7 | Max DD | Halted | PF | Avg R | Worst loss | Mo. median $7 | Worst month $7 | % profitable months $7 | H1 $7 | H2 $7 | 7-start median $7 |
|---:|---|---|---|---:|---:|---:|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | `near-0.2-E4` | 0.01 lot / 1:100 | US cash hours (in-sample) | 26.4 | 69.6% | +$2,191.84 | +$1,221.92 | 23.0% | no | 1.229 | 0.097 | $-120.76 | +$86.91 | $-340.15 | 72.7% | +$300.83 | +$581.48 | +$1,030.76 |
| 2 | `release-high-15/+60` | 0.01 lot / 1:100 | US cash hours (in-sample) | 24.6 | 69.2% | +$2,278 | +$1,159.40 | 24.8% | no | 1.245 | 0.085 | $-119.08 | +$73.47 | $-344.60 | 72.7% | +$182.42 | +$639.89 | +$914.86 |
| 3 | `release-all-15/+60` | 0.01 lot / 1:100 | US cash hours (in-sample) | 24.3 | 69.4% | +$1,623.35 | +$753.21 | 21.7% | no | 1.179 | 0.079 | $-103.99 | +$84.45 | $-315.38 | 63.6% | +$68.03 | +$558.81 | +$662.81 |
| 4 | `release-all-15/+30` | 0.01 lot / 1:100 | US cash hours (in-sample) | 25.1 | 69.1% | +$2,997.37 | +$672.87 | 24.0% | no | 1.147 | 0.085 | $-101.60 | +$75.61 | $-337.16 | 54.5% | +$166.12 | +$446.44 | +$299.55 |
| 5 | `near-0.1-E4` | 0.01 lot / 1:100 | US cash hours (in-sample) | 24.5 | 69.4% | +$2,249.59 | +$671.02 | 22.2% | no | 1.162 | 0.089 | $-100.63 | +$63.56 | $-291.45 | 63.6% | $-90.42 | +$615.51 | +$654.43 |
| 6 | `current+partial-50pct-at-0.5` | 0.01 lot / 1:100 | US cash hours (in-sample) | 25.2 | 69.2% | +$2,247.78 | +$625.68 | 23.8% | no | 1.162 | 0.071 | $-100.45 | +$57.03 | $-314.30 | 72.7% | +$107.28 | +$723.09 | +$449.05 |
| 7 | `m2.5-ct-half-E2-30m` | 0.01 lot / 1:100 | US cash hours (in-sample) | 16.3 | 69.9% | +$1,840.79 | +$605.59 | 16.2% | no | 1.163 | 0.106 | $-95.60 | +$31.81 | $-113.23 | 63.6% | +$168.01 | +$443.29 | +$691.10 |
| 8 | `release-all-30/+90` | 0.01 lot / 1:100 | US cash hours (in-sample) | 21.9 | 69.8% | +$1,646.04 | +$553.96 | 19.0% | no | 1.141 | 0.084 | $-100.12 | +$34.88 | $-268.80 | 54.5% | +$287.60 | +$596.32 | +$553.96 |
| 9 | `current-default` | 0.01 lot / 1:100 | US cash hours (in-sample) | 25.2 | 69.2% | +$3,132.91 | +$424.98 | 24.0% | no | 1.099 | 0.091 | $-101.60 | +$19.83 | $-337.16 | 63.6% | +$165.39 | +$899.93 | +$312.08 |
| 10 | `release-high-0/+15` | 0.01 lot / 1:100 | US cash hours (in-sample) | 25.2 | 69.2% | +$3,132.91 | +$424.98 | 24.0% | no | 1.099 | 0.091 | $-101.60 | +$19.83 | $-337.16 | 63.6% | +$165.39 | +$899.93 | +$312.08 |
| 11 | `near-0.15-E4` | 0.01 lot / 1:100 | US cash hours (in-sample) | 25.4 | 68.8% | +$2,205.09 | +$276.03 | 24.0% | no | 1.067 | 0.081 | $-97.89 | +$27.64 | $-326.18 | 54.5% | +$84.52 | +$567.77 | +$237.25 |
| 12 | `risk-equity-ma20` | 0.1 lot / 1:20 | US cash hours (in-sample) | 10.7 | 28.9% | +$367.78 | +$265.71 | 25.5% | no | 1.100 | 0.028 | $-108.94 | $-41.00 | $-159.59 | 36.4% | +$335.03 | $-95.43 | $-192.31 |
| 13 | `risk-add-after-loss` | 0.01 lot / 1:100 | US cash hours (in-sample) | 18.6 | 67.3% | +$693.08 | +$211.92 | 21.8% | no | 1.058 | 0.055 | $-107.26 | +$88.04 | $-180.14 | 63.6% | $-81.15 | +$80.20 | +$211.92 |
| 14 | `partial-50pct-at-0.5` | 0.01 lot / 1:100 | US cash hours (in-sample) | 25.4 | 68.8% | +$1,839 | +$173.57 | 24.0% | no | 1.053 | 0.061 | $-96.41 | +$30.63 | $-307.69 | 63.6% | +$24.77 | +$537.18 | +$99.32 |
| 15 | `reg-vol-half-size` | 0.01 lot / 1:100 | US cash hours (in-sample) | 19.0 | 67.1% | +$773.73 | +$101.91 | 19.3% | no | 1.039 | 0.052 | $-83.13 | +$2.19 | $-165.88 | 54.5% | $-147.88 | +$7.99 | $-71.67 |
| 16 | `risk-half-after-2-losses` | 0.1 lot / 1:20 | US cash hours (in-sample) | 10.4 | 30.4% | +$570.18 | +$90.28 | 24.9% | no | 1.034 | 0.079 | $-108.94 | $-43.87 | $-213.31 | 36.4% | +$337.55 | $-76.22 | +$90.28 |
| 17 | `m2.5-ct-half-E2-1h` | 0.01 lot / 1:100 | US cash hours (in-sample) | 18.8 | 66.8% | +$653.55 | +$71.02 | 20.6% | no | 1.020 | 0.048 | $-85.81 | +$30.19 | $-169.76 | 63.6% | $-57.26 | $-233.84 | +$23.54 |
| 18 | `htf-dynamic-vol` | 0.01 lot / 1:100 | US cash hours (in-sample) | 20.4 | 66.0% | +$845.80 | +$43.06 | 25.8% | no | 1.013 | 0.033 | $-86.69 | +$7.04 | $-231.06 | 54.5% | $-99.91 | $-28.37 | +$43.06 |
| 19 | `risk-half-after-2-losses` | 0.01 lot / 1:100 | US cash hours (in-sample) | 19.3 | 66.7% | +$497.10 | $-49.81 | 20.4% | no | 0.984 | 0.044 | $-85.27 | $-9.25 | $-176.17 | 45.5% | $-72.28 | $-242.50 | $-49.81 |
| 20 | `ny-skip-930-1000` | 0.01 lot / 1:100 | US cash hours (in-sample) | 15.7 | 67.5% | +$65.82 | $-62.59 | 21.5% | no | 0.971 | 0.011 | $-86.88 | +$3.61 | $-216.78 | 63.6% | $-97.53 | $-153.63 | $-185.87 |
| 21 | `ny-skip-800-1000` | 0.01 lot / 1:100 | US cash hours (in-sample) | 15.7 | 67.5% | +$65.82 | $-62.59 | 21.5% | no | 0.971 | 0.011 | $-86.88 | +$3.61 | $-216.78 | 63.6% | $-97.53 | $-153.63 | $-185.87 |
| 22 | `ny-flow-1h` | 0.01 lot / 1:100 | US cash hours (in-sample) | 16.2 | 66.5% | +$738.52 | $-71.64 | 20.4% | no | 0.975 | 0.019 | $-89.02 | $-4.91 | $-156.70 | 45.5% | $-12.45 | $-269.05 | $-71.64 |
| 23 | `risk-equity-ma20` | 0.01 lot / 1:100 | US cash hours (in-sample) | 18.9 | 66.5% | $-2.88 | $-80.87 | 19.2% | no | 0.965 | 0.043 | $-86.88 | $-7.97 | $-166.85 | 45.5% | $-78.35 | $-261.45 | $-80.87 |
| 24 | `ny-flow-open15` | 0.01 lot / 1:100 | US cash hours (in-sample) | 13.9 | 67.7% | +$107.31 | $-81.35 | 19.0% | no | 0.962 | 0.006 | $-83.17 | +$12.54 | $-168.71 | 54.5% | $-89.25 | $-200.44 | $-115.94 |
| 25 | `reg-vol-skip-ct` | 0.01 lot / 1:100 | US cash hours (in-sample) | 15.6 | 65.8% | +$1,031.44 | $-110.49 | 19.7% | no | 0.965 | 0.046 | $-85.27 | $-5.53 | $-174.37 | 45.5% | $-115.18 | $-238.63 | $-83.56 |
| 26 | `m2.5-ct-half-E3-1h` | 0.01 lot / 1:100 | US cash hours (in-sample) | 18.7 | 66.5% | +$803.56 | $-121.43 | 21.7% | no | 0.961 | 0.035 | $-85.27 | $-4.07 | $-169.73 | 45.5% | $-74.99 | $-273.48 | $-71.54 |
| 27 | `orig-default-mult3-1h+4h` | 0.01 lot / 1:100 | US cash hours (in-sample) | 9.0 | 63.9% | +$183.03 | $-185.09 | 17.6% | no | 0.907 | -0.028 | $-57.90 | +$6.13 | $-164.75 | 54.5% | $-41.97 | $-131.65 | $-185.09 |
| 28 | `m2.5-ct-half-E1-1h` | 0.01 lot / 1:100 | US cash hours (in-sample) | 17.4 | 63.2% | +$172.81 | $-186.55 | 21.0% | no | 0.936 | -0.002 | $-83.66 | $-44.77 | $-141.28 | 45.5% | $-90.78 | $-304.87 | $-211.42 |
| 29 | `m2.5-ct-half-E2-15m` | 0.01 lot / 1:100 | US cash hours (in-sample) | 15.0 | 61.1% | +$212.83 | $-321.95 | 25.2% | no | 0.824 | -0.037 | $-77.20 | $-16.51 | $-211.79 | 36.4% | $-335.01 | $-91.64 | $-239.03 |

## Caveats

- Historical simulation on Dukascopy bid/ask candles, not a GatesFX or TradeLocker account and not a forecast.
- NAS100 contract size, lot step, minimum lot, tick value and leverage are assumed CFD specifications.
- The instrument is a CFD, not a futures contract.
- A past result is not a prediction. Nothing in this file arms the bot or changes the engine default.
- The US cash-hours filter (9:30–16:00 America/New_York) was chosen after a same-year hour-of-entry breakdown in the PR #11 NAS100 study. It is an in-sample observation on this same Nov 9 2025 – Nov 8 2026 window, not an out-of-sample or adopted default.

