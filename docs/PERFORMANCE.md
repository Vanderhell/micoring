# Performance and footprint

Micoring keeps the compact copy-ring as the default. Single-context and Atomic
use the compact control layout; Shadow adds cached indices; Padded and
Padded+Shadow isolate owner state on the configured cache-line boundary. These
trade control memory for workload-specific contention behavior. No profile is
universally fastest.

## Retained comparative benchmark evidence

The accepted historical SPSC benchmark set contains 3,495 records, including
15 repetitions for each required primary configuration. A separate matched
WSL campaign contains 3,720 records. Raw data and executable identities are
preserved in the verified local archive at
`C:\Users\vande\AppData\Local\Temp\micoring-preserve-20261217-221302`;
the archive manifest is
`C:\Users\vande\AppData\Local\Temp\micoring-preserve-20261217-221302.sha256.tsv`.
The records are archived evidence and are not part of this minimized checkout.
They must not be mixed across Windows and WSL when ranking absolute timings.

Earlier selected matched runs showed workload-dependent results: Boost led in
some low-occupancy latency cases, while compact micoring led in some near-full
and mixed-traffic throughput cases. The original fixed-size Boost item also
used more slot memory for small logical payloads than its payload-specialized
variant. Tail variance and differing observed occupancy limit causal
interpretation. See the archived methodology and raw records before making a
comparison. No new performance campaign is part of the minimalism cleanup.

## Control sizes

On the previously measured x64 MSVC ABI, the copy control sizes were 40 bytes
for Single-context and Atomic, 48 bytes for Shadow, and 192 bytes for Padded
and Padded+Shadow with a 64-byte line. The separate zero-copy controls were
128, 128, 136, 320, and 320 bytes respectively. These are ABI-specific
observations; measure the target toolchain rather than assuming these values
are portable. Payload storage remains caller-owned and is exactly
`capacity * element_size` after overflow validation.

The final cleanup footprint comparison uses identically configured linked C
consumers for the historical revision and current profiles. Results and linker
maps are recorded in the final verification report when that campaign runs.
The core has no allocation calls or mandatory runtime dependencies. The
zero-copy implementation is a separate static-library object, so a copy-only
consumer should not pull it into its executable; this is verified from the
link map rather than inferred from the CMake target list.

## Reproduction

Run the focused profile verification and footprint script from the repository
root as recorded in `docs/VERIFICATION.md`. Benchmark raw files in the local
archive remain reproducible using the archived executable and its recorded
environment; they are not rerun by this cleanup.
