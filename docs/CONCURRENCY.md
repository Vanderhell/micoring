# Concurrency model

## Profiles

- `single-context` is the C99 default. One execution context may access a ring at a time; users
  provide all serialization.
- `spsc-atomic` uses the compact `mring_t` layout and supports exactly one producer and one
  consumer.
- `spsc-padded` has the same operations but places producer and consumer counters on separately
  aligned cache lines. `MRING_CACHE_LINE_SIZE` is a power of two, at least 8 bytes for copy rings,
  defaults to 64, and is configurable through CMake. The padded zero-copy layout additionally
  requires at least 32 bytes to fit producer/consumer reservation metadata in each ownership line.
  `mring_init` checks that the ring object address meets
  the configured alignment. Payload storage has no alignment requirement because access is by
  `memcpy`/`memmove`.
- `spsc-shadow` adds producer-local `producer_cached_tail` and consumer-local
  `consumer_cached_head` values.
- `spsc-padded-shadow` combines padded owner state and those local shadow indexes. It uses the
  padded profile's layout and alignment requirements; the combined profile was added after the
  pinned saturated-throughput experiment documented in `PERFORMANCE.md`.

All SPSC profiles compile against generated `mring_config.h`. CMake exports
the numeric `MRING_CONFIG_ID` so a mismatched configured header fails compilation. Padded and
shadow profiles have distinct `mring_t` layouts and are ABI-incompatible with compact profiles;
the package must be used with its matching generated header.

## Publication and ownership

Only the producer writes `head`; only the consumer writes `tail`. SPSC builds use atomic accesses
for both counters, including owner-side relaxed loads. Producer payload writes precede a release
store of `head`; consumer acquire-loads `head` before reading published elements. Consumer payload
reads finish before a release store of `tail`; the producer acquire-loads `tail` before reusing
storage. GCC/Clang use their `__atomic` operations. MSVC uses Interlocked loads/stores, which are
stronger than the minimum ordering. User backends must supply atomic acquire-load and
release-store hooks; relaxed hooks are optional, otherwise the stronger hooks are used.

The implementation does not claim lock-free progress for all user or MSVC backends. It makes no
ISR-safety claim. Generic occupancy queries read counters independently and are not consistent
snapshots; run them only while quiescent or externally synchronized. `clear`, initialization,
overwrite, and test counter changes also require quiescence. Concurrent `peek` is supported only
as a consumer-owned operation; it must not race with another consumer calling pop.

## Reservation zero-copy API

`mring_zc_t` is a separate ABI version (`MRING_ZC_ABI_VERSION == 1`) and can use each of the five
configured profile strategies. It does not change `mring_t`. One producer may hold one write
reservation and one consumer may hold one read reservation concurrently. The producer owns its
reservation metadata; the consumer owns its metadata. Each side may query capacity and element size
while the ring configuration remains immutable. Reset requires external quiescence and no active
reservations.

For SPSC profiles, committing a write release-publishes the completed prefix of the reservation;
the consumer's acquire read of `head` makes payload writes visible. Releasing a read release-publishes
the completed prefix of consumer access; the producer acquires `tail` before reuse. Cancellation
advances neither position. A successful partial operation invalidates the entire lease; the
uncompleted suffix is not published/released and becomes available to a later reservation on the
same side. Shadow profiles use owner-local conservative remote indices and refresh them with acquire
loads on apparent empty/full. Padded profiles retain the counter ownership line separation and
require a correctly aligned control object. C atomics synchronize the two CPU contexts only; they
do not establish device/DMA visibility.

The caller must not access the reservation span after successful commit, release, or cancellation.
Only the designated owner side may reserve/complete each direction. Stale copied leases are rejected
by ring pointer, caller epoch, direction, start, size, active state, and a 64-bit generation. The
generation fails closed at exhaustion. Epochs must be nonzero and unique for as long as a stale
copied lease can be presented; a finite epoch cannot reject a stale lease forever if the caller
reuses the epoch. This validation cannot revoke a copied raw pointer retained by the caller.
Concurrent access to lease contents is outside the API contract.

## Shadow-index safety

The producer's cached tail can only lag the actual consumer tail. That makes calculated occupancy
conservative: it can report full too early, but cannot expose a slot that still contains unread
data. On apparent full, the producer acquire-refreshes `tail`, then retries the capacity check.
The consumer's cached head can only lag published producer progress. It may report empty early,
but it cannot authorize reading an unpublished element. On apparent empty, it acquire-refreshes
`head` before deciding. The caches are modified only by their owning context. Unsigned subtraction
supports counter rollover with the occupancy invariant `0 <= head - tail <= capacity`; capacity is
a power of two no greater than 2^31. Batches use the same checks and publish once after all bytes
have been copied.

## Verification

On 2026-12-16, MSVC 19.42 Release and GCC 16.1 Release passed concurrent stress workloads of
10,000,000 FIFO-checked transfers in the atomic, padded, shadow, and padded-shadow profiles.
ClangCL 19.1.5 Release also passed the padded-shadow stress run. The workload begins
at counter `0xffffffe0`, checks payload checksums, mixes single and batch operations, peeks from the
consumer, and then runs concurrent probes for capacities `1, 2, 4, 8, 16, 64, 256, 1024, 65536`
and payload sizes `1, 4, 8, 16, 32, 64, 256` bytes. Probes move 10,000 payloads per combination.
The randomized yield schedule uses the fixed seed `0xC001D00D`. This is empirical stress testing,
not a formal memory-model proof. GCC ThreadSanitizer ran against the actual concurrent profiles
in WSL Ubuntu; no weakly ordered physical hardware has run.
