from __future__ import annotations

from datetime import UTC, datetime, timedelta

import numpy as np

from ashtar_bot.indicators import crossunder, nw_bands
from ashtar_bot.models import Candle, FillModel, ModificationFlags, StrategyParams
from ashtar_bot.simulate import RunState, resolve_protective, run_reference, step_bar

START = datetime(2020, 1, 6, tzinfo=UTC)


def candle(index: int, open_: float, high: float, low: float, close: float) -> Candle:
    return Candle(
        open_time=START + timedelta(minutes=5 * index),
        open=open_,
        high=high,
        low=low,
        close=close,
    )


def test_reference_timing_entry_exit_and_dynamic_target() -> None:
    params = StrategyParams()
    fill = FillModel()
    bars = [
        candle(0, 200, 201, 199, 200),
        candle(1, 200, 201, 199, 200),
        candle(2, 201, 202, 50, 201),
        candle(3, 202, 209, 201, 205),
    ]
    state = RunState()
    state, status = step_bar(state, 0, bars[0], 210, 190, False, False, params, fill)
    assert status == "applied"
    state, _ = step_bar(state, 1, bars[1], 210, 190, True, False, params, fill)
    assert state.position is None
    assert state.pending is not None
    assert state.pending.qty == 250.0
    assert state.pending.side == 1
    state, _ = step_bar(state, 2, bars[2], 210, 190, False, False, params, fill)
    assert state.position is not None
    assert state.position.avg_price == 201.0
    assert state.position.entry_bar == 2
    assert state.protective is not None
    assert state.protective.active_from_bar == 3
    assert state.protective.stop == 201.0 * 0.95
    assert state.protective.limit == 208.0
    assert all(event["type"] != "exit_filled" for event in state.events)
    state, _ = step_bar(state, 3, bars[3], 300, 100, False, False, params, fill)
    exits = [event for event in state.events if event["type"] == "exit_filled"]
    assert len(exits) == 1
    assert exits[0]["reason"] == "target"
    assert exits[0]["price"] == 208.0
    assert exits[0]["intrabar_ambiguity"] is False
    assert state.position is None


def test_duplicate_bar_does_not_create_a_second_order() -> None:
    params = StrategyParams()
    bar = candle(0, 100, 101, 99, 100)
    state, _ = step_bar(RunState(), 0, bar, 110, 90, True, False, params, FillModel())
    again, status = step_bar(state, 0, bar, 110, 90, True, False, params, FillModel())
    assert status == "duplicate"
    assert again == state
    assert sum(1 for event in state.events if event["type"] == "entry_signaled") == 1


def test_same_direction_ignored_and_opposite_reverses_at_next_open() -> None:
    params = StrategyParams()
    fill = FillModel()
    state = RunState()
    steps = [
        (0, candle(0, 100, 101, 99, 100), False, False),
        (1, candle(1, 100, 101, 99, 100), True, False),
        (2, candle(2, 100, 101, 99, 100), True, False),
        (3, candle(3, 100, 101, 99, 100), False, True),
        (4, candle(4, 104, 105, 103, 104), False, False),
    ]
    for index, bar, buy, sell in steps:
        state, status = step_bar(state, index, bar, 130, 70, buy, sell, params, fill)
        assert status == "applied"
    assert any(event["type"] == "signal_ignored_same_direction" for event in state.events)
    assert state.position is not None
    assert state.position.side == -1
    assert state.position.avg_price == 104.0
    reversals = [event for event in state.events if event.get("reason") == "reverse_at_next_open"]
    assert len(reversals) == 1
    assert reversals[0]["price"] == 104.0
    assert sum(1 for event in state.events if event["type"] == "entry_filled") == 2


def test_intrabar_path_stop_before_later_target_is_flagged() -> None:
    # Low is closer to the open, so the published path goes down first and reaches the stop.
    decision = resolve_protective(1, 105, 112, 99, 108, 100, 110)
    assert decision is not None
    assert decision.kind == "stop"
    assert decision.price == 100
    assert decision.ambiguous is True
    assert decision.path == "open_low_high_close"


def test_equal_distance_tie_uses_a_labelled_stop_first_rule() -> None:
    decision = resolve_protective(1, 105, 112, 98, 105, 100, 110)
    assert decision is not None
    assert decision.tie_break == "stop_before_target"
    assert decision.kind == "stop"
    assert decision.ambiguous is True


def test_gap_through_stop_fills_at_the_open() -> None:
    decision = resolve_protective(1, 90, 95, 89, 94, 100, 110)
    assert decision is not None
    assert decision.kind == "stop_gap"
    assert decision.price == 90
    assert decision.ambiguous is False


def test_invalid_geometry_does_not_invent_a_fill() -> None:
    decision = resolve_protective(1, 100, 110, 90, 100, 105, 95)
    assert decision is not None
    assert decision.kind == "invalid_geometry"


def test_spread_and_commission_are_explicit_and_zero_is_the_reference() -> None:
    params = StrategyParams(initial_capital=50_000, qty_percent=100)
    costs = FillModel(spread_price=2.0, slippage_price=0.0, commission_per_side_per_unit=0.5)
    state, _ = step_bar(RunState(), 0, candle(0, 100, 101, 99, 100), 120, 80, True, False, params, costs)
    state, _ = step_bar(state, 1, candle(1, 100, 101, 99, 100), 120, 80, False, False, params, costs)
    assert state.position is not None
    assert state.position.avg_price == 101.0
    assert state.realized == -0.5 * state.position.qty


def test_kill_switch_blocks_entries_but_still_allows_an_armed_exit() -> None:
    params = StrategyParams()
    state, _ = step_bar(RunState(), 0, candle(0, 100, 101, 99, 100), 130, 70, True, False, params, FillModel())
    state, _ = step_bar(
        state, 1, candle(1, 100, 140, 99, 120), 130, 70, True, False, params, FillModel(), entries_allowed=False
    )
    assert state.position is not None
    assert any(event["type"] == "entry_blocked" for event in state.events)
    assert sum(1 for event in state.events if event["type"] == "entry_filled") == 1


def test_crafted_warmup_cross_matches_kernel_and_does_not_use_future_bars() -> None:
    closes = [100.0] * 998 + [90.0] + [90.0] * 20
    candles = []
    previous = 100.0
    for index, close in enumerate(closes):
        high = max(previous, close) + 0.4
        low = min(previous, close) - 0.4
        candles.append(candle(index, previous, high, low, close))
        previous = close
    prepared_short, state_short = run_reference(candles[:999], StrategyParams(), FillModel())
    prepared_long, state_long = run_reference(candles, StrategyParams(), FillModel())
    assert bool(prepared_short.buy[998])
    assert not bool(prepared_short.buy[997])
    later_events = [event for event in state_long.events if int(event["bar_index"]) < 999]
    assert math_equal_events(state_short.events, later_events)
    bands = nw_bands(np.array(closes[:999]), 11, 1)
    assert np.array_equal(crossunder(np.array(closes[:999]), bands.lower), prepared_short.buy)


def test_modification_switch_is_labelled_and_defaults_match_reference() -> None:
    closes = [100.0] * 998 + [90.0]
    candles = []
    previous = 100.0
    for index, close in enumerate(closes):
        candles.append(candle(index, previous, max(previous, close) + 0.2, min(previous, close) - 0.2, close))
        previous = close
    plain, _ = run_reference(candles, StrategyParams(), modifications=ModificationFlags())
    modified, _ = run_reference(
        candles,
        StrategyParams(),
        modifications=ModificationFlags(enabled=True, ema170_side=True),
    )
    assert plain.profile == "pine_reference"
    assert modified.profile == "strategy_modification"
    assert bool(plain.buy[998])
    assert not bool(modified.buy[998])


def test_misaligned_or_gapped_series_is_refused() -> None:
    bad = [
        candle(0, 100, 101, 99, 100),
        Candle(
            open_time=START + timedelta(minutes=1),
            open=100,
            high=101,
            low=99,
            close=100,
        ),
    ]
    try:
        run_reference(bad)
    except ValueError as exc:
        assert "5-minute" in str(exc) or "boundary" in str(exc)
    else:
        raise AssertionError("misaligned candles were accepted")


def math_equal_events(left: tuple[dict[str, object], ...], right: list[dict[str, object]]) -> bool:
    return list(left) == right
