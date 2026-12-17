/*
 * Generated public configuration header for source-tree builds.
 * Install and build-tree consumers receive the configured variant.
 */

#ifndef MRING_CONFIG_H
#define MRING_CONFIG_H

#include <stdint.h>

#define MRING_CONCURRENCY_SINGLE_CONTEXT 1
#define MRING_CONCURRENCY_SPSC_ATOMIC 2
#define MRING_CONCURRENCY_SPSC_PADDED 3
#define MRING_CONCURRENCY_SPSC_SHADOW 4
#define MRING_CONCURRENCY_SPSC_PADDED_SHADOW 5

#if defined(MRING_CONFIG_ID) && (MRING_CONFIG_ID != MRING_CONCURRENCY_SINGLE_CONTEXT)
#error "micoring header and library concurrency configurations differ"
#endif

#if defined(MRING_CONCURRENCY_MODE) && (MRING_CONCURRENCY_MODE != MRING_CONCURRENCY_SINGLE_CONTEXT)
#error "MRING_CONCURRENCY_MODE must come from mring_config.h"
#endif
#undef MRING_CONCURRENCY_MODE
#define MRING_CONCURRENCY_MODE MRING_CONCURRENCY_SINGLE_CONTEXT
#define MRING_CACHE_LINE_SIZE 64

#ifndef MRING_HAVE_USER_ATOMICS
#define MRING_HAVE_USER_ATOMICS 0
#endif

#define MRING_STATIC_ASSERT(name, expr) typedef char mring_static_assert_##name[(expr) ? 1 : -1]

#if (MRING_CONCURRENCY_MODE < MRING_CONCURRENCY_SINGLE_CONTEXT) || \
    (MRING_CONCURRENCY_MODE > MRING_CONCURRENCY_SPSC_PADDED_SHADOW)
#error "Invalid MRING_CONCURRENCY_MODE"
#endif

#if MRING_HAVE_USER_ATOMICS
#if !defined(MRING_USER_ATOMIC_LOAD_ACQUIRE32) || !defined(MRING_USER_ATOMIC_STORE_RELEASE32)
#error "MRING_HAVE_USER_ATOMICS requires MRING_USER_ATOMIC_LOAD_ACQUIRE32 and MRING_USER_ATOMIC_STORE_RELEASE32"
#endif
#endif

#if (MRING_CONCURRENCY_MODE == MRING_CONCURRENCY_SPSC_PADDED) || \
    (MRING_CONCURRENCY_MODE == MRING_CONCURRENCY_SPSC_PADDED_SHADOW)
#if (MRING_CACHE_LINE_SIZE < 8) || ((MRING_CACHE_LINE_SIZE & (MRING_CACHE_LINE_SIZE - 1)) != 0)
#error "MRING_CACHE_LINE_SIZE must be a power of two and at least 8"
#endif
#endif

MRING_STATIC_ASSERT(concurrency_mode_width, sizeof(uint32_t) == 4U);

#endif /* MRING_CONFIG_H */
