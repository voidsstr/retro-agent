"""The mutation check of the S3 review part of tests/python/test_icd_nv10_source.py (2026-12-23): the
four test_s3fix_* functions that check the fork's comment commit, the DLL, the Wine verdict and the
harness, and the MD5SUMS test on its own.

  - W1-W9: the fork's text at 7e8a6e2 (fxnvsetup.h, fxnvhw.h) edited through
    fork_source_support.show, or git's answers (_changed, _parent), or the pin;
  - H1, H2: the tests' own helpers (_pe_stamp_offsets, _vline) broken;
  - B1-B3: the DLL 65630394 replaced by S3's or S2's, or patched outside the time stamps; B0 is a
    control (a copy with its PE time stamp changed: the DLL test must pass it - run alone, since
    the Wine verdict names one md5 and rightly refuses every other DLL);
  - V1-V12: the Wine verdict (logs/s3fix/wine/results.txt) edited, in a copy;
  - T1-T6: the harness (tools/nv10s3_probe.c, nv10s3_check.py, nv10s3_wine.sh) edited, in a copy;
  - M1-M4: MD5SUMS, against a control folder that passes unmutated.

Every test but the MD5SUMS one runs against each mutant; the MD5SUMS mutants run that test alone,
after the control. A mutant is killed when one test fails (a skip is not a kill).
Usage: python3 py_mutants_s3fix.py <scratch dir>"""
import hashlib, importlib.util, os, re, shutil, sys
WT = "/home/voidsstr/development/retro-agent/.claude/worktrees/q2once"
sys.path.insert(0, f"{WT}/tests/python")
spec = importlib.util.spec_from_file_location("nvsrc", f"{WT}/tests/python/test_icd_nv10_source.py")
t = importlib.util.module_from_spec(spec)
spec.loader.exec_module(t)
OUT = sys.argv[1]
os.makedirs(OUT, exist_ok=True)
G = t.GLIDE
S3, S3FIX = t.S3, t.S3FIX


def by_content(fn):
    cache = {}

    def w(path):
        k = hashlib.md5(open(path, "rb").read()).hexdigest()
        if k not in cache:
            cache[k] = fn(path)
        return cache[k]
    return w


t._disasm, t._imports, t._exports = by_content(t._disasm), by_content(t._imports), by_content(t._exports)
MD5T = "test_s3fix_the_evidence_folder_lists_the_reviews_files"
TESTS = [getattr(t, n) for n in sorted(dir(t)) if n.startswith("test_s3fix_") and n != MD5T]
assert len(TESTS) == 4, [f.__name__ for f in TESTS]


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
print(f"unmutated: failing {base}, skipped {skips}")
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


# ---- W1-W9: the fork's text and git's answers ----
real_show, real_changed, real_parent = t.fss.show, t._changed, t._parent
SU, HW = f"{G}/fxnvsetup.h", f"{G}/fxnvhw.h"


def with_show(edits):
    """fork_source_support.show with (ref, path) -> (old, new) edits at S3FIX"""
    def show(c, ref, path):
        txt = real_show(c, ref, path)
        for (r, p), (old, new) in edits.items():
            if ref in (r, r[:7]) and p == path:
                assert txt.count(old) == 1, (r, p, old)
                txt = txt.replace(old, new)
        return txt
    return show


OWN_CODE = "      if (fxnvh_owns_unit0(st))\n         fxMesa->d3palInHw = GL_FALSE;\n"
NEWC = ("A alone (fxnvh_owns_unit0): the record says\n       * \"no DOT3 table\" for the setup, so no "
        "global palette goes back - its own\n       * table goes next. P3/P5 keep 0.1.105's restore "
        "for a paletted texture */")
s3text = real_show(t._need5(), S3, SU)
fixtext = real_show(t._need5(), S3FIX, SU)
for name, edits in [
        ("W1 a code change in the comment commit (the owner's hide dropped)",
         {(S3FIX, SU): (OWN_CODE, "")}),
        ("W2 the comment as S3 left it (the review's text absent)",
         {(S3FIX, SU): (fixtext, s3text)}),
        ("W3 the comment one line longer (__LINE__ moves)",
         {(S3FIX, SU): ("for a paletted texture */", "for a paletted texture\n       */")}),
        ("W4 the old wording kept beside the new",
         {(S3FIX, SU): ("for a paletted texture */", "for a paletted texture; design 5.6: none for an "
                        "NV kind */")}),
        ("W5 fxnvhw.h changed at 7e8a6e2 (P3/P5 an owner too)",
         {(S3FIX, HW): ("   return st == FXNVH_ST_NV_AMB;",
                        "   return st == FXNVH_ST_NV_AMB || st == FXNVH_ST_NV_COLOR;")}),
        ("W6 GPL text in the new comment",
         {(S3FIX, SU): ("for a paletted texture */", "for a paletted texture (GPL) */")}),
        ("W7 a file-scope line added in the commit (a #define)",
         {(S3FIX, SU): ("#endif /* FXNVSETUP_H */", "#define FXNV_OWNER_P3 0\n#endif /* FXNVSETUP_H */")})]:
    t.fss.show = with_show(edits)
    try:
        fails, sk = run()
    finally:
        t.fss.show = real_show
    record(name, fails, sk)


def fake_changed(c, a, b):
    out = real_changed(c, a, b)
    return out | {f"{G}/fxsetup.c"} if (a, b) == (S3, S3FIX) else out


def fake_parent(c, ref):
    return t.S2FIX if ref == S3FIX else real_parent(c, ref)


for name, attr, fake in [("W8 the commit touches fxsetup.c too", "_changed", fake_changed),
                         ("W9 the commit's parent S2's review head, not S3's", "_parent", fake_parent)]:
    real = getattr(t, attr)
    setattr(t, attr, fake)
    try:
        fails, sk = run()
    finally:
        setattr(t, attr, real)
    record(name, fails, sk)


def pin_dir(name, edit):
    d = os.path.join(OUT, name)
    shutil.rmtree(d, ignore_errors=True)
    os.makedirs(d)
    for f in os.listdir(t.NATIVE):
        if f.endswith("_pin.h"):
            shutil.copy(t.NATIVE / f, d)
    p = os.path.join(d, "fxnvhw_pin.h")
    txt = open(p, encoding="latin-1").read()
    assert txt.count(edit[0]) == 1, edit[0]
    open(p, "w", encoding="latin-1").write(txt.replace(edit[0], edit[1]))
    return t.Path(d)


old_native = t.NATIVE
t.NATIVE = pin_dir("w10pin", ("   return st == FXNVH_ST_NV_AMB;", "   return st == FXNVH_ST_NV_AMB || 0;"))
try:
    fails, sk = run()
finally:
    t.NATIVE = old_native
record("W10 the pin not the fork's fxnvhw.h (an equivalent edit)", fails, sk)

# ---- H1, H2: the tests' own helpers ----
real_pso, real_vline = t._pe_stamp_offsets, t._vline
for name, attr, fake in [
        ("H1 _pe_stamp_offsets without the checksum", "_pe_stamp_offsets",
         lambda d: {o for o in real_pso(d) if not (int.from_bytes(d[0x3C:0x40], "little") + 24 + 64
                                                  <= o < int.from_bytes(d[0x3C:0x40], "little") + 24 + 68)}),
        ("H2 _vline reading the mean, not the max", "_vline",
         lambda lines, nm: (real_vline(lines, nm)[0],
                            float(re.search(r" mean (\S+)", real_vline(lines, nm)[0]).group(1))))]:
    setattr(t, attr, fake)
    try:
        fails, sk = run()
    finally:
        setattr(t, attr, real_pso if attr == "_pe_stamp_offsets" else real_vline)
    record(name, fails, sk)


# ---- B0-B3: the DLL ----
def dll_mutant(name, p, m, control=False, tests=TESTS):
    old = (t.DLL5, t.DLL5_MD5)
    t.DLL5, t.DLL5_MD5 = p, m
    try:
        fails, sk = run(tests)
    finally:
        t.DLL5, t.DLL5_MD5 = old
    record(name, fails, sk, control)


def patched(name, edit):
    data = bytearray(t.DLL5.read_bytes())
    edit(data)
    p = t.Path(OUT) / f"{name}.dll"
    p.write_bytes(bytes(data))
    return p, hashlib.md5(bytes(data)).hexdigest()


pe = int.from_bytes(t.DLL5.read_bytes()[0x3C:0x40], "little")


def stamp(b):
    b[pe + 8] ^= 0x01


def stub(b):
    i = bytes(b).index(b"DOS mode")
    b[i] = ord("d")


# B0 runs the DLL test alone: the Wine verdict names one md5, so it rightly refuses any other DLL
dll_mutant("B0 control: the DLL with its PE time stamp changed (a rebuild; the DLL test alone)",
           *patched("b0", stamp), control=True,
           tests=[t.test_s3fix_the_dll_is_s3s_but_for_the_time_stamps])
dll_mutant("B1 S3's DLL (aed1d79c) where the review's should be", t.DLL4, t.DLL4_MD5)
dll_mutant("B2 S2's DLL (16d935a0) where the review's should be", t.DLL3, t.DLL3_MD5)
dll_mutant("B3 one byte changed outside the time stamps (the DOS stub's text)", *patched("b3", stub))


# ---- V1-V12: the Wine verdict ----
def wine_copy(name, edit):
    d = t.Path(OUT) / name
    shutil.rmtree(d, ignore_errors=True)
    d.mkdir(parents=True)
    txt = t.WINE4.read_text()
    for old, new in edit:
        if old.startswith("^"):
            assert len(re.findall(old, txt, re.M)) == 1, old
            txt = re.sub(old, new, txt, flags=re.M)
        else:
            assert txt.count(old) >= 1, old
            txt = txt.replace(old, new)
    p = d / "results.txt"
    p.write_text(txt)
    return p


def maxline(name, v):
    """the max of one verdict line set to v"""
    return (r"^(%s +.*? max )\S+" % re.escape(name), r"\g<1>%s" % v)


real_wine4 = t.WINE4
for name, edit in [
        ("V1 the verdict FAIL", [("\nRESULT: PASS\n", "\nRESULT: FAIL\n")]),
        ("V2 the verdict on S3's DLL (its md5)", [(t.DLL5_MD5, t.DLL4_MD5)]),
        ("V3 the reuse arm's comparison missing (renamed)", [("\nsame s3vr s3v ", "\nsome s3vr s3v ")]),
        ("V4 the clamped cube cg under 100 in the vertex mode", [maxline("s3v.p2g", "50.0000")]),
        ("V5 every fitting P2 within 4 in the vertex mode (the old claim true)",
         [maxline("s3v.p2c", "3.9000"), maxline("s3v.p2f", "3.9000"), maxline("s3v.p2n1", "3.9000")]),
        ("V6 a draw-mode P2 over 4", [maxline("s3d.p2c", "4.5000")]),
        ("V7 one draw fewer reused", [("49 of 52 draws reused", "48 of 52 draws reused")]),
        ("V8 the paletted P3 read against another palette",
         [("unit 0 paletted: the shared palette at 6666", "unit 0 paletted: the DOT3 table")]),
        ("V9 a draw short of its program in the vertex mode",
         [("s3v  programming: 39 of 39 draws", "s3v  programming: 38 of 39 draws")]),
        ("V10 a P2 draw off section 4.2's model",
         [("s3d  P2 under section 4.2's model: 13 of 13 draws", "s3d  P2 under section 4.2's model: 12 of 13 draws")]),
        ("V11 the palette record without the paletted P3's restore",
         [("a P3 whose unit-0 texture is paletted sends it back", "a P3 whose unit-0 texture is paletted sends nothing")]),
        ("V12 cb not equal to its ARB twin", [(r"^(s3v\.p2b=p2b_arb .*\(neq )0\)", r"\g<1>3)")])]:
    t.WINE4 = wine_copy(name.split()[0].lower(), edit)
    try:
        fails, sk = run()
    finally:
        t.WINE4 = real_wine4
    record(name, fails, sk)


# ---- T1-T6: the harness ----
def tools_copy(name, f, old, new):
    d = t.Path(OUT) / name
    shutil.rmtree(d, ignore_errors=True)
    (d / "tools").mkdir(parents=True)
    for g in ("nv10s3_probe.c", "nv10s3_check.py", "nv10s3_wine.sh"):
        shutil.copy(t.CR / "tools" / g, d / "tools" / g)
    p = d / "tools" / f
    txt = p.read_text()
    assert txt.count(old) == 1, (f, old)
    p.write_text(txt.replace(old, new))
    return d


real_cr = t.CR
for name, f, old, new in [
        ("T1 the cube cb moved off the clamp (140 -> 141)", "nv10s3_probe.c", "{ 250, 140, 150 } };",
         "{ 250, 141, 150 } };"),
        ("T2 the draw-mode reuse arm dropped", "nv10s3_wine.sh",
         "run s3dr $P3 retrogl.dll --nv $N $IN $D RETROGL_NV10=flat $R\n", ""),
        ("T3 the clamped cubes' bound back to the old 10", "nv10s3_check.py", "CLAMPLIM = 100.0",
         "CLAMPLIM = 10.0"),
        ("T4 the paletted P3 drawn over the other palette", "nv10s3_probe.c",
         'p3_draw("o8_p3pal", 0, tx_bump_s, C1_D)', 'p3_draw("o8_p3pal", 0, tx_bump_o, C1_D)'),
        ("T5 O9's modelview not moved", "nv10s3_probe.c", "p_glTranslatef(0.25f, 0.0f, 0.0f);", ""),
        ("T6 the reuse arms without RETROGL_VBO", "nv10s3_wine.sh",
         'R="RETROGL_TNL_REUSE=1 RETROGL_VBO=1"', 'R="RETROGL_TNL_REUSE=1"')]:
    t.CR = tools_copy(name.split()[0].lower(), f, old, new)
    try:
        fails, sk = run()
    finally:
        t.CR = real_cr
    record(name, fails, sk)


# ---- M1-M4: MD5SUMS, against a control folder that passes ----
NEED = (t.DLL5.name, "logs/s3fix/wine/results.txt", "logs/s3fix/build.txt", "logs/s3fix/mergetree.txt",
        "logs/s3fix/mutation/native_mutants_s3fix.txt", "logs/s3fix/mutation/dll_mutants_s3fix.txt",
        "logs/s3fix/mutation/py_mutants_s3fix.txt", "logs/s3fix/mutation/check_mutants_s3fix.txt",
        t.DLL4.name, "logs/s3/wine/results.txt", "README.md")


def md5_dir(name, listed, change=None):
    d = t.Path(OUT) / name
    shutil.rmtree(d, ignore_errors=True)
    (d / "logs/s3fix/wine").mkdir(parents=True)
    shutil.copy(t.WINE4, d / "logs/s3fix/wine/results.txt")
    sums = []
    for nm in listed:
        p = d / nm
        md5 = hashlib.md5(p.read_bytes()).hexdigest() if p.exists() else \
            hashlib.md5(nm.encode()).hexdigest()
        if nm == t.DLL5.name:
            md5 = t.DLL5_MD5
        elif nm == t.DLL4.name:
            md5 = t.DLL4_MD5
        sums.append(f"{md5}  {nm}")
    (d / "MD5SUMS").write_text("\n".join(sums) + "\n")
    if change:
        with open(d / change, "a") as fh:
            fh.write("changed after MD5SUMS\n")
    return d


def with_evid(d, tests):
    old = t.EVID2
    t.EVID2 = d
    try:
        return run(tests)
    finally:
        t.EVID2 = old


MT = [getattr(t, MD5T)]
ctl, ctl_sk = with_evid(md5_dir("m0evid", NEED), MT)
assert ctl == [] and ctl_sk == [], ("the control folder must pass", ctl, ctl_sk)
log.append("M0 control: a folder whose MD5SUMS lists every file the test names: passed")
fails, sk = with_evid(md5_dir("m1evid", [x for x in NEED if x != t.DLL5.name]), MT)
record("M1 MD5SUMS without the review's DLL", fails, sk)
fails, sk = with_evid(md5_dir("m2evid", NEED, change="logs/s3fix/wine/results.txt"), MT)
record("M2 the review's Wine verdict changed after MD5SUMS was written", fails, sk)
fails, sk = with_evid(md5_dir("m3evid", [x for x in NEED if "py_mutants" not in x]), MT)
record("M3 MD5SUMS without the Python mutation log", fails, sk)
fails, sk = with_evid(md5_dir("m4evid", [x for x in NEED if "check_mutants" not in x]), MT)
record("M4 MD5SUMS without the checker's mutation log", fails, sk)

log.append(f"TOTAL {n} mutants, {killed} killed")
by = {f.__name__: [] for f in TESTS + MT}
for ln in log:
    m = re.match(r"([WHBVTM]\d+) .*: KILLED \((.*?)\)(?: \[|$)", ln)
    if m:
        for f in m.group(2).split(", "):
            if f in by:
                by[f].append(m.group(1))
log.append(f"per test ({len(by)}): the mutants each one fails under")
for f, ms in by.items():
    log.append(f"  {f}: {len(ms)} ({', '.join(ms) or 'NONE'})")
log.append(f"tests no mutant fails: {sum(1 for ms in by.values() if not ms)}")
print("\n".join(log))
