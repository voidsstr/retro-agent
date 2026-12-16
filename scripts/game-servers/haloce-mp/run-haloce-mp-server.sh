#!/usr/bin/env bash
# Halo CE multiplayer (slayer/CTF) dedicated server on the dev host - Wine in a
# container.  Same haloceded.exe + SAPP build as the co-op server next door, a
# different tree and a different port, so one does not disturb the other:
#
#   UDP 2302  haloce-coop-server  campaign co-op (Coop Evolved + Mimic)
#   UDP 2304  haloce-mp-server    the 19 stock multiplayer maps
#
# --net=host because Halo answers on its own UDP port and the LAN browser finds
# a server by broadcast.  stdin is a `sleep infinity` pipe: haloceded reads its
# console and exits on EOF.
#
# There are NO BOTS here, and that is not an omission.  No bot system exists for
# a Halo PC/CE dedicated server - SAPP has none, and the only AI that survives
# the network layer is the CAMPAIGN AI synced by Mimic, which is what the co-op
# server on 2302 serves.  See README.md.
set -euo pipefail
GAME_DIR="${GAME_DIR:-$HOME/haloce-mp-server}"
IMAGE="${IMAGE:-retro-wine:bookworm}"
NAME="${NAME:-hcempsrv}"
PORT="${PORT:-2304}"
docker rm -f "$NAME" >/dev/null 2>&1 || true
exec docker run --rm --init --name "$NAME" --net=host \
    -v "$GAME_DIR:/hce" -v haloce-mp-wineprefix:/wp \
    -e WINEDEBUG=-all -e WINEPREFIX=/wp \
    "$IMAGE" \
    bash -c 'cd /hce/game && (wineboot -i >/dev/null 2>&1 || true) && exec sleep infinity | wine haloceded.exe -path "Z:\\hce\\data" -exec "Z:\\hce\\data\\load.txt" -port '"$PORT"
