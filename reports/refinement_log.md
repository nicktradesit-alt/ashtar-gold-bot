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
