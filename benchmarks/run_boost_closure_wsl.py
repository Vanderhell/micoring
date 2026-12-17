#!/usr/bin/env python3
"""Resume the Boost 1.90 closure and a matched WSL comparison campaign."""
import csv, gzip, hashlib, json, os, platform, random, statistics, subprocess, time
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
M=ROOT/'benchmarks/closure_manifest.json'
BASE=ROOT/'benchmarks/results/closure'
OUT=BASE/'boost-wsl'
RAW=OUT/'raw'; RAW.mkdir(parents=True,exist_ok=True)
manifest=json.loads(M.read_text(encoding='utf-8'))
seed=int(manifest['execution_controls']['rotate_order_seed'])
samples=int(manifest['minimum_latency_samples_per_repetition'])
reps=int(manifest['primary_repetitions'])

profile_build={
 'spsc_atomic':'build-wsl-bench-matrix',
 'spsc_padded':'build-wsl-bench-spsc-padded',
 'spsc_shadow':'build-wsl-bench-spsc-shadow',
 'spsc_padded_shadow':'build-wsl-bench-spsc-padded-shadow',
}
exe={p:ROOT/d/'benchmarks/micoring_bench_workloads' for p,d in profile_build.items()}
corrected=ROOT/'build-wsl-bench-matrix/benchmarks/micoring_bench_workloads_corrected'
single_context=ROOT/'build-wsl-bench-single-context/benchmarks/micoring_bench_workloads'
ref=exe['spsc_atomic']
for path in [*exe.values(),corrected,single_context]:
 if not path.is_file(): raise SystemExit(f'missing executable: {path}')

def sha(path):
 h=hashlib.sha256()
 with path.open('rb') as f:
  for block in iter(lambda:f.read(1<<20),b''): h.update(block)
 return h.hexdigest()

def run(executable,backend,workload,cap,payload,batch,n,rate=None,variant=None,raw_path=None):
 cmd=[str(executable),backend,workload,str(cap),str(payload),str(batch),str(n)]
 if rate is not None: cmd.append(f'{rate:.9f}')
 if variant is not None: cmd.append(str(variant))
 env=os.environ.copy(); env['MRING_BENCH_PRODUCER_CPU']='0';env['MRING_BENCH_CONSUMER_CPU']='2'
 if raw_path: env['MRING_BENCH_RAW_SAMPLES']=str(raw_path)
 p=subprocess.run(cmd,capture_output=True,text=True,timeout=180,env=env,check=True)
 row=json.loads(p.stdout.strip().splitlines()[-1])
 if row.get('status')!='verified' or float(row.get('min_ns',-1))<0:
  raise RuntimeError(f'invalid benchmark result: {p.stdout[-500:]} {p.stderr[-500:]}')
 if int(row.get('latency_samples',0))<1:
  raise RuntimeError('no per-item latency observations')
 return row

# Native WSL conventional reference calibration: 15 independent saturated
# measurements. Keep the calibration evidence distinct from manifest entries.
cal_file=OUT/'calibration.jsonl';cal=[]
if cal_file.exists(): cal=[json.loads(s) for s in cal_file.read_text().splitlines() if s]
if len(cal)!=15:
 cal=[]
 for rep in range(15):
  row=run(ref,'conventional','saturated',256,8,4,samples)
  row.update({'rep':rep,'executable_sha256':sha(ref),'host':platform.platform()})
  cal.append(row);cal_file.write_text('\n'.join(json.dumps(x,separators=(',',':')) for x in cal)+'\n')
sustainable=statistics.median(float(x['items_per_second']) for x in cal)
rates={int(p):sustainable*int(p)/100 for p in manifest['open_loop_offered_load_percent']}

required=manifest['required_implementations']
workloads=[]
for cfg in manifest['configurations']:
 for w in cfg['workloads']:
  if w.startswith('open_loop'):
   for pct in manifest['open_loop_offered_load_percent']:
    workloads.append((cfg,w,int(pct)))
  elif w.startswith('controlled_occupancy'):
   for pct in manifest['controlled_occupancy_percent']:
    workloads.append((cfg,w,int(pct)))
  else: workloads.append((cfg,w,None))

def implementations(cfg,w):
 rows=[]
 for name in required:
  if w in manifest.get('inapplicable',{}).get(name,[]): continue
  if name=='boost_lockfree_spsc' and int(cfg['payload_bytes'])>256: continue
  if name=='single_context_single_thread_only' and not w.startswith('controlled_occupancy'): continue
  profiles=list(profile_build) if name=='zero_copy_profiles' else [None]
  for profile in profiles:
   if name=='single_context_single_thread_only': path,backend=single_context,'single-context'
   elif name=='corrected_compact_baseline': path,backend=corrected,'corrected'
   elif name=='zero_copy_profiles': path,backend=exe[profile],'zero-copy'
   elif name in profile_build: path,backend=exe[name],'ring'
   elif name in ('conventional_acquire_release','mutex_reference','boost_lockfree_spsc'):
    path=ref;backend={'conventional_acquire_release':'conventional','mutex_reference':'mutex','boost_lockfree_spsc':'boost'}[name]
   else: continue
   rows.append((name,profile,path,backend))
 # Additional fairness control: Boost queue stores exactly the logical payload,
 # rather than the frozen 264-byte benchmark wrapper. It never replaces frozen rows.
 if int(cfg['payload_bytes']) in (1,8,32,64,256): rows.append(('boost_payload_sized',None,ref,'boost_specialized'))
 return rows

jobs=[]
for cfg,w,pct in workloads:
 for name,profile,path,backend in implementations(cfg,w):
  for rep in range(reps):
   jobs.append({'config_id':cfg['id'],'workload':w,'implementation':name,'profile':profile,
     'variant_percent':pct,'rep':rep,'capacity':int(cfg['capacity']),
     'payload_bytes':int(cfg['payload_bytes']),'batch_size':int(cfg['batch_size']),
     'exe':str(path),'backend':backend,'rate':rates[pct] if pct is not None and w.startswith('open_loop') else None})

os_release=''
try: os_release=Path('/etc/os-release').read_text().strip()
except OSError: pass
try: cpus=next(x.split(':',1)[1].strip() for x in Path('/proc/self/status').read_text().splitlines() if x.startswith('Cpus_allowed_list:'))
except (OSError,StopIteration): cpus='unknown'
identity={'manifest_sha256':sha(M),'host':platform.platform(),'os_release':os_release,
 'machine':platform.machine(),'processor':platform.processor(),'compiler':subprocess.check_output(['g++','--version'],text=True).splitlines()[0],
 'boost_version':'1.90','timer':'steady_clock','affinity_requested':{'producer':0,'consumer':2},
 'allowed_cpu_set':cpus,'samples':samples,'repetitions':reps,'seed':seed,'calibrated_sustainable_items_s':sustainable,
 'rates':{str(k):v for k,v in rates.items()},'executables':{str(p):sha(p) for p in {*exe.values(),corrected,single_context}},'order':'per repetition shuffled with seed'}
identity_path=OUT/'identity.json'
if identity_path.exists() and json.loads(identity_path.read_text())!=identity:
 saved_identity=json.loads(identity_path.read_text())
 differences={k:{'saved':saved_identity.get(k),'current':identity.get(k)} for k in set(saved_identity)|set(identity) if saved_identity.get(k)!=identity.get(k)}
 (OUT/'identity-diff.json').write_text(json.dumps(differences,indent=2)+'\n')
 raise SystemExit('execution identity differs from retained checkpoint; see identity-diff.json')
identity_path.write_text(json.dumps(identity,indent=2)+'\n')
plan_path=OUT/'execution-plan.jsonl'
if not plan_path.exists():
 random.Random(seed).shuffle(jobs)
 plan_path.write_text('\n'.join(json.dumps(x,separators=(',',':')) for x in jobs)+'\n')
else: jobs=[json.loads(x) for x in plan_path.read_text().splitlines() if x]

fixed_path=OUT/'boost-fixed-records.jsonl';matched_path=OUT/'matched-records.jsonl'
failure_path=OUT/'failures.jsonl';status_path=OUT/'status.json';resolved_path=OUT/'resolved-failures.jsonl'
records=[json.loads(s) for s in matched_path.read_text().splitlines() if s] if matched_path.exists() else []
completed={(r['config_id'],r['workload'],r.get('implementation'),r.get('profile'),r.get('variant_percent'),int(r['rep'])) for r in records}
failures=[json.loads(s) for s in failure_path.read_text().splitlines() if s] if failure_path.exists() else []
fixed=[]
for n,j in enumerate(jobs,1):
 key=(j['config_id'],j['workload'],j['implementation'],j['profile'],j['variant_percent'],int(j['rep']))
 if key in completed: continue
 suffix='none' if j['variant_percent'] is None else str(j['variant_percent'])
 raw=RAW/f"{j['config_id']}-{j['workload']}-{j['implementation']}-{j['profile'] or 'na'}-v{suffix}-r{j['rep']:02d}.csv"
 try:
  actual={'ping_pong_rtt':'pingpong','open_loop_paced_one_way_25_50_75_90_100_110_percent':'paced',
   'bursty':'bursty','near_empty':'near_empty','near_full':'near_full',
   'controlled_occupancy_10_25_50_75_90_percent':'controlled','zero_copy_e2e_small_large':'single','backpressure':'backpressure',
   'mixed_single_batch_1_4_8_16_64':'mixed'}[j['workload']]
  rate=j['rate']
  if rate is None and actual in ('bursty','near_empty','backpressure','mixed','near_full','pingpong','controlled'):
   rate=sustainable*.5 if actual=='bursty' else sustainable*.025 if actual=='near_empty' else sustainable
  variant=j['variant_percent'] if actual=='controlled' else None
  row=run(Path(j['exe']),j['backend'],actual,j['capacity'],j['payload_bytes'],j['batch_size'],samples,rate,variant,raw)
  gz=raw.with_suffix(raw.suffix+'.gz')
  with raw.open('rb') as src,gzip.open(gz,'wb',compresslevel=5) as dst:
   for block in iter(lambda:src.read(1<<20),b''): dst.write(block)
  raw.unlink()
  row.update({'config_id':j['config_id'],'workload':j['workload'],'implementation':j['implementation'],
   'profile':j['profile'],'variant_percent':j['variant_percent'],'occupancy_target_percent':j['variant_percent'],
   'rep':j['rep'],'payload_bytes':j['payload_bytes'],'batch_size':j['batch_size'],
   'offered_items':samples if actual in ('paced','near_empty','bursty') else row.get('items',0),
   'accepted_items':row.get('items',0),'rejected_items':row.get('dropped',0),
   'consumed_items':row.get('items',0),'producer_lateness_samples':row.get('producer_lateness_samples',0),
   'offered_rate_items_s':rate if actual in ('paced','near_empty') else ((j['batch_size']*1000000.0/50.0) if actual=='bursty' else None),'raw_latency_file':str(gz),
   'executable_sha256':sha(Path(j['exe'])),'status':row.get('status'),'host':platform.platform(),
   'measurement_identity':str(identity_path.relative_to(ROOT)),'backend':j['backend'],
   'measurement_environment':'WSL Ubuntu 26.04, GCC 15.2, Boost 1.90'})
  if actual in ('paced','near_empty','bursty'):
   if row['accepted_items']+row['rejected_items']!=samples or row['consumed_items']!=row['latency_samples'] or row['accepted_items']!=row['latency_samples'] or row['producer_lateness_samples']!=samples:
    raise RuntimeError('paced offered/accepted/rejected/consumed/lateness accounting mismatch')
  if actual=='controlled' and (row.get('occupancy_method')!='externally_controlled_exact' or row.get('occupancy_min')!=row.get('occupancy_max')):
   raise RuntimeError('controlled occupancy was not exact')
  if row['latency_samples']<1: raise RuntimeError('latency sample set empty')
  records.append(row);completed.add(key)
  matched_path.write_text('\n'.join(json.dumps(x,separators=(',',':')) for x in records)+'\n')
  if j['implementation']=='boost_lockfree_spsc':
   fixed.append(row)
   fixed_path.write_text('\n'.join(json.dumps(x,separators=(',',':')) for x in fixed)+'\n')
  recovered=[];remaining_failures=[]
  for failure in failures:
   e=failure.get('entry',{})
   fk=(e.get('config_id'),e.get('workload'),e.get('implementation'),e.get('profile'),e.get('variant_percent'),int(e.get('rep',-1)))
   if fk==key: failure['resolved_by_retry']=True;recovered.append(failure)
   else: remaining_failures.append(failure)
  if recovered:
   previous=[json.loads(s) for s in resolved_path.read_text().splitlines() if s] if resolved_path.exists() else []
   previous.extend(recovered);resolved_path.write_text('\n'.join(json.dumps(x,separators=(',',':')) for x in previous)+'\n')
   failures=remaining_failures
   failure_path.write_text('\n'.join(json.dumps(x,separators=(',',':')) for x in failures)+'\n')
 except Exception as exc:
  failures.append({'entry':j,'error':str(exc)})
  failure_path.write_text('\n'.join(json.dumps(x,separators=(',',':')) for x in failures)+'\n')
 if n%25==0 or n==len(jobs):
  status={'identity':identity,'planned':len(jobs),'completed':len(completed),'remaining':len(jobs)-len(completed),
   'failures':len(failures),'last_plan_index':n}
  status_path.write_text(json.dumps(status,indent=2)+'\n')
  print(json.dumps({'progress':n,'planned':len(jobs),'completed':len(completed),'failed':len(failures)}),flush=True)

status={'identity':identity,'planned':len(jobs),'completed':len(completed),'remaining':len(jobs)-len(completed),
 'failures':len(failures),'status':'complete' if not failures and len(completed)==len(jobs) else 'incomplete'}
status_path.write_text(json.dumps(status,indent=2)+'\n')
print(json.dumps(status,indent=2),flush=True)
if status['status']!='complete': raise SystemExit(2)
