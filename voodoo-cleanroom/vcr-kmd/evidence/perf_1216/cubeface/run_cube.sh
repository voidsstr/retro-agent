#!/bin/bash
# ICD 0.1.94 cube track (fork retro3dfx-094-cube 21ecaae on 0.1.93 r10 26d6ee5, built 779a0d0a) on
# .124 - NOT RUN by the agent that wrote it (no hardware access); the lead runs it.
# RETROGL_CUBEMAP=face draws DOOM 3's skies and reflections on the card, face by face (each cube face
# also a hidden 2D texture, the face chosen per triangle, a triangle across faces split); unset/skip is
# 0.1.93's behaviour (those draws dropped before T&L). EVERY mode carries the four audit fixes of the
# cube path (a deleted cube is freed, a NULL-specified face gets storage, the base-level border read,
# a DOT3-state change raises the texture setup).
# First matched-frame captures of skip / face, then one clean-boot round A with this ICD (A-B-A-B at
# 640x480, A-B at 1024x768), then round B with the r10 ICD in the same boot (the skip arm must match
# it), then the box goes back to r10 as its system ICD. Stock DOOM3.exe, timedemo demo1 usecache, Low
# spec, cfg 5 (4 chips, no AA), 32-bit, image_useNormalCompression 1 (the r8/r10 settings).
# Design and what to look at: voodoo-cleanroom/docs/research/doom3-v5/impl-cubeface.md section 7.
# RETROGL_CUBEMAP is already in scripts/benchmarks/v56k_bench.py's ICD_ENV_PINS (unset unless a row
# sets it).
set -u
cd "$(git rev-parse --show-toplevel)"
D=voodoo-cleanroom/vcr-kmd/evidence/perf_1216/cubeface
R10=voodoo-cleanroom/vcr-kmd/evidence/perf_1215/doom3_093/opengl32_retail_v0.1.93_r10.dll
S=voodoo-cleanroom/vcr-kmd/evidence/perf_1215/doom3_093/d3shots_093.py
DLL=$PWD/$D/opengl32_retail_v0.1.94_cube.dll
python3 $S --tag cube_skip --icd "$DLL" --cvar image_useNormalCompression=1 > $D/shots.log 2>&1
python3 $S --tag cube_face --icd "$DLL" --cvar image_useNormalCompression=1 \
  --env RETROGL_CUBEMAP=face >> $D/shots.log 2>&1
V56K_CLEANROOM_ICD=$DLL \
  python3 scripts/benchmarks/v56k_aa_round.py --host 192.168.1.124 --cfg 5 --no-shots \
  --cell-timeout 2400 --cells-file $D/cells_cube.json --outdir $D/round_cfg5 > $D/round_cfg5.log 2>&1
V56K_CLEANROOM_ICD=$PWD/$R10 \
  python3 scripts/benchmarks/v56k_aa_round.py --host 192.168.1.124 --cfg 5 --no-reboot --no-shots \
  --cell-timeout 2400 --cells-file $D/cells_cube_r10ref.json --outdir $D/round_r10ref_cfg5 \
  > $D/round_r10ref_cfg5.log 2>&1
python3 - >> $D/shots.log 2>&1 <<'PY'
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
grep -h -E "\] +\[[0-9]+/[0-9]+\]|round done|!!!" $D/round_cfg5.log $D/round_r10ref_cfg5.log
cat $D/shots.log
grep -h -E "cubeface totals|doom3 totals" \
  voodoo-cleanroom/vcr-kmd/evidence/perf_1215/doom3_093/shots/cube_*_retrogl.log
