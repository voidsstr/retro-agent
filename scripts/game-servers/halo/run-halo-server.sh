#!/usr/bin/env bash
# Halo PC RETAIL dedicated server on the dev host - Wine in a container.
#
# haloded.exe is Gearbox/Microsoft's own 1.0.10 dedicated server (it was on the
# share at Files/tmp/halo-build/_patch/, which is why the server-matrix line
# "haloded.exe is not on the share" was wrong). It serves the RETAIL protocol,
# so the staged `Halo` title can join it - the two Halo Custom Edition servers
# on 2302/2304 cannot be joined by a retail client at all.
#
# It is a CONSOLE app that writes to a console it allocates itself, so under
# Wine with no terminal it prints NOTHING anywhere - not to stdout, not to a
# file, and it opens no window (a root capture on an Xvfb is black). Judge it
# by its GameSpy query answer and by `data/saved/`, never by its log.
#
# --net=host: Halo answers its GameSpy query on the game port and LAN discovery
# is a broadcast.
set -euo pipefail
GAME_DIR="${GAME_DIR:-$HOME/halo-server}"
IMAGE="${IMAGE:-retro-wine:bookworm}"
NAME="${NAME:-halosrv}"
PORT="${PORT:-2306}"
docker rm -f "$NAME" >/dev/null 2>&1 || true
exec docker run --rm --init --name "$NAME" --net=host \
    -v "$GAME_DIR:/h" -v halo-wineprefix:/wp \
    -e WINEDEBUG=-all -e WINEPREFIX=/wp \
    "$IMAGE" \
    bash -c "cd /h/game && (wineboot -i >/dev/null 2>&1 || true) && exec sleep infinity | wine haloded.exe -path 'Z:\\h\\data' -exec 'Z:\\h\\data\\init.txt' -port ${PORT}"
