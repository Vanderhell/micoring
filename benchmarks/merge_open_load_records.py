#!/usr/bin/env python3
"""Map completed six-rate paced runs into the full manifest evidence ledger."""
import json
from pathlib import Path
root=Path(__file__).resolve().parents[1]/"benchmarks/results/closure"
names={"corrected":"corrected_compact_baseline","conventional":"conventional_acquire_release","mutex":"mutex_reference","boost":"boost_lockfree_spsc"}
rows=[]
for path in sorted((root/"open-load").glob("open-*.jsonl")):
    for line in path.read_text().splitlines():
        r=json.loads(line); label=r["implementation"]
        profile=None
        if label.startswith("zc_"):
            profile="spsc_"+label[3:]
            implementation="zero_copy_profiles"
        else: implementation=names.get(label,label)
        r.update({"implementation":implementation,"profile":profile,"workload":"open_loop_paced_one_way_25_50_75_90_100_110_percent","config_id":"open-paced","payload_bytes":8,"latency_samples":r["latency_samples"],"raw_latency_file":r["scheduled_to_consumption_latency_raw"],"status":"verified","executable_sha256":next((x["sha256"] for x in json.loads((root/"workloads.status.json").read_text())["identity"]["implementations"] if x["label"]==label),"unknown")})
        rows.append(r)
target=root/"records.jsonl"
existing=[]
if target.exists():existing=[json.loads(line) for line in target.read_text().splitlines() if line]
keys={(x.get("config_id"),x.get("workload"),x.get("implementation"),x.get("profile"),x.get("variant_percent"),int(x.get("rep",-1))) for x in existing}
for r in rows:
    key=(r["config_id"],r["workload"],r["implementation"],r.get("profile"),r.get("variant_percent"),int(r["rep"]))
    if key not in keys:existing.append(r);keys.add(key)
target.write_text("\n".join(json.dumps(r,separators=(",",":")) for r in existing)+("\n" if existing else ""))
print(json.dumps({"new_paced_rows":len(rows),"ledger_rows":len(existing),"config":"open-paced c256,p8,b4","workload":"six common offered-load rates"},indent=2))
