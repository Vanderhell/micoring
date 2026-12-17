# ESP32-S3 zero-copy DMA example

This ESP-IDF example shows how an application can keep an `mring_zc_t` lease
active across a synchronous SPI DMA call. RX commits only after the driver
returns success; TX releases only after the transmitted payload has been
received and byte-checked through MOSI-to-MISO loopback.

The example assumes an ESP32-S3 board with GPIO11 connected to GPIO13, GPIO12
as SCLK, and GPIO10 as CS. It uses internal DMA-capable static buffers and the
ESP-IDF SPI master driver. It does not define a portable DMA API, is not
installed, and is not included in the library build. It must not be interpreted
as proof for other ESP-IDF peripherals, PSRAM, asynchronous cancellation, or
non-coherent memory. The portable ownership requirements are in
[`docs/DMA_INTEGRATION.md`](../../docs/DMA_INTEGRATION.md).

With ESP-IDF 5.5.1 configured in the shell:

```sh
idf.py -C examples/esp32s3-zc-dma set-target esp32s3
idf.py -C examples/esp32s3-zc-dma build
```

Flash and physical loopback execution are intentionally separate application
actions.
