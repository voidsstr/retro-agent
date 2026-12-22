#!/bin/bash
# glh148_shots_1221 (2026-12-21, .243): Hexen II's picture under Kingpin's MiniGL 1.48 against the
# tree's 332ee07b, by glq148_shots3_1221.sh's method. GLH2.EXE beside VOODOO\OPENGL32.DLL, demo2,
# the game's clock fixed (+host_framerate 0.02; +con_notifytime 0 would put the game line past
# COMMAND.COM's 127 characters, so notify lines may differ), each MiniGL run twice so the
# same-MiniGL pairs measure what a run-to-run difference looks like. Our Glide 2 (79b8644c) writes
# the frames (FX_V2_SHOT); q1shots.py stages it and the MiniGL under test for the run and puts the
# tree back. Hexen II ignores the console's quit, so every run is killed: GLRESET9.EXE hands the
# monitor back to the 2D card at the end.
set -u
cd "$(git -C "$(dirname "$0")" rev-parse --show-toplevel)"
R=voodoo-cleanroom/voodoo2/results/glh148_1221/shots_fixed
S=$(python3 -c "print(','.join(map(str, list(range(195, 208)) + list(range(890, 911)) + list(range(1500, 1511)))))")
python3 scripts/fleet/deployhold.py hold 192.168.1.243 45 "Hexen II MiniGL frames (voodoo2/plans/glh148_shots_1221.sh)" || exit 1
trap 'python3 scripts/fleet/deployhold.py release 192.168.1.243' EXIT
mkdir -p $R
for arm in stockA m148A stockB m148B; do
  extra=()
  case $arm in m148*) extra=(--minigl voodoo-cleanroom/voodoo2/out/minigl/mgl148.dll);; esac
  python3 voodoo-cleanroom/voodoo2/q1shots.py run --label $arm --out $R/$arm --shots "$S" \
    --basedir 'E:\GAMES\HexenII' --exe 'VOODOO\GLH2.EXE' --gamedir DATA1 --demo demo2 \
    "--game-args=-heapsize 32768 -nocdaudio +host_framerate 0.02" "${extra[@]}" \
    > $R.$arm.log 2>&1 || { echo "!!! $arm failed"; tail -5 $R.$arm.log; exit 1; }
  echo "$arm $(grep -o '"timedemo": "[^"]*"' $R.$arm.log) $(grep -o '"renderer": "[^"]*"' $R.$arm.log) $(date +%H:%M:%S)"
done
python3 - <<'PY'
import asyncio, sys
sys.path.insert(0, ".")
from client.retro_protocol import RetroConnection
async def main():
    c = RetroConnection("192.168.1.243", 9898)
    await c.connect("retro-agent-secret", timeout=15.0)
    try:
        await c.send_command("LAUNCH C:\\RETRO_AGENT\\GLRESET9.EXE")
        await asyncio.sleep(12)
        st, d = await c.send_command("DOWNLOAD C:\\RETRO_AGENT\\GLRESET.TXT")
        print("glreset:", d.decode("latin-1", "replace").strip()[:200])
    finally:
        await c.close()
asyncio.run(main())
PY
for pair in "stockA stockB" "m148A m148B" "stockA m148A" "stockB m148B"; do
  set -- $pair
  python3 voodoo-cleanroom/voodoo2/q1shots.py compare $R/$1 $R/$2 --window 6 > $R/cmp_$1_$2.json
  python3 -c "
import json; d=json.load(open('$R/cmp_$1_$2.json')); print('$1 vs $2', {k: d[k] for k in ('frames','median_px','max_px','max_frame','offsets') if k in d})"
done
echo "done $(date +%H:%M:%S)"
