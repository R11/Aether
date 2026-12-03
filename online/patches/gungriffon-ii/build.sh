#!/usr/bin/env bash
# Builds build/hook.bin in R11's switchboard build image (SaturnSDK GCC; docker/Dockerfile of R11's switchboard).
# ./build.sh debug: build/dbg/, the rig-only build (G5_DEBUG), never for a disc that ships.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
MSYS_NO_PATHCONV=1 docker run --rm -v "$HERE:/workspace" -w /workspace "${SB_BUILD_IMAGE:-switchboard-build}" \
    make ${1:+B=build/dbg EXTRA=-DG5_DEBUG} clean all
B="$HERE/build${1:+/dbg}"
grep -E " _(g5_record|g5_conn|g5_open|g5_xbattle|g5_xmenu|g5_xconfig|g5_pump|g5_vbl|g5|hook_end)$" "$B/hook.sym"
ls -l "$B/hook.bin"
