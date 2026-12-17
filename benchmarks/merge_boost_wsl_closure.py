#!/usr/bin/env python3
"""Merge only verified fixed-wrapper Boost runs into the frozen manifest ledger."""
import json,sys
from pathlib import Path
from validate_closure import raw_latency_count, row_key

root=Path('benchmarks/results/closure')
campaign=root/'boost-wsl'
status=json.loads((campaign/'status.json').read_text(encoding='utf-8'))
if status.get('status')!='complete' or status.get('remaining')!=0 or status.get('failures')!=0:
 raise SystemExit(f"Boost WSL campaign incomplete: {status}")
manifest=json.loads(Path('benchmarks/closure_manifest.json').read_text(encoding='utf-8'))
fixed=[]; matched=[]
for line in (campaign/'matched-records.jsonl').read_text(encoding='utf-8').splitlines():
 if not line: continue
 r=json.loads(line);matched.append(r)
 if r.get('implementation')=='boost_lockfree_spsc': fixed.append(r)
expected=255
if len(fixed)!=expected: raise SystemExit(f'expected {expected} fixed Boost rows, got {len(fixed)}')
keys=set()
for r in fixed:
 k=row_key(r)
 if k in keys: raise SystemExit(f'duplicate Boost key: {k}')
 keys.add(k)
 if r.get('status')!='verified': raise SystemExit(f'unverified result: {k}')
 if int(r.get('latency_samples',0))<manifest['minimum_latency_samples_per_repetition'] and not r['workload'].startswith('open_loop'):
  raise SystemExit(f'insufficient latency samples: {k}')
 n=raw_latency_count(r.get('raw_latency_file',''))
 if n!=int(r.get('latency_samples',0)): raise SystemExit(f'raw sample mismatch: {k}: {n} != {r.get("latency_samples")}')

ledger=root/'records.jsonl'; records={}
if ledger.exists():
 for line in ledger.read_text(encoding='utf-8').splitlines():
  if line:
   r=json.loads(line);records[row_key(r)]=r
legacy=[]
for k,r in list(records.items()):
 if r.get('implementation')=='boost_lockfree_spsc' and str(r.get('workload','')).startswith('open_loop'):
  legacy.append(r)
archive=campaign/'legacy-invalid-boost-paced.jsonl'
if legacy:
 prior=[]
 if archive.exists(): prior=[json.loads(s) for s in archive.read_text(encoding='utf-8').splitlines() if s]
 seen={row_key(x) for x in prior}
 for r in legacy:
  if row_key(r) not in seen: prior.append(r);seen.add(row_key(r))
 archive.write_text('\n'.join(json.dumps(x,separators=(',',':')) for x in prior)+'\n',encoding='utf-8')
for r in fixed: records[row_key(r)]=r
ledger.write_text('\n'.join(json.dumps(r,separators=(',',':')) for r in records.values())+'\n',encoding='utf-8')

# Retain a separate full matched-host ledger for analysis; it includes micoring
# references and the payload-sized experimental Boost adapter.
summary={'boost_fixed_rows_merged':len(fixed),'matched_wsl_rows':len(matched),
 'old_paced_boost_rows_archived':len(legacy),'manifest_ledger_rows':len(records),
 'boost_wsl_host':status['identity']['host'],'boost_version':status['identity']['boost_version'],
 'matched_ledger':str(campaign/'matched-records.jsonl'),'canonical_ledger':str(ledger),
 'legacy_invalid_archive':str(archive)}
(campaign/'merge-status.json').write_text(json.dumps(summary,indent=2)+'\n',encoding='utf-8')
print(json.dumps(summary,indent=2))
