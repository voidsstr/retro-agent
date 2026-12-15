#!/bin/bash
# The ReinventFX-style hidden-geometry culler (our h5 Glide, fork retro3dfx-hsr be8c774, DLL f3ed938c,
# FX_GLIDE_HSR) A/B in ONE clean boot, 4 chips no AA: the SAME DLL game-local in every cell, the switch
# unset vs 2 vs 3 (+ FX_GLIDE_HSR_SLI=1, required in 4-chip SLI), bracketed by repeated off cells.
# Then Quake II demo-end frames off/off/on/on via v56k_shots --stack allours (bit-identity check).
set -u
cd "$(git rev-parse --show-toplevel)"
D=voodoo-cleanroom/vcr-kmd/evidence/perf_1215/reinventfx
G=$PWD/voodoo-cleanroom/vcr-kmd/evidence/perf_1215/opt_round1/bin/glide3x_h5_hsr_be8c774.dll
export V56K_CLEANROOM_GLIDE=$G V56K_CLEANROOM_ICD=$PWD/voodoo-cleanroom/out/opengl32_retail_v0.1.91.dll
python3 scripts/benchmarks/v56k_aa_round.py --host 192.168.1.124 --cfg 5 --no-shots \
  --cell-timeout 1500 --cells-file $D/cells_hsr_noaa.json --outdir $D/hsr_noaa_cfg5 > $D/hsr_noaa_cfg5.log 2>&1
for arm in off_a off_b on_a on_b; do
  ENVS=""
  case $arm in on_*) ENVS="--env FX_GLIDE_HSR=2 --env FX_GLIDE_HSR_SLI=1";; esac
  python3 scripts/benchmarks/v56k_shots.py --host 192.168.1.124 --stack allours --games quake2 --res 1024x768 \
    --depth 32 --configs 5 --no-reboot $ENVS --outdir $D/hsr_shots/$arm >> $D/hsr_shots.log 2>&1
done
python3 - "$D/hsr_shots" <<'PY'
import hashlib, sys
from pathlib import Path
d = Path(sys.argv[1])
h = {}
for arm in ("off_a", "off_b", "on_a", "on_b"):
    t = sorted((d / arm).glob("*.tga"))
    h[arm] = hashlib.md5(t[0].read_bytes()).hexdigest() if t else None
    print(arm, h[arm], t[0].name if t else "NO FRAME")
print("off_a == off_b (the frame is deterministic):", h["off_a"] is not None and h["off_a"] == h["off_b"])
print("on == off (HSR pixel-identical):", h["on_a"] is not None and h["on_a"] == h["on_b"] == h["off_a"])
PY
echo "hsr noaa done"
