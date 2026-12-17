import csv, gzip, hashlib, json, os, random, subprocess, statistics, time
from pathlib import Path
repo=Path(__file__).resolve().parents[1]
root=repo/'benchmarks/results/closure/native-open-calibrated'; raw=root/'raw'; raw.mkdir(parents=True,exist_ok=True)
mode_dirs={'spsc_atomic':'build-bench-win-spsc_atomic','spsc_padded':'build-bench-win-spsc_padded','spsc_shadow':'build-bench-win-spsc_shadow','spsc_padded_shadow':'build-bench-win-spsc_padded_shadow'}
entries=[]
for label, d in mode_dirs.items():
    p=repo/d/'benchmarks/micoring_bench_workloads.exe'; z='zero-copy'
    entries.extend([{'label':label,'impl':'ring','profile':label,'exe':p},{'label':'zc_'+label[5:],'impl':'zero-copy','profile':label,'exe':p}])
for label,impl in [('corrected','corrected'),('conventional','conventional'),('mutex','mutex')]:
    p=repo/'build-bench-win-spsc_atomic/benchmarks'/('micoring_bench_workloads_corrected.exe' if label=='corrected' else 'micoring_bench_workloads.exe')
    entries.append({'label':label,'impl':impl,'profile':None,'exe':p})
for x in entries:
    if not x['exe'].is_file(): raise SystemExit(f"missing executable {x['exe']}")
    x['sha256']=hashlib.sha256(x['exe'].read_bytes()).hexdigest()
cal=list(csv.DictReader((repo/'benchmarks/results/closure/native-calibration.csv').open(newline='')))
throughputs=[float(r['items_per_second']) for r in cal]
if len(throughputs)!=15: raise SystemExit('expected 15 native same-host calibration repetitions')
sustainable=statistics.median(throughputs); rates={p:sustainable*p/100 for p in (25,50,75,90,100,110)}
seed=1592598566; rng=random.Random(seed); reps=15; samples=100000
identity={'host':'Windows native MinGW 16.1','capacity':256,'payload_bytes':8,'batch_size':4,'rates':{str(k):v for k,v in rates.items()},'repetitions':reps,'samples':samples,'seed':seed,'executables':[{k:str(v) if isinstance(v,Path) else v for k,v in x.items()} for x in entries]}
(root/'identity.json').write_text(json.dumps(identity,indent=2))
for percent,rate in rates.items():
    jf=root/f'open-{percent}.jsonl'; sf=root/f'open-{percent}.status.json'; completed=set(); rows=[]
    if jf.exists() and sf.exists():
        st=json.loads(sf.read_text());
        if st.get('identity')!=identity: raise SystemExit('identity mismatch: preserve old and use new output directory')
        completed={(v['implementation'],int(v['rep'])) for v in st['completed']}; rows=[json.loads(line) for line in jf.read_text().splitlines() if line]
    for rep in range(reps):
        order=entries[:];rng.shuffle(order)
        for x in order:
            if (x['label'],rep) in completed: continue
            out=raw/f'open-{percent}-{x["label"]}-r{rep:02d}.csv'; gz=out.with_suffix('.csv.gz'); env=os.environ.copy(); env['MRING_BENCH_RAW_SAMPLES']=str(out)
            cmd=[str(x['exe']),x['impl'],'paced','256','8','4',str(samples),str(rate)]
            try:
                proc=subprocess.run(cmd,capture_output=True,text=True,env=env,timeout=180,check=True)
                row=json.loads(proc.stdout.strip().splitlines()[-1])
            except Exception as e:
                sf.write_text(json.dumps({'identity':identity,'status':'failed','completed':[{'implementation':i,'rep':r} for i,r in sorted(completed)],'failure':{'implementation':x['label'],'rep':rep,'error':str(e)}},indent=2)); raise
            with out.open('rb') as src, gzip.open(gz,'wb',compresslevel=6) as dst:
                for block in iter(lambda:src.read(1<<20),b''): dst.write(block)
            out.unlink()
            row.update({'implementation':x['label'],'profile':x['profile'],'rep':rep,'config_id':'open-paced','variant_percent':percent,'offered_rate_items_s':rate,'offered_items':samples,'accepted_items':row['items'],'rejected_items':row['dropped'],'consumed_items':row['items'],'producer_lateness_samples':row.get('producer_lateness_samples',0),'raw_latency_file':str(gz),'executable_sha256':x['sha256'],'status':'verified' if row['latency_samples']==row['items'] and row['items']+row['dropped']==samples and row['producer_lateness_samples']==samples and row['min_ns']>=0 else 'invalid'})
            if row['status']!='verified': raise RuntimeError(f"invalid paced result {percent} {x['label']} {rep}: {row}")
            rows.append(row);completed.add((x['label'],rep));jf.write_text('\n'.join(json.dumps(v,separators=(',',':')) for v in rows)+'\n')
            sf.write_text(json.dumps({'identity':identity,'status':'running','completed':[{'implementation':i,'rep':r} for i,r in sorted(completed)],'remaining':len(entries)*reps-len(completed)},indent=2))
    sf.write_text(json.dumps({'identity':identity,'status':'complete','completed':[{'implementation':i,'rep':r} for i,r in sorted(completed)],'remaining':0},indent=2))
print(json.dumps({'status':'complete','entries':len(entries)*len(rates)*reps,'implementations':len(entries),'repetitions':reps,'rates':{str(k):v for k,v in rates.items()},'root':str(root)},indent=2))
