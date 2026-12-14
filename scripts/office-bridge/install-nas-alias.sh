#!/bin/bash
# install-nas-alias.sh - ONE-TIME, needs sudo. Give the office box the home NAS
# address (192.168.1.122) on this Mac while - and only while - the Mac is on the
# office subnet, so share-relay.py can take the box's SMB connections directly.
#
#   sudo scripts/office-bridge/install-nas-alias.sh            # install + run now + at every boot
#   sudo scripts/office-bridge/install-nas-alias.sh --remove   # take it all out again
#
# How the box reaches the share: its host route sends 192.168.1.122 to this
# Mac's office address (share-relay.py keeps that route). With the NAS address
# held as an en0 alias, those packets are addressed to THIS Mac, the kernel
# accepts them like any other, and share-relay.py (listening on *:445/*:139,
# serving only connections made TO 192.168.1.122 FROM the office subnet) carries
# them through the bridge's SOCKS5 port to the real NAS at home.
#
# Why not the pf redirect this replaces (measured 2026-12-14, Darwin 24.6):
#  - "rdr ... -> (en0) port 14450": pf matched and translated every SYN, the
#    stack never answered one, and the rule ALSO black-holed direct connections
#    from the box to <mac>:14450 (a plain listener there was unreachable while
#    one on 14451 answered; flushing the anchor made 14450 work at once).
#  - "-> 127.0.0.1 port 14450": translated (state 127.0.0.1:14450 <- NAS:445),
#    never answered, with or without IP forwarding.
#
# Why lo0 AND net.inet.ip.check_interface=0 (both measured the same day):
#  - On en0 the alias worked for the box but LOOPED: tailscaled treats every
#    address on a real interface as a "local route" that beats the home node's
#    advertised 192.168.1.122/32, so the relay's SOCKS dial for the NAS came
#    straight back to the relay ("refused 192.168.1.122 -> 192.168.1.122").
#    Loopback addresses are not local routes to it: on lo0 the dial goes home.
#  - check_interface is 1 on this Mac (strong host): a packet that arrived on
#    en0 is dropped if its destination is held only by lo0. So while in the
#    office the watcher sets it to 0, and puts back the value it found at
#    install time whenever it removes the alias.
#  Result: "dir \\192.168.1.122\files" on the box listed the home NAS.
#
# AT HOME 192.168.1.122 IS THE REAL NAS. lo0 never answers ARP, so the LAN is
# safe, but while the alias exists THIS Mac's own traffic to the NAS would go to
# itself. The watcher therefore removes it whenever en0's address is not on the
# office subnet - including when en0 has none (asleep, between networks) - and
# checks every 2 s.
set -euo pipefail
[[ $(id -u) -eq 0 ]] || { echo "run with sudo" >&2; exit 1; }

LABEL=com.retrofleet.office-nas-alias
DAEMON=/Library/LaunchDaemons/$LABEL.plist
DIR="/Library/Application Support/RetroFleet"     # root-owned: a root daemon must not run a user-writable script
WATCHER="$DIR/office-nas-alias.sh"
LOG=/var/log/retro-office-nas-alias.log
ORIG="$DIR/check_interface.orig"                  # the value to restore outside the office
NAS=192.168.1.122

# The pf redirect this replaces. Removed on install AND on --remove, together
# with the sysctls it set, so no half of it is left behind.
remove_old_pf() {
    launchctl bootout system/com.retrofleet.office-share-pf 2>/dev/null || true
    pfctl -a com.apple/retro-office-share -F all 2>/dev/null || true
    rm -f /etc/pf.anchors/retro-office-share /Library/LaunchDaemons/com.retrofleet.office-share-pf.plist
    sysctl -w net.inet.ip.forwarding=0 net.inet.ip.redirect=1 >/dev/null
}

if [[ "${1:-}" == "--remove" ]]; then
    launchctl bootout "system/$LABEL" 2>/dev/null || true
    ifconfig lo0 -alias "$NAS" 2>/dev/null || true
    ifconfig en0 -alias "$NAS" 2>/dev/null || true     # the first, looping, design
    if [[ -f "$ORIG" ]]; then sysctl -w net.inet.ip.check_interface="$(cat "$ORIG")" >/dev/null; fi
    rm -f "$DAEMON" "$WATCHER" "$ORIG"
    rmdir "$DIR" 2>/dev/null || true
    remove_old_pf
    echo "removed; check_interface=$(sysctl -n net.inet.ip.check_interface)"; exit 0
fi

remove_old_pf

install -d -o root -g wheel -m 755 "$DIR"
ifconfig en0 -alias "$NAS" 2>/dev/null || true     # the first, looping, design
# Record the strong-host setting once; a reinstall while in the office (watcher
# already set it to 0) must not record the 0.
[[ -f "$ORIG" ]] || sysctl -n net.inet.ip.check_interface >"$ORIG"
cat >"$WATCHER" <<'EOF'
#!/bin/sh
# Installed by scripts/office-bridge/install-nas-alias.sh - see that file.
NAS=192.168.1.122
ORIG="/Library/Application Support/RetroFleet/check_interface.orig"
log() { echo "$(date '+%Y-%m-%d %H:%M:%S') $*"; }
log "watcher started"
while :; do
    ip=$(/usr/sbin/ipconfig getifaddr en0 2>/dev/null)
    case "$ip" in
        192.168.4.*|192.168.5.*|192.168.6.*|192.168.7.*) office=1 ;;   # 192.168.4.0/22
        *) office=0 ;;
    esac
    if /sbin/ifconfig lo0 | grep -q "inet $NAS "; then has=1; else has=0; fi
    ci=$(/usr/sbin/sysctl -n net.inet.ip.check_interface)
    if [ "$office" = 1 ]; then
        [ "$ci" = 0 ] || { /usr/sbin/sysctl -w net.inet.ip.check_interface=0 >/dev/null && log "office ($ip): check_interface $ci -> 0"; }
        [ "$has" = 1 ] || { /sbin/ifconfig lo0 alias "$NAS" netmask 255.255.255.255 && log "office ($ip): alias $NAS on lo0 added"; }
    else
        [ "$has" = 0 ] || { /sbin/ifconfig lo0 -alias "$NAS" && log "not in the office (en0='$ip'): alias $NAS removed"; }
        want=$(cat "$ORIG" 2>/dev/null || echo 1)
        [ "$ci" = "$want" ] || { /usr/sbin/sysctl -w net.inet.ip.check_interface="$want" >/dev/null && log "not in the office: check_interface $ci -> $want"; }
    fi
    sleep 2
done
EOF
chown root:wheel "$WATCHER"; chmod 755 "$WATCHER"
sh -n "$WATCHER"

cat >"$DAEMON" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key><string>$LABEL</string>
    <key>ProgramArguments</key>
    <array><string>/bin/sh</string><string>$WATCHER</string></array>
    <key>RunAtLoad</key><true/>
    <key>KeepAlive</key><true/>
    <key>StandardOutPath</key><string>$LOG</string>
    <key>StandardErrorPath</key><string>$LOG</string>
</dict>
</plist>
EOF
plutil -lint "$DAEMON" >/dev/null

launchctl bootout "system/$LABEL" 2>/dev/null || true
launchctl bootstrap system "$DAEMON"
sleep 3
echo "watcher: $(launchctl print "system/$LABEL" 2>/dev/null | awk '/state =/{print $3; exit}')"
tail -2 "$LOG" 2>/dev/null || true
ifconfig lo0 | grep "inet "
sysctl net.inet.ip.check_interface net.inet.ip.forwarding
