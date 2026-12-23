"""Mutation check of the S4 review's Wine cases (2026-12-23) against the code they guard. Each mutant
is the fork at the review's head 6406e7a with ONE regression (one or more edits that make it), built
as the shipped DLL was built (cand-nv10's build-mesafx-retail.sh, DRVSUFFIX=-nv10, the shipping
flags, .buildnum 106 so the tag comes out 0.1.107-nv10, in a candidate tree of its own with the fork
extracted by git archive: the fork's worktree is never touched), then run through S4's arms of
tools/nv10s4_wine.sh (NV10S4_ARMS = the fourteen S4 arms) and judged by tools/nv10s4_check.py's
RESULT line in <out>/s4/results.txt (the harness's own exit is non-zero whenever S3's arms are left
out, so it is not the verdict). R0 is the control: unmutated, it must PASS and equal the shipped DLL
(26623b36) once the PE header's TimeDateStamp and CheckSum and the export directory's TimeDateStamp
are zeroed. A mutant is KILLED when S4's checker says FAIL. Mutants marked EQUIVALENT are expected
to survive, for the reason given; they are run to show it.
Usage: python3 dll_mutants_review.py <scratch dir> [id ...]"""
import concurrent.futures as cf
import hashlib, os, shutil, struct, subprocess, sys
WT = "/home/voidsstr/development/retro-agent/.claude/worktrees/q2once"
CAND = f"{WT}/voodoo-cleanroom/build/cand-nv10"
FORK = f"{CAND}/build/retro3dfx-gl"
HEAD = "6406e7a"
EV = f"{WT}/voodoo-cleanroom/vcr-kmd/evidence"
REF = f"{EV}/perf_1221/icd0105/opengl32_retail_v0.1.105_a73eb2b5.dll"
SHIP = f"{EV}/perf_1223/icdnv10s4/opengl32_retail_v0.1.107-nv10_26623b36.dll"
HARNESS = f"{WT}/voodoo-cleanroom/tools/nv10s4_wine.sh"
S4ARMS = "u4 r4 u4d r4d f4 f4d s4v s4d s4vr s4dr s4on s4rat s4fold s4nos"
OUT = sys.argv[1]
ONLY = set(sys.argv[2:])
G = "src/mesa/drivers/glide"
INSTALL = ("   if (tnl->Driver.Render.Start == fxCheckTexSizes)\n"
           "      tnl->Driver.Render.Start = fxnv_p4_start;\n")
SAVE = "      if (!fxMesa->nvP4Put) {\n         fxMesa->nvP4Scale[0] = fxMesa->s0scale;"
SETSC = ("      fxMesa->s0scale = ti->sScale;\n      fxMesa->t0scale = ti->tScale;\n"
         "      fxMesa->inv_s0scale = 1.0F / ti->sScale;\n"
         "      fxMesa->inv_t0scale = 1.0F / ti->tScale;\n")
LOAD = ("   if (!ti->isInTM) {\n      fxTMMoveInTM_NoLock(fxMesa, lobe, FX_TMU0);\n"
        "      fxnv_p4_loads++;\n   }")
BOTH = "   if (needG == needRGB)   /* both (no form writes both) or no colour at all */"
NORGB = "       && in->kind == FXNVM_SPEC && !in->rgb) {"
M = [
 ("R0", "control: unmutated, must PASS", []),
 ("R1", "R1: TMU0's scale not put back after a P4 draw (fxnvdraw.c fxnv_run's restore removed)",
  [(f"{G}/fxnvdraw.c", "   if (fxMesa->nvP4Put)\n      fxnvSpecDrawn(ctx);\n", "")]),
 ("R2", "R1: the scale saved at every P4 render start, not once per draw (EQUIVALENT: tnl's "
  "run_render calls Render.Start once per pipeline run, and fxnv_run puts the scale back after "
  "every run - no second start ever finds nvP4Put set)",
  [(f"{G}/fxnvsetup.h", SAVE, "      {\n         fxMesa->nvP4Scale[0] = fxMesa->s0scale;")]),
 ("R3", "R4: P4's render start put in front of fxCheckTexSizes by fxnvHwState (inside fxtris.c "
  "fxCheckIsInHardware, BEFORE its leave-software block puts fxCheckTexSizes back) instead of by "
  "P4's texture setup", [
     (f"{G}/fxnvsetup.h", INSTALL, ""),
     (f"{G}/fxnvsetup.h", "static void fxnv_p4_start(GLcontext *ctx);",
      "void fxnv_p4_start(GLcontext *ctx);"),
     (f"{G}/fxnvsetup.h", "static void\nfxnv_p4_start(GLcontext *ctx)\n{",
      "void\nfxnv_p4_start(GLcontext *ctx)\n{"),
     (f"{G}/fxnvdraw.c", "   *why = w;\n",
      "   *why = w;\n   if (st == FXD3S_NV_SPEC && TNL_CONTEXT(ctx)->Driver.Render.Start == "
      "fxCheckTexSizes) {\n      extern void fxnv_p4_start(GLcontext *);\n"
      "      TNL_CONTEXT(ctx)->Driver.Render.Start = fxnv_p4_start;\n   }\n")]),
 ("R4", "R4: P4's render start never takes itself out (EQUIVALENT in every output: for any other "
  "state it only calls fxCheckTexSizes - the cost of a call and a compare per render start after "
  "the first P4; the source test pins the uninstall)",
  [(f"{G}/fxnvsetup.h", "   else\n      TNL_CONTEXT(ctx)->Driver.Render.Start = fxCheckTexSizes;\n",
    "")]),
 ("R5", "R6a, S4's D22: a P4 that writes R, G or B drawn with the lobe (fxnvspec.h, no !rgb) "
  "(EQUIVALENT through GL: fxnvmatch.h fxnvm_match calls any program whose mask writes alpha and "
  "R, G or B unknown, and one that writes R, G or B but no alpha can only be COLOR - kind SPEC "
  "never arrives with rgb set; native N12 is its test)",
  [(f"{G}/fxnvspec.h", NORGB, "       && in->kind == FXNVM_SPEC) {")]),
 ("R6", "R6a: the matcher lets the alpha output decide when alpha and R, G, B are written "
  "(fxnvmatch.h: both -> the alpha forms)",
  [(f"{G}/fxnvmatch.h", BOTH, "   if (!needG && !needRGB)")]),
 ("R7", "R6a: R6 and R5 together - a P4 program writing R, G, B and alpha reaches the lobe",
  [(f"{G}/fxnvmatch.h", BOTH, "   if (!needG && !needRGB)"),
   (f"{G}/fxnvspec.h", NORGB, "       && in->kind == FXNVM_SPEC) {")]),
 ("R8", "R6b: the lobe downloaded into TMU0 only once (an evicted lobe is left to the generic "
  "single-texture setup)",
  [(f"{G}/fxnvsetup.h", LOAD, LOAD.replace("if (!ti->isInTM)", "if (!ti->isInTM && !fxnv_p4_loads)"))]),
 ("R9", "R1: the lobe's scale not set for the draw (the unscaled coordinates meet the scale "
  "fxtris.c read from unit 1's cube, or 0)", [(f"{G}/fxnvsetup.h", SETSC, "")]),
 ("R10", "R1: nvP4Put never cleared (every later P4 draw restores the scale the first one saved)",
  [(f"{G}/fxnvsetup.h", "   fxMesa->inv_t0scale = fxMesa->nvP4Scale[3];\n   fxMesa->nvP4Put = GL_FALSE;\n",
    "   fxMesa->inv_t0scale = fxMesa->nvP4Scale[3];\n")]),
]


def md5(p):
    return hashlib.md5(open(p, "rb").read()).hexdigest()


def norm_md5(p):
    b = bytearray(open(p, "rb").read())
    pe = struct.unpack_from("<I", b, 0x3C)[0]
    b[pe + 8:pe + 12] = b"\0\0\0\0"
    opt = pe + 24
    b[opt + 64:opt + 68] = b"\0\0\0\0"
    erva = struct.unpack_from("<I", b, opt + 96)[0]
    nsec, optsz = struct.unpack_from("<H", b, pe + 6)[0], struct.unpack_from("<H", b, pe + 20)[0]
    for i in range(nsec):
        vsz, va, rsz, rptr = struct.unpack_from("<IIII", b, opt + optsz + 40 * i + 8)
        if erva and va <= erva < va + max(vsz, rsz):
            off = erva - va + rptr
            b[off + 4:off + 8] = b"\0\0\0\0"
            break
    return hashlib.md5(bytes(b)).hexdigest()


def one(i, m):
    mid, desc, edits = m
    d = os.path.join(OUT, mid)
    shutil.rmtree(d, ignore_errors=True)
    os.makedirs(f"{d}/build/retro3dfx-gl")
    os.makedirs(f"{d}/out")
    for f in ("build-mesafx-retail.sh", "VERSION"):
        shutil.copy(f"{CAND}/{f}", d)
    open(f"{d}/.buildnum", "w").write("106\n")
    shutil.copytree(f"{CAND}/glide-implib", f"{d}/glide-implib")
    shutil.copytree(f"{CAND}/out/sdk", f"{d}/out/sdk")
    subprocess.run(f"git -C '{FORK}' archive {HEAD} | tar -x -C '{d}/build/retro3dfx-gl'",
                   shell=True, check=True)
    for path, old, new in edits:
        p = f"{d}/build/retro3dfx-gl/{path}"
        t = open(p, encoding="latin-1").read()
        n = t.count(old)
        if n != 1:
            return f"{mid} {desc}: SETUP ERROR - pattern found {n} times in {path}: {old[:60]!r}"
        open(p, "w", encoding="latin-1").write(t.replace(old, new))
    env = dict(os.environ, DRVSUFFIX="-nv10", MESA_LOG=f"{d}/mesa.log", MAKEFLAGS="-j4")
    r = subprocess.run(["bash", f"{d}/build-mesafx-retail.sh"], env=env, capture_output=True,
                       text=True, timeout=3600)
    dll = f"{d}/out/opengl32_retail_v0.1.107-nv10.dll"
    if r.returncode or not os.path.exists(dll):
        return f"{mid} {desc}: BUILD FAILED rc {r.returncode} {(r.stdout + r.stderr)[-300:]}"
    tag = b"[voodoo-cleanroom 0.1.107-nv10]" in open(dll, "rb").read()
    dm, dn = md5(dll), norm_md5(dll)
    shutil.copy(dll, f"{d}/icd.dll")
    shutil.rmtree(f"{d}/build")
    head = f"{mid} {desc}: md5 {dm} (PE and export time/checksum zeroed {dn}), tag {'ok' if tag else 'MISSING'}"
    if mid == "R0":
        head += ("; identical to the shipped DLL" if dm == md5(SHIP) else
                 "; equal to the shipped DLL but for the PE and export time stamps and the checksum"
                 if dn == norm_md5(SHIP) else "; DIFFERENT from the shipped DLL")
    w = subprocess.run(["bash", HARNESS, f"{d}/icd.dll", f"{d}/wine", REF],
                       env=dict(os.environ, NV10S4_RUN=str(9300 + i), NV10S4_ARMS=S4ARMS),
                       capture_output=True, text=True, timeout=5400)
    open(f"{d}/harness.txt", "w").write(w.stdout + w.stderr)
    res = f"{d}/wine/s4/results.txt"
    txt = open(res, encoding="latin-1").read() if os.path.exists(res) else ""
    for sub in ("", "s4", "d3pal"):              # keep the text a kill is read from
        dd = os.path.join(d, "wine", sub)
        if os.path.isdir(dd):
            for f in os.listdir(dd):
                if f.endswith((".dump", ".dll", ".exe", ".c", ".def")) or f in ("nv10s3_eval", "nv10s4_eval", "eval_in.txt", "eval_out.txt"):
                    os.remove(os.path.join(dd, f))
    fails = [ln.strip() for ln in txt.splitlines() if ln.strip().startswith("FAIL")]
    passed = txt.rstrip().endswith("RESULT: PASS")
    if not txt:
        v = "NO VERDICT (S4's results.txt absent)"
    elif mid == "R0":
        v = "PASSED as it must" if passed else "FAILED - the control is broken"
    else:
        v = "SURVIVED" if passed else "KILLED"
    return (head + f"\n  S4 checker: {v} ({len(fails)} FAIL line(s); first: {fails[0][:300] if fails else '-'})"
            + "".join(f"\n      also: {f[:260]}" for f in fails[1:5]))


todo = [(i, m) for i, m in enumerate(M) if not ONLY or m[0] in ONLY]
with cf.ThreadPoolExecutor(max_workers=6) as ex:
    res = list(ex.map(lambda a: one(*a), todo))
print("\n".join(res))
mut = [m[0] for _, m in todo if m[0] != "R0"]
killed = [r.split()[0] for r in res if not r.startswith("R0") and "S4 checker: KILLED" in r]
surv = [r.split()[0] for r in res if not r.startswith("R0") and "S4 checker: SURVIVED" in r]
r0 = [r for r in res if r.startswith("R0")]
print(f"TOTAL {len(mut)} mutants: S4's checker killed {len(killed)} ({' '.join(killed)}), "
      f"survived {len(surv)} ({' '.join(surv)})"
      + (f"; R0 control: {'passed' if 'PASSED as it must' in r0[0] else 'NOT passed'}" if r0 else ""))
