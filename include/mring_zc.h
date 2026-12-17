/*
 * micoring reservation-based zero-copy API, version 1.
 * SPDX-License-Identifier: MIT
 */
#ifndef MRING_ZC_H
#define MRING_ZC_H

#include "mring.h"

#ifndef MRING_PROFILE_CONFIG_ID
#define MRING_PROFILE_CONFIG_ID MRING_CONCURRENCY_MODE
#endif

#if (MRING_CONCURRENCY_MODE == MRING_CONCURRENCY_SPSC_PADDED || \
     MRING_CONCURRENCY_MODE == MRING_CONCURRENCY_SPSC_PADDED_SHADOW) && MRING_CACHE_LINE_SIZE < 32
#error "zero-copy padded profiles require a configured cache line size of at least 32 bytes"
#endif

#ifdef __cplusplus
extern "C" {
#endif

#define MRING_ZC_ABI_VERSION 1U

typedef struct mring_zc mring_zc_t;
typedef int32_t mring_zc_err_t;

#define MRING_ZC_OK ((mring_zc_err_t)0)
#define MRING_ZC_ERR_NULL ((mring_zc_err_t)-1)
#define MRING_ZC_ERR_INVALID ((mring_zc_err_t)-2)
#define MRING_ZC_ERR_FULL ((mring_zc_err_t)-3)
#define MRING_ZC_ERR_EMPTY ((mring_zc_err_t)-4)
#define MRING_ZC_ERR_BUSY ((mring_zc_err_t)-5)
#define MRING_ZC_ERR_STALE ((mring_zc_err_t)-6)
#define MRING_ZC_ERR_SIZE ((mring_zc_err_t)-7)
#define MRING_ZC_ERR_EXHAUSTED ((mring_zc_err_t)-8)
#define MRING_ZC_ERR_ALIGNMENT ((mring_zc_err_t)-9)

typedef struct {
    uint8_t *data;
    size_t count;
    size_t bytes;
} mring_zc_span_t;

/* Lease fields are caller-visible only to make leases stack-allocatable.
 * Treat them as immutable opaque values. Never dereference a span after its
 * matching commit/release/cancel succeeds. */
typedef struct {
    const mring_zc_t *_ring;
    uint64_t _epoch;
    uint64_t _generation;
    uint32_t _start;
    uint32_t _direction;
    size_t count; /* Immutable element total granted by the reservation. */
    mring_zc_span_t spans[2];
    size_t span_count;
} mring_zc_lease_t;

/* The control structure is distinct from mring_t and versioned by this API.
 * Its fields are private; allocate it as a normal object and initialize it. */
#if (MRING_CONCURRENCY_MODE == MRING_CONCURRENCY_SPSC_PADDED || \
     MRING_CONCURRENCY_MODE == MRING_CONCURRENCY_SPSC_PADDED_SHADOW) && defined(_MSC_VER)
#pragma warning(push)
#pragma warning(disable: 4324)
#endif
struct mring_zc {
    uint8_t *storage;
    size_t storage_size;
    size_t elem_size;
    uint32_t capacity;
    uint32_t mask;
#if MRING_CONCURRENCY_MODE == MRING_CONCURRENCY_SPSC_PADDED || \
    MRING_CONCURRENCY_MODE == MRING_CONCURRENCY_SPSC_PADDED_SHADOW
    MRING_ALIGN_CACHE uint32_t head;
    uint32_t producer_cached_tail;
    uint64_t write_generation;
    uint32_t write_start;
    size_t write_count;
    uint8_t write_active;
    uint8_t producer_pad[MRING_CACHE_LINE_SIZE - 4U - 4U - 8U - 4U - sizeof(size_t) - 1U];
    MRING_ALIGN_CACHE uint32_t tail;
    uint32_t consumer_cached_head;
    uint64_t read_generation;
    uint32_t read_start;
    size_t read_count;
    uint8_t read_active;
    uint8_t consumer_pad[MRING_CACHE_LINE_SIZE - 4U - 4U - 8U - 4U - sizeof(size_t) - 1U];
#else
    uint32_t head;
    uint32_t tail;
#if MRING_CONCURRENCY_MODE == MRING_CONCURRENCY_SPSC_SHADOW
    uint32_t producer_cached_tail;
    uint32_t consumer_cached_head;
#endif
    uint64_t write_generation;
    uint32_t write_start;
    size_t write_count;
    uint8_t write_active;
    uint64_t read_generation;
    uint32_t read_start;
    size_t read_count;
    uint8_t read_active;
#endif
    uint64_t instance_epoch;
    uint32_t profile_config_id;
    uint32_t abi_version;
    uint8_t initialized;
};
#if (MRING_CONCURRENCY_MODE == MRING_CONCURRENCY_SPSC_PADDED || \
     MRING_CONCURRENCY_MODE == MRING_CONCURRENCY_SPSC_PADDED_SHADOW) && defined(_MSC_VER)
#pragma warning(pop)
#endif

#if MRING_CONCURRENCY_MODE == MRING_CONCURRENCY_SPSC_PADDED || \
    MRING_CONCURRENCY_MODE == MRING_CONCURRENCY_SPSC_PADDED_SHADOW
MRING_STATIC_ASSERT(zc_head_line, (offsetof(mring_zc_t, head) % MRING_CACHE_LINE_SIZE) == 0U);
MRING_STATIC_ASSERT(zc_tail_line, (offsetof(mring_zc_t, tail) % MRING_CACHE_LINE_SIZE) == 0U);
#endif

mring_zc_err_t mring_zc_init(mring_zc_t *ring, void *storage,
    size_t storage_size, uint32_t capacity, size_t elem_size, uint64_t epoch);
mring_zc_err_t mring_zc_reset(mring_zc_t *ring, uint64_t new_epoch);
mring_zc_err_t mring_zc_capacity(const mring_zc_t *ring, uint32_t *out);
mring_zc_err_t mring_zc_element_size(const mring_zc_t *ring, size_t *out);
mring_zc_err_t mring_zc_write_reserve(mring_zc_t *ring, size_t max_count,
    bool contiguous_only, mring_zc_lease_t *out);
mring_zc_err_t mring_zc_write_commit(mring_zc_t *ring,
    const mring_zc_lease_t *lease, size_t completed);
mring_zc_err_t mring_zc_write_cancel(mring_zc_t *ring,
    const mring_zc_lease_t *lease);
mring_zc_err_t mring_zc_read_reserve(mring_zc_t *ring, size_t max_count,
    bool contiguous_only, mring_zc_lease_t *out);
mring_zc_err_t mring_zc_read_release(mring_zc_t *ring,
    const mring_zc_lease_t *lease, size_t completed);
mring_zc_err_t mring_zc_read_cancel(mring_zc_t *ring,
    const mring_zc_lease_t *lease);
mring_zc_err_t mring_zc_err_str(mring_zc_err_t err, const char **out);

#ifdef MRING_TEST
mring_zc_err_t mring_zc_test_set_counters(mring_zc_t *ring, uint32_t head, uint32_t tail);
#endif

#ifdef __cplusplus
}
#endif
#endif
