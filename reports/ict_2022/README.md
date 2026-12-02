# ICT 2022 model, macros, IPDA ranges, midnight open and unicorn (Task R16) — research only

**Question:** add the ICT pieces the earlier studies (R11, R14, R15) didn't cover. Does any of
them make a better bot than the default?
- **2022 Mentorship London range:** the midnight–03:00 NY high/low as the liquidity to raid.
- **Macro time windows.**
- **Premium/discount** against the NY midnight open, or against the middle of the 20/40/60-day
  IPDA ranges.
- **Unicorn:** FVG overlapping a breaker.

Each was combined with intraday management (2R, 3R, opposite liquidity) and swing management
(1% / 2% targets, stop at least 0.25%, hold up to 3 days).

**Answer: no.** 1,440 settings; 179 averaged at least 2 trades a month. The top tune setting
made **+$3,237**, the highest tune result of any ICT version and above the default's +$1,440.
It then **lost −$456 in the held-out months**. All top 10 failed held-out (0/7 starts).
The default bot stays the default.

Sources for the rules: the 2022 mentorship model (midnight–London range, sweep, displacement
MSS, FVG/OTE entry), the commonly published macro windows, and published unicorn and IPDA
descriptions. Rule choices are documented in `ict2.py`. Backtests on Dukascopy XAUUSD 5m
bid/ask, $2,000 start, 3.5% risk, $7/lot, bid/ask fills. Not a promise of future results.

## Held-out results for every ranked setting (`held_out_all.json`)

Only 52 of the 179 made money in the held-out months; the median was −$164. Median held-out
result with and without each new piece:

| Piece | With | Without |
|---|---|---|
| Macro windows | −$212 | −$74 |
| IPDA premium/discount | −$297 | −$130 |
| Midnight-open premium/discount | −$118 | −$187 |
| Unicorn entry | −$73 | −$258 |

- **Macros and IPDA ranges looked best in tune and did worst afterwards.** That's the
  signature of fitting to the first half of the year.
- **Unicorn and midnight open lost less, but still lost.**
- **The 2022 London-range setup** fires about 30 times a year in these killzones, too few
  to rank.
- The best held-out setting (+$1,558) can only be found by looking at the held-out months,
  so it doesn't count.

```bash
PYTHONPATH=src python reports/ict_2022/run_2022.py   # ~5 minutes, writes ict2022.json
```
