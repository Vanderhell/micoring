#!/usr/bin/env python3
"""Summarize retained item samples and per-repetition records without pooling hosts."""
import csv, gzip, json, statistics
from collections import defaultdict
from pathlib import Path
repo=Path(__file__).resolve().parents[1]
src=repo/"benchmarks/results/closure/workloads.jsonl"
groups=defaultdict(list)
for line in src.read_text().splitlines():
    row=json.loads(line); groups[(row["workload"],row["implementation"])].append(row)
out=repo/"benchmarks/results/closure/summary.csv"
fields=["workload","implementation","repetitions","items_per_rep","latency_samples","item_min_ns","item_median_ns","item_mean_ns","item_sd_ns","item_p95_ns","item_p99_ns","item_p999_ns","item_max_ns","run_median_ns_sd","run_median_of_medians_ns","throughput_median_items_s","control_bytes","payload_storage_bytes","occupancy_quality"]
rows=[]
for (work,impl),runs in sorted(groups.items()):
    lat=[]; occup=[]
    for r in runs:
        path=Path(str(r["raw_latency_file"]).replace("\\", "/"))
        opener=gzip.open if path.suffix==".gz" else open
        with opener(path,"rt",newline="") as f:
            for sample in csv.DictReader(f):
                if sample["sample_type"]=="latency_ns":lat.append(float(sample["value"]))
                elif sample["sample_type"]=="occupancy_approx":occup.append(float(sample["value"]))
    lat.sort(); qs=lambda p:lat[min(len(lat)-1,int(p*(len(lat)-1)))] if lat else ""
    medians=[float(r["median_ns"]) for r in runs]
    rows.append({"workload":work,"implementation":impl,"repetitions":len(runs),"items_per_rep":runs[0]["items"],"latency_samples":len(lat),"item_min_ns":qs(0),"item_median_ns":qs(.5),"item_mean_ns":statistics.fmean(lat) if lat else "","item_sd_ns":statistics.stdev(lat) if len(lat)>1 else "","item_p95_ns":qs(.95),"item_p99_ns":qs(.99),"item_p999_ns":qs(.999),"item_max_ns":qs(1),"run_median_ns_sd":statistics.stdev(medians) if len(medians)>1 else "","run_median_of_medians_ns":statistics.median(medians),"throughput_median_items_s":statistics.median(float(r["items_per_second"]) for r in runs),"control_bytes":runs[0]["control_bytes"],"payload_storage_bytes":runs[0]["payload_storage_bytes"],"occupancy_quality":"approximate lagging event counter; not used as exact occupancy" if occup else "not sampled"})
with out.open("w",newline="") as f:
    w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(rows)
print(f"wrote {len(rows)} workload/implementation summaries to {out}; raw samples pooled only within each same-host group")
