#!/usr/bin/env bash
# glprobe_mesaref.sh - glprobe on a SECOND reference: Mesa 6.2.2's own software
# renderer, built from OUR ICD's fork (voidsstr/retro3dfx-gl) as the GDI
# opengl32 its Makefile.mgw still builds without FX=1, and run under Wine
# through --dll (the DLL's own wgl*), in the retro-wine-gl:bookworm image
# glprobe_wine.sh builds.
#
#   bash voodoo-cleanroom/vcr-kmd/tools/glprobe_mesaref.sh [outdir] [--rev REV] [--clone DIR]
#        [--exe PATH] [--keep] [--build-only]
#
# --exe PATH validates that glprobe.exe instead of building out/glprobe.exe (an
# A/B of glprobe itself: a build from before a fix must FAIL what the fix fixed).
# --build-only builds (or reuses) mesa622.dll, prints its md5 and runs nothing: two
# builds into two outdirs must give the same md5 (the link has no PE timestamp).
#
# WHY A SECOND REFERENCE (glprobe_wine.sh's llvmpipe is the first):
#   1. llvmpipe has no EXT_paletted_texture, so `paletted`, `paletted_shared` and the
#      DOT3 tests' PALETTED normal map - the path our ICD's DOT3 emulation takes - were
#      never drawn by any GL. Mesa 6.2.2 has both paletted extensions;
#   2. it is the ICD's own Mesa core (array cache, tnl, swrast, swrast_setup) - and
#      RETROGL_TNL_COMPACT lives in tnl/t_array_api.c: the draw tests run with the
#      compaction off and on, their frames must be IDENTICAL, and the counters the
#      stub writes (GLPROBE_MESAREF_STATS) must show the two arms took different paths;
#   3. the ICD's software fallback IS this swrast: where it is not GL, that is known
#      here before a card shows it;
#   4. what a DRAW is: our ICD gives a DOT3 bump draw ONE palette per tnl pipeline
#      run, so every DOT3 test is also run ALONE and its DOT3 pipeline runs counted
#      (the stub's --wrap counter): 16 runs of 4 vertices for a 16-cell bump pass
#      (glprobe_tests_dot3.c cells_draw - one glDrawElements a cell, as DOOM 3
#      draws a surface), 1 run for a _varying twin (one draw by design). Sixteen
#      glBegin/glEnd cells were ONE run of 64 vertices - one palette for sixteen
#      lights on the card (the review of 2026-12-16).
# The runs: mesa_render (the default run), mesa_explicit (the named-only rows,
# stencil2_ext_order and stencil2_ext_fallback - our ICD's software paths, out of the
# default run since 2026-12-16), mesa_compact0/1 (the A/B), mesa_runs_<dot3 test>.
# Mesa 6.2.2's own deviations from GL (KNOWN below, each with where it comes from)
# are allowed and must each still be SEEN - a known deviation that stops showing is
# said, one no run reached FAILS; anything else that is not a pass, an informational
# result or an absent-extension skip FAILS.
#
# THE BUILD: `git archive REV` of the shared ICD clone (read-only), its tracked build
# outputs deleted, and BUILD-ONLY changes - drivers/windows/gdi's backslash
# includes (<GL\gl.h>) made portable; tools/glprobe_mesaref_stubs.c (what the
# fork's core expects from the Glide driver: profiling counters, the
# RETROGL_TNL_COMPACT word; and the run counter) added to the driver sources; two
# LINK options - -Wl,--wrap=_tnl_run_pipeline (wmesa.c's RunPipeline pointer lands
# in the stub's counter, which calls the real one) and -Wl,--no-insert-timestamp
# (the DLL is byte-reproducible: the md5 in the evidence can be made again).
# Nothing that changes what the renderer draws. Cached in OUT, keyed by the
# revision, the stub's md5 and the link options.
# REV defaults to 26d6ee5 (ICD 0.1.93 r10, fork master on 2026-12-16).
#
# Exit 0 = every scenario as above; OUT/results.txt has the summary.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
KMD="$(cd "$HERE/.." && pwd)"
CROSS=i686-w64-mingw32-
IMAGE=retro-wine-gl:bookworm
REV=26d6ee5
CLONE=""; OUT=""; KEEP=0; EXE=""; BUILD_ONLY=0
while [ $# -gt 0 ]; do
  case "$1" in
    --rev) REV="$2"; shift 2;;
    --clone) CLONE="$2"; shift 2;;
    --exe) EXE="$2"; shift 2;;
    --keep) KEEP=1; shift;;
    --build-only) BUILD_ONLY=1; shift;;
    *) OUT="$1"; shift;;
  esac
done
[ -z "$EXE" ] || [ -f "$EXE" ] || { echo "FATAL: --exe $EXE: no such file"; exit 2; }
# the link options (build-only): the run counter's wrap, no PE timestamp
LINK_LIBS="-lgdi32 -Wl,--wrap=_tnl_run_pipeline -Wl,--no-insert-timestamp"
# the DOT3 tests run alone, each with the DOT3 pipeline runs it must make and the
# vertices of each: a 16-cell bump pass is 16 draws of one cell (4 vertices), a
# _varying twin ONE draw of the whole grid (16 quads, 64 vertices)
DOT3_ROWS="dot3_tex2:16:4 dot3_tex2_rgb8:16:4 dot3_ambient:16:4 dot3_ambient_spread:16:4 \
dot3_flatmap:16:4 dot3_doom3:16:4 dot3_tex2_varying:1:64 dot3_doom3_varying:1:64"
OUT="${OUT:-$KMD/out/glprobe_mesaref}"
# the ICD clone: this checkout's, else the main checkout's (a worktree has no build/)
if [ -z "$CLONE" ]; then
  CLONE="$KMD/../build/retro3dfx-gl"
  if [ ! -d "$CLONE/.git" ]; then
    COMMON="$(git -C "$KMD" rev-parse --path-format=absolute --git-common-dir)"
    CLONE="$(dirname "$COMMON")/voodoo-cleanroom/build/retro3dfx-gl"
  fi
fi
[ -d "$CLONE/.git" ] || { echo "FATAL: no ICD clone at $CLONE (voodoo-cleanroom/build-stack.sh makes it)"; exit 2; }
FULLREV="$(git -C "$CLONE" rev-parse --verify "$REV^{commit}")" || { echo "FATAL: $CLONE has no $REV"; exit 2; }
mkdir -p "$OUT"
rm -rf "$OUT"/*.log "$OUT"/*.result "$OUT"/*.out "$OUT"/*.stats "$OUT"/dump_* "$OUT"/results.txt

if [ -n "$EXE" ]; then
  cp "$EXE" "$OUT/glprobe.exe"
  echo "glprobe.exe: $EXE (--exe; not built)"
else
  make -s -C "$KMD" CROSS="$CROSS" glprobe
  cp "$KMD/out/glprobe.exe" "$OUT/glprobe.exe"
fi
md5sum "$OUT/glprobe.exe" | cut -c1-32 > "$OUT/glprobe.md5"

# ---- the Mesa 6.2.2 software opengl32 ---------------------------------------------
KEY="$FULLREV $(md5sum "$HERE/glprobe_mesaref_stubs.c" | cut -c1-32) $(echo "$LINK_LIBS" | md5sum | cut -c1-32)"
if [ -f "$OUT/mesa622.dll" ] && [ "$(cat "$OUT/mesa622.key" 2>/dev/null)" = "$KEY" ]; then
  echo "mesa622.dll: cached ($KEY)"
else
  SRC="$OUT/mesa622-src"
  rm -rf "$SRC" "$OUT/mesa622.dll" "$OUT/mesa622.key"
  mkdir -p "$SRC"
  git -C "$CLONE" archive "$FULLREV" src/mesa include Makefile.mgw | tar -x -C "$SRC"
  find "$SRC" -name '*.o' -delete
  rm -rf "$SRC/lib" && mkdir -p "$SRC/lib"
  # build-only: portable includes, the stubs as one more driver source
  sed -i 's#<GL\\\(gl\|glu\|wmesa\)\.h>#<GL/\1.h>#' "$SRC"/src/mesa/drivers/windows/gdi/*.[ch]
  if grep -rn '#include <GL\\' "$SRC/src/mesa/drivers/windows/gdi/"; then
    echo "FATAL: a backslash include is left"; exit 2
  fi
  cp "$HERE/glprobe_mesaref_stubs.c" "$SRC/src/mesa/drivers/windows/gdi/mesaref_stubs.c"
  echo "building Mesa 6.2.2 (GDI, software) from $CLONE at $FULLREV"
  make -C "$SRC" -f Makefile.mgw -j8 CPU=pentium3 TUNE=pentium3 CC="${CROSS}gcc" AR="${CROSS}ar rcu" \
       RANLIB="${CROSS}ranlib" DLLTOOL="${CROSS}dlltool" AS="${CROSS}gcc -c -x assembler-with-cpp" \
       RC="${CROSS}windres" DRIVER_SOURCES="drivers/windows/gdi/wmesa.c drivers/windows/gdi/wgl.c \
       drivers/windows/gdi/mesaref_stubs.c" LDLIBS="$LINK_LIBS" > "$OUT/mesa622_build.log" 2>&1 \
    || { echo "BUILD FAILED (tail):"; tail -20 "$OUT/mesa622_build.log"; exit 2; }
  cp "$SRC/lib/opengl32.dll" "$OUT/mesa622.dll"
  echo "$KEY" > "$OUT/mesa622.key"
  rm -rf "$SRC"
fi
md5sum "$OUT/mesa622.dll" | cut -c1-32 > "$OUT/mesa622.md5"
if [ "$BUILD_ONLY" = 1 ]; then
  echo "mesa622.dll md5 $(cat "$OUT/mesa622.md5") (key $KEY) - --build-only: nothing run"
  exit 0
fi

docker image inspect "$IMAGE" >/dev/null 2>&1 || { echo "FATAL: no $IMAGE - run glprobe_wine.sh once (it builds it)"; exit 2; }

DRAW=draw_index_types,draw_far,draw_big,draw_strip_fan,draw_multipass,draw_decal
cat > "$OUT/run.sh" <<EOS
#!/bin/sh
# inside the container: /w holds glprobe.exe and mesa622.dll; Z:\\w is the same directory
export WINEDEBUG=-all WINEPREFIX=/tmp/wp WINEDLLOVERRIDES="mscoree,mshtml="
Xvfb :7 -screen 0 1280x1024x24 -nolisten tcp >/dev/null 2>&1 &
export DISPLAY=:7
sleep 2
timeout 300 wineboot -i >/dev/null 2>&1 || echo "wineboot rc=\$?"
cd /w
run() {  # name, NAME=VALUE for its environment (or -), glprobe args...
  name=\$1; kv=\$2; shift 2
  [ "\$kv" = - ] && kv=GLPROBE_MESAREF_ARM=default
  env "\$kv" GLPROBE_MESAREF_STATS="Z:\\\\w\\\\\$name.stats" timeout 900 wine glprobe.exe "\$@" \
    --dll mesa622.dll --log "Z:\\\\w\\\\\$name.log" --result "Z:\\\\w\\\\\$name.result" \
    > "\$name.out" 2>&1 < /dev/null
  echo "\$name rc=\$?"
}
run mesa_render - render --dump 'Z:\\w\\dump_mesa_render'
run mesa_explicit - render --tests stencil2_ext_order,stencil2_ext_fallback
run mesa_compact0 RETROGL_TNL_COMPACT=0 render --tests $DRAW --dump 'Z:\\w\\dump_mesa_compact0'
run mesa_compact1 RETROGL_TNL_COMPACT=1 render --tests $DRAW --dump 'Z:\\w\\dump_mesa_compact1'
for row in $DOT3_ROWS; do
  t=\${row%%:*}
  run mesa_runs_\$t - render --tests \$t
done
wineserver -k 2>/dev/null
chown -R "\${HOSTUID:-1000}:\${HOSTGID:-1000}" /w
exit 0
EOS
chmod +x "$OUT/run.sh"
timeout 3000 docker run --rm --init -e HOSTUID="$(id -u)" -e HOSTGID="$(id -g)" \
    -v "$OUT:/w" "$IMAGE" /w/run.sh | tee "$OUT/container.txt"

rc=0
python3 -I - "$OUT" "$HERE" "$FULLREV" "$DRAW" "$DOT3_ROWS" <<'PY' || rc=$?
import json, re, subprocess, sys
from pathlib import Path
out, here, rev, draw = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3], sys.argv[4].split(",")
# name -> (the DOT3 pipeline runs it must make, the vertices of each)
DOT3_RUNS = {n: (int(r), int(v)) for n, r, v in (x.split(":") for x in sys.argv[5].split())}

# Mesa 6.2.2's own deviations from GL: the statuses each may have, and where it comes
# from. Each must still be SEEN (a known deviation that stops showing is said).
DOT3_APPROX = ("swrast/s_texture.c texture_combine: DOT3 on 8-bit channels as "
               "sum((a-128)(b-128)) >> 6 - up to ~5 under GL's 4(a-.5)(b-.5)")
FACING = ("swrast_setup/ss_context.c: _SWSETUP_NEW_RENDERINDEX is _NEW_POLYGON|_NEW_LIGHT|"
          "_NEW_PROGRAM - switching two-sided stencil on re-picks no triangle path, ctx->_Facing "
          "stays 0 and back faces take the FRONT state (with _NEW_STENCIL added the three pass, "
          "2026-12-16)")
KNOWN = {
    "dot3_primary": ({"approx"}, DOT3_APPROX),
    "dot3_flatmap": ({"approx"}, DOT3_APPROX),
    "dot3_rgba": ({"fail"}, "swrast/s_texture.c texture_combine ends with alpha = red for DOT3_RGBA: "
                            "the red AFTER RGB_SCALE (GL 1.3 3.8.13 scales alpha by ALPHA_SCALE, as "
                            "llvmpipe does) - wrong at RGB_SCALE 2 and 4"),
    "stencil2_ext": ({"fail"}, FACING),
    "stencil2_ext_order": ({"fail"}, FACING),
    "stencil2_ext_fallback": ({"fail"}, FACING),
}

def result(name):
    f = out / (name + ".result")
    if not f.exists():
        return {"error": "no RESULT"}
    try:
        return json.loads(f.read_text(encoding="latin-1"))
    except ValueError:
        return {"error": "unparsable result file"}

def stats(name):
    f = out / (name + ".stats")
    if not f.exists():
        return None
    m = dict(re.findall(r"(\w+)=(-?\d+)", f.read_text()))
    return {k: int(v) for k, v in m.items()}

lines, fail = [], 0
def bad(msg):
    global fail
    fail += 1
    lines.append("FAIL " + msg)

lines.append(f"glprobe_mesaref: glprobe.exe md5 {(out / 'glprobe.md5').read_text().strip()}, "
             f"mesa622.dll md5 {(out / 'mesa622.md5').read_text().strip()} (ICD fork {rev})")
r = result("mesa_render")
if "error" in r and "tests" not in r:
    bad(f"mesa_render: {r['error']}")
gl = r.get("gl", {})
lines.append(f"reference GL: {gl.get('vendor')} | {gl.get('renderer')} | {gl.get('version')}; via "
             f"{r.get('via')}; bits {json.dumps(r.get('gl_bits'))}")
seen = set()
# the default run and the named-only rows (GP_EXPLICIT - our ICD's software paths, out of
# the default run since 2026-12-16) are judged alike
rx = result("mesa_explicit")
if "tests" not in rx:
    bad(f"mesa_explicit: {rx.get('error')}")
EXPLICIT = ("stencil2_ext_order", "stencil2_ext_fallback")
if any(t.get("name") in EXPLICIT for t in r.get("tests", [])):
    bad(f"mesa_render: the default run ran a named-only row ({', '.join(EXPLICIT)})")
if sorted(t.get("name") for t in rx.get("tests", [])) != sorted(EXPLICIT):
    bad(f"mesa_explicit: ran {[t.get('name') for t in rx.get('tests', [])]}, not {list(EXPLICIT)}")
for t in r.get("tests", []) + rx.get("tests", []):
    name, st = t.get("name"), t.get("status")
    if name in KNOWN:
        allowed, why = KNOWN[name]
        if st in allowed:
            seen.add(name)
            lines.append(f"known    {name}: {st} (max err {t.get('max_err')}) - Mesa 6.2.2: {why}")
            continue
        if st == "pass":
            lines.append(f"NOTE     {name}: passes - the known Mesa 6.2.2 deviation no longer shows ({why})")
            continue
        bad(f"{name}: {st} - not the known deviation ({sorted(allowed)}): {t.get('first_bad')}")
        continue
    if st in ("pass", "info"):
        continue
    if st == "skip" and "not exposed" in (t.get("skipped") or ""):
        lines.append(f"skip     {name}: {t.get('skipped')}")
        continue
    bad(f"{name}: {st} - {t.get('first_bad') or t.get('skipped') or t.get('not_drawn')}")
for name in ("paletted", "paletted_shared"):
    t = next((t for t in r.get("tests", []) if t.get("name") == name), {})
    if t.get("status") != "pass":
        bad(f"{name}: {t.get('status')} - the reference that HAS EXT_paletted_texture must draw it")
d3 = [t for t in r.get("tests", []) if t.get("name") in ("dot3_tex2", "dot3_doom3")]
if not d3 or any(t.get("unit0") != "paletted_shared" for t in d3):
    bad(f"dot3_tex2 / dot3_doom3 did not take the PALETTED normal map: "
        f"{[(t.get('name'), t.get('unit0')) for t in d3]}")
lines.append(f"mesa_render: pass {r.get('pass')} info {r.get('info')} skipped {r.get('skipped')} fail "
             f"{r.get('fail')} approx {r.get('approx')} not_drawn {r.get('not_drawn')} ({r.get('seconds')} s)"
             f"; known deviations seen {len(seen)}/{len(KNOWN)}")
# EVERY known deviation is seen - or said to be gone (a NOTE above): one the runs never
# reached is neither, and would hide a test that stopped running
ran = {t.get("name") for t in r.get("tests", []) + rx.get("tests", [])}
for name in sorted(set(KNOWN) - ran):
    bad(f"{name}: a known deviation no run reached - neither seen nor gone")
# RETROGL_TNL_COMPACT off and on: different paths, the same pictures
s0, s1 = stats("mesa_compact0"), stats("mesa_compact1")
for name, s in (("mesa_compact0", s0), ("mesa_compact1", s1)):
    rr = result(name)
    if "tests" not in rr:
        bad(f"{name}: {rr.get('error')}")
        continue
    for t in rr["tests"]:
        if t.get("status") != "pass":
            bad(f"{name}/{t.get('name')}: {t.get('status')} - {t.get('first_bad')}")
    lines.append(f"{name}: {json.dumps(s)}; pass {rr.get('pass')} fail {rr.get('fail')}")
if not s0 or not s1:
    bad("no compaction counters (GLPROBE_MESAREF_STATS) - the stub did not run")
else:
    if s0.get("mode") != 0 or s0.get("rebase", 0) + s0.get("gather", 0) != 0:
        bad(f"RETROGL_TNL_COMPACT=0 still compacted: {s0}")
    if s1.get("mode") != 1 or s1.get("rebase", 0) + s1.get("gather", 0) == 0:
        bad(f"RETROGL_TNL_COMPACT=1 compacted nothing - the A/B proves nothing: {s1}")
# what a DRAW is: each DOT3 test alone, its DOT3 pipeline runs counted by the stub. Our
# ICD gives each run ONE palette (fxsetup.c fxd3PaletteForDraw: the mean light of the
# run), so a test meant as one draw a cell must make one run a cell
for name, (want_runs, want_verts) in DOT3_RUNS.items():
    s, rr = stats("mesa_runs_" + name), result("mesa_runs_" + name)
    t = next((t for t in rr.get("tests", []) if t.get("name") == name), {})
    st = t.get("status")
    if st not in ("pass", "info") and not (name in KNOWN and st in KNOWN[name][0]):
        bad(f"mesa_runs_{name}: {st or rr.get('error')} - run alone, the test must draw as in mesa_render")
    if not s or "dot3_runs" not in s:
        bad(f"mesa_runs_{name}: no pipeline-run counters (GLPROBE_MESAREF_STATS) - the stub's "
            "--wrap counter did not run")
        continue
    got = (s.get("dot3_runs"), s.get("dot3_verts_min"), s.get("dot3_verts_max"))
    lines.append(f"runs     {name}: {got[0]} DOT3 pipeline run(s) of {got[1]}-{got[2]} vertices "
                 f"(of {s.get('runs')} runs; want {want_runs} of {want_verts})")
    if got != (want_runs, want_verts, want_verts):
        bad(f"{name}: {got[0]} DOT3 pipeline run(s) of {got[1]}-{got[2]} vertices, want {want_runs} "
            f"of {want_verts} - our ICD gives each run ONE DOT3 palette, so the cells meant as their "
            "own draws would share one light on the card")
cmp = subprocess.run([sys.executable, "-I", str(here / "glprobe_run.py"), "--compare",
                      str(out / "mesa_compact0.result"), str(out / "mesa_compact1.result"),
                      "--dump-a", str(out / "dump_mesa_compact0"), "--dump-b", str(out / "dump_mesa_compact1")],
                     capture_output=True, text=True)
lines.append("compare RETROGL_TNL_COMPACT 0 vs 1: " + (cmp.stdout.strip().splitlines() or ["(nothing)"])[-1])
if cmp.returncode != 0:
    bad("RETROGL_TNL_COMPACT=0 and =1 drew different frames on Mesa 6.2.2:\n" + cmp.stdout[-3000:]
        + cmp.stderr[-1000:])
for name in ("mesa_render", "mesa_explicit", "mesa_compact0", "mesa_compact1"):
    f = out / (name + ".result")
    lines.append(f"RESULT {name}: " + (f.read_text(encoding="latin-1").strip()[:400] + " ..."
                                        if f.exists() else "(none)"))
lines.append("glprobe_mesaref: " + ("ALL SCENARIOS AS EXPECTED" if not fail else f"{fail} PROBLEM(S)"))
(out / "results.txt").write_text("\n".join(lines) + "\n")
print("\n".join(l for l in lines if not l.startswith("RESULT ")))
sys.exit(1 if fail else 0)
PY
if [ "$KEEP" = 0 ]; then rm -rf "$OUT"/dump_mesa_*; fi
exit $rc
