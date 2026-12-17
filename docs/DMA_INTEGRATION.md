# External DMA integration

Micoring has no DMA control library. Integrate a peripheral around
`mring_zc_t` in application or platform-specific code:

1. Reserve a write span for receive or a read span for transmit.
2. Validate target addressability, length, alignment, descriptor lifetime, and
   any memory-region constraints.
3. Perform required cache maintenance and device barriers.
4. Start DMA and retain the lease until confirmed device completion.
5. On RX, commit only the fully transferred elements. On TX, release only the
   elements the device has finished reading.
6. Cancel only after hardware is confirmed quiescent. A timeout alone does not
   authorize reuse.

Do not round cache operations over unrelated live data. C atomics establish CPU
ordering only; the platform adapter supplies device visibility and completion
guarantees. See the [reservation contract](ZERO_COPY_ARCHITECTURE.md) and the
[isolated ESP32-S3 example](../examples/esp32s3-zc-dma/README.md).
