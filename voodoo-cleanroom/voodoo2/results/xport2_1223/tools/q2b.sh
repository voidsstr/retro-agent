#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# q2b.sh <outdir> <mglx.dll> <g2rec fake glide2x.dll> - one Quake II demo1 timedemo under Wine
# over mglx in step B (MGLX_TRANSPORT=0: every triangle a Glide call) and g2rec's FAKE glide2x,
# every frame logged (no G2REC_FRAMES), in docker image retro-wine-gl:bookworm: no network, its
# own Xvfb inside the container, no sound. The q2wine.sh pattern (voodoo-cleanroom/minigl/wine),
# one run. id's files are copied from the staged library; 3dfx's 3dfxgl.dll is never copied.
set -euo pipefail
O="$(mkdir -p "$1" && cd "$1" && pwd)"; MGLX=$2; FAKE=$3
Q2DIR="${Q2DIR:-/mnt/retro-share/Files/Games-Library/Quake2Win9x}"
mkdir -p "$O/q2/baseq2"
cp -u "$Q2DIR/quake2.exe" "$Q2DIR/ref_gl.dll" "$O/q2/"
for f in gamex86.dll pak0.pak pak1.pak pak2.pak; do cp -u "$Q2DIR/baseq2/$f" "$O/q2/baseq2/"; done
cp -ru "$Q2DIR/baseq2/players" "$O/q2/baseq2/"
for f in quake2.exe ref_gl.dll baseq2/pak0.pak baseq2/pak1.pak; do
    [ "$(stat -c %s "$Q2DIR/$f")" = "$(stat -c %s "$O/q2/$f")" ] || { echo "copy of $f not whole"; exit 1; }
done
[ ! -e "$O/q2/3dfxgl.dll" ] || { echo "3dfxgl.dll in the run folder - refusing"; exit 1; }
rm -f "$O/q2/baseq2/autoexec.cfg" "$O/q2/baseq2/config.cfg"
printf 'set logfile "2"\nset cl_maxfps "1000"\nset timedemo "1"\ndemomap demo1.dm2\nset nextserver "quit"\n' \
    >"$O/q2/baseq2/bench.cfg"
cp "$MGLX" "$O/q2/mglx.dll"; cp "$FAKE" "$O/q2/glide2x.dll"
md5sum "$O/q2/mglx.dll" "$O/q2/glide2x.dll" | sed "s|$O/||" >"$O/dlls.txt"
cat >"$O/container.sh" <<'EOS'
#!/bin/sh
export WINEDEBUG=-all WINEDLLOVERRIDES="mscoree,mshtml=" HOME=/tmp/home WINEPREFIX=/tmp/home/wp32 WINEARCH=win32 DISPLAY=:7
mkdir -p /tmp/home/wp32
Xvfb :7 -screen 0 1024x768x24 -nolisten tcp >/tmp/xvfb.log 2>&1 &
sleep 2
timeout 300 wineboot -i >/dev/null 2>&1 || echo "wineboot rc=$?"
cd /w/q2
mkdir -p /w/runB
rm -f baseq2/qconsole.log baseq2/config.cfg /w/runB/*.log
MGLX_STRICT=1 MGLX_TRANSPORT=0 MGLX_LOG='Z:\w\runB\mglx.log' G2REC_LOG='Z:\w\runB\g2rec.log' \
G2REC_FRESH=1 G2REC_MAX=3500000000 \
    timeout 2400 wine quake2.exe +set logfile 2 +set vid_ref gl +set gl_driver mglx \
    +set gl_mode 3 +set vid_fullscreen 0 +set s_initsound 0 +set cd_nocd 1 +exec bench.cfg \
    >/w/runB/stdout.txt 2>&1
echo "runB rc=$?"
cp baseq2/qconsole.log /w/runB/qconsole.log 2>/dev/null || echo "runB: no qconsole.log"
EOS
chmod +x "$O/container.sh"
NAME="xport2-q2b-$$-$(date +%s)"
rc=0
timeout 3000 docker run --rm --init --network none --name "$NAME" --user "$(id -u):$(id -g)" \
    -v "$O:/w" retro-wine-gl:bookworm /w/container.sh 2>&1 | tr -d '\r' | tee "$O/run.txt" || rc=$?
[ "$rc" -eq 0 ] || { docker rm -f "$NAME" >/dev/null 2>&1 || true; echo "container rc $rc"; }
R=$O/runB ok=1
grep -qx "runB rc=0" "$O/run.txt" || { echo "FAIL: quake2.exe did not exit 0"; ok=0; }
grep -E '^[0-9]+ frames, [0-9.]+ seconds: [0-9.]+ fps' "$R/qconsole.log" || { echo "FAIL: no timedemo line"; ok=0; }
! grep -q '^!!!' "$R/mglx.log" || { echo "FAIL: !!! in mglx.log"; grep '^!!!' "$R/mglx.log" | head; ok=0; }
grep -q '^summary wglDeleteContext:' "$R/mglx.log" || { echo "FAIL: no clean mglx shutdown"; ok=0; }
grep -m1 '^pkt: ' "$R/mglx.log" || { echo "FAIL: no 'pkt:' line in mglx.log"; ok=0; }
! grep -q '^!!!' "$R/g2rec.log" || { echo "FAIL: !!! in g2rec.log"; grep '^!!!' "$R/g2rec.log" | head -5; ok=0; }
! grep -q '^@cap' "$R/g2rec.log" || { echo "FAIL: g2rec's log was capped"; ok=0; }
grep -q '^@end at=grGlideShutdown' "$R/g2rec.log" || { echo "FAIL: no @end at=grGlideShutdown"; ok=0; }
ls -la "$R"
[ "$ok" = 1 ] && echo "q2b: PASS" || { echo "q2b: FAILED"; exit 1; }
