"""Unit tests for the NAS100 all-config comparison helpers. No live broker, no orders."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "reports"))

import run_nas100_all_configs as nas  # noqa: E402
from run_config_comparison import ALIASES, CONFIGS, CURRENT_ID, DD_LIMIT  # noqa: E402


def _run(pnl: float, dd: float, halted: bool = False, trades_per_month: float = 10.0, wr: float = 0.6) -> dict:
    return {
        "net_pnl": pnl,
        "max_drawdown_pct_of_peak": dd,
        "halted": halted,
        "trades_per_month": trades_per_month,
        "win_rate": wr,
        "profit_factor": 1.1,
        "avg_r": 0.1,
        "worst_loss": -50.0,
        "monthly": {"full11": {"median": 10.0, "worst": -20.0, "pct_profitable": 54.5}, "rows": []},
    }


def _item(
    config_id: str,
    pnl: float,
    dd: float,
    *,
    halted: bool = False,
    spec_id: str = nas.SPEC_SENS,
    session: str = "rth",
) -> dict:
    full_7 = _run(pnl, dd, halted)
    return {
        "id": nas.run_id(config_id, spec_id, session),
        "config_id": config_id,
        "spec_id": spec_id,
        "session": session,
        "eligible": nas.is_eligible(full_7),
        "full_0": _run(pnl + 100, dd),
        "full_7": full_7,
        "h1_7": _run(pnl / 2, dd),
        "h2_7": _run(pnl / 3, dd),
        "start_median_7": pnl,
    }


def test_unique_pinned_config_count_matches_gold_comparison() -> None:
    ids = [config_id for config_id, *_ in CONFIGS]
    assert CURRENT_ID in ids
    assert len(ids) == len(set(ids))
    unique = [config_id for config_id in ids if config_id not in ALIASES]
    assert len(unique) == 36
    assert ALIASES["release-all-0/+15"] == CURRENT_ID


def test_eligibility_requires_not_halted_and_dd_at_most_27() -> None:
    assert nas.is_eligible({"halted": False, "max_drawdown_pct_of_peak": 27.0})
    assert nas.is_eligible({"halted": False, "max_drawdown_pct_of_peak": 16.9})
    assert not nas.is_eligible({"halted": True, "max_drawdown_pct_of_peak": 10.0})
    assert not nas.is_eligible({"halted": False, "max_drawdown_pct_of_peak": 27.01})
    assert DD_LIMIT == 27.0


def test_rank_eligible_orders_by_pnl_after_7_and_skips_aliases() -> None:
    items = [
        _item("near-0.2-E4", 400, 18.0, session="all"),
        _item("current-default", 500, 17.0, session="rth"),
        _item("release-all-0/+15", 500, 17.0, session="rth"),
        _item("explorer-7/25/full", 900, 40.0, halted=False),
        _item("orig-default-mult3-1h+4h", 100, 20.0, halted=True),
    ]
    ranked = nas.rank_eligible(items)
    assert [item["config_id"] for item in ranked] == ["current-default", "near-0.2-E4"]
    assert all(item["full_7"]["max_drawdown_pct_of_peak"] <= 27 for item in ranked)
    assert all(not item["full_7"]["halted"] for item in ranked)


def test_expand_covers_both_specs_and_cash_hours() -> None:
    jobs = nas._expand()
    # 37 listed configs × 2 specs × 2 sessions × (2 full + 2 halves + 6 extra starts)
    assert len(jobs) == 37 * 2 * 2 * 10
    sample = [job for job in jobs if job["config_id"] == CURRENT_ID and job["window"] == "full" and job["offset"] == 0]
    keys = {(job["spec_id"], job["session"], job["commission"]) for job in sample}
    assert (nas.SPEC_REPO, "all", True) in keys
    assert (nas.SPEC_REPO, "rth", True) in keys
    assert (nas.SPEC_SENS, "all", True) in keys
    assert (nas.SPEC_SENS, "rth", True) in keys
    assert all(job["session"] in ("all", "rth") for job in jobs)


def test_specs_are_labelled_research_assumptions() -> None:
    catalog = nas.spec_catalog()
    for info in catalog.values():
        label = str(info["label"]).lower()
        assert "research assumption" in label
        assert "not any broker" in label or "not any broker's" in label


def test_combined_portfolio_drawdown_from_two_books() -> None:
    gold = [
        {"exit_time": "2026-01-10T12:00:00+00:00", "pnl": 100.0},
        {"exit_time": "2026-02-10T12:00:00+00:00", "pnl": -50.0},
    ]
    nas100 = [
        {"exit_time": "2026-01-15T12:00:00+00:00", "pnl": 80.0},
        {"exit_time": "2026-02-05T12:00:00+00:00", "pnl": -120.0},
    ]
    # Path from 2000: +100 -> 2100; +80 -> 2180; -120 -> 2060 (dd 120 / 2180); -50 -> 2010.
    result = nas.combined_portfolio(gold, nas100, 2000.0)
    assert result["net_pnl"] == 10.0
    assert result["ending_equity"] == 2010.0
    assert result["gold_pnl"] == 50.0
    assert result["nas100_pnl"] == -40.0
    assert result["trades"] == 4
    assert result["max_drawdown"] == 170.0  # 2180 -> 2010
    assert result["max_drawdown_pct_of_peak"] == round(170.0 / 2180.0 * 100, 2)
    assert result["orders_sent"] is False


def test_markdown_flags_cash_hours_in_sample_and_assumed_specs() -> None:
    items = [_item("current-default", 425.0, 24.0, session="rth", spec_id=nas.SPEC_SENS)]
    gold_rows = [
        {
            "id": "current-default",
            "eligible": True,
            "start_median_7": 400.0,
            "full_7": _run(528.3, 16.86, trades_per_month=33.7, wr=0.6658),
        }
    ]
    payload = {
        "data": {
            "nas100": {
                "raw_m5": 105120,
                "tradable_m5": 80000,
                "bars_15m": 30000,
            }
        }
    }
    text = nas.write_markdown(items, [], gold_rows, {}, payload)
    assert "in-sample" in text.lower()
    assert "9:30" in text and "16:00" in text
    assert "research assumptions" in text.lower() or "research assumption" in text.lower()
    assert "not a forecast" in text.lower()
    assert "engine default" in text.lower()
    assert "not adopted" in text.lower() or "does **not** change" in text.lower()
    assert "one-year" in text.lower() or "one-year historical" in text.lower()
    assert "0.1 lot" in text and "0.01 lot" in text
    assert "current-default" in text
    # No unlabelled profit claim in the title or ranking preamble.
    assert "guaranteed" not in text.lower()
    assert "will profit" not in text.lower()


def test_load_real_pack_refuses_synthetic_or_missing_meta(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    npz = tmp_path / "usatechidxusd_m5_bidask.npz"
    npz.write_bytes(b"not-a-real-npz")
    meta = tmp_path / "usatechidxusd_m5_bidask.meta.json"
    meta.write_text(json.dumps({
        "source": "https://datafeed.dukascopy.com/datafeed/USATECHIDXUSD",
        "synthetic_fill": True,
        "m5_bars": 105120,
    }))
    monkeypatch.setattr(nas, "find_data_file", lambda name: npz)
    with pytest.raises(SystemExit, match="not labelled as real"):
        nas.load_real_pack("usatechidxusd_m5_bidask.npz", "USATECHIDXUSD")

    missing = tmp_path / "other.npz"
    missing.write_bytes(b"x")
    monkeypatch.setattr(nas, "find_data_file", lambda name: missing)
    with pytest.raises(SystemExit, match="Missing meta"):
        nas.load_real_pack("other.npz", "USATECHIDXUSD")
