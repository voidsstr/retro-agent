#!/bin/bash
# icdpgo t1: libgcov dump/reset semantics under Wine (container half)
export WINEDEBUG=-all WINEPREFIX=/tmp/wp WINEARCH=win32 HOME=/tmp/home WINEDLLOVERRIDES="mscoree,mshtml="
mkdir -p /tmp/home
timeout 300 wineboot -i >/dev/null 2>&1 || echo "wineboot rc=$?"
C=$WINEPREFIX/drive_c
cd /w
snap() { mkdir -p /w/out/$1; cp -a $C/pgo/. /w/out/$1/ 2>/dev/null; cp $C/hooklog.txt /w/out/$1/hooklog.txt 2>/dev/null; ls -la $C/pgo > /w/out/$1/ls.txt 2>&1; }
echo "== A: 5 work, 10 swaps (every 10 -> one dump+reset), 3 work, TerminateProcess"
T_EVERY=10 wine drv.exe 5 10 3 term; echo "rc=$?"; snap A
echo "== B: 2 work, 10 swaps (dump+reset), 4 work, ExitProcess without FreeLibrary"
T_EVERY=10 wine drv.exe 2 10 4 exit; echo "rc=$?"; snap B
echo "== C: 1 work, 0 swaps, FreeLibrary"
T_EVERY=10 wine drv.exe 1 0 0 free; echo "rc=$?"; snap C
echo "== D: 3 work, 25 swaps (every 10 -> two dump+reset at 10 and 20), 0 work, term"
T_EVERY=10 wine drv.exe 3 25 0 term; echo "rc=$?"; snap D
wineserver -k 2>/dev/null
chown -R "${HOSTUID:-1000}:${HOSTGID:-1000}" /w/out
