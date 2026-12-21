#!/bin/bash
# ICD 0.1.105 candidate RETROGL_TEXROUND on .124 (clean-room lane, 2026-12-21). One DLL, one switch:
# the default (TEXROUND on) against RETROGL_TEXROUND=0, which is 0.1.104's truncating 16-bit packers
# (fork retro3dfx-gl retro3dfx-0105-texround 54b8096/088f007, built d5f799ba).
#
# The bench pins r_texturebits to the row's colour depth, so a 16-bpp Quake III row stores every texture
# and lightmap as GL_RGB5 (565) or GL_RGBA4 (4444) - the packers this changes. Unsized GL_RGB/GL_RGBA go
# to ARGB8888 on the V5 (fxDDChooseTextureFormat, HaveTexFmt), so a 32-bit row is untouched.
#
#  1. round tr, cfg 5 WITH a clean safe-reboot boot (the box comes out of the chain's AA rounds): Quake III
#     1024x768x16 and 800x600x16, compression off, arms interleaved, a warm-up each. Speed must be equal:
#     the packers run when a texture is stored, never per frame.
#  2. pictures (trishot.py: demo four frozen at frame 300, no HUD, two vcrctl fbshot --clut captures each,
#     compression off), at 32 and 16 bpp: r_texturebits 32 (the ARGB8888 reference), 16 with the switch
#     on, 16 with it off. trpsnr.py: on must be closer to the reference than off, and differ from off.
#  3. the deployed 0.1.100 back as every game's retrogl.dll (it never leaves system32 in this gate).
set -u
cd "$(git -C "$(dirname "$0")" rev-parse --show-toplevel)"
E=voodoo-cleanroom/vcr-kmd/evidence/perf_1221/icd0105tr
D105=$PWD/$E/opengl32_retail_v0.1.105tr.dll
D100=$PWD/voodoo-cleanroom/vcr-kmd/evidence/perf_1219/icd0100/opengl32_retail_v0.1.100.dll
TS=$PWD/voodoo-cleanroom/vcr-kmd/evidence/perf_1219/trilin/trishot.py
UG=voodoo-cleanroom/vcr-kmd/evidence/perf_1220/ubcolor/gate
TG=voodoo-cleanroom/vcr-kmd/evidence/perf_1220/trilist/gate
RESTORE=voodoo-cleanroom/vcr-kmd/evidence/perf_1219/lsplit/restore_icd.py
[ "$(md5sum < "$D105" | cut -c1-8)" = d5f799ba ] || { echo "!!! $D105 is not d5f799ba"; exit 1; }
[ "$(md5sum < "$D100" | cut -c1-8)" = aa5b20e2 ] || { echo "!!! $D100 is not aa5b20e2"; exit 1; }
echo "start $(date +%H:%M:%S)"
python3 $TG/box_state.py > $E/box_state_before.txt 2>&1 \
  || { cat $E/box_state_before.txt; echo "!!! .124 is not as the gate expects - not run"; exit 1; }
python3 scripts/fleet/deployhold.py hold 192.168.1.124 150 "ICD 0.1.105 texround gate (icd0105tr/run_gate.sh)" || exit 1
trap 'python3 scripts/fleet/deployhold.py release 192.168.1.124' EXIT

python3 $UG/icdlog.py clear || echo "!!! icdlog clear"
V56K_CLEANROOM_ICD=$D105 python3 scripts/benchmarks/v56k_aa_round.py --host 192.168.1.124 --cfg 5 --no-shots \
  --cell-timeout 2400 --cells-file $E/cells_tr.json --outdir $E/round_tr > $E/round_tr.log 2>&1 \
  || echo "!!! round tr rc=$?"
grep -hE "\] +\[|STOP|REFUSED|Traceback|wrong-|FORCE" $E/round_tr.log
python3 $UG/icdlog.py fetch $E/icdlog_tr.log || echo "!!! icdlog tr"
grep -a -c "texround: RETROGL_TEXROUND=1" $E/icdlog_tr.log | sed 's/^/blocks with TEXROUND on: /'
grep -a -c "texround: RETROGL_TEXROUND=0" $E/icdlog_tr.log | sed 's/^/blocks with TEXROUND off: /'

shot() {   # shot <label> <depth> [trishot args...]
  local label=$1 depth=$2; shift 2
  V56K_CLEANROOM_ICD=$D105 TRISHOT_DIR=$PWD/$E/shots python3 $TS $label --depth $depth \
    --cvar r_ext_compressed_textures=0 "$@" --title quake3 --lane retrogl --at 300 \
    > $E/trishot_$label.log 2>&1 || echo "!!! trishot $label rc=$?"
  grep -hE "^still:|Traceback|Error" $E/trishot_$label.log | head -3
}
for d in 32 16; do
  shot t${d}_ref $d --cvar r_texturebits=32
  shot t${d}_on  $d --cvar r_texturebits=16
  shot t${d}_off $d --cvar r_texturebits=16 --env RETROGL_TEXROUND=0
done
python3 $E/trpsnr.py $E/shots 32 16 | tee $E/trpsnr.txt || echo "!!! trpsnr rc=$?"

python3 $RESTORE --icd $D100 --want aa5b20e2 --local || echo "!!! restore rc=$?"
python3 $TG/box_state.py | tee $E/box_state_after.txt
echo "done $(date +%H:%M:%S)"
