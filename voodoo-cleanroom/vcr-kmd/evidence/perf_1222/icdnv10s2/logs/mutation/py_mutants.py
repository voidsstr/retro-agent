"""Mutation check for the S2 part of tests/python/test_icd_nv10_source.py (the ten test_s2_*
functions). Each mutant is one plausible regression in what a test guards:

  - a fork file's text at the S2 commits, fed to the tests through their own _src2 reader (the
    mutation is applied to S2's head 883994f, and to c0b482e as well for fxnvmatch.h, the one
    file that commit adds - so the commit-chain checks see one consistent history);
  - the pin (tests/native/fxnvmatch_pin.h), in a temporary copy of the pin folder;
  - this folder's README (the trace format the writer must match), in a temporary copy;
  - the DLL, as a patched copy the tests are pointed at (with its own md5, so the test reaches the
    check the patch is aimed at rather than stopping at "not the S2 candidate DLL");
  - this folder's MD5SUMS, in a temporary copy of the folder (README, DLL, MD5SUMS).

Every test_s2_* function but the MD5SUMS one runs against each mutant; the MD5SUMS mutant runs that
test alone, after a control proving the temporary folder passes it unmutated. A mutant is killed
when one test fails. The objdump-based helpers are cached by the file's md5 (their output depends
on the bytes alone), so a DLL is disassembled once per content.
Usage: python3 py_mutants.py <scratch dir>"""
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
TESTS = [getattr(t, n) for n in sorted(dir(t)) if n.startswith("test_s2_") and n != MD5T]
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


def patched_dll(name, find):
    """a copy of the S2 DLL with one patch; find(data) -> (offset, new bytes)"""
    data = bytearray(t.DLL2.read_bytes())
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


base, skips = run()
print(f"unmutated: failing {base}, skipped {skips}")
assert base == [] and skips == [], "the unmutated tests must pass, none skipped"
log, killed, n = [], 0, 0
for name, path, old, new in SRC:
    cnt = real_src2(S2, path).count(old)
    if cnt != 1:
        log.append(f"{name}: SETUP ERROR - pattern found {cnt} times in {path} at {S2[:8]}")
        continue
    t._src2 = fake_for(path, old, new)
    old_native = t.NATIVE
    if path.endswith("fxnvmatch.h"):          # the pin moves with the fork: only the include fails
        t.NATIVE = pin_dir("y20pin", (old, new))
    try:
        fails, sk = run()
    finally:
        t._src2 = real_src2
        t.NATIVE = old_native
    n += 1
    killed += bool(fails)
    log.append(f"{name}: {'KILLED' if fails else 'SURVIVED'} ({', '.join(fails) or '-'})"
               + (f" [skipped: {'; '.join(sk)}]" if sk else ""))

# the pin a stale copy of the fork's file
old_native = t.NATIVE
t.NATIVE = pin_dir("y21pin", ("#define FXNVM_CACHE 8", "#define FXNVM_CACHE 4"))
try:
    fails, sk = run()
finally:
    t.NATIVE = old_native
n += 1
killed += bool(fails)
log.append(f"Y21 the pin is a stale copy (8 cache entries became 4): {'KILLED' if fails else 'SURVIVED'} "
           f"({', '.join(fails) or '-'})")

# the README loses a record's row (the writer still emits D)
d = os.path.join(OUT, "y22evid")
shutil.rmtree(d, ignore_errors=True)
os.makedirs(d)
readme = (t.EVID2 / "README.md").read_text()
assert readme.count("| `D <seq> ") == 1
open(os.path.join(d, "README.md"), "w").write(readme.replace("| `D <seq> ", "| `D: "))
old_evid = t.EVID2
t.EVID2 = t.Path(d)
try:
    fails, sk = run()
finally:
    t.EVID2 = old_evid
n += 1
killed += bool(fails)
log.append(f"Y22 the README's D row lost: {'KILLED' if fails else 'SURVIVED'} ({', '.join(fails) or '-'})")

# the DLL: patched copies, each with its own md5
DLLM = [
 ("Y23 S1's DLL where S2's should be", None),
 ("Y24 the trace header string says v2 in the DLL",
  lambda b: (in_section(b, b".rdata", b"# retrogl nv10 trace v1 - exe") + len("# retrogl nv10 trace v"), b"2")),
 ("Y25 an SSE2 instruction (one movss made movsd)", find_movss),
 ("Y26 an import renamed (msvcrt getenv -> getenw)",
  lambda b: (in_section(b, b".idata", b"getenv\x00") + 5, b"w")),
 ("Y27 an export renamed (glBegin -> glBegim)",
  lambda b: (in_section(b, b".edata", b"\x00glBegin\x00") + 7, b"m")),
]
for name, find in DLLM:
    if find is None:
        p, m = t.DLL, hashlib.md5(t.DLL.read_bytes()).hexdigest()
    else:
        p, m = patched_dll(name.split()[0], find)
    old_dll, old_md5 = t.DLL2, t.DLL2_MD5
    t.DLL2, t.DLL2_MD5 = p, m
    try:
        fails, sk = run()
    finally:
        t.DLL2, t.DLL2_MD5 = old_dll, old_md5
    n += 1
    killed += bool(fails)
    log.append(f"{name}: {'KILLED' if fails else 'SURVIVED'} ({', '.join(fails) or '-'})"
               + (f" [skipped: {'; '.join(sk)}]" if sk else ""))

# MD5SUMS: a folder whose MD5SUMS matches passes (control); one byte of the README changed after
# MD5SUMS was written fails
d = os.path.join(OUT, "y28evid")
shutil.rmtree(d, ignore_errors=True)
os.makedirs(d)
shutil.copy(t.EVID2 / "README.md", d)
shutil.copy(t.DLL2, d)
with open(os.path.join(d, "MD5SUMS"), "w") as f:
    for nm in ("README.md", t.DLL2.name):
        f.write(f"{hashlib.md5(open(os.path.join(d, nm), 'rb').read()).hexdigest()}  {nm}\n")
old_evid = t.EVID2
t.EVID2 = t.Path(d)
try:
    ctl, ctl_sk = run([getattr(t, MD5T)])
    open(os.path.join(d, "README.md"), "a").write("\nchanged after MD5SUMS\n")
    fails, sk = run([getattr(t, MD5T)])
finally:
    t.EVID2 = old_evid
assert ctl == [] and ctl_sk == [], ("the control folder must pass", ctl, ctl_sk)
n += 1
killed += bool(fails)
log.append(f"Y28 a file changed after MD5SUMS was written (control: the same folder before the "
           f"change passes): {'KILLED' if fails else 'SURVIVED'} ({', '.join(fails) or '-'})")
log.append(f"TOTAL {n} mutants, {killed} killed")
by = {f.__name__: [] for f in TESTS + [getattr(t, MD5T)]}
for ln in log:
    m = re.match(r"(Y\d+) .*: KILLED \((.*?)\)", ln)
    if m:
        for f in m.group(2).split(", "):
            if f in by:
                by[f].append(m.group(1))
log.append("per test: the mutants each one fails under")
for f, ms in by.items():
    log.append(f"  {f}: {len(ms)} ({', '.join(ms) or 'NONE'})")
log.append(f"tests no mutant fails: {sum(1 for ms in by.values() if not ms)}")
print("\n".join(log))
