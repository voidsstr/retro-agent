#!/bin/bash
# ICD 0.1.95 on .124, unattended, in the boot the novbo arm just used (cfg 5, no AA; the 0.1.94 VBO
# A/B meant to run between them changed to the wrong worktree and ran nothing - run_vbo_ab.out). Started by the box queue once run_095.READY holds the md5 of the final 0.1.95 DLL.
#  1. the d3sky viewpoints (spots.json, all five), two arms with the defaults:
#       skip95     RETROGL_VBO unset = doom3, so DOOM 3 is not offered vertex buffers
#       face95     the same with RETROGL_CUBEMAP=face - the sky the capture is for
#     delta1 stalled on 0.1.94 with vertex buffers off: XP's 10-minute screensaver had come up
#     over DOOM 3 while the map loaded (shots/facenv_screen_0226_screensaver.png); the capture
#     tool now keeps the box awake, so delta1 is back in the list
#  2. skip95vbo: RETROGL_VBO=1 - vertex buffers offered as in 0.1.94, so DOOM 3's colour pointer
#     runs past the lighting cache and the guard is what stands between it and a fault; the four
#     viewpoints without delta1 (spots_nodelta.json) - both crashes of 0.1.94 were among them
#  3. timedemo cells: 0.1.95 (cells_095.json), then 0.1.94 (cells_095_ref094.json, downgrade allowed),
#     which also puts 0.1.94 back everywhere the 0.1.95 round staged it
#  4. read back the system ICD: it must be 0.1.94 679f8c11 again (0.1.95 is not released)
set -u
cd "$(dirname "$0")"
D=$PWD
ROOT=$(git rev-parse --show-toplevel)
DLL=$ROOT/voodoo-cleanroom/vcr-kmd/evidence/perf_1217/icd095/opengl32_retail_v0.1.95.dll
ICD094=$ROOT/voodoo-cleanroom/vcr-kmd/evidence/perf_1216/icd094/opengl32_retail_v0.1.94_icd094.dll
WANT=$(tr -d ' \r\n' < run_095.READY)
[ "$(md5sum < "$DLL" | cut -c1-32)" = "$WANT" ] || { echo "!!! $DLL is not $WANT"; exit 1; }
[ "$(md5sum < "$ICD094" | cut -c1-32)" = 679f8c11698314beb68d59cc5643b8fb ] || { echo "!!! $ICD094 is not 679f8c11"; exit 1; }
[ "$(md5sum < retroicd_box_original.dll | cut -c1-8)" = 679f8c11 ] || { echo "!!! the kept box ICD is not 679f8c11"; exit 1; }
echo "0.1.95 = $WANT, start $(date +%H:%M:%S)"

C="--icd $DLL --res 1024x768 --settle 300 --hold 90 --cvar image_useNormalCompression=1 --cvar r_skipParticles=1"
# shellcheck disable=SC2086
python3 d3shots_spots.py --tag skip95 $C --spots spots.json --timeout 1800 \
  --env RETROGL_CUBEMAP=skip || echo "!!! skip95 rc=$?"
# shellcheck disable=SC2086
python3 d3shots_spots.py --tag face95 $C --spots spots.json --timeout 1800 \
  --env RETROGL_CUBEMAP=face || echo "!!! face95 rc=$?"
# shellcheck disable=SC2086
python3 d3shots_spots.py --tag skip95vbo $C --spots spots_nodelta.json --timeout 1500 \
  --env RETROGL_CUBEMAP=skip --env RETROGL_VBO=1 || echo "!!! skip95vbo rc=$?"
echo "captures done $(date +%H:%M:%S)"

cd "$ROOT"
E=voodoo-cleanroom/vcr-kmd/evidence/perf_1217/d3sky
V56K_CLEANROOM_ICD=$DLL python3 scripts/benchmarks/v56k_aa_round.py --host 192.168.1.124 --cfg 5 \
  --no-reboot --no-shots --cell-timeout 2400 --cells-file $E/cells_095.json --outdir $E/round_095 \
  > $E/round_095.log 2>&1 || echo "!!! round_095 rc=$?"
V56K_ALLOW_ICD_DOWNGRADE=1 V56K_CLEANROOM_ICD=$ICD094 python3 scripts/benchmarks/v56k_aa_round.py \
  --host 192.168.1.124 --cfg 5 --no-reboot --no-shots --cell-timeout 2400 \
  --cells-file $E/cells_095_ref094.json --outdir $E/round_095_ref094 > $E/round_095_ref094.log 2>&1 \
  || echo "!!! round_095_ref094 rc=$?"
grep -hE "fps|STOP|REFUSED|!!!|Traceback" $E/round_095.log $E/round_095_ref094.log | tail -30

python3 - <<'PY'
import asyncio, hashlib, sys
sys.path.insert(0, '.')
from client.retro_protocol import RetroConnection
SYS = r'C:\WINDOWS\system32\retroicd.dll'
async def m():
    c = RetroConnection('192.168.1.124', 9898)
    await c.connect('retro-agent-secret', timeout=15.0)
    back = await c.command_binary('DOWNLOAD ' + SYS)
    h = hashlib.md5(back).hexdigest()
    if h.startswith('679f8c11'):
        print('system ICD = 0.1.94 (679f8c11)')
    else:
        b = open('voodoo-cleanroom/vcr-kmd/evidence/perf_1216/icd094/opengl32_retail_v0.1.94_icd094.dll', 'rb').read()
        await c.send_command('UPLOAD ' + SYS, binary_payload=b)
        again = await c.command_binary('DOWNLOAD ' + SYS)
        print(f'system ICD was {h[:8]}; restaged 0.1.94:', 'ok' if again == b else '!!! NOT restored')
    await c.close()
asyncio.run(m())
PY
echo "run_095 done $(date +%H:%M:%S)"
