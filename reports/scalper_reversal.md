# Scalper-reversal backtest (research only)

This is a historical simulation on Dukascopy XAUUSD bid/ask candles, not a GatesFX account
and not a forecast. A past result is not a prediction. The scalper is **off by default**
(`SCALPER_ENABLED_DEFAULT` is `False`) and this work does not send an order
or change the 15-minute engine default.

## Data and assumptions

- Instrument: XAUUSD CFD, Dukascopy bid/ask, 2025-11-09 through 2026-11-08.
- 5-minute file: `62911` tradable bars after dropping weekend-close and repeated no-trade quotes (not filled).
- 1-minute file: not available at run time. The 1-minute downloader is throttled and resumable (`scripts/download_dukascopy_m1.py`, cache under `data/dukascopy/m1_days`). This report uses 5-minute bid/ask, the finest complete real file on hand, for entry signals. 1-minute variants were not run. Prices were not invented.
- Contract (labelled assumption, not a GatesFX specification): 100 oz per 1.0 lot, 0.01 minimum lot, tick 0.01.
- Starting balance $2,000, 3.5% risk per trade, 10% daily cap, 27% trailing halt (same as the 15-minute reports).
- Fills at the bar's own bid/ask. Round-turn commission is tested at $0, $3.5 and $7 per lot. Slippage is tested at $0, $0.10 and $0.20 per fill (entry and exit, against the trader).
- Entry-bar stop: if the entry bar already reaches the stop, the trade is booked as a loss (`stop_out`).
- Band-touch entries use the same explicit intrabar snapshot rule as the 15-minute engine. HyperTrend flips are known only after the bar closes (new entries fill at the next open; reversals close at that bid/ask close, then open the opposite side).
- Release skip (0/+15 minutes around scheduled US releases) is on, matching the current 15-minute default.
- Same-bar stop and target: the stop is booked (conservative).

## Declared grid

Primary grid (session = London/NY, max 20 trades/day, $7/lot, $0 slippage):

- entry: `touch_5m`, `flip_5m` (1-minute entries omitted; see data note)
- take-profit: 0.3, 0.5, 1.0 × ATR of the entry timeframe
- stop: 0.5, 1.0 × ATR
- reverse on HyperTrend flip / opposite band: on or off

Declared primary variant count: **24**
(ran 24). Session `all` / unlimited trades-per-day and the cost/slippage grid are follow-up passes on leading variants, not part of this cartesian product.

Nominated (not adopted) scalper settings: `touch_5m_tp0.5_sl1_rev_london_ny_max20_slip0` — kept off by default regardless of the numbers below.

## 15-minute default (reference)

Current engine default under the realistic test, $7/lot round-turn, $2,000 start.
Earlier reports quoted about +$528 after fees, 35 trades/month, 17.7% max drawdown; this run is reproduced on the same file and rules.

| Trades/mo | Trades/day | Win rate | Avg win | Avg loss | Avg R | PF | Before commission | After $7/lot | Cost share of gross | Max DD | Worst loss | Halted |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 33.69 | 1.46 | 0.6658 | 26.75 | -49.40 | 0.073 | 1.08 | 593.54 | 528.30 | 0.1099 | 16.86 | -270.78 | no |

Full months profitable after costs: 7 of 11; typical month 26.14; worst month -149.15.

## Primary scalper grid ($7/lot, $0 slippage)

Top 10 by net P&L after $7/lot (backtest only):

| Variant | Trades/mo | Trades/day | WR | Avg win | Avg loss | Avg R | PF | Before comm. | After $7 | Cost share | Max DD % | Worst loss | Halted at |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| flip_5m_tp1_sl0.5_norev_london_ny_max20_slip0 | 3.00 | 0.13 | 0.3056 | 146.82 | -73.69 | -0.096 | 0.877 | -138.30 | -227.34 | 0.6438 | 28.50 | -88.87 | 2025-12-10T09:05:00+00:00 |
| flip_5m_tp1_sl0.5_rev_london_ny_max20_slip0 | 3.09 | 0.134 | 0.2973 | 142.82 | -71.73 | -0.126 | 0.842 | -205.95 | -293.94 | 0.4272 | 28.34 | -85.24 | 2025-12-10T09:05:00+00:00 |
| flip_5m_tp0.3_sl0.5_rev_london_ny_max20_slip0 | 3.50 | 0.152 | 0.4048 | 79.47 | -68.84 | -0.148 | 0.785 | -274.88 | -369.87 | 0.3456 | 29.43 | -82.49 | 2025-12-12T18:20:00+00:00 |
| flip_5m_tp0.3_sl0.5_norev_london_ny_max20_slip0 | 3.50 | 0.152 | 0.4048 | 79.47 | -68.84 | -0.148 | 0.785 | -274.88 | -369.87 | 0.3456 | 29.43 | -82.49 | 2025-12-12T18:20:00+00:00 |
| flip_5m_tp0.5_sl0.5_rev_london_ny_max20_slip0 | 3.59 | 0.155 | 0.3721 | 93.94 | -69.46 | -0.146 | 0.801 | -273.39 | -372.30 | 0.3618 | 28.98 | -83.43 | 2025-12-15T12:50:00+00:00 |
| flip_5m_tp0.5_sl0.5_norev_london_ny_max20_slip0 | 3.59 | 0.155 | 0.3721 | 93.94 | -69.46 | -0.146 | 0.801 | -273.39 | -372.30 | 0.3618 | 28.98 | -83.43 | 2025-12-15T12:50:00+00:00 |
| flip_5m_tp0.3_sl1_rev_london_ny_max20_slip0 | 4.75 | 0.206 | 0.5789 | 38.33 | -69.94 | -0.101 | 0.754 | -345.93 | -413.62 | 0.1957 | 28.34 | -78.20 | 2025-12-22T14:25:00+00:00 |
| flip_5m_tp1_sl1_norev_london_ny_max20_slip0 | 3.00 | 0.13 | 0.4167 | 65.89 | -67.18 | -0.173 | 0.701 | -379.93 | -422.49 | 0.112 | 27.74 | -74.70 | 2025-12-10T09:05:00+00:00 |
| flip_5m_tp0.3_sl1_norev_london_ny_max20_slip0 | 4.50 | 0.195 | 0.5556 | 40.56 | -69.11 | -0.119 | 0.734 | -377.64 | -441.69 | 0.1696 | 29.13 | -78.20 | 2025-12-22T12:10:00+00:00 |
| flip_5m_tp0.5_sl1_norev_london_ny_max20_slip0 | 4.42 | 0.191 | 0.5094 | 47.25 | -66.72 | -0.128 | 0.735 | -398.69 | -459.03 | 0.1513 | 27.45 | -74.70 | 2025-12-21T23:00:00+00:00 |

Every primary variant tripped the 27% trailing halt, most within the first weeks of the sample,
so trades/month is not a full-year frequency.

Best after $7/lot in this grid: `flip_5m_tp1_sl0.5_norev_london_ny_max20_slip0` at -227.34 (drawdown 28.5%, trades/month 3.0, halted at 2025-12-10T09:05:00+00:00).
Primary variants with net P&L after $7/lot above zero and not halted: 0 of 24.

No primary variant was profitable after $7/lot under this realistic test.
Across the primary grid the median gross P&L per trade (after the bid/ask spread, before the $7/lot commission) was about $-11.71. On a 0.01 lot (1 oz) that is a very small average move; the $7/lot round-turn is $0.07 per 0.01 lot, and 0.10–0.20 USD of slippage is the same size as many of these targets (0.3–1.0 × 5-minute ATR is often only a few dollars). When the typical trade does not clear that cost, more frequent entries raise turnover, not net P&L. The 15-minute default's after-cost backtest result was 528.3.

## Nominated scalper (still off by default)

| Trades/mo | Trades/day | WR | Avg R | PF | Before comm. | After $7 | Cost share | Max DD % | Halted at | H1 after $7 | H2 after $7 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 3.00 | 0.13 | 0.4722 | -0.265 | 0.451 | -536.34 | -557.41 | 0.0393 | 27.87 | 2025-11-21T12:35:00+00:00 | -557.41 | -450.18 |

### Monthly distribution (exit month, UTC, after $7/lot)

The nominated settings halted at 2025-11-21 12:35 UTC (07:35 AM America/New_York), so there are no complete calendar months of results.

### First / second half and seven start dates (after $7/lot, $0 slippage)

- H1 (entries 2025-11-09 to 2026-05-10): -557.41
- H2 (entries 2026-05-10 to 2026-11-08): -450.18
- Seven start dates (offsets [0, 10, 20, 30, 40, 50, 60] days): [-557.41, -530.96, -529.0, -547.84, -478.31, -432.94, -376.62]

## Session and daily-cap extras

Leading primary variants re-run with session = all and with an unlimited daily cap. One all-session setting (`flip_5m`, TP 1.0 × ATR, stop 0.5 × ATR, no reverse) was +$9.15 after $7/lot, but it still tripped the 27% halt on 2025-12-08 10:25 UTC (05:25 AM America/New_York) after 46 trades. That is not a passing result under the adoption rule.

| Variant | After $7 | Trades/mo | WR | Avg R | Max DD % | Halted |
|---|---|---|---|---|---|---|
| flip_5m_tp1_sl0.5_norev_all_max20_slip0 | 9.15 | 3.84 | 0.3478 | 0.022 | 27.12 | yes |
| flip_5m_tp1_sl0.5_norev_london_ny_maxunl_slip0 | -227.34 | 3.00 | 0.3056 | -0.096 | 28.50 | yes |
| flip_5m_tp1_sl0.5_norev_all_maxunl_slip0 | 9.15 | 3.84 | 0.3478 | 0.022 | 27.12 | yes |
| flip_5m_tp1_sl0.5_rev_all_max20_slip0 | -74.15 | 4.84 | 0.3103 | -0.001 | 27.26 | yes |
| flip_5m_tp1_sl0.5_rev_london_ny_maxunl_slip0 | -293.94 | 3.09 | 0.2973 | -0.126 | 28.34 | yes |
| flip_5m_tp1_sl0.5_rev_all_maxunl_slip0 | -74.15 | 4.84 | 0.3103 | -0.001 | 27.26 | yes |
| flip_5m_tp0.3_sl0.5_rev_all_max20_slip0 | -354.86 | 3.92 | 0.4255 | -0.111 | 27.12 | yes |
| flip_5m_tp0.3_sl0.5_rev_london_ny_maxunl_slip0 | -369.87 | 3.50 | 0.4048 | -0.148 | 29.43 | yes |
| flip_5m_tp0.3_sl0.5_rev_all_maxunl_slip0 | -354.86 | 3.92 | 0.4255 | -0.111 | 27.12 | yes |

## Cost and slippage sensitivity

Round-turn commission $0 / $3.5 / $7 and slippage $0 / $0.10 / $0.20 on leading variants and the nominated settings.
Spread is already in the bid/ask fills; “before commission” is not a mid-to-mid figure.

| Variant | Comm./lot | Slippage | After costs | Before comm. | Commission $ | Cost share | Trades/mo | Avg R | Max DD % |
|---|---|---|---|---|---|---|---|---|---|
| touch_5m_tp0.5_sl1_rev_london_ny_max20_slip0 | 0.0 | 0.0 | -577.81 | -577.81 | 0.0 | 0.0 | 3.34 | -0.251 | 28.89 |
| touch_5m_tp0.5_sl1_rev_london_ny_max20_slip0.1 | 0.0 | 0.1 | -572.15 | -572.15 | 0.0 | 0.0 | 3.25 | -0.261 | 28.61 |
| touch_5m_tp0.5_sl1_rev_london_ny_max20_slip0.2 | 0.0 | 0.2 | -548.40 | -548.40 | 0.0 | 0.0 | 3.00 | -0.255 | 27.42 |
| touch_5m_tp0.5_sl1_rev_london_ny_max20_slip0 | 3.50 | 0.0 | -585.00 | -573.31 | 11.69 | 0.0204 | 3.34 | -0.257 | 29.25 |
| touch_5m_tp0.5_sl1_rev_london_ny_max20_slip0.1 | 3.50 | 0.1 | -542.59 | -532.41 | 10.19 | 0.0191 | 2.92 | -0.268 | 27.13 |
| touch_5m_tp0.5_sl1_rev_london_ny_max20_slip0.2 | 3.50 | 0.2 | -576.25 | -571.67 | 4.58 | 0.008 | 1.17 | -0.703 | 28.81 |
| touch_5m_tp0.5_sl1_rev_london_ny_max20_slip0 | 7.00 | 0.0 | -557.41 | -536.34 | 21.07 | 0.0393 | 3.00 | -0.265 | 27.87 |
| touch_5m_tp0.5_sl1_rev_london_ny_max20_slip0.1 | 7.00 | 0.1 | -552.78 | -532.41 | 20.37 | 0.0383 | 2.92 | -0.274 | 27.64 |
| touch_5m_tp0.5_sl1_rev_london_ny_max20_slip0.2 | 7.00 | 0.2 | -550.07 | -528.86 | 21.21 | 0.0401 | 3.00 | -0.259 | 27.50 |
| flip_5m_tp1_sl0.5_norev_london_ny_max20_slip0 | 0.0 | 0.0 | -193.12 | -193.12 | 0.0 | 0.0 | 3.09 | -0.079 | 28.00 |
| flip_5m_tp1_sl0.5_norev_london_ny_max20_slip0.1 | 0.0 | 0.1 | -206.97 | -206.97 | 0.0 | 0.0 | 2.42 | -0.111 | 27.42 |
| flip_5m_tp1_sl0.5_norev_london_ny_max20_slip0.2 | 0.0 | 0.2 | -346.62 | -346.62 | 0.0 | 0.0 | 2.25 | -0.201 | 27.48 |
| flip_5m_tp1_sl0.5_norev_london_ny_max20_slip0 | 3.50 | 0.0 | -187.14 | -142.13 | 45.01 | 0.3167 | 3.00 | -0.078 | 27.19 |
| flip_5m_tp1_sl0.5_norev_london_ny_max20_slip0.1 | 3.50 | 0.1 | -234.66 | -200.71 | 33.95 | 0.1691 | 2.42 | -0.129 | 27.91 |
| flip_5m_tp1_sl0.5_norev_london_ny_max20_slip0.2 | 3.50 | 0.2 | -366.11 | -337.58 | 28.52 | 0.0845 | 2.25 | -0.218 | 28.04 |
| flip_5m_tp1_sl0.5_norev_london_ny_max20_slip0 | 7.00 | 0.0 | -227.34 | -138.30 | 89.04 | 0.6438 | 3.00 | -0.096 | 28.50 |
| flip_5m_tp1_sl0.5_norev_london_ny_max20_slip0.1 | 7.00 | 0.1 | -264.58 | -197.10 | 67.48 | 0.3424 | 2.42 | -0.147 | 28.83 |
| flip_5m_tp1_sl0.5_norev_london_ny_max20_slip0.2 | 7.00 | 0.2 | -362.31 | -305.75 | 56.56 | 0.185 | 2.25 | -0.217 | 27.60 |
| flip_5m_tp1_sl0.5_rev_london_ny_max20_slip0 | 0.0 | 0.0 | -210.00 | -210.00 | 0.0 | 0.0 | 4.00 | -0.053 | 27.07 |
| flip_5m_tp1_sl0.5_rev_london_ny_max20_slip0.1 | 0.0 | 0.1 | -282.95 | -282.95 | 0.0 | 0.0 | 2.50 | -0.148 | 27.36 |
| flip_5m_tp1_sl0.5_rev_london_ny_max20_slip0.2 | 0.0 | 0.2 | -348.09 | -348.09 | 0.0 | 0.0 | 2.25 | -0.207 | 27.18 |
| flip_5m_tp1_sl0.5_rev_london_ny_max20_slip0 | 3.50 | 0.0 | -262.34 | -217.99 | 44.34 | 0.2034 | 3.09 | -0.108 | 27.35 |
| flip_5m_tp1_sl0.5_rev_london_ny_max20_slip0.1 | 3.50 | 0.1 | -313.33 | -279.55 | 33.77 | 0.1208 | 2.50 | -0.166 | 28.13 |
| flip_5m_tp1_sl0.5_rev_london_ny_max20_slip0.2 | 3.50 | 0.2 | -370.15 | -342.92 | 27.23 | 0.0794 | 2.25 | -0.224 | 27.89 |
| flip_5m_tp1_sl0.5_rev_london_ny_max20_slip0 | 7.00 | 0.0 | -293.94 | -205.95 | 87.99 | 0.4272 | 3.09 | -0.126 | 28.34 |
| flip_5m_tp1_sl0.5_rev_london_ny_max20_slip0.1 | 7.00 | 0.1 | -331.51 | -264.38 | 67.13 | 0.2539 | 2.50 | -0.183 | 28.67 |
| flip_5m_tp1_sl0.5_rev_london_ny_max20_slip0.2 | 7.00 | 0.2 | -397.21 | -343.10 | 54.11 | 0.1577 | 2.25 | -0.24 | 28.84 |
| flip_5m_tp0.3_sl0.5_rev_london_ny_max20_slip0 | 0.0 | 0.0 | -115.12 | -115.12 | 0.0 | 0.0 | 4.09 | -0.026 | 27.01 |
| flip_5m_tp0.3_sl0.5_rev_london_ny_max20_slip0.1 | 0.0 | 0.1 | -374.46 | -374.46 | 0.0 | 0.0 | 3.42 | -0.154 | 28.06 |
| flip_5m_tp0.3_sl0.5_rev_london_ny_max20_slip0.2 | 0.0 | 0.2 | -438.24 | -438.24 | 0.0 | 0.0 | 3.00 | -0.214 | 27.73 |
| flip_5m_tp0.3_sl0.5_rev_london_ny_max20_slip0 | 3.50 | 0.0 | -327.37 | -279.17 | 48.20 | 0.1727 | 3.50 | -0.13 | 28.73 |
| flip_5m_tp0.3_sl0.5_rev_london_ny_max20_slip0.1 | 3.50 | 0.1 | -409.87 | -364.13 | 45.74 | 0.1256 | 3.42 | -0.172 | 28.80 |
| flip_5m_tp0.3_sl0.5_rev_london_ny_max20_slip0.2 | 3.50 | 0.2 | -441.61 | -407.17 | 34.44 | 0.0846 | 2.67 | -0.247 | 27.77 |
| flip_5m_tp0.3_sl0.5_rev_london_ny_max20_slip0 | 7.00 | 0.0 | -369.87 | -274.88 | 94.99 | 0.3456 | 3.50 | -0.148 | 29.43 |
| flip_5m_tp0.3_sl0.5_rev_london_ny_max20_slip0.1 | 7.00 | 0.1 | -438.73 | -348.29 | 90.44 | 0.2597 | 3.42 | -0.19 | 29.18 |
| flip_5m_tp0.3_sl0.5_rev_london_ny_max20_slip0.2 | 7.00 | 0.2 | -482.73 | -415.04 | 67.69 | 0.1631 | 2.67 | -0.265 | 29.49 |

## Reading the result

Under this realistic bid/ask test with $7/lot, no primary scalper variant was profitable. The best after-cost result was `flip_5m_tp1_sl0.5_norev_london_ny_max20_slip0` at -227.34 (drawdown 28.5%, 3.0 trades/month). The current 15-minute default backtest was 528.3 after $7/lot, 33.69 trades/month, 16.86% max drawdown. The nominated scalper `touch_5m_tp0.5_sl1_rev_london_ny_max20_slip0` was -557.41 after $7/lot. 1-minute variants were not run because a complete real 1-minute bid/ask file was not available.

A viable fast version would need an average move after the bid/ask spread that is larger than the commission plus slippage per trade, with a stop that is not routinely hit inside the same entry bar, and enough trades that stay clear of the 27% halt. Tight targets on a 1-minute or 5-minute XAUUSD spread often fail that test; that is a cost-versus-move problem, not a missing filter.

The scalper stays an opt-in research module. Nothing here arms the broker.
