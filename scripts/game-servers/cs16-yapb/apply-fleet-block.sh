#!/bin/sh
# apply-fleet-block.sh - put the committed YaPB fleet block into both CS 1.6
# servers' yapb.cfg (cs16-server and cs16-noblood).
#
# YaPB reads conf/yapb.cfg at start and the LAST value of a cvar wins, so every
# local setting lives in one block at the end of the file, starting at the
# "NSC fleet" marker. This script replaces that block (or appends it) with
# fleet-block.cfg, keeps a dated backup, and restarts nothing: run
#   systemctl --user restart cs16-server cs16-noblood
# afterwards (check for live players first: `python3 ../gameservers.py`).
#
# Fleet setting since 2026-11-14 (operator): 8 bots, Easy, no wall-banging.
set -eu
HERE=$(cd "$(dirname "$0")" && pwd)
BLOCK="$HERE/fleet-block.cfg"
for TREE in "$HOME/hlds-cs16" "$HOME/hlds-cs16-noblood"; do
    CFG="$TREE/cstrike/addons/yapb/conf/yapb.cfg"
    if [ ! -f "$CFG" ]; then
        echo "skip: $CFG not found (YaPB not installed in $TREE)" >&2
        continue
    fi
    cp -a "$CFG" "$CFG.bak.$(date +%Y%m%d%H%M%S)"
    TMP=$(mktemp)
    sed '/^\/\/ -* NSC fleet/,$d' "$CFG" > "$TMP"
    cat "$BLOCK" >> "$TMP"
    cat "$TMP" > "$CFG"
    rm -f "$TMP"
    grep -q '^yb_quota "8"' "$CFG" || { echo "FAILED: $CFG has no fleet block" >&2; exit 1; }
    echo "ok: $CFG"
done
