#!/usr/bin/env bash
# Builds build/hook.bin in R11's switchboard build image (SaturnSDK GCC; docker/Dockerfile of R11's switchboard).
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
MSYS_NO_PATHCONV=1 docker run --rm -v "$HERE:/workspace" -w /workspace "${SB_BUILD_IMAGE:-switchboard-build}" \
    make clean all
grep -E " _(ker_early_init|ker_main_top|ker_dispatch|ker_synch|ker_vbl_isr|hook_end)$" "$HERE/build/hook.sym"
ls -l "$HERE/build/hook.bin"
