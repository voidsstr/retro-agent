/*
 * glprobe.h - what glprobe.c (the program: the ICD, the window, pacing,
 * read-back, the RESULT) and the test files glprobe_tests_<area>.c share.
 *
 * ADDING A TEST - glprobe.c is not touched:
 *   1. write `void gpt_<name>(void)` in glprobe_tests_<area>.c (a new area is
 *      a new file: add it to GLPROBE_SRC in vcr-kmd/Makefile, to the source
 *      list in glprobe_wine.sh's comment and to AREAS in
 *      tests/python/test_glprobe.py);
 *   2. add its row to GLPROBE_TESTS below: X(name, area, flags, "what it proves");
 *   3. a GL function nobody used yet: a row in GP_GL11_FUNCS (GL 1.1: exported
 *      by every opengl32 and replacement) or GP_EXT_FUNCS (wglGetProcAddress)
 *      AND its `#define name (gpgl.p_name)` redirect below - without the row it
 *      does not link, without the redirect test_glprobe.py fails;
 *   4. an expected-value rule that is more than a line goes into glprobe_math.h
 *      (pure C, no Win32, no GL) with an INDEPENDENT Python computation of it in
 *      test_glprobe.py's HARNESS - the C that draws the scene must not be the
 *      only thing that ever computed its answer;
 *   5. `make glprobe`, `python3 -m pytest tests/python/test_glprobe.py`, then
 *      `bash tools/glprobe_wine.sh`: it must PASS (or SKIP for an extension the
 *      reference lacks) on the reference GL before any box runs it. Then
 *      `bash tools/glprobe_mesaref.sh`: Mesa 6.2.2's swrast from our ICD's own
 *      fork (the only reference with EXT_paletted_texture; the ICD's software
 *      fallback). A new failure there is glprobe's bug or Mesa 6.2.2's - find
 *      which; a Mesa one goes into the script's KNOWN table WITH its source
 *      line. (Do not edit either script while it runs: bash reads a script as
 *      it goes.)
 * Inside the function:
 *   - gate every extension, version and pixel-format need FIRST, with
 *     gp_need()/gp_need_either()/gp_need_core()/gp_need_bits(): an absent
 *     extension SKIPS the test with the reason, it never fails it (the run
 *     then says "skipped" - a pass is only what was drawn and compared);
 *   - an entry point the extension string promised but wglGetProcAddress did
 *     not give is a FAILURE (gp_need_fn): the ICD advertised what it lacks;
 *   - draw an ANALYTIC scene - every expected value computed here, from
 *     glprobe_math.h where the rule is more than a line - into the scene area
 *     (GP_BB x GP_BB: gp_frame() sets the projection so object x/y ARE pixel
 *     coordinates, y up, and object z IS the window depth), gp_grab() it and
 *     gp_check_*() each pixel; no golden screenshot, no timing;
 *   - say the tolerance with gp_tol(exact, approx) in 8-bit units. The
 *     framebuffer's own quantum (one step of a 5-bit channel = 9) is added by
 *     the checks; `approx` > `exact` lets an emulation that is close but not
 *     exact show "approx" with its max and mean error instead of a bare fail;
 *   - name each read-back with gp_label() before gp_grab*(): every grab is a
 *     FRAME (its CRC-32 in the RESULT, its bytes with --dump), and frames are
 *     compared between runs IN ORDER - keep a test's grabs deterministic (no
 *     grab that depends on what an earlier check found);
 *   - a draw the ICD DROPS (our ICD's RETROGL_CUBEMAP=skip drops every cube
 *     map draw but DOOM 3's DOT3 lookup) leaves the background: test for it
 *     with gp_region_is() and say gp_not_drawn(why) - the status is then
 *     "not_drawn", never a pass and never confused with a skip.
 * Pixel coordinates are GL window coordinates inside the scene: (0,0) is the
 * scene's BOTTOM-left pixel, its centre at (0.5, 0.5).
 */
#ifndef GLPROBE_H
#define GLPROBE_H

#include <windows.h>
#include <GL/gl.h>
#include <GL/glext.h>           /* enums and PFN types only: GL_GLEXT_PROTOTYPES is not defined */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "glprobe_math.h"

#define GP_BB 256               /* the scene: GP_BB x GP_BB at the top-left of the client area */

/* ---- THE TEST TABLE ------------------------------------------------------------
 * X(name, area, flags, what): gpt_<name> lives in glprobe_tests_<area>.c.
 * GP_DEFAULT: in `glprobe render` without --tests. GP_EXPLICIT: render, only
 * when named. GP_PERF: `glprobe perf` (timing - never part of correctness).
 * GP_INFO (with GP_DEFAULT): compared like any test, reported with its max and
 * mean error and exact_ok/approx_ok, but status "info": never a failure
 * (the cases an emulation is documented to approximate).
 * THE DEFAULT RUN STAYS ON OUR ICD'S HARDWARE PATHS at 32 bpp (the review of
 * 2026-12-16). The two rows that send it into SOFTWARE are GP_EXPLICIT:
 * stencil2_ext_order (two-sided state whose updates do not commute -
 * fx_check_IsInHardware's FX_FALLBACK_STENCIL) and stencil2_ext_fallback (a
 * logic op - FX_FALLBACK_LOGICOP). Mesa's swrast then reads AND WRITES the
 * depth/stencil buffer through Glide LFB locks, write locks on the aux buffer
 * that no game has taken on the 4-chip board (every DOOM 3 totals line of
 * evidence/perf_1215/doom3_093 says 0 states sent to software; CHANGELOG
 * 0.1.80: the ICD takes no LFB write lock in game) - so they are named, each in
 * a run of its own, after the default run has passed. `masks` goes to software
 * too at a 16-bit colour depth (FX_FALLBACK_COLORMASK: a per-channel RGB mask
 * below 32 bpp) - the hw plan runs it alone at --bpp 16. The ORDER is the
 * default run's: the stencil2 area last, after the draw rows (the
 * RETROGL_TNL_COMPACT / ZBIAS A/B), which a wedge there must not cost. */
enum { GP_DEFAULT = 1, GP_EXPLICIT = 2, GP_PERF = 4, GP_INFO = 8 };

#define GLPROBE_TESTS(X)                                                                         \
    X(clear,             base,     GP_DEFAULT, "clear colour, alpha, depth and stencil, read back") \
    X(flat,              base,     GP_DEFAULT, "flat quad coverage at exact edges; flat shading takes the provoking (last) vertex") \
    X(gouraud,           base,     GP_DEFAULT, "smooth triangle: every interior sample = barycentric interpolation of its corners") \
    X(depth,             base,     GP_DEFAULT, "depth test LESS / LEQUAL / EQUAL on equal and nearer depths, depth read back") \
    X(alphatest,         base,     GP_DEFAULT, "alpha test GREATER/LESS/EQUAL/NOTEQUAL/GEQUAL and a per-pixel alpha ramp") \
    X(blend,             base,     GP_DEFAULT, "blend SRC_ALPHA/ONE_MINUS_SRC_ALPHA, DST_ALPHA/ZERO, ONE/ONE (clamped), DST_COLOR/ZERO") \
    X(texenv,            base,     GP_DEFAULT, "texture environment REPLACE/MODULATE/DECAL/BLEND on RGBA and RGB textures") \
    X(texenv_add,        base,     GP_DEFAULT, "texture environment ADD (ARB/EXT_texture_env_add or GL 1.3)") \
    X(multitex,          base,     GP_DEFAULT, "ARB_multitexture: two units, MODULATE x MODULATE with their own coordinates") \
    X(combine,           base,     GP_DEFAULT, "texture_env_combine REPLACE/MODULATE/ADD/ADD_SIGNED/INTERPOLATE, operands, RGB_SCALE 2") \
    X(combine_subtract,  base,     GP_DEFAULT, "ARB_texture_env_combine SUBTRACT (not in the EXT version)") \
    X(polyoffset,        base,     GP_DEFAULT, "polygon offset: units pull a coplanar quad in front / push it behind; factor on a slope") \
    X(scissor,           base,     GP_DEFAULT, "scissor rectangle: every pixel inside drawn, every pixel outside untouched") \
    X(masks,             base,     GP_DEFAULT, "colour mask per channel, depth write mask, stencil write mask") \
    X(dstalpha,          base,     GP_DEFAULT, "destination alpha written and read back, DST_ALPHA blends (DOOM 3's light terms)") \
    X(stencil,           base,     GP_DEFAULT, "stencil INCR/DECR (clamped)/KEEP/REPLACE/INVERT read back; EQUAL/NOTEQUAL tested draws") \
    X(stencil_wrap,      base,     GP_DEFAULT, "EXT_stencil_wrap INCR_WRAP/DECR_WRAP across the stencil range") \
    X(mipmap,            base,     GP_DEFAULT, "NEAREST_MIPMAP_NEAREST level selection by texel:pixel ratio 0.5/1/2/4/8") \
    X(lodbias,           base,     GP_DEFAULT, "EXT_texture_lod_bias (or GL 1.4): -1/+1/+2 bias moves the level") \
    X(texgen_obj,        base,     GP_DEFAULT, "texgen OBJECT_LINEAR on S and T, planes with x, y, z and w terms") \
    X(texgen_proj,       base,     GP_DEFAULT, "texgen OBJECT_LINEAR S, T and Q: the projective lookup DOOM 3's light projection uses") \
    X(fxt1,              base,     GP_DEFAULT, "3DFX_texture_compression_FXT1 CC_HI and CC_CHROMA blocks uploaded compressed and sampled") \
    X(s3tc_dxt1,         base,     GP_DEFAULT, "EXT_texture_compression_s3tc DXT1 (both endpoint orders) uploaded compressed and sampled") \
    X(s3tc_dxt3,         base,     GP_DEFAULT, "EXT_texture_compression_s3tc DXT3 colour and explicit alpha") \
    X(s3tc_dxt5,         base,     GP_DEFAULT, "EXT_texture_compression_s3tc DXT5 colour and interpolated alpha (both modes)") \
    X(paletted,          base,     GP_DEFAULT, "EXT_paletted_texture COLOR_INDEX8 with its own palette") \
    X(paletted_shared,   base,     GP_DEFAULT, "EXT_shared_texture_palette overrides the texture's own palette") \
    X(cube_faces,        cubemap,  GP_DEFAULT, "ARB_texture_cube_map: six solid faces at face centres, near edges and across face boundaries") \
    X(cube_gradient,     cubemap,  GP_DEFAULT, "cube map face orientation: every face's (s,t) against the sc/tc/ma table, texel by texel") \
    X(cube_normalize,    cubemap,  GP_DEFAULT, "a normalization cube map sampled with unnormalised vectors, NEAREST and LINEAR") \
    X(cube_texgen_normal, cubemap, GP_DEFAULT, "texgen NORMAL_MAP_ARB: interpolated normals select the faces and texels") \
    X(cube_texgen_reflect, cubemap, GP_DEFAULT, "texgen REFLECTION_MAP_ARB: r = u - 2n(n.u) selects the faces and texels") \
    X(dot3_primary,      dot3,     GP_DEFAULT, "DOT3_RGB of a normal-map texture with the primary colour, RGB_SCALE 1/2/4") \
    X(dot3_rgba,         dot3,     GP_DEFAULT, "DOT3_RGBA of a normal-map texture with the primary colour: the dot in RGB and in alpha") \
    X(dot3_tex2,         dot3,     GP_DEFAULT, "DOOM 3's bump pass, a constant light per draw: alpha = DOT3_RGBA(normalization cube, normal map) within a 6-bit palette's tolerance") \
    X(dot3_tex2_rgb8,    dot3,     GP_DEFAULT, "the same bump pass with the normalization cube uploaded as DOOM 3 does: GL_RGB8 from RGBA bytes (stored garbled before ICD 0.1.93 r10)") \
    X(dot3_ambient,      dot3,     GP_DEFAULT, "DOOM 3's ambient cube (one colour on all faces), constant and agreeing per-vertex vectors: alpha = DOT3(N, the one texel)") \
    X(dot3_ambient_spread, dot3,   GP_DEFAULT, "the ambient cube with per-vertex vectors that DISAGREE (a skinned model): still one texel, so GL's DOT3 is still exact") \
    X(dot3_flatmap,      dot3,     GP_DEFAULT, "DOOM 3's flat normal map, unpaletted (GL_RGB8), constant light per draw: alpha = DOT3(128 128 255, L)") \
    X(dot3_tex2_varying, dot3,     GP_DEFAULT | GP_INFO, "the same with the light vector varying per vertex in one draw (informational: one palette per draw is an approximation)") \
    X(dot3_doom3,        dot3,     GP_DEFAULT, "DOOM 3's ARB interaction, constant light per draw: falloff->alpha, DOT3 x DST_ALPHA->alpha, diffuse x projection x DST_ALPHA added") \
    X(dot3_doom3_varying, dot3,    GP_DEFAULT | GP_INFO, "the same interaction with per-vertex light vectors (informational)") \
    X(draw_index_types,  draw,     GP_DEFAULT, "glDrawElements UBYTE/USHORT/UINT, client arrays and VBOs: a dense grid from index 0 and every 7th triangle, flat-shaded per provoking vertex, identical frames") \
    X(draw_far,          draw,     GP_DEFAULT, "glDrawElements of indices 5000-5099 and of a sparse mesh at 10000+ in a 20,000-vertex array (client and VBO; DrawRangeElements)") \
    X(draw_big,          draw,     GP_DEFAULT, "glDrawElements of 3200 unique vertices in one call, at index 0 and at 15000 (client and VBO; DrawRangeElements)") \
    X(draw_strip_fan,    draw,     GP_DEFAULT, "glDrawElements TRIANGLE_STRIP and TRIANGLE_FAN (and TRIANGLES) with each index type, client and VBO") \
    X(draw_multipass,    draw,     GP_DEFAULT, "DOOM 3's pattern: a depth pre-pass, then the same VBO range drawn 3 times at DepthFunc EQUAL (texgen, colour array, constant): every pass covers exactly the pre-pass pixels") \
    X(draw_decal,        draw,     GP_DEFAULT, "glPolygonOffset(0, units) decals coplanar with a base: +-1 and +-600 units win/lose LESS and LEQUAL as the spec's offset does, never through a nearer occluder") \
    X(stencil2_ext,      stencil2, GP_DEFAULT, "EXT_stencil_two_side shadow volumes, depth-fail and depth-pass: bit for bit the two one-sided passes, then a stencil-tested light") \
    X(stencil2_ext_order, stencil2, GP_EXPLICIT, "EXT_stencil_two_side with updates that do NOT commute (saturating INCR/DECR, REPLACE): primitive order, as one-sided draws give it (our ICD: software, LFB write locks - named only)") \
    X(stencil2_ext_fallback, stencil2, GP_EXPLICIT, "EXT_stencil_two_side switched on while a logic op (colour writes off) already holds the draws in software: back faces still take the back state (our ICD: software, LFB write locks - named only)") \
    X(stencil2_ati,      stencil2, GP_DEFAULT, "ATI_separate_stencil shadow volumes, depth-fail and depth-pass, against two single-sided passes") \
    X(perf_fill,         perf,     GP_PERF,    "fill rate: --fill L textured full-window quads a frame") \
    X(perf_tris_va,      perf,     GP_PERF,    "triangle rate: glDrawElements, 16-bit indices, client vertex arrays") \
    X(perf_tris_vbo,     perf,     GP_PERF,    "triangle rate: glDrawElements, 16-bit indices, ARB_vertex_buffer_object") \
    X(perf_doom3,        perf,     GP_PERF,    "a DOOM-3-like frame: depth prepass, 2 lights x (stencil shadow volumes + 3 interaction passes)")

#define GP_DECLARE(name, area, flags, what) void gpt_##name(void);
GLPROBE_TESTS(GP_DECLARE)
#undef GP_DECLARE

/* ---- what the run found (set before the first test) ------------------------------- */
typedef struct gp_info {
    int w, h;                   /* the client area */
    int vx, vy;                 /* the scene's bottom-left pixel in window coordinates */
    int full;                   /* exclusive fullscreen (--full) */
    int rbits, gbits, bbits, abits, dbits, sbits;   /* glGetIntegerv: what the context really has */
    int max_tex, tex_units, max_cube;
    int gl_major, gl_minor;
    int frames;                 /* perf: --frames */
    int fill_layers;            /* perf_fill: --fill */
    int tris;                   /* perf_tris_*: --tris (rounded to the grid) */
} gp_info;

extern gp_info gp;

/* ---- the GL entry points ----------------------------------------------------------
 * glprobe imports NOTHING from opengl32: every GL 1.1 function comes from the
 * ICD DLL by GetProcAddress (Microsoft's opengl32.dll - the system ICD - or
 * --dll's opengl32 replacement), every extension function from that DLL's
 * wglGetProcAddress. Test code calls them by their GL names: the defines
 * below redirect each to its pointer. A GL function used without a row here
 * fails to LINK (nothing provides it), so nothing reaches XP's loader
 * unchecked. Rows: X(name, return type, parameter types). */
#define GP_GL11_FUNCS(X)                                                                   \
    X(glAlphaFunc, void, (GLenum, GLclampf))                                               \
    X(glBegin, void, (GLenum))                                                             \
    X(glBindTexture, void, (GLenum, GLuint))                                               \
    X(glBlendFunc, void, (GLenum, GLenum))                                                 \
    X(glClear, void, (GLbitfield))                                                         \
    X(glClearColor, void, (GLclampf, GLclampf, GLclampf, GLclampf))                        \
    X(glClearDepth, void, (GLclampd))                                                      \
    X(glClearStencil, void, (GLint))                                                       \
    X(glColor3f, void, (GLfloat, GLfloat, GLfloat))                                        \
    X(glColor4f, void, (GLfloat, GLfloat, GLfloat, GLfloat))                               \
    X(glColor4ub, void, (GLubyte, GLubyte, GLubyte, GLubyte))                              \
    X(glColorMask, void, (GLboolean, GLboolean, GLboolean, GLboolean))                     \
    X(glColorPointer, void, (GLint, GLenum, GLsizei, const GLvoid *))                      \
    X(glCullFace, void, (GLenum))                                                          \
    X(glDeleteTextures, void, (GLsizei, const GLuint *))                                   \
    X(glDepthFunc, void, (GLenum))                                                         \
    X(glDepthMask, void, (GLboolean))                                                      \
    X(glDepthRange, void, (GLclampd, GLclampd))                                            \
    X(glDisable, void, (GLenum))                                                           \
    X(glDisableClientState, void, (GLenum))                                                \
    X(glDrawArrays, void, (GLenum, GLint, GLsizei))                                        \
    X(glDrawElements, void, (GLenum, GLsizei, GLenum, const GLvoid *))                     \
    X(glEnable, void, (GLenum))                                                            \
    X(glEnableClientState, void, (GLenum))                                                 \
    X(glEnd, void, (void))                                                                 \
    X(glFinish, void, (void))                                                              \
    X(glFlush, void, (void))                                                               \
    X(glFrontFace, void, (GLenum))                                                         \
    X(glGenTextures, void, (GLsizei, GLuint *))                                            \
    X(glGetError, GLenum, (void))                                                          \
    X(glGetFloatv, void, (GLenum, GLfloat *))                                              \
    X(glGetIntegerv, void, (GLenum, GLint *))                                              \
    X(glGetString, const GLubyte *, (GLenum))                                              \
    X(glGetTexLevelParameteriv, void, (GLenum, GLint, GLenum, GLint *))                    \
    X(glLoadIdentity, void, (void))                                                        \
    X(glLoadMatrixf, void, (const GLfloat *))                                              \
    X(glLogicOp, void, (GLenum))                                                           \
    X(glMatrixMode, void, (GLenum))                                                        \
    X(glNormal3f, void, (GLfloat, GLfloat, GLfloat))                                       \
    X(glNormalPointer, void, (GLenum, GLsizei, const GLvoid *))                            \
    X(glPixelStorei, void, (GLenum, GLint))                                                \
    X(glPolygonOffset, void, (GLfloat, GLfloat))                                           \
    X(glReadBuffer, void, (GLenum))                                                        \
    X(glReadPixels, void, (GLint, GLint, GLsizei, GLsizei, GLenum, GLenum, GLvoid *))      \
    X(glScissor, void, (GLint, GLint, GLsizei, GLsizei))                                   \
    X(glShadeModel, void, (GLenum))                                                        \
    X(glStencilFunc, void, (GLenum, GLint, GLuint))                                        \
    X(glStencilMask, void, (GLuint))                                                       \
    X(glStencilOp, void, (GLenum, GLenum, GLenum))                                         \
    X(glTexCoord2f, void, (GLfloat, GLfloat))                                              \
    X(glTexCoord3f, void, (GLfloat, GLfloat, GLfloat))                                     \
    X(glTexCoordPointer, void, (GLint, GLenum, GLsizei, const GLvoid *))                   \
    X(glTexEnvf, void, (GLenum, GLenum, GLfloat))                                          \
    X(glTexEnvfv, void, (GLenum, GLenum, const GLfloat *))                                 \
    X(glTexEnvi, void, (GLenum, GLenum, GLint))                                            \
    X(glTexGenfv, void, (GLenum, GLenum, const GLfloat *))                                 \
    X(glTexGeni, void, (GLenum, GLenum, GLint))                                            \
    X(glTexImage2D, void, (GLenum, GLint, GLint, GLsizei, GLsizei, GLint, GLenum, GLenum,  \
                           const GLvoid *))                                                \
    X(glTexParameteri, void, (GLenum, GLenum, GLint))                                      \
    X(glVertex2f, void, (GLfloat, GLfloat))                                                \
    X(glVertex3f, void, (GLfloat, GLfloat, GLfloat))                                       \
    X(glVertexPointer, void, (GLint, GLenum, GLsizei, const GLvoid *))                     \
    X(glViewport, void, (GLint, GLint, GLsizei, GLsizei))

/* extension entry points: wglGetProcAddress, used only behind gp_need() of
 * the extension that names them (Mesa answers a stub for ANY gl* name, so a
 * non-NULL pointer proves nothing - the extension string decides) */
#define GP_EXT_FUNCS(X)                                                                    \
    X(glActiveTextureARB, void, (GLenum))                                                  \
    X(glClientActiveTextureARB, void, (GLenum))                                            \
    X(glMultiTexCoord2fARB, void, (GLenum, GLfloat, GLfloat))                              \
    X(glMultiTexCoord3fARB, void, (GLenum, GLfloat, GLfloat, GLfloat))                     \
    X(glCompressedTexImage2DARB, void, (GLenum, GLint, GLenum, GLsizei, GLsizei, GLint,    \
                                        GLsizei, const GLvoid *))                          \
    X(glColorTableEXT, void, (GLenum, GLenum, GLsizei, GLenum, GLenum, const GLvoid *))   \
    X(glActiveStencilFaceEXT, void, (GLenum))                                              \
    X(glStencilOpSeparateATI, void, (GLenum, GLenum, GLenum, GLenum))                      \
    X(glStencilFuncSeparateATI, void, (GLenum, GLenum, GLint, GLuint))                     \
    X(glGenBuffersARB, void, (GLsizei, GLuint *))                                          \
    X(glBindBufferARB, void, (GLenum, GLuint))                                             \
    X(glBufferDataARB, void, (GLenum, GLsizeiptrARB, const GLvoid *, GLenum))              \
    X(glDeleteBuffersARB, void, (GLsizei, const GLuint *))                                 \
    X(glDrawRangeElements, void, (GLenum, GLuint, GLuint, GLsizei, GLenum, const GLvoid *)) \
    X(glLockArraysEXT, void, (GLint, GLsizei))                                             \
    X(glUnlockArraysEXT, void, (void))

typedef struct gp_gl {
#define GP_MEMBER(name, ret, args) ret (APIENTRY *p_##name) args;
    GP_GL11_FUNCS(GP_MEMBER)
    GP_EXT_FUNCS(GP_MEMBER)
#undef GP_MEMBER
} gp_gl;

extern gp_gl gpgl;

#ifndef GP_NO_REDIRECT
#define glAlphaFunc (gpgl.p_glAlphaFunc)
#define glBegin (gpgl.p_glBegin)
#define glBindTexture (gpgl.p_glBindTexture)
#define glBlendFunc (gpgl.p_glBlendFunc)
#define glClear (gpgl.p_glClear)
#define glClearColor (gpgl.p_glClearColor)
#define glClearDepth (gpgl.p_glClearDepth)
#define glClearStencil (gpgl.p_glClearStencil)
#define glColor3f (gpgl.p_glColor3f)
#define glColor4f (gpgl.p_glColor4f)
#define glColor4ub (gpgl.p_glColor4ub)
#define glColorMask (gpgl.p_glColorMask)
#define glColorPointer (gpgl.p_glColorPointer)
#define glCullFace (gpgl.p_glCullFace)
#define glDeleteTextures (gpgl.p_glDeleteTextures)
#define glDepthFunc (gpgl.p_glDepthFunc)
#define glDepthMask (gpgl.p_glDepthMask)
#define glDepthRange (gpgl.p_glDepthRange)
#define glDisable (gpgl.p_glDisable)
#define glDisableClientState (gpgl.p_glDisableClientState)
#define glDrawArrays (gpgl.p_glDrawArrays)
#define glDrawElements (gpgl.p_glDrawElements)
#define glEnable (gpgl.p_glEnable)
#define glEnableClientState (gpgl.p_glEnableClientState)
#define glEnd (gpgl.p_glEnd)
#define glFinish (gpgl.p_glFinish)
#define glFlush (gpgl.p_glFlush)
#define glFrontFace (gpgl.p_glFrontFace)
#define glGenTextures (gpgl.p_glGenTextures)
#define glGetError (gpgl.p_glGetError)
#define glGetFloatv (gpgl.p_glGetFloatv)
#define glGetIntegerv (gpgl.p_glGetIntegerv)
#define glGetString (gpgl.p_glGetString)
#define glGetTexLevelParameteriv (gpgl.p_glGetTexLevelParameteriv)
#define glLoadIdentity (gpgl.p_glLoadIdentity)
#define glLoadMatrixf (gpgl.p_glLoadMatrixf)
#define glLogicOp (gpgl.p_glLogicOp)
#define glMatrixMode (gpgl.p_glMatrixMode)
#define glNormal3f (gpgl.p_glNormal3f)
#define glNormalPointer (gpgl.p_glNormalPointer)
#define glPixelStorei (gpgl.p_glPixelStorei)
#define glPolygonOffset (gpgl.p_glPolygonOffset)
#define glReadBuffer (gpgl.p_glReadBuffer)
#define glReadPixels (gpgl.p_glReadPixels)
#define glScissor (gpgl.p_glScissor)
#define glShadeModel (gpgl.p_glShadeModel)
#define glStencilFunc (gpgl.p_glStencilFunc)
#define glStencilMask (gpgl.p_glStencilMask)
#define glStencilOp (gpgl.p_glStencilOp)
#define glTexCoord2f (gpgl.p_glTexCoord2f)
#define glTexCoord3f (gpgl.p_glTexCoord3f)
#define glTexCoordPointer (gpgl.p_glTexCoordPointer)
#define glTexEnvf (gpgl.p_glTexEnvf)
#define glTexEnvfv (gpgl.p_glTexEnvfv)
#define glTexEnvi (gpgl.p_glTexEnvi)
#define glTexGenfv (gpgl.p_glTexGenfv)
#define glTexGeni (gpgl.p_glTexGeni)
#define glTexImage2D (gpgl.p_glTexImage2D)
#define glTexParameteri (gpgl.p_glTexParameteri)
#define glVertex2f (gpgl.p_glVertex2f)
#define glVertex3f (gpgl.p_glVertex3f)
#define glVertexPointer (gpgl.p_glVertexPointer)
#define glViewport (gpgl.p_glViewport)
#define glActiveTextureARB (gpgl.p_glActiveTextureARB)
#define glClientActiveTextureARB (gpgl.p_glClientActiveTextureARB)
#define glMultiTexCoord2fARB (gpgl.p_glMultiTexCoord2fARB)
#define glMultiTexCoord3fARB (gpgl.p_glMultiTexCoord3fARB)
#define glCompressedTexImage2DARB (gpgl.p_glCompressedTexImage2DARB)
#define glColorTableEXT (gpgl.p_glColorTableEXT)
#define glActiveStencilFaceEXT (gpgl.p_glActiveStencilFaceEXT)
#define glStencilOpSeparateATI (gpgl.p_glStencilOpSeparateATI)
#define glStencilFuncSeparateATI (gpgl.p_glStencilFuncSeparateATI)
#define glGenBuffersARB (gpgl.p_glGenBuffersARB)
#define glBindBufferARB (gpgl.p_glBindBufferARB)
#define glBufferDataARB (gpgl.p_glBufferDataARB)
#define glDeleteBuffersARB (gpgl.p_glDeleteBuffersARB)
#define glDrawRangeElements (gpgl.p_glDrawRangeElements)
#define glLockArraysEXT (gpgl.p_glLockArraysEXT)
#define glUnlockArraysEXT (gpgl.p_glUnlockArraysEXT)
#endif

/* tokens glext.h may not carry under these names in every mingw release */
#ifndef GL_TEXTURE_FILTER_CONTROL_EXT
#define GL_TEXTURE_FILTER_CONTROL_EXT 0x8500
#endif
#ifndef GL_TEXTURE_LOD_BIAS_EXT
#define GL_TEXTURE_LOD_BIAS_EXT 0x8501
#endif
#ifndef GL_COMPRESSED_RGB_FXT1_3DFX
#define GL_COMPRESSED_RGB_FXT1_3DFX 0x86B0
#define GL_COMPRESSED_RGBA_FXT1_3DFX 0x86B1
#endif
#ifndef GL_COLOR_INDEX8_EXT
#define GL_COLOR_INDEX8_EXT 0x80E5
#endif
#ifndef GL_SHARED_TEXTURE_PALETTE_EXT
#define GL_SHARED_TEXTURE_PALETTE_EXT 0x81FB
#endif
#ifndef GL_STENCIL_TEST_TWO_SIDE_EXT
#define GL_STENCIL_TEST_TWO_SIDE_EXT 0x8910
#endif
#ifndef GL_CLAMP_TO_EDGE
#define GL_CLAMP_TO_EDGE 0x812F
#endif

/* ---- the framework (glprobe.c) ---------------------------------------------------- */

/* gating: 1 = go on; 0 = the current test is now SKIPPED (or, gp_need_fn,
 * FAILED) and must return without drawing */
int  gp_has(const char *ext);           /* in GL_EXTENSIONS and not hidden by --hide-ext */
int  gp_need(const char *ext);
int  gp_need_either(const char *a, const char *b);
int  gp_need_core(int major, int minor, const char *ext);   /* GL major.minor, or the extension */
int  gp_need_bits(const char *what, int have, int min);
int  gp_need_fn(const void *fn, const char *name);
int  gp_need_units(int n);              /* ARB_multitexture with at least n units */
int  gp_version_at_least(int major, int minor);  /* the version gating may count on (--hide-ext all: 1.1) */
void gp_skip(const char *fmt, ...);
int  gp_running(void);                  /* 0 once the run must end (focus lost, WM_CLOSE, --deadline) */

/* a draw the ICD dropped: the status becomes "not_drawn" (with why) */
void gp_not_drawn(const char *fmt, ...);
/* 1 when every pixel of [x0,x1) x [y0,y1) of the last grab holds r,g,b (and
 * a, when a >= 0 and the framebuffer has alpha), each within `tol` plus the
 * framebuffer's quantum - the background a dropped draw leaves */
int  gp_region_is(int x0, int y0, int x1, int y1, int r, int g, int b, int a, int tol);

/* tolerances (8-bit units, on top of the framebuffer's quantum) */
void gp_tol(int exact, int approx);

/* a frame: default state (below), the scene's projection, all buffers cleared */
void gp_frame(float r, float g, float b, float a);
void gp_frame_ex(float r, float g, float b, float a, double depth, int stencil);
void gp_scene_matrices(void);           /* the scene's projection + identity modelview again */
void gp_unit_reset(int unit);           /* one texture unit back to the default state */
void gp_show(void);                     /* swap + pump: the frame reaches the screen */

/* read-back of the scene (call after drawing, before gp_show). Every grab is
 * one FRAME of the test's RESULT entry - kind, label, CRC-32 of the bytes read
 * (zlib's), and with --dump the file it was written to - so two runs can be
 * compared pixel for pixel (glprobe_run.py --compare). */
void gp_label(const char *fmt, ...);    /* the next grab's label (dump file name, compare report) */
void gp_grab(void);
const unsigned char *gp_px(int x, int y);       /* RGBA of scene pixel (x, y), y up */
unsigned gp_last_crc(void);             /* the CRC-32 of the last gp_grab's RGBA */
int  gp_grab_stencil(void);             /* 0 = not read (no stencil) */
int  gp_stencil_at(int x, int y);
unsigned gp_last_stencil_crc(void);
int  gp_grab_depth(void);
double gp_depth_at(int x, int y);
unsigned gp_last_depth_crc(void);

/* checks: each is one sample; the first failures of a test are logged */
int  gp_check_rgb(const char *what, int x, int y, int r, int g, int b);
int  gp_check_rgba(const char *what, int x, int y, int r, int g, int b, int a);
int  gp_check_alpha(const char *what, int x, int y, int a);
int  gp_check_stencil(const char *what, int x, int y, int want);
int  gp_check_depth(const char *what, int x, int y, double want);
int  gp_check_true(const char *what, int ok, const char *detail);
void gp_extra(const char *fmt, ...);    /* raw JSON members for the test's RESULT entry, ",\"k\":v" */
void gp_say(const char *fmt, ...);

/* textures: every one a test makes through these (or hands to gp_track_tex)
 * is deleted when the test ends; so is every buffer object it hands to
 * gp_track_buf (and the buffer bindings are reset) */
GLuint gp_tex2d(int w, int h, const unsigned char *rgba, GLenum minf, GLenum magf, GLenum wrap);
GLuint gp_tex2d_rgb(int w, int h, const unsigned char *rgb, GLenum minf, GLenum magf, GLenum wrap);
void gp_track_tex(GLuint t);
void gp_track_buf(GLuint b);
int  gp_tex_quant(GLenum target);       /* the bound texture's stored-precision allowance */
GLenum gp_clamp(void);                  /* CLAMP_TO_EDGE where the ICD has it, else CLAMP */
int  gp_has_cube(void);                 /* the ICD has cube maps (ARB/EXT or GL 1.3), --hide-ext aside */
void gp_window_matrices(void);          /* perf: the whole window, object x/y = window pixels */
void gp_rect(float x0, float y0, float x1, float y1, float z);  /* GL_QUADS, current colour/coords */
void gp_rect_uv(float x0, float y0, float x1, float y1, float z, float u0, float v0, float u1,
                float v1);

/* perf (glprobe_tests_perf.c): timing and the entry's numbers */
double gp_now(void);
void gp_perf_frames_done(int frames, double seconds);

#endif /* GLPROBE_H */
