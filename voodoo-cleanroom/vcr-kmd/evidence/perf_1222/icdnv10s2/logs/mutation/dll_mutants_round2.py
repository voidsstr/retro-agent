"""Mutation check, round 2 (after the S2 review of 2026-12-22), for the S2 Wine probe
(tools/nv10s2_wine.sh, tools/nv10s2_probe.c and the checker tools/nv10s2_check.py) against the
code it guards. As dll_mutants.py (round 1, the fork at 883994f), but on the review's head
436316a: each mutant is that fork with ONE plausible regression, built the way the shipping DLL
was built (build-mesafx-retail.sh, DRVSUFFIX=-nv10, the shipping flags, a .buildnum of 106 so
the tag comes out 0.1.107-nv10, in a candidate tree of its own with the fork extracted by git
archive), then run through the WHOLE matrix. The checker must answer FAIL. D0 is the control:
unmutated, it must PASS and equal the shipped DLL once the PE header's TimeDateStamp and
CheckSum and the export directory's TimeDateStamp are zeroed (round 1 zeroed only the first
two, so its D0 read "DIFFERENT"). D1-D16 are round 1's mutants again; D17-D20 guard the review's
fixes (K for every clear; S1's counters on the totals line); Dold is the S2 DLL itself (eb55aa08,
883994f: no S1 counters on its totals line) through the new probe and checker - it must FAIL.
Usage: python3 dll_mutants_round2.py <scratch dir> [id ...]"""
import concurrent.futures as cf
import hashlib, os, shutil, struct, subprocess, sys
WT = "/home/voidsstr/development/retro-agent/.claude/worktrees/q2once"
CAND = f"{WT}/voodoo-cleanroom/build/cand-nv10"
FORK = f"{CAND}/build/retro3dfx-gl"
HEAD = "436316ab4b36c0753f835a1974bd5189fd186c93"
EV = f"{WT}/voodoo-cleanroom/vcr-kmd/evidence/perf_1222"
REF = f"{WT}/voodoo-cleanroom/vcr-kmd/evidence/perf_1221/icd0105/opengl32_retail_v0.1.105_a73eb2b5.dll"
S1DLL = f"{EV}/icdnv10/opengl32_retail_v0.1.107-nv10_3451e92b.dll"
SHIP = f"{EV}/icdnv10s2/opengl32_retail_v0.1.107-nv10_16d935a0.dll"
OLD = f"{EV}/icdnv10s2/opengl32_retail_v0.1.107-nv10_eb55aa08.dll"
HARNESS = f"{WT}/voodoo-cleanroom/tools/nv10s2_wine.sh"
OUT = sys.argv[1]
ONLY = set(sys.argv[2:])
G = "src/mesa/drivers/glide"
M = [
 ("D0", "control: unmutated, must PASS", None, None, None),
 ("D1", "the unit-1 target exemption removed (the design's buggy hook: FX_FALLBACK_TEXTURE_MAP "
  "for P2/P4's normalisation cube on unit 1)", f"{G}/fxdd.c",
  "          && (ctx->Texture.Unit[1]._ReallyEnabled & ~(TEXTURE_1D_BIT|TEXTURE_2D_BIT))\n"
  "          && !FXD3S_IS_NV(fxMesa->d3state))   /* [0.1.107-nv10] */\n",
  "          && (ctx->Texture.Unit[1]._ReallyEnabled & ~(TEXTURE_1D_BIT|TEXTURE_2D_BIT)))\n"),
 ("D2", "the unit-0 target exemption removed (falloff with a cube on unit 0)", f"{G}/fxdd.c",
  "       && !(fxMesa->d3state == FXD3S_CUBE && fxMesa->cfUnit == 0)\n"
  "       && !FXD3S_IS_NV(fxMesa->d3state))   /* [0.1.107-nv10] */\n",
  "       && !(fxMesa->d3state == FXD3S_CUBE && fxMesa->cfUnit == 0))\n"),
 ("D3", "the fxcb_unit_served exemption removed (a leftover COMBINE the Napalm cannot set)",
  f"{G}/fxdd.c",
  "           || (fxMesa->haveTwoTMUs && !fxcb_unit_served(&ctx->Texture.Unit[1])))\n"
  "       && !FXD3S_IS_NV(fxMesa->d3state)) {   /* [0.1.107-nv10] */\n",
  "           || (fxMesa->haveTwoTMUs && !fxcb_unit_served(&ctx->Texture.Unit[1])))) {\n"),
 ("D4", "the classifier not called from fx_check_IsInHardware", f"{G}/fxdd.c",
  "   if (ctx->NVCombine.enabled) {\n      fxnvClassify(ctx);\n",
  "   if (ctx->NVCombine.enabled) {\n"),
 ("D5", "the fallback bits and soft not recorded (fxtris.c's hook removed)", f"{G}/fxtris.c",
  "      fxnvNoteFallback(ctx, newfallback, act);   /* S2: the bits, and soft (fxnvdraw.c) */\n",
  ""),
 ("D6", "the trace's chg flag inverted", f"{G}/fxnvdraw.c",
  'nvt_add(&s, " chg=%d", (ctx)->NVCombine.serial != s0);',
  'nvt_add(&s, " chg=%d", (ctx)->NVCombine.serial == s0);'),
 ("D7", "S1's exit back: an NV draw leaves before every texture rule (no border or one-TMU "
  "soft)", f"{G}/fxdd.c",
  "   /* Unsupported texture/multitexture cases */\n",
  "   if (fxMesa->d3state == FXD3S_NV_ZERO)\n      return 0;\n"
  "   /* Unsupported texture/multitexture cases */\n"),
 ("D8", "a serial-keyed cache: emptied before every lookup", f"{G}/fxnvdraw.c",
  "   fxnvm_classify(c, &ctx->NVCombine, mask);\n   c->why =",
  "   c->fill = 0;\n   c->lastValid = 0;\n   fxnvm_classify(c, &ctx->NVCombine, mask);\n"
  "   c->why ="),
 ("D9", "the unknown programs' hashes not recorded for the totals", f"{G}/fxnvdraw.c",
  "   if (c->kind == FXNVM_UNKNOWN)\n      nvd_unknown(c->hash);\n", ""),
 ("D10", "the trace read and the pipeline hooked without the switch (fxnvInstall outside "
  "fxnv10_installs)", f"{G}/fxdd.c",
  "      fxnvInstall(ctx, ctx->Extensions.NV_register_combiners);\n   }\n}\n",
  "   }\n   fxnvInstall(ctx, ctx->Extensions.NV_register_combiners);\n}\n"),
 ("D11", "draws outside combiners counted too", f"{G}/fxnvdraw.c",
  "   if (nv) {\n      if (act == NVD_HW)\n         act = NVD_ODD;                          "
  "/* under combiners: never */\n      nvd_count(fxMesa, act);\n   }\n",
  "   if (nv) {\n      if (act == NVD_HW)\n         act = NVD_ODD;                          "
  "/* under combiners: never */\n   }\n   nvd_count(fxMesa, act);\n"),
 ("D12", "no cap: RETROGL_NV10_TRACE_MB ignored", f"{G}/fxnvdraw.c",
  "   if (nvt_bytes >= nvt_cap) {\n", "   if (0) {\n"),
 ("D13", "the matcher's colour mask reads the alpha bit as R", f"{G}/fxnvdraw.c",
  "   mask = (m[RCOMP] ? FXNVM_MASK_R : 0u)",
  "   mask = (m[ACOMP] ? FXNVM_MASK_R : 0u)"),
 ("D14", "a draw classified on the render-mode/stencil early return keeps the last draw's "
  "decision", f"{G}/fxnvdraw.c",
  "   if (fxMesa->d3state == FXD3S_NONE)\n      fxnvClassify(ctx);\n", ""),
 ("D15", "glCombinerInputNV not traced (one entry point left unwrapped)", f"{G}/fxnvdraw.c",
  "   NVT_WRAP(x, CombinerInputNV);\n", ""),
 ("D16", "the N line written once per context, not when the program changes", f"{G}/fxnvdraw.c",
  "   if (nv && (!nvt_prog_ok || !fxnv_same(&nvt_prog, &ctx->NVCombine))) {",
  "   if (nv && !nvt_prog_ok) {"),
 ("D17", "K written only for a clear with the colour or depth bit (the frame mark the old "
  "comments described)", f"{G}/fxnvdraw.c",
  "   nvt_put(ctx, 'K', b);\n   if (nvt_f && !nvt_cut)\n      fflush(nvt_f);\n",
  "   if (mask & (GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT))\n      nvt_put(ctx, 'K', b);\n"
  "   if (nvt_f && !nvt_cut)\n      fflush(nvt_f);\n"),
 ("D18", "S1's counters printed in the wrong order (fxnv_unknown where fxnv_zero belongs)",
  f"{G}/fxnvdraw.c",
  "              fxnv_zero, fxnv_unknown, fxnv_softdrop);\n",
  "              fxnv_unknown, fxnv_zero, fxnv_softdrop);\n"),
 ("D19", "S1's soft drops printed as 0 (a dead counter again)", f"{G}/fxnvdraw.c",
  "              fxnv_zero, fxnv_unknown, fxnv_softdrop);\n",
  "              fxnv_zero, fxnv_unknown, 0UL);\n"),
 ("D20", "fxtris.c counts a soft drop as a colour-mask drop (fxnv_unknown)", f"{G}/fxtris.c",
  "      else if (fxMesa->d3why == FXD3_WHY_NV_SOFT)\n         fxnv_softdrop++;\n",
  "      else if (fxMesa->d3why == FXD3_WHY_NV_SOFT)\n         fxnv_unknown++;\n"),
 ("Dold", "the S2 DLL itself (eb55aa08, built from 883994f: no S1 counters on its totals line)",
  None, None, None),
]


def md5(p):
    return hashlib.md5(open(p, "rb").read()).hexdigest()


def norm_md5(p):
    """md5 with the PE header's TimeDateStamp and CheckSum and the export directory's
    TimeDateStamp zeroed (the three fields a rebuild of the same source changes)"""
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


def run_matrix(mid, i, dll, d):
    w = subprocess.run(["bash", HARNESS, dll, f"{d}/wine", REF, S1DLL],
                       env=dict(os.environ, NV10S2_RUN=str(300 + i)), capture_output=True,
                       text=True, timeout=5400)
    open(f"{d}/harness.txt", "w").write(w.stdout + w.stderr)
    for f in os.listdir(f"{d}/wine"):              # keep the text a kill is read from
        if f.endswith((".dump", ".dll", ".exe", ".trace")):
            os.remove(f"{d}/wine/{f}")
    fails = [ln.strip() for ln in w.stdout.splitlines() if ln.strip().startswith("FAIL")]
    return w.returncode, w.returncode == 0 and "RESULT: PASS" in w.stdout, fails


def one(i, m):
    mid, desc, path, old, new = m
    d = os.path.join(OUT, mid)
    shutil.rmtree(d, ignore_errors=True)
    os.makedirs(d)
    if mid == "Dold":
        dm = md5(OLD)
        rc, passed, fails = run_matrix(mid, i, OLD, d)
        head = f"{mid} {desc}: md5 {dm}"
    else:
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
            return f"{mid} {desc}: BUILD FAILED rc {r.returncode} {r.stdout[-300:]}"
        tag = b"[voodoo-cleanroom 0.1.107-nv10]" in open(dll, "rb").read()
        dm, dn = md5(dll), norm_md5(dll)
        shutil.copy(dll, f"{d}/icd.dll")
        shutil.rmtree(f"{d}/build")                 # the tree and its objects: ~60 MB
        rc, passed, fails = run_matrix(mid, i, f"{d}/icd.dll", d)
        head = (f"{mid} {desc}: md5 {dm} (PE and export time/checksum zeroed {dn}), "
                f"tag {'ok' if tag else 'MISSING'}")
        if mid == "D0":
            same = ("identical to the shipped DLL" if dm == md5(SHIP) else
                    "equal to the shipped DLL but for the PE and export time stamps and the "
                    "checksum" if dn == norm_md5(SHIP) else "DIFFERENT from the shipped DLL")
            return (f"{head}; {same}; {'PASSED as it must' if passed else 'FAILED - the control is broken'} "
                    f"(rc {rc}; {fails[0][:200] if fails else '-'})")
    return (f"{head}; {'SURVIVED' if passed else 'KILLED'} (rc {rc}; {len(fails)} FAIL "
            f"line(s); first: {fails[0][:260] if fails else '-'})" +
            "".join(f"\n      also: {f[:200]}" for f in fails[1:4]))


todo = [(i, m) for i, m in enumerate(M) if not ONLY or m[0] in ONLY]
with cf.ThreadPoolExecutor(max_workers=4) as ex:
    res = list(ex.map(lambda a: one(*a), todo))
killed = sum(1 for r in res if "KILLED" in r)
mut = sum(1 for (i, m) in todo if m[0] != "D0")
print("\n".join(res))
print(f"TOTAL {mut} mutants, {killed} killed" + ("; D0 control "
      + ("passed" if any(r.startswith('D0') and 'PASSED as it must' in r for r in res) else "NOT passed")
      if any(m[0] == 'D0' for _, m in todo) else ""))
