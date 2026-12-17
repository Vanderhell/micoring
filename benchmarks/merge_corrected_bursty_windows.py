#!/usr/bin/env python3
"""Replace only Windows burst runs with the corrected burst-relative schedule."""
import json
from pathlib import Path
from validate_closure import raw_latency_count,row_key
base=Path('benchmarks/results/closure');campaign=base/'native-matrix/bursty-corrected'
status=json.loads((campaign/'status.json').read_text(encoding='utf-8'))
if status.get('status')!='complete' or status.get('failures')!=0:raise SystemExit(f'native corrected burst campaign incomplete: {status}')
new=[json.loads(s) for s in (campaign/'records.jsonl').read_text(encoding='utf-8').splitlines() if s]
if len(new)!=165:raise SystemExit(f'expected 165 corrected Windows burst records, got {len(new)}')
seen=set()
for r in new:
 k=row_key(r)
 if k in seen:raise SystemExit(f'duplicate corrected burst key {k}')
 seen.add(k)
 if r.get('status')!='verified' or r.get('latency_samples',0)<100000:raise SystemExit(f'invalid burst row {k}')
 if r.get('items',-1)+r.get('dropped',-1)!=100000:raise SystemExit(f'burst offered accounting mismatch {k}')
 if r.get('burst_size')!=8 or r.get('burst_interval_us')!=50:raise SystemExit(f'burst timeline mismatch {k}')
 n=raw_latency_count(r.get('raw_latency_file',''))
 if n!=int(r['latency_samples']):raise SystemExit(f'raw latency mismatch {k}: {n}')
ledger=base/'records.jsonl';rows={}
for line in ledger.read_text(encoding='utf-8').splitlines():
 if line:
  r=json.loads(line);rows[row_key(r)]=r
archive=[]
for k,r in list(rows.items()):
 if r.get('config_id')=='burst-medium' and r.get('workload')=='bursty' and r.get('implementation')!='boost_lockfree_spsc':
  archive.append({**r,'invalidation_reason':'burst latency used uniform per-item timestamps instead of the absolute burst release time'})
  del rows[k]
if len(archive)!=165:raise SystemExit(f'expected 165 old Windows burst rows, found {len(archive)}')
arch=campaign/'superseded-methodology-rows.jsonl'
arch.write_text('\n'.join(json.dumps(r,separators=(',',':')) for r in archive)+'\n',encoding='utf-8')
for r in new:rows[row_key(r)]=r
ledger.write_text('\n'.join(json.dumps(r,separators=(',',':')) for r in rows.values())+'\n',encoding='utf-8')
print(json.dumps({'old_windows_burst_rows_archived':len(archive),'corrected_windows_rows_merged':len(new),
 'canonical_ledger_rows':len(rows),'archive':str(arch),'ledger':str(ledger)},indent=2))
