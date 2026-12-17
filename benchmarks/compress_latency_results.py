#!/usr/bin/env python3
"""Losslessly gzip raw latency CSVs and rewrite result references."""
import gzip, json
from pathlib import Path
root=Path("benchmarks/results/closure")
for path in (root/"raw").glob("*.csv"):
    dest=path.with_suffix(path.suffix+".gz")
    if not dest.exists():
        with path.open("rb") as src, gzip.open(dest,"wb",compresslevel=6) as out:
            for block in iter(lambda:src.read(1<<20),b""): out.write(block)
    path.unlink()
records=root/"workloads.jsonl"
if records.exists():
    rows=[json.loads(line) for line in records.read_text().splitlines() if line]
    for row in rows:
        raw=Path(row["raw_latency_file"])
        if raw.suffix==".csv": row["raw_latency_file"]=str(raw.with_suffix(raw.suffix+".gz"))
    records.write_text("\n".join(json.dumps(row,separators=(",",":")) for row in rows)+"\n")
