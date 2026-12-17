#include <assert.h>
#include <pthread.h>
#include <stdatomic.h>

static atomic_uint head;
static int slots[2] = {-1, -1};

static void *producer(void *unused)
{
    unsigned own = atomic_load_explicit(&head, memory_order_relaxed);
    (void)unused;
    /* A two-element write reservation, with only its first element committed. */
    slots[0] = 100;
    slots[1] = 101;
#ifdef BROKEN_PARTIAL_COMMIT
    atomic_store_explicit(&head, own + 2U, memory_order_release);
#else
    atomic_store_explicit(&head, own + 1U, memory_order_release);
#endif
    return 0;
}
static void *consumer(void *unused)
{
    unsigned published;
    (void)unused;
    published = atomic_load_explicit(&head, memory_order_acquire);
    if (published != 0U) assert(slots[0] == 100);
    /* The canceled/partial suffix must not enter the published range. */
    assert(published < 2U);
    return 0;
}
int main(void)
{
    pthread_t p, c; atomic_init(&head, 0U);
    assert(pthread_create(&p, 0, producer, 0) == 0);
    assert(pthread_create(&c, 0, consumer, 0) == 0);
    assert(pthread_join(p, 0) == 0); assert(pthread_join(c, 0) == 0); return 0;
}
