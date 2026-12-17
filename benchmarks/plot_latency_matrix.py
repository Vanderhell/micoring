#!/usr/bin/env python3
"""Plot the actually measured item latency subset."""
import csv
from pathlib import Path
import matplotlib.pyplot as plt
root=Path(__file__).resolve().parents[1]/"benchmarks/results/closure"
with (root/"summary.csv").open(newline="") as f: rows=list(csv.DictReader(f))
labels=sorted({r["implementation"] for r in rows})
fig,axes=plt.subplots(1,2,figsize=(13,5))
for ax,work,title in zip(axes,("pingpong","saturated"),("Ping-pong RTT","Saturated one-way item latency")):
    group={r["implementation"]:r for r in rows if r["workload"]==work}
    xs=[group[x] for x in labels]
    ax.bar(range(len(xs)),[float(x["item_median_ns"]) for x in xs],label="median")
    ax.scatter(range(len(xs)),[float(x["item_p99_ns"]) for x in xs],marker="_",s=180,label="p99")
    ax.set_xticks(range(len(xs)),labels,rotation=70,ha="right");ax.set_ylabel("nanoseconds/item");ax.set_title(title);ax.legend()
fig.suptitle("WSL Ubuntu 24.04 / GCC 15.2 Release, capacity 256, payload 32 B, 15 x 100k samples")
fig.tight_layout();fig.savefig(root/"latency-comparison.png",dpi=160)
