import json
d=json.load(open('/workspace/ashtar/extracted/reports/ema_ct_grid.json'))
print(d['top3_by_profit_dd_le_25_not_halted']); print('robust',d['robust_both_halves_by_profit'])
f="{:24} {:>4} {:>4}/{:<4} {:>5} {:>9} {:>7} {:>6} {:>7} {:>5} {:>10} | sf {:>4} se {:>4} ml {:>3} dc {:>2} cl {:>2} | ct {:>3} {:>8} {:>5} | comm {:>8} | H1 {:>8} H2 {:>8} | in-run {:>8} {:>8}"
for r in sorted(d['rows'],key=lambda r:-r['net_pnl']):
    s=r['split'];c=r['with_commission'];i=r['in_run_split']
    print(f.format(r['variant'],r['trades'],r['wins'],r['losses'],r['win_rate'],r['net_pnl'],r['net_return_pct'],r['max_drawdown_pct_of_peak'],r['max_drawdown'],r['profit_factor'] or 0,(r['halted_at'] or '-')[:10],r['skipped_filter'],r['skipped_ema'],r['skipped_min_lot'],r['skipped_daily'],r['max_consecutive_losses'],r['counter_trend_trades'],r['counter_trend_net'],r['counter_trend_win_rate'] or 0,c['net_pnl'],s['first_half']['net_pnl'],s['second_half']['net_pnl'],i['first_half_net'],i['second_half_net']))
