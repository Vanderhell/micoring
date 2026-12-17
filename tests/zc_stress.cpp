#include "mring_zc.h"
#include <atomic>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <thread>
#include <vector>

namespace {
struct item { uint64_t sequence; uint64_t check; };
static const uint64_t total = 10000000ULL;
static const uint64_t salt = UINT64_C(0x9e3779b97f4a7c15);
static item storage[256];
static mring_zc_t ring;
static std::atomic<int> failure(0);
static uint64_t mix(uint64_t n) { return (n ^ salt) * UINT64_C(0xbf58476d1ce4e5b9); }
static uint32_t rng(uint32_t &x) { x ^= x << 13U; x ^= x >> 17U; x ^= x << 5U; return x; }
static void fail(const char *msg, uint64_t expected, uint64_t actual)
{
    int was = 0;
    if (failure.compare_exchange_strong(was, 1))
        std::fprintf(stderr, "zero-copy stress failure: %s expected=%llu actual=%llu\n",
            msg, static_cast<unsigned long long>(expected), static_cast<unsigned long long>(actual));
}
}

int main()
{
    if (mring_zc_init(&ring, storage, sizeof(storage), 256U, sizeof(item), 701U) != MRING_ZC_OK)
        return 2;
#ifdef MRING_TEST
    if (mring_zc_test_set_counters(&ring, UINT32_C(0xffffffe0), UINT32_C(0xffffffe0)) != MRING_ZC_OK)
        return 2;
#endif
    const auto started = std::chrono::steady_clock::now();
    std::thread producer([] {
        uint64_t next = 0U; uint32_t random = UINT32_C(0x51c0ffee), loops = 0U;
        while (next < total && !failure.load(std::memory_order_relaxed)) {
            const size_t ask = 1U + (rng(random) % 16U);
            mring_zc_lease_t l;
            mring_zc_err_t e = mring_zc_write_reserve(&ring, ask, false, &l);
            if (e == MRING_ZC_ERR_FULL) { if ((++loops & 255U) == 0U) std::this_thread::yield(); continue; }
            if (e != MRING_ZC_OK) { fail("write reserve", MRING_ZC_OK, e); break; }
            size_t offset = 0U;
            for (size_t s = 0; s < l.span_count; ++s) {
                item *p = reinterpret_cast<item *>(l.spans[s].data);
                for (size_t i = 0; i < l.spans[s].count; ++i) {
                    p[i].sequence = next + offset; p[i].check = mix(next + offset); ++offset;
                }
            }
            if ((loops++ % 113U) == 0U) {
                if (mring_zc_write_cancel(&ring, &l) != MRING_ZC_OK) { fail("write cancel", 0, 1); break; }
                continue;
            }
            size_t commit = l.count;
            if ((loops % 7U) == 0U && commit > 1U) commit /= 2U;
            if (commit > total - next) commit = static_cast<size_t>(total - next);
            if (mring_zc_write_commit(&ring, &l, commit) != MRING_ZC_OK) { fail("write commit", 0, 1); break; }
            next += commit;
        }
    });
    std::thread consumer([] {
        uint64_t expected = 0U; uint32_t random = UINT32_C(0xc001d00d), loops = 0U;
        while (expected < total && !failure.load(std::memory_order_relaxed)) {
            mring_zc_lease_t l;
            mring_zc_err_t e = mring_zc_read_reserve(&ring, 1U + (rng(random) % 16U), false, &l);
            if (e == MRING_ZC_ERR_EMPTY) { if ((++loops & 255U) == 0U) std::this_thread::yield(); continue; }
            if (e != MRING_ZC_OK) { fail("read reserve", MRING_ZC_OK, e); break; }
            size_t offset = 0U;
            for (size_t s = 0; s < l.span_count; ++s) {
                const item *p = reinterpret_cast<const item *>(l.spans[s].data);
                for (size_t i = 0; i < l.spans[s].count; ++i, ++offset) {
                    if (p[i].sequence != expected + offset) { fail("FIFO", expected + offset, p[i].sequence); break; }
                    if (p[i].check != mix(expected + offset)) { fail("checksum", mix(expected + offset), p[i].check); break; }
                }
            }
            if (failure.load(std::memory_order_relaxed)) {
                (void)mring_zc_read_cancel(&ring, &l); break;
            }
            if ((loops++ % 127U) == 0U) {
                if (mring_zc_read_cancel(&ring, &l) != MRING_ZC_OK) { fail("read cancel", 0, 1); break; }
                continue;
            }
            size_t release = l.count;
            if ((loops % 9U) == 0U && release > 1U) release /= 2U;
            if (release > total - expected) release = static_cast<size_t>(total - expected);
            if (mring_zc_read_release(&ring, &l, release) != MRING_ZC_OK) { fail("read release", 0, 1); break; }
            expected += release;
        }
    });
    producer.join(); consumer.join();
    const double seconds = std::chrono::duration<double>(std::chrono::steady_clock::now() - started).count();
    if (failure.load() != 0) return 1;
    std::printf("zero-copy SPSC PASS profile=%d transfers=%llu seconds=%.3f rate=%.0f items/s seed=51c0ffee,c001d00d\n",
        MRING_CONCURRENCY_MODE, static_cast<unsigned long long>(total), seconds, total / seconds);
    return 0;
}
