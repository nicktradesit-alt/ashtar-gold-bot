"""Bot 10 (Task R20): bot 9, but nothing trades unless gold is moving.

Lessons that held in all four tested years (2021-22, 2023-24, 2024-25, 2025-26):
- The default band bot loses in calm markets; it only paid when gold's daily range was large.
- Supply/demand zones have no stable edge on their own; top-reversal supply zones (RBD) lost every year.
So: the default bot and the zone bot (no RBD, with the 1h+4h trend) each risk 3% of equity, and neither may open a
trade unless the average daily range of the last 10 completed days is at least 2% of price.
"""

from __future__ import annotations

import bot9
import bots
import harness as h
from five import HTF

RISK_EACH = 0.03
VOL_MIN_PCT = 2.0


def run(D: h.Data, start, end, keep: bool = False) -> dict:  # noqa: ANN001
    gate = h.daily_range_gate(D, VOL_MIN_PCT)
    zones = [o for o in bots.zone_trades(D.M, HTF(D.M, 60), bot9.ZONES) if gate["buy"][o.fill] > 0]
    scale = RISK_EACH / h.RISK
    dft = [(a, b, r * scale) for a, b, r in h.default_trades(D, start, end, entry_gate=gate)]
    zn = [(a, b, r * scale) for a, b, r in h.bot_trades(D, zones, start, end)]
    return h.combine([dft, zn], start, end, keep=keep)
