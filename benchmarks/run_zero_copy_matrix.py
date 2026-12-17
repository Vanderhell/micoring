#!/usr/bin/env python3
"""Run the reproducible local zero-copy payload/batch matrix across built profiles."""
import argparse
import csv
import json
import os
import platform
import random
import subprocess
from datetime import datetime, timezone
from pathlib import Path

parser = argparse.ArgumentParser()
parser.add_argument("--root", default=".")
parser.add_argument("--cpu", default="2", help="logical CPU index for single-thread runs")
parser.add_argument("--repetitions", type=int, default=15)
parser.add_argument("--output", default="benchmarks/results/zero-copy-msvc-matrix.csv")
parser.add_argument("--seed", type=int, default=0x5A17)
args = parser.parse_args()
root = Path(args.root).resolve()
profiles = ["single_context", "spsc_atomic", "spsc_padded", "spsc_shadow", "spsc_padded_shadow"]
payload_sizes = [1, 8, 32, 64, 256, 1024, 4096]
batch_sizes = [1, 4, 8, 16, 64]
matrix = [(p, b) for p in payload_sizes for b in batch_sizes]
random.Random(args.seed).shuffle(matrix)
output = root / args.output
output.parent.mkdir(parents=True, exist_ok=True)
columns = ["profile", "implementation", "workload", "rep", "items", "payload_bytes", "batch",
           "ns_per_item", "items_per_second", "bytes_per_second", "control_bytes", "failed_attempts"]
with output.open("w", newline="", encoding="utf-8") as out:
    writer = csv.DictWriter(out, fieldnames=columns); writer.writeheader()
    for profile in profiles:
        exe = root / f"build-zc-{profile}" / "benchmarks" / "Release" / "micoring_bench_zero_copy.exe"
        if not exe.is_file():
            raise SystemExit(f"missing benchmark executable: {exe}; build that profile with MRING_BUILD_BENCHMARKS=ON")
        for payload, batch in matrix:
            items = 100000 if (payload, batch) == (32, 8) else (20000 if payload <= 256 else 1000)
            env = dict(os.environ); env["MRING_BENCH_CPU"] = args.cpu
            env["MRING_BENCH_PRODUCER_CPU"] = "2"
            env["MRING_BENCH_CONSUMER_CPU"] = "4"
            command = [str(exe), str(items), str(payload), str(batch), str(args.repetitions)]
            if profile != "single_context" and (payload, batch) == (32, 8):
                command.append("--concurrent")
            result = subprocess.run(command, cwd=root, env=env, text=True, capture_output=True)
            if result.returncode:
                raise SystemExit(f"benchmark failed {profile} payload={payload} batch={batch}:\n{result.stderr}\n{result.stdout}")
            rows = csv.DictReader(result.stdout.splitlines())
            for row in rows:
                row["profile"] = profile
                writer.writerow(row)
            out.flush()
            print(f"completed {profile} payload={payload} batch={batch} items={items}")
metadata = {
    "created_utc": datetime.now(timezone.utc).isoformat(), "os": platform.platform(),
    "single_thread_cpu": int(args.cpu), "producer_cpu": 2, "consumer_cpu": 4,
    "execution_order_seed": args.seed,
    "profile_order": profiles, "payload_sizes": payload_sizes, "batch_sizes": batch_sizes,
    "repetitions": args.repetitions, "capacity": 1024,
    "items_per_configuration": "100000 for c1024-p32-b8; 20000 for payload<=256; 1000 otherwise",
    "workload": "single-thread end-to-end for all matrix rows; concurrent_e2e also runs for 32-byte payload/batch 8. Producer generates and consumer validates every byte.",
    "notes": "Implementation order rotates by repetition; configuration order uses recorded seed. Tail percentiles are run distributions, not per-item latency."
}
if os.name == "nt":
    ps = r"$c=Get-CimInstance Win32_Processor | Select-Object Name,NumberOfCores,NumberOfLogicalProcessors,MaxClockSpeed; $k=Get-CimInstance Win32_CacheMemory | Select-Object Level,InstalledSize,Associativity; $p=(powercfg /GETACTIVESCHEME | Out-String).Trim(); @{processors=$c;caches=$k;active_power_scheme=$p} | ConvertTo-Json -Depth 4 -Compress"
    try:
        probe = subprocess.run(["powershell", "-NoProfile", "-Command", ps], text=True,
                               capture_output=True, check=True)
        metadata["windows_topology_power_probe"] = json.loads(probe.stdout)
    except (OSError, subprocess.SubprocessError, json.JSONDecodeError) as exc:
        metadata["windows_topology_power_probe_error"] = str(exc)
with output.with_suffix(".metadata.json").open("w", encoding="utf-8") as f:
    json.dump(metadata, f, indent=2); f.write("\n")
print(f"raw CSV: {output}")
