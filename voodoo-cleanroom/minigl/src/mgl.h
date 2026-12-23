/* SPDX-License-Identifier: MIT */
/*
 * mgl.h - THE contract between mglx's modules (plan section 9.1). WP0.
 * Part of mglx (voodoo-cleanroom/minigl), MIT licence: see ../README.md.
 *
 * Every struct, constant and prototype two modules share is here, so that the work
 * packages can be written at the same time and still link:
 *   WP3  wgl.c window.c                 WP4  state.c matrix.c ident.c combine.c
 *   WP5  vtx.c xform.c clip.c emit_api.c WP6  tex.c texconv.c texmem.c
 *   WP7  lfb.c                          WP8  emit_pkt.c emit_x87.S
 *   WP0  dll.c log.c mem.c, this file, mgl_glide.h, mgl_transport.h, and the generated
 *        out/stubs.c (gen_exports.py)
 * Which file implements each exported name is ../exports.txt. After WP0 one owner reviews
 * every change to this file; a module that needs a new shared field or function asks for it
 * rather than declaring it in its own .c file.
 *
 * Interfaces inside ONE work package (tex.c with texconv.c and texmem.c; emit_pkt.c with
 * emit_x87.S) are that package's own business: they go in its own header, src/mgl_tex.h
 * (WP6) or src/mgl_pkt.h (WP8), which includes this file, is included only by that
 * package's files and their host tests, and declares its functions in @owner blocks of the
 * same form as the ones below, closed by an @end marker: gen_exports.py reads every
 * src/mgl_*.h, and a PARTIAL build gets a loud fallback for each such function whose file
 * was not built. Whatever another package reads or calls belongs in this file instead.
 *
 * Rules every module follows:
 *  - One context at a time, on one thread. The GL entry points work on mgl_cur.
 *  - A module writes only its own block of MglCtx (the owner is named on each block) and
 *    reads any block. What only its owner reads may live in the owner's file statics,
 *    reset by its init function (vid_restart unloads the DLL, so statics also start fresh
 *    at every load).
 *  - Where a choice waits on an observation of 3dfx's MiniGL (plan section 8.2), implement
 *    the GL 1.1 rule and mark it  until observed: Qn  so that the observation replaces it
 *    in one place.
 *  - No C runtime: use mgl_alloc/mgl_free and the mgl_str* helpers below; gcc's implicit
 *    memcpy/memset/memmove/memcmp come from mem.c. No stack frame over 2 KB (the build
 *    fails), so large buffers live in the context, in statics or on the heap. MglCtx itself
 *    is never on the stack.
 *  - Pure modules (ident.c combine.c xform.c clip.c texconv.c texmem.c, and emit_pkt.c's
 *    core) include only this file, make no Win32 and no Glide calls, and compile on the
 *    host: tests/native/test_minigl_*.c includes them (cc -std=c11 -Wall). They may log
 *    through mgl_log/mgl_unsupported and use mgl_sw, mgl_stats and mgl_version: a host
 *    test supplies those by including log.c (which compiles on the host) or its own copies.
 *  - Files that call Win32 define MGL_WIN32_GLUE before including this file; it then
 *    includes <windows.h> and declares the wgl entry points with Win32 types. windows.h
 *    makes near, far, IN, OUT and OPTIONAL empty macros: never use them as names.
 *  - Nothing writes a log line per frame (plan section 4.12): one-time lines and counters.
 */
#ifndef MGL_H
#define MGL_H

#ifdef MGL_WIN32_GLUE
#  ifndef _GDI32_
#    define _GDI32_      /* <wingdi.h>'s wgl* declarations without dllimport: mglx defines them */
#  endif
#  ifndef WIN32_LEAN_AND_MEAN
#    define WIN32_LEAN_AND_MEAN
#  endif
#  ifndef NOMINMAX
#    define NOMINMAX
#  endif
#  include <windows.h>
#endif

#include <stddef.h>
#include <stdarg.h>
#include "mgl_glide.h"
#include "mgl_transport.h"

/* the calling convention of every GL and wgl entry point (stdcall, decorated name@N) */
#if defined(_WIN32)
#  define MGLAPI __attribute__((__stdcall__))
#else
#  define MGLAPI
#endif
#define MGL_PRINTF(f, a) __attribute__((__format__(__printf__, f, a)))

/* ======================================================================================
 * OpenGL 1.1 types and the values mglx uses. Ours, from the GL 1.1 specification; the
 * value test compares every GL_ name here with mingw's GL/gl.h and GL/glext.h. Never
 * include <GL/gl.h> in mglx: it declares the entry points mglx defines.
 * ====================================================================================== */
typedef unsigned int   GLenum;
typedef unsigned char  GLboolean;
typedef unsigned int   GLbitfield;
typedef void           GLvoid;
typedef signed char    GLbyte;
typedef short          GLshort;
typedef int            GLint;
typedef unsigned char  GLubyte;
typedef unsigned short GLushort;
typedef unsigned int   GLuint;
typedef int            GLsizei;
typedef float          GLfloat;
typedef float          GLclampf;
typedef double         GLdouble;
typedef double         GLclampd;

#define GL_FALSE 0
#define GL_TRUE  1

/* primitives (glBegin) */
#define GL_POINTS         0x0000
#define GL_LINES          0x0001
#define GL_LINE_LOOP      0x0002
#define GL_LINE_STRIP     0x0003
#define GL_TRIANGLES      0x0004
#define GL_TRIANGLE_STRIP 0x0005
#define GL_TRIANGLE_FAN   0x0006
#define GL_QUADS          0x0007
#define GL_QUAD_STRIP     0x0008
#define GL_POLYGON        0x0009

/* errors */
#define GL_NO_ERROR          0
#define GL_INVALID_ENUM      0x0500
#define GL_INVALID_VALUE     0x0501
#define GL_INVALID_OPERATION 0x0502
#define GL_STACK_OVERFLOW    0x0503
#define GL_STACK_UNDERFLOW   0x0504
#define GL_OUT_OF_MEMORY     0x0505

/* comparisons (glDepthFunc, glAlphaFunc) */
#define GL_NEVER    0x0200
#define GL_LESS     0x0201
#define GL_EQUAL    0x0202
#define GL_LEQUAL   0x0203
#define GL_GREATER  0x0204
#define GL_NOTEQUAL 0x0205
#define GL_GEQUAL   0x0206
#define GL_ALWAYS   0x0207

/* blend factors */
#define GL_ZERO                0
#define GL_ONE                 1
#define GL_SRC_COLOR           0x0300
#define GL_ONE_MINUS_SRC_COLOR 0x0301
#define GL_SRC_ALPHA           0x0302
#define GL_ONE_MINUS_SRC_ALPHA 0x0303
#define GL_DST_ALPHA           0x0304
#define GL_ONE_MINUS_DST_ALPHA 0x0305
#define GL_DST_COLOR           0x0306
#define GL_ONE_MINUS_DST_COLOR 0x0307
#define GL_SRC_ALPHA_SATURATE  0x0308

/* buffers and faces */
#define GL_NONE           0
#define GL_FRONT_LEFT     0x0400
#define GL_FRONT_RIGHT    0x0401
#define GL_BACK_LEFT      0x0402
#define GL_BACK_RIGHT     0x0403
#define GL_FRONT          0x0404
#define GL_BACK           0x0405
#define GL_LEFT           0x0406
#define GL_RIGHT          0x0407
#define GL_FRONT_AND_BACK 0x0408
#define GL_AUX0           0x0409
#define GL_CW             0x0900
#define GL_CCW            0x0901

/* glClear */
#define GL_DEPTH_BUFFER_BIT   0x00000100
#define GL_ACCUM_BUFFER_BIT   0x00000200
#define GL_STENCIL_BUFFER_BIT 0x00000400
#define GL_COLOR_BUFFER_BIT   0x00004000

/* capabilities (glEnable / glDisable) */
#define GL_POINT_SMOOTH          0x0B10
#define GL_LINE_SMOOTH           0x0B20
#define GL_LINE_STIPPLE          0x0B24
#define GL_POLYGON_SMOOTH        0x0B41
#define GL_POLYGON_STIPPLE       0x0B42
#define GL_CULL_FACE             0x0B44
#define GL_LIGHTING              0x0B50
#define GL_COLOR_MATERIAL        0x0B57
#define GL_FOG                   0x0B60
#define GL_DEPTH_TEST            0x0B71
#define GL_STENCIL_TEST          0x0B90
#define GL_NORMALIZE             0x0BA1
#define GL_ALPHA_TEST            0x0BC0
#define GL_DITHER                0x0BD0
#define GL_BLEND                 0x0BE2
#define GL_LOGIC_OP              0x0BF1
#define GL_SCISSOR_TEST          0x0C11
#define GL_TEXTURE_GEN_S         0x0C60
#define GL_TEXTURE_GEN_T         0x0C61
#define GL_TEXTURE_1D            0x0DE0
#define GL_TEXTURE_2D            0x0DE1
#define GL_POLYGON_OFFSET_FILL   0x8037
#define GL_VERTEX_ARRAY          0x8074
#define GL_COLOR_ARRAY           0x8076
#define GL_TEXTURE_COORD_ARRAY   0x8078
#define GL_SHARED_TEXTURE_PALETTE_EXT 0x81FB   /* accepted; no Glide call (plan section 4.6) */

/* glGet* */
#define GL_CURRENT_COLOR         0x0B00
#define GL_DEPTH_RANGE           0x0B70
#define GL_MATRIX_MODE           0x0BA0
#define GL_VIEWPORT              0x0BA2
#define GL_MODELVIEW_MATRIX      0x0BA6
#define GL_PROJECTION_MATRIX     0x0BA7
#define GL_TEXTURE_MATRIX        0x0BA8
#define GL_SCISSOR_BOX           0x0C10
#define GL_COLOR_CLEAR_VALUE     0x0C22
#define GL_UNPACK_ALIGNMENT      0x0CF5
#define GL_PACK_ALIGNMENT        0x0D05
#define GL_MAX_TEXTURE_SIZE      0x0D33

/* glHint */
#define GL_PERSPECTIVE_CORRECTION_HINT 0x0C50
#define GL_DONT_CARE 0x1100
#define GL_FASTEST   0x1101
#define GL_NICEST    0x1102

/* glGetString */
#define GL_VENDOR     0x1F00
#define GL_RENDERER   0x1F01
#define GL_VERSION    0x1F02
#define GL_EXTENSIONS 0x1F03

/* matrices */
#define GL_MODELVIEW  0x1700
#define GL_PROJECTION 0x1701
#define GL_TEXTURE    0x1702

/* shading and polygon mode */
#define GL_FLAT   0x1D00
#define GL_SMOOTH 0x1D01
#define GL_POINT  0x1B00
#define GL_LINE   0x1B01
#define GL_FILL   0x1B02

/* pixel data: types and formats */
#define GL_BYTE           0x1400
#define GL_UNSIGNED_BYTE  0x1401
#define GL_SHORT          0x1402
#define GL_UNSIGNED_SHORT 0x1403
#define GL_INT            0x1404
#define GL_UNSIGNED_INT   0x1405
#define GL_FLOAT          0x1406
#define GL_COLOR_INDEX       0x1900
#define GL_STENCIL_INDEX     0x1901
#define GL_DEPTH_COMPONENT   0x1902
#define GL_RED               0x1903
#define GL_GREEN             0x1904
#define GL_BLUE              0x1905
#define GL_ALPHA             0x1906
#define GL_RGB               0x1907
#define GL_RGBA              0x1908
#define GL_LUMINANCE         0x1909
#define GL_LUMINANCE_ALPHA   0x190A
/* internal formats (glTexImage2D also takes 1, 2, 3 and 4) */
#define GL_R3_G3_B2           0x2A10
#define GL_ALPHA4             0x803B
#define GL_ALPHA8             0x803C
#define GL_LUMINANCE4         0x803F
#define GL_LUMINANCE8         0x8040
#define GL_LUMINANCE4_ALPHA4  0x8043
#define GL_LUMINANCE8_ALPHA8  0x8045
#define GL_INTENSITY          0x8049
#define GL_INTENSITY4         0x804A
#define GL_INTENSITY8         0x804B
#define GL_RGB4               0x804F
#define GL_RGB5               0x8050
#define GL_RGB8               0x8051
#define GL_RGBA2              0x8055
#define GL_RGBA4              0x8056
#define GL_RGB5_A1            0x8057
#define GL_RGBA8              0x8058
#define GL_COLOR_INDEX8_EXT   0x80E5   /* Quake II's paletted uploads (plan section 4.9). An
                                          SDK without the EXT token makes Q2 pass
                                          GL_COLOR_INDEX instead: accept both */

/* texturing */
#define GL_TEXTURE_ENV_MODE   0x2200
#define GL_TEXTURE_ENV_COLOR  0x2201
#define GL_TEXTURE_ENV        0x2300
#define GL_MODULATE           0x2100
#define GL_DECAL              0x2101
#define GL_ADD                0x0104
#define GL_REPLACE            0x1E01
#define GL_NEAREST                0x2600
#define GL_LINEAR                 0x2601
#define GL_NEAREST_MIPMAP_NEAREST 0x2700
#define GL_LINEAR_MIPMAP_NEAREST  0x2701
#define GL_NEAREST_MIPMAP_LINEAR  0x2702
#define GL_LINEAR_MIPMAP_LINEAR   0x2703
#define GL_TEXTURE_MAG_FILTER     0x2800
#define GL_TEXTURE_MIN_FILTER     0x2801
#define GL_TEXTURE_WRAP_S         0x2802
#define GL_TEXTURE_WRAP_T         0x2803
#define GL_CLAMP                  0x2900
#define GL_REPEAT                 0x2901
#define GL_TEXTURE_PRIORITY       0x8066

/* GL_SGIS_multitexture: the values Quake II and GLQuake pass (Q2's qgl.h), which are not
 * the later registry values for the same names */
#define GL_TEXTURE0_SGIS 0x835E
#define GL_TEXTURE1_SGIS 0x835F

/* ======================================================================================
 * The GL entry points mglx implements in milestone 1, with GL 1.1's parameter types. The
 * owner of each is ../exports.txt. The value test checks every declaration's stack pop
 * against exports.txt; a definition with other types does not compile.
 * ====================================================================================== */

/* dll.c (WP0) */
int MGLAPI DllInitialize(void *hinst, FxU32 reason, void *reserved);  /* returns TRUE, logs */

/* state.c (WP4) */
void MGLAPI glAlphaFunc(GLenum func, GLclampf ref);
void MGLAPI glBlendFunc(GLenum sfactor, GLenum dfactor);
void MGLAPI glCullFace(GLenum mode);
void MGLAPI glDepthFunc(GLenum func);
void MGLAPI glDepthMask(GLboolean flag);
void MGLAPI glDisable(GLenum cap);
void MGLAPI glEnable(GLenum cap);
GLenum MGLAPI glGetError(void);                  /* always GL_NO_ERROR: errors are logged (4.2) */
void MGLAPI glPolygonMode(GLenum face, GLenum mode);
void MGLAPI glScissor(GLint x, GLint y, GLsizei width, GLsizei height);
void MGLAPI glShadeModel(GLenum mode);
void MGLAPI glTexEnvf(GLenum target, GLenum pname, GLfloat param);

/* matrix.c (WP4) */
void MGLAPI glMatrixMode(GLenum mode);
void MGLAPI glLoadIdentity(void);
void MGLAPI glLoadMatrixf(const GLfloat *m);
void MGLAPI glPushMatrix(void);
void MGLAPI glPopMatrix(void);
void MGLAPI glRotatef(GLfloat angle, GLfloat x, GLfloat y, GLfloat z);
void MGLAPI glScalef(GLfloat x, GLfloat y, GLfloat z);
void MGLAPI glTranslatef(GLfloat x, GLfloat y, GLfloat z);
void MGLAPI glFrustum(GLdouble left, GLdouble right, GLdouble bottom, GLdouble top, GLdouble zNear, GLdouble zFar);
void MGLAPI glOrtho(GLdouble left, GLdouble right, GLdouble bottom, GLdouble top, GLdouble zNear, GLdouble zFar);
void MGLAPI glViewport(GLint x, GLint y, GLsizei width, GLsizei height);
void MGLAPI glDepthRange(GLclampd zNear, GLclampd zFar);
void MGLAPI glGetFloatv(GLenum pname, GLfloat *params);

/* ident.c (WP4) */
const GLubyte * MGLAPI glGetString(GLenum name);

/* vtx.c (WP5) */
void MGLAPI glBegin(GLenum mode);
void MGLAPI glEnd(void);
void MGLAPI glVertex2f(GLfloat x, GLfloat y);
void MGLAPI glVertex3f(GLfloat x, GLfloat y, GLfloat z);
void MGLAPI glVertex3fv(const GLfloat *v);
void MGLAPI glColor3f(GLfloat red, GLfloat green, GLfloat blue);
void MGLAPI glColor3fv(const GLfloat *v);
void MGLAPI glColor4f(GLfloat red, GLfloat green, GLfloat blue, GLfloat alpha);
void MGLAPI glColor4fv(const GLfloat *v);
void MGLAPI glColor4ubv(const GLubyte *v);
void MGLAPI glTexCoord2f(GLfloat s, GLfloat t);

/* tex.c (WP6) */
void MGLAPI glBindTexture(GLenum target, GLuint texture);
void MGLAPI glDeleteTextures(GLsizei n, const GLuint *textures);
void MGLAPI glTexImage2D(GLenum target, GLint level, GLint internalformat, GLsizei width, GLsizei height, GLint border, GLenum format, GLenum type, const GLvoid *pixels);
void MGLAPI glTexParameterf(GLenum target, GLenum pname, GLfloat param);
void MGLAPI glTexSubImage2D(GLenum target, GLint level, GLint xoffset, GLint yoffset, GLsizei width, GLsizei height, GLenum format, GLenum type, const GLvoid *pixels);

/* lfb.c (WP7) */
void MGLAPI glClear(GLbitfield mask);
void MGLAPI glClearColor(GLclampf red, GLclampf green, GLclampf blue, GLclampf alpha);
void MGLAPI glDrawBuffer(GLenum mode);
void MGLAPI glFinish(void);
void MGLAPI glReadPixels(GLint x, GLint y, GLsizei width, GLsizei height, GLenum format, GLenum type, GLvoid *pixels);

/* The six names wglGetProcAddress answers (plan section 4.2). They are not exported:
 * wglGetProcAddress (wgl.c) returns mgl_ext_lookup(name), which gen_exports.py generates
 * from exports.txt. */
int  MGLAPI wglSwapIntervalEXT(int interval);                                  /* wgl.c */
void MGLAPI glColorTableEXT(GLenum target, GLenum internalformat, GLsizei width, GLenum format, GLenum type, const GLvoid *table); /* tex.c */
void MGLAPI gl3DfxSetPaletteEXT(GLuint *palette);                              /* tex.c */
void MGLAPI glSelectTextureSGIS(GLenum target);                                /* vtx.c */
void MGLAPI glMTexCoord2fSGIS(GLenum target, GLfloat s, GLfloat t);            /* vtx.c */
void MGLAPI glMTexCoord2fvSGIS(GLenum target, const GLfloat *v);               /* vtx.c */

/* ======================================================================================
 * Shared constants
 * ====================================================================================== */
#define MGL_UNITS       2      /* GL texture units (GL_SGIS_multitexture) */
#define MGL_VTX_SLOTS   64     /* vertex slots per batch (plan section 9.1) */
#define MGL_PRIM_NONE   (-1)   /* c->vx.prim outside glBegin/glEnd */
#define MGL_MV_DEPTH    32     /* matrix stacks (plan section 4.6) */
#define MGL_PJ_DEPTH    4
#define MGL_TX_DEPTH    2
#define MGL_CLIP_PLANES 6      /* near, far, four sides: mgl_clip's output has at most n + 6 */

/* the depth value: ooz = GL window depth * MGL_DEPTH_SCALE in a Z buffer, and the clear
 * value of glClear is clear_depth * MGL_DEPTH_SCALE (until observed: Q1) */
#define MGL_DEPTH_SCALE 65535.0f

/* MglXf.kind */
#define MGL_XF_ORTHO   0       /* w' = 1: no divide */
#define MGL_XF_PERSP   1       /* w' = -z_eye */
#define MGL_XF_GENERIC 2

/* outcodes (MglWin.out), set by mgl_xform against MglXf's planes; 0 = inside every plane
 * mglx clips against. NEAR is always clipped, FAR only while xf->farclip (plan 4.8). */
#define MGL_OUT_X0   (1u << 0)  /* left of the px0 plane */
#define MGL_OUT_X1   (1u << 1)  /* right of the px1 plane */
#define MGL_OUT_Y0   (1u << 2)  /* beyond the py0 plane */
#define MGL_OUT_Y1   (1u << 3)  /* beyond the py1 plane */
#define MGL_OUT_NEAR (1u << 4)  /* in front of the near plane, w' <= 0 included */
#define MGL_OUT_FAR  (1u << 5)  /* beyond the far plane */

/* MglSwitches.cull and MglEmit.cull (MGLX_CULL, plan section 4.7) */
#define MGL_CULL_DEFAULT 0      /* MGLX_CULL unset: the emitters' default (until observed: Q3, Q21) */
#define MGL_CULL_SW      1      /* mglx culls before any Glide call; grCullMode stays disabled */
#define MGL_CULL_HW      2      /* grCullMode(sign): fans, strips and packets cull in the chip */

/* personalities (plan section 4.4): the 3dfx build whose strings and buffers mglx shows */
#define MGL_PERS_332 332        /* 332ee07b, "3Dfx OpenGL 1.1 For Quake(TM)": Q2, Q1, H2 */
#define MGL_PERS_226 226
#define MGL_PERS_145 145
#define MGL_PERS_148 148
#define MGL_READBACK_LOCK   1   /* glReadPixels through grLfbLock/grLfbUnlock (332ee07b) */
#define MGL_READBACK_REGION 2   /* through grLfbReadRegion (226, 1.45, 1.48) */

/* MglGlState.enables */
#define MGL_EN_ALPHA_TEST     (1u << 0)
#define MGL_EN_BLEND          (1u << 1)
#define MGL_EN_CULL_FACE      (1u << 2)
#define MGL_EN_DEPTH_TEST     (1u << 3)
#define MGL_EN_SCISSOR_TEST   (1u << 4)
#define MGL_EN_DITHER         (1u << 5)  /* on by default; mglx sends nothing for it (4.10) */
#define MGL_EN_FOG            (1u << 6)
#define MGL_EN_TEX0           (1u << 7)  /* GL_TEXTURE_2D on unit 0 */
#define MGL_EN_TEX1           (1u << 8)  /* GL_TEXTURE_2D on unit 1 */
#define MGL_EN_SHARED_PALETTE (1u << 9)  /* GL_SHARED_TEXTURE_PALETTE_EXT */
#define MGL_EN_POLYGON_OFFSET (1u << 10) /* GL_POLYGON_OFFSET_FILL (not drawn in M1) */

/* c->dirty: what changed since glBegin last applied it. GL calls set bits. glBegin calls
 * mgl_fold when any MGL_DIRTY_XF bit is set (mgl_fold clears exactly those), then
 * mgl_validate on every glBegin; when mgl_validate returns, c->dirty is 0. */
#define MGL_DIRTY_MATRIX     0x0001u  /* a modelview or projection matrix (matrix.c) */
#define MGL_DIRTY_VIEWPORT   0x0002u  /* glViewport (matrix.c; it also sets CLIPWIN) */
#define MGL_DIRTY_DEPTHRANGE 0x0004u  /* glDepthRange (matrix.c) */
#define MGL_DIRTY_GUARD      0x0008u  /* the guard band or the far-clip switch (wgl.c, at create) */
#define MGL_DIRTY_XF         0x000Fu  /* what mgl_fold rebuilds */
#define MGL_DIRTY_DEPTH      0x0010u  /* GL_DEPTH_TEST, glDepthFunc, glDepthMask */
#define MGL_DIRTY_ALPHA      0x0020u  /* GL_ALPHA_TEST, glAlphaFunc */
#define MGL_DIRTY_BLEND      0x0040u  /* GL_BLEND, glBlendFunc */
#define MGL_DIRTY_CULL       0x0080u  /* GL_CULL_FACE, glCullFace */
#define MGL_DIRTY_CLIPWIN    0x0100u  /* GL_SCISSOR_TEST, glScissor, glViewport */
#define MGL_DIRTY_COMBINE    0x0200u  /* texenv, a GL_TEXTURE_2D enable, a unit's texture
                                         (its base format or readiness) */
#define MGL_DIRTY_TEX0       0x0400u  /* unit 0's binding or its texture (tex.c, state.c) */
#define MGL_DIRTY_TEX1       0x0800u  /* unit 1's */
#define MGL_DIRTY_ALL        0x0FFFu

/* ======================================================================================
 * Vertices and the transform (plan section 9.1, exact)
 * ====================================================================================== */

/* one vertex slot, filled by glVertex*: 48 bytes */
typedef struct MglSlot {
    float x, y, z;              /* object space */
    float s0, t0, s1, t1;       /* GL texture coordinates per unit */
    float r, g, b, a;           /* colour already scaled to 0..255 by the observed conversion
                                   (until observed: Q11) */
    float pad;
} MglSlot;

/* a vertex after the transform (steps A and B; the clipper's input and output): 84 bytes */
typedef struct MglWin {
    float cx, cy, cz, cw;       /* M's output before the divide (homogeneous), for the clipper */
    GrVertex v;                 /* window coordinates in Glide 2's GrVertex (2 TMUs, 60 bytes) */
    FxU32 out;                  /* outcodes (MGL_OUT_*); 0 = inside */
    FxI32 slot;                 /* index of its MglSlot in the batch; -1 for a vertex the
                                   clipper made */
} MglWin;

/* the sizes plan section 9.1 fixes: every module that includes this file checks them */
_Static_assert(sizeof(MglSlot) == 48, "MglSlot is 48 bytes (plan section 9.1)");
_Static_assert(sizeof(MglWin) == 84, "MglWin is 84 bytes (plan section 9.1)");
_Static_assert(offsetof(MglWin, v) == 16 && offsetof(MglWin, out) == 76,
               "MglWin: cx..cw, then the GrVertex, then out and slot (plan section 9.1)");

/* the folded transform, rebuilt by mgl_fold when dirty; read by xform.c, clip.c and
 * emit_pkt.c (step C transforms the slots itself) */
typedef struct MglXf {
    float m[16];                /* the folded M of plan section 3.3: depth range . viewport .
                                   projection . modelview. Column-major, as GL stores
                                   matrices: x' = m[0]x + m[4]y + m[8]z + m[12] */
    int   kind;                 /* MGL_XF_ORTHO, MGL_XF_PERSP or MGL_XF_GENERIC */
    float wnear, wfar;          /* MGL_XF_PERSP: the near and far planes as W (4 and 4096 in Q2) */
    float px0, px1, py0, py1;   /* the four side planes in M's space (x' = px0 . w' ...): the
                                   viewport edges, y already flipped to Glide's origin (Q2),
                                   widened by the guard band */
    float za, zb;               /* A and B of section 3.3, so the clipper can state the far
                                   plane in M's space */
    float ts[MGL_UNITS][2];     /* per unit: GL s,t to Glide's 256-based range of the bound
                                   texture's aspect (Q12). Written by mgl_tex_ready (tex.c),
                                   not by mgl_fold */
    float guard;                /* the guard band G in pixels (plan section 4.8) */
    int   farclip;              /* MGLX_FARCLIP (plan section 4.8) */
    /* added by WP0 to plan section 9.1's list: mgl_xform is pure and sees only this
       struct, so it needs to know where each unit's coordinates go */
    FxI32 tmu[MGL_UNITS];       /* per unit: the TMU whose GrVertex.tmuvtx[] receives that
                                   unit's coordinates, or -1 when the unit draws nothing
                                   (GL_TEXTURE_2D off, or a texture mgl_tex_ready refused).
                                   Written by mgl_validate (state.c) from c->tx.unit[u].tmu,
                                   not by mgl_fold. Two units never name the same TMU */
} MglXf;

/* ======================================================================================
 * The context: one block per module, and the dirty word
 * ====================================================================================== */

/* ident.c: the strings and buffers of one 3dfx build (plan section 4.4) */
typedef struct MglPersonality {
    int         id;             /* MGL_PERS_* */
    const char *vendor;         /* GL_VENDOR, byte-exact */
    const char *renderer;       /* GL_RENDERER */
    const char *version;        /* GL_VERSION (MGLX_IDENT=1 appends " [mglx 0.1.N]") */
    const char *extensions;     /* GL_EXTENSIONS, with its one trailing space */
    int         color_buffers;  /* for grSstWinOpen: 2 (332) or 3 (226, 1.45, 1.48) */
    int         aux_buffers;    /* 1 */
    int         readback;       /* MGL_READBACK_* (until observed: Q17) */
} MglPersonality;

/* state.c: the GL state the state entry points set (GL 1.1 defaults in the comments) */
typedef struct MglGlState {
    FxU32     enables;          /* MGL_EN_*: MGL_EN_DITHER only */
    GLenum    alpha_func;       /* GL_ALWAYS */
    GLclampf  alpha_ref;        /* 0 */
    GLenum    blend_src;        /* GL_ONE */
    GLenum    blend_dst;        /* GL_ZERO */
    GLenum    depth_func;       /* GL_LESS */
    GLboolean depth_mask;       /* GL_TRUE */
    GLboolean color_mask;       /* GL_TRUE; glColorMask is a stub in M1, glClear reads this */
    GLenum    cull_face;        /* GL_BACK */
    GLenum    front_face;       /* GL_CCW; glFrontFace is a stub in M1 */
    GLenum    shade_model;      /* GL_SMOOTH */
    GLenum    polygon_mode;     /* GL_FILL (the only mode M1 draws) */
    GLint     scissor[4];       /* x, y, width, height: the window at create */
    GLenum    texenv[MGL_UNITS];/* GL_TEXTURE_ENV_MODE per unit: GL_MODULATE */
} MglGlState;

/* state.c: the Glide state cache - what mglx has sent, so that nothing is sent twice and
 * glClear knows the fbzMode bits (plan section 4.6). lfb.c changes it only through the
 * mgl_gr_* setters below. After grSstWinOpen, mgl_gr_reset sets it to Glide's defaults. */
typedef struct MglGrCache {
    FxU32  fbz;                 /* the fbzMode bits the calls below have set (MGL_FBZ_*) */
    FxI32  zmode;               /* the depth-buffer mode used while GL's depth test is on:
                                   GR_DEPTHBUFFER_ZBUFFER (until observed: Q1) */
    FxI32  depth_mode;          /* last grDepthBufferMode */
    FxI32  depth_func;          /* last grDepthBufferFunction */
    FxBool depth_mask;          /* last grDepthMask */
    FxBool rgb_mask;            /* last grColorMask */
    FxBool alpha_mask;
    FxU32  clip[4];             /* last grClipWindow: minx, miny, maxx, maxy (max exclusive) */
    FxI32  cull;                /* last grCullMode */
    FxI32  render_buffer;       /* last grRenderBuffer */
    FxI32  blend[4];            /* last grAlphaBlendFunction */
    FxI32  alpha_func;          /* last grAlphaTestFunction */
    FxU8   alpha_ref;           /* last grAlphaTestReferenceValue */
    FxI32  cc[5];               /* last grColorCombine */
    FxI32  ac[5];               /* last grAlphaCombine */
    FxI32  tc[MGL_GR_TMUS][6];  /* last grTexCombine per TMU (the arguments after tmu) */
    FxU32  constant;            /* last grConstantColorValue */
} MglGrCache;

/* matrix.c */
typedef struct MglMatrix {
    GLenum   mode;              /* GL_MODELVIEW */
    int      mv_top;            /* index of the current matrix in each stack */
    int      pj_top;
    int      tx_top;
    float    mv[MGL_MV_DEPTH][16];  /* column-major */
    float    pj[MGL_PJ_DEPTH][16];
    float    tx[MGL_TX_DEPTH][16];  /* GL_TEXTURE: kept for the stack calls and glGetFloatv */
    GLint    viewport[4];       /* x, y, width, height in GL window coordinates (origin
                                   lower left): the window at create */
    GLclampd depth_near;        /* glDepthRange, clamped to 0..1: 0 */
    GLclampd depth_far;         /* 1 */
} MglMatrix;

/* vtx.c */
typedef struct MglVtx {
    MglSlot  cur;               /* the current colour and texture coordinates */
    MglSlot  slot[MGL_VTX_SLOTS];
    int      n;                 /* slots filled in this batch */
    int      prim;              /* the glBegin mode, MGL_PRIM_NONE outside glBegin/glEnd */
    int      odd;               /* GL_TRIANGLE_STRIP: the batch being flushed starts on an odd
                                   triangle of the strip (plan section 9.1) */
    const MglSlot *batch;       /* the slots being emitted (mgl_flush's s): MglWin.slot
                                   indexes it, for mgl_clip */
    MglWin   win[MGL_VTX_SLOTS];/* mgl_xform's output for the batch (steps A and B) */
} MglVtx;

/* tex.c: what other modules read about the units; the texture objects are tex.c's own */
typedef struct MglTexUnit {
    GLuint bound;               /* the name bound to GL_TEXTURE_2D (0 = the default texture) */
    GLenum base;                /* base format of its level 0 (GL_RGB, GL_RGBA, GL_ALPHA,
                                   GL_LUMINANCE, GL_LUMINANCE_ALPHA, GL_INTENSITY or
                                   GL_COLOR_INDEX); 0 = no image */
    int    complete;            /* it can be drawn under its filter (GL 1.1) */
    int    ready;               /* mgl_tex_ready made it resident and issued grTexSource;
                                   tex.c clears it on anything that changes that */
    FxI32  tmu;                 /* the TMU this unit draws through (until observed: Q8) */
} MglTexUnit;

typedef struct MglTex {
    MglTexUnit unit[MGL_UNITS];
} MglTex;

/* wgl.c and window.c */
typedef struct MglWgl {
    void  *hdc;                 /* the HDC the context was made for */
    void  *hwnd;                /* WindowFromDC(hdc) */
    int    width, height;       /* the client size = the Glide window */
    FxI32  resolution;          /* GR_RESOLUTION_* given to grSstWinOpen */
    FxI32  refresh;             /* GR_REFRESH_*: 60 Hz (until observed: Q4) */
    FxI32  origin;              /* GR_ORIGIN_* (until observed: Q2, Q4) */
    int    color_buffers;       /* as opened */
    int    aux_buffers;
    int    open;                /* grSstWinOpen succeeded, grSstWinClose not yet called */
    int    current;             /* wglMakeCurrent made it current */
    int    ntmu;                /* TMUs on board 0 (grSstQueryHardware) */
    int    tmu_ram[MGL_GR_TMUS];/* MB per TMU */
    int    fb_ram;              /* MB */
    FxU32  frames;              /* wglSwapBuffers calls on this context */
    int    swap_interval;       /* wglSwapIntervalEXT sets it, wglSwapBuffers passes it to
                                   grBufferSwap. 1 from wglCreateContext until the game sets
                                   it, WGL_EXT_swap_control's default (until observed: Q15) */
    void  *old_proc;            /* window.c: the procedure it replaced; NULL when not hooked */
    int    pinned;              /* window.c: mglx pinned itself with LoadLibraryA */
} MglWgl;

/* lfb.c */
typedef struct MglFb {
    GLclampf clear_color[4];    /* glClearColor: 0, 0, 0, 0 */
    GLclampd clear_depth;       /* 1 (glClearDepth is a stub in M1) */
    GLenum   draw_buffer;       /* GL_BACK */
    GLenum   read_buffer;       /* GL_BACK (until observed: Q17) */
    int      lfb_locked;        /* an LFB lock is held: nothing writes the FIFO or draws */
} MglFb;

/* emit_api.c and emit_pkt.c */
typedef struct MglEmit {
    const FxV2XTransport *tp;   /* emit_pkt.c: the transport; NULL = step C off, use step B */
    FxU32 serial;               /* emit_pkt.c: *tp->stateSerial when mgl_validate finished */
    int   cull;                 /* MGL_CULL_SW or MGL_CULL_HW for steps B and C, from MGLX_CULL
                                   or the emitters' default (until observed: Q3, Q21) */
} MglEmit;

#define MGL_CTX_MAGIC 0x6d676c78u     /* "mglx" while the context is live */

typedef struct MglCtx {
    FxU32        magic;         /* MGL_CTX_MAGIC between wglCreateContext and its destroy */
    FxU32        dirty;         /* MGL_DIRTY_* */
    int          unit;          /* the GL_SGIS_multitexture unit, 0 or 1 (glSelectTextureSGIS,
                                   vtx.c); the texture and texenv calls apply to it */
    const MglPersonality *pers; /* set by wglCreateContext */
    MglGlState   gl;            /* state.c */
    MglGrCache   gr;            /* state.c */
    MglMatrix    mx;            /* matrix.c */
    MglXf        xf;            /* matrix.c (mgl_fold); xf.ts: tex.c (mgl_tex_ready);
                                   xf.tmu: state.c (mgl_validate) */
    FxU32        xf_serial;     /* matrix.c: mgl_fold adds 1 each time it writes xf (all but
                                   ts and tmu); emit_pkt.c keys its prepared state on it */
    MglVtx       vx;            /* vtx.c */
    MglTex       tx;            /* tex.c */
    MglWgl       wg;            /* wgl.c, window.c */
    MglFb        fb;            /* lfb.c */
    MglEmit      em;            /* emit_api.c, emit_pkt.c */
} MglCtx;

/* combine.c (pure): texenv x base format x enabled units -> Glide's combine arguments
 * (plan section 4.6; the table is until observed: Q8) */
typedef struct MglCombineIn {
    int    tex[MGL_UNITS];      /* unit u draws a texture: GL_TEXTURE_2D on and ready */
    GLenum env[MGL_UNITS];      /* GL_TEXTURE_ENV_MODE per unit */
    GLenum base[MGL_UNITS];     /* the base format of each unit's texture */
    FxI32  tmu[MGL_UNITS];      /* the TMU each unit draws through */
} MglCombineIn;

typedef struct MglCombineOut {
    FxI32 cc[5];                /* grColorCombine: function, factor, local, other, invert */
    FxI32 ac[5];                /* grAlphaCombine: the same five */
    FxI32 tc[MGL_GR_TMUS][6];   /* grTexCombine per TMU: rgb function, rgb factor, alpha
                                   function, alpha factor, rgb invert, alpha invert */
    FxU32 tmus;                 /* bit t: TMU t takes part */
    FxU32 pmask;                /* the vertex parameters Glide derives from this state
                                   (MGL_PKT3_P_*): for the tests and step C's layout check */
} MglCombineOut;

/* ======================================================================================
 * Process-wide state (WP0)
 * ====================================================================================== */

/* the switches (plan section 4.12). MGLX_LOG, MGLX_LOG_MAX, MGLX_STRICT and
 * MGLX_PERSONALITY are read when the log is first needed (a stub can be called before any
 * context); the rest by mgl_switches_read() at wglCreateContext, which logs them all. */
/* MGLX_TRANSPORT=2: the zero-packet probe. mglx looks the transport up and checks it as step C
 * does, logs the structure and the values its pointers hold, and then draws with step B: it never
 * calls makeRoom or forget and never reads or writes a FIFO word, so the run proves the lookup on
 * a real init with no packet written (voodoo2/v2run.py mglx_packet_proof accepts it) */
#define MGL_TRANSPORT_PROBE 2

typedef struct MglSwitches {
    char  log[260];             /* MGLX_LOG: the log path, "" = off; default mglx.log beside
                                   the DLL */
    FxU32 log_max;              /* MGLX_LOG_MAX: 262144 */
    int   strict;               /* MGLX_STRICT: 1 = the first stub or unsupported call ends the
                                   process with exit code 3 */
    int   transport;            /* MGLX_TRANSPORT: 1; 0 = step B even with the export;
                                   MGL_TRANSPORT_PROBE (2) = look the transport up, log it,
                                   and draw with step B (emit_pkt.c mgl_pkt_attach) */
    int   validate;             /* MGLX_VALIDATE: 0 */
    int   hdrfirst;             /* MGLX_HDRFIRST: 0; 1 = step C stages each packet whole and
                                   stores its header FIRST, then the words in address order -
                                   for an emulator without CMDFIFO hole counting (86Box), never
                                   for silicon (emit_pkt.c; plan 6.4, Q25) */
    int   ident;                /* MGLX_IDENT: 0; 1 = " [mglx 0.1.N]" on GL_VERSION */
    int   personality;          /* MGLX_PERSONALITY: 0 = by exe name, else MGL_PERS_* */
    int   ignore_activate;      /* MGLX_IGNORE_ACTIVATE: 0 */
    int   cull;                 /* MGLX_CULL: MGL_CULL_DEFAULT, MGL_CULL_SW or MGL_CULL_HW */
    int   guard;                /* MGLX_GUARD: pixels, 0 */
    int   farclip;              /* MGLX_FARCLIP: 1 (until observed: Q13) */
    FxU32 opt;                  /* MGLX_D1 .. MGLX_D8: bit n-1 = option Dn (plan section 7.2) */
} MglSwitches;
#define MGL_OPT(n) (1u << ((n) - 1))   /* if (mgl_sw.opt & MGL_OPT(1)) ... texround */

/* the counters, written by mgl_summary at wglDeleteContext and at DLL detach. Modules add
 * to them directly (mgl_stats.frames++); a counter nobody touches prints nothing. */
#define MGL_STATS(X) \
    X(frames)       /* wglSwapBuffers */ \
    X(begins)       /* glBegin */ \
    X(vertices)     /* glVertex* */ \
    X(flushes)      /* mgl_flush */ \
    X(tris_api)     /* grDrawTriangle calls (steps A and B) */ \
    X(polys_api)    /* grDrawPolygonVertexList calls (step B) */ \
    X(pkts)         /* packets step C wrote */ \
    X(pkt_verts)    /* vertices step C wrote */ \
    X(pkt_refused)  /* mgl_emit_pkt calls that wrote nothing */ \
    X(pkt_preps)    /* the x87 loops' prepared state made (emit_pkt.c pk_prep_for) */ \
    X(clipped)      /* primitives through mgl_clip */ \
    X(culled)       /* triangles mglx culled itself */ \
    X(validates)    /* mgl_validate calls that sent Glide state */ \
    X(tex_images)   /* glTexImage2D */ \
    X(tex_subs)     /* glTexSubImage2D */ \
    X(tex_evicts)   /* textures evicted from a TMU */ \
    X(tex_bytes)    /* texel bytes downloaded */ \
    X(clears)       /* glClear */ \
    X(readpixels)   /* glReadPixels */ \
    X(stubs)        /* calls to loud stubs */ \
    X(unsupported)  /* mgl_unsupported and mgl_nocontext calls */ \
    X(heap_now)     /* bytes held through mgl_alloc */ \
    X(heap_peak)    /* the most ever held */
typedef struct MglStats {
#define MGL_STAT_FIELD(name) FxU32 name;
    MGL_STATS(MGL_STAT_FIELD)
#undef MGL_STAT_FIELD
} MglStats;

/* the process and this DLL, filled by mgl_proc_init() (log.c) */
typedef struct MglProc {
    char exe[64];               /* the exe's base name, as GetModuleFileNameA(NULL) has it */
    char dll[260];              /* this DLL's full path */
    int  personality;           /* MGL_PERS_*: MGLX_PERSONALITY, else by exe name (4.4) */
    int  personality_env;       /* 1 when MGLX_PERSONALITY chose it */
    int  ready;
} MglProc;

extern MglCtx     *mgl_live;    /* dll.c: the context wglCreateContext made, NULL if none */
extern MglCtx     *mgl_cur;     /* dll.c: the current context (wglMakeCurrent), NULL if none */
extern void       *mgl_hinst;   /* dll.c: this DLL's module handle */
extern MglSwitches mgl_sw;      /* log.c */
extern MglStats    mgl_stats;   /* log.c */
extern MglProc     mgl_proc;    /* log.c */
extern const char  mgl_version[];    /* log.c: "mglx 0.1.N" - the RT_VERSION product version
                                        and the start of the log's first line */
extern const char  mgl_build_mode[]; /* out/stubs.c: "" for a full build; else a line the
                                        log writes after its first ("!!! SKELETON ...",
                                        "!!! PARTIAL ...", or "build: step C not built") */

#ifndef _WIN32
/* Host builds only (tests/native, which include log.c and mem.c): where log lines go
 * (NULL = dropped; the line has no line ending), what ends the process under MGLX_STRICT,
 * and where the switches come from. Defaults: no sink, exit(), getenv(). */
extern void (*mgl_host_sink)(const char *line, int len);
extern void (*mgl_host_exit)(int code);
extern const char *(*mgl_host_getenv)(const char *name);
#endif

/* ======================================================================================
 * Module functions. Each @owner block lists what that file defines and others call.
 * gen_exports.py reads these blocks: in a PARTIAL or SKELETON build it generates a loud
 * fallback for each function of a file that is not built (emit_pkt.c's are quiet: without
 * it step C is simply off). Keep each declaration on one line, with parameter names, a
 * scalar or pointer return type and no function-pointer parameters.
 * ====================================================================================== */

/* @owner log.c (WP0) */
void mgl_log(const char *fmt, ...) MGL_PRINTF(1, 2);   /* one line; wsprintfA's format: d i u x X c s p %, flags - 0 #, width, .precision; l and h ignored. No %f: use mgl_ftoa */
void mgl_stub(const char *name);                       /* "!!! STUB <name>" on the first call, every call counted */
void mgl_unsupported(const char *what, FxU32 value);   /* "!!! UNSUPPORTED <what> 0x<value>" once per (what, value) */
void mgl_nocontext(const char *name);                  /* a GL call with no current context: "!!! UNSUPPORTED <name> without a current context", once per name */
void mgl_proc_init(void);                              /* fill mgl_proc and the early switches; idempotent */
void mgl_switches_read(void);                          /* read every MGLX_* switch into mgl_sw and log them (wglCreateContext) */
void mgl_summary(const char *why);                     /* the counters and stub counts (wglDeleteContext, DLL detach) */
void mgl_log_flush(void);
void mgl_log_close(void);                              /* DLL detach */
int  mgl_fmt(char *dst, int cap, const char *fmt, ...) MGL_PRINTF(3, 4); /* mgl_log's format into dst; returns the length, always terminates */
int  mgl_vfmt(char *dst, int cap, const char *fmt, va_list ap);
int  mgl_ftoa(char *dst, int cap, double value, int decimals); /* fixed point, for log lines */

/* @owner mem.c (WP0) */
void *mgl_alloc(FxU32 bytes);                          /* the process heap; NULL (and a "!!!" line) on failure */
void *mgl_zalloc(FxU32 bytes);                         /* zeroed */
void  mgl_free(void *p);                               /* NULL is allowed */
int   mgl_strlen(const char *s);
int   mgl_strcmp(const char *a, const char *b);
int   mgl_stricmp(const char *a, const char *b);       /* ASCII case-insensitive */
int   mgl_strcpyn(char *dst, int cap, const char *src);/* copies, always terminates; returns the length copied */

/* @owner stubs.c (generated by gen_exports.py from exports.txt) */
typedef void (*MglFn)(void);
MglFn mgl_ext_lookup(const char *name);                /* one of the six extension names, else NULL */

/* @owner wgl.c (WP3)
 * wglCreateContext, in this order: mgl_switches_read; zero the context (mgl_zalloc);
 * c->magic = MGL_CTX_MAGIC; c->pers = mgl_ident(mgl_proc.personality); grGlideInit,
 * grSstQueryHardware, grSstSelect(0), grSstWinOpen (on failure: grGlideShutdown, a log
 * line, NULL); then mgl_gr_reset, mgl_state_init, mgl_matrix_init, mgl_vtx_init,
 * mgl_tex_init, mgl_lfb_init, mgl_pkt_attach, mgl_window_hook; c->wg.swap_interval = 1.
 * wglSwapBuffers: one grBufferSwap(c->wg.swap_interval), mgl_stats.frames++,
 * c->wg.frames++, mgl_tex_frame. wglSwapIntervalEXT (also wgl.c, like every wgl name)
 * stores its argument in c->wg.swap_interval. */
void mgl_ctx_destroy(MglCtx *c, const char *why);      /* everything wglDeleteContext undoes, in reverse; also from DLL detach */

/* @owner window.c (WP3) */
int  mgl_window_hook(MglCtx *c);                       /* subclass c->wg.hwnd (not under MGLX_IGNORE_ACTIVATE); 1 if hooked */
void mgl_window_unhook(MglCtx *c);                     /* restore the procedure if it is still ours, else pin mglx */

/* @owner state.c (WP4)
 * mgl_validate, in this order: mgl_tex_ready for each unit with GL_TEXTURE_2D on (a unit
 * whose texture is not ready draws as if it were off); c->xf.tmu from the result; the
 * combine (mgl_combine) when COMBINE or a TEX bit is set or a unit's readiness changed;
 * depth, alpha, blend, cull and the clip window; then mgl_pkt_sync.
 * glGetFloatv is one export with two owners' state: matrix.c defines it, answers the
 * pnames held in c->mx (the three matrices, GL_MATRIX_MODE, GL_VIEWPORT, GL_DEPTH_RANGE)
 * and passes every other pname to mgl_state_getf; when that returns 0 too, matrix.c calls
 * mgl_unsupported("glGetFloatv", pname) and leaves params alone. */
void mgl_state_init(MglCtx *c);                        /* GL 1.1 defaults into c->gl; c->dirty = MGL_DIRTY_ALL */
int  mgl_state_getf(MglCtx *c, GLenum pname, GLfloat *params); /* glGetFloatv's other pnames (c->gl, c->fb, c->vx.cur, limits): 1 and params written, or 0 for a pname it does not know */
void mgl_gr_reset(MglCtx *c);                          /* c->gr = what grSstWinOpen leaves */
void mgl_validate(MglCtx *c);                          /* apply dirty state to Glide, at glBegin */
void mgl_gr_depth_mode(MglCtx *c, FxI32 mode);         /* the setters send only a change and keep c->gr.fbz true */
void mgl_gr_depth_mask(MglCtx *c, FxBool enable);
void mgl_gr_color_mask(MglCtx *c, FxBool rgb, FxBool alpha);
void mgl_gr_clip(MglCtx *c, FxU32 minx, FxU32 miny, FxU32 maxx, FxU32 maxy);
void mgl_gr_render_buffer(MglCtx *c, FxI32 buffer);
void mgl_gr_restore(MglCtx *c);                        /* after glClear: the depth mode, masks and clip window back to what GL's state asks, at once (until observed: Q23) */

/* @owner matrix.c (WP4) */
void mgl_matrix_init(MglCtx *c, int width, int height);/* identity stacks; viewport and scissor box = the window; depth range 0..1 */
void mgl_fold(MglCtx *c);                              /* rebuild c->xf; clears MGL_DIRTY_XF */

/* @owner ident.c (WP4, pure) */
const MglPersonality *mgl_ident(int id);               /* the table entry for MGL_PERS_*; NULL for an unknown id */

/* @owner combine.c (WP4, pure) */
void mgl_combine(const MglCombineIn *in, MglCombineOut *out);

/* @owner vtx.c (WP5)
 * glBegin: if (c->dirty & MGL_DIRTY_XF) mgl_fold(c); mgl_validate(c); then fill slots.
 * mgl_flush transforms (mgl_xform into c->vx.win), then step C (mgl_emit_pkt) when
 * c->em.tp is set, and steps A/B (mgl_emit_api) for what step C did not send. With last == 0
 * (64 slots full inside one glBegin) it sends whole primitives only and carries over:
 * triangles a multiple of 3; quads of 4; a quad strip an even count with the last two
 * carried; a strip the last two with its parity (c->vx.odd); a fan or polygon vertex 0 and
 * the last vertex. Flat shading uses the provoking vertex of the original primitive: the
 * last vertex of an independent triangle, i+2 in strips and fans, 4i for quads, 2i+2 in a
 * quad strip, the first vertex of a polygon. */
void mgl_vtx_init(MglCtx *c);                          /* current colour (255,255,255,255), texture coordinates 0, prim none */
void mgl_flush(MglCtx *c, int prim, const MglSlot *s, int n, int last);

/* @owner xform.c (WP5, pure)
 * For each slot: cx..cw = M applied to (x, y, z, 1); out = the outcodes against xf's
 * planes; slot = its index in `in`; and the GrVertex Glide draws: x, y in window
 * coordinates (Glide's origin), ooz, oow, the slot's r, g, b, a as they are, and for each
 * unit u with xf->tmu[u] >= 0, tmuvtx[xf->tmu[u]] = (s * ts[u][0] * oow, t * ts[u][1] *
 * oow, oow) - the multiply order until observed: Q12. For a vertex with an outcode set
 * only cx..cw, out and slot must be valid (no divide is owed, and w may be <= 0): such a
 * vertex reaches Glide only through mgl_clip, which makes its own output. Fields of a
 * TMU no unit uses are left as they are: the combine's paramMask makes Glide skip them.
 * Flat shading is not xform's: the emitters give a flat primitive's vertices the colour
 * of its provoking vertex. */
FxU32 mgl_xform(const MglXf *xf, const MglSlot *in, int n, MglWin *out); /* returns the OR of the outcodes */

/* @owner clip.c (WP5, pure)
 * in: one convex polygon of n vertices in GL order (a triangle, a quad or a GL polygon).
 * Sutherland-Hodgman in M's space: the undivided attributes (s and t of each unit, the
 * colour, cx..cw) are interpolated before the divide, read from s[] through MglWin.slot;
 * only the output gets the divide. Returns the output vertex count (0 = nothing left),
 * never more than cap (which is at least n + MGL_CLIP_PLANES). Flat shading is the
 * caller's: it gives every returned vertex the provoking vertex's colour. */
int  mgl_clip(const MglXf *xf, const MglSlot *s, const MglWin *in, int n, MglWin *out, int cap);

/* @owner emit_api.c (WP5) */
void mgl_emit_api(MglCtx *c, int prim, MglWin *v, int n); /* steps A and B: whole primitives of prim, clipped, culled, drawn */

/* @owner emit_pkt.c (WP8)
 * mgl_emit_pkt writes packets straight into the FIFO and returns the vertices it sent;
 * 0 means it wrote nothing at all (no word, *fifoPtr unchanged): send the batch through
 * step B. It never abandons a packet (plan section 9.1). */
int  mgl_emit_pkt(MglCtx *c, int prim, const MglSlot *s, int n);
void mgl_pkt_attach(MglCtx *c);                        /* after grSstWinOpen: fetch the transport unless MGLX_TRANSPORT=0, log once */
void mgl_pkt_detach(MglCtx *c);                        /* before grSstWinClose: c->em.tp = NULL */
void mgl_pkt_sync(MglCtx *c);                          /* end of mgl_validate: record the state serial, check the layout */

/* @owner emit_x87.S (WP8): its entry points are emit_pkt.c's business, declared in
 * src/mgl_pkt.h (WP8's own header, see the top of this file) */

/* @owner tex.c (WP6) */
void mgl_tex_init(MglCtx *c);                          /* after grSstWinOpen: TMU memory, the default texture */
void mgl_tex_shutdown(MglCtx *c);                      /* free every texture (wglDeleteContext) */
int  mgl_tex_ready(MglCtx *c, int unit);               /* resident, current, grTexSource issued, c->xf.ts set; 0 = draw the unit as off */
void mgl_tex_frame(MglCtx *c);                         /* a frame ended (wglSwapBuffers): LRU stamps */

/* @owner texconv.c (WP6, pure): only tex.c calls it; declared in src/mgl_tex.h, WP6's own
 * header (see the top of this file) */
/* @owner texmem.c (WP6, pure): the same, in src/mgl_tex.h */

/* @owner lfb.c (WP7)
 * glClear sends, in this order (plan section 4.6): mgl_gr_depth_mode(c, c->gr.zmode);
 * mgl_gr_color_mask(colour bit && GL colour mask, FXFALSE); mgl_gr_depth_mask(depth bit &&
 * GL depth mask); mgl_gr_clip(the scissor box while GL_SCISSOR_TEST is on, else the whole
 * window - never the viewport); grBufferClear(colour, 0, clear_depth * MGL_DEPTH_SCALE);
 * then mgl_gr_restore. */
void mgl_lfb_init(MglCtx *c);                          /* the defaults of MglFb */

/* @end */

/* ======================================================================================
 * Small pure helpers shared by more than one module
 * ====================================================================================== */

/* the float's bits, for logging floats exactly with %08x */
static inline FxU32 mgl_fbits(float f)
{
    union { float f; FxU32 u; } v;
    v.f = f;
    return v.u;
}

/* the personality for an exe (plan section 4.4): MGLX_PERSONALITY when it names one
 * (override != 0), else quake2/glquake/glh2 -> 332, sin -> 226, kingpin -> 148, hl -> 145.
 * Any other exe gets 332: it is the only personality M1 implements. exe is a base name;
 * the comparison ignores case and a ".exe" suffix. */
static inline int mgl_personality_pick(const char *exe, int override)
{
    static const struct { const char *name; int id; } t[] = {
        { "quake2", MGL_PERS_332 }, { "glquake", MGL_PERS_332 }, { "glh2", MGL_PERS_332 },
        { "sin", MGL_PERS_226 }, { "kingpin", MGL_PERS_148 }, { "hl", MGL_PERS_145 },
    };
    unsigned i;
    if (override == MGL_PERS_332 || override == MGL_PERS_226 ||
        override == MGL_PERS_145 || override == MGL_PERS_148)
        return override;
    for (i = 0; exe && i < sizeof t / sizeof t[0]; i++) {
        const char *a = exe, *b = t[i].name;
        for (; *b; a++, b++) {
            char ca = *a;
            if (ca >= 'A' && ca <= 'Z')
                ca = (char)(ca - 'A' + 'a');
            if (ca != *b)
                break;
        }
        if (*b == 0 && (*a == 0 || ((a[0] == '.') &&
                        (a[1] == 'e' || a[1] == 'E') && (a[2] == 'x' || a[2] == 'X') &&
                        (a[3] == 'e' || a[3] == 'E') && a[4] == 0)))
            return t[i].id;
    }
    return MGL_PERS_332;
}

/* A GL window rectangle (origin lower left, GL rows) as grClipWindow arguments for a
 * W x H Glide window: min inclusive, max exclusive (as the clip registers take them, spec
 * r1.16 section 5.22), clamped to the window; an empty rectangle gives min == max. The
 * clip registers count rows from the top of the screen whatever the Y origin (spec 5.22)
 * and our Glide's grClipWindow passes its arguments through unflipped (gglide.c, plan
 * 4.6), so the flip below holds under either grSstOrigin, and both the scissor (state.c)
 * and glClear (lfb.c) use this one rule. GL row r is register row H - 1 - r (until
 * observed: Q2). */
static inline void mgl_rect_to_glide(int W, int H, GLint x, GLint y, GLsizei w, GLsizei h,
                                     FxU32 r[4])
{
    long x0 = x, x1 = (long)x + w, y0 = (long)H - ((long)y + h), y1 = (long)H - y;
    if (w < 0) x1 = x0;
    if (h < 0) y0 = y1;
    if (x0 < 0) x0 = 0;
    if (x1 > W) x1 = W;
    if (y0 < 0) y0 = 0;
    if (y1 > H) y1 = H;
    if (x1 < x0) x1 = x0;
    if (y1 < y0) y1 = y0;
    r[0] = (FxU32)x0; r[1] = (FxU32)y0; r[2] = (FxU32)x1; r[3] = (FxU32)y1;
}

/* ======================================================================================
 * Win32 glue: the wgl entry points with Win32 types (wgl.c). <wingdi.h> already declares
 * wglCreateContext, wglMakeCurrent, wglDeleteContext, wglGetProcAddress,
 * wglGetCurrentContext and wglGetCurrentDC with these types (under _GDI32_ without
 * dllimport); these four it does not declare.
 * ====================================================================================== */
#ifdef MGL_WIN32_GLUE
int  WINAPI wglChoosePixelFormat(HDC hdc, const PIXELFORMATDESCRIPTOR *pfd);
BOOL WINAPI wglSetPixelFormat(HDC hdc, int format, const PIXELFORMATDESCRIPTOR *pfd);
int  WINAPI wglDescribePixelFormat(HDC hdc, int format, UINT bytes, PIXELFORMATDESCRIPTOR *pfd);
BOOL WINAPI wglSwapBuffers(HDC hdc);
#endif

/* ======================================================================================
 * The C runtime functions gcc may call (mem.c supplies them in the DLL)
 * ====================================================================================== */
#if defined(_WIN32)
void *memcpy(void *dst, const void *src, size_t n);
void *memset(void *dst, int value, size_t n);
void *memmove(void *dst, const void *src, size_t n);
int   memcmp(const void *a, const void *b, size_t n);
#else
#include <string.h>
#endif

#endif /* MGL_H */
