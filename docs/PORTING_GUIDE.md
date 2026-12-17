# Porting guide

## Requirements

The default core requires C99, caller-owned control/payload storage, and no
runtime dependency. The four concurrent profiles use the supported compiler
atomic backend. GCC/Clang use compiler atomics; MSVC uses Interlocked
operations. Custom backends must provide the hooks in `mring_config.h` and
match the selected profile.

## Profiles

- `single-context`: one serialized execution context; portable C99 baseline.
- `spsc-atomic`: one producer and one consumer using the compact control type.
- `spsc-padded`: cache-line separation; align the object as documented.
- `spsc-shadow`: owner-local cached remote indexes.
- `spsc-padded-shadow`: combines padded control and shadow indexes.

Padded and shadow layouts are profile-specific ABI variants. Build consumers
with the generated configuration header exported by the matching CMake target.
No profile implies ISR safety or universal lock-free atomics.

## External DMA use

The portable library does not control hardware. A platform example may hold a
zero-copy lease while an external device owns the reserved bytes. The adapter
must validate addressability and alignment, perform cache/device synchronization,
retain ownership until confirmed completion or quiescence, then complete or
cancel the lease. A CPU atomic does not provide device synchronization.

## Cross compilation

Compile `src/mring.c` and optionally `src/mring_zc.c` as C99 for the target.
Check the selected atomic backend, control alignment, unresolved runtime helper
symbols, and final link map. Object compilation alone does not establish a
complete application link or hardware behavior.
