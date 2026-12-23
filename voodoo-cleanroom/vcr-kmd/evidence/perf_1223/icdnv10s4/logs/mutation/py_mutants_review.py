"""The mutation check of the S4 review's part of tests/python/test_icd_nv10_source.py (2026-12-23):
the twelve test_s4r_* functions, plus the two S4 tests the review changed (the harness's and the
MD5SUMS one).

  - W1-W13: the fork's text at the review's head 6406e7a edited through _src7 (fxnvsetup.h,
    fxnvdraw.c, fxvb.c, fxdrv.h);
  - G1, G2: git's answers (_changed, _parent);
  - B0-B4: the DLL 26623b36 replaced by S4's or the S3 review's, or patched (B0, a changed PE time
    stamp, is a control for the DLL tests alone - the Wine verdict and the live run name one md5 and
    rightly refuse every other DLL; B2 renames one import, B3 one export);
  - V1-V12: the Wine verdicts (logs/wine_review: the review's DLL, S4's DLL, S3's arms) edited, in a
    copy;
  - T1-T7: the harness (tools/nv10s4_probe.c, nv10s4_check.py) edited, in a copy;
  - L1-L5: the live DOOM 3 run (logs/d3_review) edited, in a copy;
  - R1-R5: the R2 runs (logs/r2) edited, in a copy;
  - M1-M4: MD5SUMS, against a control folder that passes unmutated.

Every test runs against each mutant but the MD5SUMS one, which the M mutants run alone after the
control. A mutant is killed when one test fails (a skip is not a kill).
Usage: python3 py_mutants_review.py <scratch dir>"""
import hashlib, importlib.util, json, os, re, shutil, sys
WT = "/home/voidsstr/development/retro-agent/.claude/worktrees/q2once"
sys.path.insert(0, f"{WT}/tests/python")
spec = importlib.util.spec_from_file_location("nvsrc", f"{WT}/tests/python/test_icd_nv10_source.py")
t = importlib.util.module_from_spec(spec)
spec.loader.exec_module(t)
OUT = sys.argv[1]
os.makedirs(OUT, exist_ok=True)
G = t.GLIDE
S4, S4R = t.S4, t.S4R


def by_content(fn):
    cache = {}

    def w(path):
        k = hashlib.md5(open(path, "rb").read()).hexdigest()
        if k not in cache:
            cache[k] = fn(path)
        return cache[k]
    return w


t._disasm, t._imports, t._exports = by_content(t._disasm), by_content(t._imports), by_content(t._exports)
MD5T = "test_s4_the_evidence_folder_holds_what_its_md5sums_say"
TESTS = [getattr(t, n) for n in sorted(dir(t)) if n.startswith("test_s4r_")] + \
    [t.test_s4_the_harness_runs_s4s_cases]
assert len(TESTS) == 13, [f.__name__ for f in TESTS]


def run(tests=TESTS):
    fails, skips = [], []
    for f in tests:
        try:
            f()
        except t.pytest.skip.Exception as e:
            skips.append(f"{f.__name__} ({e})")
        except Exception:
            fails.append(f.__name__)
    return fails, skips


base, skips = run()
print(f"unmutated: failing {base}, skipped {skips}", flush=True)
assert base == [] and skips == [], "the unmutated tests must pass, none skipped"
log, killed, n = [], 0, 0


def record(name, fails, sk=(), control=False):
    global n, killed
    if control:
        log.append(f"{name}: {'SURVIVED as it must' if not fails else 'KILLED - A CONTROL MUST SURVIVE'}"
                   f" ({', '.join(fails) or '-'})" + (f" [skipped: {'; '.join(sk)}]" if sk else ""))
        print(log[-1], flush=True)
        return
    n += 1
    killed += bool(fails)
    log.append(f"{name}: {'KILLED' if fails else 'SURVIVED'} ({', '.join(fails) or '-'})"
               + (f" [skipped: {'; '.join(sk)}]" if sk else ""))
    print(log[-1], flush=True)


# ---- W1-W13: the fork's text at the review's head ----
real_src7 = t._src7


def fake7(path, edits):
    def fake(ref, p):
        txt = real_src7(ref, p)
        if ref == S4R and p == path:
            for old, new in edits:
                assert txt.count(old) == 1, (path, old[:60], txt.count(old))
                txt = txt.replace(old, new)
        return txt
    return fake


SU, ND, VB, DH = f"{G}/fxnvsetup.h", f"{G}/fxnvdraw.c", f"{G}/fxvb.c", f"{G}/fxdrv.h"
WSRC = [
 ("W1 P4's setup does not put its render start in front (fxnvsetup.h fxnv_p4_setup)", SU,
  "   if (tnl->Driver.Render.Start == fxCheckTexSizes)\n      tnl->Driver.Render.Start = fxnv_p4_start;\n", ""),
 ("W2 the install unconditional - over a software render start too (fxnv_p4_setup)", SU,
  "   if (tnl->Driver.Render.Start == fxCheckTexSizes)\n      tnl->Driver.Render.Start = fxnv_p4_start;\n",
  "   tnl->Driver.Render.Start = fxnv_p4_start;\n"),
 ("W3 fxnv_p4_start never takes itself out (fxnvsetup.h)", SU,
  "   else\n      TNL_CONTEXT(ctx)->Driver.Render.Start = fxCheckTexSizes;\n", ""),
 ("W4 TMU0's scale saved at every render start, not once per draw (fxnvSpecRenderStart)", SU,
  "      if (!fxMesa->nvP4Put) {", "      if (GL_TRUE) {"),
 ("W5 the lobe's scale saved, not the one found (fxnvSpecRenderStart)", SU,
  "         fxMesa->nvP4Scale[0] = fxMesa->s0scale;", "         fxMesa->nvP4Scale[0] = ti->sScale;"),
 ("W6 the restore leaves nvP4Put set (fxnvSpecDrawn)", SU, "   fxMesa->nvP4Put = GL_FALSE;\n", ""),
 ("W7 a render start with no TMU0 scale not counted (fxnvSpecRenderStart)", SU,
  "         fxnv_p4_noscale++;\n", ""),
 ("W8 fxnvSpecRenderStart extern again (fxnvsetup.h)", SU,
  "static void\nfxnvSpecRenderStart(GLcontext *ctx)", "void\nfxnvSpecRenderStart(GLcontext *ctx)"),
 ("W9 P4's coordinate array a file-scope static again (fxnvsetup.h)", SU,
  "static void fxnv_p4_start(GLcontext *ctx);", "static void fxnv_p4_start(GLcontext *ctx);\nstatic GLuint fxnv_p4_cap;"),
 ("W10 the teardown leaves the array's size (fxnvSpecFree)", SU,
  "      _mesa_vector4f_free(&fxMesa->nvP4Vec);\n      fxMesa->nvP4Cap = 0;\n",
  "      _mesa_vector4f_free(&fxMesa->nvP4Vec);\n"),
 ("W11 the restore never called (fxnvdraw.c fxnv_run)", ND,
  "   if (fxMesa->nvP4Put)\n      fxnvSpecDrawn(ctx);\n", ""),
 ("W12 S4's hook back in fxCheckTexSizes (fxvb.c)", VB,
  "   if (fxMesa->lsCandidate)\n      fxlsTryRender(ctx);\n}",
  "   if (fxMesa->lsCandidate)\n      fxlsTryRender(ctx);\n   if (fxMesa->d3state == FXD3S_NV_SPEC)\n"
  "      fxnvSpecRenderStart(ctx);\n}"),
 ("W13 a member added after nvP4Put (fxdrv.h)", DH,
  "   GLboolean nvP4Put;\n", "   GLboolean nvP4Put;\n   GLuint nvSpareR;\n"),
]
for name, path, old, new in WSRC:
    cnt = real_src7(S4R, path).count(old)
    if cnt != 1:
        raise SystemExit(f"{name}: SETUP ERROR - pattern found {cnt} times in {path}")
for name, path, old, new in WSRC:
    t._src7 = fake7(path, [(old, new)])
    try:
        fails, sk = run()
    finally:
        t._src7 = real_src7
    record(name, fails, sk)

# ---- G1, G2: git's answers ----
real_changed, real_parent = t._changed, t._parent


def fake_changed(c, a, b):
    r = real_changed(c, a, b)
    return r | {f"{G}/fxtris.c"} if (a, b) == (S4, S4R) else r


t._changed = fake_changed
try:
    fails, sk = run()
finally:
    t._changed = real_changed
record("G1 git reports fxtris.c changed by the review", fails, sk)


def fake_parent(c, ref):
    return t.S3FIX if ref == S4R else real_parent(c, ref)


t._parent = fake_parent
try:
    fails, sk = run()
finally:
    t._parent = real_parent
record("G2 the review not on S4 (its parent the S3 review's 7e8a6e2)", fails, sk)


# ---- B0-B4: the DLL ----
def dll_mutant(name, p, m, control=False, tests=TESTS):
    old = (t.DLL7, t.DLL7_MD5)
    t.DLL7, t.DLL7_MD5 = p, m
    try:
        fails, sk = run(tests)
    finally:
        t.DLL7, t.DLL7_MD5 = old
    record(name, fails, sk, control)


def patched(name, edit):
    data = bytearray(t.DLL7.read_bytes())
    edit(data)
    p = t.Path(OUT) / f"{name}.dll"
    p.write_bytes(bytes(data))
    return p, hashlib.md5(bytes(data)).hexdigest()


pe = int.from_bytes(t.DLL7.read_bytes()[0x3C:0x40], "little")


def stamp(b):
    b[pe + 8] ^= 0x01


def rename(old, new):
    def e(b):
        i = bytes(b).index(old)
        assert bytes(b).count(old) == 1 and len(old) == len(new)
        b[i:i + len(old)] = new
    return e


def export_name_offset(b, want):
    """the file offset of one name in the PE export directory's name table"""
    u32 = lambda o: int.from_bytes(b[o:o + 4], "little")
    nsec, optsz = int.from_bytes(b[pe + 6:pe + 8], "little"), int.from_bytes(b[pe + 20:pe + 22], "little")
    secs = pe + 24 + optsz

    def r2o(rva):
        for k in range(nsec):
            s = secs + 40 * k
            va, vsz, rsz, raw = u32(s + 12), u32(s + 8), u32(s + 16), u32(s + 20)
            if va <= rva < va + max(vsz, rsz):
                return rva - va + raw
        raise ValueError(rva)
    e = r2o(u32(pe + 24 + 96))                       # PE32: data directory 0, the exports
    no = r2o(u32(e + 32))
    for k in range(u32(e + 24)):
        o = r2o(u32(no + 4 * k))
        if bytes(b[o:b.index(b"\0", o)]) == want:
            return o
    raise KeyError(want)


def export_rename(b):
    o = export_name_offset(b, b"glBegin")
    b[o + 6] = ord("N")


DLLT = [t.test_s4r_the_dll_carries_the_review_and_no_sse2, t.test_s4r_the_dll_imports_and_exports_what_0_1_105_does,
        t.test_s4r_the_unset_render_start_is_0_1_105s_code]
dll_mutant("B0 control: the DLL with its PE time stamp changed (a rebuild; the DLL tests alone)",
           *patched("b0", stamp), control=True, tests=DLLT)
dll_mutant("B1 S4's DLL (2f1a1a9c) where the review's should be", t.DLL6, t.DLL6_MD5)
dll_mutant("B2 one import renamed (KERNEL32's GetTickCount -> GetTickCounu)",
           *patched("b2", rename(b"GetTickCount\0", b"GetTickCounu\0")))
dll_mutant("B3 one export renamed in the export name table (glBegin -> glBegiN)", *patched("b3", export_rename))
dll_mutant("B4 the S3 review's DLL (65630394: the same fxCheckTexSizes, no P4)", t.DLL5, t.DLL5_MD5)


# ---- V1-V12: the Wine verdicts ----
def wine_copy(name, src, edit):
    d = t.Path(OUT) / name
    shutil.rmtree(d, ignore_errors=True)
    d.mkdir(parents=True)
    txt = src.read_text()
    for old, new in edit:
        if old.startswith("^"):
            assert len(re.findall(old, txt, re.M)) >= 1, old
            txt = re.sub(old, new, txt, count=1, flags=re.M)
        else:
            assert txt.count(old) >= 1, old
            txt = txt.replace(old, new, 1)
    p = d / src.name
    p.write_text(txt)
    return p


real_w = {"new": t.WINE6, "s3": t.WINE6_S3, "old": t.WINE6_OLD}
attr = {"new": "WINE6", "s3": "WINE6_S3", "old": "WINE6_OLD"}
for name, which, edit in [
        ("V1 the review's verdict FAIL", "new", [("\nRESULT: PASS\n", "\nRESULT: FAIL\n")]),
        ("V2 the review's verdict on S4's DLL (its md5)", "new", [(t.DLL7_MD5, t.DLL6_MD5)]),
        ("V3 s4v counts 2 render starts with no TMU0 scale (S4's value)", "new",
         [("; 3 render start(s) found no TMU0 scale", "; 2 render start(s) found no TMU0 scale")]),
        ("V4 p4sw's check missing (P4 after a software draw)", "new", [(r"^s4v   p4sw      after s4_pre_sw.*\n", "")]),
        ("V5 the lobe downloaded once (not evicted)", "new",
         [("p4evict   the lobe evicted from TMU0 and downloaded again: 2 downloads",
           "p4evict   the lobe evicted from TMU0 and downloaded again: 1 downloads")]),
        ("V6 the RGB-writing P4 matched as spec", "new", [("unknown 1 (p4rgb:", "unknown 0 (p4rgb:")]),
        ("V7 p4n's source alpha 3.6 LSB (within 3.02 + 2, over 3.02 + 0.5: R8)", "new",
         [(r"^(s4v   p4n      .*? source alpha max )\s*\S+", r"\g<1>3.600")]),
        ("V8 p4span's lit source alpha 1.3 LSB (over 0.68 + 0.5: R8)", "new",
         [(r"^(s4v   p4span   .*? source alpha max\s+\S+ LSB \(lit )\s*\S+\)", r"\g<1>1.300)")]),
        ("V9 the reuse arm: 208 of 218 in s4vr (s4dr's)", "new", [("209 of 218 draws reused", "208 of 218 draws reused")]),
        ("V10 S4's DLL passing the review's harness", "old", [("\nRESULT: FAIL\n", "\nRESULT: PASS\n")]),
        ("V11 S4's DLL failing on a third line too", "old",
         [("\nRESULT: FAIL\n", "\nRESULT: FAIL\n  FAIL s4v: p4evict - one download\n")]),
        ("V12 S3's checker on this DLL: the reuse arm's comparison missing", "s3", [("\nsame s3vr s3v ", "\nsome s3vr s3v ")])]:
    p = wine_copy(name.split()[0].lower(), real_w[which], edit)
    setattr(t, attr[which], p)
    try:
        fails, sk = run()
    finally:
        for k, a in attr.items():
            setattr(t, a, real_w[k])
    record(name, fails, sk)


# ---- T1-T7: the harness ----
def tools_copy(name, f, old, new):
    d = t.Path(OUT) / name
    shutil.rmtree(d, ignore_errors=True)
    (d / "tools").mkdir(parents=True)
    for g in ("nv10s4_probe.c", "nv10s4_check.py", "nv10s4_wine.sh", "nv10s4_eval.c", "nv10s3_probe.c",
              "nv10s3_wine.sh", "nv10s3_check.py"):
        shutil.copy(t.CR / "tools" / g, d / "tools" / g)
    p = d / "tools" / f
    txt = p.read_text()
    assert txt.count(old) == 1, (f, old)
    p.write_text(txt.replace(old, new))
    return d


real_cr = t.CR
for name, f, old, new in [
        ("T1 p4noscale2 dropped from the probe", "nv10s4_probe.c",
         'p4_draw("p4noscale2", 1, tx_bump_s, tx_ncube, hspan, 4, 0);', ""),
        ("T2 the feedback entry points not loaded (S4's crash)", "nv10s4_probe.c",
         "   LOAD(glFeedbackBuffer);\n   LOAD(glRenderMode);\n", ""),
        ("T3 the checker's no-scale count back to S4's 1", "nv10s4_check.py",
         'NOSCALE = {"s4v": 3, "s4d": 2}', "NOSCALE = 1"),
        ("T4 the model's own error tier dropped (R8)", "nv10s4_check.py",
         "elif wa > BOUND + ROUND or wl > LIT + ROUND:", "elif False:"),
        ("T5 the eviction fill 128 textures (no eviction)", "nv10s4_probe.c", "#define NEV 136", "#define NEV 128"),
        ("T6 p2flat_v over a paletted map (no road to 0)", "nv10s4_probe.c",
         'p2_draw("p2flat_v", 1, tx_flatv, tx_ncube, lv_var);', 'p2_draw("p2flat_v", 1, tx_bump_s, tx_ncube, lv_var);'),
        ("T7 p4rgb with an alpha-only mask (a plain P4)", "nv10s4_probe.c",
         "   state(1, P_GL_DST_ALPHA, P_GL_SRC_ALPHA, 1, 1);\n   u2d(0, tx_bump_s);\n   u1h(tx_ncube, hspan, 4, 0);\n"
         "   p_glColor4f(PRI[0], PRI[1], PRI[2], PRI[3]);\n   prog_P4();",
         "   state(1, P_GL_DST_ALPHA, P_GL_SRC_ALPHA, 0, 1);\n   u2d(0, tx_bump_s);\n   u1h(tx_ncube, hspan, 4, 0);\n"
         "   p_glColor4f(PRI[0], PRI[1], PRI[2], PRI[3]);\n   prog_P4();")]:
    t.CR = tools_copy(name.split()[0].lower(), f, old, new)
    try:
        fails, sk = run()
    finally:
        t.CR = real_cr
    record(name, fails, sk)


# ---- L1-L5: the live DOOM 3 run ----
def dir_copy(name, src, f, edit):
    d = t.Path(OUT) / name
    shutil.rmtree(d, ignore_errors=True)
    shutil.copytree(src, d)
    p = d / f
    txt = p.read_text()
    out = edit(txt)
    assert out != txt, name
    p.write_text(out)
    return d


def jedit(fn):
    def e(txt):
        j = json.loads(txt)
        fn(j)
        return json.dumps(j)
    return e


real_d3 = t.D3RUN7
for name, f, edit in [
        ("L1 S4's checker's verdict FAIL on the review's run", "run43_check.json", jedit(lambda j: j.update({"pass": False}))),
        ("L2 the run on S4's DLL", "run43_run.txt", lambda s: s.replace(t.DLL7_MD5, t.DLL6_MD5)),
        ("L3 two lobe tables made", "run43_retrogl.log", lambda s: s.replace("lobe tables made 1;", "lobe tables made 2;")),
        ("L4 a P4 at the corner (unit 1 not the cube)", "run43_retrogl.log",
         lambda s: s.replace("unit 1 not the normalisation cube 0,", "unit 1 not the normalisation cube 5,")),
        ("L5 half as many render starts with no TMU0 scale (not S4's share)", "run43_retrogl.log",
         lambda s: re.sub(r"render starts with no TMU0 scale (\d+)$",
                          lambda m: f"render starts with no TMU0 scale {int(m.group(1)) // 2}", s, flags=re.M))]:
    t.D3RUN7 = dir_copy(name.split()[0].lower(), real_d3, f, edit)
    try:
        fails, sk = run()
    finally:
        t.D3RUN7 = real_d3
    record(name, fails, sk)

# ---- R1-R5: the R2 runs ----
real_r2 = t.R2RUN
for name, f, edit in [
        ("R1 the P4 starts with no scale after a state-1 write", "run41_retrogl.log",
         lambda s: s.replace("the last scale write by state 3 (0)", "the last scale write by state 1 (0)")),
        ("R2 one state-3 scale write not 0", "run41_retrogl.log",
         lambda s: re.sub(r"(r2 state 3: _NEW_TEXTURE TMU0 scale writes (\d+) \(of them 0: )(\d+)",
                          lambda m: m.group(1) + str(int(m.group(3)) - 1), s)),
        ("R3 0.1.105's ARB path drawing TMU0 coordinates at scale 0", "run42_retrogl.log",
         lambda s: re.sub(r"(r2 state 3: .*of those carrying TMU0 coordinates )0$", r"\g<1>5", s, flags=re.M)),
        ("R4 the instrumentation's P4 needle S4's (not in the review's source)", "instrument.py",
         lambda s: s.replace('sub("fxnvsetup.h", "      if (!(fxMesa->s0scale > 0.0f) || !(fxMesa->t0scale > 0.0f))\\n         fxnv_p4_noscale++;"',
                             'sub("fxnvsetup.h", "      if (!(fxMesa->s0scale > 0.0f) || !(fxMesa->t0scale > 0.0f)) {\\n         fxnv_p4_noscale++;"')),
        ("R5 run 41 on another DLL", "run41_run.txt", lambda s: s.replace(t.R2_DLL_MD5, t.DLL7_MD5))]:
    t.R2RUN = dir_copy(name.split()[0].lower(), real_r2, f, edit)
    try:
        fails, sk = run()
    finally:
        t.R2RUN = real_r2
    record(name, fails, sk)


# ---- M1-M4: MD5SUMS, against a control folder that passes ----
src = open(f"{WT}/tests/python/test_icd_nv10_source.py").read()
body = src[src.index(f"def {MD5T}():"):]
body = body[:body.index("\n\n\n")]
NEED = [t.DLL6.name, t.DLL7.name] + [x for x in re.findall(r'"(logs/[^"]+|README\.md)"', body)]
assert len(NEED) == 44, len(NEED)   # the two DLLs, S4's 21 other names and the review's 21


def md5_dir(name, listed, change=None, extra=()):
    d = t.Path(OUT) / name
    shutil.rmtree(d, ignore_errors=True)
    (d / "logs/wine_review").mkdir(parents=True)
    shutil.copy(real_w["new"], d / "logs/wine_review/s4_results.txt")
    sums = []
    for nm in list(listed) + list(extra):
        p = d / nm
        md5 = hashlib.md5(p.read_bytes()).hexdigest() if p.exists() else \
            hashlib.md5(nm.encode()).hexdigest()
        if nm == t.DLL6.name:
            md5 = t.DLL6_MD5
        if nm == t.DLL7.name:
            md5 = t.DLL7_MD5
        sums.append(f"{md5}  {nm}")
    (d / "MD5SUMS").write_text("\n".join(sums) + "\n")
    if change:
        with open(d / change, "a") as fh:
            fh.write("changed after MD5SUMS\n")
    return d


def with_evid(d, tests):
    old = t.EVID4
    t.EVID4 = d
    try:
        return run(tests)
    finally:
        t.EVID4 = old


MT = [getattr(t, MD5T)]
ctl, ctl_sk = with_evid(md5_dir("m0evid", NEED), MT)
assert ctl == [] and ctl_sk == [], ("the control folder must pass", ctl, ctl_sk)
log.append(f"M0 control: a folder whose MD5SUMS lists every file the test names ({len(NEED)}): passed")
fails, sk = with_evid(md5_dir("m1evid", [x for x in NEED if x != t.DLL7.name]), MT)
record("M1 MD5SUMS without the review's DLL", fails, sk)
fails, sk = with_evid(md5_dir("m2evid", NEED, change="logs/wine_review/s4_results.txt"), MT)
record("M2 the review's Wine verdict changed after MD5SUMS was written", fails, sk)
fails, sk = with_evid(md5_dir("m3evid", [x for x in NEED if "py_mutants_review" not in x]), MT)
record("M3 MD5SUMS without this mutation log", fails, sk)
fails, sk = with_evid(md5_dir("m4evid", NEED, extra=("opengl32_retail_v0.1.107-nv10_65630394.dll",)), MT)
record("M4 MD5SUMS listing a third DLL", fails, sk)

log.append(f"TOTAL {n} mutants, {killed} killed")
by = {f.__name__: [] for f in TESTS + MT}
for ln in log:
    m = re.match(r"([WGBVTLRM]\d+) .*: KILLED \((.*?)\)(?: \[|$)", ln)
    if m:
        for f in m.group(2).split(", "):
            if f in by:
                by[f].append(m.group(1))
log.append(f"per test ({len(by)}): the mutants each one fails under")
for f, ms in by.items():
    log.append(f"  {f}: {len(ms)} ({', '.join(ms) or 'NONE'})")
log.append(f"tests no mutant fails: {sum(1 for ms in by.values() if not ms)}")
print("\n".join(log))
