#!/bin/bash
# glh148_1221 (2026-12-21, .243): Hexen II's MiniGL. The library's HexenII\VOODOO\OPENGL32.DLL is
# 332ee07b (Quake II 3.20's build), the same file GLQuake's VOODOO folder had; 1.48 (4cfb7da7) ran
# GLQuake 2.7 % (demo1) and 1.7 % (demo2) faster (glq148_1221). The same A/B on GLH2.EXE as
# "Play Hexen II - Voodoo.bat" runs it: 640x480x16, -heapsize 32768 -nocdaudio, its own sound;
# demo1 + demo2 per arm, interleaved w o n n o o n. "n" stages 1.48 as VOODOO\OPENGL32.DLL through
# glquake_win9x_bench.py --stage (the original kept outside the repo and put back after every arm);
# "o" runs the tree as GAMESYNC left it. Both over 3dfx's system Glide 2 3.02.02.
set -u
cd "$(git -C "$(dirname "$0")" rev-parse --show-toplevel)"
R=voodoo-cleanroom/voodoo2/results/glh148_1221
NEW=voodoo-cleanroom/voodoo2/out/minigl/mgl148.dll
[ "$(md5sum < $NEW | cut -c1-8)" = 4cfb7da7 ] || { echo "!!! $NEW is not 4cfb7da7"; exit 1; }
python3 scripts/fleet/deployhold.py hold 192.168.1.243 90 "Hexen II MiniGL A/B (voodoo2/plans/glh148_1221.sh)" || exit 1
trap 'python3 scripts/fleet/deployhold.py release 192.168.1.243' EXIT
for arm in w o n n o o n; do
  extra=(); exp="3Dfx Interactive Voodoo(tm)"
  if [ "$arm" != o ]; then extra=(--stage "OPENGL32.DLL=$NEW"); exp="3Dfx Interactive Voodoo^2(tm)"; fi
  echo "== $arm $(date +%H:%M:%S)"
  python3 scripts/benchmarks/glquake_win9x_bench.py --host 192.168.1.243 --basedir 'E:\GAMES\HexenII' --exe 'VOODOO\GLH2.EXE' --gamedir DATA1 --game-args='-heapsize 32768 -nocdaudio' \
    --matrix 640x480:demo1,demo2 --runs 1 --expect-renderer "$exp" --notes "glh148_1221 arm $arm" \
    --csv $R/results.csv "${extra[@]}" > $R/arm_$arm.$(date +%H%M%S).log 2>&1 || echo "!!! arm $arm rc=$?"
  grep -h '^{' $R/arm_$arm.*.log | tail -2 | python3 -c "
import json,sys
for l in sys.stdin:
    r=json.loads(l); print('  ', r.get('demo'), r.get('fps'), r.get('renderer'), r.get('error',''))"
done
echo "done $(date +%H:%M:%S)"
