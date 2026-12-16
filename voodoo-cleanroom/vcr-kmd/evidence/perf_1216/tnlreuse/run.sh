#!/bin/bash
# RETROGL_TNL_REUSE A/B on .124 (fork retro3dfx-094-reuse 573ce02 over 0.1.93 r8's 975be02, built
# 79ebc029, experimental 0.1.94 stamp): transformed positions kept across DOOM 3's passes over the same
# VBO range and transform. 4 chips no AA, 32-bit, one clean boot, A-B-A-B at 640x480 (bump ON,
# image_useNormalCompression 1), one pair at 1024x768, Quake III (locked arrays: never keyed - must be
# neutral). Then matched-frame captures reuse 0 / 1 (by eye: the runs drift a few frames).
set -u
cd "$(git rev-parse --show-toplevel)"
D=voodoo-cleanroom/vcr-kmd/evidence/perf_1216/tnlreuse
I=$PWD/$D/opengl32_retail_v0.1.94_tnlreuse_79ebc029.dll
V56K_CLEANROOM_ICD=$I python3 scripts/benchmarks/v56k_aa_round.py --host 192.168.1.124 --cfg 5 --no-shots \
  --cell-timeout 2400 --cells-file $D/cells.json --outdir $D/cfg5 > $D/cfg5.log 2>&1 || { echo "round failed rc=$?"; exit 1; }
S=voodoo-cleanroom/vcr-kmd/evidence/perf_1215/doom3_093
python3 $S/d3shots_093.py --tag reuse0 --icd $I --cvar image_useNormalCompression=1 > $D/shots.log 2>&1
python3 $S/d3shots_093.py --tag reuse1 --icd $I --cvar image_useNormalCompression=1 --env RETROGL_TNL_REUSE=1 >> $D/shots.log 2>&1
mkdir -p $D/shots && mv $S/shots/reuse0_* $S/shots/reuse1_* $D/shots/ 2>/dev/null
# leave the release ICD (0.1.93 r10) as the system ICD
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
grep -h -E "\] +\[[0-9]+/[0-9]+\]|round done|!!!" $D/cfg5.log
cat $D/shots.log
