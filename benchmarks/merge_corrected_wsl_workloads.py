#!/usr/bin/env python3
"""Replace only WSL rows whose burst/near-empty schedule was defective."""
import json
from pathlib import Path
from validate_closure import raw_latency_count,row_key
base=Path('benchmarks/results/closure/boost-wsl')
corrected=base/'corrected-burst-near-empty'
status=json.loads((corrected/'status.json').read_text(encoding='utf-8'))
if status.get('status')!='complete' or status.get('failures')!=0:raise SystemExit(f'corrected WSL campaign incomplete: {status}')
new=[json.loads(s) for s in (corrected/'records.jsonl').read_text(encoding='utf-8').splitlines() if s]
if len(new)!=390:raise SystemExit(f'expected 390 corrected WSL rows, found {len(new)}')
seen=set()
for r in new:
 k=row_key(r)
 if k in seen:raise SystemExit(f'duplicate corrected row {k}')
 seen.add(k)
 if r.get('status')!='verified' or r.get('latency_samples',0)<100000:raise SystemExit(f'invalid corrected row {k}')
 if r.get('items',-1)+r.get('dropped',-1)!=100000:raise SystemExit(f'burst/near-empty accounting mismatch {k}')
 if r['workload']=='near_empty' and (r.get('occupancy_median',999)>16 or r.get('occupancy_p95',999)>64):raise SystemExit(f'near-empty depth not achieved {k}')
 if r['workload']=='bursty':
  if r.get('burst_idle_us')!=50:raise SystemExit(f'burst interval mismatch {k}')
  r['burst_size']=int(r['batch_size']);r['burst_interval_us']=50
 n=raw_latency_count(r.get('raw_latency_file',''))
 if n!=int(r['latency_samples']):raise SystemExit(f'raw sample count mismatch {k}: {n}')

ledger=base/'matched-records.jsonl';rows=[json.loads(s) for s in ledger.read_text(encoding='utf-8').splitlines() if s]
archive=[];newkeys={row_key(r) for r in new};kept=[]
for r in rows:
 if row_key(r) in newkeys:archive.append(r)
 else:kept.append(r)
if len(archive)!=390:raise SystemExit(f'expected 390 old rows to archive, found {len(archive)}')
archive_path=corrected/'superseded-methodology-rows.jsonl'
archive_path.write_text('\n'.join(json.dumps({**r,'invalidation_reason':('burst latency used uniform per-item timestamps instead of the absolute burst release time' if r['workload']=='bursty' else 'WSL near-empty run used 50% instead of 2.5% offered load')},separators=(',',':')) for r in archive)+'\n')
rows=kept+new
ledger.write_text('\n'.join(json.dumps(r,separators=(',',':')) for r in rows)+'\n')
fixed=[r for r in rows if r.get('implementation')=='boost_lockfree_spsc']
(base/'boost-fixed-records.jsonl').write_text('\n'.join(json.dumps(r,separators=(',',':')) for r in fixed)+'\n')
summary={'superseded_rows_archived':len(archive),'corrected_rows_merged':len(new),'matched_ledger_rows':len(rows),
 'fixed_boost_rows':len(fixed),'corrected_burst_rows':sum(r['workload']=='bursty' for r in new),
 'corrected_near_empty_rows':sum(r['workload']=='near_empty' for r in new),
 'archive':str(archive_path),'ledger':str(ledger)}
(corrected/'merge-status.json').write_text(json.dumps(summary,indent=2)+'\n')
print(json.dumps(summary,indent=2))
