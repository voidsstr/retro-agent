#!/bin/bash
# glq148_1221 (2026-12-21, .243): GLQuake's MiniGL. The library's Quake1\VOODOO\OPENGL32.DLL is
# 332ee07b (Quake II 3.20's build); Kingpin's 1.48 (4cfb7da7) ran Quake II 4.3 % faster with sound
# off and 1.2 % with it. Here the same swap under GLQuake, as Q1V640.BAT runs it (640x480x16, its
# default sound), demo1 + demo2 per arm, interleaved w o n n o o n. "n" stages 1.48 as
# VOODOO\OPENGL32.DLL through glquake_win9x_bench.py --stage (the original is kept outside the repo
# and put back after every arm); "o" runs the tree as GAMESYNC left it. Both over 3dfx's system
# Glide 2 3.02.02 - GLQuake has no game-local Glide.
set -u
cd "$(git -C "$(dirname "$0")" rev-parse --show-toplevel)"
R=voodoo-cleanroom/voodoo2/results/glq148_1221
NEW=voodoo-cleanroom/voodoo2/out/minigl/mgl148.dll
[ "$(md5sum < $NEW | cut -c1-8)" = 4cfb7da7 ] || { echo "!!! $NEW is not 4cfb7da7"; exit 1; }
python3 scripts/fleet/deployhold.py hold 192.168.1.243 90 "GLQuake MiniGL A/B (voodoo2/plans/glq148_1221.sh)" || exit 1
trap 'python3 scripts/fleet/deployhold.py release 192.168.1.243' EXIT
for arm in w o n n o o n; do
  extra=(); exp="3Dfx Interactive Voodoo(tm)"
  if [ "$arm" != o ]; then extra=(--stage "OPENGL32.DLL=$NEW"); exp="3Dfx Interactive Voodoo^2(tm)"; fi
  echo "== $arm $(date +%H:%M:%S)"
  python3 scripts/benchmarks/glquake_win9x_bench.py --host 192.168.1.243 --basedir 'E:\GAMES\Quake1' \
    --matrix 640x480:demo1,demo2 --runs 1 --expect-renderer "$exp" --notes "glq148_1221 arm $arm" \
    --csv $R/results.csv "${extra[@]}" > $R/arm_$arm.$(date +%H%M%S).log 2>&1 || echo "!!! arm $arm rc=$?"
  grep -h '^{' $R/arm_$arm.*.log | tail -2 | python3 -c "
import json,sys
for l in sys.stdin:
    r=json.loads(l); print('  ', r.get('demo'), r.get('fps'), r.get('renderer'), r.get('error',''))"
done
echo "done $(date +%H:%M:%S)"
