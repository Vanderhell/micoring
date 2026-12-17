#include <assert.h>
#include <pthread.h>
#include <stdatomic.h>

static atomic_uint head;
static int reserved_slot = -1;
static void *producer(void *unused)
{
    (void)unused;
    /* A write reservation may be dirtied, then canceled without publication. */
    reserved_slot = 77;
#ifdef BROKEN_CANCEL
    atomic_store_explicit(&head, 1U, memory_order_release);
#endif
    return 0;
}
static void *consumer(void *unused)
{
    unsigned published;
    (void)unused;
    published = atomic_load_explicit(&head, memory_order_acquire);
    if (published != 0U) assert(reserved_slot == -1);
    return 0;
}
int main(void)
{
    pthread_t p, c; atomic_init(&head, 0U);
    assert(pthread_create(&p, 0, producer, 0) == 0);
    assert(pthread_create(&c, 0, consumer, 0) == 0);
    assert(pthread_join(p, 0) == 0); assert(pthread_join(c, 0) == 0); return 0;
}
