#!/bin/sh
export WINEDEBUG=-all WINEDLLOVERRIDES="mscoree,mshtml=" HOME=/tmp/home
mkdir -p /tmp/home
export WINEPREFIX=/tmp/wp32 WINEARCH=win32 DISPLAY=:9
Xvfb :9 -screen 0 1024x768x24 -nolisten tcp >/dev/null 2>&1 &
sleep 2
timeout 900 wineboot -i >/dev/null 2>&1 || echo "wineboot rc=$?"
C=$WINEPREFIX/drive_c
cp /w/bin/retroicd.dll $C/windows/system32/retroicd.dll
cp /w/bin/glide3x_sys_nocaps.dll $C/windows/system32/glide3x.dll
mkdir -p $C/Games/Quake2 $C/Games/Quake3 $C/Games/SeriousSamSecondEncounter/Bin $C/Games/UnrealTournament436/System $C/RETRO_AGENT
cp /w/bin/retrogl_0186.dll $C/Games/Quake2/retrogl.dll
cp /w/bin/retrogl_r8.dll $C/Games/Quake3/retrogl.dll
cp /w/bin/glide3x_aaf.dll $C/Games/SeriousSamSecondEncounter/Bin/glide3x.dll
cp /w/bin/glide3x_osd.dll $C/Games/UnrealTournament436/System/glide3x.dll
cp /w/bin/3dfxctl.exe $C/RETRO_AGENT/3dfxctl.exe
timeout 180 wine regedit /S 'Z:\w\setup.reg' >/dev/null 2>&1; echo "regedit rc=$?"
timeout 120 wineserver -w
cd $C/RETRO_AGENT
timeout 300 wine 3dfxctl.exe /vcr /report 'C:\report.txt' >/dev/null 2>&1; echo "panel rc=$?"
cp $C/report.txt /w/report.txt 2>/dev/null || echo "no report"
cp $C/RETRO_AGENT/3dfxctl.log /w/3dfxctl.log 2>/dev/null || true
chown -R 1000:1000 /w 2>/dev/null || true
