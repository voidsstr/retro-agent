#!/bin/bash
# Pass B on .124 (2026-12-15), after the 2x/4x/8x rounds - safe work first, the risky read-back last:
#   1. ICD 0.1.90 (88cda2af; RETROGL_COLOR16 opt-in, otherwise 0.1.89 call for call) as system32 retroicd.dll
#   2. 2x / 4x / 8x timed cells, one clean boot each: Quake II at a REAL 16-bit buffer (RETROGL_COLOR16=1),
#      Quake III with the user's compressed default
#   3. the final no-AA boot: real 16-bit Quake II, the buffered-frames A/B, CS median of three, the
#      Quake II reference shots (fixed tool), and shadow on/off matched shots (Quake II/III, RtCW)
#   4. the AA read-back experiment (RETRO_GLIDE_AA_LFB_READ=1, the vendor READ_EN recipe), 2x first;
#      stops at the first boot that does not end cleanly - a freeze needs .124's power cut
set -u
cd "$(git rev-parse --show-toplevel)"
E=voodoo-cleanroom/vcr-kmd/evidence/perf_1215/aa_rounds
export V56K_CLEANROOM_ICD=$PWD/voodoo-cleanroom/out/opengl32_retail_v0.1.90.dll
step() { echo "=== $(date +%T) $*"; }

step "install 0.1.90 as the system ICD"
python3 - <<'PY' || { echo "STOPPING: system ICD install failed"; exit 9; }
import asyncio, sys, json, hashlib, os
sys.path.insert(0, '.')
from client.retro_protocol import RetroConnection
NEW = os.environ["V56K_CLEANROOM_ICD"]; data = open(NEW, 'rb').read(); want = hashlib.md5(data).hexdigest()
APPS = ('quake3.exe','quake2.exe','hl.exe','wolfmp.exe','wolfsp.exe','serioussam.exe','unrealtournament.exe','ioquake3.x86.exe','3dfxctl.exe')
async def run():
    c = RetroConnection('192.168.1.124', 9898); await c.connect('retro-agent-secret', timeout=20.0)
    try:
        p = json.loads((await c.send_command('PROCLIST'))[1].decode())
        busy = [x['name'] for x in p if x['name'].lower() in APPS]
        if busy: print('GL apps running:', busy); return 1
        st, d = await c.send_command(r'DOWNLOAD C:\WINDOWS\system32\retroicd.dll', timeout=120)
        if st == 1 and hashlib.md5(d).hexdigest() != want:
            await c.send_command(r'UPLOAD C:\vcr\retroicd_0189.dll', binary_payload=d, timeout=120)
        await c.send_command(r'UPLOAD C:\WINDOWS\system32\retroicd.dll', binary_payload=data, timeout=120)
        st, d = await c.send_command(r'DOWNLOAD C:\WINDOWS\system32\retroicd.dll', timeout=120)
        ok = hashlib.md5(d).hexdigest() == want
        print('system32 retroicd.dll ->', hashlib.md5(d).hexdigest()[:8], 'OK' if ok else 'MISMATCH')
        return 0 if ok else 1
    finally:
        await c.close()
sys.exit(asyncio.run(run()))
PY

for spec in "6 passB_cfg6_2x" "7 passB_cfg7_4x" "8 passB_cfg8_8x"; do
  set -- $spec
  step "pass B timed cells cfg $1 -> $E/$2"
  python3 scripts/benchmarks/v56k_aa_round.py --host 192.168.1.124 --cfg $1 --cells-file $E/cells_aa_passB.json \
      --no-shots --outdir $E/$2 > $E/$2.log 2>&1
  rc=$?; step "cfg $1 exit $rc"; tail -12 $E/$2.log
  if [ $rc -ne 0 ]; then echo "STOPPING: pass B cfg $1 did not end cleanly"; exit $rc; fi
done

step "final no-AA boot -> $E/passB_cfg5"
python3 scripts/benchmarks/v56k_aa_round.py --host 192.168.1.124 --cfg 5 --cells-file $E/cells_noaa_passB.json \
    --outdir $E/passB_cfg5 > $E/passB_cfg5.log 2>&1
rc=$?; step "cfg 5 exit $rc"; tail -25 $E/passB_cfg5.log
if [ $rc -ne 0 ]; then echo "STOPPING: the final no-AA boot did not end cleanly"; exit $rc; fi
# shadow on/off: the same frames, the switch the only difference (0.1.89+ default = on). The
# default shots above are the "on" arm. RtCW is left out: the shot tool's RtCW launcher does not set
# r_glIgnoreWicked3D 1, so RtCW 1.4 would load its bundled Wicked3D openglv5.dll, not our ICD.
python3 scripts/benchmarks/v56k_shots.py --host 192.168.1.124 --configs 5 --games quake3,quake2 --res 1024x768 \
    --depth 32 --no-reboot --env RETROGL_EXT_SHADOW=0 --outdir $E/passB_cfg5/shots_shadow_off \
    > $E/passB_cfg5/shots_shadow_off.log 2>&1
step "shadow A/B shots done"; tail -4 $E/passB_cfg5/shots_shadow_off.log

for spec in "6 readback_cfg6_2x" "7 readback_cfg7_4x" "8 readback_cfg8_8x"; do
  set -- $spec
  step "AA read-back experiment cfg $1 -> $E/$2"
  echo '[]' > $E/cells_none.json
  python3 scripts/benchmarks/v56k_aa_round.py --host 192.168.1.124 --cfg $1 --cells-file $E/cells_none.json \
      --shots-env RETRO_GLIDE_AA_LFB_READ=1 --outdir $E/$2 > $E/$2.log 2>&1
  rc=$?; step "read-back cfg $1 exit $rc"; tail -8 $E/$2.log
  if [ $rc -ne 0 ]; then echo "STOPPING: the read-back experiment at cfg $1 did not end cleanly"; exit $rc; fi
done
step "pass B done"
