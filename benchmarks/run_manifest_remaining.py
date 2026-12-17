"""Resumable native Windows execution of every non-paced frozen-manifest entry."""
import csv,gzip,hashlib,json,os,random,subprocess,sys
from pathlib import Path
repo=Path(__file__).resolve().parents[1]; closure=repo/'benchmarks/results/closure'; out=closure/'native-matrix'; raw=out/'raw';raw.mkdir(parents=True,exist_ok=True)
manifest=json.loads((repo/'benchmarks/closure_manifest.json').read_text(encoding='utf-8'))
cal=list(csv.DictReader((closure/'native-calibration.csv').open(newline=''))); sustainable=sorted(float(r['items_per_second']) for r in cal)[len(cal)//2]
qroot=closure/'native-matrix-queue.jsonl'; statuspath=out/'status.json'; recordsfile=out/'records.jsonl'; failurefile=out/'failures.jsonl'
binroot=closure/'binaries/native-matrix'
mode_to_file={'spsc_atomic':'build-bench-win-spsc_atomic.exe','spsc_padded':'build-bench-win-spsc_padded.exe','spsc_shadow':'build-bench-win-spsc_shadow.exe','spsc_padded_shadow':'build-bench-win-spsc_padded_shadow.exe'}
entries=[]
for cfg in manifest['configurations']:
 for workload in cfg['workloads']:
  if workload.startswith('open_loop'): continue
  for impl in manifest['required_implementations']:
   if workload in manifest.get('inapplicable',{}).get(impl,[]): continue
   if impl=='boost_lockfree_spsc' and int(cfg['payload_bytes'])>256: continue
   profiles=['spsc_atomic','spsc_padded','spsc_shadow','spsc_padded_shadow'] if impl=='zero_copy_profiles' else [None]
   variants=manifest.get('controlled_occupancy_percent',[]) if workload.startswith('controlled_occupancy') else [None]
   for profile in profiles:
    for variant in variants:
     for rep in range(int(manifest['primary_repetitions'])):
      if impl=='single_context_single_thread_only': exe=binroot/'build-bench-win-single_context.exe';backend='ring'
      elif impl=='corrected_compact_baseline': exe=binroot/'corrected.exe';backend='corrected'
      elif impl=='zero_copy_profiles': exe=binroot/mode_to_file[profile];backend='zero-copy'
      elif impl in mode_to_file: exe=binroot/mode_to_file[impl];backend='ring'
      elif impl in ('conventional_acquire_release','mutex_reference'): exe=binroot/mode_to_file['spsc_atomic'];backend={'conventional_acquire_release':'conventional','mutex_reference':'mutex'}[impl]
      elif impl=='boost_lockfree_spsc': exe=None;backend='boost'
      else: raise SystemExit('unmapped implementation '+impl)
      entries.append({'config_id':cfg['id'],'workload':workload,'implementation':impl,'profile':profile,'variant':variant,'rep':rep,'capacity':cfg['capacity'],'payload_bytes':cfg['payload_bytes'],'batch_size':cfg['batch_size'],'exe':str(exe) if exe else None,'backend':backend})
ident=[]
for e in entries:
 if e['exe'] and e['exe'] not in ident: ident.append(e['exe'])
exe_identity={p:{'sha256':hashlib.sha256(Path(p).read_bytes()).hexdigest(),'size':Path(p).stat().st_size} for p in ident}
identity={'schema':1,'manifest_sha256':hashlib.sha256((repo/'benchmarks/closure_manifest.json').read_bytes()).hexdigest(),'host':'Windows native','compiler':'MinGW-w64 GCC/G++ 16.1.0','warmup_samples':0,'measurement_samples':int(manifest['minimum_latency_samples_per_repetition']),'repetitions':int(manifest['primary_repetitions']),'sustainable_reference_items_s':sustainable,'executables':exe_identity,'seed':manifest['execution_controls']['rotate_order_seed']}
oldstatus=json.loads(statuspath.read_text()) if statuspath.exists() else None
if oldstatus and oldstatus.get('identity')!=identity: raise SystemExit('matrix identity changed; refusing to overwrite checkpoint')
if not qroot.exists(): qroot.write_text('\n'.join(json.dumps(e,separators=(',',':')) for e in entries)+'\n')
completed=set()
if recordsfile.exists():
 for line in recordsfile.read_text().splitlines():
  if line:
   r=json.loads(line)
   if r.get('status')=='verified' and not r.get('invalidation_reason'): completed.add((r['config_id'],r['workload'],r['implementation'],r.get('profile'),r.get('variant_percent',r.get('occupancy_target_percent')),int(r['rep'])))
records=[json.loads(x) for x in recordsfile.read_text().splitlines() if x] if recordsfile.exists() else []
failures=[json.loads(x) for x in failurefile.read_text().splitlines() if x] if failurefile.exists() else []
rng=random.Random(int(identity['seed']));order=list(entries);rng.shuffle(order)
# Persist exact shuffled execution plan to make resumed order auditable.
(out/'execution-order.jsonl').write_text('\n'.join(json.dumps(e,separators=(',',':')) for e in order)+'\n')
if not oldstatus: statuspath.write_text(json.dumps({'identity':identity,'status':'running','completed':len(completed),'remaining':len(entries)-len(completed)},indent=2))
for n,e in enumerate(order):
 k=(e['config_id'],e['workload'],e['implementation'],e['profile'],e['variant'],int(e['rep']))
 if k in completed: continue
 if not e['exe']:
  failure={'entry':e,'kind':'dependency_unavailable','detail':'Boost headers/runtime adapter are unavailable in the native Windows environment; WSL execution returned Wsl/Service/CreateInstance/E_ACCESSDENIED.'};failures.append(failure);failurefile.write_text('\n'.join(json.dumps(v,separators=(',',':')) for v in failures)+'\n');continue
 cfg=e['config_id'];w=e['workload']; cap=e['capacity'];size=e['payload_bytes'];batch=e['batch_size'];samples=int(manifest['minimum_latency_samples_per_repetition'])
 cli={'ping_pong_rtt':('pingpong',sustainable),'bursty':('bursty',sustainable*.5),'near_empty':('near_empty',sustainable*.025),'near_full':('near_full',sustainable),'backpressure':('backpressure',sustainable),'mixed_single_batch_1_4_8_16_64':('mixed',sustainable),'controlled_occupancy_10_25_50_75_90_percent':('controlled',sustainable),'zero_copy_e2e_small_large':('single',sustainable)}
 actual,rate=cli[w];cmd=[e['exe'],e['backend'],actual,str(cap),str(size),str(batch),str(samples),str(rate)]
 if e['variant'] is not None: cmd.append(str(e['variant']))
 fn=f"{cfg}-{w}-{e['implementation']}-{e['profile'] or 'na'}-v{e['variant'] or 0}-r{e['rep']:02d}.csv";fpath=(raw/fn).resolve();env=os.environ.copy();env['MRING_BENCH_RAW_SAMPLES']=str(fpath)
 try:
  proc=subprocess.run(cmd,capture_output=True,text=True,timeout=180,check=True,env=env);r=json.loads(proc.stdout.strip().splitlines()[-1]);gz=fpath.with_suffix('.csv.gz')
  with fpath.open('rb') as src,gzip.open(gz,'wb',compresslevel=6) as dst:
   for block in iter(lambda:src.read(1<<20),b''): dst.write(block)
  fpath.unlink()
  r.update({'config_id':cfg,'workload':w,'implementation':e['implementation'],'profile':e['profile'],'variant_percent':e['variant'] if w.startswith('controlled_occupancy') else None,'occupancy_target_percent':e['variant'] if w.startswith('controlled_occupancy') else None,'rep':e['rep'],'payload_bytes':size,'batch_size':batch,'offered_items':samples if actual in ('bursty','near_empty') else r.get('items'),'accepted_items':r.get('items'),'rejected_items':r.get('dropped',0),'consumed_items':r.get('items'),'offered_rate_items_s':rate if actual in ('bursty','near_empty') else None,'raw_latency_file':str(gz),'executable_sha256':exe_identity[e['exe']]['sha256'],'status':r.get('status','invalid'),'host':'Windows native MinGW 16.1.0','measurement_identity':'native-matrix/status.json'})
  if int(r.get('latency_samples',0))<samples or float(r.get('min_ns',-1))<0 or r['status']!='verified': raise RuntimeError('result failed samples, clock, or integrity validation')
  if w.startswith('controlled_occupancy') and (r.get('occupancy_method')!='externally_controlled_exact' or r['occupancy_min']!=r['occupancy_max']): raise RuntimeError('controlled occupancy was not exact')
  records.append(r);recordsfile.write_text('\n'.join(json.dumps(v,separators=(',',':')) for v in records)+'\n');completed.add(k)
 except Exception as ex:
  failure={'entry':e,'kind':'execution_or_validation_failure','error':str(ex),'stderr':locals().get('proc').stderr if 'proc' in locals() else ''};failures.append(failure);failurefile.write_text('\n'.join(json.dumps(v,separators=(',',':')) for v in failures)+'\n')
 statuspath.write_text(json.dumps({'identity':identity,'status':'running','completed':len(completed),'remaining':len(entries)-len(completed),'failed':len(failures)},indent=2))
statuspath.write_text(json.dumps({'identity':identity,'status':'complete' if not failures else 'incomplete','completed':len(completed),'remaining':len(entries)-len(completed),'failed':len(failures),'queue':str(qroot),'records':str(recordsfile)},indent=2))
print(json.dumps({'manifest_queue_entries':len(entries),'completed':len(completed),'failed_or_blocked':len(failures),'remaining':len(entries)-len(completed),'results':str(recordsfile)},indent=2))
