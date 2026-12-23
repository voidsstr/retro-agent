/* nv10s2_probe.c - drive our OpenGL ICD (LoadLibrary'd by path) over a
 * RECORDING fake glide3x (tools/glide3rec_gen.py, with the LFB counters and
 * the GR_VIEWPORT answer tools/nv10s2_wine.sh adds) for ICD 0.1.107-nv10's
 * stage S2 (fork
 * retro3dfx-gl, branch retro3dfx-0107-nv10): every draw under
 * GL_NV_register_combiners is classified by the matcher (fxnvmatch.h) and
 * counted; RETROGL_NV10_TRACE=<file> records every combiner call and every
 * draw (voodoo-cleanroom/docs/research/doom3-v5/impl-nv10-design.md, 5.1,
 * 5.4, 5.5 and 7; the trace format: vcr-kmd/evidence/perf_1222/icdnv10s2/
 * README.md).
 *
 *   nv10s2_probe.exe <icd.dll> [--nv] [--frames N]
 *
 * It is tools/nv10_probe.c (S1's probe, included below with its main renamed)
 * plus a log of every call the ICD's trace records, so a run's trace can be
 * checked against the calls the probe really made (tools/nv10s2_check.py):
 *
 *   CALL <call as the trace writes it> err=<GL error after it>
 *   LIST <id> n=<calls> err=<the error after the whole glCallList>
 *   CALLL <call> err=<the same>   each call of that list, as Mesa replays it
 *   CALLP PopAttrib err=<..>    written to the trace only when the pop changed
 *                               the combiner state (the checker's model says)
 *   PUSH 0x<mask>               glPushAttrib (not traced; the model needs it)
 *   CLEAR 0x<mask>              glClear (the trace's K line, whatever the mask: each
 *                               frame clears 0x4500 first and 0x400 - the stencil
 *                               alone, as before a shadowed light - halfway)
 *   DRAW nv=<0|1> act= kind= var= why= raw= soft= mask= u0= u1= nd0= gd= gv= lk= lr= | <label>
 *                               one glDrawElements: what the trace's D line(s)
 *                               must say, and what the recorder saw (its draw
 *                               count before, Glide draws and vertices, LFB locks
 *                               and reads: a software span locks the LFB, a drawn
 *                               triangle does not)
 *
 * The probe drains the GL error before each traced call (so the trace never
 * writes "err=?" for its own calls) and keeps the error for the program's
 * glGetError exactly as GL would (the first one sticks). Each draw is followed
 * by glFinish (its D lines are written before anything else happens) and,
 * with --nv, by glIsEnabled(GL_REGISTER_COMBINERS_NV) - a traced call that
 * marks where one draw's D lines end (its own error, INVALID_ENUM where the
 * extension is not advertised, is printed and dropped).
 *
 * Without --nv: phase A (S1's ARB-path draws) and the LFB control only, no
 * combiner entry point called. With --nv where the extension is advertised:
 * N frames (default 2) of DOOM 3's NV10 interaction list (A, P1-P5, the three
 * P3 variants, the translucent list), the cases the design's S2 row names
 * (an unknown program with a cube on unit 1 under leftover MODULATE, REPLACE
 * and ADD environments; falloff with a cube on unit 0; a leftover COMBINE
 * environment the Napalm combiner has no setting for; a bordered texture; a
 * two-buffer draw; feedback; a changed colour mask; since the S2 review of
 * 2026-12-22, a colour program under a two-sided stencil - STENCIL raised
 * before the combiners are looked at, converted, the draw dropped: a soft
 * drop), then S1's setter, getter, error, attribute and display-list checks. With --nv where it is not
 * advertised: S1's NVOFF calls. Our own code (MIT, as the ICD). */
#define main nv10_probe_s1_main
#include "nv10_probe.c"
#undef main

#define P_GL_COLOR_LOGIC_OP     0x0BF2
#define P_GL_XOR                0x1506
#define P_GL_REPLACE            0x1E01
#define P_GL_ADD                0x0104
#define P_GL_ADD_SIGNED         0x8574
#define P_GL_ONE_MINUS_SRC_COLOR 0x0301

GLF(void, glLogicOp, (GLenum_))

typedef void (__cdecl *PFN_LFB)(unsigned long *, unsigned long *, unsigned long *);
static PFN_LFB report_lfb;

/* ---- the GL error, as the program sees it ------------------------------------ */

static PFN_glGetError r_glGetError;
static unsigned pend;        /* the error the program has not read yet (the first sticks) */
static int inbe;             /* between glBegin and glEnd: glGetError is not allowed */

static void drain(void)
{
   unsigned e;
   if (inbe)
      return;
   e = r_glGetError();
   if (!pend)
      pend = e;
}

static unsigned after(void)
{
   unsigned e = r_glGetError();
   if (!pend)
      pend = e;
   return e;
}

static unsigned WINAPI w_glGetError(void)
{
   unsigned e = r_glGetError();
   if (pend) {
      e = pend;
      pend = 0;
   }
   return e;
}

/* ---- a call as the trace writes it (fxnvdraw.c nvt_arg, nvt_err) -------------- */

struct sb { char b[512]; int n; };

static void sb_add(struct sb *s, const char *fmt, ...)
{
   va_list ap;
   int k;
   va_start(ap, fmt);
   k = vsnprintf(s->b + s->n, sizeof(s->b) - (size_t) s->n, fmt, ap);
   va_end(ap);
   if (k > 0)
      s->n += k;
   if (s->n >= (int) sizeof(s->b))
      s->n = (int) sizeof(s->b) - 1;
}

static const struct { unsigned e; const char *n; } names[] = {
   { 0x8522, "GL_REGISTER_COMBINERS_NV" },
   { 0x8523, "GL_VARIABLE_A_NV" }, { 0x8524, "GL_VARIABLE_B_NV" },
   { 0x8525, "GL_VARIABLE_C_NV" }, { 0x8526, "GL_VARIABLE_D_NV" },
   { 0x8527, "GL_VARIABLE_E_NV" }, { 0x8528, "GL_VARIABLE_F_NV" },
   { 0x8529, "GL_VARIABLE_G_NV" },
   { 0x852A, "GL_CONSTANT_COLOR0_NV" }, { 0x852B, "GL_CONSTANT_COLOR1_NV" },
   { 0x852C, "GL_PRIMARY_COLOR_NV" }, { 0x852D, "GL_SECONDARY_COLOR_NV" },
   { 0x852E, "GL_SPARE0_NV" }, { 0x852F, "GL_SPARE1_NV" },
   { 0x8530, "GL_DISCARD_NV" }, { 0x8531, "GL_E_TIMES_F_NV" },
   { 0x8532, "GL_SPARE0_PLUS_SECONDARY_COLOR_NV" },
   { 0x8536, "GL_UNSIGNED_IDENTITY_NV" }, { 0x8537, "GL_UNSIGNED_INVERT_NV" },
   { 0x8538, "GL_EXPAND_NORMAL_NV" }, { 0x8539, "GL_EXPAND_NEGATE_NV" },
   { 0x853A, "GL_HALF_BIAS_NORMAL_NV" }, { 0x853B, "GL_HALF_BIAS_NEGATE_NV" },
   { 0x853C, "GL_SIGNED_IDENTITY_NV" }, { 0x853D, "GL_SIGNED_NEGATE_NV" },
   { 0x853E, "GL_SCALE_BY_TWO_NV" }, { 0x853F, "GL_SCALE_BY_FOUR_NV" },
   { 0x8540, "GL_SCALE_BY_ONE_HALF_NV" }, { 0x8541, "GL_BIAS_BY_NEGATIVE_ONE_HALF_NV" },
   { 0x8542, "GL_COMBINER_INPUT_NV" }, { 0x8543, "GL_COMBINER_MAPPING_NV" },
   { 0x8544, "GL_COMBINER_COMPONENT_USAGE_NV" }, { 0x8545, "GL_COMBINER_AB_DOT_PRODUCT_NV" },
   { 0x8546, "GL_COMBINER_CD_DOT_PRODUCT_NV" }, { 0x8547, "GL_COMBINER_MUX_SUM_NV" },
   { 0x8548, "GL_COMBINER_SCALE_NV" }, { 0x8549, "GL_COMBINER_BIAS_NV" },
   { 0x854A, "GL_COMBINER_AB_OUTPUT_NV" }, { 0x854B, "GL_COMBINER_CD_OUTPUT_NV" },
   { 0x854C, "GL_COMBINER_SUM_OUTPUT_NV" },
   { 0x854D, "GL_MAX_GENERAL_COMBINERS_NV" }, { 0x854E, "GL_NUM_GENERAL_COMBINERS_NV" },
   { 0x854F, "GL_COLOR_SUM_CLAMP_NV" },
   { 0x8550, "GL_COMBINER0_NV" }, { 0x8551, "GL_COMBINER1_NV" },
   { 0x8552, "GL_COMBINER2_NV" }, { 0x8553, "GL_COMBINER3_NV" },
   { 0x8554, "GL_COMBINER4_NV" }, { 0x8555, "GL_COMBINER5_NV" },
   { 0x8556, "GL_COMBINER6_NV" }, { 0x8557, "GL_COMBINER7_NV" },
   { 0x0B60, "GL_FOG" }, { 0x1905, "GL_BLUE" }, { 0x1906, "GL_ALPHA" }, { 0x1907, "GL_RGB" },
   { 0x84C0, "GL_TEXTURE0_ARB" }, { 0x84C1, "GL_TEXTURE1_ARB" },
   { 0x84C2, "GL_TEXTURE2_ARB" }, { 0x84C3, "GL_TEXTURE3_ARB" }
};

#define K_E 0
#define K_R 1
#define K_SB 2
#define K_B 3

static void arg(struct sb *s, int kind, unsigned e)
{
   unsigned i;
   if (kind == K_B) {
      if (e == 0 || e == 1)
         sb_add(s, " %s", e ? "GL_TRUE" : "GL_FALSE");
      else
         sb_add(s, " %u", e);
      return;
   }
   if (e == 0 && kind == K_R) {
      sb_add(s, " GL_ZERO");
      return;
   }
   if (e == 0 && kind == K_SB) {
      sb_add(s, " GL_NONE");
      return;
   }
   for (i = 0; i < sizeof(names) / sizeof(names[0]); i++)
      if (names[i].e == e) {
         sb_add(s, " %s", names[i].n);
         return;
      }
   sb_add(s, " 0x%04X", e);
}

static int getkind(unsigned pname)
{
   switch (pname) {
   case 0x8542: case 0x854A: case 0x854B: case 0x854C: return K_R;
   case 0x8545: case 0x8546: case 0x8547: return K_B;
   case 0x8548: case 0x8549: return K_SB;
   default: return K_E;
   }
}

static int nvals(unsigned pname)
{
   return (pname == NV_CONSTANT_COLOR0 || pname == NV_CONSTANT_COLOR1) ? 4 : 1;
}

static int nvpname(unsigned p)
{
   return p == 0x8522 || p == 0x852A || p == 0x852B || p == 0x854D || p == 0x854E
       || p == 0x854F;
}

static const char *errname(unsigned e)
{
   static char b[16];
   switch (e) {
   case P_GL_NO_ERROR: return "GL_NO_ERROR";
   case P_GL_INVALID_ENUM: return "GL_INVALID_ENUM";
   case P_GL_INVALID_VALUE: return "GL_INVALID_VALUE";
   case P_GL_INVALID_OPERATION: return "GL_INVALID_OPERATION";
   default:
      snprintf(b, sizeof(b), "0x%04X", e);
      return b;
   }
}

/* the calls made between glBegin and glEnd: written at glEnd, with the error
 * read then (the first such call raised it; any later one saw it pending) */
#define NBE 8
static char bebuf[NBE][512];
static int nbe;

static void logcall(const struct sb *s, unsigned e)
{
   if (inbe) {
      if (nbe < NBE)
         snprintf(bebuf[nbe++], sizeof(bebuf[0]), "%s", s->b);
      return;
   }
   printf("CALL %s err=%s\n", s->b, errname(e));
}

/* ---- display lists: a COMPILE stores the call (no trace line); glCallList
 * replays it through the Exec table, where the trace records it as Mesa
 * replays it (dlist.c: a combiner parameter as the f or fv form) ---------------- */

#define NLIST 8
#define NLCALL 16
static struct { unsigned id; int n; char body[NLCALL][512]; } lists[NLIST];
static int nlists, cur = -1;
static GLenum_ listmode;     /* 0, GL_COMPILE or GL_COMPILE_AND_EXECUTE */

static void list_store(const struct sb *s)
{
   if (cur >= 0 && lists[cur].n < NLCALL)
      snprintf(lists[cur].body[lists[cur].n++], sizeof(lists[0].body[0]), "%s", s->b);
}

static PFN_glNewList r_glNewList;
static PFN_glEndList r_glEndList;
static PFN_glCallList r_glCallList;

static void WINAPI w_glNewList(unsigned id, GLenum_ mode)
{
   int i;
   r_glNewList(id, mode);
   listmode = mode;
   for (i = 0; i < nlists && lists[i].id != id; i++)
      ;
   if (i == nlists && nlists < NLIST)
      nlists++;
   cur = i < NLIST ? i : -1;
   if (cur >= 0) {
      lists[cur].id = id;
      lists[cur].n = 0;
   }
}

static void WINAPI w_glEndList(void)
{
   r_glEndList();
   listmode = 0;
   cur = -1;
}

static void WINAPI w_glCallList(unsigned id)
{
   unsigned e;
   int i, k;
   drain();
   r_glCallList(id);
   e = after();
   for (i = 0; i < nlists && lists[i].id != id; i++)
      ;
   printf("LIST %u n=%d err=%s\n", id, i < nlists ? lists[i].n : 0, errname(e));
   if (i < nlists)
      for (k = 0; k < lists[i].n; k++)
         printf("CALLL %s err=%s\n", lists[i].body[k], errname(e));
}

/* ---- the 13 entry points --------------------------------------------------------- */

static PFN_CPfv r_CPfv;
static PFN_CPiv r_CPiv;
static PFN_CPf r_CPf;
static PFN_CPi r_CPi;
static PFN_CIn r_CIn;
static PFN_COut r_COut;
static PFN_FIn r_FIn;
static PFN_GInfv r_GInfv;
static PFN_GIniv r_GIniv;
static PFN_GOutfv r_GOutfv;
static PFN_GOutiv r_GOutiv;
static PFN_GFinfv r_GFinfv;
static PFN_GFiniv r_GFiniv;

/* a setter: executed and traced now unless a list is being compiled; stored
 * (in its replay form) when a list is being compiled */
#define SETTER_PRE() int ex = listmode != P_GL_COMPILE; unsigned e = 0; if (ex) drain()
#define SETTER_POST(s, replay) \
   do { \
      if (ex) { \
         e = inbe ? 0 : after(); \
         logcall(&(s), e); \
      } \
      if (listmode) \
         list_store(&(replay)); \
   } while (0)

static void WINAPI w_CPfv(GLenum_ pname, const float *v)
{
   struct sb s = { "", 0 };
   int i;
   SETTER_PRE();
   r_CPfv(pname, v);
   sb_add(&s, "CombinerParameterfvNV");
   arg(&s, K_E, pname);
   if (!v)
      sb_add(&s, " NULL");
   else
      for (i = 0; i < nvals(pname); i++)
         sb_add(&s, "%c%.9g", i ? ',' : ' ', (double) v[i]);
   SETTER_POST(s, s);
}

static void WINAPI w_CPf(GLenum_ pname, float v)
{
   struct sb s = { "", 0 };
   SETTER_PRE();
   r_CPf(pname, v);
   sb_add(&s, "CombinerParameterfNV");
   arg(&s, K_E, pname);
   sb_add(&s, " %.9g", (double) v);
   SETTER_POST(s, s);
}

/* the integer forms replay as fv / f with the integer's float value (a colour
 * would replay as GL's INT_TO_FLOAT - the probe compiles no integer colour) */
static void WINAPI w_CPiv(GLenum_ pname, const int *v)
{
   struct sb s = { "", 0 }, r = { "", 0 };
   int i;
   SETTER_PRE();
   r_CPiv(pname, v);
   sb_add(&s, "CombinerParameterivNV");
   arg(&s, K_E, pname);
   if (!v)
      sb_add(&s, " NULL");
   else
      for (i = 0; i < nvals(pname); i++)
         sb_add(&s, "%c%d", i ? ',' : ' ', v[i]);
   sb_add(&r, "CombinerParameterfvNV");
   arg(&r, K_E, pname);
   if (v)
      sb_add(&r, " %.9g", (double) (float) v[0]);
   SETTER_POST(s, r);
}

static void WINAPI w_CPi(GLenum_ pname, int v)
{
   struct sb s = { "", 0 }, r = { "", 0 };
   SETTER_PRE();
   r_CPi(pname, v);
   sb_add(&s, "CombinerParameteriNV");
   arg(&s, K_E, pname);
   sb_add(&s, " %d", v);
   sb_add(&r, "CombinerParameterfNV");
   arg(&r, K_E, pname);
   sb_add(&r, " %.9g", (double) (float) v);
   SETTER_POST(s, r);
}

static void WINAPI w_CIn(GLenum_ st, GLenum_ po, GLenum_ va, GLenum_ in, GLenum_ map, GLenum_ use)
{
   struct sb s = { "", 0 };
   SETTER_PRE();
   r_CIn(st, po, va, in, map, use);
   sb_add(&s, "CombinerInputNV");
   arg(&s, K_E, st);
   arg(&s, K_E, po);
   arg(&s, K_E, va);
   arg(&s, K_R, in);
   arg(&s, K_E, map);
   arg(&s, K_E, use);
   SETTER_POST(s, s);
}

static void WINAPI w_COut(GLenum_ st, GLenum_ po, GLenum_ ab, GLenum_ cd, GLenum_ sum,
                          GLenum_ scale, GLenum_ bias, unsigned char abd, unsigned char cdd,
                          unsigned char mux)
{
   struct sb s = { "", 0 };
   SETTER_PRE();
   r_COut(st, po, ab, cd, sum, scale, bias, abd, cdd, mux);
   sb_add(&s, "CombinerOutputNV");
   arg(&s, K_E, st);
   arg(&s, K_E, po);
   arg(&s, K_R, ab);
   arg(&s, K_R, cd);
   arg(&s, K_R, sum);
   arg(&s, K_SB, scale);
   arg(&s, K_SB, bias);
   arg(&s, K_B, abd);
   arg(&s, K_B, cdd);
   arg(&s, K_B, mux);
   SETTER_POST(s, s);
}

static void WINAPI w_FIn(GLenum_ va, GLenum_ in, GLenum_ map, GLenum_ use)
{
   struct sb s = { "", 0 };
   SETTER_PRE();
   r_FIn(va, in, map, use);
   sb_add(&s, "FinalCombinerInputNV");
   arg(&s, K_E, va);
   arg(&s, K_R, in);
   arg(&s, K_E, map);
   arg(&s, K_E, use);
   SETTER_POST(s, s);
}

/* a getter runs at once, also while a list is compiled */
static void getter_tail(struct sb *s, unsigned e, int isf, const void *p, unsigned pname)
{
   sb_add(s, " ->");
   if (e != P_GL_NO_ERROR)
      sb_add(s, " -");
   else if (isf)
      sb_add(s, " %.9g", (double) *(const float *) p);
   else
      arg(s, getkind(pname), (unsigned) *(const int *) p);
   logcall(s, e);
}

static void WINAPI w_GInfv(GLenum_ st, GLenum_ po, GLenum_ va, GLenum_ pn, float *p)
{
   struct sb s = { "", 0 };
   unsigned e;
   drain();
   r_GInfv(st, po, va, pn, p);
   e = after();
   sb_add(&s, "GetCombinerInputParameterfvNV");
   arg(&s, K_E, st);
   arg(&s, K_E, po);
   arg(&s, K_E, va);
   arg(&s, K_E, pn);
   getter_tail(&s, e, 1, p, pn);
}

static void WINAPI w_GIniv(GLenum_ st, GLenum_ po, GLenum_ va, GLenum_ pn, int *p)
{
   struct sb s = { "", 0 };
   unsigned e;
   drain();
   r_GIniv(st, po, va, pn, p);
   e = after();
   sb_add(&s, "GetCombinerInputParameterivNV");
   arg(&s, K_E, st);
   arg(&s, K_E, po);
   arg(&s, K_E, va);
   arg(&s, K_E, pn);
   getter_tail(&s, e, 0, p, pn);
}

static void WINAPI w_GOutfv(GLenum_ st, GLenum_ po, GLenum_ pn, float *p)
{
   struct sb s = { "", 0 };
   unsigned e;
   drain();
   r_GOutfv(st, po, pn, p);
   e = after();
   sb_add(&s, "GetCombinerOutputParameterfvNV");
   arg(&s, K_E, st);
   arg(&s, K_E, po);
   arg(&s, K_E, pn);
   getter_tail(&s, e, 1, p, pn);
}

static void WINAPI w_GOutiv(GLenum_ st, GLenum_ po, GLenum_ pn, int *p)
{
   struct sb s = { "", 0 };
   unsigned e;
   drain();
   r_GOutiv(st, po, pn, p);
   e = after();
   sb_add(&s, "GetCombinerOutputParameterivNV");
   arg(&s, K_E, st);
   arg(&s, K_E, po);
   arg(&s, K_E, pn);
   getter_tail(&s, e, 0, p, pn);
}

static void WINAPI w_GFinfv(GLenum_ va, GLenum_ pn, float *p)
{
   struct sb s = { "", 0 };
   unsigned e;
   drain();
   r_GFinfv(va, pn, p);
   e = after();
   sb_add(&s, "GetFinalCombinerInputParameterfvNV");
   arg(&s, K_E, va);
   arg(&s, K_E, pn);
   getter_tail(&s, e, 1, p, pn);
}

static void WINAPI w_GFiniv(GLenum_ va, GLenum_ pn, int *p)
{
   struct sb s = { "", 0 };
   unsigned e;
   drain();
   r_GFiniv(va, pn, p);
   e = after();
   sb_add(&s, "GetFinalCombinerInputParameterivNV");
   arg(&s, K_E, va);
   arg(&s, K_E, pn);
   getter_tail(&s, e, 0, p, pn);
}

/* ---- the GL 1.1 calls the trace records -------------------------------------------- */

static PFN_glEnable r_glEnable;
static PFN_glDisable r_glDisable;
static PFN_glIsEnabled r_glIsEnabled;
static PFN_glGetIntegerv r_glGetIntegerv;
static PFN_glGetFloatv r_glGetFloatv;
static PFN_glGetBooleanv r_glGetBooleanv;
static PFN_glGetDoublev r_glGetDoublev;
static PFN_glClear r_glClear;
static PFN_glPushAttrib r_glPushAttrib;
static PFN_glPopAttrib r_glPopAttrib;
static PFN_glBegin r_glBegin;
static PFN_glEnd r_glEnd;
static PFN_glDrawElements r_glDrawElements;

static void WINAPI w_glEnable(GLenum_ cap)
{
   struct sb s = { "", 0 };
   unsigned e;
   if (cap != NV_REGISTER_COMBINERS) {
      r_glEnable(cap);
      return;
   }
   drain();
   r_glEnable(cap);
   e = after();
   sb_add(&s, "Enable GL_REGISTER_COMBINERS_NV");
   logcall(&s, e);
}

static void WINAPI w_glDisable(GLenum_ cap)
{
   struct sb s = { "", 0 };
   unsigned e;
   if (cap != NV_REGISTER_COMBINERS) {
      r_glDisable(cap);
      return;
   }
   drain();
   r_glDisable(cap);
   e = after();
   sb_add(&s, "Disable GL_REGISTER_COMBINERS_NV");
   logcall(&s, e);
}

static unsigned char WINAPI w_glIsEnabled(GLenum_ cap)
{
   struct sb s = { "", 0 };
   unsigned e;
   unsigned char r;
   if (cap != NV_REGISTER_COMBINERS)
      return r_glIsEnabled(cap);
   drain();
   r = r_glIsEnabled(cap);
   e = after();
   sb_add(&s, "IsEnabled GL_REGISTER_COMBINERS_NV ->");
   if (e != P_GL_NO_ERROR)
      sb_add(&s, " -");
   else
      arg(&s, K_B, r);
   logcall(&s, e);
   return r;
}

/* glGet*v: one line per NV parameter (1 value, 4 for a colour) */
#define GET_WRAP(fn, T, head, fmtv) \
static void WINAPI w_##fn(GLenum_ pn, T *p) \
{ \
   struct sb s = { "", 0 }; \
   unsigned e; \
   int i; \
   if (!nvpname(pn)) { \
      r_##fn(pn, p); \
      return; \
   } \
   drain(); \
   r_##fn(pn, p); \
   e = after(); \
   sb_add(&s, head); \
   arg(&s, K_E, pn); \
   sb_add(&s, " ->"); \
   if (e != P_GL_NO_ERROR) \
      sb_add(&s, " -"); \
   else \
      for (i = 0; i < nvals(pn); i++) \
         fmtv; \
   logcall(&s, e); \
}
GET_WRAP(glGetIntegerv, int, "GetIntegerv", sb_add(&s, "%c%d", i ? ',' : ' ', p[i]))
GET_WRAP(glGetFloatv, float, "GetFloatv", sb_add(&s, "%c%.9g", i ? ',' : ' ', (double) p[i]))
GET_WRAP(glGetDoublev, double, "GetDoublev", sb_add(&s, "%c%.17g", i ? ',' : ' ', p[i]))
GET_WRAP(glGetBooleanv, unsigned char, "GetBooleanv",
         sb_add(&s, "%c%s", i ? ',' : ' ', p[i] == 1 ? "GL_TRUE" : p[i] == 0 ? "GL_FALSE" : "?"))

static void WINAPI w_glClear(unsigned mask)
{
   r_glClear(mask);
   printf("CLEAR 0x%x\n", mask);
}

static void WINAPI w_glPushAttrib(unsigned mask)
{
   r_glPushAttrib(mask);
   printf("PUSH 0x%x\n", mask);
}

static void WINAPI w_glPopAttrib(void)
{
   unsigned e;
   drain();
   r_glPopAttrib();
   e = after();
   printf("CALLP PopAttrib err=%s\n", errname(e));
}

static void WINAPI w_glBegin(GLenum_ mode)
{
   drain();
   r_glBegin(mode);
   inbe = 1;
   nbe = 0;
}

static void WINAPI w_glEnd(void)
{
   unsigned e;
   int i;
   r_glEnd();
   inbe = 0;
   e = after();
   for (i = 0; i < nbe; i++)
      printf("CALL %s err=%s\n", bebuf[i], i ? "?" : errname(e));
   nbe = 0;
}

/* ---- draws ----------------------------------------------------------------------- */

static struct {
   int nv;
   const char *act, *kind, *var, *why, *mask, *u0, *u1, *label;
   unsigned raw;
   int soft;
} X;
static int markers;          /* the extension is advertised: mark each draw's end */

static void expect(const char *label, int nv, const char *act, const char *kind, const char *var,
                   const char *why, unsigned raw, int soft, const char *mask, const char *u0,
                   const char *u1)
{
   X.label = label;
   X.nv = nv;
   X.act = act;
   X.kind = kind;
   X.var = var;
   X.why = why;
   X.raw = raw;
   X.soft = soft;
   X.mask = mask;
   X.u0 = u0;
   X.u1 = u1;
}

static void counters(unsigned long *nd, unsigned long *nv, unsigned long *lk, unsigned long *lr)
{
   unsigned long long h, sh;
   unsigned long nc, ul = 0;
   report(&h, nv, &nc);
   report_state(&sh, nd);
   *lk = *lr = 0;
   if (report_lfb)
      report_lfb(lk, lr, &ul);
}

/* the end of one draw's D lines in the trace: a traced call that changes
 * nothing; its own error (INVALID_ENUM where the extension is not advertised)
 * is printed and dropped, the program's pending error is kept */
static void marker(void)
{
   struct sb s = { "", 0 };
   unsigned e;
   unsigned char r;
   drain();
   r = r_glIsEnabled(NV_REGISTER_COMBINERS);
   e = r_glGetError();
   sb_add(&s, "IsEnabled GL_REGISTER_COMBINERS_NV ->");
   if (e != P_GL_NO_ERROR)
      sb_add(&s, " -");
   else
      arg(&s, K_B, r);
   printf("CALL %s err=%s\n", s.b, errname(e));
}

static void WINAPI w_glDrawElements(GLenum_ mode, int count, GLenum_ type, const void *idx)
{
   unsigned long d0, v0, k0, r0, d1, v1, k1, r1;
   counters(&d0, &v0, &k0, &r0);
   r_glDrawElements(mode, count, type, idx);
   p_glFinish();
   counters(&d1, &v1, &k1, &r1);
   printf("DRAW nv=%d act=%s kind=%s var=%s why=%s raw=0x%x soft=%d mask=%s u0=%s u1=%s "
          "nd0=%lu gd=%lu gv=%lu lk=%lu lr=%lu | %s\n", X.nv, X.act, X.kind, X.var, X.why, X.raw,
          X.soft, X.mask, X.u0, X.u1, d0, d1 - d0, v1 - v0, report_lfb ? k1 - k0 : 0,
          report_lfb ? r1 - r0 : 0, X.label);
   if (markers)
      marker();
}

/* ---- the S2 cases ------------------------------------------------------------------- */

#define U2D "2d,MODULATE"
#define UCUBE "cube,MODULATE"
#define UOFF "off,MODULATE"
#define ALPHA_ONLY "---a"
#define RGB_ONLY "rgb-"

/* final G = 1 - (unit 1's alpha): none of the five forms */
static void prog_unknown_alpha(void)
{
   nv_CPi(NV_NUM_GENERAL, 1);
   nv_COut(NV_COMBINER0, P_GL_ALPHA, NV_DISCARD, NV_DISCARD, NV_DISCARD, P_GL_NONE, P_GL_NONE,
           0, 0, 0);
   final_abcd_zero();
   nv_FIn(NV_VARIABLE_G, P_GL_TEXTURE1, NV_UNSIGNED_INVERT, P_GL_ALPHA);
}

/* final RGB = unit 1 + unit 0: none of the colour forms */
static void prog_unknown_rgb(void)
{
   nv_CPi(NV_NUM_GENERAL, 1);
   nv_FIn(NV_VARIABLE_A, P_GL_TEXTURE1, NV_UNSIGNED_IDENTITY, P_GL_RGB);
   nv_FIn(NV_VARIABLE_B, P_GL_ZERO, NV_UNSIGNED_INVERT, P_GL_RGB);
   nv_FIn(NV_VARIABLE_C, P_GL_ZERO, NV_UNSIGNED_IDENTITY, P_GL_RGB);
   nv_FIn(NV_VARIABLE_D, P_GL_TEXTURE0, NV_UNSIGNED_IDENTITY, P_GL_RGB);
   nv_FIn(NV_VARIABLE_G, P_GL_ZERO, NV_UNSIGNED_IDENTITY, P_GL_ALPHA);
}

static void env_both(GLenum_ env)
{
   unit(1);
   p_glTexEnvi(P_GL_TEXTURE_ENV, P_GL_TEXTURE_ENV_MODE, env);
   unit(0);
   p_glTexEnvi(P_GL_TEXTURE_ENV, P_GL_TEXTURE_ENV_MODE, env);
}

static unsigned tex_border;
static unsigned char bord[18 * 18 * 4];

static void s2_cases(void)
{
   static const float diffc[4] = { 0.8f, 0.6f, 0.4f, 1.0f };
   static const GLenum_ envs[3] = { P_GL_MODULATE, P_GL_REPLACE, P_GL_ADD };
   static const char *const envn[3] = { "MODULATE", "REPLACE", "ADD" };
   static char u0s[3][32], u1s[3][32], lab[3][64];
   float fb[4096];
   int k, nfb;

   p_glEnable(NV_REGISTER_COMBINERS);
   /* an unknown alpha-only program, the cube on unit 1, a leftover environment:
    * drawn with source alpha 0, no fallback bit (5.4: the unit-1 target rule
    * exempts the NV kinds, no environment rule decides anything) */
   for (k = 0; k < 3; k++) {
      begin_step(40 + k);
      state(0, P_GL_ONE, P_GL_ZERO, 0, 1);
      unit_2d_st(0, tex_nmap);
      unit_cube(1, 3, 12, lvec);
      env_both(envs[k]);
      client_colors(0);
      prog_unknown_alpha();
      snprintf(u0s[k], sizeof(u0s[k]), "2d,%s", envn[k]);
      snprintf(u1s[k], sizeof(u1s[k]), "cube,%s", envn[k]);
      snprintf(lab[k], sizeof(lab[k]), "S2 unknown alpha, cube on unit 1, %s", envn[k]);
      expect(lab[k], 1, "zero", "unknown", "-", "form", 0, 0, ALPHA_ONLY, u0s[k], u1s[k]);
      DRAW(sparse, nsparse);
      units_off(1);
      step(lab[k], 0);
   }
   /* the same with RGB: dropped, counted */
   begin_step(43);
   state(1, P_GL_DST_ALPHA, P_GL_ONE, 1, 0);
   unit_2d_st(0, tex_diff);
   unit_cube(1, 3, 12, lvec);
   env_both(P_GL_ADD);
   prog_unknown_rgb();
   expect("S2 unknown rgb, cube on unit 1, ADD", 1, "drop", "unknown", "-", "form", 0, 0,
          RGB_ONLY, "2d,ADD", "cube,ADD");
   DRAW(sparse, nsparse);
   units_off(1);
   step("S2 unknown rgb, cube on unit 1, ADD", 0);
   /* falloff with a cube on unit 0: why unit0, still no fallback bit */
   begin_step(44);
   state(0, P_GL_ONE, P_GL_ZERO, 0, 1);
   unit_cube(0, 3, 0, lvec);
   prog_P1();
   expect("S2 falloff, cube on unit 0", 1, "zero", "falloff", "-", "unit0", 0, 0, ALPHA_ONLY,
          UCUBE, UOFF);
   DRAW(sparse, nsparse);
   units_off(1);
   step("S2 falloff, cube on unit 0", 0);
   /* a leftover COMBINE the Napalm combiner has no setting for (ADD_SIGNED of two
    * ONE_MINUS operands, scaled by 2): no TEXTURE_ENV bit under combiners */
   begin_step(45);
   state(0, P_GL_ONE, P_GL_ZERO, 0, 1);
   unit_2d_texgen(0, tex_fall, 0);
   unit(0);
   p_glTexEnvi(P_GL_TEXTURE_ENV, P_GL_TEXTURE_ENV_MODE, P_GL_COMBINE);
   p_glTexEnvi(P_GL_TEXTURE_ENV, P_GL_COMBINE_RGB, P_GL_ADD_SIGNED);
   p_glTexEnvi(P_GL_TEXTURE_ENV, P_GL_SOURCE0_RGB, P_GL_TEXTURE);
   p_glTexEnvi(P_GL_TEXTURE_ENV, P_GL_OPERAND0_RGB, P_GL_ONE_MINUS_SRC_COLOR);
   p_glTexEnvi(P_GL_TEXTURE_ENV, P_GL_SOURCE1_RGB, P_GL_PREVIOUS);
   p_glTexEnvi(P_GL_TEXTURE_ENV, P_GL_OPERAND1_RGB, P_GL_ONE_MINUS_SRC_COLOR);
   p_glTexEnvi(P_GL_TEXTURE_ENV, P_GL_RGB_SCALE, 2);
   p_glTexCoord2f(0.0f, 0.5f);
   prog_P1();
   expect("S2 falloff, unserved COMBINE on unit 0", 1, "zero", "falloff", "-", "s2", 0, 0,
          ALPHA_ONLY, "2d,COMBINE", UOFF);
   DRAW(sparse, nsparse);
   unit(0);
   p_glTexEnvi(P_GL_TEXTURE_ENV, P_GL_COMBINE_RGB, P_GL_MODULATE);
   p_glTexEnvi(P_GL_TEXTURE_ENV, P_GL_OPERAND0_RGB, P_GL_SRC_COLOR);
   p_glTexEnvi(P_GL_TEXTURE_ENV, P_GL_OPERAND1_RGB, P_GL_SRC_COLOR);
   p_glTexEnvi(P_GL_TEXTURE_ENV, P_GL_RGB_SCALE, 1);
   units_off(1);
   step("S2 falloff, unserved COMBINE on unit 0", 0);
   /* a texture with a border on unit 0: TEXTURE_BORDER raised, converted (soft) */
   begin_step(46);
   state(0, P_GL_ONE, P_GL_ZERO, 0, 1);
   unit_2d_texgen(0, tex_border, 0);
   prog_P1();
   expect("S2 falloff, bordered texture", 1, "zero", "falloff", "-", "soft", 0x80, 1,
          ALPHA_ONLY, U2D, UOFF);
   DRAW(sparse, nsparse);
   units_off(1);
   step("S2 falloff, bordered texture", 0);
   /* both buffers: DRAW_BUFFER raised, converted (soft) when alpha only... */
   begin_step(47);
   state(0, P_GL_ONE, P_GL_ZERO, 0, 1);
   unit_2d_texgen(0, tex_fall, 0);
   prog_P1();
   p_glDrawBuffer(P_GL_FRONT_AND_BACK);
   expect("S2 falloff, front and back", 1, "zero", "falloff", "-", "soft", 0x2, 1, ALPHA_ONLY,
          U2D, UOFF);
   DRAW(sparse, nsparse);
   p_glDrawBuffer(P_GL_BACK);
   units_off(1);
   step("S2 falloff, front and back", 0);
   /* ...and dropped before the buffer test when it writes RGB */
   begin_step(48);
   state(1, P_GL_DST_ALPHA, P_GL_ONE, 1, 0);
   unit_2d_st(0, tex_diff);
   unit_2d_texgen(1, tex_light, 1);
   client_colors(1);
   prog_P3(0, diffc);
   p_glDrawBuffer(P_GL_FRONT_AND_BACK);
   expect("S2 colour, front and back", 1, "drop", "color", "modulate", "s2", 0, 0, RGB_ONLY,
          U2D, U2D);
   DRAW(sparse, nsparse);
   p_glDrawBuffer(P_GL_BACK);
   units_off(1);
   step("S2 colour, front and back", 0);
   /* feedback: the render mode is never converted */
   begin_step(49);
   state(0, P_GL_ONE, P_GL_ZERO, 0, 1);
   unit_2d_texgen(0, tex_fall, 0);
   prog_P1();
   p_glFeedbackBuffer(4096, P_GL_3D, fb);
   p_glRenderMode(P_GL_FEEDBACK);
   expect("S2 falloff, feedback", 1, "rm", "falloff", "-", "s2", 0x10, 0, ALPHA_ONLY, U2D, UOFF);
   DRAW(dense, ndense);
   nfb = p_glRenderMode(P_GL_RENDER);
   units_off(1);
   check("S2 feedback under combiners", nfb > 0, "values=%d", nfb);
   step("S2 falloff, feedback", 0);
   /* the falloff program with RGB written too: another key (the mask is in it) */
   begin_step(50);
   state(0, P_GL_ONE, P_GL_ZERO, 1, 1);
   unit_2d_texgen(0, tex_fall, 0);
   prog_P1();
   expect("S2 falloff program, rgba mask", 1, "drop", "unknown", "-", "form", 0, 0, "rgba",
          U2D, UOFF);
   DRAW(sparse, nsparse);
   units_off(1);
   state(0, P_GL_ONE, P_GL_ZERO, 1, 1);
   step("S2 falloff program, rgba mask", 0);
   /* P2's program with a 2D texture on unit 1 where it reads the normalisation
    * cube: the kind is the program's (bump_l), why unit1; no fallback bit */
   begin_step(51);
   state(1, P_GL_DST_ALPHA, P_GL_ZERO, 0, 1);
   unit_2d_st(0, tex_nmap);
   unit_2d_texgen(1, tex_fall, 0);
   client_colors(0);
   prog_P2();
   expect("S2 bump.L, 2D texture on unit 1", 1, "zero", "bump_l", "-", "unit1", 0, 0,
          ALPHA_ONLY, U2D, U2D);
   DRAW(sparse, nsparse);
   units_off(1);
   step("S2 bump.L, 2D texture on unit 1", 0);
   /* a colour program under a two-sided stencil: a colour write makes the
    * split inexact (fxdoom3.h fxs2_exact), so STENCIL is raised before the
    * combiners are looked at, converted, and the draw dropped - a soft drop,
    * which S1's fxnv_softdrop and S2's own count (S2 review, 2026-12-22:
    * neither was ever non-zero here). The stencil state is shadow_volume's,
    * and is left as shadow_volume leaves it. */
   begin_step(52);
   state(1, P_GL_DST_ALPHA, P_GL_ONE, 1, 0);
   unit_2d_st(0, tex_diff);
   unit_2d_texgen(1, tex_light, 1);
   client_colors(1);
   prog_P3(0, diffc);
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
   expect("S2 colour, two-sided stencil", 1, "drop", "color", "modulate", "soft", 0x8, 1,
          RGB_ONLY, U2D, U2D);
   DRAW(sparse, nsparse);
   p_glDisable(P_GL_STENCIL_TWO_SIDE);
   p_glDisable(P_GL_STENCIL_TEST);
   units_off(1);
   step("S2 colour, two-sided stencil", 0);
   p_glDisable(NV_REGISTER_COMBINERS);
}

/* one frame of DOOM 3's NV10 interaction list (S1's passes, as tools/nv10_probe.c) */
static void frame(int s2, int fr)
{
   static char lab[24][64];
   int n = 0;
#define L(text) (snprintf(lab[n], sizeof(lab[n]), "F%d %s", fr, text), lab[n++])
   p_glClear(P_GL_COLOR_BUFFER_BIT | P_GL_DEPTH_BUFFER_BIT | P_GL_STENCIL_BUFFER_BIT);
   begin_step(9);
   expect(L("shadows"), 0, "hw", "-", "-", "-", 0, 0, "----", UOFF, UOFF);
   if (s2)
      shadow_volume();
   step(lab[n - 1], !s2);
   list_state(0);
   p_glEnable(NV_REGISTER_COMBINERS);
   expect(L("A ambient"), 1, "zero", "amb", "-", "s2", 0, 0, ALPHA_ONLY, U2D, U2D);
   pass(PA, 0, lab[n - 1], 10);
   expect(L("P3 after A"), 1, "drop", "color", "modulate", "s2", 0, 0, RGB_ONLY, U2D, U2D);
   pass(PP3, 0, lab[n - 1], 11);
   expect(L("P1 falloff"), 1, "zero", "falloff", "-", "s2", 0, 0, ALPHA_ONLY, U2D, UOFF);
   pass(PP1, 0, lab[n - 1], 12);
   expect(L("P2 bump.L"), 1, "zero", "bump_l", "-", "s2", 0, 0, ALPHA_ONLY, U2D, UCUBE);
   pass(PP2, 0, lab[n - 1], 13);
   expect(L("P3 modulate"), 1, "drop", "color", "modulate", "s2", 0, 0, RGB_ONLY, U2D, U2D);
   pass(PP3, 0, lab[n - 1], 14);
   expect(L("P3 inverse"), 1, "drop", "color", "inverse", "s2", 0, 0, RGB_ONLY, U2D, U2D);
   pass(PP3, 1, lab[n - 1], 15);
   expect(L("P3 ignore"), 1, "drop", "color", "ignore", "s2", 0, 0, RGB_ONLY, U2D, U2D);
   pass(PP3, 2, lab[n - 1], 16);
   expect(L("P4 bump.H"), 1, "zero", "spec", "-", "s2", 0, 0, ALPHA_ONLY, U2D, UCUBE);
   pass(PP4, 0, lab[n - 1], 17);
   expect(L("P5 specular"), 1, "drop", "color", "modulate", "s2", 0, 0, RGB_ONLY, U2D, U2D);
   pass(PP5, 0, lab[n - 1], 18);
   p_glDisable(NV_REGISTER_COMBINERS);
   list_end();
   /* a shadowed light's stencil-only clear, as DOOM 3 makes before each one
    * (research r01 section 3): the trace writes a K line for it too - K is
    * every glClear, not a frame mark (S2 review, 2026-12-22) */
   p_glClear(P_GL_STENCIL_BUFFER_BIT);
   begin_step(19);
   expect(L("shadows between"), 0, "hw", "-", "-", "-", 0, 0, "----", UOFF, UOFF);
   if (s2)
      shadow_volume();
   step(lab[n - 1], !s2);
   list_state(1);
   p_glEnable(NV_REGISTER_COMBINERS);
   expect(L("P1 translucent"), 1, "zero", "falloff", "-", "s2", 0, 0, ALPHA_ONLY, U2D, UOFF);
   pass(PP1, 0, lab[n - 1], 20);
   expect(L("P2 translucent"), 1, "zero", "bump_l", "-", "s2", 0, 0, ALPHA_ONLY, U2D, UCUBE);
   pass(PP2, 0, lab[n - 1], 21);
   expect(L("P3 translucent"), 1, "drop", "color", "modulate", "s2", 0, 0, RGB_ONLY, U2D, U2D);
   pass(PP3, 0, lab[n - 1], 22);
   expect(L("P4 translucent"), 1, "zero", "spec", "-", "s2", 0, 0, ALPHA_ONLY, U2D, UCUBE);
   pass(PP4, 0, lab[n - 1], 23);
   expect(L("P5 translucent"), 1, "drop", "color", "modulate", "s2", 0, 0, RGB_ONLY, U2D, U2D);
   pass(PP5, 0, lab[n - 1], 24);
   p_glDisable(NV_REGISTER_COMBINERS);
   list_end();
#undef L
}

/* the LFB control: combiners off, a colour logic op - swrast draws it, through
 * the LFB (the counters must see it, or "no software span" proves nothing) */
static void lfb_control(void)
{
   begin_step(30);
   color(8);
   p_glDisable(P_GL_DEPTH_TEST);
   p_glEnable(P_GL_COLOR_LOGIC_OP);
   p_glLogicOp(P_GL_XOR);
   expect("LFB control, logic op XOR, combiners off", 0, "sw", "-", "-", "-", 0, 0, "rgba",
          UOFF, UOFF);
   DRAW(dense, ndense);
   p_glDisable(P_GL_COLOR_LOGIC_OP);
   p_glEnable(P_GL_DEPTH_TEST);
   step("LFB control, logic op XOR, combiners off", 0);
}

int main(int argc, char **argv)
{
   WNDCLASSA wc;
   HWND w;
   HDC dc;
   PIXELFORMATDESCRIPTOR pfd;
   PFN_CHOOSE choose;
   PFN_SETPF setpf;
   PFN_CREATE create;
   PFN_MAKECUR makecur;
   PFN_DELETE del;
   PFN_GETPROC wglgp, drvgp;
   HGLRC ctx;
   HMODULE rec;
   int k, nvarg = 0, nvext, nproc = 0, cube, dot3, pal, s2, nframes = 2;
   const char *env = getenv("RETROGL_NV10");
   const char *ext;
   void *nvp[13];

   if (argc < 2) {
      fprintf(stderr, "usage: %s icd.dll [--nv] [--frames N]\n", argv[0]);
      return 2;
   }
   for (k = 2; k < argc; k++) {
      if (strcmp(argv[k], "--nv") == 0)
         nvarg = 1;
      else if (strcmp(argv[k], "--frames") == 0 && k + 1 < argc)
         nframes = atoi(argv[++k]);
   }
   build();
   for (k = 0; k < 18 * 18; k++) {
      bord[4 * k + 0] = bord[4 * k + 1] = bord[4 * k + 2] = 255;
      bord[4 * k + 3] = (unsigned char) (k & 0xff);
   }
   icd = LoadLibraryA(argv[1]);
   if (!icd) {
      printf("RESULT {\"error\":\"LoadLibrary %lu\"}\n", GetLastError());
      return 1;
   }
   rec = GetModuleHandleA("glide3x.dll");
   report = rec ? (PFN_REPORT) GetProcAddress(rec, "stubrec_report") : NULL;
   report_state = rec ? (PFN_STATE) GetProcAddress(rec, "stubrec_state") : NULL;
   report_lfb = rec ? (PFN_LFB) GetProcAddress(rec, "stubrec_lfb") : NULL;
   if (!report || !report_state) {
      printf("RESULT {\"error\":\"the recording glide3x.dll is not the one loaded\"}\n");
      return 1;
   }
   choose = (PFN_CHOOSE) need("wglChoosePixelFormat");
   setpf = (PFN_SETPF) need("wglSetPixelFormat");
   create = (PFN_CREATE) need("wglCreateContext");
   makecur = (PFN_MAKECUR) need("wglMakeCurrent");
   del = (PFN_DELETE) need("wglDeleteContext");
   wglgp = (PFN_GETPROC) need("wglGetProcAddress");
   drvgp = (PFN_GETPROC) need("DrvGetProcAddress");
   LOAD(glViewport); LOAD(glMatrixMode); LOAD(glLoadIdentity); LOAD(glFrustum);
   LOAD(glTranslatef); LOAD(glRotatef); LOAD(glEnable); LOAD(glDisable); LOAD(glIsEnabled);
   LOAD(glGetError); LOAD(glGetIntegerv); LOAD(glGetFloatv); LOAD(glGetBooleanv);
   LOAD(glGetDoublev); LOAD(glDepthFunc); LOAD(glDepthMask); LOAD(glBlendFunc);
   LOAD(glColor4f); LOAD(glColorMask); LOAD(glClear); LOAD(glDrawBuffer);
   LOAD(glEnableClientState); LOAD(glDisableClientState); LOAD(glVertexPointer);
   LOAD(glColorPointer); LOAD(glTexCoordPointer); LOAD(glDrawElements); LOAD(glBegin);
   LOAD(glEnd); LOAD(glTexCoord2f); LOAD(glFinish); LOAD(glGetString); LOAD(glGenBuffersARB);
   LOAD(glBindBufferARB); LOAD(glBufferDataARB); LOAD(glActiveTextureARB);
   LOAD(glClientActiveTextureARB); LOAD(glGenTextures); LOAD(glBindTexture);
   LOAD(glTexImage2D); LOAD(glTexParameteri); LOAD(glTexEnvi); LOAD(glTexGeni);
   LOAD(glTexGenfv); LOAD(glColorTableEXT); LOAD(glStencilFunc); LOAD(glStencilOp);
   LOAD(glStencilMask); LOAD(glActiveStencilFaceEXT); LOAD(glPushAttrib); LOAD(glPopAttrib);
   LOAD(glGenLists); LOAD(glNewList); LOAD(glEndList); LOAD(glCallList);
   LOAD(glFeedbackBuffer); LOAD(glRenderMode); LOAD(glLogicOp);
   if (failed)
      return 1;
   /* S1's helpers call through p_*: point the traced ones at the wrappers */
   r_glGetError = p_glGetError; p_glGetError = w_glGetError;
   r_glEnable = p_glEnable; p_glEnable = w_glEnable;
   r_glDisable = p_glDisable; p_glDisable = w_glDisable;
   r_glIsEnabled = p_glIsEnabled; p_glIsEnabled = w_glIsEnabled;
   r_glGetIntegerv = p_glGetIntegerv; p_glGetIntegerv = w_glGetIntegerv;
   r_glGetFloatv = p_glGetFloatv; p_glGetFloatv = w_glGetFloatv;
   r_glGetBooleanv = p_glGetBooleanv; p_glGetBooleanv = w_glGetBooleanv;
   r_glGetDoublev = p_glGetDoublev; p_glGetDoublev = w_glGetDoublev;
   r_glClear = p_glClear; p_glClear = w_glClear;
   r_glPushAttrib = p_glPushAttrib; p_glPushAttrib = w_glPushAttrib;
   r_glPopAttrib = p_glPopAttrib; p_glPopAttrib = w_glPopAttrib;
   r_glBegin = p_glBegin; p_glBegin = w_glBegin;
   r_glEnd = p_glEnd; p_glEnd = w_glEnd;
   r_glNewList = p_glNewList; p_glNewList = w_glNewList;
   r_glEndList = p_glEndList; p_glEndList = w_glEndList;
   r_glCallList = p_glCallList; p_glCallList = w_glCallList;
   r_glDrawElements = p_glDrawElements; p_glDrawElements = w_glDrawElements;

   memset(&wc, 0, sizeof(wc));
   wc.lpfnWndProc = DefWindowProcA;
   wc.hInstance = GetModuleHandleA(NULL);
   wc.lpszClassName = "nv10s2probe";
   RegisterClassA(&wc);
   w = CreateWindowA("nv10s2probe", "nv10s2probe", WS_OVERLAPPEDWINDOW | WS_VISIBLE, 0, 0, 640,
                     480, NULL, NULL, wc.hInstance, NULL);
   dc = GetDC(w);
   memset(&pfd, 0, sizeof(pfd));
   pfd.nSize = sizeof(pfd);
   pfd.nVersion = 1;
   pfd.dwFlags = PFD_DRAW_TO_WINDOW | PFD_SUPPORT_OPENGL | PFD_DOUBLEBUFFER;
   pfd.iPixelType = PFD_TYPE_RGBA;
   pfd.cColorBits = 32;
   pfd.cDepthBits = 24;
   pfd.cStencilBits = 8;
   pfd.iLayerType = PFD_MAIN_PLANE;
   k = choose(dc, &pfd);
   if (k <= 0 || !setpf(dc, k, &pfd)) {
      printf("RESULT {\"error\":\"pixel format %d\"}\n", k);
      return 1;
   }
   ctx = create(dc);
   if (!ctx || !makecur(dc, ctx)) {
      printf("RESULT {\"error\":\"context\"}\n");
      return 1;
   }
   ext = (const char *) p_glGetString(P_GL_EXTENSIONS);
   printf("ICD %s | %s | RETROGL_NV10=%s | %s | frames %d | lfb %s\n",
          (const char *) p_glGetString(P_GL_VERSION), (const char *) p_glGetString(P_GL_RENDERER),
          env ? env : "(unset)", nvarg ? "--nv" : "plain", nframes,
          report_lfb ? "counted" : "NOT COUNTED");
   printf("EXTSTR %s\n", ext ? ext : "(null)");
   nvext = has_ext(ext, "GL_NV_register_combiners");
   cube = has_ext(ext, "GL_ARB_texture_cube_map");
   dot3 = has_ext(ext, "GL_ARB_texture_env_dot3");
   pal = has_ext(ext, "GL_EXT_paletted_texture");
   s2 = has_ext(ext, "GL_EXT_stencil_two_side");
   printf("NVEXT %d\n", nvext);
   for (k = 0; k < 13; k++) {
      void *a = (void *) wglgp(nvname[k]), *b = (void *) drvgp(nvname[k]);
      void *x = (void *) GetProcAddress(icd, nvname[k]);
      nvp[k] = a;
      nproc += a != NULL;
      printf("PROC %s wgl=%d drv=%d export=%d same=%d\n", nvname[k], a != NULL, b != NULL,
             x != NULL, a == b && a == x);
   }
   printf("PROCS %d/13\n", nproc);
   r_CPfv = (PFN_CPfv) nvp[0]; r_CPiv = (PFN_CPiv) nvp[1]; r_CPf = (PFN_CPf) nvp[2];
   r_CPi = (PFN_CPi) nvp[3]; r_CIn = (PFN_CIn) nvp[4]; r_COut = (PFN_COut) nvp[5];
   r_FIn = (PFN_FIn) nvp[6]; r_GInfv = (PFN_GInfv) nvp[7]; r_GIniv = (PFN_GIniv) nvp[8];
   r_GOutfv = (PFN_GOutfv) nvp[9]; r_GOutiv = (PFN_GOutiv) nvp[10];
   r_GFinfv = (PFN_GFinfv) nvp[11]; r_GFiniv = (PFN_GFiniv) nvp[12];
   nv_CPfv = w_CPfv; nv_CPiv = w_CPiv; nv_CPf = w_CPf; nv_CPi = w_CPi; nv_CIn = w_CIn;
   nv_COut = w_COut; nv_FIn = w_FIn; nv_GInfv = w_GInfv; nv_GIniv = w_GIniv;
   nv_GOutfv = w_GOutfv; nv_GOutiv = w_GOutiv; nv_GFinfv = w_GFinfv; nv_GFiniv = w_GFiniv;
   markers = nvarg;
   safe_line();
   fflush(stdout);

   p_glViewport(0, 0, 640, 480);
   p_glMatrixMode(P_GL_PROJECTION);
   p_glLoadIdentity();
   p_glFrustum(-1.0, 1.0, -0.75, 0.75, 1.0, 100.0);
   p_glEnable(P_GL_DEPTH_TEST);
   p_glDepthFunc(P_GL_LEQUAL);
   p_glClear(P_GL_COLOR_BUFFER_BIT | P_GL_DEPTH_BUFFER_BIT | P_GL_STENCIL_BUFFER_BIT);
   p_glGenBuffersARB(1, &vbo);
   p_glBindBufferARB(P_GL_ARRAY_BUFFER, vbo);
   p_glBufferDataARB(P_GL_ARRAY_BUFFER, sizeof(grid), grid, P_GL_STATIC_DRAW);
   p_glGenBuffersARB(1, &vbo4);
   p_glBindBufferARB(P_GL_ARRAY_BUFFER, vbo4);
   p_glBufferDataARB(P_GL_ARRAY_BUFFER, sizeof(vol), vol, P_GL_STATIC_DRAW);
   p_glEnableClientState(P_GL_VERTEX_ARRAY);
   use_grid_vbo();
   make_textures(cube, pal);

   /* ---- phase A: no combiner call, the same in every arm (S1's) ---- */
   begin_step(1); color(0);
   expect("A fill", 0, "hw", "-", "-", "-", 0, 0, "rgba", UOFF, UOFF);
   DRAW(full, nfull); step("A fill", 0);
   begin_step(2); state(0, P_GL_ONE, P_GL_ZERO, 0, 1);
   unit_2d_texgen(0, tex_fall, 0); p_glTexCoord2f(0.0f, 0.5f);
   expect("A falloff alpha", 0, "hw", "-", "-", "-", 0, 0, ALPHA_ONLY, U2D, UOFF);
   DRAW(sparse, nsparse);
   units_off(cube); state(0, P_GL_ONE, P_GL_ZERO, 1, 1); step("A falloff alpha", 0);
   begin_step(3);
   if (cube && dot3) {
      state(1, P_GL_DST_ALPHA, P_GL_ZERO, 0, 1); p_glColor4f(1.0f, 1.0f, 1.0f, 1.0f);
      unit_2d_st(0, tex_nmap); unit1_dot3();
      expect("A dot3 vertex", 0, "hw", "-", "-", "-", 0, 0, ALPHA_ONLY, U2D, "cube,COMBINE");
      DRAW(sparse, nsparse);
      units_off(cube); state(0, P_GL_ONE, P_GL_ZERO, 1, 1);
   }
   step("A dot3 vertex", !(cube && dot3));
   begin_step(4);
   if (cube && dot3 && pal) {
      state(1, P_GL_DST_ALPHA, P_GL_ZERO, 0, 1); p_glColor4f(1.0f, 1.0f, 1.0f, 1.0f);
      unit_2d_st(0, tex_npal); unit1_dot3();
      expect("A dot3 palette", 0, "hw", "-", "-", "-", 0, 0, ALPHA_ONLY, U2D, "cube,COMBINE");
      DRAW(dense, ndense);
      units_off(cube); state(0, P_GL_ONE, P_GL_ZERO, 1, 1);
   }
   step("A dot3 palette", !(cube && dot3 && pal));
   begin_step(5); state(1, P_GL_DST_ALPHA, P_GL_ONE, 1, 0); unit_2d_st(0, tex_diff);
   unit_2d_texgen(1, tex_light, 1); client_colors(1);
   expect("A diffuse", 0, "hw", "-", "-", "-", 0, 0, RGB_ONLY, U2D, U2D);
   DRAW(sparse, nsparse);
   units_off(cube); state(0, P_GL_ONE, P_GL_ZERO, 1, 1); step("A diffuse", 0);
   begin_step(6);
   if (cube) {
      color(6); unit_cube(0, 3, 0, lvec);
      /* RETROGL_CUBEMAP=doom3 in scope: face mode, drawn (S1 kept 0.1.93's step name) */
      expect("A cube, face mode", 0, "hw", "-", "-", "-", 0, 0, "rgba", UCUBE, UOFF);
      DRAW(sparse, nsparse); units_off(cube);
   }
   step("A cube dropped", !cube);
   begin_step(7);
   expect("A two-sided stencil", 0, "hw", "-", "-", "-", 0, 0, "----", UOFF, UOFF);
   if (s2)
      shadow_volume();
   step("A two-sided stencil", !s2);
   begin_step(8); color(8); unit_2d_st(0, tex_diff);
   expect("A plain textured", 0, "hw", "-", "-", "-", 0, 0, "rgba", U2D, UOFF);
   DRAW(dense, ndense); units_off(cube);
   step("A plain textured", 0);
   lfb_control();
   printf("ERR phaseA %x\n", p_glGetError());

   if (nvarg && nvext) {
      p_glGenTextures(1, &tex_border);
      p_glBindTexture(P_GL_TEXTURE_2D, tex_border);
      p_glTexParameteri(P_GL_TEXTURE_2D, P_GL_TEXTURE_MIN_FILTER, P_GL_LINEAR);
      p_glTexParameteri(P_GL_TEXTURE_2D, P_GL_TEXTURE_MAG_FILTER, P_GL_LINEAR);
      p_glTexImage2D(P_GL_TEXTURE_2D, 0, P_GL_RGBA, 18, 18, 1, P_GL_RGBA, P_GL_UNSIGNED_BYTE,
                     bord);
      p_glGetError();
      for (k = 0; k < nframes; k++) {
         printf("FRAME %d\n", k);
         frame(s2, k);
      }
      printf("ERR frames %x\n", p_glGetError());
      printf("CASES\n");
      s2_cases();
      printf("ERR cases %x\n", p_glGetError());
      nv_forms_and_getters();
      nv_errors();
      nv_attrib_and_lists();
      /* a push and pop that change nothing: no trace line (the serial holds) */
      p_glPushAttrib(P_GL_TEXTURE_BIT | P_GL_ENABLE_BIT);
      p_glPopAttrib();
      want_err("unchanged pop no error", P_GL_NO_ERROR);
      printf("CHECKS %d failed %d\n", checks, checks_failed);
   }
   else if (nvarg)
      nv_off();

   makecur(NULL, NULL);
   del(ctx);
   ReleaseDC(w, dc);
   DestroyWindow(w);
   printf("DONE\n");
   return 0;
}
