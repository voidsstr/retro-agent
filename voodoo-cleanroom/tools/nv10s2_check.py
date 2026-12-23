#!/usr/bin/env python3
"""nv10s2_check.py - the checks behind tools/nv10s2_wine.sh: ICD 0.1.107-nv10's
stage S2 (fork retro3dfx-gl, branch retro3dfx-0107-nv10) under Wine, over the
recording fake glide3x.

    python3 -I voodoo-cleanroom/tools/nv10s2_check.py <outdir>

Reads <outdir>/<arm>.out (the probe's stdout), .icdlog (C:\\retrogl.log),
.dump (the recorder's per-draw Glide state) and .trace (RETROGL_NV10_TRACE),
writes <outdir>/results.txt, exits 0 when every check passed.

The trace format (v1) is documented in vcr-kmd/evidence/perf_1222/icdnv10s2/
README.md. The combiner-state model below is written from the
GL_NV_register_combiners specification's state table and setter rules, not
from the ICD's code: it predicts each call's chg flag and each N line, and a
disagreement with the trace is a failure.

Since the S2 review (2026-12-22): the totals line ends with S1's counters
(fxnv_zero, fxnv_unknown, fxnv_softdrop), checked against the trace's D lines
and against S1's own DLL on the same probe (f vs s1f, s2t vs s2s1); the S2
probe has a soft drop (a colour program under a two-sided stencil), so the
soft-drop counters are not 0; and each frame clears the stencil alone, whose
K line shows that K is every glClear, not a frame mark. Our own code (MIT, as
the ICD)."""
import re
import struct
import sys
from pathlib import Path

out = Path(sys.argv[1])


def read(name):
    p = out / name
    return p.read_text(encoding="latin-1") if p.exists() else ""


lines = []
fail = []
lines.append("nv10s2_check: ICD md5 %s, reference (0.1.105) md5 %s, S1 DLL md5 %s" % (
    read("icd.md5").strip() or "?", read("ref.md5").strip() or "?",
    read("s1.md5").strip() or "?"))

# ============================================================================
# 1. S1's probe (tools/nv10_probe.c): S1's arms and S1's proofs, S2's totals
# ============================================================================
P1 = ["u", "f", "n1", "non", "nratio", "nfold", "nnospec", "n0", "noff", "nbad", "uo", "fo",
      "uc", "fc", "ud", "fd", "u3", "f3", "ut", "ft", "fot", "s1f"]
REFS = ["r", "rf", "ro", "r3"]
ADV = ["f", "n1", "non", "nratio", "nfold", "nnospec", "ft", "s1f"]
MODE = {"f": "flat", "n1": "flat", "non": "flat", "nratio": "ratio", "nfold": "fold",
        "nnospec": "nospec", "fo": "flat", "fc": "flat", "fd": "flat", "f3": "flat",
        "ft": "flat", "fot": "flat", "s1f": "flat"}
NOTADV = {"fo": "uo", "fc": "uc", "fd": "ud", "f3": "u3", "fot": "uo"}
SAMEASU = ["n0", "noff", "nbad", "ut"]
P2 = ["s2t", "s2", "s2ot", "s2s1", "s2u", "s2r", "s2bad", "s2cap"]
P2ADV = ["s2t", "s2", "s2s1", "s2bad", "s2cap"]
ARMS = P1 + REFS + P2
o = {a: read(a + ".out") for a in ARMS}
log = {a: read(a + ".icdlog") for a in ARMS}
dump = {a: read(a + ".dump").splitlines() for a in ARMS}


def field(a, tag):
    m = re.search(r"^%s (.*)$" % re.escape(tag), o[a], re.M)
    return m.group(1) if m else None


STEP = re.compile(r"^STEP (\d+) (.+?) hash=([0-9a-f]{16}) verts=(\d+) calls=(\d+) "
                  r"state=([0-9a-f]{16}) draws=(\d+)$", re.M)
steps = {a: [dict(n=int(m.group(1)), name=m.group(2), h=m.group(3), verts=int(m.group(4)),
                  calls=int(m.group(5)), st=m.group(6), draws=int(m.group(7)))
             for m in STEP.finditer(o[a])] for a in ARMS}
NA = 8          # phase A steps (both probes)
NB = 20         # S1's phase B steps
NSEQ = 16       # S1: enable, disable and the 14 passes
NCHECK = 64     # S1's CHECK lines
for a in ARMS:
    for ln in re.findall(r"^(?:ICD|RESULT) .*$", o[a], re.M):
        lines.append("  %-7s %s" % (a, ln[:200]))
        if ln.startswith("RESULT"):
            fail.append("%s: %s" % (a, ln))
    if "DONE" not in o[a]:
        fail.append("%s did not finish (no DONE)" % a)
    if field(a, "PROCS") != "13/13":
        fail.append("%s: wglGetProcAddress resolved %s of the 13 names" % (a, field(a, "PROCS")))
    for ln in re.findall(r"^PROC .*$", o[a], re.M):
        if not re.search(r"wgl=1 drv=1 export=1 same=1$", ln):
            fail.append("%s: %s" % (a, ln))
    if field(a, "ERR phaseA") != "0":
        fail.append("%s: glGetError after phase A = %s" % (a, field(a, "ERR phaseA")))
for a in P1 + REFS:
    want = NA + (NB if a in ADV else 0)
    if len(steps[a]) != want:
        fail.append("%s: %d of %d steps" % (a, len(steps[a]), want))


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
ADV_SAFE = ("enable=0 disable=0 isenabled=0/0 num=1/0 max=2/0 clamp=1/0 c0=0,0,0,0/0 "
            "c1=0,0,0,0/0 reg=0/0")
NVTOK = "GL_NV_register_combiners"


def tokens(s):
    return (s or "").split()


# ---- unset, 0, off, unknown, unset+trace: 0.1.105 to everything the probe sees ----
u_ext = field("u", "EXTSTR")
lines.append("u extension string: %d bytes, %d names, NV register combiners %s" % (
    len(u_ext or ""), len(tokens(u_ext)), "PRESENT" if NVTOK in tokens(u_ext) else "absent"))
for a in ["u", "n0", "noff", "nbad", "uo", "uc", "ud", "u3", "ut"] + REFS + list(NOTADV) \
        + ["s2ot", "s2u", "s2r"]:
    if field(a, "NVEXT") != "0" or NVTOK in tokens(field(a, "EXTSTR")):
        fail.append("%s: GL_NV_register_combiners advertised" % a)
    if field(a, "SAFE") != UNSET_SAFE:
        fail.append("%s: SAFE %s, not 0.1.105's %s" % (a, field(a, "SAFE"), UNSET_SAFE))
for a in SAMEASU:
    if field(a, "EXTSTR") != u_ext:
        fail.append("%s: the extension string differs from unset's" % a)
    same_streams(a, "u")
for c, r in (("u", "r"), ("uo", "ro"), ("u3", "r3"), ("u", "rf"), ("s2u", "s2r")):
    if field(c, "EXTSTR") != field(r, "EXTSTR"):
        fail.append("%s vs %s (0.1.105): the extension string differs" % (c, r))
    else:
        lines.append("same %-7s %-7s: the extension string, byte for byte (%d bytes)" % (
            c, r, len(field(c, "EXTSTR") or "")))
    same_streams(c, r, what=" (0.1.105)")
for a in REFS + ["s2r"]:
    if "[voodoo-cleanroom 0.1.105]" not in (field(a, "ICD") or ""):
        fail.append("%s: not ICD 0.1.105 (%s)" % (a, field(a, "ICD")))
for a in P1 + [x for x in P2 if x != "s2r"]:
    if "[voodoo-cleanroom 0.1.107-nv10]" not in (field(a, "ICD") or ""):
        fail.append("%s: not a 0.1.107-nv10 build (%s)" % (a, field(a, "ICD")))

# ---- set but not advertised: unset's string and streams, every entry point INVALID_OPERATION ----
# s2ot is out of RETROGL_EMULATE's scope (no cube maps, no DOT3): its string is uo's, the
# unset run out of scope (s2u is in scope)
for a, b in list(NOTADV.items()) + [("s2ot", "uo")]:
    if field(a, "EXTSTR") != field(b, "EXTSTR"):
        fail.append("%s: the extension string differs from %s's" % (a, b))
    if a != "s2ot":
        same_streams(a, b)
    offs = re.findall(r"^NVOFF (\S+) err=(\S+) wrote=(\d)$", o[a], re.M)
    bad = [x for x in offs if x[1] != "502" or x[2] != "0"]
    if len(offs) != 13 or bad:
        fail.append("%s: %d NVOFF lines, not INVALID_OPERATION/nothing written: %s" % (
            a, len(offs), bad))
    else:
        lines.append("%-7s not advertised: all 13 entry points raise GL_INVALID_OPERATION and "
                     "write nothing" % a)

# ---- advertised (S1's probe): S1's per-step Glide checks ----
ids = {}
for ln in read("glide3rec_ids.txt").splitlines():
    p = ln.split(None, 1)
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
for a in ADV[1:]:
    same_streams(a, "f", what=" (every mode, traced or not, S1's DLL or S2's: one stream)")

# ============================================================================
# 2. the trace (format v1) and the combiner-state model
# ============================================================================
NAMES = {
    0x8522: "GL_REGISTER_COMBINERS_NV", 0x8523: "GL_VARIABLE_A_NV", 0x8524: "GL_VARIABLE_B_NV",
    0x8525: "GL_VARIABLE_C_NV", 0x8526: "GL_VARIABLE_D_NV", 0x8527: "GL_VARIABLE_E_NV",
    0x8528: "GL_VARIABLE_F_NV", 0x8529: "GL_VARIABLE_G_NV", 0x852A: "GL_CONSTANT_COLOR0_NV",
    0x852B: "GL_CONSTANT_COLOR1_NV", 0x852C: "GL_PRIMARY_COLOR_NV",
    0x852D: "GL_SECONDARY_COLOR_NV", 0x852E: "GL_SPARE0_NV", 0x852F: "GL_SPARE1_NV",
    0x8530: "GL_DISCARD_NV", 0x8531: "GL_E_TIMES_F_NV",
    0x8532: "GL_SPARE0_PLUS_SECONDARY_COLOR_NV", 0x8536: "GL_UNSIGNED_IDENTITY_NV",
    0x8537: "GL_UNSIGNED_INVERT_NV", 0x8538: "GL_EXPAND_NORMAL_NV",
    0x8539: "GL_EXPAND_NEGATE_NV", 0x853A: "GL_HALF_BIAS_NORMAL_NV",
    0x853B: "GL_HALF_BIAS_NEGATE_NV", 0x853C: "GL_SIGNED_IDENTITY_NV",
    0x853D: "GL_SIGNED_NEGATE_NV", 0x853E: "GL_SCALE_BY_TWO_NV", 0x853F: "GL_SCALE_BY_FOUR_NV",
    0x8540: "GL_SCALE_BY_ONE_HALF_NV", 0x8541: "GL_BIAS_BY_NEGATIVE_ONE_HALF_NV",
    0x8542: "GL_COMBINER_INPUT_NV", 0x8543: "GL_COMBINER_MAPPING_NV",
    0x8544: "GL_COMBINER_COMPONENT_USAGE_NV", 0x8545: "GL_COMBINER_AB_DOT_PRODUCT_NV",
    0x8546: "GL_COMBINER_CD_DOT_PRODUCT_NV", 0x8547: "GL_COMBINER_MUX_SUM_NV",
    0x8548: "GL_COMBINER_SCALE_NV", 0x8549: "GL_COMBINER_BIAS_NV",
    0x854A: "GL_COMBINER_AB_OUTPUT_NV", 0x854B: "GL_COMBINER_CD_OUTPUT_NV",
    0x854C: "GL_COMBINER_SUM_OUTPUT_NV", 0x854D: "GL_MAX_GENERAL_COMBINERS_NV",
    0x854E: "GL_NUM_GENERAL_COMBINERS_NV", 0x854F: "GL_COLOR_SUM_CLAMP_NV",
    0x8550: "GL_COMBINER0_NV", 0x8551: "GL_COMBINER1_NV", 0x8552: "GL_COMBINER2_NV",
    0x8553: "GL_COMBINER3_NV", 0x8554: "GL_COMBINER4_NV", 0x8555: "GL_COMBINER5_NV",
    0x8556: "GL_COMBINER6_NV", 0x8557: "GL_COMBINER7_NV",
    0x0B60: "GL_FOG", 0x1905: "GL_BLUE", 0x1906: "GL_ALPHA", 0x1907: "GL_RGB",
    0x84C0: "GL_TEXTURE0_ARB", 0x84C1: "GL_TEXTURE1_ARB", 0x84C2: "GL_TEXTURE2_ARB",
    0x84C3: "GL_TEXTURE3_ARB"}
BYNAME = {v: k for k, v in NAMES.items()}
GL_RGB, GL_ALPHA, GL_FOG, PRIMARY, SPARE0, DISCARD = 0x1907, 0x1906, 0x0B60, 0x852C, 0x852E, 0x8530
UID, UINV, S0PS = 0x8536, 0x8537, 0x8532
TEXTURE_BIT, ENABLE_BIT = 0x00040000, 0x00002000


def name_e(e):
    return NAMES.get(e, "0x%04X" % e)


def name_r(e):
    return "GL_ZERO" if e == 0 else name_e(e)


def name_sb(e):
    return "GL_NONE" if e == 0 else name_e(e)


def name_b(e):
    return {0: "GL_FALSE", 1: "GL_TRUE"}.get(e, "%u" % e)


def val(tok):
    """an argument as the trace names it -> its value"""
    if tok in ("GL_ZERO", "GL_NONE", "GL_FALSE"):
        return 0
    if tok == "GL_TRUE":
        return 1
    if tok in BYNAME:
        return BYNAME[tok]
    if tok.startswith("0x"):
        return int(tok, 16)
    return int(tok)


def f32(x):
    return struct.unpack("<f", struct.pack("<f", x))[0]


def fbits(x):
    return struct.unpack("<I", struct.pack("<f", x))[0]


def clampf(v):
    """a constant colour as stored: clamped to [0, 1], a NaN and -0 are +0"""
    u = fbits(v)
    if u >= 0x80000000 or u > 0x7F800000:
        return 0.0
    if u >= 0x3F800000:
        return 1.0
    return v


def round_count(v):
    """NUM_GENERAL_COMBINERS_NV from a float: nearest, a half away from zero"""
    if v != v or abs(v) == float("inf") or abs(v) >= 1000.0:
        return -1
    n = int(v)
    if v >= 0.0:
        if f32(v - n) >= 0.5:
            n += 1
    elif f32(n - v) >= 0.5:
        n -= 1
    return n


def int_to_float(i):
    """GL's INT_TO_FLOAT, in floats (the ICD's -ffast-math may differ in the last bit)"""
    return f32(f32(f32(2.0 * f32(float(i))) + 1.0) * f32(1.0 / 4294967294.0))


def ffloat(tok):
    """a %.9g float as msvcrt prints it (1e+010, -1.#IND, 1.#INF)"""
    t = tok.lower()
    if "#ind" in t or "#qnan" in t or "nan" in t:
        return float("nan")
    if "#inf" in t or t in ("inf", "-inf"):
        return float("-inf") if t.startswith("-") else float("inf")
    return float(tok)


class NV:
    """the GL_NV_register_combiners state (the spec's state table)"""

    def __init__(self):
        self.enabled = 0
        self.clamp = 1
        self.num = 1
        self.c0 = [0.0] * 4
        self.c1 = [0.0] * 4
        self.st = [[self.portion(po) for po in (0, 1)] for _ in (0, 1)]
        self.fin = [(GL_FOG, UID, GL_ALPHA), (S0PS, UID, GL_RGB), (GL_FOG, UID, GL_RGB),
                    (0, UID, GL_RGB), (0, UID, GL_RGB), (0, UID, GL_RGB), (SPARE0, UID, GL_ALPHA)]

    @staticmethod
    def portion(po):
        u = GL_ALPHA if po else GL_RGB
        return dict(inp=[(PRIMARY, UID, u), (0, UINV, u), (0, UID, u), (0, UID, u)],
                    out=(DISCARD, DISCARD, SPARE0, 0, 0, 0, 0, 0))

    def copy(self):
        n = NV.__new__(NV)
        n.enabled, n.clamp, n.num = self.enabled, self.clamp, self.num
        n.c0, n.c1 = list(self.c0), list(self.c1)
        n.st = [[dict(inp=list(p["inp"]), out=p["out"]) for p in s] for s in self.st]
        n.fin = list(self.fin)
        return n

    def tup(self):
        return (self.enabled, self.clamp, self.num, tuple(self.c0), tuple(self.c1),
                tuple((tuple(p["inp"]), p["out"]) for s in self.st for p in s), tuple(self.fin))

    def __eq__(self, other):
        return self.tup() == other.tup()

    def param(self, pname, v, vec):
        """CombinerParameter*: v already floats (a colour from the iv form converted)"""
        if pname == 0x854E:
            n = round_count(v[0])
            ch = n != self.num
            self.num = n
            return ch
        if pname == 0x854F:
            b = 1 if v[0] != 0.0 else 0
            ch = b != self.clamp
            self.clamp = b
            return ch
        if pname in (0x852A, 0x852B):
            c = self.c0 if pname == 0x852A else self.c1
            n = [clampf(f32(x)) for x in v[:4]]
            ch = n != c
            c[:] = n
            return ch
        raise ValueError("pname 0x%04X" % pname)

    def apply(self, body):
        """a call that succeeded; True when it changed the state. None: no state call"""
        t = body.split()
        f = t[0]
        if f in ("CombinerParameterfvNV", "CombinerParameterfNV"):
            pname = val(t[1])
            v = [f32(ffloat(x)) for x in t[2].split(",")]
            return self.param(pname, v + [0.0] * (4 - len(v)), f.endswith("vNV"))
        if f in ("CombinerParameterivNV", "CombinerParameteriNV"):
            pname = val(t[1])
            iv = [int(x) for x in t[2].split(",")]
            if pname in (0x852A, 0x852B):
                v = [int_to_float(x) for x in iv]
            else:
                v = [f32(float(iv[0]))]
            return self.param(pname, v + [0.0] * (4 - len(v)), f.endswith("vNV"))
        if f == "CombinerInputNV":
            st, po, var = val(t[1]) - 0x8550, 0 if val(t[2]) == GL_RGB else 1, val(t[3]) - 0x8523
            new = (val(t[4]), val(t[5]), val(t[6]))
            p = self.st[st][po]
            ch = p["inp"][var] != new
            p["inp"][var] = new
            return ch
        if f == "CombinerOutputNV":
            st, po = val(t[1]) - 0x8550, 0 if val(t[2]) == GL_RGB else 1
            new = (val(t[3]), val(t[4]), val(t[5]), val(t[6]), val(t[7]),
                   1 if val(t[8]) else 0, 1 if val(t[9]) else 0, 1 if val(t[10]) else 0)
            p = self.st[st][po]
            ch = p["out"] != new
            p["out"] = new
            return ch
        if f == "FinalCombinerInputNV":
            var = val(t[1]) - 0x8523
            new = (val(t[2]), val(t[3]), val(t[4]))
            ch = self.fin[var] != new
            self.fin[var] = new
            return ch
        if f in ("Enable", "Disable"):
            b = 1 if f == "Enable" else 0
            ch = b != self.enabled
            self.enabled = b
            return ch
        return None

    def nline(self):
        """the N line's tokens, as the model names them (floats as numbers)"""
        def inp(i):
            return "%s/%s/%s" % (name_r(i[0]), name_e(i[1]), name_e(i[2]))
        d = {"num": str(self.num), "clamp": str(self.clamp), "c0": list(self.c0),
             "c1": list(self.c1)}
        for g in (0, 1):
            for po in (0, 1):
                p = self.st[g][po]
                ab, cd, sm, sc, bi, ad, cdd, mx = p["out"]
                d["s%d%s" % (g, "a" if po else "rgb")] = ";".join(
                    [inp(i) for i in p["inp"]] + [",".join(
                        [name_r(ab), name_r(cd), name_r(sm), name_sb(sc), name_sb(bi),
                         name_b(ad), name_b(cdd), name_b(mx)])])
        d["fin"] = ";".join(inp(i) for i in self.fin)
        return d


def nexp(t):
    """a float's exponent as C99 prints it (at least 2 digits): the ICD's msvcrt
    writes 1e+010 and 2.3283064365386963e-010, the probe's mingw stdio e+10"""
    return re.sub(r"e([+-])0*(\d\d+)", r"e\1\2", t)


def parse_n(body):
    d = {}
    for tok in body.split():
        k, _, v = tok.partition("=")
        d[k] = [ffloat(x) for x in v.split(",")] if k in ("c0", "c1") else v
    return d


def same_n(trace_n, model):
    """'' when the N line is the model's state, else what differs"""
    m = model.nline()
    if set(trace_n) != set(m):
        return "fields %s vs %s" % (sorted(trace_n), sorted(m))
    for k in m:
        if k in ("c0", "c1"):
            a, b = trace_n[k], m[k]
            if len(a) != 4 or any(abs(x - y) > 1e-6 * max(1.0, abs(y)) for x, y in zip(a, b)):
                return "%s %s vs %s" % (k, a, b)
        elif trace_n[k] != m[k]:
            return "%s %s vs %s" % (k, trace_n[k], m[k])
    return ""


TLINE = re.compile(r"^([XCKSNDT]) (\d+) (.*)$")
CBODY = re.compile(r"^(.*) err=(\S+) chg=([01])$")
DBODY = re.compile(
    r"^n=(\d+) nv=([01]) kind=(\S+) var=(\S+) why=(\S+) act=(\S+) key=(\S+) raw=(\S+) "
    r"soft=(\S+) look=(\S+) miss=(\S+) fb=0x([0-9a-f]+) d3=(\d+) mask=(\S{4}) serial=(\d+) "
    r"prims=(\d+) count=(\d+) verts=(\d+)$")
HEADER = re.compile(r"^# retrogl nv10 trace v1 - exe (\S+), RETROGL_NV10=(\S+), at most (\d+) "
                    r"MB \(icdnv10s2/README\.md\)$")


def parse_trace(a):
    """-> (header match, [(tag, seq, body)], problems)"""
    text = read(a + ".trace")
    probs = []
    tl = text.split("\n")
    if tl and tl[-1] == "":
        tl.pop()
    elif tl:
        probs.append("the last line has no newline")
    if not tl:
        return None, [], ["no trace"]
    h = HEADER.match(tl[0])
    if not h:
        probs.append("header %r" % tl[0][:120])
    recs = []
    for i, ln in enumerate(tl[1:]):
        m = TLINE.match(ln)
        if not m:
            probs.append("line %d does not parse: %r" % (i + 2, ln[:120]))
            continue
        recs.append((m.group(1), int(m.group(2)), m.group(3)))
    for i, r in enumerate(recs):
        if r[1] != i:
            probs.append("sequence number %d at record %d" % (r[1], i))
            break
    for i, r in enumerate(recs):
        if r[0] == "T" and i != len(recs) - 1:
            probs.append("a T line that is not the last")
        if r[0] == "C" and not CBODY.match(r[2]):
            probs.append("C body %r" % r[2][:120])
        if r[0] == "D" and not DBODY.match(r[2]):
            probs.append("D body %r" % r[2][:160])
        if r[0] == "N":
            n = parse_n(r[2])
            if set(n) != {"num", "clamp", "c0", "c1", "s0rgb", "s0a", "s1rgb", "s1a", "fin"}:
                probs.append("N body %r" % r[2][:120])
        if r[0] == "S" and not re.search(r" mask=\S{4} .* u0=\S+ .*u1=\S+ ", r[2]):
            probs.append("S body %r" % r[2][:120])
    return h, recs, probs


def dfields(body):
    m = DBODY.match(body)
    g = m.groups()
    return dict(n=int(g[0]), nv=int(g[1]), kind=g[2], var=g[3], why=g[4], act=g[5], key=g[6],
                raw=g[7], soft=g[8], look=g[9], miss=g[10], fb=int(g[11], 16), d3=int(g[12]),
                mask=g[13], serial=int(g[14]), prims=int(g[15]), count=int(g[16]),
                verts=int(g[17]))


def stokens(body):
    d = {}
    for tok in body.split():
        k, _, v = tok.partition("=")
        if k in ("mask", "u0", "u1", "depth", "blend"):
            d[k] = v
    return d


ACTS = ["zero", "drop", "rm", "sw", "hw", "?"]
KINDS = ["falloff", "bump_l", "spec", "amb", "color", "unknown"]
WHYS = ["s2", "form", "unit0", "unit1", "soft"]


def aggregate(dl, arm):
    """the totals the D lines (nv=1) add up to; a D line under combiners whose kind, variant,
    reason or action is not one the ICD names (a draw left unclassified prints why=-) is a
    failure, reported and left out of the sums"""
    t = dict(draws=0, kind={k: 0 for k in KINDS}, var={"modulate": 0, "inverse": 0, "ignore": 0},
             why={w: 0 for w in WHYS}, act={x: 0 for x in ACTS}, nomem=0, unk=[], unk_other=0,
             look=0, miss=0, soft=0, softdrop=0)
    seen = {}
    odd = []
    for d in dl:
        if not d["nv"]:
            continue
        t["draws"] += 1
        if d["kind"] == "-":
            t["nomem"] += 1
            continue
        bad = [f for f, ok in (("kind", d["kind"] in KINDS), ("why", d["why"] in WHYS),
                               ("act", d["act"] in ACTS),
                               ("var", d["kind"] != "color" or d["var"] in t["var"])) if not ok]
        if bad:
            odd.append((d["n"], ", ".join("%s=%s" % (f, d[f]) for f in bad)))
            continue
        t["kind"][d["kind"]] += 1
        if d["kind"] == "color":
            t["var"][d["var"]] += 1
        t["why"][d["why"]] += 1
        t["act"][d["act"]] += 1
        if d["kind"] == "unknown":
            if d["key"] in seen:
                t["unk"][seen[d["key"]]][1] += 1
            elif len(t["unk"]) < 8:
                seen[d["key"]] = len(t["unk"])
                t["unk"].append([d["key"], 1])
            else:
                t["unk_other"] += 1
        if d["soft"] == "1":
            t["soft"] += 1
            if d["act"] == "drop":
                t["softdrop"] += 1
        t["look"], t["miss"] = int(d["look"]), int(d["miss"])
    if odd:
        fail.append("%s: %d D line(s) under combiners with a value the ICD does not name "
                    "(unclassified?), first %s" % (arm, len(odd), odd[:3]))
    return t


TOT2 = re.compile(
    r"nv10 totals: RETROGL_NV10=(\S+) \(S2: classified, drawn by S1's rule - no program on the "
    r"card yet\) - (\d+) draw\(s\) under combiners: falloff (\d+), bump_l (\d+), spec (\d+), "
    r"amb (\d+), color (\d+) \(modulate (\d+), inverse (\d+), ignore (\d+)\), unknown (\d+); "
    r"why: s2 (\d+), form (\d+), unit0 (\d+), unit1 (\d+), soft (\d+); drawn with source alpha "
    r"0 (\d+), dropped (\d+), feedback/select (\d+), to software (\d+) \(must be 0\), other "
    r"(\d+) \(must be 0\), unclassified (\d+); unknown programs \(first 8\): (.*?); "
    r"classifier: (\d+) lookup\(s\), (\d+) miss\(es\); soft (\d+) \(draws with a "
    r"software-fallback bit under combiners, converted, never taken; (\d+) of those dropped; "
    r"(\d+) conversion\(s\)\); S1's counters: (\d+) check\(s\) ending in source alpha 0, (\d+) "
    r"draw\(s\) dropped by S1's colour-mask rule \(they write R, G or B, whatever their kind\), "
    r"(\d+) dropped after a software-fallback bit$", re.M)
# the totals line's fields: 0-27 S2's (27 = fxnv_soft, the conversions), then S1's counters,
# printed again since the S2 review (2026-12-22): fxnv_zero, fxnv_unknown, fxnv_softdrop
T_CONV, T_S1ZERO, T_S1UNK, T_S1SOFTDROP = 27, 28, 29, 30
TOT1 = re.compile(r"nv10 totals: RETROGL_NV10=(\S+) \(S1, no classifier\) - unknown: (\d+) "
                  r"combiner state\(s\) drawn with source alpha 0, (\d+) draw\(s\) dropped "
                  r"\(they write R, G or B\); soft (\d+) \(.*?; (\d+) of those draws dropped\)")


def totals(a):
    ms = TOT2.findall(log[a])
    return ms


def tot_from_agg(t, mode, conv):
    unk = ", ".join("%s x%d" % (h, n) for h, n in t["unk"]) or "none"
    if t["unk_other"]:
        unk += " (+%d draw(s) of later ones)" % t["unk_other"]
    k, v, w, x = t["kind"], t["var"], t["why"], t["act"]
    return (mode, str(t["draws"]), str(k["falloff"]), str(k["bump_l"]), str(k["spec"]),
            str(k["amb"]), str(k["color"]), str(v["modulate"]), str(v["inverse"]),
            str(v["ignore"]), str(k["unknown"]), str(w["s2"]), str(w["form"]), str(w["unit0"]),
            str(w["unit1"]), str(w["soft"]), str(x["zero"]), str(x["drop"]), str(x["rm"]),
            str(x["sw"]), str(x["hw"] + x["?"]), str(t["nomem"]), unk, str(t["look"]),
            str(t["miss"]), str(t["soft"]), str(t["softdrop"]), conv)


def check_totals(a, t, mode, dl_conv_min=None):
    """the 'nv10 totals' line of arm a against the aggregate t of a trace's D lines"""
    ms = totals(a)
    if len(ms) != 1:
        fail.append("%s: %d S2 'nv10 totals' lines" % (a, len(ms)))
        return None
    got = ms[0]
    conv = got[T_CONV]
    want = tot_from_agg(t, mode, conv)
    if got[:T_S1ZERO] != want:
        diff = [(i, g, w) for i, (g, w) in enumerate(zip(got, want)) if g != w]
        fail.append("%s: nv10 totals %s, the trace's D lines add up to %s (first differences "
                    "%s)" % (a, got[:6], want[:6], diff[:4]))
    if int(got[19]) or int(got[20]) or int(got[21]):
        fail.append("%s: totals say software %s / other %s / unclassified %s (must be 0)" % (
            a, got[19], got[20], got[21]))
    if int(conv) > t["soft"] or (dl_conv_min is not None and int(conv) < dl_conv_min):
        fail.append("%s: %s conversion(s), but %d draw(s) soft (at least %s)" % (
            a, conv, t["soft"], dl_conv_min))
    check_s1_counters(a, got, t)
    return got


def check_s1_counters(a, got, t):
    """S1's counters on S2's totals line, against the D lines (fxtris.c): fxRunPipeline counts
    every draw it drops under combiners as fxnv_unknown (S1's colour-mask rule,
    FXD3_WHY_NV_UNKNOWN - whatever the kind) or fxnv_softdrop (dropped after a converted
    software-fallback bit, FXD3_WHY_NV_SOFT), so the two add up to the D lines act=drop and
    the second is the D lines soft=1 act=drop; fxCheckIsInHardware counts each check that
    ends in source alpha 0 (fxnv_zero): at least one where a draw was drawn so, at most one
    per such draw"""
    z, u, sd = int(got[T_S1ZERO]), int(got[T_S1UNK]), int(got[T_S1SOFTDROP])
    drops, zeros = t["act"]["drop"], t["act"]["zero"]
    if u + sd != drops or sd != t["softdrop"] or not min(1, zeros) <= z <= zeros:
        fail.append("%s: S1's counters zero %d, dropped by the colour-mask rule %d, soft drops "
                    "%d - the D lines: %d dropped (%d soft), %d drawn with source alpha 0" % (
                        a, z, u, sd, drops, t["softdrop"], zeros))
        return False
    return True


# the fallback bits only the texture rules raise (fxdrv.h): S1 drew an NV draw before those
# rules, S2 runs them with the seven exemptions (design section 5.4), so a bit among these is a
# conversion in S2 alone
TEXTURE_BITS = 0x1 | 0x40 | 0x80 | 0x400   # TEXTURE_MAP, TEXTURE_ENV, TEXTURE_BORDER, TEXTURE_MULTI


def s1_line_equals(a, got, b, s1_conv=None):
    """S1's counters on S2's line in arm a = S1's own DLL's line in arm b (the same probe): zero,
    dropped and soft drops; S1's soft = S2's conversions (fxnv_soft), less those S1 never made
    (s1_conv: what S1's soft must read, when the probe has such draws)"""
    t1 = TOT1.findall(log[b])
    mine = (got[0], got[T_S1ZERO], got[T_S1UNK],
            got[T_CONV] if s1_conv is None else str(s1_conv), got[T_S1SOFTDROP])
    if len(t1) != 1 or tuple(t1[0]) != mine:
        fail.append("%s: S1's counters on S2's line %s (S2's conversions %s), S1's DLL in %s "
                    "says %s" % (a, mine, got[T_CONV], b, t1))
        return None
    return mine


def walk_d_groups(recs):
    """D lines grouped by draw: no C/K line between, the same decision"""
    groups, cur, last = [], None, None
    for tag, _, body in recs:
        if tag in ("C", "K"):
            cur, last = None, None
            continue
        if tag != "D":
            continue
        d = dfields(body)
        dec = (d["nv"], d["kind"], d["var"], d["why"], d["act"], d["raw"], d["soft"], d["fb"],
               d["d3"], d["mask"], d["serial"])
        if cur is None or dec != last:
            cur = []
            groups.append(cur)
        cur.append(d)
        last = dec
    return groups


def serial_and_n_checks(a, recs, model_from_trace=True):
    """the serial moves only with chg=1 lines; with the model driven by the trace alone,
    each chg flag and each N line is the model's (until a PopAttrib, whose pushed state
    the trace does not hold)"""
    model, chg, last_serial, last_n, valid, pend_n = NV(), 0, None, None, True, None
    nprob = 0
    for tag, _, body in recs:
        if tag == "C":
            m = CBODY.match(body)
            b, e, c = m.group(1), m.group(2), int(m.group(3))
            chg += c
            if b == "PopAttrib":
                valid = False
                continue
            if not valid:
                continue
            if e == "GL_NO_ERROR" or (e == "?" and c):
                ch = model.apply(b)
                if ch is not None and bool(ch) != bool(c):
                    fail.append("%s: the model says chg=%d for %r, the trace %d" % (
                        a, ch, body[:100], c))
                    nprob += 1
            elif c:
                fail.append("%s: a failed call changed the state: %r" % (a, body[:100]))
        elif tag == "N":
            pend_n = parse_n(body)
        elif tag == "D":
            d = dfields(body)
            if last_serial is not None and d["serial"] - last_serial != chg:
                fail.append("%s: D n=%d serial %d, %d after the last D, but %d chg=1 line(s) "
                            "between" % (a, d["n"], d["serial"], last_serial, chg))
                nprob += 1
            last_serial, chg = d["serial"], 0
            if d["nv"] and valid:
                if model.enabled != 1:
                    fail.append("%s: D n=%d under combiners, the model says disabled" % (a, d["n"]))
                need = last_n is None or model != last_n
                if need != (pend_n is not None):
                    fail.append("%s: D n=%d: an N line %s, the model says %s" % (
                        a, d["n"], "written" if pend_n else "missing",
                        "needed" if need else "not needed"))
                    nprob += 1
                if pend_n is not None:
                    why = same_n(pend_n, model)
                    if why:
                        fail.append("%s: N before D n=%d is not the model's state: %s" % (
                            a, d["n"], why))
                        nprob += 1
                    last_n = model.copy()
            elif not d["nv"] and pend_n is not None:
                fail.append("%s: an N line before D n=%d, not under combiners" % (a, d["n"]))
            pend_n = None
        if nprob > 20:
            fail.append("%s: (more problems not listed)" % a)
            break


# ---- ut: unset + RETROGL_NV10_TRACE: nothing installed, nothing written ----
if (out / "ut.trace").exists():
    fail.append("ut: RETROGL_NV10 unset, yet a trace file was written")
if "RETROGL_NV10_TRACE" in log["ut"]:
    fail.append("ut: RETROGL_NV10 unset, yet C:\\retrogl.log mentions RETROGL_NV10_TRACE")
else:
    lines.append("ut      RETROGL_NV10 unset + RETROGL_NV10_TRACE: no trace file, no log line, "
                 "the streams are u's")

# ---- ft: S1's probe, traced: the 17 draws under combiners ----
FT_EXPECT = [
    ("amb", "-", "s2", "zero", "0x0", "0"),
    ("color", "modulate", "s2", "drop", "0x0", "0"),     # P3 after A
    ("falloff", "-", "s2", "zero", "0x0", "0"),
    ("bump_l", "-", "s2", "zero", "0x0", "0"),
    ("color", "modulate", "s2", "drop", "0x0", "0"),
    ("color", "inverse", "s2", "drop", "0x0", "0"),
    ("color", "ignore", "s2", "drop", "0x0", "0"),
    ("spec", "-", "s2", "zero", "0x0", "0"),
    ("color", "modulate", "s2", "drop", "0x0", "0"),     # P5
    ("falloff", "-", "s2", "zero", "0x0", "0"),          # the translucent list
    ("bump_l", "-", "s2", "zero", "0x0", "0"),
    ("color", "modulate", "s2", "drop", "0x0", "0"),
    ("spec", "-", "s2", "zero", "0x0", "0"),
    ("color", "modulate", "s2", "drop", "0x0", "0"),
    ("falloff", "-", "soft", "zero", "0x2", "1"),        # both buffers, alpha only: converted
    ("unknown", "-", "form", "drop", "0x0", "0"),        # P3 ignore under rgba
    ("unknown", "-", "form", "rm", "0x10", "0"),         # feedback: final alpha 0, no form
]
h, recs, probs = parse_trace("ft")
for p in probs:
    fail.append("ft trace: %s" % p)
if h and (h.group(1) != "nv10_probe.exe" or h.group(2) != "flat" or h.group(3) != "256"):
    fail.append("ft trace header: %s" % h.group(0))
if recs:
    if recs[0][:1] != ("X",) or recs[0][2] != "install context 0 advertised 1":
        fail.append("ft trace: first record %s" % (recs[0],))
    if recs[-1][0] != "X" or recs[-1][2] != "destroy context 0":
        fail.append("ft trace: last record %s" % (recs[-1],))
    groups = [g for g in walk_d_groups(recs) if g[0]["nv"]]
    got = [(g[0]["kind"], g[0]["var"], g[0]["why"], g[0]["act"], g[0]["raw"], g[0]["soft"])
           for g in groups]
    if got != FT_EXPECT:
        fail.append("ft: the draws under combiners were classified %s, expected %s" % (
            got, FT_EXPECT))
    else:
        lines.append("ft      the 17 draws under combiners of S1's probe: kind, reason, action "
                     "and bits as expected (%d D lines)" % sum(len(g) for g in groups))
    serial_and_n_checks("ft", recs)
    dl = [dfields(b) for t, _, b in recs if t == "D"]
    for d in dl:
        if d["nv"] and d["act"] in ("hw", "?", "sw"):
            fail.append("ft: D n=%d under combiners act=%s" % (d["n"], d["act"]))
    ft_tot = check_totals("ft", aggregate(dl, "ft"), "flat", dl_conv_min=1)
    if ft_tot:
        lines.append("ft      nv10 totals = the trace's D lines: %s draws, %s lookups, %s misses, "
                     "soft %s, %s conversion(s)" % (ft_tot[1], ft_tot[23], ft_tot[24], ft_tot[25],
                                                   ft_tot[27]))
        for a in ADV:
            if a in ("ft", "s1f"):
                continue
            ms = totals(a)
            if len(ms) != 1 or ms[0][1:] != ft_tot[1:] or ms[0][0] != MODE[a]:
                fail.append("%s: nv10 totals %s, not ft's (the same draws)" % (
                    a, ms[0][:8] if ms else ms))
        lines.append("f n1 non nratio nfold nnospec: nv10 totals equal ft's, field for field")
t1 = TOT1.findall(log["s1f"])
if len(t1) != 1 or (t1[0][0], int(t1[0][1]), int(t1[0][2]), int(t1[0][3]), int(t1[0][4])) \
        != ("flat", 8, 8, 1, 0):
    fail.append("s1f: S1's totals line %s, not (flat, 8, 8, 1, 0)" % t1)
ms = totals("f")
if len(ms) == 1:
    same1 = s1_line_equals("f", ms[0], "s1f")
    if same1:
        lines.append("f       S1's counters on S2's totals line = S1's DLL's own line (s1f): "
                     "zero %s, dropped %s, soft %s, soft drops %s" % same1[1:])

# ---- fot: installed, not advertised, traced ----
h, recs, probs = parse_trace("fot")
for p in probs:
    fail.append("fot trace: %s" % p)
if recs:
    if recs[0][2] != "install context 0 advertised 0":
        fail.append("fot trace: first record %s" % (recs[0],))
    cl = [CBODY.match(b).groups() for t, _, b in recs if t == "C"]
    nv = [c for c in cl if c[0].split()[0].endswith("NV")]       # the 13 entry points
    if len(nv) != 13 or any(c[1] != "GL_INVALID_OPERATION" or c[2] != "0" for c in nv):
        fail.append("fot: %d NV calls traced, not 13 x INVALID_OPERATION chg=0: %s" % (
            len(nv), [c for c in nv if c[1] != "GL_INVALID_OPERATION"][:3]))
    rest = [c for c in cl if c not in nv]
    if any(c[1] != "GL_INVALID_ENUM" or c[2] != "0" for c in rest) or len(rest) != 9:
        fail.append("fot: the GL 1.1 calls traced: %s" % rest)
    if any(t == "N" for t, _, _ in recs) or any(dfields(b)["nv"] for t, _, b in recs if t == "D"):
        fail.append("fot: an N line or a draw under combiners, not advertised")
    if TOT2.search(log["fot"]):
        fail.append("fot: a totals line, nothing advertised")
    lines.append("fot     installed, not advertised, traced: the 13 entry points (INVALID_OPERATION) "
                 "and the 9 GL 1.1 calls (INVALID_ENUM) listed, %d draws, none under combiners" % (
                     sum(1 for t, _, _ in recs if t == "D")))

# ---- the ICD's own lines (S1's probe) ----
NVLINE = re.compile(r"nv10: mode (\S+)( \[unknown value: 0 applies\])?, scope (\S+) "
                    r"\((in|not in) RETROGL_EMULATE's scope\) - (.*) \(fxnv10\.h\)$", re.M)
WHY = {"u": "not advertised, none", "n0": "not advertised, none", "noff": "not advertised, none",
       "nbad": "not advertised, none", "uo": "not advertised, none", "ut": "not advertised, none",
       "uc": "not advertised, none", "ud": "not advertised, none", "u3": "not advertised, none",
       "fo": "(out of scope)", "fot": "(out of scope)", "fc": "(cube maps are not",
       "fd": "(DOT3 is not", "f3": "(DOT3 is not", "s2ot": "(out of scope)",
       "s2u": "not advertised, none"}
for a in P1 + [x for x in P2 if x != "s2r"]:
    ms = NVLINE.findall(log[a])
    if len(ms) != 1:
        fail.append("%s: %d 'nv10: mode' lines in C:\\retrogl.log" % (a, len(ms)))
        continue
    mode, unk, exe, scope, text = ms[0]
    want = MODE.get(a, "flat" if a in P2 and a != "s2u" else "0")
    inscope = a not in ("uo", "fo", "fot", "s2ot")
    wexe = "nv10s2_probe.exe" if a in P2 else "nv10_probe.exe"
    if mode != want or exe != wexe or (scope == "in") != inscope or bool(unk) != (a == "nbad"):
        fail.append("%s: nv10 line says mode %s%s, exe %s, scope %s" % (a, mode, unk, exe, scope))
    if (a in ADV or a in P2ADV) and not text.startswith("GL_NV_register_combiners ADVERTISED"):
        fail.append("%s: nv10 line: %s" % (a, text))
    if a in ADV and a != "s1f" or a in P2ADV and a != "s2s1":
        if "S2: every draw under combiners is classified and counted" not in text:
            fail.append("%s: nv10 line is not S2's: %s" % (a, text[:120]))
    if a in WHY and WHY[a] not in text:
        fail.append("%s: nv10 line '%s' does not say '%s'" % (a, text, WHY[a]))
    if a not in ADV and a not in P2ADV and (TOT2.search(log[a]) or TOT1.search(log[a])):
        fail.append("%s: an 'nv10 totals' line, but nothing was advertised" % a)
    caps = re.search(r"caps: (.*)$", log[a], re.M)
    if not caps or "RETROGL_NV10=0" not in caps.group(1):
        fail.append("%s: the caps line has no RETROGL_NV10 marker" % a)
for a in REFS + ["s2r"]:
    if re.search(r"^nv10", log[a], re.M) or NVLINE.search(log[a]) or TOT2.search(log[a]) \
            or TOT1.search(log[a]) or "RETROGL_NV10" in log[a]:
        fail.append("%s: ICD 0.1.105 wrote an nv10 line or marker" % a)


def norm(t, cand):
    res = []
    for ln in t.splitlines():
        if cand and ln.startswith(("nv10: mode", "nv10 totals")):
            continue
        ln = re.sub(r"\bpid=\d+", "pid=N", ln)
        ln = re.sub(r"\b(hWnd|win|ctx)=[0-9a-fA-F]+", r"\1=X", ln)
        ln = re.sub(r" RETROGL_(?:CAP|DEFAULT):RETROGL_NV10=\S+", "", ln)
        res.append(ln)
    return res


for c, r in (("u", "r"), ("uo", "ro"), ("u3", "r3"), ("u", "rf"), ("s2u", "s2r")):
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
x, y = norm(log["ut"], True), norm(log["u"], True)
if x != y:
    fail.append("ut vs u: C:\\retrogl.log differs")

# ============================================================================
# 3. the S2 probe (tools/nv10s2_probe.c)
# ============================================================================
DRAWRE = re.compile(r"^DRAW nv=([01]) act=(\S+) kind=(\S+) var=(\S+) why=(\S+) raw=0x([0-9a-f]+) "
                    r"soft=(\d) mask=(\S{4}) u0=(\S+) u1=(\S+) nd0=(\d+) gd=(\d+) gv=(\d+) "
                    r"lk=(\d+) lr=(\d+) \| (.*)$")


def probe_events(a):
    ev = []
    sect = "A"
    pending_list = None
    for ln in o[a].splitlines():
        if ln.startswith("FRAME "):
            sect = "F" + ln.split()[1]
        elif ln == "CASES":
            sect = "cases"
        elif ln.startswith("CHECKS ") or ln.startswith("NVOFF "):
            sect = "tail"
        if ln.startswith("CALL "):
            body, _, err = ln[5:].rpartition(" err=")
            ev.append(("C", body, err, sect))
        elif ln.startswith("LIST "):
            m = re.match(r"^LIST (\d+) n=(\d+) err=(\S+)$", ln)
            pending_list = ["L", int(m.group(2)), m.group(3), []]
            ev.append(pending_list)
        elif ln.startswith("CALLL "):
            body, _, err = ln[6:].rpartition(" err=")
            pending_list[3].append(body)
        elif ln.startswith("CALLP "):
            ev.append(("P", ln.split("err=")[1]))
        elif ln.startswith("PUSH "):
            ev.append(("U", int(ln.split()[1], 16)))
        elif ln.startswith("CLEAR "):
            ev.append(("K", int(ln.split()[1], 16)))
        elif ln.startswith("DRAW "):
            m = DRAWRE.match(ln)
            if not m:
                fail.append("%s: DRAW line does not parse: %s" % (a, ln[:160]))
                continue
            g = m.groups()
            ev.append(("D", dict(nv=int(g[0]), act=g[1], kind=g[2], var=g[3], why=g[4],
                                 raw=int(g[5], 16), soft=g[6], mask=g[7], u0=g[8], u1=g[9],
                                 nd0=int(g[10]), gd=int(g[11]), gv=int(g[12]), lk=int(g[13]),
                                 lr=int(g[14]), label=g[15], sect=sect)))
    return ev


D3 = {"zero": 5, "drop": 2, "rm": 0}


def align(a):
    """the trace against the calls the probe made: every C and K line is one of the
    probe's calls in order, with its arguments and error; every chg flag and N line is
    the model's; each DRAW's D lines say what was expected"""
    h, recs, probs = parse_trace(a)
    for p in probs:
        fail.append("%s trace: %s" % (a, p))
    if not recs:
        fail.append("%s: no trace" % a)
        return None
    ev = probe_events(a)
    nf0 = len(fail)
    model, stack = NV(), []
    ti = 0
    cur_s, last_n, chg_since, last_serial = None, None, 0, None
    last_cls, cache, cnext, keykind = None, [], 0, {}
    dlines, ncalls, ndraws = [], 0, 0
    sect_miss, sect_keys, sect_look = {}, {}, {}
    softdraws = 0

    def err(msg):
        fail.append("%s: %s" % (a, msg))

    def nxt():
        nonlocal ti
        while ti < len(recs) and recs[ti][0] == "X":
            ti += 1
        if ti >= len(recs):
            return None
        r = recs[ti]
        ti += 1
        return r

    def peek():
        j = ti
        while j < len(recs) and recs[j][0] == "X":
            j += 1
        return recs[j] if j < len(recs) else None

    def take_c(body, e):
        nonlocal chg_since
        r = nxt()
        if r is None or r[0] != "C":
            err("probe call %r: trace has %s" % (body[:90], r and r[:1] + (r[2][:90],)))
            return None
        m = CBODY.match(r[2])
        if not m or nexp(m.group(1)) != nexp(body) or (e is not None and m.group(2) != e):
            err("probe call %r err=%s, trace C %d: %r" % (body[:100], e, r[1], r[2][:120]))
            return None
        chg_since += int(m.group(3))
        return m.group(2), int(m.group(3)), r[1]

    for x in ev:
        if len(fail) - nf0 > 25:
            err("(more problems not listed)")
            break
        if x[0] == "C":
            _, body, e, sect = x
            got = take_c(body, e)
            if got is None:
                continue
            ncalls += 1
            ch = model.apply(body) if e == "GL_NO_ERROR" else False
            if ch is not None and bool(ch) != bool(got[1]):
                err("C %d %r: chg=%d, the model says %d" % (got[2], body[:90], got[1], ch))
        elif x[0] == "L":
            _, n, e, bodies = x
            if len(bodies) != n:
                err("LIST of %d calls printed %d" % (n, len(bodies)))
            state = "ok"
            for b in bodies:
                got = take_c(b, None)
                if got is None:
                    continue
                ncalls += 1
                te, c = got[0], got[1]
                if e == "GL_NO_ERROR":
                    if te != "GL_NO_ERROR":
                        err("list call %r err=%s, the list raised nothing" % (b[:80], te))
                    ch = model.apply(b)
                elif state == "ok" and te == "GL_NO_ERROR":
                    ch = model.apply(b)
                elif state == "ok" and te == e:
                    state, ch = "after", False
                elif state == "after" and te == "?":
                    ch = model.apply(b) if c else False
                else:
                    err("list call %r err=%s in a list that raised %s" % (b[:80], te, e))
                    ch = False
                if ch is not None and bool(ch) != bool(c):
                    err("list call %r: chg=%d, the model says %d" % (b[:80], c, ch))
            if e != "GL_NO_ERROR" and state != "after":
                err("a list that raised %s: no call in the trace raised it" % e)
        elif x[0] == "U":
            stack.append((x[1], model.copy()))
        elif x[0] == "P":
            e = x[1]
            new = model.copy()
            if stack:
                mask, saved = stack.pop()
                if e == "GL_NO_ERROR":
                    if mask & TEXTURE_BIT:
                        new = saved.copy()
                    if mask & ENABLE_BIT:
                        new.enabled = saved.enabled
            if new != model:
                got = take_c("PopAttrib", e)
                if got is not None:
                    ncalls += 1
                    if got[1] != 1:
                        err("PopAttrib written with chg=0")
                model = new
        elif x[0] == "K":
            r = nxt()
            if r is None or r[0] != "K" or r[2] != "Clear 0x%x" % x[1]:
                err("probe glClear 0x%x, trace %s" % (x[1], r))
            else:
                ncalls += 1
        elif x[0] == "D":
            X = x[1]
            ndraws += 1
            nd = 0
            pend_n = None
            while True:
                r = peek()
                if r is None or r[0] not in ("S", "N", "D"):
                    break
                r = nxt()
                if r[0] == "S":
                    cur_s = stokens(r[2])
                    continue
                if r[0] == "N":
                    pend_n = parse_n(r[2])
                    continue
                d = dfields(r[2])
                nd += 1
                dlines.append(d)
                lab = "D %d (%s)" % (d["n"], X["label"])
                if last_serial is not None and d["serial"] - last_serial != chg_since:
                    err("%s: serial %d, %d after the last D, but %d chg=1 line(s) between" % (
                        lab, d["serial"], last_serial, chg_since))
                last_serial, chg_since = d["serial"], 0
                if d["nv"] != X["nv"] or model.enabled != d["nv"]:
                    err("%s: nv=%d, expected %d (the model says enabled=%d)" % (
                        lab, d["nv"], X["nv"], model.enabled))
                if d["mask"] != X["mask"]:
                    err("%s: mask %s, expected %s" % (lab, d["mask"], X["mask"]))
                if cur_s is None or (cur_s.get("mask"), cur_s.get("u0"), cur_s.get("u1")) \
                        != (X["mask"], X["u0"], X["u1"]):
                    err("%s: the S line in force says mask=%s u0=%s u1=%s, expected %s %s %s" % (
                        lab, cur_s and cur_s.get("mask"), cur_s and cur_s.get("u0"),
                        cur_s and cur_s.get("u1"), X["mask"], X["u0"], X["u1"]))
                if d["act"] != X["act"]:
                    err("%s: act=%s, expected %s" % (lab, d["act"], X["act"]))
                if d["nv"]:
                    want = (X["kind"], X["var"], X["why"], "0x%x" % X["raw"], X["soft"])
                    have = (d["kind"], d["var"], d["why"], d["raw"], d["soft"])
                    if have != want:
                        err("%s: kind/var/why/raw/soft %s, expected %s" % (lab, have, want))
                    if d["d3"] != D3.get(X["act"], -1):
                        err("%s: d3=%d for act %s" % (lab, d["d3"], X["act"]))
                    if d["fb"] != (0x10 if X["act"] == "rm" else 0):
                        err("%s: fb=0x%x" % (lab, d["fb"]))
                    need = last_n is None or model != last_n
                    if need != (pend_n is not None):
                        err("%s: an N line %s, the model says %s" % (
                            lab, "written" if pend_n else "missing",
                            "needed" if need else "not needed"))
                    if pend_n is not None:
                        why = same_n(pend_n, model)
                        if why:
                            err("%s: the N line is not the model's state: %s" % (lab, why))
                        last_n = model.copy()
                    # the classifier: a lookup when the serial or the mask moved since the
                    # last decision; a miss when the key is not in the 8-entry cache
                    look, miss = int(d["look"]), int(d["miss"])
                    pl, pm = (sect_look.get("_l", 0), sect_look.get("_m", 0))
                    dl, dm = look - pl, miss - pm
                    sect_look["_l"], sect_look["_m"] = look, miss
                    cls = (d["serial"], d["mask"])
                    if dl not in (0, 1) or dl != (cls != last_cls):
                        err("%s: %d lookup(s) since the last D, expected %d" % (
                            lab, dl, int(cls != last_cls)))
                    last_cls = cls
                    if dl:
                        hit = d["key"] in cache
                        if dm != (0 if hit else 1):
                            err("%s: key %s %s, the cache says %s" % (
                                lab, d["key"], "missed" if dm else "hit", "hit" if hit else "miss"))
                        if not hit:
                            if len(cache) < 8:
                                cache.append(d["key"])
                            else:
                                cache[cnext] = d["key"]
                            cnext = (cnext + 1) % 8
                        sect_miss[X["sect"]] = sect_miss.get(X["sect"], 0) + dm
                        sect_keys.setdefault(X["sect"], set()).add(d["key"])
                    elif dm:
                        err("%s: a miss without a lookup" % lab)
                    kk = (d["kind"], d["var"])
                    if keykind.setdefault(d["key"], kk) != kk:
                        err("%s: key %s was %s, now %s" % (lab, d["key"], keykind[d["key"]], kk))
                else:
                    if pend_n is not None:
                        err("%s: an N line, not under combiners" % lab)
                    if d["fb"] != (0x20 if X["act"] == "sw" else 0):
                        err("%s: fb=0x%x" % (lab, d["fb"]))
                pend_n = None
            if nd == 0:
                err("DRAW '%s': no D line" % X["label"])
            if X["soft"] == "1":
                softdraws += 1
    rest = [r for r in recs[ti:] if r[0] != "X"]
    if rest:
        err("%d trace record(s) after the probe's last call, first %s" % (len(rest), rest[0][:2]))
    return dict(dl=dlines, ncalls=ncalls, ndraws=ndraws, sect_miss=sect_miss,
                sect_keys=sect_keys, softdraws=softdraws, recs=recs, header=h)


def draws_of(a):
    return [x[1] for x in probe_events(a) if x[0] == "D"]


def check_glide(a):
    """each DRAW's Glide draws and LFB use, from the recorder"""
    ds = draws_of(a)
    for X in ds:
        rows = dump[a][X["nd0"]:X["nd0"] + X["gd"]]
        lab = "%s: '%s'" % (a, X["label"])
        if X["act"] == "zero":
            if X["gd"] <= 0:
                fail.append("%s drawn with source alpha 0, but no Glide draw" % lab)
            elif len(rows) != X["gd"] or not all(ZERO_A in r and ZERO_C in r and ALPHA_ONLY in r
                                                 for r in rows):
                fail.append("%s: not drawn with source alpha 0 and alpha writes only" % lab)
        elif X["act"] in ("drop", "rm") and X["gd"]:
            fail.append("%s (%s) added %d Glide draw(s)" % (lab, X["act"], X["gd"]))
        elif X["act"] == "hw" and X["gd"] <= 0:
            fail.append("%s: not drawn" % lab)
        if X["act"] == "sw":
            if X["gd"] or X["lk"] <= 0 or X["lr"] <= 0:
                fail.append("%s: the LFB control drew gd=%d lk=%d lr=%d (a software span must "
                            "lock and read the LFB)" % (lab, X["gd"], X["lk"], X["lr"]))
        elif X["lk"] or X["lr"]:
            fail.append("%s: LFB locks %d, reads %d - a software span" % (lab, X["lk"], X["lr"]))
    return ds


S2_LABELS = ["S2 unknown alpha, cube on unit 1, MODULATE", "S2 unknown alpha, cube on unit 1, REPLACE",
             "S2 unknown alpha, cube on unit 1, ADD", "S2 unknown rgb, cube on unit 1, ADD",
             "S2 falloff, cube on unit 0", "S2 falloff, unserved COMBINE on unit 0",
             "S2 falloff, bordered texture", "S2 falloff, front and back",
             "S2 colour, front and back", "S2 falloff, feedback", "S2 falloff program, rgba mask",
             "S2 bump.L, 2D texture on unit 1", "S2 colour, two-sided stencil"]
for a in P2:
    chk = re.findall(r"^CHECK (.+?) (ok|FAIL) (.*)$", o[a], re.M)
    bad = [c for c in chk if c[1] != "ok"]
    if a in P2ADV:
        if field(a, "NVEXT") != "1":
            fail.append("%s: not advertised" % a)
        if field(a, "SAFE") != ADV_SAFE:
            fail.append("%s: SAFE %s" % (a, field(a, "SAFE")))
        for t in ("ERR frames", "ERR cases"):
            if field(a, t) != "0":
                fail.append("%s: %s = %s" % (a, t, field(a, t)))
        seqs = re.findall(r"^SEQ (.+?) err=(\S+)$", o[a], re.M)
        if not seqs or any(e != "0" for _, e in seqs):
            fail.append("%s: SEQ lines %s" % (a, [s for s in seqs if s[1] != "0"] or "none"))
        if len(chk) != 65 or bad or field(a, "CHECKS") != "%d failed 0" % len(chk):
            fail.append("%s: %d CHECKs (65 expected), failed: %s" % (a, len(chk), bad))
        labels = [X["label"] for X in draws_of(a)]
        if [l for l in labels if l.startswith("S2 ")] != S2_LABELS:
            fail.append("%s: the S2 cases did not all run" % a)
    if field(a, "ICD") and "lfb counted" not in field(a, "ICD"):
        fail.append("%s: the recorder's LFB counters were not found" % a)
    check_glide(a)

# ---- s2t: the trace lists exactly the calls the probe made ----
r = align("s2t")
if r:
    h = r["header"]
    if not h or h.group(1) != "nv10s2_probe.exe" or h.group(2) != "flat" or h.group(3) != "256":
        fail.append("s2t: trace header %s" % (h and h.group(0)))
    if r["recs"][0][2] != "install context 0 advertised 1" or r["recs"][-1][2] != "destroy context 0":
        fail.append("s2t: install/destroy records %s %s" % (r["recs"][0], r["recs"][-1]))
    sm, sk = r["sect_miss"], r["sect_keys"]
    if sm.get("F0") != 7 or len(sk.get("F0", ())) != 7 or sm.get("F1", 0) != 0:
        fail.append("s2t: classifier misses frame 0 %s (keys %d), frame 1 %s - expected 7, 7, 0" % (
            sm.get("F0"), len(sk.get("F0", ())), sm.get("F1")))
    agg = aggregate(r["dl"], "s2t")
    s2t_tot = check_totals("s2t", agg, "flat", dl_conv_min=r["softdraws"])
    if s2t_tot:
        lines.append("s2t     the trace = the probe's calls: %d calls (C and K lines, each with its "
                     "arguments, error and chg flag), %d draws (%d D lines, each the expected kind, "
                     "reason, action, bits and units, every N line the model's state); classifier "
                     "%s lookups, %s misses (frame 0: 7 misses over 7 keys, frame 1: none); nv10 "
                     "totals = the D lines" % (r["ncalls"], r["ndraws"], len(r["dl"]),
                                               s2t_tot[23], s2t_tot[24]))
        if int(s2t_tot[T_CONV]) != r["softdraws"]:
            fail.append("s2t: %s conversion(s), %d soft draw(s)" % (s2t_tot[T_CONV], r["softdraws"]))
        # every counter of the totals line is exercised: each kind, colour variant, reason and
        # action under combiners at least once (sw and other: never - they must read 0)
        zero = sorted(["kind " + k for k in KINDS if not agg["kind"][k]]
                      + ["variant " + v for v in agg["var"] if not agg["var"][v]]
                      + ["why " + w for w in WHYS if not agg["why"][w]]
                      + ["act " + x for x in ("zero", "drop", "rm") if not agg["act"][x]]
                      + (["soft drop"] if not agg["softdrop"] else [])
                      + ["S1's " + n for n, i in (("zero", T_S1ZERO), ("unknown", T_S1UNK),
                                                  ("softdrop", T_S1SOFTDROP))
                         if not int(s2t_tot[i])])
        if zero or agg["act"]["sw"] or agg["act"].get("?", 0) or agg["nomem"]:
            fail.append("s2t: counters not exercised %s, or sw/other/unclassified non-zero %s" % (
                zero, (agg["act"]["sw"], agg["act"].get("?", 0), agg["nomem"])))
        else:
            lines.append("s2t     every kind (%s), colour variant, reason (%s) and action under "
                         "combiners (zero, drop, rm) drawn at least once, a soft drop too; to "
                         "software 0; S1's counters on the totals line = the D lines: zero %s "
                         "(%d draws so drawn), dropped by the colour-mask rule %s + soft drops %s "
                         "= %d dropped" % (", ".join(KINDS), ", ".join(WHYS), s2t_tot[T_S1ZERO],
                                           agg["act"]["zero"], s2t_tot[T_S1UNK],
                                           s2t_tot[T_S1SOFTDROP], agg["act"]["drop"]))
        for a in ("s2", "s2bad"):
            ms = totals(a)
            if len(ms) != 1 or ms[0] != s2t_tot:
                fail.append("%s: nv10 totals %s, not s2t's" % (a, ms[0][:6] if ms else ms))
        soft_x = [X for X in draws_of("s2t") if X["nv"] and X["soft"] == "1"]
        s1_conv = sum(1 for X in soft_x if X["raw"] & ~TEXTURE_BITS)
        same1 = s1_line_equals("s2t", s2t_tot, "s2s1", s1_conv=s1_conv)
        if same1:
            lines.append("s2t     S1's counters on S2's totals line = S1's DLL's own line on the "
                         "S2 probe (s2s1): zero %s, dropped %s, soft drops %s; soft %s = S2's %s "
                         "conversions less the %d only S2's texture rules raise (bits %s)" % (
                             same1[1], same1[2], same1[4], same1[3], s2t_tot[T_CONV],
                             len(soft_x) - s1_conv,
                             ", ".join("0x%x" % X["raw"] for X in soft_x
                                       if not X["raw"] & ~TEXTURE_BITS) or "none"))
    # K is every glClear, whatever its mask (S2 review, 2026-12-22): each frame clears the
    # stencil alone once, as DOOM 3 does before a shadowed light (research r01 section 3), so a
    # K line is no frame mark; a view starts at a clear with the depth bit
    ks = [int(b.split()[1], 16) for t_, _, b in r["recs"] if t_ == "K"]
    nfr = len(re.findall(r"^FRAME \d+$", o["s2t"], re.M))
    so = [k for k in ks if not k & 0x4100]
    views = [k for k in ks if k & 0x100]
    if nfr < 1 or so != [0x400] * nfr or len(views) != nfr + 1:
        fail.append("s2t: K masks %s over %d frame(s): expected one stencil-only 0x400 per frame "
                    "and a depth clear per frame plus the setup's" % (
                        ["0x%x" % k for k in ks], nfr))
    else:
        lines.append("s2t     %d K lines, one per glClear whatever its mask: %d stencil-only "
                     "(0x400, one per frame - a K line is no frame mark), %d with the depth bit "
                     "(the setup's and one per frame: where a view starts)" % (
                         len(ks), len(so), len(views)))
r = align("s2ot")
if r:
    if r["recs"][0][2] != "install context 0 advertised 0":
        fail.append("s2ot: install record %s" % (r["recs"][0],))
    if any(d["nv"] for d in r["dl"]):
        fail.append("s2ot: a draw under combiners, not advertised")
    if TOT2.search(log["s2ot"]):
        fail.append("s2ot: a totals line, nothing advertised")
    lines.append("s2ot    installed, not advertised: the trace = the probe's calls (%d, every "
                 "entry point INVALID_OPERATION), %d draws, none under combiners" % (
                     r["ncalls"], r["ndraws"]))


def same_draws(a, b, fields=("nv", "act", "kind", "var", "why", "raw", "soft", "mask", "u0",
                             "u1", "nd0", "gd", "gv", "lk", "lr", "label")):
    da, db = draws_of(a), draws_of(b)
    if [[x[f] for f in fields] for x in da] != [[x[f] for f in fields] for x in db]:
        fail.append("%s vs %s: the DRAW lines differ" % (a, b))
        return False
    lines.append("same %-7s %-7s: %d DRAW lines (Glide draws, vertices, LFB use)" % (a, b, len(da)))
    return True


for a, b, what in (("s2", "s2t", " (tracing changes nothing)"),
                   ("s2s1", "s2", " (S1's DLL: S2 draws nothing new)"),
                   ("s2bad", "s2", " (an unopenable trace changes nothing)")):
    same_streams(a, b, what=what)
    same_draws(a, b)
same_draws("s2u", "s2r")
if not any(X["act"] == "sw" and X["lk"] > 0 for X in draws_of("s2u")):
    fail.append("s2u: the LFB control drew no software span - the LFB counters prove nothing")

# ---- s2bad and s2cap ----
bad = re.findall(r"nv10: RETROGL_NV10_TRACE=(\S+) could not be opened for writing - NO TRACE",
                 log["s2bad"])
if bad != ["Z:\\w\\nodir\\s2bad.trace"] or list(out.glob("*.trace")) and (out / "s2bad.trace").exists():
    fail.append("s2bad: %s" % bad)
else:
    lines.append("s2bad   RETROGL_NV10_TRACE=%s: 'could not be opened for writing - NO TRACE', the "
                 "streams and totals are s2's" % bad[0])
h, recs, probs = parse_trace("s2cap")
for p in probs:
    fail.append("s2cap trace: %s" % p)
size = (out / "s2cap.trace").stat().st_size if (out / "s2cap.trace").exists() else 0
tl = [x for x in recs if x[0] == "T"]
if len(tl) != 1 or not recs or recs[-1][0] != "T" or tl[0][2] != (
        "truncated: RETROGL_NV10_TRACE_MB=1 reached, nothing after this line is traced") \
        or not (1 << 20) <= size < (1 << 20) + 8192:
    fail.append("s2cap: %d T line(s), last %s, %d bytes" % (len(tl), recs[-1][:2] if recs else None,
                                                            size))
else:
    cap_tot = totals("s2cap")
    nd = sum(1 for x in recs if x[0] == "D" and dfields(x[2])["nv"])
    if len(cap_tot) != 1 or int(cap_tot[0][1]) <= nd:
        fail.append("s2cap: totals %s, %d draws in the cut trace" % (cap_tot[:1], nd))
    else:
        lines.append("s2cap   RETROGL_NV10_TRACE_MB=1: cut at %d bytes by one T line (the last), "
                     "%s draws under combiners counted, %d of them traced" % (
                         size, cap_tot[0][1], nd))
if "RETROGL_NV10_TRACE=Z:\\w\\s2t.trace - every combiner call and every draw is traced " \
        "(format v1), at most 256 MB" not in log["s2t"]:
    fail.append("s2t: no 'nv10: RETROGL_NV10_TRACE=... traced' line in C:\\retrogl.log")

lines.append("RESULT: " + ("PASS" if not fail else "FAIL"))
lines += ["  FAIL " + f for f in fail]
(out / "results.txt").write_text("\n".join(lines) + "\n")
print("\n".join(lines))
sys.exit(1 if fail else 0)
