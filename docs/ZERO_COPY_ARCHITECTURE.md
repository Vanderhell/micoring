# Zero-copy reservations

`mring_zc.h` defines a separate, versioned `mring_zc_t`; it does not change
`mring_t`. The caller provides the control object, payload storage, and lease
objects. The API returns at most two ordered byte spans at the current FIFO
position. Contiguous-only requests return the available contiguous prefix and
never skip occupied storage.

## Ownership

One producer may own one write lease and one consumer may own one read lease.
The producer writes reserved bytes, then commits the completed prefix. A
consumer can see only committed bytes. The consumer reads a reserved prefix,
then releases the consumed count. Storage remains unavailable to the producer
until release. Cancelling a write publishes nothing; cancelling a read consumes
nothing.

Lease completion or cancellation invalidates the lease and every span pointer
immediately. A caller must not retain or use those pointers afterward. The
API is byte-oriented; typed access requires valid alignment, C effective type,
or C++ object lifetime established by the application. Initialization and
reset require external quiescence. Reset uses a new caller epoch; the finite
generation scheme cannot reject an arbitrarily old copied handle after
unlimited resets that reuse an epoch.

The selected library profile defines whether the ring is single-context or
SPSC. SPSC requires one producer and one consumer. Do not mix copy-based and
reservation control objects over the same backing storage.

## External DMA contract

The ring library provides CPU memory ownership only. An external DMA adapter
must:

1. Reserve the appropriate write or read span.
2. Verify that the exact address and transfer length meet the peripheral's
   addressability and alignment requirements.
3. Perform platform-specific cache maintenance and device barriers.
4. Start the operation and retain the lease while the device may access bytes.
5. Confirm completion or hardware quiescence; a software timeout is not proof
   that the device stopped.
6. Commit only confirmed RX elements or release only TX elements no longer
   used by hardware. Cancel only after the device cannot access the span.

C atomics do not synchronize a DMA engine. CPU pointers are not necessarily bus
addresses. Cache maintenance must not include independently owned bytes sharing
the same cache line. These checks and hardware lifecycle remain outside the
portable library. The isolated ESP32-S3 example demonstrates the contract; it
is not part of the installed target.
