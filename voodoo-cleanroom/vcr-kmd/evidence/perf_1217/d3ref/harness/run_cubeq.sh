#!/bin/sh
# Build cubeq.exe and run it on the reference's OpenGL (retro-wine-gl:bookworm: Wine 8.0, Mesa 22.3.6
# llvmpipe) with d3noq.dll beside it. Run from this folder; prints the answers and d3noq's counts.
set -e
T=$(mktemp -d)
i686-w64-mingw32-gcc -O1 -o $T/cubeq.exe cubeq.c -lopengl32 -lgdi32
cp d3noq.dll $T/
cat > $T/run.sh <<'IN'
export WINEDEBUG=-all WINEDLLOVERRIDES="mscoree,mshtml=" HOME=/tmp/home WINEPREFIX=/tmp/wp32 WINEARCH=win32 DISPLAY=:7
mkdir -p /tmp/home
Xvfb :7 -screen 0 1024x768x24 -nolisten tcp >/dev/null 2>&1 &
sleep 2
timeout 400 wineboot -i >/dev/null 2>&1
cd /w && NOQ_LOG='Z:\w\d3noq.log' timeout 60 wine cubeq.exe 2>&1 | tr -d '\r'
wineserver -k
cat /w/d3noq.log
IN
docker run --rm --network none -v $T:/w retro-wine-gl:bookworm sh /w/run.sh 2>&1 | grep -v '^$'
docker run --rm --network none -v $T:/w retro-wine-gl:bookworm rm -rf /w/d3noq.log
rm -rf $T
