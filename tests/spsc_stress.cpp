#include "mring.h"

#include <atomic>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <thread>
#include <vector>

static const std::uint32_t transfer_count = 10000000U;

struct payload {
    std::uint32_t sequence;
    std::uint32_t inverse;
    std::uint32_t check;
    std::uint32_t salt;
};

static payload make_payload(std::uint32_t n)
{
    payload p;
    p.sequence = n;
    p.inverse = ~n;
    p.check = n * 2654435761U;
    p.salt = n ^ 0xA5C31E27U;
    return p;
}

static bool valid(const payload& p, std::uint32_t expected)
{
    return p.sequence == expected && p.inverse == ~expected &&
        p.check == expected * 2654435761U && p.salt == (expected ^ 0xA5C31E27U);
}

static bool matrix_probe(std::uint32_t capacity, std::size_t elem_size)
{
    const std::uint32_t transfers = 10000U;
    std::vector<std::uint8_t> storage(static_cast<std::size_t>(capacity) * elem_size);
    mring_t ring;
    std::atomic<bool> failed(false);
    const auto deadline = std::chrono::steady_clock::now() + std::chrono::seconds(10);
    if (mring_init(&ring, storage.data(), storage.size(), capacity, elem_size) != MRING_OK) return false;
    std::thread producer([&]() {
        std::uint8_t bytes[256];
        for (std::uint32_t n = 0U; n < transfers && !failed.load(std::memory_order_relaxed); ++n) {
            for (std::size_t i = 0U; i < elem_size; ++i) bytes[i] = static_cast<std::uint8_t>((n * 7U) + i);
            while (mring_push(&ring, bytes) == MRING_ERR_FULL && !failed.load(std::memory_order_relaxed)) {
                if (std::chrono::steady_clock::now() > deadline) failed.store(true, std::memory_order_relaxed);
                std::this_thread::yield();
            }
        }
    });
    std::thread consumer([&]() {
        std::uint8_t bytes[256];
        for (std::uint32_t n = 0U; n < transfers && !failed.load(std::memory_order_relaxed); ++n) {
            mring_err_t e = MRING_ERR_EMPTY;
            while ((e = mring_pop(&ring, bytes)) == MRING_ERR_EMPTY && !failed.load(std::memory_order_relaxed)) {
                if (std::chrono::steady_clock::now() > deadline) failed.store(true, std::memory_order_relaxed);
                std::this_thread::yield();
            }
            if (e != MRING_OK) { failed.store(true, std::memory_order_relaxed); break; }
            for (std::size_t i = 0U; i < elem_size; ++i) {
                if (bytes[i] != static_cast<std::uint8_t>((n * 7U) + i)) failed.store(true, std::memory_order_relaxed);
            }
        }
    });
    producer.join();
    consumer.join();
    return !failed.load(std::memory_order_relaxed);
}

int main()
{
    const std::uint32_t capacity = 64U;
    payload storage[capacity];
    mring_t ring;
    std::atomic<bool> failed(false);
    std::atomic<bool> done(false);
    std::atomic<std::uint32_t> error_sequence(0U);
    mring_err_t init = mring_init(&ring, storage, sizeof(storage), capacity, sizeof(payload));
    if (init != MRING_OK) {
        std::fprintf(stderr, "mring_init failed: %s\n", mring_err_str(init));
        return 1;
    }
    if (mring_test_set_counters(&ring, 0xFFFFFFE0U, 0xFFFFFFE0U) != MRING_OK) {
        std::fprintf(stderr, "counter rollover setup failed\n");
        return 1;
    }

    std::thread producer([&]() {
        std::uint32_t next = 0U;
        std::uint32_t random = 0xC001D00DU;
        payload batch[8];
        while (next < transfer_count && !failed.load(std::memory_order_relaxed)) {
            random = random * 1664525U + 1013904223U;
            if ((random & 3U) == 0U) {
                std::size_t n = 0U;
                const std::size_t wanted = (next + 8U <= transfer_count) ? 8U : transfer_count - next;
                for (std::size_t i = 0U; i < wanted; ++i) batch[i] = make_payload(next + static_cast<std::uint32_t>(i));
                if (mring_push_many(&ring, batch, wanted, &n) != MRING_OK) {
                    failed.store(true, std::memory_order_relaxed);
                    error_sequence.store(next, std::memory_order_relaxed);
                } else {
                    next += static_cast<std::uint32_t>(n);
                }
            } else {
                payload p = make_payload(next);
                const mring_err_t e = mring_push(&ring, &p);
                if (e == MRING_OK) ++next;
                else if (e != MRING_ERR_FULL) {
                    failed.store(true, std::memory_order_relaxed);
                    error_sequence.store(next, std::memory_order_relaxed);
                }
            }
            if ((random & 0x1FFU) == 0U) std::this_thread::yield();
        }
        done.store(true, std::memory_order_release);
    });

    const auto deadline = std::chrono::steady_clock::now() + std::chrono::seconds(150);
    std::uint32_t expected = 0U;
    payload batch_out[8];
    while (expected < transfer_count && !failed.load(std::memory_order_relaxed) &&
        std::chrono::steady_clock::now() < deadline) {
        std::uint32_t peeked = 0U;
        payload front;
        if (mring_peek(&ring, &front) == MRING_OK) {
            if (!valid(front, expected)) {
                failed.store(true, std::memory_order_relaxed);
                error_sequence.store(expected, std::memory_order_relaxed);
                break;
            }
            ++peeked;
        }
        if (peeked && (expected % 4U == 0U)) {
            std::size_t n = 0U;
            if (mring_pop_many(&ring, batch_out, 4U, &n) != MRING_OK) {
                failed.store(true, std::memory_order_relaxed);
                error_sequence.store(expected, std::memory_order_relaxed);
                break;
            }
            for (std::size_t i = 0U; i < n; ++i, ++expected) {
                if (!valid(batch_out[i], expected)) {
                    failed.store(true, std::memory_order_relaxed);
                    error_sequence.store(expected, std::memory_order_relaxed);
                    break;
                }
            }
        } else {
            payload p;
            const mring_err_t e = mring_pop(&ring, &p);
            if (e == MRING_OK) {
                if (!valid(p, expected)) {
                    failed.store(true, std::memory_order_relaxed);
                    error_sequence.store(expected, std::memory_order_relaxed);
                } else ++expected;
            } else if (e != MRING_ERR_EMPTY) {
                failed.store(true, std::memory_order_relaxed);
                error_sequence.store(expected, std::memory_order_relaxed);
            }
        }
        if ((expected & 0x3FFU) == 0U) std::this_thread::yield();
    }
    if (std::chrono::steady_clock::now() >= deadline && expected < transfer_count)
        failed.store(true, std::memory_order_relaxed);
    producer.join();
    if (failed.load(std::memory_order_relaxed) || expected != transfer_count || !done.load(std::memory_order_acquire)) {
        std::fprintf(stderr, "SPSC stress failed: expected=%u/%u diagnostic_sequence=%u producer_done=%d\n",
            expected, transfer_count, error_sequence.load(std::memory_order_relaxed), done.load(std::memory_order_relaxed) ? 1 : 0);
        return 1;
    }
    const std::uint32_t capacities[] = { 1U, 2U, 4U, 8U, 16U, 64U, 256U, 1024U, 65536U };
    const std::size_t sizes[] = { 1U, 4U, 8U, 16U, 32U, 64U, 256U };
    for (std::size_t c = 0U; c < sizeof(capacities) / sizeof(capacities[0]); ++c) {
        for (std::size_t s = 0U; s < sizeof(sizes) / sizeof(sizes[0]); ++s) {
            if (!matrix_probe(capacities[c], sizes[s])) {
                std::fprintf(stderr, "matrix probe failed: capacity=%u element_size=%lu\n", capacities[c], static_cast<unsigned long>(sizes[s]));
                return 1;
            }
        }
    }
    if (mring_clear(&ring) != MRING_OK || mring_init(&ring, storage, sizeof(storage), capacity, sizeof(payload)) != MRING_OK) {
        std::fprintf(stderr, "quiescent clear/reinitialization failed\n");
        return 1;
    }
    {
        payload marker = make_payload(123U);
        payload result;
        if (mring_push(&ring, &marker) != MRING_OK || mring_pop(&ring, &result) != MRING_OK || !valid(result, 123U)) {
            std::fprintf(stderr, "quiescent post-reset transfer failed\n");
            return 1;
        }
    }
    std::printf("PASS SPSC FIFO/payload/peek/bulk: %u transfers\n", expected);
    return 0;
}
