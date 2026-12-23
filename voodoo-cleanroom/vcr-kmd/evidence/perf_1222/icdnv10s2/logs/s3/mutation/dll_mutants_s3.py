"""Mutation check for the S3 Wine harness (tools/nv10s3_wine.sh, tools/nv10s3_probe.c, the checker
tools/nv10s3_check.py and its evaluator tools/nv10s3_eval.c) against the code it guards. Each mutant
is the fork at S3's head b7a040f with ONE plausible regression, built the way the shipping DLL was
built (build-mesafx-retail.sh, DRVSUFFIX=-nv10, the shipping flags, a .buildnum of 106 so the tag
comes out 0.1.107-nv10, in a candidate tree of its own with the fork extracted by git archive: the
fork's worktree is never touched), then run through the WHOLE matrix (all 18 arms). The checker
must answer FAIL. D0 is the control: unmutated, it must PASS and equal the shipped DLL (aed1d79c)
once the PE header's TimeDateStamp and CheckSum and the export directory's TimeDateStamp are
zeroed. Dold is S2's candidate DLL (16d935a0, 436316a: no program for any kind) through the S3
harness: it must FAIL.

The contract's mutations (design section 7, S3): local and other swapped (D1-D3), the shift dropped
(D4), the palette halved (D5), A's palette built from the wrong vector (D6, D7), iterated alpha left
in a combine (D8, D9), a non-white primary on P2 (D10 draw mode, D11-D12 the vertex mode's no-light
draw), and the palette owner's buggy values (D13 the record left on the flat key, D14 the last DOT3
key not saved, D15 no send at a no-light render start, D16 a global-palette restore for an NV kind,
D17 A's table kept across a changed light, D18 a resend on every combiner change). The rest guard
the other S3 wiring: C1 (D19, D20), the unpaletted A (D21, D22), the vertex units (D23, D24, D29),
the combine-extension exemption (D25), the NV state range (D26), the ARB path (D27, D30).

Round 1 (dll_mutants_s3_round1.txt) killed 28 of 30: D25 and D29 survived, because no probe case
reached them. The probe then gained O6 (P2 under an environment the board cannot combine: D25 sends
it to S1's rule) and O7 (A, the same A sent to S1's rule by a stencil change alone, A again: D29
leaves A's ST1 in the middle draw's vertices), and loads the stencil entry points O7 calls. Round 2
(dll_mutants_s3.txt) is every mutant again against that probe and checker.
Usage: python3 dll_mutants_s3.py <scratch dir> [id ...]"""
import concurrent.futures as cf
import hashlib, os, shutil, struct, subprocess, sys
WT = "/home/voidsstr/development/retro-agent/.claude/worktrees/q2once"
CAND = f"{WT}/voodoo-cleanroom/build/cand-nv10"
FORK = f"{CAND}/build/retro3dfx-gl"
HEAD = "b7a040fea86f4fae1159486d67aa8a0b48c5c66d"
EV = f"{WT}/voodoo-cleanroom/vcr-kmd/evidence/perf_1222"
REF = f"{WT}/voodoo-cleanroom/vcr-kmd/evidence/perf_1221/icd0105/opengl32_retail_v0.1.105_a73eb2b5.dll"
SHIP = f"{EV}/icdnv10s2/opengl32_retail_v0.1.107-nv10_aed1d79c.dll"
OLD = f"{EV}/icdnv10s2/opengl32_retail_v0.1.107-nv10_16d935a0.dll"
HARNESS = f"{WT}/voodoo-cleanroom/tools/nv10s3_wine.sh"
OUT = sys.argv[1]
ONLY = set(sys.argv[2:])
G = "src/mesa/drivers/glide"
H, SU, SC, SH = f"{G}/fxnvhw.h", f"{G}/fxnvsetup.h", f"{G}/fxsetup.c", f"{G}/fxsetup.h"
M = [
 ("D0", "control: unmutated, must PASS", None, None, None),
 ("D1", "P1: local and other swapped (TMU0 passes the upstream's alpha, not its own falloff)", H,
  "   case FXNVH_ST_NV_FALLOFF:              /* G = TEX0.a */\n"
  "      fxnvh_pass(&p->up_a, FXNVH_CMBX_LOCAL_TEXTURE_ALPHA);\n",
  "   case FXNVH_ST_NV_FALLOFF:              /* G = TEX0.a */\n"
  "      fxnvh_pass(&p->up_a, FXNVH_CMBX_OTHER_TEXTURE_ALPHA);\n"),
 ("D2", "A: local and other swapped on both TMUs", H,
  "      fxnvh_pass(&p->up_a, FXNVH_CMBX_LOCAL_TEXTURE_ALPHA);\n"
  "      fxnvh_mul(&p->dn_a, FXNVH_CMBX_OTHER_TEXTURE_ALPHA, FXNVH_CMBX_LOCAL_TEXTURE_ALPHA, 0);\n",
  "      fxnvh_pass(&p->up_a, FXNVH_CMBX_OTHER_TEXTURE_ALPHA);\n"
  "      fxnvh_mul(&p->dn_a, FXNVH_CMBX_LOCAL_TEXTURE_ALPHA, FXNVH_CMBX_OTHER_TEXTURE_ALPHA, 0);\n"),
 ("D3", "P3/P5: local and other swapped on both TMUs", H,
  "      fxnvh_mul(&p->up_c, FXNVH_CMBX_LOCAL_TEXTURE_RGB, FXNVH_CMBX_TMU_CCOLOR, 0);\n"
  "      fxnvh_mul(&p->dn_c, FXNVH_CMBX_OTHER_TEXTURE_RGB, FXNVH_CMBX_LOCAL_TEXTURE_RGB, 0);\n",
  "      fxnvh_mul(&p->up_c, FXNVH_CMBX_OTHER_TEXTURE_RGB, FXNVH_CMBX_TMU_CCOLOR, 0);\n"
  "      fxnvh_mul(&p->dn_c, FXNVH_CMBX_LOCAL_TEXTURE_RGB, FXNVH_CMBX_OTHER_TEXTURE_RGB, 0);\n"),
 ("D4", "the shift dropped (P2 in the vertex mode: the ratio palette holds half)", H,
  "         p->up_a.shift = 1;", "         p->up_a.shift = 0;"),
 ("D5", "A's table halved", H,
  "      dst[i] = fxnvh_near6(fxnvh_term(n[i], lq)) * 0x01010101u;",
  "      dst[i] = (fxnvh_near6(fxnvh_term(n[i], lq)) >> 1) * 0x01010101u;"),
 ("D6", "A's table built from C1, not C0", SU,
  "fxnv_amb_ensure(fxMesa, GR_TMU1, fxd3_src_palette(fxMesa, ti), ctx->NVCombine.c0);",
  "fxnv_amb_ensure(fxMesa, GR_TMU1, fxd3_src_palette(fxMesa, ti), ctx->NVCombine.c1);"),
 ("D7", "A's table built from C0 with x and y swapped", SU,
  "   lq[0] = fxnvh_lq(c0[0]);\n   lq[1] = fxnvh_lq(c0[1]);\n",
  "   lq[0] = fxnvh_lq(c0[1]);\n   lq[1] = fxnvh_lq(c0[0]);\n"),
 ("D8", "iterated alpha left in the frame buffer's alpha combine (every program x the primary's "
  "alpha)", H,
  "   fxnvh_pass(&p->fbi_a, FXNVH_CMBX_TEXTURE_ALPHA);\n",
  "   fxnvh_mul(&p->fbi_a, FXNVH_CMBX_TEXTURE_ALPHA, FXNVH_CMBX_ITALPHA, 0);\n"),
 ("D9", "iterated alpha left in A's TMU0 combine (table x the primary's alpha)", H,
  "      fxnvh_mul(&p->dn_a, FXNVH_CMBX_OTHER_TEXTURE_ALPHA, FXNVH_CMBX_LOCAL_TEXTURE_ALPHA, 0);\n",
  "      fxnvh_mul(&p->dn_a, FXNVH_CMBX_OTHER_TEXTURE_ALPHA, FXNVH_CMBX_ITALPHA, 0);\n"),
 ("D10", "a non-white primary on P2, the draw mode (its pass modulates by the iterated colour, "
  "as ARB's MODULATE)", H,
  "         fxnvh_pass(&p->up_a, FXNVH_CMBX_LOCAL_TEXTURE_ALPHA);\n"
  "         fxnvh_pass(&p->up_c, FXNVH_CMBX_LOCAL_TEXTURE_RGB);\n",
  "         fxnvh_mul(&p->up_a, FXNVH_CMBX_ITALPHA, FXNVH_CMBX_LOCAL_TEXTURE_ALPHA, 0);\n"
  "         fxnvh_mul(&p->up_c, FXNVH_CMBX_ITRGB, FXNVH_CMBX_LOCAL_TEXTURE_RGB, 0);\n"),
 ("D11", "a non-white primary on P2, the vertex mode with no light (fxnv_p2_white not called)",
  SC,
  "          && fxMesa->d3state == FXD3S_DOT3)\n         fxnv_p2_white(VB);\n      return;\n",
  "          && fxMesa->d3state == FXD3S_DOT3)\n         ;\n      return;\n"),
 ("D12", "the no-light P2's colour array not white (alpha 0.5)", SC,
  "      fxd3_col_data[i][3] = 1.0F;\n", "      fxd3_col_data[i][3] = 0.5F;\n"),
 ("D13", "the palette owner: A's table not recorded (the record left on the flat key keeps the "
  "G table)", SU,
  "   fxMesa->d3palKey = FXNVH_PAL_AMB;\n", ""),
 ("D14", "the palette owner: the last DOT3 key not saved when A's table replaces it", SU,
  "   fxMesa->d3palDot3Key = fxnvh_saved_key(fxMesa->d3palKey, fxMesa->d3palDot3Key);\n", ""),
 ("D15", "the palette owner: a no-light render start after an NV table sends nothing", SC,
  "         fxd3_ensure(fxMesa, ti->whichTMU == FX_TMU1 ? GR_TMU1 : GR_TMU0,\n"
  "                     fxd3_src_palette(fxMesa, ti),\n"
  "                     fxnvh_dot3_key(fxMesa->d3palKey, fxMesa->d3palDot3Key));\n", ""),
 ("D16", "the palette owner: A's two-texture setup restores the global palette (the record not "
  "hidden)", SU,
  "      if (fxnvh_owns_unit0(st))\n         fxMesa->d3palInHw = GL_FALSE;\n"
  "      fxSetupTextureDoubleTMUNapalm_NoLock(ctx);\n",
  "      fxSetupTextureDoubleTMUNapalm_NoLock(ctx);\n"),
 ("D17", "the palette owner: A's table kept across a changed light (the keep rule ignores it)", H,
  "   return inhw && hwkey == FXNVH_PAL_AMB && hwsrc == src && hwgen == gen\n"
  "       && hwlq[0] == lq[0] && hwlq[1] == lq[1] && hwlq[2] == lq[2];\n",
  "   return inhw && hwkey == FXNVH_PAL_AMB && hwsrc == src && hwgen == gen;\n"),
 ("D18", "the palette owner: every combiner change drops the record (a P2 resends its table)",
  f"{G}/fxnvdraw.c",
  "      fxMesa->nvSerial = ctx->NVCombine.serial;\n",
  "      fxMesa->nvSerial = ctx->NVCombine.serial;\n      fxMesa->d3palInHw = GL_FALSE;\n"),
 ("D19", "P3/P5: TMU1's constant C1 never set", SU,
  "      if (p.konst == FXNVH_K_C1)\n"
  "         fx_sh_grConstantColorValueExt(fxMesa, GR_TMU1, (GrColor_t) fxnvh_pack(ctx->NVCombine.c1));\n",
  ""),
 ("D20", "P3/P5: C1 truncated, not rounded", H,
  "   return (unsigned int) (v * 255.0f + 0.5f);", "   return (unsigned int) (v * 255.0f);"),
 ("D21", "A unpaletted: its constant in the blue byte, not the alpha", SU,
  "(GrColor_t) (fxnvh_ambv_c(lq) << 24));", "(GrColor_t) (fxnvh_ambv_c(lq) << 16));"),
 ("D22", "A unpaletted: unit 0's texture (the bump map) set up, not unit 1's", SU,
  "      const GLuint u = st == FXD3S_NV_AMBV ? 1 : 0;", "      const GLuint u = 0;"),
 ("D23", "A's vertices carry unit 0's coordinates alone", H,
  "   case FXNVH_ST_NV_AMB:\n   case FXNVH_ST_NV_COLOR:   return enabled & 3u;",
  "   case FXNVH_ST_NV_AMB:     return enabled & 1u;\n   case FXNVH_ST_NV_COLOR:   return enabled & 3u;"),
 ("D24", "an NV program's vertices untextured (S2's rule for every NV state)", f"{G}/fxvb.c",
  "      return fxnvEmitUnits(st, ctx->Texture._EnabledUnits);", "      return 0;"),
 ("D25", "the combine-extension exemption back on the NV states (S2's: P2 is FXD3S_DOT3)",
  f"{G}/fxdd.c",
  "       && !ctx->NVCombine.enabled) {   /* [0.1.107-nv10] S3: P2 (FXD3S_DOT3) too */",
  "       && !FXD3S_IS_NV(fxMesa->d3state)) {   /* [0.1.107-nv10] S3: P2 (FXD3S_DOT3) too */"),
 ("D26", "FXD3S_IS_NV back to FXD3S_NV_ZERO alone (the program states lose their setup and "
  "exemptions)", f"{G}/fxdrv.h",
  "#define FXD3S_IS_NV(st) ((st) >= FXD3S_NV_ZERO)", "#define FXD3S_IS_NV(st) ((st) == FXD3S_NV_ZERO)"),
 ("D27", "the ARB path: the vertex mode's shift lost (fxsetup.h's environment tail)", SH,
  "      else if (fxd3_mode_cur == FXD3_VERTEX && textureset == 0)\n         alphaComb.Shift = 1;\n",
  ""),
 ("D29", "the vertex units not chosen again on a state change no vertex-setup bit came with",
  f"{G}/fxtris.c",
  "      if (!newfallback && !oldfallback && fxMesa->d3state != oldd3\n"
  "          && fxMesa->d3state != FXD3S_SKIP)\n         fxnvVertexUnits(ctx);\n", ""),
 ("D30", "a no-light P2 in the draw mode drawn white too (the vertex-mode test dropped)", SC,
  "      if (ctx->NVCombine.enabled && fxd3_mode_cur == FXD3_VERTEX\n"
  "          && fxMesa->d3state == FXD3S_DOT3)\n",
  "      if (ctx->NVCombine.enabled\n          && fxMesa->d3state == FXD3S_DOT3)\n"),
 ("Dold", "S2's candidate DLL itself (16d935a0, built from 436316a: no program for any kind)",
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


def run_matrix(i, dll, d):
    w = subprocess.run(["bash", HARNESS, dll, f"{d}/wine", REF],
                       env=dict(os.environ, NV10S3_RUN=str(40 + i)), capture_output=True,
                       text=True, timeout=5400)
    open(f"{d}/harness.txt", "w").write(w.stdout + w.stderr)
    for f in os.listdir(f"{d}/wine"):              # keep the text a kill is read from
        if f.endswith((".dump", ".dll", ".exe", ".c", ".def")) or f == "nv10s3_eval":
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
        rc, passed, fails = run_matrix(i, OLD, d)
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
        rc, passed, fails = run_matrix(i, f"{d}/icd.dll", d)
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
