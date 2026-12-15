#!/bin/bash
# The VSA-100's own pixel counters (our h5 Glide, fork retro3dfx-pixstats b187da7, DLL deb3a584) in one
# CLEAN boot (the round tool's safe-reboot, which also ends any leftover game): how much fill is wasted
# on hidden pixels - the ceiling of any hidden-geometry culler - in ReinventFX's own Serious Sam demo,
# Quake III and DOOM 3. Plain TFE cells first (clean-boot fps on the box's own Glide). 4 chips, no AA.
set -u
cd "$(git rev-parse --show-toplevel)"
D=voodoo-cleanroom/vcr-kmd/evidence/perf_1215/reinventfx
while pgrep -f "[r]un_tfe_mp1.sh" >/dev/null; do sleep 10; done
V56K_CLEANROOM_GLIDE=$PWD/voodoo-cleanroom/vcr-kmd/evidence/perf_1215/opt_round1/bin/glide3x_h5_pixstats_b187da7_deb3a584.dll \
V56K_CLEANROOM_ICD=$PWD/voodoo-cleanroom/out/opengl32_retail_v0.1.91.dll \
  python3 scripts/benchmarks/v56k_aa_round.py --host 192.168.1.124 --cfg 5 --no-shots \
  --cell-timeout 2400 --cells-file $D/cells_pixstats.json --outdir $D/pixstats_cfg5 > $D/pixstats_cfg5.log 2>&1
python3 - "$D" <<'PY'
import asyncio, sys
from pathlib import Path
sys.path.insert(0, '.')
from client.retro_protocol import RetroConnection
D = Path(sys.argv[1]) / "pixstats_cfg5"
async def main():
    c = RetroConnection('192.168.1.124', 9898)
    await c.connect('retro-agent-secret', timeout=15.0)
    for n in ("ss1mp_1024x16", "q3_1024x32", "q3_640x32", "d3v5_640"):
        try:
            data = await c.command_binary(rf"DOWNLOAD C:\vcr\gstats_{n}.jsonl")
            (D / f"gstats_{n}.jsonl").write_bytes(data)
            print(n, len(data), "bytes")
        except Exception as e:
            print(n, "not fetched:", type(e).__name__, e)
    await c.close()
asyncio.run(main())
PY
echo "pixstats done"
