#!/usr/bin/env python3
"""Expand every base configuration/workload/implementation/repetition key."""
import json
from pathlib import Path
manifest=Path("benchmarks/closure_manifest.json")
m=json.loads(manifest.read_text())
done=set()
records=Path("benchmarks/results/closure/records.jsonl")
if records.exists():
    for line in records.read_text().splitlines():
        try:
            r=json.loads(line);done.add((r["config_id"],r["workload"],r["implementation"],int(r["rep"])))
        except (ValueError,KeyError):pass
queue=[]
for c in m["configurations"]:
    for w in c["workloads"]:
        for impl in m["required_implementations"]:
            if w in m.get("inapplicable",{}).get(impl,[]):continue
            for rep in range(m["primary_repetitions"]):
                key=(c["id"],w,impl,rep)
                if key not in done:queue.append({"config_id":c["id"],"workload":w,"implementation":impl,"rep":rep,"capacity":c["capacity"],"payload_bytes":c["payload_bytes"],"batch_size":c["batch_size"],"status":"missing"})
out=Path("benchmarks/results/closure/execution-queue.jsonl");out.parent.mkdir(parents=True,exist_ok=True)
out.write_text("\n".join(json.dumps(x,separators=(",",":")) for x in queue)+"\n")
print(json.dumps({"base_required_entries":sum(1 for c in m["configurations"] for w in c["workloads"] for i in m["required_implementations"] if w not in m.get("inapplicable",{}).get(i,[]))*m["primary_repetitions"],"completed_matching_records":0,"missing":len(queue),"queue":str(out)},indent=2))
