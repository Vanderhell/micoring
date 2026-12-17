#include "mring_zc.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define CHECK(x) do { if (!(x)) { fprintf(stderr, "FAIL line %d: %s\n", __LINE__, #x); return 1; } } while (0)

static int exercise_byte_case(uint32_t capacity, size_t elem_size, uint64_t epoch)
{
    mring_zc_t ring;
    mring_zc_lease_t lease;
    const size_t bytes = (size_t)capacity * elem_size;
    uint8_t *storage = (uint8_t *)malloc(bytes);
    size_t i, s;
    if (storage == NULL) return 1;
    if (mring_zc_init(&ring, storage, bytes, capacity, elem_size, epoch) != MRING_ZC_OK) {
        free(storage); return 1;
    }
    if (mring_zc_write_reserve(&ring, capacity, false, &lease) != MRING_ZC_OK || lease.count != capacity) {
        free(storage); return 1;
    }
    for (s = 0; s < lease.span_count; ++s) memset(lease.spans[s].data, 0xA5, lease.spans[s].bytes);
    if (mring_zc_write_commit(&ring, &lease, capacity) != MRING_ZC_OK ||
        mring_zc_read_reserve(&ring, capacity, false, &lease) != MRING_ZC_OK ||
        lease.count != capacity) { free(storage); return 1; }
    for (s = 0; s < lease.span_count; ++s)
        for (i = 0; i < lease.spans[s].bytes; ++i)
            if (lease.spans[s].data[i] != 0xA5U) { free(storage); return 1; }
    if (mring_zc_read_release(&ring, &lease, capacity) != MRING_ZC_OK) { free(storage); return 1; }
    free(storage);
    return 0;
}

static uint32_t next_random(uint32_t *state)
{
    *state ^= *state << 13U; *state ^= *state >> 17U; *state ^= *state << 5U; return *state;
}

static int differential_random(void)
{
    mring_zc_t ring;
    uint32_t storage[16], model[16], count = 0U, next_value = 1U, random = UINT32_C(0x5a17c0de);
    unsigned step;
    if (mring_zc_init(&ring, storage, sizeof(storage), 16U, sizeof(uint32_t), 8001U) != MRING_ZC_OK) return 1;
    for (step = 0U; step < 50000U; ++step) {
        if ((next_random(&random) & 1U) == 0U) {
            mring_zc_lease_t l;
            mring_zc_err_t e = mring_zc_write_reserve(&ring, 1U + next_random(&random) % 8U, false, &l);
            if (count == 16U) { if (e != MRING_ZC_ERR_FULL) return 2; }
            else {
                size_t i = 0U, s, n;
                if (e != MRING_ZC_OK || l.count > 16U - count) return 3;
                for (s = 0U; s < l.span_count; ++s) {
                    uint32_t *p = (uint32_t *)l.spans[s].data;
                    for (n = 0U; n < l.spans[s].count; ++n, ++i) p[n] = next_value + (uint32_t)i;
                }
                if ((next_random(&random) % 5U) == 0U) {
                    if (mring_zc_write_cancel(&ring, &l) != MRING_ZC_OK) return 4;
                } else {
                    size_t commit = 1U + next_random(&random) % l.count;
                    for (i = 0U; i < commit; ++i) model[count + i] = next_value + (uint32_t)i;
                    if (mring_zc_write_commit(&ring, &l, commit) != MRING_ZC_OK) return 5;
                    count += (uint32_t)commit; next_value += (uint32_t)commit;
                }
            }
        } else {
            mring_zc_lease_t l;
            mring_zc_err_t e = mring_zc_read_reserve(&ring, 1U + next_random(&random) % 8U, false, &l);
            if (count == 0U) { if (e != MRING_ZC_ERR_EMPTY) return 6; }
            else {
                size_t i = 0U, s, n;
                if (e != MRING_ZC_OK || l.count > count) return 7;
                for (s = 0U; s < l.span_count; ++s) {
                    const uint32_t *p = (const uint32_t *)l.spans[s].data;
                    for (n = 0U; n < l.spans[s].count; ++n, ++i)
                        if (p[n] != model[i]) return 8;
                }
                if ((next_random(&random) % 7U) == 0U) {
                    if (mring_zc_read_cancel(&ring, &l) != MRING_ZC_OK) return 9;
                } else {
                    size_t release = 1U + next_random(&random) % l.count;
                    if (mring_zc_read_release(&ring, &l, release) != MRING_ZC_OK) return 10;
                    for (i = 0U; i < count - release; ++i) model[i] = model[i + release];
                    count -= (uint32_t)release;
                }
            }
        }
    }
    return 0;
}

int main(void)
{
    mring_zc_t r, other;
    mring_zc_lease_t w, rd, saved;
    uint32_t storage[4] = {0U, 0U, 0U, 0U}, other_storage[4] = {0U,0U,0U,0U};
    uint32_t cap = 0U; size_t elem = 0U; unsigned i;
    CHECK(mring_zc_init(&r, storage, sizeof(storage), 4U, sizeof(uint32_t), 101U) == MRING_ZC_OK);
    CHECK(mring_zc_capacity(&r, &cap) == MRING_ZC_OK && cap == 4U);
    CHECK(mring_zc_element_size(&r, &elem) == MRING_ZC_OK && elem == sizeof(uint32_t));
    memset(&w, 0x5a, sizeof(w)); saved = w;
    CHECK(mring_zc_read_reserve(&r, 1U, false, &w) == MRING_ZC_ERR_EMPTY);
    CHECK(memcmp(&w, &saved, sizeof(w)) == 0);

    CHECK(mring_zc_write_reserve(&r, 4U, false, &w) == MRING_ZC_OK);
    CHECK(w.span_count == 1U && w.spans[0].count == 4U && w.spans[0].bytes == sizeof(storage));
    for (i = 0U; i < 4U; ++i) ((uint32_t *)w.spans[0].data)[i] = i + 10U;
    CHECK(mring_zc_write_commit(&r, &w, 0U) == MRING_ZC_ERR_SIZE);
    CHECK(mring_zc_write_commit(&r, &w, 3U) == MRING_ZC_OK);
    CHECK(mring_zc_write_commit(&r, &w, 1U) == MRING_ZC_ERR_STALE);
    CHECK(mring_zc_read_reserve(&r, 4U, false, &rd) == MRING_ZC_OK && rd.count == 3U);
    CHECK(((uint32_t *)rd.spans[0].data)[0] == 10U);
    CHECK(mring_zc_reset(&r, 102U) == MRING_ZC_ERR_BUSY);
    CHECK(mring_zc_read_release(&r, &rd, 1U) == MRING_ZC_OK);
    CHECK(mring_zc_read_release(&r, &rd, 1U) == MRING_ZC_ERR_STALE);
    CHECK(mring_zc_read_reserve(&r, 4U, false, &rd) == MRING_ZC_OK && rd.count == 2U);
    CHECK(((uint32_t *)rd.spans[0].data)[0] == 11U && ((uint32_t *)rd.spans[0].data)[1] == 12U);
    CHECK(mring_zc_read_cancel(&r, &rd) == MRING_ZC_OK);
    CHECK(mring_zc_read_reserve(&r, 4U, false, &rd) == MRING_ZC_OK && rd.count == 2U);
    CHECK(mring_zc_read_release(&r, &rd, 2U) == MRING_ZC_OK);

    /* Place logical counters at physical slot 3, then exercise ordered wrap. */
    CHECK(mring_zc_test_set_counters(&r, 7U, 7U) == MRING_ZC_OK);
    CHECK(mring_zc_write_reserve(&r, 4U, false, &w) == MRING_ZC_OK);
    CHECK(w.count == 4U && w.span_count == 2U && w.spans[0].count == 1U && w.spans[1].count == 3U);
    ((uint32_t *)w.spans[0].data)[0] = 30U;
    for (i = 0U; i < 3U; ++i) ((uint32_t *)w.spans[1].data)[i] = 31U + i;
    CHECK(mring_zc_write_commit(&r, &w, 4U) == MRING_ZC_OK);
    CHECK(mring_zc_write_reserve(&r, 1U, false, &w) == MRING_ZC_ERR_FULL);
    CHECK(mring_zc_read_reserve(&r, 4U, true, &rd) == MRING_ZC_OK);
    CHECK(rd.span_count == 1U && rd.count == 1U && *(uint32_t *)rd.spans[0].data == 30U);
    CHECK(mring_zc_read_release(&r, &rd, 1U) == MRING_ZC_OK);
    CHECK(mring_zc_read_reserve(&r, 4U, false, &rd) == MRING_ZC_OK);
    CHECK(rd.span_count == 1U && rd.count == 3U);
    CHECK(mring_zc_read_release(&r, &rd, 3U) == MRING_ZC_OK);

    /* Contiguous-only never skips the occupied prefix at physical end. */
    CHECK(mring_zc_test_set_counters(&r, 11U, 11U) == MRING_ZC_OK);
    CHECK(mring_zc_write_reserve(&r, 4U, true, &w) == MRING_ZC_OK && w.count == 1U);
    *(uint32_t *)w.spans[0].data = 77U;
    CHECK(mring_zc_write_commit(&r, &w, 1U) == MRING_ZC_OK);
    CHECK(mring_zc_read_reserve(&r, 4U, false, &rd) == MRING_ZC_OK);
    CHECK(*(uint32_t *)rd.spans[0].data == 77U);
    CHECK(mring_zc_read_release(&r, &rd, 1U) == MRING_ZC_OK);

    /* Wrap counters and reject copied / cross-instance / stale handles. */
    CHECK(mring_zc_test_set_counters(&r, UINT32_MAX, UINT32_MAX) == MRING_ZC_OK);
    CHECK(mring_zc_write_reserve(&r, 1U, false, &w) == MRING_ZC_OK);
    CHECK(mring_zc_init(&other, other_storage, sizeof(other_storage), 4U, sizeof(uint32_t), 202U) == MRING_ZC_OK);
    CHECK(mring_zc_write_cancel(&other, &w) == MRING_ZC_ERR_STALE);
    CHECK(mring_zc_write_cancel(&r, &w) == MRING_ZC_OK);
    CHECK(mring_zc_write_reserve(&r, 1U, false, &w) == MRING_ZC_OK);
    *(uint32_t *)w.spans[0].data = 0xabcdef01U;
    CHECK(mring_zc_write_commit(&r, &w, 1U) == MRING_ZC_OK);
    CHECK(mring_zc_read_reserve(&r, 1U, false, &rd) == MRING_ZC_OK);
    CHECK(*(uint32_t *)rd.spans[0].data == 0xabcdef01U);
    CHECK(mring_zc_read_release(&r, &rd, 1U) == MRING_ZC_OK);
    CHECK(mring_zc_reset(&r, 303U) == MRING_ZC_OK);
    CHECK(mring_zc_reset(&r, 303U) == MRING_ZC_ERR_INVALID);
#ifdef MRING_TEST
    r.write_generation = UINT64_MAX;
    CHECK(mring_zc_write_reserve(&r, 1U, false, &w) == MRING_ZC_ERR_EXHAUSTED);
    CHECK(mring_zc_reset(&r, 304U) == MRING_ZC_OK);
    CHECK(mring_zc_write_reserve(&r, 1U, false, &w) == MRING_ZC_OK);
    saved = w;
    CHECK(mring_zc_write_cancel(&r, &w) == MRING_ZC_OK);
    CHECK(mring_zc_reset(&r, 305U) == MRING_ZC_OK);
    CHECK(mring_zc_write_commit(&r, &saved, 1U) == MRING_ZC_ERR_STALE);
#endif
    {
        static const uint32_t capacities[] = {1U,2U,4U,8U,16U,64U,256U,1024U,65536U};
        static const size_t sizes[] = {1U,4U,8U,16U,32U,64U,256U,1024U,4096U};
        size_t c, z;
        for (c = 0U; c < sizeof(capacities)/sizeof(capacities[0]); ++c)
            CHECK(exercise_byte_case(capacities[c], 1U, 1000U + c) == 0);
        for (z = 0U; z < sizeof(sizes)/sizeof(sizes[0]); ++z)
            CHECK(exercise_byte_case(4U, sizes[z], 2000U + z) == 0);
    }
#if MRING_CONCURRENCY_MODE == MRING_CONCURRENCY_SPSC_PADDED || \
    MRING_CONCURRENCY_MODE == MRING_CONCURRENCY_SPSC_PADDED_SHADOW
    {
        uint8_t raw[sizeof(mring_zc_t) + MRING_CACHE_LINE_SIZE];
        uint8_t small_storage[4U];
        mring_zc_t *misaligned = (mring_zc_t *)(void *)(raw + 1U);
        CHECK(mring_zc_init(misaligned, small_storage, sizeof(small_storage), 4U, 1U, 9001U) == MRING_ZC_ERR_ALIGNMENT);
    }
#endif
    CHECK(differential_random() == 0);
    puts("zero-copy functional tests passed");
    return 0;
}
