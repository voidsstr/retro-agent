#!/usr/bin/env python3
"""nv10s4_check.py - the checks behind tools/nv10s4_wine.sh for <outdir>/s4: ICD
0.1.107-nv10's stage S4 (fork retro3dfx-gl, branch retro3dfx-0107-nv10: P4,
DOOM 3's specular pass, drawn in the flat mode with the true lobe -
fxnvspec.h, fxnvsetup.h fxnv_p4_setup and fxnvSpecRenderStart) under Wine,
over the recording fake glide3x as nv10s4_wine.sh patches it (S3's patches,
plus every vertex's XY, Q, ST0, Q0, ST1, Q1, every texture level downloaded
and every texture source).

    python3 -I voodoo-cleanroom/tools/nv10s4_check.py <outdir>/s4

Reads <dir>/<arm>.out (tools/nv10s4_probe.c's stdout), .icdlog
(C:\\retrogl.log) and .dump, runs <dir>/nv10s4_eval (tools/nv10s4_eval.c:
nvref on DOOM 3's P4 program) on the directions it extracts, writes
<dir>/results.txt (and eval_in.txt, eval_out.txt), exits 0 when every check
passed. Pure Python (no numpy: it runs under python3 -I).

What it decides (design voodoo-cleanroom/docs/research/doom3-v5/
impl-nv10-design.md, 3.3-3.5 and section 7's S4 row):
 1. 0.1.105 on every ARB path. The S4 probe's ARB cases (S3's and S4's: P4's
    GL state as ARB draws) unset (u4 u4d against r4 r4d: the extension string
    byte for byte, every CASE line, the whole dump - every draw's state, the
    palettes and texture levels by content, every vertex's coordinates and
    colour - and C:\\retrogl.log once the candidate's one "nv10: mode off"
    line is out), advertised but unused (f4 f4d against r4 r4d) and at the
    head of the --nv runs (s4v s4d against u4 u4d, before any combiner call).
 2. P4 in the flat mode (s4v s4d): the lobe on TMU0 - its source (64 x 64,
    ALPHA_8), its texels (an independent table of design 3.5's formula here,
    and the oracle's digests: tools/nvspec_model.py lobe_table(31.4, 64) sums
    to 281644, FNV-1a 0x50324d99, 2536 texels above 0), bilinear, clamped; the
    combines (TMU0 passes its texture's alpha, the frame buffer the texture
    alpha); the game's blend DST_ALPHA, SRC_ALPHA and its alpha-only colour
    mask; ST0 and Q0 in the vertex layout and nothing of TMU1; every vertex's
    s/w, t/w, q/w the lobe's coordinates of the probe's own H (fxnvspec.h's
    formula re-derived here: s = (Hx/(2R) + Hz/2) x 256, t alike, q = Hz),
    including H as 3 components, Hz <= 0 and Hz changing sign inside a
    triangle; the zero corner (s = t = 0, q = 1) where unit 1 has 2
    components or is not the normalisation cube; P4 equal whatever unit 0
    holds (the flat mode reads none), after a non-square texture set TMU0's
    scale, and after a draw by S1's rule over a texture never validated left
    it at 0 (fxnvSpecRenderStart's no-scale branch - 1% of DOOM 3's render
    starts took it: the ICD must count exactly that one render start).
    The S4 review (2026-12-23) adds: P4 straight after that P4 finds TMU0's
    scale at 0 again (p4noscale2: a P4 draw changes no state that outlives
    it - R1); P4 after a draw in software (p4sw, after GL_FEEDBACK - R4); a
    P4 that writes R, G and B, dropped by S1's rule in every mode (p4rgb -
    R6); P4 after 136 two-texture draws evicted the lobe from TMU0 (p4evict:
    the lobe downloaded a second time, at TMU0's source, its texels the
    table's - R6); P4 straight after a P2 drawn per vertex over an
    unpaletted normal map (p2flat_v, p4afterv: DOOM 3's measured way to
    TMU0's scale 0 - counted in the vertex mode, where that P2 is drawn, and
    not in the draw mode, where it is dropped - R2).
 3. End to end (s4v s4d): over 28 points of every recorded P4 triangle, the
    TMU's read - s/w, t/w, q/w interpolated in screen space, the W clamp
    (q/w <= 0 reads the corner), a bilinear read of the downloaded table at
    GL's texel centres - through the recorded combines (the r04 4.1 integer
    model) and the recorded blend over destination alphas 0..255, against
    nvref on DOOM 3's P4 program for a flat normal map at the
    perspective-correct H (tools/nv10s4_eval.c): source alpha within the
    lobe's dense bilinear bound (3.02 LSB) + 2, the destination within
    2d/255 x (3.02 + 2) + 2 (the design's wording); and, since P4's program
    passes the texel alpha through every combine unit with no multiply (the
    S4 review's R8), the model's own error alone: every sample within 3.02 +
    0.5 (the table's bilinear error plus the filter output's rounding) and
    every lit one (F > 0.1) within the lit bound 0.68 + 0.5. The other
    texel-centre convention is reported
    (the TMU's is unproven). The old behaviour (S3: P4 by S1's rule, source
    alpha 0), as the ratio mode still draws it, is run through the same model
    and must be far outside (>= 250 LSB).
 4. The record of the texture palette with P4 drawn by its own program (the
    S3 review's F3): O1 = P2 flat key, P4, P2 flat key sends 1, 0, 0 tables
    (S3's A in P4's place sent 3); O3 = P2 K1, P4, P2 with no light sends 1,
    0, 0 (the card still holds K1); the P4 draws read none.
 5. The ICD's own counts: the totals, programs and "nv10 p4" lines.
 6. RETROGL_NV10=1 is the flat mode (s4on = s4v byte for byte); ratio, fold
    and nospec (s4rat s4fold s4nos) draw P4 by S1's rule - untextured, source
    alpha 0 - and everything before S4's cases as the flat mode does.
 7. RETROGL_TNL_REUSE (s4vr s4dr against s4v s4d; the S3 review's F2 with
    P4's coordinates): every recorded draw - every vertex's coordinates
    included - and the log's nv10 lines the same; P4's moved modelview a new
    key.
Proves nothing about a real board, speed or the picture: the texel-centre
convention, the W clamp, the bilinear weights' precision and the TMU's
rounding are the model's, unmeasured on silicon. Our own code (MIT, as the
ICD)."""
import math
import os
import re
import struct
import subprocess
import sys
from pathlib import Path

out = Path(sys.argv[1]).resolve()
lines, fail = [], []


def read(p):
    p = out / p
    return p.read_text(encoding="latin-1") if p.exists() else ""


lines.append("nv10s4_check: ICD md5 %s, reference (0.1.105) md5 %s" % (
    read("icd.md5").strip() or "?", read("ref.md5").strip() or "?"))

NVTOK = "GL_NV_register_combiners"
UNSET = {"u4": "r4", "u4d": "r4d"}
FLAT0 = {"f4": "r4", "f4d": "r4d"}
REFS = ["r4", "r4d"]
NVARMS = ["s4v", "s4d"]
REUSE = {"s4vr": "s4v", "s4dr": "s4d"}
SAME = {"s4on": "s4v"}
ZEROMODES = {"s4rat": "ratio", "s4fold": "fold", "s4nos": "nospec"}
ARMS = list(UNSET) + REFS + list(FLAT0) + NVARMS + list(REUSE) + list(SAME) + list(ZEROMODES)
# the stage this checker judges the candidate as (NV10_STAGE, default s4). At S5 (tools/
# nv10s5_wine.sh, which also sets NV10_ICD_TAG) RETROGL_NV10=ratio draws P4 by the ratio
# (fxnvratio.h), not by S1's rule: s4rat still has to run to its end on the candidate (section
# 0) and tools/nv10s5_check.py reads its ratio line, but section 6 no longer judges it
STAGE = os.environ.get("NV10_STAGE", "s4")
ICDTAG = os.environ.get("NV10_ICD_TAG", "0.1.107-nv10")
if STAGE == "s5":
    del ZEROMODES["s4rat"]
    lines.append("stage s5 (NV10_STAGE): s4rat (RETROGL_NV10=ratio) runs and is checked for its "
                 "end and build tag only - P4 is the ratio's there, judged by "
                 "tools/nv10s5_check.py, not by S1's rule as at S4")
elif STAGE != "s4":
    fail.append("NV10_STAGE=%s: this checker knows s4 and s5" % STAGE)
o = {a: read(a + ".out") for a in ARMS}
log = {a: read(a + ".icdlog") for a in ARMS}
dumptext = {a: read(a + ".dump") for a in ARMS}


def field(a, tag):
    m = re.search(r"^%s (.*)$" % re.escape(tag), o[a], re.M)
    return m.group(1) if m else None


def tokens(s):
    return (s or "").split()


def nvext(a):
    return (tokens(field(a, "NVEXT")) or ["?"])[0]


CASE = re.compile(r"^CASE (\S+) nv=(\d) d0=(\d+) d1=(\d+) p0=(\d+) p1=(\d+) vh=([0-9a-f]{16}) "
                  r"sh=([0-9a-f]{16}) err=([0-9a-f]+)$", re.M)


def cases(a):
    return [dict(name=m.group(1), nv=int(m.group(2)), d0=int(m.group(3)), d1=int(m.group(4)),
                 p0=int(m.group(5)), p1=int(m.group(6)), vh=m.group(7), sh=m.group(8),
                 err=m.group(9)) for m in CASE.finditer(o[a])]


# the cases, in the probe's order (tools/nv10s3_probe.c's, then tools/nv10s4_probe.c's)
S3ARB = ["shared_palette", "p2c_arb", "p2f_arb", "p2n1_arb", "p2nv_arb", "p2inc_arb", "p2g_arb",
         "p2b_arb", "pal_after_dot3", "two_tex", "one_tex", "own_pal"]
S4ARB = ["s4a_p4shape", "s4a_u1proj", "s4a_2dq"]
ARBALL = S3ARB + S4ARB
S3NV = ["p1", "a_pal", "a_pal_again", "a_pal2", "a_flat", "a_nmap", "a_own", "p3m", "p3i", "p3g",
        "p5", "p2c", "p2f", "p2n1", "p2nv", "p2inc", "p2g", "p2b",
        "o1_reset", "o1_p2a", "o1_a", "o1_p2b", "o2_p2a", "o2_p2b", "o3_a", "o3_p2nol", "o4_p2",
        "o4_a", "o4_a2", "o5_k1_arb", "o5_nol_arb", "o6_p2env", "o7_a", "o7_zero", "o7_a2",
        "o8_p2", "o8_p3pal", "o8_a", "o8_p3pal2", "o9_p1m", "o9_am", "o9_p2"]
S4NV = ["p4n", "p4span", "p4flat", "p4h3", "p4h2", "p4cc", "p4neg", "p4cross", "p4far",
        "s4_pre_nmap", "p4stale", "s4_pre_zero", "p4noscale", "p4noscale2", "o1p4_reset",
        "o1p4_p2a", "o1p4_p4", "o1p4_p2b", "o3p4_p2", "o3p4_p4", "o3p4_p2nol", "p4m",
        "s4_pre_sw", "p4sw", "p4rgb", "p4ev_fill", "p4evict", "p2flat_v", "p4afterv"]
NVLIST = ARBALL + S3NV + S4NV
# P4's cases: the H array each draws over; the lobe read, or the zero corner and why
P4H = {"p4n": "hvec", "p4span": "hspan", "p4flat": "hspan", "p4h3": "hspan", "p4h2": "hspan",
       "p4cc": "hspan", "p4neg": "hneg", "p4cross": "hcross", "p4far": "hfar",
       "p4stale": "hspan", "p4noscale": "hspan", "o1p4_p4": "hspan", "o3p4_p4": "hspan",
       "p4m": "hspan",
       # the S4 review's (R1, R4, R6, R2)
       "p4noscale2": "hspan", "p4sw": "hspan", "p4evict": "hspan", "p4afterv": "hspan"}
P4ZERO = {"p4h2": "fewer than 3 coordinates", "p4cc": "unit 1 not the normalisation cube"}
P4LOBE = [n for n in P4H if n not in P4ZERO]
# draws that must record P4 span's draw exactly: unit 0 another texture, H as 3 components, after
# a non-square texture set TMU0's scale (fxnvSpecRenderStart pre-divides by it), after a draw
# left it at 0 (the no-scale branch sets it to the lobe's)
P4SAME = ["p4flat", "p4h3", "p4stale", "p4noscale", "o1p4_p4", "o3p4_p4", "p4noscale2"]
# [S4 review R4] P4 after a draw in software: p4span's draw in all P4 reads - TMU0's state, the
# combines, blend and mask, every vertex - with TMU1's state (P4's vertices carry nothing for it,
# its combines read nothing of it) and the palette tables the draw before's
P4SAME0 = ["p4sw"]
P2S4 = ["o1p4_p2a", "o1p4_p2b", "o3p4_p2", "o3p4_p2nol"]
P4PAL = ["o1p4_p4", "o3p4_p4"]       # after a P2: the card holds that P2's palette
PALKEYS = {(902, 0), (903, 0)}       # the recorder's palette tables held (S3's patch, pal_note)
ARBS4NV = ["s4_pre_nmap"]
# S4's draws by S1's rule in every mode: A under a two-sided stencil (as S3's O7) over a texture
# never validated - untextured, the frame buffer's alpha 0 - which leaves TMU0's scale at 0
S1S4 = ["s4_pre_zero"]
# render starts with no TMU0 scale, in flat: p4noscale's and p4noscale2's (R1: a P4 draw puts
# TMU0's scale back when it is drawn, so the next finds 0 again - S4 left the lobe's there for
# good, and p4noscale2 found it: 1), and in the vertex mode p4afterv's (R2: the P2 before it is
# drawn per vertex and leaves 0; in the draw mode it is dropped first and leaves p4ev_fill's)
NOSCALE = {"s4v": 3, "s4d": 2}
# the S4 review's other cases: draws recorded (S4NV's P4 cases record 1, o1p4_reset none)
NEV = 136                            # tools/nv10s4_probe.c NEV: p4ev_fill's draws
NDRAWS = {"o1p4_reset": 0, "s4_pre_sw": 0, "p4rgb": 0, "p4ev_fill": NEV}
NDRAWS_V = {"p2flat_v": 1}           # drawn per vertex (untextured) in the vertex mode
NDRAWS_D = {"p2flat_v": 0}           # dropped in the draw mode (an unpaletted normal map)
# dropped by S1's colour-mask rule in every mode (R6): the matcher reads the colour mask
# (fxnvmatch.h fxnvm_match: no form writes alpha and R, G or B), so a P4 program that writes R, G
# and B is an unknown program ("form") before fxnvspec.h's !rgb is reached
DROP = ["p4rgb"]

# ============================================================================
# 0. every arm ran to its end, on the DLL it should
# ============================================================================
for a in ARMS:
    if not o[a]:
        fail.append("%s: no output (the arm did not run)" % a)
        continue
    for ln in re.findall(r"^RESULT .*$", o[a], re.M):
        fail.append("%s: %s" % (a, ln))
    if not re.search(r"^DONE\b", o[a], re.M):
        fail.append("%s did not finish (no DONE)" % a)
    want = "[voodoo-cleanroom 0.1.105]" if a in REFS else "[voodoo-cleanroom %s]" % ICDTAG
    if want not in (field(a, "ICD") or ""):
        fail.append("%s: the ICD line is not %s's: %s" % (a, want, field(a, "ICD")))
    if field(a, "ERR end") != "0":
        fail.append("%s: glGetError at the end = %s" % (a, field(a, "ERR end")))
    for c in cases(a):
        if c["err"] != "0":
            fail.append("%s: case %s raised GL error %s" % (a, c["name"], c["err"]))


# ============================================================================
# the dump: records (one per draw: the lines before it, its state, its vertices)
# ============================================================================
def f32(w):
    return struct.unpack("<f", struct.pack("<I", w))[0]


def parse_dump(a):
    recs, pend, probs = [], [], []
    cur = None
    for ln in dumptext[a].splitlines():
        if ln.startswith(("pal ", "tex ", "texp ", "src ")):
            pend.append(ln)
        elif ln.startswith("draw "):
            m = re.match(r"^draw (\d+):(.*) L(\d{6}) Y(\d{4})( FULL)?$", ln)
            if not m:
                probs.append("unreadable draw line: %s" % ln[:80])
                continue
            st = {}
            for fn, key, args in re.findall(r"\[(\d+)/(-?\d+)((?: [0-9a-f]+)*)\]", m.group(2)):
                st[(int(fn), int(key))] = tuple(int(x, 16) for x in args.split())
            cur = dict(n=int(m.group(1)), pre=pend, st=st, L=m.group(3), Y=m.group(4), w=[], v=[],
                       line=ln, full=bool(m.group(5)))
            pend = []
            recs.append(cur)
        elif ln.startswith("w"):
            if cur is None:
                probs.append("a vertex line before any draw")
                continue
            d = {}
            for p, vals in re.findall(r" ([0-9a-f]+)=([0-9a-f,]+)", ln):
                d[int(p, 16)] = tuple(f32(int(x, 16)) for x in vals.split(","))
            cur["w"].append(d)
        elif ln.startswith("v"):
            if cur is None:
                probs.append("a colour line before any draw")
                continue
            cur["v"].append(ln)
        elif ln.strip():
            probs.append("unknown dump line: %s" % ln[:80])
    return recs, pend, probs


def record_text(r):
    """a record as text, its draw number out (the same draw in two runs at another count)"""
    return "\n".join(r["pre"] + [re.sub(r"^draw \d+:", "draw:", r["line"])])


def dump_head(a, ndraws):
    """the dump's text through draw ndraws and its vertex lines"""
    t = dumptext[a].splitlines()
    res = []
    seen = 0
    for ln in t:
        if ln.startswith("draw "):
            seen += 1
            if seen > ndraws:
                break
        elif seen == ndraws and not ln.startswith(("w", "v")):
            break
        res.append(ln)
    return res


# ============================================================================
# 1. 0.1.105 on the ARB paths
# ============================================================================
MARKER = re.compile(r" RETROGL_(?:CAP|DEFAULT):RETROGL_NV10=\S+")
# what the candidate writes to C:\\retrogl.log, unset, that 0.1.105 does not: the one line saying
# the extension is off (fxapi.c), and RETROGL_NV10's six markers in the caps line (fxrlog.h)
UNSET_LINE = ("nv10: mode 0, scope nv10s4_probe.exe (in RETROGL_EMULATE's scope) - "
              "GL_NV_register_combiners not advertised, none of its entry points installed "
              "(0.1.105) (fxnv10.h)")
UNSET_MARKERS = [" RETROGL_CAP:RETROGL_NV10=" + v for v in ("0", "flat", "ratio", "fold",
                                                              "nospec")] + [
    " RETROGL_DEFAULT:RETROGL_NV10=0"]


def norm(t, cand):
    """the log with the candidate's nv10 lines and RETROGL_NV10 markers out, pids and handles
    masked -> (lines, the nv10 lines taken out, the markers taken out)"""
    res, dropped, marks = [], [], []
    for ln in t.splitlines():
        if cand and (ln.startswith("nv10:") or ln.startswith("nv10 ")):
            dropped.append(ln)
            continue
        ln = re.sub(r"\bpid=\d+", "pid=N", ln)
        ln = re.sub(r"\b(hWnd|win|ctx)=[0-9a-fA-F]+", r"\1=X", ln)
        marks += MARKER.findall(ln)
        ln = MARKER.sub("", ln)
        ln = re.sub(r"\bscreen=\d+x\d+ ", "screen=X ", ln)
        res.append(ln)
    return res, dropped, marks


def same_log(c, r, strict_unset=False):
    x, dx, mx = norm(log[c], True)
    y, dy, my = norm(log[r], r not in REFS)
    if x != y or not x or (r in REFS and (dy or my)):
        d = [i for i, (p, q) in enumerate(zip(x, y)) if p != q]
        fail.append("%s vs %s: C:\\retrogl.log differs beyond the nv10 lines and markers (%d vs "
                    "%d lines, first difference at line %s)" % (c, r, len(x), len(y),
                                                                d[0] + 1 if d else "-"))
        return False
    if strict_unset:
        if dx != [UNSET_LINE] or mx != UNSET_MARKERS:
            fail.append("%s: unset, the candidate's log differs from 0.1.105's by more than its "
                        "\"not advertised\" line and RETROGL_NV10's six caps markers: lines %s, "
                        "markers %s" % (c, dx[:3], mx))
            return False
        lines.append("same %-5s %-4s: C:\\retrogl.log, %d lines, byte for byte once pids and "
                     "handles are out - beyond the candidate's one line \"nv10: mode 0 ... "
                     "GL_NV_register_combiners not advertised, none of its entry points "
                     "installed (0.1.105)\" and RETROGL_NV10's six caps markers, nothing" % (
                         c, r, len(x)))
        return True
    lines.append("same %-5s %-4s: C:\\retrogl.log, %d lines, once the nv10 lines, the RETROGL_NV10 "
                 "caps markers, pids and handles are out" % (c, r, len(x)))
    return True


for a in REFS:
    if re.search(r"^nv10", log[a], re.M) or "RETROGL_NV10" in log[a]:
        fail.append("%s: ICD 0.1.105 wrote an nv10 line or marker" % a)
for a in list(UNSET) + REFS + list(FLAT0):
    names = [x["name"] for x in cases(a)]
    if names != ARBALL:
        fail.append("%s: cases %s, not the ARB cases" % (a, names))
for c, r in list(UNSET.items()) + list(FLAT0.items()):
    ok = True
    ec, er = field(c, "EXTSTR"), field(r, "EXTSTR")
    if c in UNSET:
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
    if cases(c) != cases(r) or not cases(c):
        fail.append("%s vs %s: the CASE lines differ" % (c, r))
        ok = False
    if not dumptext[c] or dumptext[c] != dumptext[r]:
        dc, dr = dumptext[c].splitlines(), dumptext[r].splitlines()
        k = next((i for i, (p, q) in enumerate(zip(dc, dr)) if p != q), min(len(dc), len(dr)))
        fail.append("%s vs %s: the recorder's dumps differ (%d vs %d lines, first at %d: %s)" % (
            c, r, len(dc), len(dr), k + 1, (dc[k] if k < len(dc) else "<end>")[:100]))
        ok = False
    for x in (c, r):
        if not re.search(r"^w ", dumptext[x], re.M) or not re.search(r"^tex ", dumptext[x], re.M):
            fail.append("%s: the dump holds no vertex coordinates or texture levels" % x)
            ok = False
    if ok:
        dl = dumptext[c].splitlines()
        lines.append("same %-5s %-4s: the S4 probe's %d ARB cases (S3's and S4's P4-shaped draws: "
                     "vertex and state hashes, draws, palette downloads) and the dump byte for "
                     "byte (%d lines: %d draws, %d vertices' coordinates and colours, %d texture "
                     "levels and %d palettes by content); the extension string %s" % (
                         c, r, len(cases(c)), len(dl), sum(x.startswith("draw ") for x in dl),
                         sum(x.startswith("w") for x in dl), sum(x.startswith("tex") for x in dl),
                         sum(x.startswith("pal ") for x in dl),
                         "byte for byte" if c in UNSET else "0.1.105's plus %s alone" % NVTOK))
    same_log(c, r, strict_unset=c in UNSET)

# ============================================================================
# 2-5. P4 in the flat mode (s4v: RETROGL_DOT3 vertex, the default; s4d: draw)
# ============================================================================
G_ZERO, G_TEXTURE_ALPHA, G_CONSTANT_ALPHA, G_ITALPHA, G_ITRGB = 0x00, 0x01, 0x05, 0x08, 0x09
G_LOCAL_A, G_LOCAL_RGB, G_OTHER_A, G_OTHER_RGB = 0x0a, 0x0b, 0x0d, 0x0e
G_TEXTURE_RGB, G_TMU_CALPHA, G_TMU_CCOLOR = 0x0f, 0x10, 0x11
ZERO = (0, 0, 0, 0, 0, 1, 0, 0, 0, 0)


def PASS(x):
    return (x, 1, 0, 1, 0, 1, 0, 0, 0, 0)


CLASSIC_PASS = {"c": (G_OTHER_RGB, 1, 0, 0, 0, 1, 0, 0, 0, 0),
                "a": (G_OTHER_A, 1, 0, 0, 0, 1, 0, 0, 0, 0)}
# P4 in the flat mode (fxnvspec.h fxnvs_program: P1's single-TMU form - fxnvhw.h): TMU0's colour
# zero, its alpha its texture's; the frame buffer's colour the texture colour (written nowhere:
# the colour mask) and its alpha the texture alpha
P4_EXP = {2: ZERO, 3: PASS(G_LOCAL_A), 4: PASS(G_TEXTURE_RGB), 5: PASS(G_TEXTURE_ALPHA)}
# S1's rule (fxsetup.c fxSetupTextureNvZero_NoLock): the frame buffer's colour the iterated one,
# its alpha 0
Z_FBI = {4: (G_ITRGB, 1, G_ZERO, 0, G_ZERO, 1, G_ZERO, 0, 0, 0), 5: (0,) * 10}
BLEND_P4 = (3, 1, 0, 3, 1, 0)     # grAlphaBlendFunctionExt: DST_ALPHA, SRC_ALPHA (rgb and alpha)
MASK_P4 = (0, 0, 0, 1)            # alpha only (DOOM 3's P4, design 2.5)
CLAMP = (0, 1, 1)                 # grTexClampMode(TMU0, CLAMP, CLAMP)
FILTER = (0, 1, 1)                # grTexFilterMode(TMU0, BILINEAR, BILINEAR)
MIPMAP = (0, 0, 0)                # grTexMipMapMode(TMU0, DISABLE, no LOD blend)
LOBE_SRC = (6, 6, 0, 2)           # small and large LOD 64, aspect 1:1, GR_TEXFMT_ALPHA_8
NX, NY = 24, 20
SPARSE = []
for j in range(NY - 1):
    for i in range(NX - 1):
        if (i + 3 * j) % 7 == 0:
            v00 = j * NX + i
            SPARSE += [v00, v00 + 1, v00 + NX + 1, v00, v00 + NX + 1, v00 + NX]


def slot_args(r, slot):
    """the ten Ext fields of combine slot (0 TMU1 colour, 1 TMU1 alpha, 2 TMU0 colour, 3 TMU0
    alpha, 4 FBI colour, 5 FBI alpha), as tools/nv10s3_check.py reads them"""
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


def s1_draw(rr):
    """what is wrong with a draw S1's rule should have drawn: the frame buffer's colour the
    iterated one and its alpha 0, no texture read (ST0/ST1 10, as the ratio mode's P4)"""
    bad = []
    got = {s: slot_args(rr, s)[0] for s in (4, 5)}
    if got != Z_FBI:
        bad.append("frame-buffer combines %s, not S1's rule %s" % (got, Z_FBI))
    if rr["Y"][:2] != "10":
        bad.append("ST0/ST1 %s, not 10 (untextured)" % rr["Y"][:2])
    return bad


def parse_hv(a):
    hv = {}
    for m in re.finditer(r"^HV (\S+) (\d+) (.*)$", o[a], re.M):
        vals = [tuple(float(x) for x in s.split(",")) for s in m.group(3).split()]
        if len(vals) != int(m.group(2)):
            fail.append("%s: HV %s holds %d vectors, not %s" % (a, m.group(1), len(vals),
                                                              m.group(2)))
        hv[m.group(1)] = vals
    return hv


# ---- the flat mode's lobe, written out again (design 3.3, 3.5; independent of fxnvspec.h) ----
def f_term(x):
    p = min(1.0, max(0.0, 2.0 * x - 1.0))
    q = min(1.0, 2.0 * p * p - 1.0)
    return max(0.0, q)


R0 = math.tan(math.radians(31.4 + 3.0))     # R_c = tan(min(c + 3, 80) degrees)
N0 = 64


def lobe_table():
    step = 2.0 * R0 / N0
    t = bytearray(N0 * N0)
    for j in range(N0):
        v = (j + 0.5) * step - R0
        for i in range(N0):
            u = (i + 0.5) * step - R0
            if i in (0, N0 - 1) or j in (0, N0 - 1):
                continue
            t[j * N0 + i] = max(0, min(255, int(255.0 * f_term(1.0 / math.sqrt(1 + u * u + v * v))
                                                + 0.5)))
    return bytes(t)


def fnv1a32(b):
    h = 0x811c9dc5
    for x in b:
        h = ((h ^ x) * 0x01000193) & 0xffffffff
    return h


LOBE = lobe_table()
ORACLE = (281644, 0x50324d99, 2536)    # tools/nvspec_model.py lobe_table(31.4, 64): sum, FNV, > 0
own = (sum(LOBE), fnv1a32(LOBE), sum(1 for x in LOBE if x))
if own != ORACLE:
    fail.append("the lobe written out here (sum %d, FNV %08x, %d lit) is not the oracle's (%d, "
                "%08x, %d)" % (own + ORACLE))
K0 = struct.unpack("<f", struct.pack("<f", 1.0 / (2.0 * R0)))[0]   # fxnvs_k(0), a float


def bilin(tab, n, x, y):
    x0f, y0f = math.floor(x), math.floor(y)
    fx, fy = x - x0f, y - y0f
    x0, y0 = int(x0f), int(y0f)

    def cl(i):
        return 0 if i < 0 else n - 1 if i > n - 1 else i
    xa, xb, ya, yb = cl(x0), cl(x0 + 1), cl(y0), cl(y0 + 1)
    return (tab[ya * n + xa] * (1 - fx) * (1 - fy) + tab[ya * n + xb] * fx * (1 - fy)
            + tab[yb * n + xa] * (1 - fx) * fy + tab[yb * n + xb] * fx * fy)


def lobe_coords_bad(r):
    """the first vertex of a P4 draw without finite TMU0 s/w, t/w, q/w (ST0, Q0), or None: such
    a draw is failed by section 2 and kept out of the end to end (which would have nothing to
    interpolate)"""
    for kk, v in enumerate(r["w"]):
        if 0x40 not in v or 0x50 not in v or len(v[0x40]) < 2 or not all(
                math.isfinite(x) for x in (v[0x40][0], v[0x40][1], v[0x50][0])):
            return kk
    return None


def tmu_read(tab, n, sw, tw, qw, half):
    """the TMU at one pixel: s/w, t/w, q/w interpolated; W clamp (q/w <= 0: S = T = 0, the
    corner); Glide's S, T run 0..256 across a square texture; half: GL's texel centres"""
    if qw <= 0.0:
        s = t = 0.0
    else:
        s, t = sw / qw, tw / qw
    return bilin(tab, n, s / 256.0 * n - half, t / 256.0 * n - half)


def r04_mode(mode, x):
    return 0 if mode == 0 else x if mode == 1 else 255 - x if mode == 2 else -x if mode == 3 \
        else x - 128


class ModelBad(Exception):
    pass


def r04_unit(m, src):
    """the r04 section 4.1 unit (tests/native/test_icd_nv10_hw.c's); src: code -> value or a
    callable; a code missing from src is a source this model cannot supply"""
    def get(code, used):
        if code not in src:
            if used:
                raise ModelBad("reads source %#x" % code)
            return 0
        v = src[code]
        return v() if callable(v) else v
    a, am, b, bm, c, ci, d, di, shift, inv = m
    av = r04_mode(am, get(a, am != 0))
    bv = r04_mode(bm, get(b, bm != 0))
    cv, dv = get(c, True), get(d, True)
    if ci:
        cv = 255 - cv
    if di:
        dv = 255 - dv
    p = (av + bv) * (cv + 1)
    p = p >> 8 if p >= 0 else -((-p + 255) >> 8)
    t = max(0, min(255, (p + dv) * (1 << shift)))
    return 255 - t if inv else t


def src_alpha(r, texel):
    """the source alpha of a one-texture draw for a TMU0 texel byte, through the recorded TMU0 and
    frame-buffer alpha combines (TMU1, the iterated colours and the constants are not supplied:
    P4 reads none of them)"""
    tmu0 = lambda: r04_unit(slot_args(r, 3)[0], {G_ZERO: 0, G_LOCAL_A: texel})
    return r04_unit(slot_args(r, 5)[0], {G_ZERO: 0, G_TEXTURE_ALPHA: tmu0})


def blend_alpha(st, a_src, d):
    """the recorded alpha blend (grAlphaBlendFunctionExt's alpha factors) as the r04 model
    multiplies, x (y + 1) >> 8"""
    x = st.get((34, 0))
    if not x or len(x) != 6:
        raise ModelBad("no grAlphaBlendFunctionExt record")
    sf, df = x[3], x[4]

    def fac(f):
        v = {0: 0, 1: a_src, 3: d, 4: 255, 5: 255 - a_src, 7: 255 - d}.get(f)
        if v is None:
            raise ModelBad("blend factor %d" % f)
        return v
    return min(255, ((a_src * (fac(sf) + 1)) >> 8) + ((d * (fac(df) + 1)) >> 8))


TEXMEM_FIELDS = re.compile(r"^(tex|texp) (\d+) ([0-9a-f]+) (-?\d+) (-?\d+) (-?\d+) ([0-9a-f]+) "
                           r"(-?\d+) (\d+) (\d+) (\S+)(?: ([0-9a-f]+))?$")
SRC_FIELDS = re.compile(r"^src (\d+) ([0-9a-f]+) (-?\d+) (-?\d+) (-?\d+) (-?\d+) ([0-9a-f]+)$")


def tmu0_texels(recs, k):
    """what TMU0 reads at record k: its last source and that level's last download (None and why
    if unknown), and whether a later download into TMU0 started inside it"""
    srcs, mem, span = None, {}, {}
    for r in recs[:k + 1]:
        for ln in r["pre"]:
            m = SRC_FIELDS.match(ln)
            if m and int(m.group(1)) == 0:
                srcs = (int(m.group(2), 16), int(m.group(4)), int(m.group(5)), int(m.group(6)),
                        int(m.group(7), 16))
                continue
            m = TEXMEM_FIELDS.match(ln)
            if m and int(m.group(2)) == 0:
                start, lod = int(m.group(3), 16), int(m.group(4))
                w, h = int(m.group(9)), int(m.group(10))
                fmt = int(m.group(7), 16)
                bpt = 1 if fmt < 8 else 2 if fmt < 16 else 4
                size = w * h * bpt
                # a download that starts inside another texture's levels takes them away
                for s0 in list(span):
                    if s0 != start and s0 <= start < s0 + span[s0]:
                        for key in [x for x in mem if x[0] == s0]:
                            del mem[key]
                        del span[s0]
                span[start] = span.get(start, 0) + size if (start, lod) not in mem else span[start]
                mem[(start, lod)] = (fmt, w, h, bytes.fromhex(m.group(12)) if m.group(12) else None)
    if srcs is None:
        return None, "no texture source on TMU0"
    start, small, large, aspect, fmt = srcs
    lv = mem.get((start, large))
    if lv is None:
        return None, "nothing downloaded at TMU0's source %x" % start
    return (srcs, lv), None


def run_flat(a):
    """sections 2-5 for one flat --nv arm"""
    vertex = a == "s4v"
    u = "u4" if vertex else "u4d"
    cs = {x["name"]: x for x in cases(a)}
    names = [x["name"] for x in cases(a)]
    if names != NVLIST:
        fail.append("%s: cases %s, not %s" % (a, names, NVLIST))
        return None
    if nvext(a) != "1" or field(a, "PROCS") != "13/13" or re.search(r"^NVSKIP", o[a], re.M):
        fail.append("%s: the extension is not advertised with its 13 entry points" % a)
        return None
    recs, tail, probs = parse_dump(a)
    for p in probs:
        fail.append("%s dump: %s" % (a, p))
    byn = {r["n"]: (k, r) for k, r in enumerate(recs)}
    # ---- the ARB head: u4's (or u4d's), byte for byte ----
    na = cs[ARBALL[-1]]["d1"]
    if [cs[n] for n in ARBALL] != cases(u) or dump_head(a, na) != dump_head(u, na) or na == 0:
        fail.append("%s: its ARB cases are not %s's (CASE lines, or the dump through draw %d)" % (
            a, u, na))
    else:
        lines.append("same %-5s %-4s: the --nv run's %d ARB cases (S3's and S4's) - CASE lines and "
                     "the dump through draw %d (%d lines: state, palettes, texture levels, every "
                     "vertex) - before any combiner call" % (a, u, len(ARBALL), na,
                                                              len(dump_head(a, na))))
    hv = parse_hv(a)
    rec = {}
    nds = dict(NDRAWS, **(NDRAWS_V if vertex else NDRAWS_D))
    for name in S4NV:
        c = cs[name]
        nd = c["d1"] - c["d0"]
        if name in nds:
            if nd != nds[name]:
                fail.append("%s %s: %d draws, not %d" % (a, name, nd, nds[name]))
            continue
        if nd != 1 or c["d1"] not in byn:
            fail.append("%s %s: %d draws (or not in the dump), not 1" % (a, name, nd))
            continue
        k, r = byn[c["d1"]]
        rec[name] = (k, r)
        if len(r["w"]) != len(SPARSE) or len(r["v"]) != len(SPARSE):
            fail.append("%s %s: %d vertices' coordinates and %d colours recorded, not %d" % (
                a, name, len(r["w"]), len(r["v"]), len(SPARSE)))
            rec.pop(name)
        elif r["full"]:
            fail.append("%s %s: the recorder's state table overflowed" % (a, name))
    # ---- 2. P4's programming, its texture and its coordinates ----
    nprog, nlobe, ncoord = 0, 0, 0
    worst_c = 0.0
    for name in P4H:
        if name not in rec:
            continue
        k, r = rec[name]
        bad = []
        for s, e in P4_EXP.items():
            got, why = slot_args(r, s)
            if got != e:
                bad.append("combine slot %d %s (%s), not %s" % (s, got, why, e))
        for key, e, what in (((34, 0), BLEND_P4, "blend"), ((33, 0), MASK_P4, "colour mask"),
                             ((2, 0), CLAMP, "TMU0 clamp"), ((3, 0), FILTER, "TMU0 filter"),
                             ((4, 0), MIPMAP, "TMU0 mipmap mode")):
            if r["st"].get(key) != e:
                bad.append("%s %s, not %s" % (what, r["st"].get(key), e))
        x = r["st"].get((38, 0))
        if not x or tuple(x[1:]) != LOBE_SRC:
            bad.append("TMU0's source %s, not the lobe's %s" % (x, LOBE_SRC))
        if r["Y"] != "1010":
            bad.append("the vertices carry ST0 ST1 Q0 Q1 = %s, not 1010" % r["Y"])
        tx, why = tmu0_texels(recs, k)
        if tx is None:
            bad.append("TMU0's texels: %s" % why)
        else:
            (start, small, large, aspect, fmt), (lfmt, w, h, data) = tx
            if (small, large, aspect, fmt, lfmt, w, h) != (6, 6, 0, 2, 2, 64, 64) or data != LOBE:
                bad.append("TMU0 reads %dx%d format %x at %x, %s" % (
                    w, h, lfmt, start, "not the lobe's texels" if data != LOBE else "not 64x64 "
                    "ALPHA_8"))
            else:
                nlobe += 1
                r["tab"] = data
        if bad:
            fail.append("%s %s (P4): %s" % (a, name, "; ".join(bad)))
            continue
        nprog += 1
        # every vertex's s/w, t/w, q/w: the lobe's coordinates of the probe's H, or the corner
        H = hv.get(P4H[name])
        if not H:
            fail.append("%s %s: no HV %s line" % (a, name, P4H[name]))
            continue
        cbad = []
        for kk, wv in enumerate(r["w"]):
            if set(wv) != {0x01, 0x04, 0x40, 0x50}:
                cbad.append("vertex %d carries %s" % (kk, sorted("%x" % p for p in wv)))
                break
            oow = wv[0x04][0]
            hx, hy, hz = H[SPARSE[kk]][:3]
            if name in P4ZERO:
                es, et, eq = 0.0, 0.0, oow
            else:
                es = (hx * K0 + hz * 0.5) * 256.0 * oow
                et = (hy * K0 + hz * 0.5) * 256.0 * oow
                eq = hz * oow
            got = (wv[0x40][0], wv[0x40][1], wv[0x50][0])
            scale = 256.0 * oow * (abs(hx * K0) + abs(hy * K0) + abs(hz) + 1e-3)
            err = max(abs(g - e) for g, e in zip(got, (es, et, eq))) / scale
            if not (err <= 1e-5):      # a NaN (TMU0's scale 0 divided into it) fails too
                cbad.append("vertex %d (grid %d): s/w t/w q/w %s, not %s" % (
                    kk, SPARSE[kk], ["%.7g" % g for g in got], ["%.7g" % e for e in (es, et, eq)]))
                break
            worst_c = max(worst_c, err)
            if err > 1e-5:
                cbad.append("vertex %d (grid %d): s/w t/w q/w %s, not %s" % (
                    kk, SPARSE[kk], ["%.7g" % g for g in got], ["%.7g" % e for e in (es, et, eq)]))
                break
        if cbad:
            fail.append("%s %s: %s" % (a, name, "; ".join(cbad)))
        else:
            ncoord += 1
    lines.append("%-5s P4 programming: %d of %d P4 draws hold P4's program (TMU0 passes its "
                 "texture's alpha, the frame buffer the texture alpha - Ext combines), the blend "
                 "DST_ALPHA, SRC_ALPHA, the alpha-only mask, TMU0 clamped, bilinear, no mipmaps, "
                 "ST0 and Q0 and nothing of TMU1; %d read the lobe as downloaded (64x64 ALPHA_8, "
                 "byte for byte the table written out here: sum %d, FNV %08x, %d texels above 0 = "
                 "tools/nvspec_model.py's digests)" % (a, nprog, len(P4H), nlobe, ORACLE[0],
                                                      ORACLE[1], ORACLE[2]))
    lines.append("%-5s P4 coordinates: %d of %d P4 draws carry, at every vertex, s/w, t/w, q/w = "
                 "((Hx/(2R) + Hz/2) x 256, (Hy/(2R) + Hz/2) x 256, Hz) x 1/w of the probe's own H "
                 "(relative error <= %.2g), or the zero corner (0, 0, 1/w) where unit 1 has 2 "
                 "coordinates or a constant cube" % (a, ncoord, len(P4H), worst_c))
    # the same draw whatever unit 0 holds, H as 3 components, after a non-square TMU0 scale
    if "p4span" in rec:
        base = rec["p4span"][1]
        for n in P4SAME:
            if n not in rec:
                continue
            r = rec[n][1]
            pal = n in P4PAL
            sa = {k: v for k, v in r["st"].items() if not (pal and k in PALKEYS)}
            sb = {k: v for k, v in base["st"].items() if not (pal and k in PALKEYS)}
            if (r["L"], r["Y"], sa, r["w"], r["v"]) != (base["L"], base["Y"], sb, base["w"],
                                                        base["v"]) \
                    or (not pal and re.sub(r"^draw \d+:", "", r["line"])
                        != re.sub(r"^draw \d+:", "", base["line"])):
                fail.append("%s %s: not p4span's draw (state, coordinates or colours)" % (a, n))
            else:
                lines.append("%-5s %-10s = p4span's draw: %s, every vertex's coordinates and "
                             "colour" % (a, n, "every state but the palette tables the card "
                                         "holds (the P2 before it sent them; the lobe is "
                                         "ALPHA_8)" if pal else "its whole state"))
        for n in P4SAME0:
            if n not in rec:
                continue
            r = rec[n][1]
            keep = lambda st: {k: v for k, v in st.items() if k[1] != 1 and k not in PALKEYS}
            if (r["L"], r["Y"], keep(r["st"]), r["w"], r["v"]) != (
                    base["L"], base["Y"], keep(base["st"]), base["w"], base["v"]):
                fail.append("%s %s: not p4span's draw in TMU0's state, the frame buffer's, the "
                            "coordinates or the colours" % (a, n))
            else:
                lines.append("%-5s %-10s = p4span's draw: every state but TMU1's and the "
                             "palette tables (the draw before's; P4 reads neither), every "
                             "vertex's coordinates and colour" % (a, n))
    # S4's draw by S1's rule (A under a two-sided stencil over a texture never validated: it
    # leaves TMU0's scale at 0 for p4noscale)
    for n in S1S4:
        if n in rec:
            bad = s1_draw(rec[n][1])
            if bad:
                fail.append("%s %s: %s" % (a, n, "; ".join(bad)))
            else:
                lines.append("%-5s %-10s by S1's rule: untextured, the frame buffer's alpha 0 (A "
                             "under a two-sided stencil, unit 0 a texture never validated)" % (
                                 a, n))
    # the S4 review's draws that are not P4's: the feedback draw drawn in software (R4), and the
    # lobe evicted from TMU0 and downloaded again (R6)
    review_checks(a, recs, rec)
    # ---- 3. end to end ----
    e2e(a, rec, hv, "flat")
    # the zero corner (unit 1 with 2 coordinates, or a constant cube): the lobe at S = T = 0
    # reads its zero ring, so the source alpha is 0 at every sample - S1's rule's value
    for name in P4ZERO:
        if name not in rec or rec[name][1].get("tab") is None:
            continue           # section 2 has failed it already
        r = rec[name][1]
        vals = set()
        if lobe_coords_bad(r) is not None:
            fail.append("%s %s: no zero-corner samples - vertex %d carries no finite TMU0 s/w, "
                        "t/w, q/w" % (a, name, lobe_coords_bad(r)))
            continue
        try:
            for tri in range(len(r["w"]) // 3):
                vs = r["w"][3 * tri:3 * tri + 3]
                for lam in BARY:
                    sw = sum(l * v[0x40][0] for l, v in zip(lam, vs))
                    tw = sum(l * v[0x40][1] for l, v in zip(lam, vs))
                    qw = sum(l * v[0x50][0] for l, v in zip(lam, vs))
                    t = int(math.floor(tmu_read(r["tab"], N0, sw, tw, qw, 0.5) + 0.5))
                    vals.add(src_alpha(r, t))
        except ModelBad as e:
            fail.append("%s %s: the model cannot read the recorded state (%s)" % (a, name, e))
            continue
        if vals != {0}:
            fail.append("%s %s (%s): source alpha %s at the zero corner, not 0" % (
                a, name, P4ZERO[name], sorted(vals)[:5]))
        else:
            lines.append("%-5s %-8s %4d samples: the zero corner (%s) - source alpha 0 at "
                         "every one, through the recorded state" % (
                             a, name, len(r["w"]) // 3 * len(BARY), P4ZERO[name]))
    # ---- 4. the record of the texture palette (the S3 review's F3, P4 by its own program) ----
    pal_counts = {n: cs[n]["p1"] - cs[n]["p0"] for n in S4NV}
    want = {"o1p4_reset": 0, "o1p4_p2a": 1, "o1p4_p4": 0, "o1p4_p2b": 0, "o3p4_p2": 1,
            "o3p4_p4": 0, "o3p4_p2nol": 0}
    for n in list(P4H) + S1S4:
        want.setdefault(n, 0)
    ob = ["%s sent %d table(s), not %d" % (n, pal_counts[n], k) for n, k in want.items()
          if pal_counts[n] != k]

    def last_pal(n):
        """the table the card holds at case n's draw (the last palette download before it)"""
        x = cs[n]["d1"]
        return last_pal_at(recs, byn[x][0]) if x in byn else None
    if not ob:
        s3p2f, s3o2 = last_pal("p2f"), last_pal("o2_p2a")
        checks = [("o1: P2 flat key, P4, P2 flat key - one table, the flat key's (p2f's)",
                   last_pal("o1p4_p2a") == s3p2f and last_pal("o1p4_p4") == s3p2f
                   and last_pal("o1p4_p2b") == s3p2f and s3p2f is not None),
                  ("o3: P2 K1, P4, P2 with no light - one table, K1's (o2_p2a's), kept",
                   last_pal("o3p4_p2") == s3o2 and last_pal("o3p4_p4") == s3o2
                   and last_pal("o3p4_p2nol") == s3o2 and s3o2 is not None)]
        for what, ok in checks:
            if not ok:
                ob.append(what + ": NOT SO")
    if ob:
        for x in ob:
            fail.append("%s palette record (F3): %s" % (a, x))
    else:
        lines.append("%-5s palette record with P4 by its own program (the S3 review's F3): O1 = P2 "
                     "flat key, P4, P2 flat key sends 1, 0, 0 tables (S3's A in P4's place sent "
                     "3), the card holding the flat key's (p2f's) throughout; O3 = P2 K1, P4, P2 "
                     "with no light sends 1, 0, 0, K1's (o2_p2a's) kept; no P4 sends a table" % a)
    # ---- 5. the ICD's own counts ----
    counts(a, vertex)
    return rec


def feedback_ok(a):
    """s4_pre_sw drew in software: GL_FEEDBACK returned values (and the dump holds no draw of
    it - section 2's NDRAWS)"""
    m = re.search(r"^FEEDBACK s4_pre_sw (-?\d+)$", o[a], re.M)
    if not m or int(m.group(1)) <= 0:
        fail.append("%s s4_pre_sw: GL_FEEDBACK returned %s values, not > 0" % (
            a, m.group(1) if m else "no FEEDBACK line -"))
        return False
    return True


def lobe_downloads(recs):
    """every download of the lobe's texels into TMU0: (record index, start), in order"""
    dl = []
    for k, r in enumerate(recs):
        for ln in r["pre"]:
            m = TEXMEM_FIELDS.match(ln)
            if m and int(m.group(2)) == 0 and m.group(12) and bytes.fromhex(m.group(12)) == LOBE:
                dl.append((k, int(m.group(3), 16)))
    return dl


def review_checks(a, recs, rec):
    """the S4 review's R4 (P4 after software) and R6 (the lobe evicted) in a flat arm"""
    ok = feedback_ok(a)
    if ok and "p4sw" in rec:
        lines.append("%-5s p4sw      after s4_pre_sw (GL_FEEDBACK, drawn in software - no draw "
                     "recorded): P4's program, the lobe and its coordinates (section 2; R4)" % a)
    dl = lobe_downloads(recs)
    cs = {x["name"]: x for x in cases(a)}
    f0 = cs["p4ev_fill"]["d0"] + 1                     # p4ev_fill's first draw
    byn = {r["n"]: k for k, r in enumerate(recs)}
    if "p4evict" not in rec or f0 not in byn:
        fail.append("%s: no p4evict draw or no p4ev_fill draw to check the eviction by" % a)
        return
    kf, ke = byn[f0], rec["p4evict"][0]
    # the first download's range taken by a fill texture before the second: the lobe evicted
    over = []
    if len(dl) == 2:
        for k in range(kf, ke + 1):
            for ln in recs[k]["pre"]:
                m = TEXMEM_FIELDS.match(ln)
                if m and int(m.group(2)) == 0 and int(m.group(3), 16) == dl[0][1] and not (
                        m.group(12) and bytes.fromhex(m.group(12)) == LOBE):
                    over.append(k)
    if len(dl) != 2 or dl[0][0] > rec["p4n"][0] or dl[1][0] != ke or not over:
        fail.append("%s: the lobe's downloads into TMU0 at records %s (want 2: the first by p4n's "
                    "draw, record %d; the second with p4evict's, record %d), a fill texture "
                    "downloaded over the first one's start before the second: %s (R6)" % (
                        a, dl, rec["p4n"][0], ke, over[:3] or "none"))
    else:
        lines.append("%-5s p4evict   the lobe evicted from TMU0 and downloaded again: 2 downloads of "
                     "its texels into TMU0 (with p4n's draw at %x, and with p4evict's at %x), the "
                     "first one's start taken by a p4ev_fill texture %d draw(s) into the fill; "
                     "p4evict reads the table at TMU0's source (section 2; R6)" % (
                         a, dl[0][1], dl[1][1], over[0] - kf + 1))


def last_pal_at(recs, k):
    for r in reversed(recs[:k + 1]):
        for ln in reversed(r["pre"]):
            if ln.startswith("pal "):
                return ln.split(" ", 4)[4]
    return None


LAT = 6
BARY = [(i / LAT, j / LAT, 1.0 - i / LAT - j / LAT) for i in range(LAT + 1)
        for j in range(LAT + 1 - i)]
DSTS = (0, 1, 2, 31, 63, 64, 127, 128, 200, 254, 255)
BOUND = 3.02          # lobe 0's dense bilinear maximum (tests/native/test_icd_nv10_spec.c)
# [S4 review R8] the model's own error alone: P4's program passes the texel alpha through every
# combine unit with no multiply (P4_EXP: TMU0 PASS(LOCAL_A), the frame buffer PASS(TEXTURE_ALPHA)
# - r04_unit gives x exactly), so the source alpha is the bilinear read rounded once: at most the
# table's bilinear error (lobe 0: 3.0197 dense, 0.6740 where F > 0.1 - tests/native/
# test_icd_nv10_spec.c's digests, BOUND_MAX/BOUND_LIT there) + 0.5. The design's "bound + 2" stays
# as the outer check.
ROUND = 0.5
LIT = 0.68            # lobe 0's dense bilinear maximum where F > 0.1 (0.6740)
LIT_F = 0.1
evin, evjobs = [], []


def e2e(a, rec, hv, mode):
    """queue every P4 draw's samples for nvref; the hardware side is computed here"""
    for name in P4H:
        if name not in rec or name in P4ZERO:
            continue           # the zero corner: no GL program to compare (the corner is counted)
        k, r = rec[name]
        tab = r.get("tab")
        if mode == "flat" and tab is None:
            continue
        H = hv.get(P4H[name])
        if not H:
            continue
        if mode == "flat" and lobe_coords_bad(r) is not None:
            fail.append("%s %s: no end to end - vertex %d carries no finite TMU0 s/w, t/w, q/w" % (
                a, name, lobe_coords_bad(r)))
            continue
        try:
            a_of = {}
            if mode == "flat":
                for t in range(256):
                    a_of[t] = src_alpha(r, t)
            else:
                z = src_alpha_zero(r)
                for t in range(256):
                    a_of[t] = z
            bl = {(s, d): blend_alpha(r["st"], s, d) for s in set(a_of.values()) for d in DSTS}
        except ModelBad as e:
            fail.append("%s %s: the model cannot read the recorded state (%s)" % (a, name, e))
            continue
        samples = []
        for tri in range(len(r["w"]) // 3):
            vs = r["w"][3 * tri:3 * tri + 3]
            hs = [H[SPARSE[3 * tri + q]][:3] for q in range(3)]
            for lam in BARY:
                sw = sum(l * v[0x40][0] for l, v in zip(lam, vs)) if mode == "flat" else 0.0
                tw = sum(l * v[0x40][1] for l, v in zip(lam, vs)) if mode == "flat" else 0.0
                qw = sum(l * v[0x50][0] for l, v in zip(lam, vs)) if mode == "flat" else 1.0
                ow = sum(l * v[0x04][0] for l, v in zip(lam, vs))
                hp = [sum(l * h[c] * v[0x04][0] for l, h, v in zip(lam, hs, vs)) / ow
                      for c in range(3)]
                if mode == "flat":
                    t_gl = int(math.floor(tmu_read(tab, N0, sw, tw, qw, 0.5) + 0.5))
                    t_al = int(math.floor(tmu_read(tab, N0, sw, tw, qw, 0.0) + 0.5))
                else:
                    t_gl = t_al = 0
                samples.append((a_of[t_gl], a_of[t_al], len(evin)))
                evin.append("h %.9g %.9g %.9g" % tuple(hp))
        evjobs.append((a, name, mode, samples, bl))


def src_alpha_zero(r):
    """S1's rule: the frame buffer's alpha combine reads no texture (it must read nothing)"""
    return r04_unit(slot_args(r, 5)[0], {G_ZERO: 0})


TOT_TAIL = ["drawn with source alpha 0 %d, dropped %d,",
            "to software 0 (must be 0), other 0 (must be 0), unclassified 0;",
            "soft %d (draws with a software-fallback bit under combiners, converted, never "
            "taken; 0 of those dropped; %d conversion(s))" % ((1 + len(S1S4),) * 2)]
PROG = re.compile(r"^nv10 programs: drawn p1 (\d+), a (\d+), a unpaletted (\d+), p3/p5 (\d+), "
                  r"p2 (\d+), p2 per vertex (\d+); texture setups p1 (\d+), a (\d+), a "
                  r"unpaletted (\d+), p3/p5 (\d+), p2 (\d+); A's table sent (\d+), kept (\d+); "
                  r"DOT3 setups that found an NV table (\d+) .*?, DOT3 render starts with no "
                  r"light: after an NV table (\d+) .*?, P2 ones in the vertex mode (\d+) .*?; "
                  r"P2 draws whose primary colour is not white (\d+)", re.M)
P4LINE = re.compile(r"^nv10 p4: drawn (\d+) \(the flat mode's true lobe\); texture setups (\d+); "
                    r"lobe tables made (\d+); lobe downloads into TMU0 (\d+) \(the first, and each "
                    r"after an eviction\); setups that left it outside TMU0 (\d+) \(must be 0\); "
                    r"render starts (\d+), of those at the table's zero corner \(source alpha 0\): "
                    r"unit 1 not the normalisation cube (\d+), fewer than 3 coordinates (\d+), no "
                    r"table (\d+); render starts with no TMU0 scale (\d+)$", re.M)
NP4 = len(P4H)


def counts(a, vertex, mode="flat"):
    """the totals, programs and p4 lines: S3's counts plus S4's P4 draws (NP4), its 4 P2 draws
    and its draw by S1's rule (S1S4: A, under a stencil - kind amb, a software-fallback bit)"""
    tot = re.search(r"^nv10 totals: RETROGL_NV10=(\S+) \(S4: .*$", log[a], re.M)
    prog = PROG.search(log[a])
    p4 = P4LINE.search(log[a])
    if not tot or not prog or not p4:
        fail.append("%s: no nv10 totals, programs or p4 line in C:\\retrogl.log (S4's)" % a)
        return
    t = tot.group(0)
    flat = mode == "flat"
    nzero = 1 + len(S1S4) + (0 if flat else NP4)
    # S3's 39, the P4 cases, O1/O3's 4 P2s, S1S4, the review's p4rgb (kind spec, dropped) and
    # p2flat_v (kind bump_l)
    ndraw = 39 + NP4 + 4 + len(S1S4) + len(DROP) + 1
    # dropped: p4rgb, and in the draw mode p2flat_v (0.1.105's DOT3 pass has no palette for an
    # unpaletted normal map there: fxdd.c, why 2)
    ndrop = len(DROP) + (0 if vertex else 1)
    tw = ["%d draw(s) under combiners: falloff 2, bump_l 21, spec %d, amb %d, color 6 "
          "(modulate 4, inverse 1, ignore 1), unknown %d;" % (ndraw, NP4, 15 + len(S1S4),
                                                              len(DROP)),
          "form %d, unit0 0, unit1 0, soft 2;" % len(DROP),
          TOT_TAIL[0] % (nzero, ndrop), TOT_TAIL[1], TOT_TAIL[2],
          "%d draw(s) dropped by S1's colour-mask rule (they write R, G or B, whatever their "
          "kind)" % len(DROP)]
    miss = [x for x in tw if x not in t]
    if tot.group(1) != ("flat" if flat else mode):
        miss.append("RETROGL_NV10=%s" % ("flat" if flat else mode))
    g = [int(x) for x in prog.groups()]
    # p2flat_v drawn per vertex in the vertex mode: p2 per vertex 1, primary not white 21
    want_p = [2, 12, 2, 6, 20, 1 if vertex else 0, 2, 12, 2, 6, 20, 9, 3, 6, 1,
              2 if vertex else 0, 21 if vertex else 20]
    p = [int(x) for x in p4.groups()]
    # drawn, setups, tables made, downloads, outside TMU0, render starts, the corner by reason
    # (not the cube, < 3 coordinates, no table), render starts with no TMU0 scale (p4noscale's)
    # the lobe downloaded twice: the first, and after p4ev_fill evicted it (p4evict - R6)
    want_4 = [NP4, NP4, 1, 2, 0, NP4, 1, 1, 0, NOSCALE["s4v" if vertex else "s4d"]] if flat \
        else [0] * 10
    if g != want_p or p != want_4 or miss:
        fail.append("%s: the ICD's counts - programs %s (want %s), p4 %s (want %s), totals line "
                    "lacks %s" % (a, g, want_p, p, want_4, miss))
    else:
        lines.append("%-5s the ICD's own counts: %d draws under combiners, spec %d, bump_l 21, "
                     "unknown 1 (p4rgb: no form writes alpha and R, G, B); drawn with source "
                     "alpha 0 %d, dropped %d (p4rgb%s); programs: p2 20 (S3's 16 + O1/O3's 4)%s, "
                     "the rest S3's; p4: %s" % (
                         a, ndraw, NP4, nzero, ndrop,
                         "" if vertex else ", p2flat_v: no palette in the draw mode",
                         ", p2 per vertex 1 (p2flat_v)" if vertex else "",
                         "drawn %d, setups %d, one table made, downloaded twice (the first, and "
                         "after p4ev_fill evicted it), never outside TMU0, %d render starts of "
                         "which 1 not the cube and 1 under 3 coordinates at the corner; %d "
                         "render start(s) found no TMU0 scale (p4noscale's after S1's rule left "
                         "0, p4noscale2's after p4noscale's draw put that 0 back%s)" % (
                             p[0], p[1], p[5], p[9], ", p4afterv's after a P2 drawn per vertex "
                             "left 0" if vertex else "; p4afterv's P2 was dropped and left "
                             "p4ev_fill's") if flat else "nothing (P4 by S1's rule)"))
    return p


for a in NVARMS:
    if o[a]:
        run_flat(a)

# ============================================================================
# 6. RETROGL_NV10=1 = flat; ratio, fold, nospec: P4 by S1's rule
# ============================================================================
for c, r in SAME.items():
    if not o[c] or not o[r]:
        continue
    oc = [x for x in o[c].splitlines() if not x.startswith("ICD ")]
    orr = [x for x in o[r].splitlines() if not x.startswith("ICD ")]
    lc = norm(log[c], False)[0]
    lr = norm(log[r], False)[0]
    if oc != orr or dumptext[c] != dumptext[r] or lc != lr or not dumptext[c]:
        fail.append("%s vs %s: RETROGL_NV10=1 is not the flat mode (probe output %s, dump %s, log "
                    "%s)" % (c, r, oc == orr, dumptext[c] == dumptext[r], lc == lr))
    else:
        lines.append("same %-5s %-4s: RETROGL_NV10=1 - the probe's output, the dump (%d lines) and "
                     "C:\\retrogl.log byte for byte" % (c, r, dumptext[c].count("\n")))

for c, mode in ZEROMODES.items():
    r = "s4v"
    if not o[c] or not o[r]:
        continue
    cc, cr = cases(c), cases(r)
    if [x["name"] for x in cc] != NVLIST:
        fail.append("%s: cases %s" % (c, [x["name"] for x in cc]))
        continue
    first = S4NV[0]
    i = NVLIST.index(first)
    nd = cr[i]["d0"]
    if cc[:i] != cr[:i] or dump_head(c, nd) != dump_head(r, nd) or not nd:
        fail.append("%s vs %s: before S4's cases the runs differ (CASE lines or the dump through "
                    "draw %d)" % (c, r, nd))
    else:
        lines.append("same %-5s %-4s: RETROGL_NV10=%s - every case before S4's (S3's and the ARB "
                     "ones: %d CASE lines, the dump through draw %d) as the flat mode" % (
                         c, r, mode, i, nd))
    recs, tail, probs = parse_dump(c)
    for p in probs:
        fail.append("%s dump: %s" % (c, p))
    byn = {x["n"]: (k, x) for k, x in enumerate(recs)}
    cs = {x["name"]: x for x in cc}
    hv = parse_hv(c)
    rec, bad = {}, []
    for name in P4H:
        x = cs[name]
        if x["d1"] - x["d0"] != 1 or x["d1"] not in byn:
            bad.append("%s: %d draws" % (name, x["d1"] - x["d0"]))
            continue
        k, rr = byn[x["d1"]]
        got = {s: slot_args(rr, s)[0] for s in (4, 5)}
        if got != Z_FBI:
            bad.append("%s: frame-buffer combines %s, not S1's rule %s" % (name, got, Z_FBI))
        if rr["st"].get((34, 0)) != BLEND_P4 or rr["st"].get((33, 0)) != MASK_P4:
            bad.append("%s: blend %s / mask %s, not the game's" % (
                name, rr["st"].get((34, 0)), rr["st"].get((33, 0))))
        if rr["Y"][:2] != "10":
            bad.append("%s: ST0/ST1 %s, not 10 (untextured)" % (name, rr["Y"][:2]))
        if len(rr["w"]) != len(SPARSE):
            bad.append("%s: %d vertices" % (name, len(rr["w"])))
            continue
        rec[name] = (k, rr)
    for n in S1S4:
        x = cs[n]
        if x["d1"] - x["d0"] != 1 or x["d1"] not in byn:
            bad.append("%s: %d draws" % (n, x["d1"] - x["d0"]))
        else:
            bad += ["%s: %s" % (n, b) for b in s1_draw(byn[x["d1"]][1])]
    # the S4 review's other cases (the zero modes run in the vertex mode, as s4v)
    for n, k in dict(NDRAWS, **NDRAWS_V).items():
        if cs[n]["d1"] - cs[n]["d0"] != k:
            bad.append("%s: %d draws, not %d" % (n, cs[n]["d1"] - cs[n]["d0"], k))
    feedback_ok(c)
    want = {"o1p4_p2a": 1, "o1p4_p4": 0, "o1p4_p2b": 0, "o3p4_p2": 1, "o3p4_p4": 0,
            "o3p4_p2nol": 0, "s4_pre_zero": 0}
    for n, k in want.items():
        if cs[n]["p1"] - cs[n]["p0"] != k:
            bad.append("%s sent %d table(s), not %d" % (n, cs[n]["p1"] - cs[n]["p0"], k))
    if bad:
        fail.append("%s (RETROGL_NV10=%s): %s" % (c, mode, "; ".join(bad)))
    else:
        lines.append("%-5s RETROGL_NV10=%s: all %d P4 draws by S1's rule (untextured, the frame "
                     "buffer's alpha 0, the game's blend and mask), and %s as in the flat mode; "
                     "O1/O3 send 1, 0, 0 tables as in the flat mode" % (
                         c, mode, len(P4H), ", ".join(S1S4)))
    e2e(c, rec, hv, "zero")
    counts(c, True, mode)

# ============================================================================
# 7. RETROGL_TNL_REUSE across P4 (s4vr s4dr against s4v s4d; the S3 review's F2)
# ============================================================================
VBO = "GL_ARB_vertex_buffer_object"
REUSE_TOT = re.compile(r"^tnl reuse totals: RETROGL_TNL_REUSE=1 \(this context\) - (\d+) draw\(s\) "
                       r"keyed: (\d+) reused the draw before's transformed positions \((\d+) "
                       r"vertices not transformed again\), (\d+) transformed \(a new key\), (\d+) "
                       r"dropped before the transform .*?; not keyed: (\d+) with positions in "
                       r"client memory, (\d+) other", re.M)


def norm_reuse(t):
    res = []
    for ln in t.splitlines():
        if ln.startswith(("tnl reuse", "vbo: ", "vbo guard totals:")):
            continue
        ln = re.sub(r"\bpid=\d+", "pid=N", ln)
        ln = re.sub(r"\b(hWnd|win|ctx)=[0-9a-fA-F]+", r"\1=X", ln)
        res.append(ln)
    return res


for c, r in REUSE.items():
    if not o[c] or not o[r]:
        continue
    ok = True
    ec, er = tokens(field(c, "EXTSTR")), tokens(field(r, "EXTSTR"))
    if ec.count(VBO) != 1 or VBO in er or [t for t in ec if t != VBO] != er or not er:
        fail.append("%s: the extension string is not %s's plus %s alone" % (c, r, VBO))
        ok = False
    oc = [x for x in o[c].splitlines() if not x.startswith("EXTSTR ")]
    orr = [x for x in o[r].splitlines() if not x.startswith("EXTSTR ")]
    if not oc or oc != orr:
        fail.append("%s vs %s: the probe's output differs beyond the extension string" % (c, r))
        ok = False
    if not dumptext[c] or dumptext[c] != dumptext[r]:
        fail.append("%s vs %s: the recorder's dumps differ (every vertex's coordinates included)"
                    % (c, r))
        ok = False
    lc, lr = norm_reuse(log[c]), norm_reuse(log[r])
    if not lc or lc != lr:
        fail.append("%s vs %s: C:\\retrogl.log differs beyond the reuse and vbo lines" % (c, r))
        ok = False
    m = REUSE_TOT.search(log[c])
    cl = cases(c)
    nd = cl[-1]["d1"] if cl else -1
    if "tnl reuse: RETROGL_TNL_REUSE=1 - on in every process" not in log[c] or not m:
        fail.append("%s: RETROGL_TNL_REUSE is not on, or no reuse totals line" % c)
        ok = False
    else:
        k, ru, nv, tr, dr, cm, ot = (int(x) for x in m.groups())
        # every draw keyed: the recorded ones, s4_pre_sw (transformed, drawn in software) and the
        # draws dropped before the transform (p4rgb; in the draw mode p2flat_v too). Eight new
        # keys: the first draw, O9's moved P1, O9's P2 under main's modelview again, P4 under its
        # moved modelview (p4m), s4_pre_sw (main's modelview again, in GL_FEEDBACK), p4sw
        # (GL_RENDER again), p4ev_fill's first draw (one triangle's range) and p4evict (the
        # whole range again); the rest reused
        dk = len(DROP) + (0 if c == "s4vr" else 1)
        kk = nd + 1 + dk
        if (k, ru, tr, dr, cm, ot) != (kk, kk - 8 - dk, 8, dk, 0, 0) or nv == 0:
            fail.append("%s: reuse totals keyed %d reused %d (%d vertices) transformed %d dropped %d"
                        ", not keyed %d+%d - want %d keyed, %d reused, 8 transformed, %d dropped, "
                        "0 else" % (c, k, ru, nv, tr, dr, cm, ot, kk, kk - 8 - dk, dk))
            ok = False
    if ok:
        lines.append("same %-5s %-4s: RETROGL_TNL_REUSE=1 - the probe's output (%d CASE lines), the "
                     "dump (%d lines, every vertex's s/w, t/w, q/w included) and C:\\retrogl.log's "
                     "nv10 lines the same; %d of %d draws reused the draw before's transformed "
                     "positions (%d vertices) across every kind change, P4's included; 8 "
                     "transformed (the first, O9's moved P1, O9's P2 back, P4 moved, the "
                     "feedback draw, P4 back in GL_RENDER, the fill's one-triangle range, the "
                     "whole range again), %d dropped before the transform" % (
                         c, r, len(cl), dumptext[c].count("\n"), ru, k, nv, dr))

# ============================================================================
# 3. end to end: nvref
# ============================================================================
ev = out / "nv10s4_eval"
(out / "eval_in.txt").write_text("\n".join(evin) + "\n")
F = []
if not ev.exists():
    fail.append("no nv10s4_eval in %s (nv10s4_wine.sh builds it)" % out)
elif evin:
    p = subprocess.run([str(ev)], input="\n".join(evin) + "\n", capture_output=True, text=True,
                       timeout=3600)
    (out / "eval_out.txt").write_text(p.stdout + p.stderr)
    res = p.stdout.splitlines()
    endl = res[-1] if res else ""
    if p.returncode or endl != "END %d refusals=0" % len(evin):
        fail.append("nv10s4_eval: rc %d, last line %r (want END %d refusals=0)" % (
            p.returncode, endl, len(evin)))
    else:
        F = [float(x) for x in res[:-1]]
for a, name, mode, samples, bl in evjobs:
    if len(F) != len(evin):
        break
    wa = wd = wo = wl = 0.0
    nbad = nlit = 0
    for a_gl, a_other, idx in samples:
        f = F[idx]
        nlit += f > LIT_F
        e = abs(a_gl - 255.0 * f)
        wa = max(wa, e)
        if f > LIT_F:
            wl = max(wl, e)
        wo = max(wo, abs(a_other - 255.0 * f))
        for d in DSTS:
            A = bl[(a_gl, d)]
            agl = min(1.0, 2.0 * f * d / 255.0)
            ed = abs(A - 255.0 * agl)
            wd = max(wd, ed)
            if ed > (2.0 * d / 255.0) * (BOUND + 2.0) + 2.0:
                nbad += 1
    desc = ("%-5s %-10s %4d samples (%4d lit) through the recorded state, against nvref: source "
            "alpha max %6.3f LSB (lit %6.3f), destination max %6.3f" % (
                a, name, len(samples), nlit, wa, wl, wd))
    if mode == "flat":
        if wa > BOUND + 2.0 or nbad:
            fail.append(desc + " - over the bound (%.2f + 2; %d destination(s) over)" % (BOUND, nbad))
        elif wa > BOUND + ROUND or wl > LIT + ROUND:
            fail.append(desc + " - over the model's own error (every sample %.2f + %.1f, lit "
                        "%.2f + %.1f: R8)" % (BOUND, ROUND, LIT, ROUND))
        else:
            # wo: the same samples with the texel centres at whole texel positions (no half-texel
            # offset) - the convention this model does not take; the table is built for (i + 1/2)
            lines.append(desc + " - within %.2f + 2 (each destination within 2d/255 x that + 2), "
                         "and within the model's own error: %.2f + %.1f, lit %.2f + %.1f; with no "
                         "half-texel offset the source alpha would be off by up to %.3f"
                         % (BOUND, BOUND, ROUND, LIT, ROUND, wo))
    else:
        lit = name not in ("p4neg", "p4far")
        if lit and wa < 250.0:
            fail.append(desc + " - S1's rule is not >= 250 LSB from GL here")
        else:
            lines.append(desc + " (S1's rule, the old behaviour: %s)" % (
                ">= 250, outside" if lit else "nothing lit"))

lines.append("RESULT: " + ("PASS" if not fail else "FAIL"))
lines += ["  FAIL " + f for f in fail]
(out / "results.txt").write_text("\n".join(lines) + "\n")
print("\n".join(lines))
sys.exit(1 if fail else 0)
