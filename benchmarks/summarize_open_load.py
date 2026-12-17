#!/usr/bin/env python3
"""Validate arrival accounting and summarize repeated offered-load results."""
import csv,gzip,json,statistics
from collections import defaultdict
from pathlib import Path
root=Path(__file__).resolve().parents[1]/"benchmarks/results/closure/open-load"
groups=defaultdict(list);issues=[]
for path in root.glob("open-*.jsonl"):
    for line in path.read_text().splitlines():
        r=json.loads(line); key=(int(r["variant_percent"]),r["implementation"])
        if r["status"]!="verified" or r["offered_items"]!=100000 or r["accepted_items"]+r["rejected_items"]!=r["offered_items"] or r["consumed_items"]!=r["accepted_items"] or r["latency_samples"]!=r["consumed_items"]:
            issues.append((key,r.get("rep"),"item accounting/status"))
        raw=Path(str(r["scheduled_to_consumption_latency_raw"]).replace("\\","/"))
        if not raw.exists():issues.append((key,r.get("rep"),"raw file missing"))
        elif raw.suffix==".gz":
            with gzip.open(raw,"rt") as stream:
                samples=sum(1 for line in stream if line.startswith("latency_ns,"))
            if samples!=r["latency_samples"]:issues.append((key,r.get("rep"),f"raw sample count {samples}"))
        groups[key].append(r)
fields=["offered_percent","implementation","valid_repetitions","latency_samples_per_rep_min","accepted_items_median","rejected_items_median","acceptance_fraction_median","throughput_items_s_median","latency_median_ns_median","latency_p95_ns_median","latency_p99_ns_median","latency_p999_ns_median","max_latency_ns_max","occupancy_median_median","occupancy_p95_median","occupancy_max_max","backpressure_fail_push_median","control_bytes","payload_storage_bytes"]
out=[]
for (pct,impl),rs in sorted(groups.items()):
    out.append({"offered_percent":pct,"implementation":impl,"valid_repetitions":len(rs),"latency_samples_per_rep_min":min(r["latency_samples"] for r in rs),"accepted_items_median":statistics.median(r["accepted_items"] for r in rs),"rejected_items_median":statistics.median(r["rejected_items"] for r in rs),"acceptance_fraction_median":statistics.median(r["accepted_items"]/r["offered_items"] for r in rs),"throughput_items_s_median":statistics.median(r["items_per_second"] for r in rs),"latency_median_ns_median":statistics.median(r["median_ns"] for r in rs),"latency_p95_ns_median":statistics.median(r["p95_ns"] for r in rs),"latency_p99_ns_median":statistics.median(r["p99_ns"] for r in rs),"latency_p999_ns_median":statistics.median(r["p999_ns"] for r in rs),"max_latency_ns_max":max(r["max_ns"] for r in rs),"occupancy_median_median":statistics.median(r["occupancy_median"] for r in rs),"occupancy_p95_median":statistics.median(r["occupancy_p95"] for r in rs),"occupancy_max_max":max(r["occupancy_max"] for r in rs),"backpressure_fail_push_median":statistics.median(r["failed_push"] for r in rs),"control_bytes":rs[0]["control_bytes"],"payload_storage_bytes":(257*264 if impl=="boost" else rs[0]["payload_storage_bytes"])})
target=root/"summary.csv"
with target.open("w",newline="") as f:w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(out)
print(json.dumps({"rows":sum(map(len,groups.values())),"groups":len(groups),"expected_groups":72,"issues":len(issues),"issues_examples":issues[:10],"summary":str(target),"result":"PASS" if len(groups)==72 and all(len(v)==15 for v in groups.values()) and not issues else "INCOMPLETE"},indent=2))
raise SystemExit(0 if len(groups)==72 and all(len(v)==15 for v in groups.values()) and not issues else 2)
