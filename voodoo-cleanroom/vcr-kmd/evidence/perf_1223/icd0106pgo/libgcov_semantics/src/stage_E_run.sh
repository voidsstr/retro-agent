#!/bin/bash
# icdpgo t2: does libgcov merge into a .gcda written by ANOTHER build of the same source? (container half)
export WINEDEBUG=-all WINEPREFIX=/tmp/wp WINEARCH=win32 HOME=/tmp/home WINEDLLOVERRIDES="mscoree,mshtml="
mkdir -p /tmp/home
timeout 300 wineboot -i >/dev/null 2>&1 || echo "wineboot rc=$?"
C=$WINEPREFIX/drive_c
cd /w
step() {  # label dll works
  cp /w/pgot_$2.dll /w/pgot.dll
  wine drv.exe $3 0 0 free > /dev/null 2>&1; echo "$1: pgot_$2.dll, $3 work calls, rc=$?"
  mkdir -p /w/out/$1; cp -a $C/pgo/. /w/out/$1/
}
step E1 A 3
step E2 B 2
step E3 A 1
rm -rf $C/pgo
step R1 R1 3
step R2 R2 2
wineserver -k 2>/dev/null
chown -R "${HOSTUID:-1000}:${HOSTGID:-1000}" /w/out
