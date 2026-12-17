import json,datetime,pathlib
root=pathlib.Path('benchmarks/results/closure'); p=root/'native-open-calibrated/open-50.jsonl'; rows=[json.loads(x) for x in p.read_text().splitlines() if x]
lo=datetime.datetime(2026,12,16,20,15,48).timestamp(); hi=datetime.datetime(2026,12,16,20,16,4).timestamp(); bad=[]; good=[]
for r in rows:
 t=pathlib.Path(r['raw_latency_file']).stat().st_mtime
 if lo<=t<=hi:
  r['status']='invalid';r['invalidation_reason']='overlapped by non-paced matrix process; rerun scheduled';bad.append(r)
 else: good.append(r)
with (root/'invalidated-overlap.jsonl').open('a') as f:
 for r in bad:f.write(json.dumps(r,separators=(',',':'))+'\n')
p.write_text('\n'.join(json.dumps(r,separators=(',',':')) for r in good)+'\n')
sp=root/'native-open-calibrated/open-50.status.json'; st=json.loads(sp.read_text()); keys={(r['implementation'],int(r['rep'])) for r in bad}; st['completed']=[r for r in st['completed'] if (r['implementation'],int(r['rep'])) not in keys];st['remaining']=len(st['identity']['executables'])*st['identity']['repetitions']-len(st['completed']);st['status']='running';sp.write_text(json.dumps(st,indent=2))
mp=root/'native-matrix/records.jsonl';mrows=[json.loads(x) for x in mp.read_text().splitlines() if x];
for r in mrows:r['status']='invalid';r['invalidation_reason']='overlapped with paced campaign; rerun required'
(root/'native-matrix/invalidated-overlap.jsonl').write_text('\n'.join(json.dumps(r,separators=(',',':')) for r in mrows)+'\n')
mp.write_text('\n'.join(json.dumps(r,separators=(',',':')) for r in mrows)+'\n')
stp=root/'native-matrix/status.json'; st=json.loads(stp.read_text());st['completed']=0;st['remaining']=2415;st['failed']=3;st['status']='running';stp.write_text(json.dumps(st,indent=2))
print(json.dumps({'invalidated_paced_repetitions':len(bad),'paced_rows_retained':len(good),'invalidated_nonpaced_repetitions':len(mrows),'resume_open_remaining':st['remaining']},indent=2))
