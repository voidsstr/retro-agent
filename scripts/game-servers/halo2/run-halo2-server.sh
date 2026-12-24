#!/usr/bin/env bash
# Halo 2 (Vista) RETAIL dedicated server on the dev host - Wine in a container.
#
# h2server.exe is Microsoft's own dedicated server, at the OCTOBER 2007 UPDATE
# build 1.00.00.11122 - and that build number is the whole story: Project
# Cartographer's xlive.dll reads the host process's version resource and, on
# anything else, prints "Project Cartographer loaded into unsupported game
# version, will now exit!" and quits. The retail 11081 server the disc ships
# CANNOT be used with Cartographer. See the README.
#
# Cartographer's xlive.dll replaces Games for Windows - LIVE, which never
# initialises under Wine (XLiveInitialize fails, and the exe reports that as
# the misleading "Another instance of the game or the server is already
# running."). With Cartographer the server signs in LOCALLY - no account and no
# internet are needed for a LAN server.
#
# It needs a DISPLAY (it creates a window), hence xvfb-run.
#
# --net=host: LAN discovery is a broadcast, and the server binds base_port
# (2000) plus the nine after it, as well as Halo 2's own UDP 23056.
set -euo pipefail
GAME_DIR="${GAME_DIR:-$HOME/halo2-server}"
IMAGE="${IMAGE:-retro-wine:bookworm}"
NAME="${NAME:-h2srv}"
docker rm -f "$NAME" >/dev/null 2>&1 || true
exec docker run --rm --init --name "$NAME" --net=host \
    -v "$GAME_DIR:/h" -v halo2-wineprefix:/wp \
    -e WINEDEBUG=-all -e WINEPREFIX=/wp \
    "$IMAGE" \
    bash -c "cd /h/game && (wineboot -i >/dev/null 2>&1 || true) && exec xvfb-run -a -s '-screen 0 1024x768x24' wine h2server.exe -lan -instance:1"
