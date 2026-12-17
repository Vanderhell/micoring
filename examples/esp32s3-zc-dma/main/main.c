#include "mring.h"
#include "mring_zc.h"

#include <stdio.h>
#include <string.h>

#include "driver/gpio.h"
#include "driver/spi_master.h"
#include "esp_attr.h"
#include "esp_memory_utils.h"
#include "esp_system.h"

#define RING_CAPACITY 2U
#define ELEMENT_BYTES 4096U
#define TRANSFERS 32U
#define GPIO_MOSI 11
#define GPIO_MISO 13
#define GPIO_SCLK 12
#define GPIO_CS 10

static mring_zc_t receive_ring;
static mring_zc_t transmit_ring;
static DMA_ATTR uint8_t receive_storage[RING_CAPACITY * ELEMENT_BYTES]
    __attribute__((aligned(64)));
static DMA_ATTR uint8_t transmit_storage[RING_CAPACITY * ELEMENT_BYTES]
    __attribute__((aligned(64)));
static DMA_ATTR uint8_t dummy_tx[ELEMENT_BYTES] __attribute__((aligned(4)));
static DMA_ATTR uint8_t dummy_rx[ELEMENT_BYTES] __attribute__((aligned(4)));
static spi_device_handle_t spi_device;

static uint8_t byte_pattern(uint32_t sequence, size_t offset)
{
    uint32_t value = sequence * UINT32_C(2654435761) + (uint32_t)offset * 31U;
    value ^= value >> 13;
    value *= UINT32_C(2246822519);
    value ^= value >> 16;
    return (uint8_t)value;
}

static int run_receive(void)
{
    uint32_t sequence;
    for (sequence = 0U; sequence < TRANSFERS; ++sequence) {
        mring_zc_lease_t lease;
        spi_transaction_t transaction;
        size_t i;
        if (mring_zc_write_reserve(&receive_ring, 1U, true, &lease) != MRING_ZC_OK ||
            lease.span_count != 1U || lease.spans[0].byte_length != ELEMENT_BYTES)
            return 1;
        for (i = 0U; i < ELEMENT_BYTES; ++i) dummy_tx[i] = byte_pattern(sequence, i);
        memset(&transaction, 0, sizeof(transaction));
        transaction.length = ELEMENT_BYTES * 8U;
        transaction.rxlength = transaction.length;
        transaction.flags = SPI_TRANS_DMA_BUFFER_ALIGN_MANUAL;
        transaction.tx_buffer = dummy_tx;
        transaction.rx_buffer = lease.spans[0].data;
        /* On an error, fail closed and retain the lease; the caller must not
         * infer device quiescence from a timeout or generic error alone. */
        if (spi_device_polling_transmit(spi_device, &transaction) != ESP_OK) return 2;
        /* Commit only after the synchronous driver call confirms completion. */
        if (mring_zc_write_commit(&receive_ring, &lease, 1U) != MRING_ZC_OK) return 3;
        if (mring_zc_read_reserve(&receive_ring, 1U, true, &lease) != MRING_ZC_OK)
            return 4;
        for (i = 0U; i < ELEMENT_BYTES; ++i) {
            if (lease.spans[0].data[i] != byte_pattern(sequence, i)) return 5;
        }
        if (mring_zc_read_release(&receive_ring, &lease, 1U) != MRING_ZC_OK) return 6;
    }
    return 0;
}

static int run_transmit(void)
{
    uint32_t sequence;
    for (sequence = 0U; sequence < TRANSFERS; ++sequence) {
        mring_zc_lease_t lease;
        spi_transaction_t transaction;
        size_t i;
        if (mring_zc_write_reserve(&transmit_ring, 1U, true, &lease) != MRING_ZC_OK)
            return 1;
        for (i = 0U; i < ELEMENT_BYTES; ++i)
            lease.spans[0].data[i] = byte_pattern(sequence, i);
        if (mring_zc_write_commit(&transmit_ring, &lease, 1U) != MRING_ZC_OK) return 2;
        if (mring_zc_read_reserve(&transmit_ring, 1U, true, &lease) != MRING_ZC_OK ||
            lease.span_count != 1U || lease.spans[0].byte_length != ELEMENT_BYTES)
            return 3;
        memset(dummy_rx, 0, sizeof(dummy_rx));
        memset(&transaction, 0, sizeof(transaction));
        transaction.length = ELEMENT_BYTES * 8U;
        transaction.rxlength = transaction.length;
        transaction.flags = SPI_TRANS_DMA_BUFFER_ALIGN_MANUAL;
        transaction.tx_buffer = lease.spans[0].data;
        transaction.rx_buffer = dummy_rx;
        if (spi_device_polling_transmit(spi_device, &transaction) != ESP_OK) return 4;
        for (i = 0U; i < ELEMENT_BYTES; ++i) {
            if (dummy_rx[i] != byte_pattern(sequence, i)) return 5;
        }
        /* Release only after the synchronous call has returned successfully. */
        if (mring_zc_read_release(&transmit_ring, &lease, 1U) != MRING_ZC_OK) return 6;
    }
    return 0;
}

void app_main(void)
{
    spi_bus_config_t bus;
    spi_device_interface_config_t device;
    esp_err_t error;
    int result;

    if (!esp_ptr_dma_capable(receive_storage) || !esp_ptr_dma_capable(transmit_storage)) {
        printf("MICORING_DMA_EXAMPLE_FAIL memory_not_dma_capable\n");
        return;
    }
    if (mring_zc_init(&receive_ring, receive_storage, sizeof(receive_storage),
            RING_CAPACITY, ELEMENT_BYTES, 1U) != MRING_ZC_OK ||
        mring_zc_init(&transmit_ring, transmit_storage, sizeof(transmit_storage),
            RING_CAPACITY, ELEMENT_BYTES, 2U) != MRING_ZC_OK) {
        printf("MICORING_DMA_EXAMPLE_FAIL ring_init\n");
        return;
    }
    memset(&bus, 0, sizeof(bus));
    bus.mosi_io_num = GPIO_MOSI;
    bus.miso_io_num = GPIO_MISO;
    bus.sclk_io_num = GPIO_SCLK;
    bus.quadwp_io_num = -1;
    bus.quadhd_io_num = -1;
    bus.max_transfer_sz = ELEMENT_BYTES;
    error = spi_bus_initialize(SPI2_HOST, &bus, SPI_DMA_CH_AUTO);
    if (error != ESP_OK) { printf("MICORING_DMA_EXAMPLE_FAIL bus=%s\n", esp_err_to_name(error)); return; }
    memset(&device, 0, sizeof(device));
    device.clock_speed_hz = 20000000;
    device.mode = 0;
    device.spics_io_num = GPIO_CS;
    device.queue_size = 1;
    error = spi_bus_add_device(SPI2_HOST, &device, &spi_device);
    if (error != ESP_OK) { printf("MICORING_DMA_EXAMPLE_FAIL device=%s\n", esp_err_to_name(error)); return; }

    printf("MICORING_DMA_EXAMPLE_START profile=spsc-atomic cpu_owned_leases=1\n");
    result = run_receive();
    if (result == 0) result = run_transmit();
    printf("MICORING_DMA_EXAMPLE_%s result=%d rx_tx_transfers=%u bytes_each=%u\n",
        result == 0 ? "PASS" : "FAIL", result, (unsigned)TRANSFERS,
        (unsigned)(TRANSFERS * ELEMENT_BYTES));
    if (result != 0) return; /* Keep any possibly device-owned lease quarantined. */
    (void)spi_bus_remove_device(spi_device);
    (void)spi_bus_free(SPI2_HOST);
}
