#!/bin/bash
# install-pf.sh - ONE-TIME, needs sudo. Redirect the office box's SMB traffic for
# the home NAS (192.168.1.122:445/139) to share-relay.py on this Mac.
#
#   sudo scripts/office-bridge/install-pf.sh            # install + load now + at every boot
#   sudo scripts/office-bridge/install-pf.sh --remove   # take it all out again
#
# The rule matches ONLY sources on the office subnet. At home, 192.168.1.122 is
# the real NAS and this Mac's own traffic to it must never be intercepted, so a
# rule matching "any" source would be a hijack, not a convenience.
# It lives in a sub-anchor of Apple's own "com.apple/*" anchor point, so
# /etc/pf.conf is not edited. A LaunchDaemon reloads it at boot, because a pf
# reload empties sub-anchors.
set -euo pipefail
[[ $(id -u) -eq 0 ]] || { echo "run with sudo" >&2; exit 1; }

ANCHOR="com.apple/retro-office-share"
RULES=/etc/pf.anchors/retro-office-share
DAEMON=/Library/LaunchDaemons/com.retrofleet.office-share-pf.plist
NAS=192.168.1.122
OFFICE=192.168.4.0/22

if [[ "${1:-}" == "--remove" ]]; then
    launchctl bootout system/com.retrofleet.office-share-pf 2>/dev/null || true
    pfctl -a "$ANCHOR" -F all 2>/dev/null || true
    rm -f "$RULES" "$DAEMON"
    echo "removed"; exit 0
fi

cat >"$RULES" <<EOF
# retro office share relay - see scripts/office-bridge/install-pf.sh
rdr pass on en0 inet proto tcp from $OFFICE to $NAS port 445 -> (en0) port 14450
rdr pass on en0 inet proto tcp from $OFFICE to $NAS port 139 -> (en0) port 11390
EOF

cat >"$DAEMON" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key><string>com.retrofleet.office-share-pf</string>
    <key>ProgramArguments</key>
    <array><string>/bin/sh</string><string>-c</string>
      <string>/sbin/pfctl -E; /sbin/pfctl -a $ANCHOR -f $RULES</string></array>
    <key>RunAtLoad</key><true/>
</dict>
</plist>
EOF
plutil -lint "$DAEMON" >/dev/null

pfctl -nf "$RULES"                        # syntax check before loading anything
launchctl bootout system/com.retrofleet.office-share-pf 2>/dev/null || true
launchctl bootstrap system "$DAEMON"
sleep 1
echo "loaded rules:"; pfctl -a "$ANCHOR" -s nat 2>/dev/null
pfctl -s info 2>/dev/null | head -1
