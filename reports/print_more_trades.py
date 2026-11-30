import json, sys
d = json.load(open("/workspace/ashtar/extracted/reports/more_trades_grid.json"))
b = next(r for r in d["rows"] if r["id"] == "baseline")
print(f"{'variant':44} {'t/mo':>5} {'n':>4} {'W/L':>8} {'WR':>5} {'net':>8} {'net$7':>8} {'DD%':>5} {'DD$':>6} {'PF':>5} {'H1':>7} {'H2':>7} halt  worst")
for r in sorted(d["rows"], key=lambda r: -r["with_commission"]["net_pnl"]):
    f, c, h1, h2 = r["full"], r["with_commission"], r["first_half"], r["second_half"]
    flag = "*" if (not f["halted"] and f["max_drawdown_pct_of_peak"] <= 27 and c["net_pnl"] > b["with_commission"]["net_pnl"] and h2["net_pnl"] >= b["second_half"]["net_pnl"]) else " "
    print(f"{flag}{r['id']:43} {r['trades_per_month']:5} {f['trades']:4} {str(f['wins'])+'/'+str(f['losses']):>8} {f['win_rate']:5.3f} {f['net_pnl']:8} {c['net_pnl']:8} {f['max_drawdown_pct_of_peak']:5} {f['max_drawdown']:6} {f['profit_factor'] or 0:5} {h1['net_pnl']:7} {h2['net_pnl']:7} {'H '+f['halted_at'][:10] if f['halted'] else '-':10} {f['largest_single_loss']}")
