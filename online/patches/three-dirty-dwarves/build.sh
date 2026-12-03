#!/usr/bin/env bash
# Builds build/hook.bin in R11's switchboard build image (SaturnSDK GCC; docker/Dockerfile of R11's switchboard).
# ./build.sh debug: build/dbg/, the rig-only build (TDD3_DEBUG), never for a disc that ships.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
MSYS_NO_PATHCONV=1 docker run --rm -v "$HERE:/workspace" -w /workspace "${SB_BUILD_IMAGE:-switchboard-build}" \
    make ${1:+B=build/dbg EXTRA=-DTDD3_DEBUG} clean all
B="$HERE/build${1:+/dbg}"
grep -E " _(tdd_frame|tdd_vbl|tdd_parse|tdd_fsinit|tdd_bup_vec|tdd_ldexec|t_active|hook_end)$" "$B/hook.sym"
ls -l "$B/hook.bin"
