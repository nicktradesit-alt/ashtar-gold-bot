"""Win / loss attribution for the baseline (current default) trades. Backtest only, no broker.

Usage: python reports/indicator_research/attribution.py  ->  attribution.json
"""
from __future__ import annotations

import json
import sys
from datetime import datetime
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common  # noqa: E402


def trade_rows(win: str = "full") -> list[dict]:
    res = common.run(common.BASELINE, win, commission=True, keep_trades=True)
    times, bid, ask, F = common.bars(15)
    rows = []
    for t, r in zip(res["trade_list"], common.r_values(res["trade_list"]), strict=True):
        i, j = int(t["entry_index"]), int(t["exit_index"])
        sd = float(t["stop_distance"])
        buy = t["side"] == "buy"
        # Interior bars only (after the entry bar, before the exit bar): the order of events inside
        # the entry and exit bars is unknown, so including them would overstate MFE / MAE.
        seg = slice(i + 1, j)
        if j - i < 2:
            mfe = mae = 0.0
        elif buy:
            mfe = max(0.0, (float(np.max(bid[seg, 1])) - t["entry"]) / sd)
            mae = max(0.0, (t["entry"] - float(np.min(bid[seg, 2]))) / sd)
        else:
            mfe = max(0.0, (t["entry"] - float(np.min(ask[seg, 2]))) / sd)
            mae = max(0.0, (float(np.max(ask[seg, 1])) - t["entry"]) / sd)
        atr = F["atr"][i]
        side_sign = 1 if buy else -1
        rows.append({
            "entry_time": t["entry_time"], "exit_time": t["exit_time"], "side": t["side"],
            "pnl": float(t["pnl"]), "r": r, "win": float(t["pnl"]) >= 0.005,
            "reason": t["reason"], "counter_trend": bool(t["counter_trend"]),
            "hour": int(F["hour"][i]), "weekday": int(F["weekday"][i]),
            "month": t["entry_time"][:7],
            "atr_pct": float(F["atr_pct"][i]), "adx": float(F["adx"][i]), "adx_1h": float(F["adx_1h"][i]),
            "rsi": float(F["rsi"][i]),
            "dist_vwap_atr": side_sign * (float(F["vwap"][i]) - t["entry"]) / atr,
            "ema_1h_trend": float(F["ema25_50_1h"][i]) * side_sign,
            "st_1h_agree": float(F["st_1h"][i]) * side_sign,
            "st_15m_agree": float(F["st"][i]) * side_sign,
            "spread": float(ask[i, 0] - bid[i, 0]),
            "min_to_release": float(min(F["min_to_next_release"][i], F["min_since_release"][i])),
            "hold_bars": j - i,
            "mfe_r": mfe, "mae_r": mae,
            "target_r": (float(t["target_distance"]) / sd) if t["target_distance"] else None,
            "lots": float(t["lots"]),
        })
    return rows


def bucket(rows: list[dict], key, label: str) -> list[dict]:
    groups: dict[object, list[dict]] = {}
    for row in rows:
        groups.setdefault(key(row), []).append(row)
    out = []
    for k in sorted(groups, key=lambda v: (str(type(v)), v)):
        g = groups[k]
        pn = [x["pnl"] for x in g]
        out.append({label: k, "trades": len(g), "win_rate": round(sum(x["win"] for x in g) / len(g), 3),
                    "net_pnl": round(sum(pn), 2), "sum_r": round(sum(x["r"] for x in g), 2),
                    "avg_r": round(sum(x["r"] for x in g) / len(g), 3),
                    "avg_win": round(float(np.mean([p for p in pn if p > 0])), 2) if any(p > 0 for p in pn) else 0,
                    "avg_loss": round(float(np.mean([p for p in pn if p < 0])), 2) if any(p < 0 for p in pn) else 0})
    return out


def q(edges):
    def f(v):
        if v is None or not np.isfinite(v):
            return "n/a"
        for lo, hi in zip(edges[:-1], edges[1:], strict=True):
            if lo <= v < hi:
                return f"{lo:g}–{hi:g}"
        return f">={edges[-1]:g}" if v >= edges[-1] else f"<{edges[0]:g}"
    return f


def session(h: int) -> str:
    if h < 7:
        return "Asia 00-07 UTC"
    if h < 12:
        return "London 07-12 UTC"
    if h < 17:
        return "London/NY overlap 12-17 UTC"
    return "NY late 17-24 UTC"


def main() -> None:
    rows = trade_rows("full")
    is_rows = [r for r in rows if datetime.fromisoformat(r["entry_time"]) < common.SPLIT]
    wins = [r for r in rows if r["win"]]
    losses = [r for r in rows if not r["win"]]
    breakdowns = {
        "hour_utc": bucket(rows, lambda r: r["hour"], "hour_utc"),
        "session": bucket(rows, lambda r: session(r["hour"]), "session"),
        "weekday": bucket(rows, lambda r: ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"][r["weekday"]], "weekday"),
        "month": bucket(rows, lambda r: r["month"], "month"),
        "side": bucket(rows, lambda r: r["side"], "side"),
        "trend": bucket(rows, lambda r: "counter-trend (half size)" if r["counter_trend"] else "with 1h+4h trend",
                        "trend"),
        "atr_percentile": bucket(rows, lambda r: q([0, 20, 40, 60, 80, 101])(r["atr_pct"]), "atr_percentile"),
        "adx_15m": bucket(rows, lambda r: q([0, 15, 20, 25, 30, 40, 100])(r["adx"]), "adx_15m"),
        "adx_1h": bucket(rows, lambda r: q([0, 15, 20, 25, 30, 40, 100])(r["adx_1h"]), "adx_1h"),
        "rsi_15m": bucket(rows, lambda r: q([0, 20, 30, 40, 60, 70, 80, 101])(r["rsi"]), "rsi_15m"),
        "dist_from_session_twap_atr": bucket(rows, lambda r: q([-99, -2, -1, 0, 1, 2, 99])(r["dist_vwap_atr"]),
                                             "dist_from_session_twap_atr"),
        "ema25_50_1h_vs_side": bucket(rows, lambda r: {1.0: "with", -1.0: "against"}.get(r["ema_1h_trend"], "n/a"),
                                      "ema25_50_1h_vs_side"),
        "supertrend_1h_vs_side": bucket(rows, lambda r: {1.0: "with", -1.0: "against"}.get(r["st_1h_agree"], "n/a"),
                                        "supertrend_1h_vs_side"),
        "supertrend_15m_vs_side": bucket(rows, lambda r: {1.0: "with", -1.0: "against"}.get(r["st_15m_agree"], "n/a"),
                                         "supertrend_15m_vs_side"),
        "spread_at_entry": bucket(rows, lambda r: q([0, 0.2, 0.3, 0.4, 0.6, 1.0, 99])(r["spread"]), "spread_at_entry"),
        "minutes_from_release": bucket(rows, lambda r: q([0, 30, 60, 120, 240, 10**9])(r["min_to_release"]),
                                       "minutes_from_release"),
        "exit_reason": bucket(rows, lambda r: r["reason"], "exit_reason"),
        "holding_bars_15m": bucket(rows, lambda r: q([0, 1, 2, 4, 8, 16, 32, 10**6])(r["hold_bars"]),
                                   "holding_bars_15m"),
        "losers_mfe_r_before_stop": bucket(losses, lambda r: q([0, 0.1, 0.25, 0.5, 0.75, 99])(r["mfe_r"]),
                                           "losers_mfe_r_before_stop"),
        "winners_mae_r_before_target": bucket(wins, lambda r: q([0, 0.25, 0.5, 0.75, 1.0, 99])(r["mae_r"]),
                                              "winners_mae_r_before_target"),
    }
    summary = {
        "trades": len(rows), "wins": len(wins), "losses": len(losses),
        "gross_win": round(sum(r["pnl"] for r in wins), 2), "gross_loss": round(sum(r["pnl"] for r in losses), 2),
        "avg_win": round(float(np.mean([r["pnl"] for r in wins])), 2),
        "avg_loss": round(float(np.mean([r["pnl"] for r in losses])), 2),
        "avg_win_r": round(float(np.mean([r["r"] for r in wins])), 3),
        "avg_loss_r": round(float(np.mean([r["r"] for r in losses])), 3),
        "median_target_r": round(float(np.median([r["target_r"] for r in rows if r["target_r"]])), 3),
        "losers_reaching_0.25r_first": sum(r["mfe_r"] >= 0.25 for r in losses),
        "losers_reaching_0.5r_first": sum(r["mfe_r"] >= 0.5 for r in losses),
        "losers_reaching_target_fraction_0.5_first": sum(
            r["target_r"] is not None and r["mfe_r"] >= 0.5 * r["target_r"] for r in losses),
        "winners_with_mae_over_0.5r": sum(r["mae_r"] >= 0.5 for r in wins),
        "entry_bar_stops": sum(r["reason"] == "entry_bar_stop" for r in rows),
        "entry_bar_stop_pnl": round(sum(r["pnl"] for r in rows if r["reason"] == "entry_bar_stop"), 2),
        "mfe_mae_note": "interior bars only (entry and exit bars excluded); trades held under 2 bars count 0",
    }
    in_sample_hours = bucket(is_rows, lambda r: r["hour"], "hour_utc")
    payload = {
        "assumptions": "Baseline = current default; full window Nov 9 2025 – Nov 8 2026 UTC; $2,000 start; "
                       "$7/lot round-turn commission assumption plus file spread; stop_out accounting; "
                       "Dukascopy bid/ask; contract assumption 100 oz/lot (not a GatesFX specification). "
                       "Backtest only, no orders.",
        "summary": summary, "breakdowns": breakdowns, "in_sample_hour_utc": in_sample_hours,
        "trades": rows,
    }
    (common.HERE / "attribution.json").write_text(json.dumps(payload, indent=1, default=float))
    print(json.dumps(summary, indent=1))
    for name, table in breakdowns.items():
        print("\n##", name)
        for row in table:
            print("  ", row)


if __name__ == "__main__":
    main()
