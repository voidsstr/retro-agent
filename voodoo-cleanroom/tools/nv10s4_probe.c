/* nv10s4_probe.c - drive our OpenGL ICD (LoadLibrary'd by path) over a
 * RECORDING fake glide3x (tools/glide3rec_gen.py, patched by
 * tools/nv10s4_wine.sh: S3's patches - palette downloads by content, the
 * colour of every vertex, which combine call came last - and S4's: the
 * position, 1/w and texture coordinates of every vertex, and the texels of
 * every 8-bit level downloaded) for ICD 0.1.107-nv10's stage S4 (fork
 * retro3dfx-gl, branch retro3dfx-0107-nv10): P4, DOOM 3's specular pass, drawn
 * in the flat mode with the true lobe (fxnvspec.h; design
 * voodoo-cleanroom/docs/research/doom3-v5/impl-nv10-design.md, sections 3.3 to
 * 3.5 and the S4 row of section 7).
 *
 *   nv10s4_probe.exe <icd.dll> [--nv]
 *
 * It is tools/nv10s3_probe.c - every S3 case, in S3's order - with S4's cases
 * added at that file's two hooks (defined here): NV10S3_ARB right after S3's
 * ARB cases, before any combiner call, and NV10S3_THEN at its end. S4's
 * lines, besides S3's:
 *
 *   HV <name> <n> <x,y,z,w> ...      a unit-1 array of half-angle vectors H
 *                                    (4 floats per grid vertex, %.9g)
 *   CASE <name> ...                  as S3's
 *
 * Every arm: S3's ARB cases, then S4's - P4's GL state drawn as ARB draws
 * (no combiner call): unit 1 the normalisation cube over a 4-component array,
 * with unit 0 a 2D texture and without, and a projective 2D texture on unit 0.
 * Over this build with RETROGL_NV10 unset or flat and over ICD 0.1.105 they
 * must record the same streams. With --nv where the extension is advertised,
 * after S3's cases under combiners: P4 (DOOM 3's program, S1's prog_P4; the
 * game's blend DST_ALPHA, SRC_ALPHA; colour writes off but alpha) over arrays
 * of H that span the lobe, fall below the horizon, cross it inside triangles,
 * and lie far outside the table; with the flat normal map on unit 0 instead of
 * a bump map (P4 flat reads none); over H as 3 and as 2 components, and over a
 * constant cube instead of the normalisation cube (the zero corner); after a
 * draw that leaves TMU0's scale at a non-square texture's, and after one that
 * leaves it at 0 (S1's rule over a texture never validated); the record of the
 * texture palette's sequences with P4 drawn by its own program (the S3
 * review's F3: O1 = P2 flat key, P4, P2 flat key; O3 = P2 K1, P4, P2 with no
 * light); and P4 under a moved modelview (a new key for RETROGL_TNL_REUSE).
 * The S4 review's (2026-12-23), after those: P4 again straight after the P4
 * that found TMU0's scale at 0 (p4noscale2: no state of a P4 draw outlives
 * it, so it finds 0 again - R1), P4 after a draw the ICD sent to software
 * (p4sw: GL_FEEDBACK, which takes fxCheckTexSizes back from P4's render
 * start - R4), a P4 that writes R, G and B (p4rgb: dropped by S1's rule in
 * every mode - R6), and P4 after 136 two-texture draws, each with a texture
 * of its own on unit 1 (TMU0's), have evicted the lobe from TMU0's 128 slots
 * of the recorder's 8 MB (p4evict: the lobe downloaded again - R6); last, P4
 * straight after a P2 over an unpaletted normal map (p2flat_v, p4afterv):
 * DOOM 3's own way to a P4 with TMU0's scale 0 (R2).
 * Our own code (MIT, as the ICD). */
static void s4_arb(void);
static void s4_nv(int nv);
#define NV10S3_ARB s4_arb
#define NV10S3_THEN s4_nv
#include "nv10s3_probe.c"

/* ---- the arrays of H (unit 1, 4 floats per grid vertex) ---------------------------- */

static float hspan[NV][4], hneg[NV][4], hcross[NV][4], hfar[NV][4], tq4[NV][4];
static unsigned tx_fresh;        /* p4noscale's: uploaded, never drawn with */
#define NEV 136                  /* p4evict's fill: TMU0 holds 128 textures in the recorder */
static unsigned tx_ev[NEV];
static unsigned char t_ev[4 * 4 * 4];
static float s4fb[8192];         /* p4sw's feedback buffer */
static unsigned tx_flatv;        /* p2flat_v's: DOOM 3's flat normal map, never drawn with */

static void build4(void)
{
   int k;
   for (k = 0; k < NV; k++) {
      const int i = k % NX, j = k / NX;
      /* 0 to 40 degrees from +Z along a row, every azimuth down the columns, lengths
       * 0.5 to 2.1: the lobe's centre, its 20-degree ring, its cut-off and past it */
      const double th = 40.0 * 3.14159265358979 / 180.0 * (double) i / (double) (NX - 1);
      const double ph = 6.28318530717959 * (double) j / (double) NY + 0.3;
      const double l = 0.5 + 0.4 * (double) (k % 5);
      hspan[k][0] = (float) (l * sin(th) * cos(ph));
      hspan[k][1] = (float) (l * sin(th) * sin(ph));
      hspan[k][2] = (float) (l * cos(th));
      hspan[k][3] = 1.0f;
      /* below the horizon everywhere: q < 0 (the TMU's W clamp reads the corner) */
      hneg[k][0] = 0.2f * (float) sin(k * 0.37);
      hneg[k][1] = 0.15f * (float) cos(k * 0.53);
      hneg[k][2] = -0.4f - 0.01f * (float) (k % 17);
      hneg[k][3] = 1.0f;
      /* crossing it inside triangles: Hz changes sign every few vertices */
      hcross[k][0] = 0.3f * (float) sin(k * 0.21);
      hcross[k][1] = 0.2f * (float) cos(k * 0.33);
      hcross[k][2] = 0.5f * (float) sin(i * 0.9 + j * 0.4) + 0.05f;
      hcross[k][3] = 1.0f;
      /* far outside the table (about 80 degrees off +Z): the clamp reads its zero ring */
      hfar[k][0] = 1.2f + 0.1f * (float) sin((double) k);
      hfar[k][1] = -0.9f + 0.1f * (float) cos((double) k);
      hfar[k][2] = 0.25f + 0.05f * (float) sin(k * 0.7);
      hfar[k][3] = 1.0f;
      /* a projective 2D coordinate for unit 0 (the ARB case): (s q, t q, 0, q) */
      {
         const float q = 0.5f + 0.25f * (float) (k % 7);
         tq4[k][0] = grid[k].st[0] * q;
         tq4[k][1] = grid[k].st[1] * q;
         tq4[k][2] = 0.0f;
         tq4[k][3] = q;
      }
   }
}

static void out_hv(const char *name, float (*h)[4])
{
   int k;
   printf("HV %s %d", name, NV);
   for (k = 0; k < NV; k++)
      printf(" %.9g,%.9g,%.9g,%.9g", h[k][0], h[k][1], h[k][2], h[k][3]);
   putchar('\n');
}

/* unit 1: a cube over a client array of H (size, stride), MODULATE */
static void u1h(unsigned cube, const void *h, int size, int stride)
{
   unit(1);
   p_glBindTexture(P_GL_TEXTURE_CUBE_MAP, cube);
   p_glEnable(P_GL_TEXTURE_CUBE_MAP);
   p_glTexEnvi(P_GL_TEXTURE_ENV, P_GL_TEXTURE_ENV_MODE, P_GL_MODULATE);
   p_glEnableClientState(P_GL_TEXTURE_COORD_ARRAY);
   client_tc(size, stride, h);
   unit(0);
}

/* P4: unit 0 u0 (P4 flat reads none), unit 1 the cube over H; DOOM 3's blend and
 * colour mask (section 2.5); under combiners (prog_P4) when nv, else an ARB draw */
static void p4_draw(const char *name, int nv, unsigned u0, unsigned cube, const void *h,
                    int size, int stride)
{
   reset_units();
   state(1, P_GL_DST_ALPHA, P_GL_SRC_ALPHA, 0, 1);
   if (u0)
      u2d(0, u0);
   u1h(cube, h, size, stride);
   p_glColor4f(PRI[0], PRI[1], PRI[2], PRI[3]);
   if (nv) {
      prog_P4();
      p_glEnable(NV_REGISTER_COMBINERS);
   }
   case_begin();
   DRAWS();
   case_end(name, nv);
   if (nv)
      p_glDisable(NV_REGISTER_COMBINERS);
}

/* one texture over its st (P2's ARB twins' shape: no combiners) */
static void one_draw(const char *name, unsigned t)
{
   reset_units();
   state(0, P_GL_ONE, P_GL_ZERO, 1, 1);
   u2d(0, t);
   p_glColor4f(1.0f, 1.0f, 1.0f, 1.0f);
   case_begin();
   DRAWS();
   case_end(name, 0);
}

/* ---- S4's ARB cases (every arm; never a combiner call) -------------------------------- */

static void s4_arb_cases(void)
{
   /* P4's GL state as an ARB draw: the bump map, the normalisation cube over H */
   p4_draw("s4a_p4shape", 0, tx_bump_s, tx_ncube, hvec, 4, 0);
   /* unit 1 alone over a 4-component array (the vertex format carries one unit) */
   p4_draw("s4a_u1proj", 0, 0, tx_ncube, hspan, 4, 0);
   /* a projective 2D texture on unit 0 */
   reset_units();
   state(0, P_GL_ONE, P_GL_ZERO, 1, 1);
   unit(0);
   p_glBindTexture(P_GL_TEXTURE_2D, tx_diff);
   p_glEnable(P_GL_TEXTURE_2D);
   p_glTexEnvi(P_GL_TEXTURE_ENV, P_GL_TEXTURE_ENV_MODE, P_GL_MODULATE);
   p_glEnableClientState(P_GL_TEXTURE_COORD_ARRAY);
   client_tc(4, 0, tq4);
   p_glColor4f(1.0f, 1.0f, 1.0f, 1.0f);
   case_begin();
   DRAWS();
   case_end("s4a_2dq", 0);
   reset_units();
}

/* ---- P4 under combiners ---------------------------------------------------------------- */

static void s4_review_cases(void);

static void s4_nv_cases(void)
{
   p4_draw("p4n", 1, tx_bump_s, tx_ncube, hvec, 4, 0);         /* S1's H (0.3 L + Z) */
   p4_draw("p4span", 1, tx_bump_s, tx_ncube, hspan, 4, 0);     /* the lobe, 0-40 degrees */
   p4_draw("p4flat", 1, tx_flat, tx_ncube, hspan, 4, 0);       /* unit 0 the flat map */
   p4_draw("p4h3", 1, tx_bump_s, tx_ncube, hspan, 3, 16);      /* H as 3 components */
   p4_draw("p4h2", 1, tx_bump_s, tx_ncube, hspan, 2, 16);      /* 2: the zero corner */
   p4_draw("p4cc", 1, tx_bump_s, tx_ccube[CK_P], hspan, 4, 0); /* not the normalisation cube */
   p4_draw("p4neg", 1, tx_bump_s, tx_ncube, hneg, 4, 0);       /* below the horizon */
   p4_draw("p4cross", 1, tx_bump_s, tx_ncube, hcross, 4, 0);   /* crossing it */
   p4_draw("p4far", 1, tx_bump_s, tx_ncube, hfar, 4, 0);       /* far outside the table */
   /* TMU0's scale left at a non-square texture's (8 x 4) by the draw before */
   one_draw("s4_pre_nmap", tx_nmap);
   p4_draw("p4stale", 1, tx_bump_s, tx_ncube, hspan, 4, 0);
   /* TMU0's scale left at 0 by the draw before (fxnvSpecRenderStart's no-scale
    * branch; 1% of DOOM 3's render starts reached it): unit 0 of a draw S1's rule
    * draws untextured (A under a two-sided stencil, as S3's O7) holds a texture
    * uploaded and never drawn with - its driver data made by the upload, its scale
    * 0 until a setup validates it, which S1's rule does not - so fxtris.c reads
    * TMU0's scale 0 from it; the P4 after it keeps that 0 (TMU0 then reads unit
    * 1, whose cube has no driver data) */
   tex_rgba(&tx_fresh, 8, 8, t_flat);
   reset_units();
   state(0, P_GL_ONE, P_GL_ZERO, 0, 1);
   u2d(0, tx_fresh);
   u2d(1, tx_fall);
   p_glColor4f(PRI[0], PRI[1], PRI[2], PRI[3]);
   prog_A();
   nv_CPfv(NV_CONSTANT_COLOR0, C0_D3);
   p_glEnable(NV_REGISTER_COMBINERS);
   p_glEnable(P_GL_STENCIL_TEST);
   p_glEnable(P_GL_STENCIL_TWO_SIDE);
   p_glActiveStencilFaceEXT(P_GL_BACK);
   p_glStencilFunc(P_GL_ALWAYS, 0, 0xff);
   p_glStencilOp(P_GL_KEEP, P_GL_INCR_WRAP, P_GL_KEEP);
   p_glStencilMask(0xff);
   p_glActiveStencilFaceEXT(P_GL_FRONT);
   p_glStencilFunc(P_GL_ALWAYS, 0, 0xff);
   p_glStencilOp(P_GL_KEEP, P_GL_DECR_WRAP, P_GL_KEEP);
   p_glStencilMask(0xff);
   case_begin();
   DRAWS();
   case_end("s4_pre_zero", 1);
   p_glDisable(P_GL_STENCIL_TWO_SIDE);
   p_glDisable(P_GL_STENCIL_TEST);
   p_glDisable(NV_REGISTER_COMBINERS);
   p4_draw("p4noscale", 1, tx_bump_s, tx_ncube, hspan, 4, 0);
   /* [S4 review] R1: the same P4 straight after it. A P4 draw sets TMU0's
    * scale to the lobe's for its own vertices and puts the old one back once
    * it is drawn, so this one finds 0 again and is counted too (S4 left the
    * lobe's scale there for good: it found one, and was not counted) */
   p4_draw("p4noscale2", 1, tx_bump_s, tx_ncube, hspan, 4, 0);
   /* the record of the texture palette with P4 drawn by its own program (the S3
    * review's F3; S3's probe let A stand in for P4): O1 from an empty record -
    * P2 flat key, P4, P2 flat key; O3 - P2 K1, P4, P2 with no light */
   shared_palette();
   case_begin();
   case_end("o1p4_reset", 0);
   p2_draw("o1p4_p2a", 1, tx_bump_s, tx_ccube[CK_F], lv_const);
   p4_draw("o1p4_p4", 1, tx_bump_s, tx_ncube, hspan, 4, 0);
   p2_draw("o1p4_p2b", 1, tx_bump_s, tx_ccube[CK_F], lv_const);
   p2_draw("o3p4_p2", 1, tx_bump_s, tx_ccube[CK_1], lv_const);
   p4_draw("o3p4_p4", 1, tx_bump_s, tx_ncube, hspan, 4, 0);
   p2_draw("o3p4_p2nol", 1, tx_bump_s, tx_ccube[CK_1], lv_zero);
   /* P4 under a modelview moved by 0.25 in x, then main's again */
   p_glMatrixMode(P_GL_MODELVIEW);
   p_glTranslatef(0.25f, 0.0f, 0.0f);
   p4_draw("p4m", 1, tx_bump_s, tx_ncube, hspan, 4, 0);
   p_glLoadIdentity();
   p_glTranslatef(0.0f, 0.0f, -2.0f);   /* main's modelview, bit for bit */
   s4_review_cases();
}

/* ---- the S4 review's cases (2026-12-23), after S4's ---------------------------------------- */

static void s4_review_cases(void)
{
   int i, k;
   /* R4: P4 right after a draw the ICD draws in software. GL_FEEDBACK is S1's
    * render-mode fallback (fxdd.c, before any combiner test): fxtris.c's
    * software path takes the render start over, and its leave-software block
    * puts fxCheckTexSizes back before P4's texture setup puts P4's render
    * start in front of it again - a P4 that found fxCheckTexSizes there would
    * be drawn over H itself. The feedback draw records nothing. */
   /* S3's main loads neither (nv10s3_probe.c's LOAD list is its own); a
    * missing one is a RESULT error line - every checker fails on it */
   LOAD(glFeedbackBuffer);
   LOAD(glRenderMode);
   reset_units();
   state(0, P_GL_ONE, P_GL_ZERO, 1, 1);
   u2d(0, tx_diff);
   p_glColor4f(1.0f, 1.0f, 1.0f, 1.0f);
   case_begin();
   k = -1;
   if (p_glFeedbackBuffer && p_glRenderMode) {
      p_glFeedbackBuffer(8192, P_GL_3D, s4fb);
      p_glRenderMode(P_GL_FEEDBACK);
      DRAWS();
      k = p_glRenderMode(P_GL_RENDER);
   }
   case_end("s4_pre_sw", 0);
   printf("FEEDBACK s4_pre_sw %d\n", k);
   p4_draw("p4sw", 1, tx_bump_s, tx_ncube, hspan, 4, 0);
   /* R6: P4's program with the colour mask on R, G, B and alpha. No form
    * writes alpha and R, G or B (fxnvmatch.h fxnvm_match), so the matcher
    * calls it unknown ("form") before fxnvspec.h fxnvs_state - whose !rgb
    * would keep a P4-kind draw that writes R, G or B off the lobe - is
    * reached, and S1's rule drops it (it writes R, G or B) in every mode */
   reset_units();
   state(1, P_GL_DST_ALPHA, P_GL_SRC_ALPHA, 1, 1);
   u2d(0, tx_bump_s);
   u1h(tx_ncube, hspan, 4, 0);
   p_glColor4f(PRI[0], PRI[1], PRI[2], PRI[3]);
   prog_P4();
   p_glEnable(NV_REGISTER_COMBINERS);
   case_begin();
   DRAWS();
   case_end("p4rgb", 1);
   p_glDisable(NV_REGISTER_COMBINERS);
   /* R6: the lobe evicted from TMU0. A two-texture draw puts unit 1's
    * texture on TMU0 and unit 0's on TMU1 (fxsetup.c
    * fxSetupTextureDoubleTMU_NoLock: tObj0 = Unit[1]; fxSetupDoubleTMU_NoLock
    * moves a texture not in memory into TMU0, evicting the least recently
    * used there once it is full); a single-texture draw never evicts from
    * TMU0 (it goes to TMU1 when TMU0 has no room). NEV new textures on unit
    * 1, each used after the lobe, leave none of TMU0's 128 slots to anything
    * older; P4 then downloads the lobe again. One triangle each. */
   for (i = 0; i < 4 * 4; i++) {
      t_ev[4 * i + 0] = (unsigned char) (16 * i);
      t_ev[4 * i + 1] = (unsigned char) (255 - 16 * i);
      t_ev[4 * i + 2] = 128;
      t_ev[4 * i + 3] = 255;
   }
   reset_units();
   state(0, P_GL_ONE, P_GL_ZERO, 1, 1);
   p_glColor4f(1.0f, 1.0f, 1.0f, 1.0f);
   case_begin();
   for (i = 0; i < NEV; i++) {
      tex_rgba(&tx_ev[i], 4, 4, t_ev);
      u2d(0, tx_light);
      u2d(1, tx_ev[i]);
      p_glDrawElements(P_GL_TRIANGLES, 3, P_GL_UNSIGNED_INT, sparse);
   }
   case_end("p4ev_fill", 0);
   p4_draw("p4evict", 1, tx_bump_s, tx_ncube, hspan, 4, 0);
   /* R2: DOOM 3's own way to TMU0's scale 0 (measured: every one of demo1's
    * 7,864 P4 render starts with no TMU0 scale followed a P2 drawn per vertex
    * - FXD3S_DOT3V - with no valid scale written since). A P2 over an
    * UNPALETTED normal map (DOOM 3's generated flat one) is drawn untextured in
    * RETROGL_DOT3's vertex mode, so its map is never validated and fxtris.c
    * reads TMU0's scale 0 from it; the P4 straight after keeps that 0. In the
    * draw mode the same P2 is dropped before any of that (no palette:
    * fxdd.c, why 2), and the P4 keeps the scale p4ev_fill left. */
   tex_rgba(&tx_flatv, 8, 8, t_flat);
   p2_draw("p2flat_v", 1, tx_flatv, tx_ncube, lv_var);
   p4_draw("p4afterv", 1, tx_bump_s, tx_ncube, hspan, 4, 0);
   reset_units();
}

/* NV10S3_ARB: the arrays, then the ARB cases (every arm) */
static void s4_arb(void)
{
   build4();
   out_hv("hvec", hvec);
   out_hv("hspan", hspan);
   out_hv("hneg", hneg);
   out_hv("hcross", hcross);
   out_hv("hfar", hfar);
   s4_arb_cases();
   fflush(stdout);
}

/* NV10S3_THEN: P4 under combiners (--nv, the extension advertised) */
static void s4_nv(int nv)
{
   if (nv)
      s4_nv_cases();
   fflush(stdout);
}
