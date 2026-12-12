"""Check that every MetaTrader5 package name ASHTAR uses exists (CI on Windows; no terminal needed).

The fake in tests/test_metatrader.py mirrors these names, so a rename in the real package would
otherwise go unnoticed until a customer's first trade."""

from __future__ import annotations

import sys

import MetaTrader5 as mt5  # type: ignore[import-not-found]

FUNCTIONS = ["initialize", "last_error", "terminal_info", "account_info", "symbols_get", "symbol_select",
             "symbol_info", "symbol_info_tick", "copy_rates_from_pos", "positions_get", "order_check",
             "order_send", "shutdown"]
CONSTANTS = {"TIMEFRAME_M15": None, "TRADE_ACTION_DEAL": None, "ORDER_TYPE_BUY": 0, "ORDER_TYPE_SELL": 1,
             "ORDER_TIME_GTC": None, "ORDER_FILLING_FOK": None, "ORDER_FILLING_IOC": None,
             "ORDER_FILLING_RETURN": None, "ACCOUNT_TRADE_MODE_REAL": 2, "SYMBOL_TRADE_MODE_FULL": 4,
             "TRADE_RETCODE_PLACED": 10008, "TRADE_RETCODE_DONE": 10009, "TRADE_RETCODE_DONE_PARTIAL": 10010,
             "TRADE_RETCODE_TIMEOUT": 10012, "TRADE_RETCODE_CONNECTION": 10031}

bad = [f for f in FUNCTIONS if not callable(getattr(mt5, f, None))]
for name, want in CONSTANTS.items():
    if not hasattr(mt5, name):
        bad.append(name)
    elif want is not None and getattr(mt5, name) != want:
        bad.append(f"{name}={getattr(mt5, name)} (code assumes {want})")
print("MetaTrader5", getattr(mt5, "__version__", "?"), "missing/changed:", bad or "none")
sys.exit(1 if bad else 0)
