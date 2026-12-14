"""Shared harness for the ten-bot study (Task R20). Research only, no orders.

Data: Dukascopy XAUUSD 5m bid/ask, Nov 2021 - Nov 2026 (the four yearly files from fetch-gold-history plus the
original year), rolled up to 15m. News pauses use the official release calendars for 2021-2025 and 2025-2027.
Periods (each starts from $2,000, 3.5% risk, $7/lot round trip, one position at a time):
  design   Nov 9 2024 - Nov 9 2025   bots are built and fixed here only (the default never saw it)
  check    Nov 9 2021 - Nov 9 2024   never used to choose a change; unseen by every bot and the default
  latest   Nov 9 2025 - Nov 8 2026   the year the default bot was built on
"""

from __future__ import annotations

import csv
import sys
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(HERE), str(HERE.parents[0] / "ict_study"), str(HERE.parents[0] / "ema_grid"),
                str(HERE.parents[0] / "indicator_research"), str(HERE.parents[0] / "five_strategies"),
                str(HERE.parents[0]), str(ROOT / "src")]

import ict  # noqa: E402

DD = ROOT / "data" / "dukascopy"


class Market:
    """Contract and cost assumptions per market. Gold matches the earlier studies; Nasdaq values are RESEARCH
    ASSUMPTIONS (typical offshore index CFD), not a broker's specification."""

    def __init__(self, name: str, files: list[str], units: float, step: float, comm_rt: float, leverage: float,
                 tick: float) -> None:
        self.name, self.files, self.units, self.step, self.comm_rt = name, files, units, step, comm_rt
        self.leverage, self.tick = leverage, tick

    def costs(self):  # noqa: ANN201
        import dataclasses

        from ashtar_bot.historical_backtest import dukascopy_assumption
        from ashtar_bot.market_research import nas100_assumption

        if self.name == "gold":
            return dataclasses.replace(dukascopy_assumption(), commission_per_side_per_lot=self.comm_rt / 2)
        return nas100_assumption(units_per_lot=self.units, min_lot=self.step, lot_step=self.step,
                                 leverage=self.leverage, tick_size=self.tick,
                                 commission_per_side_per_lot=self.comm_rt / 2).to_costs()

    def lots(self, eq: float, risk: float, stop_dist: float, entry: float) -> float:
        lots = np.floor(eq * risk / (stop_dist * self.units) / self.step) * self.step
        cap = np.floor(eq * self.leverage * 0.9 / (entry * self.units) / self.step) * self.step
        return float(min(lots, cap))


GOLD = Market("gold", ["xauusd_m5_2021_bidask.npz", "xauusd_m5_2022_bidask.npz", "xauusd_m5_2023_bidask.npz",
                       "xauusd_m5_2024_bidask.npz", "xauusd_m5_bidask.npz"], 100.0, 0.01, 7.0, 100.0, 0.01)
NASDAQ = Market("nasdaq", ["nas100_2021_m5_bidask.npz", "nas100_2022_m5_bidask.npz", "nas100_2023_m5_bidask.npz",
                           "nas100_2024_m5_bidask.npz", "nas100_m5_bidask.npz"], 1.0, 0.01, 0.0, 20.0, 0.01)
MKT = GOLD
FILES = GOLD.files
PERIODS = {
    "design": (datetime(2024, 11, 9, tzinfo=UTC), datetime(2025, 11, 9, tzinfo=UTC)),
    "check": (datetime(2021, 11, 9, tzinfo=UTC), datetime(2024, 11, 9, tzinfo=UTC)),
    "latest": (datetime(2025, 11, 9, tzinfo=UTC), datetime(2026, 11, 9, tzinfo=UTC)),
}
YEARS = {f"{y}-{y + 1}": (datetime(y, 11, 9, tzinfo=UTC), datetime(y + 1, 11, 9, tzinfo=UTC))
         for y in range(2021, 2026)}
RISK = 0.035


def load_5m(files: list[str] | None = None) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    ts, bs, as_ = [], [], []
    for f in files or MKT.files:
        p = DD / f
        if not p.exists():
            continue
        d = np.load(p)
        ts.append(d["time"]), bs.append(d["bid"]), as_.append(d["ask"])
    t = np.concatenate(ts)
    order = np.argsort(t, kind="stable")
    t, b, a = t[order], np.concatenate(bs)[order], np.concatenate(as_)[order]
    keep = np.r_[True, np.diff(t) > 0]
    return t[keep], b[keep], a[keep]


def release_times() -> tuple[int, ...]:
    out = set()
    for name in ("us_releases_2021_2025.csv", "us_releases_2025_2026.csv"):
        with (ROOT / "data" / "releases" / name).open() as fh:
            for row in csv.DictReader(fh):
                out.add(int(datetime.strptime(row["utc"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC).timestamp()))
    return tuple(sorted(out))


class Data:
    def __init__(self, files: list[str] | None = None) -> None:
        from run_explorer_grid import _tradable

        from ashtar_bot.timeframes import aggregate_bidask

        t, b, a = load_5m(files)
        self.t5, self.b5, self.a5, _ = _tradable(t, b, a)
        self.t15, self.b15, self.a15, _ = aggregate_bidask(self.t5, self.b5, self.a5, "15m")
        self.M = ict.Market(self.t15, self.b15, self.a15)
        self.news = release_times()

    def idx(self, when: datetime) -> int:
        return int(np.searchsorted(self.M.t, int(when.timestamp())))


# ---------------------------------------------------------------- the default bot on any window
def default_run(D: Data, start: datetime, end: datetime, *, keep: bool = False, **over: object) -> dict:
    import emafeat
    from run_config_comparison import COMMON

    from ashtar_bot.historical_backtest import dukascopy_assumption, run_bidask_backtest

    kw = {k: v for k, v in COMMON.items() if not k.startswith("_")}
    kw.update({"ema_mode": "E4", "ema_source": "1h", "near_touch_atr": 0.15, "block_entry_hours_utc": (0, 2, 8, 20),
               "release_times": D.news, "release_before_minutes": 0, "release_after_minutes": 15, "bar_minutes": 15})
    kw.update(over)
    del emafeat, dukascopy_assumption
    c = MKT.costs()
    res = run_bidask_backtest(D.t15, D.b15, D.a15, costs=c, starting_balance=Decimal("2000"),
                              entry_not_before=start, entry_not_after=end, **kw)
    trades = [x for x in res["trade_list"] if isinstance(x, dict)]
    return summarize([(datetime.fromisoformat(str(x["exit_time"])) if x.get("exit_time") else start,
                       float(x["pnl"])) for x in trades], start, end, float(res["max_drawdown_pct_of_peak"]) * 100,
                     bool(res["halted"]), keep)


def summarize(rows: list[tuple[datetime, float]], start: datetime, end: datetime, max_dd: float, halted: bool,
              keep: bool = False) -> dict:
    pn = [p for _, p in rows]
    months: dict[str, float] = {}
    for when, p in rows:
        k = when.strftime("%Y-%m")
        months[k] = months.get(k, 0.0) + p
    wins, losses = sum(p for p in pn if p > 0), -sum(p for p in pn if p <= 0)
    span = (end - start).total_seconds() / (86400 * 30.4375)
    out = {"net": round(sum(pn), 2), "trades": len(pn), "per_month": round(len(pn) / span, 1),
           "pf": round(wins / losses, 2) if losses > 0 else None, "max_dd_pct": round(max_dd, 1),
           "win_rate": round(sum(p > 0 for p in pn) / len(pn), 3) if pn else None,
           "losing_months": sum(v < 0 for v in months.values()), "months": len(months), "halted": halted}
    if keep:
        out["monthly"] = {k: round(v, 2) for k, v in sorted(months.items())}
    return out


# ---------------------------------------------------------------- any outcome list on any window
def bot_run(D: Data, outs: list, start: datetime, end: datetime, keep: bool = False, risk: float = RISK) -> dict:
    """Same sizing and 27% halt as ict.equity_run, with month-by-month P&L."""
    M = D.M
    s, e = D.idx(start), D.idx(end)
    eq = peak = 2000.0
    max_dd = 0.0
    busy = -1
    rows: list[tuple[datetime, float]] = []
    halted = False
    for z in outs:
        if z.fill < s or z.fill >= e or z.fill <= busy:
            continue
        if eq <= peak * 0.73:
            halted = True
            break
        lots = MKT.lots(eq, risk, z.stop_dist, z.entry)
        if lots < MKT.step:
            continue
        pnl = (z.exit_price - z.entry) * z.side * lots * MKT.units - MKT.comm_rt * lots
        eq += pnl
        peak = max(peak, eq)
        max_dd = max(max_dd, (peak - eq) / peak * 100)
        busy = z.exit
        rows.append((datetime.fromtimestamp(int(M.t[z.exit]), UTC), float(pnl)))
    return summarize(rows, start, end, max_dd, halted, keep)


def scorecard(D: Data, outs: list) -> dict:
    return {**{p: bot_run(D, outs, *w) for p, w in PERIODS.items()},
            "years": {y: bot_run(D, outs, *w)["net"] for y, w in YEARS.items()}}


def default_scorecard(D: Data) -> dict:
    return {**{p: default_run(D, *w) for p, w in PERIODS.items()},
            "years": {y: default_run(D, *w)["net"] for y, w in YEARS.items()}}


# ---------------------------------------------------------------- several bots in one account
def default_trades(D: Data, start: datetime, end: datetime, **over: object) -> list[tuple[int, int, float]]:
    """(entry_ts, exit_ts, return on equity) for the default bot, run alone from $2,000 with no halt."""
    import dataclasses

    from run_config_comparison import COMMON

    from ashtar_bot.historical_backtest import dukascopy_assumption, run_bidask_backtest

    kw = {k: v for k, v in COMMON.items() if not k.startswith("_")}
    kw.update({"ema_mode": "E4", "ema_source": "1h", "near_touch_atr": 0.15, "block_entry_hours_utc": (0, 2, 8, 20),
               "release_times": D.news, "release_before_minutes": 0, "release_after_minutes": 15, "bar_minutes": 15,
               "trailing_halt": False, "halt_fraction": Decimal("0.99")})
    kw.update(over)
    del dataclasses, dukascopy_assumption
    c = MKT.costs()
    res = run_bidask_backtest(D.t15, D.b15, D.a15, costs=c, starting_balance=Decimal("2000"),
                              entry_not_before=start, entry_not_after=end, **kw)
    eq, out = 2000.0, []
    for x in sorted((x for x in res["trade_list"] if isinstance(x, dict)), key=lambda x: str(x["exit_time"])):
        ts = lambda s: int(datetime.fromisoformat(str(s)).timestamp())  # noqa: E731
        p = float(x["pnl"])
        out.append((ts(x["entry_time"]), ts(x["exit_time"]), p / eq))
        eq += p
    return out


def bot_trades(D: Data, outs: list, start: datetime, end: datetime, risk: float = RISK) -> list[tuple[int, int, float]]:
    s, e = D.idx(start), D.idx(end)
    eq, busy, out = 2000.0, -1, []
    for z in outs:
        if z.fill < s or z.fill >= e or z.fill <= busy:
            continue
        lots = MKT.lots(eq, risk, z.stop_dist, z.entry)
        if lots < MKT.step:
            continue
        pnl = (z.exit_price - z.entry) * z.side * lots * MKT.units - MKT.comm_rt * lots
        out.append((int(D.M.t[z.fill]), int(D.M.t[z.exit]) + 900, pnl / eq))
        eq += pnl
        busy = z.exit
    return out


def combine(streams: list[list[tuple[int, int, float]]], start: datetime, end: datetime, keep: bool = False) -> dict:
    """One $2,000 account: each trade risks the same share of equity it did alone, sized on equity at its entry.
    Trades of different bots may overlap. The 27% trailing halt stops new entries for good."""
    events = []
    for si, st in enumerate(streams):
        for i, (a, b, r) in enumerate(st):
            events.append((a, 0, si, i, r))
            events.append((b, 1, si, i, r))
    events.sort()
    eq = peak = 2000.0
    max_dd = 0.0
    snap: dict[tuple[int, int], float] = {}
    rows: list[tuple[datetime, float]] = []
    halted = False
    for when, kind, si, i, r in events:
        if kind == 0:
            if not halted:
                snap[(si, i)] = eq
            continue
        if (si, i) not in snap:
            continue
        p = r * snap.pop((si, i))
        eq += p
        peak = max(peak, eq)
        max_dd = max(max_dd, (peak - eq) / peak * 100)
        rows.append((datetime.fromtimestamp(when, UTC), p))
        if eq <= peak * 0.73:
            halted = True
    return summarize(rows, start, end, max_dd, halted, keep)


def efficiency(D: Data, minutes: int = 240, n: int = 20) -> tuple[np.ndarray, np.ndarray]:
    """Kaufman efficiency ratio of closed higher-timeframe bars: |net move| / sum of |moves| over n bars.
    Returns (close times, ER) so a value is only used after its bar has closed."""
    import ict as _ict

    kt, o, hh, ll, c = _ict._resample(D.M.t, D.M.o, D.M.h, D.M.lo, D.M.c, minutes)
    er = np.full(len(c), np.nan)
    d = np.abs(np.diff(c, prepend=c[0]))
    for i in range(n, len(c)):
        path = d[i - n + 1: i + 1].sum()
        er[i] = abs(c[i] - c[i - n]) / path if path > 0 else np.nan
    return kt + minutes * 60, er


def er_at(close_t: np.ndarray, er: np.ndarray, ts: int) -> float:
    j = int(np.searchsorted(close_t, ts, side="right")) - 1
    return float(er[j]) if j >= 0 else float("nan")


def daily_range_gate(D: Data, min_pct: float, days: int = 10) -> dict[str, np.ndarray]:
    """Per-15m-bar entry multiplier: 1 when the average daily range (high-low over close, %) of the last `days`
    completed days is at least min_pct, else 0. Only completed days are used."""
    import ict as _ict

    kt, o, hh, ll, c = _ict._resample(D.M.t, D.M.o, D.M.h, D.M.lo, D.M.c, 1440)
    rng = (hh - ll) / c * 100
    vol = np.array([np.nanmean(rng[max(0, i - days + 1): i + 1]) for i in range(len(rng))])
    j = np.searchsorted(kt + 86400, D.t15, side="right") - 1
    ok = np.where(j >= 0, vol[np.maximum(j, 0)] >= min_pct, False).astype(float)
    return {"buy": ok, "sell": ok.copy()}
