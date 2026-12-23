"""The mutation check of the S3 part of tests/python/test_icd_nv10_source.py (2026-12-23): the
fifteen test_s3_* functions that check the fork, the pin, the DLL and the Wine verdict, and the
MD5SUMS test on its own.

  - W1-W34: the fork's text at b7a040f, edited through the tests' own _src4 reader (S3 only), or
    git's answers (_changed, _parent) - each a change a later edit could make by mistake;
  - W35: the pin a stale copy of fxnvhw.h (tests/native/fxnvhw_pin.h);
  - H1-H3: the tests' own scanner (_fspans, _fn_diff, _literals_joined) broken;
  - B1-B6: the S3 DLL (aed1d79c) replaced by S2's or patched in place;
  - V1-V8: the Wine verdict (logs/s3/wine/results.txt) edited, in a copy (V7, V8: the probe's
    O6 and O7, added with the Wine harness's second round);
  - M1, M2: MD5SUMS, against a control folder that passes unmutated.

Every test but the MD5SUMS one runs against each mutant; the MD5SUMS mutants run that test alone,
after the control. A mutant is killed when one test fails. The objdump helpers are cached by the
file's md5, so a DLL is disassembled once per content.
Usage: python3 py_mutants_s3.py <scratch dir>"""
import hashlib, importlib.util, os, re, shutil, subprocess, sys
WT = "/home/voidsstr/development/retro-agent/.claude/worktrees/q2once"
sys.path.insert(0, f"{WT}/tests/python")
spec = importlib.util.spec_from_file_location("nvsrc", f"{WT}/tests/python/test_icd_nv10_source.py")
t = importlib.util.module_from_spec(spec)
spec.loader.exec_module(t)
OUT = sys.argv[1]
os.makedirs(OUT, exist_ok=True)
G = t.GLIDE
S3, S2FIX = t.S3, t.S2FIX


def by_content(fn):
    cache = {}

    def w(path):
        k = hashlib.md5(open(path, "rb").read()).hexdigest()
        if k not in cache:
            cache[k] = fn(path)
        return cache[k]
    return w


t._disasm, t._imports, t._exports = by_content(t._disasm), by_content(t._imports), by_content(t._exports)
MD5T = "test_s3_the_evidence_folder_lists_s3s_files"
TESTS = [getattr(t, n) for n in sorted(dir(t)) if n.startswith("test_s3_") and n != MD5T]
assert len(TESTS) == 15, [f.__name__ for f in TESTS]
real_src4, real_changed, real_parent = t._src4, t._changed, t._parent
real_fspans, real_fn_diff, real_lj = t._fspans, t._fn_diff, t._literals_joined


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


def record(name, fails, sk=()):
    global n, killed
    n += 1
    killed += bool(fails)
    log.append(f"{name}: {'KILLED' if fails else 'SURVIVED'} ({', '.join(fails) or '-'})"
               + (f" [skipped: {'; '.join(sk)}]" if sk else ""))


def fake4(path, edits):
    """the tests' _src4 with edits [(old, new), ...] applied to path at b7a040f only"""
    def fake(ref, p, _path=path, _edits=tuple(edits)):
        txt = real_src4(ref, p)
        if p == _path and ref == S3:
            for old, new in _edits:
                assert txt.count(old) == 1, (_path, old[:60], txt.count(old))
                txt = txt.replace(old, new)
        return txt
    return fake


DD, TR, SU, SH = f"{G}/fxdd.c", f"{G}/fxtris.c", f"{G}/fxsetup.c", f"{G}/fxsetup.h"
ND, VB, DH, NS, HW, AP = (f"{G}/fxnvdraw.c", f"{G}/fxvb.c", f"{G}/fxdrv.h", f"{G}/fxnvsetup.h",
                          f"{G}/fxnvhw.h", f"{G}/fxapi.c")
WSRC = [
 ("W1 the combine-extension exemption back on the NV states (S2's; DLL mutant D25)", DD,
  "&& !ctx->NVCombine.enabled) {   /* [0.1.107-nv10] S3: P2 (FXD3S_DOT3) too */",
  "&& !FXD3S_IS_NV(fxMesa->d3state)) {   /* [0.1.107-nv10] S3: P2 (FXD3S_DOT3) too */"),
 ("W2 the vertex units not chosen again after a state change (DLL mutant D29)", TR,
  "          && fxMesa->d3state != FXD3S_SKIP)\n         fxnvVertexUnits(ctx);\n",
  "          && fxMesa->d3state != FXD3S_SKIP)\n         ;\n"),
 ("W3 a DOT3 setup that finds an NV table sends the default key (no deferral)", SU,
  "      else if (fxMesa->d3palKey & FXNVH_PAL_KIND) {", "      else if (0) {"),
 ("W4 the no-light key sent for an ARB per-vertex draw too (the DOT3 test dropped)", SU,
  "if ((fxMesa->d3palKey & FXNVH_PAL_KIND) && fxMesa->d3state == FXD3S_DOT3) {",
  "if (fxMesa->d3palKey & FXNVH_PAL_KIND) {"),
 ("W5 the white colour array without combiners (the ARB path reached)", SU,
  "      if (ctx->NVCombine.enabled && fxd3_mode_cur == FXD3_VERTEX\n",
  "      if (fxd3_mode_cur == FXD3_VERTEX\n"),
 ("W6 P2's combine on every texture set", SH,
  "         if (textureset == 0)\n            fxnv_p2_comb(&alphaComb, &colorComb);",
  "         fxnv_p2_comb(&alphaComb, &colorComb);"),
 ("W7 the ARB path's doubled alpha under combiners too", SH,
  "      else if (fxd3_mode_cur == FXD3_VERTEX && textureset == 0)\n         alphaComb.Shift = 1;",
  "      if (fxd3_mode_cur == FXD3_VERTEX && textureset == 0)\n         alphaComb.Shift = 1;"),
 ("W8 the tinted count moved off the ARB path with combiners off too", ND,
  "   if (nv && fxd3_tinted != tinted) {", "   if (fxd3_tinted != tinted) {"),
 ("W9 fx_emit_units: S1's NV_ZERO back on 0.1.105's arguments", VB,
  "   if (FXD3S_IS_NV(st))\n      return fxnvEmitUnits(", "   if (st > FXD3S_NV_ZERO)\n      return fxnvEmitUnits("),
 ("W10 the vertex units chosen again on every state change", VB,
  "   if (want == have)\n      return GL_FALSE;\n   fxChooseVertexState(ctx);",
  "   (void) have;\n   fxChooseVertexState(ctx);"),
 ("W11 FXD3S_IS_NV back to S2's (NV_ZERO alone; DLL mutant D26)", DH,
  "#define FXD3S_IS_NV(st) ((st) >= FXD3S_NV_ZERO)", "#define FXD3S_IS_NV(st) ((st) == FXD3S_NV_ZERO)"),
 ("W12 a context member after nvSerial", DH,
  "   GLuint nvSerial;\n};", "   GLuint nvSerial;\n   GLuint nvSpare;\n};"),
 ("W13 S1's NV_ZERO set up as a program state", SU,
  "      if (fxMesa->d3state == FXD3S_NV_ZERO)\n         fxSetupTextureNvZero_NoLock(ctx);\n      else\n"
  "         fxnvSetupTexture_NoLock(ctx);",
  "      fxnvSetupTexture_NoLock(ctx);"),
 ("W14 the programs line: two counters swapped in the arguments", ND,
  "              fxnv_amb_sent, fxnv_amb_kept, fxnv_p2_defer,", "              fxnv_amb_kept, fxnv_amb_sent, fxnv_p2_defer,"),
 ("W15 the programs line: a %lu dropped", ND,
  '"A\'s table sent %lu, kept %lu; ', '"A\'s table sent %lu, kept; '),
 ("W16 nvd_act: P2 per vertex counted as the ARB path's", ND,
  "   if (ctx->NVCombine.enabled && fxMesa->d3state == FXD3S_DOT3V)\n      return NVD_P2V;\n", ""),
 ("W17 the totals line still names S2", ND,
  '(S3: P1, P2, A and P3/P5 drawn by programs of "\n'
  '              "their own - the next line; P4 and unknown programs by S1\'s rule) - %lu draw(s) "',
  '(S2: classified, drawn by S1\'s rule - no program on the card yet) - %lu draw(s) "'),
 ("W18 fxnvHwState: a changed combiner serial sets nothing up again", ND,
  "      fxMesa->nvSerial = ctx->NVCombine.serial;\n      fxMesa->new_state |= FX_NEW_TEXTURING;\n",
  "      fxMesa->nvSerial = ctx->NVCombine.serial;\n"),
 ("W19 a dropped NV draw counted under S1's reason, not fxnvh_state's", DD,
  "      st = fxnvHwState(ctx, &why);\n      if (st == FXD3S_SKIP) {\n         fxMesa->d3state = FXD3S_SKIP;\n"
  "         fxMesa->d3why = why;",
  "      st = fxnvHwState(ctx, &why);\n      if (st == FXD3S_SKIP) {\n         fxMesa->d3state = FXD3S_SKIP;\n"
  "         fxMesa->d3why = FXD3_WHY_NV_UNKNOWN;"),
 ("W20 the key bits' compile-time check removed", NS,
  "FXNV_CHK(key, FXD3P_KEY_VALID == FXD3_KEY_VALID && FXD3P_KEY_COHERENT == FXD3_KEY_COHERENT\n"
  "              && !(FXNVH_PAL_KIND & (FXD3P_KEY_RGB | FXD3P_KEY_VALID | FXD3P_KEY_COHERENT)));\n", ""),
 ("W21 a state mirror checked against the wrong state", NS,
  "FXNV_CHK(st_a, FXNVH_ST_NONE == FXD3S_NONE && FXNVH_ST_DOT3 == FXD3S_DOT3\n",
  "FXNV_CHK(st_a, FXNVH_ST_NONE == FXD3S_NONE && FXNVH_ST_DOT3 == FXD3S_DOT3V\n"),
 ("W22 A's table does not save the last DOT3 key", NS,
  "   fxMesa->d3palDot3Key = fxnvh_saved_key(fxMesa->d3palKey, fxMesa->d3palDot3Key);\n", ""),
 ("W23 P2's combine built for the other DOT3 mode", NS,
  "fxnvh_program(FXNVH_ST_DOT3, FXNVM_V_NONE, fxd3_mode_cur == FXD3_VERTEX, &p);",
  "fxnvh_program(FXNVH_ST_DOT3, FXNVM_V_NONE, fxd3_mode_cur != FXD3_VERTEX, &p);"),
 ("W24 the ADVERTISED line still S2's", AP,
  '"GL_NV_register_combiners ADVERTISED. S3: every draw under combiners is"',
  '"GL_NV_register_combiners ADVERTISED. S2: every draw under combiners is"'),
 ("W25 fxnvsetup.h included after fxsetup.h", SU,
  '#include "fxnvsetup.h"   /* [0.1.107-nv10] S3: the NV kinds\' setup, P2\'s combine */\n#include "fxsetup.h"',
  '#include "fxsetup.h"\n#include "fxnvsetup.h"   /* [0.1.107-nv10] S3: the NV kinds\' setup, P2\'s combine */'),
 ("W26 the build tag moved (the merge with 0106 conflicts in that line)", DD,
  'static const char rgl_build_tag[] = "[voodoo-cleanroom 0.1.107-nv10]";',
  'static const char rgl_build_tag[] = "[voodoo-cleanroom 0.1.107-nv10s3]";'),
 ("W27 a GPL notice in fxnvhw.h", HW, " * ambient pass's table and constant. Our own code (MIT, like the",
  " * (parts under the GNU General Public License)\n * ambient pass's table and constant. Our own code"
  " (MIT, like the"),
 ("W28 a code change in a function S3 does not name (fxd3_ensure)", SU,
  "fxd3_ensure(fxMesaContext fxMesa, GLint tmu, const FxU32 *src, GLuint key)\n{\n",
  "fxd3_ensure(fxMesaContext fxMesa, GLint tmu, const FxU32 *src, GLuint key)\n{\n   (void) 0;\n"),
 ("W29 a second caller of fxnvHwState (fxtris.c)", TR,
  "         fxnvVertexUnits(ctx);\n", "         fxnvVertexUnits(ctx);\n      (void) fxnvHwState(ctx, &oldd3);\n"),
 ("W30 fx_emit_units bypassed in fxnvVertexUnits", VB,
  "   const GLuint want = fx_emit_units(ctx);",
  "   const GLuint want = fxnvEmitUnits(fxMesa->d3state, ctx->Texture._EnabledUnits);"),
]


def check_patterns():
    for name, path, old, new in WSRC:
        cnt = real_src4(S3, path).count(old)
        if cnt != 1:
            raise SystemExit(f"{name}: SETUP ERROR - pattern found {cnt} times in {path} at {S3[:8]}")


check_patterns()
for name, path, old, new in WSRC:
    t._src4 = fake4(path, [(old, new)])
    try:
        fails, sk = run()
    finally:
        t._src4 = real_src4
    record(name, fails, sk)

# ---- W31-W34: git's answers ----
def fake_changed(c, a, b):
    r = real_changed(c, a, b)
    return r | {"src/mesa/Makefile.mgw"} if (a, b) == (S2FIX, S3) else r


t._changed = fake_changed
try:
    fails, sk = run()
finally:
    t._changed = real_changed
record("W31 git reports the build's source list changed too (Makefile.mgw)", fails, sk)


def fake_changed2(c, a, b):
    r = real_changed(c, a, b)
    return r | {f"{G}/fxnvmatch.h"} if (a, b) == (S2FIX, S3) else r


t._changed = fake_changed2
try:
    fails, sk = run()
finally:
    t._changed = real_changed
record("W32 git reports S2's matcher (fxnvmatch.h) changed", fails, sk)


def fake_parent(c, ref):
    return t.S2 if ref == S3 else real_parent(c, ref)


t._parent = fake_parent
try:
    fails, sk = run()
finally:
    t._parent = real_parent
record("W33 S3 not on the S2 review's commit (its parent S2's 883994f)", fails, sk)

W34A = "   return GL_FALSE;\n}\n\n/* [retro3dfx 0.1.93] RETROGL_ZBIAS"
t._src4 = fake4(SU, [(W34A, "   return GL_FALSE;\n}\n\n"
                      "static int fxnv_extra(void)\n{\n   return 0;\n}\n\n/* [retro3dfx 0.1.93] RETROGL_ZBIAS")]) \
    if real_src4(S3, SU).count(W34A) == 1 else None
if t._src4 is None:
    t._src4 = real_src4
    log.append("W34: SETUP ERROR - no anchor for a new function in fxsetup.c")
else:
    try:
        fails, sk = run()
    finally:
        t._src4 = real_src4
    record("W34 a new function in fxsetup.c the commit does not name", fails, sk)


# ---- W35: the pin a stale copy ----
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
t.NATIVE = pin_dir("w35pin", ("#define FXNVH_PAL_AMB", "#define FXNVH_PAL_AMB_OLD 0\n#define FXNVH_PAL_AMB"))
try:
    fails, sk = run()
finally:
    t.NATIVE = old_native
record("W35 the pin a stale copy of fxnvhw.h (a line the fork lacks)", fails, sk)

# ---- H1-H3: the tests' own scanner ----
def h1_fspans(text):
    return [(None, a, b) for _, a, b in real_fspans(text)]


def h2_fn_diff(old, new):
    ch, add, rem, _ = real_fn_diff(old, new)
    return ch, add, rem, ([], [])


for name, attr, fn in (("H1 _fspans names no function", "_fspans", h1_fspans),
                       ("H2 _fn_diff sees no line outside a function", "_fn_diff", h2_fn_diff),
                       ("H3 _literals_joined joins nothing", "_literals_joined", lambda s: s)):
    real = getattr(t, attr)
    setattr(t, attr, fn)
    try:
        fails, sk = run()
    finally:
        setattr(t, attr, real)
    record(name, fails, sk)


# ---- B1-B6: the S3 DLL ----
def section(data, name):
    pe = int.from_bytes(data[0x3c:0x40], "little")
    nsec = int.from_bytes(data[pe + 6:pe + 8], "little")
    opt = int.from_bytes(data[pe + 20:pe + 22], "little")
    base = int.from_bytes(data[pe + 24 + 28:pe + 24 + 32], "little")
    sh = pe + 24 + opt
    for i in range(nsec):
        s = data[sh + 40 * i:sh + 40 * i + 40]
        if s[:8].rstrip(b"\0") == name:
            va = int.from_bytes(s[12:16], "little")
            rsz = int.from_bytes(s[16:20], "little")
            rptr = int.from_bytes(s[20:24], "little")
            return base, va, rptr, rsz
    raise AssertionError(name)


def in_section(data, sec, needle):
    base, va, rptr, rsz = section(data, sec)
    blob = data[rptr:rptr + rsz]
    assert blob.count(needle) == 1, (sec, needle)
    return rptr + blob.index(needle)


def in_file(data, needle):
    assert data.count(needle) == 1, needle
    return data.index(needle)


def find_movss(data):
    """a movss in _fxnvHwState's neighbourhood... any function: F3 0F 10/11 made F2 (movsd, SSE2)"""
    base, va, rptr, rsz = section(data, b".text")
    p = os.path.join(OUT, "probe.dll")
    open(p, "wb").write(data)
    out = subprocess.run([t.MOBJDUMP, "-d", "--no-show-raw-insn", p], capture_output=True,
                         text=True, check=True).stdout
    for ln in out.splitlines():
        m = re.match(r"^\s*([0-9a-f]+):\s+movss\s+.*%xmm", ln)
        if m:
            off = int(m.group(1), 16) - base - va + rptr
            if data[off] == 0xF3 and data[off + 1] == 0x0F and data[off + 2] in (0x10, 0x11):
                return off, b"\xF2"
    raise AssertionError("no movss found")


def patched_dll(name, find):
    data = bytearray(t.DLL4.read_bytes())
    off, new = find(bytes(data))
    data[off:off + len(new)] = new
    p = t.Path(OUT) / f"{name}.dll"
    p.write_bytes(bytes(data))
    return p, hashlib.md5(bytes(data)).hexdigest()


def dll_mutant(name, p, m):
    old = (t.DLL4, t.DLL4_MD5)
    t.DLL4, t.DLL4_MD5 = p, m
    try:
        fails, sk = run()
    finally:
        t.DLL4, t.DLL4_MD5 = old
    record(name, fails, sk)


dll_mutant("B1 S2's DLL (16d935a0) where the S3 DLL should be", t.DLL3, t.DLL3_MD5)
for name, find in [
        ("B2 the programs line misspelt in the DLL (nv10 programz)",
         lambda b: (in_section(b, b".rdata", b"nv10 programs: drawn p1") + len("nv10 program"), b"z")),
        ("B3 an SSE2 instruction (one movss made movsd)", find_movss),
        ("B4 an import renamed (msvcrt getenv -> getenw)",
         lambda b: (in_section(b, b".idata", b"getenv\x00") + 5, b"w")),
        ("B5 an export renamed (glBegin -> glBegim)",
         lambda b: (in_section(b, b".edata", b"\x00glBegin\x00") + 7, b"m")),
        ("B6 a function renamed in the symbol table (_fxnvHwState -> _fxnvHwStatf)",
         lambda b: (in_file(b, b"_fxnvHwState\x00") + len("_fxnvHwStat"), b"f"))]:
    tag = name.split()[0]
    p, m = patched_dll(tag, find)
    dll_mutant(name, p, m)


# ---- V1-V6: the Wine verdict ----
def wine_copy(name, edit):
    d = t.Path(OUT) / name
    shutil.rmtree(d, ignore_errors=True)
    d.mkdir(parents=True)
    txt = t.WINE3.read_text()
    old, new, times = edit if len(edit) == 3 else edit + (1,)
    assert txt.count(old) == times, (old, txt.count(old))      # every occurrence is edited
    p = d / "results.txt"
    p.write_text(txt.replace(old, new))
    return p


real_wine3 = t.WINE3
for name, edit in [
        ("V1 the verdict FAIL", ("\nRESULT: PASS\n", "\nRESULT: FAIL\n")),
        ("V2 a FAIL line after the verdict", ("\nRESULT: PASS\n", "\nRESULT: PASS\n  FAIL s3v p1 (P1): one\n")),
        ("V3 the verdict on another DLL (S2's md5)", (t.DLL4_MD5, t.DLL3_MD5)),
        ("V4 a draw short of its kind's program in the draw mode",
         ("s3d  programming: 30 of 30 draws", "s3d  programming: 29 of 30 draws")),
        ("V5 the unset path's comparison missing (no 'same u1 r1' line: both renamed)",
         ("\nsame u1   r1 ", "\nsome u1   r1 ", 2)),
        ("V6 the verdict against another reference DLL",
         (f"reference (0.1.105) md5 {t.DLL105_MD5}", "reference (0.1.105) md5 " + "0" * 32)),
        ("V7 O6's comparison with its ARB twin missing (the draw-mode line renamed)",
         ("s3d.o6_p2env=p2c_arb", "s3d.o6_p2env=p2x_arb")),
        ("V8 O7's last A missing (the draw-mode line renamed)", ("s3d.o7_a2 ", "s3d.o7_b2 "))]:
    t.WINE3 = wine_copy(name.split()[0].lower(), edit)
    try:
        fails, sk = run()
    finally:
        t.WINE3 = real_wine3
    record(name, fails, sk)


# ---- M1, M2: MD5SUMS, against a control folder that passes ----
NEED = (t.DLL4.name, "logs/s3/wine/results.txt", "logs/s3/mutation/dll_mutants_s3.txt",
        "logs/s3/mutation/native_mutants_s3.txt", "logs/s3/mutation/py_mutants_s3.txt",
        t.DLL3.name, t.DLL2.name, "README.md")


def md5_dir(name, listed, change=None):
    d = t.Path(OUT) / name
    shutil.rmtree(d, ignore_errors=True)
    (d / "logs/s3/wine").mkdir(parents=True)
    shutil.copy(t.WINE3, d / "logs/s3/wine/results.txt")
    sums = []
    for nm in listed:
        p = d / nm
        md5 = hashlib.md5(p.read_bytes()).hexdigest() if p.exists() else \
            hashlib.md5(nm.encode()).hexdigest()
        if nm == t.DLL4.name:
            md5 = t.DLL4_MD5
        elif nm == t.DLL3.name:
            md5 = t.DLL3_MD5
        sums.append(f"{md5}  {nm}")
    (d / "MD5SUMS").write_text("\n".join(sums) + "\n")
    if change:
        with open(d / change, "a") as f:
            f.write("changed after MD5SUMS\n")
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
fails, sk = with_evid(md5_dir("m1evid", [x for x in NEED if x != t.DLL4.name]), MT)
record("M1 MD5SUMS without the S3 DLL (control: the folder listing all of them passes)", fails, sk)
fails, sk = with_evid(md5_dir("m2evid", NEED, change="logs/s3/wine/results.txt"), MT)
record("M2 the Wine verdict changed after MD5SUMS was written (control as M1's)", fails, sk)

log.append(f"TOTAL {n} mutants, {killed} killed")
by = {f.__name__: [] for f in TESTS + MT}
for ln in log:
    m = re.match(r"([WHBVM]\d+) .*: KILLED \((.*?)\)(?: \[|$)", ln)
    if m:
        for f in m.group(2).split(", "):
            if f in by:
                by[f].append(m.group(1))
log.append(f"per test ({len(by)}): the mutants each one fails under")
for f, ms in by.items():
    log.append(f"  {f}: {len(ms)} ({', '.join(ms) or 'NONE'})")
log.append(f"tests no mutant fails: {sum(1 for ms in by.values() if not ms)}")
print("\n".join(log))
