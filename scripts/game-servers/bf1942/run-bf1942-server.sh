#!/usr/bin/env bash
# Battlefield 1942 v1.61 LAN dedicated server on the dev host - EA's own
# BF1942_w32ded.exe from the staged tree, Wine in a container.
#   UDP 14567  game traffic (game.serverPort)
#   UDP 22000  GameSpy LAN browse - what puts the server in a client's LAN tab
#   UDP 23000  GameSpy query
# --net=host: the LAN browser finds a server by broadcast. game.serverInternet
# is 0 (ServerSettings.con): the LAN backend, and no CD-key challenge.
# The server calls SetConsoleMode on its console and stops at "couldn't
# change console flags" with no tty, so it runs under script(1) for a pty,
# and under xvfb-run because it also opens a window.
set -euo pipefail
GAME_DIR="${GAME_DIR:-$HOME/bf1942-server}"
IMAGE="${IMAGE:-retro-wine:bookworm}"
NAME="${NAME:-bf1942srv}"
docker rm -f "$NAME" >/dev/null 2>&1 || true
exec docker run --rm --init --name "$NAME" --net=host \
    -v "$GAME_DIR:/bf" -v bf1942-wineprefix:/wp \
    -e WINEDEBUG=-all -e WINEPREFIX=/wp \
    "$IMAGE" \
    bash -c 'cd /bf/game && (wineboot -i >/dev/null 2>&1 || true) && exec script -qfec "xvfb-run -a -s \"-screen 0 1024x768x24\" wine BF1942_w32ded.exe +game bf1942 +restart 1 +dedicated 1" /dev/null'
