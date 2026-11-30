from __future__ import annotations

import io
import json
from datetime import timedelta

import pytest
from tests.test_reference_sim import candle

from ashtar_bot import BANNER
from ashtar_bot.cli import main
from ashtar_bot.models import Candle
from ashtar_bot.session import PaperBook


def test_restart_duplicate_conflict_gap_stale_and_kill_switch(tmp_path) -> None:
    path = tmp_path / "state.sqlite"
    book = PaperBook(path)
    first = candle(0, 100, 101, 99, 100)
    applied = book.on_candle(
        first,
        now=first.close_time + timedelta(seconds=1),
        connection="offline",
        kill_switch=False,
        upper=110,
        lower=90,
        buy=True,
        sell=False,
    )
    assert applied["status"] == "applied"
    duplicate = book.on_candle(
        first,
        now=first.close_time + timedelta(seconds=1),
        connection="offline",
        kill_switch=False,
        upper=110,
        lower=90,
        buy=True,
        sell=False,
    )
    assert duplicate["status"] == "duplicate"
    book.close()

    restored = PaperBook(path)
    again = restored.on_candle(
        first,
        now=first.close_time + timedelta(seconds=1),
        connection="offline",
        kill_switch=False,
        upper=110,
        lower=90,
        buy=True,
        sell=False,
    )
    assert again["status"] == "duplicate"
    conflict = Candle(
        open_time=first.open_time,
        open=100,
        high=101,
        low=99,
        close=101,
    )
    conflicted = restored.on_candle(
        conflict,
        now=conflict.close_time + timedelta(seconds=1),
        connection="offline",
        kill_switch=False,
        upper=110,
        lower=90,
        buy=False,
        sell=False,
    )
    assert conflicted["reason"] == "candle_conflict"
    restored.close()

    fresh = PaperBook(tmp_path / "feed.sqlite")
    stale = fresh.on_candle(
        first,
        now=first.close_time + timedelta(minutes=11),
        connection="offline",
        kill_switch=False,
        upper=110,
        lower=90,
        buy=True,
        sell=False,
    )
    assert stale["reason"] == "stale_feed"
    stayed = fresh.on_candle(
        candle(1, 100, 101, 99, 100),
        now=candle(1, 100, 101, 99, 100).close_time + timedelta(seconds=1),
        connection="offline",
        kill_switch=False,
        upper=110,
        lower=90,
        buy=True,
        sell=False,
    )
    assert stayed["status"] == "halted"
    assert stayed["reason"] == "stale_feed"
    fresh.close()
    offline = PaperBook(tmp_path / "offline.sqlite")
    disconnected = offline.on_candle(
        candle(0, 100, 101, 99, 100),
        now=candle(0, 100, 101, 99, 100).close_time + timedelta(seconds=1),
        connection="disconnected",
        kill_switch=False,
        upper=110,
        lower=90,
        buy=True,
        sell=False,
    )
    assert disconnected["reason"] == "connection_fail_closed"
    offline.close()

    gated = PaperBook(tmp_path / "kill.sqlite")
    blocked = gated.on_candle(
        first,
        now=first.close_time + timedelta(seconds=1),
        connection="offline",
        kill_switch=True,
        upper=110,
        lower=90,
        buy=True,
        sell=False,
    )
    assert blocked["status"] == "applied"
    state = blocked["state"]
    assert isinstance(state, dict)
    assert state["position"] is None
    assert state["pending"] is None
    texts = [event["type"] for event in state["events"]]
    assert "entry_blocked" in texts
    assert "entry_signaled" not in texts
    gated.close()

    gapped = PaperBook(tmp_path / "gap.sqlite")
    gapped.on_candle(
        first,
        now=first.close_time + timedelta(seconds=1),
        connection="offline",
        kill_switch=False,
        upper=110,
        lower=90,
        buy=False,
        sell=False,
    )
    skipped = candle(2, 100, 130, 99, 120)
    gap = gapped.on_candle(
        skipped,
        now=skipped.close_time + timedelta(seconds=1),
        connection="demo_disarmed",
        kill_switch=False,
        upper=110,
        lower=90,
        buy=True,
        sell=False,
    )
    assert gap["reason"] == "feed_gap"
    follow = candle(3, 120, 121, 119, 120)
    refused = gapped.on_candle(
        follow,
        now=follow.close_time + timedelta(seconds=1),
        connection="offline",
        kill_switch=False,
        upper=110,
        lower=90,
        buy=True,
        sell=False,
    )
    assert refused["status"] == "halted"
    halted_state = refused["state"]
    assert isinstance(halted_state, dict)
    assert halted_state["position"] is None
    gapped.close()


def test_cli_report_is_labelled_synthetic_and_disarmed(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TL_PASSWORD", "set-in-the-shell")  # as on a machine that ran `ashtar accounts`
    stdout = io.StringIO()
    code = main(
        ["simulate", "--stdin-json"],
        stdin=io.StringIO(json.dumps({"origin": "synthetic"})),
        stdout=stdout,
    )
    assert code == 0
    report = json.loads(stdout.getvalue())
    assert report["banner"] == BANNER
    assert report["orders_disarmed"] is True
    assert report["broker_transmission_enabled"] is False
    assert report["data_origin"] == "synthetic"
    assert report["synthetic"] is True
    assert "Not GatesFX" in report["data_label"]
    assert report["armable"] is False
    assert report["entry_band_source"] == "newest_bar_snapshot"
    assert report["repaint_used_for_entries"] is False
    assert "live_band_mode_not_selected" not in report["arm_blockers"]
    assert report["arm_blockers"] == [
        "gatesfx_demo_account_unverified",
        "gatesfx_demo_margin_unverified",
        "gatesfx_demo_spread_unverified",
        "gatesfx_demo_fees_unverified",
        "gatesfx_demo_min_lot_unverified",
    ]
    assert report["trades"] == []
    assert report["params"]["h"] == 8
    assert report["params"]["mult"] == 3
    assert report["inactive_pine_reference"]["active"] is False
    assert "not a performance record" in report["account"]["accounting_note"]
    assert report["preflight"]["contacted"] is False
    assert report["studio"]["login_starts_bot"] is False
    pine_out = io.StringIO()
    pine_code = main(
        ["simulate", "--stdin-json"],
        stdin=io.StringIO(json.dumps({"origin": "synthetic", "view": "pine_reference"})),
        stdout=pine_out,
    )
    assert pine_code == 0
    pine = json.loads(pine_out.getvalue())
    assert pine["trades"]
    assert pine["params"]["stop_loss_meaning"].startswith("percent of entry price")
    blob = json.dumps(report)
    assert "password" not in blob.lower()
    assert "accesstoken" not in blob.lower()
    refused = io.StringIO()
    status = main(["validate-url", "https://live.tradelocker.com/backend-api"], stdout=refused)
    assert status == 2
    gates = main(
        ["simulate", "--stdin-json"],
        stdin=io.StringIO(json.dumps({"origin": "gatesfx"})),
        stdout=io.StringIO(),
    )
    assert gates == 2
