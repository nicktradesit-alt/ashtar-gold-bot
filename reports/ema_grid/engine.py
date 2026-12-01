"""Data loading, windows, gates and engine runs for the EMA grid study (backtest only, no broker).

Assumptions (labelled): $2,000 start, 3.5% risk (the default), stop_out accounting, 27% trailing halt,
10% daily cap, bid/ask fills from the Dukascopy file, $0 or $7 per lot round turn. Gold uses the repo's
Dukascopy research spec (100 oz per lot, 1:100, 0.01 lot). NAS100 uses the research spec from the
NAS100 study (0.01 lot, 1:100, $1 per point per lot); neither is broker metadata.
"""

from __future__ import annotations

import dataclasses
import sys
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "reports"))
sys.path.insert(0, str(ROOT / "reports" / "indicator_research"))
import emafeat  # noqa: E402
from run_config_comparison import COMMON, _rel  # noqa: E402
from run_explorer_grid import _tradable  # noqa: E402

from ashtar_bot.historical_backtest import dukascopy_assumption, run_bidask_backtest  # noqa: E402
from ashtar_bot.market_research import nas100_assumption  # noqa: E402
from ashtar_bot.timeframes import aggregate_bidask  # noqa: E402

BALANCE = Decimal("2000")
COMMISSION_RT = 7.0
HOURS = (0, 2, 8, 20)
DATA_START = datetime(2025, 11, 9, tzinfo=UTC)
SPLIT = datetime(2026, 7, 9, tzinfo=UTC)
DATA_END = datetime(2026, 11, 8, tzinfo=UTC)
OFFSETS = (0, 7, 14, 21, 28, 35, 42)
TUNE_OFFSETS = (0, 10, 20, 30, 40, 50, 60)
# Walk-forward: 4-month tune, next 2-month test, rolled by 2 months (see FOLDS).


def _d(y: int, m: int, day: int = 9) -> datetime:
    return datetime(y, m, day, tzinfo=UTC)


FOLDS = (
    (_d(2025, 11), _d(2026, 3), _d(2026, 3), _d(2026, 5)),
    (_d(2026, 1), _d(2026, 5), _d(2026, 5), _d(2026, 7)),
    (_d(2026, 3), _d(2026, 7), _d(2026, 7), _d(2026, 9)),
    (_d(2026, 5), _d(2026, 9), _d(2026, 9), _d(2026, 11, 8)),
)
DEFAULT_KW: dict[str, object] = {
    **COMMON,
    "ema_mode": "E4",
    "ema_source": "1h",
    "near_touch_atr": 0.15,
    **_rel("all", 0, 15),
    "block_entry_hours_utc": HOURS,
}
FILES = {"gold": "xauusd_m5_bidask.npz", "nas100": "nas100_m5_bidask.npz"}
_D: dict[str, dict] = {}


def months(a: datetime, b: datetime) -> float:
    return (b - a).total_seconds() / (86400 * 30.4375)


def window(name: str, offset: int = 0) -> tuple[datetime, datetime | None]:
    if name == "tune":
        return DATA_START + timedelta(days=offset), SPLIT
    if name == "oos":
        return SPLIT + timedelta(days=offset), None
    if name == "full":
        return DATA_START + timedelta(days=offset), None
    if name.startswith("wf"):  # wf<k>tune / wf<k>test
        f = FOLDS[int(name[2]) - 1]
        return (f[0], f[1]) if name.endswith("tune") else (f[2], f[3])
    raise ValueError(name)


def data(instr: str) -> dict:
    if instr not in _D:
        packed = np.load(ROOT / "data" / "dukascopy" / FILES[instr])
        t5, b5, a5, _ = _tradable(packed["time"], packed["bid"], packed["ask"])
        t15, b15, a15, _ = aggregate_bidask(t5, b5, a5, "15m")
        _D[instr] = {
            5: (t5, b5, a5, emafeat.Features(t5, b5, a5, t5)),
            15: (t15, b15, a15, emafeat.Features(t5, b5, a5, t15)),
        }
    return _D[instr]


def costs(instr: str, commission: bool):
    if instr == "gold":
        c = dukascopy_assumption()
        return dataclasses.replace(c, commission_per_side_per_lot=COMMISSION_RT / 2 if commission else 0.0)
    return nas100_assumption(
        min_lot=0.01,
        lot_step=0.01,
        leverage=100.0,
        tick_size=0.01,
        commission_per_side_per_lot=COMMISSION_RT / 2 if commission else 0.0,
    ).to_costs()


def gate(cand: dict | None, F: emafeat.Features) -> dict[str, np.ndarray] | None:
    """cand: {"filter": cond|None, "half": cond|None, "ssize": "tf|lo|hi|with|against"|None, "random": (p, seed)}."""
    if not cand:
        return None
    buy = np.ones(F.n)
    sell = np.ones(F.n)
    if cand.get("filter"):
        b, s = F.cond(cand["filter"])
        buy *= b
        sell *= s
    if cand.get("half"):
        b, s = F.cond(cand["half"])
        buy *= np.where(b, 1.0, 0.5)
        sell *= np.where(s, 1.0, 0.5)
    if cand.get("ssize"):
        tf, lo, hi, pol = cand["ssize"].split("|")
        sc = F.score[int(tf)]
        fin = np.isfinite(sc)
        for arr, v in ((buy, sc), (sell, 1 - sc)):
            v = v if pol == "with" else 1 - v
            m = np.where(v >= float(hi), 1.0, np.where(v >= float(lo), 0.5, 0.0))
            arr *= np.where(fin, m, 1.0)
    if cand.get("random"):
        p, seed = cand["random"]
        rng = np.random.default_rng(seed)
        keep = rng.random(F.n) >= p
        buy *= keep
        sell *= keep
    return {"buy": buy, "sell": sell}


def r_of(trades: list[dict], contract: float) -> list[float]:
    out = []
    for t in trades:
        risk = float(t["stop_distance"]) * float(t["lots"]) * contract
        out.append(float(t["pnl"]) / risk if risk > 0 else 0.0)
    return out


def run(spec: dict) -> dict:
    """spec: instr, tf, cand, window, offset, commission, kw (extra), halt (bool), keep (bool)."""
    instr, tf = spec.get("instr", "gold"), int(spec.get("tf", 15))
    t, b, a, F = data(instr)[tf]
    start, end = window(spec["window"], int(spec.get("offset", 0)))
    kw = {k: v for k, v in DEFAULT_KW.items() if not k.startswith("_")}
    kw["bar_minutes"] = tf
    kw.update(spec.get("kw") or {})
    if not spec.get("halt", True):  # attribution population only: no halt of any kind
        kw["trailing_halt"] = False
        kw["halt_fraction"] = Decimal("0.99")
    g = gate(spec.get("cand"), F)
    if g is not None:
        kw["entry_gate"] = g
    c = costs(instr, bool(spec.get("commission", True)))
    res = run_bidask_backtest(
        t,
        b,
        a,
        costs=c,
        starting_balance=Decimal(str(spec.get("balance", BALANCE))),
        entry_not_before=start,
        entry_not_after=end,
        **kw,
    )
    trades = [x for x in res["trade_list"] if isinstance(x, dict)]
    pn = [float(x["pnl"]) for x in trades]
    rv = r_of(trades, float(c.contract_oz))
    mo = months(start, end or DATA_END)
    row = {
        "trades": len(pn),
        "trades_per_month": round(len(pn) / mo, 1),
        "net_pnl": round(float(res["net_pnl"]), 2),
        "win_rate": round(sum(p >= 0.005 for p in pn) / len(pn), 4) if pn else None,
        "max_dd_pct": round(100 * float(res["max_drawdown_pct_of_peak"]), 2),
        "avg_r": round(float(np.mean(rv)), 3) if rv else None,
        "halted": bool(res["halted"]),
        "orders_sent": False,
    }
    if spec.get("keep"):
        row["trade_rows"] = [
            {
                "i": int(x["entry_index"]),
                "side": 1 if x["side"] == "buy" else -1,
                "r": r,
                "pnl": float(x["pnl"]),
                "time": str(x["entry_time"]),
            }  # fmt: skip
            for x, r in zip(trades, rv, strict=True)
        ]
    return {**{k: v for k, v in spec.items() if k not in ("keep",)}, **row}
