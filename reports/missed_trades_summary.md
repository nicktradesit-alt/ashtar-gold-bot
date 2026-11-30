# Missed trades: where the profit is, and how to get more trades per month

Demo/backtest only. No broker was contacted, nothing was armed. Real Dukascopy XAUUSD bid/ask, Nov 9 2025 – Nov 8 2026, $2,000 start,
Dukascopy costs. "$7" = extra $7/lot round-turn commission. H1/H2 = separate $2,000 restarts split at 2026-05-10.
Raw outputs: `missed_trades_diag.json` (old default), `missed_trades_diag_new_default.json`, `more_trades_grid.json`, `more_trades_robustness.json`.
Scripts: `run_missed_diagnostics.py [old|new]`, `run_more_trades_grid.py`, `run_more_trades_robustness.py`.

## 0. Baseline (previous default: 15m, mult 2.5, counter-trend half, E2 on 1h EMAs, 3.5% risk, 27% halt, half-risk, bias 1h+4h)
340 trades, **28.4 trades/month**, WR 69.4%, avg R +0.115, net +$2,371 (+$2,330 at $7), max DD 18.8%.
Trades by entry month: 2025-11 3 (from the 9th), Dec 47, Jan 35, Feb 28, Mar 36, Apr 17, May 29, Jun 33, Jul 35, Aug 19, Sep 26, Oct 20, Nov 12 (to the 8th).
Trend-agreeing: 210 trades, avg R +0.083. Counter-trend half size: 130 trades, avg R +0.165.

## 1. Missed-trade diagnostics (old default)
Every missed setup is played forward with the engine's own sizing, 2xATR stop, margin-based target and exit rules.
"raw" treats each setup as standalone (overlaps double count); "one-at-a-time" skips setups that start before the previous hypothetical trade exited.
Near-miss fill = resting limit at band ± k×ATR (optimistic vs live, see caveats).

| Group | Setups | Simulated | WR | Avg R | Raw P&L | One-at-a-time P&L |
|---|---|---|---|---|---|---|
| a) near-miss within 10% ATR, passing filters | 53 | 49 | 87.8% | +0.37 | +$1,450 | +$1,382 (47 trades) |
| a) near-miss within 20% ATR, passing filters | 130 | 117 | 82.1% | +0.25 | +$1,981 | +$1,736 (99) |
| a) near-miss within 30% ATR, passing filters | 218 | 197 | 80.2% | +0.23 | +$3,232 | +$2,065 (146) |
| a) 10% ATR incl. EMA-blocked | 208 | 196 | 78.1% | +0.20 | +$2,453 | +$2,085 |
| a) 20% ATR incl. EMA-blocked | 481 | 448 | 77.2% | +0.19 | +$4,732 | +$3,675 |
| a) 30% ATR incl. EMA-blocked | 799 | 741 | 74.0% | +0.14 | +$6,097 | +$3,644 |
| b) touches blocked by the EMA filter (all) | 1,439 | 1,264 | 62.4% | −0.05 | −$1,215 | +$153 (487) |
| b) …of which trend-agreeing | 57 | 55 | 63.6% | +0.02 | +$169 | −$153 |
| b) …of which counter-trend | 1,382 | 1,209 | 62.4% | −0.06 | −$1,384 | +$347 |
| c) blocked by the HyperTrend bias (missing 1h/4h) | 2 | 2 | 100% | +1.56 | +$208 | +$104 |
| d) daily cap (10% UTC) | 0 | – | – | – | 0 | 0 |
| d) min-lot skips (forced 0.01 lot) | 67 | 65 | 84.6% | +0.01 | +$334 | +$81 |
| d) touch while a position is open (passing filters) | 299 | 299 | 72.2% | +0.12 | +$2,724 | +$873 (148) |
| d) touch on the bar a position just closed | 141 | 116 | 70.7% | +0.07 | +$423 | +$424 |
| d) entry bar already through the stop / other | 27 | not simulated (engine refuses) | | | | |
| d) both bands touched in one bar | 3 | not simulated | | | | |
| e) touch that reversed before the 15m close | 150 | – | – | – | – | – |

(d) The half-risk rule is not a skip: turning it off gives 342 trades, +$2,172, DD 24.95%, so it adds +$199 and 6 points less DD.
(e) The engine does **not** require a bar close; entries fill intrabar at the band. Baseline entries whose bar closed back inside the band
(reversed before the close) are the *best* ones: 162 trades, WR 77.2%, avg R +0.246, +$2,051. Entries whose bar closed beyond the band: 178 trades, WR 62.4%, avg R −0.005, +$320.
A close-confirmation rule would remove the best trades. Don't add one.

### Where the profit is missed
1. **Wick-bounce near-misses within 10–30% of ATR of the band.** WR 80–88%, avg R +0.23 to +0.37 after the filters. Roughly 3 to 5 missed setups a month that are better than the average baseline trade.
2. **Touches while a position is open** (299 passing the filters, WR 72%, avg R +0.12). Real, but the one-at-a-time value is only +$873 and a second position adds drawdown (section 2).
3. EMA-blocked touches are net **losers** (avg R −0.05, mostly counter-trend). The EMA filter is correct. The cost is the E2 stack (25>50>100) being stricter than necessary, which E4 fixes.
4. Daily cap blocks nothing. The HyperTrend bias blocks 2 setups. Min-lot skips are tiny.

## 2. Variants (each with the old baseline settings except the change listed)
Full period; "$7" = after $7/lot; H1/H2 = $2,000 restarts. None of the listed variants halted except 5m. `*` = beats baseline on $7 profit, DD ≤ 27% and H2 ≥ baseline.

| Variant | t/mo | Trades | WR | Profit | $7 profit | DD% | PF | H1 | H2 | Halted |
|---|---|---|---|---|---|---|---|---|---|---|
| baseline (old default) | 28.4 | 340 | 69.4% | 2,371 | 2,330 | 18.8 | 1.31 | 2,136 | −23 | no |
| *near 0.1 + E4 (**new default**) | 35.4 | 425 | 71.1% | 3,245 | 3,164 | 16.9 | 1.33 | 1,875 | +998 | no |
| *near 0.2 + E4 | 39.8 | 477 | 71.9% | 4,994 | 4,524 | 15.0 | 1.33 | 2,692 | +1,017 | no |
| *near 0.2 + mult 2.0 + E4 | 51.8 | 621 | 68.3% | 2,778 | 3,187 | 21.2 | 1.23 | 1,198 | +1,582 | no |
| *mult 2.0 + E4 | 45.8 | 549 | 70.7% | 4,618 | 3,184 | 14.1 | 1.30 | 2,119 | +685 | no |
| *near 0.2 | 34.6 | 415 | 71.8% | 2,896 | 2,963 | 17.5 | 1.29 | 2,326 | +605 | no |
| *mult 2.0 | 39.9 | 479 | 70.6% | 2,645 | 2,960 | 20.3 | 1.26 | 1,549 | +608 | no |
| *mult 2.0 + near 0.1 + E4 | 49.9 | 598 | 69.4% | 3,326 | 2,949 | 20.7 | 1.25 | 1,904 | +139 | no |
| *near 0.1 (E2 kept) | 31.2 | 374 | 70.9% | 3,020 | 2,890 | 16.7 | 1.35 | 1,798 | +866 | no |
| *E4 only | 32.4 | 389 | 70.2% | 2,704 | 2,633 | 18.4 | 1.30 | 2,363 | +569 | no |
| same-bar re-entry after stop | 34.3 | 411 | 69.8% | 2,995 | 2,888 | 21.9 | 1.31 | 3,128 | −324 | no |
| bias 1h only | 28.9 | 347 | 69.2% | 2,444 | 2,385 | 18.7 | 1.26 | 2,619 | −324 | no |
| 2nd position, full risk | 39.7 | 476 | 68.9% | 2,468 | 2,257 | 24.1 | 1.22 | 2,763 | −376 | no |
| 2nd position, half risk | 37.7 | 452 | 69.3% | 2,358 | 2,223 | 20.9 | 1.27 | 2,509 | −264 | no |
| bias 1h+2h | 28.6 | 343 | 69.4% | 2,240 | 2,053 | 19.0 | 1.28 | 2,245 | +6 | no |
| mult 2.25 | 33.8 | 405 | 69.9% | 1,744 | 1,545 | 18.0 | 1.21 | 1,258 | +465 | no |
| EMA 1h 250 only (E1) | 24.9 | 299 | 67.9% | 1,256 | 1,215 | 20.7 | 1.21 | 1,160 | +109 | no |
| E2 only for counter-trend (E2ct) | 29.7 | 356 | 68.3% | 1,250 | 1,123 | 19.5 | 1.18 | 1,387 | +396 | no |
| near 0.5 | 39.0 | 468 | 69.4% | 1,335 | 1,031 | 20.5 | 1.17 | 1,009 | +639 | no |
| no EMA filter | 45.2 | 542 | 62.7% | 346 | 406 | 25.0 | 1.05 | 341 | −113 | no |
| near 0.3 | 31.5 | 378 | 68.8% | 836 | 296 | 18.1 | 1.13 | 351 | +585 | no |
| **5m entries** | 37.2 | 446 | 63.4% | 1,233 | 154 | 47.8 | 1.10 | 1,233 | +789 | **yes, 2026-04-12** |

Full table (25 rows incl. combos): `print_more_trades.py`.

### Robustness: 7 start dates (0,10,…,60 days later), with and without commission
Single compounded paths are noisy (the baseline itself ranges $1.8k–$2.3k depending on the start date), so I checked each variant on 7 starts.

| Variant | Median $7 net | Min $7 net | Beats baseline (7 starts) | Median total R | Max DD any start | Halted |
|---|---|---|---|---|---|---|
| baseline | 1,873 | 1,818 | – | 38.4 | 19.5 | no |
| near 0.15 + E4 | 4,806 | 3,324 | 7/7 | 61.7 | 16.9 | no |
| near 0.2 + E4 | 4,525 | 3,437 | 7/7 | 61.4 | 15.2 | no |
| near 0.2 + mult 2.0 + E4 | 3,187 | 3,131 | 7/7 | 58.6 | 21.6 | no |
| mult 2.0 + E4 | 3,184 | 3,093 | 7/7 | 61.6 | 21.5 | no |
| **near 0.1 + E4 (new default)** | 3,099 | 3,094 | 7/7 | 56.4 | 17.2 | no |
| near 0.2 | 2,963 | 2,048 | 7/7 | 50.9 | 18.5 | no |
| near 0.1 | 2,882 | 2,667 | 7/7 | 47.8 | 17.2 | no |
| E4 only | 2,599 | 2,423 | 7/7 | 48.9 | 19.8 | no |
| same-bar re-entry | 2,533 | 2,321 | 7/7 | 42.6 | 23.0 | no |
| mult 2.0 | 2,512 | 2,170 | 7/7 | 56.8 | 22.1 | no |
| near 0.25 + E4 | 2,817 | 2,211 | 7/7 | 54.8 | 15.1 | no |
| near 0.25 (E2) | 1,312 | 1,030 | 0/7 | 45.3 | 21.8 | no |

## 3. What changed
Engine `src/ashtar_bot/historical_backtest.py`. New options, **all off by default except the two flipped defaults**:
- `near_touch_atr` (k): buy fills at band + k×ATR (resting limit), sell at band − k×ATR. **Default 0.1** (was 0.0).
- `ema_mode="E4"`: buys need EMA25 > EMA50, sells EMA25 < EMA50, on closed 1h EMAs. **Default E4** (was E2 = 25>50>100). `E2ct` also added (off).
- `max_positions` (1–3), `second_position_risk_scale`, `same_bar_reentry`, `record_missed` (diagnostics) all off. Public helper `hypothetical_trade`.
- `LEGACY_SNAPSHOT_OPTIONS` now pins `near_touch_atr=0.0`. Earlier study scripts pin the old settings explicitly. I re-ran the adaptive, EMA-timeframe, EMA/counter-trend and explorer grids and they reproduce their saved numbers exactly.
- Other defaults unchanged: 15m, mult 2.5, counter-trend half, 1h EMAs, 3.5% risk, 27% halt, half-risk on, bias 1h+4h.
- **New default result: 425 trades, 35.4/month, WR 71.1%, +$3,245 (+$3,164 at $7), DD 16.85%, PF 1.33, H1 +$1,875, H2 +$998, not halted.** It beats the baseline on all 7 start dates.
- Tests: 110 pass (102 existing + 8 new in `tests/test_missed_trade_options.py`), including fill-tolerance behaviour, the second-position rules and an exact-replay check of the hypothetical simulator.

Why 0.1 and not 0.15/0.2: both score more, but k is non-monotonic (0.25 gives +$1.3k vs +$4.5k at 0.2, and 0.3 collapses to +$296), so 0.2 sits close to a cliff. Larger k also leans harder on the limit-fill assumption. 0.1 is the smallest tolerance that clearly wins. 0.15–0.2 + E4 is the next thing to test forward on a demo.
Residual misses on the new default: near-misses beyond 20% ATR (80% WR, avg R +0.24) and touches while a position is open (356, avg R +0.06 — now much weaker). The daily cap now blocks 7 setups, which would have lost (−$575 raw), so it helps.

## 4. Not made default
- **5m entries**: more trades but WR 63%, halted 2026-04-12, 47.8% DD.
- **Second position / same-bar re-entry**: more trades but H2 negative (−$264 to −$376) and higher DD. Re-entry fills are also optimistic.
- **Mult 2.0 / 2.25**: more trades (40–46/month alone) but lower PF and 2.0 H2 is weaker once combined with near-touch; 2.25 is worse than baseline.
- **Dropping the EMA filter**: 45 trades/month but WR 62.7%, +$406 only. **Bias 1h only / 1h+2h**: no gain, H2 not better.
- Close-confirmation: would remove the best entries (see e).

## 5. Caveats
- **Near-touch fills are assumed** to be a resting limit at band ± k×ATR. A live order will miss some of them (queue, slippage, requotes), and the band moves with price. This is the largest uncertainty. Treat the near-touch gain as an upper bound until it is demo-tested.
- E4 was picked from four EMA variants and k from a small grid, so there is some selection bias. The 7-start check addresses path noise, not selection.
- Compounding plus the completed-trade rate schedule make single paths chaotic, and $7-net can exceed no-commission net for a variant. Use the R columns and the 7-start table for comparisons.
- Dukascopy spreads and costs, not GatesFX. Known data gaps are unchanged. Most of the edge is in H1 (Nov–May). H2 is thin (+$998 on the new default, −$23 on the old).
- Hypothetical missed-trade P&L is not additive across groups (overlapping setups).
