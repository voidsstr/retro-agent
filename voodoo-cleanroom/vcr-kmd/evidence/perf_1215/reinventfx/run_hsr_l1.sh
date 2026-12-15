#!/bin/bash
# The culler's level 1 (only primitives covering >= FX_GLIDE_HSR_MINAREA samples: most of the fill for a
# fraction of the test cost), same boot as hsr_noaa_cfg5 (--no-reboot), same DLL in every cell.
set -u
cd "$(git rev-parse --show-toplevel)"
D=voodoo-cleanroom/vcr-kmd/evidence/perf_1215/reinventfx
export V56K_CLEANROOM_GLIDE=$PWD/voodoo-cleanroom/vcr-kmd/evidence/perf_1215/opt_round1/bin/glide3x_h5_hsr_be8c774.dll
export V56K_CLEANROOM_ICD=$PWD/voodoo-cleanroom/out/opengl32_retail_v0.1.91.dll
python3 scripts/benchmarks/v56k_aa_round.py --host 192.168.1.124 --cfg 5 --no-reboot --no-shots \
  --cell-timeout 1500 --cells-file $D/cells_hsr_l1.json --outdir $D/hsr_l1_cfg5 > $D/hsr_l1_cfg5.log 2>&1
python3 - <<'PY'
import asyncio, sys
from pathlib import Path
sys.path.insert(0, '.')
from client.retro_protocol import RetroConnection
out = Path("voodoo-cleanroom/vcr-kmd/evidence/perf_1215/reinventfx/hsr_l1_cfg5/stats"); out.mkdir(parents=True, exist_ok=True)
async def main():
    c = RetroConnection('192.168.1.124', 9898); await c.connect('retro-agent-secret', timeout=15.0)
    for n in ("ss1mp_l1", "ss1mp_l1_4096", "q3_1024_l1", "q3_1600_l1", "q3_1600_l1_4096"):
        try:
            (out / f"hsr_{n}.jsonl").write_bytes(await c.command_binary(rf"DOWNLOAD C:\vcr\hsr_{n}.jsonl"))
        except Exception as e:
            print(n, "not fetched:", e)
    await c.close()
asyncio.run(main())
PY
python3 $D/hsr_report.py $D/hsr_l1_cfg5/stats
echo "hsr l1 done"
