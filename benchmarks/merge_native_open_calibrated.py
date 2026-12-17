import json
from pathlib import Path
root=Path('benchmarks/results/closure'); ledger=root/'records.jsonl'; records={}
if ledger.exists():
 for line in ledger.read_text(encoding='utf-8').splitlines():
  if not line: continue
  r=json.loads(line)
  if r.get('measurement_identity') in ('native-open/identity.json','native-open-calibrated/identity.json'): continue
  k=(r.get('config_id'),r.get('workload'),r.get('implementation'),r.get('profile'),r.get('variant_percent',r.get('occupancy_target_percent')),int(r.get('rep',-1))); records[k]=r
new=0
for p in sorted((root/'native-open-calibrated').glob('open-*.jsonl')):
 for line in p.read_text(encoding='utf-8').splitlines():
  r=json.loads(line); label=r['implementation']; profile=None
  if label.startswith('zc_'):
   impl='zero_copy_profiles'; profile='spsc_'+label[3:]
  else:
   impl={'corrected':'corrected_compact_baseline','conventional':'conventional_acquire_release','mutex':'mutex_reference'}.get(label,label)
  r.update({'implementation':impl,'profile':profile,'workload':'open_loop_paced_one_way_25_50_75_90_100_110_percent','config_id':'open-paced','capacity':256,'payload_bytes':8,'batch_size':4,'raw_latency_file':r['raw_latency_file'],'status':r['status'],'host':'Windows native MinGW 16.1.0','measurement_identity':'native-open-calibrated/identity.json','offered_items':100000,'offered_rate_items_s':r['offered_rate_items_s'],'producer_lateness_samples':100000})
  k=(r['config_id'],r['workload'],impl,profile,r['variant_percent'],int(r['rep'])); records[k]=r; new+=1
ledger.write_text('\n'.join(json.dumps(r,separators=(',',':')) for r in records.values())+'\n',encoding='utf-8')
print(json.dumps({'merged_paced_rows':new,'ledger_rows':len(records),'ledger':str(ledger)},indent=2))
