"""Reproduce 2026 TEIAS publication-based screening; no actual flow inference."""
from pathlib import Path
import csv, calendar, datetime
p=Path(__file__).parent
rows=list(csv.DictReader((p/'ntc_2026_TEIAS_intervals.csv').open()))
daily={}
for r in rows:
    b,m=r['border'],int(r['month'])
    for part in r['days'].split('/'):
        bounds=list(map(int,part.split('-')))
        for d in range(bounds[0],bounds[-1]+1):
            dt=datetime.date(2026,m,d)
            assert (b,dt) not in daily,(b,dt)
            daily[b,dt]=int(r['export_mw'])
dates=[datetime.date(2026,m,d) for m in range(1,10) for d in range(1,calendar.monthrange(2026,m)[1]+1)]
assert len(dates)==273 and all((b,d) in daily for b in ['GR','BG'] for d in dates)
with (p/'ntc_2026_daily_JanSep.csv').open('w',newline='') as f:
    w=csv.writer(f);w.writerow(['date','TR_to_GR_export_NTC_MW','TR_to_BG_export_NTC_MW','arithmetic_sum_MW'])
    w.writerows((d,daily['GR',d],daily['BG',d],daily['GR',d]+daily['BG',d]) for d in dates)
with (p/'ntc_2026_summary_JanSep.csv').open('w',newline='') as f:
    w=csv.writer(f); w.writerow(['border','days','min_MW','max_MW','mean_MW','sum_NTC_times_24h_TWh'])
    for b in ['GR','BG','SUM']:
        a=[daily[b,d] if b!='SUM' else daily['GR',d]+daily['BG',d] for d in dates]
        w.writerow([b,len(a),min(a),max(a),sum(a)/len(a),sum(a)*24/1e6])
        print(b,len(a),min(a),max(a),sum(a)/len(a),sum(a)*24/1e6)
