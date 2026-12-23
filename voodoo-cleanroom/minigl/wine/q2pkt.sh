#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# q2pkt.sh - step B against step C in Quake II under Wine (WP8). Part of mglx
# (voodoo-cleanroom/minigl), MIT licence: see ../README.md.
#
# quake2.exe plays demo1 as a timedemo over mglx.dll (gl_driver mglx) and g2rec's FAKE
# glide2x.dll, which offers the transport (_fxV2XGetTransport@4, ABI 1) over a memory FIFO and
# decodes every packet mglx commits into its log. Four runs, each under MGLX_STRICT=1, in docker
# image retro-wine-gl:bookworm (Wine 8, Xvfb inside the container, no network, no sound):
#   runB   MGLX_TRANSPORT=0                    step B: every triangle a Glide call
#   runC   (nothing)                            step C: packet 3, the x87 bodies where built
#   runCc  MGLX_EMIT=c                          step C: the C emitter for every layout
#   runCv  MGLX_VALIDATE=1 G2REC_XPORT_V2TC=1   step C: mglx's validator, vertex continuation
#                                               live (forget() after its packets, checked)
# runB logs the frames Q2_FRAMES names; the three step C runs log every frame (G2REC_FRAMES=all,
# about 300 MB each, unflushed). Then voodoo2/tools/pktdiff.py reduces runB and runC to the same
# canonical per-frame triangle list in Q2_FRAMES - step B's Glide calls turned into packet words
# by the fork's packet oracle, fork_pktref_seq, built here from the fork checkout - and must find
# them SAME, and must find the packet streams of runC, runCc and runCv identical word for word in
# every frame of the timedemo (pktdiff.py stream --from-frame: the first timedemo frame is the
# frame count g2rec saw less the timedemo's own count, plus one). The frames before it are the
# console's while the demo loads, and the console draws its cursor as glyph 10 or 11 by the wall
# clock: measured here (2026-12-22), two runs of the same build and settings differed in exactly
# frames 1-114, in the cursor quad's S words (160/176 against 176/192), and in no later frame.
# g2rec's whole-demo hash= therefore differs from run to run and is not compared. SAME accepts one difference
# by design, and counts it: where step C stops inside a fan or polygon (a clipped vertex), it
# has sent the first triangles as packets and step B clips the rest, so the triangles differ
# from step B's clipped whole while the polygon's boundary - every vertex and word - is the same
# (pktdiff.py, "re-triangulated regions"; --exact refuses them).
#
# The colour form (Q2PKT_COLOUR): unpacked by default - R, G, B and A each a float word, as the
# shipping fork sends them (GLIDE_PACKED_RGB=0: 3184842/e2706dd, results/iter1222, and the
# transport build on top of them). g2rec's fake shows Glide's layouts that way, and the oracle is
# built the same way (voodoo2/tools/pktref_build.sh, which proves the form it built). packed:
# one ARGB word (G2REC_XPORT_PACKED=1 and a GLIDE_PACKED_RGB=1 oracle), the first transport
# branch's form (26b5243), where the 7- and 9-word layouts are the x87 bodies' own. The packet
# mix of runC - every layout's words a vertex, and its packets, vertices, words and body a
# frame - is written to mix.txt and mix.json (minigl/tools/pktcost.py mix).
#
# id's binaries and data are not in this repo: the Quake II tree is copied from the staged
# library (read only) into the output folder. 3dfx's 3dfxgl.dll is never copied.
#
#   bash voodoo-cleanroom/minigl/wine/q2pkt.sh [outdir]   (default: minigl/out/q2pkt, gitignored)
#   Q2DIR=<a Quake II 3.20 tree>   default /mnt/retro-share/Files/Games-Library/Quake2Win9x
#   MGLX_DLL=<a built mglx.dll>    test that DLL instead of building one
#   PKTREF_FORK=<fork checkout>    default voodoo-cleanroom/build/v2fork-xport2 (the branch with
#                                  glide2x/cvg/glide/pktref); PKTREF_SEQ=<a built fork_pktref_seq>
#                                  uses that binary instead (its colour form is checked too)
#   Q2PKT_COLOUR=unpacked|packed   the colour form (above); default unpacked
#   Q2_FRAMES=<g2rec frame list>   the frames whose triangles are compared (default
#                                  300-303,400-403,500-503,600-603,700-703: play. Not the first
#                                  114: the console's, see above - frames 100-103 drew glyph 10
#                                  in one run and 11 in the other)
#
# Judged per run: exit code 0; the timedemo's line in qconsole.log; no "!!!" line in mglx's log
# or in g2rec's; mglx's "summary wglDeleteContext:" line and the "pkt: step B|C" line the run
# asks for; g2rec's "@end at=grGlideShutdown". Step C runs also: g2rec's "@xport end ...
# alarms=0", with the packets and vertices it decoded over the whole demo equal to mglx's own
# pkts= and pkt_verts= counts, and the same frame count in all three.
# verdicts.txt gets one line per result - health, streams, tris - for the tests to read.
# Exit 0 = all of that and both comparisons SAME. 1 = a check failed (printed). 2 = a tool, the
# fork checkout or the Quake II tree is missing: NOTHING was run, and it says so. Touches no
# fleet machine, no VM, no host display.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
MGL="$(cd "$HERE/.." && pwd)"
VCR="$(cd "$MGL/.." && pwd)"
OUT="$(mkdir -p "${1:-$MGL/out/q2pkt}" && cd "${1:-$MGL/out/q2pkt}" && pwd)"
IMAGE="${MGLX_WINE_IMAGE:-retro-wine-gl:bookworm}"
Q2DIR="${Q2DIR:-/mnt/retro-share/Files/Games-Library/Quake2Win9x}"
FRAMES="${Q2_FRAMES:-300-303,400-403,500-503,600-603,700-703}"
FORK="${PKTREF_FORK:-$VCR/build/v2fork-xport2}"
COLOUR="${Q2PKT_COLOUR:-unpacked}"
export PYTHONDONTWRITEBYTECODE=1
case "$COLOUR" in unpacked) PACKED=0 RGBMASK=00000400 ;; packed) PACKED=1 RGBMASK=10000400 ;;
    *) echo "Q2PKT_COLOUR='$COLOUR' is not unpacked or packed"; exit 2;; esac
command -v i686-w64-mingw32-gcc >/dev/null || { echo "NO i686-w64-mingw32-gcc - NOT run"; exit 2; }
command -v docker >/dev/null || { echo "NO docker - Quake II NOT run under Wine"; exit 2; }
docker image inspect "$IMAGE" >/dev/null 2>&1 ||
    { echo "NO docker image $IMAGE - Quake II NOT run under Wine"; exit 2; }
for f in quake2.exe ref_gl.dll baseq2/gamex86.dll baseq2/pak0.pak baseq2/pak1.pak; do
    [ -f "$Q2DIR/$f" ] || { echo "NO $Q2DIR/$f - Quake II NOT run"; exit 2; }
done
case "$FRAMES" in *[!0-9,-]*|'') echo "Q2_FRAMES='$FRAMES' is not a frame list"; exit 2;; esac
rm -f "$OUT/verdicts.txt" "$OUT"/tris_B_C.* "$OUT"/stream_C_*.* "$OUT"/mix.*  # no verdict from an earlier run

# the oracle: built from the fork checkout in the colour form asked for (run as a black box;
# its sources are not read here)
if [ -n "${PKTREF_SEQ:-}" ]; then
    ORACLE="$PKTREF_SEQ"
    [ -x "$ORACLE" ] || { echo "PKTREF_SEQ=$ORACLE is not an executable - NOT run"; exit 2; }
    got=$(printf 'state paramIndex=0x01 cull=disable\n' | "$ORACLE" |
          sed -n 's/^layout .*paramMask=0x\([0-9a-f]*\).*/\1/p' | head -1)
    [ "$got" = "$RGBMASK" ] || { echo "PKTREF_SEQ=$ORACLE answers paramMask 0x$got for RGB, not" \
                                      "0x$RGBMASK ($COLOUR) - NOT run"; exit 2; }
    echo "oracle: $ORACLE (given) colour=$COLOUR" >"$OUT/build.txt"
else
    [ -f "$FORK/glide2x/cvg/glide/pktref/build.sh" ] ||
        { echo "NO fork checkout with the packet oracle at $FORK (PKTREF_FORK) - step B cannot be" \
               "turned into packet words - NOT run"; exit 2; }
    rc=0
    sh "$VCR/voodoo2/tools/pktref_build.sh" "$FORK" "$COLOUR" "$OUT/pktref" >"$OUT/pktref.txt" 2>&1 || rc=$?
    if [ "$rc" -ne 0 ]; then
        cat "$OUT/pktref.txt"; echo "the oracle did NOT build ($COLOUR) - nothing run"
        exit "$([ "$rc" = 2 ] && echo 2 || echo 1)"
    fi
    ORACLE="$OUT/pktref/fork_pktref_seq"
    echo "$(grep '^oracle ' "$OUT/pktref.txt")" >"$OUT/build.txt"
fi

# the tree: only what the timedemo reads (copied again only when the source is newer)
mkdir -p "$OUT/q2/baseq2"
cp -u "$Q2DIR/quake2.exe" "$Q2DIR/ref_gl.dll" "$OUT/q2/"
for f in gamex86.dll pak0.pak pak1.pak pak2.pak; do
    [ -f "$Q2DIR/baseq2/$f" ] && cp -u "$Q2DIR/baseq2/$f" "$OUT/q2/baseq2/"
done
[ -d "$Q2DIR/baseq2/players" ] && cp -ru "$Q2DIR/baseq2/players" "$OUT/q2/baseq2/"
for f in quake2.exe ref_gl.dll baseq2/pak0.pak baseq2/pak1.pak; do
    [ "$(stat -c %s "$Q2DIR/$f")" = "$(stat -c %s "$OUT/q2/$f")" ] ||
        { echo "the copy of $f is not whole - NOT run"; exit 1; }
done
[ ! -e "$OUT/q2/3dfxgl.dll" ] || { echo "3dfxgl.dll is in $OUT/q2 - remove it; never run 3dfx's MiniGL here"; exit 1; }
rm -f "$OUT/q2/baseq2/autoexec.cfg" "$OUT/q2/baseq2/config.cfg"
cat >"$OUT/q2/baseq2/bench.cfg" <<'EOC'
set logfile "2"
set cl_maxfps "1000"
set timedemo "1"
demomap demo1.dm2
set nextserver "quit"
EOC

# mglx and g2rec's fake
if [ -n "${MGLX_DLL:-}" ]; then
    cp "$MGLX_DLL" "$OUT/q2/mglx.dll"
    echo "mglx: $MGLX_DLL (given)" >>"$OUT/build.txt"
else
    make -s -C "$MGL" dll OUT="$OUT/mglx" >>"$OUT/build.txt" 2>&1 ||
        { cat "$OUT/build.txt"; echo "mglx did NOT build - nothing run"; exit 1; }
    cp "$OUT/mglx/mglx.dll" "$OUT/q2/mglx.dll"
fi
bash "$VCR/voodoo2/tools/g2rec/build.sh" "$OUT/g2rec" >>"$OUT/build.txt" 2>&1 ||
    { cat "$OUT/build.txt"; echo "g2rec did NOT build - nothing run"; exit 1; }
cp "$OUT/g2rec/fake/glide2x.dll" "$OUT/q2/glide2x.dll"
echo "g2rec fake: colour $COLOUR (G2REC_XPORT_PACKED=$PACKED)" >>"$OUT/build.txt"
echo "mglx.dll $(md5sum <"$OUT/q2/mglx.dll" | cut -d' ' -f1) $(stat -c %s "$OUT/q2/mglx.dll") B" |
    tee -a "$OUT/build.txt"

RUNS="runB runC runCc runCv"
cat >"$OUT/container.sh" <<EOS
#!/bin/sh
export WINEDEBUG=-all WINEDLLOVERRIDES="mscoree,mshtml=" HOME=/tmp/home WINEPREFIX=/tmp/home/wp32 WINEARCH=win32 DISPLAY=:7
mkdir -p /tmp/home/wp32
Xvfb :7 -screen 0 1024x768x24 -nolisten tcp >/tmp/xvfb.log 2>&1 &
sleep 2
timeout 300 wineboot -i >/dev/null 2>&1 || echo "wineboot rc=\$?"
cd /w/q2
for n in $RUNS; do
    case \$n in
        runB)  set -- MGLX_TRANSPORT=0 G2REC_FRAMES="$FRAMES" G2REC_FLUSH=1 ;;
        runC)  set -- G2REC_FRAMES=all G2REC_FLUSH=0 ;;
        runCc) set -- MGLX_EMIT=c G2REC_FRAMES=all G2REC_FLUSH=0 ;;
        runCv) set -- MGLX_VALIDATE=1 G2REC_XPORT_V2TC=1 G2REC_FRAMES=all G2REC_FLUSH=0 ;;
    esac
    mkdir -p /w/\$n
    rm -f baseq2/qconsole.log baseq2/config.cfg /w/\$n/*.log
    env "\$@" MGLX_STRICT=1 MGLX_LOG="Z:\\\\w\\\\\$n\\\\mglx.log" G2REC_LOG="Z:\\\\w\\\\\$n\\\\g2rec.log" \\
        G2REC_FRESH=1 G2REC_MAX=2000000000 G2REC_XPORT_PACKED=$PACKED \\
        timeout 900 wine quake2.exe +set logfile 2 +set vid_ref gl +set gl_driver mglx \\
        +set gl_mode 3 +set vid_fullscreen 0 +set s_initsound 0 +set cd_nocd 1 +exec bench.cfg \\
        >/w/\$n/stdout.txt 2>&1
    echo "\$n rc=\$?"
    cp baseq2/qconsole.log /w/\$n/qconsole.log 2>/dev/null || echo "\$n: no qconsole.log"
done
EOS
chmod +x "$OUT/container.sh"
NAME="q2pkt-$$-$(date +%s)"
rc=0
timeout 4800 docker run --rm --init --network none --name "$NAME" --user "$(id -u):$(id -g)" \
    -v "$OUT:/w" "$IMAGE" /w/container.sh 2>&1 | tr -d '\r' | tee "$OUT/run.txt" || rc=$?
if [ "$rc" -ne 0 ]; then
    docker rm -f "$NAME" >/dev/null 2>&1 || true   # ours, by the name we gave it
    echo "the container did not finish (rc $rc)"
fi

ok=1
for n in $RUNS; do
    R="$OUT/$n"
    grep -qx "$n rc=0" "$OUT/run.txt" ||
        { echo "FAIL $n: quake2.exe did not exit 0 ($(grep "^$n rc=" "$OUT/run.txt" || echo 'no rc'))"; ok=0; }
    grep -qE '^[0-9]+ frames, [0-9.]+ seconds: [0-9.]+ fps' "$R/qconsole.log" 2>/dev/null ||
        { echo "FAIL $n: no timedemo result in qconsole.log - the demo did not end"; ok=0; }
    for l in mglx g2rec; do
        if grep -q '^!!!' "$R/$l.log" 2>/dev/null; then
            echo "FAIL $n: $l's log has !!! lines:"; grep '^!!!' "$R/$l.log" | head -12; ok=0
        fi
    done
    grep -q '^summary wglDeleteContext:' "$R/mglx.log" 2>/dev/null ||
        { echo "FAIL $n: no 'summary wglDeleteContext:' in mglx's log (no clean shutdown)"; ok=0; }
    grep -q '^@end at=grGlideShutdown' "$R/g2rec.log" 2>/dev/null ||
        { echo "FAIL $n: g2rec's session did not end at grGlideShutdown"; ok=0; }
    case $n in
        runB)  want='pkt: step B - MGLX_TRANSPORT=0' ;;
        runC)  want='pkt: step C - transport ABI 1, flags 0x0 (vertex continuation off), emitter x87 for the 7- and 9-word layouts' ;;
        runCc) want='pkt: step C - transport ABI 1, flags 0x0 (vertex continuation off), emitter c (MGLX_EMIT=c), validator off' ;;
        runCv) want='pkt: step C - transport ABI 1, flags 0x1 (vertex continuation live' ;;
    esac
    grep -qF "$want" "$R/mglx.log" 2>/dev/null || { echo "FAIL $n: mglx's log has no '$want'"; ok=0; }
    if [ "$n" = runCv ] && ! grep -qF 'validator on (MGLX_VALIDATE=1)' "$R/mglx.log" 2>/dev/null; then
        echo "FAIL $n: mglx's validator is not on"; ok=0
    fi
    if [ "$n" != runB ]; then
        end=$(grep '^@xport end ' "$R/g2rec.log" 2>/dev/null | tail -1 | tr -d '\r')
        sum=$(grep '^summary wglDeleteContext:' "$R/mglx.log" 2>/dev/null | tail -1 | tr -d '\r')
        p1=$(sed -n 's/.* packets=\([0-9]*\).*/\1/p' <<<"$end"); v1=$(sed -n 's/.* vertices=\([0-9]*\).*/\1/p' <<<"$end")
        p2=$(sed -n 's/.* pkts=\([0-9]*\).*/\1/p' <<<"$sum"); v2=$(sed -n 's/.* pkt_verts=\([0-9]*\).*/\1/p' <<<"$sum")
        sw=$(grep -c '^@swap ' "$R/g2rec.log" 2>/dev/null || true)
        if [ -z "$end" ] || [[ "$end" != *" alarms=0" ]] || [ -z "$p1" ] || [ "$p1" = 0 ] ||
           [ "$p1" != "$p2" ] || [ "$v1" != "$v2" ]; then
            echo "FAIL $n: g2rec decoded packets=$p1 vertices=$v1, mglx says pkts=$p2 pkt_verts=$v2 ($end)"; ok=0
        else
            echo "$n: g2rec decoded $p1 packets of $v1 vertices over the demo = mglx's own counts; no alarm; $sw frames"
        fi
        if grep -q '^@cap ' "$R/g2rec.log" 2>/dev/null; then
            echo "FAIL $n: g2rec's log reached its cap (@cap) - not every frame is logged"; ok=0
        fi
        eval "swaps_$n=\$sw"
    fi
    grep -E '^[0-9]+ frames, ' "$R/qconsole.log" 2>/dev/null | sed "s/^/$n: /" || true
done

# the first timedemo frame: g2rec's frame count less the timedemo's own, plus one
td=$(sed -n 's/^\([0-9][0-9]*\) frames, .*/\1/p' "$OUT/runC/qconsole.log" 2>/dev/null | tail -1)
first=0
if [ "$ok" = 1 ]; then
    if [ -n "$td" ] && [ "${swaps_runC:-0}" -gt "$td" ] && [ "${swaps_runC:-}" = "${swaps_runCc:-}" ] &&
       [ "${swaps_runC:-}" = "${swaps_runCv:-}" ]; then
        first=$((swaps_runC - td + 1))
        echo "timedemo: $td frames of ${swaps_runC}; the packet streams are compared from frame $first"
    else
        echo "FAIL: the frame counts do not agree (runC ${swaps_runC:-?}, runCc ${swaps_runCc:-?}," \
             "runCv ${swaps_runCv:-?}, timedemo ${td:-?})"; ok=0
    fi
fi
health=$([ "$ok" = 1 ] && echo PASS || echo FAIL)
streams=NOT-RUN
tris=NOT-RUN

TOOLS="$VCR/voodoo2/tools"
if [ "$ok" = 1 ]; then
    python3 "$TOOLS/pktdiff.py" tris "$OUT/runB/g2rec.log" "$OUT/runC/g2rec.log" --oracle "$ORACLE" \
        --frames "$FRAMES" --json "$OUT/tris_B_C.json" >"$OUT/tris_B_C.txt" 2>&1 || true
    cat "$OUT/tris_B_C.txt"
    tris=$(sed -n 's/^VERDICT //p' "$OUT/tris_B_C.txt" | tail -1)
    [ "$tris" = SAME ] || { echo "FAIL: step B and step C differ (tris_B_C.txt)"; tris=${tris:-ERROR}; ok=0; }
    streams=SAME
    for n in runCc runCv; do
        python3 "$TOOLS/pktdiff.py" stream "$OUT/runC/g2rec.log" "$OUT/$n/g2rec.log" --from-frame "$first" \
            --json "$OUT/stream_C_${n#run}.json" >"$OUT/stream_C_${n#run}.txt" 2>&1 || true
        cat "$OUT/stream_C_${n#run}.txt"
        grep -qx 'VERDICT SAME' "$OUT/stream_C_${n#run}.txt" ||
            { echo "FAIL: the packet streams of runC and $n differ (stream_C_${n#run}.txt)"; streams=DIFFERS; ok=0; }
    done
fi
# the packet mix of runC over the timedemo frames (a report, not a verdict)
if [ "$first" -gt 0 ]; then
    python3 "$MGL/tools/pktcost.py" mix "$OUT/runC/g2rec.log" --from-frame "$first" \
        --json "$OUT/mix.json" >"$OUT/mix.txt" 2>&1 || echo "the packet mix could not be read (mix.txt)"
    cat "$OUT/mix.txt"
fi
printf 'health %s\nstreams %s\ntris %s\n' "$health" "$streams" "$tris" >"$OUT/verdicts.txt"
if [ "$ok" = 1 ]; then
    echo "step B against step C in Quake II under Wine: PASS (logs in $OUT)"
    exit 0
fi
echo "step B against step C in Quake II under Wine: FAILED (logs in $OUT)"
exit 1
