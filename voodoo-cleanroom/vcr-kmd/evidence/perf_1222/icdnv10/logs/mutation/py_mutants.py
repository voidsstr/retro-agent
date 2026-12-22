"""Mutation check for tests/python/test_icd_nv10_source.py: each mutant replaces one fork file's
text with a copy carrying one plausible regression - fed to the test through its own _src
reader - or points the pin at a stale copy. Since the review round the mutation is applied to
EVERY ref but BASE whose text carries the anchor (as the reviewer's own run2.py did), so the
commit-chain checks see one consistent history and a kill is the targeted test's, not a side
effect of SRC differing from the commits before it. The candidate's source is cff1231. Every
test function of the module runs against each mutant; a mutant is killed when one fails.
P27-P33 are the review round's (Q* naming the reviewer's mutant each one repeats); Q1-Q8 are the
reviewer's eight, run again as they were written."""
import importlib.util, os, sys, tempfile, traceback
WT = "/home/voidsstr/development/retro-agent/.claude/worktrees/q2once"
sys.path.insert(0, f"{WT}/tests/python")
spec = importlib.util.spec_from_file_location("nvsrc", f"{WT}/tests/python/test_icd_nv10_source.py")
t = importlib.util.module_from_spec(spec)
spec.loader.exec_module(t)
real_src = t._src
G, MN = "src/mesa/drivers/glide", "src/mesa/main"
M = [
 ("P1 the extension's row ON", f"{MN}/extensions.c",
  '{ OFF, "GL_NV_register_combiners"', '{ ON,  "GL_NV_register_combiners"'),
 ("P2 the entry points installed without the switch", f"{G}/fxdd.c",
  "   if (fxnv10_installs(fxnv10_mode_cur)) {\n      _mesa_nvcombine_install(ctx);",
  "   _mesa_nvcombine_install(ctx);\n   if (fxnv10_installs(fxnv10_mode_cur)) {"),
 ("P3 advertised without DOT3", f"{G}/fxdd.c",
  "ctx->Extensions.ARB_texture_cube_map,\n                           ctx->Extensions.ARB_texture_env_dot3)",
  "ctx->Extensions.ARB_texture_cube_map, 1)"),
 ("P4 an entry point without NVC_ENTER", f"{MN}/nvcombine.c",
  '   NVC_ENTER(ctx, "glCombinerInputNV");\n', ""),
 ("P5 the flush before the no-change return", f"{MN}/nvcombine.c",
  "   if (!changed)\n      return;\n   FLUSH_VERTICES(ctx, _NEW_TEXTURE);\n   (void) fxnv_set_param(",
  "   FLUSH_VERTICES(ctx, _NEW_TEXTURE);\n   if (!changed)\n      return;\n   (void) fxnv_set_param("),
 ("P6 glEnable without the extension check", f"{MN}/enable.c",
  "         CHECK_EXTENSION(NV_register_combiners, cap);\n", ""),
 ("P7 the cube/DOT3 classifier also runs under combiners", f"{G}/fxdd.c",
  "   else if (((ctx->Texture.Unit[0]._ReallyEnabled", "   if (((ctx->Texture.Unit[0]._ReallyEnabled"),
 ("P8 the conversion outside combiners", f"{G}/fxtris.c",
  "   else if (ctx->NVCombine.enabled) {", "   else if (ctx->NVCombine.enabled || newfallback) {"),
 ("P9 the switch read per texture setup", f"{G}/fxsetup.c",
  "   if (fxMesa->d3state == FXD3S_NV_ZERO) {\n      fxSetupTextureNvZero_NoLock(ctx);",
  '   if (fxMesa->d3state == FXD3S_NV_ZERO && getenv("RETROGL_NV10")) {\n      fxSetupTextureNvZero_NoLock(ctx);'),
 ("P10 the state not last in GLcontext", f"{MN}/mtypes.h",
  "   struct fxnv_state NVCombine;\n};", "   struct fxnv_state NVCombine;\n   int after;\n};"),
 ("P11 PushAttrib pushes the node without the extension", f"{MN}/attrib.c",
  "      if (ctx->Extensions.NV_register_combiners) {\n         struct fxnv_state *nv",
  "      if (1) {\n         struct fxnv_state *nv"),
 ("P12 glGetFloatv writes when off", f"{MN}/get.c",
  '               _mesa_error(ctx, GL_INVALID_ENUM, "glGetFloatv(0x%x)", pname);\n               break;\n',
  '               _mesa_error(ctx, GL_INVALID_ENUM, "glGetFloatv(0x%x)", pname);\n'),
 ("P14 the S1 setup writes alpha from the vertex", f"{G}/fxsetup.c",
  "      fx_sh_grAlphaCombineExt(fxMesa, GR_CMBX_ZERO, GR_FUNC_MODE_ZERO,",
  "      fx_sh_grAlphaCombineExt(fxMesa, GR_CMBX_ITALPHA, GR_FUNC_MODE_X,"),
 ("P15 dropped draws counted as cube skips", f"{G}/fxtris.c",
  "      else if (fxMesa->d3why == FXD3_WHY_NV_SOFT)\n         fxnv_softdrop++;\n", ""),
 ("P16 one more NV test on a hot path", f"{G}/fxvb.c",
  "|| fxMesa->d3state == FXD3S_NV_ZERO);", "|| fxMesa->d3state == FXD3S_NV_ZERO || ctx->NVCombine.enabled);"),
 ("P17 a caps marker missing", f"{G}/fxcaps.h", '   "RETROGL_CAP:RETROGL_NV10=nospec",\n', ""),
 ("P18 the totals line written everywhere", f"{G}/fxapi.c",
  "   if (fxnv10_adv)\n      rgl_log(\"nv10 totals:", "   rgl_log(\"nv10 totals:"),
 ("P20 glGet answers without the extension", f"{MN}/nvcombine.c",
  "   if (!ctx->Extensions.NV_register_combiners)\n      return 0;\n   n = fxnv_get_state", "   n = fxnv_get_state"),
 ("P21 the NV_ZERO exit after the texture tests", f"{G}/fxdd.c",
  "   if (fxMesa->d3state == FXD3S_NV_ZERO)\n      return 0;\n", ""),
 ("P22 the dlist slots installed for every context", f"{MN}/dlist.c",
  "   table->Accum = save_Accum;\n", "   table->Accum = save_Accum;\n   _mesa_dlist_init_nvcombine(table);\n"),
 ("P23 the enable group restored without the extension", f"{MN}/attrib.c",
  "   if (ctx->Extensions.NV_register_combiners) {\n      TEST_AND_UPDATE(", "   if (1) {\n      TEST_AND_UPDATE("),
 ("P24 the switch read in two places", f"{G}/fxapi.c",
  "    const int nv_cube = fxem_scope && fxcm_mode_cur != FXCM_OFF;",
  '    const int nv_cube = fxem_scope && fxcm_mode_cur != FXCM_OFF && getenv("RETROGL_NV10");'),
 ("P25 the log's DOT3 fact differs from the extension's", f"{G}/fxapi.c",
  "    const int nv_dot3 = fxem_scope && fxd3_mode_cur != FXD3_OFF && fxMesa->HaveCmbExt;",
  "    const int nv_dot3 = fxem_scope && fxd3_mode_cur != FXD3_OFF;"),
 ("P26 a GPL header in nvcombine.c", f"{MN}/nvcombine.c",
  " * Permission is hereby granted, free of charge,", " * This program is free software under the GNU General Public License.\n * Permission is hereby granted, free of charge,"),
 ("P27 (review F4, Q6) a converted fallback is still taken: newfallback not cleared", f"{G}/fxtris.c",
  "      if (act) {\n         newfallback = 0;\n         fxnv_soft++;",
  "      if (act) {\n         fxnv_soft++;"),
 ("P28 (review F4) every fallback cleared under combiners, converted or not", f"{G}/fxtris.c",
  "      if (act) {\n         newfallback = 0;\n         fxnv_soft++;",
  "      newfallback = 0;\n      if (act) {\n         fxnv_soft++;"),
 ("P29 (review F4) the context keeps the unconverted bits", f"{G}/fxtris.c",
  "   fxMesa->fallback = newfallback;\n",
  "   fxMesa->fallback = newfallback | (ctx->NVCombine.enabled ? FX_FALLBACK_RENDER_MODE : 0);\n"),
 ("P30 (review F6) the reviewed colour comment back", f"{G}/fxsetup.c",
  "      /* colour, (A + B) * C + D: (ITRGB + 0) * (1 - 0) + 0, the iterated colour */",
  "      /* (A + B) * C + D with every operand zero, C not inverted: 0 */"),
 ("P31 (review F6) the alpha call's comment dropped", f"{G}/fxsetup.c",
  "      /* alpha, (A + B) * C + D: (0 + 0) * 0 + 0 = 0, source alpha 0 */\n", ""),
 ("P32 (review F6) the colour comment says zero", f"{G}/fxsetup.c",
  "(ITRGB + 0) * (1 - 0) + 0, the iterated colour */", "(ITRGB + 0) * 0 + 0 = 0 */"),
 ("P33 (review F6) the zero setup's colour is ITRGB times zero (code)", f"{G}/fxsetup.c",
  "                              GR_CMBX_ZERO, FXTRUE, GR_CMBX_ZERO, FXFALSE, 0, FXFALSE);\n      /* alpha,",
  "                              GR_CMBX_ZERO, FXFALSE, GR_CMBX_ZERO, FXFALSE, 0, FXFALSE);\n      /* alpha,"),
 ("Q1 glCombinerInputNV flushes before its no-change return", f"{MN}/nvcombine.c",
  "   if (!changed)\n      return;\n   FLUSH_VERTICES(ctx, _NEW_TEXTURE);\n   (void) fxnv_set_input(",
  "   FLUSH_VERTICES(ctx, _NEW_TEXTURE);\n   if (!changed)\n      return;\n   (void) fxnv_set_input("),
 ("Q2 the extension row ON", f"{MN}/extensions.c",
  '{ OFF, "GL_NV_register_combiners"', '{ ON, "GL_NV_register_combiners"'),
 ("Q3 an NV_ZERO draw goes through the texture tests", f"{G}/fxdd.c",
  "   if (fxMesa->d3state == FXD3S_NV_ZERO)\n      return 0;\n", ""),
 ("Q4 PushAttrib pushes the NV node without the extension", f"{MN}/attrib.c",
  "      if (ctx->Extensions.NV_register_combiners) {\n         struct fxnv_state *nv",
  "      if (1) {\n         struct fxnv_state *nv"),
 ("Q5 glGetDoublev reads the state without the extension check", f"{MN}/get.c",
  'nvn = _mesa_nvcombine_get(ctx, pname, nv, &nvColor);\n            if (!nvn) {\n               _mesa_error(ctx, GL_INVALID_ENUM, "glGetDoublev',
  'nvn = fxnv_get_state(&ctx->NVCombine, pname, nv, &nvColor);\n            if (!nvn) {\n               _mesa_error(ctx, GL_INVALID_ENUM, "glGetDoublev'),
 ("Q6 a converted fallback is still taken (swrast under combiners)", f"{G}/fxtris.c",
  "      if (act) {\n         newfallback = 0;\n         fxnv_soft++;",
  "      if (act) {\n         fxnv_soft++;"),
 ("Q7 pop_enable_group restores the NV enable without the extension check", f"{MN}/attrib.c",
  "   if (ctx->Extensions.NV_register_combiners) {\n      TEST_AND_UPDATE(ctx->NVCombine.enabled",
  "   {\n      TEST_AND_UPDATE(ctx->NVCombine.enabled"),
 ("Q8 the S1 drop sets no skip reason (counted as a cube-map skip)", f"{G}/fxdd.c",
  "         fxMesa->d3why = FXD3_WHY_NV_UNKNOWN;\n", ""),
]
# the MD5SUMS check reads the evidence folder these logs are part of (written after this run):
# it is no source test, so it is left out here and run on its own once MD5SUMS is final
tests = [getattr(t, n) for n in dir(t) if n.startswith("test_") and callable(getattr(t, n))
         and n != "test_the_evidence_folder_holds_what_its_md5sums_say"]
def run_all():
    fails = []
    for f in tests:
        try:
            f()
        except t.pytest.skip.Exception:
            pass
        except Exception as e:
            fails.append(f.__name__)
    return fails
def fake_for(path, old, new):
    def fake(ref, p, _path=path, _old=old, _new=new):
        txt = real_src(ref, p)
        if p == _path and ref != t.BASE and _old in txt:
            txt = txt.replace(_old, _new)
        return txt
    return fake
base = run_all()
print("unmutated: failing", base)
assert base == [], "the unmutated tests must pass"
log, killed = [], 0
for name, path, old, new in M:
    text = real_src(t.SRC, path)
    n = text.count(old)
    if n != 1:
        log.append(f"{name}: SETUP ERROR - pattern found {n} times in {path}")
        continue
    t._src = fake_for(path, old, new)
    try:
        fails = run_all()
    finally:
        t._src = real_src
    killed += bool(fails)
    log.append(f"{name}: {'KILLED' if fails else 'SURVIVED'} ({', '.join(fails) or '-'})")
# the pin out of date: the test reads tests/native/fxnv10_pin.h
with tempfile.TemporaryDirectory() as d:
    pin = (t.NATIVE / "fxnv10_pin.h").read_text(encoding="latin-1")
    open(os.path.join(d, "fxnv10_pin.h"), "w", encoding="latin-1").write(
        pin.replace("if (n < 1 || n > FXNV_MAX_GENERAL)", "if (n < 1 || n >= FXNV_MAX_GENERAL)"))
    old = t.NATIVE
    t.NATIVE = t.Path(d)
    try:
        fails = run_all()
    finally:
        t.NATIVE = old
    killed += bool(fails)
    log.append(f"P19 the pin is a stale copy: {'KILLED' if fails else 'SURVIVED'} ({', '.join(fails) or '-'})")
log.append(f"TOTAL {len(M) + 1} mutants, {killed} killed")
print("\n".join(log))
