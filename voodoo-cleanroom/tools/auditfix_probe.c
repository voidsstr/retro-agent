/* auditfix_probe.c - drive our OpenGL ICD (LoadLibrary'd by path, so Windows'
 * opengl32 is not involved) through the states the 0.1.93 audit's "auditfix"
 * group is about (ICD 0.1.94, fork retro3dfx-gl branch retro3dfx-093-fixes2):
 *
 *   S1  a constant fill offset glPolygonOffset(0, -600) over GL_TRIANGLES,
 *       GL_LINES and GL_POINTS (RETROGL_ZBIAS: triangles only)
 *   S2  two-sided stencil, culling off: front zpass INCR_WRAP, back DECR_WRAP,
 *       func ALWAYS, no colour or depth writes, over GL_LINES, GL_POINTS and a
 *       front- and a back-facing triangle (points/lines: the front state once)
 *   S3  as S2 under glCullFace(GL_FRONT) (the split's only walk)
 *   S4  glPushAttrib/glPopAttrib of GL_STENCIL_BUFFER_BIT with GL_BACK active,
 *       of the active face, and of GL_ENABLE_BIT (the two-side enable)
 *   S5a GL_SUBTRACT, Arg1 GL_ONE_MINUS_SRC_COLOR; S5b GL_ADD_SIGNED, both
 *       operands ONE_MINUS, RGB_SCALE 2 (no combiner setting: software)
 *   S6  DOOM 3-shaped DOT3 draws (RETROGL_DOT3=vertex, an unpaletted normal
 *       map): unit 0 MODULATE + alpha writes only (drawn), unit 0 REPLACE
 *       (dropped), RGB writes on (dropped), a grey primary colour (drawn, counted)
 *   --forced32: a 16-bit context with one constant fill offset (S7) - run with
 *       GLIDE3EVT_BITS_DEPTH=32 for what FX_GLIDE_BPP=32 makes Glide do
 *
 * Over the EVENT-recording fake glide3x (tools/glide3evt_gen.py, which exports
 * stubevt_mark) the probe only marks the steps in the event log; tools/
 * auditfix_wine.sh reads the log (the bias, stencil op and write mask of every
 * draw, the combine arguments) and C:\retrogl.log. Over a real Glide (no
 * stubevt_mark) it reads the stencil back after S2/S3 and prints CHECK lines -
 * that mode has NOT been run on hardware. S4's CHECK lines are GL state
 * queries and hold in both modes.
 *
 *   auditfix_probe.exe <icd.dll> [--forced32]
 *
 * Public Win32 / WGL / OpenGL 1.2 + ARB_multitexture, ARB_texture_cube_map,
 * ARB_texture_env_combine/dot3, EXT_stencil_two_side names only. */
#include <windows.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef unsigned int GLenum_;
#define P_GL_POINTS               0x0000
#define P_GL_LINES                0x0001
#define P_GL_TRIANGLES            0x0004
#define P_GL_LESS                 0x0201
#define P_GL_NEVER                0x0200
#define P_GL_ALWAYS               0x0207
#define P_GL_DEPTH_TEST           0x0B71
#define P_GL_CULL_FACE            0x0B44
#define P_GL_FRONT                0x0404
#define P_GL_BACK                 0x0405
#define P_GL_STENCIL_TEST         0x0B90
#define P_GL_STENCIL_FUNC         0x0B92
#define P_GL_STENCIL_VALUE_MASK   0x0B93
#define P_GL_STENCIL_FAIL         0x0B94
#define P_GL_STENCIL_PASS_DEPTH_FAIL 0x0B95
#define P_GL_STENCIL_PASS_DEPTH_PASS 0x0B96
#define P_GL_STENCIL_REF          0x0B97
#define P_GL_STENCIL_WRITEMASK    0x0B98
#define P_GL_STENCIL_TWO_SIDE     0x8910
#define P_GL_ACTIVE_STENCIL_FACE  0x8911
#define P_GL_KEEP                 0x1E00
#define P_GL_ZERO                 0x0000
#define P_GL_INVERT               0x150A
#define P_GL_REPLACE              0x1E01
#define P_GL_INCR_WRAP            0x8507
#define P_GL_DECR_WRAP            0x8508
#define P_GL_POLYGON_OFFSET_FILL  0x8037
#define P_GL_MODELVIEW            0x1700
#define P_GL_PROJECTION           0x1701
#define P_GL_VERTEX_ARRAY         0x8074
#define P_GL_TEXTURE_COORD_ARRAY  0x8078
#define P_GL_FLOAT                0x1406
#define P_GL_UNSIGNED_BYTE        0x1401
#define P_GL_RGB                  0x1907
#define P_GL_RGBA                 0x1908
#define P_GL_STENCIL_INDEX        0x1901
#define P_GL_VERSION              0x1F02
#define P_GL_RENDERER             0x1F01
#define P_GL_EXTENSIONS           0x1F03
#define P_GL_TEXTURE_2D           0x0DE1
#define P_GL_TEXTURE_CUBE_MAP     0x8513
#define P_GL_CUBE_POSITIVE_X      0x8515
#define P_GL_TEXTURE0             0x84C0
#define P_GL_TEXTURE1             0x84C1
#define P_GL_TEXTURE_ENV          0x2300
#define P_GL_TEXTURE_ENV_MODE     0x2200
#define P_GL_MODULATE             0x2100
#define P_GL_COMBINE              0x8570
#define P_GL_COMBINE_RGB          0x8571
#define P_GL_COMBINE_ALPHA        0x8572
#define P_GL_RGB_SCALE            0x8573
#define P_GL_SOURCE0_RGB          0x8580
#define P_GL_SOURCE1_RGB          0x8581
#define P_GL_OPERAND0_RGB         0x8590
#define P_GL_OPERAND1_RGB         0x8591
#define P_GL_SUBTRACT             0x84E7
#define P_GL_ADD_SIGNED           0x8574
#define P_GL_DOT3_RGBA            0x86AF
#define P_GL_PRIMARY_COLOR        0x8577
#define P_GL_PREVIOUS             0x8578
#define P_GL_TEXTURE              0x1702
#define P_GL_SRC_COLOR            0x0300
#define P_GL_ONE_MINUS_SRC_COLOR  0x0301
#define P_GL_TEXTURE_MIN_FILTER   0x2801
#define P_GL_TEXTURE_MAG_FILTER   0x2800
#define P_GL_NEAREST              0x2600
#define P_GL_STENCIL_BUFFER_BIT   0x00000400
#define P_GL_ENABLE_BIT           0x00002000
#define P_GL_COLOR_BUFFER_BIT     0x00004000
#define P_GL_DEPTH_BUFFER_BIT     0x00000100

typedef int (WINAPI *PFN_CHOOSE)(HDC, const PIXELFORMATDESCRIPTOR *);
typedef BOOL (WINAPI *PFN_SETPF)(HDC, int, const PIXELFORMATDESCRIPTOR *);
typedef HGLRC (WINAPI *PFN_CREATE)(HDC);
typedef BOOL (WINAPI *PFN_MAKECUR)(HDC, HGLRC);
typedef BOOL (WINAPI *PFN_DELETE)(HGLRC);
typedef void (__cdecl *PFN_MARK)(const char *);

#define GLF(ret, name, args) typedef ret (WINAPI *PFN_##name) args; static PFN_##name p_##name;
GLF(void, glViewport, (int, int, int, int))
GLF(void, glMatrixMode, (GLenum_))
GLF(void, glLoadIdentity, (void))
GLF(void, glOrtho, (double, double, double, double, double, double))
GLF(void, glEnable, (GLenum_))
GLF(void, glDisable, (GLenum_))
GLF(unsigned char, glIsEnabled, (GLenum_))
GLF(void, glDepthFunc, (GLenum_))
GLF(void, glDepthMask, (unsigned char))
GLF(void, glColorMask, (unsigned char, unsigned char, unsigned char, unsigned char))
GLF(void, glColor4f, (float, float, float, float))
GLF(void, glClear, (unsigned))
GLF(void, glClearStencil, (int))
GLF(void, glEnableClientState, (GLenum_))
GLF(void, glDisableClientState, (GLenum_))
GLF(void, glVertexPointer, (int, GLenum_, int, const void *))
GLF(void, glTexCoordPointer, (int, GLenum_, int, const void *))
GLF(void, glDrawArrays, (GLenum_, int, int))
GLF(void, glFinish, (void))
GLF(const unsigned char *, glGetString, (GLenum_))
GLF(void, glGetIntegerv, (GLenum_, int *))
GLF(void, glPolygonOffset, (float, float))
GLF(void, glCullFace, (GLenum_))
GLF(void, glStencilFunc, (GLenum_, int, unsigned))
GLF(void, glStencilOp, (GLenum_, GLenum_, GLenum_))
GLF(void, glStencilMask, (unsigned))
GLF(void, glActiveStencilFaceEXT, (GLenum_))
GLF(void, glPushAttrib, (unsigned))
GLF(void, glPopAttrib, (void))
GLF(void, glActiveTextureARB, (GLenum_))
GLF(void, glClientActiveTextureARB, (GLenum_))
GLF(void, glGenTextures, (int, unsigned *))
GLF(void, glBindTexture, (GLenum_, unsigned))
GLF(void, glTexImage2D, (GLenum_, int, int, int, int, int, GLenum_, GLenum_, const void *))
GLF(void, glTexParameteri, (GLenum_, GLenum_, int))
GLF(void, glTexEnvi, (GLenum_, GLenum_, int))
GLF(void, glReadPixels, (int, int, int, int, GLenum_, GLenum_, void *))

static HMODULE icd;
static PFN_MARK mark;
static int failed;

static void *need(const char *name)
{
   void *p = (void *) GetProcAddress(icd, name);
   if (!p) {
      printf("RESULT {\"error\":\"GetProcAddress %s\"}\n", name);
      failed = 1;
   }
   return p;
}
#define LOAD(name) p_##name = (PFN_##name) need(#name)

static void step(const char *s)
{
   p_glFinish();
   if (mark)
      mark(s);
   printf("STEP %s\n", s);
}

static void check(int ok, const char *name, const char *detail)
{
   printf("CHECK %s %s%s%s\n", ok ? "ok  " : "FAIL", name, detail ? " - " : "", detail ? detail : "");
}

/* the S2/S3 geometry (glOrtho 0..640 x 0..480): two horizontal lines and two
 * points through pixel centres, a counter-clockwise (front) and a clockwise
 * (back) triangle */
static const float lines[] = { 100.5f, 100.5f, 0, 200.5f, 100.5f, 0, 100.5f, 120.5f, 0, 200.5f, 120.5f, 0 };
static const float points[] = { 300.5f, 100.5f, 0, 300.5f, 120.5f, 0 };
static const float tris[] = { 400, 100, 0, 450, 100, 0, 425, 150, 0,      /* CCW: front */
                              500, 100, 0, 525, 150, 0, 550, 100, 0 };    /* CW: back */
static const float tri1[] = { 10, 10, 0, 60, 10, 0, 35, 60, 0 };

static void draw(const float *v, GLenum_ mode, int n)
{
   p_glVertexPointer(3, P_GL_FLOAT, 0, v);
   p_glDrawArrays(mode, 0, n);
}

static int stencil_at(int x, int y)
{
   unsigned char s = 0;
   p_glReadPixels(x, y, 1, 1, P_GL_STENCIL_INDEX, P_GL_UNSIGNED_BYTE, &s);
   return s;
}

static void two_sided(int cull_front)
{
   p_glClearStencil(0x80);
   p_glClear(P_GL_STENCIL_BUFFER_BIT);
   p_glEnable(P_GL_STENCIL_TEST);
   p_glEnable(P_GL_STENCIL_TWO_SIDE);
   p_glActiveStencilFaceEXT(P_GL_BACK);
   p_glStencilFunc(P_GL_ALWAYS, 0, ~0u);
   p_glStencilOp(P_GL_KEEP, P_GL_KEEP, P_GL_DECR_WRAP);
   p_glStencilMask(~0u);
   p_glActiveStencilFaceEXT(P_GL_FRONT);
   p_glStencilFunc(P_GL_ALWAYS, 0, ~0u);
   p_glStencilOp(P_GL_KEEP, P_GL_KEEP, P_GL_INCR_WRAP);
   p_glStencilMask(~0u);
   p_glColorMask(0, 0, 0, 0);
   p_glDepthMask(0);
   p_glDisable(P_GL_DEPTH_TEST);
   if (cull_front) {
      p_glEnable(P_GL_CULL_FACE);
      p_glCullFace(P_GL_FRONT);
   }
   else
      p_glDisable(P_GL_CULL_FACE);
   step(cull_front ? "S3 two-sided, GL_FRONT culled" : "S2 two-sided, culling off");
   draw(lines, P_GL_LINES, 4);
   draw(points, P_GL_POINTS, 2);
   draw(tris, P_GL_TRIANGLES, 6);
   step(cull_front ? "S3 end" : "S2 end");
   if (!mark) {   /* a real board: read the stencil back */
      char d[96];
      int l = stencil_at(150, 100), p = stencil_at(300, 100), f = stencil_at(425, 115),
          b = stencil_at(525, 115);
      sprintf(d, "line %#x point %#x front tri %#x back tri %#x", l, p, f, b);
      check(l == 0x81 && p == 0x81, cull_front ? "S3 lines/points +1 (front state)"
                                                : "S2 lines/points +1 (front state once)", d);
      check(f == (cull_front ? 0x80 : 0x81) && b == 0x7f, cull_front ? "S3 triangles"
                                                                       : "S2 triangles", d);
   }
   p_glDisable(P_GL_CULL_FACE);
   p_glDisable(P_GL_STENCIL_TWO_SIDE);
   p_glDisable(P_GL_STENCIL_TEST);
   p_glColorMask(1, 1, 1, 1);
   p_glDepthMask(1);
}

static void face(GLenum_ which, GLenum_ func, int ref, unsigned vm, unsigned wm, GLenum_ f,
                 GLenum_ zf, GLenum_ zp)
{
   p_glActiveStencilFaceEXT(which);
   p_glStencilFunc(func, ref, vm);
   p_glStencilMask(wm);
   p_glStencilOp(f, zf, zp);
}

static int face_is(GLenum_ which, GLenum_ func, int ref, unsigned vm, unsigned wm, GLenum_ f,
                   GLenum_ zf, GLenum_ zp, char *d)
{
   int v[7];
   p_glActiveStencilFaceEXT(which);
   p_glGetIntegerv(P_GL_STENCIL_FUNC, &v[0]);
   p_glGetIntegerv(P_GL_STENCIL_REF, &v[1]);
   p_glGetIntegerv(P_GL_STENCIL_VALUE_MASK, &v[2]);
   p_glGetIntegerv(P_GL_STENCIL_WRITEMASK, &v[3]);
   p_glGetIntegerv(P_GL_STENCIL_FAIL, &v[4]);
   p_glGetIntegerv(P_GL_STENCIL_PASS_DEPTH_FAIL, &v[5]);
   p_glGetIntegerv(P_GL_STENCIL_PASS_DEPTH_PASS, &v[6]);
   sprintf(d, "func %#x ref %d vmask %#x wmask %#x ops %#x,%#x,%#x", v[0], v[1], v[2] & 0xff,
           v[3] & 0xff, v[4], v[5], v[6]);
   return (GLenum_) v[0] == func && v[1] == ref && (unsigned) (v[2] & 0xff) == (vm & 0xff)
       && (unsigned) (v[3] & 0xff) == (wm & 0xff) && (GLenum_) v[4] == f && (GLenum_) v[5] == zf
       && (GLenum_) v[6] == zp;
}

static void popattrib(void)
{
   char d[160];
   int v;
   step("S4 glPopAttrib");
   p_glEnable(P_GL_STENCIL_TWO_SIDE);
   face(P_GL_FRONT, P_GL_ALWAYS, 3, 0x0f, 0xff, P_GL_KEEP, P_GL_KEEP, P_GL_INCR_WRAP);
   face(P_GL_BACK, P_GL_NEVER, 5, 0xf0, 0x7f, P_GL_ZERO, P_GL_INVERT, P_GL_DECR_WRAP);
   p_glPushAttrib(P_GL_STENCIL_BUFFER_BIT);
   face(P_GL_FRONT, P_GL_LESS, 9, 0x33, 0x11, P_GL_REPLACE, P_GL_REPLACE, P_GL_REPLACE);
   face(P_GL_BACK, P_GL_ALWAYS, 7, 0x44, 0x22, P_GL_KEEP, P_GL_KEEP, P_GL_ZERO);
   p_glDisable(P_GL_STENCIL_TWO_SIDE);
   p_glPopAttrib();                    /* GL_BACK active, as in the audit */
   v = p_glIsEnabled(P_GL_STENCIL_TWO_SIDE);
   sprintf(d, "two-side %d", v);
   check(v == 1, "S4 GL_STENCIL_BUFFER_BIT pop restores the two-side enable", d);
   check(face_is(P_GL_BACK, P_GL_NEVER, 5, 0xf0, 0x7f, P_GL_ZERO, P_GL_INVERT, P_GL_DECR_WRAP, d),
         "S4 GL_STENCIL_BUFFER_BIT pop restores the BACK face", d);
   check(face_is(P_GL_FRONT, P_GL_ALWAYS, 3, 0x0f, 0xff, P_GL_KEEP, P_GL_KEEP, P_GL_INCR_WRAP, d),
         "S4 GL_STENCIL_BUFFER_BIT pop restores the FRONT face", d);
   p_glActiveStencilFaceEXT(P_GL_FRONT);
   p_glPushAttrib(P_GL_STENCIL_BUFFER_BIT);
   p_glActiveStencilFaceEXT(P_GL_BACK);
   p_glPopAttrib();
   p_glGetIntegerv(P_GL_ACTIVE_STENCIL_FACE, &v);
   sprintf(d, "active %#x", v);
   check((GLenum_) v == P_GL_FRONT, "S4 GL_STENCIL_BUFFER_BIT pop restores the active face", d);
   p_glEnable(P_GL_STENCIL_TWO_SIDE);
   p_glPushAttrib(P_GL_ENABLE_BIT);
   p_glDisable(P_GL_STENCIL_TWO_SIDE);
   p_glPopAttrib();
   v = p_glIsEnabled(P_GL_STENCIL_TWO_SIDE);
   sprintf(d, "two-side %d", v);
   check(v == 1, "S4 GL_ENABLE_BIT pop restores the two-side enable", d);
   p_glDisable(P_GL_STENCIL_TWO_SIDE);
   face(P_GL_BACK, P_GL_ALWAYS, 0, 0xff, 0xff, P_GL_KEEP, P_GL_KEEP, P_GL_KEEP);
   face(P_GL_FRONT, P_GL_ALWAYS, 0, 0xff, 0xff, P_GL_KEEP, P_GL_KEEP, P_GL_KEEP);
   step("S4 end");
}

static unsigned tex2d(const unsigned char *rgba)
{
   unsigned t;
   p_glGenTextures(1, &t);
   p_glBindTexture(P_GL_TEXTURE_2D, t);
   p_glTexParameteri(P_GL_TEXTURE_2D, P_GL_TEXTURE_MIN_FILTER, P_GL_NEAREST);
   p_glTexParameteri(P_GL_TEXTURE_2D, P_GL_TEXTURE_MAG_FILTER, P_GL_NEAREST);
   p_glTexImage2D(P_GL_TEXTURE_2D, 0, P_GL_RGBA, 2, 2, 0, P_GL_RGBA, P_GL_UNSIGNED_BYTE, rgba);
   return t;
}

static void combine(void)
{
   static const unsigned char texel[16] = { 204, 204, 204, 255, 204, 204, 204, 255,
                                            204, 204, 204, 255, 204, 204, 204, 255 };
   static const float st[] = { 0, 0, 1, 0, 0.5f, 1 };
   p_glActiveTextureARB(P_GL_TEXTURE0);
   tex2d(texel);
   p_glEnable(P_GL_TEXTURE_2D);
   p_glClientActiveTextureARB(P_GL_TEXTURE0);
   p_glEnableClientState(P_GL_TEXTURE_COORD_ARRAY);
   p_glTexCoordPointer(2, P_GL_FLOAT, 0, st);
   p_glTexEnvi(P_GL_TEXTURE_ENV, P_GL_TEXTURE_ENV_MODE, P_GL_COMBINE);
   p_glTexEnvi(P_GL_TEXTURE_ENV, P_GL_COMBINE_RGB, P_GL_SUBTRACT);
   p_glTexEnvi(P_GL_TEXTURE_ENV, P_GL_SOURCE0_RGB, P_GL_TEXTURE);
   p_glTexEnvi(P_GL_TEXTURE_ENV, P_GL_SOURCE1_RGB, P_GL_PRIMARY_COLOR);
   p_glTexEnvi(P_GL_TEXTURE_ENV, P_GL_OPERAND0_RGB, P_GL_SRC_COLOR);
   p_glTexEnvi(P_GL_TEXTURE_ENV, P_GL_OPERAND1_RGB, P_GL_ONE_MINUS_SRC_COLOR);
   p_glTexEnvi(P_GL_TEXTURE_ENV, P_GL_RGB_SCALE, 1);
   p_glColor4f(0.3f, 0.3f, 0.3f, 1.0f);
   step("S5a SUBTRACT, Arg1 ONE_MINUS_SRC_COLOR");
   draw(tri1, P_GL_TRIANGLES, 3);
   step("S5a end");
   p_glTexEnvi(P_GL_TEXTURE_ENV, P_GL_COMBINE_RGB, P_GL_ADD_SIGNED);
   p_glTexEnvi(P_GL_TEXTURE_ENV, P_GL_OPERAND0_RGB, P_GL_ONE_MINUS_SRC_COLOR);
   p_glTexEnvi(P_GL_TEXTURE_ENV, P_GL_RGB_SCALE, 2);
   step("S5b ADD_SIGNED, both ONE_MINUS, scale 2");
   draw(tri1, P_GL_TRIANGLES, 3);
   step("S5b end");
   p_glTexEnvi(P_GL_TEXTURE_ENV, P_GL_RGB_SCALE, 1);
   p_glTexEnvi(P_GL_TEXTURE_ENV, P_GL_TEXTURE_ENV_MODE, P_GL_MODULATE);
   p_glDisable(P_GL_TEXTURE_2D);
   p_glDisableClientState(P_GL_TEXTURE_COORD_ARRAY);
   p_glColor4f(1, 1, 1, 1);
}

static void dot3(void)
{
   static const unsigned char flat[16] = { 128, 128, 255, 255, 128, 128, 255, 255,
                                           128, 128, 255, 255, 128, 128, 255, 255 };
   static const unsigned char face1[3] = { 128, 128, 255 };
   static const float st[] = { 0, 0, 1, 0, 0.5f, 1 };
   static const float L[] = { 0.1f, 0.2f, 1.0f, -0.1f, 0.2f, 1.0f, 0.0f, -0.2f, 1.0f };
   unsigned cube;
   int i;
   p_glActiveTextureARB(P_GL_TEXTURE0);
   tex2d(flat);                               /* unpaletted: the per-vertex term alone */
   p_glEnable(P_GL_TEXTURE_2D);
   p_glTexEnvi(P_GL_TEXTURE_ENV, P_GL_TEXTURE_ENV_MODE, P_GL_MODULATE);
   p_glClientActiveTextureARB(P_GL_TEXTURE0);
   p_glEnableClientState(P_GL_TEXTURE_COORD_ARRAY);
   p_glTexCoordPointer(2, P_GL_FLOAT, 0, st);
   p_glActiveTextureARB(P_GL_TEXTURE1);
   p_glGenTextures(1, &cube);
   p_glBindTexture(P_GL_TEXTURE_CUBE_MAP, cube);
   p_glTexParameteri(P_GL_TEXTURE_CUBE_MAP, P_GL_TEXTURE_MIN_FILTER, P_GL_NEAREST);
   p_glTexParameteri(P_GL_TEXTURE_CUBE_MAP, P_GL_TEXTURE_MAG_FILTER, P_GL_NEAREST);
   for (i = 0; i < 6; i++)
      p_glTexImage2D(P_GL_CUBE_POSITIVE_X + i, 0, P_GL_RGB, 1, 1, 0, P_GL_RGB, P_GL_UNSIGNED_BYTE, face1);
   p_glEnable(P_GL_TEXTURE_CUBE_MAP);
   p_glTexEnvi(P_GL_TEXTURE_ENV, P_GL_TEXTURE_ENV_MODE, P_GL_COMBINE);
   p_glTexEnvi(P_GL_TEXTURE_ENV, P_GL_COMBINE_RGB, P_GL_DOT3_RGBA);
   p_glTexEnvi(P_GL_TEXTURE_ENV, P_GL_SOURCE0_RGB, P_GL_TEXTURE);
   p_glTexEnvi(P_GL_TEXTURE_ENV, P_GL_SOURCE1_RGB, P_GL_PREVIOUS);
   p_glTexEnvi(P_GL_TEXTURE_ENV, P_GL_OPERAND0_RGB, P_GL_SRC_COLOR);
   p_glTexEnvi(P_GL_TEXTURE_ENV, P_GL_OPERAND1_RGB, P_GL_SRC_COLOR);
   p_glClientActiveTextureARB(P_GL_TEXTURE1);
   p_glEnableClientState(P_GL_TEXTURE_COORD_ARRAY);
   p_glTexCoordPointer(3, P_GL_FLOAT, 0, L);
   p_glActiveTextureARB(P_GL_TEXTURE0);
   p_glColor4f(1, 1, 1, 1);
   p_glColorMask(0, 0, 0, 1);                 /* DOOM 3: alpha only */
   step("S6a DOT3, unit 0 MODULATE, alpha writes only (drawn)");
   draw(tri1, P_GL_TRIANGLES, 3);
   p_glTexEnvi(P_GL_TEXTURE_ENV, P_GL_TEXTURE_ENV_MODE, P_GL_REPLACE);
   step("S6b DOT3, unit 0 REPLACE (dropped)");
   draw(tri1, P_GL_TRIANGLES, 3);
   p_glTexEnvi(P_GL_TEXTURE_ENV, P_GL_TEXTURE_ENV_MODE, P_GL_MODULATE);
   p_glColorMask(1, 1, 1, 1);
   step("S6c DOT3, RGB writes on (dropped)");
   draw(tri1, P_GL_TRIANGLES, 3);
   p_glColorMask(0, 0, 0, 1);
   p_glColor4f(0.5f, 0.5f, 0.5f, 1);
   step("S6d DOT3, a grey primary colour (drawn, counted)");
   draw(tri1, P_GL_TRIANGLES, 3);
   step("S6 end");
   p_glColor4f(1, 1, 1, 1);
   p_glColorMask(1, 1, 1, 1);
   p_glActiveTextureARB(P_GL_TEXTURE1);
   p_glDisable(P_GL_TEXTURE_CUBE_MAP);
   p_glTexEnvi(P_GL_TEXTURE_ENV, P_GL_TEXTURE_ENV_MODE, P_GL_MODULATE);
   p_glClientActiveTextureARB(P_GL_TEXTURE1);
   p_glDisableClientState(P_GL_TEXTURE_COORD_ARRAY);
   p_glActiveTextureARB(P_GL_TEXTURE0);
   p_glDisable(P_GL_TEXTURE_2D);
   p_glClientActiveTextureARB(P_GL_TEXTURE0);
   p_glDisableClientState(P_GL_TEXTURE_COORD_ARRAY);
}

static void zbias(const char *name)
{
   p_glEnable(P_GL_DEPTH_TEST);
   p_glDepthFunc(P_GL_LESS);
   p_glEnable(P_GL_POLYGON_OFFSET_FILL);
   p_glPolygonOffset(0.0f, -600.0f);
   step(name);
   draw(tri1, P_GL_TRIANGLES, 3);
   draw(lines, P_GL_LINES, 4);
   draw(points, P_GL_POINTS, 2);
   draw(tri1, P_GL_TRIANGLES, 3);
   step("S1 end");
   p_glDisable(P_GL_POLYGON_OFFSET_FILL);
   p_glDisable(P_GL_DEPTH_TEST);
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
   HGLRC ctx;
   HMODULE rec;
   int n, f32;

   if (argc < 2) {
      fprintf(stderr, "usage: %s icd.dll [--forced32]\n", argv[0]);
      return 2;
   }
   f32 = argc > 2 && strcmp(argv[2], "--forced32") == 0;
   icd = LoadLibraryA(argv[1]);
   if (!icd) {
      printf("RESULT {\"error\":\"LoadLibrary %lu\"}\n", GetLastError());
      return 1;
   }
   rec = GetModuleHandleA("glide3x.dll");
   mark = rec ? (PFN_MARK) GetProcAddress(rec, "stubevt_mark") : NULL;
   choose = (PFN_CHOOSE) need("wglChoosePixelFormat");
   setpf = (PFN_SETPF) need("wglSetPixelFormat");
   create = (PFN_CREATE) need("wglCreateContext");
   makecur = (PFN_MAKECUR) need("wglMakeCurrent");
   del = (PFN_DELETE) need("wglDeleteContext");
   LOAD(glViewport); LOAD(glMatrixMode); LOAD(glLoadIdentity); LOAD(glOrtho); LOAD(glEnable);
   LOAD(glDisable); LOAD(glIsEnabled); LOAD(glDepthFunc); LOAD(glDepthMask); LOAD(glColorMask);
   LOAD(glColor4f); LOAD(glClear); LOAD(glClearStencil); LOAD(glEnableClientState);
   LOAD(glDisableClientState); LOAD(glVertexPointer); LOAD(glTexCoordPointer); LOAD(glDrawArrays);
   LOAD(glFinish); LOAD(glGetString); LOAD(glGetIntegerv); LOAD(glPolygonOffset); LOAD(glCullFace);
   LOAD(glStencilFunc); LOAD(glStencilOp); LOAD(glStencilMask); LOAD(glActiveStencilFaceEXT);
   LOAD(glPushAttrib); LOAD(glPopAttrib); LOAD(glActiveTextureARB); LOAD(glClientActiveTextureARB);
   LOAD(glGenTextures); LOAD(glBindTexture); LOAD(glTexImage2D); LOAD(glTexParameteri);
   LOAD(glTexEnvi); LOAD(glReadPixels);
   if (failed)
      return 1;

   memset(&wc, 0, sizeof(wc));
   wc.lpfnWndProc = DefWindowProcA;
   wc.hInstance = GetModuleHandleA(NULL);
   wc.lpszClassName = "auditfix";
   RegisterClassA(&wc);
   w = CreateWindowA("auditfix", "auditfix", WS_OVERLAPPEDWINDOW | WS_VISIBLE, 0, 0, 640, 480,
                     NULL, NULL, wc.hInstance, NULL);
   dc = GetDC(w);
   memset(&pfd, 0, sizeof(pfd));
   pfd.nSize = sizeof(pfd);
   pfd.nVersion = 1;
   pfd.dwFlags = PFD_DRAW_TO_WINDOW | PFD_SUPPORT_OPENGL | PFD_DOUBLEBUFFER;
   pfd.iPixelType = PFD_TYPE_RGBA;
   pfd.cColorBits = f32 ? 16 : 32;
   pfd.cDepthBits = f32 ? 16 : 24;
   pfd.cStencilBits = f32 ? 0 : 8;
   pfd.iLayerType = PFD_MAIN_PLANE;
   n = choose(dc, &pfd);
   if (n <= 0 || !setpf(dc, n, &pfd)) {
      printf("RESULT {\"error\":\"pixel format %d\"}\n", n);
      return 1;
   }
   ctx = create(dc);
   if (!ctx || !makecur(dc, ctx)) {
      printf("RESULT {\"error\":\"context\"}\n");
      return 1;
   }
   printf("ICD %s | %s | %s | %s\n", (const char *) p_glGetString(P_GL_VERSION),
          (const char *) p_glGetString(P_GL_RENDERER), f32 ? "--forced32 (16-bit context)" : "32-bit",
          mark ? "event recorder" : "a real Glide: stencil read back");
   p_glViewport(0, 0, 640, 480);
   p_glMatrixMode(P_GL_PROJECTION);
   p_glLoadIdentity();
   p_glOrtho(0, 640, 0, 480, -1, 1);
   p_glMatrixMode(P_GL_MODELVIEW);
   p_glLoadIdentity();
   p_glEnableClientState(P_GL_VERTEX_ARRAY);
   if (f32) {
      zbias("S7 a constant fill offset in a 16-bit context");
   }
   else {
      const char *ext = (const char *) p_glGetString(P_GL_EXTENSIONS);
      int two = ext && strstr(ext, "GL_EXT_stencil_two_side") != NULL;
      int d3 = ext && strstr(ext, "GL_ARB_texture_env_dot3") && strstr(ext, "GL_ARB_texture_cube_map");
      printf("EXT stencil_two_side=%d dot3+cube=%d\n", two, d3 ? 1 : 0);
      zbias("S1 a constant fill offset over triangles, lines, points");
      if (two) {
         two_sided(0);
         two_sided(1);
         popattrib();
      }
      else
         printf("RESULT {\"error\":\"no GL_EXT_stencil_two_side - run with RETROGL_EMULATE=all\"}\n");
      combine();
      if (d3)
         dot3();
      else
         printf("RESULT {\"error\":\"no DOT3/cube map - run with RETROGL_EMULATE=all\"}\n");
   }
   p_glFinish();
   makecur(NULL, NULL);
   del(ctx);
   printf("DONE\n");
   return 0;
}
