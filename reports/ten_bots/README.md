# Ten bots, built one at a time (Task R20, research only, no orders)

Owner asked (Dec 12 2026): build 10 bots one by one, learn from what goes wrong each time, use ICT and buy/sell
(supply/demand) zones, and try to beat the default bot.

## Data and rules

- Dukascopy XAUUSD 5m bid/ask, rolled up to 15m. Years Nov-to-Nov: 2021-22, 2022-23, 2023-24, 2024-25 (new,
  downloaded Dec 12 2026 with `scripts/download_dukascopy_m5_prior_year.py`, 0 failed days, 0 unexpected gaps) and
  2025-26 (the original file). 2022-23 was the final exam: nothing was looked at or changed on it.
- News pauses use official calendars for every year (`data/releases/us_releases_2021_2025.csv`, new).
- Each year starts from $2,000; $7 per lot round trip; one position per bot; the 27% trailing halt applies.
- Design year = 2024-25 (the default bot never saw it). Changes were chosen there only, and from bot 6 on a change
  was kept only if it also held in 2025-26. 2021-22 and 2023-24 were opened only after bot 9 was fixed.

## The ten bots

| Bot | What changed | Why | 2024-25 (design) | 2025-26 |
|---|---|---|---|---|
| default | the shipped NWE band bot | baseline | −$375, halted (−$820 over the year without the halt) | +$2,311 |
| 1 | fresh 1h supply/demand zones, limit at proximal, stop beyond distal, 2R | owner's zones idea | −$392, halted | −$260, halted |
| 2 | only with the 1h+4h trend | bot 1 lost against the trend | −$220, halted | +$1,792 |
| 3 | wait for a 15m rejection close at the zone (ICT "model at the POI") | half of bot 2's trades stopped within 1h | −$139 | +$109 |
| 4 | back to limit entry; stop 0.5 ATR beyond distal (room for sweeps) | rejection entry gave up the zone price | +$1,355 | +$28 |
| 5 | drop top-reversal supply zones (RBD) | RBD lost in both years | **+$2,801**, PF 1.81 | +$293 |
| 6 | bot 5 + default in one account, full risk each | they win in opposite years | −$72, halted | −$450, halted |
| 7 | same, half risk each | bot 6 doubled the risk | +$443 | +$1,228 |
| 8 | default only trades when gold's 10-day average daily range ≥ 2% | default lost in calm markets in both years | +$1,017, DD 9% | +$849, DD 13% |
| 9 | bot 8 at 3% risk each (owner: at least 3%) | | +$1,925 | +$1,572 |
| 10 | bot 9 with the 2% volatility rule on the zones too | see the unseen years | −$114 | +$2,022 |

## The unseen years (opened after bot 9)

| | 2021-22 | 2023-24 | 2024-25 | 2025-26 |
|---|---|---|---|---|
| default (as shipped) | −$499, halted | −$453, halted | −$471, halted | +$2,311 |
| bot 5 (zones alone) | −$507, halted | −$244, halted | +$2,540 | +$293 |
| bot 9 | −$57 | −$283, halted | +$1,746 | +$1,572 |
| bot 10 | +$141 (9 trades) | −$186 (5 trades) | −$114 | +$2,022 |

Plain reading:
- The default bot made money only in the year it was built on; it hit its drawdown halt in the other three.
- Zones have no stable edge: which zone types win flips from year to year (only RBD lost in every year).
- The one change that helped in 3 of 4 years is not trading the default bot in calm markets (average daily range
  under 2%). Bot 10 sits out calm years almost entirely and never came near its drawdown halt (worst 14.4%).
- Nothing here is a proven money-maker. Bot 10 is the most defensible version, not a guaranteed one.

## Final exam and all five years (every bot as fixed above; 2022-23 never looked at before)

| | 2021-22 | 2022-23 (exam) | 2023-24 | 2024-25 | 2025-26 | total | years up | halts | worst DD |
|---|---|---|---|---|---|---|---|---|---|
| default (as shipped) | −$499 H | −$442 H | −$541 H | −$471 H | +$2,311 | +$357 | 1/5 | 4 | 27.4% |
| bot 5 (zones) | −$507 H | −$481 H | −$302 H | +$2,540 | +$293 | +$1,543 | 2/5 | 3 | 29.4% |
| bot 9 | −$57 | −$469 H | −$319 H | +$1,746 | +$1,572 | +$2,472 | 2/5 | 2 | 28.5% |
| bot 10 | +$141 | +$12 | −$186 | −$114 | +$2,022 | +$1,875 | 3/5 | 0 | 14.4% |

H = hit the 27% drawdown halt. (Each year is run with the earlier years loaded, so indicator warm-up can move a
year's number slightly from the table above.)

Bot 10 is the most robust: it never hit the halt and its worst drawdown was 14.4%, because it hardly trades when gold
is calm (2-9 trades in 2021-24). Most of its profit is one year (2025-26). It is safer than the default, not proven
profitable: in the exam year it made $12 on 2 trades.

Files: `bots.py` (zone engine), `harness.py` (data, default runner, one-account combiner, volatility gate),
`bot9.py`, `bot10.py`, `diag.py`, `run_bot.py`, `results/*.json`.
