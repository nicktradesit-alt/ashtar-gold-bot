# ASHTAR's own bots on Nasdaq (Task R21)

**Backtests only.** These tests run the ASHTAR default (NWE band engine) and the ten-bot supply/demand zone line
(bots 5, 9 and 10) on Dukascopy NAS100 (USATECHIDXUSD) 5-minute bid/ask data rolled up to 15 minutes.

* Each year runs Nov 9 to Nov 9 and starts at $2,000.
* The account halts at a 27% trailing drawdown.
* Contract model: $1 per point per lot, lot step 0.01, 1:20 leverage, no commission.

## Base bots (net $, H = halted)

| Bot | 2021–22 | 2023–24 | 2024–25 | 2025–26 |
|---|---|---|---|---|
| ASHTAR default | −392 H | −104 H | +170 H | −528 H |
| Bot 5 (zones) | −298 H | −415 H | −253 H | −548 H |
| Bot 9 | −425 H | −407 H | −235 H | −561 H |
| Bot 10 | −415 H | +431 | −257 H | −225 |

## Why the default fails on Nasdaq

The default's target is about three times its stop, which on Nasdaq meant a median target of about 347 points
against a 117-point stop. With targets that far, it wins only about 15% of trades on Nasdaq, which is not enough.

## Tweaks tried

Settings were chosen on 2021–22 and 2023–24 and checked on 2024–25 and 2025–26.

* **Default:**
  * session: all hours or New York cash hours only;
  * direction: both ways or long only;
  * volatility gate: off or 1.5%;
  * target: ×1, ×0.5 or ×0.25.
* **Zones:** trend filters, long only, and a volatility gate.

**No setting made money in both choose years, and every one that looked best there lost in the check years.**
Full grid: `nasdaq.json`.

**Conclusion:** ASHTAR's gold strategies do not carry over to Nasdaq. The one strategy that held up on Nasdaq
is the freqtrade Supertrend port (`../github_strategies/`).
