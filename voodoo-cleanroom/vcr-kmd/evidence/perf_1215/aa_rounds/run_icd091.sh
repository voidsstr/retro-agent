#!/bin/bash
# ICD 0.1.91 (ecfe084e = 0.1.90 + the 0.1.89 review fixes: a generic GL_COMPRESSED_RGB[A] 2D texture stored
# as FXT1 on a Voodoo4/5, every compressed request counted, RETROGL_EXT_SHADOW names an unknown value)
# checked on .124 before it lands: one clean no-AA boot, the cells its changes touch, matched shots last.
set -u
cd "$(git rev-parse --show-toplevel)"
E=voodoo-cleanroom/vcr-kmd/evidence/perf_1215/aa_rounds
export V56K_CLEANROOM_ICD=$PWD/voodoo-cleanroom/out/opengl32_retail_v0.1.91.dll
step() { echo "=== $(date +%T) $*"; }
step "install 0.1.91 as the system ICD"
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
            await c.send_command(r'UPLOAD C:\vcr\retroicd_0190.dll', binary_payload=d, timeout=120)
        await c.send_command(r'UPLOAD C:\WINDOWS\system32\retroicd.dll', binary_payload=data, timeout=120)
        st, d = await c.send_command(r'DOWNLOAD C:\WINDOWS\system32\retroicd.dll', timeout=120)
        ok = hashlib.md5(d).hexdigest() == want
        print('system32 retroicd.dll ->', hashlib.md5(d).hexdigest()[:8], 'OK' if ok else 'MISMATCH')
        return 0 if ok else 1
    finally:
        await c.close()
sys.exit(asyncio.run(run()))
PY

step "0.1.91 check -> $E/icd091_cfg5"
python3 scripts/benchmarks/v56k_aa_round.py --host 192.168.1.124 --cfg 5 --cells-file $E/cells_icd091_check.json \
    --shots-games quake3,quake2 --shots-res 1024x768 --outdir $E/icd091_cfg5 > $E/icd091_cfg5.log 2>&1
rc=$?; step "0.1.91 check exit $rc"; tail -18 $E/icd091_cfg5.log
