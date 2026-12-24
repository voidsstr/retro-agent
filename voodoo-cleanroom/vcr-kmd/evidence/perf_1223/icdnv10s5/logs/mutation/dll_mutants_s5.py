"""Mutation check of S5's Wine cases (2026-12-24) against the code they guard. Each mutant is the fork
at S5's head with ONE regression (5f1b383 for S5's run, dll_mutants_s5.txt; the review's 30e2152 for
the review's, dll_mutants_s5_review.txt), built as the shipping DLL was built (build-mesafx-retail.sh,
DRVSUFFIX=-nv10s5, the shipping flags, a .buildnum of 106 so the tag comes out 0.1.107-nv10s5, in a
candidate tree of its own with the fork extracted by git archive: the fork's worktree is never
touched), then run through S5's arms of tools/nv10s5_wine.sh (NV10S5_PARTS=s5: r5 r5d r5r o5 f5 of5
u5 ou5 - the ratio arms, the flat and unset arms against S4's DLL; S3's and S4's arms are run, on the
shipped DLL, by the final harness run, logs/wine) and judged by tools/nv10s5_check.py's RESULT line
in <out>/s5/results.txt. D0 is the control: unmutated, it must PASS and equal the shipped DLL
(828d3c0a at 5f1b383, f4cc1a6b at 30e2152) once the PE header's TimeDateStamp and CheckSum and the export directory's TimeDateStamp
are zeroed. A mutant is KILLED when S5's checker says FAIL; the first FAIL lines are kept.
Several mutants are the S5 row's old values (D1 beta_max from the base level, D2 H0 over the slots,
D8 the 75-degree lobe at x2); D5 is the bug the first build had (logs/wine/s5_results_old_dll_0ea633ca.txt).
The first run (the probe before r_farB and r_band) killed 8 of 11: D7 (every paletted map in class 0)
survived because every paletted effective case was class 0 - r_farB (mB, class 2) was added; D11 (the
cull's margin 0) survived because no case sat inside the margin - r_band was added; D9 (the G table to
TMU0) survives by construction, see NOTES.
THE REVIEW (30e2152: the class tables 256 x 256 over a per-class half-width, the effective draw's k
its class's) adds D12-D14, the review's old values in the draw path: k the old tan 80 one for every
class (5f1b383's fxnvr_k_eff), every class table built over tan 80 (5f1b383's one half-width), and
the tables 64 x 64 (the design's side). The review's run is D0 and D12-D14 alone (the ids on the
command line): the rest of the draw path did not change (git diff 5f1b383 30e2152: fxnvratio.h's
class-table code and two lines of fxnvsetup.h).
Usage: python3 dll_mutants_s5.py <scratch dir> <S4 review DLL 26623b36> <0.1.105 DLL a73eb2b5> [id ...]"""
import concurrent.futures as cf
import hashlib, os, shutil, struct, subprocess, sys
WT = "/home/voidsstr/development/retro-agent/.claude/worktrees/nv10s5"
CAND = f"{WT}/voodoo-cleanroom/build/cand-nv10s5"
FORK = f"{CAND}/build/retro3dfx-gl"
HEAD = "30e2152ed39d0e1c6881d18470a3c057a2f945ab"
EV = f"{WT}/voodoo-cleanroom/vcr-kmd/evidence"
SHIP = f"{EV}/perf_1223/icdnv10s5/opengl32_retail_v0.1.107-nv10s5_f4cc1a6b.dll"
HARNESS = f"{WT}/voodoo-cleanroom/tools/nv10s5_wine.sh"
OUT, S4DLL, REF = sys.argv[1], sys.argv[2], sys.argv[3]
ONLY = set(sys.argv[4:])
G = "src/mesa/drivers/glide"
M = [
 ("D0", "control: unmutated, must PASS", None, None, None),
 ("D1", "beta_max from the base level's indices only (the old value: a small level's entries not seen)",
  f"{G}/fxnvsetup.h",
  "         for (i = 0; i < n; i++)\n            x->used[d[i]] = 1;\n         if (img == base)",
  "         if (img == base)\n            for (i = 0; i < n; i++)\n               x->used[d[i]] = 1;\n         if (img == base)"),
 ("D2", "H0 sampled over the slots, not through the call's index list (the old fxd3_mean_dir way)",
  f"{G}/fxnvsetup.h",
  "      fxnvr_analyse(h, c->hstride, c->idx, c->tsize, c->count, r->mask, lo, span, nref,",
  "      fxnvr_analyse(h, c->hstride, NULL, c->tsize, c->count, r->mask, lo, span, nref,"),
 ("D3", "the partner skip never skips a P5", f"{G}/fxnvsetup.h",
  "      if (fxnvr_skip_color(&r->skip, &r->call.key)) {", "      if (0) {"),
 ("D4", "no draw cullable", f"{G}/fxnvsetup.h",
  "      const int cullable = src == FXNVR_SRC_PAL || src == FXNVR_SRC_FLAT;",
  "      const int cullable = 0;"),
 ("D5", "the ratio mode's hooks not put back after fxSetupDDPointers (the first build's bug)",
  f"{G}/fxdd.c", "   if (fxMesa->nvr)\n      fxnvRatioHooks(ctx);\n", ""),
 ("D6", "a G table never kept (sent at every decision)", f"{G}/fxnvsetup.h",
  "   if (fxnvr_g_keep(fxMesa->d3palInHw,", "   if (0 && fxnvr_g_keep(fxMesa->d3palInHw,"),
 ("D7", "every paletted map's effective lobe the 10-degree class", f"{G}/fxnvsetup.h",
  "   const int cls = src == FXNVR_SRC_PAL ? x->cls : FXNVR_CLASS_UNPAL;",
  "   const int cls = src == FXNVR_SRC_PAL ? 0 : FXNVR_CLASS_UNPAL;"),
 ("D8", "the 75-degree lobe drawn at x2 (the old value: G clipped at 2 at 70 degrees)",
  f"{G}/fxnvratio.h", "   p->dn_a.shift = (unsigned char) (shift == 4 ? 2 : 1);", "   p->dn_a.shift = 1;"),
 ("D9", "the G table sent to TMU0, not to the bump map's TMU1", f"{G}/fxnvsetup.h",
  "   fxMesa->Glide.grTexDownloadTableExt(GR_TMU1, GR_TEXTABLE_PALETTE_6666_EXT, &pal);\n   MEMCPY(fxMesa->d3palHw, pal.data, sizeof(fxMesa->d3palHw));\n   fxMesa->d3palDot3Key = fxnvh_saved_key(fxMesa->d3palKey, fxMesa->d3palDot3Key);\n   fxMesa->d3palInHw = GL_TRUE;\n   fxMesa->d3palKey = key;",
  "   fxMesa->Glide.grTexDownloadTableExt(GR_TMU0, GR_TEXTABLE_PALETTE_6666_EXT, &pal);\n   MEMCPY(fxMesa->d3palHw, pal.data, sizeof(fxMesa->d3palHw));\n   fxMesa->d3palDot3Key = fxnvh_saved_key(fxMesa->d3palKey, fxMesa->d3palDot3Key);\n   fxMesa->d3palInHw = GL_TRUE;\n   fxMesa->d3palKey = key;"),
 ("D10", "the skip not ended by an alpha writer", f"{G}/fxnvratio.h",
  "   if (s->armed && !culled && !skipped && alpha_writes)\n      s->armed = 0;",
  "   if (0)\n      s->armed = 0;"),
 ("D11", "the cull's margin 0 (t = theta0 - beta - 31.4)", f"{G}/fxnvratio.h",
  "   const double t = theta0 - beta - (FXNVS_F_CUT + FXNVR_CULL_MARGIN);",
  "   const double t = theta0 - beta - FXNVS_F_CUT;"),
 ("D12", "the effective draw's k the old tan 80 one for every class (5f1b383's fxnvr_k_eff)",
  f"{G}/fxnvsetup.h", "      r->setk = fxnvr_k_cls(d.cls);", "      r->setk = fxnvr_k_cls(3);"),
 ("D13", "every class table built over tan 80 (5f1b383's one half-width), its k still the class's",
  f"{G}/fxnvsetup.h", "         fxnvr_class_table(curve, c, fxnvr_cls_bytes[c]);",
  "         fxnvr_class_table(curve, 3, fxnvr_cls_bytes[c]);"),
 ("D14", "the class tables 64 x 64 (the design's side; the eval, built from the pin, says 256)",
  f"{G}/fxnvratio.h", "#define FXNVR_CLASS_SIZE  256 ", "#define FXNVR_CLASS_SIZE  64 "),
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
    env = dict(os.environ, DRVSUFFIX="-nv10s5", MESA_LOG=f"{d}/mesa.log", MAKEFLAGS="-j4")
    r = subprocess.run(["bash", f"{d}/build-mesafx-retail.sh"], env=env, capture_output=True,
                       text=True, timeout=3600)
    dll = f"{d}/out/opengl32_retail_v0.1.107-nv10s5.dll"
    if r.returncode or not os.path.exists(dll):
        return f"{mid} {desc}: BUILD FAILED rc {r.returncode} {(r.stdout + r.stderr)[-300:]}"
    tag = b"[voodoo-cleanroom 0.1.107-nv10s5]" in open(dll, "rb").read()
    dm, dn = md5(dll), norm_md5(dll)
    shutil.copy(dll, f"{d}/icd.dll")
    shutil.rmtree(f"{d}/build")
    head = f"{mid} {desc}: md5 {dm} (PE and export time/checksum zeroed {dn}), tag {'ok' if tag else 'MISSING'}"
    if mid == "D0":
        head += ("; identical to the shipped DLL" if dm == md5(SHIP) else
                 "; equal to the shipped DLL but for the PE and export time stamps and the checksum"
                 if dn == norm_md5(SHIP) else "; DIFFERENT from the shipped DLL")
    w = subprocess.run(["bash", HARNESS, f"{d}/icd.dll", f"{d}/wine", S4DLL, REF],
                       env=dict(os.environ, NV10S5_RUN=str(600 + i), NV10S5_PARTS="s5"),
                       capture_output=True, text=True, timeout=5400)
    open(f"{d}/harness.txt", "w").write(w.stdout + w.stderr)
    res = f"{d}/wine/s5/results.txt"
    txt = open(res, encoding="latin-1").read() if os.path.exists(res) else ""
    for root, _, files in os.walk(os.path.join(d, "wine")):     # keep the text a kill is read from
        for f in files:
            if f.endswith((".dump", ".dll", ".exe", ".c", ".def", ".o")) or f in ("nv10s5_eval", "eval_in.txt", "eval_out.txt"):
                os.remove(os.path.join(root, f))
    os.remove(f"{d}/icd.dll")
    fails = [ln.strip() for ln in txt.splitlines() if ln.strip().startswith("FAIL")]
    passed = txt.rstrip().endswith("RESULT: PASS")
    if not txt:
        v = "NO VERDICT (S5's results.txt absent)"
    elif mid == "D0":
        v = "PASSED as it must" if passed else "FAILED - the control is broken"
    else:
        v = "SURVIVED" if passed else "KILLED"
    return (head + f"\n  S5 checker: {v} ({len(fails)} FAIL line(s); first: {fails[0][:260] if fails else '-'})"
            + "".join(f"\n      also: {f[:220]}" for f in fails[1:4]))


todo = [(i, m) for i, m in enumerate(M) if not ONLY or m[0] in ONLY]
with cf.ThreadPoolExecutor(max_workers=6) as ex:
    res = list(ex.map(lambda a: one(*a), todo))
print("\n".join(res))
mut = [m[0] for _, m in todo if m[0] != "D0"]
killed = sum(1 for r in res if not r.startswith("D0") and "S5 checker: KILLED" in r)
d0 = [r for r in res if r.startswith("D0")]
print(f"TOTAL {len(mut)} mutants: S5's checker killed {killed}, {len(mut) - killed} survived"
      + (f"; D0 control: {'passed' if 'PASSED as it must' in d0[0] else 'NOT passed'}" if d0 else ""))
NOTES = {
    "D9": "equivalent in every configuration this ICD runs in, the recorder's and the fleet's: the ICD "
          "hands grTexDownloadTableExt a TMU only with MESA_FX_POINTCAST set (fxglidew.c, "
          "tdfx_hook_glide); unset, it is fxg.c's fake_grTexDownloadTableExt, which drops the TMU and "
          "calls grTexDownloadTable - one table for both TMUs, as h5 Glide has (S3's assumption, "
          "icdnv10s2/README.md). Nothing in the tree sets MESA_FX_POINTCAST. A per-TMU palette is "
          "unproven, here as in S1-S4."}
for r in res:
    mid = r.split()[0]
    if mid in NOTES and "S5 checker: SURVIVED" in r:
        print(f"NOTE {mid}: {NOTES[mid]}")
