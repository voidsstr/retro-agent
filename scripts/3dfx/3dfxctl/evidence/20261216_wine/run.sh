#!/bin/sh
export WINEDEBUG=-all WINEDLLOVERRIDES="mscoree,mshtml="
export WINEPREFIX=/tmp/wp32 WINEARCH=win32 DISPLAY=:7
Xvfb :7 -screen 0 1024x768x24 -nolisten tcp >/dev/null 2>&1 &
sleep 2
timeout 400 wineboot -i >/dev/null 2>&1 || echo "wineboot rc=$?"
C=$WINEPREFIX/drive_c
cp /w/bin/retroicd.dll $C/windows/system32/retroicd.dll
cp /w/bin/glide3x_sys.dll $C/windows/system32/glide3x.dll
mkdir -p $C/Games/Quake3 $C/Games/UT $C/RETRO_AGENT
cp /w/bin/retrogl_q3.dll $C/Games/Quake3/retrogl.dll
cp /w/bin/glide3x_ut.dll $C/Games/UT/glide3x.dll
cp /w/bin/3dfxctl.exe $C/RETRO_AGENT/3dfxctl.exe
timeout 120 wine regedit /S 'Z:\w\setup.reg' >/dev/null 2>&1; echo "regedit rc=$?"
timeout 60 wineserver -w
cd $C/RETRO_AGENT
timeout 180 wine 3dfxctl.exe /vcr /report 'C:\report.txt' >/dev/null 2>&1; echo "panel rc=$?"
cp $C/report.txt /w/report.txt 2>/dev/null || echo "no report"
cp $C/RETRO_AGENT/3dfxctl.log /w/3dfxctl.log 2>/dev/null || true
