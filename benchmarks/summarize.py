#!/usr/bin/env python3
"""Summarize per-repetition benchmark CSV data without hiding raw samples."""
import csv
import json
import math
import statistics
import sys
import argparse
from collections import defaultdict


def percentile(values, p):
    ordered = sorted(values)
    if len(ordered) == 1:
        return ordered[0]
    pos = (len(ordered) - 1) * p
    lo = int(math.floor(pos))
    hi = int(math.ceil(pos))
    return ordered[lo] + (ordered[hi] - ordered[lo]) * (pos - lo)


parser = argparse.ArgumentParser()
parser.add_argument("--output", "-o")
parser.add_argument("files", nargs="+")
args = parser.parse_args()

groups = defaultdict(list)
for path in args.files:
    with open(path, newline="", encoding="utf-8-sig") as stream:
        for row in csv.DictReader(stream):
            key = (row["implementation"], row["workload"])
            groups[key].append(float(row["ns_per_operation"]))

report = []
for (implementation, workload), values in sorted(groups.items()):
    q1, q3 = percentile(values, 0.25), percentile(values, 0.75)
    med = statistics.median(values)
    report.append({
        "implementation": implementation, "workload": workload, "repetitions": len(values),
        "minimum": min(values), "median": med, "mean": statistics.mean(values),
        "maximum": max(values), "standard_deviation": statistics.stdev(values) if len(values) > 1 else 0.0,
        "p95": percentile(values, 0.95), "p99": percentile(values, 0.99),
        "p999": percentile(values, 0.999), "iqr": q3 - q1,
        "samples_above_1_5x_median": sum(v > 1.5 * med for v in values),
    })
encoded = json.dumps(report, indent=2) + "\n"
if args.output:
    with open(args.output, "w", encoding="utf-8", newline="\n") as stream:
        stream.write(encoded)
else:
    sys.stdout.write(encoded)
