#!/usr/bin/env bash
# Build ~/doom3-coop-server from the 1.3.1 deathmatch server tree and the two
# OpenCoop downloads, then install the unit. Re-runnable.
#   OC20=<extracted opencoop2.0alpha.exe>/opencoop  UOP=<extracted opencoop_uopv23a.zip>/Patchfile
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
SRC="${SRC:-$HOME/doom3-server}"          # must already be 1.3.1
DST="${DST:-$HOME/doom3-coop-server}"
: "${OC20:?set OC20}" "${UOP:?set UOP}"
grep -aq "DOOM 1.3.1" "$SRC/DOOM3DED.exe" || { echo "FAIL: $SRC/DOOM3DED.exe is not 1.3.1" >&2; exit 1; }
mkdir -p "$DST/base" "$DST/opencoop" "$DST/_run"
cp -p "$SRC/DOOM3DED.exe" "$DST/"
for f in "$SRC"/base/*.pk4; do ln -f "$f" "$DST/base/"; done   # 1.5 GB shared, read-only use
cp -p "$SRC/base/doomkey" "$SRC/base/gamex86.dll" "$DST/base/"
cp -p "$OC20"/*.pk4 "$OC20"/readme.txt "$DST/opencoop/"
# The patch's oc_game00.pk4 REPLACES 2.0's. Its autoexec.cfg is deliberately
# NOT installed (forces 1080p, 4x MSAA, 2 GB texture settings).
for f in oc_pak04.pk4 oc_game00.pk4 ochw_mpack.pk4 occm_tsmv3a.pk4 occm_Insonmiav2.pk4 description.txt; do
    cp -p "$UOP/$f" "$DST/opencoop/"
done
cp "$here/fleet_coop_server.cfg" "$DST/opencoop/"
cp "$here/entry.sh" "$here/run-d3coop-server.sh" "$DST/_run/"
cp "$here/../units/doom3-coop-server.service" "$HOME/.config/systemd/user/"
systemctl --user daemon-reload
echo "installed; systemctl --user enable --now doom3-coop-server"
