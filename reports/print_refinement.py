import json, sys
PREFIX = sys.argv[3] if len(sys.argv) > 3 else "refinement"
stage = sys.argv[1] if len(sys.argv) > 1 else "stage1"
conv = sys.argv[2] if len(sys.argv) > 2 else "stop_out"
d = json.load(open(f"/workspace/ashtar/extracted/reports/{PREFIX}_grid_{stage}.json"))
rows = [r for r in d["rows"] if r["convention"] == conv]
print(f"convention={conv}")
print(f"{'variant':46} {'t/mo':>5} {'n':>4} {'WR':>5} {'net':>7} {'net$7':>7} {'DD%':>5} {'PF':>5} {'worst':>7} {'H1':>7} {'H2':>7} {'beat':>4} {'med7':>7} {'min7':>7} {'ddmax':>5} halt ok")
for r in sorted(rows, key=lambda r: -r["median_net_7"]):
    f = r["full"]
    print(f"{r['variant'][:46]:46} {r['trades_per_month']:5} {f['trades']:4} {f['win_rate'] or 0:5.3f} {f['net_pnl']:7} {r['full_7']['net_pnl']:7} {f['max_drawdown_pct_of_peak']:5} {f['profit_factor'] or 0:5} {f['largest_single_loss']:7} {r['h1']['net_pnl']:7} {r['h2']['net_pnl']:7} {r['starts_beating_default_net7']:4} {r['median_net_7']:7} {r['min_net_7']:7} {r['max_dd_any_start']:5} {'H' if r['halted_any_start'] else '-':4} {'YES' if r['adoptable'] else ''}")
