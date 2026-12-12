"""Bot 9 in one place (Task R20): fresh supply/demand zones with the trend + the default bot in high volatility.

- Zones (bots.ZoneCfg(trend="ht", buf=0.5, kinds=("RBR", "DBR", "DBD"))): 1h base of 1-3 small candles left by a
  strong 1h candle (body >= 1 ATR and >= 60% of its range); limit order at the proximal line on the first return,
  only in the direction of the 1h+4h HyperTrend, no top-reversal (RBD) supply zones; stop 0.5 x 15m ATR beyond
  the distal line; target 2R; max hold 2 days; zones live 5 days.
- Default bot (the repo's NWE band engine, unchanged) allowed to open trades only while the average daily range
  of the last 10 completed days is at least 2% of price.
- Both share one account: each trade risks 3% of equity at its entry; at most one zone trade and one default
  trade open at once; the 27% trailing halt applies to the account.
"""

from __future__ import annotations

import bots
import harness as h
from five import HTF

RISK_EACH = 0.03
ZONES = bots.ZoneCfg(trend="ht", buf=0.5, kinds=("RBR", "DBR", "DBD"))
VOL_MIN_PCT = 2.0


def run(D: h.Data, start, end, keep: bool = False) -> dict:  # noqa: ANN001
    H = HTF(D.M, 60)
    zones = bots.zone_trades(D.M, H, ZONES)
    scale = RISK_EACH / h.RISK
    dft = [(a, b, r * scale) for a, b, r in h.default_trades(D, start, end, entry_gate=h.daily_range_gate(D, VOL_MIN_PCT))]
    zn = [(a, b, r * scale) for a, b, r in h.bot_trades(D, zones, start, end)]
    return h.combine([dft, zn], start, end, keep=keep)
