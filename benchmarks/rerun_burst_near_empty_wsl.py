#!/usr/bin/env python3
"""Correct the burst arrival timestamps and rerun matched WSL workload groups."""
import csv,gzip,hashlib,json,os,platform,random,subprocess,statistics
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
BASE=ROOT/'benchmarks/results/closure/boost-wsl'
OUT=BASE/'corrected-burst-near-empty';RAW=OUT/'raw';RAW.mkdir(parents=True,exist_ok=True)
manifest=json.loads((ROOT/'benchmarks/closure_manifest.json').read_text(encoding='utf-8'))
seed=int(manifest['execution_controls']['rotate_order_seed'])
samples=int(manifest['minimum_latency_samples_per_repetition'])
reps=int(manifest['primary_repetitions'])
profiles=['spsc_atomic','spsc_padded','spsc_shadow','spsc_padded_shadow']
build={p:ROOT/d/'benchmarks/micoring_bench_workloads' for p,d in {
 'spsc_atomic':'build-wsl-bench-matrix','spsc_padded':'build-wsl-bench-spsc-padded',
 'spsc_shadow':'build-wsl-bench-spsc-shadow','spsc_padded_shadow':'build-wsl-bench-spsc-padded-shadow'}.items()}
corrected=ROOT/'build-wsl-bench-matrix/benchmarks/micoring_bench_workloads_corrected';ref=build['spsc_atomic']
paths={**build,'corrected':corrected,'reference':ref}
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
for p in paths.values():
 if not Path(p).is_file():raise SystemExit(f'missing executable {p}')
cal=[json.loads(s) for s in (BASE/'calibration.jsonl').read_text().splitlines() if s]
sustainable=statistics.median(float(x['items_per_second']) for x in cal)
cfg=next(c for c in manifest['configurations'] if c['id']=='burst-medium')
impls=[]
for name in manifest['required_implementations']:
 if 'bursty' in manifest.get('inapplicable',{}).get(name,[]):continue
 if name=='single_context_single_thread_only':continue
 if name=='zero_copy_profiles':variants=profiles
 else:variants=[None]
 for profile in variants:
  if name=='corrected_compact_baseline':path,backend=corrected,'corrected'
  elif name=='zero_copy_profiles':path,backend=build[profile],'zero-copy'
  elif name in build:path,backend=build[name],'ring'
  elif name in ('conventional_acquire_release','mutex_reference','boost_lockfree_spsc'):
   path=ref;backend={'conventional_acquire_release':'conventional','mutex_reference':'mutex','boost_lockfree_spsc':'boost'}[name]
  else:continue
  if name=='boost_lockfree_spsc' and cfg['payload_bytes']>256:continue
  impls.append((name,profile,path,backend))
impls.append(('boost_payload_sized',None,ref,'boost_specialized'))
jobs=[]
for workload in ('bursty','near_empty'):
 for name,profile,path,backend in impls:
  for rep in range(reps):
   jobs.append({'config_id':cfg['id'],'workload':workload,'implementation':name,'profile':profile,'rep':rep,
    'capacity':cfg['capacity'],'payload_bytes':cfg['payload_bytes'],'batch_size':cfg['batch_size'],
    'exe':str(path),'backend':backend})
identity={'host':platform.platform(),'os_release':Path('/etc/os-release').read_text(),
 'compiler':subprocess.check_output(['g++','--version'],text=True).splitlines()[0],'boost_version':'1.90',
 'manifest_sha256':sha(ROOT/'benchmarks/closure_manifest.json'),'samples':samples,'repetitions':reps,'seed':seed,
 'affinity_requested':{'producer':0,'consumer':2},'sustainable_items_s':sustainable,
 'executables':{str(p):sha(p) for p in set(paths.values())},'burst_schedule':'8 items per 50us; latency origin is each burst absolute release time',
 'near_empty_schedule':'open-loop rate 2.5% of calibrated conventional saturated median'}
ip=OUT/'identity.json'
if ip.exists() and json.loads(ip.read_text())!=identity:raise SystemExit('corrected workload identity mismatch')
ip.write_text(json.dumps(identity,indent=2)+'\n')
plan=OUT/'plan.jsonl'
if not plan.exists():
 random.Random(seed+1).shuffle(jobs);plan.write_text('\n'.join(json.dumps(j,separators=(',',':')) for j in jobs)+'\n')
else:jobs=[json.loads(s) for s in plan.read_text().splitlines() if s]
recfile=OUT/'records.jsonl';failfile=OUT/'failures.jsonl';statusfile=OUT/'status.json'
records=[json.loads(s) for s in recfile.read_text().splitlines() if s] if recfile.exists() else []
done={(r['workload'],r['implementation'],r.get('profile'),int(r['rep'])) for r in records}
failures=[json.loads(s) for s in failfile.read_text().splitlines() if s] if failfile.exists() else []
resolved=[];
for n,j in enumerate(jobs,1):
 key=(j['workload'],j['implementation'],j['profile'],int(j['rep']))
 if key in done:continue
 raw=RAW/f"{j['workload']}-{j['implementation']}-{j['profile'] or 'na'}-r{j['rep']:02d}.csv"
 actual=j['workload'];rate=sustainable*.025 if actual=='near_empty' else sustainable*.5
 cmd=[j['exe'],j['backend'],actual,str(j['capacity']),str(j['payload_bytes']),str(j['batch_size']),str(samples),f'{rate:.9f}']
 env=os.environ.copy();env['MRING_BENCH_PRODUCER_CPU']='0';env['MRING_BENCH_CONSUMER_CPU']='2';env['MRING_BENCH_RAW_SAMPLES']=str(raw)
 try:
  p=subprocess.run(cmd,capture_output=True,text=True,timeout=180,check=True,env=env);r=json.loads(p.stdout.strip().splitlines()[-1])
  gz=raw.with_suffix('.csv.gz')
  with raw.open('rb') as src,gzip.open(gz,'wb',compresslevel=5) as dst:
   for block in iter(lambda:src.read(1<<20),b''):dst.write(block)
  raw.unlink()
  r.update({'config_id':j['config_id'],'workload':actual,'implementation':j['implementation'],'profile':j['profile'],
   'variant_percent':None,'rep':j['rep'],'payload_bytes':j['payload_bytes'],'batch_size':j['batch_size'],
   'offered_items':samples,'accepted_items':r['items'],'rejected_items':r.get('dropped',0),'consumed_items':r['items'],
   'producer_lateness_samples':r.get('producer_lateness_samples',0),
   'offered_rate_items_s':(rate if actual=='near_empty' else j['batch_size']*1000000.0/50.0),
   'raw_latency_file':str(gz),'executable_sha256':sha(j['exe']),'status':r['status'],
   'measurement_environment':platform.platform(),'measurement_identity':str(ip.relative_to(ROOT)),
   'burst_idle_us':50 if actual=='bursty' else None})
  if r['latency_samples']<samples:raise RuntimeError('latency samples below required 100000')
  if r['items']+r.get('dropped',0)!=samples:raise RuntimeError('offered/accepted/rejected accounting mismatch')
  if actual=='near_empty' and (r.get('occupancy_median',0)>16 or r.get('occupancy_p95',0)>64):
   raise RuntimeError(f'near-empty target not achieved: median={r.get("occupancy_median")}, p95={r.get("occupancy_p95")}')
  records.append(r);done.add(key)
  recfile.write_text('\n'.join(json.dumps(x,separators=(',',':')) for x in records)+'\n')
  for f in failures:
   e=f.get('entry',{});fk=(e.get('workload'),e.get('implementation'),e.get('profile'),int(e.get('rep',-1)))
   if fk==key:f['resolved_by_retry']=True;resolved.append(f)
  failures=[f for f in failures if f not in resolved]
 except Exception as e:
  failures.append({'entry':j,'error':str(e),'stderr':locals().get('p').stderr if 'p' in locals() else ''})
  failfile.write_text('\n'.join(json.dumps(x,separators=(',',':')) for x in failures)+'\n')
 if n%25==0 or n==len(jobs):
  (OUT/'resolved-failures.jsonl').write_text('\n'.join(json.dumps(x,separators=(',',':')) for x in resolved)+'\n' if resolved else '')
  status={'planned':len(jobs),'completed':len(done),'remaining':len(jobs)-len(done),'failures':len(failures),'last_plan_index':n}
  statusfile.write_text(json.dumps(status,indent=2)+'\n');print(json.dumps(status),flush=True)
status={'planned':len(jobs),'completed':len(done),'remaining':len(jobs)-len(done),'failures':len(failures),
 'status':'complete' if len(done)==len(jobs) and not failures else 'incomplete'}
statusfile.write_text(json.dumps(status,indent=2)+'\n');print(json.dumps(status,indent=2),flush=True)
if status['status']!='complete':raise SystemExit(2)
