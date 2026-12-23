/* fxlbexit_pin.h - GENERATED: VERBATIM fork text (voidsstr/retro3dfx-gl) for
 * tests/native/test_icd_lodbias_exit.c. Written by
 *   python3 tests/python/test_icd0106_lodbias_exit.py --write-pin
 * and checked against the fork byte for byte by that test. Do not edit it by hand.
 *   Q  455aae9b8db9  ICD 0.1.106-quality (I4 after its review); the merge
 *      61e0fb9826dc keeps this text: fxsetup.c fxSetupLodBias, fxddtex.c
 *      fxDDTexEnv's GL_TEXTURE_LOD_BIAS_EXT block
 *   X  88d45a222630  ICD 0.1.106 (branch retro3dfx-0106): fxsetup.c from
 *      fxSetupLodBiasRule's prototype to fxSetupLodBiasChanged, and fxddtex.c
 *      fxDDTexEnv's GL_TEXTURE_LOD_BIAS_EXT block
 * FXLBX_PART picks one: 1 Q setup, 2 X setup, 3 Q texenv block, 4 X texenv block. */
#if FXLBX_PART == 1
/* @@ Q setup: 455aae9b8db9 src/mesa/drivers/glide/fxsetup.c */
static void
fxSetupLodBias(fxMesaContext fxMesa, GrChipID_t tmu, GLuint unit)
{
   GLcontext *ctx = fxMesa->glCtx;
   const float open = fxlb_open_bias(fxMesa->type >= GR_SSTTYPE_Voodoo4);
   const int app_set = unit < 2 && fxMesa->lodBiasSet[unit];
   const float bias = fxlb_pick(app_set,
                                app_set ? ctx->Texture.Unit[unit].LodBias : 0.0f,
                                fxForcedLodBias(fxMesa),
                                (float) ctx->Const.MaxTextureLodBias, open);

   if (tmu < 2 && !fxlb_changed(&fxShadow.sh_lodbias[tmu], bias, open,
                                !fxMesa->lodBiasWritten))
      return;
   fxMesa->lodBiasWritten = GL_TRUE;
   grTexLodBiasValue(tmu, bias);
}
#elif FXLBX_PART == 2
/* @@ X setup: 88d45a222630 src/mesa/drivers/glide/fxsetup.c */
static void fxSetupLodBiasRule(fxMesaContext fxMesa, GrChipID_t tmu, GLuint unit)
   __attribute__((__noinline__));

static void
fxSetupLodBiasRule(fxMesaContext fxMesa, GrChipID_t tmu, GLuint unit)
{
   GLcontext *ctx = fxMesa->glCtx;
   const float open = fxlb_open_bias(fxMesa->type >= GR_SSTTYPE_Voodoo4);
   const float forced = fxForcedLodBias(fxMesa);
   const int app_set = unit < 2 && fxMesa->lodBiasSet[unit];
   const float bias = fxlb_pick(app_set,
                                app_set ? ctx->Texture.Unit[unit].LodBias : 0.0f,
                                forced,
                                (float) ctx->Const.MaxTextureLodBias, open);

   if (tmu < 2 && !fxlb_changed(&fxShadow.sh_lodbias[tmu], bias, open,
                                !fxMesa->lodBiasWritten)) {
      if (!fxMesa->lodBiasSet[0] && !fxMesa->lodBiasSet[1] &&
          forced == 0.0f && !fxMesa->lodBiasWritten)
         fxShadow.sh_lbidle[tmu] = fxMesa;   /* idle: t's later setups are no-ops */
      return;
   }
   fxMesa->lodBiasWritten = GL_TRUE;
   fxShadow.sh_lbidle[0] = fxShadow.sh_lbidle[1] = NULL;
   grTexLodBiasValue(tmu, bias);
}

static __inline void
fxSetupLodBias(fxMesaContext fxMesa, GrChipID_t tmu, GLuint unit)
{
   if (tmu < 2 && fxShadow.sh_lbidle[tmu] == (void *) fxMesa)
      return;
   fxSetupLodBiasRule(fxMesa, tmu, unit);
}

void
fxSetupLodBiasChanged(void)
{
   fxShadow.sh_lbidle[0] = fxShadow.sh_lbidle[1] = NULL;
}
#elif FXLBX_PART == 3
/* @@ Q texenv: 455aae9b8db9 src/mesa/drivers/glide/fxddtex.c */
   if (pname == GL_TEXTURE_LOD_BIAS_EXT) {
      const GLuint u = ctx->Texture.CurrentUnit;
      if (u < 2 && !fxMesa->lodBiasSet[u]) {
         fxMesa->lodBiasSet[u] = GL_TRUE;
         /* once per unit and context: a frame that differs from 0.1.105's in
          * a title that sets a bias is expected, and this line says so */
         rgl_log_x("lodbias: the application set GL_TEXTURE_LOD_BIAS_EXT %g on unit %u - "
                   "that unit's texture gets it from now on (0.1.106 I4)",
                   (double) *param, (unsigned) u);
      }
   }
#elif FXLBX_PART == 4
/* @@ X texenv: 88d45a222630 src/mesa/drivers/glide/fxddtex.c */
   if (pname == GL_TEXTURE_LOD_BIAS_EXT) {
      const GLuint u = ctx->Texture.CurrentUnit;
      /* [0.1.106] the next setup of every TMU runs the bias rule again
       * (fxsetup.c fxSetupLodBias's exit) */
      fxSetupLodBiasChanged();
      if (u < 2 && !fxMesa->lodBiasSet[u]) {
         fxMesa->lodBiasSet[u] = GL_TRUE;
         /* once per unit and context: a frame that differs from 0.1.105's in
          * a title that sets a bias is expected, and this line says so */
         rgl_log_x("lodbias: the application set GL_TEXTURE_LOD_BIAS_EXT %g on unit %u - "
                   "that unit's texture gets it from now on (0.1.106 I4)",
                   (double) *param, (unsigned) u);
      }
   }
#else
#error "FXLBX_PART must be 1-4"
#endif
