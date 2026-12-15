#!/bin/bash
# Container entrypoint for the Call of Duty 2 dedicated server.
#
# WHY WINE: the staged fleet client is RETAIL 1.0 (the DVD image), and a client
# only joins a server of its own version. Infinity Ward's Linux servers are
# 1.2/1.3 builds and are not on the share, so CoD2MP_s.exe from the same retail
# tree - run with dedicated 2 (internet-listed is off below; 1 = LAN) - is the
# only binary guaranteed to speak the protocol our clients speak.
#
# `wine` returns as soon as wineserver owns the process - block on
# `wineserver -w` (the Descent 3 / Doom 3 lesson).
export WINEPREFIX="${WINEPREFIX:-/tmp/wp}"
export WINEDEBUG="${WINEDEBUG:--all}"
COD_PORT="${COD_PORT:-28960}"
echo "[entry] DISPLAY=$DISPLAY port=$COD_PORT"
wineboot -i
cd /game || exit 1
# CoD2 1.0 refuses to load any map until a PLAYER PROFILE is chosen - even
# dedicated: "Can't load a map without a player profile selected" (2026-12-15).
# It reads main/players/active.txt and keeps the profile in main/players/<name>/.
mkdir -p main/players/fleet
[ -s main/players/active.txt ] || printf 'fleet' > main/players/active.txt
# dedicated 1 = LAN server: no Activision key authorisation round-trip, which
# is what lets a LAN with no internet path still play.
wine CoD2MP_s.exe \
    +set dedicated 1 \
    +set net_port "$COD_PORT" \
    +exec server.cfg \
    +map_rotate &
echo "[entry] wine pid $!"
wineserver -w
echo "[entry] wineserver -w returned $?"
