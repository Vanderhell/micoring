#include "mring.h"
#include <atomic>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <thread>
#include <climits>
#include <cstring>
#include <vector>
#if defined(_WIN32)
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#elif defined(__linux__)
#include <sched.h>
#endif

#ifndef MRING_BENCH_LABEL
#define MRING_BENCH_LABEL "unknown"
#endif

typedef std::chrono::steady_clock clock_type;
#ifndef MRING_BENCH_CAPACITY
#define MRING_BENCH_CAPACITY 1024U
#endif
#ifndef MRING_BENCH_PAYLOAD_BYTES
#define MRING_BENCH_PAYLOAD_BYTES 8U
#endif
#ifndef MRING_BENCH_BATCH_SIZE
#define MRING_BENCH_BATCH_SIZE 8U
#endif
static std::uint32_t capacity = MRING_BENCH_CAPACITY;
static std::size_t payload_bytes = MRING_BENCH_PAYLOAD_BYTES;
static std::size_t batch_size = MRING_BENCH_BATCH_SIZE;
static const std::uint64_t iterations_default = 1000000ULL;

static void fill_payload(unsigned char *dst, std::uint64_t seq)
{
    for (std::size_t i = 0U; i < payload_bytes; ++i)
        dst[i] = static_cast<unsigned char>((seq >> ((i % 8U) * 8U)) + i * 31U);
}

static bool pin_current_thread(const char *variable)
{
    const char *text = std::getenv(variable);
    if (text == nullptr || *text == '\0') return true;
    char *end = nullptr;
    const unsigned long cpu = std::strtoul(text, &end, 10);
    if (end == text || *end != '\0') return false;
#if defined(_WIN32)
    if (cpu >= sizeof(DWORD_PTR) * CHAR_BIT) return false;
    return SetThreadAffinityMask(GetCurrentThread(), ((DWORD_PTR)1) << cpu) != 0;
#elif defined(__linux__)
    if (cpu >= CPU_SETSIZE) return false;
    cpu_set_t set;
    CPU_ZERO(&set);
    CPU_SET(cpu, &set);
    return sched_setaffinity(0, sizeof(set), &set) == 0;
#else
    (void)cpu;
    return false;
#endif
}

static int single_run(std::uint64_t iterations, unsigned rep)
{
    if (!pin_current_thread("MRING_BENCH_CPU")) return 10;
    std::vector<unsigned char> storage(static_cast<std::size_t>(capacity) * payload_bytes);
    std::vector<unsigned char> input(payload_bytes), output(payload_bytes);
    mring_t ring;
    fill_payload(input.data(), rep);
    if (mring_init(&ring, storage.data(), storage.size(), capacity, payload_bytes) != MRING_OK) return 1;
    const auto start = clock_type::now();
    for (std::uint64_t i = 0U; i < iterations; ++i) {
        if (mring_push(&ring, input.data()) != MRING_OK || mring_pop(&ring, output.data()) != MRING_OK) return 2;
        if (output != input) return 3;
    }
    const auto end = clock_type::now();
    const double ns = std::chrono::duration<double, std::nano>(end - start).count() / static_cast<double>(iterations * 2U);
    std::printf("%s,single_push_pop,%u,%llu,%zu,%u,%.3f,%.3f,%.3f,%zu\n", MRING_BENCH_LABEL, rep,
        static_cast<unsigned long long>(iterations * 2U), payload_bytes, capacity, ns,
        1.0e9 / ns, payload_bytes * 1.0e9 / ns, sizeof(ring));
    return 0;
}

static int concurrent_run(std::uint64_t iterations, unsigned rep)
{
    std::vector<unsigned char> storage(static_cast<std::size_t>(capacity) * payload_bytes);
    mring_t ring;
    std::atomic<bool> failed(false);
    if (mring_init(&ring, storage.data(), storage.size(), capacity, payload_bytes) != MRING_OK) return 1;
    const auto start = clock_type::now();
    std::thread producer([&]() {
        if (!pin_current_thread("MRING_BENCH_PRODUCER_CPU")) { failed.store(true); return; }
        std::vector<unsigned char> input(payload_bytes);
        for (std::uint64_t i = 0U; i < iterations && !failed.load(std::memory_order_relaxed); ++i) {
            fill_payload(input.data(), i);
            mring_err_t result;
            do { result = mring_push(&ring, input.data()); if (result == MRING_ERR_FULL) std::this_thread::yield(); }
            while (result == MRING_ERR_FULL && !failed.load(std::memory_order_relaxed));
            if (result != MRING_OK) failed.store(true, std::memory_order_relaxed);
        }
    });
    std::thread consumer([&]() {
        if (!pin_current_thread("MRING_BENCH_CONSUMER_CPU")) { failed.store(true); return; }
        std::vector<unsigned char> output(payload_bytes), expected_payload(payload_bytes);
        std::uint64_t expected = 0U;
        while (expected < iterations && !failed.load(std::memory_order_relaxed)) {
            const mring_err_t e = mring_pop(&ring, output.data());
            if (e == MRING_OK) {
                fill_payload(expected_payload.data(), expected);
                if (output != expected_payload) failed.store(true, std::memory_order_relaxed);
                ++expected;
            } else if (e != MRING_ERR_EMPTY) failed.store(true, std::memory_order_relaxed);
        }
    });
    producer.join();
    consumer.join();
    const auto end = clock_type::now();
    if (failed.load(std::memory_order_relaxed)) return 2;
    const double seconds = std::chrono::duration<double>(end - start).count();
    const double ops = static_cast<double>(iterations) / seconds;
    std::printf("%s,concurrent_saturated,%u,%llu,%zu,%u,%.3f,%.3f,%.3f,%zu\n", MRING_BENCH_LABEL, rep,
        static_cast<unsigned long long>(iterations), payload_bytes, capacity,
        seconds * 1.0e9 / static_cast<double>(iterations), ops, ops * payload_bytes, sizeof(ring));
    return 0;
}

static int batch_run(std::uint64_t iterations, unsigned rep)
{
    if (!pin_current_thread("MRING_BENCH_CPU")) return 10;
    std::vector<unsigned char> storage(static_cast<std::size_t>(capacity) * payload_bytes);
    std::vector<unsigned char> input(batch_size * payload_bytes), output(batch_size * payload_bytes);
    mring_t ring;
    std::size_t pushed = 0U;
    std::size_t popped = 0U;
    const std::uint64_t batches = iterations / batch_size;
    if (mring_init(&ring, storage.data(), storage.size(), capacity, payload_bytes) != MRING_OK) return 1;
    const auto start = clock_type::now();
    for (std::uint64_t i = 0U; i < batches; ++i) {
        for (std::size_t j = 0U; j < batch_size; ++j) fill_payload(&input[j * payload_bytes], rep * batch_size + j + i * batch_size);
        if (mring_push_many(&ring, input.data(), batch_size, &pushed) != MRING_OK || pushed != batch_size) return 2;
        if (mring_pop_many(&ring, output.data(), batch_size, &popped) != MRING_OK || popped != batch_size) return 3;
        if (output != input) return 4;
    }
    const auto end = clock_type::now();
    const std::uint64_t operations = batches * batch_size * 2U;
    const double ns = std::chrono::duration<double, std::nano>(end - start).count() / static_cast<double>(operations);
    std::printf("%s,batch%zu_push_pop,%u,%llu,%zu,%u,%.3f,%.3f,%.3f,%zu\n", MRING_BENCH_LABEL, batch_size, rep,
        static_cast<unsigned long long>(operations), payload_bytes, capacity, ns,
        1.0e9 / ns, payload_bytes * 1.0e9 / ns, sizeof(ring));
    return 0;
}

int main(int argc, char **argv)
{
    const std::uint64_t iterations = argc > 1 ? std::strtoull(argv[1], nullptr, 10) : iterations_default;
    const unsigned repetitions = argc > 2 ? static_cast<unsigned>(std::strtoul(argv[2], nullptr, 10)) : 15U;
    if (argc > 3) capacity = static_cast<std::uint32_t>(std::strtoul(argv[3], nullptr, 10));
    if (argc > 4) payload_bytes = static_cast<std::size_t>(std::strtoull(argv[4], nullptr, 10));
    if (argc > 5) batch_size = static_cast<std::size_t>(std::strtoull(argv[5], nullptr, 10));
    if (!capacity || (capacity & (capacity - 1U)) || !payload_bytes || !batch_size ||
        batch_size > capacity || iterations < batch_size || !repetitions) return 64;
    std::puts("implementation,workload,rep,operations,payload_bytes,capacity,ns_per_operation,operations_per_second,bytes_per_second,control_bytes");
    for (unsigned rep = 0U; rep < repetitions; ++rep) {
        if (single_run(iterations, rep) || concurrent_run(iterations, rep) || batch_run(iterations, rep)) return 1;
    }
    return 0;
}
