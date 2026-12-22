#!/usr/bin/env bash
# nv10_wine.sh - check ICD 0.1.107-nv10's stage S1 (fork retro3dfx-gl, branch
# retro3dfx-0107-nv10: GL_NV_register_combiners under RETROGL_NV10, no
# classifier yet) off the box: under Wine 8 (the local retro-wine:bookworm
# image) tools/nv10_probe.c drives the ICD over a RECORDING fake glide3x
# (tools/glide3rec_gen.py: a board with no hardware, hashing every vertex the
# ICD sends and the effective Glide state each draw sees, and dumping that
# state per draw, GLIDE3REC_DUMP) in these runs. The probe is no doom3*.exe,
# so RETROGL_EMULATE=all puts it in scope and leaving it unset puts it out;
# GLIDE3REC_BOARD=napalm is the fake's Voodoo5 (32-bit, hardware stencil,
# COMBINE), unset its Voodoo3 (classic path, no combine extension):
#
#   u       this build, napalm, in scope, RETROGL_NV10 unset
#   f       ... RETROGL_NV10=flat, --nv: advertised, DOOM 3's NV10 passes run
#   n1 non nratio nfold nnospec   RETROGL_NV10=1 / on / ratio / fold / nospec,
#           --nv: S1 treats every mode alike, so each must equal f
#   n0 noff nbad                  RETROGL_NV10=0 / off / bogus: nothing
#           installed, no NV call made - each must equal u
#   uo fo   out of scope (RETROGL_EMULATE unset), unset / flat --nv
#   uc fc   RETROGL_CUBEMAP=0 (no cube maps), unset / flat --nv
#   ud fd   RETROGL_DOT3=0 (no DOT3), unset / flat --nv
#   u3 f3   the Voodoo3 board (no combine extension: no DOT3), unset / flat --nv
#
# and, given the REFERENCE build (ICD 0.1.105, vcr-kmd/evidence/perf_1221/
# icd0105/opengl32_retail_v0.1.105_a73eb2b5.dll), the same probe over it with no
# NV call ever made (its NV slots are Mesa's argument-less no-op):
#
#   r rf ro r3   = u, u with RETROGL_NV10=flat, uo, u3
#
#   bash voodoo-cleanroom/tools/nv10_wine.sh <icd.dll> <outdir> [reference.dll]
#
# Exit 0 = with RETROGL_NV10 unset this build is 0.1.105 to everything the
# probe can see: the extension string byte for byte, REGISTER_COMBINERS_NV
# through glEnable/glDisable/glIsEnabled and the four Get forms (INVALID_ENUM,
# nothing written), every draw's vertices and Glide state (STEP hashes and the
# per-draw state dump, line for line), in scope, out of scope and on the
# Voodoo3; 0, off and an unknown value are the same as unset; set but not
# advertised (out of scope, no cube maps, no DOT3, the Voodoo3) the string and
# every draw are still unset's and each of the 13 entry points raises
# GL_INVALID_OPERATION and writes nothing; advertised, the string is unset's
# with "GL_NV_register_combiners " added and nothing else, the 13 names resolve,
# the non-combiner draws before any combiner call are unset's, DOOM 3's per-pass
# call sequences raise no GL error, every alpha-only pass is drawn with the
# alpha combine all zero (source alpha 0) and every RGB pass adds no draw,
# every probe CHECK (setter forms, getters, spec errors, Push/PopAttrib,
# display lists) passed, a new context reads the colour-sum clamp TRUE, all six modes give the same streams, and the ICD's own
# "nv10: mode" and "nv10 totals" lines in C:\retrogl.log say what the probe did.
# Proves nothing about a real board, speed, or the picture; S1 has no
# classifier, so nothing here is DOOM 3's lighting.
set -euo pipefail
HERE="$(cd "$(dirname "$0")/.." && pwd)"
CROSS=i686-w64-mingw32-
IMAGE=retro-wine:bookworm
ICD="${1:-}"
OUT="${2:-}"
[ -n "$ICD" ] && [ -f "$ICD" ] && [ -n "$OUT" ] || {
  echo "usage: $0 <icd.dll> <outdir> [reference.dll]"; exit 2; }
REF="${3:-}"
[ -z "$REF" ] || [ -f "$REF" ] || { echo "no reference DLL: $REF"; exit 2; }
mkdir -p "$OUT"
rm -f "$OUT"/*.out "$OUT"/*.icdlog "$OUT"/*.dump "$OUT"/results.txt "$OUT"/retrogl_ref.dll \
      "$OUT"/ref.md5
python3 -I "$HERE/tools/glide3rec_gen.py" "$ICD" "$OUT"
${CROSS}gcc -shared -O1 -Wall -Wno-unused-parameter -o "$OUT/glide3x.dll" \
    "$OUT/glide3rec.c" "$OUT/glide3x.def"
${CROSS}gcc -O1 -Wall -o "$OUT/nv10_probe.exe" "$HERE/tools/nv10_probe.c" -lgdi32 -luser32
cp "$ICD" "$OUT/retrogl.dll"
if [ -n "$REF" ]; then
  cp "$REF" "$OUT/retrogl_ref.dll"
  md5sum "$REF" | cut -c1-32 > "$OUT/ref.md5"
fi

cat > "$OUT/run.sh" <<'EOS'
#!/bin/sh
# inside the container: /w holds retrogl.dll, glide3x.dll, nv10_probe.exe
export WINEDEBUG=-all WINEDLLOVERRIDES="mscoree,mshtml="
cd /w
Xvfb :7 -screen 0 1024x768x24 -nolisten tcp >/dev/null 2>&1 &
sleep 2
export DISPLAY=:7 WINEPREFIX=/tmp/wp7
timeout 300 wineboot -i >/dev/null 2>&1 || echo "wineboot rc=$?"
run() {   # run <arm> <icd> <probe arg> [VAR=value ...]
  arm=$1; dll=$2; parg=$3; shift 3
  rm -f "$WINEPREFIX/drive_c/retrogl.log"
  env "$@" GLIDE3REC_DUMP="Z:\\w\\$arm.dump" timeout 180 wine nv10_probe.exe $dll $parg \
      > "$arm.out" 2>/dev/null < /dev/null
  echo "$arm rc=$?"
  cp "$WINEPREFIX/drive_c/retrogl.log" "$arm.icdlog" 2>/dev/null || echo "(no retrogl.log)" > "$arm.icdlog"
}
N="GLIDE3REC_BOARD=napalm"
IN="RETROGL_EMULATE=all"
run u       retrogl.dll ""   $N $IN
run f       retrogl.dll --nv $N $IN RETROGL_NV10=flat
run n1      retrogl.dll --nv $N $IN RETROGL_NV10=1
run non     retrogl.dll --nv $N $IN RETROGL_NV10=on
run nratio  retrogl.dll --nv $N $IN RETROGL_NV10=ratio
run nfold   retrogl.dll --nv $N $IN RETROGL_NV10=fold
run nnospec retrogl.dll --nv $N $IN RETROGL_NV10=nospec
run n0      retrogl.dll ""   $N $IN RETROGL_NV10=0
run noff    retrogl.dll ""   $N $IN RETROGL_NV10=off
run nbad    retrogl.dll ""   $N $IN RETROGL_NV10=bogus
run uo      retrogl.dll ""   $N
run fo      retrogl.dll --nv $N RETROGL_NV10=flat
run uc      retrogl.dll ""   $N $IN RETROGL_CUBEMAP=0
run fc      retrogl.dll --nv $N $IN RETROGL_CUBEMAP=0 RETROGL_NV10=flat
run ud      retrogl.dll ""   $N $IN RETROGL_DOT3=0
run fd      retrogl.dll --nv $N $IN RETROGL_DOT3=0 RETROGL_NV10=flat
run u3      retrogl.dll ""   $IN
run f3      retrogl.dll --nv $IN RETROGL_NV10=flat
if [ -f retrogl_ref.dll ]; then
  run r     retrogl_ref.dll "" $N $IN
  run rf    retrogl_ref.dll "" $N $IN RETROGL_NV10=flat
  run ro    retrogl_ref.dll "" $N
  run r3    retrogl_ref.dll "" $IN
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
lines = ["nv10_wine: ICD md5 %s" % md5]
fail = []
ref = read("ref.md5").strip()
CAND = ["u", "f", "n1", "non", "nratio", "nfold", "nnospec", "n0", "noff", "nbad",
        "uo", "fo", "uc", "fc", "ud", "fd", "u3", "f3"]
REFS = ["r", "rf", "ro", "r3"] if ref else []
ADV = ["f", "n1", "non", "nratio", "nfold", "nnospec"]
MODE = {"f": "flat", "n1": "flat", "non": "flat", "nratio": "ratio", "nfold": "fold",
        "nnospec": "nospec", "fo": "flat", "fc": "flat", "fd": "flat", "f3": "flat"}
NOTADV = {"fo": "uo", "fc": "uc", "fd": "ud", "f3": "u3"}
SAMEASU = ["n0", "noff", "nbad"]
if ref:
    lines.append("reference ICD md5 %s" % ref)
else:
    lines.append("NO REFERENCE GIVEN: the byte-identity to ICD 0.1.105 was NOT checked")
arms = CAND + REFS
o = {a: read(a + ".out") for a in arms}
log = {a: read(a + ".icdlog") for a in arms}
dump = {a: read(a + ".dump").splitlines() for a in arms}

def field(a, tag):
    m = re.search(r"^%s (.*)$" % re.escape(tag), o[a], re.M)
    return m.group(1) if m else None

STEP = re.compile(r"^STEP (\d+) (.+?) hash=([0-9a-f]{16}) verts=(\d+) calls=(\d+) "
                  r"state=([0-9a-f]{16}) draws=(\d+)$", re.M)
steps = {a: [dict(n=int(m.group(1)), name=m.group(2), h=m.group(3), verts=int(m.group(4)),
                  calls=int(m.group(5)), st=m.group(6), draws=int(m.group(7)))
             for m in STEP.finditer(o[a])] for a in arms}
NA = 8                                     # phase A steps
NB = 20                                    # phase B steps
NSEQ = 16                                  # enable, disable and the 14 passes
NCHECK = 64                                # the probe's CHECK lines (55 + the review's 9)
for a in arms:
    for l in re.findall(r"^(?:ICD|RESULT) .*$", o[a], re.M):
        lines.append("  %-7s %s" % (a, l))
        if l.startswith("RESULT"):
            fail.append("%s: %s" % (a, l))
    want = NA + (NB if a in ADV else 0)
    if len(steps[a]) != want or "DONE" not in o[a]:
        fail.append("%s did not finish (%d of %d steps%s)" % (
            a, len(steps[a]), want, "" if "DONE" in o[a] else ", no DONE"))
    if field(a, "PROCS") != "13/13":
        fail.append("%s: wglGetProcAddress resolved %s of the 13 names" % (a, field(a, "PROCS")))
    for l in re.findall(r"^PROC .*$", o[a], re.M):
        if not re.search(r"wgl=1 drv=1 export=1 same=1$", l):
            fail.append("%s: %s" % (a, l))
    e = field(a, "ERR phaseA")
    if e != "0":
        fail.append("%s: glGetError after phase A = %s" % (a, e))

def key(s):
    return (s["name"], s["h"], s["verts"], s["calls"], s["st"], s["draws"])

def same_streams(a, b, n=None, what=""):
    """the first n steps (all when None) and the matching dump lines equal"""
    sa, sb = steps[a][:n], steps[b][:n]
    if [key(s) for s in sa] != [key(s) for s in sb]:
        for x, y in zip(sa, sb):
            if key(x) != key(y):
                fail.append("%s vs %s%s: step %d '%s' differs: %s vs %s" % (
                    a, b, what, x["n"], x["name"], key(x)[1:], key(y)[1:]))
                break
        else:
            fail.append("%s vs %s%s: %d vs %d steps" % (a, b, what, len(sa), len(sb)))
        return False
    nd = sa[-1]["draws"] if sa else 0
    da, db = dump[a][:nd], dump[b][:nd]
    if len(da) != nd or len(db) != nd:
        fail.append("%s vs %s%s: the per-draw dumps hold %d and %d of %d draws" % (
            a, b, what, len(da), len(db), nd))
        return False
    for i, (x, y) in enumerate(zip(da, db)):
        if x != y:
            fail.append("%s vs %s%s: per-draw state differs at draw %d" % (a, b, what, i + 1))
            return False
    lines.append("same %-7s %-7s%s: %d steps, %d draws, vertex and state hashes and every "
                 "draw's state line equal" % (a, b, what, len(sa), nd))
    return True

UNSET_SAFE = ("enable=500 disable=500 isenabled=0/500 num=5a5a5a5a/500 max=5a5a5a5a/500 "
              "clamp=55/500 c0=-7,-7,-7,-7/500 c1=-7,-7,-7,-7/500 reg=5a5a5a5a/500")
# a new context's state, read before any combiner call: the colour-sum clamp starts TRUE (the
# spec's New State table; review F1 - bfda3c6 read clamp=0/0)
ADV_SAFE = ("enable=0 disable=0 isenabled=0/0 num=1/0 max=2/0 clamp=1/0 c0=0,0,0,0/0 "
            "c1=0,0,0,0/0 reg=0/0")
NVTOK = "GL_NV_register_combiners"

def tokens(s):
    return (s or "").split()

# ---- unset, 0, off, unknown: 0.1.105 to everything the probe sees ----
u_ext = field("u", "EXTSTR")
lines.append("u extension string: %d bytes, %d names, NV register combiners %s" % (
    len(u_ext or ""), len(tokens(u_ext)), "PRESENT" if NVTOK in tokens(u_ext) else "absent"))
for a in ["u", "n0", "noff", "nbad", "uo", "uc", "ud", "u3"] + REFS + list(NOTADV):
    if field(a, "NVEXT") != "0" or NVTOK in tokens(field(a, "EXTSTR")):
        fail.append("%s: GL_NV_register_combiners advertised" % a)
    if field(a, "SAFE") != UNSET_SAFE:
        fail.append("%s: SAFE %s, not 0.1.105's %s" % (a, field(a, "SAFE"), UNSET_SAFE))
for a in SAMEASU:
    if field(a, "EXTSTR") != u_ext:
        fail.append("%s: the extension string differs from unset's" % a)
    same_streams(a, "u")
if ref:
    for c, r in (("u", "r"), ("uo", "ro"), ("u3", "r3"), ("u", "rf")):
        if field(c, "EXTSTR") != field(r, "EXTSTR"):
            fail.append("%s vs %s (0.1.105): the extension string differs" % (c, r))
        else:
            lines.append("same %-7s %-7s: the extension string, byte for byte (%d bytes)" % (
                c, r, len(field(c, "EXTSTR") or "")))
        same_streams(c, r, what=" (0.1.105)")
    for a in REFS:
        if "[voodoo-cleanroom 0.1.105]" not in (field(a, "ICD") or ""):
            fail.append("%s: not ICD 0.1.105 (%s)" % (a, field(a, "ICD")))
for a in CAND:
    if "[voodoo-cleanroom 0.1.107-nv10]" not in (field(a, "ICD") or ""):
        fail.append("%s: not the 0.1.107-nv10 build (%s)" % (a, field(a, "ICD")))

# ---- set but not advertised: unset's string and streams, every entry point INVALID_OPERATION ----
for a, b in NOTADV.items():
    if field(a, "EXTSTR") != field(b, "EXTSTR"):
        fail.append("%s: the extension string differs from %s's" % (a, b))
    same_streams(a, b)
    offs = re.findall(r"^NVOFF (\S+) err=(\S+) wrote=(\d)$", o[a], re.M)
    bad = [x for x in offs if x[1] != "502" or x[2] != "0"]
    if len(offs) != 13 or bad:
        fail.append("%s: %d NVOFF lines, not INVALID_OPERATION/nothing written: %s" % (
            a, len(offs), bad))
    else:
        lines.append("%-7s not advertised: all 13 entry points raise GL_INVALID_OPERATION and "
                     "write nothing" % a)

# ---- advertised ----
ids = {}
for l in read("glide3rec_ids.txt").splitlines():
    p = l.split(None, 1)
    if len(p) == 2:
        ids[p[1].strip()] = p[0]
ACX, CCX, CMX = ids.get("grAlphaCombineExt"), ids.get("grColorCombineExt"), ids.get("grColorMaskExt")
ZERO_A = "[%s/0 0 0 0 0 0 0 0 0 0 0]" % ACX
ZERO_C = "[%s/0 9 1 0 0 0 1 0 0 0 0]" % CCX          # ITRGB, X, ZERO, ZERO, ZERO, invert C
ALPHA_ONLY = "[%s/0 0 0 0 1]" % CMX
DRAWN = {"B A ambient", "B P1 falloff", "B P2 bump.L", "B P4 bump.H", "B P1 translucent",
         "B P2 translucent", "B P4 translucent", "B fallback alpha-only"}
DROPPED = {"B P3 after A", "B P3 modulate", "B P3 inverse", "B P3 ignore", "B P5 specular",
           "B P3 translucent", "B P5 translucent", "B fallback rgb", "B feedback"}
for a in ADV:
    ext = field(a, "EXTSTR") or ""
    if field(a, "NVEXT") != "1":
        fail.append("%s: GL_NV_register_combiners NOT advertised" % a)
    elif ext.replace(NVTOK + " ", "", 1) != u_ext or ext.count(NVTOK) != 1:
        fail.append("%s: the extension string is not unset's plus the one name" % a)
    if field(a, "SAFE") != ADV_SAFE:
        fail.append("%s: SAFE %s, not %s" % (a, field(a, "SAFE"), ADV_SAFE))
    same_streams(a, "u", NA, " (phase A, before any combiner call)")
    seqs = re.findall(r"^SEQ (.+?) err=(\S+)$", o[a], re.M)
    if len(seqs) != NSEQ or any(e != "0" for _, e in seqs):
        fail.append("%s: DOOM 3's call sequences: %s" % (a, [s for s in seqs if s[1] != "0"]
                                                       or "%d SEQ lines" % len(seqs)))
    if field(a, "ERR phaseB") != "0":
        fail.append("%s: glGetError after phase B = %s" % (a, field(a, "ERR phaseB")))
    chk = re.findall(r"^CHECK (.+?) (ok|FAIL) (.*)$", o[a], re.M)
    bad = [c for c in chk if c[1] != "ok"]
    if len(chk) != NCHECK or bad or field(a, "CHECKS") != "%d failed 0" % len(chk):
        fail.append("%s: %d CHECKs, failed: %s" % (a, len(chk), bad))
    prev = steps[a][NA - 1]["draws"] if len(steps[a]) >= NA else 0
    for s in steps[a][NA:]:
        d = s["draws"] - prev
        rows = dump[a][prev:s["draws"]]
        name = s["name"]
        if name in DRAWN:
            if d <= 0:
                fail.append("%s: '%s' (alpha only) was not drawn" % (a, name))
            elif not all(ZERO_A in r and ZERO_C in r and ALPHA_ONLY in r for r in rows):
                fail.append("%s: '%s' drawn, but not with source alpha 0 and alpha writes "
                            "only" % (a, name))
        elif name in DROPPED:
            if d != 0:
                fail.append("%s: '%s' (RGB, or feedback) added %d draw(s)" % (a, name, d))
        elif name == "B off again":
            if d <= 0 or any(ZERO_A in r for r in rows):
                fail.append("%s: '%s': combiners off but drawn %d / with alpha 0" % (a, name, d))
        elif name.startswith("B shadows"):
            if d <= 0 and not name.endswith("n/a"):
                fail.append("%s: '%s' not drawn" % (a, name))
        else:
            fail.append("%s: unexpected step '%s'" % (a, name))
        prev = s["draws"]
    if a == "f":
        lines.append("f: phase B - %d SEQ lines all err=0, %d CHECKs ok; drawn with source alpha "
                     "0: %s; no draw: %s" % (len(seqs), len(chk), ", ".join(sorted(DRAWN)),
                                             ", ".join(sorted(DROPPED))))
for a in ADV[1:]:
    same_streams(a, "f", what=" (every mode is S1's)")

# ---- the ICD's own lines ----
NVLINE = re.compile(r"nv10: mode (\S+)( \[unknown value: 0 applies\])?, scope (\S+) "
                    r"\((in|not in) RETROGL_EMULATE's scope\) - (.*) \(fxnv10\.h\)$", re.M)
TOT = re.compile(r"nv10 totals: RETROGL_NV10=(\S+) \(S1, no classifier\) - unknown: (\d+) "
                 r"combiner state\(s\) drawn with source alpha 0, (\d+) draw\(s\) dropped "
                 r"\(they write R, G or B\); soft (\d+) \(.*?; (\d+) of those draws dropped\)")
WHY = {"u": "not advertised, none", "n0": "not advertised, none", "noff": "not advertised, none",
       "nbad": "not advertised, none", "uo": "not advertised, none",
       "uc": "not advertised, none", "ud": "not advertised, none", "u3": "not advertised, none",
       "fo": "(out of scope)", "fc": "(cube maps are not", "fd": "(DOT3 is not",
       "f3": "(DOT3 is not"}
for a in CAND:
    ms = NVLINE.findall(log[a])
    if len(ms) != 1:
        fail.append("%s: %d 'nv10: mode' lines in C:\\retrogl.log" % (a, len(ms)))
        continue
    mode, unk, exe, scope, text = ms[0]
    want = MODE.get(a, "0")
    inscope = a not in ("uo", "fo")
    if mode != want or exe != "nv10_probe.exe" or (scope == "in") != inscope \
            or bool(unk) != (a == "nbad"):
        fail.append("%s: nv10 line says mode %s%s, scope %s (%s)" % (a, mode, unk, exe, scope))
    if a in ADV and not text.startswith("GL_NV_register_combiners ADVERTISED"):
        fail.append("%s: nv10 line: %s" % (a, text))
    if a in WHY and WHY[a] not in text:
        fail.append("%s: nv10 line '%s' does not say '%s'" % (a, text, WHY[a]))
    t = TOT.findall(log[a])
    if a in ADV:
        if len(t) != 1:
            fail.append("%s: %d 'nv10 totals' lines" % (a, len(t)))
        else:
            m, z, unk2, soft, sd = t[0]
            got = (m, int(z), int(unk2), int(soft), int(sd))
            exp = (MODE[a], len(DRAWN), len(DROPPED) - 1, 1, 0)   # feedback is not a drop
            if got != exp:
                fail.append("%s: nv10 totals %s, the probe made %s" % (a, got, exp))
            elif a == "f":
                lines.append("f: nv10 totals: %d states drawn with source alpha 0, %d draws "
                             "dropped, soft %d (%d dropped) - as the probe made them" % got[1:])
    elif t:
        fail.append("%s: an 'nv10 totals' line, but nothing was advertised" % a)
    caps = re.search(r"caps: (.*)$", log[a], re.M)
    if not caps or "RETROGL_NV10=0" not in caps.group(1):
        fail.append("%s: the caps line has no RETROGL_NV10 marker" % a)
for a in REFS:
    # any line of its own that starts with nv10 (the probe's file name, nv10_probe.exe, sits
    # inside other lines), the two formats, or the marker
    if re.search(r"^nv10", log[a], re.M) or NVLINE.search(log[a]) or TOT.search(log[a]) \
            or "RETROGL_NV10" in log[a]:
        fail.append("%s: ICD 0.1.105 wrote an nv10 line or marker" % a)

# the whole C:\retrogl.log, unset against 0.1.105: the same lines once the nv10 line and
# the RETROGL_NV10 caps markers are taken out (and the process id, window handles and the
# context's address, which differ from run to run)
def norm(t, cand):
    res = []
    for l in t.splitlines():
        if cand and l.startswith(("nv10: mode", "nv10 totals")):
            continue
        l = re.sub(r"\bpid=\d+", "pid=N", l)
        l = re.sub(r"\b(hWnd|win|ctx)=[0-9a-fA-F]+", r"\1=X", l)
        l = re.sub(r" RETROGL_(?:CAP|DEFAULT):RETROGL_NV10=\S+", "", l)
        res.append(l)
    return res
if ref:
    for c, r in (("u", "r"), ("uo", "ro"), ("u3", "r3"), ("u", "rf")):
        x, y = norm(log[c], True), norm(log[r], False)
        if x != y or not x:
            d = [i for i, (p, q) in enumerate(zip(x, y)) if p != q]
            fail.append("%s vs %s (0.1.105): C:\\retrogl.log differs beyond the nv10 line and "
                        "markers (%d vs %d lines, first difference at line %s)" % (
                            c, r, len(x), len(y), d[0] + 1 if d else "-"))
        else:
            lines.append("same %-7s %-7s: C:\\retrogl.log, %d lines, once the nv10 line, the "
                         "RETROGL_NV10 caps markers, pids, handles and addresses are taken out" % (
                             c, r, len(x)))
for a in ("u", "f", "fo", "nbad"):
    m = NVLINE.search(log[a])
    if m:
        lines.append("  %-7s %s" % (a, m.group(0)[:260]))
t = TOT.search(log["f"])
if t:
    lines.append("  f       %s" % t.group(0)[:260])

lines.append("RESULT: " + ("PASS" if not fail else "FAIL"))
lines += ["  FAIL " + f for f in fail]
(out / "results.txt").write_text("\n".join(lines) + "\n")
print("\n".join(lines))
sys.exit(1 if fail else 0)
PY
