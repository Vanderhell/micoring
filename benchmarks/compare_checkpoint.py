import csv,hashlib,json,random,statistics
from pathlib import Path
repo=Path('.').resolve(); root=repo/'benchmarks/results/closure/native-open-calibrated';status=json.loads((root/'open-50.status.json').read_text()); old=status['identity']
mode_dirs={'spsc_atomic':'build-bench-win-spsc_atomic','spsc_padded':'build-bench-win-spsc_padded','spsc_shadow':'build-bench-win-spsc_shadow','spsc_padded_shadow':'build-bench-win-spsc_padded_shadow'}
entries=[]
for label,d in mode_dirs.items():
 p=repo/d/'benchmarks/micoring_bench_workloads.exe';entries.extend([{'label':label,'impl':'ring','profile':label,'exe':p},{'label':'zc_'+label[5:],'impl':'zero-copy','profile':label,'exe':p}])
for label,impl in [('corrected','corrected'),('conventional','conventional'),('mutex','mutex')]:
 p=repo/'build-bench-win-spsc_atomic/benchmarks'/('micoring_bench_workloads_corrected.exe' if label=='corrected' else 'micoring_bench_workloads.exe');entries.append({'label':label,'impl':impl,'profile':None,'exe':p})
for x in entries:x['sha256']=hashlib.sha256(x['exe'].read_bytes()).hexdigest()
cal=list(csv.DictReader((repo/'benchmarks/results/closure/native-calibration.csv').open(newline=''))); sustainable=statistics.median(float(x['items_per_second']) for x in cal);rate=sustainable*.5
new={'capacity':256,'payload_bytes':8,'batch_size':4,'rate':rate,'percent':50,'repetitions':15,'samples':100000,'seed':1592598566,'executables':entries}
print('same keys',old.keys()==new.keys())
for k in new:
 if old.get(k)!=new[k]:print(k,'OLD',old.get(k),'NEW',new[k])
