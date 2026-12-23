"""Mutation check of tools/nv10s4_check.py (2026-12-23) on the output of the passing final Wine run
(NV10S4_RUN=3, logs/wine; its dumps stay in the scratch folder it ran in): each mutant is either a
copy of the checker with one expectation changed (K1-K19, K33) or a copy of the run's S4 output with one
recorded fact changed (K20-K32), and must FAIL - with a FAIL line naming what was changed. Every
mutant runs on its own copy of the run's s4 folder (the checker writes results.txt, eval_in.txt and
eval_out.txt into the folder it reads). K0, the checker and the output as they are, must PASS.
Usage: python3 check_mutants_s4.py <the final run's s4 folder, with its dumps> <scratch dir>"""
import concurrent.futures as cf
import os, re, shutil, subprocess, sys
WT = "/home/voidsstr/development/retro-agent/.claude/worktrees/q2once"
CHECK = f"{WT}/voodoo-cleanroom/tools/nv10s4_check.py"
RUN, OUT = sys.argv[1], sys.argv[2]
os.makedirs(OUT, exist_ok=True)
# (id, what, kind, file, old, new, the FAIL line must contain)
M = [
 ("K0", "control: the checker and the run as they are", None, None, None, None, None),
 ("K1", "the lobe's oracle digest one off (tools/nvspec_model.py's sum + 1)", "check", None,
  "ORACLE = (281644, 0x50324d99, 2536)", "ORACLE = (281645, 0x50324d99, 2536)", "is not the oracle's"),
 ("K2", "the coordinates' k taken for a 45-degree lobe's", "check", None,
  'K0 = struct.unpack("<f", struct.pack("<f", 1.0 / (2.0 * R0)))[0]',
  'K0 = struct.unpack("<f", struct.pack("<f", 1.0 / (2.0 * math.tan(math.radians(48.0)))))[0]',
  "s/w t/w q/w"),
 ("K3", "P4's blend expected to be ONE, ZERO on alpha", "check", None,
  "BLEND_P4 = (3, 1, 0, 3, 1, 0)", "BLEND_P4 = (3, 1, 0, 4, 0, 0)", "blend"),
 ("K4", "P4 expected to write every channel", "check", None,
  "MASK_P4 = (0, 0, 0, 1)", "MASK_P4 = (1, 1, 1, 1)", "colour mask"),
 ("K5", "the lobe expected at 128x128", "check", None,
  "LOBE_SRC = (6, 6, 0, 2)", "LOBE_SRC = (7, 7, 0, 2)", "TMU0's source"),
 ("K6", "the lobe expected point-sampled", "check", None,
  "FILTER = (0, 1, 1)", "FILTER = (0, 0, 0)", "TMU0 filter"),
 ("K7", "the lobe expected to repeat", "check", None, "CLAMP = (0, 1, 1)", "CLAMP = (0, 0, 0)",
  "TMU0 clamp"),
 ("K8", "the end-to-end bound 0.5 + 2 LSB, under the run's worst source alpha error (3.000)",
  "check", None, "BOUND = 3.02 ", "BOUND = 0.5 ", "over the bound"),
 ("K9", "no render start expected to find TMU0's scale at 0", "check", None,
  "NOSCALE = 1 ", "NOSCALE = 0 ", "the ICD's counts"),
 ("K10", "the zero corner expected at q = 0", "check", None,
  "es, et, eq = 0.0, 0.0, oow", "es, et, eq = 0.0, 0.0, 0.0", "p4h2: vertex"),
 ("K11", "the GL side's texel centres at whole positions (no half-texel offset)", "check", None,
  "t_gl = int(math.floor(tmu_read(tab, N0, sw, tw, qw, 0.5) + 0.5))",
  "t_gl = int(math.floor(tmu_read(tab, N0, sw, tw, qw, 0.0) + 0.5))", "over the bound"),
 ("K12", "S1's rule expected to read the texture's alpha", "check", None,
  "5: (0,) * 10}", "5: (1,) + (0,) * 9}", "frame-buffer combines"),
 ("K13", "p4n (another H) expected to be p4span's draw", "check", None,
  'P4SAME = ["p4flat",', 'P4SAME = ["p4n", "p4flat",', "p4n: not p4span's draw"),
 ("K14", "a draw by S1's rule expected to carry ST0 and ST1", "check", None,
  '    if rr["Y"][:2] != "10":\n        bad.append("ST0/ST1 %s, not 10 (untextured)" % rr["Y"][:2])\n    return bad',
  '    if rr["Y"][:2] != "11":\n        bad.append("ST0/ST1 %s, not 10 (untextured)" % rr["Y"][:2])\n    return bad',
  "s4_pre_zero"),
 ("K15", "O1's first P2 expected to send 2 tables in the flat mode", "check", None,
  '"o1p4_reset": 0, "o1p4_p2a": 1,', '"o1p4_reset": 0, "o1p4_p2a": 2,',
  "o1p4_p2a sent 1 table(s), not 2"),
 ("K16", "the reuse arms expected to transform 3 keys, not 4", "check", None,
  "(nd, nd - 4, 4, 0, 0, 0)", "(nd, nd - 3, 3, 0, 0, 0)", "reuse totals"),
 ("K17", "the unset line expected to say mode 1", "check", None,
  '("nv10: mode 0, scope nv10s4_probe.exe', '("nv10: mode 1, scope nv10s4_probe.exe',
  "u4: unset, the candidate's log differs"),
 ("K18", "the blend's destination term dropped from the model", "check", None,
  "    return min(255, ((a_src * (fac(sf) + 1)) >> 8) + ((d * (fac(df) + 1)) >> 8))",
  "    return min(255, ((a_src * (fac(sf) + 1)) >> 8))", "over the bound"),
 ("K19", "the other modes' P4 expected over 255 LSB from GL", "check", None,
  "if lit and wa < 250.0:", "if lit and wa < 255.5:", "S1's rule is not >= 250 LSB"),
 ("K20", "one texel of the lobe downloaded into TMU0 changed (s4v.dump)", "data", "s4v.dump", None,
  None, "not the lobe's texels"),
 ("K21", "p4span's vertex 0: q/w changed (s4v.dump)", "data", "s4v.dump", None, None,
  "p4span: vertex 0"),
 ("K22", "s4v's p4 line: no render start without TMU0's scale", "data", "s4v.icdlog",
  "render starts with no TMU0 scale 1", "render starts with no TMU0 scale 0", "s4v: the ICD's counts"),
 ("K23", "one vertex line of u4's Glide stream changed (the unset path)", "data", "u4.dump", None,
  None, "u4 vs r4: the recorder's dumps differ"),
 ("K24", "s4dr's reuse totals: one draw fewer reused", "data", "s4dr.icdlog",
  "75 draw(s) keyed: 71 reused", "75 draw(s) keyed: 70 reused", "s4dr: reuse totals"),
 ("K25", "the probe's H at hspan's first grid point changed (s4v.out)", "data", "s4v.out",
  "HV hspan 480 0,0,0.5,1 ", "HV hspan 480 0,0,0.25,1 ", "vertex 0 (grid 0)"),
 ("K26", "one vertex line of s4on's Glide stream changed (RETROGL_NV10=1)", "data", "s4on.dump",
  None, None, "RETROGL_NV10=1 is not the flat mode"),
 ("K27", "s4rat's totals: one draw fewer with source alpha 0", "data", "s4rat.icdlog",
  "drawn with source alpha 0 16,", "drawn with source alpha 0 15,", "s4rat: the ICD's counts"),
 ("K28", "p4noscale's blend changed (s4v.dump, draw 68)", "data", "s4v.dump", None, None,
  "p4noscale"),
 ("K29", "s4_pre_zero's draw textured on TMU1 (s4v.dump, draw 67)", "data", "s4v.dump", None, None,
  "s4_pre_zero"),
 ("K30", "one line of u4d's C:\\retrogl.log changed (the unset path)", "data", "u4d.icdlog",
  "wglSetPixelFormat: iPixelFormat=6", "wglSetPixelFormat: iPixelFormat=5",
  "u4d vs r4d: C:\\retrogl.log differs"),
 ("K31", "u4's extension string names GL_NV_register_combiners (the unset path)", "data", "u4.out",
  None, None, "u4 vs r4: the extension string differs"),
 ("K32", "a second nv10 line in u4's C:\\retrogl.log (the unset path)", "data", "u4.icdlog", None,
  None, "u4: unset, the candidate's log differs"),
 ("K33", "the end-to-end bound 1.0 + 2 LSB (EXPECTED TO SURVIVE: the run's worst source alpha "
  "error is 3.000 LSB, p4n's, = 1.0 + 2 - the bound's 3.02 is the lobe's dense bilinear maximum, "
  "not the run's)", "check", None, "BOUND = 3.02 ", "BOUND = 1.0 ", "over the bound"),
]


def draw_line(lines, n):
    return next(j for j, x in enumerate(lines) if x.startswith("draw %d:" % n))


def edit(mid, t):
    """the data mutants that need the file's structure: (old, new) for one replace (a line's own
    CR, if the file has CRLF line ends, is kept out of the edit and put back)"""
    o, n = edit1(mid, t.replace("\r\n", "\n"))
    if "\r\n" in t:
        o, n = o.replace("\n", "\r\n"), n.replace("\n", "\r\n")
    return o, n


def edit1(mid, t):
    lines = t.split("\n")
    if mid == "K20":                          # the lobe's download: one lit texel + 1
        k = next(j for j, x in enumerate(lines) if x.startswith("tex 0 30000 6 6 0 2 3 64 64 "))
        ws = lines[k].split(" ")
        d = ws[-1]
        i = next(i for i in range(0, len(d), 2) if d[i:i + 2] != "00")
        ws[-1] = d[:i] + "%02x" % ((int(d[i:i + 2], 16) + 1) & 0xff) + d[i + 2:]
        return lines[k], " ".join(ws)
    if mid == "K21":                          # p4span = draw 57; its first vertex line
        k = draw_line(lines, 57) + 1
        assert lines[k].startswith("w ") and " 50=3d800000" in lines[k], lines[k]
        return lines[k], lines[k].replace(" 50=3d800000", " 50=3d900000")
    if mid == "K28":                          # p4noscale = draw 68
        k = draw_line(lines, 68)
        assert "[34/0 3 1 0 3 1 0]" in lines[k]
        return lines[k], lines[k].replace("[34/0 3 1 0 3 1 0]", "[34/0 3 1 0 4 0 0]")
    if mid == "K29":                          # s4_pre_zero = draw 67
        k = draw_line(lines, 67)
        assert lines[k].endswith(" Y1000"), lines[k][-20:]
        return lines[k], lines[k][:-5] + "Y1100"
    if mid in ("K23", "K26"):                 # a vertex line in the middle of the stream
        k = next(j for j in range(len(lines) // 2, len(lines)) if lines[j].startswith("w "))
        ws = lines[k].split(" ")
        ws[1] = ws[1][:-1] + ("0" if ws[1][-1] != "0" else "1")
        return lines[k], " ".join(ws)
    if mid == "K31":
        k = next(j for j, x in enumerate(lines) if x.startswith("EXTSTR "))
        return lines[k], lines[k] + " GL_NV_register_combiners"
    if mid == "K32":
        k = next(j for j, x in enumerate(lines) if x.startswith("nv10: mode 0, scope"))
        return lines[k], lines[k] + "\nnv10 p4: drawn 0"
    raise KeyError(mid)


def run(i):
    mid, what, kind, f, old, new, want = i
    d = os.path.join(OUT, mid)
    shutil.rmtree(d, ignore_errors=True)
    os.makedirs(d)
    chk, out = CHECK, os.path.join(d, "s4")
    shutil.copytree(RUN, out, symlinks=True)
    if kind == "check":
        t = open(CHECK).read()
        n = t.count(old)
        if n != 1:
            return f"{mid} {what}: SETUP ERROR - pattern found {n} times in the checker"
        chk = os.path.join(d, "nv10s4_check.py")
        open(chk, "w").write(t.replace(old, new))
    elif kind == "data":
        p = os.path.join(out, f)
        t = open(p, encoding="latin-1", newline="").read()
        if old is None:
            old, new = edit(mid, t)
        n = t.count(old)
        if n < 1:
            return f"{mid} {what}: SETUP ERROR - pattern not found in {f}"
        open(p, "w", encoding="latin-1", newline="").write(t.replace(old, new, 1))
    r = subprocess.run([sys.executable, "-I", chk, out], capture_output=True, text=True, timeout=3600)
    fails = [ln.strip() for ln in r.stdout.splitlines() if re.match(r"\s*FAIL\b", ln)]
    passed = r.returncode == 0 and r.stdout.rstrip().endswith("RESULT: PASS")
    crashed = "Traceback (most recent call last)" in r.stderr
    shutil.rmtree(d, ignore_errors=True)
    if mid == "K0":
        return f"{mid} {what}: {'PASSED as it must' if passed else 'FAILED - the control is broken'} (rc {r.returncode})"
    hit = [x for x in fails if want in x]
    v = ("CRASHED (a traceback, no verdict)" if crashed else "KILLED" if not passed and hit else
         "KILLED, but no FAIL line names it" if not passed else "SURVIVED")
    return (f"{mid} {what}: {v} (rc {r.returncode}; {len(fails)} FAIL line(s); the one that names "
            f"it: {hit[0][:240] if hit else '-'})")


with cf.ThreadPoolExecutor(max_workers=8) as ex:
    res = list(ex.map(run, M))
print("\n".join(res))
k = sum(1 for r in res if ": KILLED (" in r)
print(f"TOTAL {len(M) - 1} mutants, {k} killed by a FAIL line naming them; control "
      + ("passed" if "PASSED as it must" in res[0] else "NOT passed"))
