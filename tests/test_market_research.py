from __future__ import annotations

import json
import subprocess
import sys
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

import numpy as np
import pytest

from ashtar_bot.market_research import (
    ResearchSpec,
    correlation,
    monthly_rows,
    nas100_assumption,
    pick_price_scale,
    r_multiples,
    summarize,
    verdict,
)
from ashtar_bot.risk import InstrumentSpec, size_by_risk

ROOT = Path(__file__).resolve().parents[1]


def test_price_scale_detection() -> None:
    assert pick_price_scale([20_123_456, 20_200_000], 5000, 40000) == 1000.0
    assert pick_price_scale([2_612_340], 1000, 5000) == 1000.0
    assert pick_price_scale([12], 5000, 40000) is None
    assert pick_price_scale([], 1, 2) is None


def test_research_spec_is_labelled_and_cannot_size_a_live_order() -> None:
    spec = nas100_assumption()
    assert isinstance(spec, ResearchSpec) and not isinstance(spec, InstrumentSpec)
    assert "RESEARCH ASSUMPTION" in spec.label and "not any broker" in spec.label
    with pytest.raises((AttributeError, TypeError)):
        size_by_risk(
            equity=Decimal("2000"), entry=Decimal("20000"), stop=Decimal("19950"),
            spec=spec,  # type: ignore[arg-type]
            risk_fraction=Decimal("0.01"), max_notional_fraction=Decimal("10"),
        )
    costs = spec.to_costs()
    assert costs.contract_oz == 1.0 and costs.tick_cost_per_lot == pytest.approx(0.1)


def test_r_multiples_months_and_summary() -> None:
    trades = [
        {"pnl": 20.0, "stop_distance": 50.0, "lots": 0.4, "exit_time": "2026-01-05T10:00:00+00:00"},
        {"pnl": -20.0, "stop_distance": 50.0, "lots": 0.4, "exit_time": "2026-01-20T10:00:00+00:00"},
        {"pnl": 40.0, "stop_distance": 50.0, "lots": 0.4, "exit_time": "2026-02-02T10:00:00+00:00"},
    ]
    assert r_multiples(trades, 1.0) == [1.0, -1.0, 2.0]
    rows = monthly_rows(trades, 1000.0)
    assert [row["month"] for row in rows] == ["2026-01", "2026-02"]
    assert rows[0]["pnl"] == 0.0 and rows[1]["pct"] == 4.0
    summary = summarize({"trade_list": trades, "max_drawdown": 20.123, "halted": False}, 1000.0, 1.0)
    assert summary["avg_r"] == pytest.approx(0.667, abs=1e-3) and summary["profit_factor"] == 3.0
    assert summary["max_drawdown"] == 20.12


def test_correlation_and_verdict() -> None:
    a = {"2026-01": 1.0, "2026-02": 2.0, "2026-03": 3.0, "2026-04": 4.0}
    assert correlation(a, a) == 1.0
    assert correlation(a, {k: -v for k, v in a.items()}) == -1.0
    assert correlation(a, {"2026-01": 1.0}) is None
    good = {"avg_r": 0.2, "trades": 150}
    assert verdict(good, {"avg_r": 0.1}, 0.2)["passes"] is True
    assert verdict(good, {"avg_r": -0.1}, 0.2)["passes"] is False
    assert verdict(good, {"avg_r": 0.1}, 0.8)["passes"] is False
    assert verdict({"avg_r": 0.2, "trades": 40}, {"avg_r": 0.1}, None)["passes"] is False


def test_backtest_script_runs_end_to_end_on_labelled_synthetic_data(tmp_path: Path) -> None:
    rng = np.random.default_rng(11)
    start = int(datetime(2026, 6, 1, tzinfo=UTC).timestamp())
    times = []
    stamp = start
    while len(times) < 12000:
        moment = datetime.fromtimestamp(stamp, tz=UTC)
        if not (moment.weekday() == 5 or (moment.weekday() == 6 and moment.hour < 22)):
            times.append(stamp)
        stamp += 300
    close = 20000 + np.cumsum(rng.normal(0, 8, len(times)))
    open_ = np.r_[close[0], close[:-1]]
    bid = np.c_[open_, np.maximum(open_, close) + 3, np.minimum(open_, close) - 3, close]
    data = tmp_path / "nas_m5_bidask.npz"
    np.savez_compressed(data, time=np.array(times, dtype=np.int64), bid=bid, ask=bid + 1.0)
    (tmp_path / "nas_m5_bidask.meta.json").write_text(json.dumps({"instrument": "SYNTHETIC", "synthetic_fill": True}))
    script = ROOT / "scripts" / "run_nas100_backtest.py"
    refused = subprocess.run([sys.executable, str(script), "--data", str(data)], capture_output=True, text=True)
    assert refused.returncode != 0 and "Refusing" in refused.stderr
    out = tmp_path / "report"
    done = subprocess.run(
        [sys.executable, str(script), "--data", str(data), "--out", str(out), "--allow-synthetic"],
        capture_output=True, text=True, cwd=tmp_path,
    )
    assert done.returncode == 0, done.stderr
    report = json.loads(out.with_suffix(".json").read_text())
    assert report["orders_sent"] is False
    assert set(report["results"]) == {"current_default", "readme_locked_rule"}
    assert "RESEARCH ASSUMPTION" in out.with_suffix(".md").read_text()


def test_nas100_assumption_tick_size_can_be_overridden() -> None:
    spec = nas100_assumption(min_lot=0.01, lot_step=0.01, leverage=100.0, tick_size=0.01)
    costs = spec.to_costs()
    assert costs.min_lot == 0.01
    assert costs.leverage == 100.0
    assert costs.tick_size == 0.01
    assert costs.tick_cost_per_lot == pytest.approx(0.01)
    assert "RESEARCH ASSUMPTION" in costs.label
