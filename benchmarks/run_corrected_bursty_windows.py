#!/usr/bin/env python3
"""Rerun the affected native Windows burst group after the timestamp fix."""
import csv,gzip,hashlib,json,os,platform,random,statistics,subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];BASE=ROOT/'benchmarks/results/closure/native-matrix'
OUT=BASE/'bursty-corrected';RAW=OUT/'raw';RAW.mkdir(parents=True,exist_ok=True)
samples=100000;reps=15;seed=1592598566
cfg={'config_id':'burst-medium','workload':'bursty','capacity':1024,'payload_bytes':32,'batch_size':8}
exe_dir=ROOT/'benchmarks/results/closure/binaries/native-matrix'
profiles={'spsc_atomic':'build-bench-win-spsc_atomic/benchmarks/micoring_bench_workloads.exe',
 'spsc_padded':'build-bench-win-spsc_padded/benchmarks/micoring_bench_workloads.exe',
 'spsc_shadow':'build-bench-win-spsc_shadow/benchmarks/micoring_bench_workloads.exe',
 'spsc_padded_shadow':'build-bench-win-spsc_padded_shadow/benchmarks/micoring_bench_workloads.exe'}
sources={k:ROOT/v for k,v in profiles.items()}
corrected=ROOT/'build-bench-win-spsc_atomic/benchmarks/micoring_bench_workloads_corrected.exe'
reference=sources['spsc_atomic']
for p in [*sources.values(),corrected]:
 if not p.is_file():raise SystemExit(f'missing native benchmark executable {p}')
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
with (ROOT/'benchmarks/results/closure/native-calibration.csv').open(newline='',encoding='utf-8-sig') as f:
 calibration=list(csv.DictReader(f))
sustainable=statistics.median(float(x['items_per_second']) for x in calibration)
impls=[]
impls.append(('corrected_compact_baseline',None,corrected,'corrected'))
for profile,path in sources.items():impls.append((profile,None,path,'ring'))
impls += [('conventional_acquire_release',None,reference,'conventional'),('mutex_reference',None,reference,'mutex')]
for profile,path in sources.items():impls.append(('zero_copy_profiles',profile,path,'zero-copy'))
jobs=[]
for name,profile,path,backend in impls:
 for rep in range(reps):jobs.append({**cfg,'implementation':name,'profile':profile,'rep':rep,'exe':str(path),'backend':backend})
random.Random(seed+1).shuffle(jobs)
identity={'host':platform.platform(),'compiler':'MinGW-w64 GCC/G++ 16.1.0','warmup_seconds':0,
 'samples':samples,'repetitions':reps,'seed':seed+1,'capacity':1024,'payload_bytes':32,'batch_size':8,
 'affinity_requested':{'producer':0,'consumer':2},'burst_size':8,'burst_interval_us':50,
 'offered_rate_items_s':160000,'executables':{str(p):sha(p) for p in {*sources.values(),corrected}},
 'workload_definition':'8-item absolute-timed bursts every 50us; latency origin is each burst release'}
ip=OUT/'identity.json'
if ip.exists() and json.loads(ip.read_text())!=identity:raise SystemExit('corrected native burst identity mismatch')
ip.write_text(json.dumps(identity,indent=2)+'\n')
plan=OUT/'execution-plan.jsonl'
if not plan.exists():plan.write_text('\n'.join(json.dumps(j,separators=(',',':')) for j in jobs)+'\n')
else:jobs=[json.loads(s) for s in plan.read_text().splitlines() if s]
recfile=OUT/'records.jsonl';failfile=OUT/'failures.jsonl';statusfile=OUT/'status.json'
resolvedfile=OUT/'resolved-failures.jsonl'
records=[json.loads(s) for s in recfile.read_text().splitlines() if s] if recfile.exists() else []
done={(r['implementation'],r.get('profile'),int(r['rep'])) for r in records}
failures=[json.loads(s) for s in failfile.read_text().splitlines() if s] if failfile.exists() else []
resolved=[];active=[]
for f in failures:
 e=f.get('entry',{});k=(e.get('implementation'),e.get('profile'),int(e.get('rep',-1)))
 if k in done:f['resolved_by_retry']=True;resolved.append(f)
 else:active.append(f)
failures=active
if resolved:
 prior=[json.loads(s) for s in resolvedfile.read_text().splitlines() if s] if resolvedfile.exists() else []
 prior.extend(resolved);resolvedfile.write_text('\n'.join(json.dumps(x,separators=(',',':')) for x in prior)+'\n')
 failfile.write_text('\n'.join(json.dumps(x,separators=(',',':')) for x in failures)+'\n')
for n,j in enumerate(jobs,1):
 key=(j['implementation'],j['profile'],int(j['rep']))
 if key in done:continue
 raw=RAW/f"{j['implementation']}-{j['profile'] or 'na'}-r{j['rep']:02d}.csv"
 env=os.environ.copy();env['MRING_BENCH_PRODUCER_CPU']='0';env['MRING_BENCH_CONSUMER_CPU']='2';env['MRING_BENCH_RAW_SAMPLES']=str(raw)
 rate=sustainable*.5
 cmd=[j['exe'],j['backend'],'bursty','1024','32','8',str(samples),f'{rate:.9f}']
 try:
  p=subprocess.run(cmd,capture_output=True,text=True,timeout=180,check=True,env=env);r=json.loads(p.stdout.strip().splitlines()[-1])
  gz=raw.with_suffix(raw.suffix+'.gz')
  with raw.open('rb') as src,gzip.open(gz,'wb',compresslevel=5) as dst:
   for block in iter(lambda:src.read(1<<20),b''):dst.write(block)
  raw.unlink()
  r.update({'config_id':'burst-medium','workload':'bursty','implementation':j['implementation'],'profile':j['profile'],
   'variant_percent':None,'rep':j['rep'],'capacity':1024,'payload_bytes':32,'batch_size':8,
   'offered_items':samples,'accepted_items':r['items'],'rejected_items':r.get('dropped',0),'consumed_items':r['items'],
   'producer_lateness_samples':r.get('producer_lateness_samples',0),'offered_rate_items_s':160000.0,
   'raw_latency_file':str(gz),'executable_sha256':sha(j['exe']),'status':r['status'],
   'host':'Windows native MinGW 16.1.0','measurement_identity':str(ip.relative_to(ROOT)),
   'burst_size':8,'burst_interval_us':50})
  if r['latency_samples']<samples:raise RuntimeError('latency samples below 100000')
  if r['items']+r.get('dropped',0)!=samples:raise RuntimeError('offered/accepted/rejected accounting mismatch')
  records.append(r);done.add(key);recfile.write_text('\n'.join(json.dumps(x,separators=(',',':')) for x in records)+'\n')
 except Exception as e:
  failures.append({'entry':j,'error':str(e),'stderr':locals().get('p').stderr if 'p' in locals() else ''})
  failfile.write_text('\n'.join(json.dumps(x,separators=(',',':')) for x in failures)+'\n')
 if n%25==0 or n==len(jobs):
  status={'planned':len(jobs),'completed':len(done),'remaining':len(jobs)-len(done),'failures':len(failures),'last_plan_index':n}
  statusfile.write_text(json.dumps(status,indent=2)+'\n');print(json.dumps(status),flush=True)
status={'planned':len(jobs),'completed':len(done),'remaining':len(jobs)-len(done),'failures':len(failures),
 'status':'complete' if len(done)==len(jobs) and not failures else 'incomplete'}
statusfile.write_text(json.dumps(status,indent=2)+'\n');print(json.dumps(status,indent=2),flush=True)
if status['status']!='complete':raise SystemExit(2)
