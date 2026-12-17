#!/usr/bin/env bash
# d3pal_wine.sh - check ICD 0.1.94's RETROGL_DOT3PAL off the box: under Wine 8
# (the local retro-wine:bookworm image) tools/d3pal_probe.c draws DOOM 3-shaped
# DOT3 bump draws through the ICD over a RECORDING fake glide3x
# (tools/glide3pal_gen.py: a Voodoo5 with no hardware, hashing per step the
# vertices sent and, at every draw call, the palette table AS THE CARD WOULD
# HOLD IT after h5 Glide's 6666 conversion), in these runs (RETROGL_EMULATE=all
# in every one - the probe is no doom3*.exe):
#
#   vfast   RETROGL_DOT3PAL unset (the default, fast), RETROGL_DOT3 unset (vertex)
#   vfastx  RETROGL_DOT3PAL=fast                       (= vfast: unset is fast)
#   vref    RETROGL_DOT3PAL=0     (0.1.93's builders and download policy)
#   vnodl   RETROGL_DOT3PAL=nodl  (the measurement: a WRONG table on purpose)
#   dfast   RETROGL_DOT3=draw     (one light direction per draw)
#   dref    RETROGL_DOT3=draw RETROGL_DOT3PAL=0
#
# and, given a REFERENCE build (the 0.1.93 r10 release, vcr-kmd/evidence/
# perf_1215/doom3_093/opengl32_retail_v0.1.93_r10.dll), the same probe over it:
#
#   rv      the reference, RETROGL_DOT3 unset (vertex)
#   rd      the reference, RETROGL_DOT3=draw
#
#   bash voodoo-cleanroom/tools/d3pal_wine.sh <icd.dll> [outdir] [reference.dll]
#
# Exit 0 = every step's vertex stream and texture state (vh, th) is the same
# in vfast, vfastx and vref, and in dfast and dref - the fast builders and
# the skipped downloads changed nothing the card holds at any draw; fast
# downloaded no more than 0 in any step, and fewer where it should (the flat
# run, the rebuild after a texture deletion); nodl's table differs (the
# comparison can see a wrong palette) while its vertices do not; and, with a
# reference, every step equals the r10 release's except the two marked '!'
# (the constant light vector, a texture palette rewritten in place: the 0.1.93
# audit's fixes), which must DIFFER - in the per-vertex terms too, so the
# per-vertex loop's rewrite is shown exact on the compiled code, not only in
# the host test. The ICD's own d3pal totals in C:\retrogl.log are checked
# against what the steps make. Proves nothing about speed, a real board or
# Glide; only what the card would be sent and hold.
set -euo pipefail
HERE="$(cd "$(dirname "$0")/.." && pwd)"
CROSS=i686-w64-mingw32-
IMAGE=retro-wine:bookworm
ICD="${1:-}"
[ -n "$ICD" ] && [ -f "$ICD" ] || { echo "usage: $0 <icd.dll> [outdir] [reference.dll]"; exit 2; }
OUT="${2:-$HERE/out/d3pal_wine}"
REF="${3:-}"
[ -z "$REF" ] || [ -f "$REF" ] || { echo "no reference DLL: $REF"; exit 2; }
mkdir -p "$OUT"
rm -f "$OUT"/*.out "$OUT"/*.icdlog "$OUT"/results.txt "$OUT"/retrogl_ref.dll "$OUT"/ref.md5
python3 -I "$HERE/tools/glide3pal_gen.py" "$ICD" "$OUT"
${CROSS}gcc -shared -O1 -Wall -Wno-unused-parameter -o "$OUT/glide3x.dll" \
    "$OUT/glide3pal.c" "$OUT/glide3x.def"
${CROSS}gcc -O1 -Wall -o "$OUT/d3pal_probe.exe" "$HERE/tools/d3pal_probe.c" -lgdi32 -luser32
cp "$ICD" "$OUT/retrogl.dll"
if [ -n "$REF" ]; then
  cp "$REF" "$OUT/retrogl_ref.dll"
  md5sum "$REF" | cut -c1-32 > "$OUT/ref.md5"
fi

cat > "$OUT/run.sh" <<'EOS'
#!/bin/sh
# inside the container: /w holds retrogl.dll, glide3x.dll, d3pal_probe.exe
export WINEDEBUG=-all WINEDLLOVERRIDES="mscoree,mshtml="
cd /w
Xvfb :7 -screen 0 1024x768x24 -nolisten tcp >/dev/null 2>&1 &
sleep 2
export DISPLAY=:7 WINEPREFIX=/tmp/wp7
timeout 300 wineboot -i >/dev/null 2>&1 || echo "wineboot rc=$?"
run() {   # run <arm> <icd> [VAR=value ...]
  arm=$1; dll=$2; shift 2
  rm -f "$WINEPREFIX/drive_c/retrogl.log"
  env RETROGL_EMULATE=all "$@" timeout 180 wine d3pal_probe.exe $dll > "$arm.out" 2>/dev/null < /dev/null
  echo "$arm rc=$?"
  cp "$WINEPREFIX/drive_c/retrogl.log" "$arm.icdlog" 2>/dev/null || echo "(no retrogl.log)" > "$arm.icdlog"
}
run vfast  retrogl.dll
run vfastx retrogl.dll RETROGL_DOT3PAL=fast
run vref   retrogl.dll RETROGL_DOT3PAL=0
run vnodl  retrogl.dll RETROGL_DOT3PAL=nodl
run dfast  retrogl.dll RETROGL_DOT3=draw
run dref   retrogl.dll RETROGL_DOT3=draw RETROGL_DOT3PAL=0
if [ -f retrogl_ref.dll ]; then
  run rv retrogl_ref.dll
  run rd retrogl_ref.dll RETROGL_DOT3=draw
fi
wineserver -k 2>/dev/null
chown -R "${HOSTUID:-1000}:${HOSTGID:-1000}" /w
exit 0
EOS
chmod +x "$OUT/run.sh"
timeout 3000 docker run --rm --init -e HOSTUID="$(id -u)" -e HOSTGID="$(id -g)" \
    -v "$OUT:/w" "$IMAGE" /w/run.sh

python3 -I - "$OUT" "$(md5sum "$ICD" | cut -c1-32)" <<'PY'
import re, sys
from pathlib import Path
out, md5 = Path(sys.argv[1]), sys.argv[2]
def read(name):
    p = out / name
    return p.read_text(encoding="latin-1") if p.exists() else ""
def strip(l):
    return re.sub(r"^\[[^\]]*\]\s*", "", l)
STEP = re.compile(r"^STEP (\d+) (\S.*?)\s+vh=([0-9a-f]{16}) th=([0-9a-f]{16}) verts=(\d+) "
                  r"calls=(\d+) dl=(\d+)$", re.M)
WANT = 14
lines = ["d3pal_wine: ICD md5 %s" % md5]
fail = []
ref = read("ref.md5").strip()
arms = ["vfast", "vfastx", "vref", "vnodl", "dfast", "dref"] + (["rv", "rd"] if ref else [])
runs = {a: (read(a + ".out"), read(a + ".icdlog")) for a in arms}
steps = {}
for a, (o, _) in runs.items():
    steps[a] = [dict(n=int(m.group(1)), name=m.group(2).strip(), vh=m.group(3), th=m.group(4),
                     verts=int(m.group(5)), calls=int(m.group(6)), dl=int(m.group(7)))
                for m in STEP.finditer(o)]
    for l in re.findall(r"^(?:ICD|RESULT|DONE) .*$", o, re.M):
        lines.append("  %-6s %s" % (a, l))
        if l.startswith("RESULT"):
            fail.append("%s: %s" % (a, l))
    if len(steps[a]) != WANT:
        fail.append("%s did not finish (%d of %d steps)" % (a, len(steps[a]), WANT))
if ref:
    lines.append("reference ICD md5 %s" % ref)

def key(s):
    return (s["vh"], s["th"], s["verts"], s["calls"])

def table(cols):
    lines.append("   step %-27s %s" % ("", " ".join("%-24s" % c for c in cols)))
    for i in range(min(len(steps[c]) for c in cols) if all(steps[c] for c in cols) else 0):
        s0 = steps[cols[0]][i]
        lines.append("   %02d   %-27s %s" % (s0["n"], s0["name"], " ".join(
            "%-24s" % ("%s/%s dl=%d" % (steps[c][i]["vh"][:6], steps[c][i]["th"][:6],
                                       steps[c][i]["dl"])) for c in cols)))

def same(base, others, label, expect_diff=()):
    """every step of base equals the others' (vh, th, verts, calls) - except
    the steps named in expect_diff, which must DIFFER from every other"""
    lines.append("-- %s: %s vs %s" % (label, base, ", ".join(others)))
    for i, s0 in enumerate(steps[base]):
        for o in others:
            if i >= len(steps[o]):
                fail.append("%s: step %d missing" % (o, i + 1))
                continue
            s1 = steps[o][i]
            if s1["name"] != s0["name"]:
                fail.append("%s: step %d is %r, not %r" % (o, i + 1, s1["name"], s0["name"]))
            if s0["name"] in expect_diff:
                if s1["th"] == s0["th"]:
                    fail.append("%s vs %s: '%s' should DIFFER (the 0.1.93 defect it fixes) and "
                                "the texture state is the same" % (base, o, s0["name"]))
                lines.append("diff %-27s %s %s/%s vs %s %s/%s (expected: the 0.1.93 defect)" % (
                    s0["name"], base, s0["vh"][:8], s0["th"][:8], o, s1["vh"][:8], s1["th"][:8]))
            elif key(s1) != key(s0):
                fail.append("%s vs %s differ at step %d '%s'" % (base, o, i + 1, s0["name"]))
                lines.append("DIFF %-27s %s %s vs %s %s" % (s0["name"], base, key(s0), o, key(s1)))
    lines.append("   (%d steps compared)" % len(steps[base]))

if all(steps[a] for a in arms):
    table(["vfast", "vref", "vnodl"] + (["rv"] if ref else []))
    table(["dfast", "dref"] + (["rd"] if ref else []))
    same("vfast", ["vfastx", "vref"], "vertex mode: fast (unset), fast (named), 0")
    same("dfast", ["dref"], "draw mode: fast, 0")
    marked = {s["name"] for s in steps["vref"] if s["name"].startswith("!")}
    if ref:
        same("vref", ["rv"], "vertex mode: this build's =0 vs the r10 release", marked)
        same("dref", ["rd"], "draw mode: this build's =0 vs the r10 release", marked)
        # the per-vertex terms are in vh: the constant-light fix changes them, so
        # the vertex stream must differ there in the vertex mode only
        cl = [i for i, s in enumerate(steps["vref"]) if s["name"].startswith("!constant")]
        for i in cl:
            if steps["vref"][i]["vh"] == steps["rv"][i]["vh"]:
                fail.append("vertex mode '!constant light': the per-vertex term did not change")
    # nodl: the same vertices, a wrong table somewhere
    if [s["vh"] for s in steps["vnodl"]] != [s["vh"] for s in steps["vfast"]]:
        fail.append("vnodl's vertex stream differs from vfast's (nodl changes only downloads)")
    if [s["th"] for s in steps["vnodl"]] == [s["th"] for s in steps["vfast"]]:
        fail.append("vnodl's texture state equals vfast's: the comparison cannot see a wrong table")
    # the downloads: fast never more than 0, fewer where it should be
    for mode, f, r in (("vertex", "vfast", "vref"), ("draw", "dfast", "dref")):
        for sf, sr in zip(steps[f], steps[r]):
            if sf["dl"] > sr["dl"]:
                fail.append("%s mode '%s': fast downloaded %d, 0 downloaded %d" % (
                    mode, sf["name"], sf["dl"], sr["dl"]))
        tf, tr = sum(s["dl"] for s in steps[f]), sum(s["dl"] for s in steps[r])
        lines.append("%s mode: palette table downloads fast %d, =0 %d" % (mode, tf, tr))
    byname = {s["name"]: (s, t) for s, t in zip(steps["vfast"], steps["vref"])}
    for name in ("incoherent x5 (flat)", "texture deleted between"):
        s, t = byname.get(name, (None, None))
        if s and not s["dl"] < t["dl"]:
            fail.append("vertex mode '%s': fast %d downloads, 0 %d - fast should send fewer" % (
                name, s["dl"], t["dl"]))
    s, _ = byname.get("texture deleted between", (None, None))
    if ref and s:
        r10 = {x["name"]: x for x in steps["rv"]}["texture deleted between"]
        lines.append("'texture deleted between' downloads: fast %d, =0 %d, r10 %d" % (
            s["dl"], byname["texture deleted between"][1]["dl"], r10["dl"]))

# the ICD's own account
TOT = re.compile(r"d3pal totals: RETROGL_DOT3PAL=(\S+) - (\d+) palette request\(s\) the table "
                 r"already held by key \(nothing built; (\d+) of them a flat palette.*?\), (\d+) "
                 r"palette\(s\) built \((\d+) source palette\(s\) decoded\), (\d+) built but not "
                 r"sent \(.*?\), (\d+) sent \(= the downloads above\); (\d+) DOT3 draw\(s\) with "
                 r"the flat palette .*?, (\d+) with one constant light vector")
NAMES = ("mode", "kept", "flatkept", "built", "decoded", "same", "sent", "flats", "constL")
tot = {}
for a, word in (("vfast", "fast"), ("vfastx", "fast"), ("vref", "0"), ("vnodl", "nodl"),
                ("dfast", "fast"), ("dref", "0")):
    log = runs[a][1]
    for l in log.splitlines():
        if re.search(r"d3pal totals:|doom3: RETROGL_DOT3PAL=|doom3 totals:", l):
            lines.append("  %-6s %s" % (a, strip(l)[:300]))
    m = TOT.search(log)
    if not m:
        fail.append("%s: no 'd3pal totals' line in C:\\retrogl.log" % a)
        continue
    v = dict(zip(NAMES, [m.group(1)] + [int(x) for x in m.groups()[1:]]))
    tot[a] = v
    if v["mode"] != word:
        fail.append("%s: the totals name RETROGL_DOT3PAL=%s, not %s" % (a, v["mode"], word))
    if v["constL"] < 1:
        fail.append("%s: no draw with a constant light vector was counted" % a)
    if v["built"] != v["sent"] + v["same"]:
        fail.append("%s: built %d != sent %d + not sent %d" % (a, v["built"], v["sent"], v["same"]))
if "vfast" in tot:
    v = tot["vfast"]
    if v["flatkept"] < 1:
        fail.append("vfast: no flat palette was kept (the flat run shares one download)")
    if v["same"] < 1:
        fail.append("vfast: nothing built-and-not-sent (the rebuild after a deletion)")
    if v["decoded"] > 6:
        fail.append("vfast: %d source palettes decoded - the cache is not caching" % v["decoded"])
# every cube kind the per-vertex term has a path for was drawn: DOOM 3's
# normalisation cube, its one-colour ambient cube, and a cube sampled per vertex
# (the vertex mode only: RETROGL_DOT3=draw has no per-vertex term and never
# classifies a cube)
for a in ("vfast", "vref") + (("rv",) if ref else ()):
    m = re.search(r"cube objects classified (\d+) normalisation / (\d+) one colour / (\d+) "
                  r"per-vertex lookup", runs[a][1])
    if not m or tuple(int(x) for x in m.groups()) != (1, 1, 1):
        fail.append("%s: cube objects classified %s, not 1 normalisation / 1 one colour / 1 "
                    "per-vertex lookup - a cube step did not take its path" % (
                        a, m.groups() if m else "(no doom3 totals line)"))
if "vref" in tot and tot["vref"]["same"] != 0:
    fail.append("vref: =0 skipped a download it built (it must send every one)")
for a in ("rv", "rd"):
    if a in runs and "d3pal totals" in runs[a][1]:
        fail.append("%s: the r10 reference wrote a d3pal totals line" % a)

lines.append("RESULT: " + ("PASS" if not fail else "FAIL"))
lines += ["  FAIL " + f for f in fail]
(out / "results.txt").write_text("\n".join(lines) + "\n")
print("\n".join(lines))
sys.exit(1 if fail else 0)
PY
