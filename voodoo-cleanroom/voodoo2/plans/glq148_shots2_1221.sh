#!/bin/bash
# glq148_shots2_1221 (2026-12-21, .243): the control for glq148_shots_1221. Its two runs differed
# at frames 60-62 (the console's slide, which is real time) and 900-902 (a floor, with the ammo
# counter 52 against 53) - game state, not drawing, if the timedemo's frame N is not the same
# demo frame in every run. So each MiniGL runs TWICE over two contiguous windows: stock against
# stock is the noise floor, and the comparison searches +-6 frames.
set -u
cd "$(git -C "$(dirname "$0")" rev-parse --show-toplevel)"
R=voodoo-cleanroom/voodoo2/results/glq148_1221/shots2
S=$(python3 -c "print(','.join(map(str, list(range(195, 208)) + list(range(890, 911)))))")
python3 scripts/fleet/deployhold.py hold 192.168.1.243 40 "GLQuake MiniGL frames, control (voodoo2/plans/glq148_shots2_1221.sh)" || exit 1
trap 'python3 scripts/fleet/deployhold.py release 192.168.1.243' EXIT
for arm in stockA m148A stockB m148B; do
  extra=()
  case $arm in m148*) extra=(--minigl voodoo-cleanroom/voodoo2/out/minigl/mgl148.dll);; esac
  python3 voodoo-cleanroom/voodoo2/q1shots.py run --label $arm --out $R/$arm --shots "$S" "${extra[@]}" \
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
