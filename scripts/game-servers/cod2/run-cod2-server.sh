#!/usr/bin/env bash
# Call of Duty 2 dedicated server on the dev host - Wine in a container.
# --net=host: CoD2 answers on UDP 28960 and its LAN browser broadcasts there.
set -euo pipefail
GAME_DIR="${GAME_DIR:-$HOME/cod2-server}"
IMAGE="${IMAGE:-retro-wine:bookworm}"
NAME="${NAME:-cod2-server}"
docker rm -f "$NAME" >/dev/null 2>&1 || true
# rm -f can return before the name is free; a restart then dies "Conflict.
# The container name ... is already in use" (seen 2026-12-15). Wait for it.
for _ in $(seq 1 30); do
    docker inspect "$NAME" >/dev/null 2>&1 || break
    sleep 1
done
exec docker run --rm --init --name "$NAME" --net=host \
    -v "$GAME_DIR:/game" \
    -e WINEDEBUG=-all -e WINEPREFIX=/tmp/wp \
    -e COD_PORT="${COD_PORT:-28960}" \
    "$IMAGE" \
    bash -c "exec xvfb-run -a /game/_run/entry.sh"
