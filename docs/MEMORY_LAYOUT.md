# Memory layout and ABI

## Compact profiles

`single-context` and `spsc-atomic` preserve the baseline `mring_t`: pointer, two `size_t` values,
capacity, mask, head, and tail. On the tested 64-bit Windows ABI, `sizeof(mring_t)` is 40 bytes.
The single-context profile has no added cache metadata or cache-line padding. `spsc-atomic` also
keeps this compact layout.

## Optimized profiles

`spsc-shadow` adds two 32-bit owner-local cached indexes; its control structure is larger than the
compact ABI. `spsc-padded` separates each owner counter and cache into an independently aligned
line and is substantially larger. `spsc-padded-shadow` uses the same padded control layout and
adds no further structure bytes beyond padded. The reported MSVC x64 sizes are atomic 40 bytes,
shadow 48 bytes, padded 192 bytes, and padded-shadow 192 bytes, with a 64-byte configured line.
It requires the caller to allocate `mring_t` at
`MRING_CACHE_LINE_SIZE` alignment. Ordinary declarations inherit the type's alignment; manually
packed or byte-buffer-placed ring objects are invalid. `mring_init` checks the object address and
returns `MRING_ERR_INVALID` if it is misaligned.

The generated config header and `MRING_CONFIG_ID` propagated by the CMake target protect normal
build-tree and installed-package consumers from profile mismatch. Padded and shadow are explicit
ABI variants and cannot be mixed with a library built for another profile. The compact profiles
retain the original layout.

## Backing store and payload

The caller supplies at least `capacity * elem_size` bytes. Initialization checks multiplication
overflow, capacity constraints, and overlap between control object and backing store. Payload
storage need not be aligned because the API copies object representations; callers remain
responsible for interpreting bytes as valid values. Batch input/output ranges may not overlap the
backing store. Batch input and output buffers are copied as bytes and are not retained.

There is no dynamic allocation, hidden payload memory, or mandatory dependency in the core. At
baseline and current compact builds, the 64-bit Windows control size is 40 bytes. Padded and
shadow sizes vary with pointer width, compiler ABI, and configured line size; run
`sizeof(mring_t)` under the target configuration to obtain the target-specific value.

## Linked footprint comparison

`benchmarks/footprint/measure.py` builds and runs the same C99 consumer against
the exact `a6f91ee` source and each current profile. The measured host was
MinGW-w64 GCC 16.1 x64; flags were `-Os -ffunction-sections -fdata-sections`
and `--gc-sections`. The consumer uses one ring of capacity 64, 16-byte
elements (1,024 payload bytes), a 40-byte input/output buffer, and validates a
push/pop. It prints `sizeof` values; the linker map and executable are under
the ignored `build-footprint/` directory. It links the C runtime for `printf`
and standard `memcpy`/`memmove`; those are measurement/application dependencies,
not extra micoring packages.

| Consumer | `mring_t` | Static ring payload | Linked text | Data + BSS | Total reported image |
| --- | ---: | ---: | ---: | ---: | ---: |
| Historical `a6f91ee` | 40 B | 1,024 B | 18,608 B | 1,668 B | 20,276 B |
| Current Single-context | 40 B | 1,024 B | 18,836 B | 1,668 B | 20,504 B |
| Current Atomic | 40 B | 1,024 B | 18,588 B | 1,668 B | 20,256 B |
| Current Padded | 192 B | 1,024 B | 18,620 B | 1,796 B | 20,416 B |
| Current Shadow | 48 B | 1,024 B | 18,684 B | 1,668 B | 20,352 B |
| Current Padded+Shadow | 192 B | 1,024 B | 18,700 B | 1,796 B | 20,496 B |

The current Single-context linked image is 228 bytes larger than the historical
consumer under this toolchain and application. That difference is measured,
not attributed to one specific code change. Control and backing-storage RAM
are unchanged for compact Single-context/Atomic; Padded adds 152 control
bytes, and Shadow adds 8 bytes.

The same consumer was then built with an actual zero-copy reservation call,
one separate 64-element ring, 1,024 bytes of additional payload storage, and a
96-byte lease held in static storage to make its RAM cost visible:

| Profile | Zero-copy control | Lease | Added payload | Added image data | Additional linked text |
| --- | ---: | ---: | ---: | ---: | ---: |
| Single-context | 128 B | 96 B | 1,024 B | 1,248 B | 2,848 B |
| Atomic | 128 B | 96 B | 1,024 B | 1,248 B | 2,848 B |
| Padded | 320 B | 96 B | 1,024 B | 1,472 B | 2,928 B |
| Shadow | 136 B | 96 B | 1,024 B | 1,280 B | 2,912 B |
| Padded+Shadow | 320 B | 96 B | 1,024 B | 1,472 B | 2,992 B |

The lease may instead occupy caller stack space; that changes static RAM into
stack usage, not the total storage requirement. Most importantly, copy-only
linked consumers contained no `mring_zc_*` symbols and had the same `data`,
`bss`, and payload storage as the zero-copy-disabled build for their profile.
Thus the separate source module adds no linked code or static data unless its
API is referenced. These numbers describe this Windows GCC executable and
small consumer, not universal code sizes or a final embedded linker image.
"Added image data" includes inter-section alignment in this particular linker
layout; the exact object requirements are the control, lease, and payload
columns.

## Reservation control and spans

The v1 zero-copy API uses a separate `mring_zc_t` plus a caller-owned `mring_zc_lease_t` output
object. On the tested x64 MSVC ABI the control sizes are 128 bytes for single-context and Atomic,
136 bytes for Shadow, and 320 bytes for Padded and Padded + Shadow. These include the reservation
state and 64-bit generations. A lease holds at most two spans; its ABI-specific stack size can be
queried with `sizeof(mring_zc_lease_t)`. A lease is caller stack state, not queue capacity, and it
does not allocate memory. The corresponding
compact copy ring remains 40 bytes and is unaffected by this extension.

On the physical 32-bit ESP32-S3/Xtensa ABI with a 64-byte configured line, measured zero-copy
control sizes were 104 bytes for single-context and Atomic, 112 bytes for Shadow, and 256 bytes
for Padded and Padded + Shadow. The copy-ring controls measured 28 bytes (compact) and 192 bytes
(padded). These target-specific sizes differ from x64 because pointer and `size_t` widths and
alignment differ; they are recorded in the per-profile UART logs.

Storage must contain at least `capacity * elem_size` bytes without overflow and must not overlap
the control object. Padded control objects must meet `MRING_CACHE_LINE_SIZE` alignment. Span byte
lengths are checked products bounded by the validated storage size; spans are byte-oriented and
the library does not establish C/C++ typed-object lifetime or effective type. Applications that
cast span pointers to typed pointers must independently ensure the storage alignment, object
lifetime, and type rules are valid. Initialization/reset and all control state are CPU-owned; the
API does not make C atomic operations a device memory barrier.
