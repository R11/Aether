#!/bin/bash
# online/dreampi/uninstall.sh -- removes what install.sh added (sudo bash uninstall.sh [--dry-run]): the service,
# ~/aether-sbhelper/ and the [server:199469] block (a dated backup of netlink_config.ini is kept), then restarts DreamPi.
set -euo pipefail

DRY=0
[ "${1:-}" = "--dry-run" ] && DRY=1
[ "$DRY" = 1 ] || [ "$(id -u)" = 0 ] || { echo "run it with sudo: sudo bash $0" >&2; exit 1; }

U=${AETHER_USER:-${SUDO_USER:-pi}}
[ "$U" = root ] && U=pi
HOME_U=${AETHER_HOME:-$(getent passwd "$U" | cut -d: -f6)}
DREAMPI=${AETHER_DREAMPI:-$HOME_U/dreampi}
DEST=$HOME_U/aether-sbhelper
UNITDIR=${AETHER_UNITDIR:-/etc/systemd/system}
CODE=199469
STAMP=$(date +%Y%m%d-%H%M%S)
CONFIG=${AETHER_CONFIG:-}
if [ -z "$CONFIG" ]; then
    CONFIG="$DREAMPI/netlink_config.ini"
    [ -f /boot/netlink_config.ini ] && CONFIG=/boot/netlink_config.ini
fi

say() { echo "aether-uninstall: $*"; }
do_() { if [ "$DRY" = 1 ]; then say "would: $*"; else "$@"; fi; }

do_ systemctl disable --now aether-sbhelper.service || true
do_ rm -f "$UNITDIR/aether-sbhelper.service"
do_ systemctl daemon-reload
do_ rm -rf "$DEST"

if [ -f "$CONFIG" ] && grep -q "^\[server[:.]$CODE\]" "$CONFIG"; then
    do_ cp -p "$CONFIG" "$CONFIG.bak-aether-$STAMP"
    # drop the [server:CODE] section: from its header to the next section header (or the end)
    if [ "$DRY" = 1 ]; then say "would remove [server:$CODE] from $CONFIG"
    else
        # blank lines are held until the next kept line, so the one install.sh put before the block goes too
        awk -v code="$CODE" '
            /^\[/ { skip = ($0 == "[server:" code "]" || $0 == "[server." code "]"); if (skip) { if (pend != "") gap = 1; pend = "" } }
            skip { next }
            /^[[:space:]]*$/ { pend = pend $0 "\n"; next }
            { if (gap && pend == "" && /^\[/) printf "\n"; gap = 0; printf "%s", pend; pend = ""; print }
            END { printf "%s", pend }' "$CONFIG.bak-aether-$STAMP" > "$CONFIG.tmp" && mv "$CONFIG.tmp" "$CONFIG"
        say "removed [server:$CODE] from $CONFIG (backup .bak-aether-$STAMP)"
    fi
fi
do_ systemctl restart dreampi.service
say "done"
