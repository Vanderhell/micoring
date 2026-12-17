#!/usr/bin/env python3
"""Capture host/build/timer/affinity metadata for the retained WSL subset."""
import json, platform, subprocess
from datetime import datetime, timezone
from pathlib import Path
repo=Path(__file__).resolve().parents[1]
def command(args):
    try: return subprocess.run(args,capture_output=True,text=True,timeout=10,check=True).stdout.strip()
    except Exception as e: return f"unavailable: {e}"
lscpu=command(["lscpu"])
gxx=command(["g++","--version"])
status=json.loads((repo/"benchmarks/results/closure/workloads.status.json").read_text())
data={"captured_utc":datetime.now(timezone.utc).isoformat(),"host":platform.node(),"os":platform.platform(),"wsl_cpu_topology":lscpu,"compiler":gxx,"cmake_build":"Release","flags":"-O3 -DNDEBUG -DMRING_HAVE_BOOST=1","timer":"std::chrono::steady_clock","thread_affinity":{"producer":"CPU 0","consumer":"CPU 2","thread_pin_calls":"Linux sched_setaffinity; return status was not separately serialized"},"workload_configuration":{"capacity":256,"payload_bytes":32,"batch_size_argument":8,"samples_per_repetition":100000,"repetitions":15,"workloads":["pingpong","saturated"],"implementations":len(status["identity"]["implementations"]),"seed":status["identity"]["seed"]},"binary_identities":status["identity"]["implementations"],"limitations":["WSL presents a virtualized one-socket topology; no direct physical-core/NUMA claim.","No frequency trace or hardware counters were captured.","Occupancy is a clamped, lagging benchmark-owned event estimate, not an exact snapshot.","Boost result binary stores payload inline in an allocated queue; earlier emitted payload-storage field counted only cap*payload and therefore understates Boost allocated queue storage."]}
(repo/"benchmarks/results/closure/metadata.json").write_text(json.dumps(data,indent=2)+"\n")
