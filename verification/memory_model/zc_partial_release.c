#include <assert.h>
#include <pthread.h>
#include <stdatomic.h>

static atomic_uint head;
static atomic_uint tail;
static int slot;
static void *consumer(void *unused)
{
    (void)unused;
    if (atomic_load_explicit(&head, memory_order_acquire) == 1U) {
        assert(slot == 9);
#ifdef BROKEN_PARTIAL_RELEASE
        atomic_store_explicit(&tail, 1U, memory_order_relaxed);
#else
        atomic_store_explicit(&tail, 1U, memory_order_release);
#endif
    }
    return 0;
}
static void *producer(void *unused)
{
    (void)unused;
    if (atomic_load_explicit(&tail, memory_order_acquire) == 1U) slot = 10;
    return 0;
}
int main(void)
{
    pthread_t p, c; atomic_init(&head, 1U); atomic_init(&tail, 0U); slot = 9;
    assert(pthread_create(&c, 0, consumer, 0) == 0);
    assert(pthread_create(&p, 0, producer, 0) == 0);
    assert(pthread_join(c, 0) == 0); assert(pthread_join(p, 0) == 0); return 0;
}
