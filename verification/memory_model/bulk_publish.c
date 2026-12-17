#include <assert.h>
#include <pthread.h>
#include <stdatomic.h>

static atomic_uint head;
static int slots[2];

static void *producer(void *unused)
{
    (void)unused;
    slots[0] = 17;
    slots[1] = 23;
#ifdef BROKEN
    atomic_store_explicit(&head, 2U, memory_order_relaxed);
#else
    atomic_store_explicit(&head, 2U, memory_order_release);
#endif
    return 0;
}

static void *consumer(void *unused)
{
    unsigned published;
    (void)unused;
    published = atomic_load_explicit(&head, memory_order_acquire);
    if (published == 2U) {
        assert(slots[0] == 17);
        assert(slots[1] == 23);
    }
    return 0;
}

int main(void)
{
    pthread_t p, c;
    atomic_init(&head, 0U);
    slots[0] = slots[1] = 0;
    assert(pthread_create(&p, 0, producer, 0) == 0);
    assert(pthread_create(&c, 0, consumer, 0) == 0);
    assert(pthread_join(p, 0) == 0);
    assert(pthread_join(c, 0) == 0);
    return 0;
}
