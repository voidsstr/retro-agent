/* SPDX-License-Identifier: MIT */
/*
 * probe_gl.h - the OpenGL 1.1 subset mglprobe calls, declared here in our own words.
 *
 * Part of mglx (voodoo-cleanroom/minigl), MIT licence (see ../README.md once WP0 adds it).
 * The values are the OpenGL 1.1 specification's and its registered extensions'; the test
 * tests/python/test_minigl_probe.py compares every GL_ constant below with mingw's
 * GL/gl.h and GL/glext.h, where those define it.
 *
 * mglprobe never links a GL library. Every function below is looked up by name in the DLL
 * the probe was told to load, as Quake II looks up its QGL table, and the wgl* calls go to
 * that DLL's own exports. The six extension names come from the DLL's wglGetProcAddress.
 *
 * The tables are X-macros. Columns:
 *   PGL_V  (name, params, args, logfmt, pop, flags)        void, with arguments
 *   PGL_V0 (name, flags)                                    void, no arguments
 *   PGL_R  (ret, name, params, args, logfmt, rfmt, pop, flags)  returns a value
 *   PGL_R0 (ret, name, rfmt, flags)                         returns a value, no arguments
 * logfmt has one letter per argument, for the call log (-calls 1):
 *   e GLenum (hex)  x bitfield/internal format (hex)  i int  u unsigned  f float  d double
 *   p pointer (address only)  s C string  M pointer to 16 floats
 *   F<n> pointer to n floats  B<n> pointer to n unsigned bytes
 * pop is the stdcall stack pop in bytes (the @N of the decorated name); flags:
 *   PGLF_M1  one of the 58 names mglx implements in milestone 1 (plan section 4.2)
 *   PGLF_EXT looked up through wglGetProcAddress after the context is current
 *   PGLF_WGL a wgl* entry point (looked up by GetProcAddress like every gl* name)
 */
#ifndef MGLPROBE_GL_H
#define MGLPROBE_GL_H

typedef unsigned int   GLenum;
typedef unsigned char  GLboolean;
typedef unsigned int   GLbitfield;
typedef signed char    GLbyte;
typedef short          GLshort;
typedef int            GLint;
typedef int            GLsizei;
typedef unsigned char  GLubyte;
typedef unsigned short GLushort;
typedef unsigned int   GLuint;
typedef float          GLfloat;
typedef float          GLclampf;
typedef double         GLdouble;
typedef double         GLclampd;
typedef void           GLvoid;

#define GL_FALSE                          0
#define GL_TRUE                           1

/* primitives */
#define GL_POINTS                         0x0000
#define GL_LINES                          0x0001
#define GL_LINE_LOOP                      0x0002
#define GL_LINE_STRIP                     0x0003
#define GL_TRIANGLES                      0x0004
#define GL_TRIANGLE_STRIP                 0x0005
#define GL_TRIANGLE_FAN                   0x0006
#define GL_QUADS                          0x0007
#define GL_QUAD_STRIP                     0x0008
#define GL_POLYGON                        0x0009

/* clear bits */
#define GL_DEPTH_BUFFER_BIT               0x00000100
#define GL_ACCUM_BUFFER_BIT               0x00000200
#define GL_STENCIL_BUFFER_BIT             0x00000400
#define GL_COLOR_BUFFER_BIT               0x00004000

/* compare functions */
#define GL_NEVER                          0x0200
#define GL_LESS                           0x0201
#define GL_EQUAL                          0x0202
#define GL_LEQUAL                         0x0203
#define GL_GREATER                        0x0204
#define GL_NOTEQUAL                       0x0205
#define GL_GEQUAL                         0x0206
#define GL_ALWAYS                         0x0207

/* blend factors */
#define GL_ZERO                           0x0000
#define GL_ONE                            0x0001
#define GL_SRC_COLOR                      0x0300
#define GL_ONE_MINUS_SRC_COLOR            0x0301
#define GL_SRC_ALPHA                      0x0302
#define GL_ONE_MINUS_SRC_ALPHA            0x0303
#define GL_DST_ALPHA                      0x0304
#define GL_ONE_MINUS_DST_ALPHA            0x0305
#define GL_DST_COLOR                      0x0306
#define GL_ONE_MINUS_DST_COLOR            0x0307
#define GL_SRC_ALPHA_SATURATE             0x0308

/* buffers and faces */
#define GL_NONE                           0x0000
#define GL_FRONT_LEFT                     0x0400
#define GL_FRONT_RIGHT                    0x0401
#define GL_BACK_LEFT                      0x0402
#define GL_BACK_RIGHT                     0x0403
#define GL_FRONT                          0x0404
#define GL_BACK                           0x0405
#define GL_LEFT                           0x0406
#define GL_RIGHT                          0x0407
#define GL_FRONT_AND_BACK                 0x0408

/* errors */
#define GL_NO_ERROR                       0x0000
#define GL_INVALID_ENUM                   0x0500
#define GL_INVALID_VALUE                  0x0501
#define GL_INVALID_OPERATION              0x0502
#define GL_STACK_OVERFLOW                 0x0503
#define GL_STACK_UNDERFLOW                0x0504
#define GL_OUT_OF_MEMORY                  0x0505

/* fog modes (GL_LINEAR is below) */
#define GL_EXP                            0x0800
#define GL_EXP2                           0x0801

/* winding */
#define GL_CW                             0x0900
#define GL_CCW                            0x0901

/* state, queries and capabilities */
#define GL_CURRENT_COLOR                  0x0B00
#define GL_CURRENT_TEXTURE_COORDS         0x0B03
#define GL_POLYGON_MODE                   0x0B40
#define GL_CULL_FACE                      0x0B44
#define GL_CULL_FACE_MODE                 0x0B45
#define GL_FRONT_FACE                     0x0B46
#define GL_SHADE_MODEL                    0x0B54
#define GL_FOG                            0x0B60
#define GL_FOG_INDEX                      0x0B61
#define GL_FOG_DENSITY                    0x0B62
#define GL_FOG_START                      0x0B63
#define GL_FOG_END                        0x0B64
#define GL_FOG_MODE                       0x0B65
#define GL_FOG_COLOR                      0x0B66
#define GL_DEPTH_RANGE                    0x0B70
#define GL_DEPTH_TEST                     0x0B71
#define GL_DEPTH_WRITEMASK                0x0B72
#define GL_DEPTH_CLEAR_VALUE              0x0B73
#define GL_DEPTH_FUNC                     0x0B74
#define GL_MATRIX_MODE                    0x0BA0
#define GL_VIEWPORT                       0x0BA2
#define GL_MODELVIEW_STACK_DEPTH          0x0BA3
#define GL_PROJECTION_STACK_DEPTH         0x0BA4
#define GL_TEXTURE_STACK_DEPTH            0x0BA5
#define GL_MODELVIEW_MATRIX               0x0BA6
#define GL_PROJECTION_MATRIX              0x0BA7
#define GL_TEXTURE_MATRIX                 0x0BA8
#define GL_ALPHA_TEST                     0x0BC0
#define GL_ALPHA_TEST_FUNC                0x0BC1
#define GL_ALPHA_TEST_REF                 0x0BC2
#define GL_DITHER                         0x0BD0
#define GL_BLEND_DST                      0x0BE0
#define GL_BLEND_SRC                      0x0BE1
#define GL_BLEND                          0x0BE2
#define GL_DRAW_BUFFER                    0x0C01
#define GL_READ_BUFFER                    0x0C02
#define GL_SCISSOR_BOX                    0x0C10
#define GL_SCISSOR_TEST                   0x0C11
#define GL_COLOR_CLEAR_VALUE              0x0C22
#define GL_COLOR_WRITEMASK                0x0C23
#define GL_DOUBLEBUFFER                   0x0C32
#define GL_PERSPECTIVE_CORRECTION_HINT    0x0C50
#define GL_UNPACK_ROW_LENGTH              0x0CF2
#define GL_UNPACK_ALIGNMENT               0x0CF5
#define GL_PACK_ROW_LENGTH                0x0D02
#define GL_PACK_ALIGNMENT                 0x0D05
#define GL_MAX_TEXTURE_SIZE               0x0D33
#define GL_MAX_MODELVIEW_STACK_DEPTH      0x0D36
#define GL_MAX_PROJECTION_STACK_DEPTH     0x0D38
#define GL_MAX_VIEWPORT_DIMS              0x0D3A
#define GL_SUBPIXEL_BITS                  0x0D50
#define GL_RED_BITS                       0x0D52
#define GL_GREEN_BITS                     0x0D53
#define GL_BLUE_BITS                      0x0D54
#define GL_ALPHA_BITS                     0x0D55
#define GL_DEPTH_BITS                     0x0D56
#define GL_STENCIL_BITS                   0x0D57
#define GL_TEXTURE_2D                     0x0DE1

/* texture level queries */
#define GL_TEXTURE_WIDTH                  0x1000
#define GL_TEXTURE_HEIGHT                 0x1001
#define GL_TEXTURE_INTERNAL_FORMAT        0x1003

/* hints */
#define GL_DONT_CARE                      0x1100
#define GL_FASTEST                        0x1101
#define GL_NICEST                         0x1102

/* data types */
#define GL_BYTE                           0x1400
#define GL_UNSIGNED_BYTE                  0x1401
#define GL_SHORT                          0x1402
#define GL_UNSIGNED_SHORT                 0x1403
#define GL_INT                            0x1404
#define GL_UNSIGNED_INT                   0x1405
#define GL_FLOAT                          0x1406

/* matrix modes */
#define GL_MODELVIEW                      0x1700
#define GL_PROJECTION                     0x1701
#define GL_TEXTURE                        0x1702

/* pixel formats */
#define GL_COLOR_INDEX                    0x1900
#define GL_DEPTH_COMPONENT                0x1902
#define GL_RED                            0x1903
#define GL_GREEN                          0x1904
#define GL_BLUE                           0x1905
#define GL_ALPHA                          0x1906
#define GL_RGB                            0x1907
#define GL_RGBA                           0x1908
#define GL_LUMINANCE                      0x1909
#define GL_LUMINANCE_ALPHA                0x190A

/* polygon modes and shading */
#define GL_POINT                          0x1B00
#define GL_LINE                           0x1B01
#define GL_FILL                           0x1B02
#define GL_FLAT                           0x1D00
#define GL_SMOOTH                         0x1D01

/* strings */
#define GL_VENDOR                         0x1F00
#define GL_RENDERER                       0x1F01
#define GL_VERSION                        0x1F02
#define GL_EXTENSIONS                     0x1F03

/* texture environment */
#define GL_REPLACE                        0x1E01
#define GL_MODULATE                       0x2100
#define GL_DECAL                          0x2101
#define GL_TEXTURE_ENV_MODE               0x2200
#define GL_TEXTURE_ENV_COLOR              0x2201
#define GL_TEXTURE_ENV                    0x2300

/* filters and wrap modes */
#define GL_NEAREST                        0x2600
#define GL_LINEAR                         0x2601
#define GL_NEAREST_MIPMAP_NEAREST         0x2700
#define GL_LINEAR_MIPMAP_NEAREST          0x2701
#define GL_NEAREST_MIPMAP_LINEAR          0x2702
#define GL_LINEAR_MIPMAP_LINEAR           0x2703
#define GL_TEXTURE_MAG_FILTER             0x2800
#define GL_TEXTURE_MIN_FILTER             0x2801
#define GL_TEXTURE_WRAP_S                 0x2802
#define GL_TEXTURE_WRAP_T                 0x2803
#define GL_CLAMP                          0x2900
#define GL_REPEAT                         0x2901

/* polygon offset (GL 1.1) */
#define GL_POLYGON_OFFSET_UNITS           0x2A00
#define GL_POLYGON_OFFSET_FILL            0x8037
#define GL_POLYGON_OFFSET_FACTOR          0x8038

/* sized internal formats (GL 1.1); Quake II's gl_texturesolidmode/alphamode offer most */
#define GL_R3_G3_B2                       0x2A10
#define GL_ALPHA4                         0x803B
#define GL_ALPHA8                         0x803C
#define GL_LUMINANCE4                     0x803F
#define GL_LUMINANCE8                     0x8040
#define GL_LUMINANCE4_ALPHA4              0x8043
#define GL_LUMINANCE8_ALPHA8              0x8045
#define GL_INTENSITY                      0x8049
#define GL_INTENSITY4                     0x804A
#define GL_INTENSITY8                     0x804B
#define GL_RGB4                           0x804F
#define GL_RGB5                           0x8050
#define GL_RGB8                           0x8051
#define GL_RGBA2                          0x8055
#define GL_RGBA4                          0x8056
#define GL_RGB5_A1                        0x8057
#define GL_RGBA8                          0x8058
#define GL_TEXTURE_BINDING_2D             0x8069

/* extensions the 3dfx builds advertise, and the names the probe asks about */
#define GL_BGR_EXT                        0x80E0
#define GL_BGRA_EXT                       0x80E1
#define GL_COLOR_INDEX8_EXT               0x80E5
#define GL_SHARED_TEXTURE_PALETTE_EXT     0x81FB
#define GL_TEXTURE0_SGIS                  0x835E
#define GL_TEXTURE1_SGIS                  0x835F
#define GL_TEXTURE0_ARB                   0x84C0
#define GL_TEXTURE1_ARB                   0x84C1

/* the invalid enum the probe passes on purpose (no GL name has this value) */
#define PGL_BOGUS_ENUM                    0x1234

/* flags */
#define PGLF_M1   1
#define PGLF_EXT  2
#define PGLF_WGL  4

#ifndef APIENTRY
#define APIENTRY __stdcall
#endif

#define PGL_V(X) \
  X(glAlphaFunc, (GLenum a, GLclampf b), (a, b), "ef", 8, PGLF_M1) \
  X(glBegin, (GLenum a), (a), "e", 4, PGLF_M1) \
  X(glBindTexture, (GLenum a, GLuint b), (a, b), "eu", 8, PGLF_M1) \
  X(glBlendFunc, (GLenum a, GLenum b), (a, b), "ee", 8, PGLF_M1) \
  X(glClear, (GLbitfield a), (a), "x", 4, PGLF_M1) \
  X(glClearColor, (GLclampf a, GLclampf b, GLclampf c, GLclampf d), (a, b, c, d), "ffff", 16, PGLF_M1) \
  X(glClearDepth, (GLclampd a), (a), "d", 8, 0) \
  X(glColor3f, (GLfloat a, GLfloat b, GLfloat c), (a, b, c), "fff", 12, PGLF_M1) \
  X(glColor3fv, (const GLfloat *a), (a), "F3", 4, PGLF_M1) \
  X(glColor3ub, (GLubyte a, GLubyte b, GLubyte c), (a, b, c), "uuu", 12, 0) \
  X(glColor3ubv, (const GLubyte *a), (a), "B3", 4, 0) \
  X(glColor4f, (GLfloat a, GLfloat b, GLfloat c, GLfloat d), (a, b, c, d), "ffff", 16, PGLF_M1) \
  X(glColor4fv, (const GLfloat *a), (a), "F4", 4, PGLF_M1) \
  X(glColor4ub, (GLubyte a, GLubyte b, GLubyte c, GLubyte d), (a, b, c, d), "uuuu", 16, 0) \
  X(glColor4ubv, (const GLubyte *a), (a), "B4", 4, PGLF_M1) \
  X(glColorMask, (GLboolean a, GLboolean b, GLboolean c, GLboolean d), (a, b, c, d), "uuuu", 16, 0) \
  X(glCullFace, (GLenum a), (a), "e", 4, PGLF_M1) \
  X(glDeleteTextures, (GLsizei a, const GLuint *b), (a, b), "ip", 8, PGLF_M1) \
  X(glDepthFunc, (GLenum a), (a), "e", 4, PGLF_M1) \
  X(glDepthMask, (GLboolean a), (a), "u", 4, PGLF_M1) \
  X(glDepthRange, (GLclampd a, GLclampd b), (a, b), "dd", 16, PGLF_M1) \
  X(glDisable, (GLenum a), (a), "e", 4, PGLF_M1) \
  X(glDrawBuffer, (GLenum a), (a), "e", 4, PGLF_M1) \
  X(glEnable, (GLenum a), (a), "e", 4, PGLF_M1) \
  X(glFogf, (GLenum a, GLfloat b), (a, b), "ef", 8, 0) \
  X(glFogfv, (GLenum a, const GLfloat *b), (a, b), "eF4", 8, 0) \
  X(glFogi, (GLenum a, GLint b), (a, b), "ei", 8, 0) \
  X(glFrontFace, (GLenum a), (a), "e", 4, 0) \
  X(glFrustum, (GLdouble a, GLdouble b, GLdouble c, GLdouble d, GLdouble e, GLdouble f), (a, b, c, d, e, f), "dddddd", 48, PGLF_M1) \
  X(glGenTextures, (GLsizei a, GLuint *b), (a, b), "ip", 8, 0) \
  X(glGetBooleanv, (GLenum a, GLboolean *b), (a, b), "ep", 8, 0) \
  X(glGetFloatv, (GLenum a, GLfloat *b), (a, b), "ep", 8, PGLF_M1) \
  X(glGetIntegerv, (GLenum a, GLint *b), (a, b), "ep", 8, 0) \
  X(glGetTexLevelParameteriv, (GLenum a, GLint b, GLenum c, GLint *d), (a, b, c, d), "eiep", 16, 0) \
  X(glHint, (GLenum a, GLenum b), (a, b), "ee", 8, 0) \
  X(glLoadMatrixf, (const GLfloat *a), (a), "M", 4, PGLF_M1) \
  X(glMatrixMode, (GLenum a), (a), "e", 4, PGLF_M1) \
  X(glMultMatrixf, (const GLfloat *a), (a), "M", 4, 0) \
  X(glOrtho, (GLdouble a, GLdouble b, GLdouble c, GLdouble d, GLdouble e, GLdouble f), (a, b, c, d, e, f), "dddddd", 48, PGLF_M1) \
  X(glPixelStorei, (GLenum a, GLint b), (a, b), "ei", 8, 0) \
  X(glPolygonMode, (GLenum a, GLenum b), (a, b), "ee", 8, PGLF_M1) \
  X(glPolygonOffset, (GLfloat a, GLfloat b), (a, b), "ff", 8, 0) \
  X(glReadBuffer, (GLenum a), (a), "e", 4, 0) \
  X(glReadPixels, (GLint a, GLint b, GLsizei c, GLsizei d, GLenum e, GLenum f, GLvoid *g), (a, b, c, d, e, f, g), "iiiieep", 28, PGLF_M1) \
  X(glRotatef, (GLfloat a, GLfloat b, GLfloat c, GLfloat d), (a, b, c, d), "ffff", 16, PGLF_M1) \
  X(glScalef, (GLfloat a, GLfloat b, GLfloat c), (a, b, c), "fff", 12, PGLF_M1) \
  X(glScissor, (GLint a, GLint b, GLsizei c, GLsizei d), (a, b, c, d), "iiii", 16, PGLF_M1) \
  X(glShadeModel, (GLenum a), (a), "e", 4, PGLF_M1) \
  X(glTexCoord2f, (GLfloat a, GLfloat b), (a, b), "ff", 8, PGLF_M1) \
  X(glTexCoord2fv, (const GLfloat *a), (a), "F2", 4, 0) \
  X(glTexEnvf, (GLenum a, GLenum b, GLfloat c), (a, b, c), "eef", 12, PGLF_M1) \
  X(glTexEnvfv, (GLenum a, GLenum b, const GLfloat *c), (a, b, c), "eeF4", 12, 0) \
  X(glTexEnvi, (GLenum a, GLenum b, GLint c), (a, b, c), "eei", 12, 0) \
  X(glTexImage2D, (GLenum a, GLint b, GLint c, GLsizei d, GLsizei e, GLint f, GLenum g, GLenum h, const GLvoid *i), (a, b, c, d, e, f, g, h, i), "eixiiieep", 36, PGLF_M1) \
  X(glTexParameterf, (GLenum a, GLenum b, GLfloat c), (a, b, c), "eef", 12, PGLF_M1) \
  X(glTexParameteri, (GLenum a, GLenum b, GLint c), (a, b, c), "eei", 12, 0) \
  X(glTexSubImage2D, (GLenum a, GLint b, GLint c, GLint d, GLsizei e, GLsizei f, GLenum g, GLenum h, const GLvoid *i), (a, b, c, d, e, f, g, h, i), "eiiiiieep", 36, PGLF_M1) \
  X(glTranslatef, (GLfloat a, GLfloat b, GLfloat c), (a, b, c), "fff", 12, PGLF_M1) \
  X(glVertex2f, (GLfloat a, GLfloat b), (a, b), "ff", 8, PGLF_M1) \
  X(glVertex2i, (GLint a, GLint b), (a, b), "ii", 8, 0) \
  X(glVertex3f, (GLfloat a, GLfloat b, GLfloat c), (a, b, c), "fff", 12, PGLF_M1) \
  X(glVertex3fv, (const GLfloat *a), (a), "F3", 4, PGLF_M1) \
  X(glVertex4f, (GLfloat a, GLfloat b, GLfloat c, GLfloat d), (a, b, c, d), "ffff", 16, 0) \
  X(glViewport, (GLint a, GLint b, GLsizei c, GLsizei d), (a, b, c, d), "iiii", 16, PGLF_M1) \
  X(glColorTableEXT, (GLenum a, GLenum b, GLsizei c, GLenum d, GLenum e, const GLvoid *f), (a, b, c, d, e, f), "eeieep", 24, PGLF_EXT) \
  X(glSelectTextureSGIS, (GLenum a), (a), "e", 4, PGLF_EXT) \
  X(glMTexCoord2fSGIS, (GLenum a, GLfloat b, GLfloat c), (a, b, c), "eff", 12, PGLF_EXT) \
  X(glMTexCoord2fvSGIS, (GLenum a, const GLfloat *b), (a, b), "eF2", 8, PGLF_EXT) \
  X(gl3DfxSetPaletteEXT, (GLuint *a), (a), "p", 4, PGLF_EXT)

#define PGL_V0(X) \
  X(glEnd, PGLF_M1) \
  X(glFinish, PGLF_M1) \
  X(glFlush, 0) \
  X(glLoadIdentity, PGLF_M1) \
  X(glPopMatrix, PGLF_M1) \
  X(glPushMatrix, PGLF_M1)

#define PGL_R(X) \
  X(const GLubyte *, glGetString, (GLenum a), (a), "e", 'p', 4, PGLF_M1) \
  X(GLboolean, glIsEnabled, (GLenum a), (a), "e", 'u', 4, 0) \
  X(GLboolean, glIsTexture, (GLuint a), (a), "u", 'u', 4, 0) \
  X(int, wglChoosePixelFormat, (HDC a, const PIXELFORMATDESCRIPTOR *b), (a, b), "pp", 'i', 8, PGLF_M1 | PGLF_WGL) \
  X(BOOL, wglSetPixelFormat, (HDC a, int b, const PIXELFORMATDESCRIPTOR *c), (a, b, c), "pip", 'i', 12, PGLF_M1 | PGLF_WGL) \
  X(int, wglDescribePixelFormat, (HDC a, int b, UINT c, PIXELFORMATDESCRIPTOR *d), (a, b, c, d), "piup", 'i', 16, PGLF_M1 | PGLF_WGL) \
  X(int, wglGetPixelFormat, (HDC a), (a), "p", 'i', 4, PGLF_WGL) \
  X(HGLRC, wglCreateContext, (HDC a), (a), "p", 'p', 4, PGLF_M1 | PGLF_WGL) \
  X(BOOL, wglMakeCurrent, (HDC a, HGLRC b), (a, b), "pp", 'i', 8, PGLF_M1 | PGLF_WGL) \
  X(BOOL, wglDeleteContext, (HGLRC a), (a), "p", 'i', 4, PGLF_M1 | PGLF_WGL) \
  X(BOOL, wglSwapBuffers, (HDC a), (a), "p", 'i', 4, PGLF_M1 | PGLF_WGL) \
  X(PROC, wglGetProcAddress, (LPCSTR a), (a), "s", 'p', 4, PGLF_M1 | PGLF_WGL) \
  X(BOOL, wglSwapIntervalEXT, (int a), (a), "i", 'i', 4, PGLF_EXT)

#define PGL_R0(X) \
  X(GLenum, glGetError, 'x', PGLF_M1) \
  X(HGLRC, wglGetCurrentContext, 'p', PGLF_M1 | PGLF_WGL) \
  X(HDC, wglGetCurrentDC, 'p', PGLF_M1 | PGLF_WGL)

#endif /* MGLPROBE_GL_H */
