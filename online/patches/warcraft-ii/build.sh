#!/usr/bin/env bash
# Builds build/lib.bin in R11's switchboard build image (SaturnSDK GCC; docker/Dockerfile of R11's switchboard).
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
MSYS_NO_PATHCONV=1 docker run --rm -v "$HERE:/workspace" -w /workspace "${SB_BUILD_IMAGE:-switchboard-build}" \
    make clean all
B="$HERE/build"
# No multiply and no MACH/MACL anywhere: Joe's glue may keep them across a call. Read from the compiler's own assembly
# (a disassembly also decodes literal pools as instructions).
if grep -E '^[[:space:]]+(mul|muls|mulu|dmuls|dmulu|mac)[.]|mac[hl]' "$B/lib.s"; then
    echo "build.sh: the library touches MACH/MACL" >&2
    exit 1
fi
if grep -E " U " "$B/lib.sym"; then
    echo "build.sh: undefined symbols" >&2
    exit 1
fi
grep -E " (_lib_table|_lib_fixed|_x_exchange|_image_end|_bss_end)$" "$B/lib.sym"
ls -l "$B/lib.bin"
