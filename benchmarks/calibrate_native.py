import csv, json, statistics, subprocess
from pathlib import Path
repo=Path(__file__).resolve().parents[1]
exe=repo/'benchmarks/results/closure/binaries/native-matrix/build-bench-win-spsc_atomic.exe'
rows=[]
for rep in range(15):
 p=subprocess.run([str(exe),'conventional','saturated','256','8','4','500000'],capture_output=True,text=True,timeout=180,check=True)
 r=json.loads(p.stdout.strip().splitlines()[-1]); r['rep']=rep; r['items_per_second']=r['items_per_second']; rows.append(r)
out=repo/'benchmarks/results/closure/native-calibration.csv'
with out.open('w',newline='') as f:
 w=csv.DictWriter(f,fieldnames=['rep','items_per_second','bytes_per_second','elapsed_ns','cpu_seconds','latency_samples','median_ns','p99_ns','occupancy_median','occupancy_p95','failed_push','failed_pop','control_bytes','payload_storage_bytes','status'],extrasaction='ignore');w.writeheader();w.writerows(rows)
print(json.dumps({'repetitions':len(rows),'median_sustainable_items_s':statistics.median(r['items_per_second'] for r in rows),'file':str(out)},indent=2))
