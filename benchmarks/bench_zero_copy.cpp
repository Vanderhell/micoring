#include "mring.h"
#include "mring_zc.h"
#include <chrono>
#include <atomic>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <thread>
#include <vector>
#include <climits>
#if defined(_WIN32)
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#elif defined(__linux__)
#include <sched.h>
#endif

namespace {
typedef std::chrono::steady_clock clock_type;
static bool pin_thread(const char *variable)
{
    const char *text = std::getenv(variable);
    if (text == nullptr || *text == '\0') return true;
    char *end = nullptr; const unsigned long cpu = std::strtoul(text, &end, 10);
    if (end == text || *end != '\0') return false;
#if defined(_WIN32)
    if (cpu >= sizeof(DWORD_PTR) * CHAR_BIT) return false;
    return SetThreadAffinityMask(GetCurrentThread(), (static_cast<DWORD_PTR>(1) << cpu)) != 0;
#elif defined(__linux__)
    if (cpu >= CPU_SETSIZE) return false;
    cpu_set_t set; CPU_ZERO(&set); CPU_SET(cpu, &set);
    return sched_setaffinity(0, sizeof(set), &set) == 0;
#else
    (void)cpu; return false;
#endif
}
static void fill(uint8_t *p, size_t bytes, uint64_t seq)
{
    for (size_t i = 0; i < bytes; ++i) p[i] = static_cast<uint8_t>(seq * 31U + i * 17U + (seq >> 8U));
}
static bool valid(const uint8_t *p, size_t bytes, uint64_t seq)
{
    for (size_t i = 0; i < bytes; ++i)
        if (p[i] != static_cast<uint8_t>(seq * 31U + i * 17U + (seq >> 8U))) return false;
    return true;
}
static void fill_lease(mring_zc_lease_t &l, size_t elem, uint64_t first)
{
    size_t index = 0U;
    for (size_t s = 0; s < l.span_count; ++s)
        for (size_t i = 0; i < l.spans[s].count; ++i, ++index)
            fill(l.spans[s].data + i * elem, elem, first + index);
}
static bool verify_lease(const mring_zc_lease_t &l, size_t elem, uint64_t first)
{
    size_t index = 0U;
    for (size_t s = 0; s < l.span_count; ++s)
        for (size_t i = 0; i < l.spans[s].count; ++i, ++index)
            if (!valid(l.spans[s].data + i * elem, elem, first + index)) return false;
    return true;
}
static void output(const char *impl, const char *work, unsigned rep, uint64_t items,
                   size_t payload, size_t batch, double ns, size_t control, uint64_t failed = 0U)
{
    const double rate = 1.0e9 / ns;
    std::printf("%s,%s,%u,%llu,%zu,%zu,%.3f,%.0f,%.0f,%zu,%llu\n", impl, work, rep,
        static_cast<unsigned long long>(items), payload, batch, ns, rate, rate * payload, control,
        static_cast<unsigned long long>(failed));
}
static int run_copy(uint64_t items, size_t elem, size_t batch, unsigned rep)
{
    if (!pin_thread("MRING_BENCH_CPU")) return 10;
    const uint32_t cap = 1024U;
    std::vector<uint8_t> storage(static_cast<size_t>(cap) * elem);
    std::vector<uint8_t> in(batch * elem), out(batch * elem);
    mring_t r;
    if (mring_init(&r, storage.data(), storage.size(), cap, elem) != MRING_OK) return 1;
    const auto start = clock_type::now(); uint64_t done = 0U;
    while (done < items) {
        const size_t ask = static_cast<size_t>((items - done) < batch ? items - done : batch);
        for (size_t i = 0; i < ask; ++i) fill(in.data() + i * elem, elem, done + i);
        size_t pushed = 0U, popped = 0U;
        if (batch == 1U) {
            if (mring_push(&r, in.data()) != MRING_OK || mring_pop(&r, out.data()) != MRING_OK) return 2;
            pushed = popped = 1U;
        } else {
            if (mring_push_many(&r, in.data(), ask, &pushed) != MRING_OK || pushed != ask) return 2;
            if (mring_pop_many(&r, out.data(), ask, &popped) != MRING_OK || popped != ask) return 3;
        }
        for (size_t i = 0; i < ask; ++i) if (!valid(out.data() + i * elem, elem, done + i)) return 4;
        done += ask;
    }
    const double elapsed = std::chrono::duration<double, std::nano>(clock_type::now() - start).count();
    output("copy", batch == 1U ? "single_e2e" : "batch_e2e", rep, items, elem, batch,
           elapsed / items, sizeof(r));
    return 0;
}
static int run_zc(uint64_t items, size_t elem, size_t batch, unsigned rep, bool contiguous)
{
    if (!pin_thread("MRING_BENCH_CPU")) return 10;
    const uint32_t cap = 1024U;
    std::vector<uint8_t> storage(static_cast<size_t>(cap) * elem);
    mring_zc_t r; mring_zc_lease_t l;
    if (mring_zc_init(&r, storage.data(), storage.size(), cap, elem, 500U + rep) != MRING_ZC_OK) return 1;
    const auto start = clock_type::now(); uint64_t done = 0U;
    while (done < items) {
        const size_t ask = static_cast<size_t>((items - done) < batch ? items - done : batch);
        if (mring_zc_write_reserve(&r, ask, contiguous, &l) != MRING_ZC_OK) return 2;
        fill_lease(l, elem, done); const size_t count = l.count;
        if (mring_zc_write_commit(&r, &l, count) != MRING_ZC_OK) return 3;
        if (mring_zc_read_reserve(&r, count, contiguous, &l) != MRING_ZC_OK) return 4;
        if (!verify_lease(l, elem, done)) return 5;
        if (mring_zc_read_release(&r, &l, count) != MRING_ZC_OK) return 6;
        done += count;
    }
    const double elapsed = std::chrono::duration<double, std::nano>(clock_type::now() - start).count();
    output(contiguous ? "zero_copy_contiguous" : "zero_copy_two_span",
           batch == 1U ? "single_e2e" : "batch_e2e", rep, items, elem, batch,
           elapsed / items, sizeof(r));
    return 0;
}

static int run_copy_concurrent(uint64_t items, size_t elem, size_t batch, unsigned rep)
{
    const uint32_t cap = 1024U;
    std::vector<uint8_t> storage(static_cast<size_t>(cap) * elem);
    std::vector<uint8_t> in(batch * elem), out(batch * elem);
    mring_t r; std::atomic<bool> failed(false);
    if (mring_init(&r, storage.data(), storage.size(), cap, elem) != MRING_OK) return 1;
    const auto start = clock_type::now();
    std::atomic<uint64_t> failed_attempts(0U);
    std::thread producer([&] {
        if (!pin_thread("MRING_BENCH_PRODUCER_CPU")) { failed.store(true); return; }
        uint64_t done = 0U;
        while (done < items && !failed.load(std::memory_order_relaxed)) {
            const size_t ask = static_cast<size_t>((items - done) < batch ? items - done : batch);
            for (size_t i = 0; i < ask; ++i) fill(in.data() + i * elem, elem, done + i);
            size_t pushed = 0U;
            if (ask == 1U) {
                if (mring_push(&r, in.data()) == MRING_OK) pushed = 1U;
            } else if (mring_push_many(&r, in.data(), ask, &pushed) != MRING_OK) failed.store(true);
            if (ask > pushed) failed_attempts.fetch_add(1U, std::memory_order_relaxed);
            done += pushed;
            if (pushed == 0U) std::this_thread::yield();
        }
    });
    std::thread consumer([&] {
        if (!pin_thread("MRING_BENCH_CONSUMER_CPU")) { failed.store(true); return; }
        uint64_t done = 0U;
        while (done < items && !failed.load(std::memory_order_relaxed)) {
            const size_t ask = static_cast<size_t>((items - done) < batch ? items - done : batch);
            size_t popped = 0U;
            if (ask == 1U) {
                if (mring_pop(&r, out.data()) == MRING_OK) popped = 1U;
            } else if (mring_pop_many(&r, out.data(), ask, &popped) != MRING_OK) failed.store(true);
            if (ask > popped) failed_attempts.fetch_add(1U, std::memory_order_relaxed);
            for (size_t i = 0; i < popped; ++i)
                if (!valid(out.data() + i * elem, elem, done + i)) failed.store(true, std::memory_order_relaxed);
            done += popped;
            if (popped == 0U) std::this_thread::yield();
        }
    });
    producer.join(); consumer.join();
    const double elapsed = std::chrono::duration<double, std::nano>(clock_type::now() - start).count();
    if (failed.load()) return 2;
    output("copy", "concurrent_e2e", rep, items, elem, batch, elapsed / items, sizeof(r), failed_attempts.load());
    return 0;
}

static int run_zc_concurrent(uint64_t items, size_t elem, size_t batch, unsigned rep, bool contiguous)
{
    const uint32_t cap = 1024U;
    std::vector<uint8_t> storage(static_cast<size_t>(cap) * elem);
    mring_zc_t r; std::atomic<bool> failed(false);
    if (mring_zc_init(&r, storage.data(), storage.size(), cap, elem, 900U + rep) != MRING_ZC_OK) return 1;
    const auto start = clock_type::now();
    std::atomic<uint64_t> failed_attempts(0U);
    std::thread producer([&] {
        if (!pin_thread("MRING_BENCH_PRODUCER_CPU")) { failed.store(true); return; }
        uint64_t done = 0U;
        while (done < items && !failed.load(std::memory_order_relaxed)) {
            const size_t ask = static_cast<size_t>((items - done) < batch ? items - done : batch);
            mring_zc_lease_t l;
            mring_zc_err_t e = mring_zc_write_reserve(&r, ask, contiguous, &l);
            if (e == MRING_ZC_ERR_FULL) { failed_attempts.fetch_add(1U, std::memory_order_relaxed); std::this_thread::yield(); continue; }
            if (e != MRING_ZC_OK) { failed.store(true); break; }
            const size_t n = l.count; fill_lease(l, elem, done);
            if (mring_zc_write_commit(&r, &l, n) != MRING_ZC_OK) { failed.store(true); break; }
            done += n;
        }
    });
    std::thread consumer([&] {
        if (!pin_thread("MRING_BENCH_CONSUMER_CPU")) { failed.store(true); return; }
        uint64_t done = 0U;
        while (done < items && !failed.load(std::memory_order_relaxed)) {
            const size_t ask = static_cast<size_t>((items - done) < batch ? items - done : batch);
            mring_zc_lease_t l;
            mring_zc_err_t e = mring_zc_read_reserve(&r, ask, contiguous, &l);
            if (e == MRING_ZC_ERR_EMPTY) { failed_attempts.fetch_add(1U, std::memory_order_relaxed); std::this_thread::yield(); continue; }
            if (e != MRING_ZC_OK) { failed.store(true); break; }
            const size_t n = l.count;
            if (!verify_lease(l, elem, done) || mring_zc_read_release(&r, &l, n) != MRING_ZC_OK) {
                failed.store(true); break;
            }
            done += n;
        }
    });
    producer.join(); consumer.join();
    const double elapsed = std::chrono::duration<double, std::nano>(clock_type::now() - start).count();
    if (failed.load()) return 2;
    output(contiguous ? "zero_copy_contiguous" : "zero_copy_two_span", "concurrent_e2e",
           rep, items, elem, batch, elapsed / items, sizeof(r), failed_attempts.load());
    return 0;
}
}

int main(int argc, char **argv)
{
    uint64_t items = argc > 1 ? std::strtoull(argv[1], nullptr, 10) : 100000U;
    size_t elem = argc > 2 ? static_cast<size_t>(std::strtoul(argv[2], nullptr, 10)) : 32U;
    size_t batch = argc > 3 ? static_cast<size_t>(std::strtoul(argv[3], nullptr, 10)) : 8U;
    unsigned reps = argc > 4 ? static_cast<unsigned>(std::strtoul(argv[4], nullptr, 10)) : 15U;
    const bool concurrent = argc > 5 && std::strcmp(argv[5], "--concurrent") == 0;
    if (items == 0U || elem == 0U || batch == 0U || batch > 64U || reps == 0U) return 64;
    std::puts("implementation,workload,rep,items,payload_bytes,batch,ns_per_item,items_per_second,bytes_per_second,control_bytes,failed_attempts");
    for (unsigned r = 0; r < reps; ++r) {
        const int order = static_cast<int>(r % 3U);
        if (order == 0) {
            if (run_copy(items, elem, batch, r) || run_zc(items, elem, batch, r, false) ||
                run_zc(items, elem, batch, r, true)) return 1;
        } else if (order == 1) {
            if (run_zc(items, elem, batch, r, false) || run_zc(items, elem, batch, r, true) ||
                run_copy(items, elem, batch, r)) return 1;
        } else {
            if (run_zc(items, elem, batch, r, true) || run_copy(items, elem, batch, r) ||
                run_zc(items, elem, batch, r, false)) return 1;
        }
        if (concurrent) {
            if (order == 0) {
                if (run_copy_concurrent(items, elem, batch, r) ||
                    run_zc_concurrent(items, elem, batch, r, false) ||
                    run_zc_concurrent(items, elem, batch, r, true)) return 1;
            } else if (order == 1) {
                if (run_zc_concurrent(items, elem, batch, r, false) ||
                    run_zc_concurrent(items, elem, batch, r, true) ||
                    run_copy_concurrent(items, elem, batch, r)) return 1;
            } else {
                if (run_zc_concurrent(items, elem, batch, r, true) ||
                    run_copy_concurrent(items, elem, batch, r) ||
                    run_zc_concurrent(items, elem, batch, r, false)) return 1;
            }
        }
    }
    return 0;
}
