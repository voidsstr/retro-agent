#!/usr/bin/env bash
# auditfix_wine.sh - check ICD 0.1.94 auditfix (the 0.1.93 audit's "auditfix"
# group) off the box, on the BUILT DLL: under Wine 8 (the local
# retro-wine:bookworm image) tools/auditfix_probe.c sets the audit's states
# through the ICD over an EVENT-recording fake glide3x (tools/glide3evt_gen.py:
# a Voodoo5 with no hardware, logging the depth bias, stencil zpass op and write
# mask of every draw and every texture-combine call), in three runs:
#
#   main   RETROGL_EMULATE=all (the probe is no doom3*.exe), FX_LOD_BIAS=0,
#          a 32-bit context: S1 the bias over triangles/lines/points, S2/S3 the
#          two-sided split with lines/points, S4 the stencil pop (GL queries),
#          S5 SUBTRACT / ADD_SIGNED with ONE_MINUS operands, S6 the DOT3 gate
#   f32    a 16-bit context with GLIDE3EVT_BITS_DEPTH=32 (what FX_GLIDE_BPP=32
#          makes our h5 Glide do): S7 one constant fill offset
#   f16    the same with Glide reporting 16 (the control: the bias is taken)
#
# and, given a REFERENCE build (0.1.93 r10, vcr-kmd/evidence/perf_1215/
# doom3_093/opengl32_retail_v0.1.93_r10.dll), the same runs over it (rmain,
# rf32), which must show the audit's defects - so these checks see them.
#
#   bash voodoo-cleanroom/tools/auditfix_wine.sh <icd.dll> [outdir] [reference.dll]
#
# Exit 0 = every check of this build passes and, with a reference, every check
# for a defect FAILS on the reference. It proves nothing about a real board;
# only what the ICD asks the card to do, its GL state and its log lines.
set -euo pipefail
HERE="$(cd "$(dirname "$0")/.." && pwd)"
CROSS=i686-w64-mingw32-
IMAGE=retro-wine:bookworm
ICD="${1:-}"
[ -n "$ICD" ] && [ -f "$ICD" ] || { echo "usage: $0 <icd.dll> [outdir] [reference.dll]"; exit 2; }
OUT="${2:-$HERE/out/auditfix_wine}"
REF="${3:-}"
[ -z "$REF" ] || [ -f "$REF" ] || { echo "no reference DLL: $REF"; exit 2; }
mkdir -p "$OUT"
rm -f "$OUT"/*.out "$OUT"/*.evt "$OUT"/*.icdlog "$OUT"/results.txt "$OUT"/retrogl_ref.dll "$OUT"/ref.md5
python3 -I "$HERE/tools/glide3evt_gen.py" "$ICD" "$OUT"
${CROSS}gcc -shared -O1 -Wall -Wno-unused-parameter -o "$OUT/glide3x.dll" \
    "$OUT/glide3evt.c" "$OUT/glide3x.def"
${CROSS}gcc -O1 -Wall -o "$OUT/auditfix_probe.exe" "$HERE/tools/auditfix_probe.c" -lgdi32 -luser32
cp "$ICD" "$OUT/retrogl.dll"
md5sum "$ICD" | cut -c1-32 > "$OUT/icd.md5"
if [ -n "$REF" ]; then
  cp "$REF" "$OUT/retrogl_ref.dll"
  md5sum "$REF" | cut -c1-32 > "$OUT/ref.md5"
fi
grep -o '"RETROGL_[A-Z_]*[ :][^"]*"' \
  "$HERE/build/retro3dfx-gl/src/mesa/drivers/glide/fxcaps.h" | tr -d '"' > "$OUT/caps.txt"

cat > "$OUT/run.sh" <<'EOS'
#!/bin/sh
# inside the container: /w holds retrogl.dll, glide3x.dll, auditfix_probe.exe
export WINEDEBUG=-all WINEDLLOVERRIDES="mscoree,mshtml="
cd /w
Xvfb :7 -screen 0 1024x768x24 -nolisten tcp >/dev/null 2>&1 &
sleep 2
export DISPLAY=:7 WINEPREFIX=/tmp/wp7
timeout 300 wineboot -i >/dev/null 2>&1 || echo "wineboot rc=$?"
run() {   # run <arm> <icd> <probe arg> [VAR=value ...]
  arm=$1; dll=$2; parg=$3; shift 3
  rm -f "$WINEPREFIX/drive_c/retrogl.log" "$WINEPREFIX/drive_c/glide3evt.log"
  env "$@" timeout 180 wine auditfix_probe.exe $dll $parg > "$arm.out" 2>/dev/null < /dev/null
  echo "$arm rc=$?"
  cp "$WINEPREFIX/drive_c/retrogl.log" "$arm.icdlog" 2>/dev/null || echo "(no retrogl.log)" > "$arm.icdlog"
  cp "$WINEPREFIX/drive_c/glide3evt.log" "$arm.evt" 2>/dev/null || echo "(no event log)" > "$arm.evt"
}
run main retrogl.dll ""          RETROGL_EMULATE=all FX_LOD_BIAS=0
run f32  retrogl.dll --forced32  GLIDE3EVT_BITS_DEPTH=32
run f16  retrogl.dll --forced32
if [ -f retrogl_ref.dll ]; then
  run rmain retrogl_ref.dll ""         RETROGL_EMULATE=all FX_LOD_BIAS=0
  run rf32  retrogl_ref.dll --forced32 GLIDE3EVT_BITS_DEPTH=32
fi
wineserver -k 2>/dev/null
chown -R "${HOSTUID:-1000}:${HOSTGID:-1000}" /w
exit 0
EOS
chmod +x "$OUT/run.sh"
timeout 3000 docker run --rm --init -e HOSTUID="$(id -u)" -e HOSTGID="$(id -g)" \
    -v "$OUT:/w" "$IMAGE" /w/run.sh

python3 -I - "$OUT" <<'PY'
import re, sys
from pathlib import Path
out = Path(sys.argv[1])
def read(name):
    p = out / name
    return p.read_text(encoding="latin-1") if p.exists() else ""
md5, ref = read("icd.md5").strip(), read("ref.md5").strip()
caps = [l.strip() for l in read("caps.txt").splitlines() if l.strip()]
INC, DEC = 6, 7                       # GR_STENCILOP_INCR_WRAP / DECR_WRAP

def segments(evt):
    seg, cur = {}, None
    for l in evt.splitlines():
        if l.startswith("MARK "):
            cur = l[5:].strip()
            seg.setdefault(cur, [])
        elif cur is not None:
            seg[cur].append(l)
    return seg

def draws(lines):
    out = []
    for l in lines:
        m = re.match(r"DRAW (\d+) (\d+) (\d+) bias=(-?\d+) cull=(-?\d+) zpass=(-?\d+) smask=(-?\d+)", l)
        if not m:
            continue
        kind, mode, count, bias, cull, zp, sm = map(int, m.groups())
        if kind in (1, 4) or (kind in (5, 6) and mode >= 3):
            cls, n = "tri", (count // 3 if kind in (5, 6) and mode == 6 else 1)
        elif kind == 2 or (kind in (5, 6) and mode in (1, 2)):
            cls, n = "line", (count // 2 if kind in (5, 6) and mode == 2 else 1)
        else:
            cls, n = "point", (count if kind in (5, 6) else 1)
        out.append(dict(cls=cls, n=n, bias=bias, cull=cull, zpass=zp, smask=sm))
    return out

def delta(ds, cls):
    t = 0
    for d in ds:
        if d["cls"] == cls and d["smask"] != 0:
            t += d["n"] * (1 if d["zpass"] == INC else -1 if d["zpass"] == DEC else 0)
    return t

def seg_of(seg, prefix):
    k = [s for s in seg if s.startswith(prefix)]
    return seg[k[0]] if k else None

def checks(arm, f32arm, f16arm):
    """(name, ok, detail, is_defect_check) for one DLL's runs"""
    res = []
    o, evt, log = read(arm + ".out"), read(arm + ".evt"), read(arm + ".icdlog")
    seg = segments(evt)
    s1 = seg_of(seg, "S1 a constant")
    if s1 is None:
        res.append(("S1 ran", False, "no S1 segment in the event log", False))
    else:
        d = draws(s1)
        t = [x["bias"] for x in d if x["cls"] == "tri"]
        lp = [x["bias"] for x in d if x["cls"] != "tri"]
        res.append(("S1 triangles drawn with the bias -600", bool(t) and all(b == -600 for b in t),
                    "tri bias %s" % t, False))
        res.append(("S1 lines/points drawn with no bias", bool(lp) and all(b == 0 for b in lp),
                    "line/point bias %s" % lp, True))
    for tag, name, want_tri in (("S2 two-sided, culling off", "S2", None),
                                ("S3 two-sided, GL_FRONT culled", "S3", DEC)):
        s = seg_of(seg, tag)
        if s is None:
            res.append((name + " ran", False, "no segment (GL_EXT_stencil_two_side?)", False))
            continue
        d = draws(s)
        dl, dp = delta(d, "line"), delta(d, "point")
        res.append(("%s lines +1 each, points +1 each (the front state once)" % name,
                    dl == 2 and dp == 2, "lines %+d points %+d over 2 + 2" % (dl, dp), True))
        zt = sorted(set(x["zpass"] for x in d if x["cls"] == "tri" and x["smask"] != 0))
        okt = zt == [INC, DEC] if want_tri is None else zt == [DEC]
        res.append(("%s triangles: back state in walk 1 / the only walk%s" %
                    (name, ", front state in walk 2" if want_tri is None else ""), okt,
                    "triangle zpass ops %s" % zt, False))
    for l in re.findall(r"^CHECK .*$", o, re.M):
        m = re.match(r"CHECK (ok  |FAIL) (S4 .*?)(?: - (.*))?$", l)
        if m:
            res.append((m.group(2), m.group(1) == "ok  ", m.group(3) or "", True))
    s5a = seg_of(seg, "S5a")
    tcc = [tuple(map(int, l.split()[1:])) for l in (s5a or []) if l.startswith("TCC ")]
    hit = [t for t in tcc if (t[2], t[4], t[10]) == (2, 2, 1)]
    res.append(("S5a SUBTRACT with a ONE_MINUS Arg1: (1-A)+(1-B) inverted",
                bool(hit), "TCC (a_mode, b_mode, invert) %s" % sorted(set((t[2], t[4], t[10]) for t in tcc)),
                True))
    s5b = seg_of(seg, "S5b")
    nd = len(draws(s5b or []))
    ct = re.search(r"combine totals: (\d+) texture-combine state\(s\) sent to software", log)
    res.append(("S5b ADD_SIGNED of two ONE_MINUS operands scaled: software, counted",
                nd == 0 and bool(ct) and int(ct.group(1)) >= 1,
                "%d hardware draw(s); %s" % (nd, ct.group(0) if ct else "no combine totals line"), True))
    for tag, want in (("S6a", True), ("S6b", False), ("S6c", False), ("S6d", True)):
        s = seg_of(seg, tag)
        n = len(draws(s or []))
        res.append(("%s DOT3 %s" % (tag, "drawn" if want else "dropped"), (n > 0) == want,
                    "%d draw(s)" % n, not want))
    m = re.search(r"drawn with the per-vertex term alone \([^)]*\), (\d+) dropped \(a unit-0 env, colour "
                  r"mask or lighting the emulation does not reproduce\), (\d+) with a primary colour", log)
    res.append(("S6 doom3 totals: 2 DOT3 states dropped, 1 non-white primary colour counted",
                bool(m) and (int(m.group(1)), int(m.group(2))) == (2, 1),
                m.group(0)[-120:] if m else "no such totals fields", True))
    # [0.1.94 review] S2+S3 are six separate two-sided draws (lines, points,
    # triangles, twice) after S1's triangles: 4 point/line runs happened. fxs2Begin
    # judged the PREVIOUS draw's raster class at the render start, so the release
    # candidate be8b587e counted 8 (fxsetup.c fxs2_first_class)
    m = re.search(r"two-sided stencil draws (\d+) walked twice over one transform \((\d+) point/line "
                  r"run\(s\)", log)
    res.append(("S2+S3 doom3 totals: 6 two-sided draws, 4 point/line runs (each that happened, once)",
                bool(m) and (int(m.group(1)), int(m.group(2))) == (6, 4),
                m.group(0) if m else "no such totals fields", True))
    cl = [l for l in log.splitlines() if "caps: " in l]
    line = cl[0][cl[0].index("caps: ") + 6:] if cl else ""
    toks = line.split(" ") if line else []
    joined = [t for t in re.split(r" (?=RETROGL_)", line)] if line else []
    res.append(("caps: ONE line with all %d markers, in order" % len(caps),
                len(cl) == 1 and joined == caps,
                "%d caps line(s), %d markers, last %r" % (len(cl), len(joined), joined[-1] if joined else ""),
                True))
    res.append(("aa lod bias: FX_LOD_BIAS=0 reported as not winning",
                "no bias forced (FX_LOD_BIAS is set but reads 0, the same as unset: it does not win)" in log,
                (re.search(r"aa lod bias: .*", log) or re.search("$", "")).group(0)[:160], True))
    # S7: the 16-bit context Glide promoted
    for a, promoted in ((f32arm, True), (f16arm, False)):
        if a is None:
            continue
        e, lg = read(a + ".evt"), read(a + ".icdlog")
        s7 = seg_of(segments(e), "S7")
        t = [x["bias"] for x in draws(s7 or []) if x["cls"] == "tri"]
        if promoted:
            m = re.search(r"(\d+) left to the per-triangle path", lg)
            res.append(("S7 promoted 16-bit context: no chip bias (the template), logged and counted",
                        bool(t) and all(b == 0 for b in t) and "Glide renders it at 32 bits per pixel" in lg
                        and bool(m) and int(m.group(1)) >= 1,
                        "tri bias %s; %s" % (t, m.group(0) if m else "no 'left to the per-triangle path'"),
                        True))
        else:
            res.append(("S7 control (Glide 16-bit): the chip bias -600", bool(t) and all(b == -600 for b in t)
                        and "Glide renders it at 32 bits per pixel" not in lg, "tri bias %s" % t, False))
    return res

lines = ["auditfix_wine: ICD md5 %s" % md5]
fail = []
new = checks("main", "f32", "f16")
for name, ok, det, _ in new:
    lines.append("%s %s - %s" % ("ok  " if ok else "FAIL", name, det))
    if not ok:
        fail.append(name)
if ref:
    lines.append("-- the reference (0.1.93 r10?) ICD md5 %s: each defect check must FAIL" % ref)
    for name, ok, det, defect in checks("rmain", "rf32", None):
        if not defect:
            lines.append("%s %s - %s" % ("ok  " if ok else "FAIL", name, det))
            continue
        lines.append("%s %s - %s" % ("sees" if not ok else "MISS", name, det))
        if ok:
            fail.append("the reference passes the defect check %r" % name)
for a in ("main", "f32", "f16", "rmain", "rf32"):
    o = read(a + ".out")
    if o and "DONE" not in o:
        fail.append("%s did not finish" % a)
    for l in re.findall(r"^(?:ICD|RESULT) .*$", o, re.M):
        lines.append("  %-5s %s" % (a, l))
lines.append("auditfix_wine: %s" % ("EVERY CHECK PASSES" + (" AND THE REFERENCE SHOWS EVERY DEFECT" if ref else "")
                                     if not fail else "FAILED: " + "; ".join(fail)))
(out / "results.txt").write_text("\n".join(lines) + "\n")
print("\n".join(lines))
sys.exit(1 if fail else 0)
PY
