#!/bin/bash
# ICD 0.1.98-fxt1test (fork retro3dfx-098-fxt1 5dbd112, DLL 44e5ba3d: the new FXT1 encoder) against
# 0.1.97 (bfe7079f, the system ICD) on .124 in one boot, cfg 5, no AA. DOOM 3 demo1 (its S3TC images
# are stored as FXT1 by default) and Quake III with r_ext_compressed_textures=1 (so its textures go
# through the encoder too). Each cell's wall time minus its demo seconds is the load cost, which is
# where a 12.6x slower encoder would show. 0.1.97 runs second with the downgrade allowed, which puts
# it back as the system ICD; that is read back at the end.
set -u
cd "$(dirname "$0")"
ROOT=$(git rev-parse --show-toplevel)
E=voodoo-cleanroom/vcr-kmd/evidence/perf_1217/icd098
DLL=$ROOT/$E/opengl32_retail_v0.1.98-fxt1test.dll
REF=$ROOT/voodoo-cleanroom/vcr-kmd/evidence/perf_1217/icd097/opengl32_retail_v0.1.97.dll
[ "$(md5sum < "$DLL" | cut -c1-32)" = 44e5ba3d5d10f77c7316c4dc979566a0 ] || { echo "!!! $DLL is not 44e5ba3d"; exit 1; }
[ "$(md5sum < "$REF" | cut -c1-32)" = bfe7079fda983a3db25ebfa22f964d7f ] || { echo "!!! $REF is not bfe7079f"; exit 1; }
echo "start $(date +%H:%M:%S)"
cd "$ROOT"
V56K_CLEANROOM_ICD=$DLL python3 scripts/benchmarks/v56k_aa_round.py --host 192.168.1.124 --cfg 5 \
  --no-reboot --no-shots --cell-timeout 2400 --cells-file $E/cells_098.json --outdir $E/round_098 \
  > $E/round_098.log 2>&1 || echo "!!! round_098 rc=$?"
V56K_ALLOW_ICD_DOWNGRADE=1 V56K_CLEANROOM_ICD=$REF python3 scripts/benchmarks/v56k_aa_round.py \
  --host 192.168.1.124 --cfg 5 --no-reboot --no-shots --cell-timeout 2400 \
  --cells-file $E/cells_098_ref097.json --outdir $E/round_098_ref097 > $E/round_098_ref097.log 2>&1 \
  || echo "!!! round_098_ref097 rc=$?"
grep -hE "fps|STOP|REFUSED|!!!|Traceback" $E/round_098.log $E/round_098_ref097.log | tail -40
python3 - <<'PY'
import asyncio, hashlib, sys
sys.path.insert(0, '.')
from client.retro_protocol import RetroConnection
async def m():
    c = RetroConnection('192.168.1.124', 9898)
    await c.connect('retro-agent-secret', timeout=15.0)
    h = hashlib.md5(await c.command_binary(r'DOWNLOAD C:\WINDOWS\system32\retroicd.dll')).hexdigest()
    print('system ICD after the rounds:', h[:8], '(0.1.97)' if h.startswith('bfe7079f') else '!!! not 0.1.97')
    await c.close()
asyncio.run(m())
PY
echo "run_098 done $(date +%H:%M:%S)"
