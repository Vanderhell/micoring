#include <algorithm>
#include <atomic>
#include <array>
#include <chrono>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <mutex>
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
#ifdef MRING_HAVE_BOOST
#include <boost/lockfree/spsc_queue.hpp>
#endif

static const std::uint32_t default_capacity = 1024U;
static const std::size_t max_payload = 256U;

static bool power_of_two(std::uint32_t n) { return n != 0U && (n & (n - 1U)) == 0U; }

static bool pin_current_thread(const char *variable)
{
    const char *text = std::getenv(variable);
    if (text == 0 || *text == '\0') return true;
    char *end = 0;
    const unsigned long cpu = std::strtoul(text, &end, 10);
    if (end == text || *end != '\0') return false;
#if defined(_WIN32)
    if (cpu >= sizeof(DWORD_PTR) * CHAR_BIT) return false;
    return SetThreadAffinityMask(GetCurrentThread(), (static_cast<DWORD_PTR>(1) << cpu)) != 0;
#elif defined(__linux__)
    if (cpu >= CPU_SETSIZE) return false;
    cpu_set_t set;
    CPU_ZERO(&set);
    CPU_SET(cpu, &set);
    return sched_setaffinity(0, sizeof(set), &set) == 0;
#else
    return false;
#endif
}

static void fill_item(unsigned char *dst, std::size_t bytes, std::uint64_t seq)
{
    for (std::size_t i = 0U; i < bytes; ++i)
        dst[i] = static_cast<unsigned char>((seq >> ((i % 8U) * 8U)) + i * 31U);
}

class AtomicSpsc {
public:
    AtomicSpsc(std::uint32_t cap, std::size_t size)
        : capacity(cap), mask(cap - 1U), elem_size(size), storage(static_cast<std::size_t>(cap) * size), head(0U), tail(0U) {}

    bool push(const unsigned char *in)
    {
        const std::uint32_t h = head.load(std::memory_order_relaxed);
        const std::uint32_t t = tail.load(std::memory_order_acquire);
        if (static_cast<std::uint32_t>(h - t) == capacity) return false;
        std::memcpy(&storage[static_cast<std::size_t>(h & mask) * elem_size], in, elem_size);
        head.store(h + 1U, std::memory_order_release);
        return true;
    }

    bool pop(unsigned char *out)
    {
        const std::uint32_t t = tail.load(std::memory_order_relaxed);
        const std::uint32_t h = head.load(std::memory_order_acquire);
        if (h == t) return false;
        std::memcpy(out, &storage[static_cast<std::size_t>(t & mask) * elem_size], elem_size);
        tail.store(t + 1U, std::memory_order_release);
        return true;
    }

    std::size_t push_many(const unsigned char *in, std::size_t count)
    {
        const std::uint32_t h = head.load(std::memory_order_relaxed);
        const std::uint32_t t = tail.load(std::memory_order_acquire);
        const std::size_t available = capacity - static_cast<std::uint32_t>(h - t);
        const std::size_t n = std::min(count, available);
        const std::size_t first = std::min(n, static_cast<std::size_t>(capacity - (h & mask)));
        std::memcpy(&storage[static_cast<std::size_t>(h & mask) * elem_size], in, first * elem_size);
        std::memcpy(storage.data(), in + first * elem_size, (n - first) * elem_size);
        head.store(h + static_cast<std::uint32_t>(n), std::memory_order_release);
        return n;
    }

    std::size_t pop_many(unsigned char *out, std::size_t count)
    {
        const std::uint32_t t = tail.load(std::memory_order_relaxed);
        const std::uint32_t h = head.load(std::memory_order_acquire);
        const std::size_t available = static_cast<std::uint32_t>(h - t);
        const std::size_t n = std::min(count, available);
        const std::size_t first = std::min(n, static_cast<std::size_t>(capacity - (t & mask)));
        std::memcpy(out, &storage[static_cast<std::size_t>(t & mask) * elem_size], first * elem_size);
        std::memcpy(out + first * elem_size, storage.data(), (n - first) * elem_size);
        tail.store(t + static_cast<std::uint32_t>(n), std::memory_order_release);
        return n;
    }

    std::size_t control_bytes() const { return sizeof(*this); }
private:
    std::uint32_t capacity, mask;
    std::size_t elem_size;
    std::vector<unsigned char> storage;
    std::atomic<std::uint32_t> head, tail;
};

class MutexQueue {
public:
    MutexQueue(std::uint32_t cap, std::size_t size)
        : capacity(cap), elem_size(size), storage(static_cast<std::size_t>(cap) * size), head(0U), tail(0U), count(0U) {}

    bool push(const unsigned char *in)
    {
        std::lock_guard<std::mutex> guard(lock);
        if (count == capacity) return false;
        std::memcpy(&storage[static_cast<std::size_t>(head) * elem_size], in, elem_size);
        head = (head + 1U) % capacity;
        ++count;
        return true;
    }

    bool pop(unsigned char *out)
    {
        std::lock_guard<std::mutex> guard(lock);
        if (count == 0U) return false;
        std::memcpy(out, &storage[static_cast<std::size_t>(tail) * elem_size], elem_size);
        tail = (tail + 1U) % capacity;
        --count;
        return true;
    }

    std::size_t push_many(const unsigned char *in, std::size_t n)
    {
        std::lock_guard<std::mutex> guard(lock);
        n = std::min(n, static_cast<std::size_t>(capacity - count));
        for (std::size_t i = 0U; i < n; ++i) {
            std::memcpy(&storage[static_cast<std::size_t>(head) * elem_size], in + i * elem_size, elem_size);
            head = (head + 1U) % capacity;
        }
        count += static_cast<std::uint32_t>(n);
        return n;
    }

    std::size_t pop_many(unsigned char *out, std::size_t n)
    {
        std::lock_guard<std::mutex> guard(lock);
        n = std::min(n, static_cast<std::size_t>(count));
        for (std::size_t i = 0U; i < n; ++i) {
            std::memcpy(out + i * elem_size, &storage[static_cast<std::size_t>(tail) * elem_size], elem_size);
            tail = (tail + 1U) % capacity;
        }
        count -= static_cast<std::uint32_t>(n);
        return n;
    }

    std::size_t control_bytes() const { return sizeof(*this); }
private:
    std::uint32_t capacity;
    std::size_t elem_size;
    std::vector<unsigned char> storage;
    std::uint32_t head, tail, count;
    std::mutex lock;
};

typedef std::chrono::steady_clock clock_type;

template<class Queue>
static int single(Queue &q, std::uint64_t iterations, unsigned rep, std::size_t bytes,
                  std::uint32_t cap, std::size_t batch, std::size_t control)
{
    if (!pin_current_thread("MRING_BENCH_CPU")) return 10;
    std::vector<unsigned char> in(bytes), out(bytes);
    const auto start = clock_type::now();
    for (std::uint64_t i = 0U; i < iterations; ++i) {
        fill_item(in.data(), bytes, i);
        if (!q.push(in.data()) || !q.pop(out.data()) || out != in) return 1;
    }
    const auto end = clock_type::now();
    const double ns = std::chrono::duration<double, std::nano>(end - start).count() / (iterations * 2.0);
    std::printf("%s,single_push_pop,%u,%llu,%zu,%u,%.3f,%.3f,%.3f,%zu\n", Queue::label(), rep,
        static_cast<unsigned long long>(iterations * 2U), bytes, cap, ns, 1.0e9 / ns,
        bytes * 1.0e9 / ns, control);
    (void)batch;
    return 0;
}

template<class Queue>
static int saturated(Queue &q, std::uint64_t iterations, unsigned rep, std::size_t bytes,
                     std::uint32_t cap, std::size_t control)
{
    std::atomic<bool> failed(false);
    const auto start = clock_type::now();
    std::thread producer([&]() {
        if (!pin_current_thread("MRING_BENCH_PRODUCER_CPU")) { failed.store(true); return; }
        std::vector<unsigned char> in(bytes);
        for (std::uint64_t i = 0U; i < iterations && !failed.load(std::memory_order_relaxed); ++i) {
            fill_item(in.data(), bytes, i);
            while (!q.push(in.data()) && !failed.load(std::memory_order_relaxed)) std::this_thread::yield();
        }
    });
    std::thread consumer([&]() {
        if (!pin_current_thread("MRING_BENCH_CONSUMER_CPU")) { failed.store(true); return; }
        std::vector<unsigned char> out(bytes), expected(bytes);
        for (std::uint64_t i = 0U; i < iterations && !failed.load(std::memory_order_relaxed); ++i) {
            while (!q.pop(out.data()) && !failed.load(std::memory_order_relaxed)) std::this_thread::yield();
            fill_item(expected.data(), bytes, i);
            if (out != expected) failed.store(true, std::memory_order_relaxed);
        }
    });
    producer.join();
    consumer.join();
    const auto end = clock_type::now();
    if (failed.load(std::memory_order_relaxed)) return 2;
    const double seconds = std::chrono::duration<double>(end - start).count();
    const double ops = static_cast<double>(iterations) / seconds;
    std::printf("%s,concurrent_saturated,%u,%llu,%zu,%u,%.3f,%.3f,%.3f,%zu\n", Queue::label(), rep,
        static_cast<unsigned long long>(iterations), bytes, cap,
        seconds * 1.0e9 / iterations, ops, ops * bytes, control);
    return 0;
}

template<class Queue>
static int batch(Queue &q, std::uint64_t iterations, unsigned rep, std::size_t bytes,
                 std::uint32_t cap, std::size_t batch_size, std::size_t control)
{
    if (!pin_current_thread("MRING_BENCH_CPU")) return 10;
    std::vector<unsigned char> in(batch_size * bytes), out(batch_size * bytes);
    const std::uint64_t rounds = iterations / batch_size;
    const auto start = clock_type::now();
    for (std::uint64_t r = 0U; r < rounds; ++r) {
        for (std::size_t i = 0U; i < batch_size; ++i) fill_item(&in[i * bytes], bytes, r * batch_size + i);
        if (q.push_many(in.data(), batch_size) != batch_size || q.pop_many(out.data(), batch_size) != batch_size || out != in) return 3;
    }
    const auto end = clock_type::now();
    const double ns = std::chrono::duration<double, std::nano>(end - start).count() / (rounds * batch_size * 2.0);
    std::printf("%s,batch%zu_push_pop,%u,%llu,%zu,%u,%.3f,%.3f,%.3f,%zu\n", Queue::label(), batch_size, rep,
        static_cast<unsigned long long>(rounds * batch_size * 2U), bytes, cap, ns,
        1.0e9 / ns, bytes * 1.0e9 / ns, control);
    return 0;
}

struct AtomicLabel : AtomicSpsc { using AtomicSpsc::AtomicSpsc; static const char *label() { return "conventional-acqrel"; } };
struct MutexLabel : MutexQueue { using MutexQueue::MutexQueue; static const char *label() { return "mutex"; } };

#ifdef MRING_HAVE_BOOST
template<std::size_t N>
struct BoostLabel {
    typedef std::array<unsigned char, N> Item;
    boost::lockfree::spsc_queue<Item> queue;
    explicit BoostLabel(std::uint32_t cap, std::size_t) : queue(cap) {}
    static const char *label() { return "boost-lockfree-spsc"; }
    bool push(const unsigned char *in) { Item x; std::memcpy(x.data(), in, N); return queue.push(x); }
    bool pop(unsigned char *out) { Item x; if (!queue.pop(x)) return false; std::memcpy(out, x.data(), N); return true; }
    std::size_t push_many(const unsigned char *in, std::size_t count)
    {
        std::array<Item, 64U> items;
        for (std::size_t i = 0U; i < count; ++i) std::memcpy(items[i].data(), in + i * N, N);
        return queue.push(items.data(), count);
    }
    std::size_t pop_many(unsigned char *out, std::size_t count)
    {
        std::array<Item, 64U> items;
        const std::size_t n = queue.pop(items.data(), count);
        for (std::size_t i = 0U; i < n; ++i) std::memcpy(out + i * N, items[i].data(), N);
        return n;
    }
    std::size_t control_bytes() const { return sizeof(*this); }
};
#endif

template<class Queue>
static int run(std::uint64_t iterations, unsigned reps, std::uint32_t cap, std::size_t bytes, std::size_t batch_size)
{
    for (unsigned rep = 0U; rep < reps; ++rep) {
        Queue q(cap, bytes);
        const std::size_t control = q.control_bytes();
        if (single(q, iterations, rep, bytes, cap, batch_size, control) ||
            saturated(q, iterations, rep, bytes, cap, control) ||
            batch(q, iterations, rep, bytes, cap, batch_size, control)) return 1;
    }
    return 0;
}

int main(int argc, char **argv)
{
    const std::uint64_t iterations = argc > 1 ? std::strtoull(argv[1], 0, 10) : 1000000ULL;
    const unsigned reps = argc > 2 ? static_cast<unsigned>(std::strtoul(argv[2], 0, 10)) : 15U;
    const std::uint32_t cap = argc > 3 ? static_cast<std::uint32_t>(std::strtoul(argv[3], 0, 10)) : default_capacity;
    const std::size_t bytes = argc > 4 ? static_cast<std::size_t>(std::strtoul(argv[4], 0, 10)) : 8U;
    const std::size_t batch_size = argc > 5 ? static_cast<std::size_t>(std::strtoul(argv[5], 0, 10)) : 8U;
    if (!power_of_two(cap) || bytes == 0U || bytes > max_payload || batch_size == 0U ||
        batch_size > cap || batch_size > 64U || iterations < batch_size) return 64;
    std::puts("implementation,workload,rep,operations,payload_bytes,capacity,ns_per_operation,operations_per_second,bytes_per_second,control_bytes");
    if (run<AtomicLabel>(iterations, reps, cap, bytes, batch_size)) return 1;
    if (run<MutexLabel>(iterations, reps, cap, bytes, batch_size)) return 1;
#ifdef MRING_HAVE_BOOST
    switch (bytes) {
        case 1U: return run<BoostLabel<1U> >(iterations, reps, cap, bytes, batch_size);
        case 8U: return run<BoostLabel<8U> >(iterations, reps, cap, bytes, batch_size);
        case 32U: return run<BoostLabel<32U> >(iterations, reps, cap, bytes, batch_size);
        case 64U: return run<BoostLabel<64U> >(iterations, reps, cap, bytes, batch_size);
        case 256U: return run<BoostLabel<256U> >(iterations, reps, cap, bytes, batch_size);
        default: break;
    }
#endif
    return 0;
}
