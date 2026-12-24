#!/bin/bash
# Container entrypoint for the DOOM 3 OpenCoop server.
#
# OpenCoop is a game DLL (opencoop/oc_game00.pk4 -> gamex86.dll), so this is
# the stock 1.3.1 DOOM3DED.exe with fs_game opencoop. It needs 1.3.1: the mod
# DLL calls the 1.3.1 engine interface.
#
# si_gameType oc_doom3 = the original campaign; the mod moves the server to
# the next campaign map when the players reach the exit, and back to
# game/mars_city1 after the last boss.
#
# UDP 27667, not 27666: that is the deathmatch server's port.
# fleet_coop_server.cfg (this directory) replaces the mod's own
# OpenCoop_Server.cfg, which is an INTERNET server (net_LanServer 0) on skill 4.
export WINEPREFIX="${WINEPREFIX:-/tmp/wp}"
export WINEDEBUG="${WINEDEBUG:--all}"
echo "[entry] DISPLAY=$DISPLAY"
wineboot -i
cd /game || exit 1
wine DOOM3DED.exe \
    +set net_serverDedicated 2 \
    +set net_port 27667 \
    +set fs_game opencoop \
    +set si_pure 0 \
    +set logFile 2 \
    +exec fleet_coop_server.cfg &
echo "[entry] wine pid $!"
wineserver -w
echo "[entry] wineserver -w returned $?"
