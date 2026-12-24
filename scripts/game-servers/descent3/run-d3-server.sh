#!/usr/bin/env bash
# Descent 3 dedicated server for the retro fleet, run on the DEV HOST under
# Wine inside a container.
#
# WHY A CONTAINER: this host has no Wine and installing one needs root.  The
# fleet already has the precedent - the Tribes 2 server is a container for the
# same class of reason (it needs a userland this host does not have).
#
# WHY WINE AT ALL: Descent 3's dedicated server is a Windows binary
# (main.exe -dedicated) and Outrage never shipped a Linux server for the retail
# game.  Hosting it here means a Descent 3 game does not cost a fleet box.
#
# --net=host is REQUIRED, not convenience: Descent 3 answers on TCP+UDP 2092 and
# the fleet finds servers by direct address on the flat 192.168.1.0/24 subnet.
#
# `wineserver -w` IS LOAD-BEARING.  `wine main.exe` for a windowed program
# RETURNS AS SOON AS THE PROCESS IS HANDED TO WINESERVER - it does not wait for
# the game.  A unit whose ExecStart was just `xvfb-run wine main.exe` therefore
# saw its command "succeed" in a second, tore the X server down and killed the
# game with it, while systemd still read `active (running)` because the docker
# client was alive.  That is this project's signature failure - the tool
# reported success - so the server is started in the background and
# `wineserver -w` blocks until every wine process has really exited.
set -euo pipefail
GAME_DIR="${GAME_DIR:-$HOME/descent3-server}"
IMAGE="${IMAGE:-retro-wine:bookworm}"
NAME="${NAME:-d3srv}"
CFG="${CFG:-Dedicated.cfg}"

docker rm -f "$NAME" >/dev/null 2>&1 || true
exec docker run --rm --init --name "$NAME" --net=host \
    -v "$GAME_DIR:/game" \
    -e WINEDEBUG=-all -e WINEPREFIX=/tmp/wp \
    -e CFG="$CFG" \
    "$IMAGE" \
    bash -c "exec xvfb-run -a /game/_run/entry.sh"
