#!/usr/bin/env python3
"""Optional boxplot visualization for raw benchmark CSV files (requires matplotlib)."""
import csv
import sys
from collections import defaultdict
import argparse

import matplotlib.pyplot as plt

parser = argparse.ArgumentParser()
parser.add_argument("--output", default="benchmark-boxplots.png")
parser.add_argument("files", nargs="+")
args = parser.parse_args()
groups = defaultdict(list)
for path in args.files:
    with open(path, newline="", encoding="utf-8-sig") as stream:
        for row in csv.DictReader(stream):
            groups[(row["workload"], row["implementation"])].append(float(row["ns_per_operation"]))

workloads = sorted({key[0] for key in groups})
fig, axes = plt.subplots(1, len(workloads), figsize=(5 * len(workloads), 5), squeeze=False)
for axis, workload in zip(axes[0], workloads):
    labels = sorted(key[1] for key in groups if key[0] == workload)
    axis.boxplot([groups[(workload, label)] for label in labels], labels=labels, showfliers=True)
    axis.set_title(workload)
    axis.set_ylabel("nanoseconds per operation/item")
    axis.tick_params(axis="x", rotation=35)
fig.tight_layout()
fig.savefig(args.output, dpi=160)
