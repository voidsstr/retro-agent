#!/bin/sh
# DOOM 3 at d3sky's viewpoints on Mesa llvmpipe (Wine 8, win32 prefix, Xvfb), as a reference
# for voodoo-cleanroom/vcr-kmd/evidence/perf_1217/d3sky: its own cfg (CFG, under /w), its
# resolution and cvars (1024x768, image_useNormalCompression 1, r_skipParticles 1), the ARB
# backend DOOM 3 chose on our ICD, r_useVertexBuffers 0, windowed. Shots and qconsole.log
# go to /w/<OUT>/. No s_noSound (see run_ref.sh). The CD key file as in run_ref.sh.
# Screenshots: DOOM 3's reads GL_FRONT after the swap, which reads back all black here (Wine +
# llvmpipe). r_frontBuffer 1 fixes that for a timedemo (run_ref.sh), but a `map` game drawn into
# the front buffer STALLS after the load (the main thread asleep in a futex, llvmpipe idle, the
# display left on the splash). So here: FB=0 (r_frontBuffer 0) and XCAP=1 - the X display every
# 5 s is the reference; the 1024x768 client area is at (7, 45) of the 1280x1024 screen.
# Under Wine the cfg's early `wait`s drain while the map loads, so the cfg waits 4 x 300 frames
# after each `map` before god/notarget/noclip/setviewpos (spots.cfg); with one wait the shot was
# taken at the spawn point. com_fixedTic 1 broke the cfg's sequencing (no map loaded at all).
# FB sets r_frontBuffer (default 1), SPOT_SETS adds +set arguments, XCAP=1 captures the display.
# NOQ=1 loads OpenGL through d3noq.dll (beside this script; source d3noq.c), DOOM 3's r_glDriver.
# llvmpipe DIVIDES a cube-map lookup by q, where the GL spec ignores q, and DOOM 3's ARB path puts
# the eye position into the reflection's q (q = 1 + t.r, the texture matrix is the transposed
# modelview), so without it the reference reflects the OPPOSITE direction wherever q < 0. The
# shim zeroes that matrix's q row and nothing else; its counts go to <OUT>/d3noq.log.
#   docker run --rm --network none -e CFG=spots.cfg -e OUT=spots -e FB=0 -e XCAP=1 [-e NOQ=1] \
#     -v <Doom3 tree>:/d3:ro -v <dir>:/w retro-wine-gl:bookworm sh /w/run_spots.sh
export WINEDEBUG=-all WINEDLLOVERRIDES="mscoree,mshtml=" HOME=/tmp/home
mkdir -p /tmp/home
export WINEPREFIX=/tmp/wp32 WINEARCH=win32 DISPLAY=:7
Xvfb :7 -screen 0 1280x1024x24 -nolisten tcp >/dev/null 2>&1 &
sleep 2
timeout 400 wineboot -i >/dev/null 2>&1 || echo "wineboot rc=$?"
C=$WINEPREFIX/drive_c
S=$C/d3save/base
mkdir -p $S /w/$OUT
cp /d3/base/doomkey $S/doomkey
cp /w/$CFG $S/d3spots.cfg
OUTDIR=/w/$OUT
NOQ_SET=""
if [ "$NOQ" = 1 ]; then
  cp /w/d3noq.dll $C/d3noq.dll
  NOQ_SET='+set r_glDriver C:\d3noq.dll'
  export NOQ_LOG="Z:$(printf '%s' "$OUTDIR" | tr / '\\')\\d3noq.log"
fi
cd /d3
t0=$(date +%s)
wine DOOM3.exe +set fs_basepath 'Z:\d3' +set fs_savepath 'C:\d3save' +set fs_cdpath '' \
  +set logFile 2 +set r_mode -1 +set r_customWidth 1024 +set r_customHeight 768 \
  +set r_fullscreen 0 +set r_swapInterval 0 +set r_renderer arb +set r_useVertexBuffers 0 \
  +set com_machineSpec 0 +execMachineSpec +set image_useNormalCompression 1 \
  +set r_skipParticles 1 +set r_frontBuffer ${FB:-1} $NOQ_SET $SPOT_SETS +gfxInfo +exec d3spots.cfg \
  >/w/$OUT/wine.out 2>&1 &
# the X display every 5 s (XCAP=1) - with FB=0 the screenshots read back black, the display does not
if [ "$XCAP" = 1 ]; then ( k=0; while [ $k -lt 400 ]; do sleep 5; xwd -root -silent -out /w/$OUT/x_$(printf %03d $k).xwd; k=$((k+1)); done ) & fi
while :; do
  sleep 10
  el=$(( $(date +%s) - t0 ))
  if ps aux | grep -q "[w]inedbg"; then echo "CRASH after ${el}s"; xwd -root -silent -out /w/$OUT/crash.xwd; break; fi
  if ! ps aux | grep -q "[D]OOM3.exe"; then echo "DOOM3 ended after ${el}s"; break; fi
  if [ $el -gt 3000 ]; then echo "timeout after ${el}s"; xwd -root -silent -out /w/$OUT/timeout.xwd; break; fi
done
cp $S/qconsole.log /w/$OUT/ 2>/dev/null
cp $S/screenshots/*.tga /w/$OUT/ 2>/dev/null
ls /w/$OUT
wineserver -k
chown -R 1000:1000 /w 2>/dev/null || true
