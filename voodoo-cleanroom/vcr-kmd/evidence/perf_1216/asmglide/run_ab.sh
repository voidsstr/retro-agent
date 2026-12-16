#!/bin/bash
# NOT RUN - written 2026-12-16 by the asmglide build (no hardware access); for the lead.
#
# The asm-vs-C h5 Glide A/B on .124, one clean safe-reboot round, 4 chips no AA (cfg 5), 32-bit,
# vsync off (the bench's BENCH_ENV), cells_ab.json: Quake III demo four, Quake II, DOOM 3
# (DOOM3_V5.exe), A-B-A-B at 640x480, one pair at 1024x768, one asm arm with
# FX_GLIDE_NO_CPU_EXTENSIONS=1, then two profiled Quake III cells.
#   C arm   = the `retrogl` lanes: system32\glide3x.dll, the deployed C build of fork 104fa84 (0fa2da0a)
#   asm arm = the `allours` lanes: THIS directory's glide3x_h5_x86.dll (08255677), staged beside the
#             game exe by v56k_bench (md5 read back) and removed again - system32 is never touched
# Both arms run the same ICD: V56K_CLEANROOM_ICD (game-local retrogl.dll for Quake II/III, system32
# retroicd.dll for DOOM 3) - set ICD to the build the box runs now.
set -u
cd "$(git rev-parse --show-toplevel)"
D=voodoo-cleanroom/vcr-kmd/evidence/perf_1216/asmglide
ICD=${ICD:?set ICD=<path of the ICD build .124 runs, e.g. voodoo-cleanroom/vcr-kmd/evidence/perf_1215/doom3_093/opengl32_retail_v0.1.93_r8.dll>}
case $ICD in /*) ;; *) ICD=$PWD/$ICD;; esac
[ -f "$ICD" ] || { echo "no ICD build at $ICD"; exit 1; }
( cd $D && md5sum -c MD5SUMS ) || exit 1
V56K_CLEANROOM_ICD=$ICD V56K_CLEANROOM_GLIDE=$PWD/$D/glide3x_h5_x86.dll \
  python3 scripts/benchmarks/v56k_aa_round.py --host 192.168.1.124 --cfg 5 --no-shots \
  --cell-timeout 2400 --cells-file $D/cells_ab.json --outdir $D/ab_cfg5 > $D/ab_cfg5.log 2>&1
grep -h -E "\] +\[[0-9]+/[0-9]+\]|round done|!!!" $D/ab_cfg5.log
# which triangle setup ran (the C arm's Glide is code-identical to glide3x_h5.dll at the same RVAs)
for arm in c x86; do
  g=$D/glide3x_h5.dll; [ $arm = x86 ] && g=$D/glide3x_h5_x86.dll
  python3 scripts/benchmarks/icdprof.py --fetch 192.168.1.124 "C:\\RETRO_AGENT\\cr\\prof_q3_$arm.txt" \
    --out $D/prof_q3_$arm.txt --dll retrogl.dll=$ICD --dll glide3x.dll=$PWD/$g > $D/prof_q3_$arm.report.txt 2>&1
  grep -E "glide3x.dll!" $D/prof_q3_$arm.report.txt | head -12
done
# matched frames, same boot (cfg 5 only, so --no-reboot is safe): the engine's own lossless capture of
# Quake III / Quake II at a fixed demo frame, C (system32 Glide) then asm (game-local) - expect identical
for stack in retrogl allours; do
  V56K_CLEANROOM_ICD=$ICD V56K_CLEANROOM_GLIDE=$PWD/$D/glide3x_h5_x86.dll \
    python3 scripts/benchmarks/v56k_shots.py --host 192.168.1.124 --configs 5 --games quake3,quake2 \
    --res 640x480 --depth 32 --stack $stack --no-reboot --outdir $D/shots_$stack > $D/shots_$stack.log 2>&1
done
