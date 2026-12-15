#!/bin/bash
# After the first DOOM3_V5 round: re-run warm + 640 with +gfxInfo (attributed rows) plus one profiled 640
# cell (RETROGL_PROF), then the untimed screenshot capture. Same boot, cfg 5, ICD 0.1.91 as the system ICD.
set -u
cd "$(git rev-parse --show-toplevel)"
D=voodoo-cleanroom/vcr-kmd/evidence/perf_1215/doom3
while pgrep -f "[r]un_doom3v5.sh" >/dev/null; do sleep 10; done
V56K_CLEANROOM_ICD=$PWD/voodoo-cleanroom/out/opengl32_retail_v0.1.91.dll \
  python3 scripts/benchmarks/v56k_aa_round.py --host 192.168.1.124 --cfg 5 --no-reboot --no-shots \
  --cell-timeout 2400 --cells-file $D/cells_doom3v5_rerun640.json --outdir $D/v5_cfg5_gfxinfo > $D/v5_cfg5_gfxinfo.log 2>&1
python3 scripts/benchmarks/icdprof.py --fetch 192.168.1.124 'C:\Games\Doom3\prof.txt' --out $D/prof_doom3v5_640.txt \
  --dll retroicd.dll=$PWD/voodoo-cleanroom/out/opengl32_retail_v0.1.91.dll \
  --dll glide3x.dll=$PWD/voodoo-cleanroom/vcr-kmd/evidence/perf_1215/opt_round1/bin/glide3x_h5_samemode_104fa84_0fa2da0a.dll \
  > $D/prof_doom3v5_640.report.txt 2>&1
python3 $D/d3shots.py > $D/d3shots.log 2>&1
echo "followup done"
