"""Backtest the locked snapshot rules on bid/ask M5 bars.

This does not place a broker order. Spread is the bar's own bid and ask.
Commission, leverage, contract size, and the 0.01 minimum lot are passed in
and must be labeled by the caller when they are not a verified GatesFX spec.
"""

from __future__ import annotations

import dataclasses
import math
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

import numpy as np

from ashtar_bot.htf import DEFAULT_HTF_MODE, HtfBar, aggregate_closed, direction_series, entry_agrees
from ashtar_bot.indicators import atr_nz, ema, gaussian_weights, nw_bands
from ashtar_bot.models import KERNEL_LENGTH, Candle
from ashtar_bot.nwe import ENTRY_BAND_SOURCE, endpoint_from_weights
from ashtar_bot.releases import load_release_times
from ashtar_bot.risk import InstrumentSpec, size_by_risk
from ashtar_bot.risk_profile import (
    ATR_MULTIPLE,
    DRAWDOWN_CUTOFF_FRACTION,
    PROPOSED_DAILY_LOSS_CAP,
    RISK_FRACTION,
    SOFT_DRAWDOWN_FRACTION,
    STARTING_BALANCE,
    entries_allowed,
    stop_fits_daily_allowance,
)
from ashtar_bot.simulate import resolve_protective
from ashtar_bot.targets import rate_for_completed_count

WIDTH = KERNEL_LENGTH - 2
COUNTER_TREND_MODES = ("skip", "half")
EMA_MODES = ("none", "E1", "E2", "E3", "E4", "E2ct")
NEAR_LEVELS = (0.1, 0.2, 0.3)
EMA_SOURCES = ("entry", "15m", "30m", "1h")
EMA_LENGTHS = (25, 50, 100, 250)
NY_OPEN_MODES = ("off", "skip_930_1000", "skip_930_1030", "skip_800_1000", "flow_1h", "flow_open15")
ENTRY_SESSION_MODES = ("all", "rth")
HTF_SELECT_MODES = ("fixed", "vol", "ema_stack", "agree")
REGIME_MODES = ("off", "vol_skip_ct", "vol_half_size", "vol_wider_stop")
RISK_PROGRESS_MODES = ("off", "add_after_loss", "add_after_win", "half_after_2_losses", "equity_ma20")
DEFAULT_BAND_MULT = 2.5
DEFAULT_COUNTER_TREND = "half"
DEFAULT_EMA_MODE = "E4"
DEFAULT_NEAR_TOUCH_ATR = 0.15
DEFAULT_ENTRY_BAR_BREACH = "stop_out"
SPIKE_LOOKBACK = 96
# Release skip (user decision, cycle 2): no new entries in the bar that contains a scheduled US release
# (CPI, PPI, NFP, retail sales, FOMC, jobless claims) or in the 15 minutes after it.
# Pass release_times=() to turn it off.
DEFAULT_RELEASE_BEFORE_MINUTES = 0
DEFAULT_RELEASE_AFTER_MINUTES = 15
# UTC hours (of the entry bar's open) with no new entries. Chosen on in-sample trades only
# (Nov 9 2025 - Jul 9 2026; hours with sum R < -1 over >= 5 trades) and checked out of sample in
# reports/indicator_research/README.md. Open positions are unaffected. () switches it off.
DEFAULT_BLOCK_ENTRY_HOURS_UTC: tuple[int, ...] = (0, 2, 8, 20)
DEFAULT_EMA_SOURCE = "1h"
DEFAULT_BACKTEST_RISK_FRACTION = Decimal("0.035")
DEFAULT_BACKTEST_HALT_FRACTION = Decimal("0.27")
DEFAULT_SOFT_THROTTLE = True
VOL_SIZE_MODES = ("off", "inverse", "cut_high", "boost_low")
DEFAULT_VOL_LOOKBACK = 50
DEFAULT_VOL_PERCENTILE = 70.0
INTRABAR_MODES = ("off", "m1")
# Original snapshot backtest options, kept for comparisons and older tests.
LEGACY_SNAPSHOT_OPTIONS: dict[str, object] = {
    "band_mult": 3.0,
    "counter_trend": "skip",
    "ema_mode": "none",
    "ema_source": "entry",
    "near_touch_atr": 0.0,
    "entry_bar_breach": "skip",
    "release_times": (),
    "risk_fraction": RISK_FRACTION,
    "halt_fraction": DRAWDOWN_CUTOFF_FRACTION,
    "soft_throttle": False,
}


@dataclass(frozen=True)
class CostAssumptions:
    leverage: float
    contract_oz: float
    min_lot: float
    lot_step: float
    tick_size: float
    tick_cost_per_lot: float
    max_lot: float
    commission_per_side_per_lot: float
    label: str


@dataclass
class _Position:
    side: str
    lots: float
    ounces: float
    entry: float
    stop: float
    target: float
    entry_index: int
    entry_time: str
    rate: float
    margin: float
    commission: float
    has_target: bool = True
    counter_trend: bool = False
    # Exit-management state (all inert unless an exit option is switched on).
    atr: float = 0.0
    initial_stop: float = 0.0
    max_favourable: float = 0.0
    partial_gross: float = 0.0
    partial_lots: float = 0.0
    partial_done: bool = False
    stop_moved: bool = False
    stopped_on_entry: bool = False
    strong_setup: bool = False
    min_lot_rounded_up: bool = False


@dataclass(frozen=True)
class _ExitConfig:
    """Exit management beyond the fixed stop and target. All off by default."""

    breakeven_at: float = 0.0
    trail_start: float = 0.0
    trail_atr: float = 0.0
    partial_fraction: float = 0.0
    partial_at: float = 0.5
    partial_move_breakeven: bool = False
    lot_step: float = 0.01
    min_lot: float = 0.01

    @property
    def active(self) -> bool:
        return self.breakeven_at > 0 or self.trail_atr > 0 or self.partial_fraction > 0


def dukascopy_assumption() -> CostAssumptions:
    """Labeled stand-in. Dukascopy is not GatesFX and these are not their specs."""

    return CostAssumptions(
        leverage=100.0,
        contract_oz=100.0,
        min_lot=0.01,
        lot_step=0.01,
        tick_size=0.01,
        tick_cost_per_lot=1.0,
        max_lot=50.0,
        commission_per_side_per_lot=0.0,
        label=(
            "ASSUMPTION, not a GatesFX specification: 1:100 leverage, 100 oz per 1.0 lot, "
            "minimum 0.01 lot, tick 0.01 worth $1 per 1.0 lot. Commission is $0 because the "
            "Dukascopy candle files do not contain a fee. Spread is the file's bid and ask. "
            "Notional is allowed up to equity times this leverage. Stop size uses the configured fraction of equity."
        ),
    )


def run_bidask_backtest(
    times: np.ndarray,
    bid: np.ndarray,
    ask: np.ndarray,
    *,
    mode: str = DEFAULT_HTF_MODE,
    costs: CostAssumptions,
    starting_balance: Decimal = STARTING_BALANCE,
    daily_loss_cap: Decimal = PROPOSED_DAILY_LOSS_CAP,
    entry_not_before: datetime | None = None,
    entry_not_after: datetime | None = None,
    bar_minutes: int = 15,
    risk_fraction: Decimal = DEFAULT_BACKTEST_RISK_FRACTION,
    trailing_halt: bool = True,
    soft_throttle: bool = DEFAULT_SOFT_THROTTLE,
    daily_cap_fraction: Decimal | None = Decimal("0.10"),
    precheck_daily_stop: bool = True,
    skip_ny_open: bool = False,
    halt_fraction: Decimal = DEFAULT_BACKTEST_HALT_FRACTION,
    soft_drawdown_fraction: Decimal = SOFT_DRAWDOWN_FRACTION,
    band_mult: float = DEFAULT_BAND_MULT,
    counter_trend: str = DEFAULT_COUNTER_TREND,
    counter_trend_risk_scale: Decimal = Decimal("0.5"),
    ema_mode: str = DEFAULT_EMA_MODE,
    ema_source: str = DEFAULT_EMA_SOURCE,
    ema_near_atr: float = 0.5,
    ny_open_mode: str = "off",
    entry_session: str = "all",
    htf_select: str = "fixed",
    regime_mode: str = "off",
    risk_progress: str = "off",
    risk_progress_step: Decimal = Decimal("0.01"),
    risk_progress_cap: Decimal = Decimal("0.065"),
    atr_multiple: float = float(ATR_MULTIPLE),
    high_vol_atr_multiple: float = 3.0,
    vol_lookback: int = DEFAULT_VOL_LOOKBACK,
    vol_percentile: float = DEFAULT_VOL_PERCENTILE,
    near_touch_atr: float = DEFAULT_NEAR_TOUCH_ATR,
    max_positions: int = 1,
    second_position_risk_scale: Decimal = Decimal("1"),
    same_bar_reentry: bool = False,
    record_missed: bool = False,
    breakeven_at: float = 0.0,
    trail_start: float = 0.0,
    trail_atr: float = 0.0,
    partial_tp_fraction: float = 0.0,
    partial_tp_at: float = 0.5,
    partial_move_breakeven: bool = False,
    target_scale: float = 1.0,
    vol_size: str = "off",
    vol_size_lookback: int = 960,
    entry_bar_breach: str = DEFAULT_ENTRY_BAR_BREACH,
    max_prior_range_atr: float = 0.0,
    max_atr_spike: float = 0.0,
    cooldown_range_atr: float = 0.0,
    cooldown_bars: int = 0,
    skip_after_gap_bars: int = 0,
    release_times: tuple[int, ...] | None = None,
    release_before_minutes: int = DEFAULT_RELEASE_BEFORE_MINUTES,
    release_after_minutes: int = DEFAULT_RELEASE_AFTER_MINUTES,
    strong_setup_risk_bonus: Decimal = Decimal("0"),
    entry_gate: dict[str, np.ndarray] | None = None,
    stop_level_at: tuple[np.ndarray, np.ndarray] | None = None,
    stop_clip_atr: tuple[float, float] = (0.5, 4.0),
    exit_signal: tuple[np.ndarray, np.ndarray] | None = None,
    time_stop_bars: int = 0,
    block_entry_hours_utc: tuple[int, ...] = DEFAULT_BLOCK_ENTRY_HOURS_UTC,
    min_lot_risk_tolerance: float = 0.0,
    intrabar: str = "off",
    m1_bars: tuple[np.ndarray, np.ndarray, np.ndarray] | None = None,
    fill_haircut_ticks: float = 0.0,
    tick_size: float | None = None,
) -> dict[str, object]:
    """Bid/ask backtest. Defaults are the recommended 15m / mult 2.5 / counter-trend half /
    near-touch 0.15 x ATR / E4 (EMA 25 > 50 buys, reverse sells) on closed 1h EMAs / 3.5% risk /
    27% trailing halt / half-risk ON setup. The previous default was exact touch + E2 (25>50>100).
    Higher-timeframe bias defaults to closed 1h+4h HyperTrend. Pass LEGACY_SNAPSHOT_OPTIONS
    to restore the older 3.0 / skip / no-EMA / 2.5% / 25% / half-risk off rules.

    - ny_open_mode: "off"; "skip_930_1000", "skip_930_1030" or "skip_800_1000" (America/New_York, DST-aware);
      "flow_1h" skips counter-trend touches 9:30-10:30 ET; "flow_open15" waits for the
      9:30 ET 15-minute bar to close, then 9:45-10:30 ET only trades in that bar's direction.
    - entry_session: "all" (default) or "rth" (US cash session, 9:30-16:00 America/New_York).
      Indicators and open-trade exits still use every bar; only new entries are blocked outside RTH.
    - htf_select: "fixed" uses `mode`; "vol" uses 1h+2h when the last closed 1h ATR is at
      or above the vol_percentile of the last vol_lookback 1h ATRs, else 1h+4h;
      "ema_stack" uses 1h+2h when 2h HyperTrend agrees with the 1h EMA 25/50/100 stack,
      else 1h+4h; "agree" uses 1h+2h when 1h and 2h HyperTrend already agree, else 1h+4h.
    - regime_mode: "vol_skip_ct" skips counter-trend in high-vol; "vol_half_size" halves
      risk in high-vol; "vol_wider_stop" uses high_vol_atr_multiple in high-vol (size
      shrinks with the wider stop at the same risk fraction).
    - ema_mode E4 is the relaxed stack: buys need EMA25 > EMA50, sells EMA25 < EMA50. E2ct applies
      the full E2 stack only to counter-trend touches.
    - near_touch_atr: near-touch tolerance k. A buy fills when the ask reaches the lower band
      PLUS k x ATR (a resting limit at that level), a sell when the bid reaches the upper band
      MINUS k x ATR. 0.0 is the exact-touch rule.
    - max_positions / second_position_risk_scale: allow up to N same-side positions at once
      (default 1). Positions after the first use risk x scale and the daily-cap precheck
      subtracts the stop risk already open.
    - same_bar_reentry: allow a new entry on the bar where a position just closed. The bar's
      intrabar order is unknown, so this is optimistic. Next-bar re-entry is always allowed.
    - breakeven_at: once price has travelled this fraction (0-1) of the way to the target, the stop
      moves to the entry price. trail_atr / trail_start: after price has travelled trail_start of the
      way to the target, the stop trails the best price by trail_atr x entry ATR (never loosens).
      Both take effect from the NEXT bar (the bar's intrabar order is unknown), and the fixed target
      stays. partial_tp_fraction / partial_tp_at: close that share of the lots (rounded down to the lot
      step; skipped when the position is too small to split) once price has travelled partial_tp_at
      of the way to the target; partial_move_breakeven then moves the stop on the remainder to entry.
      All default off.
    - entry_bar_breach: what to do when the entry bar's own range already reaches the stop. "stop_out"
      (default since refinement cycle 2) books it as an immediate loss at the stop price (reason
      "entry_bar_stop"), which is what a live limit fill followed by the stop in the same bar is.
      "skip" is the historical convention: the trade is not taken, which is OPTIMISTIC (it uses the
      future). Reports before cycle 2 used "skip".
    - Entry filters, causal (they look only at bars that have closed). Only the release skip is ON by
      default (user decision, cycle 2); the others are off:
      max_prior_range_atr skips entries when the previous bar's range was more than N x ATR;
      max_atr_spike skips when ATR is more than N x its 96-bar average; cooldown_range_atr +
      cooldown_bars skip K bars after a bar whose range exceeded R x the previous ATR;
      skip_after_gap_bars skips K bars after a data/session gap; release_times (UTC epoch seconds,
      see ashtar_bot.releases) with release_before_minutes / release_after_minutes skip bars that
      overlap a window around a scheduled release (default: schedule from data/releases, 0 minutes before,
      15 after; release_times=() disables it). Open positions are never affected.
    - target_scale multiplies the margin-based target distance (1.0 = unchanged).
    - vol_size: scales the per-trade risk by (mean ATR of the last vol_size_lookback bars) / (last
      ATR), clipped. "inverse" 0.5-1.5, "cut_high" 0.5-1.0 (only trims risk in fast markets),
      "boost_low" 1.0-1.5 (only adds risk in quiet markets). "off" = unchanged.
    - block_entry_hours_utc: no new entries on bars that open in these UTC hours (default
      DEFAULT_BLOCK_ENTRY_HOURS_UTC = 0, 2, 8, 20; pass () for the previous behaviour).
    - min_lot_risk_tolerance (research, Task R1; default 0.0 = off): when risk-based sizing comes out
      below the minimum lot, take the minimum lot anyway if its stop risk is at most this multiple
      of the intended risk (equity x the entry's risk fraction). Counted in "min_lot_rounded_up".
    - intrabar (research, Task P2; default "off" = unchanged): "m1" resolves the order of events inside an
      entry bar from real 1-minute bid/ask bars passed as `m1_bars` = (times, bid, ask) in the same layout
      as `times`/`bid`/`ask`: the first minute whose range reaches the fill is the fill minute, then the
      stop and the target are checked minute by minute (a target hit inside the entry bar now closes the
      trade there; a stop hit closes it as "entry_bar_stop"). It also resolves later bars where the
      stop and the target are both inside the bar. A minute in which two events cannot be ordered
      (stop and target, or a touch fill and the target) is counted in "intrabar"["ambiguous_minutes"] and
      resolved against the trade (stop first; no target credit in the fill minute), never guessed. A bar
      whose minutes are missing or do not reproduce the bar's own OHLC is NOT resolved from minutes: it
      keeps the 15m rule and is counted in "intrabar"["entry_bars_no_consistent_m1"] (entry bars) or
      "exit_bars_kept_15m_rule" (later bars).
      Needs entry_bar_breach="stop_out" and no exit management.
    - fill_haircut_ticks (research, Task P2; default 0 = unchanged): a near-touch limit only fills when
      the bar trades THROUGH the limit by this many ticks (buy: ask low <= limit - N ticks; sell: bid
      high >= limit + N ticks). The fill price stays the limit. A gap fill at the bar open is not
      haircut. tick_size defaults to the finest decimal grid of the bid/ask data (0.001 for the Dukascopy
      XAUUSD feed, price scale 1000), not the contract tick in CostAssumptions.
    - Research hooks (all default off, used by reports/indicator_research; arrays are indexed like
      `times` and must be causal, i.e. the value at index i may only use bars before i):
      entry_gate {"buy", "sell", optional "buy_ct", "sell_ct"}: per-bar risk multiplier for a new
      entry on that side (0 blocks it as "blocked_gate"; the *_ct arrays apply to counter-trend
      entries and default to the plain side arrays). stop_level_at (buy_level, sell_level): a
      structural stop price per bar; when it is at least stop_clip_atr[0] x ATR beyond the fill,
      the stop is placed there (capped at stop_clip_atr[1] x ATR) instead of atr_multiple x ATR;
      otherwise the ATR stop is kept. exit_signal
      (exit_buys, exit_sells): close an open position of that side at this bar's close (reason
      "signal_exit") when it was not stopped or targeted on the bar. time_stop_bars: close at the
      bar close once a position has been held this many bars (reason "time_stop").
    - record_missed: return "missed_setups" (setups the run did not take, with the reason)
      and "entry_diag" for later hypothetical simulation. No effect on trading.
    - risk_progress: "add_after_loss" raises risk by the step after each loss, capped,
      and resets after a win; "add_after_win" is the opposite; "half_after_2_losses"
      cuts risk in half after two consecutive losses until a win; "equity_ma20" halves
      risk when cash equity is below the average equity of the last 20 closed trades.
    """
    if ENTRY_BAND_SOURCE != "newest_bar_snapshot":
        raise RuntimeError("entries are locked to the snapshot")
    if bid.shape != ask.shape or bid.shape[0] != times.shape[0] or bid.shape[1] != 4:
        raise ValueError("bid and ask M5 arrays must align")
    if counter_trend not in COUNTER_TREND_MODES:
        raise ValueError("counter_trend must be skip or half")
    if not min_lot_risk_tolerance >= 0.0:
        raise ValueError("min_lot_risk_tolerance must be >= 0")
    if intrabar not in INTRABAR_MODES:
        raise ValueError("intrabar must be off or m1")
    if not math.isfinite(fill_haircut_ticks) or fill_haircut_ticks < 0:
        raise ValueError("fill_haircut_ticks must be >= 0")
    if tick_size is not None and not tick_size > 0:
        raise ValueError("tick_size must be positive")
    if intrabar == "m1":
        if m1_bars is None:
            raise ValueError("intrabar='m1' needs m1_bars=(times, bid, ask) of real 1-minute bars")
        if entry_bar_breach != "stop_out":
            raise ValueError("intrabar='m1' needs entry_bar_breach='stop_out'")
        if breakeven_at > 0 or trail_atr > 0 or partial_tp_fraction > 0:
            raise ValueError("intrabar='m1' does not support exit management options")
    if ema_mode not in EMA_MODES:
        raise ValueError("ema_mode must be none, E1, E2, E3, E4, or E2ct")
    if ema_source not in EMA_SOURCES:
        raise ValueError("ema_source must be entry, 15m, 30m, or 1h")
    if band_mult < 0.1:
        raise ValueError("band_mult must be >= 0.1")
    if ny_open_mode not in NY_OPEN_MODES:
        raise ValueError("ny_open_mode is not supported")
    if entry_session not in ENTRY_SESSION_MODES:
        raise ValueError("entry_session is not supported")
    if htf_select not in HTF_SELECT_MODES:
        raise ValueError("htf_select is not supported")
    if regime_mode not in REGIME_MODES:
        raise ValueError("regime_mode is not supported")
    if risk_progress not in RISK_PROGRESS_MODES:
        raise ValueError("risk_progress is not supported")
    if vol_lookback < 2 or not (0 < vol_percentile < 100):
        raise ValueError("vol_lookback/percentile invalid")
    if near_touch_atr < 0 or near_touch_atr > 2:
        raise ValueError("near_touch_atr must be between 0 and 2")
    if max_positions < 1 or max_positions > 3:
        raise ValueError("max_positions must be 1 to 3")
    if second_position_risk_scale <= 0 or second_position_risk_scale > 1:
        raise ValueError("second_position_risk_scale must be in (0, 1]")
    if not 0 <= breakeven_at < 1:
        raise ValueError("breakeven_at must be in [0, 1)")
    if trail_atr < 0 or not 0 <= trail_start < 1:
        raise ValueError("trail_atr must be >= 0 and trail_start in [0, 1)")
    if not 0 <= partial_tp_fraction < 1 or not 0 < partial_tp_at < 1:
        raise ValueError("partial_tp_fraction must be in [0, 1) and partial_tp_at in (0, 1)")
    if target_scale <= 0:
        raise ValueError("target_scale must be positive")
    for flag, value in (("max_prior_range_atr", max_prior_range_atr), ("max_atr_spike", max_atr_spike),
                        ("cooldown_range_atr", cooldown_range_atr)):
        if value < 0:
            raise ValueError(f"{flag} must be >= 0")
    if cooldown_bars < 0 or skip_after_gap_bars < 0 or release_before_minutes < 0 or release_after_minutes < 0:
        raise ValueError("bar and minute counts must be >= 0")
    if (cooldown_range_atr > 0) != (cooldown_bars > 0):
        raise ValueError("cooldown_range_atr and cooldown_bars must be set together")
    if release_times is None:
        release_times = load_release_times()
    if not Decimal("0") <= strong_setup_risk_bonus < Decimal("0.05"):
        raise ValueError("strong_setup_risk_bonus must be in [0, 0.05)")
    n_bars = int(times.shape[0])
    for hook in (*(entry_gate or {}).values(), *(stop_level_at or ()), *(exit_signal or ())):
        if np.asarray(hook).shape[0] != n_bars:
            raise ValueError("research hook arrays must align with times")
    if entry_gate is not None and not {"buy", "sell"} <= set(entry_gate):
        raise ValueError("entry_gate needs buy and sell arrays")
    if time_stop_bars < 0:
        raise ValueError("time_stop_bars must be >= 0")
    if any(not 0 <= int(hour) <= 23 for hour in block_entry_hours_utc):
        raise ValueError("block_entry_hours_utc must be UTC hours 0-23")
    if not 0 < stop_clip_atr[0] <= stop_clip_atr[1]:
        raise ValueError("stop_clip_atr must be (low, high) with 0 < low <= high")
    skipped_gate = 0
    if entry_bar_breach not in {"skip", "stop_out"}:
        raise ValueError("entry_bar_breach must be skip or stop_out")
    if vol_size not in VOL_SIZE_MODES:
        raise ValueError("vol_size is not supported")
    if vol_size_lookback < 2:
        raise ValueError("vol_size_lookback must be >= 2")
    if atr_multiple <= 0:
        raise ValueError("atr_multiple must be positive")
    exit_cfg = _ExitConfig(
        breakeven_at=breakeven_at,
        trail_start=trail_start,
        trail_atr=trail_atr,
        partial_fraction=partial_tp_fraction,
        partial_at=partial_tp_at,
        partial_move_breakeven=partial_move_breakeven,
        lot_step=costs.lot_step,
        min_lot=costs.min_lot,
    )
    haircut = 0.0
    if fill_haircut_ticks > 0:
        haircut = fill_haircut_ticks * (tick_size if tick_size is not None else infer_tick_size(bid, ask))
    m1_stats = _new_m1_stats()
    m1_bar = (
        _M1BarSource(times, bid, ask, bar_minutes, *m1_bars) if intrabar == "m1" and m1_bars is not None else None
    )
    skipped_haircut = 0
    mid_h = (bid[:, 1] + ask[:, 1]) / 2.0
    mid_l = (bid[:, 2] + ask[:, 2]) / 2.0
    mid_c = (bid[:, 3] + ask[:, 3]) / 2.0
    bands = nw_bands(mid_c, 8.0, 3.0)
    residual = np.abs(mid_c - bands.estimate)
    atr = atr_nz(mid_h, mid_l, mid_c, 14)
    atr_ref = _rolling_mean(atr, vol_size_lookback) if vol_size != "off" else None
    entry_block = _entry_block(
        times, mid_h, mid_l, atr, bar_minutes, max_prior_range_atr, max_atr_spike, cooldown_range_atr,
        cooldown_bars, skip_after_gap_bars, release_times, release_before_minutes, release_after_minutes,
    )
    bar_hours = (times.astype(np.int64) // 3600) % 24
    hour_block = np.isin(bar_hours, np.array(sorted(set(block_entry_hours_utc)), dtype=np.int64))
    weights = gaussian_weights(8.0, KERNEL_LENGTH)
    denominator = float(weights.sum())
    candles = _mid_candles(times, bid, ask)
    if bar_minutes not in {1, 5, 15, 60}:
        raise ValueError("entry bars must be 1, 5, 15, or 60 minutes")
    bars_1h = aggregate_closed(candles, 60, bar_minutes)
    bars_2h = aggregate_closed(candles, 120, bar_minutes)
    bars_4h = aggregate_closed(candles, 240, bar_minutes)
    aligned_1h = _align(times, bars_1h, direction_series(bars_1h, "hypertrend"))
    aligned_2h = _align(times, bars_2h, direction_series(bars_2h, "hypertrend"))
    aligned_4h = _align(times, bars_4h, direction_series(bars_4h, "hypertrend"))
    high_vol_at = _aligned_high_vol(times, bars_1h, vol_lookback, vol_percentile)
    stack_at = _aligned_ema_stack(times, bars_1h)
    band_1h_at = _aligned_1h_bands(times, bars_1h, band_mult) if strong_setup_risk_bonus > 0 else None
    ema_at = (
        _ema_table(times, mid_c, _ema_source_bars(ema_source, candles, bar_minutes, bars_1h), ema_source)
        if ema_mode != "none"
        else None
    )
    start_cash = float(starting_balance)
    realized = 0.0
    day_anchor = start_cash
    day_key = ""
    previous_equity = start_cash
    peak = start_cash
    max_dd = 0.0
    max_dd_pct = 0.0
    halted = False
    halted_at: str | None = None
    positions: list[_Position] = []
    missed: list[dict[str, object]] = []
    entry_diag: dict[int, dict[str, object]] = {}
    completed = 0
    trades: list[dict[str, object]] = []
    skipped_min_lot = 0
    min_lot_rounded_up = 0
    skipped_filter = 0
    skipped_other = 0
    skipped_daily = 0
    skipped_session = 0
    skipped_ema = 0
    skipped_flow = 0
    counter_trend_opened = 0
    ambiguous = 0
    closed_pnls: list[float] = []
    closed_equities: list[float] = []
    open15_dir: dict[object, int] = {}
    halt_keep = float(Decimal("1") - halt_fraction)
    soft_keep = float(Decimal("1") - soft_drawdown_fraction)
    ny = ZoneInfo("America/New_York")
    curve: list[float] = []
    last_bid_close = float(bid[0, 3])
    last_ask_close = float(ask[0, 3])
    last_exit_time = datetime.fromtimestamp(int(times[0]), tz=UTC).isoformat()

    def cash_equity() -> float:
        return realized + start_cash

    def mark(index: int) -> float:
        total = cash_equity()
        for held in positions:
            total += held.partial_gross
            if held.side == "buy":
                total += (float(bid[index, 3]) - held.entry) * held.ounces
            else:
                total += (held.entry - float(ask[index, 3])) * held.ounces
        return total

    for index in range(int(times.shape[0])):
        stamp = datetime.fromtimestamp(int(times[index]), tz=UTC)
        key = stamp.date().isoformat()
        if key != day_key:
            day_key = key
            day_anchor = previous_equity
        closed_this_bar = False
        if positions:
            still_open: list[_Position] = []
            for held in positions:
                closed = None
                if index > held.entry_index:
                    closed = _manage_exit(
                        held, bid[index], ask[index], index, stamp.isoformat(), exit_cfg,
                        None if m1_bar is None else m1_bar.rows(index), m1_stats,
                    )
                    if closed is None:
                        closed = _research_exit(
                            held, index, stamp.isoformat(), bid[index], ask[index], exit_signal, time_stop_bars
                        )
                if closed is None:
                    still_open.append(held)
                    continue
                realized += closed[0]
                trades.append(closed[1])
                completed += 1
                closed_this_bar = True
            positions[:] = still_open
        equity = mark(index)
        if equity > peak:
            peak = equity
        if daily_cap_fraction is None:
            day_cap_cash = float(daily_loss_cap)
        else:
            day_cap_cash = float(day_anchor) * float(daily_cap_fraction)
        allowed, reason = entries_allowed(
            equity=_money(equity),
            baseline=starting_balance,
            daily_pnl=_money(equity - day_anchor),
            daily_cap=_money(day_cap_cash),
            peak=_money(peak) if trailing_halt else None,
            halt_fraction=halt_fraction,
        )
        if halted:
            allowed, reason = False, "emergency_drawdown_cutoff"
        if not allowed and positions:
            for held in positions:
                forced = _flatten(
                    held,
                    float(bid[index, 3]),
                    float(ask[index, 3]),
                    reason,
                    exit_index=index,
                    exit_time=stamp.isoformat(),
                )
                realized += forced[0]
                trades.append(forced[1])
                completed += 1
            positions.clear()
            equity = cash_equity()
            closed_this_bar = True
        if reason in {"emergency_drawdown_cutoff", "trailing_drawdown_halt"}:
            if halted_at is None:
                halted_at = stamp.isoformat()
            halted = True
        risk_now = _progressed_risk(
            risk_fraction,
            trades,
            float(start_cash),
            risk_progress,
            risk_progress_step,
            risk_progress_cap,
        )
        if soft_throttle and peak > 0 and equity <= peak * soft_keep:
            risk_now = risk_now / Decimal("2")
        remaining_daily = None
        if precheck_daily_stop:
            remaining_daily = day_cap_cash + (equity - day_anchor)
        in_window = not (
            (entry_not_before is not None and stamp < entry_not_before)
            or (entry_not_after is not None and stamp >= entry_not_after)
        )
        if entry_not_after is not None and stamp >= entry_not_after:
            for held in positions:
                forced = _flatten(
                    held,
                    last_bid_close,
                    last_ask_close,
                    "end_of_window",
                    exit_index=index - 1,
                    exit_time=last_exit_time,
                )
                realized += forced[0]
                trades.append(forced[1])
                completed += 1
            positions.clear()
            break
        ny_local = stamp.astimezone(ny)
        ny_minutes = ny_local.hour * 60 + ny_local.minute
        open_mode = "skip_800_1000" if skip_ny_open and ny_open_mode == "off" else ny_open_mode
        in_800_1000 = 8 * 60 <= ny_minutes < 10 * 60
        in_930_1000 = 9 * 60 + 30 <= ny_minutes < 10 * 60
        in_930_1030 = 9 * 60 + 30 <= ny_minutes < 10 * 60 + 30
        if index > 0:
            prev_local = datetime.fromtimestamp(int(times[index - 1]), tz=UTC).astimezone(ny)
            if prev_local.hour == 9 and prev_local.minute == 30:
                prev_open = (float(bid[index - 1, 0]) + float(ask[index - 1, 0])) / 2.0
                prev_close = (float(bid[index - 1, 3]) + float(ask[index - 1, 3])) / 2.0
                if prev_close > prev_open:
                    open15_dir[prev_local.date()] = 1
                elif prev_close < prev_open:
                    open15_dir[prev_local.date()] = -1
                else:
                    open15_dir[prev_local.date()] = 0
        in_rth = 9 * 60 + 30 <= ny_minutes < 16 * 60
        ny_blocked = (open_mode == "skip_800_1000" and in_800_1000) or (
            open_mode == "skip_930_1000" and in_930_1000
        ) or (open_mode == "skip_930_1030" and in_930_1030) or (
            entry_session == "rth" and not in_rth
        )
        is_high_vol = bool(high_vol_at[index])
        mode_now = _select_htf_mode(
            mode,
            htf_select,
            aligned_1h[index],
            aligned_2h[index],
            aligned_4h[index],
            is_high_vol,
            stack_at[index],
        )
        ct_now = counter_trend
        atr_mult_now = atr_multiple
        if regime_mode == "vol_skip_ct" and is_high_vol:
            ct_now = "skip"
        if regime_mode == "vol_half_size" and is_high_vol:
            risk_now = risk_now / Decimal("2")
        if atr_ref is not None and index > 0:
            risk_now = risk_now * _vol_size_scale(vol_size, float(atr[index - 1]), float(atr_ref[index - 1]))
        if regime_mode == "vol_wider_stop" and is_high_vol:
            atr_mult_now = high_vol_atr_multiple
        if open_mode == "flow_1h" and in_930_1030:
            ct_now = "skip"
        flow_side: int | None = None
        flow_blocked = False
        if open_mode == "flow_open15" and in_930_1030:
            if ny_local.hour == 9 and ny_local.minute == 30:
                flow_blocked = True  # wait for the 9:30 bar to close
            else:
                flow_side = open15_dir.get(ny_local.date())
                if flow_side is None or flow_side == 0:
                    flow_blocked = True
        can_enter = (
            len(positions) < max_positions
            and (not closed_this_bar or same_bar_reentry)
            and not entry_block[index]
            and not hour_block[index]
        )
        if (
            record_missed
            and not can_enter
            and not halted
            and allowed
            and in_window
            and index >= WIDTH
            and index > 0
        ):
            window_m = residual[index - WIDTH : index]
            if np.isfinite(window_m).all() and np.isfinite(atr[index - 1]):
                _record_blocked_touch(
                    missed, index, stamp, mid_c[:index], window_m, weights, denominator, bid[index], ask[index],
                    float(atr[index - 1]), equity, completed, risk_now,
                    "open_position" if positions else "same_bar_after_close",
                    mode_now, aligned_1h[index], aligned_4h[index], aligned_2h[index], ct_now, ema_mode,
                    None if ema_at is None else ema_at[index], ema_near_atr, band_mult,
                )
        if can_enter and not halted and allowed and in_window and index >= WIDTH:
            window = residual[index - WIDTH : index]
            if np.isfinite(window).all() and index > 0 and np.isfinite(atr[index - 1]):
                info: dict[str, object] | None = {} if record_missed else None
                held_risk = sum(abs(h.entry - h.stop) * h.ounces for h in positions)
                risk_entry = risk_now * second_position_risk_scale if positions else risk_now
                opened = _maybe_open(
                    index,
                    stamp,
                    mid_c[:index],
                    window,
                    weights,
                    denominator,
                    bid[index],
                    ask[index],
                    float(atr[index - 1]),
                    equity,
                    completed,
                    risk_entry,
                    aligned_1h[index],
                    aligned_4h[index],
                    mode_now,
                    costs,
                    None if remaining_daily is None else remaining_daily - held_risk,
                    band_mult=band_mult,
                    counter_trend=ct_now,
                    counter_trend_risk_scale=counter_trend_risk_scale,
                    ema_mode=ema_mode,
                    ema_values=None if ema_at is None else ema_at[index],
                    ema_near_atr=ema_near_atr,
                    direction_2h=aligned_2h[index],
                    atr_multiple=atr_mult_now,
                    flow_side=flow_side,
                    near_touch_atr=near_touch_atr,
                    required_side=positions[0].side if positions else None,
                    info=info,
                    target_scale=target_scale,
                    entry_bar_stop_out=entry_bar_breach == "stop_out",
                    strong_bonus=(
                        strong_setup_risk_bonus * (risk_entry / risk_fraction)
                        if band_1h_at is not None and risk_fraction > 0 else Decimal("0")
                    ),
                    stack_sign=stack_at[index],
                    band_1h=None if band_1h_at is None else band_1h_at[index],
                    gate=_gate_values(entry_gate, index),
                    stop_levels=None if stop_level_at is None else (
                        float(stop_level_at[0][index]), float(stop_level_at[1][index])
                    ),
                    stop_clip_atr=stop_clip_atr,
                    min_lot_risk_tolerance=min_lot_risk_tolerance,
                    haircut=haircut,
                )
                if info is not None:
                    _record_open_attempt(
                        missed, info, opened[0], index, stamp, mid_c[:index], window, weights, denominator,
                        bid[index], ask[index], float(atr[index - 1]), equity, completed, risk_entry,
                        mode_now, aligned_1h[index], aligned_4h[index], aligned_2h[index], ct_now, ema_mode,
                        None if ema_at is None else ema_at[index], ema_near_atr, band_mult,
                    )
                m1_entry, m1_ambiguous = "", False
                if m1_bar is not None and not (ny_blocked or flow_blocked) and isinstance(opened[1], _Position):
                    m1_entry, m1_ambiguous = _m1_resolve_entry(
                        opened[1], m1_bar.rows(index), float(bid[index, 0]), float(ask[index, 0]), haircut, m1_stats
                    )
                if ny_blocked or flow_blocked:
                    if opened[0] == "opened":
                        if flow_blocked and not ny_blocked:
                            skipped_flow += 1
                        else:
                            skipped_session += 1
                    elif opened[0] == "blocked_flow":
                        skipped_flow += 1
                elif m1_entry == "target" and isinstance(opened[1], _Position):
                    pos = opened[1]
                    gain, record = _finish(pos, pos.target, "target", m1_ambiguous, index, stamp.isoformat())
                    record["resolution"] = "m1_entry_bar"
                    realized += gain
                    trades.append(record)
                    completed += 1
                    closed_this_bar = True
                    if pos.counter_trend:
                        counter_trend_opened += 1
                    if pos.min_lot_rounded_up:
                        min_lot_rounded_up += 1
                elif opened[0] == "opened" and isinstance(opened[1], _Position) and opened[1].stopped_on_entry:
                    pos = opened[1]
                    loss, record = _finish(
                        pos, pos.stop, "entry_bar_stop", m1_ambiguous, index, stamp.isoformat()
                    )
                    if m1_entry == "stop":
                        record["resolution"] = "m1_entry_bar"
                    realized += loss
                    trades.append(record)
                    completed += 1
                    closed_this_bar = True
                    if pos.counter_trend:
                        counter_trend_opened += 1
                    if pos.min_lot_rounded_up:
                        min_lot_rounded_up += 1
                elif opened[0] == "opened" and isinstance(opened[1], _Position):
                    positions.append(opened[1])
                    if opened[1].counter_trend:
                        counter_trend_opened += 1
                    if opened[1].min_lot_rounded_up:
                        min_lot_rounded_up += 1
                    if record_missed:
                        entry_diag[index] = _entry_confirmation(
                            opened[1], mid_c[:index], window, weights, denominator, bid[index], ask[index], band_mult
                        )
                elif opened[0] == "blocked_haircut":
                    skipped_haircut += 1
                elif opened[0] == "blocked_ema":
                    skipped_ema += 1
                elif opened[0] == "blocked_gate":
                    skipped_gate += 1
                elif opened[0] == "skipped_min_lot":
                    skipped_min_lot += 1
                elif opened[0] == "skipped_daily_precheck":
                    skipped_daily += 1
                elif opened[0] == "ambiguous":
                    ambiguous += 1
                elif opened[0] == "blocked_flow":
                    skipped_flow += 1
                elif opened[0] in {"blocked_1h", "blocked_4h", "blocked_2h", "missing_htf"}:
                    skipped_filter += 1
                elif opened[0] == "skipped":
                    skipped_other += 1
        equity = mark(index)
        if equity > peak:
            peak = equity
        if trailing_halt and not halted and peak > 0 and equity <= peak * halt_keep:
            if positions:
                for held in positions:
                    forced = _flatten(
                        held,
                        float(bid[index, 3]),
                        float(ask[index, 3]),
                        "trailing_drawdown_halt",
                        exit_index=index,
                        exit_time=stamp.isoformat(),
                    )
                    realized += forced[0]
                    trades.append(forced[1])
                    completed += 1
                positions.clear()
                equity = cash_equity()
            if halted_at is None:
                halted_at = stamp.isoformat()
            halted = True
        drawdown = peak - equity
        if drawdown > max_dd:
            max_dd = drawdown
            max_dd_pct = (drawdown / peak) if peak > 0 else 0.0
        previous_equity = equity
        last_bid_close = float(bid[index, 3])
        last_ask_close = float(ask[index, 3])
        last_exit_time = stamp.isoformat()
        curve.append(equity)
    if positions:
        last_time = datetime.fromtimestamp(int(times[-1]), tz=UTC).isoformat()
        for held in positions:
            forced = _flatten(
                held,
                float(bid[-1, 3]),
                float(ask[-1, 3]),
                "end_of_data",
                exit_index=int(times.shape[0]) - 1,
                exit_time=last_time,
            )
            realized += forced[0]
            trades.append(forced[1])
        positions.clear()
        curve[-1] = cash_equity()
    ending = curve[-1] if curve else start_cash
    wins = [trade for trade in trades if _as_float(trade["pnl"]) > 0]
    return {
        "mode": mode,
        "entry_bar_minutes": bar_minutes,
        "entry_band_source": ENTRY_BAND_SOURCE,
        "repaint_used_for_entries": False,
        "orders_sent": False,
        "trades": len(trades),
        "wins": len(wins),
        "losses": len(trades) - len(wins),
        "win_rate": (len(wins) / len(trades)) if trades else None,
        "starting_balance": start_cash,
        "daily_loss_cap": float(daily_loss_cap),
        "net_pnl": ending - start_cash,
        "ending_equity": ending,
        "max_drawdown": max_dd,
        "max_drawdown_pct_of_peak": max_dd_pct,
        "skipped_min_lot": skipped_min_lot,
        "min_lot_rounded_up": min_lot_rounded_up,
        "skipped_filter": skipped_filter,
        "skipped_other": skipped_other,
        "skipped_daily": skipped_daily,
        "skipped_session": skipped_session,
        "skipped_ema": skipped_ema,
        "skipped_flow": skipped_flow,
        "skipped_gate": skipped_gate,
        "counter_trend_opened": counter_trend_opened,
        "band_mult": band_mult,
        "counter_trend_mode": counter_trend,
        "ema_mode": ema_mode,
        "ema_source": ema_source,
        "ny_open_mode": ny_open_mode,
        "entry_session": entry_session,
        "htf_select": htf_select,
        "regime_mode": regime_mode,
        "risk_progress": risk_progress,
        "halt_fraction": float(halt_fraction),
        "near_touch_atr": near_touch_atr,
        "max_positions": max_positions,
        "same_bar_reentry": same_bar_reentry,
        "exit_management": dataclasses.asdict(exit_cfg),
        "entry_bar_breach": entry_bar_breach,
        "entry_filters": {
            "max_prior_range_atr": max_prior_range_atr, "max_atr_spike": max_atr_spike,
            "cooldown_range_atr": cooldown_range_atr, "cooldown_bars": cooldown_bars,
            "skip_after_gap_bars": skip_after_gap_bars, "release_events": len(release_times),
            "release_before_minutes": release_before_minutes, "release_after_minutes": release_after_minutes,
            "blocked_bars": int(entry_block.sum()),
            "block_entry_hours_utc": sorted(set(block_entry_hours_utc)),
            "blocked_hour_bars": int(hour_block.sum()),
        },
        "strong_setup_risk_bonus": float(strong_setup_risk_bonus),
        "strong_setup_trades": sum(1 for t in trades if t.get("strong_setup")),
        "target_scale": target_scale,
        "vol_size": vol_size,
        "atr_multiple": atr_multiple,
        "missed_setups": missed,
        "entry_diag": entry_diag,
        "ambiguous_bars": ambiguous,
        "intrabar": {
            "mode": intrabar,
            "fill_haircut_ticks": fill_haircut_ticks,
            "haircut_price": haircut,
            "touches_blocked_by_haircut": skipped_haircut,
            **m1_stats,
        },
        "halted": halted,
        "halted_at": halted_at,
        "risk_fraction": float(risk_fraction),
        "equity_curve": curve,
        "cost_label": costs.label,
        "trade_list": trades,
    }


def _maybe_open(
    index: int,
    stamp: datetime,
    history: np.ndarray,
    prior_residual: np.ndarray,
    weights: np.ndarray,
    denominator: float,
    bid_bar: np.ndarray,
    ask_bar: np.ndarray,
    atr: float,
    equity: float,
    completed: int,
    risk_fraction: Decimal,
    direction_1h: int | None,
    direction_4h: int | None,
    mode: str,
    costs: CostAssumptions,
    remaining_daily: float | None,
    *,
    band_mult: float = DEFAULT_BAND_MULT,
    counter_trend: str = DEFAULT_COUNTER_TREND,
    counter_trend_risk_scale: Decimal = Decimal("0.5"),
    ema_mode: str = DEFAULT_EMA_MODE,
    ema_values: np.ndarray | None = None,
    ema_near_atr: float = 0.5,
    direction_2h: int | None = None,
    atr_multiple: float = float(ATR_MULTIPLE),
    flow_side: int | None = None,
    near_touch_atr: float = 0.0,
    required_side: str | None = None,
    info: dict[str, object] | None = None,
    target_scale: float = 1.0,
    entry_bar_stop_out: bool = False,
    strong_bonus: Decimal = Decimal("0"),
    stack_sign: int = 0,
    band_1h: tuple[float, float] | None = None,
    gate: tuple[float, float, float, float] | None = None,
    stop_levels: tuple[float, float] | None = None,
    stop_clip_atr: tuple[float, float] = (0.5, 4.0),
    min_lot_risk_tolerance: float = 0.0,
    haircut: float = 0.0,
) -> tuple[str, _Position | None]:
    if atr <= 0 or history.shape[0] < KERNEL_LENGTH - 1:
        return "skipped", None
    prior_sum = float(prior_residual.sum())
    near = near_touch_atr * atr
    buy = _buy_fill(history, ask_bar, weights, denominator, prior_sum, band_mult, near, haircut)
    sell = _sell_fill(history, bid_bar, weights, denominator, prior_sum, band_mult, near, haircut)
    if buy is not None and sell is not None:
        return "ambiguous", None
    if buy is None and sell is None:
        if haircut > 0 and (
            _buy_fill(history, ask_bar, weights, denominator, prior_sum, band_mult, near) is not None
            or _sell_fill(history, bid_bar, weights, denominator, prior_sum, band_mult, near) is not None
        ):
            return "blocked_haircut", None
        return "none", None
    side = "buy" if buy is not None else "sell"
    fill = buy if buy is not None else sell
    if fill is None:
        return "none", None
    if required_side is not None and side != required_side:
        return "blocked_side", None
    if info is not None:
        info.update(side=side, fill=fill)
    verdict = entry_agrees(side, mode, direction_1h, direction_4h, direction_2h)
    is_counter = False
    if verdict != "agree":
        if counter_trend == "half" and verdict in {"blocked_1h", "blocked_4h", "blocked_2h"}:
            is_counter = True
        else:
            return verdict, None
    if info is not None:
        info.update(is_counter=is_counter)
    if flow_side is not None:
        want = 1 if side == "buy" else -1
        if want != flow_side:
            return "blocked_flow", None
    if ema_mode != "none" and not ema_confluence(side, fill, ema_mode, ema_values, atr, is_counter, ema_near_atr):
        return "blocked_ema", None
    if gate is not None:
        scale = gate[(0 if side == "buy" else 1) + (2 if is_counter else 0)]
        if not np.isfinite(scale) or scale <= 0:
            return "blocked_gate", None
        if scale != 1.0:
            risk_fraction = risk_fraction * Decimal(str(round(scale, 4)))
    if stop_levels is not None:
        level = stop_levels[0] if side == "buy" else stop_levels[1]
        distance = (fill - level) if side == "buy" else (level - fill)
        # Price already through the level (or no level): keep the ATR stop.
        if np.isfinite(level) and distance >= stop_clip_atr[0] * atr:
            atr_multiple = min(stop_clip_atr[1], distance / atr)
    is_strong = False
    if is_counter:
        risk_fraction = risk_fraction * counter_trend_risk_scale
    elif strong_bonus > 0 and band_1h is not None and _strong_setup(side, fill, near, stack_sign, band_1h):
        risk_fraction = risk_fraction + strong_bonus
        is_strong = True
        if info is not None:
            info.update(strong_setup=True)
    if info is not None:
        info.update(risk=float(risk_fraction))
    status, position = _build_position(
        index, stamp, side, fill, atr, equity, completed, risk_fraction, costs, bid_bar, ask_bar,
        remaining_daily, atr_multiple, is_counter, target_scale=target_scale,
        entry_bar_stop_out=entry_bar_stop_out, min_lot_risk_tolerance=min_lot_risk_tolerance,
    )
    if position is not None:
        position.strong_setup = is_strong
    return status, position


def _gate_values(gate: dict[str, np.ndarray] | None, index: int) -> tuple[float, float, float, float] | None:
    if gate is None:
        return None
    buy = float(gate["buy"][index])
    sell = float(gate["sell"][index])
    buy_ct = float(gate["buy_ct"][index]) if "buy_ct" in gate else buy
    sell_ct = float(gate["sell_ct"][index]) if "sell_ct" in gate else sell
    return buy, sell, buy_ct, sell_ct


def _research_exit(
    position: _Position,
    index: int,
    exit_time: str,
    bid_bar: np.ndarray,
    ask_bar: np.ndarray,
    exit_signal: tuple[np.ndarray, np.ndarray] | None,
    time_stop_bars: int,
) -> tuple[float, dict[str, object]] | None:
    """Bar-close exits used only by research runs: a caller-supplied signal, or a time stop."""

    if exit_signal is not None and bool(exit_signal[0 if position.side == "buy" else 1][index]):
        return _flatten(position, float(bid_bar[3]), float(ask_bar[3]), "signal_exit", index, exit_time)
    if time_stop_bars > 0 and index - position.entry_index >= time_stop_bars:
        return _flatten(position, float(bid_bar[3]), float(ask_bar[3]), "time_stop", index, exit_time)
    return None


def _strong_setup(side: str, fill: float, near: float, stack_sign: int, band_1h: tuple[float, float]) -> bool:
    """Strong 1h setup: aligned (not counter-trend) AND full 1h EMA stack AND price at the last closed 1h NWE band."""

    lower, upper = band_1h
    if side == "buy":
        return stack_sign == 1 and np.isfinite(lower) and fill <= lower + near
    return stack_sign == -1 and np.isfinite(upper) and fill >= upper - near


def _aligned_1h_bands(times: np.ndarray, bars: list[HtfBar], mult: float) -> list[tuple[float, float]]:
    """Last CLOSED 1h bar's NWE (lower, upper) band, aligned to each entry bar (causal)."""

    nan = (float("nan"), float("nan"))
    if not bars:
        return [nan] * int(times.shape[0])
    closes = np.array([bar.close for bar in bars], dtype=np.float64)
    bands = nw_bands(closes, 8.0, mult)
    pairs: list[tuple[float, float] | None] = [
        (float(low), float(up)) for low, up in zip(bands.lower, bands.upper, strict=True)
    ]
    return [nan if item is None else item for item in _align_any(times, bars, pairs)]


def _build_position(
    index: int,
    stamp: datetime,
    side: str,
    fill: float,
    atr: float,
    equity: float,
    completed: int,
    risk_fraction: Decimal,
    costs: CostAssumptions,
    bid_bar: np.ndarray,
    ask_bar: np.ndarray,
    remaining_daily: float | None,
    atr_multiple: float,
    is_counter: bool,
    force_min_lot: bool = False,
    target_scale: float = 1.0,
    entry_bar_stop_out: bool = False,
    min_lot_risk_tolerance: float = 0.0,
) -> tuple[str, _Position | None]:
    """Size, stop, and target a fill. Shared by live-path entries and hypothetical simulation."""

    distance = atr * float(atr_multiple)
    spec = InstrumentSpec(
        name="ASSUMED_XAUUSD_NOT_GATESFX",
        lot_size=_money(costs.contract_oz),
        lot_step=_money(costs.lot_step),
        min_lot=_money(costs.min_lot),
        max_lot=_money(costs.max_lot),
        tick_size=_money(costs.tick_size),
        tick_cost=_money(costs.tick_cost_per_lot),
        leverage=_money(costs.leverage),
        quoting_currency="USD",
        account_currency="USD",
        symbol_status="FULLY_OPEN",
        instrument_type="FOREX",
        source="ASSUMPTION_NOT_GATESFX",
    )
    decision = size_by_risk(
        equity=_money(equity),
        entry=_money(fill),
        stop=_money(fill - distance),
        spec=spec,
        risk_fraction=risk_fraction,
        max_notional_fraction=_money(costs.leverage),
    )
    below_min = (
        not decision.accepted and decision.reason == "below_min_lot" and decision.binding_constraint == "account_risk"
    )
    rounded_up = False
    if not force_min_lot and below_min and min_lot_risk_tolerance > 0:
        min_lot_risk = distance * float(costs.min_lot) * float(costs.contract_oz)
        intended = float(equity) * float(risk_fraction)
        if 0 < min_lot_risk <= min_lot_risk_tolerance * intended:
            force_min_lot = True
            rounded_up = True
    if force_min_lot and below_min:
        lots_forced = Decimal(str(costs.min_lot))
        margin_forced = lots_forced * _money(costs.contract_oz) * _money(fill) / _money(costs.leverage)
        decision = dataclasses.replace(decision, accepted=True, lots=lots_forced, margin=margin_forced)
    if not decision.accepted or decision.lots is None:
        if below_min:
            return "skipped_min_lot", None
        return "skipped", None
    lots = float(decision.lots)
    planned_loss = Decimal(str(distance)) * decision.lots * _money(costs.contract_oz)
    allowance = None if remaining_daily is None else _money(remaining_daily)
    if allowance is not None and not stop_fits_daily_allowance(planned_loss, Decimal("0"), allowance):
        return "skipped_daily_precheck", None
    ounces = lots * costs.contract_oz
    stop = fill - distance if side == "buy" else fill + distance
    breached = (side == "buy" and float(bid_bar[2]) <= stop) or (side == "sell" and float(ask_bar[1]) >= stop)
    if breached and not entry_bar_stop_out:
        return "skipped", None
    margin = float(decision.margin or Decimal("0"))
    if margin <= 0:
        return "skipped", None
    rate = rate_for_completed_count(completed)
    target_pnl = float(rate * _money(margin)) * target_scale
    move = target_pnl / ounces
    target = fill + move if side == "buy" else fill - move
    return "opened", _Position(
        side=side,
        lots=lots,
        ounces=ounces,
        entry=fill,
        stop=stop,
        target=target,
        entry_index=index,
        entry_time=stamp.isoformat(),
        rate=float(rate) * target_scale,
        margin=margin,
        commission=2.0 * lots * costs.commission_per_side_per_lot,
        counter_trend=is_counter,
        atr=atr,
        initial_stop=stop,
        max_favourable=fill,
        stopped_on_entry=breached,
        min_lot_rounded_up=rounded_up,
    )


def ema_confluence(
    side: str,
    fill: float,
    mode: str,
    values: np.ndarray | None,
    atr: float,
    is_counter: bool,
    near_atr: float = 0.5,
) -> bool:
    """EMA confluence check. `values` is EMA 25/50/100/250 from the last closed bar (NaN = not ready)."""

    if mode == "none":
        return True
    if values is None:
        return False
    e25, e50, e100, e250 = (float(item) for item in values)
    if mode == "E1":
        if not np.isfinite(e250):
            return False
        return fill > e250 if side == "buy" else fill < e250
    if mode == "E4":
        if not (np.isfinite(e25) and np.isfinite(e50)):
            return False
        return (e25 > e50) if side == "buy" else (e25 < e50)
    if mode == "E2ct":
        if not is_counter:
            return True
        return ema_confluence(side, fill, "E2", values, atr, is_counter, near_atr)
    if mode == "E2":
        if not (np.isfinite(e25) and np.isfinite(e50) and np.isfinite(e100)):
            return False
        return (e25 > e50 > e100) if side == "buy" else (e25 < e50 < e100)
    if mode == "E3":
        if not is_counter:
            return True
        near = [abs(fill - item) <= near_atr * atr for item in (e25, e50, e100, e250) if np.isfinite(item)]
        return any(near)
    raise ValueError("unknown ema mode")


def _buy_fill(
    history: np.ndarray,
    ask_bar: np.ndarray,
    weights: np.ndarray,
    denominator: float,
    prior_sum: float,
    mult: float = 3.0,
    near: float = 0.0,
    haircut: float = 0.0,
) -> float | None:
    """Buy fill on the ask. `near` (price units) widens the touch: fill when ask <= lower band + near.

    `haircut` (price units, default 0) requires the ask low to trade through that limit by this much; the
    fill price stays the limit. A fill at the bar's open is a gap fill and is not haircut."""

    open_ = float(ask_bar[0])
    low = float(ask_bar[2])
    _estimate, _upper, lower_open = endpoint_from_weights(history, open_, weights, denominator, prior_sum, WIDTH, mult)
    if np.isfinite(lower_open) and open_ <= lower_open + near:
        return open_
    _estimate, _upper, lower_low = endpoint_from_weights(history, low, weights, denominator, prior_sum, WIDTH, mult)
    if np.isfinite(lower_low) and low <= lower_low + near - haircut:
        return float(lower_low + near)
    return None


def _sell_fill(
    history: np.ndarray,
    bid_bar: np.ndarray,
    weights: np.ndarray,
    denominator: float,
    prior_sum: float,
    mult: float = 3.0,
    near: float = 0.0,
    haircut: float = 0.0,
) -> float | None:
    """Sell fill on the bid. `near` widens the touch: fill when bid >= upper band - near.

    `haircut` requires the bid high to trade through the limit by this much (see `_buy_fill`)."""

    open_ = float(bid_bar[0])
    high = float(bid_bar[1])
    _estimate, upper_open, _lower = endpoint_from_weights(history, open_, weights, denominator, prior_sum, WIDTH, mult)
    if np.isfinite(upper_open) and open_ >= upper_open - near:
        return open_
    _estimate, upper_high, _lower = endpoint_from_weights(history, high, weights, denominator, prior_sum, WIDTH, mult)
    if np.isfinite(upper_high) and high >= upper_high - near + haircut:
        return float(upper_high - near)
    return None


def _entry_block(
    times: np.ndarray,
    mid_h: np.ndarray,
    mid_l: np.ndarray,
    atr: np.ndarray,
    bar_minutes: int,
    max_prior_range_atr: float,
    max_atr_spike: float,
    cooldown_range_atr: float,
    cooldown_bars: int,
    skip_after_gap_bars: int,
    release_times: tuple[int, ...],
    before_minutes: int,
    after_minutes: int,
) -> np.ndarray:
    """True for bars on which a new entry is not allowed. Every rule uses only closed bars."""
    count = int(times.shape[0])
    block = np.zeros(count, dtype=bool)
    if count < 2:
        return block
    rng = mid_h - mid_l
    prev_atr = np.concatenate(([np.nan], atr[:-1]))  # ATR as it stood when the bar opened
    prev_rng = np.concatenate(([np.nan], rng[:-1]))
    with np.errstate(invalid="ignore", divide="ignore"):
        if max_prior_range_atr > 0:
            block |= np.nan_to_num(prev_rng / prev_atr, nan=0.0) > max_prior_range_atr
        if max_atr_spike > 0:
            average = _rolling_mean(atr, SPIKE_LOOKBACK)
            prev_avg = np.concatenate(([np.nan], average[:-1]))
            block |= np.nan_to_num(prev_atr / prev_avg, nan=0.0) > max_atr_spike
        if cooldown_bars > 0:
            big = np.nan_to_num(rng / prev_atr, nan=0.0) > cooldown_range_atr
            for j in np.flatnonzero(big):
                block[j + 1 : j + 1 + cooldown_bars] = True
    if skip_after_gap_bars > 0:
        gaps = np.flatnonzero(np.diff(times) > bar_minutes * 60 * 1.5) + 1
        for j in gaps:
            block[j : j + skip_after_gap_bars] = True
    if release_times:
        bar_seconds = bar_minutes * 60
        for moment in release_times:
            first = int(np.searchsorted(times, moment - before_minutes * 60 - bar_seconds, side="right"))
            last = int(np.searchsorted(times, moment + after_minutes * 60, side="right"))
            block[first:last] = True
    return block


def _rolling_mean(values: np.ndarray, window: int) -> np.ndarray:
    """Trailing mean over `window` finite values ending at each index (NaN until the window fills)."""
    finite = np.isfinite(values)
    csum = np.cumsum(np.where(finite, values, 0.0))
    ccount = np.cumsum(finite.astype(np.int64))
    out = np.full(values.shape[0], np.nan)
    if values.shape[0] > window:
        total = csum[window:] - csum[:-window]
        count = ccount[window:] - ccount[:-window]
        with np.errstate(invalid="ignore", divide="ignore"):
            out[window:] = np.where(count >= window // 2, total / np.maximum(count, 1), np.nan)
    return out


def _vol_size_scale(mode: str, atr_now: float, atr_ref: float) -> Decimal:
    if not (np.isfinite(atr_now) and np.isfinite(atr_ref)) or atr_now <= 0 or atr_ref <= 0:
        return Decimal("1")
    ratio = atr_ref / atr_now
    low, high = {"inverse": (0.5, 1.5), "cut_high": (0.5, 1.0), "boost_low": (1.0, 1.5)}[mode]
    return Decimal(str(round(min(high, max(low, ratio)), 4)))


def _manage_exit(
    position: _Position,
    bid_bar: np.ndarray,
    ask_bar: np.ndarray,
    exit_index: int,
    exit_time: str,
    cfg: _ExitConfig,
    minutes: tuple[np.ndarray, np.ndarray] | None = None,
    m1_stats: dict[str, int] | None = None,
) -> tuple[float, dict[str, object]] | None:
    """One bar of exit handling. With no exit option on this is exactly `_exit_on_bar`.

    Order of events inside a bar is unknown, so stop moves (breakeven / trail) only take effect from
    the next bar, and a partial take-profit that shares a bar with the stop is only taken when the
    candle path reaches it first (the same `resolve_protective` rule the fixed stop and target use).
    """

    if not cfg.active:
        return _exit_on_bar(
            position, bid_bar, ask_bar, exit_index=exit_index, exit_time=exit_time, minutes=minutes, m1_stats=m1_stats
        )
    sign = 1 if position.side == "buy" else -1
    prices = bid_bar if position.side == "buy" else ask_bar
    o, h, low, c = (float(prices[0]), float(prices[1]), float(prices[2]), float(prices[3]))
    target_distance = abs(position.target - position.entry)
    if cfg.partial_fraction > 0 and not position.partial_done:
        close_lots = math.floor(position.lots * cfg.partial_fraction / cfg.lot_step + 1e-9) * cfg.lot_step
        if close_lots < cfg.min_lot - 1e-9 or position.lots - close_lots < cfg.min_lot - 1e-9:
            position.partial_done = True  # too small to split: runs as a single position
        else:
            level = position.entry + sign * cfg.partial_at * target_distance
            first = resolve_protective(sign, o, h, low, c, position.stop, level)
            if first is not None and first.kind in {"stop", "stop_gap"}:
                return _finish(position, first.price, "stop", first.ambiguous, exit_index, exit_time)
            if first is not None and first.kind in {"target", "target_gap"}:
                fraction = close_lots / position.lots
                position.partial_gross += sign * (first.price - position.entry) * position.ounces * fraction
                position.ounces *= 1.0 - fraction
                position.partial_lots = round(close_lots, 6)
                position.partial_done = True
                if cfg.partial_move_breakeven:
                    _tighten(position, position.entry)
    closed = _exit_on_bar(position, bid_bar, ask_bar, exit_index=exit_index, exit_time=exit_time)
    if closed is not None:
        return closed
    favourable = h if sign > 0 else low
    position.max_favourable = max(position.max_favourable, favourable) if sign > 0 else min(
        position.max_favourable, favourable
    )
    travelled = sign * (position.max_favourable - position.entry)
    if target_distance > 0:
        if cfg.breakeven_at > 0 and travelled >= cfg.breakeven_at * target_distance:
            _tighten(position, position.entry)
        if cfg.trail_atr > 0 and travelled >= cfg.trail_start * target_distance:
            _tighten(position, position.max_favourable - sign * cfg.trail_atr * position.atr)
    return None


def _tighten(position: _Position, new_stop: float) -> None:
    """Move the stop only in the protective direction, and never through the target."""
    if position.side == "buy":
        better = new_stop > position.stop and new_stop < position.target
    else:
        better = new_stop < position.stop and new_stop > position.target
    if better:
        position.stop = new_stop
        position.stop_moved = True


def _finish(
    position: _Position, price: float, reason: str, ambiguous: bool, exit_index: int, exit_time: str
) -> tuple[float, dict[str, object]]:
    pnl = _pnl(position, price)
    resolution = "stop_first_same_bar" if ambiguous else "bar_path"
    return pnl, _trade(position, price, reason, ambiguous, pnl, resolution, reason, exit_time, exit_index)


def _exit_on_bar(
    position: _Position,
    bid_bar: np.ndarray,
    ask_bar: np.ndarray,
    exit_index: int = -1,
    exit_time: str = "",
    minutes: tuple[np.ndarray, np.ndarray] | None = None,
    m1_stats: dict[str, int] | None = None,
) -> tuple[float, dict[str, object]] | None:
    prices = bid_bar if position.side == "buy" else ask_bar
    decision = resolve_protective(
        1 if position.side == "buy" else -1,
        float(prices[0]),
        float(prices[1]),
        float(prices[2]),
        float(prices[3]),
        position.stop,
        position.target,
    )
    if decision is None or decision.kind == "invalid_geometry":
        return None
    reason = decision.kind
    price = decision.price
    resolution = "bar_path"
    ambiguous = decision.ambiguous
    if decision.ambiguous:
        price = position.stop
        reason = "stop"
        resolution = "stop_first_same_bar"
        if m1_stats is not None:
            m1_stats["exit_both_levels_bars"] += 1
            ordered = None if minutes is None else _m1_exit_order(position, minutes)
            if ordered is None:
                m1_stats["exit_bars_kept_15m_rule"] += 1
            else:
                reason, price, ambiguous_minute = ordered
                ambiguous = ambiguous_minute
                resolution = "m1_ambiguous_minute_stop_first" if ambiguous_minute else "m1_minute_order"
                m1_stats["exit_resolved"] += 1
                m1_stats["ambiguous_minutes"] += int(ambiguous_minute)
                m1_stats["exit_target_first" if reason == "target" else "exit_stop_first"] += 1
    pnl = _pnl(position, price)
    return pnl, _trade(position, price, reason, ambiguous, pnl, resolution, decision.kind, exit_time, exit_index)


def _flatten(
    position: _Position,
    bid_close: float,
    ask_close: float,
    reason: str,
    exit_index: int = -1,
    exit_time: str = "",
) -> tuple[float, dict[str, object]]:
    price = bid_close if position.side == "buy" else ask_close
    pnl = _pnl(position, price)
    return pnl, _trade(position, price, reason, False, pnl, "flatten_at_close", reason, exit_time, exit_index)


def _pnl(position: _Position, exit_price: float) -> float:
    if position.side == "buy":
        gross = (exit_price - position.entry) * position.ounces
    else:
        gross = (position.entry - exit_price) * position.ounces
    return gross + position.partial_gross - position.commission


def _trade(
    position: _Position,
    exit_price: float,
    reason: str,
    ambiguous: bool,
    pnl: float,
    resolution: str,
    path_kind: str,
    exit_time: str = "",
    exit_index: int = -1,
) -> dict[str, object]:
    return {
        "side": position.side,
        "entry_time": position.entry_time,
        "entry_index": position.entry_index,
        "exit_time": exit_time,
        "exit_index": exit_index,
        "entry": position.entry,
        "exit": exit_price,
        "stop_distance": abs(position.entry - (position.initial_stop or position.stop)),
        "stop_moved": position.stop_moved,
        "partial_pnl": position.partial_gross,
        "partial_lots": position.partial_lots,
        "target_distance": abs(position.target - position.entry) if position.has_target else None,
        "reason": reason,
        "ambiguous_path": ambiguous,
        "path_kind_before_rule": path_kind,
        "resolution": resolution,
        "pnl": pnl,
        "lots": position.lots,
        "margin": position.margin,
        "target_rate": position.rate,
        "counter_trend": position.counter_trend,
        "strong_setup": position.strong_setup,
        "order_sent": False,
    }


def infer_tick_size(bid: np.ndarray, ask: np.ndarray) -> float:
    """Finest decimal grid (1, 0.1, ... 1e-6) that every bid and ask price sits on: the data's own tick.

    For the Dukascopy XAUUSD feed (price scale 1000) this is 0.001. It is read from the prices, not assumed."""

    values = np.concatenate((np.asarray(bid, dtype=np.float64).ravel(), np.asarray(ask, dtype=np.float64).ravel()))
    values = values[np.isfinite(values)]
    if values.size == 0:
        raise ValueError("cannot infer a tick size from empty price data")
    for digits in range(0, 7):
        scaled = values * (10.0**digits)
        if np.all(np.abs(scaled - np.round(scaled)) <= 1e-5):
            return float(10.0**-digits)
    raise ValueError("prices are not on a decimal grid of 1e-6 or coarser; pass tick_size explicitly")


def _new_m1_stats() -> dict[str, int]:
    return {
        "entry_bars_consistent_m1": 0,
        "entry_bars_no_consistent_m1": 0,
        "entry_bars_resolved": 0,
        "entry_bars_kept_15m_rule": 0,
        "entry_stop_after_fill": 0,
        "entry_target_after_fill": 0,
        "entry_neither_after_fill": 0,
        "entry_15m_said_stop_m1_said_target": 0,
        "entry_15m_said_stop_m1_said_neither": 0,
        "exit_both_levels_bars": 0,
        "exit_bars_kept_15m_rule": 0,
        "exit_resolved": 0,
        "exit_target_first": 0,
        "exit_stop_first": 0,
        "ambiguous_minutes": 0,
    }


class _M1BarSource:
    """1-minute bid/ask rows for each entry bar, used only when the minutes reproduce the bar.

    A bar is usable when it has one minute for every minute of the bar (no gap) and the minutes' open, high,
    low and close equal the bar's own, side by side for bid and ask. Anything else is not usable and the
    caller keeps the 15m rule; no minute is filled in."""

    def __init__(
        self,
        times: np.ndarray,
        bid: np.ndarray,
        ask: np.ndarray,
        bar_minutes: int,
        m1_times: np.ndarray,
        m1_bid: np.ndarray,
        m1_ask: np.ndarray,
    ) -> None:
        if m1_bid.shape != m1_ask.shape or m1_bid.shape[0] != m1_times.shape[0] or m1_bid.shape[1:] != (4,):
            raise ValueError("m1 bid and ask arrays must align with their times")
        self._times, self._bid, self._ask, self._minutes = times, bid, ask, bar_minutes
        self._m1_times, self._m1_bid, self._m1_ask = m1_times, m1_bid, m1_ask
        self._cache: dict[int, tuple[np.ndarray, np.ndarray] | None] = {}

    def rows(self, index: int) -> tuple[np.ndarray, np.ndarray] | None:
        if index in self._cache:
            return self._cache[index]
        found = self._build(index)
        self._cache[index] = found
        return found

    def _build(self, index: int) -> tuple[np.ndarray, np.ndarray] | None:
        start = int(self._times[index])
        lo = int(np.searchsorted(self._m1_times, start, side="left"))
        hi = int(np.searchsorted(self._m1_times, start + 60 * self._minutes, side="left"))
        if hi - lo != self._minutes:
            return None
        if not np.array_equal(self._m1_times[lo:hi], start + 60 * np.arange(self._minutes)):
            return None
        out: list[np.ndarray] = []
        for m1, bar in ((self._m1_bid[lo:hi], self._bid[index]), (self._m1_ask[lo:hi], self._ask[index])):
            same = (
                m1[0, 0] == bar[0] and m1[:, 1].max() == bar[1] and m1[:, 2].min() == bar[2] and m1[-1, 3] == bar[3]
            )
            if not same:
                return None
            out.append(m1)
        return out[0], out[1]


def _m1_resolve_entry(
    position: _Position,
    minutes: tuple[np.ndarray, np.ndarray] | None,
    bid_open: float,
    ask_open: float,
    haircut: float,
    stats: dict[str, int],
) -> tuple[str, bool]:
    """Order the fill, the stop and the target inside the entry bar from its 1-minute bars.

    Returns (outcome, ambiguous_minute): outcome is "stop", "target", "open" (neither was reached after the
    fill) or "fallback" (no consistent minutes: the 15m rule stays). It sets `stopped_on_entry`.

    Minute order is known except in two cases, which are counted (``ambiguous_minutes``) and never resolved in
    the trade's favour: a minute that reaches both the stop and the target (booked as the stop, like the 15m
    stop-first rule), and a touch-fill minute that also reaches the target (the target may have come before the
    fill, so it is not credited and the later minutes decide). A stop in the fill minute is after the fill: the
    stop lies beyond the limit, so price passes the limit on its way to the stop. A gap fill happens at the open
    of the first minute, so anything later in that minute is after the fill."""

    stats["entry_bars_consistent_m1" if minutes is not None else "entry_bars_no_consistent_m1"] += 1
    if minutes is None:
        stats["entry_bars_kept_15m_rule"] += 1
        return "fallback", False
    bid_m, ask_m = minutes
    buy = position.side == "buy"
    # A gap fill at the bar open fills in the first minute; a touch fill needs the minute that reaches the limit
    # (through it by the haircut).
    gap_fill = position.entry == (ask_open if buy else bid_open)
    trigger = position.entry if gap_fill else (position.entry - haircut if buy else position.entry + haircut)
    reach = ask_m[:, 2] <= trigger if buy else bid_m[:, 1] >= trigger
    if gap_fill:
        reach[0] = True
    if not reach.any():
        stats["entry_bars_kept_15m_rule"] += 1
        return "fallback", False
    fill_minute = int(np.argmax(reach))
    held = bid_m if buy else ask_m
    stop_hit = held[:, 2] <= position.stop if buy else held[:, 1] >= position.stop
    target_hit = held[:, 1] >= position.target if buy else held[:, 2] <= position.target
    before = bool(position.stopped_on_entry)
    outcome, ambiguous = "open", False
    for minute in range(fill_minute, len(held)):
        if stop_hit[minute] and target_hit[minute]:
            outcome, ambiguous = "stop", True  # both levels in one minute: order unknown, stop first
            break
        if stop_hit[minute]:
            outcome = "stop"
            break
        if target_hit[minute]:
            if minute == fill_minute and not gap_fill:
                ambiguous = True  # touch fill and target in one minute: order unknown, no credit for the target
                continue
            outcome = "target"
            break
    stats["entry_bars_resolved"] += 1
    stats["ambiguous_minutes"] += int(ambiguous)
    position.stopped_on_entry = outcome == "stop"
    if outcome == "stop":
        stats["entry_stop_after_fill"] += 1
    elif outcome == "target":
        stats["entry_target_after_fill"] += 1
        stats["entry_15m_said_stop_m1_said_target"] += int(before)
    else:
        stats["entry_neither_after_fill"] += 1
        stats["entry_15m_said_stop_m1_said_neither"] += int(before)
    return outcome, ambiguous


def _m1_exit_order(
    position: _Position, minutes: tuple[np.ndarray, np.ndarray]
) -> tuple[str, float, bool] | None:
    """For a later bar that holds both the stop and the target: which came first, minute by minute.

    Returns (reason, price, ambiguous_minute) or None when no minute reaches either level. A minute that
    reaches both is counted as ambiguous and treated as the stop."""

    bid_m, ask_m = minutes
    buy = position.side == "buy"
    held = bid_m if buy else ask_m
    stop_hit = held[:, 2] <= position.stop if buy else held[:, 1] >= position.stop
    target_hit = held[:, 1] >= position.target if buy else held[:, 2] <= position.target
    for minute in range(len(held)):
        if stop_hit[minute]:
            return "stop", position.stop, bool(target_hit[minute])
        if target_hit[minute]:
            return "target", position.target, False
    return None


def _as_float(value: object) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError("expected a number")
    return float(value)


def _money(value: float) -> Decimal:
    return Decimal(str(value))


def _mid_candles(times: np.ndarray, bid: np.ndarray, ask: np.ndarray) -> list[Candle]:
    candles: list[Candle] = []
    for index, stamp in enumerate(times):
        open_ = (float(bid[index, 0]) + float(ask[index, 0])) / 2.0
        high = (float(bid[index, 1]) + float(ask[index, 1])) / 2.0
        low = (float(bid[index, 2]) + float(ask[index, 2])) / 2.0
        close = (float(bid[index, 3]) + float(ask[index, 3])) / 2.0
        candles.append(
            Candle(
                open_time=datetime.fromtimestamp(int(stamp), tz=UTC),
                open=open_,
                high=max(high, open_, close),
                low=min(low, open_, close),
                close=close,
            )
        )
    return candles


def _align(times: np.ndarray, bars: list[HtfBar], directions: list[int | None]) -> list[int | None]:
    aligned: list[int | None] = []
    cursor = -1
    for stamp in times:
        moment = datetime.fromtimestamp(int(stamp), tz=UTC)
        while cursor + 1 < len(bars) and bars[cursor + 1].close_time <= moment:
            cursor += 1
        aligned.append(None if cursor < 0 else directions[cursor])
    return aligned


def _align_any(times: np.ndarray, bars: list[HtfBar], values: list) -> list:
    out: list = []
    cursor = -1
    for stamp in times:
        moment = datetime.fromtimestamp(int(stamp), tz=UTC)
        while cursor + 1 < len(bars) and bars[cursor + 1].close_time <= moment:
            cursor += 1
        out.append(None if cursor < 0 else values[cursor])
    return out


def _ema_source_bars(
    source: str,
    candles: list[Candle],
    bar_minutes: int,
    bars_1h: list[HtfBar],
) -> list[HtfBar]:
    """Closed bars used for EMA confluence. Entry-like sources return [] (use mid closes)."""

    if source == "entry":
        return []
    if source == "15m" and bar_minutes == 15:
        return []
    if source == "30m" and bar_minutes == 30:
        return []
    if source == "1h" and bar_minutes == 60:
        return []
    minutes = {"15m": 15, "30m": 30, "1h": 60}[source]
    if minutes % bar_minutes != 0:
        raise ValueError(f"{source} EMAs need entry bars that divide {minutes} minutes")
    if minutes == 60:
        return bars_1h
    return aggregate_closed(candles, minutes, bar_minutes)


def _ema_table(times: np.ndarray, mid_c: np.ndarray, bars: list[HtfBar], source: str) -> np.ndarray:
    """Row i = EMA 25/50/100/250 known before entry bar i opens (last closed bar). NaN until ready."""

    count = int(times.shape[0])
    out = np.full((count, len(EMA_LENGTHS)), np.nan, dtype=np.float64)
    if not bars:
        # entry timeframe (or an EMA source that matches the entry bar size)
        for column, length in enumerate(EMA_LENGTHS):
            series = ema(mid_c, length)
            ready = np.arange(series.shape[0]) >= length - 1
            series = np.where(ready, series, np.nan)
            out[1:, column] = series[:-1]
        return out
    closes = np.array([bar.close for bar in bars], dtype=np.float64)
    table = np.full((closes.shape[0], len(EMA_LENGTHS)), np.nan, dtype=np.float64)
    for column, length in enumerate(EMA_LENGTHS):
        series = ema(closes, length)
        ready = np.arange(series.shape[0]) >= length - 1
        table[:, column] = np.where(ready, series, np.nan)
    cursor = -1
    for index, stamp in enumerate(times):
        moment = datetime.fromtimestamp(int(stamp), tz=UTC)
        while cursor + 1 < len(bars) and bars[cursor + 1].close_time <= moment:
            cursor += 1
        if cursor >= 0:
            out[index] = table[cursor]
    return out


def _select_htf_mode(
    base_mode: str,
    select: str,
    direction_1h: int | None,
    direction_2h: int | None,
    direction_4h: int | None,
    high_vol: bool,
    stack: int,
) -> str:
    del direction_4h
    if select == "fixed":
        return base_mode
    if select == "vol":
        return "1h+2h" if high_vol else "1h+4h"
    if select == "agree":
        if direction_1h is not None and direction_2h is not None and direction_1h == direction_2h:
            return "1h+2h"
        return "1h+4h"
    if select == "ema_stack":
        if stack in {1, -1} and direction_2h == stack:
            return "1h+2h"
        return "1h+4h"
    return base_mode


def _progressed_risk(
    base: Decimal,
    trades: list[dict[str, object]],
    start_cash: float,
    mode: str,
    step: Decimal,
    cap: Decimal,
) -> Decimal:
    if mode == "off" or not trades:
        return base
    pnls = [float(item["pnl"]) for item in trades]
    if mode == "add_after_loss":
        risk = base
        for pnl in pnls:
            if pnl <= -0.005:
                risk = min(risk + step, cap)
            elif pnl >= 0.005:
                risk = base
        return risk
    if mode == "add_after_win":
        risk = base
        for pnl in pnls:
            if pnl >= 0.005:
                risk = min(risk + step, cap)
            elif pnl <= -0.005:
                risk = base
        return risk
    if mode == "half_after_2_losses":
        losses = 0
        for pnl in reversed(pnls):
            if pnl <= -0.005:
                losses += 1
            else:
                break
        return base / Decimal("2") if losses >= 2 else base
    if mode == "equity_ma20":
        equity = start_cash
        path: list[float] = []
        for pnl in pnls:
            equity += pnl
            path.append(equity)
        if len(path) < 20:
            return base
        average = sum(path[-20:]) / 20.0
        return base / Decimal("2") if path[-1] < average else base
    return base


def _aligned_high_vol(times: np.ndarray, bars: list[HtfBar], lookback: int, percentile: float) -> list[bool]:
    if not bars:
        return [False] * int(times.shape[0])
    high = np.array([bar.high for bar in bars], dtype=np.float64)
    low = np.array([bar.low for bar in bars], dtype=np.float64)
    close = np.array([bar.close for bar in bars], dtype=np.float64)
    series = atr_nz(high, low, close, 14)
    flags = np.zeros(series.shape[0], dtype=bool)
    for index in range(series.shape[0]):
        if index + 1 < lookback:
            continue
        window = series[index + 1 - lookback : index + 1]
        if not np.isfinite(window).all() or float(series[index]) <= 0:
            continue
        flags[index] = float(series[index]) >= float(np.percentile(window, percentile))
    return [bool(item) if item is not None else False for item in _align(times, bars, flags.tolist())]


def _aligned_ema_stack(times: np.ndarray, bars: list[HtfBar]) -> list[int]:
    if not bars:
        return [0] * int(times.shape[0])
    closes = np.array([bar.close for bar in bars], dtype=np.float64)
    e25 = ema(closes, 25)
    e50 = ema(closes, 50)
    e100 = ema(closes, 100)
    signs: list[int] = []
    for index in range(closes.shape[0]):
        if index < 99 or not (np.isfinite(e25[index]) and np.isfinite(e50[index]) and np.isfinite(e100[index])):
            signs.append(0)
        elif e25[index] > e50[index] > e100[index]:
            signs.append(1)
        elif e25[index] < e50[index] < e100[index]:
            signs.append(-1)
        else:
            signs.append(0)
    aligned = _align(times, bars, signs)
    return [0 if item is None else int(item) for item in aligned]


def _filter_check(
    side: str,
    fill: float,
    mode: str,
    d1h: int | None,
    d4h: int | None,
    d2h: int | None,
    counter_trend: str,
    ema_mode: str,
    ema_values: np.ndarray | None,
    atr: float,
    ema_near_atr: float,
) -> tuple[bool, str, bool]:
    """Would bias and EMA filters let this side/fill trade? (ok, reason, is_counter)."""

    verdict = entry_agrees(side, mode, d1h, d4h, d2h)
    is_counter = False
    if verdict != "agree":
        if counter_trend == "half" and verdict in {"blocked_1h", "blocked_4h", "blocked_2h"}:
            is_counter = True
        else:
            return False, verdict, False
    if ema_mode != "none" and not ema_confluence(side, fill, ema_mode, ema_values, atr, is_counter, ema_near_atr):
        return False, "blocked_ema", is_counter
    return True, "pass", is_counter


def _missed_record(
    kind: str,
    index: int,
    stamp: datetime,
    side: str,
    fill: float,
    atr: float,
    equity: float,
    completed: int,
    risk: Decimal,
    ok: bool,
    why: str,
    is_counter: bool,
    near_x: float = 0.0,
) -> dict[str, object]:
    effective = risk * Decimal("0.5") if is_counter else risk
    return {
        "kind": kind,
        "index": index,
        "time": stamp.isoformat(),
        "side": side,
        "fill": float(fill),
        "atr": float(atr),
        "equity": float(equity),
        "completed": int(completed),
        "risk": float(effective),
        "filters_pass": bool(ok),
        "filter_reason": why,
        "is_counter": bool(is_counter),
        "near_x": near_x,
    }


def _record_open_attempt(
    missed: list[dict[str, object]],
    info: dict[str, object],
    result: str,
    index: int,
    stamp: datetime,
    history: np.ndarray,
    window: np.ndarray,
    weights: np.ndarray,
    denominator: float,
    bid_bar: np.ndarray,
    ask_bar: np.ndarray,
    atr: float,
    equity: float,
    completed: int,
    risk: Decimal,
    mode: str,
    d1h: int | None,
    d4h: int | None,
    d2h: int | None,
    counter_trend: str,
    ema_mode: str,
    ema_values: np.ndarray | None,
    ema_near_atr: float,
    band_mult: float,
) -> None:
    kinds = {
        "blocked_ema": "ema_blocked",
        "missing_htf": "bias_blocked",
        "blocked_1h": "bias_blocked",
        "blocked_2h": "bias_blocked",
        "blocked_4h": "bias_blocked",
        "skipped_min_lot": "min_lot",
        "skipped_daily_precheck": "daily_cap",
        "skipped": "stop_breach_or_other",
        "blocked_side": "wrong_side_second_position",
    }
    if result == "none":
        if atr <= 0:
            return
        prior_sum = float(window.sum())
        for level in NEAR_LEVELS:
            near = level * atr
            for side, fill in (
                ("buy", _buy_fill(history, ask_bar, weights, denominator, prior_sum, band_mult, near)),
                ("sell", _sell_fill(history, bid_bar, weights, denominator, prior_sum, band_mult, near)),
            ):
                if fill is None:
                    continue
                ok, why, is_counter = _filter_check(
                    side, fill, mode, d1h, d4h, d2h, counter_trend, ema_mode, ema_values, atr, ema_near_atr
                )
                missed.append(
                    _missed_record("near_miss", index, stamp, side, fill, atr, equity, completed, risk, ok, why,
                                   is_counter, level)
                )
        return
    kind = kinds.get(result)
    if kind is None or "side" not in info:
        if result == "ambiguous":
            missed.append(
                _missed_record("ambiguous_both_sides", index, stamp, "buy", float(ask_bar[0]), atr, equity,
                               completed, risk, False, "ambiguous", False)
            )
        return
    side = str(info["side"])
    fill = float(info["fill"])  # type: ignore[arg-type]
    ok, why, is_counter = _filter_check(
        side, fill, mode, d1h, d4h, d2h, counter_trend, ema_mode, ema_values, atr, ema_near_atr
    )
    missed.append(_missed_record(kind, index, stamp, side, fill, atr, equity, completed, risk, ok, why, is_counter))


def _record_blocked_touch(
    missed: list[dict[str, object]],
    index: int,
    stamp: datetime,
    history: np.ndarray,
    window: np.ndarray,
    weights: np.ndarray,
    denominator: float,
    bid_bar: np.ndarray,
    ask_bar: np.ndarray,
    atr: float,
    equity: float,
    completed: int,
    risk: Decimal,
    kind: str,
    mode: str,
    d1h: int | None,
    d4h: int | None,
    d2h: int | None,
    counter_trend: str,
    ema_mode: str,
    ema_values: np.ndarray | None,
    ema_near_atr: float,
    band_mult: float,
) -> None:
    """A touch happened while the run could not enter (position open / same bar as a close)."""

    if atr <= 0 or history.shape[0] < KERNEL_LENGTH - 1:
        return
    prior_sum = float(window.sum())
    buy = _buy_fill(history, ask_bar, weights, denominator, prior_sum, band_mult)
    sell = _sell_fill(history, bid_bar, weights, denominator, prior_sum, band_mult)
    if (buy is None) == (sell is None):
        return
    side = "buy" if buy is not None else "sell"
    fill = buy if buy is not None else sell
    assert fill is not None
    ok, why, is_counter = _filter_check(
        side, fill, mode, d1h, d4h, d2h, counter_trend, ema_mode, ema_values, atr, ema_near_atr
    )
    missed.append(_missed_record(kind, index, stamp, side, fill, atr, equity, completed, risk, ok, why, is_counter))


def _entry_confirmation(
    position: _Position,
    history: np.ndarray,
    window: np.ndarray,
    weights: np.ndarray,
    denominator: float,
    bid_bar: np.ndarray,
    ask_bar: np.ndarray,
    band_mult: float,
) -> dict[str, object]:
    """Did the entry bar CLOSE beyond the band it touched? (Engine does not require this.)"""

    prior_sum = float(window.sum())
    if position.side == "buy":
        close = float(ask_bar[3])
        _e, _u, lower = endpoint_from_weights(history, close, weights, denominator, prior_sum, WIDTH, band_mult)
        confirmed = bool(np.isfinite(lower) and close <= lower)
    else:
        close = float(bid_bar[3])
        _e, upper, _l = endpoint_from_weights(history, close, weights, denominator, prior_sum, WIDTH, band_mult)
        confirmed = bool(np.isfinite(upper) and close >= upper)
    return {"closed_beyond_band": confirmed, "bar_close": close}


def hypothetical_trade(
    setup: dict[str, object],
    times: np.ndarray,
    bid: np.ndarray,
    ask: np.ndarray,
    costs: CostAssumptions,
    atr_multiple: float = float(ATR_MULTIPLE),
    force_min_lot: bool = False,
) -> dict[str, object] | None:
    """Play a recorded setup forward with the engine's own sizing, stop, target, and exit rules.

    The setup is treated as if it were the only position. Returns None when the engine would
    still refuse it (below minimum lot, stop already breached on the entry bar, margin).
    """

    index = int(setup["index"])  # type: ignore[arg-type]
    stamp = datetime.fromtimestamp(int(times[index]), tz=UTC)
    status, position = _build_position(
        index,
        stamp,
        str(setup["side"]),
        float(setup["fill"]),  # type: ignore[arg-type]
        float(setup["atr"]),  # type: ignore[arg-type]
        float(setup["equity"]),  # type: ignore[arg-type]
        int(setup["completed"]),  # type: ignore[arg-type]
        Decimal(str(setup["risk"])),
        costs,
        bid[index],
        ask[index],
        None,
        atr_multiple,
        bool(setup["is_counter"]),
        force_min_lot,
    )
    if status != "opened" or position is None:
        return None
    count = int(times.shape[0])
    trade: dict[str, object] | None = None
    for j in range(index + 1, count):
        closed = _exit_on_bar(
            position, bid[j], ask[j], exit_index=j, exit_time=datetime.fromtimestamp(int(times[j]), tz=UTC).isoformat()
        )
        if closed is not None:
            trade = closed[1]
            break
    if trade is None:
        trade = _flatten(position, float(bid[-1, 3]), float(ask[-1, 3]), "end_of_data", exit_index=count - 1)[1]
    risk_cash = abs(position.entry - position.stop) * position.ounces
    pnl = _as_float(trade["pnl"])
    return {
        "index": index,
        "exit_index": int(trade["exit_index"]),  # type: ignore[arg-type]
        "pnl": pnl,
        "r": pnl / risk_cash if risk_cash > 0 else 0.0,
        "lots": position.lots,
        "side": position.side,
        "reason": trade["reason"],
    }
