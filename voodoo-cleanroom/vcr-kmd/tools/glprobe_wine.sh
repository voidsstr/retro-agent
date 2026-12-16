#!/usr/bin/env bash
# glprobe_wine.sh - run glprobe (tools/glprobe.c) under Wine on THIS host against
# a full desktop OpenGL as the REFERENCE implementation: the base, cubemap, dot3,
# stencil2 and draw tests must PASS there - that is how the expected values
# themselves are validated before a box ever sees them.
#
#   bash voodoo-cleanroom/vcr-kmd/tools/glprobe_wine.sh [outdir] [--keep] [--tests a,b]
#
# It builds out/glprobe.exe with `make glprobe` and runs THAT file (its md5 heads
# results.txt): the exe validated here is the exe glprobe_run.py uploads.
#
# Which GL: the dev host's RTX 5090 is off the bus (docs/host-issues-log.md: Xid
# 79 on 2026-12-04, a cold power cycle needed; its userspace is also mismatched
# with the loaded module until the next boot) and the host has no Wine and no
# 32-bit NVIDIA libraries - so, like pfprobe_wine.sh, this runs in a container:
# retro-wine-gl:bookworm = the local retro-wine:bookworm (Wine 8) plus the i386
# Mesa GL libraries, built here on first use (a derived image: retro-wine:bookworm
# itself, which the game servers run on, is not touched). Xvfb's GLX then gives
# Mesa's llvmpipe - OpenGL 4.5 compatibility profile, a conformant implementation
# with every extension these tests use except the paletted-texture pair (Mesa
# dropped EXT_paletted_texture in 2011: paletted and paletted_shared SKIP).
#
# Scenarios (each a Wine process with its own RESULT, judged below):
#   list          the table
#   render        every default test, windowed 640x480, with --dump: every
#                 non-informational test must pass (or skip with a reason that is
#                 an absent extension); the _varying DOT3 tests must be exact too
#   render_again  the same again: glprobe_run.py --compare against the first must
#                 find every frame identical (the comparison's own control)
#   explicit      the named-only rows (GP_EXPLICIT: stencil2_ext_order and
#                 stencil2_ext_fallback - our ICD's software paths, kept out of
#                 the default run since 2026-12-16): both must pass here
#   hide_all      --hide-ext all (a bare GL 1.1 ICD): every test that needs an
#                 extension must SKIP - none may fail
#   noalpha       --pfd 16,16,0,0 on the 24-bit display: no alpha, no stencil, a
#                 16-bit Z - the alpha/stencil tests skip, the rest pass
#   rgb565        the same on a 16-BIT display (a second Xvfb, depth 16): a real
#                 RGB565 framebuffer, so every tolerance's 5/6-bit quantum is used
#   dll_route     --dll opengl32.dll: the DLL's OWN wglChoosePixelFormat /
#                 SetPixelFormat / SwapBuffers (the game-local route), a few tests
#   full          --full --res 640x480: the CDS route (Xvfb may refuse the mode;
#                 glprobe records the answer and goes on), a few tests
#   pace_refused  a few tests while glprobe_pacehold.exe (a test helper, never
#                 deployed) holds vcr_pace.h's switch lock: the paced
#                 wglDeleteContext is REFUSED ("pace lock busy"), exit 4, and
#                 the RESULT must still carry every test with the error (until
#                 2026-12-16 a bare error line replaced the tests in --result)
#   perf          the perf rows, 20 frames each: "ran"
# Exit 0 = every scenario as above. out/glprobe_wine/results.txt has the RESULTs
# and the summary; the dumps stay in the outdir with --keep.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
KMD="$(cd "$HERE/.." && pwd)"
CROSS=i686-w64-mingw32-
BASE_IMAGE=retro-wine:bookworm
IMAGE=retro-wine-gl:bookworm
OUT=""; KEEP=0; TESTS=""
while [ $# -gt 0 ]; do
  case "$1" in
    --keep) KEEP=1; shift;;
    --tests) TESTS="$2"; shift 2;;
    *) OUT="$1"; shift;;
  esac
done
OUT="${OUT:-$KMD/out/glprobe_wine}"
mkdir -p "$OUT"
rm -rf "$OUT"/*.log "$OUT"/*.result "$OUT"/*.out "$OUT"/dump_* "$OUT"/results.txt

# the build: the Makefile's own (make glprobe also checks the imports against XP
# SP3), and the very out/glprobe.exe glprobe_run.py deploys is what runs here - the
# binary validated is the binary shipped. The sources, for the test that pins this
# list to the Makefile's: glprobe.c glprobe_tests_base.c glprobe_tests_cubemap.c
# glprobe_tests_dot3.c glprobe_tests_stencil2.c glprobe_tests_draw.c glprobe_tests_perf.c
make -s -C "$KMD" CROSS="$CROSS" glprobe
cp "$KMD/out/glprobe.exe" "$OUT/glprobe.exe"
${CROSS}gcc -O1 -Wall "$HERE/glprobe_pacehold.c" -o "$OUT/glprobe_pacehold.exe" -static
md5sum "$OUT/glprobe.exe" | cut -c1-32 > "$OUT/glprobe.md5"

if ! docker image inspect "$IMAGE" >/dev/null 2>&1; then
  echo "building $IMAGE (once): $BASE_IMAGE + the i386 Mesa GL libraries"
  docker build -t "$IMAGE" - <<EOF
FROM $BASE_IMAGE
RUN apt-get update && apt-get install -y --no-install-recommends libgl1:i386 libgl1-mesa-dri:i386 \
    libglx-mesa0:i386 && rm -rf /var/lib/apt/lists/*
EOF
fi

T=""; [ -n "$TESTS" ] && T="--tests $TESTS"
# pace_refused: tests that run for a second or more on the reference, so the helper
# (it takes the lock once the log says "-> context;", i.e. once wglCreateContext's
# paced switch has given it back) holds it before glprobe reaches wglDeleteContext.
# `clear` alone took 11 ms: glprobe was already waiting out the floor INSIDE the lock.
PACE_TESTS=clear,flat,gouraud,depth,scissor,masks,draw_index_types
cat > "$OUT/run.sh" <<EOS
#!/bin/sh
# inside the container: /w holds glprobe.exe; Z:\\w is the same directory
export WINEDEBUG=-all WINEPREFIX=/tmp/wp WINEDLLOVERRIDES="mscoree,mshtml="
Xvfb :7 -screen 0 1280x1024x24 -nolisten tcp +extension GLX >/dev/null 2>&1 &
Xvfb :8 -screen 0 1280x1024x16 -nolisten tcp +extension GLX >/dev/null 2>&1 &
export DISPLAY=:7
sleep 2
timeout 300 wineboot -i >/dev/null 2>&1 || echo "wineboot rc=\$?"
DISPLAY=:8 WINEPREFIX=/tmp/wp16 timeout 300 wineboot -i >/dev/null 2>&1 || echo "wineboot :8 rc=\$?"
cd /w
run() {  # name, glprobe args...
  name=\$1; shift
  timeout 900 wine glprobe.exe "\$@" --log "Z:\\\\w\\\\\$name.log" --result "Z:\\\\w\\\\\$name.result" \
    > "\$name.out" 2>&1 < /dev/null
  echo "\$name rc=\$?"
}
run list list
run render render $T --dump 'Z:\\w\\dump_render'
run render_again render $T --dump 'Z:\\w\\dump_render_again'
run explicit render --tests stencil2_ext_order,stencil2_ext_fallback
run hide_all render $T --hide-ext all
run noalpha render $T --pfd 16,16,0,0
run dll_route render --dll opengl32.dll --tests clear,flat,blend,draw_index_types,stencil2_ext
run full render --full --res 640x480 --tests clear,flat,depth,draw_decal
wine glprobe_pacehold.exe 'Z:\\w\\pace_refused.log' '-> context;' 45 > pacehold.out 2>&1 &
HOLD=\$!
run pace_refused render --tests $PACE_TESTS
wait \$HOLD
run perf perf --frames 20 --tris 20000
wineserver -k 2>/dev/null
export DISPLAY=:8 WINEPREFIX=/tmp/wp16
run rgb565 render $T --pfd 16,16,0,0
wineserver -k 2>/dev/null
chown -R "\${HOSTUID:-1000}:\${HOSTGID:-1000}" /w
exit 0
EOS
chmod +x "$OUT/run.sh"
timeout 3000 docker run --rm --init -e HOSTUID="$(id -u)" -e HOSTGID="$(id -g)" \
    -v "$OUT:/w" "$IMAGE" /w/run.sh | tee "$OUT/container.txt"

rc=0
python3 -I - "$OUT" "$HERE" "$PACE_TESTS" <<'PY' || rc=$?
import json, subprocess, sys
from pathlib import Path
out, here = Path(sys.argv[1]), Path(sys.argv[2])

def result(name):
    f = out / (name + ".result")
    if f.exists():
        try:
            return json.loads(f.read_text(encoding="latin-1"))
        except ValueError:
            return {"error": "unparsable result file"}
    log = out / (name + ".log")
    last = None
    if log.exists():
        for ln in log.read_text(encoding="latin-1").splitlines():
            if ln.startswith("RESULT "):
                last = ln[7:]
    if last is None:
        return {"error": "no RESULT"}
    try:
        return json.loads(last)
    except ValueError:
        return {"error": "unparsable RESULT line"}

lines, fail = [], 0
md5 = (out / "glprobe.md5").read_text().strip()
lines.append(f"glprobe_wine: glprobe.exe md5 {md5}")

def bad(msg):
    global fail
    fail += 1
    lines.append("FAIL " + msg)

ren = result("render")
gl = ren.get("gl", {})
lines.append(f"reference GL: {gl.get('vendor')} | {gl.get('renderer')} | {gl.get('version')}")
lines.append(f"pixel format: {json.dumps(ren.get('pixel_format'))} bits {json.dumps(ren.get('gl_bits'))}")
# the only skips the reference may have: extensions it does not expose
ALLOWED_SKIP = ("not exposed",)
for name in ("render", "render_again"):
    r = result(name)
    if "error" in r:
        bad(f"{name}: {r['error']}")
        continue
    for t in r.get("tests", []):
        st = t.get("status")
        tag = f"{name}/{t['name']}"
        if st in ("pass", "info", "ran"):
            if st == "info" and t.get("exact_ok") is not True:
                bad(f"{tag}: informational, but the reference GL is not exact (max err "
                    f"{t.get('max_err')}): {t.get('first_bad')}")
            continue
        if st == "skip" and any(a in (t.get("skipped") or "") for a in ALLOWED_SKIP):
            continue
        bad(f"{tag}: {st} - {t.get('first_bad') or t.get('skipped') or t.get('not_drawn')}")
    lines.append(f"{name}: pass {r.get('pass')} info {r.get('info')} skipped {r.get('skipped')} "
                 f"fail {r.get('fail')} approx {r.get('approx')} not_drawn {r.get('not_drawn')} "
                 f"({r.get('seconds')} s)")
# the comparison's own control: two runs of the reference are identical
cmp = subprocess.run([sys.executable, "-I", str(here / "glprobe_run.py"), "--compare",
                      str(out / "render.result"), str(out / "render_again.result"),
                      "--dump-a", str(out / "dump_render"), "--dump-b", str(out / "dump_render_again")],
                     capture_output=True, text=True)
lines.append("compare render vs render_again: " + (cmp.stdout.strip().splitlines() or ["(nothing)"])[-1])
# the window had the foreground (the RESULT says so: glprobe_run.py halts a run that took
# the screen without it), and the default run holds no named-only row
if ren.get("had_foreground") is not True:
    bad(f"render: had_foreground {ren.get('had_foreground')!r} - the RESULT must say the window had it")
EXPLICIT = ("stencil2_ext_order", "stencil2_ext_fallback")
if any(t.get("name") in EXPLICIT for t in ren.get("tests", [])):
    bad(f"render: the default run ran a named-only row ({', '.join(EXPLICIT)})")
ex = result("explicit")
exs = {t.get("name"): t for t in ex.get("tests", []) or []}
if "error" in ex or any(exs.get(n, {}).get("status") != "pass" for n in EXPLICIT):
    bad(f"explicit: {ex.get('error') or [(n, exs.get(n, {}).get('status'), exs.get(n, {}).get('first_bad')) for n in EXPLICIT]}")
else:
    lines.append("explicit: " + ", ".join("%s pass (max err %s)" % (n, exs[n].get("max_err")) for n in EXPLICIT))
if cmp.returncode != 0:
    bad("glprobe_run.py --compare found the two reference runs different:\n" + cmp.stdout[-2000:]
        + cmp.stderr[-1000:])
# --hide-ext all: skips, never a failure
h = result("hide_all")
if "error" in h:
    bad(f"hide_all: {h['error']}")
else:
    for t in h.get("tests", []):
        if t.get("status") not in ("pass", "skip", "info"):
            bad(f"hide_all/{t['name']}: {t.get('status')} - with every extension hidden a test "
                f"must skip, not fail: {t.get('first_bad')}")
    lines.append(f"hide_all: pass {h.get('pass')} skipped {h.get('skipped')} fail {h.get('fail')}")
# no alpha / stencil, and a real RGB565 framebuffer: those tests skip, the rest pass
for name in ("noalpha", "rgb565", "dll_route", "full"):
    b = result(name)
    if "error" in b:
        bad(f"{name}: {b['error']}")
        continue
    for t in b.get("tests", []):
        st = t.get("status")
        if st in ("pass", "info") or (st == "skip" and t.get("skipped")):
            continue
        bad(f"{name}/{t['name']}: {st} - {t.get('first_bad')}")
    lines.append(f"{name}: bits {json.dumps(b.get('gl_bits'))} via {b.get('via')} window "
                 f"{b.get('window')} cds {b.get('cds')} pass {b.get('pass')} skipped {b.get('skipped')}"
                 f" fail {b.get('fail')} approx {b.get('approx')}")
rgb = result("rgb565").get("gl_bits") or {}
if rgb and (rgb.get("r"), rgb.get("g"), rgb.get("b")) != (5, 6, 5):
    bad(f"rgb565: the 16-bit display gave {json.dumps(rgb)} - not RGB565, proves nothing")
if result("dll_route").get("via") != "dll":
    bad("dll_route: the RESULT does not say via dll")
# a refused teardown switch keeps the tests in the RESULT, says why, exits 4
pr = result("pace_refused")
held = (out / "pacehold.out").read_text(errors="replace").strip() if (out / "pacehold.out").exists() else ""
prt = {t.get("name"): t for t in pr.get("tests", []) or []}
ctr = (out / "container.txt").read_text(errors="replace") if (out / "container.txt").exists() else ""
want = sys.argv[3].split(",")
if "holding the pace lock" not in held:
    bad(f"pace_refused: the helper never held the pace lock ({held or 'no output'}) - nothing was tested")
elif not (all(prt.get(n, {}).get("status") == "pass" for n in want) and pr.get("stage") == "teardown_refused"
          and "context not released: pace lock busy" in (pr.get("error") or "")
          and "pace_refused rc=4" in ctr):
    bad(f"pace_refused: a refused wglDeleteContext must leave the tests and the error in the RESULT "
        f"and exit 4 - got stage {pr.get('stage')!r}, error {pr.get('error')!r}, tests "
        f"{[(n, t.get('status')) for n, t in sorted(prt.items())]}")
else:
    lines.append(f"pace_refused: release refused ({pr.get('error')}); the {len(want)} tests kept, all pass; "
                 "exit 4")
p = result("perf")
if "error" in p:
    bad(f"perf: {p['error']}")
else:
    for t in p.get("tests", []):
        if t.get("status") not in ("ran", "skip"):
            bad(f"perf/{t['name']}: {t.get('status')} - {t.get('first_bad')}")
        else:
            lines.append(f"perf/{t['name']}: {t.get('status')} fps {t.get('fps')}"
                         + (f" mpix_s {t.get('mpix_s')}" if "mpix_s" in t else "")
                         + (f" mtris_s {t.get('mtris_s')}" if "mtris_s" in t else ""))
li = result("list")
lines.append(f"list: {len(li.get('tests', []))} tests in the table")
for name in ("render", "render_again", "explicit", "hide_all", "noalpha", "rgb565", "dll_route", "full",
             "pace_refused", "perf"):
    f = out / (name + ".result")
    lines.append(f"RESULT {name}: " + (f.read_text(encoding='latin-1').strip()[:400] + " ..."
                                         if f.exists() else "(none)"))
lines.append("glprobe_wine: " + ("ALL SCENARIOS AS EXPECTED" if not fail else f"{fail} PROBLEM(S)"))
(out / "results.txt").write_text("\n".join(lines) + "\n")
print("\n".join(l for l in lines if not l.startswith("RESULT ")))
sys.exit(1 if fail else 0)
PY
if [ "$KEEP" = 0 ]; then rm -rf "$OUT"/dump_render "$OUT"/dump_render_again; fi
exit $rc
