# Verification

## Cleanup snapshot

Before moving or archiving any active files, the full working tree was copied
to `C:\Users\vande\AppData\Local\Temp\micoring-preserve-20261217-221302`.
Every relative path, byte length, and SHA-256 digest was checked against the
source. Verification reported 31,039 files and 4,090,532,497 bytes; the
manifest is `C:\Users\vande\AppData\Local\Temp\micoring-preserve-20261217-221302.sha256.tsv`.
The archive includes modified and untracked work and remains the recovery copy.

## Focused post-cleanup test campaign

Local MinGW-w64 GCC/G++ 16.1 Release builds and CTest passed for all five
profiles. The runs covered functional copy operations, zero-copy functional
operations, C add-subdirectory consumer, C++ consumer, installed-package
consumer, profile/configuration compile-failure checks, and SPSC/zero-copy
concurrency stress where supported. Padded additionally ran the
Padded+Shadow experimental stress target.

| Profile | CTest result |
| --- | ---: |
| Single-context | 10/10 passed |
| Atomic | 13/13 passed |
| Padded | 13/13 passed |
| Shadow | 12/12 passed |
| Padded+Shadow | 12/12 passed |
| **Total** | **60/60 passed** |

Reproduce from the repository root in PowerShell:

```powershell
$profiles = @('single-context','spsc-atomic','spsc-padded','spsc-shadow','spsc-padded-shadow')
foreach ($profile in $profiles) {
  $buildDir = "build-final-$profile"
  cmake -S . -B $buildDir -G 'MinGW Makefiles' `
    -DCMAKE_C_COMPILER=gcc -DCMAKE_CXX_COMPILER=g++ `
    "-DMRING_CONCURRENCY_MODE=$profile" `
    -DMRING_BUILD_TESTS=ON -DMRING_BUILD_BENCHMARKS=OFF `
    -DCMAKE_BUILD_TYPE=Release
  if ($LASTEXITCODE -ne 0) { throw "Configure failed: $profile" }
  cmake --build $buildDir --config Release
  if ($LASTEXITCODE -ne 0) { throw "Build failed: $profile" }
  ctest --test-dir $buildDir --build-config Release --output-on-failure
  if ($LASTEXITCODE -ne 0) { throw "Tests failed: $profile" }
}
```

One preliminary CMake attempt auto-selected Clang with its MSVC-style driver;
the available environment lacks `oldnames.lib` and `msvcrtd.lib`. It failed at
compiler detection and ran no tests. The successful matrix explicitly selected
the installed MinGW GCC/G++ toolchain.

## Linked footprint and isolation

`python benchmarks/footprint/measure.py` passed for the exact historical
`a6f91ee` revision and current five profiles, with and without a referenced
zero-copy call. The same GCC 16.1 C99 consumer and linker settings were used.
Results are in `benchmarks/footprint/footprint-results.csv`; per-build link
maps and executables are in ignored `build-footprint/`. Copy-only linked
images had no `mring_zc_*` symbols and no additional control/payload static
data. Current compact `mring_t` is 40 bytes; Padded is 192 bytes; Shadow is
48 bytes. Detailed absolute sizes and deltas are in
[`MEMORY_LAYOUT.md`](MEMORY_LAYOUT.md).

The core contains no dynamic-allocation calls. Under the measured `-Os` build,
`nm -u` reported no undefined symbols for either core object across all
profiles (`benchmarks/footprint/core-undefined-symbols.csv`). An unoptimized
library build may call standard C memory routines such as `memcpy` and
`memmove`; these are ordinary C runtime functions, not additional package
dependencies. The `printf` dependency in the footprint executables belongs to
the measurement consumer, not the library.

## Previously retained verification

Prior to minimization, the repository had accepted SPSC functional/stress,
sanitizer, bounded-model, and scoped weak-memory campaigns; zero-copy
functional and concurrent verification; 3,495 SPSC benchmark rows plus a
3,720-row matched WSL campaign; and ESP32-S3 zero-copy/SPI DMA reference
evidence. The full raw material remains in the verified preservation snapshot.
It was not rerun as part of this cleanup.

Out-of-scope concurrency and DMA ownership modules were archived outside the
active production repository. The ESP32-S3 SPI zero-copy example
remains under `examples/esp32s3-zc-dma`; it has not been rebuilt or physically
executed during this cleanup. Remote CI was not run.
