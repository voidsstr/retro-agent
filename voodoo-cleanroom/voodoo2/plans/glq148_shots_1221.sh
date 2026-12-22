#!/bin/bash
# glq148_shots_1221 (2026-12-21, .243): the picture half of glq148_1221. GLQuake's demo1 through
# the library's MiniGL (332ee07b) and through 1.48 (4cfb7da7), our Glide 2 (79b8644c) beside the
# exe writing 15 frames per run; then the frames compared (q1shots.py compare).
set -u
cd "$(git -C "$(dirname "$0")" rev-parse --show-toplevel)"
R=voodoo-cleanroom/voodoo2/results/glq148_1221/shots
python3 scripts/fleet/deployhold.py hold 192.168.1.243 30 "GLQuake MiniGL frames (voodoo2/plans/glq148_shots_1221.sh)" || exit 1
trap 'python3 scripts/fleet/deployhold.py release 192.168.1.243' EXIT
python3 voodoo-cleanroom/voodoo2/q1shots.py run --label stock --out $R/stock || exit 1
python3 voodoo-cleanroom/voodoo2/q1shots.py run --label m148 --out $R/m148 \
    --minigl voodoo-cleanroom/voodoo2/out/minigl/mgl148.dll || exit 1
python3 voodoo-cleanroom/voodoo2/q1shots.py compare $R/stock $R/m148 > $R/compare.json
cat $R/compare.json | head -12
echo "done $(date +%H:%M:%S)"
