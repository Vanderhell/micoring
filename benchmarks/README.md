# Benchmarks

This standalone C++11 harness benchmarks the C library; benchmark-only dependencies remain outside
core. `baseline_mring.c` is byte-for-byte source from `a6f91ee`. It is retained for historical
single-thread behavior but is not a valid concurrent reference because plain and atomic accesses
are mixed. `corrected_baseline_mring.c` fixes only owner-side counter loads to relaxed atomic
loads, making it the correctness-equivalent compact reference for concurrency comparisons.

Each binary emits interleaved single-thread push/pop, saturated FIFO-checked producer/consumer,
and batch push/pop rows. Capacity, payload bytes, and batch size are runtime arguments so a single
binary can execute the representative matrix. `run_matrix.py` rotates independent process executions using a seed
and can pin producer and consumer threads with `MRING_BENCH_PRODUCER_CPU` and
`MRING_BENCH_CONSUMER_CPU`. It checkpoints each completed implementation/repetition pair in
`<output>.status.json`; `--resume` validates executable hashes and configuration identity before
skipping completed runs. The combined padded+shadow strategy is present as a production
profile; `micoring_bench_padded_shadow` remains an experimental equivalent built from padded
layout with shadow logic enabled, used for the earlier comparison.

`throughput_matrix_manifest.json` records an executed eight-configuration, 15-repetition subset
for capacities 16/256/1024/65536, payload sizes 1/8/32/64/256, and batches 1/4/8/16/64. Results,
checkpoints, summaries, metadata, and plots are retained under `results/throughput-matrix/`. This
measures only single-thread, saturated, and single-thread bulk throughput. It does not close the
required per-item latency, occupancy, paced, burst, near-empty/near-full, backpressure, or mixed
concurrent batch measurements; see `docs/PERFORMANCE.md`.

Representative reproduction on Windows/MSVC from repository root:

```powershell
cmake -S . -B build-bench -A x64 -DCMAKE_BUILD_TYPE=Release `
  -DMRING_BUILD_TESTS=OFF -DMRING_BUILD_BENCHMARKS=ON `
  -DMRING_CONCURRENCY_MODE=spsc-atomic
cmake --build build-bench --config Release
$env:MRING_BENCH_PRODUCER_CPU='0'; $env:MRING_BENCH_CONSUMER_CPU='2'
python benchmarks/run_matrix.py --iterations 1000000 --repetitions 15 --seed 1592598566 `
  --output benchmarks/results/run.csv `
  atomic=build-bench/benchmarks/Release/micoring_bench_current.exe `
  corrected=build-bench/benchmarks/Release/micoring_bench_corrected_baseline.exe `
  historical=build-bench/benchmarks/Release/micoring_bench_baseline.exe
python benchmarks/summarize.py --output benchmarks/results/run.summary.json benchmarks/results/run.csv
```

The full required benchmark matrix is not complete. Refer to `docs/BENCHMARK_METHODOLOGY.md` for
measured categories, absent categories, and interpretation limits. Raw files are retained without
filtering; particularly noisy NUMA results are not used to substantiate an optimization claim.
