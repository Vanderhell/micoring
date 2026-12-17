#include <assert.h>
#include <pthread.h>
#include <stdatomic.h>

static atomic_uint published;
static int payload;

static void *producer(void *unused)
{
    (void)unused;
    payload = 0x5a;
#ifdef BROKEN
    atomic_store_explicit(&published, 1U, memory_order_relaxed);
#else
    atomic_store_explicit(&published, 1U, memory_order_release);
#endif
    return 0;
}

static void *consumer(void *unused)
{
    unsigned seen;
    (void)unused;
    seen = atomic_load_explicit(&published, memory_order_acquire);
    if (seen == 1U)
        assert(payload == 0x5a);
    return 0;
}

int main(void)
{
    pthread_t p, c;
    atomic_init(&published, 0U);
    payload = 0;
    assert(pthread_create(&p, 0, producer, 0) == 0);
    assert(pthread_create(&c, 0, consumer, 0) == 0);
    assert(pthread_join(p, 0) == 0);
    assert(pthread_join(c, 0) == 0);
    return 0;
}
