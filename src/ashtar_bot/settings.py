"""Owner-adjustable trading settings, with the backtested values and warnings.

Settings live in a small JSON file (no passwords, no keys). Every value has the value the
strategy was tested with; changing it is allowed within hard safety bounds, and every change
produces a plain-language warning that the bot was not tested that way.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path

DEFAULT_PATH = Path("data/runtime/settings.json")

# name: (tested value, lowest allowed, highest allowed, what it means)
BOUNDS: dict[str, tuple[float, float, float, str]] = {
    "risk_per_trade_pct": (3.5, 0.1, 10.0, "percent of equity risked on each trade (stop loss distance)"),
    "max_drawdown_pct": (27.0, 5.0, 50.0, "stop trading and close everything after this drop from the equity peak"),
    "daily_loss_limit_pct": (10.0, 1.0, 30.0, "stop for the day and close everything after losing this much today"),
    "soft_drawdown_pct": (12.5, 0.0, 50.0, "halve the risk per trade while equity is this far below its peak"),
    "counter_trend_risk_scale": (0.5, 0.0, 1.0, "risk multiplier on trades against the 1h/4h trend (0 = skip them)"),
    "profit_target_scale": (1.0, 0.25, 4.0, "multiplies the tested take-profit distance"),
    "stop_atr_multiple": (2.0, 0.5, 5.0, "stop loss distance in ATRs of the 15-minute chart"),
    "max_lots_per_trade": (0.0, 0.0, 1000.0, "hard cap on lots per trade (0 = no extra cap)"),
}
# Tested at a 27% halt; the default is the owner's stricter 25%.
TESTED_NOTES = {"max_drawdown_pct": "backtests used 27%; 25% is stricter"}
MODES = ("demo", "live")
PLATFORMS = ("mt5", "mt4", "tradelocker")
MT5_CONNECTIONS = ("auto", "python", "bridge")


class SettingsError(ValueError):
    pass


@dataclass
class TradingSettings:
    mode: str = "demo"
    platform: str = "mt5"  # mt5 | mt4 | tradelocker (any broker on that platform) (any broker on that platform)
    mt5_connection: str = "auto"  # auto: official MetaTrader5 package on Windows, else the AshtarBridge EA
    mt5_login: str = ""  # MT5 account number (the password is kept in the OS keychain, never here)
    mt5_server: str = ""  # e.g. "BrokerName-Live"; empty = use whatever the open terminal is logged into
    mt5_terminal_path: str = ""  # optional path to terminal64.exe when several MT5 terminals are installed
    mt_files_dir: str = ""  # optional MetaTrader Common\Files folder for the AshtarBridge EA
    account_id: str = ""
    symbol: str = ""
    risk_per_trade_pct: float = 3.5
    max_drawdown_pct: float = 25.0
    daily_loss_limit_pct: float = 10.0
    soft_drawdown_pct: float = 12.5
    counter_trend_risk_scale: float = 0.5
    profit_target_scale: float = 1.0
    stop_atr_multiple: float = 2.0
    max_lots_per_trade: float = 0.0
    news_skip: bool = True
    blocked_entry_hours_utc: list[int] = field(default_factory=lambda: [0, 2, 8, 20])

    def validate(self) -> None:
        if self.mode not in MODES:
            raise SettingsError(f"mode must be one of {MODES}")
        if self.platform not in PLATFORMS:
            raise SettingsError(f"platform must be one of {PLATFORMS}")
        if self.mt5_connection not in MT5_CONNECTIONS:
            raise SettingsError(f"mt5_connection must be one of {MT5_CONNECTIONS}")
        if self.mt5_login and not self.mt5_login.isdigit():
            raise SettingsError("mt5_login is the MT5 account number (digits only)")
        for name, (_, low, high, meaning) in BOUNDS.items():
            value = getattr(self, name)
            if not isinstance(value, (int, float)) or isinstance(value, bool) or not low <= float(value) <= high:
                raise SettingsError(f"{name} must be between {low:g} and {high:g} ({meaning})")
        if not all(isinstance(h, int) and 0 <= h <= 23 for h in self.blocked_entry_hours_utc):
            raise SettingsError("blocked_entry_hours_utc must be whole UTC hours 0-23")

    def warnings(self) -> list[str]:
        out: list[str] = []
        for name, (tested, _, _, meaning) in BOUNDS.items():
            value = float(getattr(self, name))
            if abs(value - tested) > 1e-9 and name not in TESTED_NOTES:
                out.append(
                    f"WARNING: {name} is {value:g}; the bot was backtested with {tested:g} ({meaning}). "
                    "Results with this setting have not been tested and can be much worse."
                )
        if abs(self.max_drawdown_pct - 25.0) > 1e-9:
            out.append(
                f"WARNING: max_drawdown_pct is {self.max_drawdown_pct:g}; backtests used 27% and the default is 25%."
            )
        if self.risk_per_trade_pct > 3.5:
            out.append("WARNING: risk above 3.5% per trade makes a long losing streak much more damaging.")
        if not self.news_skip:
            out.append("WARNING: news_skip is off; the bot was tested skipping entries around US data releases.")
        if sorted(self.blocked_entry_hours_utc) != [0, 2, 8, 20]:
            out.append("WARNING: blocked_entry_hours_utc differs from the tested 0, 2, 8, 20 UTC.")
        if self.mode == "live":
            out.append("LIVE MODE: orders use real money. Past backtests do not guarantee future results.")
        return out


def load(path: Path = DEFAULT_PATH) -> TradingSettings:
    if not path.exists():
        return TradingSettings()
    try:
        raw = json.loads(path.read_text())
    except (OSError, json.JSONDecodeError) as exc:
        raise SettingsError(f"settings file unreadable: {exc}") from None
    if not isinstance(raw, dict):
        raise SettingsError("settings file must hold a JSON object")
    known = {f.name for f in fields(TradingSettings)}
    unknown = set(raw) - known
    if unknown:
        raise SettingsError(f"unknown settings: {sorted(unknown)}")
    settings = TradingSettings(**raw)
    settings.validate()
    return settings


def save(settings: TradingSettings, path: Path = DEFAULT_PATH) -> None:
    settings.validate()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(asdict(settings), indent=2))
    tmp.replace(path)


def update(settings: TradingSettings, changes: dict[str, str]) -> TradingSettings:
    """Apply text changes like {"risk_per_trade_pct": "2"} and validate the result."""

    data = asdict(settings)
    for key, text in changes.items():
        if key not in data:
            raise SettingsError(f"unknown setting {key!r}")
        current = data[key]
        if isinstance(current, bool):
            if text.lower() not in ("true", "false", "on", "off", "yes", "no"):
                raise SettingsError(f"{key} must be on or off")
            data[key] = text.lower() in ("true", "on", "yes")
        elif isinstance(current, float):
            try:
                data[key] = float(text)
            except ValueError:
                raise SettingsError(f"{key} must be a number") from None
        elif isinstance(current, list):
            try:
                data[key] = [int(x) for x in text.split(",") if x.strip()]
            except ValueError:
                raise SettingsError(f"{key} must be comma-separated hours") from None
        else:
            data[key] = text
    out = TradingSettings(**data)
    out.validate()
    return out
