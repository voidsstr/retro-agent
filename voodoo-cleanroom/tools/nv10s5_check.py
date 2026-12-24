#!/usr/bin/env python3
"""nv10s5_check.py - the checks behind tools/nv10s5_wine.sh for <outdir>/s5: ICD
0.1.107-nv10s5's stage S5 (fork retro3dfx-gl, branch retro3dfx-0108-nv10s5: P4,
DOOM 3's specular pass, in the ratio mode - fxnvratio.h, fxnvsetup.h, fxnvdraw.c)
under Wine, over the recording fake glide3x as tools/nv10s4_wine.sh patches it
(every draw's state, every vertex's coordinates, palettes and 8-bit texture
levels by content), driven by tools/nv10s5_probe.c.

    python3 -I voodoo-cleanroom/tools/nv10s5_check.py <outdir>/s5 [<outdir>/s4h/s4]

Reads <dir>/<arm>.out, .icdlog (C:\\retrogl.log) and .dump for the arms r5 (this
DLL, RETROGL_NV10=ratio, --nv), o5 (S4's DLL, the same: the old value), f5 and
of5 (this DLL and S4's, RETROGL_NV10=flat, --nv), u5 and ou5 (both unset, no
--nv); runs <dir>/nv10s5_eval (tools/nv10s5_eval.c: the ratio mode's rule from
the pinned header, on the probe's own inputs, and nvref); writes results.txt;
exit 0 when every check passed. Pure Python (python3 -I).

What it decides (design voodoo-cleanroom/docs/research/doom3-v5/
impl-nv10-design.md, 3.5, 4.4-4.6 and section 7's S5 row):
 1. Unset and flat are S4's: u5 = ou5 and f5 = of5 - the probe's output but
    its ICD line, the whole dump (every draw's state, every vertex, every
    palette and level) and C:\\retrogl.log, byte for byte (pids and handles
    masked).
 2. The rule's decision for each S5 case's inputs (eval: the pinned
    fxnvr_analyse / fxnvr_decide over the probe's index list, H array and
    map) is the design's for that case (EXPECT below), and the old rules'
    are not where the S5 row names one: beta_max over the base level alone
    culls r_mip, over entries 0-254 culls r_far, a bad H left out culls
    r_nan and r_zero, a mean over the array's slots moves r_garb's H0. And
    the cull against nvref: at every used normal of a case the rule culls,
    against every H its index list references, nvref's F is 0; the old
    rules' culls of r_mip and r_far each meet an F > 0 there. Two cases are
    there for what the rule must do where nvref cannot tell: r_band's
    farthest referenced H lies inside the cull's 2-degree margin (31.4 + 2,
    section 6.4), so the rule draws it although nvref's F is 0 at all its
    pairs (a cull without the margin would drop it unseen); r_farB, beyond
    75 degrees over mB, takes the effective lobe of class 2 (mB's texels'
    median tilt), r_far that of class 0, two different tables.
 3. What r5 recorded is that decision: a culled P4 and the P5s of its call
    while the skip is armed draw nothing; every other case one draw, with the
    game's blend and alpha-only mask; the ratio's two TMUs (TMU0's alpha the
    lobe's x TMU1's, <<1 at x2, <<2 at x4, every pair of inputs through the
    r04 integer model; TMU1's alpha its palette's; the frame buffer's the
    texture alpha), ST0, Q0 and ST1 in the layout, TMU0's texels the lobe's
    table (lobe 0 also against tools/nvspec_model.py's digest), the last
    palette sent the rule's G table (6666), every vertex's TMU0 coordinates
    the lobe's of the probe's own H and its TMU1 ones the map's; the
    effective lobe and _flat one TMU (the class table, or lobe 0, at k_eff or
    lobe 0's k). r_resp1 and r_sub1 - a map the rule culled, then given
    texels that light H (glTexImage2D, glTexSubImage2D) - are decided again
    and drawn; r_keep, r_l0's draw again in its state, sends no palette (its
    G table kept), r_l0 one.
 4. End to end at every vertex of every drawn P4: the recorded pipeline (the
    TMU0 texel read bilinearly at the recorded coordinates, the TMU1 texel's
    palette alpha at the recorded ST1, the recorded combines, the recorded
    blend over destination alphas 0..255) equals the rule's integer model
    (the eval's tables, the ideal combine) exactly; its distance to nvref's
    exact P4 is reported per case, beside the flat mode's true lobe's at the
    same vertices (S4's). The old value: o5 (S4's DLL in the ratio mode)
    draws every one of these P4s by S1's rule (source alpha 0) and every
    culled P4 and skipped P5 as one draw.
 5. The ICD's "nv10 ratio" line: its must-be-0 counts 0, the culled and
    skipped runs equal to both cull counts, and at least what S5's cases
    draw of each mapping; the "nv10 totals" line's unknown, to-software,
    other and unclassified counts 0 and its soft count S4's DLL's (o5: S1's
    probe's glDrawBuffer case, which S3's probe runs). Given S4's harness's
    s4 directory, s4rat's ratio line too (S4's probe in the ratio mode).
Proves nothing about a real board, speed or the picture: the TMU's texel
centres, bilinear weights and rounding are the model's (S4's), unmeasured on
silicon. Our own code (MIT, as the ICD)."""
import math
import os
import re
import struct
import subprocess
import sys
from pathlib import Path

out = Path(sys.argv[1]).resolve()
s4dir = Path(sys.argv[2]).resolve() if len(sys.argv) > 2 else None   # S4's arms (s4rat)
lines, fail = [], []
TAG5 = os.environ.get("NV10_ICD_TAG", "0.1.107-nv10s5")
TAG4 = "0.1.107-nv10"


def read(p):
    p = out / p
    return p.read_text(encoding="latin-1") if p.exists() else ""


lines.append("nv10s5_check: ICD md5 %s, S4's md5 %s" % (
    read("icd.md5").strip() or "?", read("s4.md5").strip() or "?"))
ARMS = ["r5", "r5d", "r5r", "o5", "f5", "of5", "u5", "ou5"]
NEW = {"r5", "r5d", "r5r", "f5", "u5"}
o = {a: read(a + ".out") for a in ARMS}
log = {a: read(a + ".icdlog") for a in ARMS}
dumptext = {a: read(a + ".dump") for a in ARMS}

CASE = re.compile(r"^CASE (\S+) nv=(\d) d0=(\d+) d1=(\d+) p0=(\d+) p1=(\d+) vh=([0-9a-f]{16}) "
                  r"sh=([0-9a-f]{16}) err=([0-9a-f]+)$", re.M)


def field(a, tag):
    m = re.search(r"^%s (.*)$" % re.escape(tag), o[a], re.M)
    return m.group(1) if m else None


def cases(a):
    return {m.group(1): dict(d0=int(m.group(3)), d1=int(m.group(4)), p0=int(m.group(5)),
                             p1=int(m.group(6)), err=m.group(9)) for m in CASE.finditer(o[a])}


def f32(x):
    return struct.unpack("<f", struct.pack("<f", x))[0]


def wf(w):
    return struct.unpack("<f", struct.pack("<I", w))[0]


def parse_dump(a):
    recs, pend, probs, cur = [], [], [], None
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
            cur = dict(n=int(m.group(1)), pre=pend, st=st, L=m.group(3), Y=m.group(4), w=[])
            pend = []
            recs.append(cur)
        elif ln.startswith("w"):
            if cur is None:
                probs.append("a vertex line before any draw")
                continue
            d = {}
            for p, vals in re.findall(r" ([0-9a-f]+)=([0-9a-f,]+)", ln):
                d[int(p, 16)] = tuple(wf(int(x, 16)) for x in vals.split(","))
            cur["w"].append(d)
        elif ln.startswith("v") or not ln.strip():
            continue
        else:
            probs.append("unknown dump line: %s" % ln[:80])
    return recs, probs


# ---- 0. every arm ran, on the DLL it should --------------------------------------------
for a in ARMS:
    if not o[a]:
        fail.append("%s: no output (the arm did not run)" % a)
        continue
    for ln in re.findall(r"^RESULT .*$", o[a], re.M):
        fail.append("%s: %s" % (a, ln))
    if not re.search(r"^DONE\b", o[a], re.M):
        fail.append("%s did not finish (no DONE)" % a)
    want = "[voodoo-cleanroom %s]" % (TAG5 if a in NEW else TAG4)
    if want not in (field(a, "ICD") or ""):
        fail.append("%s: the ICD line is not %s: %s" % (a, want, field(a, "ICD")))
    if field(a, "ERR end") != "0":
        fail.append("%s: glGetError at the end = %s" % (a, field(a, "ERR end")))
    for n, c in cases(a).items():
        if c["err"] != "0":
            fail.append("%s: case %s raised GL error %s" % (a, n, c["err"]))


# ---- 1. unset and flat: S4's, byte for byte ------------------------------------------------
def norm_log(t):
    res = []
    for ln in t.splitlines():
        ln = re.sub(r"\bpid=\d+", "pid=N", ln)
        ln = re.sub(r"\b(hWnd|win|ctx)=[0-9a-fA-F]+", r"\1=X", ln)
        ln = re.sub(r"\bscreen=\d+x\d+ ", "screen=X ", ln)
        res.append(ln)
    return res


for c, r, what in (("u5", "ou5", "unset"), ("f5", "of5", "RETROGL_NV10=flat")):
    if not o[c] or not o[r]:
        continue
    oc = [x for x in o[c].splitlines() if not x.startswith("ICD ")]
    orr = [x for x in o[r].splitlines() if not x.startswith("ICD ")]
    same = (oc == orr, dumptext[c] == dumptext[r] and bool(dumptext[c]),
            norm_log(log[c]) == norm_log(log[r]))
    if not all(same):
        fail.append("%s vs %s (%s): not S4's (probe output %s, dump %s, log %s)" % (
            c, r, what, *same))
    else:
        lines.append("same %-3s %-3s: %s - this DLL's probe output (but its ICD line), dump (%d "
                     "lines: every draw, vertex, palette and level) and C:\\retrogl.log are S4's "
                     "DLL's" % (c, r, what, dumptext[c].count("\n")))
for a in ("u5", "ou5"):
    if o[a] and re.search(r"^CASE (r_|k_)", o[a], re.M):
        fail.append("%s: S5's cases ran unset" % a)

# ---- 2. the rule's decision for each case's inputs --------------------------------------
MAP_RATIO, MAP_EFF, MAP_FLAT, MAP_CULL = 0, 1, 2, 3
INCOH, FAR, UNPAL = 0, 1, 2
P4CASES = {   # case: map, H, the design's outcome
    "r_l0": ("mA", "h18", ("ratio", 0, 2)), "r_keep": ("mA", "h18", ("ratio", 0, 2)),
    "r_l1": ("mA", "h28", ("ratio", 1, 2)),
    "r_l2": ("mB", "h38", ("ratio", 2, 2)), "r_l3": ("mB", "h47", ("ratio", 3, 2)),
    "r_x4": ("mB", "h60", ("ratio", 3, 4)), "r_far": ("mA255", "h78", ("eff", FAR)),
    "r_mip": ("mAmip", "h78", ("eff", FAR)), "r_inc": ("mA", "hinc", ("eff", INCOH)),
    "r_flat": ("flat", "h18", ("flat",)), "r_flat78": ("flat", "h78", ("cull",)),
    "r_unpal": ("nmap", "h18", ("eff", UNPAL)), "r_unpal78": ("nmap", "h78", ("eff", UNPAL)),
    "r_nan": ("mA", "hnan", ("drawn",)), "r_zero": ("mA", "hzero", ("drawn",)),
    "r_garb": ("mA", "hgarb", ("ratio", 0, 2)), "r_cull": ("mA", "h78", ("cull",)),
    # the effective lobe in class 2 (mB); an H inside the cull's margin: drawn (incoherent)
    "r_farB": ("mB", "h78", ("eff", FAR)), "r_band": ("mA", "hband", ("eff", INCOH)),
    "k_aw": ("mA", "h18", ("ratio", 0, 2)), "r_cull2": ("mA", "h78", ("cull",)),
    # a texture culled, then given texels that light H: decided again (the ICD's image hooks)
    "r_resp0": ("mA", "h78", ("cull",)), "r_resp1": ("mA255", "h78", ("eff", FAR)),
    "r_sub0": ("mA", "h78", ("cull",)), "r_sub1": ("mAsub", "h78", ("eff", FAR)),
}
P5CASES = {"k_p5": 0, "k_p5b": 0, "k_p5o": 1, "k_p5a": 1, "k_p5c": 1}
ORDER = ["r_l0", "r_keep", "r_l1", "r_l2", "r_l3", "r_x4", "r_far", "r_mip", "r_inc", "r_flat", "r_flat78",
         "r_unpal", "r_unpal78", "r_nan", "r_zero", "r_garb", "r_farB", "r_band", "r_cull",
         "k_p5", "k_p5b", "k_p5o",
         "k_aw", "k_p5a", "r_cull2", "k_p5c", "r_resp0", "r_resp1", "r_sub0", "r_sub1"]

src = o["r5"] or o["o5"]
HV = {m.group(1): [tuple(float(x) for x in v.split(",")) for v in m.group(3).split()]
      for m in re.finditer(r"^HV (\S+) (\d+) (.*)$", src, re.M)}
spm = re.search(r"^SPARSE (\d+) (.*)$", src, re.M)
SPARSE = [int(x) for x in spm.group(2).split()] if spm else []
MAPS, LEVELS = {}, {}
for m in re.finditer(r"^MAP5 (\S+) ([PFO]) (\d+) (\d+) (\d+)(.*)$", src, re.M):
    MAPS[m.group(1)] = dict(kind=m.group(2), w=int(m.group(3)), h=int(m.group(4)),
                            pal=[int(x, 16) for x in m.group(6).split()])
for m in re.finditer(r"^MAPL (\S+) (\d+) (\d+) (\d+) ([0-9a-f]+)$", src, re.M):
    LEVELS[(m.group(1), int(m.group(2)))] = (int(m.group(3)), int(m.group(4)),
                                             bytes.fromhex(m.group(5)))
NX, NY = 24, 20
if not SPARSE or len(HV) < 10 or len(MAPS) < 7:
    fail.append("the probe's inputs are missing (SPARSE %d, HV %d, MAP5 %d)" % (
        len(SPARSE), len(HV), len(MAPS)))

ev_in = ["sparse %d %s" % (len(SPARSE), " ".join(map(str, SPARSE)))]
for n, h in HV.items():
    ev_in.append("h %s %d %s" % (n, len(h), " ".join("%.9g %.9g %.9g %.9g" % v for v in h)))
for n, mp in MAPS.items():
    if mp["kind"] == "P":
        ev_in.append("pal %s %s" % (n, " ".join("%08x" % x for x in mp["pal"])))
        for (mn, lv), (w, h, b) in sorted(LEVELS.items()):
            if mn == n:
                ev_in.append("lvl %s %d %d %d %s" % (n, lv, w, h, b.hex()))
    elif mp["kind"] == "F":
        ev_in.append("flat %s 128 128 255" % n)    # S3's t_flat: DOOM 3's _flat, every texel
    else:
        ev_in.append("other %s" % n)
for n in ORDER:
    if n in P4CASES:
        mp, h, _ = P4CASES[n]
        ev_in.append("case %s %s %s %d" % (n, mp, h, len(SPARSE)))
for c in range(4):
    ev_in += ["lobe %d" % c, "class %d" % c]
(out / "eval_in.txt").write_text("\n".join(ev_in) + "\n")
ev = subprocess.run([str(out / "nv10s5_eval")], input="\n".join(ev_in) + "\n",
                    capture_output=True, text=True, check=False).stdout
(out / "eval_out.txt").write_text(ev)
DEC, G, OLD, TAB = {}, {}, {}, {}
for ln in ev.splitlines():
    t = ln.split()
    if not t:
        continue
    if t[0] == "dec":
        kv = dict(zip(t[2::2], t[3::2]))
        m0 = re.search(r" h0 (\S+) (\S+) (\S+) ", ln)
        DEC[t[1]] = dict(map=int(kv["map"]), lobe=int(kv["lobe"]), shift=int(kv["shift"]),
                         cls=int(kv["cls"]), why=int(kv["why"]), theta0=float(kv["theta0"]),
                         cull=int(kv["cull"]), bad=int(kv["bad"]), beta=float(kv["beta"]),
                         coherent=int(kv["coherent"]),
                         h0=tuple(float(x) for x in m0.groups()) if m0 else None)
    elif t[0] == "g":
        G[t[1]] = [int(x, 16) for x in t[2:]]
    elif t[0] == "old":
        OLD[t[1]] = dict(zip(t[2::2], t[3::2]))
    elif t[0] in ("lobe", "class"):
        TAB[(t[0], int(t[1]))] = (int(t[2]), float(t[3]), bytes.fromhex(t[4]))
if "refbad 0" not in ev or len(DEC) != len(P4CASES) or len(TAB) != 8:
    fail.append("nv10s5_eval: %d decisions, %d tables, %s" % (
        len(DEC), len(TAB), re.findall(r"^(?:refbad|error).*$", ev, re.M)))


def outcome(d):
    if d["map"] == MAP_RATIO:
        return ("ratio", d["lobe"], d["shift"])
    if d["map"] == MAP_EFF:
        return ("eff", d["why"])
    if d["map"] == MAP_FLAT:
        return ("flat",)
    if d["map"] == MAP_CULL:
        return ("cull",)
    return ("other", d["map"])


for n, (mp, h, want) in P4CASES.items():
    d = DEC.get(n)
    if d is None:
        continue
    got = outcome(d)
    ok = got[0] != "cull" if want == ("drawn",) else got == want
    if not ok:
        fail.append("the rule decides %s for %s (%s over %s, H0 %.2f deg, beta %.2f): the design "
                    "says %s" % (got, n, h, mp, d["theta0"], d["beta"], want))
lines.append("rule: %d P4 cases - %s" % (len(DEC), ", ".join(
    "%s %s%s" % (n, "/".join(str(x) for x in outcome(DEC[n])), " (H0 %.1f)" % DEC[n]["theta0"])
    for n in ORDER if n in DEC)))
# the old rules the S5 row names
OLDS = [("r_mip", "cull_base", "beta_max over the base level alone (%s deg) culls it" %
         OLD.get("r_mip", {}).get("beta_base")),
        ("r_far", "cull_no255", "beta_max over entries 0-254 (%s deg) culls it" %
         OLD.get("r_far", {}).get("beta_no255")),
        ("r_nan", "cull_bad_left_out", "a NaN H left out of the spread pass culls it"),
        ("r_zero", "cull_bad_left_out", "a zero H left out of the spread pass culls it")]
for n, k, what in OLDS:
    if OLD.get(n, {}).get(k) != "1":
        fail.append("old value: %s - %s: expected, got %s" % (n, what, OLD.get(n, {}).get(k)))
    else:
        lines.append("old  %-6s: %s (new: %s)" % (n, what, "/".join(
            str(x) for x in outcome(DEC[n]))))
if "r_garb" in OLD and "r_l0" in DEC:
    ts = float(OLD["r_garb"]["theta0_slots"])
    if not (abs(ts - DEC["r_garb"]["theta0"]) > 5.0 and G.get("r_garb") == G.get("r_l0")):
        fail.append("old value: r_garb - H0 over the array's slots %.2f deg against the index "
                    "list's %.2f, and r_l0's G table %s" % (ts, DEC["r_garb"]["theta0"],
                                                           G.get("r_garb") == G.get("r_l0")))
    else:
        lines.append("old  r_garb: H0 over the array's slots %.2f deg (garbage read), over the "
                     "index list %.2f - r_l0's decision and G table" % (ts, DEC["r_garb"]["theta0"]))

# the cull against nvref on these inputs: every used normal against every referenced H of a
# case the rule culls has F = 0 (new); the old rules' culls (beta over the base level, entries
# 0-254) each meet an F > 0 (old)
def used_rgb(mapname):
    mp = MAPS[mapname]
    if mp["kind"] == "F":
        return [(128, 128, 255)]
    used = sorted({b for (mn, lv), (w, h, bb) in LEVELS.items() if mn == mapname for b in bb})
    return [((mp["pal"][i] >> 16) & 255, (mp["pal"][i] >> 8) & 255, mp["pal"][i] & 255)
            for i in used]


REFD = sorted(set(SPARSE))
jobs = []
for n, (mp, h, _) in P4CASES.items():
    d = DEC.get(n)
    if d is None or not (d["map"] == MAP_CULL or n in ("r_mip", "r_far", "r_band")):
        continue
    for rgb in used_rgb(mp):
        for gi in REFD:
            jobs.append((n, rgb, HV[h][gi][:3]))
ev3 = subprocess.run([str(out / "nv10s5_eval")], input="".join(
    "nv %d %d %d %d %.9g %.9g %.9g\n" % ((i,) + j[1] + j[2]) for i, j in enumerate(jobs)),
    capture_output=True, text=True, check=False).stdout
F3 = {int(m.group(1)): float(m.group(2)) for m in re.finditer(r"^F (\d+) (\S+)$", ev3, re.M)}
lit = {}
for i, j in enumerate(jobs):
    lit.setdefault(j[0], [0, 0])
    lit[j[0]][0] += 1
    if not (F3.get(i, 1.0) == 0.0):
        lit[j[0]][1] += 1
for n, (k, nl) in sorted(lit.items()):
    if n == "r_band":
        continue                                  # below: a case inside the margin, F = 0
    if DEC[n]["map"] == MAP_CULL:
        if nl or not k:
            fail.append("%s: the rule culls it and nvref gives F > 0 (or none) at %d of %d used "
                        "normal x referenced H pairs" % (n, nl, k))
        else:
            lines.append("cull %-8s: nvref's F = 0 at all %d used normal x referenced H pairs"
                         % (n, k))
    else:
        if not nl:
            fail.append("old value: %s - nvref lights none of its %d pairs, so the old rule's cull "
                        "would be harmless here" % (n, k))
        else:
            lines.append("old  %-8s: the old rule's cull would drop a draw nvref lights at %d of %d "
                         "used normal x referenced H pairs (not culled: %s)" % (
                             n, nl, k, "/".join(map(str, outcome(DEC[n])))))

# r_band: its farthest referenced H between the cull's t with the margin and without it - the
# rule draws it (incoherent), and nvref's F is 0 at every pair (so only the rule can say a
# cull there is wrong: the margin is the design's, section 6.4)
def angle(a, b):
    la, lb = math.sqrt(sum(x * x for x in a)), math.sqrt(sum(x * x for x in b))
    c = sum(x * y for x, y in zip(a, b)) / (la * lb)
    return math.degrees(math.acos(max(-1.0, min(1.0, c))))


db = DEC.get("r_band")
if db is not None and "hband" in HV and db["h0"]:
    amax = max(angle(HV["hband"][gi][:3], db["h0"]) for gi in REFD)
    t33, t31 = db["theta0"] - db["beta"] - 33.4, db["theta0"] - db["beta"] - 31.4
    kb, nlb = lit.get("r_band", [0, 0])
    if not (t33 + 0.25 < amax < t31 - 0.25) or outcome(db) != ("eff", INCOH) or nlb or not kb:
        fail.append("r_band: its farthest H %.2f deg from H0, the cull's t %.2f (the margin) and "
                    "%.2f (none); decided %s; nvref lights %d of %d pairs - not a case inside the "
                    "margin" % (amax, t33, t31, outcome(db), nlb, kb))
    else:
        lines.append("band r_band  : its farthest referenced H %.2f deg from H0, past the cull's "
                     "t %.2f (31.4 + the 2-degree margin), inside %.2f (31.4 alone): drawn (%s), "
                     "not culled - and nvref's F = 0 at all %d used normal x referenced H pairs, "
                     "so the margin is the rule's alone" % (
                         amax, t33, t31, "/".join(map(str, outcome(db))), kb))
elif "r_band" in P4CASES:
    fail.append("r_band: no decision or no hband")
# r_farB: the effective lobe's class is the map's - mB's 2, r_far's (mA255) 0, two tables
if "r_farB" in DEC and "r_far" in DEC:
    cb, cf = DEC["r_farB"]["cls"], DEC["r_far"]["cls"]
    tb_, tf_ = TAB.get(("class", cb)), TAB.get(("class", cf))
    if cb != 2 or cf != 0 or not tb_ or not tf_ or tb_[2] == tf_[2]:
        fail.append("r_farB: class %d (want 2), r_far's %d (want 0), tables %s" % (
            cb, cf, "the same" if tb_ and tf_ and tb_[2] == tf_[2] else "missing or apart"))
    else:
        lines.append("class r_farB: the effective lobe's class 2 (mB's texels' median tilt), "
                     "r_far's class 0 (mA255's) - two different tables (sums %d, %d)" % (
                         sum(tb_[2]), sum(tf_[2])))

# ---- 3. what r5 recorded ------------------------------------------------------------------
G_ZERO, G_TEXTURE_ALPHA, G_LOCAL_A, G_OTHER_A = 0x00, 0x01, 0x0a, 0x0d
BLEND_P4 = (3, 1, 0, 3, 1, 0)
MASK_P4 = (0, 0, 0, 1)
Z_FBI = {4: (0x09, 1, 0, 0, 0, 1, 0, 0, 0, 0), 5: (0,) * 10}
TEXMEM = re.compile(r"^(tex|texp) (\d+) ([0-9a-f]+) (-?\d+) (-?\d+) (-?\d+) ([0-9a-f]+) "
                    r"(-?\d+) (\d+) (\d+) (\S+)(?: ([0-9a-f]+))?$")
SRCF = re.compile(r"^src (\d+) ([0-9a-f]+) (-?\d+) (-?\d+) (-?\d+) (-?\d+) ([0-9a-f]+)$")


def slot_args(r, slot):
    lpos = {0: 2, 1: 3, 2: 0, 3: 1, 4: 4, 5: 5}[slot]
    how = r["L"][lpos]
    if slot < 4:
        tmu, alpha = (1 if slot < 2 else 0), slot % 2 == 1
        x = r["st"].get((7 if alpha else 6, tmu)) if how == "2" else None
        return tuple(x[1:]) if x and len(x) == 11 else None
    x = r["st"].get((37 if slot == 5 else 36, 0)) if how == "2" else None
    return tuple(x) if x and len(x) == 10 else None


class ModelBad(Exception):
    pass


def r04_mode(mode, x):
    return 0 if mode == 0 else x if mode == 1 else 255 - x if mode == 2 else -x if mode == 3 \
        else x - 128


def r04_unit(m, srcs):
    """the r04 section 4.1 unit (S4's checker's): srcs code -> value"""
    if m is None:
        raise ModelBad("no Ext record")

    def get(code, used):
        if code not in srcs:
            if used:
                raise ModelBad("reads source %#x" % code)
            return 0
        return srcs[code]
    a, am, b, bm, c, ci, d, di, shift, inv = m
    av, bv = r04_mode(am, get(a, am != 0)), r04_mode(bm, get(b, bm != 0))
    cv, dv = get(c, True), get(d, True)
    cv, dv = (255 - cv if ci else cv), (255 - dv if di else dv)
    p = (av + bv) * (cv + 1)
    p = p >> 8 if p >= 0 else -((-p + 255) >> 8)
    t = max(0, min(255, (p + dv) * (1 << shift)))
    return 255 - t if inv else t


def blend(a_src, d):
    return min(255, ((a_src * (d + 1)) >> 8) + ((d * (a_src + 1)) >> 8))


def tmu_state(recs, k, tmu):
    """the source of TMU tmu at record k and that level's last download (texels for ALPHA_8)"""
    srcs, mem, span = None, {}, {}
    for r in recs[:k + 1]:
        for ln in r["pre"]:
            m = SRCF.match(ln)
            if m and int(m.group(1)) == tmu:
                srcs = (int(m.group(2), 16), int(m.group(4)), int(m.group(5)), int(m.group(6)),
                        int(m.group(7), 16))
                continue
            m = TEXMEM.match(ln)
            if m and int(m.group(2)) == tmu:
                start, lod = int(m.group(3), 16), int(m.group(4))
                w, h, fmt = int(m.group(9)), int(m.group(10)), int(m.group(7), 16)
                size = w * h * (1 if fmt < 8 else 2 if fmt < 16 else 4)
                for s0 in list(span):
                    if s0 != start and s0 <= start < s0 + span[s0]:
                        for key in [x for x in mem if x[0] == s0]:
                            del mem[key]
                        del span[s0]
                span[start] = span.get(start, 0) + size if (start, lod) not in mem else span[start]
                mem[(start, lod)] = (fmt, w, h, bytes.fromhex(m.group(12)) if m.group(12) else None)
    if srcs is None:
        return None
    return srcs, mem.get((srcs[0], srcs[2]))


def last_pal(recs, k):
    for r in reversed(recs[:k + 1]):
        for ln in reversed(r["pre"]):
            if ln.startswith("pal "):
                t = ln.split()
                return int(t[1]), [int(x, 16) for x in t[4:]]
    return None, None


def bilin(tab, n, x, y):
    x0f, y0f = math.floor(x), math.floor(y)
    fx, fy = x - x0f, y - y0f
    x0, y0 = int(x0f), int(y0f)

    def cl(i):
        return 0 if i < 0 else n - 1 if i > n - 1 else i
    xa, xb, ya, yb = cl(x0), cl(x0 + 1), cl(y0), cl(y0 + 1)
    return (tab[ya * n + xa] * (1 - fx) * (1 - fy) + tab[ya * n + xb] * fx * (1 - fy)
            + tab[yb * n + xa] * (1 - fx) * fy + tab[yb * n + xb] * fx * fy)


def read6(b):
    """a 6666 palette's alpha as the TMU reads it: its 6 bits, widened"""
    v6 = (b >> 2) & 0x3f
    return (v6 << 2) | (v6 >> 4)


def fnv1a32(b):
    h = 0x811c9dc5
    for x in b:
        h = ((h ^ x) * 0x01000193) & 0xffffffff
    return h


ORACLE0 = (281644, 0x50324d99, 2536)   # tools/nvspec_model.py lobe_table(31.4, 64), as S4's checker
if ("lobe", 0) in TAB:
    t0 = TAB[("lobe", 0)][2]
    own = (sum(t0), fnv1a32(t0), sum(1 for x in t0 if x))
    if own != ORACLE0:
        fail.append("lobe 0's table (sum %d, FNV %08x, %d lit) is not the oracle's" % own)
DSTS = (0, 1, 31, 64, 127, 128, 200, 254, 255)
LG = list(range(0, 256, 5)) + [254, 255]


def model_tab(want, d):
    if want[0] == "ratio":
        return TAB.get(("lobe", d["lobe"]))
    if want[0] == "flat":
        return TAB.get(("lobe", 0))
    return TAB.get(("class", d["cls"]))


def fin(*xs):
    return all(math.isfinite(x) for x in xs)


def fnv64(b):
    """the recorder's fnv() (tools/glide3rec_gen.py): FNV-1a's prime, its own offset"""
    h = 1469598103934665603
    for x in b:
        h = ((h ^ x) * 0x100000001b3) & 0xffffffffffffffff
    return h


def judge_p4(n, r, k, recs, want, d, st):
    """one drawn P4 of S5's: (problems, the lit ratio vertices for nvref)"""
    bad, nerr = [], []
    if r["st"].get((34, 0)) != BLEND_P4 or r["st"].get((33, 0)) != MASK_P4:
        bad.append("blend %s / mask %s, not the game's" % (r["st"].get((34, 0)),
                                                         r["st"].get((33, 0))))
    ratio = want[0] == "ratio"
    tab = model_tab(want, d)
    if tab is None:
        return bad + ["no table from the eval"], nerr
    tn, kk, tb = tab
    sh = ({2: 1, 4: 2}.get(d["shift"], 0)) if ratio else 0
    # the combines, every pair of inputs through the r04 model: TMU1 passes the bump map's
    # palette alpha (G), TMU0 multiplies it by the lobe's (fxnvh_mul: OTHER (LOCAL + 1) >> 8)
    # and shifts, the frame buffer takes the texture alpha; one TMU: TMU0 passes the table's
    try:
        for g in range(256):
            if ratio and r04_unit(slot_args(r, 1), {G_ZERO: 0, G_LOCAL_A: g}) != g:
                raise ModelBad("TMU1's alpha is not its texture's (at %d)" % g)
            if r04_unit(slot_args(r, 5), {G_ZERO: 0, G_TEXTURE_ALPHA: g}) != g:
                raise ModelBad("the frame buffer's alpha is not the texture alpha (at %d)" % g)
            if not ratio and r04_unit(slot_args(r, 3), {G_ZERO: 0, G_LOCAL_A: g}) != g:
                raise ModelBad("TMU0's alpha is not the table's (at %d)" % g)
        if ratio:
            for l in LG:
                for g in LG:
                    got = r04_unit(slot_args(r, 3), {G_ZERO: 0, G_LOCAL_A: l, G_OTHER_A: g})
                    wantv = min(255, ((g * (l + 1)) >> 8) << sh)
                    if got != wantv:
                        raise ModelBad("TMU0's alpha at lobe %d, G %d: %d, not %d" % (
                            l, g, got, wantv))
    except ModelBad as e:
        bad.append("combines: %s" % e)
    lay = {0x01, 0x04, 0x40, 0x50} | ({0x41} if ratio else set())
    if (r["Y"][:3] != "111") if ratio else (r["Y"] != "1010"):
        bad.append("layout Y%s (ST0 ST1 Q0 Q1)" % r["Y"])
    q1 = ratio and r["Y"][3] == "1"
    # TMU0's texels: the table
    got_t = None
    ts = tmu_state(recs, k, 0)
    if ts is None or ts[1] is None or ts[1][3] is None:
        bad.append("TMU0's texels unknown")
    else:
        (start, small, large, aspect, fmt), (lfmt, w, h, tex) = ts
        if (w, h, fmt) != (tn, tn, 2) or tex != tb:
            bad.append("TMU0 reads a %dx%d format %x table (FNV %s), not the rule's %dx%d "
                       "(FNV %08x)" % (w, h, fmt, "%08x" % fnv1a32(tex) if tex else "?",
                                      tn, tn, fnv1a32(tb)))
        else:
            got_t = tex
    gpal = None
    mapname = P4CASES[n][0]
    mp = MAPS[mapname]
    base = LEVELS.get((mapname, 0))
    if ratio:
        typ, gpal = last_pal(recs, k)
        if typ != 3 or gpal != G.get(n):
            bad.append("the last palette sent (type %s) is not the rule's G table" % typ)
            gpal = None
        # G sent for r_l0 (the old value: a G table is sent once per decided call), kept for
        # r_keep - r_l0 again with nothing between: no palette at all before its draw
        sent = any(ln.startswith("pal 3 ") for ln in recs[k]["pre"])
        if n == "r_keep" and sent:
            bad.append("its G table was sent again (r_l0's, nothing between: kept)")
        if n == "r_l0" and not sent:
            bad.append("no G table sent before its draw")
        t1 = tmu_state(recs, k, 1)
        if t1 is None or t1[1] is None:
            bad.append("TMU1's texture unknown")
        else:
            (start, small, large, aspect, fmt), (lfmt, w, h, tex) = t1
            line = [x for x in (y for rr in recs[:k + 1] for y in rr["pre"])
                    if TEXMEM.match(x) and int(TEXMEM.match(x).group(2)) == 1
                    and int(TEXMEM.match(x).group(3), 16) == start
                    and int(TEXMEM.match(x).group(4)) == large]
            fh = TEXMEM.match(line[-1]).group(11) if line else "?"
            if fmt not in (5, 6) or (w, h) != (mp["w"], mp["h"]) \
                    or fh != "%016x" % fnv64(base[2]):
                bad.append("TMU1 reads a %dx%d format %x level (FNV %s), not the probe's %dx%d "
                           "P_8 map (FNV %016x)" % (w, h, fmt, fh, mp["w"], mp["h"],
                                                   fnv64(base[2])))
    # every vertex
    H = HV.get(P4CASES[n][1])
    if len(r["w"]) != len(SPARSE):
        return bad + ["%d vertices, not %d" % (len(r["w"]), len(SPARSE))], nerr
    for kv, wv in enumerate(r["w"]):
        gi = SPARSE[kv]
        if not lay <= set(wv) or (q1 and 0x51 not in wv):
            bad.append("vertex %d carries %s" % (kv, sorted("%x" % p for p in wv)))
            break
        oow = wv[0x04][0]
        hx, hy, hz = H[gi][:3]
        es = (hx * kk + hz * 0.5) * 256.0 * oow
        et = (hy * kk + hz * 0.5) * 256.0 * oow
        eq = hz * oow
        gc = (wv[0x40][0], wv[0x40][1], wv[0x50][0])
        if not fin(hx, hy, hz):
            # a NaN H: S4's coordinates of it (NaN), the texel undefined; not judged further
            if fin(*gc):
                bad.append("vertex %d (grid %d): a NaN H gave finite TMU0 coordinates %s" % (
                    kv, gi, gc))
                break
            st["nan"] += 1
            continue
        sc = 256.0 * oow * (abs(hx * kk) + abs(hy * kk) + abs(hz) + 1e-3)
        if not max(abs(x - y) for x, y in zip(gc, (es, et, eq))) / sc <= 1e-5:
            bad.append("vertex %d (grid %d): TMU0 s/w t/w q/w %s, not %s" % (
                kv, gi, ["%.7g" % x for x in gc], ["%.7g" % x for x in (es, et, eq)]))
            break
        stv = (f32((gi % NX) / float(NX)), f32((gi // NX) / float(NY)))
        if ratio:
            g1 = wv[0x41][:2]
            qq1 = wv[0x51][0] if q1 else None
            e1 = (stv[0] * 256.0 * oow, stv[1] * 256.0 * oow)
            if not max(abs(x - y) for x, y in zip(g1, e1)) <= 1e-5 * 256.0 * oow + 1e-9 \
                    or (q1 and not abs(qq1 - oow) <= 1e-6 * oow):
                bad.append("vertex %d (grid %d): TMU1 s/w t/w %s q %s, not %s q %s" % (
                    kv, gi, ["%.7g" % x for x in g1], qq1, ["%.7g" % x for x in e1], oow))
                break
        if got_t is None or (ratio and gpal is None):
            continue
        qw = wv[0x50][0]
        if not qw > 0.0:
            st["undef"] += 1          # q <= 0: no texel (H behind the surface or zero)
            continue
        s_, t_ = wv[0x40][0] / qw, wv[0x40][1] / qw
        x, y = s_ / 256.0 * tn - 0.5, t_ / 256.0 * tn - 0.5
        lrec = int(round(bilin(got_t, tn, x, y)))
        lmod = int(round(bilin(tb, tn, x, y)))
        try:
            if ratio:
                u = wv[0x41][0] / (wv[0x51][0] if q1 else oow) / 256.0 * mp["w"]
                v = wv[0x41][1] / (wv[0x51][0] if q1 else oow) / 256.0 * mp["h"]
                if min(abs(u - round(u)), abs(v - round(v))) < 1e-3:
                    st["edge"] += 1
                    continue
                iu = min(mp["w"] - 1, max(0, int(math.floor(u))))
                iv = min(mp["h"] - 1, max(0, int(math.floor(v))))
                idx = base[2][iv * mp["w"] + iu]
                grec, gmod = read6(gpal[idx] >> 24), read6(G[n][idx] >> 24)
                up = r04_unit(slot_args(r, 1), {G_ZERO: 0, G_LOCAL_A: grec})
                dn = r04_unit(slot_args(r, 3), {G_ZERO: 0, G_LOCAL_A: lrec, G_OTHER_A: up})
                fb = r04_unit(slot_args(r, 5), {G_ZERO: 0, G_TEXTURE_ALPHA: dn})
                amod = min(255, ((gmod * (lmod + 1)) >> 8) << sh)
                rgb = mp["pal"][idx]
                rgb = ((rgb >> 16) & 255, (rgb >> 8) & 255, rgb & 255)
            else:
                fb = r04_unit(slot_args(r, 5), {G_ZERO: 0, G_TEXTURE_ALPHA: r04_unit(
                    slot_args(r, 3), {G_ZERO: 0, G_LOCAL_A: lrec})})
                amod, rgb = lmod, None
        except ModelBad as e:
            bad.append("vertex %d: %s" % (kv, e))
            break
        bl = [(dd, blend(fb, dd), blend(amod, dd)) for dd in DSTS if blend(fb, dd) != blend(amod, dd)]
        if bl:
            bad.append("vertex %d (grid %d): destination %d -> %d recorded, %d the model" % (
                (kv, gi) + bl[0]))
            break
        st["vert"] += 1
        if rgb is not None:
            # the old value at the same vertex: the flat mode's true lobe (S4: lobe 0, G = 1)
            l0n, l0k, l0t = TAB[("lobe", 0)]
            xf = ((hx * l0k + hz * 0.5) / hz) * l0n - 0.5
            yf = ((hy * l0k + hz * 0.5) / hz) * l0n - 0.5
            flat = int(round(bilin(l0t, l0n, xf, yf)))
            nerr.append((n, kv, rgb, (hx, hy, hz), blend(fb, 255), blend(flat, 255)))
    st[want[0]] += 1
    return bad, nerr


RATIO_ARMS = ["r5", "r5d", "r5r"]
allnv = []
for a in RATIO_ARMS:
    if not o[a]:
        continue
    recs, probs = parse_dump(a)
    for p in probs:
        fail.append("%s dump: %s" % (a, p))
    byn = {x["n"]: (k, x) for k, x in enumerate(recs)}
    ca = cases(a)
    st = dict(vert=0, edge=0, nan=0, undef=0, ratio=0, eff=0, flat=0)
    nfail = len(fail)
    for n in ORDER:
        c = ca.get(n)
        if c is None:
            fail.append("%s: no CASE %s" % (a, n))
            continue
        nd = c["d1"] - c["d0"]
        if n in P5CASES:
            if nd != P5CASES[n]:
                fail.append("%s %s: %d draw(s), not %d (the partner skip)" % (a, n, nd,
                                                                               P5CASES[n]))
            continue
        d = DEC.get(n)
        if d is None:
            continue
        want = P4CASES[n][2]
        want = outcome(d) if want == ("drawn",) else want
        if want == ("cull",):
            if nd != 0:
                fail.append("%s %s: culled by the rule, %d draw(s) recorded" % (a, n, nd))
            continue
        if nd != 1 or c["d1"] not in byn:
            fail.append("%s %s: %d draw(s), not 1" % (a, n, nd))
            continue
        k, r = byn[c["d1"]]
        bad, ne = judge_p4(n, r, k, recs, want, d, st)
        if bad:
            fail.append("%s %s (%s): %s" % (a, n, "/".join(map(str, want)), "; ".join(bad[:4])))
        if a == "r5":
            allnv += ne
    if len(fail) == nfail:
        lines.append("%-3s: S5's %d cases - culled r_flat78 r_cull r_cull2 r_resp0 r_sub0 and "
                     "skipped k_p5 k_p5b (no draw), k_p5o k_p5a k_p5c drawn, r_resp1 r_sub1 decided "
                     "again (drawn), every other P4 drawn as the rule decides "
                     "(ratio %d, effective %d, _flat %d): the game's blend and mask, the combines "
                     "over every input pair, the layout, TMU0's table byte for byte, the G table, "
                     "TMU1's map, every vertex's TMU0 (and TMU1) coordinates; end to end at %d "
                     "vertices (+%d on a TMU1 texel edge, %d with q <= 0, %d NaN H: not judged) "
                     "the recorded pipeline = the rule's integer model over %d destination alphas"
                     % (a, len(ORDER), st["ratio"], st["eff"], st["flat"], st["vert"],
                        st["edge"], st["undef"], st["nan"], len(DSTS)))
# the distance to nvref's exact P4 (reported)
if allnv:
    ev2 = subprocess.run([str(out / "nv10s5_eval")], input="".join(
        "nv %d %d %d %d %.9g %.9g %.9g\n" % ((i,) + j[2] + j[3]) for i, j in enumerate(allnv)),
        capture_output=True, text=True, check=False).stdout
    F = {int(m.group(1)): float(m.group(2)) for m in re.finditer(r"^F (\d+) (\S+)$", ev2, re.M)}
    per = {}
    for i, j in enumerate(allnv):
        if i in F and F[i] > 0.02:
            ex = min(255.0, 2.0 * F[i] * 255.0)
            per.setdefault(j[0], []).append((abs(j[4] - ex), abs(j[5] - ex)))
    for n in ORDER:
        if n in per:
            e = per[n]
            lines.append("r5 %-6s against nvref's exact P4 at its %3d lit vertices (F > 0.02, "
                         "destination 255; reported): mean %5.2f, max %5.1f LSB - the old value, "
                         "the flat mode's true lobe there: mean %5.2f, max %5.1f" % (
                             n, len(e), sum(x[0] for x in e) / len(e), max(x[0] for x in e),
                             sum(x[1] for x in e) / len(e), max(x[1] for x in e)))

# ---- 4. the old value: S4's DLL in the ratio mode ------------------------------------------
reco, probs = parse_dump("o5") if o["o5"] else ([], [])
byo = {x["n"]: x for x in reco}
co = cases("o5")
obad = []
for n in ORDER:
    c = co.get(n)
    if c is None:
        obad.append("no CASE %s" % n)
        continue
    if c["d1"] - c["d0"] != 1:
        obad.append("%s: %d draws" % (n, c["d1"] - c["d0"]))
        continue
    if n in P4CASES:
        r = byo[c["d1"]]
        if {s: slot_args(r, s) for s in (4, 5)} != Z_FBI or r["Y"][:2] != "10":
            obad.append("%s: not S1's rule" % n)
if obad:
    fail.append("o5 (S4's DLL, ratio): %s" % "; ".join(obad[:6]))
elif o["o5"]:
    lines.append("o5  old value: S4's DLL in the ratio mode draws all %d S5 cases once each - "
                 "every P4 by S1's rule (source alpha 0), the culled P4s and the skipped P5s too"
                 % len(ORDER))

# ---- 5. the ICD's ratio line ----------------------------------------------------------------
RATIO = re.compile(
    r"nv10 ratio: .*? the ratio x2 by lobe \(31\.4/45/60/75 degrees\) (\d+)/(\d+)/(\d+)/(\d+), "
    r"x4 \(75 degrees\) (\d+); the effective lobe by class \(10/20/30/40 degrees\) "
    r"(\d+)/(\d+)/(\d+)/(\d+), of those incoherent (\d+), H0 beyond 75 degrees (\d+), "
    r"unpaletted (\d+), one TMU (\d+); _flat's true lobe (\d+); the zero corner (\d+); no table "
    r"(\d+)\. Not drawn: culled calls (\d+), culled runs (\d+), P5 runs skipped (\d+) \((\d+) "
    r"run\(s\) in all, the cull counts (\d+) and (\d+)\); skips ended by an alpha writer (\d+); "
    r"colour runs while armed with no recorded call (\d+) \(drawn\)\. Decisions from the call "
    r"(\d+) \(indices (\d+), vertices (\d+)\), with a zero, Inf or NaN H (\d+), spanning too much "
    r"(\d+); from the texture alone (\d+); later runs of a decided call (\d+)\. G tables sent "
    r"(\d+), kept (\d+); class tables made (\d+); texture scans (\d+); ratio setups with the "
    r"textures on the wrong TMUs (\d+) \(must be 0\), with a bump map not P_8 (\d+); P4 setups "
    r"outside a draw (\d+)$", re.M)
KEYS = ("l0 l1 l2 l3 x4 e0 e1 e2 e3 incoh far unpal one flat zero notab cullcall cullrun skip "
        "runs nvdcull fxcull disarm nokey calls idx vtx badh big tex reuse gsent gkept cls scans "
        "place notp8 outrun").split()
if s4dir is not None:
    log["s4rat"] = (s4dir / "s4rat.icdlog").read_text(encoding="latin-1") \
        if (s4dir / "s4rat.icdlog").exists() else ""
for a in RATIO_ARMS + (["s4rat"] if s4dir is not None else []):
    ms = RATIO.findall(log[a])
    if not ms:
        fail.append("%s: no \"nv10 ratio\" line" % a)
        continue
    q = dict(zip(KEYS, (int(x) for x in ms[-1])))
    rb = []
    if q["place"] or q["notp8"]:
        rb.append("wrong TMUs %d, not P_8 %d (must be 0)" % (q["place"], q["notp8"]))
    if not (q["runs"] == q["cullrun"] + q["skip"] == q["nvdcull"] == q["fxcull"]):
        rb.append("the not-drawn runs %d = %d + %d, cull counts %d and %d" % (
            q["runs"], q["cullrun"], q["skip"], q["nvdcull"], q["fxcull"]))
    # at least what S5's cases ask for (S4's probe, s4rat, runs none of them)
    mins = dict(l0=3, l1=1, l2=1, l3=1, x4=1, far=5, incoh=4, unpal=2, flat=1, cullcall=5,
                cullrun=5, skip=2, disarm=1, badh=2, gsent=1, gkept=1, cls=3, e2=1,
                calls=len(P4CASES)) \
        if a != "s4rat" else {}
    for kx, v in mins.items():
        if q[kx] < v:
            rb.append("%s %d < %d (S5's cases alone)" % (kx, q[kx], v))
    if sum(q[x] for x in ("e0", "e1", "e2", "e3")) != sum(q[x] for x in ("incoh", "far", "unpal",
                                                                       "one")):
        rb.append("the effective lobe's classes and reasons do not add up")
    tot = re.findall(r"^nv10 totals: .*?unknown (\d+); why: .*?, soft (\d+); .*? to software (\d+) "
                     r"\(must be 0\), other (\d+) \(must be 0\), unclassified (\d+);", log[a], re.M)
    # S5's arms: unknown 0 too, and soft 1 - S1's probe's glDrawBuffer case (nv10_probe.c, "B
    # fallback"), which S3's probe and so S5's run, converted and never taken as S3's checker
    # asks - the count S4's DLL gives on the same probe (o5); s4rat runs S4's probe, whose
    # cases include an unknown program and two such draws on purpose (S4's checker judges
    # those counts)
    zero = (tot[-1][0],) + tot[-1][2:] if a != "s4rat" and tot else tot[-1][2:] if tot else ()
    osoft = re.findall(r"^nv10 totals: .*?why: .*?, soft (\d+); ", log["o5"], re.M)
    if not tot or any(int(x) for x in zero) or (a != "s4rat" and (
            tot[-1][1] != "1" or not osoft or osoft[-1] != tot[-1][1])):
        rb.append("the totals line's counts (unknown, soft, to software, other, unclassified; "
                  "0, 1 = S4's DLL's %s, 0, 0, 0): %s" % (
                      osoft[-1] if osoft else "none", (tot[-1],) if tot else "no line"))
    if rb:
        fail.append("%s ratio line: %s" % (a, "; ".join(rb)))
    else:
        lines.append("%s ratio line: x2 by lobe %d/%d/%d/%d, x4 %d; effective %d/%d/%d/%d "
                     "(incoherent %d, beyond 75 %d, unpaletted %d, one TMU %d); _flat %d; culled "
                     "calls %d, runs %d, P5 skipped %d = the cull counts %d and %d; skips ended "
                     "%d; bad H %d; G sent %d kept %d; class tables %d; wrong TMUs 0, not P_8 0; "
                     "totals: unknown, to software, other, unclassified 0, soft as S4's DLL's"
                     % ((a,) + tuple(q[x] for x in ("l0", "l1", "l2", "l3", "x4", "e0", "e1", "e2", "e3",
                                            "incoh", "far", "unpal", "one", "flat", "cullcall",
                                            "cullrun", "skip", "nvdcull", "fxcull", "disarm",
                                            "badh", "gsent", "gkept", "cls"))))
for a in ("f5", "of5", "u5", "ou5", "o5"):
    if "nv10 ratio:" in log[a]:
        fail.append("%s: a \"nv10 ratio\" line outside the ratio mode of this DLL" % a)

lines.append("RESULT: " + ("PASS" if not fail else "FAIL"))
text = "\n".join(lines + ["FAIL " + f for f in fail]) + "\n"
(out / "results.txt").write_text(text)
print(text, end="")
sys.exit(1 if fail else 0)
