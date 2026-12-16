#!/bin/bash
# online/service/uninstall.sh -- removes what install.sh added: the service, ~/aether-sbhelper/ and the
# [server:7926] / [server:199469] blocks of ours in a netlink_config.ini (the file is left as it was before them).
#   Linux: sudo bash uninstall.sh [--dry-run]      Mac: bash uninstall.sh [--dry-run]
set -euo pipefail

DRY=0
[ "${1:-}" = "--dry-run" ] && DRY=1
OS=$(uname)
PY=${AETHER_PYTHON:-$(command -v python3 || true)}
case "$OS" in
    Linux)
        [ "$DRY" = 1 ] || [ "$(id -u)" = 0 ] || { echo "run it with sudo: sudo bash $0" >&2; exit 1; }
        U=${AETHER_USER:-${SUDO_USER:-$(id -un)}}
        HOME_U=${AETHER_HOME:-$(getent passwd "$U" | cut -d: -f6)}
        UNIT=${AETHER_UNITDIR:-/etc/systemd/system}/aether-sbhelper.service ;;
    Darwin)
        HOME_U=${AETHER_HOME:-$HOME}
        PLIST=$HOME_U/Library/LaunchAgents/net.aether.sbhelper.plist ;;
    *) echo "$OS: use uninstall.ps1 on Windows" >&2; exit 1 ;;
esac
DEST=$HOME_U/aether-sbhelper

say() { echo "aether-uninstall: $*"; }
do_() { if [ "$DRY" = 1 ]; then say "would: $*"; else "$@"; fi; }

if [ "$OS" = Linux ]; then
    do_ systemctl disable --now aether-sbhelper.service || true
    do_ rm -f "$UNIT"
    if [ -f "$UNIT.d/hardening.conf" ]; then     # the helper's sandbox
        do_ rm -f "$UNIT.d/hardening.conf"
        [ "$DRY" = 1 ] || rmdir "$UNIT.d" 2>/dev/null || true
    fi
    do_ systemctl daemon-reload
else
    do_ launchctl bootout "gui/$(id -u)" "$PLIST" 2>/dev/null || do_ launchctl unload "$PLIST" 2>/dev/null || true
    do_ rm -f "$PLIST"
fi
if [ -f "$DEST/netlink-config.txt" ]; then
    CONFIG=$(cat "$DEST/netlink-config.txt")
    do_ "$PY" "$DEST/aether_service.py" remove-dial-code "$CONFIG"
fi
do_ rm -rf "$DEST"
say "done"
