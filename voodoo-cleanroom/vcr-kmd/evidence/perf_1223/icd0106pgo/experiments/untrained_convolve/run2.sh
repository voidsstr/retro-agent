#!/bin/bash
export WINEDEBUG=-all WINEPREFIX=/tmp/wp WINEARCH=win32 HOME=/tmp/home WINEDLLOVERRIDES="mscoree,mshtml="
mkdir -p /tmp/home
timeout 300 wineboot -i >/dev/null 2>&1 || echo "wineboot rc=$?"
cd /w
while read name rva rest; do for m in 0 1; do wine conv2.exe "Z:\\w\\dlls\\$name.dll" $rva $m > /w/out2/$name-$m.txt 2>/w/out2/$name-$m.err; echo "$name mode $m rc=$?"; done; done < /w/rvas.txt
wineserver -k 2>/dev/null
chown -R "${HOSTUID:-1000}:${HOSTGID:-1000}" /w/out2
