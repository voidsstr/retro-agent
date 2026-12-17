#!/bin/sh
export WINEDEBUG=-all WINEPREFIX=/tmp/wp WINEDLLOVERRIDES="mscoree,mshtml="
Xvfb :7 -screen 0 1024x768x24 -nolisten tcp >/dev/null 2>&1 &
export DISPLAY=:7
sleep 2
timeout 180 wineboot -i >/dev/null 2>&1 || echo "wineboot rc=$?"
cd /w
run() { name=$1; shift; timeout 120 wine glide2probe.exe --dll glide2x.dll --log "Z:\\w\\$name.log" "$@" >/dev/null 2>&1; echo "$name rc=$?"; }
run plain --frames 5
run seq --reopen 8:0:2:1 --hold 1 --frames 5
run ue1_same --ue1 --killfocus same --hold 3 --frames 5
run ue1_thread --ue1 --killfocus thread --hold 5 --frames 5
run ue1_natural --ue1 --hold 2 --frames 5
