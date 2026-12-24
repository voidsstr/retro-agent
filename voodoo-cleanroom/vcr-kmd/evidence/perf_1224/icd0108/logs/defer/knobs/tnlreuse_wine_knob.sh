#!/usr/bin/env bash
# tnlreuse_wine.sh - check ICD 0.1.94's RETROGL_TNL_REUSE off the box: under
# Wine 8 (the local retro-wine:bookworm image) tools/tnlreuse_probe.c renders
# DOOM 3-shaped passes and every invalidation case through the ICD over a
# RECORDING fake glide3x (tools/glide3rec_gen.py: a board with no hardware,
# hashing every vertex the ICD sends AND, in a second hash, the effective Glide
# state every draw sees - state calls, enables, texture sources by format and
# LOD, palettes and the fog table by content), in six runs:
#
#   v3off  the fake's Voodoo3, RETROGL_TNL_REUSE unset            (0.1.93's path)
#   v3on   the fake's Voodoo3, RETROGL_TNL_REUSE=1                (on everywhere)
#   v3d3   the fake's Voodoo3, RETROGL_TNL_REUSE=doom3, outside RETROGL_EMULATE's
#          scope (the probe is no doom3*.exe)                     (must be off)
#   d3off  the fake's Napalm board (GLIDE3REC_BOARD=napalm: 32-bit, hardware
#          stencil, COMBINE), RETROGL_EMULATE=all, probe --doom3  (DOOM 3's paths)
#   d3on   as d3off with RETROGL_TNL_REUSE=doom3                  (on in scope)
#   d3skip as d3off with RETROGL_DOT3=skip (the DOT3 passes dropped before T&L,
#          each followed by a pass that IS drawn)
#
# and, given a REFERENCE build (the release, e.g. the 0.1.93 r10 DLL in
# vcr-kmd/evidence/perf_1215/doom3_093/), the same probe over it with reuse
# unset - rv3off, rd3off, rd3skip - whose vertex streams AND Glide state must be
# the same as v3off's, d3off's and d3skip's: this build changed nothing the card
# receives with reuse off. One difference is expected and checked to be
# harmless: 0.1.94 returns from a dropped DOT3 draw before fxSetupFXUnits, so in
# d3skip the dropped pass's normal map no longer downloads ITS palette; the
# palette in the card then differs from the reference's until the next paletted
# texture downloads its own. Every run writes its per-draw state to
# <arm>.dump (GLIDE3REC_DUMP); d3skip and rd3skip are compared draw by draw:
# everything but the palettes must be equal at every draw, and a palette may
# differ only at a draw whose texture sources are all unpaletted (no TMU's
# grTexSource names P_8, P_8_6666 or AP_88) - a palette no draw samples.
#
#   bash voodoo-cleanroom/tools/tnlreuse_wine.sh <icd.dll> [outdir] [reference.dll]
#
# Exit 0 = every STEP line (the running hashes of the vertex stream and of the
# Glide state, the vertex, call and draw counts) is the same in v3off, v3on and
# v3d3, and in d3off and d3on - reuse changed nothing the card would receive;
# against the reference, the same, but for d3skip the palette-only difference
# above; the two "on" runs'
# own "tnl reuse totals" lines in C:\retrogl.log report the counts the probe
# expects (its EXPECT line: the passes were really reused, the cube draw really
# dropped); the off runs, and doom3 out of scope, keyed nothing and said so;
# and the DOOM 3 runs really took DOOM 3's paths (the ICD's own "doom3 totals"
# line: DOT3 draws with a palette and with the per-vertex term, a dropped cube
# draw, two-sided stencil walks, nothing sent to software), the same in both.
# It proves nothing about speed, a real board, or Glide; only that the
# vertices and the recorded state are the same bits. Not recorded: texture
# CONTENT and placement, the LFB, gamma, and state grGlideSetState restores.
set -euo pipefail
HERE="/home/voidsstr/development/retro-agent/.claude/worktrees/icd0108/voodoo-cleanroom"
CROSS=i686-w64-mingw32-
IMAGE=retro-wine:bookworm
ICD="${1:-}"
[ -n "$ICD" ] && [ -f "$ICD" ] || { echo "usage: $0 <icd.dll> [outdir] [reference.dll]"; exit 2; }
OUT="${2:-$HERE/out/tnlreuse_wine}"
REF="${3:-}"
[ -z "$REF" ] || [ -f "$REF" ] || { echo "no reference DLL: $REF"; exit 2; }
mkdir -p "$OUT"
rm -f "$OUT"/*.out "$OUT"/*.icdlog "$OUT"/*.dump "$OUT"/results.txt "$OUT"/retrogl_ref.dll \
      "$OUT"/ref.md5
python3 -I "$HERE/tools/glide3rec_gen.py" "$ICD" "$OUT"
${CROSS}gcc -shared -O1 -Wall -Wno-unused-parameter -o "$OUT/glide3x.dll" \
    "$OUT/glide3rec.c" "$OUT/glide3x.def"
${CROSS}gcc -O1 -Wall -o "$OUT/tnlreuse_probe.exe" "$HERE/tools/tnlreuse_probe.c" \
    -lgdi32 -luser32
cp "$ICD" "$OUT/retrogl.dll"
if [ -n "$REF" ]; then
  cp "$REF" "$OUT/retrogl_ref.dll"
  md5sum "$REF" | cut -c1-32 > "$OUT/ref.md5"
fi

cat > "$OUT/run.sh" <<'EOS'
#!/bin/sh
# inside the container: /w holds retrogl.dll, glide3x.dll, tnlreuse_probe.exe
export WINEDEBUG=-all WINEDLLOVERRIDES="mscoree,mshtml="
cd /w
Xvfb :7 -screen 0 1024x768x24 -nolisten tcp >/dev/null 2>&1 &
sleep 2
export DISPLAY=:7 WINEPREFIX=/tmp/wp7
timeout 300 wineboot -i >/dev/null 2>&1 || echo "wineboot rc=$?"
run() {   # run <arm> <icd> <probe arg> [VAR=value ...]
  arm=$1; dll=$2; parg=$3; shift 3
  rm -f "$WINEPREFIX/drive_c/retrogl.log"
  env "$@" GLIDE3REC_DUMP="Z:\\w\\$arm.dump" timeout 180 wine tnlreuse_probe.exe $dll $parg \
      > "$arm.out" 2>/dev/null < /dev/null
  echo "$arm rc=$?"
  cp "$WINEPREFIX/drive_c/retrogl.log" "$arm.icdlog" 2>/dev/null || echo "(no retrogl.log)" > "$arm.icdlog"
}
run v3off  retrogl.dll ""
run v3on   retrogl.dll ""      RETROGL_TNL_REUSE=1
run v3d3   retrogl.dll ""      RETROGL_TNL_REUSE=doom3
run d3off  retrogl.dll --doom3 GLIDE3REC_BOARD=napalm RETROGL_EMULATE=all
run d3on   retrogl.dll --doom3 GLIDE3REC_BOARD=napalm RETROGL_EMULATE=all RETROGL_TNL_REUSE=doom3
run d3skip retrogl.dll --doom3 GLIDE3REC_BOARD=napalm RETROGL_EMULATE=all RETROGL_DOT3=skip
if [ -f retrogl_ref.dll ]; then
  run rv3off  retrogl_ref.dll ""
  run rd3off  retrogl_ref.dll --doom3 GLIDE3REC_BOARD=napalm RETROGL_EMULATE=all
  run rd3skip retrogl_ref.dll --doom3 GLIDE3REC_BOARD=napalm RETROGL_EMULATE=all RETROGL_DOT3=skip
fi
wineserver -k 2>/dev/null
chown -R "${HOSTUID:-1000}:${HOSTGID:-1000}" /w
exit 0
EOS
chmod +x "$OUT/run.sh"
timeout 3000 docker run --rm --init --network none -e RETROGL_DEFER -e GLIDE3REC_FLAT -e FX_PROFILE -e RETROGL_TEST_WDEPTH -e RETROGL_TEST_WHITE -e HOSTUID="$(id -u)" -e HOSTGID="$(id -g)" \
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
lines = ["tnlreuse_wine: ICD md5 %s" % md5]
fail = []
ref = read("ref.md5").strip()
arms = ["v3off", "v3on", "v3d3", "d3off", "d3on", "d3skip"] + (["rv3off", "rd3off", "rd3skip"] if ref else [])
runs = {a: (read(a + ".out"), read(a + ".icdlog")) for a in arms}
steps = {a: re.findall(r"^STEP .*$", o, re.M) for a, (o, _) in runs.items()}
want_steps = {"v3off": 22, "v3on": 22, "v3d3": 22, "d3off": 26, "d3on": 26, "d3skip": 26,
              "rv3off": 22, "rd3off": 26, "rd3skip": 26}
if ref:
    lines.append("reference ICD md5 %s" % ref)
for a, (o, log) in runs.items():
    for l in re.findall(r"^(?:ICD|RESULT) .*$", o, re.M):
        lines.append("  %-5s %s" % (a, l))
        if l.startswith("RESULT"):
            fail.append("%s: %s" % (a, l))
    if len(steps[a]) != want_steps[a]:
        fail.append("%s did not finish (%d of %d steps)" % (a, len(steps[a]), want_steps[a]))

for a in arms:
    if steps[a] and not all(" state=" in st for st in steps[a]):
        fail.append("%s: the recorder reported no Glide state (an older glide3rec?)" % a)

def vpart(st):
    """a STEP line without its state hash: the vertex stream alone"""
    return re.sub(r" state=\S+ draws=\d+$", "", st)

def same(base, others, label, state_ok=None):
    """every STEP line equal - vertices and state. state_ok(other) may accept a
    state-only difference (its reason is appended to the lines)."""
    lines.append("-- %s: %s vs %s" % (label, base, ", ".join(others)))
    excused = {}
    for i, s0 in enumerate(steps[base]):
        bad = [o for o in others if i >= len(steps[o]) or steps[o][i] != s0]
        vbad = [o for o in bad if i >= len(steps[o]) or vpart(steps[o][i]) != vpart(s0)]
        sbad = [o for o in bad if o not in vbad]
        tag = "ok  "
        if vbad:
            tag = "DIFF"
        elif sbad:
            tag = "STAT"
        lines.append("%s %s" % (tag, s0))
        for o in bad:
            lines.append("     %-5s %s" % (o, steps[o][i] if i < len(steps[o]) else "(missing)"))
        for o in vbad:
            fail.append("vertex stream differs at %s (%s)" % (s0.split()[1], o))
        for o in sbad:
            if o not in excused:
                excused[o] = state_ok(o) if state_ok else None
            if not excused[o]:
                fail.append("Glide state differs at %s (%s)" % (s0.split()[1], o))
    for o, why in excused.items():
        if why:
            lines.append("     %-5s state differs only as checked: %s" % (o, why))

PAL_IDS, SRC_ID = {"902", "903"}, None
ids = {}
for ln in read("glide3rec_ids.txt").splitlines():
    k, nm = ln.split(" ", 1)
    ids[k] = nm
    if nm == "grTexSource":
        SRC_ID = k
PALETTED = {0x5, 0x6, 0xE}          # GR_TEXFMT_P_8, _P_8_6666, _AP_88

def dump(arm):
    out_ = []
    for ln in read(arm + ".dump").splitlines():
        m = re.match(r"draw (\d+):(.*?)( FULL)?$", ln)
        if not m:
            continue
        ent = {}
        for e in re.findall(r"\[([^\]]*)\]", m.group(2)):
            f = e.split()
            ent[f[0]] = tuple(f[1:])
        out_.append((int(m.group(1)), ent, bool(m.group(3))))
    return out_

def palette_only(a, b):
    """None unless arms a and b saw the same state at every draw except a
    palette that no texture source of that draw samples; else the reason."""
    da, db = dump(a), dump(b)
    if not da or len(da) != len(db):
        return None
    if SRC_ID is None:
        return None
    pal_draws = []
    for (na, ea, fa), (nb, eb, fb) in zip(da, db):
        if fa or fb:
            return None
        keys = set(ea) | set(eb)
        for k in keys:
            if ea.get(k) == eb.get(k):
                continue
            if k.split("/")[0] not in PAL_IDS:
                lines.append("     first non-palette state difference at draw %d: %s %s vs %s"
                             % (na, ids.get(k.split("/")[0], k), ea.get(k), eb.get(k)))
                return None
            srcs = [v for kk, v in ea.items() if kk.split("/")[0] == SRC_ID]
            srcs += [v for kk, v in eb.items() if kk.split("/")[0] == SRC_ID]
            if any(len(v) == 5 and int(v[4], 16) in PALETTED for v in srcs):
                lines.append("     draw %d: the palettes differ while a TMU's source is paletted" % na)
                return None
            pal_draws.append(na)
    if not pal_draws:
        return None
    return ("the palette alone, at %d of %d draws (draws %d-%d), none of which has a paletted "
            "texture source - a palette no draw samples" % (len(set(pal_draws)), len(da),
                                                           min(pal_draws), max(pal_draws)))

same("v3off", ["v3on", "v3d3"], "the Voodoo3 runs")
same("d3off", ["d3on"], "the DOOM 3 runs (Napalm, RETROGL_EMULATE=all, --doom3)")
if ref:
    same("v3off", ["rv3off"], "this build vs the reference, Voodoo3, reuse unset")
    same("d3off", ["rd3off"], "this build vs the reference, DOOM 3 paths, reuse unset")
    same("d3skip", ["rd3skip"], "this build vs the reference, RETROGL_DOT3=skip (passes drawn after dropped ones)",
         state_ok=lambda o: palette_only("d3skip", o))

# A build without the switch (retro3dfx-094-compactfix: the audit fixes alone)
# cannot write the reuse log lines; its "on" arms are simply the off path again,
# which the stream/state comparisons above already require. Told from the image:
# the switch's getenv literal, a whole NUL-terminated string.
has_switch = b"RETROGL_TNL_REUSE\x00" in (out / "retrogl.dll").read_bytes()
if not has_switch:
    lines.append("this build does not read RETROGL_TNL_REUSE (no such getenv literal in the image): "
                 "its v3on/v3d3/d3on arms are the off path, and the reuse log checks do not apply")
TOT = re.compile(r"tnl reuse totals: RETROGL_TNL_REUSE=(\S+) \(this context\) - (\d+) draw\(s\) "
                 r"keyed: (\d+) reused the draw before's transformed positions \((\d+) vertices "
                 r"not transformed again\), (\d+) transformed \(a new key\), (\d+) dropped before "
                 r"the transform [^;]*; not keyed: (\d+) with positions in client memory, (\d+) other")
for a, word in (("v3on", "1"), ("d3on", "doom3")) if has_switch else ():
    o, log = runs[a]
    m = re.search(r"EXPECT keyed=(\d+) reused=(\d+) transformed=(\d+) client=(\d+) other=(\d+) "
                  r"dropped=(\d+)", o)
    t = TOT.search(log)
    if not m:
        fail.append("%s: no EXPECT line from the probe" % a)
    elif not t:
        fail.append("%s: no 'tnl reuse totals' line in C:\\retrogl.log" % a)
    else:
        want = tuple(int(x) for x in m.groups())
        got = (int(t.group(2)), int(t.group(3)), int(t.group(5)), int(t.group(7)),
               int(t.group(8)), int(t.group(6)))
        lines.append("%s totals: keyed/reused/transformed/client/other/dropped = %s (expected %s); "
                     "%s vertices not transformed again" % (a, got, want, t.group(4)))
        if got != want:
            fail.append("%s: the ICD's totals are not the probe's expectation" % a)
        if t.group(1) != word:
            fail.append("%s: the totals line names RETROGL_TNL_REUSE=%s, not %s" % (a, t.group(1), word))
        if "COUNTS DISAGREE" in log:
            fail.append("%s: the ICD's counts disagree" % a)
creation = {
    "v3off": "tnl reuse: RETROGL_TNL_REUSE=0 - off: every draw",
    "v3on": "tnl reuse: RETROGL_TNL_REUSE=1 - on in every process: a draw",
    "v3d3": "tnl reuse: RETROGL_TNL_REUSE=doom3 - off (this process is not in RETROGL_EMULATE's scope): every draw",
    "d3off": "tnl reuse: RETROGL_TNL_REUSE=0 - off: every draw",
    "d3on": "tnl reuse: RETROGL_TNL_REUSE=doom3 - on (this process is in RETROGL_EMULATE's scope): a draw",
}
for a, want in creation.items() if has_switch else ():
    log = runs[a][1]
    if want not in log:
        fail.append("%s: the creation line is not %r" % (a, want))
    if a in ("v3off", "v3d3", "d3off") and "tnl reuse totals" in log:
        fail.append("%s: a run that keys nothing wrote a totals line" % a)
    for l in log.splitlines():
        if "tnl reuse" in l:
            lines.append("  %-5s %s" % (a, strip(l)[:250]))

D3 = re.compile(r"doom3 totals: DOT3 draws (\d+) with (\d+) palette download\(s\), (\d+) kept the "
                r"last palette .*?, (\d+) dropped by RETROGL_DOT3=skip, (\d+) dropped .*?, (\d+) drawn "
                r"with the per-vertex term alone .*?; cube faces stored (\d+) .*?, (\d+) cube draw\(s\) "
                r"dropped;(?: [^;]*;)? two-sided stencil draws (\d+) walked twice over one transform"
                r"(?: \(\d+ point/line run\(s\) in them given the front state once\))?, "
                r"(\d+) state\(s\) sent to software")
# (the cube track, retro3dfx-094-cube, adds "; <n> DOT3-state change(s) raised the
# texture setup themselves" before the stencil clause - checked on a merged tree;
# the auditfix group, retro3dfx-093-fixes2, adds " (<n> point/line run(s) in them
# given the front state once)" after "transform" - the 0.1.94 integration's line
# carries both)
d3 = {}
for a in ("d3off", "d3on", "d3skip"):
    m = D3.search(runs[a][1])
    if not m:
        fail.append("%s: no 'doom3 totals' line - the DOOM 3 paths were not in scope" % a)
        continue
    d3[a] = tuple(int(x) for x in m.groups())
    names = ("dot3_palette", "palettes", "kept", "skip", "nopal", "vertex_only", "cube_faces",
             "cube_dropped", "s2_walked", "s2_soft")
    lines.append("%s doom3 totals: %s" % (a, ", ".join("%s=%d" % kv for kv in zip(names, d3[a]))))
    v = dict(zip(names, d3[a]))
    need = ((("skip", 2), ("cube_dropped", 1), ("s2_walked", 2)) if a == "d3skip" else
            (("dot3_palette", 2), ("vertex_only", 1), ("cube_dropped", 1), ("s2_walked", 2)))
    for k, lo in need:
        if v[k] < lo:
            fail.append("%s: %s=%d - the DOOM 3 step for it did not take its path" % (a, k, v[k]))
    if v["s2_soft"]:
        fail.append("%s: a two-sided stencil state went to software" % a)
if "d3off" in d3 and "d3on" in d3 and d3["d3off"] != d3["d3on"]:
    fail.append("the DOOM 3 paths ran differently with reuse on (doom3 totals differ)")
lines.append("tnlreuse_wine: %s" % ("SAME VERTEX STREAM AND GLIDE STATE IN EVERY RUN, " +
                                    ("REUSE COUNTED AS EXPECTED" if has_switch else
                                     "NO RETROGL_TNL_REUSE IN THIS BUILD (ITS 'ON' ARMS ARE THE OFF PATH)")
                                    + ", DOOM 3 PATHS TAKEN" +
                                    (", THE REFERENCE'S STREAM AND STATE WITH REUSE OFF (RETROGL_DOT3"
                                     "=skip: A PALETTE NO DRAW SAMPLES MAY DIFFER, CHECKED)"
                                     if ref else "") if not fail
                                    else "FAILED: " + "; ".join(fail)))
(out / "results.txt").write_text("\n".join(lines) + "\n")
print("\n".join(lines))
sys.exit(1 if fail else 0)
PY
