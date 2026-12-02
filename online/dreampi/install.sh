#!/bin/bash
# online/dreampi/install.sh -- Aether Online on a DreamPi. Run it from the folder it came in:
#   sudo bash install.sh            install or update (safe to run again)
#   sudo bash install.sh --dry-run  show what it would do, change nothing
# It adds: ~/aether-sbhelper/ (sbhelper.py and aether_service.py, which runs the helper and updates it hourly, never
# in a call or a game; see ../service/README.md), the service aether-sbhelper (starts at boot), and one
# [server:199469] block in netlink_config.ini (a dated backup is kept; an existing block is left alone). Then it
# restarts DreamPi so netlink.py reads the new block. uninstall.sh undoes all of it.
set -euo pipefail

DRY=0
[ "${1:-}" = "--dry-run" ] && DRY=1
[ "$DRY" = 1 ] || [ "$(id -u)" = 0 ] || { echo "run it with sudo: sudo bash $0" >&2; exit 1; }

HERE=$(cd "$(dirname "$0")" && pwd)
U=${AETHER_USER:-${SUDO_USER:-pi}}
[ "$U" = root ] && U=pi
HOME_U=${AETHER_HOME:-$(getent passwd "$U" | cut -d: -f6)}
DREAMPI=${AETHER_DREAMPI:-$HOME_U/dreampi}
DEST=$HOME_U/aether-sbhelper
UNITDIR=${AETHER_UNITDIR:-/etc/systemd/system}
UNIT=$UNITDIR/aether-sbhelper.service
CODE=199469
PORT=20069
STAMP=$(date +%Y%m%d-%H%M%S)
PY=${AETHER_PYTHON:-/usr/bin/python3}
CONFIG=${AETHER_CONFIG:-}
if [ -z "$CONFIG" ]; then
    CONFIG="$DREAMPI/netlink_config.ini"
    [ -f /boot/netlink_config.ini ] && CONFIG=/boot/netlink_config.ini   # netlink.py prefers /boot's copy
fi

say() { echo "aether-install: $*"; }
do_() { if [ "$DRY" = 1 ]; then say "would: $*"; else "$@"; fi; }

# beside install.sh, or where they are in the repo
SB=$HERE/sbhelper.py;        [ -f "$SB" ] || SB=$HERE/../sbhelper/sbhelper.py
SVC=$HERE/aether_service.py; [ -f "$SVC" ] || SVC=$HERE/../service/aether_service.py
[ -f "$SB" ] || { echo "sbhelper.py is missing next to install.sh" >&2; exit 1; }
[ -f "$SVC" ] || { echo "aether_service.py is missing next to install.sh" >&2; exit 1; }
[ -f "$DREAMPI/netlink.py" ] || { echo "no $DREAMPI/netlink.py: this does not look like a DreamPi with NetLink" >&2; exit 1; }
"$PY" -c 'import sys; sys.exit(sys.version_info < (3, 5))' || { echo "needs $PY 3.5 or newer" >&2; exit 1; }

# 1. the helper
do_ mkdir -p "$DEST"
do_ install -m 0644 "$SB" "$DEST/sbhelper.py"
do_ install -m 0644 "$SVC" "$DEST/aether_service.py"
[ "$DRY" = 1 ] || chown -R "$U:$U" "$DEST"
say "helper in $DEST"

# 2. the service (our own unit; DreamPi's service is not edited)
UNIT_TEXT="[Unit]
Description=Aether Online helper (dial code $CODE)
After=network-online.target
Wants=network-online.target

[Service]
User=$U
WorkingDirectory=$DEST
ExecStart=$PY -u $DEST/aether_service.py run -- --host 127.0.0.1 --port $PORT --udp-port $PORT --room 69 --web-port 0
Restart=on-failure
RestartSec=5

[Install]
WantedBy=multi-user.target
"
if [ "$DRY" = 1 ]; then say "would write $UNIT"; else printf '%s' "$UNIT_TEXT" > "$UNIT"; fi

# 3. the dial code: one [server:CODE] block, only if none is there
BLOCK="
[server:$CODE]
name = Aether Online
host = 127.0.0.1
port = $PORT
handler = transparent
"
if [ -f "$CONFIG" ] && grep -q "^\[server[:.]$CODE\]" "$CONFIG"; then
    say "$CONFIG already has a [server:$CODE] block: left as it is"
else
    if [ -f "$CONFIG" ]; then do_ cp -p "$CONFIG" "$CONFIG.bak-aether-$STAMP"; fi
    if [ "$DRY" = 1 ]; then say "would add [server:$CODE] -> 127.0.0.1:$PORT to $CONFIG"
    else printf '%s' "$BLOCK" >> "$CONFIG"; say "added [server:$CODE] -> 127.0.0.1:$PORT to $CONFIG (backup .bak-aether-$STAMP)"; fi
fi

# 4. start it, and let DreamPi read the new block
do_ systemctl daemon-reload
do_ systemctl enable --now aether-sbhelper.service
do_ systemctl restart aether-sbhelper.service
do_ systemctl restart dreampi.service
if [ "$DRY" = 0 ]; then
    sleep 3
    systemctl is-active --quiet aether-sbhelper && say "aether-sbhelper is running on 127.0.0.1:$PORT" \
        || { say "aether-sbhelper did not start: journalctl -u aether-sbhelper -n 30"; exit 1; }
fi
say "done. On the Saturn: Aether Online in the library."
