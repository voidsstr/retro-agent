/*
 * fxlodbias.h - [retro3dfx 0.1.106 I4] the texture LOD bias a TMU is given.
 *
 * ONE rule, on every path that sets up a TMU - fxsetup.c
 * fxSetupSingleTMU_NoLock (its pointcast branch and its split/trilinear
 * branch, which spreads one texture over both TMUs) and
 * fxSetupDoubleTMU_NoLock - for the GL texture unit whose texture that TMU
 * samples:
 *   1. the application's own GL_TEXTURE_LOD_BIAS_EXT on that unit, once it
 *      has set one in this context (fxddtex.c fxDDTexEnv), clamped as
 *      fxDDTexEnv always clamped it: [-max, max - 0.25];
 *   2. else the forced bias (fxsetup.c fxForcedLodBias: a non-zero
 *      FX_LOD_BIAS, else RETROGL_AA_LOD_BIAS while the context renders with
 *      anti-aliasing), when it is not 0;
 *   3. else the bias the board's own Glide gave every TMU when it opened the
 *      board (fxlb_open_bias), i.e. what each TMU held up to 0.1.105 whenever
 *      nothing else wrote it: grSstWinOpen's assertDefaultState writes 0.5 on
 *      a Voodoo 4/5 (h5 Glide gsst.c) and 0.0 on every other board (cvg
 *      gsst.c, the Voodoo 2; h3 gsst.c, the Banshee and Voodoo 3; sst1
 *      gsst.c, Voodoo Graphics and Rush).
 *
 * No write in the default configuration. A context that asks for no bias
 * (no application bias, no forced bias) sends no grTexLodBiasValue at all,
 * exactly as 0.1.104: until the context has written a bias, fxlb_changed
 * reads the shadow's reset fill as "the board's open-time bias" - the value
 * both points that reset the shadow leave in the TMUs (the board open itself;
 * grGlideSetState of a state captured from the open, or saved while the
 * context had written nothing) - so rule 3 finds it already there. Once the
 * context has written one, a reset means "unknown": grGlideSetState may have
 * put back a bias it wrote, and the next setup writes. Rule 3's value is
 * therefore only ever WRITTEN to put a TMU back after another unit's bias.
 * (The first version of I4 wrote h5's 0.5 to every TMU after every reset, on
 * every board: on a Voodoo 2 or 3, whose Glide opens the TMUs at 0.0 and
 * writes the bias raw, that is half a mip level blurrier than 0.1.104 in the
 * default configuration - review of the 0.1.106-quality candidate,
 * 2026-12-22.)
 *
 * Up to 0.1.105 there were three rules. fxDDTexEnv wrote the application's
 * bias at once to BOTH TMUs, whichever unit it was set on. The single-TMU
 * setup then overwrote it with a non-zero forced bias at every setup (the
 * forced bias won). The two-TMU setup wrote no bias at all, so a
 * multitextured pass got whatever the last write had left: the forced bias
 * on a TMU a single-texture setup had used, Glide's open-time bias on the
 * other, or the bias of whichever unit the application had set last, on both.
 *
 * The per-object bias (glTexParameter GL_TEXTURE_LOD_BIAS, GL 1.4's - Mesa
 * 6.2 stores it in gl_texture_object's LodBias whenever EXT_texture_lod_bias
 * is on, although GL_VERSION says 1.2) is not part of the rule: no path of
 * this driver has ever read it (in Mesa only swrast's NV fragment programs
 * do). A separate finding, left as it was.
 *
 * Host-testable: no Mesa or Glide type (tests/native/test_icd_lodbias_rule.c
 * compiles this file).
 */
#ifndef FXLODBIAS_H
#define FXLODBIAS_H

/* h5 Glide gsst.c assertDefaultState: grTexLodBiasValue(GR_TMUn, 0.5F) */
#define FXLB_OPEN_NAPALM 0.5f
/* cvg gsst.c, h3 gsst.c, sst1 gsst.c assertDefaultState: grTexLodBiasValue(GR_TMUn, 0.0F) */
#define FXLB_OPEN_OTHER  0.0f
/* fxSetupShadowReset's fill (memset 0xff): not a value any rule here computes */
#define FXLB_UNKNOWN     0xffffffffu

/* The bias the board's Glide gave every TMU at the board open. napalm: a
 * Voodoo 4/5 (fxMesa->type >= GR_SSTTYPE_Voodoo4), driven by the h5 Glide. */
static __inline float
fxlb_open_bias(int napalm)
{
   return napalm ? FXLB_OPEN_NAPALM : FXLB_OPEN_OTHER;
}

/* The bias for one TMU. app_set: the application set a bias on the unit the
 * TMU samples (fxDDTexEnv); app: that unit's bias (gl_texture_unit LodBias);
 * forced: fxForcedLodBias; maxbias: ctx->Const.MaxTextureLodBias; open_bias:
 * fxlb_open_bias for this board. */
static __inline float
fxlb_pick(int app_set, float app, float forced, float maxbias, float open_bias)
{
   if (app_set) {
      if (app < -maxbias)
         app = -maxbias;
      else if (app > maxbias - 0.25f)
         app = maxbias - 0.25f;
      return app;
   }
   if (forced != 0.0f)
      return forced;
   return open_bias;
}

/* The LOD bias shadow: 1 = write the bias (and remember it), 0 = this TMU
 * holds exactly this value - grTexLodBiasValue is a FIFO register write (two
 * chip-mask switches with it on a multi-chip board), and the setup runs at
 * every texture bind. *shadow: the bits of the value the TMU was given last,
 * or FXLB_UNKNOWN after fxSetupShadowReset. none_written: the context has
 * written no bias yet, so a reset left open_bias in the TMU (see above);
 * otherwise FXLB_UNKNOWN always writes. Compared as bits. */
static __inline int
fxlb_changed(unsigned int *shadow, float bias, float open_bias, int none_written)
{
   union { float f; unsigned int u; } v;
   if (*shadow == FXLB_UNKNOWN && none_written) {
      v.f = open_bias;
      *shadow = v.u;
   }
   v.f = bias;
   if (*shadow == v.u)
      return 0;
   *shadow = v.u;
   return 1;
}

#endif /* FXLODBIAS_H */
