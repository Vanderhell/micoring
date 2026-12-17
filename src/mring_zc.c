/* SPDX-License-Identifier: MIT */
#include "mring_zc.h"

#include <limits.h>
#include <string.h>
#if defined(_MSC_VER)
#include <intrin.h>
#endif

MRING_STATIC_ASSERT(zc_err_width, sizeof(mring_zc_err_t) == sizeof(int32_t));

static int zc_pow2(uint32_t n) { return n != 0U && (n & (n - 1U)) == 0U; }
static int zc_mul(size_t a, size_t b, size_t *out)
{
    if (out == NULL || (a != 0U && b > SIZE_MAX / a)) return 0;
    *out = a * b;
    return 1;
}
static int zc_overlap(const void *a, size_t as, const void *b, size_t bs)
{
    uintptr_t ab, ae, bb, be;
    if (a == NULL || b == NULL || as == 0U || bs == 0U) return 0;
    ab = (uintptr_t)a; bb = (uintptr_t)b;
    ae = ab + as; be = bb + bs;
    if (ae < ab || be < bb) return 1;
    return ab < be && bb < ae;
}
static int zc_valid(const mring_zc_t *r)
{
    return r != NULL && r->initialized == 1U && r->abi_version == MRING_ZC_ABI_VERSION &&
        r->profile_config_id == MRING_PROFILE_CONFIG_ID;
}

#if MRING_CONCURRENCY_MODE != MRING_CONCURRENCY_SINGLE_CONTEXT
static uint32_t zc_load_acquire(const uint32_t *p)
{
#if MRING_HAVE_USER_ATOMICS
    return MRING_USER_ATOMIC_LOAD_ACQUIRE32(p);
#elif defined(__GNUC__) || defined(__clang__)
    return __atomic_load_n(p, __ATOMIC_ACQUIRE);
#elif defined(_MSC_VER)
    _ReadBarrier(); return (uint32_t)_InterlockedCompareExchange((volatile long *)p, 0L, 0L);
#else
#error "zero-copy SPSC needs a supported atomic backend"
#endif
}
static uint32_t zc_load_relaxed(const uint32_t *p)
{
#if MRING_HAVE_USER_ATOMICS && defined(MRING_USER_ATOMIC_LOAD_RELAXED32)
    return MRING_USER_ATOMIC_LOAD_RELAXED32(p);
#elif MRING_HAVE_USER_ATOMICS
    return MRING_USER_ATOMIC_LOAD_ACQUIRE32(p);
#elif defined(__GNUC__) || defined(__clang__)
    return __atomic_load_n(p, __ATOMIC_RELAXED);
#elif defined(_MSC_VER)
    return (uint32_t)_InterlockedCompareExchange((volatile long *)p, 0L, 0L);
#else
#error "zero-copy SPSC needs a supported atomic backend"
#endif
}
static void zc_store_release(uint32_t *p, uint32_t v)
{
#if MRING_HAVE_USER_ATOMICS
    MRING_USER_ATOMIC_STORE_RELEASE32(p, v);
#elif defined(__GNUC__) || defined(__clang__)
    __atomic_store_n(p, v, __ATOMIC_RELEASE);
#elif defined(_MSC_VER)
    _WriteBarrier(); (void)_InterlockedExchange((volatile long *)p, (long)v);
#endif
}
static void zc_store_relaxed(uint32_t *p, uint32_t v)
{
#if MRING_HAVE_USER_ATOMICS && defined(MRING_USER_ATOMIC_STORE_RELAXED32)
    MRING_USER_ATOMIC_STORE_RELAXED32(p, v);
#elif MRING_HAVE_USER_ATOMICS
    MRING_USER_ATOMIC_STORE_RELEASE32(p, v);
#elif defined(__GNUC__) || defined(__clang__)
    __atomic_store_n(p, v, __ATOMIC_RELAXED);
#elif defined(_MSC_VER)
    (void)_InterlockedExchange((volatile long *)p, (long)v);
#endif
}
#endif

static uint32_t zc_head_owner(const mring_zc_t *r)
{
#if MRING_CONCURRENCY_MODE == MRING_CONCURRENCY_SINGLE_CONTEXT
    return r->head;
#else
    return zc_load_relaxed(&r->head);
#endif
}
static uint32_t zc_tail_owner(const mring_zc_t *r)
{
#if MRING_CONCURRENCY_MODE == MRING_CONCURRENCY_SINGLE_CONTEXT
    return r->tail;
#else
    return zc_load_relaxed(&r->tail);
#endif
}

mring_zc_err_t mring_zc_init(mring_zc_t *r, void *storage, size_t storage_size,
    uint32_t capacity, size_t elem_size, uint64_t epoch)
{
    size_t bytes;
    mring_zc_t c;
    if (r == NULL || storage == NULL) return MRING_ZC_ERR_NULL;
    if (!zc_pow2(capacity) || capacity > UINT32_C(0x80000000) || epoch == 0U)
        return MRING_ZC_ERR_INVALID;
    if (elem_size == 0U || !zc_mul((size_t)capacity, elem_size, &bytes) || storage_size < bytes)
        return MRING_ZC_ERR_SIZE;
    if (zc_overlap(r, sizeof(*r), storage, bytes)) return MRING_ZC_ERR_INVALID;
#if MRING_CONCURRENCY_MODE == MRING_CONCURRENCY_SPSC_PADDED || \
    MRING_CONCURRENCY_MODE == MRING_CONCURRENCY_SPSC_PADDED_SHADOW
    if (((uintptr_t)r % MRING_CACHE_LINE_SIZE) != 0U) return MRING_ZC_ERR_ALIGNMENT;
#endif
    memset(&c, 0, sizeof(c));
    c.storage = (uint8_t *)storage; c.storage_size = bytes; c.elem_size = elem_size;
    c.capacity = capacity; c.mask = capacity - 1U; c.instance_epoch = epoch;
    c.profile_config_id = MRING_PROFILE_CONFIG_ID;
    c.abi_version = MRING_ZC_ABI_VERSION; c.initialized = 1U;
    *r = c;
    return MRING_ZC_OK;
}

mring_zc_err_t mring_zc_reset(mring_zc_t *r, uint64_t new_epoch)
{
    if (!zc_valid(r)) return r == NULL ? MRING_ZC_ERR_NULL : MRING_ZC_ERR_INVALID;
    if (r->write_active || r->read_active) return MRING_ZC_ERR_BUSY;
    if (new_epoch == 0U || new_epoch == r->instance_epoch) return MRING_ZC_ERR_INVALID;
#if MRING_CONCURRENCY_MODE == MRING_CONCURRENCY_SINGLE_CONTEXT
    r->head = 0U; r->tail = 0U;
#else
    zc_store_relaxed(&r->head, 0U); zc_store_relaxed(&r->tail, 0U);
#if MRING_CONCURRENCY_MODE == MRING_CONCURRENCY_SPSC_SHADOW || \
    MRING_CONCURRENCY_MODE == MRING_CONCURRENCY_SPSC_PADDED_SHADOW
    r->producer_cached_tail = 0U; r->consumer_cached_head = 0U;
#endif
#endif
    r->write_generation = 0U; r->read_generation = 0U;
    r->write_count = 0U; r->read_count = 0U;
    r->instance_epoch = new_epoch;
    return MRING_ZC_OK;
}

mring_zc_err_t mring_zc_capacity(const mring_zc_t *r, uint32_t *out)
{
    if (r == NULL || out == NULL) return MRING_ZC_ERR_NULL;
    if (!zc_valid(r)) return MRING_ZC_ERR_INVALID;
    *out = r->capacity; return MRING_ZC_OK;
}
mring_zc_err_t mring_zc_element_size(const mring_zc_t *r, size_t *out)
{
    if (r == NULL || out == NULL) return MRING_ZC_ERR_NULL;
    if (!zc_valid(r)) return MRING_ZC_ERR_INVALID;
    *out = r->elem_size; return MRING_ZC_OK;
}

static void zc_make_lease(mring_zc_t *r, mring_zc_lease_t *out,
    uint32_t start, size_t count, uint64_t gen, uint32_t direction)
{
    size_t first = count;
    size_t slot = (size_t)(start & r->mask);
    size_t remaining;
    memset(out, 0, sizeof(*out));
    if (first > (size_t)r->capacity - slot) first = (size_t)r->capacity - slot;
    remaining = count - first;
    out->_ring = r; out->_epoch = r->instance_epoch; out->_generation = gen;
    out->_start = start; out->count = count; out->_direction = direction;
    out->spans[0].data = r->storage + slot * r->elem_size;
    out->spans[0].count = first; out->spans[0].bytes = first * r->elem_size;
    out->span_count = 1U;
    if (remaining != 0U) {
        out->spans[1].data = r->storage; out->spans[1].count = remaining;
        out->spans[1].bytes = remaining * r->elem_size; out->span_count = 2U;
    }
}

static int zc_bad_output(const mring_zc_t *r, const mring_zc_lease_t *out)
{
    return zc_overlap(r, sizeof(*r), out, sizeof(*out)) ||
        zc_overlap(r->storage, r->storage_size, out, sizeof(*out));
}

mring_zc_err_t mring_zc_write_reserve(mring_zc_t *r, size_t max_count,
    bool contiguous_only, mring_zc_lease_t *out)
{
    uint32_t head, tail, used;
    size_t available, count;
    if (r == NULL || out == NULL) return MRING_ZC_ERR_NULL;
    if (!zc_valid(r)) return MRING_ZC_ERR_INVALID;
    if (max_count == 0U) return MRING_ZC_ERR_SIZE;
    if (zc_bad_output(r, out)) return MRING_ZC_ERR_INVALID;
    if (r->write_active) return MRING_ZC_ERR_BUSY;
    if (r->write_generation == UINT64_MAX) return MRING_ZC_ERR_EXHAUSTED;
    head = zc_head_owner(r);
#if MRING_CONCURRENCY_MODE == MRING_CONCURRENCY_SPSC_SHADOW || \
    MRING_CONCURRENCY_MODE == MRING_CONCURRENCY_SPSC_PADDED_SHADOW
    tail = r->producer_cached_tail;
#elif MRING_CONCURRENCY_MODE == MRING_CONCURRENCY_SINGLE_CONTEXT
    tail = r->tail;
#else
    tail = zc_load_acquire(&r->tail);
#endif
    used = head - tail;
    if (used > r->capacity) return MRING_ZC_ERR_INVALID;
    available = (size_t)(r->capacity - used);
    if (available == 0U) {
#if MRING_CONCURRENCY_MODE == MRING_CONCURRENCY_SPSC_SHADOW || \
    MRING_CONCURRENCY_MODE == MRING_CONCURRENCY_SPSC_PADDED_SHADOW
        tail = zc_load_acquire(&r->tail);
        r->producer_cached_tail = tail;
        used = head - tail;
        available = used <= r->capacity ? (size_t)(r->capacity - used) : 0U;
        if (available == 0U) return MRING_ZC_ERR_FULL;
#else
        return MRING_ZC_ERR_FULL;
#endif
    }
    count = max_count < available ? max_count : available;
    if (contiguous_only) {
        size_t till_end = (size_t)r->capacity - (size_t)(head & r->mask);
        if (count > till_end) count = till_end;
    }
    if (count == 0U) return MRING_ZC_ERR_FULL;
    ++r->write_generation;
    r->write_start = head; r->write_count = count;
    r->write_active = 1U;
    zc_make_lease(r, out, head, count, r->write_generation, 1U);
    return MRING_ZC_OK;
}

static mring_zc_err_t zc_validate_lease(mring_zc_t *r, const mring_zc_lease_t *l,
    uint32_t dir)
{
    if (r == NULL || l == NULL) return MRING_ZC_ERR_NULL;
    if (!zc_valid(r)) return MRING_ZC_ERR_INVALID;
    if (l->_ring != r || l->_direction != dir || l->_epoch != r->instance_epoch)
        return MRING_ZC_ERR_STALE;
    if (dir == 1U) {
        if (!r->write_active || l->_generation != r->write_generation ||
            l->_start != r->write_start || l->count != r->write_count)
            return MRING_ZC_ERR_STALE;
    } else if (!r->read_active || l->_generation != r->read_generation ||
        l->_start != r->read_start || l->count != r->read_count) {
        return MRING_ZC_ERR_STALE;
    }
    return MRING_ZC_OK;
}

mring_zc_err_t mring_zc_write_commit(mring_zc_t *r, const mring_zc_lease_t *l, size_t n)
{
    mring_zc_err_t e = zc_validate_lease(r, l, 1U);
    if (e != MRING_ZC_OK) return e;
    if (n == 0U || n > l->count) return MRING_ZC_ERR_SIZE;
#if MRING_CONCURRENCY_MODE == MRING_CONCURRENCY_SINGLE_CONTEXT
    r->head = l->_start + (uint32_t)n;
#else
    zc_store_release(&r->head, l->_start + (uint32_t)n);
#endif
    r->write_active = 0U; r->write_count = 0U;
    return MRING_ZC_OK;
}
mring_zc_err_t mring_zc_write_cancel(mring_zc_t *r, const mring_zc_lease_t *l)
{
    mring_zc_err_t e = zc_validate_lease(r, l, 1U);
    if (e != MRING_ZC_OK) return e;
    r->write_active = 0U; r->write_count = 0U;
    return MRING_ZC_OK;
}

mring_zc_err_t mring_zc_read_reserve(mring_zc_t *r, size_t max_count,
    bool contiguous_only, mring_zc_lease_t *out)
{
    uint32_t tail, head, available;
    size_t count;
    if (r == NULL || out == NULL) return MRING_ZC_ERR_NULL;
    if (!zc_valid(r)) return MRING_ZC_ERR_INVALID;
    if (max_count == 0U) return MRING_ZC_ERR_SIZE;
    if (zc_bad_output(r, out)) return MRING_ZC_ERR_INVALID;
    if (r->read_active) return MRING_ZC_ERR_BUSY;
    if (r->read_generation == UINT64_MAX) return MRING_ZC_ERR_EXHAUSTED;
    tail = zc_tail_owner(r);
#if MRING_CONCURRENCY_MODE == MRING_CONCURRENCY_SPSC_SHADOW || \
    MRING_CONCURRENCY_MODE == MRING_CONCURRENCY_SPSC_PADDED_SHADOW
    head = r->consumer_cached_head;
#elif MRING_CONCURRENCY_MODE == MRING_CONCURRENCY_SINGLE_CONTEXT
    head = r->head;
#else
    head = zc_load_acquire(&r->head);
#endif
    available = head - tail;
    if (available > r->capacity) return MRING_ZC_ERR_INVALID;
    if (available == 0U) {
#if MRING_CONCURRENCY_MODE == MRING_CONCURRENCY_SPSC_SHADOW || \
    MRING_CONCURRENCY_MODE == MRING_CONCURRENCY_SPSC_PADDED_SHADOW
        head = zc_load_acquire(&r->head);
        r->consumer_cached_head = head;
        available = head - tail;
        if (available == 0U) return MRING_ZC_ERR_EMPTY;
#else
        return MRING_ZC_ERR_EMPTY;
#endif
    }
    count = max_count < (size_t)available ? max_count : (size_t)available;
    if (contiguous_only) {
        size_t till_end = (size_t)r->capacity - (size_t)(tail & r->mask);
        if (count > till_end) count = till_end;
    }
    if (count == 0U) return MRING_ZC_ERR_EMPTY;
    ++r->read_generation;
    r->read_start = tail; r->read_count = count;
    r->read_active = 1U;
    zc_make_lease(r, out, tail, count, r->read_generation, 2U);
    return MRING_ZC_OK;
}

mring_zc_err_t mring_zc_read_release(mring_zc_t *r, const mring_zc_lease_t *l, size_t n)
{
    mring_zc_err_t e = zc_validate_lease(r, l, 2U);
    if (e != MRING_ZC_OK) return e;
    if (n == 0U || n > l->count) return MRING_ZC_ERR_SIZE;
#if MRING_CONCURRENCY_MODE == MRING_CONCURRENCY_SINGLE_CONTEXT
    r->tail = l->_start + (uint32_t)n;
#else
    zc_store_release(&r->tail, l->_start + (uint32_t)n);
#endif
    r->read_active = 0U; r->read_count = 0U;
    return MRING_ZC_OK;
}
mring_zc_err_t mring_zc_read_cancel(mring_zc_t *r, const mring_zc_lease_t *l)
{
    mring_zc_err_t e = zc_validate_lease(r, l, 2U);
    if (e != MRING_ZC_OK) return e;
    r->read_active = 0U; r->read_count = 0U;
    return MRING_ZC_OK;
}

mring_zc_err_t mring_zc_err_str(mring_zc_err_t e, const char **out)
{
    const char *s;
    if (out == NULL) return MRING_ZC_ERR_NULL;
    switch (e) {
    case MRING_ZC_OK: s = "success"; break;
    case MRING_ZC_ERR_NULL: s = "null argument"; break;
    case MRING_ZC_ERR_INVALID: s = "invalid argument or configuration"; break;
    case MRING_ZC_ERR_FULL: s = "no writable elements"; break;
    case MRING_ZC_ERR_EMPTY: s = "no readable elements"; break;
    case MRING_ZC_ERR_BUSY: s = "reservation already active"; break;
    case MRING_ZC_ERR_STALE: s = "stale or invalid reservation"; break;
    case MRING_ZC_ERR_SIZE: s = "invalid size"; break;
    case MRING_ZC_ERR_EXHAUSTED: s = "reservation generation exhausted"; break;
    case MRING_ZC_ERR_ALIGNMENT: s = "control structure alignment invalid"; break;
    default: s = "unknown zero-copy error"; break;
    }
    *out = s; return MRING_ZC_OK;
}

#ifdef MRING_TEST
mring_zc_err_t mring_zc_test_set_counters(mring_zc_t *r, uint32_t h, uint32_t t)
{
    if (!zc_valid(r)) return r == NULL ? MRING_ZC_ERR_NULL : MRING_ZC_ERR_INVALID;
    if (r->write_active || r->read_active) return MRING_ZC_ERR_BUSY;
    if ((h - t) > r->capacity) return MRING_ZC_ERR_INVALID;
#if MRING_CONCURRENCY_MODE == MRING_CONCURRENCY_SINGLE_CONTEXT
    r->head = h; r->tail = t;
#else
    zc_store_relaxed(&r->head, h); zc_store_relaxed(&r->tail, t);
#if MRING_CONCURRENCY_MODE == MRING_CONCURRENCY_SPSC_SHADOW || \
    MRING_CONCURRENCY_MODE == MRING_CONCURRENCY_SPSC_PADDED_SHADOW
    r->producer_cached_tail = t; r->consumer_cached_head = h;
#endif
#endif
    return MRING_ZC_OK;
}
#endif
