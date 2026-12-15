# ASHTAR refinement log

Demo/backtest only. Nothing here arms the bot or contacts a broker. Real Dukascopy XAUUSD bid/ask, Nov 9 2025 – Nov 8 2026, $2,000 start,
Dukascopy costs. `$7` = after an extra $7/lot round turn. H1/H2 = separate $2,000 restarts split at 2026-05-10 UTC.
"Starts" = the same run started 0,10,…,60 days after Nov 9 2025 (7 start dates). Scripts and raw JSON are in this folder (listed at the end).

---

## Cycle 1 — 2026-11-29 (Sunday, evening, America/New_York)

Starting point (cycle-0 default): 15m, mult 2.5, near-touch 0.1×ATR, E4 on 1h EMAs, counter-trend half, 3.5% risk, 27% halt, half-risk on, bias 1h+4h.
Reference result on the engine's historical convention: 425 trades, +$3,245, 16.85% DD.

### Finding 0 (important): the historical backtest rule hides about 5% of entries that are certain losses
Until now the engine **did not take** a trade when the entry bar's own range already reached the stop. That looks harmless but it uses the future:
a limit fill that is followed by the stop in the same candle is a loss in live trading. I added `entry_bar_breach` with two settings:

* `skip` (still the engine default, so history is comparable): the trade is not taken. Optimistic.
* `stop_out`: the trade is booked as a full loss at the stop, reason `entry_bar_stop`. This is what a live order would do.

On the cycle-0 default there are 20 such trades (37 once near-touch is 0.15). I inspected them: they are real spike bars, almost all around US data releases
(e.g. 2025-12-05 16:00 UTC, bar open 4243.6 → low 4202.9 against a buy at 4221.9 with the stop at 4206.0; 2026-02-12 16:00 UTC bar 5060 → 4948). They are not data glitches.
Booking them as losses turns the cycle-0 default from **+$3,245 into −$247** (−$312 after $7/lot), 259 trades, WR 60.6% instead of 71.1%.
A tighter stop makes this much worse, which is why the "skip" convention loves tight stops (1.5×ATR: +$9,426 on `skip`, −$258 and a halt on `stop_out`).

Because of this every idea below is tested on **both** conventions, and I only adopt something that passes the user's rule on both.
The `stop_out` numbers are the ones to believe. I did not change the engine's default convention (it would re-base every earlier number);
recommend doing so next cycle.

### Method
* Each idea changes one thing against the cycle-0 default; the adoption rule: beats default after $7/lot, DD ≤ 27%, H2 not worse (without commission and at $7),
  beats the default's $7 result on **all 7 start dates**, DD ≤ 27% and no halt on every start. ✔ in the tables = passes the rule on that convention.
* Run counts: 30 ideas × 2 conventions × 18 runs (7 starts × with/without commission, H1/H2 × with/without commission) = 1,080 runs (stage 1); 19 combos (stage 2) = 684 runs;
  plus a $20,000-start edge check (392 runs) because at $2,000 the 0.01 minimum lot binds and single compounded paths are noisy.
* Exit rules: breakeven / trailing moves take effect from the next bar (bar order is unknown), the fixed target stays, partial TP is only taken when the candle path reaches it first,
  and positions below 0.02 lots cannot be split (they run unchanged). Stops never loosen.

### Stage 1 — each idea alone, `skip` convention (historical rule, optimistic)
| Idea | t/mo | Trades | WR | Profit | $7 profit | DD% | PF | Worst loss | H1 | H2 | Starts beating default ($7) | Min $7 over starts | Avg R | Entry-bar stops |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| default | 35.4 | 425 | 71.1% | 3,245 | 3,164 | 16.9 | 1.325 | -450 | 1,875 | 998 | 0/7 | 3,094 | 0.134 | 0 |
| old-baseline(near0,E2) | 28.4 | 340 | 69.4% | 2,371 | 2,330 | 18.8 | 1.306 | -506 | 2,136 | -23 | 0/7 | 1,818 | 0.115 | 0 |
| near-0.0(E4) | 32.4 | 389 | 70.2% | 2,704 | 2,633 | 18.4 | 1.298 | -506 | 2,363 | 569 | 0/7 | 2,423 | 0.128 | 0 |
| near-0.15 ✔ | 37.9 | 454 | 71.8% | 5,426 | 5,338 | 16.7 | 1.381 | -609 | 2,379 | 1,094 | 7/7 | 3,323 | 0.142 | 0 |
| near-0.2 ✔ | 39.8 | 477 | 71.9% | 4,994 | 4,524 | 14.9 | 1.33 | -613 | 2,692 | 1,017 | 7/7 | 3,437 | 0.134 | 0 |
| near-0.25 | 38.7 | 464 | 70.9% | 2,231 | 2,817 | 15.0 | 1.221 | -412 | 987 | 851 | 1/7 | 2,211 | 0.126 | 0 |
| near-0.3 | 36.3 | 435 | 69.7% | 1,810 | 2,268 | 14.8 | 1.209 | -276 | 401 | 1,104 | 0/7 | 1,794 | 0.113 | 0 |
| be-0.4 | 38.6 | 463 | 52.3% | 3,515 | 3,371 | 18.5 | 1.483 | -514 | 1,969 | 1,043 | 3/7 | 2,716 | 0.115 | 0 |
| be-0.6 | 37.8 | 453 | 57.2% | 2,958 | 2,905 | 14.9 | 1.377 | -450 | 1,754 | 1,147 | 0/7 | 2,469 | 0.111 | 0 |
| be-0.8 | 36.5 | 438 | 63.9% | 3,216 | 3,218 | 18.8 | 1.349 | -514 | 2,086 | 819 | 2/7 | 2,726 | 0.12 | 0 |
| trail-s0.3-a1.0 | 37.2 | 446 | 57.0% | 1,736 | 1,707 | 17.4 | 1.294 | -385 | 1,028 | 907 | 0/7 | 1,520 | 0.084 | 0 |
| trail-s0.5-a0.5 ✔ | 38.1 | 457 | 72.2% | 3,581 | 3,372 | 17.6 | 1.483 | -450 | 1,812 | 1,467 | 7/7 | 3,109 | 0.121 | 0 |
| trail-s0.5-a1.0 | 37.5 | 450 | 62.2% | 2,738 | 2,562 | 17.9 | 1.36 | -450 | 1,585 | 1,124 | 0/7 | 2,241 | 0.108 | 0 |
| trail-s0.5-a1.5 | 36.9 | 442 | 63.3% | 2,490 | 2,370 | 17.8 | 1.306 | -450 | 1,559 | 922 | 0/7 | 2,018 | 0.112 | 0 |
| trail-s0.7-a1.0 | 36.8 | 441 | 66.2% | 2,812 | 2,752 | 15.4 | 1.331 | -450 | 1,651 | 1,216 | 0/7 | 2,664 | 0.112 | 0 |
| partial-50%@0.5 ✔ | 35.4 | 424 | 71.0% | 3,324 | 3,302 | 13.1 | 1.413 | -450 | 1,992 | 1,362 | 7/7 | 3,116 | 0.135 | 0 |
| partial-50%@0.7 | 35.7 | 428 | 70.8% | 3,898 | 3,217 | 13.9 | 1.358 | -450 | 2,058 | 1,172 | 6/7 | 3,010 | 0.123 | 0 |
| partial-50%@0.5+be | 37.0 | 444 | 75.2% | 1,540 | 1,486 | 17.1 | 1.289 | -385 | 1,034 | 454 | 0/7 | 1,344 | 0.087 | 0 |
| partial-50%@0.3+be | 38.7 | 464 | 73.9% | 1,333 | 1,166 | 17.9 | 1.283 | -385 | 1,005 | 467 | 0/7 | 1,162 | 0.068 | 0 |
| stop-1.5xATR | 38.4 | 461 | 68.5% | 9,426 | 9,262 | 15.9 | 1.412 | -1,156 | 4,784 | 996 | 7/7 | 5,535 | 0.199 | 0 |
| stop-1.75xATR ✔ | 37.0 | 444 | 70.7% | 6,708 | 6,681 | 14.7 | 1.394 | -771 | 3,215 | 1,345 | 7/7 | 4,360 | 0.176 | 0 |
| stop-2.25xATR | 32.6 | 391 | 70.8% | 1,346 | 1,366 | 18.9 | 1.194 | -321 | 1,180 | -100 | 0/7 | 1,284 | 0.098 | 0 |
| stop-2.5xATR | 27.5 | 330 | 70.0% | 535 | 837 | 19.1 | 1.107 | -257 | 679 | -232 | 0/7 | 468 | 0.062 | 0 |
| target-x0.8 | 36.9 | 442 | 74.7% | 3,945 | 3,710 | 18.0 | 1.417 | -578 | 2,409 | 898 | 5/7 | 2,874 | 0.124 | 0 |
| target-x0.9 | 36.1 | 433 | 73.2% | 3,567 | 3,359 | 18.6 | 1.367 | -514 | 2,206 | 812 | 6/7 | 3,044 | 0.135 | 0 |
| target-x1.1 ✔ | 35.2 | 422 | 69.9% | 3,882 | 3,528 | 16.7 | 1.338 | -450 | 1,842 | 1,244 | 7/7 | 3,209 | 0.147 | 0 |
| target-x1.25 ✔ | 34.4 | 413 | 68.0% | 4,782 | 4,043 | 16.4 | 1.37 | -514 | 1,947 | 1,446 | 7/7 | 3,675 | 0.167 | 0 |
| volsize-inverse | 30.4 | 364 | 70.3% | 2,747 | 2,490 | 16.9 | 1.348 | -514 | 1,378 | 1,200 | 0/7 | 2,490 | 0.155 | 0 |
| volsize-cut_high | 29.6 | 355 | 70.1% | 1,974 | 1,912 | 16.0 | 1.309 | -385 | 1,032 | 978 | 0/7 | 1,381 | 0.15 | 0 |
| volsize-boost_low ✔ | 35.4 | 424 | 71.0% | 3,995 | 3,909 | 18.3 | 1.348 | -642 | 2,252 | 1,225 | 7/7 | 3,654 | 0.133 | 0 |

### Stage 1 — each idea alone, `stop_out` convention (realistic)
| Idea | t/mo | Trades | WR | Profit | $7 profit | DD% | PF | Worst loss | H1 | H2 | Starts beating default ($7) | Min $7 over starts | Avg R | Entry-bar stops |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| default | 21.6 | 259 | 60.6% | -247 | -312 | 23.6 | 0.917 | -69 | -274 | 93 | 0/7 | -312 | -0.003 | 20 |
| old-baseline(near0,E2) | 20.8 | 249 | 61.9% | -90 | -105 | 20.4 | 0.973 | -253 | 1 | -389 | 4/7 | -260 | 0.031 | 17 |
| near-0.0(E4) | 24.4 | 293 | 62.8% | -75 | -37 | 22.1 | 0.98 | -253 | 85 | -129 | 4/7 | -250 | 0.041 | 21 |
| near-0.15 ✔ | 35.7 | 428 | 65.9% | 729 | 34 | 18.3 | 1.1 | -270 | 243 | 572 | 7/7 | 34 | 0.069 | 37 |
| near-0.2 | 38.1 | 457 | 66.1% | 833 | 465 | 17.9 | 1.108 | -341 | 442 | 559 | 6/7 | -275 | 0.06 | 36 |
| near-0.25 | 24.6 | 295 | 61.0% | -281 | -290 | 25.5 | 0.906 | -74 | -283 | 39 | 2/7 | -358 | -0.01 | 22 |
| near-0.3 | 25.9 | 311 | 61.1% | -215 | -212 | 23.9 | 0.93 | -69 | -295 | 308 | 3/7 | -322 | -0.008 | 23 |
| be-0.4 | 33.4 | 400 | 46.8% | 190 | 131 | 23.6 | 1.043 | -257 | 178 | 97 | 4/7 | -362 | 0.038 | 29 |
| be-0.6 | 23.2 | 278 | 48.9% | -305 | -298 | 24.5 | 0.885 | -193 | -400 | 427 | 5/7 | -365 | 0.002 | 24 |
| be-0.8 | 22.1 | 265 | 54.3% | -242 | -280 | 22.4 | 0.912 | -70 | -252 | 330 | 2/7 | -300 | -0.008 | 20 |
| trail-s0.3-a1.0 | 23.1 | 277 | 50.5% | -387 | -433 | 25.8 | 0.843 | -193 | -473 | 138 | 1/7 | -433 | -0.003 | 24 |
| trail-s0.5-a0.5 | 22.4 | 268 | 64.5% | -303 | -281 | 24.7 | 0.872 | -193 | -382 | 156 | 5/7 | -312 | 0.005 | 20 |
| trail-s0.5-a1.0 | 21.9 | 262 | 52.3% | -343 | -356 | 23.9 | 0.849 | -68 | -378 | 358 | 0/7 | -393 | -0.016 | 20 |
| trail-s0.5-a1.5 | 32.7 | 392 | 57.4% | 115 | 24 | 19.5 | 1.022 | -257 | 198 | 65 | 4/7 | -390 | 0.039 | 29 |
| trail-s0.7-a1.0 | 22.4 | 268 | 58.6% | -225 | -275 | 21.6 | 0.92 | -70 | -278 | 587 | 3/7 | -342 | 0.006 | 20 |
| partial-50%@0.5 | 21.9 | 262 | 59.9% | -286 | -274 | 23.4 | 0.894 | -69 | -304 | 438 | 6/7 | -280 | -0.013 | 21 |
| partial-50%@0.7 | 21.5 | 258 | 60.9% | -271 | -272 | 23.6 | 0.903 | -69 | -293 | 412 | 5/7 | -341 | 0.002 | 20 |
| partial-50%@0.5+be | 25.7 | 308 | 66.6% | -101 | -205 | 20.0 | 0.969 | -193 | -197 | -164 | 4/7 | -266 | 0.017 | 24 |
| partial-50%@0.3+be | 25.9 | 310 | 63.9% | -311 | -316 | 19.5 | 0.89 | -193 | -263 | -212 | 0/7 | -410 | -0.014 | 25 |
| stop-1.5xATR | 24.2 | 290 | 55.2% | -258 | -374 | 27.1 HALT | 0.945 | -321 | -93 | -220 | 1/7 | -497 | -0.017 | 47 |
| stop-1.75xATR | 26.1 | 313 | 59.4% | -237 | -236 | 23.0 | 0.936 | -75 | -268 | 352 | 3/7 | -273 | 0.038 | 35 |
| stop-2.25xATR | 25.4 | 305 | 64.6% | 9 | 47 | 21.5 | 1.002 | -193 | 130 | -272 | 5/7 | -152 | 0.025 | 18 |
| stop-2.5xATR | 23.3 | 279 | 65.6% | -21 | 79 | 22.4 | 0.994 | -193 | 107 | -248 | 4/7 | -45 | 0.004 | 11 |
| target-x0.8 | 23.3 | 279 | 63.8% | -282 | -280 | 23.5 | 0.902 | -70 | -259 | 95 | 5/7 | -316 | -0.024 | 24 |
| target-x0.9 | 21.9 | 263 | 62.7% | -317 | -282 | 23.5 | 0.889 | -193 | -323 | 255 | 5/7 | -282 | -0.0 | 21 |
| target-x1.1 | 26.9 | 322 | 62.1% | -74 | -244 | 24.8 | 0.984 | -193 | -155 | 764 | 4/7 | -329 | 0.047 | 26 |
| target-x1.25 | 21.4 | 257 | 58.4% | -67 | 635 | 25.6 | 0.982 | -76 | -302 | 773 | 6/7 | -337 | 0.045 | 21 |
| volsize-inverse | 21.1 | 253 | 59.3% | -260 | -233 | 23.0 | 0.921 | -106 | -308 | 296 | 2/7 | -375 | 0.007 | 21 |
| volsize-cut_high | 18.8 | 225 | 59.6% | -290 | -292 | 22.8 | 0.889 | -68 | -316 | 255 | 3/7 | -350 | 0.005 | 18 |
| volsize-boost_low | 23.4 | 281 | 60.9% | -278 | -310 | 25.4 HALT | 0.918 | -106 | -293 | 188 | 3/7 | -468 | 0.009 | 22 |

`default` = cycle-0 default (near 0.1). `old-baseline` = near 0, E2. Avg R = average profit per trade in units of the planned stop risk.

### Stage 2 — combinations (all include near-touch 0.15 or 0.2 unless noted), `skip`
| Idea | t/mo | Trades | WR | Profit | $7 profit | DD% | PF | Worst loss | H1 | H2 | Starts beating default ($7) | Min $7 over starts | Avg R | Entry-bar stops |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| default | 35.4 | 425 | 71.1% | 3,245 | 3,164 | 16.9 | 1.325 | -450 | 1,875 | 998 | 0/7 | 3,094 | 0.134 | 0 |
| near-0.15 ✔ | 37.9 | 454 | 71.8% | 5,426 | 5,338 | 16.7 | 1.381 | -609 | 2,379 | 1,094 | 7/7 | 3,323 | 0.142 | 0 |
| near-0.15+partial@0.5 ✔ | 38.0 | 456 | 71.9% | 5,945 | 5,303 | 11.8 | 1.493 | -609 | 2,653 | 1,453 | 7/7 | 4,327 | 0.138 | 0 |
| near-0.15+target-x1.1 ✔ | 37.5 | 450 | 70.7% | 6,305 | 5,547 | 16.3 | 1.415 | -541 | 2,266 | 1,493 | 7/7 | 3,851 | 0.153 | 0 |
| near-0.15+target-x1.25 ✔ | 36.2 | 434 | 68.0% | 6,396 | 5,392 | 15.8 | 1.395 | -541 | 2,098 | 1,810 | 7/7 | 4,391 | 0.162 | 0 |
| near-0.15+partial@0.5+target-x1.1 ✔ | 37.4 | 448 | 70.8% | 5,459 | 5,108 | 11.8 | 1.472 | -541 | 2,234 | 1,413 | 7/7 | 4,066 | 0.143 | 0 |
| near-0.15+partial@0.5+target-x1.25 ✔ | 36.4 | 436 | 68.1% | 6,207 | 6,072 | 12.6 | 1.459 | -609 | 2,623 | 1,681 | 7/7 | 4,057 | 0.153 | 0 |
| near-0.15+trail-s0.5-a0.5 | 40.3 | 483 | 72.7% | 3,339 | 4,006 | 18.7 | 1.43 | -541 | 1,735 | 1,514 | 6/7 | 2,681 | 0.122 | 0 |
| near-0.15+ny-skip-800-1000 | 29.6 | 355 | 72.4% | 2,172 | 2,620 | 15.8 | 1.277 | -541 | 1,787 | 517 | 0/7 | 1,703 | 0.131 | 0 |
| near-0.2+partial@0.5 | 39.9 | 478 | 72.0% | 5,342 | 4,866 | 12.6 | 1.418 | -613 | 2,837 | 1,347 | 7/7 | 3,321 | 0.127 | 0 |
| near-0.2+target-x1.1 ✔ | 38.8 | 465 | 70.3% | 5,481 | 5,653 | 14.4 | 1.358 | -545 | 2,166 | 1,334 | 7/7 | 4,068 | 0.145 | 0 |
| near-0.2+target-x1.25 | 36.9 | 443 | 67.0% | 4,967 | 5,299 | 14.9 | 1.331 | -545 | 2,003 | 891 | 7/7 | 3,360 | 0.141 | 0 |
| near-0.2+partial@0.5+target-x1.1 ✔ | 38.8 | 465 | 70.3% | 4,706 | 4,400 | 12.9 | 1.372 | -613 | 2,532 | 1,362 | 7/7 | 3,676 | 0.13 | 0 |
| near-0.2+partial@0.5+target-x1.25 ✔ | 37.3 | 447 | 67.3% | 4,976 | 4,613 | 15.5 | 1.382 | -613 | 2,632 | 1,298 | 7/7 | 3,526 | 0.134 | 0 |
| near-0.2+trail-s0.5-a0.5 ✔ | 41.9 | 502 | 72.3% | 4,017 | 4,028 | 19.8 | 1.411 | -613 | 2,107 | 1,138 | 7/7 | 3,455 | 0.112 | 0 |
| near-0.2+ny-skip-800-1000 | 31.8 | 381 | 72.4% | 3,354 | 3,478 | 16.3 | 1.32 | -545 | 2,082 | 680 | 2/7 | 1,768 | 0.127 | 0 |
| ny-skip-800-1000 | 27.7 | 332 | 71.4% | 1,655 | 2,276 | 18.2 | 1.251 | -450 | 1,781 | 561 | 0/7 | 1,231 | 0.116 | 0 |
| ny-skip-930-1000 | 33.5 | 402 | 71.1% | 3,508 | 3,301 | 17.3 | 1.337 | -514 | 2,247 | 770 | 2/7 | 2,007 | 0.126 | 0 |
| near-0.2+volsize-boost_low ✔ | 39.5 | 474 | 71.9% | 4,832 | 4,893 | 15.6 | 1.315 | -817 | 2,881 | 1,078 | 7/7 | 3,862 | 0.135 | 0 |

### Stage 2 — combinations, `stop_out`
| Idea | t/mo | Trades | WR | Profit | $7 profit | DD% | PF | Worst loss | H1 | H2 | Starts beating default ($7) | Min $7 over starts | Avg R | Entry-bar stops |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| default | 21.6 | 259 | 60.6% | -247 | -312 | 23.6 | 0.917 | -69 | -274 | 93 | 0/7 | -312 | -0.003 | 20 |
| near-0.15 ✔ | 35.7 | 428 | 65.9% | 729 | 34 | 18.3 | 1.1 | -270 | 243 | 572 | 7/7 | 34 | 0.069 | 37 |
| near-0.15+partial@0.5 ✔ | 36.0 | 432 | 65.5% | 451 | -294 | 17.5 | 1.07 | -270 | 421 | 478 | 7/7 | -294 | 0.061 | 36 |
| near-0.15+target-x1.1 | 23.4 | 281 | 61.6% | -46 | -56 | 23.3 | 0.987 | -79 | -261 | 850 | 5/7 | -320 | 0.035 | 24 |
| near-0.15+target-x1.25 | 23.5 | 282 | 59.9% | 64 | -137 | 24.0 | 1.016 | -81 | -258 | 977 | 5/7 | -306 | 0.057 | 22 |
| near-0.15+partial@0.5+target-x1.1 | 23.2 | 278 | 60.4% | -223 | -108 | 23.5 | 0.929 | -68 | -328 | 681 | 6/7 | -264 | 0.015 | 23 |
| near-0.15+partial@0.5+target-x1.25 | 33.2 | 398 | 60.3% | 551 | 234 | 18.2 | 1.087 | -270 | 94 | 695 | 5/7 | -120 | 0.05 | 37 |
| near-0.15+trail-s0.5-a0.5 | 23.9 | 287 | 65.8% | -281 | -273 | 23.4 | 0.897 | -203 | -346 | 590 | 5/7 | -273 | 0.015 | 22 |
| near-0.15+ny-skip-800-1000 | 25.7 | 308 | 64.9% | 48 | 15 | 20.0 | 1.011 | -270 | 132 | 354 | 4/7 | 8 | 0.041 | 25 |
| near-0.2+partial@0.5 | 30.4 | 365 | 65.8% | 167 | 329 | 18.1 | 1.034 | -272 | -95 | 340 | 6/7 | -212 | 0.065 | 27 |
| near-0.2+target-x1.1 | 33.9 | 407 | 64.1% | 393 | -209 | 18.5 | 1.058 | -272 | 168 | 700 | 5/7 | -317 | 0.074 | 34 |
| near-0.2+target-x1.25 | 23.4 | 280 | 59.3% | -119 | -112 | 23.8 | 0.967 | -73 | -295 | 743 | 5/7 | -313 | 0.04 | 21 |
| near-0.2+partial@0.5+target-x1.1 | 25.1 | 301 | 61.1% | -133 | -228 | 21.9 | 0.962 | -69 | -257 | 331 | 5/7 | -228 | 0.022 | 25 |
| near-0.2+partial@0.5+target-x1.25 | 23.3 | 279 | 58.4% | -194 | -226 | 22.9 | 0.942 | -69 | -293 | 399 | 3/7 | -341 | 0.021 | 21 |
| near-0.2+trail-s0.5-a0.5 | 37.9 | 455 | 68.1% | 422 | 348 | 18.4 | 1.079 | -272 | 345 | 426 | 6/7 | -54 | 0.048 | 34 |
| near-0.2+ny-skip-800-1000 | 28.9 | 346 | 66.5% | 266 | 270 | 18.3 | 1.048 | -272 | 278 | 421 | 5/7 | 72 | 0.058 | 26 |
| ny-skip-800-1000 | 24.6 | 295 | 64.4% | 54 | 19 | 20.6 | 1.012 | -257 | 149 | -123 | 4/7 | -94 | 0.033 | 25 |
| ny-skip-930-1000 | 27.4 | 329 | 62.6% | -32 | -44 | 25.4 | 0.993 | -193 | -31 | 0 | 4/7 | -89 | 0.013 | 30 |
| near-0.2+volsize-boost_low | 26.2 | 314 | 63.7% | -253 | -228 | 25.7 | 0.937 | -272 | -341 | 477 | 5/7 | -325 | 0.039 | 24 |

### Size-independent edge check ($20,000 start, 7 starts, medians), `skip`
| Idea | Median trades | Median WR | Median avg R | Median total R | Min total R | Median profit | Median $7 profit | Min $7 profit | Max DD% |
|---|---|---|---|---|---|---|---|---|---|
| stop-1.5xATR | 440 | 68.9% | 0.193 | 84.8 | 75.2 | 93,325 | 87,389 | 70,158 | 16.05 |
| near-0.15+target-x1.25 | 436 | 69.3% | 0.157 | 67.7 | 62.0 | 69,093 | 67,700 | 60,255 | 15.93 |
| near-0.2 | 480 | 73.5% | 0.137 | 65.3 | 61.2 | 67,508 | 65,405 | 54,368 | 16.4 |
| target-x1.25 | 417 | 68.9% | 0.154 | 65.1 | 59.8 | 58,181 | 51,878 | 49,507 | 16.88 |
| near-0.15 | 460 | 73.3% | 0.142 | 64.7 | 59.3 | 66,906 | 60,582 | 54,554 | 15.63 |
| near-0.15+partial@0.5 | 461 | 73.1% | 0.133 | 61.3 | 56.4 | 62,700 | 58,752 | 52,541 | 11.9 |
| near-0.15+partial@0.5+target-x1.1 | 456 | 71.9% | 0.135 | 61.0 | 57.5 | 64,134 | 60,454 | 54,622 | 11.64 |
| volsize-inverse | 434 | 72.1% | 0.125 | 55.3 | 50.6 | 32,176 | 31,288 | 29,946 | 17.44 |
| partial@0.5 | 433 | 72.1% | 0.126 | 54.7 | 51.4 | 42,418 | 41,774 | 38,305 | 12.71 |
| default(near0.1) | 433 | 72.1% | 0.126 | 54.5 | 50.5 | 40,798 | 37,903 | 34,933 | 17.61 |
| be-0.6 | 456 | 58.5% | 0.104 | 49.1 | 44.2 | 35,509 | 33,933 | 28,714 | 18.22 |
| trail-s0.5-a1.0 | 457 | 63.1% | 0.099 | 46.0 | 41.9 | 30,803 | 29,775 | 24,919 | 16.5 |
| old-baseline(near0,E2) | 349 | 70.5% | 0.107 | 37.1 | 34.6 | 23,516 | 22,821 | 22,025 | 20.27 |
| stop-2.5xATR | 415 | 72.5% | 0.054 | 22.8 | 21.5 | 9,598 | 8,722 | 8,268 | 20.9 |

### Size-independent edge check, `stop_out`
| Idea | Median trades | Median WR | Median avg R | Median total R | Min total R | Median profit | Median $7 profit | Min $7 profit | Max DD% |
|---|---|---|---|---|---|---|---|---|---|
| near-0.15 | 496 | 67.6% | 0.054 | 27.9 | 25.2 | 1,561 | 3,454 | 898 | 24.78 |
| near-0.15+partial@0.5 | 498 | 67.6% | 0.051 | 26.2 | 23.2 | 8,743 | 7,574 | 2,404 | 19.51 |
| near-0.2 | 512 | 68.0% | 0.054 | 25.9 | 25.6 | 3,018 | 4,908 | 2,218 | 19.16 |
| near-0.15+target-x1.25 | 475 | 63.3% | 0.06 | 25.5 | 23.3 | 3,954 | -250 | -668 | 22.27 |
| target-x1.25 | 454 | 62.6% | 0.057 | 25.1 | 23.1 | 902 | 2,072 | 189 | 26.2 |
| near-0.15+partial@0.5+target-x1.1 | 495 | 66.3% | 0.048 | 24.4 | 23.2 | 7,502 | 4,293 | 493 | 20.95 |
| partial@0.5 | 470 | 66.3% | 0.038 | 18.0 | 15.8 | 1,910 | 2,880 | -658 | 20.14 |
| default(near0.1) | 470 | 66.6% | 0.038 | 17.4 | 17.2 | 1,153 | -682 | -2,411 | 24.55 |
| volsize-inverse | 467 | 65.8% | 0.034 | 15.9 | 13.8 | -1,625 | -2,676 | -3,493 | 25.4 |
| be-0.6 | 493 | 54.4% | 0.027 | 12.9 | 10.5 | 14 | -1,034 | -3,386 | 23.71 |
| old-baseline(near0,E2) | 375 | 65.6% | 0.029 | 10.6 | 9.3 | -75 | -1,540 | -1,666 | 26.84 |
| trail-s0.5-a1.0 | 494 | 58.5% | 0.018 | 9.6 | 4.8 | -1,403 | -2,644 | -3,305 | 23.12 |
| stop-1.5xATR | 342 | 60.5% | 0.018 | 7.0 | 2.7 | -3,050 | -3,362 | -4,639 | 28.81 |
| stop-2.5xATR | 434 | 69.4% | 0.008 | 3.8 | 3.5 | -221 | -556 | -1,033 | 24.56 |

### What the results say
1. **Near-touch 0.15 is the one idea that passes the rule on both conventions and is also positive on the realistic one.**
   `skip`: 454 trades (37.9/mo), +$5,426 (+$5,339 at $7), DD 16.7%, PF 1.38, H1 +$2,379, H2 +$1,094, beats the default on 7/7 starts.
   `stop_out`: 428 trades (35.7/mo), +$729 (+$34 at $7), DD 18.3%, PF 1.10, worst loss −$271, H1 +$243, H2 +$572, beats the default on 7/7 starts, avg R +0.069 vs −0.003.
   The realistic profit is small and the $7 result is roughly zero, so "beats the default" mostly means "stops losing". Near 0.2 is similar on R (27.5 vs 29.2 median total R at $2k; 25.9 vs 27.9 at $20k) and misses the rule only by one start date (6/7) on `stop_out`.
   Near 0.25 and 0.3 are worse than 0.15 on both conventions (and below the cycle-0 default on `skip`); the curve is not monotonic, so I stay at 0.15 and do not go higher.
2. **Partial TP (50% at half the target distance)** cuts drawdown (DD 13.1% vs 16.9% on `skip`, PF 1.41 vs 1.33, H2 +$1,362 vs +$998) at the same trade count, and passes on `skip`.
   On `stop_out` it is only 6/7 on start dates and the full-run R is slightly worse (−3.5 vs −0.7 total R), so it is **not adopted**. With near 0.15 on top it lowers DD again (11.8% on `skip`), but it does not beat near 0.15 alone on $7 profit, so it stays an option.
3. **Breakeven moves, trailing stops:** no idea beats the default on `stop_out`. On `skip` breakeven at 0.4–0.8 of the target lowers WR to 52–64% and beats the default on only 0–3 of 7 starts; trailing with start 0.5 / 0.5×ATR gives a better PF (1.48) but is only 7/7 on `skip`, and 5/7 on `stop_out`. Not adopted.
4. **ATR stops 1.5× / 1.75×:** huge on `skip` (+$9.4k / +$6.7k), negative on `stop_out` (−$258 with a halt on one start / −$237). That gain is the look-ahead in `skip`, not edge. **2.25× / 2.5×** are much worse on `skip` (+$1.3k / +$0.5k); on `stop_out` they are about break-even ($7: +$47 / +$79, total R +7.5 / +1.1 vs −0.7) but beat the default on only 5/7 and 4/7 starts. Stop stays at 2×ATR.
5. **Target scale ×1.25:** passes on `skip`, 6/7 starts on `stop_out` and inconsistent between $0 (−$67) and $7 (+$635), so noise. Not adopted. Smaller targets (×0.8, ×0.9) are worse.
6. **Volatility-scaled sizing:** `inverse` and `cut_high` cut trades (30/mo, min lot binds) and do not help; `boost_low` passes on `skip` but halts on one start under `stop_out` (27.6% DD). Not adopted.
7. **8:00–10:00 / 9:30–10:00 ET entry skips** (existing option): fewer trades, and they beat the default on only 2/7 and 4/7 starts (`skip` / `stop_out`). The entry-bar stops are spread over many hours (the biggest groups are 8:xx, 10:xx and 14:xx ET), so I did not add an hour filter on 20–37 events.

### Adopted this cycle
* **`near_touch_atr` default 0.10 → 0.15** (engine constant `DEFAULT_NEAR_TOUCH_ATR`). Everything else unchanged. Passes the rule on both conventions (flag ✔ in both stage-1 tables).
  Verified on real data: engine defaults reproduce the grid rows exactly (`skip` 454 / +$5,426.05 / 16.74%; `stop_out` 428 / +$729.43 / 18.29%).

### Added as off-by-default options (all tested in `tests/test_refinement_options.py`)
`breakeven_at`, `trail_start` + `trail_atr`, `partial_tp_fraction` + `partial_tp_at` + `partial_move_breakeven`, `target_scale`, `vol_size` (`inverse` / `cut_high` / `boost_low`) + `vol_size_lookback`,
`entry_bar_breach` (`skip` default / `stop_out`). `atr_multiple` already existed. Trade records now keep the original `stop_distance`, and add `stop_moved`, `partial_pnl`, `partial_lots`.
With every new option off the engine reproduces the previous results exactly (checked on real data and in a test).

### Caveats
* The headline realistic numbers are small. On `stop_out` the cycle-0 default loses money, and the adopted default earns +$729 (+$34 at $7) at $2,000 with 428 trades. At $20,000, median profit over 7 starts is +$1,561 (+$3,454 at $7) with 24.8% DD. This is not yet a profitable system by this test.
* Near-touch fills are an assumed resting limit at band + k×ATR. A live order will miss some of them. 0.15 leans on this less than 0.2, but it is still optimistic.
* The `stop_out` rule assumes the fill and the stop both happen at their exact prices. Fast news bars would slip beyond the stop, so real losses on those 37 trades are probably larger than −1R.
* Entry-bar exits are still not evaluated for targets (a target touched on the entry bar is only counted from the next bar), which is slightly pessimistic.
* About 50 variants were examined this cycle on one year of data. Selection bias is real. The 7 start dates overlap heavily, so they test path noise, not independence. Dollar results on `stop_out` are chaotic (the same variant can swing by hundreds of dollars with $7 commission), so prefer the avg R / total R columns.
* Dukascopy costs, not GatesFX. Known data gaps unchanged. Most of the edge is in H1 (Nov–May).

### Next ideas (not run)
* Make `stop_out` the default accounting and re-base all reports.
* Reduce the entry-bar-stop losses directly: they are the biggest realistic leak (37 trades ≈ −37R of the ~+29R total). Ideas: a news-calendar blackout (needs a calendar, not just hours), skipping entries when the prior bar's range is already > 2.5×ATR, or a wider stop only on spike bars.
* Re-test partial TP and a trailing stop after the accounting change, on a 2nd year of data if it can be downloaded.
* Re-run near-touch with a 1-minute or 5-minute entry check for the fill assumption.

### Files
`run_refinement_grid.py` (stage1/stage2) → `refinement_grid_stage1.json`, `refinement_grid_stage2.json`; `run_refinement_edge_check.py` → `refinement_edge_check.json`;
`make_refinement_log.py` builds the tables above from those JSON files; `print_refinement.py` prints them in the console.
Engine: `src/ashtar_bot/historical_backtest.py`. Tests: `tests/test_refinement_options.py` (9 new), full suite 119 passing.

---

## Cycle 2 — 2026-11-29 (Sunday, 10:25 PM EST, America/New_York)

Branch `grok/news-spike-stopouts` (Task R2 in `tasks/todo.md`). Backtest research only: nothing arms the bot, nothing contacts a broker, no orders are sent.
Same data, costs and conventions as cycle 1. Every number below is a backtest on real Dukascopy XAUUSD bid/ask with the assumptions at the top of this file.

### (a) Accounting change: `entry_bar_breach="stop_out"` is now the default
**All reports before this entry (cycle 0, the EMA / adaptive / more-trades grids, the cycle-1 `skip` tables) used `skip`**, i.e. a trade whose entry bar already reached the stop
was not taken, which is optimistic. From now on a trade like that is booked as a full loss at the stop (`entry_bar_stop`). Older scripts and the snapshot options
(`LEGACY_SNAPSHOT_OPTIONS`) pin `skip` explicitly and reproduce their saved numbers. The cycle-1 tables above are therefore NOT comparable with the cycle-2 tables;
on the new default the cycle-1 adopted setting (near-touch 0.15) is 428 trades, +$729, DD 18.3% (the cycle-1 `skip` table showed +$5,426, 454 trades, DD 16.7% for the same setting; do not compare the two).
New default reference for this cycle (`stop_out`, near 0.15, $2,000, one start Nov 9 2025): **428 trades (35.7/month), WR 65.9%, +$729, +$34 after $7/lot, DD 18.3%, PF 1.10, avg R 0.069, worst loss -$270, H1 +$243, H2 +$572, 37 entry-bar stop-outs.**
The cycle-0 setting (near 0.1) on the same footing is -$247 (-$312 after $7/lot).

### (b) News-spike entry-bar stop-outs
**Release schedule (public data only).** `data/releases/us_releases_2025_2026.csv`, 108 events inside the window, built by `scripts/build_release_schedule.py` from the public pages
saved in `data/releases/raw/` plus the Fed and FRED calendars (source URLs in the script docstring): CPI 11, PPI 12, NFP 13, retail sales 13, FOMC statement days 8, weekly jobless claims 51.
Times are 08:30 ET (FOMC 14:00 ET) converted to UTC with US daylight-saving rules. No date is estimated: events not on those pages are absent.
"High impact" = CPI, NFP, FOMC, PPI, retail sales (claims excluded).

**What the 37 stop-outs look like.** Only 5-6 of the 37 fall within an hour of a scheduled release, so a release blackout cannot remove most of them. The strongest causal
predictor I found is "previous bar's range > 2.5 x its ATR" (about 22% of entries after such a bar stop out on the entry bar, against about 9% otherwise), but filtering on it also removes many winners.

**Options built (all causal, all OFF by default, tested in `tests/test_entry_filters.py`):**
`max_prior_range_atr` (skip when the previous bar's range > N x ATR), `max_atr_spike` (ATR / its 96-bar mean), `cooldown_range_atr` + `cooldown_bars`
(skip K bars after a big candle), `skip_after_gap_bars` (skip K bars after a data/session gap), `release_times` + `release_before_minutes` / `release_after_minutes`.
"Near-touch limit at least some distance from the stop" is degenerate in this engine (the stop is always `atr_multiple` x ATR from the fill), so I tested the equivalent
`atr_multiple` = 2.15 instead (also covered by the table).

#### Stage 1, each idea alone, `stop_out` ($2,000, one start; "starts" = 7 start dates)
| Idea | t/mo | Trades | WR | Profit | $7 profit | DD% | PF | Worst loss | H1 | H2 | Starts beating default ($7) | Min $7 over starts | Avg R | Entry-bar stops |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| default | 35.7 | 428 | 65.9% | 729 | 34 | 18.3 | 1.1 | -270 | 243 | 572 | 0/7 | 34 | 0.069 | 37 |
| cycle1-default(near0.1) | 21.6 | 259 | 60.6% | -247 | -312 | 23.6 | 0.917 | -69 | -274 | 93 | 0/7 | -312 | -0.003 | 20 |
| stop-2.15xATR(stop>=2ATR beyond band) | 22.1 | 265 | 63.0% | -231 | -137 | 21.0 | 0.921 | -70 | -257 | 222 | 0/7 | -252 | 0.007 | 19 |
| prior-range>1.5ATR | 18.6 | 223 | 60.5% | -243 | -213 | 20.4 | 0.904 | -68 | -295 | 4 | 0/7 | -419 | -0.031 | 18 |
| prior-range>2.0ATR | 24.2 | 290 | 64.5% | 60 | -117 | 19.7 | 1.015 | -203 | -128 | 949 | 0/7 | -262 | 0.055 | 19 |
| prior-range>2.5ATR | 22.2 | 266 | 63.2% | -217 | -221 | 22.1 | 0.931 | -69 | -270 | 709 | 1/7 | -230 | 0.018 | 20 |
| prior-range>3.0ATR | 23.5 | 282 | 63.1% | -199 | -46 | 22.3 | 0.938 | -69 | -260 | 729 | 1/7 | -181 | 0.025 | 23 |
| atr-spike>1.2x | 21.9 | 263 | 62.4% | -149 | -126 | 21.9 | 0.961 | -270 | -51 | 634 | 0/7 | -161 | 0.043 | 19 |
| atr-spike>1.4x | 20.4 | 245 | 61.2% | -254 | -266 | 24.8 | 0.91 | -70 | -335 | 764 | 0/7 | -297 | 0.016 | 20 |
| atr-spike>1.6x | 22.9 | 274 | 62.8% | -223 | -230 | 23.0 | 0.932 | -70 | -265 | 637 | 0/7 | -337 | 0.029 | 23 |
| cooldown R2.0 K2 | 17.5 | 210 | 61.0% | -209 | -212 | 23.0 | 0.905 | -68 | -339 | 352 | 0/7 | -338 | -0.008 | 14 |
| cooldown R2.0 K4 | 13.9 | 167 | 56.9% | -259 | -307 | 24.3 | 0.853 | -68 | -378 | 601 | 0/7 | -322 | -0.06 | 14 |
| cooldown R2.5 K2 | 20.1 | 241 | 61.8% | -204 | -252 | 20.9 | 0.925 | -68 | -300 | 697 | 0/7 | -292 | -0.001 | 19 |
| cooldown R2.5 K4 | 17.1 | 205 | 59.5% | -222 | -229 | 22.6 | 0.899 | -68 | -322 | 428 | 0/7 | -299 | -0.022 | 18 |
| cooldown R2.5 K8 | 14.8 | 177 | 58.8% | -257 | -256 | 21.8 | 0.859 | -68 | -310 | 284 | 0/7 | -256 | -0.027 | 17 |
| cooldown R3.0 K4 | 20.1 | 241 | 60.2% | -207 | -245 | 24.7 | 0.926 | -68 | -369 | 659 | 0/7 | -282 | -0.018 | 21 |
| after-gap K2 | 33.7 | 404 | 66.3% | 566 | 192 | 19.9 | 1.087 | -270 | 165 | 192 | 2/7 | 192 | 0.057 | 31 |
| after-gap K4 | 31.6 | 379 | 66.5% | 439 | 613 | 19.3 | 1.074 | -270 | -2 | 631 | 3/7 | 472 | 0.063 | 31 |
| release-all -0/+15min | 35.3 | 423 | 66.9% | 813 | 528 | 17.7 | 1.116 | -338 | 332 | 819 | 4/7 | -31 | 0.076 | 34 |
| release-all -15/+30min | 23.4 | 280 | 64.6% | 4 | -268 | 21.0 | 1.001 | -79 | -285 | 876 | 0/7 | -338 | 0.045 | 20 |
| release-all -15/+60min | 29.2 | 350 | 66.0% | 151 | -216 | 18.5 | 1.028 | -270 | -7 | 658 | 0/7 | -326 | 0.068 | 26 |
| release-all -30/+90min | 20.7 | 248 | 62.5% | -341 | -277 | 21.2 | 0.883 | -68 | -283 | 565 | 0/7 | -322 | -0.001 | 20 |
| release-high -0/+15min | 33.9 | 407 | 65.8% | 526 | -241 | 17.6 | 1.08 | -270 | 173 | 678 | 1/7 | -284 | 0.065 | 32 |
| release-high -15/+60min | 22.9 | 275 | 62.9% | -242 | 413 | 22.6 | 0.93 | -70 | -254 | 532 | 3/7 | 411 | 0.019 | 22 |
| release-high -30/+90min | 22.6 | 271 | 63.1% | -249 | -242 | 22.4 | 0.924 | -70 | -265 | 598 | 0/7 | -262 | 0.016 | 21 |

No row passes the adoption rule (beats default after $7/lot, DD <= 27%, H2 not worse, holds on all 7 start dates, no halt). Most filters cut trades to 170-290 and give lower or negative profit.
The best-looking row, `release-all -0/+15min` (skip the bar that contains a release and the next 15 minutes), is +$813 / +$528 after $7, DD 17.7%, H2 +$819, but it only beats the default's $7 result on 4 of 7 start dates (worst start -$31 against the default's +$34). Not adopted.

#### Stage 2, combinations of the stage-1 leaders, `stop_out`
| Idea | t/mo | Trades | WR | Profit | $7 profit | DD% | PF | Worst loss | H1 | H2 | Starts beating default ($7) | Min $7 over starts | Avg R | Entry-bar stops |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| default | 35.7 | 428 | 65.9% | 729 | 34 | 18.3 | 1.1 | -270 | 243 | 572 | 0/7 | 34 | 0.069 | 37 |
| release-all -0/+15 + prior-range>2.5ATR | 28.6 | 343 | 66.2% | 365 | -227 | 18.9 | 1.07 | -270 | 104 | 929 | 3/7 | -227 | 0.079 | 23 |
| release-all -0/+15 + atr-spike>1.6x | 22.4 | 269 | 63.9% | -79 | -170 | 22.4 | 0.977 | -76 | -258 | 870 | 1/7 | -273 | 0.039 | 21 |
| release-all -0/+15 + after-gap K4 | 30.4 | 365 | 67.4% | 230 | 61 | 18.7 | 1.041 | -270 | -12 | 992 | 4/7 | 61 | 0.073 | 28 |
| release-all -0/+15 + atr-spike>1.6x + after-gap K4 | 24.9 | 298 | 65.8% | 22 | 137 | 19.4 | 1.005 | -203 | -67 | 580 | 3/7 | -192 | 0.068 | 23 |
| atr-spike>1.6x + prior-range>2.5ATR | 20.7 | 248 | 62.5% | -222 | -269 | 21.8 | 0.922 | -69 | -255 | 157 | 1/7 | -269 | 0.017 | 18 |

None passes either (best: `release-all -0/+15 + after-gap K4`, 4/7 starts, H1 -$12).

#### Size-independent check ($20,000 start so the 0.01 minimum lot rarely binds; 7 starts; medians; `stop_out`)
Dollar results at $2,000 are chaotic (minimum-lot skips and compounding make runs diverge), so R (profit in units of risk) is the better yardstick. Includes the cycle-2 filters and the strong-1h-setup test below.
| Idea | Median trades | Median WR | Median avg R | Median total R | Min total R | Median profit | Median $7 profit | Min $7 profit | Max DD% |
|---|---|---|---|---|---|---|---|---|---|
| release-all -0/+15 + atr-spike>1.6x | 424 | 68.2% | 0.075 | 32.7 | 30.0 | 9,564 | 10,070 | 3,528 | 18.87 |
| release-all -0/+15min | 473 | 68.6% | 0.068 | 32.0 | 30.3 | 11,097 | 8,862 | 4,988 | 19.59 |
| release-all -0/+15 + atr-spike>1.6x + after-gap K4 | 399 | 69.7% | 0.083 | 31.9 | 31.6 | 6,934 | 7,266 | 6,896 | 23.08 |
| release-all -0/+15 + prior-range>2.5ATR | 430 | 69.1% | 0.075 | 31.8 | 30.8 | 4,086 | 4,433 | 2,310 | 23.29 |
| release-all -0/+15 + after-gap K4 | 454 | 70.2% | 0.069 | 31.6 | 28.7 | 9,653 | 7,117 | 3,112 | 21.92 |
| atr-spike>1.6x + prior-range>2.5ATR | 406 | 68.2% | 0.078 | 31.4 | 30.2 | 6,707 | 4,487 | 1,836 | 20.86 |
| release-high -15/+60min | 467 | 68.3% | 0.064 | 30.2 | 27.4 | 4,301 | 3,943 | -56 | 21.21 |
| release-high -0/+15min | 482 | 68.3% | 0.06 | 29.1 | 26.7 | 1,626 | 1,006 | -211 | 19.62 |
| atr-spike>1.6x | 441 | 67.1% | 0.064 | 28.9 | 26.6 | 3,554 | 4,024 | 2,415 | 18.8 |
| default | 496 | 67.6% | 0.054 | 27.9 | 25.2 | 1,561 | 3,454 | 898 | 24.78 |
| prior-range>2.5ATR | 447 | 68.3% | 0.062 | 27.9 | 27.0 | 3,417 | 2,430 | 942 | 22.95 |
| prior-range>3.0ATR | 478 | 68.0% | 0.057 | 27.2 | 26.4 | 2,689 | 2,273 | 1,331 | 25.28 |
| after-gap K4 | 469 | 68.7% | 0.055 | 27.0 | 23.5 | 5,250 | 4,983 | 866 | 26.21 |
| strong-1h +1.0% risk | 484 | 67.1% | 0.053 | 26.7 | 24.3 | 3,492 | 894 | -536 | 20.47 |
| release-all -15/+30min | 470 | 68.3% | 0.056 | 26.2 | 25.4 | 886 | 908 | 226 | 19.62 |
| strong-1h +0.5% risk | 487 | 67.1% | 0.053 | 26.0 | 23.2 | 3,212 | 35 | -1,950 | 19.82 |
| release-high -30/+90min | 455 | 67.9% | 0.057 | 25.9 | 25.0 | 1,552 | 1,685 | 1,327 | 21.2 |
| release-all -15/+60min | 456 | 68.0% | 0.053 | 24.2 | 22.9 | 4,176 | 759 | -616 | 21.09 |
| atr-spike>1.4x | 387 | 66.1% | 0.059 | 24.0 | 20.7 | 1,925 | 523 | 130 | 26.35 |
| prior-range>2.0ATR | 434 | 68.4% | 0.053 | 22.6 | 21.5 | 726 | 693 | -366 | 25.57 |
| after-gap K2 | 475 | 68.0% | 0.047 | 22.6 | 19.9 | 2,665 | 2,170 | 463 | 21.27 |
| cooldown R2.5 K8 | 295 | 67.8% | 0.075 | 21.8 | 17.5 | 2,935 | 533 | -774 | 21.17 |
| release-all -30/+90min | 428 | 67.8% | 0.051 | 21.7 | 21.1 | 679 | 561 | -293 | 21.03 |
| atr-spike>1.2x | 299 | 66.1% | 0.068 | 21.3 | 19.6 | 88 | -1,237 | -2,254 | 26.01 |
| stop-2.15xATR(stop>=2ATR beyond band) | 471 | 68.3% | 0.042 | 20.5 | 18.3 | 666 | 1,699 | -2,361 | 21.07 |
| cooldown R2.5 K2 | 415 | 67.7% | 0.047 | 19.5 | 18.4 | -431 | 83 | -1,425 | 25.02 |
| cycle1-default(near0.1) | 470 | 66.6% | 0.038 | 17.4 | 17.2 | 1,153 | -682 | -2,411 | 24.55 |
| cooldown R3.0 K4 | 393 | 66.7% | 0.041 | 16.3 | 15.4 | -15 | 707 | -507 | 25.99 |
| cooldown R2.0 K2 | 375 | 66.9% | 0.033 | 13.0 | -0.7 | -1,919 | -2,017 | -2,782 | 27.09 |
| cooldown R2.5 K4 | 357 | 66.1% | 0.035 | 11.8 | 10.0 | 136 | -629 | -1,438 | 24.9 |
| cooldown R2.0 K4 | 287 | 64.8% | 0.021 | 5.7 | 2.5 | -2,452 | -2,750 | -3,107 | 26.32 |
| prior-range>1.5ATR | 289 | 67.1% | 0.007 | 2.0 | 1.2 | -4,492 | -2,703 | -5,019 | 27.39 |

Reading it: the default's median total R is 27.9 (minimum over starts 25.2). `release-all -0/+15min` is 32.0 (minimum 30.3), and several combinations with it reach 31-33 R; the others are within noise or worse.
That is a consistent but small improvement (about +4 R, avg R 0.054 -> 0.068) that does not show up reliably in dollars at $2,000, so by the adoption rule nothing changes. I'd treat `release-all -0/+15min` as a candidate to re-test when there is more history, not as an adopted setting.

### (c) Monthly profit breakdown (requested by the user), `stop_out`, $2,000 start, one start Nov 9 2025
Months are calendar months of the trade exit (UTC). The two edge months are partial (Nov 2025 = Nov 9-30, Nov 2026 = Nov 1-8) and are listed but excluded from the statistics, which use the 11 full months Dec 2025 - Oct 2026. Month % = month P&L / equity at the start of the month.
| Case | Costs | Total P&L | Median month | Worst month | Best month | % profitable months | Median month % | Worst month % |
|---|---|---|---|---|---|---|---|---|
| default (near 0.15) | no commission | 729 | 80 | -212 | 444 | 63.6% | 3.51% | -8.8% |
| default (near 0.15) | $7 | 34 | -32 | -187 | 288 | 36.4% | -1.67% | -8.97% |
| cycle-1 default (near 0.1) | no commission | -247 | -28 | -205 | 139 | 36.4% | -1.64% | -9.85% |
| cycle-1 default (near 0.1) | $7 | -312 | -30 | -213 | 126 | 36.4% | -1.78% | -10.26% |
| release-all -0/+15min (NOT adopted) | no commission | 813 | 119 | -104 | 561 | 54.5% | 4.96% | -4.12% |
| release-all -0/+15min (NOT adopted) | $7 | 528 | 26 | -149 | 469 | 63.6% | 1.13% | -6.39% |

| Month (exit month, UTC) | default (near 0.15) / no commission | default (near 0.15) / $7 | cycle-1 default (near 0.1) / no commission | cycle-1 default (near 0.1) / $7 | release-all -0/+15min (NOT adopted) / no commission | release-all -0/+15min (NOT adopted) / $7 |
|---|---|---|---|---|---|---|
| 2025-11 | +82 (3) | +81 (3) | +82 (3) | +81 (3) | +82 (3) | +81 (3) |
| 2025-12 | -114 (63) | -187 (54) | -205 (49) | -213 (49) | -78 (63) | -122 (62) |
| 2026-01 | +141 (45) | -21 (29) | -27 (29) | -26 (28) | +183 (46) | +204 (44) |
| 2026-02 | +180 (31) | +7 (15) | +61 (13) | +47 (13) | +202 (31) | +129 (29) |
| 2026-03 | +80 (33) | -32 (12) | -48 (13) | -49 (13) | +182 (35) | +14 (32) |
| 2026-04 | +41 (29) | -83 (11) | -91 (10) | -92 (10) | -75 (27) | +26 (29) |
| 2026-05 | -212 (39) | -75 (31) | -118 (27) | -120 (27) | -99 (40) | -149 (37) |
| 2026-06 | +84 (35) | +108 (21) | +66 (17) | +65 (17) | +119 (34) | +92 (32) |
| 2026-07 | -44 (40) | -53 (27) | -28 (25) | -30 (25) | -104 (40) | -83 (36) |
| 2026-08 | +424 (30) | +257 (27) | +139 (22) | +126 (22) | +226 (28) | +172 (27) |
| 2026-09 | +444 (39) | +288 (37) | +95 (20) | +72 (20) | +561 (35) | +469 (35) |
| 2026-10 | -147 (26) | -101 (26) | -65 (25) | -81 (24) | -93 (26) | -56 (26) |
| 2026-11 | -230 (15) | -156 (8) | -108 (6) | -92 (6) | -293 (15) | -250 (12) |

On the current default (no commission): median full month +$80 (+3.5%), worst month -$212 (-8.8%), 7 of 11 months profitable (63.6%). **After $7/lot the median month is -$32 (-1.7%), the worst is -$187, and only 4 of 11 months (36.4%) are profitable**; the whole year is carried by Aug and Sep 2026.
The cycle-0 setting (near 0.1) is a losing median month on both cost bases. No adopted change this cycle, so the default row is the one that applies.

### (d) Extra: more risk when the 1h setup is strong (requested by the user), `stop_out`
New option `strong_setup_risk_bonus` (off by default; absolute risk added, scaled with half-risk mode): a trade counts as strong when it is not counter-trend, the 1h EMA 25/50/100 stack is aligned with the side, and
the fill is at or beyond the last closed 1h Nadaraya-Watson band (same near-touch tolerance, same band multiple). Only 37 of 409 trades qualify (9%).
| Idea | t/mo | Trades | WR | Profit | $7 profit | DD% | PF | Worst loss | H1 | H2 | Starts beating default ($7) | Min $7 over starts | Avg R | Entry-bar stops |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| default | 35.7 | 428 | 65.9% | 729 | 34 | 18.3 | 1.1 | -270 | 243 | 572 | 0/7 | 34 | 0.069 | 37 |
| strong-1h +0.5% risk | 24.9 | 298 | 62.4% | -247 | -221 | 22.9 | 0.937 | -72 | -248 | 634 | 0/7 | -221 | 0.016 | 26 |
| strong-1h +1.0% risk | 34.1 | 409 | 65.8% | 357 | 388 | 18.1 | 1.054 | -270 | 133 | 819 | 3/7 | -104 | 0.07 | 32 |

In the sizing-free check the strong subset has **negative** expectancy: average R -0.12 (WR 62%) at $2,000 and -0.16 (WR 58%, 36 trades) at $20,000, against +0.07 to +0.09 for the other trades. Adding risk to them does not help
(median total R 26.7 and 26.0 against 27.9 for the default; not adopted; sample is small, so it says "no evidence for", not "proven harmful").

### Adopted this cycle (see the addendum below: the user then also chose the release skip)
* Default accounting `stop_out` (user-approved). By the adoption rule nothing else: no news-spike filter and no strong-setup bonus passed the rule. Defaults are otherwise unchanged (15m, mult 2.5, near 0.15, E4, counter-trend half, 3.5% risk, 27% halt, half-risk on, bias 1h+4h, ATR stop 2).

### Caveats
* Dollar results at $2,000 on `stop_out` depend heavily on the 0.01 minimum lot and on path; a one-trade change moves the whole equity curve. Prefer the R columns and the 7 starts.
* The release calendar covers only the listed US releases; other news (central-bank speakers, geopolitics) is not modelled. Only 5-6 of 37 entry-bar stop-outs line up with a scheduled release.
* One year of data, one market. Seven start dates are overlapping windows, not independent samples. Monthly statistics rest on 11 months.
* The $7/lot round-turn commission is an assumption.

### Cycle 2 addendum — 2026-11-29 (10:30 PM EST): release skip turned ON by default (user decision)
The user chose to adopt `release-all -0/+15min` as the engine default **even though it does not pass the adoption rule** (it beats the previous default after $7/lot on only 4 of 7 start dates).
This is a user override of the rule, not a result of it. Setting: no new entries in the 15m bar that contains a scheduled US release (CPI, PPI, NFP, retail sales, FOMC statement, weekly jobless claims; 108 events, `data/releases/us_releases_2025_2026.csv`) or in the 15 minutes after it. Open positions are never affected.
Engine: `release_times=None` (default) loads that schedule, `release_before_minutes=0`, `release_after_minutes=15`; pass `release_times=()` to turn it off. Only runs that overlap Nov 2025 - Nov 2026 can be affected (the schedule has no other dates).
Every older script and test that must reproduce saved numbers pins `release_times=()` (as it pins `entry_bar_breach="skip"`, near-touch etc.); `LEGACY_SNAPSHOT_OPTIONS` pins it too. The cycle-2 grid, edge-check and monthly scripts now use "release off" as their baseline,
and I re-ran stage 1 after the change: its JSON is identical (numbers unchanged).

**New default on `stop_out` (near 0.15, $2,000, one start Nov 9 2025) against the previous default:**

| | Trades/mo | Trades | WR | Profit | $7 profit | DD% | PF | Avg R | Worst loss | H1 | H2 | Entry-bar stops |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Previous default (release skip off) | 35.7 | 428 | 65.9% | 729 | 34 | 18.3 | 1.10 | 0.069 | -270 | 243 | 572 | 37 |
| **New default (release skip 0/+15min)** | 35.3 | 423 | 66.9% | 813 | 528 | 17.7 | 1.12 | 0.076 | -338 | 332 | 819 | 34 |

**Start dates (the caveat).** Profit after $7/lot on the 7 starts (0,10,...,60 days after Nov 9 2025), new vs previous: 528 vs 34, 528 vs 34, -31 vs 953, 517 vs 952, 523 vs 370, 894 vs 825, 688 vs 814.
It wins on 4 of 7 and loses on the starts at +20, +30 and +60 days (the previous default's best starts); the worst start is -$31 against +$34. Max DD over the 7 starts is 18.2% (previous 21.5%), no start halts.
In R (total R per start, new vs previous: 32.2 vs 29.4, 32.2 vs 29.4, 15.5 vs 6.5, 30.3 vs 29.7, 29.9 vs 21.7, 30.5 vs 26.9, 33.3 vs 29.2) it is ahead on all 7, and at a $20,000 start (where the minimum lot rarely binds) the median total R over 7 starts is 32.0 against 27.9 (minimum 30.3 against 25.2).
So the dollar result at $2,000 is path-dependent (minimum-lot skips, compounding), while the R edge is small but consistent. The worst single loss is larger (-$338 vs -$270) because the trade path changes once trades are skipped; DD is lower.

**Monthly breakdown, 11 full months Dec 2025 - Oct 2026, `stop_out`, $2,000 start** (the two partial months are listed in the table but excluded from the statistics):

| Setting | Median month | Worst month | Profitable months |
|---|---|---|---|
| New default, no commission | +$119 (+5.0%) | -$104 (-4.1%) | 6 of 11 (54.5%) |
| New default, after $7/lot | +$26 (+1.1%) | -$149 (-6.4%) | 7 of 11 (63.6%) |
| Previous default, no commission | +$80 (+3.5%) | -$212 (-8.8%) | 7 of 11 (63.6%) |
| Previous default, after $7/lot | -$32 (-1.7%) | -$187 (-9.0%) | 4 of 11 (36.4%) |

| Case | Costs | Total P&L | Median month | Worst month | Best month | % profitable months | Median month % | Worst month % |
|---|---|---|---|---|---|---|---|---|
| pre-addendum default (near 0.15, release skip off) | no commission | 729 | 80 | -212 | 444 | 63.6% | 3.51% | -8.8% |
| pre-addendum default (near 0.15, release skip off) | $7 | 34 | -32 | -187 | 288 | 36.4% | -1.67% | -8.97% |
| current default (near 0.15, release skip 0/+15min) | no commission | 813 | 119 | -104 | 561 | 54.5% | 4.96% | -4.12% |
| current default (near 0.15, release skip 0/+15min) | $7 | 528 | 26 | -149 | 469 | 63.6% | 1.13% | -6.39% |
| cycle-1 default (near 0.1, release skip off) | no commission | -247 | -28 | -205 | 139 | 36.4% | -1.64% | -9.85% |
| cycle-1 default (near 0.1, release skip off) | $7 | -312 | -30 | -213 | 126 | 36.4% | -1.78% | -10.26% |

| Month (exit month, UTC) | pre-addendum default (near 0.15, release skip off) / no commission | pre-addendum default (near 0.15, release skip off) / $7 | current default (near 0.15, release skip 0/+15min) / no commission | current default (near 0.15, release skip 0/+15min) / $7 | cycle-1 default (near 0.1, release skip off) / no commission | cycle-1 default (near 0.1, release skip off) / $7 |
|---|---|---|---|---|---|---|
| 2025-11 | +82 (3) | +81 (3) | +82 (3) | +81 (3) | +82 (3) | +81 (3) |
| 2025-12 | -114 (63) | -187 (54) | -78 (63) | -122 (62) | -205 (49) | -213 (49) |
| 2026-01 | +141 (45) | -21 (29) | +183 (46) | +204 (44) | -27 (29) | -26 (28) |
| 2026-02 | +180 (31) | +7 (15) | +202 (31) | +129 (29) | +61 (13) | +47 (13) |
| 2026-03 | +80 (33) | -32 (12) | +182 (35) | +14 (32) | -48 (13) | -49 (13) |
| 2026-04 | +41 (29) | -83 (11) | -75 (27) | +26 (29) | -91 (10) | -92 (10) |
| 2026-05 | -212 (39) | -75 (31) | -99 (40) | -149 (37) | -118 (27) | -120 (27) |
| 2026-06 | +84 (35) | +108 (21) | +119 (34) | +92 (32) | +66 (17) | +65 (17) |
| 2026-07 | -44 (40) | -53 (27) | -104 (40) | -83 (36) | -28 (25) | -30 (25) |
| 2026-08 | +424 (30) | +257 (27) | +226 (28) | +172 (27) | +139 (22) | +126 (22) |
| 2026-09 | +444 (39) | +288 (37) | +561 (35) | +469 (35) | +95 (20) | +72 (20) |
| 2026-10 | -147 (26) | -101 (26) | -93 (26) | -56 (26) | -65 (25) | -81 (24) |
| 2026-11 | -230 (15) | -156 (8) | -293 (15) | -250 (12) | -108 (6) | -92 (6) |

Caveats: one year of data; the 7 starts overlap; the $7 commission is an assumption; the release calendar is only the listed US releases (5-6 of the 37 entry-bar stop-outs were near one, so this removes a minority of them: 34 remain); the improvement is small relative to the path noise at a $2,000 start and has not been tested out of sample.
Tests: `tests/test_entry_filters.py` (14), full suite 134 passing.

### Files (cycle 2)
`run_cycle2_grid.py` (stage1 | stage2 | strong) -> `cycle2_grid_*.json`; `run_cycle2_edge.py` -> `cycle2_edge_check.json`; `run_monthly_breakdown.py` -> `monthly_breakdown.json`;
`make_cycle2_log.py` builds the tables above from the JSON. Engine: `src/ashtar_bot/historical_backtest.py`, `src/ashtar_bot/releases.py`. Tests: `tests/test_entry_filters.py` (14 new), full suite 134 passing.

---

## Refinement loop run — 2026-11-30 (8:10 PM EST, America/New_York): Task P1 (diagnostics baseline)

Loop alternation: the previous runs worked the "more trades / R" track (Task R5 merged in PR #17; R6 hour block open as PR #18), so this run took the first unclaimed P task, **P1**. **Next run: R1 track** (more-trade rule changes that must beat the current rule out of sample / walk-forward).

Result (backtest, `stop_out`, $2,000 start, $7/lot assumed, Nov 9 2025 – Nov 8 2026): the committed `reports/run_profit_diagnostics.py` reproduces the default (404 trades, +$528.30, avg R 0.073, DD 16.86%; 423 / +$813.40 / 0.076 without commission) and confirms the plan's Evidence table. Variants tried: 0. Default unchanged. Details: `reports/profit_rate_log.md` entry 1, `reports/profit_diagnostics.json`.

## Refinement loop run — 2026-12-01 (America/New_York): Task R1 (more trades, judged out of sample)

Loop alternation: last run did P1 (PR #19), so this run took the R1 track. Backtest only (Dukascopy XAUUSD 15m bid/ask, $2,000, `$7/lot` assumed, `stop_out`). Reference = current engine default with the UTC hour block (reproduces +$2,953.48 / 419 trades full year, +$639.32 / 128 held-out). Grid declared in `tasks/todo.md` before running; **12 variants tried; none passed** the in-sample + held-out + walk-forward rule; default unchanged. More trades from looser entries (near-touch 0.20/0.25, mult 2.0/2.25, no EMA, 1h-only bias, second position, same-bar re-entry, min-lot rounding) cut held-out avg R. Prior-year data could not be downloaded (HTTP 503). Details: `reports/more_trades_r1/README.md`; log entry 2 in `reports/profit_rate_log.md`. **Next run: P track** (first unclaimed P task, P2).

## Refinement loop run — 2026-12-14 (America/New_York): Task P2 (M1 intrabar + fill haircut, H0)

Scheduled unattended run on the P track (first unclaimed P task, P2). Backtest only (Dukascopy XAUUSD 15m bid/ask, $2,000, `$7/lot` assumed, `stop_out`, Nov 9 2025 – Nov 8 2026; reference = engine default on main with the R6 hour block: 419 trades, avg R 0.104, +$2,953.48). Added off-by-default `intrabar="m1"` and `fill_haircut_ticks` (tick 0.001 read from the data) with `tests/test_intrabar.py`; options-off results are pinned to main. **8 variants tried.** With m1 + 1 tick: 296 trades, avg R 0.074, +$433.21, DD 17.06%, 25 entry-bar stops, 5/11 profitable months. **H0 not falsified** (avg R > 0, entry-bar stops do not rise), but the edge is about 29% smaller in R. Default unchanged. Checkpoint A still waits for H1 (P3/P4). Details: `reports/profit_rate_log.md` entry 3, `reports/intrabar_p2/README.md`.
