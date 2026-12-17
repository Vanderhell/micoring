#!/usr/bin/env python3
"""Plot median and run-to-run spread for zero-copy raw CSV inputs (matplotlib required)."""
import argparse
import csv
from collections import defaultdict
import matplotlib.pyplot as plt

parser = argparse.ArgumentParser()
parser.add_argument("--output", default="benchmarks/results/zero-copy-comparison.png")
parser.add_argument("files", nargs="+")
args = parser.parse_args()
groups = defaultdict(list)
for path in args.files:
    with open(path, newline="", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            profile = row.get("profile", "")
            groups[(row["payload_bytes"], row["batch"], profile, row["implementation"])].append(float(row["ns_per_item"]))
keys = sorted({(k[0], k[1]) for k in groups}, key=lambda x: (int(x[0]), int(x[1])))
fig, ax = plt.subplots(figsize=(11, 6))
labels = sorted({(k[2], k[3]) for k in groups})
for label in labels:
    xs, ys, lo, hi = [], [], [], []
    for i, key in enumerate(keys):
        vals = sorted(groups.get((key[0], key[1], label[0], label[1]), []))
        if not vals: continue
        med = vals[len(vals)//2]
        xs.append(i); ys.append(med); lo.append(med - vals[0]); hi.append(vals[-1] - med)
    ax.errorbar(xs, ys, yerr=[lo, hi], marker="o", capsize=2, label=f"{label[0]} {label[1]}")
ax.set_xticks(range(len(keys)), [f"{p}B/b{b}" for p,b in keys], rotation=45, ha="right")
ax.set_ylabel("nanoseconds per transferred item (run min/max around median)")
ax.set_title("Copy and reservation zero-copy end-to-end single-thread workloads")
ax.grid(True, axis="y", alpha=.25); ax.legend(); fig.tight_layout(); fig.savefig(args.output, dpi=160)
