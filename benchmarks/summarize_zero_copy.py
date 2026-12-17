#!/usr/bin/env python3
"""Summarize zero-copy raw CSV repetitions while retaining per-run data."""
import argparse
import csv
import json
import math
import statistics
from collections import defaultdict
from pathlib import Path

def percentile(values, p):
    ordered = sorted(values)
    pos = (len(ordered) - 1) * p
    lo, hi = math.floor(pos), math.ceil(pos)
    return ordered[lo] + (ordered[hi] - ordered[lo]) * (pos - lo)

parser = argparse.ArgumentParser()
parser.add_argument("--output", default="benchmarks/results/zero-copy-summary.json")
parser.add_argument("files", nargs="+")
args = parser.parse_args()
groups = defaultdict(list)
failures = defaultdict(list)
item_counts = {}
for path in args.files:
    default_profile = Path(path).stem.replace("zero-copy-", "")
    with open(path, newline="", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            profile = row.get("profile") or default_profile
            key = (profile, row["implementation"], row["workload"], int(row["payload_bytes"]),
                   int(row["batch"]), int(row["control_bytes"]))
            groups[key].append(float(row["ns_per_item"]))
            failures[key].append(int(row.get("failed_attempts", 0)))
            item_counts[key] = int(row["items"])
report = []
for (profile, impl, workload, payload, batch, control), values in sorted(groups.items()):
    med = statistics.median(values)
    q1, q3 = percentile(values, .25), percentile(values, .75)
    report.append({"profile": profile, "implementation": impl, "workload": workload,
        "payload_bytes": payload, "batch": batch, "control_bytes": control,
        "repetitions": len(values), "minimum_ns_per_item": min(values),
        "median_ns_per_item": med, "mean_ns_per_item": statistics.mean(values),
        "maximum_ns_per_item": max(values),
        "standard_deviation_ns_per_item": statistics.stdev(values) if len(values) > 1 else 0,
        "p95_run_ns_per_item": percentile(values, .95),
        "p99_run_ns_per_item": percentile(values, .99),
        "p999_run_ns_per_item": percentile(values, .999), "iqr_ns_per_item": q3 - q1,
        "runs_above_1_5x_median": sum(v > 1.5 * med for v in values),
        "mean_failed_attempts": statistics.mean(failures[(profile, impl, workload, payload, batch, control)]),
        "mean_failed_attempts_per_item": statistics.mean(failures[(profile, impl, workload, payload, batch, control)]) / item_counts[(profile, impl, workload, payload, batch, control)]})
with open(args.output, "w", encoding="utf-8", newline="\n") as f:
    json.dump(report, f, indent=2); f.write("\n")
print(f"wrote {len(report)} groups to {args.output}")
