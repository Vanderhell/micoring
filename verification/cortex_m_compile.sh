#!/usr/bin/env bash
set -euo pipefail

repo="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
out_root="${1:-$repo/build-arm-cortex-m}"
mkdir -p "$out_root"

for mode in 1 2 3 4 5; do
    out="$out_root/profile-$mode"
    mkdir -p "$out"
    sed \
        -e "s/^#define MRING_CONCURRENCY_MODE MRING_CONCURRENCY_SINGLE_CONTEXT/#define MRING_CONCURRENCY_MODE $mode/" \
        -e "/^#define MRING_CACHE_LINE_SIZE 64/a #define MRING_PROFILE_CONFIG_ID $mode" \
        "$repo/include/mring_config.h" > "$out/mring_config.h"
    for source in mring mring_zc; do
        arm-none-eabi-gcc -std=c99 -mcpu=cortex-m4 -mthumb -ffreestanding \
            -Wall -Wextra -Wpedantic -I"$out" -I"$repo/include" \
            -c "$repo/src/$source.c" -o "$out/$source.o"
    done
    undefined="$(arm-none-eabi-nm -u "$out/mring.o" "$out/mring_zc.o")"
    if grep -Eq '__atomic|__sync_' <<<"$undefined"; then
        printf 'unexpected atomic runtime helper import in profile %s:\n%s\n' \
            "$mode" "$undefined" >&2
        exit 1
    fi
    printf 'profile %s: C99 Cortex-M4 objects passed; no atomic helper imports\n' "$mode"
    printf '%s\n' "$undefined" > "$out/undefined-symbols.txt"
done
