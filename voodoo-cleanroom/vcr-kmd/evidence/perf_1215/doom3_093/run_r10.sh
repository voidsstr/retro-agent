#!/bin/bash
# ICD 0.1.93 r10 (def82204) = r8 + the DOT3 emit fix (r9) + cube faces stored right (fxddtex.c fxcm_store: a GL_RGB8 face was squashed into 3/4 of each row, its last quarter never written) +
# the cube kind counted (the r8 normalisation / one-colour shortcuts can now fire). r9: a palette DOT3 draw emits unit 0 st only, the normal map sampled at its own
# coordinates - r1..r8 sampled it at unit 1's light vector x a stale scale (the 0.1.93 audit). On .124,
# 4 chips no AA, 32-bit, after the 4x-AA round has ended: one clean boot (cfg 5 round reboots), r10 cells,
# then r8 reference cells in the same boot, then matched-frame shots r10 bump (vertex) / draw / default (unpaletted maps: the per-vertex term alone); finally r10 becomes the system ICD (the shots put back an older 0.1.93 build).
set -u
cd "$(git rev-parse --show-toplevel)"
D=voodoo-cleanroom/vcr-kmd/evidence/perf_1215/doom3_093
while pgrep -f "[a]a_lodbias/run.sh" >/dev/null; do sleep 20; done
V56K_CLEANROOM_ICD=$PWD/$D/opengl32_retail_v0.1.93_r10.dll \
  python3 scripts/benchmarks/v56k_aa_round.py --host 192.168.1.124 --cfg 5 --no-shots \
  --cell-timeout 2400 --cells-file $D/cells_r10.json --outdir $D/r10_cfg5 > $D/r10_cfg5.log 2>&1
V56K_CLEANROOM_ICD=$PWD/$D/opengl32_retail_v0.1.93_r8.dll \
  python3 scripts/benchmarks/v56k_aa_round.py --host 192.168.1.124 --cfg 5 --no-reboot --no-shots \
  --cell-timeout 2400 --cells-file $D/cells_r10_r8ref.json --outdir $D/r10_r8ref_cfg5 > $D/r10_r8ref_cfg5.log 2>&1
python3 $D/d3shots_093.py --tag r10_bump --icd opengl32_retail_v0.1.93_r10.dll \
  --cvar image_useNormalCompression=1 > $D/shots_r10.log 2>&1
python3 $D/d3shots_093.py --tag r10_draw --icd opengl32_retail_v0.1.93_r10.dll \
  --cvar image_useNormalCompression=1 --env RETROGL_DOT3=draw >> $D/shots_r10.log 2>&1
python3 $D/d3shots_093.py --tag r10_default --icd opengl32_retail_v0.1.93_r10.dll >> $D/shots_r10.log 2>&1
python3 - >> $D/shots_r10.log 2>&1 <<'PY'
import asyncio, sys
sys.path.insert(0, '.')
from client.retro_protocol import RetroConnection
SYS = r'C:\WINDOWS\system32\retroicd.dll'
async def m():
    c = RetroConnection('192.168.1.124', 9898)
    await c.connect('retro-agent-secret', timeout=15.0)
    b = open('voodoo-cleanroom/vcr-kmd/evidence/perf_1215/doom3_093/opengl32_retail_v0.1.93_r10.dll', 'rb').read()
    await c.send_command('UPLOAD ' + SYS, binary_payload=b)
    back = await c.command_binary('DOWNLOAD ' + SYS)
    print('system ICD = r10 (def82204)' if back == b else '!!! system ICD is NOT r10')
    await c.close()
asyncio.run(m())
PY
grep -h -E "\] +\[[0-9]+/[0-9]+\]|round done|!!!" $D/r10_cfg5.log $D/r10_r8ref_cfg5.log
cat $D/shots_r10.log
