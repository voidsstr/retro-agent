#!/usr/bin/env bash
# Far Cry dedicated server on the dev host - Wine in a container.
# --net=host is required: Far Cry answers on UDP 49001 and the fleet reaches it
# by direct address on the flat 192.168.1.0/24 subnet.
set -euo pipefail
GAME_DIR="${GAME_DIR:-$HOME/farcry-server}"
IMAGE="${IMAGE:-retro-wine:bookworm}"
NAME="${NAME:-fcsrv}"
docker rm -f "$NAME" >/dev/null 2>&1 || true
exec docker run --rm --init --name "$NAME" --net=host \
    -v "$GAME_DIR:/game" \
    -e WINEDEBUG=-all -e WINEPREFIX=/tmp/wp \
    -e FC_MAP="${FC_MAP:-mp_monkeybay}" \
    -e FC_GAMETYPE="${FC_GAMETYPE:-FFA}" \
    "$IMAGE" \
    bash -c "exec xvfb-run -a /game/_run/fc-entry.sh"
