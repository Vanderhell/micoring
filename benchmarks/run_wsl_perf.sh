#!/usr/bin/env bash
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
results="$root/benchmarks/results"
build="${BUILD_DIR:-/root/mring-bench-reference}"
mkdir -p "$results"
for name in micoring_bench_current micoring_bench_corrected_baseline micoring_bench_references; do
    perf stat -x, -e cycles,instructions,cache-misses,branches,branch-misses \
        -o "$results/perf-wsl-${name}.csv" -- taskset -c 0,1 \
        "$build/benchmarks/$name" 1000000 1 256 32 8 \
        >"$results/perf-wsl-${name}-workloads.csv"
done
