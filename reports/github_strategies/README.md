# GitHub strategies on Nasdaq and gold (Task R21–R22)

**These are backtests, not live results.** Owner asked (Dec 13–14 2026) to switch research to Nasdaq, to look at
open-source bots on GitHub, read their code, and backtest them.

## What was ported

Read-only clones of two well-known public strategy collections:

* `freqtrade/freqtrade-strategies` (the freqtrade project's own example strategies)
* `jesse-ai/example-strategies` (the Jesse framework's examples)

`ports.py` re-implements seven of them on our data. Each port follows the original's entry and exit
signals. Fills, sizing and exits were changed so they can run on our CFD data; see "Our rules" below.

| Port | Source | Idea |
|---|---|---|
| `supertrend_ft` | freqtrade `Supertrend.py` | long when three Supertrends all point up; exit when three others all point down |
| `simple_bollinger` | jesse `SimpleBollinger` | buy a close above the upper Bollinger band, exit when price falls back under the middle band |
| `turtle_s1` | jesse `TurtleRules` | 20-bar Donchian breakout both ways, 10-bar exit |
| `donchian_long` | jesse `Donchian` | long-only Donchian breakout |
| `macd_ema` | freqtrade | MACD cross with an EMA trend filter |
| `dual_thrust` | jesse `DUAL_THRUST` | range-breakout from the previous bars' range |
| `hlhb` | freqtrade `hlhb.py` | EMA 5/10 cross with an RSI 50 cross and ADX > 25 |

### Our rules

* Every trade has a stop and a target from the moment it opens:
  * the stop is 3 × ATR(14) of the signal timeframe;
  * the target is 10 × ATR(14), far enough that most exits come from the strategy's own exit signal.
* Entry is at the next 15-minute open after the signal bar closes.
* Risk is 3% of the account per trade, with no change when the account is down.
* The account starts at $2,000 each year (Nov 9 to Nov 9).
* The account halts at a 27% trailing drawdown.
* Costs: Dukascopy bid/ask spread.
* Contract model:
  * Nasdaq: $1 per point per lot, lot step 0.01, 1:20 leverage.
  * Gold: 100 oz per lot, $7 per lot round trip.

## Nasdaq results (net $ per year, H = account halted)

| Strategy | 2021–22 | 2023–24 | 2024–25 | 2025–26 | Total |
|---|---|---|---|---|---|
| **supertrend_ft 1h** | +234 | +1,243 | +268 | +137 | **+1,882** |
| dual_thrust 1h | +994 | +909 | −102 H | −352 H | +1,449 |
| simple_bollinger 4h | +101 | +876 | +136 | −13 | +1,099 |
| supertrend_ft 4h | −201 | +277 | +428 | +390 | +893 |
| macd_ema 4h | −366 | +300 | +541 | −35 | +439 |

Full table: `ports_nasdaq.json`. For comparison, the ASHTAR default and the ten-bot strategies all lost money
on Nasdaq, most of them halting (`../nasdaq_bots/`).

**supertrend_ft 1h is the only strategy that made money in every Nasdaq year without a halt.**

Its parameters were tuned by freqtrade on crypto, not on our data. That makes this test fairer than one on
parameters we tuned ourselves.

### Supertrend 1h detail

| Year | Trades | Per month | PF | Win rate | Max DD | Losing months |
|---|---|---|---|---|---|---|
| 2021–22 | 38 | 3.2 | 1.18 | 37% | 14.7% | 7 of 14 |
| 2023–24 | 49 | 4.1 | 1.65 | 41% | 21.9% | 4 of 13 |
| 2024–25 | 50 | 4.2 | 1.14 | 30% | 19.2% | 7 of 12 |
| 2025–26 | 42 | 3.5 | 1.09 | 36% | 18.7% | 7 of 12 |

* Average win is about +2.1R and average loss about −0.87R. It wins about one trade in three.
* The median trade is held about 42 hours.

### Robustness (`robust.py`, `robust_nasdaq.json`)

Each of the 12 Supertrend settings was moved one step up and one step down, giving 24 neighbours.

* 21 of the 24 neighbours made money in every year.
* All 24 made money in total.
* So the result is not a single lucky setting.

Running it together with simple_bollinger 4h in one account raised the 2023–24 return. It also raised the
drawdowns to as much as 26%, which is close to the halt line, and made the weak years no better. We are not
using that pair.

## Final exam: 2022–23 Nasdaq (held back, never used to choose)

| Strategy | Net | Trades | PF | Win rate | Max DD | Halted |
|---|---|---|---|---|---|---|
| **supertrend_ft 1h** | **+1,192** | 57 | 1.50 | 42% | 19.1% | no |
| supertrend_ft 4h | +774 | 13 | 3.22 | 46% | 9.0% | no |
| simple_bollinger 4h | +263 | 31 | 1.48 | 45% | 8.0% | no |
| dual_thrust 1h | −287 | 22 | 0.75 | 14% | 28.2% | yes |
| ASHTAR default | −277 | 104 | 0.88 | 28% | 27.0% | yes |
| Bot 10 | +71 | 89 | 1.04 | 34% | 22.0% | no |

**Supertrend 1h passed the exam.** Over all five Nasdaq years it made +234, +1,192, +1,243, +268 and +137
(+3,074 in total from five separate $2,000 starts), with no halts and a worst drawdown of 21.9%.

dual_thrust 1h, second-best in the earlier years, halted in the exam. All results: `exam_2022.json`.

## Gold results

On gold, `ports_gold.json` shows the open-source strategies losing in 2021–22, a year in which most of them
halted.

On gold 4h, 2025–26 shows 0 trades. This is a real limit, not a bug: with gold near $4,000, a 3 × ATR(4h) stop
costs more than 3% of $2,000 even at the minimum 0.01 lot, so no trade can be sized.

## Caveats

* These are backtests on historical data, not live results.
* The Nasdaq contract model is typical of an offshore NAS100 CFD. Check the real broker's contract size,
  swaps and spread before going live; overnight swap is not modelled.
* Supertrend is long-only. The 2021–22 year includes the 2022 bear market, and the strategy still made money
  there, but less.
* The 2022–23 final-exam year was a strong rising year for the Nasdaq, which helps a long-only strategy.
