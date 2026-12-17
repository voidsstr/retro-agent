#!/bin/bash
# ICD 0.1.94 (the release: fork retro3dfx-094 = retro3dfx-093-fixes2 + retro3dfx-094-reuse +
# retro3dfx-094-palette + retro3dfx-094-cube on 0.1.93 r10 26d6ee5, integrated at 43b2e84 - the release
# candidate be8b587e - then the final review's three fixes, head 867a435, built 679f8c11) on
# .124 - NOT RUN by the agent that wrote it (no hardware access); the lead runs it.
# The plan, what each arm is for and the pass criteria: voodoo-cleanroom/docs/research/doom3-v5/impl-icd094.md
# section 6. Order (the lead's proven one, perf_1216/d3palspeed/run_d3pal.sh with its review fixes),
# with RETROGL_CUBEMAP=face - the one new RENDERING path never run on silicon - last, so a face-mode
# failure can cost only the face data:
#   round A - this ICD as the system ICD, one clean boot (the round reboots first): DOOM 3 A-B-A-B
#             RETROGL_DOT3PAL fast / 0 at 640x480, RETROGL_DOT3=skip, the default normal maps, nodl (a
#             measurement: a WRONG picture on purpose), 1024x768 fast / 0, Quake III (neutral);
#   round B - the r10 release in the same boot (V56K_ALLOW_ICD_DOWNGRADE=1: 0.1.93 is older than the
#             0.1.94 round A leaves, and v56k_bench.py refuses a downgrade otherwise);
#   captures - d3shots_093.py, frames 300/900/1500, one per arm (def, pal0, skip, reuse, nodl), each
#             keeping C:\retrogl.log (the bench deletes that log before every cell, so the rounds keep
#             none of the ICD's totals);
#   face    - the face capture, then round C on this ICD in the same boot: face A-B-A-B against the
#             defaults at 640x480, and A-B at 1024x768;
#   then the release (r10, def82204) staged as the system ICD again and read back.
# Every DOOM 3 arm of round A states RETROGL_DOT3PAL and RETROGL_TNL_REUSE (v56k_bench.py's ICD_ENV_PINS
# does not carry these two 0.1.94 switches, so a value left in HKCU\Environment would otherwise ride in).
# Stock DOOM3.exe 1.3, timedemo demo1 usecache, Low spec, cfg 5 (4 chips, no AA), 32-bit, vsync off.
# Do not open the 3dfx Control Panel 2.3.0 with this ICD installed: its 1536-byte capability list
# overflows on 0.1.94's 47 markers (1,561 bytes) and it then offers no gated choice (panel 2.4.x does).
set -u
cd "$(git rev-parse --show-toplevel)"
D=voodoo-cleanroom/vcr-kmd/evidence/perf_1216/icd094
S=voodoo-cleanroom/vcr-kmd/evidence/perf_1215/doom3_093
R10=$PWD/$S/opengl32_retail_v0.1.93_r10.dll
DLL=$PWD/$D/opengl32_retail_v0.1.94_icd094.dll
[ "$(md5sum < "$DLL" | cut -c1-32)" = 679f8c11698314beb68d59cc5643b8fb ] || { echo "!!! $DLL is not 679f8c11"; exit 1; }
[ "$(md5sum < "$R10" | cut -c1-32)" = def82204339fee3dfdb57d4a4a40c526 ] || { echo "!!! $R10 is not def82204"; exit 1; }

# round A: this ICD as the system ICD, one clean boot
V56K_CLEANROOM_ICD=$DLL \
  python3 scripts/benchmarks/v56k_aa_round.py --host 192.168.1.124 --cfg 5 --no-shots \
  --cell-timeout 2400 --cells-file $D/cells_icd094.json --outdir $D/round_cfg5 > $D/round_cfg5.log 2>&1 \
  || { echo "!!! round A failed rc=$? - the box may be left on 0.1.94: stage r10 back (last step below) before any other round"; exit 1; }
# round B: the r10 release in the same boot
V56K_ALLOW_ICD_DOWNGRADE=1 V56K_CLEANROOM_ICD=$R10 \
  python3 scripts/benchmarks/v56k_aa_round.py --host 192.168.1.124 --cfg 5 --no-reboot --no-shots \
  --cell-timeout 2400 --cells-file $D/cells_icd094_r10ref.json --outdir $D/round_r10ref_cfg5 \
  > $D/round_r10ref_cfg5.log 2>&1 || echo "!!! round B failed rc=$?"

# matched-frame captures of this ICD, each arm explicit. d3shots_093.py stages the ICD as
# system32\retroicd.dll, puts back the copy it keeps beside itself (retroicd_box_original.dll - in the
# main tree an OLD 0.1.93 r4) and downloads C:\retrogl.log after each run: the last download holds
# every capture's process block, in this order.
: > $D/shots.log
B="--cvar image_useNormalCompression=1"
for arm in "def|$B --env RETROGL_DOT3PAL=fast --env RETROGL_TNL_REUSE=0" \
           "pal0|$B --env RETROGL_DOT3PAL=0 --env RETROGL_TNL_REUSE=0" \
           "skip|$B --env RETROGL_DOT3=skip --env RETROGL_DOT3PAL=fast --env RETROGL_TNL_REUSE=0" \
           "reuse|$B --env RETROGL_TNL_REUSE=doom3 --env RETROGL_DOT3PAL=fast" \
           "nodl|$B --env RETROGL_DOT3PAL=nodl --env RETROGL_TNL_REUSE=0" \
           "face|$B --env RETROGL_CUBEMAP=face --env RETROGL_DOT3PAL=fast --env RETROGL_TNL_REUSE=0"; do
  tag=icd094_${arm%%|*}
  # shellcheck disable=SC2086
  python3 $S/d3shots_093.py --tag $tag --icd "$DLL" ${arm#*|} >> $D/shots.log 2>&1 \
    || echo "!!! capture $tag failed rc=$?" >> $D/shots.log
done
mkdir -p $D/shots && mv $S/shots/icd094_* $D/shots/ 2>/dev/null

# round C: RETROGL_CUBEMAP=face against the defaults, this ICD again (an upgrade over what the captures
# put back), same boot
V56K_CLEANROOM_ICD=$DLL \
  python3 scripts/benchmarks/v56k_aa_round.py --host 192.168.1.124 --cfg 5 --no-reboot --no-shots \
  --cell-timeout 2400 --cells-file $D/cells_icd094_face.json --outdir $D/round_face_cfg5 \
  > $D/round_face_cfg5.log 2>&1 || echo "!!! round C (face) failed rc=$?"

# leave the release ICD (0.1.93 r10, def82204) as the system ICD, read back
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

grep -h -E "\] +\[[0-9]+/[0-9]+\]|round done|!!!" $D/round_cfg5.log $D/round_r10ref_cfg5.log $D/round_face_cfg5.log
cat $D/shots.log
# the ICD's own account of each capture run (creation lines, caps, every totals line - whole lines),
# one block per DOOM 3 process: def, pal0, skip, reuse, nodl, face (the last capture's download holds them all)
[ -f $D/shots/icd094_face_retrogl.log ] && python3 $S/split_retrogl.py $D/shots/icd094_face_retrogl.log \
  > $D/shots/icd094_totals.txt && grep -c '^== process' $D/shots/icd094_totals.txt
