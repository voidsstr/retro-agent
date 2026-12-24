#!/usr/bin/env bash
# DOOM 3 OpenCoop campaign server on the dev host - Wine in a container.
# Same image and layout as ../doom3/run-d3d-server.sh; a separate tree
# (~/doom3-coop-server) whose base/*.pk4 are hard links to ~/doom3-server's,
# plus opencoop/ (OpenCoop 2.0 Alpha + the unofficial 2.3a patch).
set -euo pipefail
GAME_DIR="${GAME_DIR:-$HOME/doom3-coop-server}"
IMAGE="${IMAGE:-retro-wine:bookworm}"
NAME="${NAME:-d3coopsrv}"
docker rm -f "$NAME" >/dev/null 2>&1 || true
exec docker run --rm --init --name "$NAME" --net=host \
    -v "$GAME_DIR:/game" \
    -e WINEDEBUG=-all -e WINEPREFIX=/tmp/wp \
    "$IMAGE" \
    bash -c "exec xvfb-run -a /game/_run/entry.sh"
