"""EMA grid study on the gold bot's 5m and 15m entries (backtest research only; no orders, no broker).

Stages (each tf = entry timeframe 15 or 5):
  refs      default (hour block), default with near_touch_atr 0.2, default without the hour block
  attrib    trade population = default entries with the trailing halt off (labelled), R per trade
  screen    every EMA condition (840 singles), pairs of the top 25, and score-based sizing, scored on
            tune-window trades by the change in total R; a permutation null (R shuffled across trades)
            gives the family-wise 95% bar for the best of all conditions tried
  pool      top singles (skip and half-size), top pairs, top sizing schemes, plus the user's
            TradingView EMAs (100/170/610/1585 on 5m) forced in
  engine    every pool candidate run through the real engine: tune at 7 starts, held-out at 7 starts,
            walk-forward test folds; $7/lot (and $0 at the first start)
  wf_select clean walk-forward: per fold, screen on the fold's tune trades, run top 5 in the engine on the
            fold tune window, pick the best, run it on the fold test window
  null      random gates with the same block rate as the best tune candidate (held-out)
  triggers  standalone pullback-to-EMA entries (sim.py from reports/m1_confluence)
  nas100    same rules on NAS100, not tuned there
Usage: python reports/ema_grid/study.py [--workers 8] [--quick]
"""

from __future__ import annotations

# ruff: noqa: E501
import argparse
import json
import statistics
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "m1_confluence"))
import emafeat  # noqa: E402
import engine as E  # noqa: E402

TFS = (15, 5)
N_PERM = 500
FORCED = [f"side|5|{L}|{p}" for L in (100, 170, 610, 1585) for p in ("with", "against")]


def _init() -> None:
    E.data("gold")
    E.data("nas100")


def pmap(pool, specs: list[dict]) -> list[dict]:
    return list(pool.map(E.run, specs, chunksize=1))


# ---------------------------------------------------------------- trade-level screen
def trade_matrix(F: emafeat.Features, rows: list[dict], names: list[str]) -> tuple[np.ndarray, np.ndarray]:
    """keep[t, c] (bool) and defined[t, c] for trades t and conditions c."""
    idx = np.array([r["i"] for r in rows], dtype=int)
    side = np.array([r["side"] for r in rows], dtype=int)
    keep = np.zeros((len(rows), len(names)), dtype=bool)
    dfd = np.zeros_like(keep)
    for j, n in enumerate(names):
        b, s = F.cond(n)
        keep[:, j] = np.where(side > 0, b[idx], s[idx])
        dfd[:, j] = F.defined(n)[idx]
    return keep, dfd


def size_matrix(F: emafeat.Features, rows: list[dict], schemes: list[str]) -> np.ndarray:
    idx = np.array([r["i"] for r in rows], dtype=int)
    side = np.array([r["side"] for r in rows], dtype=int)
    out = np.zeros((len(rows), len(schemes)))
    for j, sc in enumerate(schemes):
        g = E.gate({"ssize": sc}, F)
        out[:, j] = np.where(side > 0, g["buy"][idx], g["sell"][idx])
    return out


def screen(rv: np.ndarray, keep: np.ndarray, dfd: np.ndarray, names: list[str]) -> list[dict]:
    n = rv.shape[0]
    out = []
    for j, name in enumerate(names):
        k = keep[:, j]
        nk = int(k.sum())
        kr, rr = rv[k], rv[~k]
        t = None
        if 5 <= nk <= n - 5:
            se = np.sqrt(kr.var(ddof=1) / nk + rr.var(ddof=1) / (n - nk))
            t = float((kr.mean() - rr.mean()) / se) if se > 0 else None
        out.append({
            "cond": name, "n": n, "kept": nk, "keep_frac": round(nk / n, 3), "defined": round(float(dfd[:, j].mean()), 3),
            "delta_sum_r": round(float(-rr.sum()), 3), "avg_r_kept": round(float(kr.mean()), 3) if nk else None,
            "avg_r_removed": round(float(rr.mean()), 3) if nk < n else None,
            "wr_kept": round(float((kr > 0).mean()), 3) if nk else None,
            "wr_removed": round(float((rr > 0).mean()), 3) if nk < n else None, "t": None if t is None else round(t, 2),
        })  # fmt: skip
    return out


def eligible(r: dict) -> bool:
    return r["defined"] >= 0.8 and 0.3 <= r["keep_frac"] <= 0.97


def perm_null(rv: np.ndarray, mats: list[np.ndarray], ok: list[np.ndarray], seed: int = 0) -> dict:
    """Max over all eligible rules of the change in total R, with R shuffled across trades."""
    rng = np.random.default_rng(seed)
    maxes = []
    for _ in range(N_PERM):
        p = rng.permutation(rv)
        best = -np.inf
        for m, o in zip(mats, ok, strict=True):
            if m.dtype == bool:
                d = -(p[:, None] * ~m).sum(axis=0)
            else:
                d = (p[:, None] * (m - 1)).sum(axis=0)
            d = np.where(o, d, -np.inf)
            best = max(best, float(d.max()))
        maxes.append(best)
    a = np.array(maxes)
    return {"n_perm": N_PERM, "p95_max_delta_r": round(float(np.quantile(a, 0.95)), 3),
            "median_max_delta_r": round(float(np.median(a)), 3)}  # fmt: skip


# ---------------------------------------------------------------- attribution tables
def attribution(F: emafeat.Features, rows: list[dict], contract_rows_oos: list[dict]) -> dict:
    out: dict[str, list] = {"numeric": [], "nearest": []}
    sets = {"tune": rows, "oos": contract_rows_oos}

    def vals(rs: list[dict], key: tuple) -> tuple[np.ndarray, np.ndarray]:
        idx = np.array([r["i"] for r in rs])
        side = np.array([r["side"] for r in rs])
        rv = np.array([r["r"] for r in rs])
        kind = key[0]
        if kind == "dist":
            v = F.dist[key[1:]][idx] * side
        elif kind == "slope":
            v = F.slope[key[1:]][idx] * side
        elif kind == "score":
            s = F.score[key[1]][idx]
            v = np.where(side > 0, s, 1 - s)
        elif kind == "order":
            s = F.order[key[1]][idx]
            v = np.where(side > 0, s, 1 - s)
        else:
            v = F.comp[key[1]][idx]
        return v, rv

    keys = [("dist", tf, L) for tf in emafeat.TFS for L in emafeat.LENGTHS]
    keys += [("slope", tf, L) for tf in emafeat.TFS for L in emafeat.LENGTHS]
    keys += [(k, tf) for k in ("score", "order", "comp") for tf in emafeat.TFS]
    for key in keys:
        v, rv = vals(rows, key)
        fin = np.isfinite(v)
        if fin.mean() < 0.8:
            continue
        edges = np.quantile(v[fin], [0.2, 0.4, 0.6, 0.8])
        row = {
            "feature": "|".join(str(x) for x in key),
            "defined": round(float(fin.mean()), 3),
            "edges": [round(float(e), 3) for e in edges],
        }
        for nm, rs in sets.items():
            vv, rr = vals(rs, key)
            ff = np.isfinite(vv)
            b = np.digitize(vv[ff], edges)
            row[nm] = [
                {
                    "n": int((b == q).sum()),
                    "avg_r": round(float(rr[ff][b == q].mean()), 3) if (b == q).any() else None,
                    "wr": round(float((rr[ff][b == q] > 0).mean()), 3) if (b == q).any() else None,
                }  # fmt: skip
                for q in range(5)
            ]
        t5 = [x["avg_r"] for x in row["tune"] if x["avg_r"] is not None]
        row["tune_spread"] = round(max(t5) - min(t5), 3) if t5 else 0
        o = row["oos"]
        tt = row["tune"]
        hi, lo = (
            int(np.argmax([x["avg_r"] if x["avg_r"] is not None else -9 for x in tt])),
            int(np.argmin([x["avg_r"] if x["avg_r"] is not None else 9 for x in tt])),
        )
        row["oos_same_sign"] = bool(
            o[hi]["avg_r"] is not None and o[lo]["avg_r"] is not None and o[hi]["avg_r"] > o[lo]["avg_r"]
        )
        out["numeric"].append(row)
    out["numeric"].sort(key=lambda r: -r["tune_spread"])
    for tf in emafeat.TFS:
        for nm, rs in sets.items():
            idx = np.array([r["i"] for r in rs])
            rv = np.array([r["r"] for r in rs])
            ne = F.nearest(tf)[idx]
            for L in emafeat.LENGTHS:
                m = ne == L
                if m.any():
                    out["nearest"].append({"tf": tf, "window": nm, "ema": L, "n": int(m.sum()),
                                           "avg_r": round(float(rv[m].mean()), 3), "wr": round(float((rv[m] > 0).mean()), 3)})  # fmt: skip
    return out


# ---------------------------------------------------------------- main
def cand_label(c: dict | None) -> str:
    if not c:
        return "default"
    return " + ".join(f"{k}:{v}" for k, v in c.items())


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--quick", action="store_true")
    args = ap.parse_args()
    t0 = time.perf_counter()
    global N_PERM
    if args.quick:
        N_PERM = 20
    out: dict[str, object] = {
        "generated": datetime.now().astimezone().isoformat(timespec="seconds"),
        "orders_sent": False,
    }

    def log(msg: str) -> None:
        print(f"[{time.perf_counter() - t0:6.0f}s] {msg}", flush=True)

    names = emafeat.all_conditions()
    schemes = [f"{tf}|{lo}|{hi}|{pol}" for tf in emafeat.TFS for lo in (0.0, 0.2, 0.4) for hi in (0.6, 0.8, 1.0)
               for pol in ("with", "against") if lo < hi]  # fmt: skip
    with ProcessPoolExecutor(args.workers, initializer=_init) as pool:
        gold = E.data("gold")
        for tf in TFS:
            res: dict[str, object] = {}
            F = gold[tf][3]
            refs = {"default": None, "near_touch_0.2": "nt", "no_hour_block": "nohb"}

            def ref_kw(r: str | None) -> dict:
                return {"near_touch_atr": 0.2} if r == "nt" else ({"block_entry_hours_utc": ()} if r == "nohb" else {})

            specs = []
            for rname, r in refs.items():
                for c in (False, True):
                    specs += [
                        {"tf": tf, "window": w, "commission": c, "kw": ref_kw(r), "ref": rname}
                        for w in ("tune", "oos", "full")
                    ]
                specs += [
                    {"tf": tf, "window": "tune", "offset": o, "kw": ref_kw(r), "ref": rname} for o in E.TUNE_OFFSETS
                ]
                specs += [{"tf": tf, "window": "oos", "offset": o, "kw": ref_kw(r), "ref": rname} for o in E.OFFSETS]
                specs += [
                    {"tf": tf, "window": f"wf{k}{p}", "kw": ref_kw(r), "ref": rname}
                    for k in range(1, 5)
                    for p in ("tune", "test")
                ]
            res["refs"] = pmap(pool, specs)
            log(f"tf{tf} refs {len(specs)}")
            pop = pmap(
                pool,
                [
                    {"tf": tf, "window": w, "halt": False, "balance": 100000, "keep": True}
                    for w in ("tune", "oos", "full")
                ],
            )
            rows_t, rows_o, rows_f = (p.pop("trade_rows") for p in pop)
            res["population"] = pop
            res["attribution"] = attribution(F, rows_t, rows_o)
            log(f"tf{tf} attribution: {len(rows_t)} tune trades, {len(rows_o)} held-out trades")
            # screen singles
            rv = np.array([r["r"] for r in rows_t])
            keep, dfd = trade_matrix(F, rows_t, names)
            singles = screen(rv, keep, dfd, names)
            el = [s for s in singles if eligible(s)]
            el.sort(key=lambda s: -s["delta_sum_r"])
            top25 = [s["cond"] for s in el[:25]]
            pair_names = [f"{a}&{b}" for i, a in enumerate(top25) for b in top25[i + 1 :]]
            pk, pd = trade_matrix(F, rows_t, pair_names)
            pairs = screen(rv, pk, pd, pair_names)
            pel = sorted([p for p in pairs if eligible(p)], key=lambda s: -s["delta_sum_r"])
            sm = size_matrix(F, rows_t, schemes)
            sizing = [{"scheme": sc, "delta_sum_r": round(float((rv * (sm[:, j] - 1)).sum()), 3),
                       "mean_mult": round(float(sm[:, j].mean()), 3)} for j, sc in enumerate(schemes)]  # fmt: skip
            sel = sorted([s for s in sizing if s["mean_mult"] >= 0.5], key=lambda s: -s["delta_sum_r"])
            ok_s = np.array([eligible(s) for s in singles])
            ok_p = np.array([eligible(p) for p in pairs])
            null = perm_null(rv, [keep, pk, sm], [ok_s, ok_p, np.array([s["mean_mult"] >= 0.5 for s in sizing])])
            # same rules scored on held-out trades (no selection there)
            rvo = np.array([r["r"] for r in rows_o])
            ko, do = trade_matrix(F, rows_o, names)
            singles_oos = {s["cond"]: s for s in screen(rvo, ko, do, names)}
            res["screen"] = {
                "n_singles": len(names), "n_singles_eligible": len(el), "n_pairs": len(pair_names), "n_pairs_eligible": len(pel),
                "n_sizing": len(schemes), "null": null,
                "singles_top": [{**s, "oos": singles_oos[s["cond"]]} for s in el[:40]],
                "pairs_top": pel[:25], "sizing_top": sel[:15],
                "n_singles_above_null": sum(s["delta_sum_r"] > null["p95_max_delta_r"] for s in el),
                "n_pairs_above_null": sum(p["delta_sum_r"] > null["p95_max_delta_r"] for p in pel),
                "forced": [{**next(s for s in singles if s["cond"] == f), "oos": singles_oos[f]} for f in FORCED],
                "singles_oos_corr": round(float(np.corrcoef([s["delta_sum_r"] for s in el],
                                                            [singles_oos[s["cond"]]["delta_sum_r"] for s in el])[0, 1]), 3),
            }  # fmt: skip
            log(f"tf{tf} screen: {len(el)} singles, {len(pel)} pairs eligible; null p95 {null['p95_max_delta_r']}")
            pool_c: list[dict] = [{"filter": s["cond"]} for s in el[:20]]
            pool_c += [{"half": s["cond"]} for s in el[:10]]
            pool_c += [{"filter": p["cond"]} for p in pel[:15]]
            pool_c += [{"ssize": s["scheme"]} for s in sel[:10]]
            pool_c += [{"filter": f} for f in FORCED if {"filter": f} not in pool_c]
            if args.quick:
                pool_c = pool_c[:6]
            specs = []
            for ci, c in enumerate(pool_c):
                specs += [{"tf": tf, "cand": c, "ci": ci, "window": "tune", "offset": o} for o in E.TUNE_OFFSETS]
                specs += [{"tf": tf, "cand": c, "ci": ci, "window": "oos", "offset": o} for o in E.OFFSETS]
                specs += [{"tf": tf, "cand": c, "ci": ci, "window": w, "commission": False} for w in ("tune", "oos")]
                specs += [{"tf": tf, "cand": c, "ci": ci, "window": "full"}]
                specs += [
                    {"tf": tf, "cand": c, "ci": ci, "window": f"wf{k}{p}"}
                    for k in range(1, 5)
                    for p in ("tune", "test")
                ]
            res["pool"] = [cand_label(c) for c in pool_c]
            res["engine"] = pmap(pool, specs)
            log(f"tf{tf} engine: {len(pool_c)} candidates, {len(specs)} runs")
            # clean walk-forward selection
            wf = []
            fspecs = []
            for k, (a, b, c_, d) in enumerate(E.FOLDS, start=1):
                ft = [r for r in rows_f if a.isoformat() <= r["time"] < b.isoformat()]
                frv = np.array([r["r"] for r in ft])
                fk, fd = trade_matrix(F, ft, names)
                fs = sorted([s for s in screen(frv, fk, fd, names) if eligible(s)], key=lambda s: -s["delta_sum_r"])[:5]
                wf.append({"fold": k, "tune": [a.date().isoformat(), b.date().isoformat()],
                           "test": [c_.date().isoformat(), d.date().isoformat()], "screen_top5": [s["cond"] for s in fs], "tune_trades": len(ft)})  # fmt: skip
                fspecs += [{"tf": tf, "cand": {"filter": s["cond"]}, "fold": k, "window": f"wf{k}tune"} for s in fs]
            fr = pmap(pool, fspecs)
            tspecs = []
            for w in wf:
                runs = [r for r in fr if r["fold"] == w["fold"]]
                best = max(runs, key=lambda r: r["net_pnl"])
                w["picked"] = best["cand"]["filter"]
                w["picked_tune"] = {k: best[k] for k in ("trades", "net_pnl", "win_rate", "max_dd_pct", "avg_r")}
                tspecs.append({"tf": tf, "cand": best["cand"], "fold": w["fold"], "window": f"wf{w['fold']}test"})
            for w, r in zip(wf, pmap(pool, tspecs), strict=True):
                w["picked_test"] = {
                    k: r[k] for k in ("trades", "trades_per_month", "net_pnl", "win_rate", "max_dd_pct", "avg_r")
                }
            res["wf_select"] = wf
            log(f"tf{tf} walk-forward selection done")
            # random-gate null for the best tune candidate (median over tune starts)
            med = {}
            for ci in range(len(pool_c)):
                v = [
                    r["net_pnl"]
                    for r in res["engine"]
                    if r["ci"] == ci and r["window"] == "tune" and r.get("commission", True)
                ]
                med[ci] = statistics.median(v)
            best_ci = max(med, key=lambda k: med[k])
            c = pool_c[best_ci]
            g = E.gate(c, F)
            t_idx = np.array([r["i"] for r in rows_o])
            side = np.array([r["side"] for r in rows_o])
            block = (
                float(1 - np.where(side > 0, g["buy"][t_idx], g["sell"][t_idx]).clip(0, 1).mean())
                if len(t_idx)
                else 0.0
            )
            nspecs = [
                {"tf": tf, "cand": {"random": (block, s)}, "window": "oos"} for s in range(40 if not args.quick else 4)
            ]
            res["random_null"] = {
                "best_tune_candidate": cand_label(c),
                "block_rate": round(block, 3),
                "runs": pmap(pool, nspecs),
            }
            log(f"tf{tf} random null done")
            out[f"tf{tf}"] = res
        # NAS100: refs and the top 5 gold 15m candidates by tune median, plus top 5 5m
        nas_specs = []
        for tf in TFS:
            res = out[f"tf{tf}"]  # type: ignore[assignment]
            for o in E.OFFSETS:
                nas_specs.append({"instr": "nas100", "tf": tf, "window": "oos", "offset": o, "ref": "default"})
            for w in ("tune", "full"):
                nas_specs.append({"instr": "nas100", "tf": tf, "window": w, "ref": "default"})
            meds: dict[int, float] = {}
            for r in res["engine"]:  # type: ignore[index]
                if r["window"] == "tune" and r.get("commission", True):
                    meds.setdefault(r["ci"], []).append(r["net_pnl"])  # type: ignore[attr-defined]
            top = sorted(meds, key=lambda k: -statistics.median(meds[k]))[:5]  # type: ignore[arg-type]
            cands = {r["ci"]: r["cand"] for r in res["engine"]}  # type: ignore[index]
            for ci in top:
                for o in E.OFFSETS:
                    nas_specs.append(
                        {"instr": "nas100", "tf": tf, "window": "oos", "offset": o, "cand": cands[ci], "ci": ci}
                    )
                for w in ("tune", "full"):
                    nas_specs.append({"instr": "nas100", "tf": tf, "window": w, "cand": cands[ci], "ci": ci})
        out["nas100"] = pmap(pool, nas_specs)
        log("nas100 done")
        # NAS100 trade-level check of the gold top singles (sign of the effect)
        nas = E.data("nas100")
        chk = {}
        for tf in TFS:
            pop = pmap(
                pool,
                [
                    {"instr": "nas100", "tf": tf, "window": w, "halt": False, "balance": 100000, "keep": True}
                    for w in ("tune", "oos")
                ],
            )
            Fn = nas[tf][3]
            top = [s["cond"] for s in out[f"tf{tf}"]["screen"]["singles_top"][:20]]  # type: ignore[index]
            chk[f"tf{tf}"] = {}
            for p, w in zip(pop, ("tune", "oos"), strict=True):
                rows = p.pop("trade_rows")
                rvn = np.array([r["r"] for r in rows])
                k, d = trade_matrix(Fn, rows, top)
                chk[f"tf{tf}"][w] = {"trades": len(rows), "rules": screen(rvn, k, d, top)}
        out["nas100_trade_check"] = chk
    out["elapsed_seconds"] = round(time.perf_counter() - t0, 1)
    (HERE / ("ema_grid_quick.json" if args.quick else "ema_grid.json")).write_text(
        json.dumps(out, indent=1, default=str)
    )
    log("done")


if __name__ == "__main__":
    main()
