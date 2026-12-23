#!/bin/sh
export WINEDEBUG=-all WINEDLLOVERRIDES="mscoree,mshtml=" HOME=/tmp/home WINEPREFIX=/tmp/home/wp32 WINEARCH=win32
mkdir -p /tmp/home/wp32
timeout 300 wineboot -i >/dev/null 2>&1 || echo "wineboot rc=$?"
cd /w
timeout 1200 wine pkttime.exe time 'Z:\w\demo1.pktrec' 'Z:\w\time.txt' 3 >/w/time.stdout.txt 2>&1
echo "time rc=$?"
