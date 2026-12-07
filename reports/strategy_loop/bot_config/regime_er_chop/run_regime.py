"""Kaufman efficiency ratio and Choppiness Index as regime gates on the default bot (research, backtest only).

    PYTHONPATH=src python3 reports/strategy_loop/bot_config/regime_er_chop/run_regime.py

Same engine, data, costs, windows and pass rule as reports/ribbon_study. Indicator value used for an entry bar
opening at T comes only from bars closed by T. No broker, no orders.
"""
from __future__ import annotations

import json
import statistics
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(ROOT / "reports" / "ema_grid"))
sys.path.insert(0, str(ROOT / "reports" / "indicator_research"))
import engine  # noqa: E402
import ta  # noqa: E402
from emafeat import _resample  # noqa: E402


def er(c: np.ndarray, n: int) -> np.ndarray:
    """Kaufman efficiency ratio, signed: net change over n bars / sum of |bar changes|."""
    out = np.full(c.shape[0], np.nan)
    d = np.abs(np.diff(c, prepend=c[0]))
    cs = np.cumsum(d)
    for i in range(n, c.shape[0]):
        path = cs[i] - cs[i - n]
        out[i] = (c[i] - c[i - n]) / path if path > 0 else 0.0
    return out


def chop(h: np.ndarray, lo: np.ndarray, c: np.ndarray, n: int) -> np.ndarray:
    """Choppiness Index: 100 * log10(sum TR / (HH - LL)) / log10(n). High = choppy."""
    tr = ta.true_range(h, lo, c)
    out = np.full(c.shape[0], np.nan)
    cs = np.cumsum(tr)
    hh, ll = ta.rolling_max(h, n), ta.rolling_min(lo, n)
    for i in range(n, c.shape[0]):
        rng = hh[i] - ll[i]
        if rng > 0:
            out[i] = 100 * np.log10((cs[i] - cs[i - n]) / rng) / np.log10(n)
    return out


def features() -> dict[str, np.ndarray]:
    t15 = engine.data("gold")[15][0].astype(np.int64)
    t5, b5, a5, _ = engine.data("gold")[5]
    mid = (b5 + a5) / 2
    f: dict[str, np.ndarray] = {}
    for tf in (15, 60):
        kt, _, kh, kl, kc = _resample(t5, mid[:, 0], mid[:, 1], mid[:, 2], mid[:, 3], tf)
        idx = np.searchsorted(kt + tf * 60, t15, side="right") - 1
        ok = idx >= 0
        ii = np.maximum(idx, 0)
        name = "15m" if tf == 15 else "1h"
        for n in (10, 20):
            f[f"er{n}_{name}"] = np.where(ok, er(kc, n)[ii], np.nan)
        f[f"chop14_{name}"] = np.where(ok, chop(kh, kl, kc, 14)[ii], np.nan)
    return f


def candidates(f: dict[str, np.ndarray]) -> list[tuple[str, np.ndarray, np.ndarray]]:
    """(name, buy_ok, sell_ok). NaN (warm-up) passes."""
    out = []
    def passv(m: np.ndarray, x: np.ndarray) -> np.ndarray:
        return ~np.isfinite(x) | m
    for tf in ("15m", "1h"):
        x = np.abs(f[f"er20_{tf}"])
        for thr in (0.3, 0.5):  # skip when the last 20 bars were one-directional (trend too clean to fade)
            m = passv(x < thr, x)
            out.append((f"{tf}:|ER20|<{thr}", m, m))
        c = f[f"chop14_{tf}"]
        for thr in (38.2, 50.0):  # skip when trending (low choppiness)
            m = passv(c > thr, c)
            out.append((f"{tf}:CHOP14>{thr}", m, m))
    for tf in ("15m", "1h"):
        x = f[f"er10_{tf}"]
        for thr in (0.5, 0.7):  # skip fading a very efficient move (buy after strong fall / sell after strong rise)
            out.append((f"{tf}:fade_ER10>-{thr}", passv(x > -thr, x), passv(x < thr, x)))
    return out


def run(gate: dict | None, window: str, offset: int = 0) -> dict:
    extra = {"entry_gate": gate} if gate is not None else {}
    return engine.run({"window": window, "offset": offset, "commission": True, "kw": extra})


def tune_median(g: dict | None) -> tuple[float, float]:
    rows = [run(g, "tune", o) for o in engine.TUNE_OFFSETS]
    return statistics.median(r["net_pnl"] for r in rows), statistics.median(r["trades_per_month"] for r in rows)


def stage2(g: dict | None) -> dict:
    return {
        "oos": run(g, "oos"),
        "oos_starts": [run(g, "oos", o)["net_pnl"] for o in engine.OFFSETS],
        "wf": [run(g, f"wf{k}test")["net_pnl"] for k in range(1, 5)],
        "full": run(g, "full"),
    }


def main() -> None:
    f = features()
    base_med, base_tpm = tune_median(None)
    b2 = stage2(None)
    print("baseline", base_med, b2["oos"]["net_pnl"], b2["wf"], flush=True)
    rows = []
    for name, buy, sell in candidates(f):
        for mode in ("skip", "half"):
            g = ({"buy": buy.astype(float), "sell": sell.astype(float)} if mode == "skip"
                 else {"buy": np.where(buy, 1.0, 0.5), "sell": np.where(sell, 1.0, 0.5)})
            med, tpm = tune_median(g)
            row = {"rule": f"{name}:{mode}", "tune_median": med, "tune_trades_per_month": tpm}
            s2 = stage2(g)  # run every candidate through stage 2 (full grid reported)
            sb = sum(a > b for a, b in zip(s2["oos_starts"], b2["oos_starts"], strict=True))
            wb = sum(a > b for a, b in zip(s2["wf"], b2["wf"], strict=True))
            row.update(oos=s2["oos"]["net_pnl"], oos_dd=s2["oos"]["max_dd_pct"], oos_starts_beat=sb, wf_beat=wb,
                       full=s2["full"]["net_pnl"], full_trades=s2["full"]["trades"],
                       passes=bool(med > base_med and s2["oos"]["net_pnl"] > b2["oos"]["net_pnl"] and sb >= 5 and wb >= 3))
            rows.append(row)
            print(row, flush=True)
    (HERE / "regime.json").write_text(json.dumps({
        "orders_sent": False,
        "baseline": {"tune_median": base_med, "oos": b2["oos"]["net_pnl"], "oos_starts": b2["oos_starts"],
                     "wf": b2["wf"], "full": b2["full"]["net_pnl"]},
        "grid": rows}, indent=1))


if __name__ == "__main__":
    main()
