# A trained model as the bot's judge, and momentum ideas (research, Task R10)

Backtest only. No orders were sent and no broker was contacted. No engine default is changed. Gold M5 bid/ask
(Dukascopy, Nov 9 2025 - Nov 8 2026), $2,000 start, $7/lot round trip, 100 oz/lot, the R8 windows and folds.
Reproduce with `PYTHONPATH=src python3 reports/ml_study/run_ml.py` (1 minute) and `.../momentum.py` (2 minutes).

## Short answer

- **A trained model could not tell the bot's good trades from its bad ones.** Out of sample its score was
  no better than a coin flip (AUC 0.36-0.66 per fold, around 0.5 on average), and filtering trades with it
  made less money than the bot alone in every version. The likely reason is data size: one year gives only
  about 440 setups, too few for a model to learn patterns that last.
- **A separate "fast move, follow it" momentum bot doesn't work on gold.** The best settings in the tune window
  all lost money on the held-out months (15m: -$45 to -$349) or made almost nothing (5m: -$191 to +$37 on 3-15
  trades a month).
- **Skipping band trades right after a fast move against them ("falling knife") isn't reliable.** It looks good
  on the held-out months (+$862 to +$866 vs +$639) but loses most of the tune window's profit (median -$120 to
  +$442 vs +$1,440), because buying sharp dips is where this bot makes its money.
- **The current engine default stays the best bot.**

## 1. Model as a trade filter

The bot finds setups as usual. A model scores each setup from about 60 features (`mlfeat.py`), all computed from
bars closed before the entry: moves over 1-96 bars, the fastest recent 1-hour move, position in the 20/50/100-bar
range, distance to swing highs/lows, regression slopes, higher-high/higher-low counts, volatility, RSI, 1h/4h
HyperTrend, hour and weekday, and the EMA ribbon (25/50/75/100/150/200 on 15m/1h/4h) as distances, order, width
and slope, so EMAs are inputs the model weighs, not a checklist. It then skips (or halves) the 30% of setups it
rates worst.

Training examples: the 441 trades the default takes in the year when nothing (halt, minimum lot) stops it;
70% are winners. Each test period's model is trained only on trades that started before it (walk-forward). The
skip threshold comes from out-of-fold scores inside the training data.

| Model | Mode | Folds beaten (of 4) | 4 test folds total | Held-out from Jul 9 | Held-out starts beaten |
|---|---|---|---|---|---|
| Boosted trees | skip | 1 | +$938 | +$425 | 0 / 7 |
| Boosted trees | half size | 0 | +$1,115 | +$515 | 0 / 7 |
| Logistic regression | skip | 1 | +$837 | +$274 | 0 / 7 |
| Logistic regression | half size | 1 | +$1,289 | +$628 | 3 / 7 |
| **Default (no model)** | | | **+$1,615** | **+$639** | |

Out-of-sample ranking quality (AUC; 0.5 = coin flip): boosted trees 0.655 / 0.438 / 0.465 / 0.360 and logistic
0.608 / 0.484 / 0.473 / 0.510 for the four folds. The only fold above 0.6 was the first, trained on four months.

## 2. Momentum bot ("if it moves fast one way, go with it")

Entry at the next bar's open after price moves at least `mult` x ATR over the last `bars` bars; stop
`stop_atr` x ATR, target `rr` x stop, time exit after 4 hours, optional 1h HyperTrend agreement, 1% risk, same
blocked hours. 144 settings per timeframe, the top 5 by tune median then run held-out.

| Timeframe | Settings profitable in tune | Top-5 held-out results | Trades/month |
|---|---|---|---|
| 15m | 49 of 144 | -$349, -$45, -$296, -$92, -$128 | 17-72 |
| 5m | 4 of 144 | +$14, -$71, +$32, +$37, -$192 | 3-49 |

## 3. Skip band trades after a fast move against them

| Skip when the last hour moved against the trade by | Tune median | Held-out | Held-out trades/month |
|---|---|---|---|
| 1.5 x ATR | -$120 | +$340 | 17.2 |
| 2.0 x ATR | -$130 | +$862 | 23.5 |
| 3.0 x ATR | +$442 | +$866 | 30.2 |
| Default (no skip) | +$1,440 | +$639 | 31.9 |

## What would give a model a real chance

More history (the prior year's data, via `scripts/download_dukascopy_m5_prior_year.py`) would roughly double the
examples. Live GatesFX shadow-mode logs would add examples from the broker the bot will actually trade on.
Neither is enough on its own to promise a working model; this study should be rerun once they exist.
