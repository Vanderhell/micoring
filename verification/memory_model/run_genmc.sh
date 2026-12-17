#!/usr/bin/env bash
set -euo pipefail

root="$(cd "$(dirname "$0")" && pwd)"
results="$root/results"
mkdir -p "$results"
genmc="${GENMC:-/root/genmc-build/bin/genmc}"

run_positive() {
    local model="$1"
    "$genmc" --rc11 --disable-mm-detector -- -std=c11 "$root/$model.c" >"$results/$model.rc11.log" 2>&1
    grep -q 'No errors were detected' "$results/$model.rc11.log"
}

run_negative() {
    local model="$1" define="$2" name="$3"
    if "$genmc" --rc11 --disable-mm-detector -- -std=c11 "-D$define" "$root/$model.c" >"$results/$name.rc11.log" 2>&1; then
        echo "negative control unexpectedly passed: $name" >&2
        exit 1
    fi
    grep -q 'Non-atomic race' "$results/$name.rc11.log"
}

run_assertion_negative() {
    local model="$1" define="$2" name="$3"
    if "$genmc" --rc11 --disable-mm-detector -- -std=c11 "-D$define" "$root/$model.c" >"$results/$name.rc11.log" 2>&1; then
        echo "negative control unexpectedly passed: $name" >&2
        exit 1
    fi
    grep -Eq 'Assertion|assertion|assert' "$results/$name.rc11.log"
}

run_positive payload_publish
run_positive bulk_publish
run_positive shadow_reuse
run_negative payload_publish BROKEN payload_publish_broken
run_negative bulk_publish BROKEN bulk_publish_broken
run_negative shadow_reuse BROKEN_TAIL_PUBLISH shadow_tail_publish_broken
run_negative shadow_reuse BROKEN_TAIL_REFRESH shadow_tail_refresh_broken
run_positive zc_partial_commit
run_positive zc_cancel
run_positive zc_partial_release
run_assertion_negative zc_partial_commit BROKEN_PARTIAL_COMMIT zc_partial_commit_broken
run_assertion_negative zc_cancel BROKEN_CANCEL zc_cancel_broken
run_negative zc_partial_release BROKEN_PARTIAL_RELEASE zc_partial_release_broken
"$genmc" --version >"$results/tool-version.txt"
echo '6 positive and 7 negative RC11 models passed their expected outcomes.'
