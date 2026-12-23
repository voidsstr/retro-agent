#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# q2wine.sh - Quake II's own OpenGL renderer over mglx under Wine (plan section 6.3, WP9). Part
# of mglx (voodoo-cleanroom/minigl), MIT licence: see ../README.md.
#
# quake2.exe and ref_gl.dll (gl_driver mglx, Quake II's minidriver path) play demo1 as a
# timedemo over mglx.dll and g2rec's FAKE glide2x.dll (it logs every Glide call and answers it
# itself: no Voodoo), twice, in docker image retro-wine-gl:bookworm (Wine 8, Xvfb inside the
# container, no network, no sound, no CD audio). MGLX_STRICT=1: the first STUB or UNSUPPORTED
# line ends the game with exit code 3, so a run that reaches the demo's end used no stub.
#
# id's binaries and data are not in this repo: the Quake II tree is copied from the staged
# library (read only) into the output folder. 3dfx's 3dfxgl.dll is never copied.
#
#   bash voodoo-cleanroom/minigl/wine/q2wine.sh [outdir]   (default: minigl/out/q2wine, gitignored)
#   Q2DIR=<a Quake II 3.20 tree>   default /mnt/retro-share/Files/Games-Library/Quake2Win9x
#   MGLX_DLL=<a built mglx.dll>    test that DLL instead of building one
#   Q2_FRAMES=<g2rec frame list>   the frames g2rec logs in full (default 300-302,600-602: play,
#                                  not the loading screens, whose console cursor blinks by the
#                                  wall clock and so differs between two runs)
#
# g2rec's fake offers the transport (_fxV2XGetTransport@4), so mglx runs step C: most triangles
# reach the fake as packet 3, which it decodes into "@pkt3" and "@pv" lines in the logged frames.
# Judged here, per run: exit code 0; the timedemo's "N frames, S seconds: F fps" line in
# qconsole.log; no "!!!" line in mglx's log and its "summary wglDeleteContext:" line; no "!!!"
# line in g2rec's log (its transport checks: holes, overruns, headers that do not count the
# words written), swaps and "@end at=grGlideShutdown" in it. Then the two runs' Glide streams
# must agree call for call and packet word for packet word (what is left out, and why, is
# written at the comparison below). q2pkt.sh sets step C against step B.
# Exit 0 = all of that. 1 = a check failed (printed). 2 = a tool or the Quake II tree is
# missing: NOTHING was run, and it says so. Touches no fleet machine, no VM, no host display.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
MGL="$(cd "$HERE/.." && pwd)"
VCR="$(cd "$MGL/.." && pwd)"
OUT="$(mkdir -p "${1:-$MGL/out/q2wine}" && cd "${1:-$MGL/out/q2wine}" && pwd)"
IMAGE="${MGLX_WINE_IMAGE:-retro-wine-gl:bookworm}"
Q2DIR="${Q2DIR:-/mnt/retro-share/Files/Games-Library/Quake2Win9x}"
FRAMES="${Q2_FRAMES:-300-302,600-602}"
export PYTHONDONTWRITEBYTECODE=1

command -v i686-w64-mingw32-gcc >/dev/null || { echo "NO i686-w64-mingw32-gcc - NOT run"; exit 2; }
command -v docker >/dev/null || { echo "NO docker - Quake II NOT run under Wine"; exit 2; }
docker image inspect "$IMAGE" >/dev/null 2>&1 ||
    { echo "NO docker image $IMAGE - Quake II NOT run under Wine"; exit 2; }
for f in quake2.exe ref_gl.dll baseq2/gamex86.dll baseq2/pak0.pak baseq2/pak1.pak; do
    [ -f "$Q2DIR/$f" ] || { echo "NO $Q2DIR/$f - Quake II NOT run"; exit 2; }
done
case "$FRAMES" in *[!0-9,-]*|'') echo "Q2_FRAMES='$FRAMES' is not a frame list"; exit 2;; esac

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
    echo "mglx: $MGLX_DLL (given)" >"$OUT/build.txt"
else
    make -s -C "$MGL" dll OUT="$OUT/mglx" >"$OUT/build.txt" 2>&1 ||
        { cat "$OUT/build.txt"; echo "mglx did NOT build - nothing run"; exit 1; }
    cp "$OUT/mglx/mglx.dll" "$OUT/q2/mglx.dll"
fi
bash "$VCR/voodoo2/tools/g2rec/build.sh" "$OUT/g2rec" >>"$OUT/build.txt" 2>&1 ||
    { cat "$OUT/build.txt"; echo "g2rec did NOT build - nothing run"; exit 1; }
cp "$OUT/g2rec/fake/glide2x.dll" "$OUT/q2/glide2x.dll"
echo "mglx.dll $(md5sum <"$OUT/q2/mglx.dll" | cut -d' ' -f1) $(stat -c %s "$OUT/q2/mglx.dll") B" |
    tee -a "$OUT/build.txt"

cat >"$OUT/container.sh" <<EOS
#!/bin/sh
export WINEDEBUG=-all WINEDLLOVERRIDES="mscoree,mshtml=" HOME=/tmp/home WINEPREFIX=/tmp/home/wp32 WINEARCH=win32 DISPLAY=:7
mkdir -p /tmp/home/wp32
Xvfb :7 -screen 0 1024x768x24 -nolisten tcp >/tmp/xvfb.log 2>&1 &
sleep 2
timeout 300 wineboot -i >/dev/null 2>&1 || echo "wineboot rc=\$?"
cd /w/q2
for n in 1 2; do
    mkdir -p /w/run\$n
    rm -f baseq2/qconsole.log baseq2/config.cfg /w/run\$n/*.log
    MGLX_STRICT=1 MGLX_LOG="Z:\\\\w\\\\run\$n\\\\mglx.log" G2REC_LOG="Z:\\\\w\\\\run\$n\\\\g2rec.log" \\
    G2REC_FRESH=1 G2REC_FLUSH=1 G2REC_FRAMES="$FRAMES" \\
        timeout 900 wine quake2.exe +set logfile 2 +set vid_ref gl +set gl_driver mglx \\
        +set gl_mode 3 +set vid_fullscreen 0 +set s_initsound 0 +set cd_nocd 1 +exec bench.cfg \\
        >/w/run\$n/stdout.txt 2>&1
    echo "run\$n rc=\$?"
    cp baseq2/qconsole.log /w/run\$n/qconsole.log 2>/dev/null || echo "run\$n: no qconsole.log"
done
EOS
chmod +x "$OUT/container.sh"
NAME="q2wine-$$-$(date +%s)"
rc=0
timeout 2400 docker run --rm --init --network none --name "$NAME" --user "$(id -u):$(id -g)" \
    -v "$OUT:/w" "$IMAGE" /w/container.sh 2>&1 | tr -d '\r' | tee "$OUT/run.txt" || rc=$?
if [ "$rc" -ne 0 ]; then
    docker rm -f "$NAME" >/dev/null 2>&1 || true   # ours, by the name we gave it
    echo "the container did not finish (rc $rc)"
fi

ok=1
for n in 1 2; do
    R="$OUT/run$n"
    grep -qx "run$n rc=0" "$OUT/run.txt" ||
        { echo "FAIL run$n: quake2.exe did not exit 0 ($(grep "^run$n rc=" "$OUT/run.txt" || echo 'no rc'))"; ok=0; }
    grep -qE '^[0-9]+ frames, [0-9.]+ seconds: [0-9.]+ fps' "$R/qconsole.log" 2>/dev/null ||
        { echo "FAIL run$n: no timedemo result in qconsole.log - the demo did not end"; ok=0; }
    if grep -q '^!!!' "$R/mglx.log" 2>/dev/null; then
        echo "FAIL run$n: mglx's log has !!! lines:"; grep '^!!!' "$R/mglx.log" | head -12; ok=0
    fi
    grep -q '^summary wglDeleteContext:' "$R/mglx.log" 2>/dev/null ||
        { echo "FAIL run$n: no 'summary wglDeleteContext:' in mglx's log (no clean shutdown)"; ok=0; }
    if grep -q '^!!!' "$R/g2rec.log" 2>/dev/null; then
        echo "FAIL run$n: g2rec's log has !!! lines:"; grep '^!!!' "$R/g2rec.log" | head -12 | tr -d '\r'; ok=0
    fi
    grep -q '^@swap ' "$R/g2rec.log" 2>/dev/null || { echo "FAIL run$n: g2rec saw no swap"; ok=0; }
    grep -q '^@end at=grGlideShutdown' "$R/g2rec.log" 2>/dev/null ||
        { echo "FAIL run$n: g2rec's session did not end at grGlideShutdown"; ok=0; }
    grep -E '^[0-9]+ frames, ' "$R/qconsole.log" 2>/dev/null | sed "s/^/run$n: /" || true
done
# The two runs, call for call: every Glide call and vertex of the logged frames, every state
# and texture call outside them, each frame's call count and the totals. Left out: the clock,
# pointers, the window handle, and the texel hashes of the RGB565 texture that glTexSubImage2D
# updates - Quake II's dynamic lightmap. The game creates that texture with glTexImage2D from
# an uninitialised local array (GL_BeginBuildingLightmaps, ref_gl/gl_rsurf.c), so its bytes
# differ in every run, and as Glide downloads whole rows, every later update carries some of
# them (measured 2026-12-22: those hashes differ in every run, while every draw, vertex, state
# and other texture hash agrees; +set fixedtime 100 changed nothing). The static lightmaps'
# hashes are compared. The packets ("@pkt3", "@pv") and the transport's layout lines are
# compared; from "@xport end", g2rec's hash= of every packet word is left out: it covers the
# frames before the timedemo too, where the console draws its cursor by the wall clock
# (q2pkt.sh), while the counts on that line are compared.
norm() {
    awk '
        { sub(/\r$/, "") }     # g2rec writes CRLF lines
        # pass 1: the RGB565 textures (format 10) that receive a part of a level (glTexSubImage2D)
        FNR == NR {
            if ($1 == "grTexDownloadMipMapLevelPartial" && $7 == 10) { key = $2 " " $3; next }
            if ($1 == ".md5" && key != "") {
                split($5, d, "x"); r = $6; sub(/^rows=/, "", r); split(r, rr, "-")
                if (rr[1] != 0 || rr[2] != d[2] - 1) sub_target[key] = 1
            }
            key = ""; next
        }
        /^@swap / { sub(/ tick=[0-9]+ qpc=[0-9a-f]+ qpcx=[0-9a-f]+/, ""); print; next }
        /^@count / { print; next }
        /^@(pkt3|pv) / { print; next }
        /^@xport end / { sub(/ hash=0x[0-9a-f]+/, ""); print; next }
        /^@xport / { print; next }
        /^[@#]/ { next }
        /^grTexDownloadMipMapLevelPartial / && $7 == 10 && (($2 " " $3) in sub_target) {
            print; drop = 1; next
        }
        /^\.md5 / && drop { drop = 0; next }
        { drop = 0; print }
    ' "$1" "$1" | sed -E 's/(p|h):[0-9a-f]{8}/\1:X/g'
}
if [ "$ok" = 1 ]; then
    norm "$OUT/run1/g2rec.log" >"$OUT/run1/g2rec.norm"
    norm "$OUT/run2/g2rec.log" >"$OUT/run2/g2rec.norm"
    if cmp -s "$OUT/run1/g2rec.norm" "$OUT/run2/g2rec.norm"; then
        echo "the two runs' Glide streams agree: $(wc -l <"$OUT/run1/g2rec.norm") lines," \
             "$(grep -c '^\.v ' "$OUT/run1/g2rec.norm") vertices, $(grep -c '^@pkt3 ' "$OUT/run1/g2rec.norm") packets," \
             "$(grep -c '^\.md5 ' "$OUT/run1/g2rec.norm") texel hashes"
    else
        echo "FAIL: the two runs' Glide streams differ:"
        diff "$OUT/run1/g2rec.norm" "$OUT/run2/g2rec.norm" | head -20
        ok=0
    fi
    # for information: g2diff's frame-by-frame verdict (it counts the lightmap bytes too)
    python3 "$VCR/voodoo2/tools/g2diff.py" diff "$OUT/run1/g2rec.log" "$OUT/run2/g2rec.log" --strict \
        >"$OUT/g2diff.txt" 2>&1 || true
    echo "g2diff --strict, for information (it compares the dynamic lightmap's texels too):" \
         "$(grep '^VERDICT' "$OUT/g2diff.txt" | cut -c1-60)"
fi
if [ "$ok" = 1 ]; then
    echo "Quake II over mglx under Wine: PASS (logs in $OUT)"
    exit 0
fi
echo "Quake II over mglx under Wine: FAILED (logs in $OUT)"
exit 1
