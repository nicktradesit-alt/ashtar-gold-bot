"""Stage-1 candidate list: one change at a time against the current default (baseline)."""
from __future__ import annotations

from decimal import Decimal


def C(cid: str, family: str, desc: str, kw: dict | None = None, gates: list | None = None,
      exit: dict | None = None, stop: dict | None = None) -> dict:
    return {"id": cid, "family": family, "desc": desc, "kw": kw or {}, "gates": gates or [],
            "exit": exit, "stop": stop}


def stage1(is_bad_hours: list[int], is_bad_days: list[int]) -> list[dict]:
    out = [C("baseline", "baseline", "Current default (15m, NWE 2.5, near 0.15, E4 1h, CT half, 3.5%, 1h+4h, news 0/+15).")]
    # --- EMA pairs / timeframes (replace E4 with a gate of the same shape) ---
    out.append(C("ema-replica-25/50-1h", "ema", "E4 rebuilt as a gate (sanity check: should match baseline closely).",
                 {"ema_mode": "none"}, [("ema", {"tf": "1h", "f": 25, "s": 50})]))
    for tf, f, s in (("1h", 9, 21), ("1h", 12, 26), ("1h", 20, 50), ("1h", 25, 100), ("1h", 50, 100),
                     ("1h", 50, 200), ("1h", 10, 30), ("4h", 9, 21), ("4h", 20, 50), ("4h", 25, 50),
                     ("e", 25, 50), ("e", 50, 200), ("e", 9, 21), ("e", 20, 50)):
        label = "15m" if tf == "e" else tf
        out.append(C(f"ema-{f}/{s}-{label}", "ema", f"Replace E4 with EMA {f}/{s} on {label} (buys need fast > slow).",
                     {"ema_mode": "none"}, [("ema", {"tf": tf, "f": f, "s": s})]))
    out.append(C("ema-off", "ema", "No EMA filter at all (more trades).", {"ema_mode": "none"}))
    out.append(C("ema-E2-stack", "ema", "Engine E2 stack 25>50>100 on 1h.", {"ema_mode": "E2"}))
    out.append(C("ema-E4-15m-source", "ema", "Engine E4 on 15m EMAs.", {"ema_source": "15m"}))
    # --- Trend / momentum indicators (added on top of the baseline) ---
    for tf in ("st", "st_1h", "st_4h"):
        lab = {"st": "15m", "st_1h": "1h", "st_4h": "4h"}[tf]
        out.append(C(f"supertrend-{lab}-with", "trend", f"Supertrend(10,3) {lab} must agree with the side.",
                     gates=[("trend_agree", {"key": tf, "with": True})]))
        out.append(C(f"supertrend-{lab}-against", "trend", f"Supertrend(10,3) {lab} must point AGAINST the side (stretched).",
                     gates=[("trend_agree", {"key": tf, "with": False})]))
    for key, lab in (("macd_hist", "15m"), ("macd_hist_1h", "1h")):
        out.append(C(f"macd-{lab}-with", "trend", f"MACD(12,26,9) histogram {lab} sign with the side.",
                     gates=[("trend_agree", {"key": key, "with": True})]))
        out.append(C(f"macd-{lab}-against", "trend", f"MACD histogram {lab} sign against the side.",
                     gates=[("trend_agree", {"key": key, "with": False})]))
    for mode in ("with", "against", "not_inside"):
        out.append(C(f"ichimoku-1h-{mode}", "trend", f"Ichimoku 1h cloud: {mode}.", gates=[("ichimoku", {"tf": "1h", "mode": mode})]))
    # --- ADX regime ---
    for key, lab in (("adx", "15m"), ("adx_1h", "1h")):
        for thr in (20, 25, 30, 40):
            out.append(C(f"adx-{lab}<{thr}", "adx", f"Skip entries when ADX(14) {lab} >= {thr}.",
                         gates=[("max", {"key": key, "thr": thr})]))
        for thr in (15, 20):
            out.append(C(f"adx-{lab}>={thr}", "adx", f"Only enter when ADX(14) {lab} >= {thr}.",
                         gates=[("min", {"key": key, "thr": thr})]))
        out.append(C(f"adx-{lab}-ct-only-if<25", "adx", f"Counter-trend entries only when ADX {lab} < 25.",
                     gates=[("ct_only_if", {"gate": ("max", {"key": key, "thr": 25})})]))
    # --- Oscillators ---
    for key, lab in (("rsi", "RSI14-15m"), ("rsi7", "RSI7-15m"), ("rsi_1h", "RSI14-1h")):
        for lo in (30, 40, 45):
            out.append(C(f"{lab}<= {lo}", "oscillator", f"{lab}: buys need <= {lo}, sells >= {100 - lo}.",
                         gates=[("osc", {"key": key, "lo": lo, "hi": 100 - lo})]))
    for lo in (20, 30):
        out.append(C(f"stoch<= {lo}", "oscillator", f"Stochastic(14,3) %K: buys need <= {lo}, sells >= {100 - lo}.",
                     gates=[("osc", {"key": "stoch", "lo": lo, "hi": 100 - lo})]))
    for lo in (-100, -50):
        out.append(C(f"cci<= {lo}", "oscillator", f"CCI(20): buys need <= {lo}, sells >= {-lo}.",
                     gates=[("osc", {"key": "cci", "lo": lo, "hi": -lo})]))
    out.append(C("rsi-ct-only-if<=40", "oscillator", "Counter-trend entries need RSI14 15m <= 40 (sells >= 60).",
                 gates=[("ct_only_if", {"gate": ("osc", {"key": "rsi", "lo": 40, "hi": 60})})]))
    # --- Bands / channels / levels ---
    for k in (0.0, 0.5, 1.0):
        out.append(C(f"bollinger-stretch-k{k}", "bands", f"Previous close within {k} x ATR of (or beyond) Bollinger(20,2) band.",
                     gates=[("stretch", {"lo_key": "bb_lo", "hi_key": "bb_up", "k": k})]))
        out.append(C(f"keltner-stretch-k{k}", "bands", f"Previous close within {k} x ATR of Keltner(20, 1.5 ATR) band.",
                     gates=[("stretch", {"lo_key": "kc_lo", "hi_key": "kc_up", "k": k})]))
        out.append(C(f"donchian-stretch-k{k}", "bands", f"Previous close within {k} x ATR of the 20-bar Donchian low/high.",
                     gates=[("stretch", {"lo_key": "don_lo", "hi_key": "don_hi", "k": k})]))
    for lo in (20, 50):
        out.append(C(f"bb-width-pct>={lo}", "bands", f"Bollinger width percentile (10 days) >= {lo} (no squeeze).",
                     gates=[("min", {"key": "bb_width_pct", "thr": lo})]))
    for k in (0.0, 1.0, 2.0):
        out.append(C(f"twap-revert-k{k}", "levels", f"Buys only {k} x ATR below the UTC-day TWAP (VWAP stand-in), sells above.",
                     gates=[("side_of", {"key": "vwap", "k": k})]))
    out.append(C("twap-trend", "levels", "Buys only above the day TWAP, sells below.", gates=[("side_of", {"key": "vwap", "trend": True})]))
    out.append(C("pivot-revert", "levels", "Buys only below the daily floor pivot, sells above.", gates=[("side_of", {"key": "pivot"})]))
    out.append(C("pivot-trend", "levels", "Buys only above the daily pivot, sells below.", gates=[("side_of", {"key": "pivot", "trend": True})]))
    # --- Volatility / spread / session / calendar / news ---
    for lo, hi in ((20, 101), (40, 101), (0, 80), (20, 90), (40, 90)):
        out.append(C(f"atr-pct-{lo}-{hi}", "volatility", f"Only enter when the ATR percentile (10 days) is in [{lo}, {hi}).",
                     gates=[("range", {"key": "atr_pct", "lo": lo, "hi": hi})]))
    for thr in (1.5, 2.0):
        out.append(C(f"spread-ratio<{thr}", "spread", f"Skip when the last bar's spread is >= {thr} x its 1-day average.",
                     gates=[("max", {"key": "spread_ratio", "thr": thr})]))
    out.append(C("block-is-worst-hours", "session", f"Block UTC hours that lost in-sample: {is_bad_hours}.",
                 gates=[("block_hours", {"hours": is_bad_hours})]))
    out.append(C("block-asia-0-3", "session", "Block 00-03 UTC.", gates=[("block_hours", {"hours": [0, 1, 2]})]))
    out.append(C("overlap-only-12-17", "session", "Only 12-17 UTC (London/NY overlap).",
                 gates=[("block_hours", {"hours": [h for h in range(24) if not 12 <= h < 17]})]))
    out.append(C("block-late-ny-18-21", "session", "Block 18-21 UTC.", gates=[("block_hours", {"hours": [18, 19, 20]})]))
    out.append(C("block-is-worst-weekdays", "calendar", f"Block weekdays that lost in-sample: {is_bad_days} (0=Mon).",
                 gates=[("block_weekdays", {"days": is_bad_days})]))
    out.append(C("news-off", "news", "No release skip.", {"release_times": ()}))
    out.append(C("news-30/30", "news", "Skip 30 min before to 30 min after every release.",
                 gates=[("news", {"before": 30, "after": 30})]))
    out.append(C("news-60/60", "news", "Skip 60 min before to 60 min after every release.",
                 gates=[("news", {"before": 60, "after": 60})]))
    # --- Band settings / entry trigger (more trades) ---
    for m in (2.0, 2.25, 2.75, 3.0):
        out.append(C(f"band-mult-{m}", "band", f"NWE band multiplier {m}.", {"band_mult": m}))
    for k in (0.0, 0.1, 0.2, 0.25, 0.3):
        out.append(C(f"near-touch-{k}", "band", f"Near-touch tolerance {k} x ATR.", {"near_touch_atr": k}))
    out.append(C("entries-5m", "more_trades", "5-minute entry bars (bands, ATR and stops on 5m).", {"bar_minutes": 5}))
    out.append(C("entries-5m-mult3", "more_trades", "5-minute entries with mult 3.0.", {"bar_minutes": 5, "band_mult": 3.0}))
    out.append(C("max-positions-2", "more_trades", "Up to 2 same-side positions (second at half risk).",
                 {"max_positions": 2, "second_position_risk_scale": Decimal("0.5")}))
    out.append(C("same-bar-reentry", "more_trades", "Allow re-entry on the bar a trade closed (optimistic).", {"same_bar_reentry": True}))
    for mode in ("1h", "1h+2h", "none"):
        out.append(C(f"htf-{mode}", "more_trades", f"Higher-timeframe bias mode {mode}.", {"mode": mode}))
    # --- Exits ---
    for be in (0.3, 0.5, 0.7):
        out.append(C(f"breakeven-{be}", "exit", f"Stop to entry after {be} of the way to target.", {"breakeven_at": be}))
    for ta_, ts in ((0.5, 0.3), (1.0, 0.3), (1.0, 0.5), (1.5, 0.0)):
        out.append(C(f"trail-{ta_}atr-from-{ts}", "exit", f"Trail stop {ta_} x ATR after {ts} of the way to target.",
                     {"trail_atr": ta_, "trail_start": ts}))
    out.append(C("partial-50@0.5+be", "exit", "Take 50% at 0.5 of target, stop to entry on the rest.",
                 {"partial_tp_fraction": 0.5, "partial_tp_at": 0.5, "partial_move_breakeven": True}))
    for s in (0.75, 1.25, 1.5, 2.0):
        out.append(C(f"target-x{s}", "exit", f"Margin target x {s}.", {"target_scale": s}))
    for n in (4, 8, 16, 32):
        out.append(C(f"time-stop-{n}", "exit", f"Close at bar close after {n} bars (x15m).", {"time_stop_bars": n}))
    out.append(C("midline-exit", "exit", "Close when the bar closes past the NWE midline.", exit={"kind": "midline"}))
    out.append(C("rsi-exit-70", "exit", "Close buys when RSI14 >= 70 (sells <= 30) at a bar close.", exit={"kind": "rsi", "hi": 70}))
    for am in (1.5, 2.5, 3.0):
        out.append(C(f"stop-{am}atr", "stop", f"Stop {am} x ATR instead of 2.0.", {"atr_multiple": am}))
    for n, buf in ((20, 0.5), (10, 0.5)):
        out.append(C(f"swing-stop-{n}-buf{buf}", "stop", f"Stop beyond the {n}-bar swing + {buf} ATR, clipped 0.75-3 ATR.",
                     stop={"n": n, "buffer": buf}))
    for n in (5, 10, 20):
        out.append(C(f"swing-stop-{n}", "stop", f"Stop beyond the {n}-bar swing low/high + 0.25 ATR, clipped 0.75-3 ATR.",
                     stop={"n": n, "buffer": 0.25}))
    # --- Sizing ---
    for r in ("0.025", "0.03", "0.04", "0.045"):
        out.append(C(f"risk-{r}", "sizing", f"Risk {float(r) * 100:g}% per trade.", {"risk_fraction": Decimal(r)}))
    for s in ("0.25", "0.75", "1.0"):
        out.append(C(f"ct-scale-{s}", "sizing", f"Counter-trend risk x {s}.", {"counter_trend_risk_scale": Decimal(s)}))
    out.append(C("ct-skip", "sizing", "Skip counter-trend entries.", {"counter_trend": "skip"}))
    for s in (0.5, 0.75):
        out.append(C(f"with-trend-x{s}", "sizing", f"With-trend entries at {s} x risk (counter-trend unchanged half).",
                     gates=[("trend_scale", {"scale": s})]))
    for mode in ("inverse", "cut_high", "boost_low"):
        out.append(C(f"vol-size-{mode}", "sizing", f"ATR-based size scaling {mode}.", {"vol_size": mode}))
    for mode in ("half_after_2_losses", "equity_ma20"):
        out.append(C(f"risk-progress-{mode}", "sizing", f"Risk progression {mode}.", {"risk_progress": mode}))
    out.append(C("half-size-if-st15-with", "sizing", "Half risk when 15m Supertrend agrees with the side.",
                 gates=[("scale_if", {"gate": ("trend_agree", {"key": "st", "with": True}), "scale": 0.5})]))
    out.append(C("half-size-adx15-25-30", "sizing", "Half risk when ADX 15m in [25, 30).",
                 gates=[("scale_if", {"gate": ("range", {"key": "adx", "lo": 25, "hi": 30}), "scale": 0.5})]))
    return out
