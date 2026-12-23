#!/bin/sh
export WINEDEBUG=-all WINEDLLOVERRIDES="mscoree,mshtml=" HOME=/tmp/home WINEPREFIX=/tmp/home/wp32 WINEARCH=win32
mkdir -p /tmp/home/wp32
timeout 300 wineboot -i >/dev/null 2>&1 || echo "wineboot rc=$?"
cd /w
for k in 0 1 2; do
    timeout 1200 wine pkttime.exe timeu 'Z:\w\demo1.pktrec' "Z:\\w\\timeu_$k.txt" 3 >/w/timeu_$k.stdout.txt 2>&1
    echo "timeu $k rc=$?"
done
