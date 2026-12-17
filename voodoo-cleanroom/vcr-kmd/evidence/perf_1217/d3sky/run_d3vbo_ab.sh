#!/bin/bash
# DOOM 3 demo1 timedemo with its vertex buffers on (the default) and off (r_useVertexBuffers 0), same
# boot (cfg 5, 4 chips, no AA), A-B-A-B at 640x480 and A-B at 1024x768, bump mapping on, ICD 0.1.94
# (679f8c11) as the system ICD, Glide 094 C. Why: with VBOs, DOOM 3's ARB path records its vertex-colour
# array against the lighting cache's buffer (draw_arb.cpp RB_ARB_DrawInteraction) and our ICD then reads
# past that buffer - it crashed DOOM 3 at two outdoor viewpoints (README). Off = what that costs.
set -u
# the repo this script lives in, whatever directory it is started from (the box queue ran it
# from another worktree at 02:49 on 2026-12-17: no 0.1.94 DLL there, so nothing ran)
cd "$(dirname "$0")" && cd "$(git rev-parse --show-toplevel)" || exit 1
D=voodoo-cleanroom/vcr-kmd/evidence/perf_1217/d3sky
DLL=$PWD/voodoo-cleanroom/vcr-kmd/evidence/perf_1216/icd094/opengl32_retail_v0.1.94_icd094.dll
[ "$(md5sum < "$DLL" | cut -c1-32)" = 679f8c11698314beb68d59cc5643b8fb ] || { echo "!!! not 679f8c11"; exit 1; }
V56K_CLEANROOM_ICD=$DLL python3 scripts/benchmarks/v56k_aa_round.py --host 192.168.1.124 --cfg 5 \
  --no-reboot --no-shots --cell-timeout 2400 --cells-file $D/cells_vbo_ab.json --outdir $D/round_vbo_ab \
  > $D/round_vbo_ab.log 2>&1
echo "vbo ab rc=$?"
