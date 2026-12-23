#!/bin/sh
# SPDX-License-Identifier: MIT
# wine.sh <q2pkt out> <outdir> - record Quake II demo1's step C batches under Wine, then run
# pkttime on them there. Part of mglx (voodoo-cleanroom/minigl), MIT licence: see ../../README.md.
#
#   <q2pkt out>   a finished minigl/wine/q2pkt.sh output: its q2/ tree (quake2.exe, the paks,
#                 bench.cfg - the timedemo) and g2rec's FAKE glide2x.dll in it, which gives mglx
#                 a transport and decodes nothing here (G2REC_FRAMES=1). The fake builds the
#                 layout as the fork does: unpacked colour unless that run set Q2PKT_COLOUR=packed
#   <outdir>      build.sh's output goes here, then:
#     q2rec/            the tree again (small files copied, the paks hard-linked), with
#                       mglx_rec.dll as mglx.dll
#     demo1.pktrec      the recording: frames $PKTTIME_FRAMES (default the 20 frames q2pkt's
#                       pktdiff compares: 300-303,400-403,500-503,600-603,700-703)
#     check.txt         pkttime check: one pass each, the replay's checks
#     time.txt          pkttime time (reps 3): the host CPU's clocks - NOT a P54C figure
#     demo1.trace(.idx) pkttime trace, one batch in $PKTTIME_EVERY (50; 0 = no trace)
#     run.txt           the container's output
# docker image retro-wine-gl:bookworm (Wine 8, Xvfb inside, no network, no sound). Exit 0 all
# ran and every check passed, 1 something failed, 2 not run (no docker, no q2pkt output).
set -u
[ $# -ge 2 ] || { echo "usage: wine.sh <q2pkt out> <outdir>"; exit 2; }
HERE=$(cd "$(dirname "$0")" && pwd)
Q2O=$(cd "$1" 2>/dev/null && pwd) || { echo "no $1"; exit 2; }
mkdir -p "$2"
OUT=$(cd "$2" && pwd)
IMAGE="${MGLX_WINE_IMAGE:-retro-wine-gl:bookworm}"
FRAMES="${PKTTIME_FRAMES:-300-303,400-403,500-503,600-603,700-703}"
EVERY="${PKTTIME_EVERY:-50}"
NAME="mglx-pkttime-$$"

command -v docker >/dev/null || { echo "NO docker - NOT run"; exit 2; }
docker image inspect "$IMAGE" >/dev/null 2>&1 || { echo "NO docker image $IMAGE - NOT run"; exit 2; }
for f in quake2.exe ref_gl.dll glide2x.dll baseq2/pak0.pak baseq2/bench.cfg; do
    [ -f "$Q2O/q2/$f" ] || { echo "no $Q2O/q2/$f - run minigl/wine/q2pkt.sh first"; exit 2; }
done
[ -f "$Q2O/g2rec/fake/glide2x.dll" ] &&
    cmp -s "$Q2O/g2rec/fake/glide2x.dll" "$Q2O/q2/glide2x.dll" ||
    { echo "$Q2O/q2/glide2x.dll is not g2rec's fake - NOT run"; exit 2; }
[ ! -e "$Q2O/q2/3dfxgl.dll" ] || { echo "3dfxgl.dll is in $Q2O/q2 - NOT run"; exit 2; }

sh "$HERE/build.sh" "$OUT" >"$OUT/build.log" 2>&1 || { cat "$OUT/build.log"; echo "build FAILED"; exit 1; }

rm -rf "$OUT/q2rec"
mkdir -p "$OUT/q2rec/baseq2"
cp "$Q2O/q2/quake2.exe" "$Q2O/q2/ref_gl.dll" "$Q2O/q2/glide2x.dll" "$OUT/q2rec/"
cp "$OUT/mglx_rec.dll" "$OUT/q2rec/mglx.dll"
for f in "$Q2O"/q2/baseq2/*; do
    b=$(basename "$f")
    case "$b" in
        *.pak) ln "$f" "$OUT/q2rec/baseq2/$b" 2>/dev/null || cp "$f" "$OUT/q2rec/baseq2/$b" ;;
        autoexec.cfg|config.cfg|qconsole.log) ;;
        *) cp -r "$f" "$OUT/q2rec/baseq2/" ;;
    esac
done
rm -f "$OUT"/demo1.pktrec "$OUT"/check.txt "$OUT"/time.txt "$OUT"/demo1.trace "$OUT"/demo1.trace.idx

cat >"$OUT/container.sh" <<EOS
#!/bin/sh
export WINEDEBUG=-all WINEDLLOVERRIDES="mscoree,mshtml=" HOME=/tmp/home WINEPREFIX=/tmp/home/wp32 WINEARCH=win32 DISPLAY=:7
mkdir -p /tmp/home/wp32
Xvfb :7 -screen 0 1024x768x24 -nolisten tcp >/tmp/xvfb.log 2>&1 &
sleep 2
timeout 300 wineboot -i >/dev/null 2>&1 || echo "wineboot rc=\$?"
cd /w/q2rec
rm -f baseq2/qconsole.log baseq2/config.cfg
env MGLX_STRICT=1 MGLX_LOG='Z:\\w\\mglx_rec.log' MGLX_PKTREC='Z:\\w\\demo1.pktrec' \\
    MGLX_PKTREC_FRAMES="$FRAMES" G2REC_LOG='Z:\\w\\g2rec.log' G2REC_FRAMES=1 G2REC_FRESH=1 \\
    timeout 900 wine quake2.exe +set logfile 2 +set vid_ref gl +set gl_driver mglx \\
    +set gl_mode 3 +set vid_fullscreen 0 +set s_initsound 0 +set cd_nocd 1 +exec bench.cfg \\
    >/w/q2.stdout.txt 2>&1
echo "record rc=\$?"
cp baseq2/qconsole.log /w/qconsole.log 2>/dev/null || echo "no qconsole.log"
cd /w
timeout 600 wine pkttime.exe check 'Z:\\w\\demo1.pktrec' 'Z:\\w\\check.txt' >/w/check.stdout.txt 2>&1
echo "check rc=\$?"
timeout 900 wine pkttime.exe time 'Z:\\w\\demo1.pktrec' 'Z:\\w\\time.txt' 3 >/w/time.stdout.txt 2>&1
echo "time rc=\$?"
if [ "$EVERY" != 0 ]; then
    timeout 3000 wine pkttime.exe trace 'Z:\\w\\demo1.pktrec' 'Z:\\w\\demo1.trace' $EVERY >/w/trace.stdout.txt 2>&1
    echo "trace rc=\$?"
fi
EOS
chmod +x "$OUT/container.sh"

rc=0
timeout 4800 docker run --rm --init --network none --name "$NAME" --user "$(id -u):$(id -g)" \
    -v "$OUT:/w" "$IMAGE" /w/container.sh 2>&1 | tr -d '\r' | tee "$OUT/run.txt" || rc=$?
if [ "$rc" -ne 0 ]; then
    docker rm -f "$NAME" >/dev/null 2>&1 || true   # ours, by the name we gave it
    echo "the container did not finish (rc $rc)"
    exit 1
fi
ok=1
grep -q '^record rc=0' "$OUT/run.txt" || { echo "FAIL: Quake II with the recorder did not exit 0"; ok=0; }
grep -q 'pktrec: [0-9]* batches' "$OUT/mglx_rec.log" 2>/dev/null ||
    { echo "FAIL: the recorder did not finish its file (mglx_rec.log)"; ok=0; }
! grep -q '^!!!' "$OUT/mglx_rec.log" 2>/dev/null || { echo "FAIL: a '!!!' line in mglx_rec.log"; ok=0; }
for m in check time; do
    grep -q "^$m rc=0" "$OUT/run.txt" || { echo "FAIL: pkttime $m did not exit 0 ($m.txt)"; ok=0; }
    grep -q 'verdict=PASS' "$OUT/$m.txt" 2>/dev/null || { echo "FAIL: pkttime $m: no PASS"; ok=0; }
done
if [ "$EVERY" != 0 ]; then
    grep -q '^trace rc=0' "$OUT/run.txt" || { echo "FAIL: pkttime trace did not exit 0"; ok=0; }
fi
grep -h 'pktrec:' "$OUT/mglx_rec.log" 2>/dev/null
grep -h '^pass \|^check \|^trace ' "$OUT/time.txt" "$OUT/trace.stdout.txt" 2>/dev/null
[ "$ok" = 1 ] && { echo "pkttime under Wine: PASS ($OUT)"; exit 0; }
echo "pkttime under Wine: FAILED ($OUT)"
exit 1
