#!/bin/sh
export WINEDEBUG=-all WINEDLLOVERRIDES="mscoree,mshtml=" HOME=/tmp/home WINEPREFIX=/tmp/home/wp32 WINEARCH=win32
mkdir -p /tmp/home/wp32
timeout 300 wineboot -i >/dev/null 2>&1 || echo "wineboot rc=$?"
cd /w
timeout 900 wine pkttime.exe check 'Z:\w\demo1.pktrec' 'Z:\w\check.txt' >/w/check.stdout.txt 2>&1
echo "check rc=$?"
timeout 900 wine pkttime.exe checku 'Z:\w\demo1.pktrec' 'Z:\w\checku.txt' >/w/checku.stdout.txt 2>&1
echo "checku rc=$?"
timeout 1200 wine pkttime.exe timeu 'Z:\w\demo1.pktrec' 'Z:\w\timeu.txt' 3 >/w/timeu.stdout.txt 2>&1
echo "timeu rc=$?"
timeout 3000 wine pkttime.exe traceu 'Z:\w\demo1.pktrec' 'Z:\w\demo1u.trace' 50 >/w/traceu.stdout.txt 2>&1
echo "traceu rc=$?"
