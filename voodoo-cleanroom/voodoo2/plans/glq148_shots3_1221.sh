#!/bin/bash
# glq148_shots3_1221 (2026-12-21, .243): glq148_shots2 with the game's clock fixed. shots2 showed a
# timedemo's frame N is not the same picture in two runs of ONE MiniGL (stock against stock: median
# 32,511 pixels): Quake interpolates entities by real frame time. +host_framerate 0.02 gives every
# frame the same game time, so frame N is the same moment in every run; +con_notifytime 0 hides
# the notify lines, which fade by real time. Sky and water still move by real time (GLQuake's
# EmitSkyPolys / EmitWaterPolys read realtime), so a residue there is expected in every pair.
set -u
cd "$(git -C "$(dirname "$0")" rev-parse --show-toplevel)"
R=voodoo-cleanroom/voodoo2/results/glq148_1221/shots3
S=$(python3 -c "print(','.join(map(str, list(range(195, 208)) + list(range(890, 911)))))")
python3 scripts/fleet/deployhold.py hold 192.168.1.243 40 "GLQuake MiniGL frames, control (voodoo2/plans/glq148_shots3_1221.sh)" || exit 1
trap 'python3 scripts/fleet/deployhold.py release 192.168.1.243' EXIT
for arm in stockA m148A stockB m148B; do
  extra=()
  case $arm in m148*) extra=(--minigl voodoo-cleanroom/voodoo2/out/minigl/mgl148.dll);; esac
  python3 voodoo-cleanroom/voodoo2/q1shots.py run --label $arm --out $R/$arm --shots "$S" --game-args "+host_framerate 0.02 +con_notifytime 0" "${extra[@]}" \
    > $R.$arm.log 2>&1 || { echo "!!! $arm failed"; tail -5 $R.$arm.log; exit 1; }
  echo "$arm $(grep -o '"timedemo": "[^"]*"' $R.$arm.log) $(date +%H:%M:%S)"
done
for pair in "stockA stockB" "m148A m148B" "stockA m148A" "stockB m148B"; do
  set -- $pair
  python3 voodoo-cleanroom/voodoo2/q1shots.py compare $R/$1 $R/$2 --window 6 > $R/cmp_$1_$2.json
  python3 -c "
import json; d=json.load(open('$R/cmp_$1_$2.json')); print('$1 vs $2', {k: d[k] for k in ('frames','median_px','max_px','max_frame','offsets')})"
done
echo "done $(date +%H:%M:%S)"
