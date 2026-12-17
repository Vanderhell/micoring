# Changelog

## 1.0.1

- Restored the production build to the C99 copy ring, the five existing
  single-context/SPSC profiles, bounded bulk operations, and optional
  zero-copy reservations.
- Removed out-of-scope concurrency and hardware-ownership modules from
  production targets, package exports, and CI. Their implementation, tests,
  reports, and raw evidence are retained in the verified local archive.
- Kept ESP32-S3 DMA usage as an isolated example over zero-copy reservations;
  it is not installed or linked by the portable library.

## Earlier work

- Added validated sized initialization, explicit status returns, CMake package
  exports, and C/C++ consumer coverage.
- Added SPSC Atomic, Padded, Shadow, and Padded+Shadow profiles while retaining
  the compact single-context profile.
- Added bounded two-span batch transfers and versioned zero-copy reservations
  with partial completion, cancellation, wrap handling, and stale-handle checks.
- Added profile-mismatch guards, concurrency verification, sanitizer coverage,
  and reproducible benchmark tooling. Historical raw results remain in the
  local preservation archive.
