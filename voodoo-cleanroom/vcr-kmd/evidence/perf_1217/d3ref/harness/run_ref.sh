#!/bin/sh
# DOOM 3 demo1 on a full OpenGL implementation (Mesa llvmpipe, Wine 8, win32 prefix, Xvfb),
# as a reference for the V5 captures of voodoo-cleanroom/vcr-kmd/evidence/perf_1216/facesky:
# facesky's own command line and wait/screenshot cfg (shots at demo frames 100, 200 ... 2100),
# with r_renderer arb (the backend DOOM 3 chose on our ICD: "using ARB renderSystem"),
# r_useVertexBuffers 0 (DOOM 3's vertices in its own memory, as ICD 0.1.95's default leaves
# them; the ARB path's colour pointer reads the wrong buffer object on ANY driver), windowed.
# NOT s_noSound 1: with it DOOM 3 loads no sound samples and the demo's recorded sound commands
# then read a NULL sample (idSoundSample::LengthIn44kHzSamples, DOOM3.exe+0xe8f40) - a crash.
# The container has no audio device, so DirectSound fails at init and DOOM 3 runs silent.
# r_frontBuffer 1: DOOM 3's screenshot reads GL_FRONT after the swap, which read back all
# black here (Wine + llvmpipe, every one of 21 frames); drawing into the front buffer makes
# the read see the frame (a timedemo only - see run_spots.sh). REF_SETS adds further +set
# arguments; OUT names the output folder under /w (default out). For ENVSET, run
# mkcubesets.py <the /w folder> first. The image is ../Dockerfile's, built as retro-wine-gl:bookworm.
# NOQ=1 loads OpenGL through d3noq.dll (beside this script; source d3noq.c), DOOM 3's r_glDriver.
# llvmpipe DIVIDES a cube-map lookup by q, where the GL spec ignores q, and DOOM 3's ARB path puts
# the eye position into the reflection's q (q = 1 + t.r, the texture matrix is the transposed
# modelview), so without it the reference reflects the OPPOSITE direction wherever q < 0. The
# shim zeroes that matrix's q row and nothing else; its counts go to <OUT>/d3noq.log.
#   docker run --rm --network none [-e NOQ=1] [-e XCAP=1] [-e ENVSET=faceid|uvid|black|white] [-e OUT=<name>] \
#     -v <Doom3 tree>:/d3:ro -v <dir>:/w \
#     retro-wine-gl:bookworm sh /w/run_ref.sh
export WINEDEBUG=-all WINEDLLOVERRIDES="mscoree,mshtml=" HOME=/tmp/home
mkdir -p /tmp/home
export WINEPREFIX=/tmp/wp32 WINEARCH=win32 DISPLAY=:7
Xvfb :7 -screen 0 1024x768x24 -nolisten tcp >/dev/null 2>&1 &
sleep 2
timeout 400 wineboot -i >/dev/null 2>&1 || echo "wineboot rc=$?"
C=$WINEPREFIX/drive_c
O=/w/${OUT:-out}
S=$C/d3save/base
mkdir -p $S $O
# the CD key: DOOM 3 reads <fs_savepath>/base/doomkey (on the box both paths are the game
# folder); without it the main menu asks for a key and the timedemo never starts
cp /d3/base/doomkey $S/doomkey
OUTDIR=$O
NOQ_SET=""
if [ "$NOQ" = 1 ]; then
  cp /w/d3noq.dll $C/d3noq.dll
  NOQ_SET='+set r_glDriver C:\d3noq.dll'
  export NOQ_LOG="Z:$(printf '%s' "$OUTDIR" | tr / '\\')\\d3noq.log"
fi
# ENVSET=<name>: every gen1/gen2/bland cube face replaced by /w/<name>/env/*.tga - loose files
# in fs_savepath are searched before basepath's pk4s. faceid: one solid colour per face (px red,
# nx cyan, py green, ny magenta, pz blue, nz yellow), so a reflection shows which face it
# samples; uvid: R = s, G = t inside the face, B = 51 x the face index (px 0 ... nz 255), so it
# also shows where in the face; black: every face black, so the reflection adds nothing (the blend
# is dst + src x dst_alpha) and <set> - black is the reflection alone; white: every face white, the
# divisor for uvid (mkcubesets.py). FACEID=1 is ENVSET=faceid.
[ "$FACEID" = 1 ] && ENVSET=faceid
if [ -n "$ENVSET" ]; then mkdir -p $S/env && cp /w/$ENVSET/env/*.tga $S/env/; fi
: > $S/facesky.cfg
i=0; while [ $i -lt 21 ]; do printf 'wait 100\nscreenshot\n' >> $S/facesky.cfg; i=$((i+1)); done
cd /d3
t0=$(date +%s)
wine DOOM3.exe +set fs_basepath 'Z:\d3' +set fs_savepath 'C:\d3save' +set fs_cdpath '' \
  +set logFile 2 +set r_mode -1 +set r_customWidth 640 +set r_customHeight 480 \
  +set r_fullscreen 0 +set r_swapInterval 0 +set r_renderer arb \
  +set r_useVertexBuffers 0 +set r_frontBuffer 1 $NOQ_SET $REF_SETS \
  +set com_machineSpec 0 +execMachineSpec +set image_useNormalCompression 1 \
  +gfxInfo +timedemo demo1 +exec facesky.cfg >$O/wine.out 2>&1 &
# the X display every 4 s while the demo plays (XCAP=1): an independent view of what was drawn
if [ "$XCAP" = 1 ]; then ( k=0; while [ $k -lt 60 ]; do sleep 4; xwd -root -silent -out $O/x_$k.xwd; k=$((k+1)); done ) & fi
while :; do
  sleep 10
  n=$(ls $S/screenshots 2>/dev/null | wc -l)
  el=$(( $(date +%s) - t0 ))
  if grep -q "frames rendered in" $S/qconsole.log 2>/dev/null && [ "$n" -ge 21 ]; then echo "done in ${el}s, $n shots"; break; fi
  if ! pgrep -f "DOOM3.ex[e]" >/dev/null; then echo "DOOM3 gone after ${el}s, $n shots"; break; fi
  if [ $el -gt 2400 ]; then echo "timeout after ${el}s, $n shots"; break; fi
  [ $((el % 60)) -lt 10 ] && echo "${el}s: $n shots"
done
sleep 3
xwd -root -silent -out $O/screen.xwd
cp $S/qconsole.log $O/ 2>/dev/null
cp $S/screenshots/*.tga $O/ 2>/dev/null
wineserver -k
chown -R 1000:1000 /w 2>/dev/null || true
