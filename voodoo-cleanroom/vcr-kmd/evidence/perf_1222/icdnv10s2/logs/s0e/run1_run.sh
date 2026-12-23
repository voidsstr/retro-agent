#!/bin/bash
# nv10s0e_d3wine.sh's container half (written by it). /d3 = the local Doom3 tree, /o = run<no>.
export WINEDEBUG=-all HOME=/tmp/home
export WINEDLLOVERRIDES="opengl32=n,b;mscoree,mshtml="
mkdir -p /tmp/home
export WINEPREFIX=/tmp/wp32 WINEARCH=win32 DISPLAY=:7
Xvfb :7 -screen 0 1024x768x24 -nolisten tcp >/dev/null 2>&1 &
sleep 2
timeout 400 wineboot -i >/dev/null 2>&1 || echo "wineboot rc=$?" >> /o/run.txt
C=$WINEPREFIX/drive_c
S=$C/d3save/base
mkdir -p $S
cp /d3/base/doomkey $S/doomkey
if [ "$FRAMES" -gt 0 ]; then
  printf 'wait %d\nquit\n' "$FRAMES" > $S/s0e.cfg
  DEMO="+timedemo demo1 +exec s0e.cfg"
else
  DEMO="+timeDemoQuit demo1"
fi
cd /d3
t0=$(date +%s)
RETROGL_NV10=flat RETROGL_NV10_TRACE='Z:\o\nv10.trace' RETROGL_NV10_TRACE_MB=$TRACEMB \
GLIDE3REC_BOARD=napalm \
wine DOOM3.exe +set fs_basepath 'Z:\d3' +set fs_savepath 'C:\d3save' +set fs_cdpath '' \
  +set logFile 2 +set r_mode -1 +set r_customWidth 640 +set r_customHeight 480 \
  +set r_fullscreen 0 +set r_swapInterval 0 +set r_renderer nv10 \
  +set r_useVertexBuffers 0 \
  +set com_machineSpec 0 +execMachineSpec +set image_useNormalCompression 1 \
  +gfxInfo $DEMO > /o/wine.out 2>&1 &
WPID=$!
st="?"
while :; do
  sleep 5
  el=$(( $(date +%s) - t0 ))
  if ! kill -0 $WPID 2>/dev/null; then wait $WPID; st="exited rc=$? after ${el}s"; break; fi
  if [ $el -gt "$LIMIT" ]; then st="TIMEOUT after ${el}s - killed, no clean quit"; break; fi
done
# the wine launcher can return before DOOM3.exe has gone: wait for the process itself
k=0
while pgrep -f "DOOM3.ex[e]" >/dev/null && [ $k -lt 120 ]; do sleep 1; k=$((k+1)); done
pgrep -f "DOOM3.ex[e]" >/dev/null && st="$st; DOOM3.exe STILL RUNNING ${k}s later - killed"
echo "doom3: $st" >> /o/run.txt
cp $S/qconsole.log /o/ 2>/dev/null || echo "(no qconsole.log)" >> /o/run.txt
cp $C/retrogl.log /o/ 2>/dev/null || echo "(no C:\\retrogl.log)" >> /o/run.txt
ls -la $S >> /o/run.txt 2>&1
wineserver -k 2>/dev/null
chown -R "${HOSTUID:-1000}:${HOSTGID:-1000}" /o
exit 0
