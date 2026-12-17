/* icd_stencil_popattrib_real.c - glPushAttrib/glPopAttrib of the stencil and
 * enable groups through the REAL Mesa 6.2 code of our ICD (fork retro3dfx-gl):
 * tests/python/test_icd_stencil_popattrib_real.py compiles the fork's own
 * main/attrib.c, stencil.c, enable.c and imports.c natively and links this
 * file against them, with the fx driver's three stencil hooks (fxsetup.c
 * fxDDStencilFunc / fxDDStencilMask / fxDDStencilOp) extracted VERBATIM into
 * popattrib_extract.inc. It builds twice: the fixed source, and (OLD_SOURCE)
 * 0.1.93 r10's attrib.c and hooks (fork 26d6ee5), whose failures prove the
 * checks see the defect the 0.1.93 audit found:
 *
 *   0.1.93 advertises GL_EXT_stencil_two_side (to doom3*.exe, or every
 *   process under RETROGL_EMULATE=all), and Mesa 6.2's stencil pop restored
 *   face 0 only, through the setters, which write the ACTIVE face - with
 *   GL_BACK active the saved front values went into the back face, and the
 *   front face, the active face and the two-side enable were not restored.
 *
 * The "card" is the fx driver's contract: a draw reprograms the stencil from
 * Mesa's FRONT face when FX_NEW_STENCIL is pending (fxsetup.c fxSetupStencil
 * through fxSetupFXUnits), else keeps what it has.
 *
 * Output: one "ok <check>" / "FAIL <check>: ..." line per check, then
 * "PASSED: 0 failure(s)" or "FAILED: <n> failure(s)".
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "glheader.h"
#include "context.h"
#include "mtypes.h"
#include "attrib.h"
#include "stencil.h"
#include "enable.h"
#include "dd.h"

void *_glapi_Context;     /* GET_CURRENT_CONTEXT without THREADS */

/* ---- the fx driver's types, as far as the three hooks use them (fxdrv.h) */
typedef int GrCmpFnc_t;
typedef unsigned char GrStencil_t;
typedef struct {
   GLboolean stencilEnabled;
   GrCmpFnc_t stencilFunction;
   GrStencil_t stencilRefValue;
   GrStencil_t stencilValueMask;
   GrStencil_t stencilWriteMask;
   GrCmpFnc_t stencilFailFunc;
   GrCmpFnc_t stencilZFailFunc;
   GrCmpFnc_t stencilZPassFunc;
} tfxUnitsState;
typedef struct {
   tfxUnitsState unitsState;
   GLuint new_state;
} tfxMesaContext, *fxMesaContext;
#define FX_CONTEXT(ctx) ((fxMesaContext)((ctx)->DriverCtx))
#define FX_NEW_STENCIL 0x100

#include "popattrib_extract.inc"

/* ---- the "card": the stencil state the hardware holds */
static struct { GLenum fail, zfail, zpass, func; GLint ref; GLuint vmask, wmask; } hw;
static tfxMesaContext fx;
static int failures;

static void
card_draw(GLcontext *ctx)
{
   if (fx.new_state & FX_NEW_STENCIL) {         /* fxSetupStencil: face 0 from Mesa */
      hw.fail = ctx->Stencil.FailFunc[0];
      hw.zfail = ctx->Stencil.ZFailFunc[0];
      hw.zpass = ctx->Stencil.ZPassFunc[0];
      hw.func = ctx->Stencil.Function[0];
      hw.ref = ctx->Stencil.Ref[0];
      hw.vmask = ctx->Stencil.ValueMask[0];
      hw.wmask = ctx->Stencil.WriteMask[0];
      fx.new_state &= ~FX_NEW_STENCIL;
   }
}

static void
check(int ok, const char *name, const char *detail)
{
   if (ok)
      printf("ok %s\n", name);
   else {
      printf("FAIL %s: %s\n", name, detail);
      failures++;
   }
}

static GLcontext *
new_ctx(GLboolean two_side_ext)
{
   GLcontext *ctx = (GLcontext *) calloc(1, sizeof(GLcontext));
   memset(&fx, 0, sizeof(fx));
   memset(&hw, 0, sizeof(hw));
   ctx->DriverCtx = &fx;
   ctx->Visual.stencilBits = 8;
   ctx->Driver.CurrentExecPrimitive = PRIM_OUTSIDE_BEGIN_END;
   ctx->Extensions.EXT_stencil_wrap = GL_TRUE;
   ctx->Extensions.EXT_stencil_two_side = two_side_ext;
   ctx->Driver.StencilFunc = fxDDStencilFunc;
   ctx->Driver.StencilMask = fxDDStencilMask;
   ctx->Driver.StencilOp = fxDDStencilOp;
   _glapi_Context = ctx;
   _mesa_init_stencil(ctx);
   fx.unitsState.stencilWriteMask = 0xff;     /* fxDDInitFxMesaContext */
   fx.new_state = FX_NEW_STENCIL;             /* _NEW_ALL at context creation */
   card_draw(ctx);
   return ctx;
}

static void
face(GLcontext *ctx, GLenum which, GLenum func, GLint ref, GLuint vmask, GLuint wmask,
     GLenum sfail, GLenum zfail, GLenum zpass)
{
   _mesa_ActiveStencilFaceEXT(which);
   _mesa_StencilFunc(func, ref, vmask);
   _mesa_StencilMask(wmask);
   _mesa_StencilOp(sfail, zfail, zpass);
}

static int
face_is(GLcontext *ctx, int f, GLenum func, GLint ref, GLuint vmask, GLuint wmask,
        GLenum sfail, GLenum zfail, GLenum zpass)
{
   return ctx->Stencil.Function[f] == func && ctx->Stencil.Ref[f] == ref
       && ctx->Stencil.ValueMask[f] == vmask && ctx->Stencil.WriteMask[f] == wmask
       && ctx->Stencil.FailFunc[f] == sfail && ctx->Stencil.ZFailFunc[f] == zfail
       && ctx->Stencil.ZPassFunc[f] == zpass;
}

int
main(void)
{
   GLcontext *ctx;
   char d[256];

   /* 1. the audit's sequence: two faces with distinct state, GL_BACK active,
    *    push, change everything, pop */
   ctx = new_ctx(GL_TRUE);
   _mesa_set_enable(ctx, GL_STENCIL_TEST, GL_TRUE);
   _mesa_set_enable(ctx, GL_STENCIL_TEST_TWO_SIDE_EXT, GL_TRUE);
   face(ctx, GL_FRONT, GL_ALWAYS, 3, 0x0f, 0xff, GL_KEEP, GL_KEEP, GL_INCR_WRAP_EXT);
   face(ctx, GL_BACK, GL_NEVER, 5, 0xf0, 0x7f, GL_ZERO, GL_INVERT, GL_DECR_WRAP_EXT);
   _mesa_PushAttrib(GL_STENCIL_BUFFER_BIT);
   face(ctx, GL_FRONT, GL_LESS, 9, 0x33, 0x11, GL_REPLACE, GL_INCR, GL_DECR);
   face(ctx, GL_BACK, GL_GEQUAL, 7, 0x44, 0x22, GL_DECR, GL_KEEP, GL_ZERO);
   _mesa_set_enable(ctx, GL_STENCIL_TEST_TWO_SIDE_EXT, GL_FALSE);
   _mesa_PopAttrib();                          /* GL_BACK active, as in the audit */
   sprintf(d, "back func %#x ref %d zpass %#x", ctx->Stencil.Function[1], ctx->Stencil.Ref[1],
           ctx->Stencil.ZPassFunc[1]);
   check(face_is(ctx, 1, GL_NEVER, 5, 0xf0, 0x7f, GL_ZERO, GL_INVERT, GL_DECR_WRAP_EXT),
         "GL_STENCIL_BUFFER_BIT pop restores the BACK face", d);
   sprintf(d, "front func %#x ref %d zpass %#x", ctx->Stencil.Function[0], ctx->Stencil.Ref[0],
           ctx->Stencil.ZPassFunc[0]);
   check(face_is(ctx, 0, GL_ALWAYS, 3, 0x0f, 0xff, GL_KEEP, GL_KEEP, GL_INCR_WRAP_EXT),
         "GL_STENCIL_BUFFER_BIT pop restores the FRONT face", d);
   sprintf(d, "two-side %d", ctx->Stencil.TestTwoSide);
   check(ctx->Stencil.TestTwoSide == GL_TRUE, "GL_STENCIL_BUFFER_BIT pop restores the two-side enable", d);
   sprintf(d, "error %#x", ctx->ErrorValue);
   check(ctx->ErrorValue == GL_NO_ERROR, "GL_STENCIL_BUFFER_BIT pop raises no GL error", d);
   free(ctx);

   /* 1b. the active face is in the group: GL_FRONT at the push, GL_BACK at the pop */
   ctx = new_ctx(GL_TRUE);
   _mesa_set_enable(ctx, GL_STENCIL_TEST_TWO_SIDE_EXT, GL_TRUE);
   _mesa_ActiveStencilFaceEXT(GL_FRONT);
   _mesa_PushAttrib(GL_STENCIL_BUFFER_BIT);
   _mesa_ActiveStencilFaceEXT(GL_BACK);
   _mesa_PopAttrib();
   sprintf(d, "active face %d", ctx->Stencil.ActiveFace);
   check(ctx->Stencil.ActiveFace == 0, "GL_STENCIL_BUFFER_BIT pop restores the active face", d);
   free(ctx);

   /* 2. GL_ENABLE_BIT carries the two-side enable too (spec: stencil-buffer/enable) */
   ctx = new_ctx(GL_TRUE);
   _mesa_set_enable(ctx, GL_STENCIL_TEST_TWO_SIDE_EXT, GL_TRUE);
   _mesa_PushAttrib(GL_ENABLE_BIT);
   _mesa_set_enable(ctx, GL_STENCIL_TEST_TWO_SIDE_EXT, GL_FALSE);
   _mesa_PopAttrib();
   sprintf(d, "two-side %d", ctx->Stencil.TestTwoSide);
   check(ctx->Stencil.TestTwoSide == GL_TRUE, "GL_ENABLE_BIT pop restores the two-side enable", d);
   free(ctx);

   /* 3. the card: the hooks compared with the LAST call, which may have been
    *    for the other face. Both faces (KEEP, KEEP, DECR_WRAP) at the push;
    *    the front set to INCR_WRAP and drawn; the back's last call DECR_WRAP
    *    again; the pop restores the front to DECR_WRAP - a call equal to the
    *    last one - and the card must still get it */
   ctx = new_ctx(GL_TRUE);
   _mesa_set_enable(ctx, GL_STENCIL_TEST, GL_TRUE);
   face(ctx, GL_FRONT, GL_ALWAYS, 0, 0xff, 0xff, GL_KEEP, GL_KEEP, GL_DECR_WRAP_EXT);
   face(ctx, GL_BACK, GL_ALWAYS, 0, 0xff, 0xff, GL_KEEP, GL_KEEP, GL_DECR_WRAP_EXT);
   card_draw(ctx);
   _mesa_PushAttrib(GL_STENCIL_BUFFER_BIT);
   face(ctx, GL_FRONT, GL_ALWAYS, 0, 0xff, 0xff, GL_KEEP, GL_KEEP, GL_INCR_WRAP_EXT);
   card_draw(ctx);
   face(ctx, GL_BACK, GL_ALWAYS, 0, 0xff, 0xff, GL_KEEP, GL_KEEP, GL_KEEP);
   face(ctx, GL_BACK, GL_ALWAYS, 0, 0xff, 0xff, GL_KEEP, GL_KEEP, GL_DECR_WRAP_EXT);
   card_draw(ctx);
   _mesa_PopAttrib();
   card_draw(ctx);
   sprintf(d, "card zpass %#x, Mesa front zpass %#x (saved %#x)", hw.zpass,
           ctx->Stencil.ZPassFunc[0], GL_DECR_WRAP_EXT);
   check(hw.zpass == GL_DECR_WRAP_EXT && ctx->Stencil.ZPassFunc[0] == GL_DECR_WRAP_EXT,
         "after the pop the card draws with the restored front state", d);
   free(ctx);

   /* 4. no extension: Mesa 6.2's path - face 0 restored, nothing else asked */
   ctx = new_ctx(GL_FALSE);
   _mesa_StencilFunc(GL_EQUAL, 1, 0xff);
   _mesa_StencilOp(GL_KEEP, GL_KEEP, GL_REPLACE);
   _mesa_PushAttrib(GL_STENCIL_BUFFER_BIT);
   _mesa_StencilFunc(GL_NOTEQUAL, 2, 0x0f);
   _mesa_StencilOp(GL_ZERO, GL_ZERO, GL_ZERO);
   _mesa_PopAttrib();
   card_draw(ctx);
   sprintf(d, "front func %#x zpass %#x, card zpass %#x", ctx->Stencil.Function[0],
           ctx->Stencil.ZPassFunc[0], hw.zpass);
   check(face_is(ctx, 0, GL_EQUAL, 1, 0xff, 0xff, GL_KEEP, GL_KEEP, GL_REPLACE)
         && hw.zpass == GL_REPLACE && hw.func == GL_EQUAL,
         "without the extension: face 0 restored and on the card, as Mesa 6.2 did", d);
   free(ctx);

   if (failures)
      printf("FAILED: %d failure(s)\n", failures);
   else
      printf("PASSED: 0 failure(s)\n");
   return failures ? 1 : 0;
}
