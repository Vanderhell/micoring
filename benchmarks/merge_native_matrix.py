import json
from pathlib import Path
root=Path('benchmarks/results/closure'); ledger=root/'records.jsonl'; records={}
if ledger.exists():
 for line in ledger.read_text(encoding='utf-8').splitlines():
  if not line: continue
  r=json.loads(line)
  if r.get('measurement_identity') in ('native-matrix/status.json','native-matrix/status.json'): continue
  k=(r.get('config_id'),r.get('workload'),r.get('implementation'),r.get('profile'),r.get('variant_percent',r.get('occupancy_target_percent')),int(r.get('rep',-1))); records[k]=r
new=0; invalid=[]
for line in (root/'native-matrix/records.jsonl').read_text(encoding='utf-8').splitlines():
 if not line: continue
 r=json.loads(line)
 if r.get('status')!='verified' or r.get('invalidation_reason'):
  invalid.append(r); continue
 k=(r.get('config_id'),r.get('workload'),r.get('implementation'),r.get('profile'),r.get('variant_percent',r.get('occupancy_target_percent')),int(r.get('rep',-1)))
 records[k]=r;new+=1
ledger.write_text('\n'.join(json.dumps(r,separators=(',',':')) for r in records.values())+'\n',encoding='utf-8')
(root/'native-matrix/invalid-results.jsonl').write_text('\n'.join(json.dumps(r,separators=(',',':')) for r in invalid)+'\n' if invalid else '',encoding='utf-8')
# Preserve all attempt diagnostics, but expose a de-duplicated current blocker list.
failures=[];seen=set()
for line in (root/'native-matrix/failures.jsonl').read_text(encoding='utf-8').splitlines():
 if not line:continue
 f=json.loads(line); e=f.get('entry',{}); key=(e.get('config_id'),e.get('workload'),e.get('implementation'),e.get('profile'),e.get('variant'),e.get('rep'))
 if key not in seen:seen.add(key);failures.append(f)
(root/'native-matrix/failures-unique.jsonl').write_text('\n'.join(json.dumps(f,separators=(',',':')) for f in failures)+'\n',encoding='utf-8')
print(json.dumps({'merged_verified_nonpaced_rows':new,'nonaccepted_rows_archived':len(invalid),'ledger_rows':len(records),'unique_unavailable_entries':len(failures),'ledger':str(ledger)},indent=2))
