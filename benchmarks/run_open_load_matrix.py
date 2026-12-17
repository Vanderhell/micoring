#!/usr/bin/env python3
"""Resumable six-rate open-loop run over the existing SPSC/reference binaries."""
import csv, gzip, hashlib, json, os, random, subprocess, statistics
from pathlib import Path
base=Path(__file__).resolve().parents[1]
status=json.loads((base/"benchmarks/results/closure/workloads.status.json").read_text())
impl=status["identity"]["implementations"]
cal=list(csv.DictReader((base/"benchmarks/results/closure/calibration-c256-p8.csv").open(newline="")))
throughputs=[float(r["operations_per_second"]) for r in cal if r["implementation"]=="conventional-acqrel" and r["workload"]=="concurrent_saturated"]
if len(throughputs)!=15: raise SystemExit(f"expected 15 same-host conventional throughput calibration runs, got {len(throughputs)}")
sustainable=statistics.median(throughputs)
rates={p:sustainable*p/100 for p in (25,50,75,90,100,110)}
root=base/"benchmarks/results/closure/open-load";root.mkdir(parents=True,exist_ok=True)
seed=1592598566;reps=15;samples=100000;rng=random.Random(seed)
for percent,rate in rates.items():
    path=root/f"open-{percent}.jsonl"; sp=path.with_suffix(".status.json")
    identity={"capacity":256,"payload_bytes":8,"batch_size":4,"rate":rate,"percent":percent,"repetitions":reps,"samples":samples,"seed":seed,"executables":impl}
    completed=set();out=[]
    if path.exists() and sp.exists():
        old=json.loads(sp.read_text())
        if old.get("identity")!=identity: raise SystemExit("resume identity mismatch")
        completed={(x["implementation"],int(x["rep"])) for x in old["completed"]}
        out=[json.loads(line) for line in path.read_text().splitlines() if line]
    rawroot=root/"raw";rawroot.mkdir(exist_ok=True)
    for rep in range(reps):
        order=impl[:];rng.shuffle(order)
        for ent in order:
            label,exe,backend=ent["label"],ent["path"],ent["backend"]
            if (label,rep) in completed:continue
            sample=(rawroot/f"open-{percent}-{label}-r{rep:02d}.csv").resolve();env=os.environ.copy();env["MRING_BENCH_RAW_SAMPLES"]=str(sample)
            env.setdefault("MRING_BENCH_PRODUCER_CPU","0");env.setdefault("MRING_BENCH_CONSUMER_CPU","2")
            cmd=[exe,backend,"paced","256","8","4",str(samples),str(rate)]
            try: proc=subprocess.run(cmd,capture_output=True,text=True,env=env,timeout=180,check=True)
            except Exception as e:
                sp.write_text(json.dumps({"identity":identity,"status":"failed","completed":[{"implementation":i,"rep":r} for i,r in sorted(completed)],"failure":{"implementation":label,"rep":rep,"error":str(e)}},indent=2));raise
            row=json.loads(proc.stdout.strip().splitlines()[-1]); gz=sample.with_suffix(".csv.gz")
            with open(sample,"rb") as src,gzip.open(gz,"wb",compresslevel=6) as dst:
                for block in iter(lambda:src.read(1<<20),b""):dst.write(block)
            sample.unlink()
            row.update({"implementation":label,"rep":rep,"config_id":"open-paced","variant_percent":percent,"offered_rate_items_s":rate,"offered_items":samples,"accepted_items":row["items"],"rejected_items":row["dropped"],"consumed_items":row["items"],"scheduled_to_consumption_latency_raw":str(gz)})
            if row["latency_samples"]!=row["items"] or row["items"]+row["dropped"]!=samples:raise RuntimeError(f"arrival accounting mismatch {percent} {label} {rep}")
            out.append(row);completed.add((label,rep));path.write_text("\n".join(json.dumps(x,separators=(",",":")) for x in out)+"\n")
            sp.write_text(json.dumps({"identity":identity,"status":"running","completed":[{"implementation":i,"rep":r} for i,r in sorted(completed)],"remaining":len(impl)*reps-len(completed)},indent=2))
    sp.write_text(json.dumps({"identity":identity,"status":"complete","completed":[{"implementation":i,"rep":r} for i,r in sorted(completed)],"remaining":0},indent=2))
print(json.dumps({"status":"complete","offered_rates":rates,"implementation_count":len(impl),"repetitions":reps,"samples_per_repetition":samples},indent=2))
