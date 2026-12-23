#!/usr/bin/env python3
"""nv10s3_check.py - the checks behind tools/nv10s3_wine.sh: ICD 0.1.107-nv10's
stage S3 (fork retro3dfx-gl, branch retro3dfx-0107-nv10: P1, A and P3/P5 drawn
with programs of their own, P2 as 0.1.105's DOT3 pass with a white primary, the
record of the texture palette) under Wine, over the recording fake glide3x as
nv10s3_wine.sh patches it.

    python3 -I voodoo-cleanroom/tools/nv10s3_check.py <outdir>

Reads <outdir>/<arm>.out (the probe's stdout), .icdlog (C:\\retrogl.log) and
.dump (the recorder's Glide state at every draw, every palette download by
content, the colour of every vertex), <outdir>/d3pal/<arm>.out and .icdlog,
runs <outdir>/nv10s3_eval (tools/nv10s3_eval.c, which nv10s3_wine.sh builds)
on what it extracts, writes <outdir>/results.txt (and eval_in.txt,
eval_out.txt), and exits 0 when every check passed.

What it decides:
 1. 0.1.105 on every ARB path. S1's probe (u1 r1, u1d r1d), the S3 probe's ARB
    cases unset and advertised-but-unused (u3 f3 against r3, u3d f3d against
    r3d), the ARB cases at the head of the --nv runs (s3v s3d against u3 u3d)
    and the d3pal probe (pu pf against pr, pud pfd against prd): the extension
    string (byte for byte unset; advertised: 0.1.105's plus the one name),
    every step's or case's hashes and counts, every recorded draw - its state,
    the palettes before it by content, its vertex colours - and C:\\retrogl.log
    beyond the nv10 lines.
 2. Each S3 kind's programming (s3v s3d): the combines (which call set each
    last, and its fields), the constants, the texture each TMU holds, the blend,
    the colour mask and the texture coordinates the vertex layout carries (ST0,
    and ST1 for a two-TMU program: fxnvhw.h fxnvh_emit_units through fxvb.c),
    against fxnvhw.h's programs (design 3.2, 4.2).
 3. End to end, every kind: the recorded Glide state and the probe's own texels
    and vertex values through the r04 section 4.1 integer model, against nvref
    on the GL program the probe ran (nv10s3_eval). P1 exact (<= 0.001 LSB); A
    within 4 LSB, on _flat < 1 (a faithful rounding), an unpaletted map other
    than _flat against GL at the flat normal (< 1: the program's own reading,
    the bump detail is not drawn - its distance from GL on the map's own
    normals is reported); P2 where the light is constant over the draw within
    4 LSB in the draw mode and 10 in the vertex mode (the first-order model's
    own distance, design 3.6 and 4.2: the ratio palette's 6 bits, doubled by the
    shift - at most 6.97 - plus the multiply and the 8-bit dot, < 10; measured
    8.84 here, 7.49 in the native test), and every P2 equal to
    its ARB twin (0.1.105's DOT3 pass with a white primary) on every texel and
    vertex, both modes; P3/P5 within 3 LSB. The recorder keeps palettes, not
    texels: the probe's TEX lines supply what it uploaded.
 4. The record of the texture palette (design 5.6; A stands in for P4): which
    tables each case sends, by content.
 5. The ICD's own counts (the nv10 totals and programs lines).
Proves nothing about a real board, speed or the picture. Our own code (MIT, as
the ICD)."""
import re
import subprocess
import sys
from pathlib import Path

out = Path(sys.argv[1])
lines, fail = [], []


def read(p):
    p = out / p
    return p.read_text(encoding="latin-1") if p.exists() else ""


lines.append("nv10s3_check: ICD md5 %s, reference (0.1.105) md5 %s" % (
    read("icd.md5").strip() or "?", read("ref.md5").strip() or "?"))

NVTOK = "GL_NV_register_combiners"
S1ARMS = ["u1", "r1", "u1d", "r1d"]
S3ARMS = ["u3", "r3", "f3", "u3d", "r3d", "f3d"]
NVARMS = ["s3v", "s3d"]
PALARMS = ["pu", "pud", "pf", "pfd", "pr", "prd"]
REFS = ["r1", "r1d", "r3", "r3d", "pr", "prd"]
ARMS = S1ARMS + S3ARMS + NVARMS
o = {a: read(a + ".out") for a in ARMS}
log = {a: read(a + ".icdlog") for a in ARMS}
dumptext = {a: read(a + ".dump") for a in ARMS}
for a in PALARMS:
    o[a] = read("d3pal/%s.out" % a)
    log[a] = read("d3pal/%s.icdlog" % a)


def field(a, tag):
    m = re.search(r"^%s (.*)$" % re.escape(tag), o[a], re.M)
    return m.group(1) if m else None


def tokens(s):
    return (s or "").split()


def nvext(a):
    """the NVEXT line's first value: is GL_NV_register_combiners advertised (S1's probe prints
    it alone, the S3 probe follows it with what else it found: SHAREDPAL CUBE DOT3 PAL)"""
    return (tokens(field(a, "NVEXT")) or ["?"])[0]


# ============================================================================
# 0. every arm ran to its end, on the DLL it should
# ============================================================================
for a in ARMS + PALARMS:
    if not o[a]:
        fail.append("%s: no output (the arm did not run)" % a)
        continue
    for ln in re.findall(r"^RESULT .*$", o[a], re.M):
        fail.append("%s: %s" % (a, ln))
    if not re.search(r"^DONE\b", o[a], re.M):
        fail.append("%s did not finish (no DONE)" % a)
    want = "[voodoo-cleanroom 0.1.105]" if a in REFS else "[voodoo-cleanroom 0.1.107-nv10]"
    if want not in (field(a, "ICD") or ""):
        fail.append("%s: the ICD line is not %s's: %s" % (a, want, field(a, "ICD")))
for a in S3ARMS + NVARMS:
    if field(a, "ERR end") != "0":
        fail.append("%s: glGetError at the end = %s" % (a, field(a, "ERR end")))
    for m in re.finditer(r"^CASE (\S+) .* err=([0-9a-f]+)$", o[a], re.M):
        if m.group(2) != "0":
            fail.append("%s: case %s raised GL error %s" % (a, m.group(1), m.group(2)))
for a in S1ARMS:
    if field(a, "ERR phaseA") != "0":
        fail.append("%s: glGetError after phase A = %s" % (a, field(a, "ERR phaseA")))

# ============================================================================
# 1. 0.1.105 on the ARB paths
# ============================================================================


def norm(t, cand):
    """C:\\retrogl.log without what may differ: the candidate's nv10 lines (0.1.105
    writes none), its RETROGL_NV10 markers on the caps line, pids and handles"""
    res = []
    for ln in t.splitlines():
        if cand and (ln.startswith("nv10:") or ln.startswith("nv10 ")):
            continue
        ln = re.sub(r"\bpid=\d+", "pid=N", ln)
        ln = re.sub(r"\b(hWnd|win|ctx)=[0-9a-fA-F]+", r"\1=X", ln)
        ln = re.sub(r" RETROGL_(?:CAP|DEFAULT):RETROGL_NV10=\S+", "", ln)
        # the d3pal probe's window: fxMesaCreateContext's screen= prints the context's heap
        # address there (0.1.105's own format; the same number as ctx=), which moves with the
        # heap - 8 bytes under S2's DLL as under this one (tools/nv10s3_check.py's README note)
        ln = re.sub(r"\bscreen=\d+x\d+ ", "screen=X ", ln)
        res.append(ln)
    return res


def same_log(c, r):
    x, y = norm(log[c], True), norm(log[r], r not in REFS)
    if x != y or not x:
        d = [i for i, (p, q) in enumerate(zip(x, y)) if p != q]
        fail.append("%s vs %s: C:\\retrogl.log differs beyond the nv10 lines and markers (%d vs "
                    "%d lines, first difference at line %s)" % (c, r, len(x), len(y),
                                                                d[0] + 1 if d else "-"))
        return False
    lines.append("same %-4s %-4s: C:\\retrogl.log, %d lines, once the nv10 lines, the RETROGL_NV10 "
                 "caps markers, pids and handles are taken out" % (c, r, len(x)))
    return True


for a in REFS:
    if re.search(r"^nv10", log[a], re.M) or "RETROGL_NV10" in log[a]:
        fail.append("%s: ICD 0.1.105 wrote an nv10 line or marker" % a)

# ---- S1's probe, unset: 0.1.105's steps and draws ----
STEP1 = re.compile(r"^STEP (\d+) (.+?) hash=([0-9a-f]{16}) verts=(\d+) calls=(\d+) "
                   r"state=([0-9a-f]{16}) draws=(\d+)$", re.M)
UNSET_SAFE = ("enable=500 disable=500 isenabled=0/500 num=5a5a5a5a/500 max=5a5a5a5a/500 "
              "clamp=55/500 c0=-7,-7,-7,-7/500 c1=-7,-7,-7,-7/500 reg=5a5a5a5a/500")
for c, r in (("u1", "r1"), ("u1d", "r1d")):
    sc = STEP1.findall(o[c])
    sr = STEP1.findall(o[r])
    ok = True
    for a in (c, r):
        if nvext(a) != "0" or NVTOK in tokens(field(a, "EXTSTR")):
            fail.append("%s: GL_NV_register_combiners advertised" % a)
            ok = False
        if field(a, "SAFE") != UNSET_SAFE:
            fail.append("%s: SAFE %s, not 0.1.105's" % (a, field(a, "SAFE")))
            ok = False
    if field(c, "EXTSTR") != field(r, "EXTSTR") or not field(c, "EXTSTR"):
        fail.append("%s vs %s: the extension string differs" % (c, r))
        ok = False
    if not sc or sc != sr:
        fail.append("%s vs %s: the STEP lines differ (%d vs %d)" % (c, r, len(sc), len(sr)))
        ok = False
    if not dumptext[c] or dumptext[c] != dumptext[r]:
        fail.append("%s vs %s: the recorder's dumps differ" % (c, r))
        ok = False
    if ok:
        lines.append("same %-4s %-4s: S1's probe unset - the extension string (%d bytes), %d steps "
                     "(vertex and state hashes, calls, draws), SAFE, and the dump (%d lines: every "
                     "draw's state, palettes by content, vertex colours) byte for byte" % (
                         c, r, len(field(c, "EXTSTR")), len(sc), dumptext[c].count("\n")))
    same_log(c, r)

# ---- the S3 probe's ARB cases: unset and advertised-but-unused = 0.1.105 ----
CASE = re.compile(r"^CASE (\S+) nv=(\d) d0=(\d+) d1=(\d+) p0=(\d+) p1=(\d+) vh=([0-9a-f]{16}) "
                  r"sh=([0-9a-f]{16}) err=([0-9a-f]+)$", re.M)


def cases(a):
    return [dict(name=m.group(1), nv=int(m.group(2)), d0=int(m.group(3)), d1=int(m.group(4)),
                 p0=int(m.group(5)), p1=int(m.group(6)), vh=m.group(7), sh=m.group(8),
                 err=m.group(9)) for m in CASE.finditer(o[a])]


ARBCASES = ["shared_palette", "p2c_arb", "p2f_arb", "p2n1_arb", "p2nv_arb", "p2inc_arb",
            "pal_after_dot3", "two_tex", "one_tex", "own_pal"]
for a in ("u3", "r3", "u3d", "r3d", "f3", "f3d"):
    names = [x["name"] for x in cases(a)]
    if names != ARBCASES:
        fail.append("%s: cases %s, not the ARB cases" % (a, names))
for c, r in (("u3", "r3"), ("u3d", "r3d"), ("f3", "r3"), ("f3d", "r3d")):
    ok = True
    ec, er = field(c, "EXTSTR"), field(r, "EXTSTR")
    if c.startswith("u"):
        if ec != er or not ec or nvext(c) != "0":
            fail.append("%s vs %s: the extension string differs (or names the extension)" % (c, r))
            ok = False
    else:
        tc = tokens(ec)
        if tc.count(NVTOK) != 1 or [t for t in tc if t != NVTOK] != tokens(er) \
                or nvext(c) != "1":
            fail.append("%s: the extension string is not 0.1.105's plus %s" % (c, NVTOK))
            ok = False
    if nvext(r) != "0":
        fail.append("%s: 0.1.105 advertises the extension" % r)
    for x in (c, r):
        if tokens(field(x, "NVEXT"))[1:] != ["SHAREDPAL", "1", "CUBE", "1", "DOT3", "1", "PAL", "1"]:
            fail.append("%s: the probe did not find shared palettes, cube maps, DOT3 and paletted "
                        "textures (%s)" % (x, field(x, "NVEXT")))
    if cases(c) != cases(r) or not cases(c):
        fail.append("%s vs %s: the CASE lines differ" % (c, r))
        ok = False
    if not dumptext[c] or dumptext[c] != dumptext[r]:
        fail.append("%s vs %s: the recorder's dumps differ" % (c, r))
        ok = False
    if ok:
        lines.append("same %-4s %-4s: the S3 probe's %d ARB cases (vertex and state hashes, draws, "
                     "palette downloads), the dump (%d lines) byte for byte; the extension string "
                     "%s" % (c, r, len(cases(c)), dumptext[c].count("\n"),
                             "byte for byte" if c.startswith("u") else
                             "0.1.105's plus %s alone" % NVTOK))
    same_log(c, r)

# ---- the d3pal probe (S2's ARB DOT3 probe): unset and advertised = 0.1.105 ----
STEPP = re.compile(r"^STEP \d+ .*$", re.M)
for c, r in (("pu", "pr"), ("pf", "pr"), ("pud", "prd"), ("pfd", "prd")):
    sc, sr = STEPP.findall(o[c]), STEPP.findall(o[r])
    dc, dr = re.findall(r"^DONE.*$", o[c], re.M), re.findall(r"^DONE.*$", o[r], re.M)
    if not sc or sc != sr or dc != dr:
        fail.append("%s vs %s: the d3pal STEP lines differ (%d vs %d)" % (c, r, len(sc), len(sr)))
    else:
        lines.append("same %-4s %-4s: the d3pal probe's %d steps (vertex hash, the palette as the "
                     "card holds it, verts, calls, downloads) and %s" % (c, r, len(sc), dc[0]))
    same_log(c, r)

# ============================================================================
# 2-5. the S3 kinds (s3v: RETROGL_DOT3 vertex, the default; s3d: draw)
# ============================================================================
G_ZERO, G_TEXTURE_ALPHA, G_ITALPHA, G_ITRGB = 0x00, 0x01, 0x08, 0x09
G_LOCAL_A, G_LOCAL_RGB, G_OTHER_A, G_OTHER_RGB = 0x0a, 0x0b, 0x0d, 0x0e
G_TEXTURE_RGB, G_TMU_CALPHA, G_TMU_CCOLOR = 0x0f, 0x10, 0x11
ZERO = (0, 0, 0, 0, 0, 1, 0, 0, 0, 0)          # fxnvhw.h fxnvh_zero: (0 + 0) x 256 >> 8


def PASS(x):                                     # fxnvh_pass: x x 256 >> 8
    return (x, 1, 0, 1, 0, 1, 0, 0, 0, 0)


def MUL(x, y, cinv=0, shift=0):                  # fxnvh_mul: x x (y + 1) >> 8
    return (x, 1, 0, 1, y, cinv, 0, 0, shift, 0)


# a classic grTexCombine's BLEND / ONE (Glide's 7, 8): (other - local) x 256 >> 8 + local =
# other exactly, whatever local is - the same as passing other, which reads no local
CLASSIC_PASS = {"c": (G_OTHER_RGB, 1, 0, 0, 0, 1, 0, 0, 0, 0),
                "a": (G_OTHER_A, 1, 0, 0, 0, 1, 0, 0, 0, 0)}
TEXID = {(4, 0, 0x12): "fall", (3, 0, 0x12): "flat", (3, 1, 0x12): "nmap", (6, 0, 0x12): "diff",
         (4, 1, 0x12): "light", (5, 2, 0x12): "spec", (5, 0, 5): "bumps", (5, 1, 5): "bumpo"}
NX, NY = 24, 20
SPARSE = []
for j in range(NY - 1):
    for i in range(NX - 1):
        if (i + 3 * j) % 7 == 0:
            v00 = j * NX + i
            SPARSE += [v00, v00 + 1, v00 + NX + 1, v00, v00 + NX + 1, v00 + NX]


def argb(r, g, b, a):
    return (a << 24) | (r << 16) | (g << 8) | b


def e6(c):                                       # a channel through the 6666 download
    v = c >> 2
    return (v << 2) | (v >> 4)


def hw_entry(pal, i):
    t, w = pal
    x = w[i]
    if t == 3:
        return argb(e6((x >> 16) & 255), e6((x >> 8) & 255), e6(x & 255), e6(x >> 24))
    return (0xff << 24) | (x & 0xffffff)


def parse_probe(a):
    d = {"TEX": {}, "PAL": {}, "CUBEC": {}, "CUBE": {}, "LV": {}, "CONST": {}, "VCOL": b""}
    for ln in o[a].splitlines():
        p = ln.split()
        if not p:
            continue
        if p[0] == "TEX":
            d["TEX"][p[1]] = (int(p[2]), int(p[3]), p[4], bytes.fromhex(p[5]))
        elif p[0] == "PAL":
            d["PAL"][p[1]] = bytes.fromhex(p[2])
        elif p[0] == "CUBEC":
            d["CUBEC"][p[1]] = tuple(int(x) for x in p[2:5])
        elif p[0] == "CUBE":
            d["CUBE"][p[1]] = (int(p[2]), bytes.fromhex(p[3]))
        elif p[0] == "LV":
            d["LV"][p[1]] = [tuple(float(x) for x in s.split(",")) for s in p[3:]]
        elif p[0] == "VCOL":
            d["VCOL"] = bytes.fromhex(p[1])
        elif p[0] == "CONST":
            d["CONST"][p[1]] = [float(x) for x in p[2:6]]
    return d


def parse_dump(a):
    recs, pend, probs = [], [], []
    npal = 0
    cur = None
    for ln in dumptext[a].splitlines():
        if ln.startswith("pal "):
            p = ln.split()
            npal += 1
            w = [int(x, 16) for x in p[4:]]
            pend.append(dict(i=npal, type=int(p[1]), first=int(p[2]), last=int(p[3]), w=w))
            if len(w) != 256:
                probs.append("pal line %d holds %d words" % (npal, len(w)))
        elif ln.startswith("draw "):
            m = re.match(r"^draw (\d+):(.*) L(\d{6}) Y(\d{4})( FULL)?$", ln)
            if not m:
                probs.append("unreadable draw line: %s" % ln[:80])
                continue
            st = {}
            for fn, key, args in re.findall(r"\[(\d+)/(-?\d+)((?: [0-9a-f]+)*)\]", m.group(2)):
                st[(int(fn), int(key))] = tuple(int(x, 16) for x in args.split())
            cur = dict(n=int(m.group(1)), pals=pend, st=st, L=m.group(3), Y=m.group(4), v=[],
                       line=ln, full=bool(m.group(5)))
            pend = []
            recs.append(cur)
        elif ln.startswith("v"):
            m = re.match(r"^v 30=([0-9a-f]+)$", ln)
            if cur is None:
                probs.append("a vertex line before any draw")
            else:
                cur["v"].append(int(m.group(1), 16) if m else None)
        elif ln.strip():
            probs.append("unknown dump line: %s" % ln[:80])
    pal = None
    for r in recs:                     # the table the card holds at each draw (the last download)
        for p in r["pals"]:
            pal = (p["type"], p["w"], p["first"], p["last"])
        r["pal"] = pal
    return recs, pend, npal, probs


def record_key(r):
    return (r["line"], tuple((p["type"], p["first"], p["last"], tuple(p["w"])) for p in r["pals"]),
            tuple(r["v"]))


# ---- the cases' units, GL programs and expectations ----
C0 = {"a_pal": "c0_d3", "a_pal_again": "c0_d3", "a_pal2": "c0_2", "a_flat": "c0_d3",
      "a_nmap": "c0_d3", "a_own": "c0_d3", "o1_a": "c0_d3", "o3_a": "c0_d3", "o4_a": "c0_d3",
      "o4_a2": "c0_d3", "o7_a": "c0_d3", "o7_a2": "c0_d3"}
UNITS = {"p1": ("fall", None), "a_flat": ("flat", "fall"), "a_nmap": ("nmap", "fall"),
         "a_own": ("bumpo", "fall"), "p3m": ("diff", "light"), "p3i": ("diff", "light"),
         "p3g": ("diff", "light"), "p5": ("spec", "light")}
for n in C0:
    UNITS.setdefault(n, ("bumps", "fall"))
P3V = {"p3m": (0, "c1_d"), "p3i": (1, "c1_d"), "p3g": (2, "c1_d"), "p5": (0, "c1_s")}
CLIENTCOL = {"p3m", "p3i", "p5"}                 # a colour per vertex (VCOL), else PRI
# P2: (cube, light array); the twin is the ARB draw of the same cube, light and bump
P2CASES = {"p2c": ("cp", "const", "p2c_arb"), "p2f": ("cf", "const", "p2f_arb"),
           "p2n1": ("norm", "const", "p2n1_arb"), "p2nv": ("norm", "var", "p2nv_arb"),
           "p2inc": ("norm", "inc", "p2inc_arb"), "o1_p2a": ("cf", "const", None),
           "o1_p2b": ("cf", "const", None), "o2_p2a": ("c1", "const", None),
           "o2_p2b": ("c1", "const", None), "o3_p2nol": ("c1", "zero", "o5_nol_arb"),
           "o4_p2": ("c0", "const", None), "o6_p2env": ("cp", "const", "p2c_arb")}
for n, (cube, lv, tw) in list(P2CASES.items()):
    if tw:
        UNITS[tw] = ("bumps", None)
    UNITS[n] = ("bumps", None)
UNITS["o5_k1_arb"] = ("bumps", None)
KIND = {"p1": "P1", "a_flat": "AV", "a_nmap": "AV"}
for n in C0:
    KIND.setdefault(n, "A")
for n in P3V:
    KIND[n] = "P3"
for n in P2CASES:
    KIND[n] = "P2"
# O7's middle draw: A under a two-sided stencil, S1's rule - untextured, source alpha 0
KIND["o7_zero"] = "Z"
UNITS["o7_zero"] = (None, None)
# P2 with the light constant over the draw, against GL: 4 LSB in the draw mode (the palette holds
# each normal's term). The vertex mode, the default, is 0.1.105's first-order model (design 4.2):
# the iterated alpha holds the flat term z, the palette each normal's term over z, halved, at
# 6 bits; TMU1's alpha combine (z x (r6 + 1)) >> 8, doubled. Its own arithmetic: r = the halved
# ratio rounded (+-0.5) then cut to 6 bits and widened (e6(r >> 2) - r in -3..+3): +-3.5 steps of
# 2z/256 (<= 6.97 LSB); the multiply's (r6 + 1)/256 against r6/255 (0..+1) and its floor (-1..0),
# doubled (+-2); the 8-bit dot of the normal and the cube texel (+-1). Under 10 LSB. That P2 is
# exactly 0.1.105's bump pass is the twin check, bit for bit, in both modes.
# the vertex mode's P2 bound: the halved ratio rounded (+-0.5) and cut to 6 bits (-3..+3), +-3.5
# steps of 2z/256 after the shift (<= 6.97), the multiply's (r+1)/256 against r/255 and its floor,
# doubled (+-2), the 8-bit dot (+-1): under 10 (tests/native/test_icd_nv10_hw.c derives the same)
VLIM = 10.0
# the texture coordinates each kind's vertices carry (ST0, ST1): one TMU's, or both
# (ST0 is always in Glide's layout - fxglidew.c FX_setupGrVertexLayout enables it once - so an
# untextured draw, S1's NV_ZERO, shows "10": what tells it from the A before it is ST1)
LAYOUT = {"P1": "10", "AV": "10", "A": "11", "P3": "11", "P2": "10", "Z": "10"}
NVCASES = ["p1", "a_pal", "a_pal_again", "a_pal2", "a_flat", "a_nmap", "a_own", "p3m", "p3i",
           "p3g", "p5", "p2c", "p2f", "p2n1", "p2nv", "p2inc"]
OWNER = ["o1_reset", "o1_p2a", "o1_a", "o1_p2b", "o2_p2a", "o2_p2b", "o3_a", "o3_p2nol", "o4_p2",
         "o4_a", "o4_a2", "o5_k1_arb", "o5_nol_arb"]
# two state changes the S3 wiring answers: O6 P2 under an environment the board cannot combine
# (fxdd.c's combine-extension rule exempt on the combiners); O7 A, then A sent to S1's rule by a
# stencil change alone, then A (fxtris.c / fxvb.c fxnvVertexUnits: the vertex units)
EXTRA = ["o6_p2env", "o7_a", "o7_zero", "o7_a2"]
BLEND = {"P1": (4, 0, 0, 4, 0, 0), "A": (4, 0, 0, 4, 0, 0), "AV": (4, 0, 0, 4, 0, 0),
         "P2": (3, 0, 0, 3, 0, 0), "P3": (3, 4, 0, 3, 4, 0), "Z": (4, 0, 0, 4, 0, 0)}
MASK = {"P1": (0, 0, 0, 1), "A": (0, 0, 0, 1), "AV": (0, 0, 0, 1), "P2": (0, 0, 0, 1),
        "P3": (0xff, 0xff, 0xff, 0), "Z": (0, 0, 0, 1)}
# S1's NV_ZERO (fxsetup.c fxSetupTextureNvZero_NoLock): the frame buffer's colour the iterated
# one, its alpha 0; the TMUs are not read
Z_FBI = {4: (G_ITRGB, 1, G_ZERO, 0, G_ZERO, 1, G_ZERO, 0, 0, 0), 5: (0,) * 10}


def gl_cube_texel(size, faces, v):
    """GL's cube map lookup (ARB_texture_cube_map's face table), NEAREST"""
    rx, ry, rz = v
    ax, ay, az = abs(rx), abs(ry), abs(rz)
    if ax >= ay and ax >= az:
        f, sc, tc, ma = (0, -rz, -ry, ax) if rx > 0 else (1, rz, -ry, ax)
    elif ay >= az:
        f, sc, tc, ma = (2, rx, rz, ay) if ry > 0 else (3, rx, -rz, ay)
    else:
        f, sc, tc, ma = (4, rx, -ry, az) if rz > 0 else (5, -rx, -ry, az)
    s, t = (sc / ma + 1) / 2, (tc / ma + 1) / 2
    i, j = min(size - 1, max(0, int(s * size))), min(size - 1, max(0, int(t * size)))
    k = f * size * size * 4 + (j * size + i) * 4
    return tuple(faces[k:k + 4])


def unit_lists(P, tex, pal_hw, glpal):
    """a unit's texels: (hardware words as the TMU reads them, GL words), paired"""
    w, h, kind, b = P["TEX"][tex]
    if kind == "index":
        idx = sorted(set(b))
        gl = [argb(*glpal[4 * i:4 * i + 4]) for i in idx]
        hw = [hw_entry(pal_hw, i) for i in idx] if pal_hw else []
        return hw, gl
    seen, words = set(), []
    n = 256 if tex == "diff" else w * h      # diff: its first 256 texels take every value
    for k in range(n):                       # in every channel (the probe builds them so)
        x = argb(*b[4 * k:4 * k + 4])
        if x not in seen:
            seen.add(x)
            words.append(x)
    return words, list(words)


def slot_args(r, slot):
    """the ten Ext fields of combine slot (0 TMU1 colour, 1 TMU1 alpha, 2 TMU0 colour, 3 TMU0
    alpha, 4 FBI colour, 5 FBI alpha) as the card has it, or a reason it cannot be modelled"""
    lpos = {0: 2, 1: 3, 2: 0, 3: 1, 4: 4, 5: 5}[slot]
    how = r["L"][lpos]
    if slot < 4:
        tmu = 1 if slot < 2 else 0
        alpha = slot % 2 == 1
        if how == "2":
            x = r["st"].get((7 if alpha else 6, tmu))
            return (tuple(x[1:]), "ext") if x and len(x) == 11 else (None, "no Ext record")
        if how == "1":
            x = r["st"].get((1, tmu))
            if not x or len(x) != 7:
                return None, "no grTexCombine record"
            fn, fac, inv = (x[3], x[4], x[6]) if alpha else (x[1], x[2], x[5])
            if (fn, fac, inv) == (7, 8, 0):
                return CLASSIC_PASS["a" if alpha else "c"], "classic BLEND/ONE (= other)"
            return None, "a classic grTexCombine %s the model has no reading of" % (x,)
        return None, "never set"
    if how == "2":
        x = r["st"].get((37 if slot == 5 else 36, 0))
        return (tuple(x), "ext") if x and len(x) == 10 else (None, "no Ext record")
    return None, "a classic frame-buffer combine" if how == "1" else "never set"


def tmu_tex(r, tmu):
    x = r["st"].get((38, tmu))
    return TEXID.get((x[2], x[3], x[4])) if x and len(x) == 5 else None


def konst(r, tmu):
    x = r["st"].get((8, tmu))
    w = x[1] if x and len(x) == 2 else 0
    return (w & 255, (w >> 8) & 255, (w >> 16) & 255, w >> 24)


def side_text(r, units, lists, its):
    """nv10s3_eval's side: the combines, constants, sources, the units' hardware lists, the
    iterated list; None and the reason when a combine cannot be modelled"""
    t = []
    for s in range(6):
        args, why = slot_args(r, s)
        if args is None:
            return None, "combine slot %d: %s" % (s, why)
        t.append("cmb %d %s" % (s, " ".join(str(v) for v in args)))
    for tmu in (0, 1):
        t.append("k %d %d %d %d %d" % ((tmu,) + konst(r, tmu)))
        tx = tmu_tex(r, tmu)
        src = units.index(tx) if tx in units else -1
        t.append("src %d %d" % (tmu, src))
    for u in (0, 1):
        if lists[u]:
            t.append("list %d %d %s" % (u, len(lists[u]), " ".join("%x" % w for w in lists[u])))
    t.append("it %d %s" % (len(its), " ".join("%x" % w for w in its)))
    return "\n".join(t), None


evin, evcase = [], {}


def add_eval(name, mode, sides, glpart, mask, check):
    evin.append("case %s %s" % (name, mode))
    for k, s in enumerate(sides):
        evin.append("side %d\n%s\nendside" % (k, s))
    if glpart:
        evin.append(glpart)
    evin.append("mask %d %d\ngo" % mask)
    evcase[name] = check


def run_kinds(a):
    """sections 2-5 for one --nv arm; returns its counts for the totals"""
    vertex = a == "s3v"
    P = parse_probe(a)
    cs = {x["name"]: x for x in cases(a)}
    recs, tail, npal, probs = parse_dump(a)
    for p in probs:
        fail.append("%s dump: %s" % (a, p))
    byn = {r["n"]: r for r in recs}
    pals = {}
    for r in recs:
        for p in r["pals"]:
            pals[p["i"]] = p
    for p in tail:
        pals[p["i"]] = p
    want = ARBCASES + NVCASES + OWNER + EXTRA
    if [x["name"] for x in cases(a)] != want:
        fail.append("%s: cases %s, not %s" % (a, [x["name"] for x in cases(a)], want))
        return
    if nvext(a) != "1" or field(a, "PROCS") != "13/13" or re.search(r"^NVSKIP", o[a], re.M):
        fail.append("%s: the extension is not advertised with its 13 entry points" % a)
        return
    # ---- the ARB cases first: the u3 / u3d run's, record for record ----
    u = "u3" if vertex else "u3d"
    ur, _, _, _ = parse_dump(u)
    na = cs["own_pal"]["d1"]
    if [cs[n] for n in ARBCASES] != cases(u) \
            or [record_key(r) for r in recs[:na]] != [record_key(r) for r in ur[:na]]:
        fail.append("%s: its ARB cases are not %s's (CASE lines, or the first %d recorded draws)" % (
            a, u, na))
    else:
        lines.append("same %-4s %-4s: the --nv run's %d ARB cases - CASE lines and the first %d "
                     "recorded draws (state, palettes by content, vertex colours) - before any "
                     "combiner call" % (a, u, len(ARBCASES), na))
    spal = P["PAL"]["spal"]
    spal_w = [argb(*spal[4 * i:4 * i + 4]) for i in range(256)]
    glpals = {"bumps": spal, "bumpo": P["PAL"]["opal"]}
    pri = tuple(int(round(c * 255)) for c in P["CONST"]["pri"])
    pri_w = argb(*pri)
    vcol = P["VCOL"]
    tabs = {}
    rec = {}
    for name in want:
        c = cs[name]
        tabs[name] = [pals[i] for i in range(c["p0"] + 1, c["p1"] + 1) if i in pals]
        if len(tabs[name]) != c["p1"] - c["p0"]:
            fail.append("%s %s: %d of its %d palette downloads are in the dump" % (
                a, name, len(tabs[name]), c["p1"] - c["p0"]))
        nd = c["d1"] - c["d0"]
        if name in ("shared_palette", "o1_reset"):
            if nd:
                fail.append("%s %s: %d draws, not 0" % (a, name, nd))
            continue
        if nd != 1 or c["d1"] not in byn:
            fail.append("%s %s: %d draws (or not in the dump), not 1" % (a, name, nd))
            continue
        r = byn[c["d1"]]
        rec[name] = r
        if len(r["v"]) != len(SPARSE) or None in r["v"]:
            fail.append("%s %s: %d vertex colours recorded (PARGB), not %d" % (
                a, name, len(r["v"]), len(SPARSE)))
            rec.pop(name)
        if r["full"]:
            fail.append("%s %s: the recorder's state table overflowed" % (a, name))
    for name in want:
        for p in tabs.get(name, []):
            if (p["first"], p["last"]) != (0, 255):
                fail.append("%s %s: a partial palette download (%d..%d)" % (
                    a, name, p["first"], p["last"]))

    # ---- 2. the programming each kind's draw holds ----
    nprog = 0
    for name in NVCASES + OWNER + EXTRA:
        if name not in rec or name not in KIND:
            continue
        r, kind = rec[name], KIND[name]
        bad = []
        got = {s: slot_args(r, s)[0] for s in range(6)}
        if kind == "Z":
            exp = dict(Z_FBI)
            texs = {}
            for s in (4, 5):
                if got[s] != exp[s]:
                    bad.append("combine slot %d %s, not %s" % (s, got[s], exp[s]))
        elif kind == "P1":
            exp = {2: ZERO, 3: PASS(G_LOCAL_A), 0: ZERO, 1: ZERO}
            texs = {0: "fall"}
        elif kind == "A":
            exp = {2: ZERO, 3: MUL(G_OTHER_A, G_LOCAL_A), 0: ZERO, 1: PASS(G_LOCAL_A)}
            texs = {0: "fall", 1: UNITS[name][0]}
        elif kind == "AV":
            exp = {2: ZERO, 3: MUL(G_LOCAL_A, G_TMU_CALPHA), 0: ZERO, 1: ZERO}
            texs = {0: "fall"}
        elif kind == "P3":
            v, cn = P3V[name]
            exp = {2: MUL(G_OTHER_RGB, G_LOCAL_RGB), 3: ZERO, 0: MUL(G_LOCAL_RGB, G_TMU_CCOLOR),
                   1: ZERO}
            exp[4] = (MUL(G_TEXTURE_RGB, G_ITRGB), MUL(G_TEXTURE_RGB, G_ITRGB, 1),
                      PASS(G_TEXTURE_RGB))[v]
            texs = {0: "light", 1: UNITS[name][0]}
            kc = tuple(int(x * 255 + 0.5) if x > 0 else 0 for x in P["CONST"][cn])
            if konst(r, 1) != kc:
                bad.append("TMU1's constant %s, not C1 %s" % (konst(r, 1), kc))
        else:   # P2: the bump map's TMU modulates by the iterated colour (vertex) or passes
            exp = ({0: MUL(G_ITRGB, G_LOCAL_RGB), 1: MUL(G_ITALPHA, G_LOCAL_A, 0, 1)} if vertex
                   else {0: PASS(G_LOCAL_RGB), 1: PASS(G_LOCAL_A)})
            exp[2], exp[3] = CLASSIC_PASS["c"], CLASSIC_PASS["a"]
            texs = {1: "bumps"}
        if kind != "Z":
            exp.setdefault(4, PASS(G_TEXTURE_RGB))
            exp[5] = PASS(G_TEXTURE_ALPHA)
            for s in range(6):
                if got[s] != exp[s]:
                    bad.append("combine slot %d %s, not %s" % (s, got[s], exp[s]))
        for tmu, tx in texs.items():
            if tmu_tex(r, tmu) != tx:
                bad.append("TMU%d holds %s, not %s" % (tmu, tmu_tex(r, tmu), tx))
        if r["st"].get((34, 0)) != BLEND[kind]:
            bad.append("blend %s, not %s" % (r["st"].get((34, 0)), BLEND[kind]))
        if r["st"].get((33, 0)) != MASK[kind]:
            bad.append("colour mask %s, not %s" % (r["st"].get((33, 0)), MASK[kind]))
        if r["Y"][:2] != LAYOUT[kind]:
            bad.append("the vertices carry ST0/ST1 %s, not %s" % (r["Y"][:2], LAYOUT[kind]))
        if bad:
            fail.append("%s %s (%s): %s" % (a, name, kind, "; ".join(bad)))
        else:
            nprog += 1
    lines.append("%-4s programming: %d of %d draws under combiners hold their kind's program "
                 "(combines and which call set them, the TMUs' textures, TMU1's constant C1, the "
                 "blend, the colour mask, the vertex layout's ST0/ST1)" % (a, nprog, len(
                     [n for n in NVCASES + OWNER + EXTRA if n in KIND])))

    # ---- 3. end to end ----
    def its_of(name, r):
        pairs, seen = [], set()
        for k, vx in enumerate(SPARSE):
            g = argb(*vcol[4 * vx:4 * vx + 4]) if name in CLIENTCOL else pri_w
            pr = (r["v"][k], g)
            if pr not in seen:
                seen.add(pr)
                pairs.append(pr)
        return pairs

    for name in NVCASES + OWNER + EXTRA:
        if name not in rec or name not in KIND or KIND[name] == "Z":
            continue
        r, kind = rec[name], KIND[name]
        u0, u1 = UNITS[name]
        units = [u0, u1]
        if name in CLIENTCOL:
            want_v = [argb(*vcol[4 * vx:4 * vx + 4]) for vx in SPARSE]
            if r["v"] != want_v:
                fail.append("%s %s: the vertex colours are not the probe's per-vertex colours in "
                            "draw order" % (a, name))
        pairs = its_of(name, r)
        its = [p[0] for p in pairs]
        glpri = [p[1] for p in pairs]
        hw0, gl0 = unit_lists(P, u0, r["pal"][:2] if r["pal"] else None, glpals.get(u0))
        hw1, gl1 = unit_lists(P, u1, None, None) if u1 else ([], [])
        if kind == "P2":
            cube, lvn, twin = P2CASES[name]
            # P2 reads no primary colour: in the vertex mode the iterated colour is the term
            # alone (R, G, B white; alpha the term, white with no light); in the draw mode the
            # program reads none (section 2 above) and the vertices carry the probe's PRI
            if vertex and any((x & 0xffffff) != 0xffffff for x in r["v"]):
                fail.append("%s %s: an iterated RGB other than white in the vertex mode (%s)" % (
                    a, name, sorted({"%08x" % x for x in r["v"]})[:4]))
            if vertex and lvn == "zero" and any(x != 0xffffffff for x in r["v"]):
                fail.append("%s %s: no light, and the vertices are not white (%s): P2 reads the "
                            "primary colour" % (a, name, sorted({"%08x" % x for x in r["v"]})[:4]))
            if not vertex and any(x != pri_w for x in r["v"]):
                fail.append("%s %s: the draw mode's vertices are not the probe's primary colour" % (
                    a, name))
            if lvn == "const" and twin is not None or lvn == "const" and name.startswith("o"):
                lv = P["LV"]["const"][0]
                if cube == "norm":
                    t1 = gl_cube_texel(P["CUBE"]["norm"][0], P["CUBE"]["norm"][1], lv)
                else:
                    t1 = tuple(P["CUBEC"][cube]) + (255,)
                lim = VLIM if vertex else 4.0
                text, why = side_text(r, units, [hw0, []], its)
                if text is None:
                    fail.append("%s %s: %s" % (a, name, why))
                else:
                    add_eval("%s.%s" % (a, name), "gl", [text],
                             "glprog P2\ngllist 0 %d %s\ngllist 1 1 %x\nglpri %d %s" % (
                                 len(gl0), " ".join("%x" % w for w in gl0), argb(*t1),
                                 len(glpri), " ".join("%x" % w for w in glpri)),
                             (0, 1), ("max", lim, "P2, the light constant over the draw (%s mode)"
                                      % ("vertex" if vertex else "draw")))
            if twin:
                tr = rec.get(twin)
                if tr is None:
                    fail.append("%s %s: its ARB twin %s has no draw" % (a, name, twin))
                    continue
                pairs2, seen = [], set()
                for k in range(len(SPARSE)):
                    pr = (r["v"][k], tr["v"][k])
                    if pr not in seen:
                        seen.add(pr)
                        pairs2.append(pr)
                hwt, _ = unit_lists(P, "bumps", tr["pal"][:2] if tr["pal"] else None, spal)
                s0, w0 = side_text(r, units, [hw0, []], [p[0] for p in pairs2])
                s1, w1 = side_text(tr, units, [hwt, []], [p[1] for p in pairs2])
                if s0 is None or s1 is None:
                    fail.append("%s %s / %s: %s" % (a, name, twin, w0 or w1))
                else:
                    add_eval("%s.%s=%s" % (a, name, twin), "twin", [s0, s1], "", (0, 1),
                             ("twin", 0, "P2 against its ARB twin (0.1.105's DOT3 pass, white)"))
            continue
        text, why = side_text(r, units, [hw0, hw1], its)
        if text is None:
            fail.append("%s %s: %s" % (a, name, why))
            continue
        gll = "gllist 1 %d %s" % (len(gl1), " ".join("%x" % w for w in gl1)) if gl1 else ""
        pr = "glpri %d %s" % (len(glpri), " ".join("%x" % w for w in glpri))
        if kind == "P1":
            add_eval("%s.%s" % (a, name), "gl", [text], "glprog P1\ngllist 0 %d %s\n%s" % (
                len(gl0), " ".join("%x" % w for w in gl0), pr), (0, 1),
                ("max", 0.001, "P1, exact"))
        elif kind in ("A", "AV"):
            c0 = P["CONST"][C0[name]]
            g = "glprog A %r %r %r %r" % tuple(c0)
            if kind == "AV":
                # GL at the flat normal: every texel of the map paired with _flat's (the program
                # sources none of them - TMU0 holds the falloff)
                flat = "%x" % argb(128, 128, 255, 255)
                add_eval("%s.%s" % (a, name), "gl", [text], "%s\ngllist 0 %d %s\n%s\n%s" % (
                    g, len(hw0), " ".join([flat] * len(hw0)), gll, pr), (0, 1),
                    ("max", 0.999, "A unpaletted: _flat exact (faithful)" if u0 == "flat" else
                     "A unpaletted %s: against GL at the flat normal (the program's reading)"
                     % u0))
                if u0 != "flat":               # its distance from GL on the map's own normals
                    t2, _ = side_text(r, units, [gl0, hw1], its)
                    add_eval("%s.%s.own" % (a, name), "gl", [t2], "%s\ngllist 0 %d %s\n%s\n%s" % (
                        g, len(gl0), " ".join("%x" % w for w in gl0), gll, pr), (0, 1),
                        ("report", None, "A unpaletted %s against GL on its own normals: the "
                                         "bump detail not drawn (reported, not claimed)" % u0))
            else:
                add_eval("%s.%s" % (a, name), "gl", [text], "%s\ngllist 0 %d %s\n%s\n%s" % (
                    g, len(gl0), " ".join("%x" % w for w in gl0), gll, pr), (0, 1),
                    ("max", 4.0, "A, the bump map paletted (A's table)"))
        else:
            v, cn = P3V[name]
            c1 = P["CONST"][cn]
            add_eval("%s.%s" % (a, name), "gl", [text], "glprog P3 %d %r %r %r %r\ngllist 0 %d %s\n"
                     "%s\n%s" % ((v,) + tuple(c1) + (len(gl0), " ".join("%x" % w for w in gl0),
                                                     gll, pr)), (1, 0),
                     ("max", 3.0, "P3/P5 (%s)" % ("modulate", "inverse", "ignore")[v]))

    # ---- 4. the record of the texture palette ----
    def words(n, k=-1):
        t = tabs.get(n, [])
        return tuple(t[k]["w"]) if t else None

    def count(n):
        return len(tabs.get(n, []))

    a_tab = words("a_pal")
    exp_counts = {"p1": 0, "a_pal": 1, "a_pal_again": 0, "a_pal2": 1, "a_flat": 0, "a_nmap": 0,
                  "a_own": 2, "p3m": 0, "p3i": 0, "p3g": 0, "p5": 0, "p2c": 1, "p2f": 1,
                  "p2n1": 1, "p2nv": 1, "p2inc": 1, "o1_reset": 0, "o1_p2a": 1, "o1_a": 1,
                  "o1_p2b": 1, "o2_p2a": 1, "o2_p2b": 0, "o3_a": 1, "o3_p2nol": 1, "o4_p2": 1,
                  "o4_a": 1, "o4_a2": 0, "o5_k1_arb": 1, "o5_nol_arb": 0, "o6_p2env": 1,
                  "o7_a": 1, "o7_zero": 0, "o7_a2": 0}
    ob = []
    for n, k in exp_counts.items():
        if count(n) != k:
            ob.append("%s sent %d table(s), not %d" % (n, count(n), k))
    for n in NVCASES + OWNER[:-2] + EXTRA:
        for t in tabs.get(n, []):
            if t["w"] == spal_w:
                ob.append("%s sent the global palette back (an NV kind gets no restore)" % n)
            if t["type"] != 3:
                ob.append("%s sent a type-%d table" % (n, t["type"]))
    if not ob:
        same = [("a_pal_again keeps A's table", rec["a_pal_again"]["pal"][1] == list(a_tab)),
                ("a_pal2's table differs from a_pal's", words("a_pal2") != a_tab),
                ("a_own: its own palette, then A's from it", tabs["a_own"][0]["w"] == [
                    argb(*P["PAL"]["opal"][4 * i:4 * i + 4]) for i in range(256)]
                 and words("a_own") != a_tab),
                ("o1: P2, A, P2 - three tables, the last P2's",
                 words("o1_a") == a_tab and words("o1_p2b") == words("o1_p2a") != a_tab),
                ("o2: P2, P2 with one key - one table", words("o2_p2a") != words("o1_p2b")),
                ("o3: a P2 with no light after A sends the last DOT3 key (K1)",
                 words("o3_a") == a_tab and words("o3_p2nol") == words("o2_p2a")),
                ("o4: A after a DOT3 table - A's table alone, then nothing",
                 words("o4_a") == a_tab and words("o4_p2") != words("o2_p2a")),
                ("o5: the ARB K1 draw after A sends K1's table (the same bytes as P2's)",
                 words("o5_k1_arb") == words("o2_p2a")
                 and rec["o5_nol_arb"]["pal"][1] == list(words("o2_p2a"))),
                ("o6: P2 under an environment the board cannot combine sends p2c's table",
                 words("o6_p2env") == words("p2c")),
                ("o7: A, A under S1's rule, A - A's table, then kept",
                 words("o7_a") == a_tab and rec["o7_zero"]["pal"][1] == list(a_tab)
                 and rec["o7_a2"]["pal"][1] == list(a_tab))]
        for n in ("p2c", "p2f", "p2n1", "p2nv", "p2inc"):
            same.append(("%s's table = its ARB twin's" % n, rec[n]["pal"][1] == rec[n + "_arb"]["pal"][1]))
        for what, ok in same:
            if not ok:
                ob.append(what + ": NOT SO")
    if ob:
        for x in ob:
            fail.append("%s palette record: %s" % (a, x))
    else:
        lines.append("%-4s palette record (design 5.6, A for P4), by content: P2(flat key), A, "
                     "P2(flat key) send 3 tables, the last P2's; P2, P2 with one key send 1; a P2 "
                     "with no light after A sends the last DOT3 key (K1); A after a DOT3 table "
                     "sends A's alone, then nothing; no NV kind sends the global palette back; "
                     "A's table kept for the same light, rebuilt for another, built from a bump "
                     "map's own palette after it; each P2's table = its ARB twin's; P2 under an "
                     "environment the board cannot combine sends p2c's; A's table kept across "
                     "a draw under S1's rule" % a)

    # ---- 5. the ICD's own counts ----
    tot = re.search(r"^nv10 totals: .*$", log[a], re.M)
    prog = re.search(r"^nv10 programs: drawn p1 (\d+), a (\d+), a unpaletted (\d+), p3/p5 (\d+), "
                     r"p2 (\d+), p2 per vertex (\d+); texture setups p1 (\d+), a (\d+), a "
                     r"unpaletted (\d+), p3/p5 (\d+), p2 (\d+); A's table sent (\d+), kept (\d+); "
                     r"DOT3 setups that found an NV table (\d+) .*?, DOT3 render starts with no "
                     r"light: after an NV table (\d+) .*?, P2 ones in the vertex mode (\d+) .*?; "
                     r"P2 draws whose primary colour is not white (\d+)", log[a], re.M)
    if not tot or not prog:
        fail.append("%s: no nv10 totals or programs line in C:\\retrogl.log" % a)
    else:
        t = tot.group(0)
        g = [int(x) for x in prog.groups()]
        want_p = [1, 10, 2, 4, 12, 0, 1, 10, 2, 4, 12, 7, 3, 4, 1, 1 if vertex else 0, 12]
        tw = ["30 draw(s) under combiners: falloff 1, bump_l 12, spec 0, amb 13, color 4 "
              "(modulate 2, inverse 1, ignore 1), unknown 0;", "drawn with source alpha 0 1, "
              "dropped 0,", "to software 0 (must be 0), other 0 (must be 0), unclassified 0;",
              "soft 1 (draws with a software-fallback bit under combiners, converted, never "
              "taken; 0 of those dropped; 1 conversion(s))"]
        miss = [x for x in tw if x not in t]
        if g != want_p or miss:
            fail.append("%s: the ICD's counts %s (want %s), totals line lacks %s" % (
                a, g, want_p, miss))
        else:
            lines.append("%-4s the ICD's own counts: 30 draws under combiners classified, none to "
                         "software or unknown, one converted by S1's rule (O7's stencil); drawn "
                         "p1 1, a 10, a unpaletted 2, p3/p5 4, p2 12; A's table sent 7, kept 3; "
                         "DOT3 setups that found an NV table 4, no-light render starts after one "
                         "1, P2 no-light starts drawn white %d" % (a, 1 if vertex else 0))


for a in NVARMS:
    if o[a]:
        run_kinds(a)

# ---- run the evaluator ----
ev = out / "nv10s3_eval"
(out / "eval_in.txt").write_text("\n".join(evin) + "\n")
res = {}
if not ev.exists():
    fail.append("no nv10s3_eval in %s (nv10s3_wine.sh builds it)" % out)
elif evin:
    p = subprocess.run([str(ev)], input="\n".join(evin) + "\n", capture_output=True, text=True,
                       timeout=3600)
    (out / "eval_out.txt").write_text(p.stdout + p.stderr)
    if p.returncode:
        fail.append("nv10s3_eval exited %d: %s" % (p.returncode, p.stderr[:200]))
    for ln in p.stdout.splitlines():
        m = re.match(r"^RESULT (\S+) mode=(\S+) n=(\d+) bad=(\d) ref=(\d) max=(\S+) mean=(\S+) "
                     r"neq=(\d+) worst=(\S+)$", ln)
        if m:
            res[m.group(1)] = dict(n=int(m.group(3)), bad=int(m.group(4)), ref=int(m.group(5)),
                                   max=float(m.group(6)), mean=float(m.group(7)),
                                   neq=int(m.group(8)), worst=m.group(9))
        elif ln.startswith("MISSING"):
            fail.append("nv10s3_eval: " + ln)
for name, (how, lim, what) in evcase.items():
    r = res.get(name)
    if r is None:
        fail.append("%s: no result from nv10s3_eval" % name)
        continue
    desc = "%-24s %-62s n=%-7d max %.4f mean %.4f" % (name, what, r["n"], r["max"], r["mean"])
    if r["bad"] or r["ref"] or r["n"] == 0:
        fail.append("%s: the model read a source the unit lacks (bad=%d) or the reference refused "
                    "(ref=%d), n=%d" % (desc, r["bad"], r["ref"], r["n"]))
    elif how == "twin":
        if r["neq"]:
            fail.append("%s: %d channel(s) differ from the ARB twin (worst %s)" % (
                desc, r["neq"], r["worst"]))
        else:
            lines.append("%s: equal on every texel x vertex (neq 0)" % desc)
    elif how == "report":
        lines.append("%s (reported)" % desc)
    elif r["max"] > lim:
        fail.append("%s: over %.3f LSB (worst i0,i1,ii,ch,hw,GL = %s)" % (desc, lim, r["worst"]))
    else:
        lines.append("%s <= %.3f" % (desc, lim))

lines.append("RESULT: " + ("PASS" if not fail else "FAIL"))
lines += ["  FAIL " + f for f in fail]
(out / "results.txt").write_text("\n".join(lines) + "\n")
print("\n".join(lines))
sys.exit(1 if fail else 0)
