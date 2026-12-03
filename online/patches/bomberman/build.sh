#!/usr/bin/env bash
# Builds build/hook.bin (and hook.sym, which mkbomb.py reads) in R11's switchboard build image (SaturnSDK GCC).
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
MSYS_NO_PATHCONV=1 docker run --rm -v "$HERE:/workspace" -w /workspace "${SB_BUILD_IMAGE:-switchboard-build}" make clean all
grep -E " _(hook_getper|hook_step|S|hook_end|bss_end)$" "$HERE/build/hook.sym"
ls -l "$HERE/build/hook.bin"
