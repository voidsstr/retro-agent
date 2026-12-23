"""Round 2 of the mutation check for the S2 part of tests/python/test_icd_nv10_source.py, after the
review (2026-12-22): the nine test_s2_* functions and the review's six test_s2r_* functions (15),
and the MD5SUMS test on its own. Round 1 (py_mutants.py) ran the ten S2 tests at 883994f / eb55aa08.

  - Y1-Y22: round 1's mutants, unchanged - the fork's text at S2's commits through the tests' own
    _src2 reader, the pin, and the README losing its D row;
  - Y23-Y27: round 1's DLL mutants against eb55aa08 (the S2 DLL tests still check it), and
    Y23r-Y27r the same five against 16d935a0 (the review's DLL, the s2r tests);
  - Y28: a file changed after MD5SUMS was written, against a control folder (README and both DLLs)
    that passes unmutated;
  - Z1-Z13: the review commit 436316a's text, through the tests' own _src3 reader at 436316a only
    (Z12 a git answer instead: fxsetup.c reported changed);
  - Z14, Z15: the README's K row; Z16, Z17, Z19: the review's DLL; Z18: MD5SUMS without it.

Every test but the MD5SUMS one runs against each mutant; the MD5SUMS mutants run that test alone,
after the control. A mutant is killed when one test fails. The objdump helpers are cached by the
file's md5, so a DLL is disassembled once per content.
Usage: python3 py_mutants_round2.py <scratch dir>"""
import hashlib, importlib.util, os, re, shutil, struct, subprocess, sys
WT = "/home/voidsstr/development/retro-agent/.claude/worktrees/q2once"
sys.path.insert(0, f"{WT}/tests/python")
spec = importlib.util.spec_from_file_location("nvsrc", f"{WT}/tests/python/test_icd_nv10_source.py")
t = importlib.util.module_from_spec(spec)
spec.loader.exec_module(t)
OUT = sys.argv[1]
os.makedirs(OUT, exist_ok=True)
G, MK = "src/mesa/drivers/glide", "src/mesa/Makefile.mgw"
S2, MATCH = t.S2, t.MATCH
real_src2 = t._src2


def by_content(fn):
    cache = {}

    def w(path):
        k = hashlib.md5(open(path, "rb").read()).hexdigest()
        if k not in cache:
            cache[k] = fn(path)
        return cache[k]
    return w


t._disasm, t._imports, t._exports = by_content(t._disasm), by_content(t._imports), by_content(t._exports)
MD5T = "test_s2_the_evidence_folder_holds_what_its_md5sums_say"
TESTS = [getattr(t, n) for n in sorted(dir(t))
         if n.startswith(("test_s2_", "test_s2r_")) and n != MD5T]
assert len(TESTS) == 15, [f.__name__ for f in TESTS]
S2FIX, GLIDE = t.S2FIX, t.GLIDE
real_src3, real_changed = t._src3, t._changed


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


X = "   /* [0.1.107-nv10] */"
# (name, file, old, new): applied at S2's head (and at c0b482e for fxnvmatch.h)
SRC = [
 ("Y1 fxnvdraw.c listed twice in the FX=1 sources", MK,
  "\tdrivers/glide/fxlsplit.c \\\n\tdrivers/glide/fxnvdraw.c\n",
  "\tdrivers/glide/fxlsplit.c \\\n\tdrivers/glide/fxnvdraw.c \\\n\tdrivers/glide/fxnvdraw.c\n"),
 ("Y2 the build tag moved (the merge with 0106 conflicts in that line)", f"{G}/fxdd.c",
  'static const char rgl_build_tag[] = "[voodoo-cleanroom 0.1.107-nv10]";',
  'static const char rgl_build_tag[] = "[voodoo-cleanroom 0.1.107-nv10s2]";'),
 ("Y3 a GPL notice in fxnvdraw.c", f"{G}/fxnvdraw.c",
  " * Copyright (c) 2026 the voodoo-cleanroom project. MIT licence, as the rest\n",
  " * Copyright (c) 2026 the voodoo-cleanroom project. MIT licence, as the rest\n"
  " * (parts under the GNU General Public License)\n"),
 ("Y4 FXD3S_IS_NV reaches fxvb.c (a new reference where none is pinned)", f"{G}/fxvb.c",
  "|| fxMesa->d3state == FXD3S_NV_ZERO);", "|| FXD3S_IS_NV(fxMesa->d3state));"),
 ("Y5 fxnvClassify after S1's rule (a dropped draw is never classified)", f"{G}/fxdd.c",
  "   if (ctx->NVCombine.enabled) {\n      fxnvClassify(ctx);\n      if (fxnv_s1_fallback(",
  "   if (ctx->NVCombine.enabled) {\n      if (fxnv_s1_fallback("),
 ("Y6 FXD3S_IS_NV also takes a dropped draw", f"{G}/fxdrv.h",
  "#define FXD3S_IS_NV(st) ((st) == FXD3S_NV_ZERO)",
  "#define FXD3S_IS_NV(st) ((st) == FXD3S_NV_ZERO || (st) == FXD3S_SKIP)"),
 ("Y7 S1's exit back before the texture rules", f"{G}/fxdd.c",
  "   /* Unsupported texture/multitexture cases */\n",
  "   if (fxMesa->d3state == FXD3S_NV_ZERO)\n      return 0;\n   /* Unsupported texture/multitexture cases */\n"),
 ("Y8 the unit-1 target exemption removed (the design's buggy hook)", f"{G}/fxdd.c",
  "          && (ctx->Texture.Unit[1]._ReallyEnabled & ~(TEXTURE_1D_BIT|TEXTURE_2D_BIT))\n"
  "          && !FXD3S_IS_NV(fxMesa->d3state))" + X + "\n",
  "          && (ctx->Texture.Unit[1]._ReallyEnabled & ~(TEXTURE_1D_BIT|TEXTURE_2D_BIT)))\n"),
 ("Y9 an eighth exemption: unit 0's border rule", f"{G}/fxdd.c",
  "\t if (ctx->Texture.Unit[0]._Current->Image[0][ctx->Texture.Unit[0]._Current->BaseLevel]->Border > 0)\n",
  "\t if (ctx->Texture.Unit[0]._Current->Image[0][ctx->Texture.Unit[0]._Current->BaseLevel]->Border > 0\n"
  "\t     && !FXD3S_IS_NV(fxMesa->d3state))" + X + "\n"),
 ("Y10 an exemption first, not last (unit 0's target rule)", f"{G}/fxdd.c",
  "   if ((ctx->Texture.Unit[0]._ReallyEnabled & ~(TEXTURE_1D_BIT|TEXTURE_2D_BIT))\n"
  "       && !(fxMesa->d3state == FXD3S_CUBE && fxMesa->cfUnit == 0)\n"
  "       && !FXD3S_IS_NV(fxMesa->d3state))" + X + "\n",
  "   if (!FXD3S_IS_NV(fxMesa->d3state)" + X + "\n"
  "       && (ctx->Texture.Unit[0]._ReallyEnabled & ~(TEXTURE_1D_BIT|TEXTURE_2D_BIT))\n"
  "       && !(fxMesa->d3state == FXD3S_CUBE && fxMesa->cfUnit == 0))\n"),
 ("Y11 fxnvInstall outside the switch block (the trace read and the pipeline hooked with "
  "RETROGL_NV10 unset)", f"{G}/fxdd.c",
  "      fxnvInstall(ctx, ctx->Extensions.NV_register_combiners);\n   }\n}",
  "   }\n   fxnvInstall(ctx, ctx->Extensions.NV_register_combiners);\n}"),
 ("Y12 the pipeline hooked in every installed context", f"{G}/fxnvdraw.c",
  "   if (advertised || nvt_f) {", "   if (1) {"),
 ("Y13 the trace switch read on every pipeline run", f"{G}/fxnvdraw.c",
  "   nvd_prev(ctx);\n   nv = ctx->NVCombine.enabled != 0;",
  '   nvd_prev(ctx);\n   (void) getenv("RETROGL_NV10_TRACE");\n   nv = ctx->NVCombine.enabled != 0;'),
 ("Y14 fxnvNoteFallback told the bits after they are cleared (moved below newfallback = 0)",
  f"{G}/fxtris.c",
  "      fxnvNoteFallback(ctx, newfallback, act);   /* S2: the bits, and soft (fxnvdraw.c) */\n"
  "      if (act == FXNV_S1_DROP) {\n"
  "         fxMesa->d3state = FXD3S_SKIP;\n"
  "         fxMesa->d3why = FXD3_WHY_NV_SOFT;\n"
  "         fxMesa->s2split = GL_FALSE;\n"
  "      }\n"
  "      else if (act == FXNV_S1_ZERO)\n"
  "         fxMesa->d3state = FXD3S_NV_ZERO;\n"
  "      if (act) {\n"
  "         newfallback = 0;\n"
  "         fxnv_soft++;\n",
  "      if (act == FXNV_S1_DROP) {\n"
  "         fxMesa->d3state = FXD3S_SKIP;\n"
  "         fxMesa->d3why = FXD3_WHY_NV_SOFT;\n"
  "         fxMesa->s2split = GL_FALSE;\n"
  "      }\n"
  "      else if (act == FXNV_S1_ZERO)\n"
  "         fxMesa->d3state = FXD3S_NV_ZERO;\n"
  "      if (act) {\n"
  "         newfallback = 0;\n"
  "         fxnv_soft++;\n"
  "         fxnvNoteFallback(ctx, newfallback, act);\n"),
 ("Y15 the matcher's pointer not the context's last member", f"{G}/fxdrv.h",
  "   struct fxnvm_ctx *nvm;\n};", "   struct fxnvm_ctx *nvm;\n   int nvpad;\n};"),
 ("Y16 fxnv_run counts outside combiners", f"{G}/fxnvdraw.c",
  "   nv = ctx->NVCombine.enabled != 0;\n   if (!nv && !nvt_f)\n      return;",
  "   nv = 1;\n   if (!nv && !nvt_f)\n      return;"),
 ("Y17 a record tag no README documents (K written as Z)", f"{G}/fxnvdraw.c",
  "   nvt_put(ctx, 'K', b);", "   nvt_put(ctx, 'Z', b);"),
 ("Y18 the header claims format v2", f"{G}/fxnvdraw.c",
  '"# retrogl nv10 trace v1 - exe %s, "', '"# retrogl nv10 trace v2 - exe %s, "'),
 ("Y19 the totals line drops 'first 8'", f"{G}/fxnvdraw.c",
  "unknown programs (first 8): %s;", "unknown programs: %s;"),
 ("Y20 fxnvmatch.h gains a Mesa include (fork and pin alike)", f"{G}/fxnvmatch.h",
  '#ifndef FXNV10_H\n#include "fxnv10.h"\n#endif\n',
  '#ifndef FXNV10_H\n#include "fxnv10.h"\n#endif\n#include "mtypes.h"\n'),
]


def fake_for(path, old, new):
    refs = (MATCH, S2) if path.endswith("fxnvmatch.h") else (S2,)

    def fake(ref, p, _path=path, _old=old, _new=new, _refs=refs):
        txt = real_src2(ref, p)
        if p == _path and ref in _refs and _old in txt:
            txt = txt.replace(_old, _new)
        return txt
    return fake


def pin_dir(name, edit=None):
    d = os.path.join(OUT, name)
    shutil.rmtree(d, ignore_errors=True)
    os.makedirs(d)
    for f in os.listdir(t.NATIVE):
        if f.endswith(".h"):
            shutil.copy(t.NATIVE / f, d)
    if edit:
        p = os.path.join(d, "fxnvmatch_pin.h")
        txt = open(p, encoding="latin-1").read()
        old, new = edit
        assert txt.count(old) == 1, old
        open(p, "w", encoding="latin-1").write(txt.replace(old, new))
    return t.Path(d)


def patched_dll(name, find, src):
    """a copy of an S2 DLL with one patch; find(data) -> (offset, new bytes)"""
    data = bytearray(src.read_bytes())
    off, new = find(bytes(data))
    data[off:off + len(new)] = new
    p = os.path.join(OUT, f"{name}.dll")
    open(p, "wb").write(bytes(data))
    return t.Path(p), hashlib.md5(bytes(data)).hexdigest()


def section(data, name):
    pe = struct.unpack_from("<I", data, 0x3C)[0]
    nsec, opt = struct.unpack_from("<H", data, pe + 6)[0], struct.unpack_from("<H", data, pe + 20)[0]
    base = struct.unpack_from("<I", data, pe + 24 + 28)[0]
    for i in range(nsec):
        n, vsz, va, rsz, rptr = struct.unpack_from("<8sIIII", data, pe + 24 + opt + 40 * i)
        if n.rstrip(b"\0") == name:
            return base, va, rptr, rsz
    raise KeyError(name)


def in_section(data, sec, needle):
    base, va, rptr, rsz = section(data, sec)
    hits = [i for i in range(rptr, rptr + rsz) if data.startswith(needle, i)]
    assert len(hits) == 1, (sec, needle, hits)
    return hits[0]


def find_movss(data):
    """the first movss of _fxnvClassify's neighbours... any function: an F3 0F 10/11 movss that
    objdump decodes as such, turned into F2 (movsd, SSE2)"""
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




def in_file(data, needle):
    hits = [i for i in range(len(data)) if data.startswith(needle, i)]
    assert len(hits) == 1, (needle, hits)
    return hits[0]


def fake3(path, edits):
    """the tests' _src3 with edits [(old, new), ...] applied to path at 436316a only"""
    def fake(ref, p, _path=path, _edits=tuple(edits)):
        txt = real_src3(ref, p)
        if p == _path and ref == S2FIX:
            for old, new in _edits:
                assert txt.count(old) == 1, (_path, old[:60])
                txt = txt.replace(old, new)
        return txt
    return fake


def verdict(fails):
    return "KILLED" if fails else "SURVIVED"


base, skips = run()
print(f"unmutated: failing {base}, skipped {skips}")
assert base == [] and skips == [], "the unmutated tests must pass, none skipped"
log, killed, n = [], 0, 0


def record(name, fails, sk=()):
    global n, killed
    n += 1
    killed += bool(fails)
    log.append(f"{name}: {verdict(fails)} ({', '.join(fails) or '-'})"
               + (f" [skipped: {'; '.join(sk)}]" if sk else ""))


# ---- Y1-Y20: round 1's source mutants at S2's commits (the tests' _src2 reader) ----
for name, path, old, new in SRC:
    cnt = real_src2(S2, path).count(old)
    if cnt != 1:
        log.append(f"{name}: SETUP ERROR - pattern found {cnt} times in {path} at {S2[:8]}")
        continue
    t._src2 = fake_for(path, old, new)
    old_native = t.NATIVE
    if path.endswith("fxnvmatch.h"):
        t.NATIVE = pin_dir("y20pin", (old, new))
    try:
        fails, sk = run()
    finally:
        t._src2 = real_src2
        t.NATIVE = old_native
    record(name, fails, sk)

# ---- Y21: the pin a stale copy ----
old_native = t.NATIVE
t.NATIVE = pin_dir("y21pin", ("#define FXNVM_CACHE 8", "#define FXNVM_CACHE 4"))
try:
    fails, sk = run()
finally:
    t.NATIVE = old_native
record("Y21 the pin is a stale copy (8 cache entries became 4)", fails, sk)


def readme_dir(name, old, new):
    d = os.path.join(OUT, name)
    shutil.rmtree(d, ignore_errors=True)
    os.makedirs(d)
    readme = (t.EVID2 / "README.md").read_text()
    assert readme.count(old) == 1, old
    open(os.path.join(d, "README.md"), "w").write(readme.replace(old, new))
    return t.Path(d)


def with_evid(d, tests=TESTS):
    old_evid = t.EVID2
    t.EVID2 = d
    try:
        return run(tests)
    finally:
        t.EVID2 = old_evid


# ---- Y22: the README loses the D row ----
fails, sk = with_evid(readme_dir("y22evid", "| `D <seq> ", "| `D: "))
record("Y22 the README's D row lost", fails, sk)

# ---- Y23-Y27 against eb55aa08 (S2's DLL) and Y23r-Y27r against 16d935a0 (the review's) ----
DLLM = [
 ("Y23 S1's DLL where the S2 DLL should be", None),
 ("Y24 the trace header string says v2 in the DLL",
  lambda b: (in_section(b, b".rdata", b"# retrogl nv10 trace v1 - exe") + len("# retrogl nv10 trace v"), b"2")),
 ("Y25 an SSE2 instruction (one movss made movsd)", find_movss),
 ("Y26 an import renamed (msvcrt getenv -> getenw)",
  lambda b: (in_section(b, b".idata", b"getenv\x00") + 5, b"w")),
 ("Y27 an export renamed (glBegin -> glBegim)",
  lambda b: (in_section(b, b".edata", b"\x00glBegin\x00") + 7, b"m")),
]


def dll_mutant(name, tag, which, p, m):
    old = (t.DLL2, t.DLL2_MD5, t.DLL3, t.DLL3_MD5)
    if which == 2:
        t.DLL2, t.DLL2_MD5 = p, m
    else:
        t.DLL3, t.DLL3_MD5 = p, m
    try:
        fails, sk = run()
    finally:
        t.DLL2, t.DLL2_MD5, t.DLL3, t.DLL3_MD5 = old
    record(name.replace(name.split()[0], tag, 1), fails, sk)


for which, src, suffix, what in ((2, t.DLL2, "", "eb55aa08"), (3, t.DLL3, "r", "16d935a0")):
    for name, find in DLLM:
        tag = name.split()[0] + suffix
        if find is None:
            p, m = t.DLL, hashlib.md5(t.DLL.read_bytes()).hexdigest()
        else:
            p, m = patched_dll(tag, find, src)
        dll_mutant(f"{name} [{what}]", tag, which, p, m)

# ---- Z1-Z13: the review commit's text (the tests' _src3 reader, at 436316a only) ----
ND, DH, TR = f"{GLIDE}/fxnvdraw.c", f"{GLIDE}/fxdrv.h", f"{GLIDE}/fxtris.c"
TAIL = ('"S1\'s counters: %lu check(s) ending in source alpha 0, %lu draw(s) dropped by "\n'
        '              "S1\'s colour-mask rule (they write R, G or B, whatever their kind), %lu dropped "\n'
        '              "after a software-fallback bit",\n')
ARGS = "nvd_softdrop, fxnv_soft,\n              fxnv_zero, fxnv_unknown, fxnv_softdrop);"
ZSRC = [
 ("Z1 the totals line back to S2's (S1's counters printed by nothing)", ND,
  [('"combiners, converted, never taken; %lu of those dropped; %lu conversion(s)); "\n              '
    + TAIL + "              fxnv10_mode_name",
    '"combiners, converted, never taken; %lu of those dropped; %lu conversion(s))",\n'
    "              fxnv10_mode_name"),
   (ARGS, "nvd_softdrop, fxnv_soft);")]),
 ("Z2 two of S1's counters swapped in the arguments", ND,
  "fxnv_zero, fxnv_unknown, fxnv_softdrop);", "fxnv_unknown, fxnv_zero, fxnv_softdrop);"),
 ("Z3 a counter printed twice, another not at all", ND,
  "fxnv_zero, fxnv_unknown, fxnv_softdrop);", "fxnv_zero, fxnv_zero, fxnv_softdrop);"),
 ("Z4 a %lu dropped from the format", ND,
  '%lu dropped "\n              "after a software-fallback bit"', 'dropped "\n              "after a software-fallback bit"'),
 ("Z5 K only for clears with colour or depth", ND,
  "   nvt_put(ctx, 'K', b);\n   if (nvt_f && !nvt_cut)\n      fflush(nvt_f);\n}",
  "   if (mask & 0x4100)\n      nvt_put(ctx, 'K', b);\n   if (nvt_f && !nvt_cut)\n      fflush(nvt_f);\n}"),
 ("Z6 the K record's format changed", ND, '"Clear 0x%x", (unsigned) mask', '"Clear %u", (unsigned) mask'),
 ("Z7 a code change in fxdrv.h (FXD3S_NV_ZERO 5 -> 6)", DH, "#define FXD3S_NV_ZERO 5", "#define FXD3S_NV_ZERO 6"),
 ("Z8 the fxdrv.h note loses its first sentence (why the name is S1's)", DH,
  ' * [S2] The name is S1\'s: S2 classifies first, yet still drops by S1\'s rule\n * alone, so ',
  ' * [S2] '),
 ("Z8b the fxdrv.h note removed whole", DH,
  [(".\n * [S2] The name is S1's: S2 classifies first, yet still drops by S1's rule\n"
    " * alone, so FXD3_WHY_NV_UNKNOWN marks every draw under combiners that writes\n"
    " * R, G or B - a COLOR one too - and means \"dropped by S1's colour-mask rule\",\n"
    " * not \"an unknown program\". fxtris.c counts it in fxnv_unknown, which\n"
    " * fxnvdraw.c's totals line prints as that (with fxnv_zero and fxnv_softdrop,\n"
    " * S1's other counters) */", " */")]),
 ("Z8c the fxdrv.h note says FXD3_WHY_NV_UNKNOWN means an unknown program", DH,
  ' * not "an unknown program". ', ' * "an unknown program". '),
 ("Z9 nvt_Clear's comment calls K the frame mark again", ND,
  "/* glClear, whatever its mask: a K line, and the trace goes to the file. Not a\n"
  " * frame mark by itself (the README of the trace: a view starts at a clear\n"
  " * with the depth bit; a stencil-only clear is a shadowed light's) */",
  "/* glClear: the frame mark (K), and the trace goes to the file */"),
 ("Z10 a code change outside fxnvDestroy (every context hooked)", ND,
  "   if (advertised || nvt_f) {", "   if (1) {"),
 ("Z11 a code change inside fxnvDestroy beside the totals line", ND,
  "      FREE(c);\n      fxMesa->nvm = NULL;\n", "      FREE(c);\n"),
 ("Z13 an extra fxnv_zero increment in fxtris.c", TR,
  "      if (fxMesa->d3state == FXD3S_NV_ZERO)\n         fxnv_zero++;\n",
  "      if (fxMesa->d3state == FXD3S_NV_ZERO)\n         fxnv_zero++;\n      fxnv_zero++;\n"),
]
for z in ZSRC:
    name, path = z[0], z[1]
    edits = z[2] if len(z) == 3 else [(z[2], z[3])]
    t._src3 = fake3(path, edits)
    try:
        fails, sk = run()
    finally:
        t._src3 = real_src3
    record(name, fails, sk)

# ---- Z12: git reports fxsetup.c changed by the review commit ----
def fake_changed(c, a, b):
    r = real_changed(c, a, b)
    return r | {f"{GLIDE}/fxsetup.c"} if (a, b) == (S2, S2FIX) else r


t._changed = fake_changed
try:
    fails, sk = run()
finally:
    t._changed = real_changed
record("Z12 the review commit also changes fxsetup.c (git's answer)", fails, sk)

# ---- Z14, Z15: the README's K row ----
NEWK = [r for r in (t.EVID2 / "README.md").read_text().splitlines() if r.startswith("| `K <seq> ")]
assert len(NEWK) == 1
fails, sk = with_evid(readme_dir("z14evid", NEWK[0], t.K_ROW_S2))
record("Z14 the README's K row back to S2's (the frame mark)", fails, sk)
fails, sk = with_evid(readme_dir("z15evid", "`0x400` for the stencil alone", "and other masks"))
record("Z15 the README's K row without the stencil-only 0x400", fails, sk)

# ---- Z16, Z17, Z19: the review's DLL ----
p, m = patched_dll("Z16", lambda b: (in_section(b, b".rdata", b"S1's counters: %lu check(s)")
                                      + len("S1's count"), b"a"), t.DLL3)
dll_mutant("Z16 the DLL's totals line misspelt (S1's countars)", "Z16", 3, p, m)
dll_mutant("Z17 eb55aa08 where 16d935a0 should be", "Z17", 3, t.DLL2, t.DLL2_MD5)
p, m = patched_dll("Z19", lambda b: (in_file(b, b"\x00_nvt_Clear@4\x00") + len("\x00_nvt_Clea"), b"2"), t.DLL3)
dll_mutant("Z19 a function renamed in the DLL's symbol table (_nvt_Clear@4 -> _nvt_Clea2@4)", "Z19", 3, p, m)

# ---- Y28, Z18: MD5SUMS, against a control folder that passes ----
def md5_dir(name, names):
    d = os.path.join(OUT, name)
    shutil.rmtree(d, ignore_errors=True)
    os.makedirs(d)
    for src_p in (t.EVID2 / "README.md", t.DLL2, t.DLL3):
        shutil.copy(src_p, d)
    with open(os.path.join(d, "MD5SUMS"), "w") as f:
        for nm in names:
            f.write(f"{hashlib.md5(open(os.path.join(d, nm), 'rb').read()).hexdigest()}  {nm}\n")
    return t.Path(d)


ALL3 = ("README.md", t.DLL2.name, t.DLL3.name)
d = md5_dir("y28evid", ALL3)
ctl, ctl_sk = with_evid(d, [getattr(t, MD5T)])
assert ctl == [] and ctl_sk == [], ("the control folder must pass", ctl, ctl_sk)
open(os.path.join(d, "README.md"), "a").write("\nchanged after MD5SUMS\n")
fails, sk = with_evid(d, [getattr(t, MD5T)])
record("Y28 a file changed after MD5SUMS was written (control: the same folder before the change "
       "passes)", fails, sk)
d = md5_dir("z18evid", ALL3)
ctl, ctl_sk = with_evid(d, [getattr(t, MD5T)])
assert ctl == [] and ctl_sk == [], ("the control folder must pass", ctl, ctl_sk)
d = md5_dir("z18evid", ALL3[:2])
fails, sk = with_evid(d, [getattr(t, MD5T)])
record("Z18 MD5SUMS without the review's DLL (control: the folder listing all three passes)", fails, sk)

log.append(f"TOTAL {n} mutants, {killed} killed")
by = {f.__name__: [] for f in TESTS + [getattr(t, MD5T)]}
for ln in log:
    m = re.match(r"([YZ]\d+[a-z]?) .*: KILLED \((.*?)\)(?: \[|$)", ln)
    if m:
        for f in m.group(2).split(", "):
            if f in by:
                by[f].append(m.group(1))
log.append(f"per test ({len(by)}): the mutants each one fails under")
for f, ms in by.items():
    log.append(f"  {f}: {len(ms)} ({', '.join(ms) or 'NONE'})")
log.append(f"tests no mutant fails: {sum(1 for ms in by.values() if not ms)}")
print("\n".join(log))
