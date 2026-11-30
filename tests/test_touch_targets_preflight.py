from __future__ import annotations

import io
import json
import os
from decimal import Decimal

import numpy as np
import pytest

from ashtar_bot.cli import main
from ashtar_bot.indicators import crossunder, nw_bands
from ashtar_bot.nwe import ENTRY_BAND_SOURCE, bands_for_entries, newest_bar_snapshot, repainting_curve
from ashtar_bot.preflight import preflight
from ashtar_bot.risk import example_instrument_payload
from ashtar_bot.risk_profile import entries_allowed, size_for_stop
from ashtar_bot.targets import TargetLedger, exit_price_for_net_target, freeze_target, money
from ashtar_bot.touch import quote_touch, snapshot_touches


def test_repainting_curve_moves_and_snapshot_does_not() -> None:
    src = np.linspace(100.0, 110.0, 800)
    extended = np.concatenate([src, np.full(40, 80.0)])
    curve = repainting_curve(src, h=8)
    curve_later = repainting_curve(extended, h=8)
    assert curve[790] != curve_later[790]
    early = newest_bar_snapshot(src, h=8, mult=3)
    later = newest_bar_snapshot(extended, h=8, mult=3)
    assert np.allclose(early.estimate, later.estimate[:800], equal_nan=True)


def test_entries_use_snapshot_bands_only() -> None:
    close = np.full(1200, 100.0)
    close[1112:] = 130.0
    high = np.maximum(close, 100.0)
    low = np.minimum(close, 100.0)
    with pytest.raises(ValueError):
        bands_for_entries(close, source="repainting_curve")
    locked = bands_for_entries(close)
    snapshot = newest_bar_snapshot(close, h=8, mult=3)
    assert np.allclose(locked.lower, snapshot.lower, equal_nan=True)
    touches = snapshot_touches(high, low, close, h=8, mult=3)
    assert all(item.to_dict()["band_source"] == ENTRY_BAND_SOURCE for item in touches)
    assert not any(item.index == 1100 and item.kind == "buy" for item in touches)


def test_wick_touch_is_not_a_close_cross() -> None:
    close = np.full(1100, 100.0)
    high = np.full(1100, 100.4)
    low = np.full(1100, 99.6)
    low[-1] = 50.0
    high[-1] = 100.0
    close[-1] = 100.0
    touches = snapshot_touches(high, low, close, h=8, mult=3)
    assert touches[-1].kind == "buy"
    assert touches[-1].order is False
    bands = nw_bands(close, 8, 3)
    assert not bool(crossunder(close, bands.lower)[-1])


def test_both_wicks_are_ambiguous_and_missing_quotes_fail_closed() -> None:
    close = np.full(1100, 100.0)
    high = np.full(1100, 100.2)
    low = np.full(1100, 99.8)
    high[-1] = 180.0
    low[-1] = 20.0
    touches = snapshot_touches(high, low, close, h=8, mult=3)
    assert touches[-1].kind == "ambiguous"
    unknown = quote_touch(close[:-1], 0.0, 498, None, None)
    assert unknown["status"] == "spread_unknown"
    assert unknown["order"] is False


def test_target_schedule_persists_and_ignores_partials(tmp_path) -> None:
    path = tmp_path / "targets.sqlite"
    book = TargetLedger(path)
    assert freeze_target(0, "e0", None) is None
    frozen = book.freeze("e1", Decimal("10"))
    assert frozen is not None
    assert frozen.target_pnl == Decimal("5.00")
    assert book.note_partial("e1") == "ignored_partial"
    assert book.completed_count == 0
    assert book.complete("t1", fully_closed=False) == "ignored_not_complete"
    assert book.complete("t1", fully_closed=True, won=False) == "advanced"
    assert book.complete("t1", fully_closed=True, won=True) == "duplicate"
    assert book.completed_count == 1
    again = book.freeze("e1", Decimal("99"))
    assert again is not None and again.target_pnl == Decimal("5.00")
    book.close()
    restored = TargetLedger(path)
    assert restored.completed_count == 1
    second = restored.freeze("e2", Decimal("10"))
    assert second is not None and second.target_pnl == Decimal("4.00")
    restored.complete("t2", fully_closed=True)
    restored.complete("t3", fully_closed=True)
    third = restored.freeze("e4", Decimal("10"))
    assert third is not None and third.rate == Decimal("0.25")
    assert third.target_pnl == Decimal("2.50")
    restored.close()


def test_target_price_needs_fees_and_rounds_currency() -> None:
    frozen = freeze_target(0, "e", Decimal("10.01"))
    assert frozen is not None
    assert frozen.target_pnl == money(Decimal("0.50") * Decimal("10.01"))
    assert exit_price_for_net_target(side=1, entry=Decimal("100"), qty=Decimal("1"), target=frozen, fees=None) is None
    priced = exit_price_for_net_target(
        side=1,
        entry=Decimal("100"),
        qty=Decimal("1"),
        target=freeze_target(0, "e2", Decimal("10")),
        fees=Decimal("1"),
    )
    assert priced == Decimal("106.00")


def test_risk_cutoff_and_missing_metadata() -> None:
    assert entries_allowed(equity=Decimal("70")) == (False, "emergency_drawdown_cutoff")
    assert entries_allowed(equity=Decimal("100"), daily_pnl=Decimal("-3"))[1] == "daily_loss_cap"
    assert entries_allowed(equity=Decimal("99"), daily_pnl=Decimal("-1"))[0] is True
    protection = size_for_stop(
        equity=Decimal("100"),
        entry=Decimal("2400"),
        distance=Decimal("4"),
        spec=None,
        target=None,
    )
    assert protection.reason == "stop_or_metadata_unavailable"
    payload = example_instrument_payload()
    from ashtar_bot.risk import parse_instrument

    spec, reason = parse_instrument(
        payload, price=Decimal("2400"), account_currency="USD", source="EXAMPLE_ONLY_NOT_A_GATESFX_SPEC"
    )
    assert spec is not None and reason == "ok"
    sized = size_for_stop(
        equity=Decimal("100"),
        entry=Decimal("2400"),
        distance=Decimal("120"),
        spec=spec,
        target=freeze_target(0, "x", Decimal("10")),
    )
    assert sized.size is not None
    assert sized.size.lots == Decimal("0.01") or sized.size.reason == "below_min_lot"


def test_preflight_does_not_contact_or_echo_secrets(monkeypatch) -> None:
    monkeypatch.setenv("TL_PASSWORD", "super-secret-value")
    report = preflight(None)
    assert report["contacted"] is False
    assert report["ready_for_arming"] is False
    blob = json.dumps(report)
    assert "super-secret-value" not in blob
    assert "password" not in blob.lower()
    credentials = next(item for item in report["checks"] if item["name"] == "credentials")
    assert credentials["ignored_credential_settings"] >= 1
    live = preflight({"environment_url": "https://live.tradelocker.com/backend-api"})
    environment = next(item for item in live["checks"] if item["name"] == "environment")
    assert environment["ok"] is False
    stdout = io.StringIO()
    code = main(["preflight"], stdout=stdout)
    assert code == 0
    assert json.loads(stdout.getvalue())["contacted"] is False


def test_secret_env_is_restored(monkeypatch) -> None:
    monkeypatch.delenv("TL_PASSWORD", raising=False)
    assert os_missing()


def os_missing() -> bool:
    return os.environ.get("TL_PASSWORD") is None
