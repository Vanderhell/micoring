#!/usr/bin/env python3
"""Derive corrected memory fields for retained latency records without rerunning timing."""
import csv, json
from pathlib import Path
root=Path(__file__).resolve().parents[1]/"benchmarks/results/closure"
path=root/"workloads.jsonl"
rows=[json.loads(line) for line in path.read_text().splitlines() if line]
for r in rows:
    factor=2 if r["workload"]=="pingpong" else 1
    r["control_bytes_per_queue_original"]=r["control_bytes"]
    r["payload_storage_bytes_per_queue_original"]=r["payload_storage_bytes"]
    r["control_bytes"]=int(r["control_bytes"])*factor
    if r["implementation"]=="boost":
        # Boost runtime ring allocates max_elements + 1 Items; Item is uint64_t + 256 bytes.
        r["payload_storage_bytes"]=(int(r["capacity"])+1)*264*factor
        r["memory_accounting_note"]="Boost 1.90 queue element allocation derived from inspected runtime_sized_ringbuffer headers (capacity + 1 Items); allocator bookkeeping excluded."
    else:
        r["payload_storage_bytes"]=int(r["payload_storage_bytes"])*factor
    r["total_control_plus_payload_bytes"]=int(r["control_bytes"])+int(r["payload_storage_bytes"])
path.write_text("\n".join(json.dumps(r,separators=(",",":")) for r in rows)+"\n")
summary=root/"summary.csv"
if summary.exists():
    sr=list(csv.DictReader(summary.open(newline="")))
    for r in sr:
        factor=2 if r["workload"]=="pingpong" else 1
        r["control_bytes"]=str(int(r["control_bytes"])*factor)
        if r["implementation"]=="boost": r["payload_storage_bytes"]=str(257*264*factor)
        else: r["payload_storage_bytes"]=str(int(r["payload_storage_bytes"])*factor)
        r["total_control_plus_payload_bytes"]=str(int(r["control_bytes"])+int(r["payload_storage_bytes"]))
    with summary.open("w",newline="") as f:
        w=csv.DictWriter(f,fieldnames=list(sr[0]));w.writeheader();w.writerows(sr)
print(f"corrected derived memory accounting for {len(rows)} retained timing records; no timing samples changed")
