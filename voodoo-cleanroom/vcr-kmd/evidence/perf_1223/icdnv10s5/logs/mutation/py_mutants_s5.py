"""The mutation check of the S5 part of tests/python/test_icd_nv10_source.py (2026-12-24): the ten
test_s5_* functions. THE REVIEW's run (30e2152, the DLL f4cc1a6b; this file's output is
py_mutants_s5.txt, S5's own run on 5f1b383 / 828d3c0a is py_mutants_s5_5f1b383.txt): the mutants
whose edit the head-state tests now read at 30e2152 (W2-W4, W6, W7, W9-W11) edit 30e2152's text
(W7 and W11 every commit's), and W13-W16, G3, G4, P2, B4, V11-V13 and L8 are the review's own.

  - W1-W12: the fork's text at 5f1b383 (and 2dfbe4a) edited through _src8 (fxdd.c, fxdrv.h,
    fxnvdraw.c, fxnvratio.h, fxnvsetup.h, fxtris.c);
  - G1, G2: git's answers (_changed, _parent);
  - P1: the pin (tests/native/fxnvratio_pin.h) a stale copy;
  - B0-B4: the DLL f4cc1a6b replaced by the first build's (0ea633ca, from 2dfbe4a), or by S5's
    pre-review build (828d3c0a, from 5f1b383: B4), or patched
    (B0, a changed PE time stamp, is a control for the DLL tests alone; B2 renames one import, B3
    changes one export's name);
  - V1-V10: the Wine verdicts (logs/wine) edited, in a copy;
  - T1, T2: the trace checker and the Wine checker (tools/) edited, in a copy;
  - L1-L7: the live DOOM 3 run (logs/d3) edited, in a copy;
  - M1-M5: MD5SUMS, against a control folder that passes unmutated.

The reference DLLs the DLL tests compare with (0.1.105's a73eb2b5 and the S4 review's 26623b36)
are not in this checkout's evidence folders (never committed); they are read from the copies
given on the command line. Every S5 test but the MD5SUMS one runs against each mutant; the MD5SUMS
mutants run that test alone, after the control. A mutant is killed when one test fails (a skip is
not a kill).
Usage: python3 py_mutants_s5.py <scratch dir> <0.1.105 DLL> <S4 review DLL> <the first S5 build's DLL>
       <S5's pre-review DLL 828d3c0a>"""
import hashlib, importlib.util, json, os, re, shutil, sys
WT = "/home/voidsstr/development/retro-agent/.claude/worktrees/nv10s5"
sys.path.insert(0, f"{WT}/tests/python")
spec = importlib.util.spec_from_file_location("nvsrc", f"{WT}/tests/python/test_icd_nv10_source.py")
t = importlib.util.module_from_spec(spec)
spec.loader.exec_module(t)
OUT = sys.argv[1]
os.makedirs(OUT, exist_ok=True)
t.DLL105, t.DLL7 = t.Path(sys.argv[2]), t.Path(sys.argv[3])
B1DLL = t.Path(sys.argv[4])
S5DLL = t.Path(sys.argv[5])
assert hashlib.md5(t.DLL105.read_bytes()).hexdigest() == t.DLL105_MD5
assert hashlib.md5(t.DLL7.read_bytes()).hexdigest() == t.DLL7_MD5
assert hashlib.md5(B1DLL.read_bytes()).hexdigest() == t.DLL8B1_MD5
assert hashlib.md5(S5DLL.read_bytes()).hexdigest() == t.DLL8S_MD5
G = t.GLIDE
S5, S5H, S5R = t.S5, t.S5H, t.S5R


def by_content(fn):
    cache = {}

    def w(path):
        k = hashlib.md5(open(path, "rb").read()).hexdigest()
        if k not in cache:
            cache[k] = fn(path)
        return cache[k]
    return w


t._disasm, t._imports, t._exports = by_content(t._disasm), by_content(t._imports), by_content(t._exports)
MD5T = "test_s5_the_evidence_folder_holds_what_its_md5sums_say"
TESTS = [getattr(t, n) for n in sorted(dir(t)) if n.startswith("test_s5_") and n != MD5T]
assert len(TESTS) == 9, [f.__name__ for f in TESTS]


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
log, killed, n = [f"unmutated: the {len(TESTS)} tests pass, none skipped"], 0, 0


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


# ---- W1-W12: the fork's text ----
real_src8 = t._src8


def fake8(edits):
    def fake(ref, p):
        txt = real_src8(ref, p)
        for r, path, old, new in edits:
            if ref == r and p == path:
                assert txt.count(old) == 1, (path, old[:60], txt.count(old))
                txt = txt.replace(old, new)
        return txt
    return fake


DD, DH, ND, RH, SU, TR = (f"{G}/fxdd.c", f"{G}/fxdrv.h", f"{G}/fxnvdraw.c", f"{G}/fxnvratio.h",
                          f"{G}/fxnvsetup.h", f"{G}/fxtris.c")
WSRC = [
 ("W1 the hooks not put back after a make-current (fxdd.c fxSetupDDPointers, 5f1b383 undone)",
  [(S5H, DD, "   if (fxMesa->nvr)\n      fxnvRatioHooks(ctx);\n", "")]),
 ("W2 two of the ratio line's counters swapped (fxnvdraw.c fxnvDestroy: G sent and kept)",
  [(S5R, ND, "n[FXNVR_C_GSENT], n[FXNVR_C_GKEPT]", "n[FXNVR_C_GKEPT], n[FXNVR_C_GSENT]")]),
 ("W3 the fork's fxnvratio.h not the pin (H0 from 16 samples)",
  [(S5R, RH, "#define FXNVR_SAMPLES    32 ", "#define FXNVR_SAMPLES    16 ")]),
 ("W4 the ratio state made in every mode (fxnvdraw.c fxnvInstall)",
  [(S5R, ND, "advertised && fxnv10_mode_cur == FXNV_RATIO", "advertised")]),
 ("W5 the culled count read by another function too (fxtris.c)",
  [(S5H, TR, "static void fxRunPipeline( GLcontext *ctx )", "static int fxnv_x(void) { return (int) fxnv_culled; }\nstatic void fxRunPipeline( GLcontext *ctx )")]),
 ("W6 GPL text in a line S5 added (fxnvsetup.h)",
  [(S5R, SU, "fxnvRatioRun(GLcontext *ctx, GLuint st)\n{", "fxnvRatioRun(GLcontext *ctx, GLuint st)\n{\n   /* GNU General Public License */")]),
 ("W7 the new header includes <stdio.h> (fxnvratio.h at every commit)",
  [(r, RH, "#include <string.h>", "#include <string.h>\n#include <stdio.h>") for r in (S5, S5H, S5R)]),
 ("W8 a member added after the context's nvr (fxdrv.h)",
  [(S5H, DH, "struct fxnvr_ctx *nvr;", "struct fxnvr_ctx *nvr;\n   GLuint nvrSpare;")]),
 ("W9 the ratio line printed in every mode (fxnvdraw.c fxnvDestroy)",
  [(S5R, ND, "      if (fxnv10_mode_cur == FXNV_RATIO) {\n         const unsigned long *n = fxnvr_n;",
    "      if (1) {\n         const unsigned long *n = fxnvr_n;")]),
 ("W10 fxnvRatioRun called without the ratio state's test (fxnvdraw.c fxnvHwState)",
  [(S5R, ND, "if (fxMesa->nvr && fxnvRatioRun(ctx, (GLuint) st))", "if (fxnvRatioRun(ctx, (GLuint) st))")]),
 ("W11 the ratio mode draws P4 by S1's zero rule (fxnvratio.h fxnvr_p4_rule at every commit)",
  [(r, RH, "   return (m == FXNVR_MODE_FLAT || m == FXNVR_MODE_RATIO) ? FXNVS_P4_FLAT : FXNVS_P4_ZERO;",
    "   return m == FXNVR_MODE_FLAT ? FXNVS_P4_FLAT : FXNVS_P4_ZERO;") for r in (S5, S5H, S5R)]),
 ("W12 fxRunPipeline counts reason 10 as a skip, not as culled (fxtris.c)",
  [(S5H, TR, "            fxnv_culled++;\n", "            fxcm_skipped++;\n")]),
 ("W13 the review's class tables back at 64 x 64 (fxnvratio.h at 30e2152)",
  [(S5R, RH, "#define FXNVR_CLASS_SIZE  256 ", "#define FXNVR_CLASS_SIZE  64 ")]),
 ("W14 the effective draw's k the old tan 80 one (fxnvsetup.h fxnvr_p4_setup at 30e2152)",
  [(S5R, SU, "      r->setk = fxnvr_k_cls(d.cls);", "      r->setk = fxnvr_k_cls(3);")]),
 ("W15 every class over tan 80 (fxnvratio.h fxnvr_class_deg at 30e2152)",
  [(S5R, RH, "   return c == 0 ? 52.0 : c == 1 ? 73.5 : FXNVR_EFF_DEG;", "   return FXNVR_EFF_DEG;")]),
 ("W16 the review changed fxvb.c too (fx_emit_units at 30e2152)",
  [(S5R, f"{G}/fxvb.c", "return fxnvEmitUnits(ctx, st, ", "return fxnvEmitUnits(ctx, (st), ")]),
]
for name, edits in WSRC:
    for r, path, old, new in edits:
        cnt = real_src8(r, path).count(old)
        if cnt != 1:
            raise SystemExit(f"{name}: SETUP ERROR - pattern found {cnt} times in {path} at {r[:8]}")
for name, edits in WSRC:
    t._src8 = fake8(edits)
    try:
        fails, sk = run()
    finally:
        t._src8 = real_src8
    record(name, fails, sk)

# ---- G1, G2: git's answers ----
real_changed, real_parent = t._changed, t._parent


def fake_changed(c, a, b):
    r = real_changed(c, a, b)
    return r | {f"{G}/fxapi.c"} if (a, b) == (t.S4R, S5) else r


t._changed = fake_changed
try:
    fails, sk = run()
finally:
    t._changed = real_changed
record("G1 git reports fxapi.c changed by S5 too", fails, sk)


def fake_parent(c, ref):
    return t.S4 if ref == S5 else real_parent(c, ref)


t._parent = fake_parent
try:
    fails, sk = run()
finally:
    t._parent = real_parent
record("G2 S5 not on the S4 review's commit (its parent S4's 97ad2f9)", fails, sk)


def fake_changed3(c, a, b):
    r = real_changed(c, a, b)
    return r | {f"{G}/fxnvdraw.c"} if (a, b) == (S5H, S5R) else r


t._changed = fake_changed3
try:
    fails, sk = run()
finally:
    t._changed = real_changed
record("G3 git reports fxnvdraw.c changed by the review too", fails, sk)


def fake_parent4(c, ref):
    return S5 if ref == S5R else real_parent(c, ref)


t._parent = fake_parent4
try:
    fails, sk = run()
finally:
    t._parent = real_parent
record("G4 the review not on 5f1b383 (its parent 2dfbe4a)", fails, sk)


# ---- P1: the pin a stale copy ----
def pin_dir(name, edit):
    d = os.path.join(OUT, name)
    shutil.rmtree(d, ignore_errors=True)
    os.makedirs(d)
    for f in os.listdir(t.NATIVE):
        if f.endswith("_pin.h"):
            shutil.copy(t.NATIVE / f, d)
    p = os.path.join(d, "fxnvratio_pin.h")
    txt = open(p, encoding="latin-1").read()
    assert txt.count(edit[0]) == 1, edit[0]
    open(p, "w", encoding="latin-1").write(txt.replace(edit[0], edit[1]))
    return t.Path(d)


real_native = t.NATIVE
t.NATIVE = pin_dir("p1pin", ("   *shift = 4;\n", "   *shift = 2;\n"))
try:
    fails, sk = run()
finally:
    t.NATIVE = real_native
record("P1 the pin a stale copy (the 75-degree lobe at x2)", fails, sk)
t.NATIVE = pin_dir("p2pin", ("#define FXNVR_CLASS_SIZE  256 ", "#define FXNVR_CLASS_SIZE  64 "))
try:
    fails, sk = run()
finally:
    t.NATIVE = real_native
record("P2 the pin a stale copy (S5's pre-review class tables, 64 x 64)", fails, sk)


# ---- B0-B3: the DLL ----
def dll_mutant(name, p, m, control=False, tests=TESTS):
    old = (t.DLL8, t.DLL8_MD5)
    t.DLL8, t.DLL8_MD5 = p, m
    try:
        fails, sk = run(tests)
    finally:
        t.DLL8, t.DLL8_MD5 = old
    record(name, fails, sk, control)


def patched(name, edit):
    data = bytearray(t.DLL8.read_bytes())
    edit(data)
    p = t.Path(OUT) / f"{name}.dll"
    p.write_bytes(bytes(data))
    return p, hashlib.md5(bytes(data)).hexdigest()


pe = int.from_bytes(t.DLL8.read_bytes()[0x3C:0x40], "little")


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


DLLT = [t.test_s5_the_dll_carries_s5_and_no_sse2, t.test_s5_the_dll_imports_and_exports_what_0_1_105_does]
dll_mutant("B0 control: the DLL with its PE time stamp changed (a rebuild; the DLL tests alone)",
           *patched("b0", stamp), control=True, tests=DLLT)
dll_mutant("B1 the first S5 build's DLL (0ea633ca, from 2dfbe4a: no fxnvRatioHooks) where f4cc1a6b's should be",
           B1DLL, t.DLL8B1_MD5)
dll_mutant("B4 S5's pre-review DLL (828d3c0a, from 5f1b383: the 64 x 64 class tables) where f4cc1a6b's should be",
           S5DLL, t.DLL8S_MD5)
dll_mutant("B2 one import renamed (KERNEL32's GetTickCount -> GetTickCounu)",
           *patched("b2", rename(b"GetTickCount\0", b"GetTickCounu\0")))
dll_mutant("B3 one export renamed in the export name table (glBegin -> glBegiN)", *patched("b3", export_rename))


# ---- V1-V10: the Wine verdicts ----
def wine_copy(name, edits):
    d = t.Path(OUT) / name
    shutil.rmtree(d, ignore_errors=True)
    shutil.copytree(t.WINE8, d)
    for f, old, new in edits:
        p = d / f
        txt = p.read_text()
        if old.startswith("^"):
            assert len(re.findall(old, txt, re.M)) >= 1, old
            txt = re.sub(old, new, txt, count=1, flags=re.M)
        else:
            assert txt.count(old) >= 1, old
            txt = txt.replace(old, new, 1)
        p.write_text(txt)
    return d


real_w8 = t.WINE8
S5V, S4R_, S3R_, B1R, B8R = ("s5_results.txt", "s4_results.txt", "s3_results.txt",
                             "s5_results_old_dll_0ea633ca.txt", "s5_results_old_dll_828d3c0a.txt")
for name, edits in [
        ("V1 the S5 verdict FAIL", [(S5V, "\nRESULT: PASS", "\nRESULT: FAIL")]),
        ("V2 the S5 verdict on the first build's DLL (its md5)", [(S5V, t.DLL8_MD5, t.DLL8B1_MD5)]),
        ("V3 the unset arm not S4's DLL's", [(S5V, "^same u5  ou5: .*\n", "")]),
        ("V4 a cull where nvref lights a pair", [(S5V, "cull r_cull  : nvref's F = 0 at all 2016",
                                                 "cull r_cull  : nvref's F = 0 at 2015 of 2016")]),
        ("V5 r_mip's old-rule line missing", [(S5V, "^old  r_mip   : the old rule's cull.*\n", "")]),
        ("V6 the partner skip's counts one short", [(S5V, "culled calls 5, runs 5, P5 skipped 2 = the cull counts 7 and 7",
                                                     "culled calls 5, runs 5, P5 skipped 1 = the cull counts 6 and 6")]),
        ("V7 r_l1's mean against nvref above the flat mode's", [(S5V, "mean 13.46, max  31.5 LSB",
                                                                 "mean 46.30, max  31.5 LSB")]),
        ("V8 the first build's verdict PASS (the old value lost)", [(B1R, "RESULT: FAIL", "RESULT: PASS")]),
        ("V9 S4's checker run at stage s4 (its ratio arm judged by S1's rule)",
         [(S4R_, "stage s5 (NV10_STAGE): s4rat (RETROGL_NV10=ratio) runs and is checked for its end and build tag only",
           "stage s4 (NV10_STAGE): s4rat (RETROGL_NV10=ratio) judged by S1's rule")]),
        ("V10 S3's checker on another DLL", [(S3R_, t.DLL8_MD5, t.DLL7_MD5)]),
        ("V11 the pre-review DLL's verdict PASS (the review's old value lost)", [(B8R, "RESULT: FAIL", "RESULT: PASS")]),
        ("V12 the review's verdict with the 64 x 64 tables' sums", [(S5V, "(sums 276732, 1403716)", "(sums 16940, 4468)")]),
        ("V13 one of the pre-review DLL's effective draws passing (its FAIL line gone)",
         [(B8R, "^FAIL r5 r_far \\(.*\n", "")])]:
    t.WINE8 = wine_copy(name.split()[0].lower(), edits)
    try:
        fails, sk = run()
    finally:
        t.WINE8 = real_w8
    record(name, fails, sk)


# ---- T1, T2: the checkers ----
def tools_copy(name, f, old, new):
    d = t.Path(OUT) / name
    shutil.rmtree(d, ignore_errors=True)
    (d / "tools").mkdir(parents=True)
    for g in ("nv10s5_trace_check.py", "nv10s5_check.py", "nv10_trace_check.py"):
        shutil.copy(t.CR / "tools" / g, d / "tools" / g)
    p = d / "tools" / f
    txt = p.read_text()
    assert txt.count(old) == 1, (f, old)
    p.write_text(txt.replace(old, new))
    return d


real_cr = t.CR
for name, f, old, new in [
        ("T1 the trace checker's ratio-line expression reads 'G sent' as 'G sends'", "nv10s5_trace_check.py",
         r'r"(\d+) \(indices (\d+), vertices (\d+)\), with a zero, Inf or NaN H (\d+), spanning too much "',
         r'r"(\d+) \(indices (\d+), vertices (\d+)\), with a zero, Inf or NaN H (\d+), spanning much "'),
        ("T2 the Wine checker's keys in another order (gsent and gkept swapped)", "nv10s5_check.py",
         "reuse gsent gkept cls", "reuse gkept gsent cls")]:
    t.CR = tools_copy(name.split()[0].lower(), f, old, new)
    try:
        fails, sk = run()
    finally:
        t.CR = real_cr
    record(name, fails, sk)


# ---- L1-L7: the live DOOM 3 run ----
def d3_copy(name, f, edit):
    d = t.Path(OUT) / name
    shutil.rmtree(d, ignore_errors=True)
    shutil.copytree(t.D3RUN8, d)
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


real_d3 = t.D3RUN8
for name, f, edit in [
        ("L1 the S5 checker's verdict FAIL", "run7_check.json", jedit(lambda j: j.update({"pass": False}))),
        ("L2 the run on S4's DLL", "run7_run.txt", lambda s: s.replace(t.DLL8_MD5, t.DLL7_MD5)),
        ("L3 S4's checker passing the trace (the old value lost)", "run7_s4checker.json",
         jedit(lambda j: j.update({"failed": [], "pass": True}))),
        ("L4 a color cull not judged", "run7_check.json",
         jedit(lambda j: j["s5"]["counts"].update({"color_culls_judged": j["s5"]["counts"]["color_culls_judged"] - 1}))),
        ("L5 the ratio line's skips one more than the trace's run count", "run7_check.json",
         jedit(lambda j: j["s5"]["ratio_line"].update({"skip": j["s5"]["ratio_line"]["skip"] + 1}))),
        ("L6 an unknown draw in the live run", "run7_check.json", jedit(lambda j: j["totals"].update({"unknown": 1}))),
        ("L7 the run in the flat mode", "run7_check.json",
         jedit(lambda j: j["header"].update({"mode": "flat"}))),
        ("L8 the live run on S5's pre-review DLL", "run7_run.txt", lambda s: s.replace(t.DLL8_MD5, t.DLL8S_MD5))]:
    t.D3RUN8 = d3_copy(name.split()[0].lower(), f, edit)
    try:
        fails, sk = run()
    finally:
        t.D3RUN8 = real_d3
    record(name, fails, sk)


# ---- M1-M5: MD5SUMS, against a control folder that passes ----
NEED = tuple(t.S5EVID)


def md5_dir(name, listed, change=None, extra=(), gitignore="*.dll\n"):
    d = t.Path(OUT) / name
    shutil.rmtree(d, ignore_errors=True)
    for nm in list(listed) + list(extra):
        p = d / nm
        p.parent.mkdir(parents=True, exist_ok=True)
        src = real_evid / nm
        if nm.endswith(".dll"):
            continue                               # never copied: listed by its md5 alone
        if src.exists():
            shutil.copy(src, p)
        else:
            p.write_text(nm + "\n")
    sums = []
    for nm in list(listed) + list(extra):
        p = d / nm
        md5 = t.DLL8_MD5 if nm == t.DLL8.name else (
            hashlib.md5(p.read_bytes()).hexdigest() if p.exists() else hashlib.md5(nm.encode()).hexdigest())
        sums.append(f"{md5}  {nm}")
    (d / "MD5SUMS").write_text("\n".join(sums) + "\n")
    (d / ".gitignore").write_text(gitignore)
    if change:
        with open(d / change, "a") as fh:
            fh.write("changed after MD5SUMS\n")
    return d


def with_evid(d, tests):
    old = t.EVID5
    t.EVID5 = d
    try:
        return run(tests)
    finally:
        t.EVID5 = old


real_evid = t.EVID5
MT = [getattr(t, MD5T)]
ctl, ctl_sk = with_evid(md5_dir("m0evid", NEED), MT)
assert ctl == [] and ctl_sk == [], ("the control folder must pass", ctl, ctl_sk)
log.append("M0 control: a folder whose MD5SUMS lists every file the test names: passed")
print(log[-1], flush=True)
fails, sk = with_evid(md5_dir("m1evid", [x for x in NEED if x != t.DLL8.name]), MT)
record("M1 MD5SUMS without S5's DLL", fails, sk)
fails, sk = with_evid(md5_dir("m2evid", NEED, change="logs/wine/s5_results.txt"), MT)
record("M2 the S5 Wine verdict changed after MD5SUMS was written", fails, sk)
fails, sk = with_evid(md5_dir("m3evid", [x for x in NEED if "trace_mutants" not in x]), MT)
record("M3 MD5SUMS without the trace tests' mutation log", fails, sk)
fails, sk = with_evid(md5_dir("m4evid", NEED, extra=("opengl32_retail_v0.1.107-nv10s5_0ea633cb.dll",)), MT)
record("M4 MD5SUMS listing a second DLL", fails, sk)
fails, sk = with_evid(md5_dir("m5evid", NEED, gitignore="*.dll\n*.log\n"), MT)
record("M5 the .gitignore ignoring more than the DLL", fails, sk)
d6 = md5_dir("m6evid", NEED)
shutil.copy(t.NATIVE / "fxnvratio_pin.h", d6 / "partial/fxnvratio.h")
sums6 = [ln for ln in (d6 / "MD5SUMS").read_text().splitlines() if not ln.endswith("  partial/fxnvratio.h")]
sums6.append(f"{hashlib.md5((d6 / 'partial/fxnvratio.h').read_bytes()).hexdigest()}  partial/fxnvratio.h")
(d6 / "MD5SUMS").write_text("\n".join(sums6) + "\n")
fails, sk = with_evid(d6, MT)
record("M6 partial/fxnvratio.h the shipped header (the history replaced by S5's)", fails, sk)

log.append(f"TOTAL {n} mutants, {killed} killed")
by = {f.__name__: [] for f in TESTS + MT}
for ln in log:
    m = re.match(r"([WGPBVTLM]\d+) .*: KILLED \((.*?)\)(?: \[|$)", ln)
    if m:
        for f in m.group(2).split(", "):
            if f in by:
                by[f].append(m.group(1))
log.append(f"per test ({len(by)}): the mutants each one fails under")
for f, ms in by.items():
    log.append(f"  {f}: {len(ms)} ({', '.join(ms) or 'NONE'})")
log.append(f"tests no mutant fails: {sum(1 for ms in by.values() if not ms)}")
print("\n".join(log))
