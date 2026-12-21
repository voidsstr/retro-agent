#!/bin/bash
# cfg 7 (4x, 4 chips) on .124, clean-room lane, 2026-12-21: two h5 Glide switches a launch reads, A/B'd in
# ONE AA round (v56k_aa_round.py: its own clean safe-reboot boot, Diag\SliAA armed for this round only and
# disarmed with cfg 5 in a finally - CLAUDE.md "AA may run UNATTENDED ... only through v56k_aa_round.py").
# Every arm sets both names in the game's own environment (hwcGetenv reads it before the Glide keys), so a
# value left in a key cannot reach a cell, and each arm differs from A in one name only:
#   A  SSTH3_OVERLAYMODE=1  (Optimal, the default)   FX_GLIDE_LOD_SUBSAMPLE_DITHER=1 (the default)
#   B  SSTH3_OVERLAYMODE=-1 (point filter)            1
#   C  SSTH3_OVERLAYMODE=2  (Normal: the 4x1 tap at every width)  1
#   D  1                                              FX_GLIDE_LOD_SUBSAMPLE_DITHER=0
# Why (minihwc.c hwcInitVideo): in cfg 7 below 1024 px Optimal gives every chip the 2x2 box filter, which
# reads two source lines per output line - the extra line stream the Quincunx round priced at -23 % at
# 1024x768x32 and found free at 800x600x32 (perf_1216/quincunx: 800 already pays it). B and C take it away
# (C keeps the 16-bit un-dither as a one-line 4x1 tap). D: under AA, gtex.c grTexMipMapMode gives chips 1-3
# LOD offsets of +0.25/+0.5/+0.75 on every mipmapped texture (a +0.375 average blur the merge keeps); with it
# off every chip draws the LOD the game asked for. Pictures cannot be taken under multi-chip AA (fbshot is
# refused), so these cells price the arms; any default change waits for the user's CRT verdict.
# Lanes: our ICD 0.1.100 game-local (V56K_CLEANROOM_ICD) over system32's deployed Glide; UT99 on that Glide.
set -u
cd "$(git -C "$(dirname "$0")" rev-parse --show-toplevel)"
A=voodoo-cleanroom/vcr-kmd/evidence/perf_1221/aafilt
TG=voodoo-cleanroom/vcr-kmd/evidence/perf_1220/trilist/gate
ICD=$PWD/voodoo-cleanroom/vcr-kmd/evidence/perf_1219/icd0100/opengl32_retail_v0.1.100.dll
[ "$(md5sum < "$ICD" | cut -c1-8)" = aa5b20e2 ] || { echo "!!! $ICD is not aa5b20e2"; exit 1; }
echo "start $(date +%H:%M:%S)"
python3 $TG/box_state.py > $A/box_state_before.txt 2>&1 \
  || { cat $A/box_state_before.txt; echo "!!! .124 is not as found - not run"; exit 1; }
python3 scripts/fleet/deployhold.py hold 192.168.1.124 180 "cfg 7 overlay filter / LOD dither round (perf_1221/aafilt)" || exit 1
trap 'python3 scripts/fleet/deployhold.py release 192.168.1.124' EXIT
V56K_CLEANROOM_ICD=$ICD python3 scripts/benchmarks/v56k_aa_round.py --host 192.168.1.124 --cfg 7 --no-shots \
  --cell-timeout 2400 --cells-file $A/cells_cfg7.json --outdir $A/round_cfg7 > $A/round_cfg7.log 2>&1 \
  || echo "!!! cfg 7 round rc=$?"
grep -hE "\] +\[|STOP|REFUSED|Traceback|wrong-|FORCE|NOT APPLIED" $A/round_cfg7.log
python3 $TG/box_state.py | tee $A/box_state_after.txt
echo "done $(date +%H:%M:%S)"
