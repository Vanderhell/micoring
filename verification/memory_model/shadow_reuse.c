#include <assert.h>
#include <pthread.h>
#include <stdatomic.h>

static atomic_uint head;
static atomic_uint tail;
static int slot;

static void *consumer(void *unused)
{
    unsigned seen_head;
    (void)unused;
    seen_head = atomic_load_explicit(&head, memory_order_acquire);
    if (seen_head == 1U) {
        assert(slot == 41);
#ifdef BROKEN_TAIL_PUBLISH
        atomic_store_explicit(&tail, 1U, memory_order_relaxed);
#else
        atomic_store_explicit(&tail, 1U, memory_order_release);
#endif
    }
    return 0;
}

static void *producer(void *unused)
{
    unsigned own_head;
    unsigned cached_tail = 0U;
    unsigned refreshed_tail;
    (void)unused;

    /* This is an atomic owner-side relaxed read; only this thread advances head. */
    own_head = atomic_load_explicit(&head, memory_order_relaxed);
    if (own_head - cached_tail == 1U) {
#ifdef BROKEN_TAIL_REFRESH
        refreshed_tail = atomic_load_explicit(&tail, memory_order_relaxed);
#else
        refreshed_tail = atomic_load_explicit(&tail, memory_order_acquire);
#endif
        if (own_head - refreshed_tail < 1U) {
            slot = 42;
            atomic_store_explicit(&head, own_head + 1U, memory_order_release);
        }
    }
    return 0;
}

int main(void)
{
    pthread_t p, c;
    atomic_init(&head, 1U);
    atomic_init(&tail, 0U);
    slot = 41;
    assert(pthread_create(&c, 0, consumer, 0) == 0);
    assert(pthread_create(&p, 0, producer, 0) == 0);
    assert(pthread_join(c, 0) == 0);
    assert(pthread_join(p, 0) == 0);
    return 0;
}
