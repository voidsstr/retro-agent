#!/bin/bash
# ICD 0.1.92 (fork retro3dfx-092 a82c7e1, e51a87e9) RETROGL_TEXCOMPRESS=force vs the default, one CLEAN
# boot, 4 chips no AA, the same DLL in every cell; then matched frames (unset / force) for image quality.
set -u
cd "$(git rev-parse --show-toplevel)"
D=voodoo-cleanroom/vcr-kmd/evidence/perf_1215/forcefxt1
while pgrep -f "[r]un_hsr_l1.sh" >/dev/null; do sleep 10; done
export V56K_CLEANROOM_ICD=$PWD/voodoo-cleanroom/out/opengl32_retail_v0.1.92.dll V56K_ALLOW_ICD_DOWNGRADE=0
python3 scripts/benchmarks/v56k_aa_round.py --host 192.168.1.124 --cfg 5 --no-shots \
  --cell-timeout 1500 --cells-file $D/cells_force_noaa.json --outdir $D/force_noaa_cfg5 > $D/force_noaa_cfg5.log 2>&1
for arm in game force; do
  ENVS=""; [ $arm = force ] && ENVS="--env RETROGL_TEXCOMPRESS=force"
  python3 scripts/benchmarks/v56k_shots.py --host 192.168.1.124 --stack retrogl --games quake2,quake3 \
    --res 640x480,1024x768 --depth 32 --configs 5 --no-reboot $ENVS --outdir $D/shots_$arm >> $D/force_shots.log 2>&1
done
echo "force noaa done"
