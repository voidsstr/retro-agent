"""Mutation check of S4's Wine cases (2026-12-23) against the code they guard. Each mutant is the fork
at S4's head 97ad2f9 with ONE regression, built as the shipping DLL was built (build-mesafx-retail.sh,
DRVSUFFIX=-nv10, the shipping flags, a .buildnum of 106 so the tag comes out 0.1.107-nv10, in a
candidate tree of its own with the fork extracted by git archive: the fork's worktree is never
touched), then run through S4's arms of tools/nv10s4_wine.sh (NV10S4_ARMS = the fourteen S4 arms:
u4 r4 u4d r4d f4 f4d s4v s4d s4vr s4dr s4on s4rat s4fold s4nos; S3's arms are the S3 review's and
are run, on the shipped DLL, by the final harness run) and judged by tools/nv10s4_check.py's
RESULT line in <out>/s4/results.txt (the harness's own exit is non-zero whenever S3's arms are left
out, so it is not the verdict). D0 is the control: unmutated, it must PASS and equal the shipped DLL
(2f1a1a9c) once the PE header's TimeDateStamp and CheckSum and the export directory's TimeDateStamp
are zeroed. A mutant is KILLED when S4's checker says FAIL; the first FAIL lines are kept.
Usage: python3 dll_mutants_s4.py <scratch dir> [id ...]"""
import concurrent.futures as cf
import hashlib, os, shutil, struct, subprocess, sys
WT = "/home/voidsstr/development/retro-agent/.claude/worktrees/q2once"
CAND = f"{WT}/voodoo-cleanroom/build/cand-nv10"
FORK = f"{CAND}/build/retro3dfx-gl"
HEAD = "97ad2f93784acfc352d18af13367b029396dcfea"
EV = f"{WT}/voodoo-cleanroom/vcr-kmd/evidence"
REF = f"{EV}/perf_1221/icd0105/opengl32_retail_v0.1.105_a73eb2b5.dll"
SHIP = f"{EV}/perf_1223/icdnv10s4/opengl32_retail_v0.1.107-nv10_2f1a1a9c.dll"
HARNESS = f"{WT}/voodoo-cleanroom/tools/nv10s4_wine.sh"
S4ARMS = "u4 r4 u4d r4d f4 f4d s4v s4d s4vr s4dr s4on s4rat s4fold s4nos"
OUT = sys.argv[1]
ONLY = set(sys.argv[2:])
G = "src/mesa/drivers/glide"
HOOK = "   if (fxMesa->d3state == FXD3S_NV_SPEC)\n      fxnvSpecRenderStart(ctx);\n"
M = [
 ("D0", "control: unmutated, must PASS", None, None, None),
 ("D1", "the render-start hook removed (fxvb.c): unit 1's own coordinates reach TMU0",
  f"{G}/fxvb.c", HOOK, ""),
 ("D2", "the render-start hook on every draw (fxvb.c, no state test): the unset path reached",
  f"{G}/fxvb.c", HOOK, "   fxnvSpecRenderStart(ctx);\n"),
 ("D3", "the coordinates not aliased as unit 0's (the projective check reads unit 0's array)",
  f"{G}/fxnvsetup.h", "   VB->TexCoordPtr[1] = v;\n   VB->TexCoordPtr[0] = v;\n}",
  "   VB->TexCoordPtr[1] = v;\n}"),
 ("D4", "no pre-division by TMU0's scale (s, t written for a scale of 1)",
  f"{G}/fxnvsetup.h", "      as = ti->sScale * fxMesa->inv_s0scale;\n      at = ti->tScale * fxMesa->inv_t0scale;\n",
  "      as = 1.0F;\n      at = 1.0F;\n"),
 ("D5", "the no-scale branch removed (TMU0's scale 0 left as it is)",
  f"{G}/fxnvsetup.h", "      if (!(fxMesa->s0scale > 0.0f) || !(fxMesa->t0scale > 0.0f)) {",
  "      if (0) {"),
 ("D6", "any cube taken for the normalisation cube (no FXCM_KIND_NORM test)",
  f"{G}/fxnvsetup.h", "\n            || fxcm_kind(cube) != FXCM_KIND_NORM)", ")"),
 ("D7", "2 coordinates taken for H (the size fallback at < 2)",
  f"{G}/fxnvsetup.h", "   else if (!in || in->size < 3)", "   else if (!in || in->size < 2)"),
 ("D8", "the lobe downloaded into TMU1", f"{G}/fxnvsetup.h",
  "      fxTMMoveInTM_NoLock(fxMesa, lobe, FX_TMU0);", "      fxTMMoveInTM_NoLock(fxMesa, lobe, FX_TMU1);"),
 ("D9", "the 45-degree table in the flat mode's texture", f"{G}/fxnvsetup.h",
  "   fxnvs_table(lobe, tab);", "   fxnvs_table(lobe + 1, tab);"),
 ("D10", "the lobe point-sampled (GL_NEAREST)", f"{G}/fxnvsetup.h",
  "   v = (GLfloat) GL_LINEAR;\n", "   v = (GLfloat) GL_NEAREST;\n"),
 ("D11", "the lobe repeated, not clamped (GL_REPEAT)", f"{G}/fxnvsetup.h",
  "   v = (GLfloat) GL_CLAMP_TO_EDGE;\n", "   v = (GLfloat) GL_REPEAT;\n"),
 ("D12", "P4 drawn with the lobe in every mode (ratio, fold, nospec too)", f"{G}/fxnvdraw.c",
  "fxnv10_mode_cur == FXNV_FLAT ? FXNVS_P4_FLAT : FXNVS_P4_ZERO", "FXNVS_P4_FLAT"),
 ("D13", "a P4 draw counted as S1's rule (nvd_act)", f"{G}/fxnvdraw.c",
  "   case FXD3S_NV_SPEC:    return NVD_P4;", "   case FXD3S_NV_SPEC:    return NVD_ZERO;"),
 ("D14", "the p4 line's drawn and tables-made arguments swapped", f"{G}/fxnvdraw.c",
  "nvd_prog[6], fxnv_p4_setups, fxnv_p4_built,", "fxnv_p4_built, fxnv_p4_setups, nvd_prog[6],"),
 ("D15", "a lobe download not counted", f"{G}/fxnvsetup.h",
  "      fxTMMoveInTM_NoLock(fxMesa, lobe, FX_TMU0);\n      fxnv_p4_loads++;\n",
  "      fxTMMoveInTM_NoLock(fxMesa, lobe, FX_TMU0);\n"),
 ("D16", "a render start with no TMU0 scale not counted", f"{G}/fxnvsetup.h",
  "         fxnv_p4_noscale++;\n", ""),
 ("D17", "the coordinates' k the 45-degree lobe's", f"{G}/fxnvsetup.h",
  "      const GLfloat k = fxnvs_k(FXNVS_LOBE_FLAT);", "      const GLfloat k = fxnvs_k(1);"),
 ("D18", "P4's vertices carry both units (fxnvspec.h)", f"{G}/fxnvspec.h",
  "   return st == FXNVS_ST_NV_SPEC ? (enabled & 2u) : fxnvh_emit_units(st, enabled);",
  "   return st == FXNVS_ST_NV_SPEC ? (enabled & 3u) : fxnvh_emit_units(st, enabled);"),
 ("D19", "P4's program P3/P5's modulate (fxnvspec.h)", f"{G}/fxnvspec.h",
  "      return fxnvh_program(FXNVH_ST_NV_FALLOFF, FXNVM_V_NONE, 0, p);",
  "      return fxnvh_program(FXNVH_ST_NV_COLOR, FXNVM_V_MODULATE, 0, p);"),
 ("D20", "the outside-TMU0 count inverted", f"{G}/fxnvsetup.h",
  "   if (tmu != FX_TMU0)\n      fxnv_p4_tmu1++;", "   if (tmu == FX_TMU0)\n      fxnv_p4_tmu1++;"),
 ("D21", "the zero corner with q = 0 (fxnvspec.h)", f"{G}/fxnvspec.h",
  "   out[2] = 0.0f;\n   out[3] = 1.0f;\n}", "   out[2] = 0.0f;\n   out[3] = 0.0f;\n}"),
 ("D22", "a P4 that writes R, G or B drawn with the lobe (fxnvspec.h, no !rgb; the probe has no such P4)",
  f"{G}/fxnvspec.h", "       && in->kind == FXNVM_SPEC && !in->rgb) {", "       && in->kind == FXNVM_SPEC) {"),
 ("D23", "s = Hx k + Hz, not + Hz / 2 (fxnvspec.h)", f"{G}/fxnvspec.h",
  "   out[0] = h[0] * k + h[2] * 0.5f;", "   out[0] = h[0] * k + h[2];"),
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
    mid, desc, path, old, new = m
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
    if path:
        p = f"{d}/build/retro3dfx-gl/{path}"
        t = open(p, encoding="latin-1").read()
        n = t.count(old)
        if n != 1:
            return f"{mid} {desc}: SETUP ERROR - pattern found {n} times in {path}"
        open(p, "w", encoding="latin-1").write(t.replace(old, new))
    env = dict(os.environ, DRVSUFFIX="-nv10", MESA_LOG=f"{d}/mesa.log", MAKEFLAGS="-j6")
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
    if mid == "D0":
        head += ("; identical to the shipped DLL" if dm == md5(SHIP) else
                 "; equal to the shipped DLL but for the PE and export time stamps and the checksum"
                 if dn == norm_md5(SHIP) else "; DIFFERENT from the shipped DLL")
    w = subprocess.run(["bash", HARNESS, f"{d}/icd.dll", f"{d}/wine", REF],
                       env=dict(os.environ, NV10S4_RUN=str(600 + i), NV10S4_ARMS=S4ARMS),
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
    elif mid == "D0":
        v = "PASSED as it must" if passed else "FAILED - the control is broken"
    else:
        v = "SURVIVED" if passed else "KILLED"
    return (head + f"\n  S4 checker: {v} ({len(fails)} FAIL line(s); first: {fails[0][:260] if fails else '-'})"
            + "".join(f"\n      also: {f[:220]}" for f in fails[1:4]))


todo = [(i, m) for i, m in enumerate(M) if not ONLY or m[0] in ONLY]
with cf.ThreadPoolExecutor(max_workers=6) as ex:
    res = list(ex.map(lambda a: one(*a), todo))
print("\n".join(res))
mut = [m[0] for _, m in todo if m[0] != "D0"]
killed = sum(1 for r in res if not r.startswith("D0") and "S4 checker: KILLED" in r)
d0 = [r for r in res if r.startswith("D0")]
print(f"TOTAL {len(mut)} mutants: S4's checker killed {killed}, {len(mut) - killed} survived"
      + (f"; D0 control: {'passed' if 'PASSED as it must' in d0[0] else 'NOT passed'}" if d0 else ""))
