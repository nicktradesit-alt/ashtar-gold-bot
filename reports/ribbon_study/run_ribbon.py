"""The owner's EMA ribbon (25, 50, 75, 100, 150, 200) as filters on the gold bot (research, backtest only).

    PYTHONPATH=src python3 reports/ribbon_study/run_ribbon.py

Uses the same engine, data, costs, windows and pass rule as Grok's EMA grid study (Task R8,
reports/ema_grid), so the results are directly comparable:

- baseline = the current engine default (15m entries, E4 1h EMA 25/50, hour block 0/2/8/20, $7/lot)
- stage 1: every rule on the tune window (median of 7 start dates, Nov 9 2025 - Jul 9 2026)
- stage 2: rules that beat the baseline in tune are run held-out (Jul 9 - Nov 8 2026, 7 start dates)
  and in the 4 walk-forward test folds
- pass rule (fixed before running): beat the baseline on the tune median, the held-out run from
  Jul 9, at least 5 of 7 held-out starts and at least 3 of 4 walk-forward test folds

Each ribbon feature for an entry bar opening at T uses only bars that had closed by T.
Writes reports/ribbon_study/ribbon.json and README.md. No broker, no orders.
"""

from __future__ import annotations

import json
import statistics
import sys
import time
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "reports" / "ema_grid"))
sys.path.insert(0, str(ROOT / "reports" / "indicator_research"))
import engine  # noqa: E402
import ta  # noqa: E402
from emafeat import _resample  # noqa: E402

RIBBON = (25, 50, 75, 100, 150, 200)
TFS = (15, 60, 240)
TF_NAME = {15: "15m", 60: "1h", 240: "4h"}


class Ribbon:
    """Ribbon features aligned to the 15m entry bars."""

    def __init__(self) -> None:
        t15, _, _, _ = engine.data("gold")[15]
        t5, b5, a5, _ = engine.data("gold")[5]
        mid = (b5 + a5) / 2
        T = t15.astype(np.int64)
        self.n = T.shape[0]
        i5 = np.searchsorted(t5 + 300, T, side="right") - 1
        price = np.where(i5 >= 0, mid[np.maximum(i5, 0), 3], np.nan)
        self.f: dict[str, np.ndarray] = {}
        for tf in TFS:
            kt, _, kh, kl, kc = _resample(t5, mid[:, 0], mid[:, 1], mid[:, 2], mid[:, 3], tf)
            idx = np.searchsorted(kt + tf * 60, T, side="right") - 1
            ok = idx >= 0
            ii = np.maximum(idx, 0)

            def al(x: np.ndarray, ok: np.ndarray = ok, ii: np.ndarray = ii) -> np.ndarray:
                return np.where(ok, x[ii], np.nan)

            emas = {n: ta.ema(kc, n) for n in RIBBON}
            atr = ta.atr(kh, kl, kc, 14)
            stack = np.stack([emas[n] for n in RIBBON], axis=1)
            up = np.all(stack[:, :-1] > stack[:, 1:], axis=1)
            down = np.all(stack[:, :-1] < stack[:, 1:], axis=1)
            ordered = (stack[:, :-1] > stack[:, 1:]).sum(axis=1) / (len(RIBBON) - 1)
            width = (stack.max(axis=1) - stack.min(axis=1)) / atr
            per_day = 24 * 60 // tf
            width_pct = ta.rolling_percentile(width, max(10 * per_day, 30)) / 100  # 0-1
            slope200 = (emas[200] - np.concatenate([np.full(5, np.nan), emas[200][:-5]])) / atr
            ready = np.isfinite(emas[200])
            name = TF_NAME[tf]
            self.f[f"{name}_up"] = al(np.where(ready, up, np.nan).astype(float))
            self.f[f"{name}_down"] = al(np.where(ready, down, np.nan).astype(float))
            self.f[f"{name}_ordered"] = al(np.where(ready, ordered, np.nan))
            self.f[f"{name}_width_pct"] = al(np.where(ready, width_pct, np.nan))
            self.f[f"{name}_slope200"] = al(np.where(ready, slope200, np.nan))
            e200 = al(emas[200])
            top = al(stack.max(axis=1))
            bottom = al(stack.min(axis=1))
            self.f[f"{name}_above200"] = np.where(np.isfinite(e200), (price > e200).astype(float), np.nan)
            self.f[f"{name}_above_all"] = np.where(np.isfinite(top), (price > top).astype(float), np.nan)
            self.f[f"{name}_below_all"] = np.where(np.isfinite(bottom), (price < bottom).astype(float), np.nan)
            self.f[f"{name}_inside"] = np.where(
                np.isfinite(top), ((price <= top) & (price >= bottom)).astype(float), np.nan
            )

    def rule(self, name: str) -> tuple[np.ndarray, np.ndarray]:
        """(buy_ok, sell_ok). Undefined features pass (no filter during warm-up)."""

        tf, kind = name.split(":")
        f = self.f
        def ok(x: np.ndarray) -> np.ndarray:
            return ~np.isfinite(x) | (x == 1)
        if kind == "stack_with":
            return ok(f[f"{tf}_up"]), ok(f[f"{tf}_down"])
        if kind == "not_stack_against":
            up, down = f[f"{tf}_up"], f[f"{tf}_down"]
            return ~(np.isfinite(down) & (down == 1)), ~(np.isfinite(up) & (up == 1))
        if kind == "mostly_ordered_with":
            v = f[f"{tf}_ordered"]
            return ~np.isfinite(v) | (v >= 0.8), ~np.isfinite(v) | (v <= 0.2)
        if kind == "price_side_200":
            v = f[f"{tf}_above200"]
            return ok(v), ~np.isfinite(v) | (v == 0)
        if kind == "price_side_200_against":
            v = f[f"{tf}_above200"]
            return ~np.isfinite(v) | (v == 0), ok(v)
        if kind == "not_beyond_ribbon_against":
            return ~(f[f"{tf}_below_all"] == 1), ~(f[f"{tf}_above_all"] == 1)
        if kind == "inside_ribbon":
            v = f[f"{tf}_inside"]
            return ok(v), ok(v)
        if kind == "outside_ribbon":
            v = f[f"{tf}_inside"]
            return ~np.isfinite(v) | (v == 0), ~np.isfinite(v) | (v == 0)
        if kind == "slope200_with":
            v = f[f"{tf}_slope200"]
            return ~np.isfinite(v) | (v > 0), ~np.isfinite(v) | (v < 0)
        if kind == "not_compressed":
            v = f[f"{tf}_width_pct"]
            return ~np.isfinite(v) | (v > 0.3), ~np.isfinite(v) | (v > 0.3)
        if kind == "not_wide":
            v = f[f"{tf}_width_pct"]
            return ~np.isfinite(v) | (v < 0.7), ~np.isfinite(v) | (v < 0.7)
        raise ValueError(name)


KINDS = ("stack_with", "not_stack_against", "mostly_ordered_with", "price_side_200", "price_side_200_against",
         "not_beyond_ribbon_against", "inside_ribbon", "outside_ribbon", "slope200_with", "not_compressed",
         "not_wide")


def gate_for(r: Ribbon, rule: str, mode: str) -> dict[str, np.ndarray]:
    buy, sell = r.rule(rule)
    if mode == "skip":
        return {"buy": buy.astype(float), "sell": sell.astype(float)}
    return {"buy": np.where(buy, 1.0, 0.5), "sell": np.where(sell, 1.0, 0.5)}


def run(gate: dict[str, np.ndarray] | None, window: str, offset: int = 0, kw: dict | None = None) -> dict:
    extra = dict(kw or {})
    if gate is not None:
        extra["entry_gate"] = gate
    return engine.run({"window": window, "offset": offset, "commission": True, "kw": extra})


def tune_median(gate: dict | None, kw: dict | None = None) -> tuple[float, list[dict]]:
    rows = [run(gate, "tune", off, kw) for off in engine.TUNE_OFFSETS]
    return statistics.median(r["net_pnl"] for r in rows), rows


def stage2(gate: dict | None, kw: dict | None = None) -> dict:
    oos = run(gate, "oos", 0, kw)
    oos_starts = [run(gate, "oos", off, kw)["net_pnl"] for off in engine.OFFSETS]
    wf = [run(gate, f"wf{k}test", 0, kw)["net_pnl"] for k in range(1, 5)]
    full = run(gate, "full", 0, kw)
    return {"oos": oos, "oos_starts": oos_starts, "wf": wf, "full": full}


def main() -> None:
    began = time.time()
    r = Ribbon()
    base_med, base_rows = tune_median(None)
    base2 = stage2(None)
    print(f"baseline tune median {base_med} oos {base2['oos']['net_pnl']} full {base2['full']['net_pnl']}", flush=True)
    candidates: list[tuple[str, dict | None, dict | None]] = []
    for tf in ("15m", "1h", "4h"):
        for kind in KINDS:
            for mode in ("skip", "half"):
                candidates.append((f"{tf}:{kind}:{mode}", gate_for(r, f"{tf}:{kind}", mode), None))
    # The two settings in ashtar_v2, re-checked under this stricter protocol and the new hour-block default.
    candidates += [
        ("settings:mode_1h", None, {"mode": "1h"}),
        ("settings:near_touch_0.2", None, {"near_touch_atr": 0.2}),
        ("settings:ashtar_v2 (1h + near 0.2)", None, {"mode": "1h", "near_touch_atr": 0.2}),
    ]
    results = []
    for name, gate, kw in candidates:
        med, rows = tune_median(gate, kw)
        row = {"rule": name, "tune_median": med, "tune_trades_per_month": statistics.median(
            x["trades_per_month"] for x in rows)}
        if med > base_med:
            s2 = stage2(gate, kw)
            oos = s2["oos"]["net_pnl"]
            starts_beat = sum(a > b for a, b in zip(s2["oos_starts"], base2["oos_starts"], strict=True))
            wf_beat = sum(a > b for a, b in zip(s2["wf"], base2["wf"], strict=True))
            row.update(
                oos=oos, oos_dd=s2["oos"]["max_dd_pct"], oos_trades_per_month=s2["oos"]["trades_per_month"],
                oos_starts_beat=starts_beat, wf_beat=wf_beat, full=s2["full"]["net_pnl"],
                full_dd=s2["full"]["max_dd_pct"], full_trades=s2["full"]["trades"],
                passes=oos > base2["oos"]["net_pnl"] and starts_beat >= 5 and wf_beat >= 3,
            )
        results.append(row)
        print(name, {k: v for k, v in row.items() if k != "rule"}, flush=True)
    report = {
        "orders_sent": False,
        "ribbon": RIBBON,
        "baseline": {"tune_median": base_med, "oos": base2["oos"], "oos_starts": base2["oos_starts"],
                     "wf": base2["wf"], "full": base2["full"]},
        "results": results,
        "seconds": round(time.time() - began),
    }
    (HERE / "ribbon.json").write_text(json.dumps(report, indent=1, default=str))
    print(f"done in {report['seconds']}s")


if __name__ == "__main__":
    main()
