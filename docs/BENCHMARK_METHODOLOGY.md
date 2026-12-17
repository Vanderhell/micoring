# Retained benchmark methodology

## Accepted SPSC comparison

The preserved benchmark contract is `benchmarks/closure_manifest.json`: 3,495
required records, 15 repetitions per primary group, and individual latency
samples retained where applicable. The accepted archive had 3,495 valid rows,
zero missing, zero invalid, zero unexpected; its validator exited 0. A matched
WSL campaign had 3,720 valid rows. The raw datasets, executable identities,
logs, plots, and campaign status files are preserved in the verified external
snapshot at
`C:\Users\vande\AppData\Local\Temp\micoring-preserve-20261217-221302`.
They were moved out of the active repository during minimization. The paths in
the archived copy remain `benchmarks/results/...`.

Native Windows and WSL measurements are separate environments and must not be
pooled for absolute ranking. Workloads included saturated and batch traffic,
ping-pong RTT, open-loop paced arrivals, bursts, near-empty/near-full behavior,
controlled occupancy, backpressure, mixed operations, and zero-copy payload
comparisons. The results are historical acceptance evidence; this cleanup did
not rerun them.

## Interpretation limits

Paced latency starts at the scheduled arrival and ends at consumption. Rejected
arrivals remain in offered/accepted/rejected accounting and are not represented
as delivered latency samples. Ping-pong is a full round trip. Concurrent
occupancy outside controlled-depth runs was sampled approximately; it was not
an exact snapshot. Requested affinity does not prove isolated physical cores.
Frequency and power state were not controlled. Tail results showed
run-to-run variance. Fixed-size Boost slots and payload-specialized Boost slots
have different memory/cache behavior. The campaign supports workload-specific
observations, not a universal ranking.

## Reproduction

The footprint comparison added during minimization is reproducible with:

```powershell
python benchmarks/footprint/measure.py
```

It uses the exact `a6f91ee` Git revision and current sources, GCC 16.1,
`-std=c99 -Os -ffunction-sections -fdata-sections`, linker section garbage
collection, and per-application link maps. To rerun the accepted large SPSC
campaign, first restore `benchmarks/results/` from the external archive, then
use the archived scripts and environment notes. It is intentionally not
duplicated in this repository checkout.
