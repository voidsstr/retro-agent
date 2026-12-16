#!/usr/bin/env bash
# Build ~/haloce-mp-server from the co-op server's engine + the staged library's
# stock multiplayer maps, and install the stock gametype variants.  Idempotent:
# it never overwrites a file that is already there.
#
# Run it on the dev host after a rebuild, then:
#   cp scripts/game-servers/haloce-mp/load.txt      ~/haloce-mp-server/data/load.txt
#   cp scripts/game-servers/haloce-mp/sapp-init.txt ~/haloce-mp-server/data/sapp/init.txt
#   cp scripts/game-servers/haloce-mp/run-haloce-mp-server.sh ~/haloce-mp-server/_run/
#   systemctl --user enable --now haloce-mp-server
set -euo pipefail
SRC="${SRC:-$HOME/haloce-server}"
DST="${DST:-$HOME/haloce-mp-server}"
LIB="${LIB:-/mnt/retro-share/Files/Games-Library/HaloCE/maps}"
MAPS="bitmaps sounds loc ui beavercreek bloodgulch boardingaction carousel
      chillout damnation dangercanyon deathisland gephyrophobia hangemhigh
      icefields infinity longest prisoner putput ratrace sidewinder timberland
      wizard"

mkdir -p "$DST/game/maps" "$DST/data/sapp" "$DST/data/savegames" "$DST/_run"
for f in haloceded.exe msvcr71.dll strings.dll strings-retail.dll \
         sapp.dll sappinj.dll cache.hac; do
    [ -f "$DST/game/$f" ] || cp "$SRC/game/$f" "$DST/game/"
done
for d in sapp lua; do
    [ -d "$DST/game/$d" ] || cp -r "$SRC/game/$d" "$DST/game/"
done
for m in $MAPS; do
    [ -f "$DST/game/maps/$m.map" ] || cp "$LIB/$m.map" "$DST/game/maps/"
done
[ -d "$DST/data/saved" ] || cp -r "$SRC/data/saved" "$DST/data/"

# Every stock gametype, from Halo CE's default playlist into the profile's
# savegames, verbatim and under the name the file gives itself.  sv_mapcycle_add
# resolves a gametype HERE; with none installed it silently adds nothing.
python3 - "$DST" <<'PY'
import os, shutil, sys
dst = sys.argv[1]
src = os.path.join(dst, 'data', 'saved', 'playlists', 'default_playlist')
out = os.path.join(dst, 'data', 'savegames')
n = 0
for slot in sorted(os.listdir(src)):
    f = os.path.join(src, slot, 'blam.lst')
    if not os.path.isfile(f):
        continue
    name = open(f, 'rb').read(40).decode('utf-16-le').split('\0')[0].strip()
    if not name:
        continue
    d = os.path.join(out, name)
    os.makedirs(d, exist_ok=True)
    t = os.path.join(d, 'blam.lst')
    if not os.path.exists(t):
        shutil.copyfile(f, t)
    n += 1
print('%d gametype variant(s) installed' % n)
PY
echo "staged: $(ls "$DST/game/maps" | wc -l) map file(s)"
