"""Can a trained model pick the bot's good trades? (research, backtest only)

    PYTHONPATH=src python3 reports/ml_study/run_ml.py

The bot still finds setups the usual way (15m NWE band touches, current engine default). A model
then scores each setup from ~60 market-structure, momentum, volatility and EMA-ribbon features
(`mlfeat.py`) and the bot skips (or halves) the ones it rates worst. The model is trained only on
trades that finished before the period it is tested on (walk-forward), so every test result is
out of sample:

- walk-forward folds (same as the R8 study): test Mar 9-May 9, May 9-Jul 9, Jul 9-Sep 9,
  Sep 9-Nov 8 2026, each trained on every earlier trade from Nov 9 2025
- held-out: one model trained on trades before Jul 9 2026, run Jul 9 - Nov 8 at 7 start dates

Pass rule (fixed before running): beat the default in at least 3 of 4 folds, on the held-out run
from Jul 9 and at 5 of 7 held-out starts. $2,000 start, $7/lot. Writes ml.json and README.md.
No broker, no orders.
"""

from __future__ import annotations

import json
import sys
import time
import warnings
from datetime import UTC, datetime, timedelta
from pathlib import Path

import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import TimeSeriesSplit
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[0] / "ema_grid"))
import engine  # noqa: E402
import mlfeat  # noqa: E402

warnings.filterwarnings("ignore")
SKIP_SHARE = 0.3  # skip setups scored in the bottom 30% of the training set's out-of-fold scores


def models() -> dict[str, object]:
    return {
        "boosted_trees": make_pipeline(
            SimpleImputer(strategy="median", keep_empty_features=True),
            HistGradientBoostingClassifier(
                max_depth=3, learning_rate=0.05, max_iter=150, min_samples_leaf=25, l2_regularization=1.0,
                random_state=0,
            ),
        ),
        "logistic": make_pipeline(SimpleImputer(strategy="median", keep_empty_features=True), StandardScaler(),
                                  LogisticRegression(C=0.1, max_iter=2000)),
    }


def population() -> list[dict]:
    """Every trade the default takes when nothing (halt, minimum lot) stops it: the training examples."""

    run = engine.run({"window": "full", "commission": True, "halt": False, "balance": 100000, "keep": True})
    return run["trade_rows"]


def fit_and_threshold(name: str, X: np.ndarray, y: np.ndarray) -> tuple[object, float]:
    oof = np.full(y.shape[0], np.nan)
    for train, test in TimeSeriesSplit(n_splits=4).split(X):
        if len(set(y[train])) < 2:
            continue
        m = models()[name]
        m.fit(X[train], y[train])
        oof[test] = m.predict_proba(X[test])[:, 1]
    model = models()[name]
    model.fit(X, y)
    finite = oof[np.isfinite(oof)]
    threshold = float(np.quantile(finite, SKIP_SHARE)) if finite.size else 0.0
    return model, threshold


def gate_from(model: object, threshold: float, F: mlfeat.Features, mode: str) -> tuple[dict, np.ndarray, np.ndarray]:
    pb = model.predict_proba(F.matrix(1))[:, 1]  # type: ignore[attr-defined]
    ps = model.predict_proba(F.matrix(-1))[:, 1]  # type: ignore[attr-defined]
    low = 0.0 if mode == "skip" else 0.5
    return {"buy": np.where(pb >= threshold, 1.0, low), "sell": np.where(ps >= threshold, 1.0, low)}, pb, ps


def main() -> None:
    began = time.time()
    t5, b5, a5, _ = engine.data("gold")[5]
    t15 = engine.data("gold")[15][0]
    F = mlfeat.Features(t5, b5, a5, t15)
    pop = population()
    when = np.array([datetime.fromisoformat(r["time"]) for r in pop])
    Xb, Xs = F.matrix(1), F.matrix(-1)
    X = np.array([Xb[r["i"]] if r["side"] > 0 else Xs[r["i"]] for r in pop])
    y = np.array([1 if r["r"] > 0 else 0 for r in pop])
    print(f"{len(pop)} setups, win rate {y.mean():.3f}, {X.shape[1]} features", flush=True)

    folds = [("wf1", engine.FOLDS[0]), ("wf2", engine.FOLDS[1]), ("wf3", engine.FOLDS[2]), ("wf4", engine.FOLDS[3])]
    base_folds = {f: engine.run({"window": f"{f}test", "commission": True})["net_pnl"] for f, _ in folds}
    base_oos = [engine.run({"window": "oos", "offset": o, "commission": True}) for o in engine.OFFSETS]
    print("baseline folds", base_folds, "held-out", base_oos[0]["net_pnl"], flush=True)

    results = []
    for name in models():
        for mode in ("skip", "half"):
            row: dict[str, object] = {"model": name, "mode": mode, "folds": {}, "auc": {}}
            beat = 0
            for f, (_, _, test_start, test_end) in folds:
                train = when < test_start - timedelta(days=1)
                model, thr = fit_and_threshold(name, X[train], y[train])
                gate, pb, ps = gate_from(model, thr, F, mode)
                res = engine.run({"window": f"{f}test", "commission": True, "kw": {"entry_gate": gate}})
                test = (when >= test_start) & (when < test_end)
                p_test = np.array([pb[r["i"]] if r["side"] > 0 else ps[r["i"]] for r in np.array(pop)[test]])
                auc = roc_auc_score(y[test], p_test) if len(set(y[test])) == 2 else None
                row["folds"][f] = {"net": res["net_pnl"], "baseline": base_folds[f], "trades": res["trades"],
                                   "dd": res["max_dd_pct"], "train_setups": int(train.sum())}
                row["auc"][f] = None if auc is None else round(float(auc), 3)
                beat += res["net_pnl"] > base_folds[f]
            split = datetime(2026, 7, 9, tzinfo=UTC)
            before = when < split - timedelta(days=1)
            model, thr = fit_and_threshold(name, X[before], y[before])
            gate, _, _ = gate_from(model, thr, F, mode)
            oos = [engine.run({"window": "oos", "offset": o, "commission": True, "kw": {"entry_gate": gate}})
                   for o in engine.OFFSETS]
            starts_beat = sum(a["net_pnl"] > b["net_pnl"] for a, b in zip(oos, base_oos, strict=True))
            row.update(
                folds_beat=beat,
                folds_total=round(sum(v["net"] for v in row["folds"].values()), 2),  # type: ignore[union-attr]
                baseline_folds_total=round(sum(base_folds.values()), 2),
                held_out=oos[0]["net_pnl"], held_out_dd=oos[0]["max_dd_pct"],
                held_out_trades_per_month=oos[0]["trades_per_month"], baseline_held_out=base_oos[0]["net_pnl"],
                held_out_starts_beat=starts_beat,
                passes=beat >= 3 and oos[0]["net_pnl"] > base_oos[0]["net_pnl"] and starts_beat >= 5,
            )
            results.append(row)
            print(name, mode, {k: row[k] for k in ("folds_beat", "folds_total", "held_out", "held_out_starts_beat",
                                                   "passes")}, "auc", row["auc"], flush=True)

    # Which features the held-out boosted model leans on (permutation-free proxy: logistic weights).
    split = datetime(2026, 7, 9, tzinfo=UTC)
    lr = models()["logistic"]
    keep = when < split - timedelta(days=1)
    lr.fit(X[keep], y[keep])  # type: ignore[attr-defined]
    coef = lr.named_steps["logisticregression"].coef_[0]  # type: ignore[attr-defined]
    top = sorted(zip(F.names, coef, strict=True), key=lambda kv: -abs(kv[1]))[:12]
    report = {
        "orders_sent": False,
        "setups": len(pop),
        "win_rate": round(float(y.mean()), 4),
        "features": F.names,
        "baseline": {"folds": base_folds, "held_out": base_oos[0], "held_out_starts": [r["net_pnl"] for r in base_oos]},
        "results": results,
        "logistic_top_weights": [(k, round(float(v), 3)) for k, v in top],
        "seconds": round(time.time() - began),
    }
    (HERE / "ml.json").write_text(json.dumps(report, indent=1, default=str))
    print("done", report["seconds"], "s")


if __name__ == "__main__":
    main()
