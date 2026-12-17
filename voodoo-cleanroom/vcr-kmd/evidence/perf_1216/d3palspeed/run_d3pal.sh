#!/bin/bash
# ICD 0.1.94 d3palspeed (fork retro3dfx-094-palette c1395e9 on 0.1.93 r10 26d6ee5, built d473a9a6) on
# .124 - NOT RUN by the agents that wrote it (no hardware access); the lead runs it.
# RETROGL_DOT3PAL: fast (the default: cached normals, integer builders bit-exact to 0.1.93's, flat
# palettes keyed without their texel, no resend of a palette the table holds at 6666 precision),
# 0 (0.1.93's builders and download policy, for the A/B - with the stale-table fix), nodl
# (MEASUREMENT: no download while a DOT3 palette is in the table - a WRONG picture). Every mode has the
# cheaper per-vertex loop (exact) and the audit fixes (a stride-0 light, the scratch's grow).
# The lead's proven order (doom3_093/run_r10.sh, perf_1216/tnlreuse/run.sh): round A with this ICD on
# one clean boot (A-B-A-B at 640x480, nodl, the default normal maps, A-B at 1024x768), round B with the
# r10 ICD in the same boot (bump on, default maps: the per-vertex loop's own gain), THEN the matched-frame
# captures of fast / 0 / nodl, THEN the release (r10) put back as the system ICD and read back.
# Every bump arm states its RETROGL_DOT3PAL (fast / 0 / nodl), so nothing depends on the bench's
# ICD_ENV_PINS (which does not carry RETROGL_DOT3PAL). Stock DOOM3.exe, timedemo demo1 usecache, Low
# spec, cfg 5, 32-bit. Design and what to look at: voodoo-cleanroom/docs/research/doom3-v5/impl-d3palspeed.md.
set -u
cd "$(git rev-parse --show-toplevel)"
D=voodoo-cleanroom/vcr-kmd/evidence/perf_1216/d3palspeed
S=voodoo-cleanroom/vcr-kmd/evidence/perf_1215/doom3_093
R10=$PWD/$S/opengl32_retail_v0.1.93_r10.dll
DLL=$PWD/$D/opengl32_retail_v0.1.94_d3pal.dll
[ "$(md5sum < "$DLL" | cut -c1-32)" = d473a9a61fc9233c34803a95d934462b ] || { echo "!!! $DLL is not d473a9a6"; exit 1; }
[ "$(md5sum < "$R10" | cut -c1-32 | cut -c1-8)" = def82204 ] || { echo "!!! $R10 is not def82204"; exit 1; }

# round A: this ICD as the system ICD, one clean boot (the round reboots first)
V56K_CLEANROOM_ICD=$DLL \
  python3 scripts/benchmarks/v56k_aa_round.py --host 192.168.1.124 --cfg 5 --no-shots \
  --cell-timeout 2400 --cells-file $D/cells_d3pal.json --outdir $D/round_cfg5 > $D/round_cfg5.log 2>&1 \
  || { echo "round A failed rc=$?"; exit 1; }
# round B: the r10 release in the same boot. It is OLDER (0.1.93) than the 0.1.94 round A left as the
# system ICD, and the bench refuses a downgrade unless told it is the point (v56k_bench.py
# guard_icd_downgrade) - without this every round B cell is refused.
V56K_ALLOW_ICD_DOWNGRADE=1 V56K_CLEANROOM_ICD=$R10 \
  python3 scripts/benchmarks/v56k_aa_round.py --host 192.168.1.124 --cfg 5 --no-reboot --no-shots \
  --cell-timeout 2400 --cells-file $D/cells_d3pal_r10ref.json --outdir $D/round_r10ref_cfg5 \
  > $D/round_r10ref_cfg5.log 2>&1 || echo "!!! round B failed rc=$?"

# matched-frame captures (300/900/1500), this ICD, each arm explicit. d3shots_093.py stages the ICD as
# system32\retroicd.dll, puts back the copy it keeps beside itself (retroicd_box_original.dll - in the
# main tree an OLD 0.1.93 r4) and downloads C:\retrogl.log, which then holds the ICD's own totals for
# each capture run: the bench deletes that log before every cell, so the rounds keep none.
: > $D/shots.log
for arm in fast:fast ref:0 nodl:nodl; do
  python3 $S/d3shots_093.py --tag d3pal_${arm%%:*} --icd "$DLL" --cvar image_useNormalCompression=1 \
    --env RETROGL_DOT3PAL=${arm#*:} >> $D/shots.log 2>&1 || echo "!!! capture ${arm%%:*} failed rc=$?" >> $D/shots.log
done
mkdir -p $D/shots && mv $S/shots/d3pal_* $D/shots/ 2>/dev/null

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

grep -h -E "\] +\[[0-9]+/[0-9]+\]|round done|!!!" $D/round_cfg5.log $D/round_r10ref_cfg5.log
cat $D/shots.log
# the ICD's account of each capture run (doom3: / d3pal totals: / doom3 totals: per DOOM 3 process;
# the last three blocks are the fast, ref and nodl captures)
[ -f $D/shots/d3pal_nodl_retrogl.log ] && python3 $S/split_retrogl.py $D/shots/d3pal_nodl_retrogl.log \
  > $D/shots/d3pal_totals.txt && tail -n 40 $D/shots/d3pal_totals.txt
