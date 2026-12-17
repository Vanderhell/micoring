# API Reference

Header: `#include "mring.h"`

## Initialization

```c
mring_err_t mring_init(
    mring_t *ring,
    void *storage,
    size_t storage_size,
    uint32_t capacity,
    size_t elem_size);
```

Validation includes null checks, power-of-two capacity, non-zero element size, multiplication
overflow, storage sufficiency, and ring/storage non-overlap.

## Concurrency

- Default mode: `MRING_CONCURRENCY_SINGLE_CONTEXT`
- Optional mode: `MRING_CONCURRENCY_SPSC_ATOMIC`
- Optional mode: `MRING_CONCURRENCY_SPSC_PADDED` (profile-specific ABI and alignment)
- Optional mode: `MRING_CONCURRENCY_SPSC_SHADOW` (profile-specific ABI)
- Optional mode: `MRING_CONCURRENCY_SPSC_PADDED_SHADOW` (profile-specific ABI and alignment)
- Generic `mring_count()` and `mring_free()` are snapshot queries, not synchronization primitives.

## Queries

All query functions return `mring_err_t` and write through output parameters:

- `mring_capacity`
- `mring_element_size`
- `mring_count`
- `mring_free`
- `mring_is_empty`
- `mring_is_full`

## Copy Operations

- `mring_push` copies `elem_size` bytes from caller memory before returning.
- `mring_pop` and `mring_peek` copy `elem_size` bytes to caller memory before returning.
- `mring_pop_many` supports discard mode with `elements == NULL`.
- Batch source and destination ranges must not overlap ring backing storage.
- Batch operations copy one accepted prefix in at most two contiguous spans and publish one new
  owner counter. `pushed`/`popped` reports the number transferred; a full/empty boundary is a
  successful partial result. A null pop destination discards that many elements.

## Overwrite

`mring_push_overwrite` is only supported in single-context builds. Atomic SPSC builds return
`MRING_ERR_UNSUPPORTED`.

## Typed Wrappers

`MRING_DEFINE_TYPED(prefix, type)` generates `prefix_push`, `prefix_pop`, and `prefix_peek`.
Wrappers check `mring_element_size(ring) == sizeof(type)` and return `MRING_ERR_TYPE` on mismatch.

## Reservation-based zero-copy API (ABI version 1)

Include `mring_zc.h`. The separate `mring_zc_t` control type preserves the existing `mring_t`
layout and copy API. It uses caller-owned storage and performs no allocation. Its concurrency
behavior follows the configured profile: single-context for the C99 default and SPSC for the four
atomic profiles. The control object must be allocated with its natural type alignment; padded
profiles require `MRING_CACHE_LINE_SIZE` alignment. Payload storage is byte-oriented and need only
be large enough for `capacity * elem_size` bytes.

Initialize with a nonzero caller epoch unique for the lifetime of every copied lease that could
still be presented:

```c
mring_zc_t ring;
mring_zc_lease_t lease;
unsigned char storage[16 * 32];
mring_zc_init(&ring, storage, sizeof storage, 16, 32, 1);
if (mring_zc_write_reserve(&ring, 4, false, &lease) == MRING_ZC_OK) {
    /* Generate payload bytes directly in lease.spans[0..lease.span_count). */
    mring_zc_write_commit(&ring, &lease, lease.count);
}
```

`mring_zc_write_reserve` and `mring_zc_read_reserve` take a maximum element count and a
`contiguous_only` flag. Success returns one or two ordered spans. Each span has a byte pointer,
element count, and byte length. Contiguous-only mode returns the contiguous prefix at the current
FIFO position; it never skips to a later physical slot. On failure, the output lease is unchanged.
Only one active lease per direction is allowed; producer and consumer leases may coexist.

`write_commit(n)` publishes exactly the first `n` reserved elements. The remainder is immediately
returned to free storage. `read_release(n)` consumes exactly the first `n`; the remainder stays
published for the next read lease. `n` must be nonzero and no larger than the lease. Use
cancellation for zero progress. Write cancellation publishes nothing even if reserved bytes were
modified. Read cancellation consumes nothing. Completing or cancelling a lease invalidates it;
every pointer in it must stop being accessed immediately. Duplicate and stale completion return
`MRING_ZC_ERR_STALE`; invalid size returns `MRING_ZC_ERR_SIZE`; an active lease on that side returns
`MRING_ZC_ERR_BUSY`; no data returns `MRING_ZC_ERR_EMPTY` or `MRING_ZC_ERR_FULL`. Failures do not
modify queue state or the lease output.

Zero-copy status values are `MRING_ZC_OK`, `MRING_ZC_ERR_NULL` (required pointer missing),
`MRING_ZC_ERR_INVALID` (capacity/configuration/overlap/invalid object), `MRING_ZC_ERR_FULL`,
`MRING_ZC_ERR_EMPTY`, `MRING_ZC_ERR_BUSY`, `MRING_ZC_ERR_STALE`, `MRING_ZC_ERR_SIZE` (zero or
out-of-range request/completion), `MRING_ZC_ERR_EXHAUSTED` (generation reached its non-wrapping
limit), and `MRING_ZC_ERR_ALIGNMENT` (padded control object is misaligned). A zero maximum reserve
count returns `MRING_ZC_ERR_SIZE`. Initialization/reset require a nonzero epoch; reset rejects
the current epoch and an active reservation. `mring_zc_err_str()` maps any status to a static
diagnostic string without allocating memory.

Leases are public C structs for stack allocation, but underscore-prefixed fields are opaque and
immutable. The 64-bit generation fails closed with `MRING_ZC_ERR_EXHAUSTED` instead of wrapping.
Reset requires external quiescence, no active lease, and a new nonzero epoch. The caller must never
reuse an epoch while stale copied handles from that ring address may still be submitted; a finite
token cannot reject an indefinitely retained handle after unlimited reinitializations. Logical
invalidation cannot revoke a pointer the caller continues to dereference.

The API exposes bytes, not typed objects. Use `memcpy` unless storage alignment, C effective type,
and C++ object lifetime have independently been established. Ordinary C atomics order CPU accesses
only; they do not clean/invalidate caches, translate DMA addresses, or synchronize devices. Do not
mix copy and reservation control objects over the same backing storage.
