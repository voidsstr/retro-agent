"""The mutation check of the S4 part of tests/python/test_icd_nv10_source.py (2026-12-23): the twelve
test_s4_* functions.

  - W1-W14: the fork's text at 97ad2f9 edited through _src6 (fxvb.c, fxnvspec.h, fxnvsetup.h,
    fxnvdraw.c, fxdrv.h, fxapi.c, fxdd.c);
  - G1, G2: git's answers (_changed, _parent);
  - P1: the pin (tests/native/fxnvspec_pin.h) a stale copy;
  - B0-B3: the DLL 2f1a1a9c replaced by the S3 review's, or patched (B0, a changed PE time stamp,
    is a control for the DLL tests alone - the Wine verdict names one md5 and rightly refuses
    every other DLL; B2 renames one import, B3 changes one export's name);
  - V1-V10: the Wine verdicts (logs/wine/s4_results.txt, s3_results.txt) edited, in a copy;
  - T1-T6: the harness (tools/nv10s4_probe.c, nv10s4_check.py, nv10s4_wine.sh, nv10s3_probe.c)
    edited, in a copy;
  - L1-L5: the live DOOM 3 run (logs/d3) edited, in a copy;
  - M1-M4: MD5SUMS, against a control folder that passes unmutated.

Every S4 test but the MD5SUMS one runs against each mutant; the MD5SUMS mutants run that test alone,
after the control. A mutant is killed when one test fails (a skip is not a kill).
Usage: python3 py_mutants_s4.py <scratch dir>"""
import hashlib, importlib.util, json, os, re, shutil, sys
WT = "/home/voidsstr/development/retro-agent/.claude/worktrees/q2once"
sys.path.insert(0, f"{WT}/tests/python")
spec = importlib.util.spec_from_file_location("nvsrc", f"{WT}/tests/python/test_icd_nv10_source.py")
t = importlib.util.module_from_spec(spec)
spec.loader.exec_module(t)
OUT = sys.argv[1]
os.makedirs(OUT, exist_ok=True)
G = t.GLIDE
S4, S3FIX = t.S4, t.S3FIX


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
TESTS = [getattr(t, n) for n in sorted(dir(t)) if n.startswith("test_s4_") and n != MD5T]
assert len(TESTS) == 11, [f.__name__ for f in TESTS]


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
        return
    n += 1
    killed += bool(fails)
    log.append(f"{name}: {'KILLED' if fails else 'SURVIVED'} ({', '.join(fails) or '-'})"
               + (f" [skipped: {'; '.join(sk)}]" if sk else ""))
    print(log[-1], flush=True)


# ---- W1-W14: the fork's text at S4 ----
real_src6 = t._src6


def fake6(path, edits):
    def fake(ref, p):
        txt = real_src6(ref, p)
        if ref == S4 and p == path:
            for old, new in edits:
                assert txt.count(old) == 1, (path, old[:60], txt.count(old))
                txt = txt.replace(old, new)
        return txt
    return fake


VB, SP, SU, ND, DH, AP, DD = (f"{G}/fxvb.c", f"{G}/fxnvspec.h", f"{G}/fxnvsetup.h", f"{G}/fxnvdraw.c",
                              f"{G}/fxdrv.h", f"{G}/fxapi.c", f"{G}/fxdd.c")
WSRC = [
 ("W1 the render-start hook removed (fxvb.c)", VB,
  "   if (fxMesa->d3state == FXD3S_NV_SPEC)\n      fxnvSpecRenderStart(ctx);\n", ""),
 ("W2 an RGB-writing P4 drawn with the lobe (fxnvspec.h, no !in->rgb)", SP,
  "&& in->kind == FXNVM_SPEC && !in->rgb) {", "&& in->kind == FXNVM_SPEC) {"),
 ("W3 s = Hx k + Hz, not + Hz / 2 (fxnvspec.h)", SP,
  "   out[0] = h[0] * k + h[2] * 0.5f;", "   out[0] = h[0] * k + h[2];"),
 ("W4 the p4 line's drawn and tables-made arguments swapped (fxnvdraw.c)", ND,
  "nvd_prog[6], fxnv_p4_setups, fxnv_p4_built,", "fxnv_p4_built, fxnv_p4_setups, nvd_prog[6],"),
 ("W5 the lobe point-sampled (fxnvsetup.h)", SU,
  "v = (GLfloat) GL_LINEAR;", "v = (GLfloat) GL_NEAREST;"),
 ("W6 the no-scale branch removed (fxnvsetup.h)", SU, "fxnv_p4_noscale++;", ""),
 ("W7 a lobe download not counted (fxnvsetup.h)", SU, "fxnv_p4_loads++;", ""),
 ("W8 a member added after the lobes (fxdrv.h)", DH,
  "struct gl_texture_object *nvLobe[4];", "struct gl_texture_object *nvLobe[4];\n   GLuint nvSpare4;"),
 ("W9 the ADVERTISED line's text changed (fxapi.c)", AP, " with the true lobe (fxnvspec.h); P4 in",
  " with the tru lobe (fxnvspec.h); P4 in"),
 ("W10 a P4 draw counted as S1's rule (fxnvdraw.c, nvd_act)", ND,
  "   case FXD3S_NV_SPEC:    return NVD_P4;\n", ""),
 ("W11 the new header includes <string.h> (fxnvspec.h)", SP,
  "#include <math.h>", "#include <math.h>\n#include <string.h>"),
 ("W12 a second caller of fxnvSpecFree (fxdd.c)", DD,
  "static const char rgl_build_tag[]", "static void fxnv_x(GLcontext *ctx) { fxnvSpecFree(ctx); }\nstatic const char rgl_build_tag[]"),
 ("W13 GPL text in the new header (fxnvspec.h)", SP,
  "Our own code (MIT, like the rest of the ICD)", "Our own code (GNU General Public License)"),
 ("W14 the P4 state set outside fxnvHwState (fxdd.c)", DD,
  "static const char rgl_build_tag[]", "static void fxnv_y(fxMesaContext m) { m->d3state = FXD3S_NV_SPEC; }\nstatic const char rgl_build_tag[]"),
]
for name, path, old, new in WSRC:
    cnt = real_src6(S4, path).count(old)
    if cnt != 1:
        raise SystemExit(f"{name}: SETUP ERROR - pattern found {cnt} times in {path}")
for name, path, old, new in WSRC:
    t._src6 = fake6(path, [(old, new)])
    try:
        fails, sk = run()
    finally:
        t._src6 = real_src6
    record(name, fails, sk)

# ---- G1, G2: git's answers ----
real_changed, real_parent = t._changed, t._parent


def fake_changed(c, a, b):
    r = real_changed(c, a, b)
    return r | {f"{G}/fxdd.c"} if (a, b) == (S3FIX, S4) else r


t._changed = fake_changed
try:
    fails, sk = run()
finally:
    t._changed = real_changed
record("G1 git reports fxdd.c changed by S4 (the rebase's file)", fails, sk)


def fake_parent(c, ref):
    return t.S3 if ref == S4 else real_parent(c, ref)


t._parent = fake_parent
try:
    fails, sk = run()
finally:
    t._parent = real_parent
record("G2 S4 not on the S3 review's commit (its parent S3's b7a040f)", fails, sk)


# ---- P1: the pin a stale copy ----
def pin_dir(name, edit):
    d = os.path.join(OUT, name)
    shutil.rmtree(d, ignore_errors=True)
    os.makedirs(d)
    for f in os.listdir(t.NATIVE):
        if f.endswith("_pin.h"):
            shutil.copy(t.NATIVE / f, d)
    p = os.path.join(d, "fxnvspec_pin.h")
    txt = open(p, encoding="latin-1").read()
    assert txt.count(edit[0]) == 1, edit[0]
    open(p, "w", encoding="latin-1").write(txt.replace(edit[0], edit[1]))
    return t.Path(d)


real_native = t.NATIVE
t.NATIVE = pin_dir("p1pin", ("   return lobe < 2 ? 64 : 128;", "   return 64;"))
try:
    fails, sk = run()
finally:
    t.NATIVE = real_native
record("P1 the pin a stale copy (every lobe 64x64)", fails, sk)


# ---- B0-B3: the DLL ----
def dll_mutant(name, p, m, control=False, tests=TESTS):
    old = (t.DLL6, t.DLL6_MD5)
    t.DLL6, t.DLL6_MD5 = p, m
    try:
        fails, sk = run(tests)
    finally:
        t.DLL6, t.DLL6_MD5 = old
    record(name, fails, sk, control)


def patched(name, edit):
    data = bytearray(t.DLL6.read_bytes())
    edit(data)
    p = t.Path(OUT) / f"{name}.dll"
    p.write_bytes(bytes(data))
    return p, hashlib.md5(bytes(data)).hexdigest()


pe = int.from_bytes(t.DLL6.read_bytes()[0x3C:0x40], "little")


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


DLLT = [t.test_s4_the_dll_carries_p4_and_no_sse2, t.test_s4_the_dll_imports_and_exports_what_0_1_105_does]
dll_mutant("B0 control: the DLL with its PE time stamp changed (a rebuild; the DLL tests alone)",
           *patched("b0", stamp), control=True, tests=DLLT)
dll_mutant("B1 the S3 review's DLL (65630394) where S4's should be", t.DLL5, t.DLL5_MD5)
dll_mutant("B2 one import renamed (KERNEL32's GetTickCount -> GetTickCounu)",
           *patched("b2", rename(b"GetTickCount\0", b"GetTickCounu\0")))
dll_mutant("B3 one export renamed in the export name table (glBegin -> glBegiN)", *patched("b3", export_rename))


# ---- V1-V10: the Wine verdicts ----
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


real_w5, real_w5s3 = t.WINE5, t.WINE5_S3
for name, which, edit in [
        ("V1 the S4 verdict FAIL", "s4", [("\nRESULT: PASS\n", "\nRESULT: FAIL\n")]),
        ("V2 the S4 verdict on the S3 review's DLL (its md5)", "s4", [(t.DLL6_MD5, t.DLL5_MD5)]),
        ("V3 the first run's 13 P4 draws", "s4", [("P4 programming: 14 of 14", "P4 programming: 13 of 13")]),
        ("V4 the reuse arm: 69 of 73 (the first run's)", "s4", [("71 of 75 draws reused", "69 of 73 draws reused")]),
        ("V5 p4span's source alpha over 3.02 + 2", "s4",
         [(r"^(s4v   p4span   .*? source alpha max )\s*\S+", r"\g<1> 5.500")]),
        ("V6 the unset log comparison not byte for byte", "s4",
         [("same u4    r4  : C:\\retrogl.log, 62 lines, byte for byte", "same u4    r4  : C:\\retrogl.log, 62 lines, nearly")]),
        ("V7 s4_pre_zero's draw by S1's rule missing", "s4", [(r"^s4v   s4_pre_zero by S1's rule.*\n", "")]),
        ("V8 a zero mode's P4 within 250 LSB of GL (its draw not S1's)", "s4",
         [(r"^(s4rat p4span   .*? source alpha max )\s*\S+", r"\g<1>200.000")]),
        ("V9 p4noscale not p4span's draw", "s4", [(r"^s4d   p4noscale  = p4span's draw.*\n", "")]),
        ("V10 S3's checker: the reuse arm's comparison missing", "s3", [("\nsame s3vr s3v ", "\nsome s3vr s3v ")])]:
    src = real_w5 if which == "s4" else real_w5s3
    p = wine_copy(name.split()[0].lower(), src, edit)
    if which == "s4":
        t.WINE5 = p
    else:
        t.WINE5_S3 = p
    try:
        fails, sk = run()
    finally:
        t.WINE5, t.WINE5_S3 = real_w5, real_w5s3
    record(name, fails, sk)


# ---- T1-T6: the harness ----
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
        ("T1 the p4noscale case dropped from the probe", "nv10s4_probe.c",
         'p4_draw("p4noscale", 1, tx_bump_s, tx_ncube, hspan, 4, 0);', ""),
        ("T2 the ratio arm run in the fold mode", "nv10s4_wine.sh",
         "s4 s4rat  retrogl.dll --nv $N $IN RETROGL_NV10=ratio", "s4 s4rat  retrogl.dll --nv $N $IN RETROGL_NV10=fold"),
        ("T3 the end-to-end bound loosened to 3.5", "nv10s4_check.py", "BOUND = 3.02 ", "BOUND = 3.5 "),
        ("T4 S4's cases not at S3's second hook", "nv10s4_probe.c", "#define NV10S3_THEN s4_nv", "#define NV10S3_THEN_OFF s4_nv"),
        ("T5 S3's second hook run without the extension", "nv10s3_probe.c",
         "NV10S3_THEN(nvarg && nvext && nproc == 13);", "NV10S3_THEN(nvarg);"),
        ("T6 s4_pre_zero drawn without its two-sided stencil", "nv10s4_probe.c",
         "   p_glEnable(P_GL_STENCIL_TWO_SIDE);\n", "")]:
    t.CR = tools_copy(name.split()[0].lower(), f, old, new)
    try:
        fails, sk = run()
    finally:
        t.CR = real_cr
    record(name, fails, sk)


# ---- L1-L5: the live DOOM 3 run ----
def d3_copy(name, f, edit):
    d = t.Path(OUT) / name
    shutil.rmtree(d, ignore_errors=True)
    shutil.copytree(t.D3RUN, d)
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


real_d3 = t.D3RUN
for name, f, edit in [
        ("L1 the S4 checker's verdict FAIL", "run1_check.json", jedit(lambda j: j.update({"pass": False}))),
        ("L2 two lobe tables made", "run1_retrogl.log",
         lambda s: s.replace("lobe tables made 1;", "lobe tables made 2;")),
        ("L3 S3's checker failing only the kinds", "check_run1_s3checker.json",
         jedit(lambda j: j.update({"failed": ["kinds"]}))),
        ("L4 the run on another DLL", "run1_run.txt", lambda s: s.replace(t.DLL6_MD5, t.DLL5_MD5)),
        ("L5 a draw with source alpha 0 in the live run", "run1_check.json",
         jedit(lambda j: j["totals"].update({"act_zero": 1})))]:
    t.D3RUN = d3_copy(name.split()[0].lower(), f, edit)
    try:
        fails, sk = run()
    finally:
        t.D3RUN = real_d3
    record(name, fails, sk)


# ---- M1-M4: MD5SUMS, against a control folder that passes ----
NEED = (t.DLL6.name, "README.md", "logs/build.txt", "logs/mergetree.txt", "logs/wine/s3_results.txt",
        "logs/wine/s4_results.txt", "logs/wine/harness.txt", "logs/tests/native_spec.txt",
        "logs/tests/python.txt", "logs/d3/run1_check.txt", "logs/d3/run1_check.json",
        "logs/d3/check_run1_s3checker.txt", "logs/d3/check_run1_s3checker.json", "logs/d3/run1_run.txt",
        "logs/d3/run1_retrogl.log", "logs/d3/keyscan.txt", "logs/d3/reduce_run1.txt",
        "logs/mutation/native_mutants_s4.txt", "logs/mutation/dll_mutants_s4.txt",
        "logs/mutation/check_mutants_s4.txt", "logs/mutation/trace_mutants_s4.txt",
        "logs/mutation/py_mutants_s4.txt")


def md5_dir(name, listed, change=None, extra=()):
    d = t.Path(OUT) / name
    shutil.rmtree(d, ignore_errors=True)
    (d / "logs/wine").mkdir(parents=True)
    shutil.copy(real_w5, d / "logs/wine/s4_results.txt")
    sums = []
    for nm in list(listed) + list(extra):
        p = d / nm
        md5 = hashlib.md5(p.read_bytes()).hexdigest() if p.exists() else \
            hashlib.md5(nm.encode()).hexdigest()
        if nm == t.DLL6.name:
            md5 = t.DLL6_MD5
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
log.append("M0 control: a folder whose MD5SUMS lists every file the test names: passed")
fails, sk = with_evid(md5_dir("m1evid", [x for x in NEED if x != t.DLL6.name]), MT)
record("M1 MD5SUMS without S4's DLL", fails, sk)
fails, sk = with_evid(md5_dir("m2evid", NEED, change="logs/wine/s4_results.txt"), MT)
record("M2 the S4 Wine verdict changed after MD5SUMS was written", fails, sk)
fails, sk = with_evid(md5_dir("m3evid", [x for x in NEED if "trace_mutants" not in x]), MT)
record("M3 MD5SUMS without the trace tests' mutation log", fails, sk)
fails, sk = with_evid(md5_dir("m4evid", NEED, extra=("opengl32_retail_v0.1.107-nv10_65630394.dll",)), MT)
record("M4 MD5SUMS listing a second DLL", fails, sk)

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
