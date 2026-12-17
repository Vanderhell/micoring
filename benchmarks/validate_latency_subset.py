#!/usr/bin/env python3
"""Validate the bounded ping-pong/saturated comparison actually executed."""
import gzip, json
from pathlib import Path
repo=Path(__file__).resolve().parents[1]
records=repo/"benchmarks/results/closure/workloads.jsonl"
expected_impls={"spsc_atomic","spsc_padded","spsc_shadow","spsc_padded_shadow","corrected","conventional","mutex","boost","zc_atomic","zc_padded","zc_shadow","zc_padded_shadow"}
expected={(w,i,r) for w in ("pingpong","saturated") for i in expected_impls for r in range(15)}
rows={}
for line in records.read_text().splitlines():
    row=json.loads(line); rows[(row["workload"],row["implementation"],int(row["rep"]))]=row
missing=expected-rows.keys(); invalid=[]
for key in expected&rows.keys():
    row=rows[key]; path=Path(str(row["raw_latency_file"]).replace("\\","/"))
    if row.get("status")!="verified" or int(row.get("latency_samples",0))!=100000 or not path.exists():
        invalid.append((key,"status/sample/raw"));continue
    opener=gzip.open if path.suffix==".gz" else open
    with opener(path,"rt",newline="") as f:
        count=sum(1 for line in f if line.startswith("latency_ns,"))
    if count!=100000: invalid.append((key,f"raw sample count {count}"))
print(json.dumps({"subset":"pingpong+saturated, c256,p32,b8","required":len(expected),"valid":len(expected)-len(missing)-len(invalid),"missing":len(missing),"invalid":len(invalid),"result":"PASS" if not missing and not invalid else "INCOMPLETE","examples":invalid[:5]},indent=2))
raise SystemExit(0 if not missing and not invalid else 2)
