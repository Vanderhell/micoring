# SPSC C11 memory-model checks

## Tool and command

These scoped checks use GenMC v0.20.0, built from commit `fab5bba` with LLVM
19.1.7 under WSL Ubuntu 24.04. GenMC explores concurrent LLVM IR programs under
RC11 using C11 atomic operations. The driver is `run_genmc.sh`; set `GENMC` if
the executable is not at `/root/genmc-build/bin/genmc`.

```sh
wsl -d Ubuntu -- bash /mnt/c/Users/vande/Desktop/github/audited/micoring/micoring/verification/memory_model/run_genmc.sh
```

## Models

- `payload_publish.c` models ordinary payload writes before release publication
  of `head`, followed by consumer acquire and payload read.
- `bulk_publish.c` models two payload writes followed by one release publication
  of their prefix.
- `shadow_reuse.c` models a conservative cached remote index and acquire refresh
  before a full queue is treated as writable.
- `zc_partial_commit.c` models prefix-only publication for a partial write.
- `zc_cancel.c` verifies cancelled reserved bytes remain unpublished.
- `zc_partial_release.c` models consumer reads before release of reusable capacity.

The retained campaign accepted six positive cases and rejected seven negative
controls, including weakened atomic synchronization and deliberately incorrect
ownership transitions. Its previous logs remain in the verified preservation
archive because historical generated result files were moved out of this
checkout.

## Limits

These are minimal correspondence models, not verification of compiled
`src/mring.c` or `src/mring_zc.c`. They omit API validation, complete span
arithmetic, configured structure layout, production-width rollover, lease
identity, and all execution paths. They do not prove custom atomic backends,
MSVC Interlocked behavior, hardware cache visibility, or device synchronization.
