#!/bin/bash
# office-bridge.sh - put an off-site retro box on the RETRO tailnet through this Mac.
#
# WHY THIS EXISTS. A retro box away from home (the HP ML350 G5 at the office,
# wired to a wifi extender) runs Windows XP, and Tailscale does not run on XP.
# So something on the same LAN has to carry it onto the tailnet: a Tailscale
# SUBNET ROUTER that advertises that one box. Here that is this Mac, and only
# while it is in the office - which is the only time the box needs to be on.
#
# WHY A SECOND tailscaled, AND WHY USERSPACE. This Mac's Tailscale app is
# logged into a DIFFERENT (work) tailnet, and the app can only be on one tailnet
# at a time. So the bridge runs its OWN tailscaled - own state dir, own socket,
# own UDP port - with --tun=userspace-networking:
#   * no utun device and no kernel routes, so it cannot disturb the app's tailnet;
#   * no root and no IP forwarding: netstack terminates each tailnet connection
#     on the Mac and opens a fresh one to the box, so the box sees the MAC as
#     its peer and needs no route back to 100.64.0.0/10 - nothing on the office
#     router changes.
# Every call to the CLI goes through ts(), which pins --socket. A bare
# `tailscale ...` would talk to the WORK tailnet's daemon instead - which is
# what tests/python/test_office_bridge.py guards.
#
# ONLY /32s ARE ADVERTISED. The office LAN is somebody else's network; the
# retro tailnet gets exactly the retro boxes named on the command line.
#
#   office-bridge.sh install                # build tailscale+tailscaled into the state dir
#   office-bridge.sh login                  # one-time: log the bridge into the RETRO tailnet
#   office-bridge.sh start <ip> [<ip>...]   # run the bridge, advertise <ip>/32
#   office-bridge.sh status                 # tailnet state + route approval + agent probe
#   office-bridge.sh stop                   # stop the bridge (login is kept)
#   office-bridge.sh logout                 # forget the retro-tailnet login
#   office-bridge.sh check-ip <ip>          # validate an address (used by tests)
set -euo pipefail

STATE="${OFFICE_BRIDGE_STATE:-$HOME/.retro-fleet/office-bridge}"
BIN="$STATE/bin"
SOCK="$STATE/tailscaled.sock"
PIDF="$STATE/tailscaled.pid"
LOG="$STATE/tailscaled.log"
TS_VERSION="${TS_VERSION:-v1.102.4}"
# 41641 is the Tailscale app's port; the bridge must not fight it for the socket.
TS_PORT="${OFFICE_BRIDGE_PORT:-41642}"
TS_HOSTNAME="${OFFICE_BRIDGE_HOSTNAME:-office-bridge}"
AGENT_PORT=9898

die() { echo "office-bridge: $*" >&2; exit 1; }
ts()  { "$BIN/tailscale" --socket="$SOCK" "$@"; }

# A private IPv4 address, one host. Refuses CIDRs, public addresses and junk.
check_ip() {
    local ip="$1" a b c d
    [[ "$ip" =~ ^([0-9]{1,3})\.([0-9]{1,3})\.([0-9]{1,3})\.([0-9]{1,3})$ ]] \
        || { echo "not a single IPv4 address: $ip" >&2; return 1; }
    a=${BASH_REMATCH[1]} b=${BASH_REMATCH[2]} c=${BASH_REMATCH[3]} d=${BASH_REMATCH[4]}
    for o in "$a" "$b" "$c" "$d"; do
        (( 10#$o <= 255 )) || { echo "octet out of range: $ip" >&2; return 1; }
    done
    if (( 10#$a == 10 )) || { (( 10#$a == 172 )) && (( 10#$b >= 16 && 10#$b <= 31 )); } \
       || { (( 10#$a == 192 )) && (( 10#$b == 168 )); }; then
        (( 10#$d != 0 && 10#$d != 255 )) || { echo "network/broadcast address: $ip" >&2; return 1; }
        return 0
    fi
    echo "not a private (RFC1918) address: $ip" >&2; return 1
}

running() { [[ -f "$PIDF" ]] && kill -0 "$(cat "$PIDF")" 2>/dev/null; }

# Go comes from go.dev, not Homebrew: brew on this Mac runs under Rosetta with
# Command Line Tools too old for macOS 15, and refuses every build without sudo.
# The tarball is checksum-verified against go.dev's own release index.
bootstrap_go() {
    local arch; arch=$(uname -m); [[ "$arch" == x86_64 ]] && arch=amd64
    local meta; meta=$(curl -fsSL 'https://go.dev/dl/?mode=json' | python3 -c '
import json, sys
f = [x for x in json.load(sys.stdin)[0]["files"]
     if x["os"] == "darwin" and x["arch"] == sys.argv[1] and x["kind"] == "archive"][0]
print(f["filename"], f["sha256"])' "$arch")
    local file=${meta% *} sum=${meta#* }
    curl -fsSL -o "$STATE/$file" "https://go.dev/dl/$file"
    [[ "$(shasum -a 256 "$STATE/$file" | cut -d' ' -f1)" == "$sum" ]] \
        || { rm -f "$STATE/$file"; die "checksum mismatch on $file"; }
    rm -rf "$STATE/go"; tar -xzf "$STATE/$file" -C "$STATE"; rm -f "$STATE/$file"
}

cmd_install() {
    mkdir -p "$BIN"
    local go; go=$(command -v go || true)
    if [[ -z "$go" ]]; then
        [[ -x "$STATE/go/bin/go" ]] || bootstrap_go
        go="$STATE/go/bin/go"
    fi
    # The module + build caches cost ~1 GB and this laptop's disk runs nearly
    # full; keep them in the bridge dir and drop them once the binaries exist.
    local tmp="$STATE/build"; mkdir -p "$tmp"
    GOBIN="$BIN" GOMODCACHE="$tmp/mod" GOCACHE="$tmp/cache" TMPDIR="$tmp" \
        "$go" install -trimpath "tailscale.com/cmd/tailscale@$TS_VERSION" \
                                "tailscale.com/cmd/tailscaled@$TS_VERSION"
    chmod -R u+w "$tmp"; rm -rf "$tmp"
    "$BIN/tailscale" version | head -1
}

start_daemon() {
    running && return 0
    [[ -x "$BIN/tailscaled" ]] || die "not installed - run: $0 install"
    mkdir -p "$STATE/state"
    nohup "$BIN/tailscaled" --tun=userspace-networking --no-logs-no-support \
        --statedir="$STATE/state" --socket="$SOCK" --port="$TS_PORT" \
        >>"$LOG" 2>&1 &
    echo $! >"$PIDF"
    # A laptop that idles to sleep drops the bridge mid-session; hold it awake
    # for exactly as long as tailscaled lives (-w), so stop needs no extra step.
    caffeinate -i -w "$(cat "$PIDF")" >/dev/null 2>&1 &
    for _ in $(seq 1 50); do [[ -S "$SOCK" ]] && return 0; sleep 0.2; done
    die "tailscaled did not come up - see $LOG"
}

cmd_start() {
    (( $# >= 1 )) || die "usage: $0 start <retro-box-ip> [<ip>...]"
    local routes="" ip
    for ip in "$@"; do check_ip "$ip" || exit 1; routes="${routes:+$routes,}$ip/32"; done
    start_daemon
    # First run prints a login URL: log in with the RETRO tailnet's account.
    ts up --hostname="$TS_HOSTNAME" --advertise-routes="$routes" \
          --accept-routes=false --accept-dns=false
    cmd_status
}

cmd_login() {
    start_daemon
    echo "Open the URL below and log in with the RETRO tailnet's account (not the work one)."
    ts up --hostname="$TS_HOSTNAME" --accept-routes=false --accept-dns=false
    cmd_status || true
}

cmd_status() {
    running || { echo "bridge: NOT RUNNING"; return 1; }
    echo "bridge: running (pid $(cat "$PIDF"), state $STATE)"
    ts status --json | python3 -c '
import json, sys
d = json.load(sys.stdin); s = d.get("Self") or {}
print("tailnet:", (d.get("CurrentTailnet") or {}).get("Name", "(not logged in)"), " state:", d.get("BackendState"))
print("this node:", s.get("HostName"), (s.get("TailscaleIPs") or ["-"])[0])
'
    local adv primary
    adv=$(ts debug prefs | python3 -c 'import json,sys; print(" ".join(json.load(sys.stdin).get("AdvertiseRoutes") or []))')
    primary=$(ts status --json | python3 -c 'import json,sys; print(" ".join((json.load(sys.stdin).get("Self") or {}).get("PrimaryRoutes") or []))')
    local r ip ok=0
    for r in $adv; do
        ip=${r%/32}
        # The Tailscale APP on this Mac accepts subnet routes by default. If it
        # is on the same tailnet it pulls the bridge's own route into a utun,
        # and the bridge's connection to the box loops back into the tailnet:
        # nothing reaches the box, from home or from here.
        if route -n get "$ip" 2>/dev/null | grep -q 'interface: utun'; then
            echo "  $r  LOOP: this Mac routes $ip into Tailscale - run: tailscale set --accept-routes=false"; ok=1; continue
        fi
        if [[ " $primary " == *" $r "* ]]; then state="APPROVED"; else
            state="NOT APPROVED - approve it in the retro tailnet admin console (Machines > $TS_HOSTNAME > Edit route settings)"; ok=1; fi
        if nc -z -G 2 "$ip" "$AGENT_PORT" 2>/dev/null; then agent="agent :$AGENT_PORT answers"; else
            agent="agent :$AGENT_PORT NOT answering from this Mac (box off, no NIC driver, agent not running, or XP firewall)"; ok=1; fi
        echo "  $r  route $state; $agent"
    done
    [[ -n "$adv" ]] || { echo "  no routes advertised"; ok=1; }
    return $ok
}

cmd_stop() {
    if running; then kill "$(cat "$PIDF")"; rm -f "$PIDF"; echo "bridge stopped (login kept)"
    else rm -f "$PIDF"; echo "bridge was not running"; fi
}

case "${1:-}" in
    install)  cmd_install ;;
    login)    cmd_login ;;
    start)    shift; cmd_start "$@" ;;
    status)   cmd_status ;;
    stop)     cmd_stop ;;
    logout)   start_daemon; ts logout; cmd_stop ;;
    check-ip) shift; check_ip "${1:-}" ;;
    *) sed -n '2,33p' "$0" | sed 's/^# \{0,1\}//'; exit 2 ;;
esac
