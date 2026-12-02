# Can the bot learn from its losses month by month? (Task R13) — research only, no orders

Replayed month by month on the year of Dukascopy gold data (whole months Dec 2025 – Oct 2026).
Each month, the "learning" bot could only use trades that had already closed. Results are in R
(profit ÷ amount risked; about $70 per R at 3.5% of $2,000). These are backtests, not promises.

## A. Each month, switch to whatever rule set did best recently

Candidates: the default plus 8 small changes to it (band 2.0/3.0, near-touch 0/0.3, stop
1.5/2.5 ATR, no hour block, no counter-trend trades).

| Look-back | Learning bot | Just keep the default |
|---|---|---|
| 1 month | +41.9 R | +43.1 R |
| 2 months | +19.2 R | +40.3 R |
| 3 months | +31.7 R | +37.0 R |
| 6 months | +10.8 R | +26.6 R |

Switching only when the leader is ahead by 3 R also lost to the default every time. The
learning bot kept jumping to whatever had just had a lucky stretch, and those settings then
did worse the following month.

Adding the 1h/15m structure bot as a candidate looks better (+67.6 R with a 3-month
look-back). That's not a fair win. The structure bot's own settings were picked using these
same months, and its R swings far more (−21 R to +44 R in a month, with ~3× as many trades).
That finding is covered by Task R12 (run both side by side), not by switching.

## B. Each month, block the hours/sides that lost recently

Block an entry hour (UTC) and side if its trades lost ≥2 R or ≥4 R over the last 2, 3 or 6
months. Every version was equal to or worse than the default (e.g. 3 months / 2 R: +34.5 R vs
+37.0 R). Recent losing hours weren't losing hours the next month: the losses were noise.

## Conclusion

On this data, automatic month-to-month self-tuning made the bot worse. The safe version is:
- keep a trade journal;
- write a monthly "why we won and lost" report;
- only change rules when a change beats the current rules on months it wasn't built on and
  the owner approves.

```bash
PYTHONPATH=src python reports/adaptive/run_adaptive.py   # writes adaptive.json
```
