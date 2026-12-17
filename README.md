# micoring

`micoring` is a small, fixed-capacity C99 ring buffer for caller-owned storage.
It performs no allocation and uses no internal mutex. The default profile is
single-context and compact. Optional SPSC profiles support one producer and one
consumer; a separate zero-copy API exposes bounded byte spans when the caller
needs direct ownership of ring storage.

## Features

- Copy-based push, pop, peek, and bounded two-span batch operations.
- Single-context, Atomic, Padded, Shadow, and Padded+Shadow SPSC profiles.
- Optional reservation-based zero-copy API in `mring_zc.h`.
- C99 core, C++-compatible headers, caller-owned control and payload storage.

## Quick start

```c
#include "mring.h"
#include <stdint.h>

static mring_t ring;
static uint32_t storage[16];

int main(void)
{
    uint32_t value = 42U, result = 0U;
    if (mring_init(&ring, storage, sizeof storage, 16U, sizeof storage[0]) != MRING_OK)
        return 1;
    if (mring_push(&ring, &value) != MRING_OK) return 2;
    if (mring_pop(&ring, &result) != MRING_OK) return 3;
    return result == value ? 0 : 4;
}
```

## Build

```sh
cmake -S . -B build -DMRING_BUILD_TESTS=ON \
  -DMRING_CONCURRENCY_MODE=single-context
cmake --build build
ctest --test-dir build --output-on-failure
```

Select an SPSC profile with `-DMRING_CONCURRENCY_MODE=spsc-atomic`,
`spsc-padded`, `spsc-shadow`, or `spsc-padded-shadow`. The producer and consumer
must be the only concurrent owners of an instance. Padded profiles require the
configured control-object alignment. Single-context remains the compact
default.

## Zero-copy and external DMA

The separate `mring_zc_t` API reserves one or two caller-owned spans. A writer
fills a reservation then commits the completed prefix; a reader processes a
reservation then releases the consumed prefix. Cancellation makes no progress.
Pointers expire as soon as the lease is completed or cancelled.

The library does not control DMA. An external adapter must verify that memory
is device-accessible and correctly aligned, perform platform cache maintenance
and device barriers, retain the lease while hardware may access it, wait for
confirmed completion or quiescence, then commit/release/cancel safely. CPU
atomics do not synchronize DMA. A small ESP32-S3 example is in
[`examples/esp32s3-zc-dma`](examples/esp32s3-zc-dma); it is not installed with
the library and is not part of the portable core.

## Documentation

- [API reference](docs/API_REFERENCE.md)
- [Concurrency](docs/CONCURRENCY.md)
- [Memory layout](docs/MEMORY_LAYOUT.md)
- [Zero-copy reservations and external DMA contract](docs/ZERO_COPY_ARCHITECTURE.md)
- [Minimal DMA integration contract](docs/DMA_INTEGRATION.md)
- [Performance summary](docs/PERFORMANCE.md)
- [Verification status](docs/VERIFICATION.md)
- [Porting guide](docs/PORTING_GUIDE.md)
- [Changelog](CHANGELOG.md)

Detailed historical benchmarks and out-of-scope experiments are preserved in
the verified local archive described in `docs/VERIFICATION.md`.
