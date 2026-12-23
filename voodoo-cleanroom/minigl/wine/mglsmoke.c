/* SPDX-License-Identifier: MIT */
/*
 * mglsmoke.c - mglx's smoke test under Wine (plan section 6.3, WP9). Part of mglx
 * (voodoo-cleanroom/minigl), MIT licence: see ../README.md.
 *
 * mglsmoke loads ./mglx.dll over g2rec's FAKE glide2x.dll (voodoo-cleanroom/voodoo2/tools/
 * g2rec: it logs every Glide call and answers it itself, so no Voodoo is needed), draws the
 * shapes of a Quake II frame with the GL calls Quake II's renderer makes, and then reads
 * both logs back: g2rec's (what reached Glide) and mglx's (STUB/UNSUPPORTED lines, the
 * summary).
 *
 *   mglsmoke.exe [main]       three load/draw/unload cycles and every check  -> smoke_main.txt
 *   mglsmoke.exe strict       MGLX_STRICT=1: one frame, then a stub: exit 3  -> smoke_strict.txt
 *   mglsmoke.exe strictcheck  reads what the strict run left behind           -> smoke_strictcheck.txt
 *
 * Each check prints "ok <name>" or "FAIL <name>: <what>"; the last line is
 * "RESULT pass=N fail=M", and the exit code is 1 when any check failed. run.sh runs the
 * three modes under Wine; tests/python/test_minigl_wine.py runs run.sh in a container.
 *
 * What a cycle does (plan 6.3): LoadLibrary; GetProcAddress for every name in exports.txt
 * (and, in cycle 1, every ordinal); the pixel-format calls; wglCreateContext and
 * wglMakeCurrent on a 640x480 window; the four glGetString answers, byte for byte;
 * wglGetProcAddress for the six extension names; Quake II's default state and texture
 * uploads; frame 1 (the 2D setup, the depth-only clear with GL_DEPTH_TEST off, world
 * polygons with lightmap multitexture, a lightmap glTexSubImage2D between two draws of that
 * lightmap, a clipped triangle, the sky as GL_QUADS, an alias model as a strip and a fan,
 * a sprite quad, 300 particles in one glBegin(GL_TRIANGLES), an alpha surface,
 * R_PolyBlend's full-screen quad with texturing off, then the 2D: a picture, console text
 * and a fill); frame 2; WM_ACTIVATEAPP both ways; unknown wglGetProcAddress names and two
 * stubs (the only lines that may say "!!!"); then glDeleteTextures, wglMakeCurrent(NULL),
 * wglDeleteContext, ReleaseDC, DestroyWindow and FreeLibrary. Cycle 1 also clears with a
 * scissor box, a viewport, a colour-only mask and a depth mask off; cycle 2 sets the
 * palette with glColorTableEXT instead of gl3DfxSetPaletteEXT.
 *
 * From wglCreateContext to wglDeleteContext the x87 control word is 0x007F (24-bit
 * precision, as Quake II runs), so nothing is computed in that stretch: every vertex,
 * colour and texel is prepared before it, and every expected value is computed after it,
 * in double. A step is located in the logs by the two logs' sizes, taken before and after
 * it (g2rec writes each line at once with G2REC_FLUSH=1; mglx writes each line at once).
 *
 * Which GL calls, states and values Quake II's renderer uses was read from id's GPL source;
 * no text of it is here. The Glide values come from ../src/mgl_glide.h, mglx's own
 * declaration (tests/python/test_minigl_build.py compares it with the Glide fork's headers).
 */
#include <windows.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdarg.h>
#include <math.h>
#include "../src/mgl_glide.h"

/* ==== GL 1.1 and extension values (the numbers the API defines) ========================== */
typedef unsigned int GLenum;
typedef unsigned char GLboolean;
typedef unsigned int GLbitfield;
typedef int GLint;
typedef int GLsizei;
typedef unsigned int GLuint;
typedef float GLfloat;
typedef float GLclampf;
typedef double GLdouble;
typedef double GLclampd;
typedef unsigned char GLubyte;
typedef void GLvoid;

#define GL_NO_ERROR              0
#define GL_TRIANGLES             0x0004
#define GL_TRIANGLE_STRIP        0x0005
#define GL_TRIANGLE_FAN          0x0006
#define GL_QUADS                 0x0007
#define GL_POLYGON               0x0009
#define GL_DEPTH_BUFFER_BIT      0x0100
#define GL_COLOR_BUFFER_BIT      0x4000
#define GL_LEQUAL                0x0203
#define GL_GREATER               0x0204
#define GL_SRC_ALPHA             0x0302
#define GL_ONE_MINUS_SRC_ALPHA   0x0303
#define GL_FRONT                 0x0404
#define GL_BACK                  0x0405
#define GL_FRONT_AND_BACK        0x0408
#define GL_CULL_FACE             0x0B44
#define GL_FOG                   0x0B60
#define GL_DEPTH_TEST            0x0B71
#define GL_MODELVIEW_MATRIX      0x0BA6
#define GL_ALPHA_TEST            0x0BC0
#define GL_BLEND                 0x0BE2
#define GL_SCISSOR_TEST          0x0C11
#define GL_TEXTURE_2D            0x0DE1
#define GL_UNSIGNED_BYTE         0x1401
#define GL_MODELVIEW             0x1700
#define GL_PROJECTION            0x1701
#define GL_COLOR_INDEX           0x1900
#define GL_RGB                   0x1907
#define GL_RGBA                  0x1908
#define GL_FILL                  0x1B02
#define GL_FLAT                  0x1D00
#define GL_SMOOTH                0x1D01
#define GL_REPLACE               0x1E01
#define GL_VENDOR                0x1F00
#define GL_RENDERER              0x1F01
#define GL_VERSION               0x1F02
#define GL_EXTENSIONS            0x1F03
#define GL_MODULATE              0x2100
#define GL_TEXTURE_ENV_MODE      0x2200
#define GL_TEXTURE_ENV           0x2300
#define GL_LINEAR                0x2601
#define GL_LINEAR_MIPMAP_NEAREST 0x2701
#define GL_TEXTURE_MAG_FILTER    0x2800
#define GL_TEXTURE_MIN_FILTER    0x2801
#define GL_TEXTURE_WRAP_S        0x2802
#define GL_TEXTURE_WRAP_T        0x2803
#define GL_REPEAT                0x2901
#define GL_COLOR_INDEX8_EXT      0x80E5
#define GL_SHARED_TEXTURE_PALETTE_EXT 0x81FB
#define GL_TEXTURE0_SGIS         0x835E
#define GL_TEXTURE1_SGIS         0x835F

/* every export mglsmoke calls, by name (wingdi.h declares opengl32's wgl* functions: these
   are pointers into mglx with names of their own, so nothing imports opengl32) */
#define GL_FUNCS(X) \
    X(void, glAlphaFunc, (GLenum, GLclampf)) \
    X(void, glBegin, (GLenum)) \
    X(void, glBindTexture, (GLenum, GLuint)) \
    X(void, glBlendFunc, (GLenum, GLenum)) \
    X(void, glClear, (GLbitfield)) \
    X(void, glClearColor, (GLclampf, GLclampf, GLclampf, GLclampf)) \
    X(void, glColor3f, (GLfloat, GLfloat, GLfloat)) \
    X(void, glColor4f, (GLfloat, GLfloat, GLfloat, GLfloat)) \
    X(void, glColor4fv, (const GLfloat *)) \
    X(void, glColor4ubv, (const GLubyte *)) \
    X(void, glCullFace, (GLenum)) \
    X(void, glDeleteTextures, (GLsizei, const GLuint *)) \
    X(void, glDepthFunc, (GLenum)) \
    X(void, glDepthMask, (GLboolean)) \
    X(void, glDepthRange, (GLclampd, GLclampd)) \
    X(void, glDisable, (GLenum)) \
    X(void, glDrawBuffer, (GLenum)) \
    X(void, glEnable, (GLenum)) \
    X(void, glEnd, (void)) \
    X(void, glFrustum, (GLdouble, GLdouble, GLdouble, GLdouble, GLdouble, GLdouble)) \
    X(GLuint, glGenLists, (GLsizei)) \
    X(GLenum, glGetError, (void)) \
    X(void, glGetFloatv, (GLenum, GLfloat *)) \
    X(const GLubyte *, glGetString, (GLenum)) \
    X(GLboolean, glIsEnabled, (GLenum)) \
    X(void, glLoadIdentity, (void)) \
    X(void, glLoadMatrixf, (const GLfloat *)) \
    X(void, glMatrixMode, (GLenum)) \
    X(void, glOrtho, (GLdouble, GLdouble, GLdouble, GLdouble, GLdouble, GLdouble)) \
    X(void, glPolygonMode, (GLenum, GLenum)) \
    X(void, glPopMatrix, (void)) \
    X(void, glPushMatrix, (void)) \
    X(void, glRotatef, (GLfloat, GLfloat, GLfloat, GLfloat)) \
    X(void, glScissor, (GLint, GLint, GLsizei, GLsizei)) \
    X(void, glShadeModel, (GLenum)) \
    X(void, glTexCoord2f, (GLfloat, GLfloat)) \
    X(void, glTexEnvf, (GLenum, GLenum, GLfloat)) \
    X(void, glTexImage2D, (GLenum, GLint, GLint, GLsizei, GLsizei, GLint, GLenum, GLenum, \
                           const GLvoid *)) \
    X(void, glTexParameterf, (GLenum, GLenum, GLfloat)) \
    X(void, glTexSubImage2D, (GLenum, GLint, GLint, GLint, GLsizei, GLsizei, GLenum, GLenum, \
                              const GLvoid *)) \
    X(void, glTranslatef, (GLfloat, GLfloat, GLfloat)) \
    X(void, glVertex2f, (GLfloat, GLfloat)) \
    X(void, glVertex3fv, (const GLfloat *)) \
    X(void, glViewport, (GLint, GLint, GLsizei, GLsizei)) \
    X(int, wglChoosePixelFormat, (HDC, const PIXELFORMATDESCRIPTOR *)) \
    X(BOOL, wglSetPixelFormat, (HDC, int, const PIXELFORMATDESCRIPTOR *)) \
    X(int, wglDescribePixelFormat, (HDC, int, UINT, PIXELFORMATDESCRIPTOR *)) \
    X(HGLRC, wglCreateContext, (HDC)) \
    X(BOOL, wglMakeCurrent, (HDC, HGLRC)) \
    X(BOOL, wglDeleteContext, (HGLRC)) \
    X(HGLRC, wglGetCurrentContext, (void)) \
    X(HDC, wglGetCurrentDC, (void)) \
    X(PROC, wglGetProcAddress, (LPCSTR)) \
    X(BOOL, wglSwapBuffers, (HDC))

#define X_TYPE(r, n, a) typedef r (WINAPI *T_##n) a;
GL_FUNCS(X_TYPE)
#define X_VAR(r, n, a) static T_##n p_##n;
GL_FUNCS(X_VAR)

/* the six names only wglGetProcAddress answers (exports.txt rows with ordinal "-") */
typedef BOOL (WINAPI *T_wglSwapIntervalEXT)(int);
typedef void (WINAPI *T_glColorTableEXT)(GLenum, GLenum, GLsizei, GLenum, GLenum, const GLvoid *);
typedef void (WINAPI *T_glSelectTextureSGIS)(GLenum);
typedef void (WINAPI *T_glMTexCoord2fSGIS)(GLenum, GLfloat, GLfloat);
typedef void (WINAPI *T_glMTexCoord2fvSGIS)(GLenum, const GLfloat *);
typedef void (WINAPI *T_gl3DfxSetPaletteEXT)(GLuint *);
static T_wglSwapIntervalEXT p_wglSwapIntervalEXT;
static T_glColorTableEXT p_glColorTableEXT;
static T_glSelectTextureSGIS p_glSelectTextureSGIS;
static T_glMTexCoord2fSGIS p_glMTexCoord2fSGIS;
static T_glMTexCoord2fvSGIS p_glMTexCoord2fvSGIS;
static T_gl3DfxSetPaletteEXT p_gl3DfxSetPaletteEXT;
static const char *const ext_names[6] = {
    "wglSwapIntervalEXT", "glColorTableEXT", "glSelectTextureSGIS", "glMTexCoord2fSGIS",
    "glMTexCoord2fvSGIS", "gl3DfxSetPaletteEXT"
};
/* names no game gets from mglx's wglGetProcAddress: NULL and one UNSUPPORTED line each */
static const char *const bad_names[3] = {
    "glActiveTextureARB", "wglGetExtensionsStringARB", "glBegin"
};

/* ==== output ============================================================================== */
static char g_dir[MAX_PATH];        /* the exe's folder, with its trailing backslash */
static char g_g2log[MAX_PATH + 64], g_mxlog[MAX_PATH + 64];
static FILE *g_outf;
static int g_pass, g_fail;
static char g_why[2048];            /* what the check being made found wrong; "" = nothing */

static void say(const char *fmt, ...)
{
    char buf[4096];
    va_list ap;
    va_start(ap, fmt);
    vsnprintf(buf, sizeof buf, fmt, ap);
    va_end(ap);
    buf[sizeof buf - 1] = 0;
    fputs(buf, stdout);
    fflush(stdout);
    if (g_outf) {
        fputs(buf, g_outf);
        fflush(g_outf);
    }
}

/* note one thing wrong with the current check (the first few are kept) */
static void W(const char *fmt, ...)
{
    char buf[512];
    size_t n = strlen(g_why);
    va_list ap;
    va_start(ap, fmt);
    vsnprintf(buf, sizeof buf, fmt, ap);
    va_end(ap);
    buf[sizeof buf - 1] = 0;
    if (n > sizeof g_why - 600)
        return;
    if (n)
        strcat(g_why, "; ");
    strcat(g_why, buf);
}

static void done(const char *fmt, ...)
{
    char name[256];
    va_list ap;
    va_start(ap, fmt);
    vsnprintf(name, sizeof name, fmt, ap);
    va_end(ap);
    name[sizeof name - 1] = 0;
    if (g_why[0]) {
        g_fail++;
        say("FAIL %s: %s\n", name, g_why);
    } else {
        g_pass++;
        say("ok %s\n", name);
    }
    g_why[0] = 0;
}

/* ==== MD5 (RFC 1321), for the texels and palettes g2rec hashes ============================ */
typedef struct {
    unsigned h[4];
    unsigned long long n;
    unsigned char b[64];
} Md5;
static const unsigned md5_k[64] = {
    0xd76aa478, 0xe8c7b756, 0x242070db, 0xc1bdceee, 0xf57c0faf, 0x4787c62a, 0xa8304613, 0xfd469501,
    0x698098d8, 0x8b44f7af, 0xffff5bb1, 0x895cd7be, 0x6b901122, 0xfd987193, 0xa679438e, 0x49b40821,
    0xf61e2562, 0xc040b340, 0x265e5a51, 0xe9b6c7aa, 0xd62f105d, 0x02441453, 0xd8a1e681, 0xe7d3fbc8,
    0x21e1cde6, 0xc33707d6, 0xf4d50d87, 0x455a14ed, 0xa9e3e905, 0xfcefa3f8, 0x676f02d9, 0x8d2a4c8a,
    0xfffa3942, 0x8771f681, 0x6d9d6122, 0xfde5380c, 0xa4beea44, 0x4bdecfa9, 0xf6bb4b60, 0xbebfbc70,
    0x289b7ec6, 0xeaa127fa, 0xd4ef3085, 0x04881d05, 0xd9d4d039, 0xe6db99e5, 0x1fa27cf8, 0xc4ac5665,
    0xf4292244, 0x432aff97, 0xab9423a7, 0xfc93a039, 0x655b59c3, 0x8f0ccc92, 0xffeff47d, 0x85845dd1,
    0x6fa87e4f, 0xfe2ce6e0, 0xa3014314, 0x4e0811a1, 0xf7537e82, 0xbd3af235, 0x2ad7d2bb, 0xeb86d391
};
static const unsigned char md5_r[16] = { 7, 12, 17, 22, 5, 9, 14, 20, 4, 11, 16, 23, 6, 10, 15, 21 };

static void md5_block(Md5 *m, const unsigned char *p)
{
    unsigned w[16], a = m->h[0], b = m->h[1], c = m->h[2], d = m->h[3], f, t;
    int i, g;
    for (i = 0; i < 16; i++)
        w[i] = (unsigned)p[4 * i] | (unsigned)p[4 * i + 1] << 8 | (unsigned)p[4 * i + 2] << 16 |
               (unsigned)p[4 * i + 3] << 24;
    for (i = 0; i < 64; i++) {
        if (i < 16) {
            f = (b & c) | (~b & d);
            g = i;
        } else if (i < 32) {
            f = (d & b) | (~d & c);
            g = (5 * i + 1) & 15;
        } else if (i < 48) {
            f = b ^ c ^ d;
            g = (3 * i + 5) & 15;
        } else {
            f = c ^ (b | ~d);
            g = (7 * i) & 15;
        }
        t = d;
        d = c;
        c = b;
        f = a + f + md5_k[i] + w[g];
        {
            int s = md5_r[(i >> 4) * 4 + (i & 3)];
            b = b + ((f << s) | (f >> (32 - s)));
        }
        a = t;
    }
    m->h[0] += a;
    m->h[1] += b;
    m->h[2] += c;
    m->h[3] += d;
}

static void md5_init(Md5 *m)
{
    m->h[0] = 0x67452301;
    m->h[1] = 0xefcdab89;
    m->h[2] = 0x98badcfe;
    m->h[3] = 0x10325476;
    m->n = 0;
}

static void md5_upd(Md5 *m, const void *data, size_t n)
{
    const unsigned char *p = (const unsigned char *)data;
    while (n--) {
        m->b[m->n & 63] = *p++;
        m->n++;
        if (!(m->n & 63))
            md5_block(m, m->b);
    }
}

static void md5_hex(Md5 *m, char out[33])
{
    unsigned long long bits = m->n * 8;
    unsigned char pad = 0x80, z = 0, len[8];
    int i;
    md5_upd(m, &pad, 1);
    while ((m->n & 63) != 56)
        md5_upd(m, &z, 1);
    for (i = 0; i < 8; i++)
        len[i] = (unsigned char)(bits >> (8 * i));
    md5_upd(m, len, 8);
    for (i = 0; i < 16; i++)
        sprintf(out + 2 * i, "%02x", (m->h[i >> 2] >> (8 * (i & 3))) & 255);
    out[32] = 0;
}

static void md5_of(const void *p, size_t n, char out[33])
{
    Md5 m;
    md5_init(&m);
    md5_upd(&m, p, n);
    md5_hex(&m, out);
}

/* ==== double matrix arithmetic, GL's conventions (column-major) =========================== */
typedef struct {
    double m[16];
} M4;
static const double PI = 3.14159265358979323846;

static void m_ident(M4 *a)
{
    int i;
    for (i = 0; i < 16; i++)
        a->m[i] = (i % 5) == 0;
}

static void m_mul(M4 *r, const M4 *a, const M4 *b)     /* r = a b */
{
    M4 t;
    int c, i, k;
    for (c = 0; c < 4; c++)
        for (i = 0; i < 4; i++) {
            double s = 0;
            for (k = 0; k < 4; k++)
                s += a->m[k * 4 + i] * b->m[c * 4 + k];
            t.m[c * 4 + i] = s;
        }
    *r = t;
}

static void m_rot(M4 *a, double deg, double x, double y, double z)
{
    double l = sqrt(x * x + y * y + z * z), c, s;
    M4 r;
    if (l == 0)
        return;                     /* GL leaves a zero axis undefined; mglx changes nothing */
    x /= l;
    y /= l;
    z /= l;
    c = cos(deg * PI / 180);
    s = sin(deg * PI / 180);
    m_ident(&r);
    r.m[0] = x * x * (1 - c) + c;
    r.m[1] = y * x * (1 - c) + z * s;
    r.m[2] = x * z * (1 - c) - y * s;
    r.m[4] = x * y * (1 - c) - z * s;
    r.m[5] = y * y * (1 - c) + c;
    r.m[6] = y * z * (1 - c) + x * s;
    r.m[8] = x * z * (1 - c) + y * s;
    r.m[9] = y * z * (1 - c) - x * s;
    r.m[10] = z * z * (1 - c) + c;
    m_mul(a, a, &r);
}

static void m_trans(M4 *a, double x, double y, double z)
{
    int i;
    for (i = 0; i < 4; i++)
        a->m[12 + i] += a->m[i] * x + a->m[4 + i] * y + a->m[8 + i] * z;
}

static void m_frustum(M4 *a, double l, double r, double b, double t, double n, double f)
{
    m_ident(a);
    a->m[0] = 2 * n / (r - l);
    a->m[5] = 2 * n / (t - b);
    a->m[8] = (r + l) / (r - l);
    a->m[9] = (t + b) / (t - b);
    a->m[10] = -(f + n) / (f - n);
    a->m[11] = -1;
    a->m[14] = -2 * f * n / (f - n);
    a->m[15] = 0;
}

static void m_ortho(M4 *a, double l, double r, double b, double t, double n, double f)
{
    m_ident(a);
    a->m[0] = 2 / (r - l);
    a->m[5] = 2 / (t - b);
    a->m[10] = -2 / (f - n);
    a->m[12] = -(r + l) / (r - l);
    a->m[13] = -(t + b) / (t - b);
    a->m[14] = -(f + n) / (f - n);
}

static void m_apply(const M4 *a, const double in[4], double out[4])
{
    int i;
    for (i = 0; i < 4; i++)
        out[i] = a->m[i] * in[0] + a->m[4 + i] * in[1] + a->m[8 + i] * in[2] + a->m[12 + i] * in[3];
}

/* object coordinates of an eye-space point, under a rigid modelview [R t]: R^T (e - t) */
static void eye_to_obj(const M4 *mv, const double e[3], float o[3])
{
    double d[3];
    int i;
    for (i = 0; i < 3; i++)
        d[i] = e[i] - mv->m[12 + i];
    for (i = 0; i < 3; i++)
        o[i] = (float)(mv->m[i * 4 + 0] * d[0] + mv->m[i * 4 + 1] * d[1] + mv->m[i * 4 + 2] * d[2]);
}

/* the window position Glide should get: GL's transform, the viewport and depth range, and
   mglx's upper-left origin (y measured down from the top of the 480-line window) */
typedef struct {
    double x, y, ooz, oow;
} Win;

static Win project(const M4 *P, const M4 *MV, const double vp[4], double dn, double df,
                   const float o[3])
{
    double v[4], e[4], c[4];
    Win w;
    v[0] = o[0];
    v[1] = o[1];
    v[2] = o[2];
    v[3] = 1;
    m_apply(MV, v, e);
    m_apply(P, e, c);
    w.x = vp[0] + vp[2] * (c[0] / c[3] + 1) / 2;
    w.y = 480 - (vp[1] + vp[3] * (c[1] / c[3] + 1) / 2);
    w.ooz = 65535.0 * (dn + (df - dn) * (c[2] / c[3] + 1) / 2);
    w.oow = 1 / c[3];
    return w;
}

/* a 2D point in Quake II's 640x480 ortho */
static Win project2d(double x, double y)
{
    Win w;
    w.x = x;
    w.y = y;
    w.ooz = 32767.5;
    w.oow = 1;
    return w;
}

/* ==== the scene, prepared before the draw phase ========================================== */
#define VW 640
#define VH 480

/* the textures, numbered as Quake II numbers them (lightmaps from 1024, images from 1153) */
enum { T_WALL, T_LM, T_SKY, T_SKIN, T_SPRITE, T_PART, T_CHARS, T_PIC, NTEX };
enum { K_P8, K_RGB, K_RGBA };
typedef struct {
    const char *name;
    GLuint id;
    int w, h, nlev, kind;
    GLenum minf;
    unsigned char *src[9];          /* what glTexImage2D gets per level: GL's default unpack
                                       alignment is 4, so each row starts on 4 bytes */
    unsigned char *glide[9];        /* the level in Glide's format */
    unsigned bytes[9];
    char md5[9][33];
    int fmt, large, small, aspect, tmu;
    double ts[2];                   /* GL s,t to Glide's 256-based range */
    unsigned addr[4];               /* per cycle: where it went on its TMU */
} Tex;
static Tex tex[NTEX] = {
    { "wall",     1153, 64, 64, 7, K_P8,   GL_LINEAR_MIPMAP_NEAREST, {0}, {0}, {0}, {{0}}, 0, 0, 0, 0, 0, {0, 0}, {0} },
    { "lightmap", 1024, 128, 128, 1, K_RGB, GL_LINEAR,               {0}, {0}, {0}, {{0}}, 0, 0, 0, 0, 0, {0, 0}, {0} },
    { "sky",      1154, 256, 256, 1, K_P8,  GL_LINEAR,               {0}, {0}, {0}, {{0}}, 0, 0, 0, 0, 0, {0, 0}, {0} },
    { "skin",     1155, 64, 32, 7, K_P8,   GL_LINEAR_MIPMAP_NEAREST, {0}, {0}, {0}, {{0}}, 0, 0, 0, 0, 0, {0, 0}, {0} },
    { "sprite",   1156, 32, 32, 6, K_RGBA, GL_LINEAR_MIPMAP_NEAREST, {0}, {0}, {0}, {{0}}, 0, 0, 0, 0, 0, {0, 0}, {0} },
    { "particle", 1157, 8, 8, 4, K_RGBA,   GL_LINEAR_MIPMAP_NEAREST, {0}, {0}, {0}, {{0}}, 0, 0, 0, 0, 0, {0, 0}, {0} },
    { "conchars", 1158, 128, 128, 1, K_RGBA, GL_LINEAR,             {0}, {0}, {0}, {{0}}, 0, 0, 0, 0, 0, {0, 0}, {0} },
    { "pic",      1159, 32, 32, 1, K_RGBA,  GL_LINEAR,               {0}, {0}, {0}, {{0}}, 0, 0, 0, 0, 0, {0, 0}, {0} },
};
static unsigned char lm_red[16 * 8 * 4];          /* the glTexSubImage2D rectangle */
static char lm_sub_md5[33];                        /* rows 32-39 of the lightmap after it */
static unsigned pal_dw[256];                       /* 0xAARRGGBB, what Glide gets */
static unsigned char pal_rgb[768];                 /* glColorTableEXT's GL_RGB form */
static char pal_md5[33];

static int ilog2(int n)
{
    int l = 0;
    while ((1 << l) < n)
        l++;
    return l;
}

static int lev_w(const Tex *t, int k) { return t->w >> k ? t->w >> k : 1; }
static int lev_h(const Tex *t, int k) { return t->h >> k ? t->h >> k : 1; }
static int src_bpp(const Tex *t) { return t->kind == K_P8 ? 1 : 4; }
/* bytes per source row: GL_UNPACK_ALIGNMENT is 4 unless changed (Quake II never changes it);
   a 2-texel-wide 8-bit level's row is therefore 4 bytes, not 2 */
static int src_stride(const Tex *t, int k) { return (lev_w(t, k) * src_bpp(t) + 3) & ~3; }

/* each texture's texels: different in every level and every texture (the md5 of level 0
   tells g2rec's downloads apart); RGBA components are 0 or 255 only, so every rounding
   rule a converter may use gives the same 565 or 4444 word */
static void texel(int ti, int k, int x, int y, unsigned char *p)
{
    switch (ti) {
    case T_WALL: p[0] = (unsigned char)(x * 3 + y * 5 + k * 17 + 1); break;
    case T_SKY:  p[0] = (unsigned char)((x ^ y) + 7); break;
    case T_SKIN: p[0] = (unsigned char)(x * 7 + y * 11 + k * 13 + 3); break;
    case T_LM:   p[0] = 0; p[1] = 0; p[2] = 255; p[3] = 255; break;
    case T_SPRITE:
        p[0] = (unsigned char)(((x >> 2) & 1) * 255);
        p[1] = (unsigned char)(((y >> 2) & 1) * 255);
        p[2] = (unsigned char)((k & 1) * 255);
        p[3] = (unsigned char)(((x + y) & 1) * 255);
        break;
    case T_PART:
        p[0] = 255;
        p[1] = (unsigned char)(((x + y + k) & 1) * 255);
        p[2] = 0;
        p[3] = (unsigned char)((x < 4) * 255);
        break;
    case T_CHARS:
        p[0] = p[1] = p[2] = (unsigned char)((((x >> 3) ^ (y >> 3)) & 1) * 255);
        p[3] = (unsigned char)(((x & 7) < 6) * 255);
        break;
    default: /* T_PIC */
        p[0] = (unsigned char)((x & 8) ? 255 : 0);
        p[1] = (unsigned char)((y & 8) ? 255 : 0);
        p[2] = 255;
        p[3] = 255;
        break;
    }
}

static unsigned short to565(const unsigned char *p)
{
    return (unsigned short)((p[0] >> 3) << 11 | (p[1] >> 2) << 5 | (p[2] >> 3));
}

static unsigned short to4444(const unsigned char *p)
{
    return (unsigned short)((p[3] >> 4) << 12 | (p[0] >> 4) << 8 | (p[1] >> 4) << 4 | (p[2] >> 4));
}

/* the level as Glide gets it: rows packed, w x h texels (what g2rec hashes) */
static void tex_convert(Tex *t, int k)
{
    int w = lev_w(t, k), h = lev_h(t, k), x, y, st = src_stride(t, k);
    for (y = 0; y < h; y++)
        for (x = 0; x < w; x++) {
            const unsigned char *p = t->src[k] + y * st + x * src_bpp(t);
            int i = y * w + x;
            if (t->kind == K_P8) {
                t->glide[k][i] = *p;
            } else {
                unsigned short v = t->kind == K_RGB ? to565(p) : to4444(p);
                t->glide[k][2 * i] = (unsigned char)v;
                t->glide[k][2 * i + 1] = (unsigned char)(v >> 8);
            }
        }
    t->bytes[k] = (unsigned)(w * h * (t->kind == K_P8 ? 1 : 2));
    md5_of(t->glide[k], t->bytes[k], t->md5[k]);
}

static void scene_textures(void)
{
    int ti, k, x, y, i;
    for (ti = 0; ti < NTEX; ti++) {
        Tex *t = &tex[ti];
        int big = t->w > t->h ? t->w : t->h;
        for (k = 0; k < t->nlev; k++) {
            int w = lev_w(t, k), h = lev_h(t, k), st = src_stride(t, k);
            /* the padding bytes hold 0xEE: a reader that ignores the row stride gets them */
            t->src[k] = (unsigned char *)malloc((size_t)(st * h));
            memset(t->src[k], 0xEE, (size_t)(st * h));
            t->glide[k] = (unsigned char *)malloc((size_t)(w * h * 2));
            for (y = 0; y < h; y++)
                for (x = 0; x < w; x++)
                    texel(ti, k, x, y, t->src[k] + y * st + x * src_bpp(t));
            tex_convert(t, k);
        }
        t->fmt = t->kind == K_P8 ? GR_TEXFMT_P_8 : t->kind == K_RGB ? GR_TEXFMT_RGB_565
                                                                      : GR_TEXFMT_ARGB_4444;
        t->large = 8 - ilog2(big);
        t->small = t->nlev == ilog2(big) + 1 ? 8 : t->large;
        t->aspect = GR_ASPECT_1x1 - (ilog2(t->w) - ilog2(t->h));
        t->tmu = ti == T_LM ? 1 : 0;
        if (t->w >= t->h) {
            t->ts[0] = 256;
            t->ts[1] = 256.0 * t->h / t->w;
        } else {
            t->ts[0] = 256.0 * t->w / t->h;
            t->ts[1] = 256;
        }
    }
    /* the lightmap update: a red 16x8 rectangle at (16, 32), as Quake II's dynamic light
       does with glTexSubImage2D; g2rec hashes the whole rows Glide gets */
    for (i = 0; i < 16 * 8; i++) {
        lm_red[4 * i] = 255;
        lm_red[4 * i + 1] = 0;
        lm_red[4 * i + 2] = 0;
        lm_red[4 * i + 3] = 255;
    }
    {
        unsigned char rows[8 * 128 * 2];
        for (y = 0; y < 8; y++)
            for (x = 0; x < 128; x++) {
                unsigned short v = (x >= 16 && x < 32) ? to565(lm_red) : to565(tex[T_LM].src[0]);
                rows[(y * 128 + x) * 2] = (unsigned char)v;
                rows[(y * 128 + x) * 2 + 1] = (unsigned char)(v >> 8);
            }
        md5_of(rows, sizeof rows, lm_sub_md5);
    }
    /* the palette: Quake II hands its 256 colours either as R,G,B bytes (glColorTableEXT) or,
       through its gl3DfxSetPaletteEXT wrapper, as 0xFFRRGGBB words */
    for (i = 0; i < 256; i++) {
        unsigned r = (unsigned)i, g = 255u - (unsigned)i, b = ((unsigned)i * 7u) & 255u;
        pal_rgb[3 * i] = (unsigned char)r;
        pal_rgb[3 * i + 1] = (unsigned char)g;
        pal_rgb[3 * i + 2] = (unsigned char)b;
        pal_dw[i] = 0xff000000u | r << 16 | g << 8 | b;
    }
    {
        unsigned char le[1024];
        for (i = 0; i < 256; i++) {
            le[4 * i] = (unsigned char)pal_dw[i];
            le[4 * i + 1] = (unsigned char)(pal_dw[i] >> 8);
            le[4 * i + 2] = (unsigned char)(pal_dw[i] >> 16);
            le[4 * i + 3] = (unsigned char)(pal_dw[i] >> 24);
        }
        md5_of(le, sizeof le, pal_md5);
    }
}

/* the view: Quake II's angles (pitch, yaw, roll) and origin, a 90-degree fov at 640x480 */
static const float view_org[3] = { 100, -50, 40 };
static const float view_ang[3] = { 12, 30, 0 };
static const float ent_ang[3] = { 10, 45, 5 };
static M4 P3d, P2d, MVw, MVsky, MVent, MVpb;
static float ent_org[3];
static const double vp_full[4] = { 0, 0, VW, VH };

typedef struct {
    float xyz[3], st[2], lst[2];
} WV;
static WV world[2][4];
static float clip_xyz[3][3];
static const float clip_st[3][2] = { { 0, 0 }, { 1, 0 }, { 1, 1 } };
static float sky_xyz[6][4][3];
static const float sky_st[4][2] = {
    { 1.0f / 512, 1.0f / 512 }, { 511.0f / 512, 1.0f / 512 }, { 511.0f / 512, 511.0f / 512 },
    { 1.0f / 512, 511.0f / 512 }
};
static float strip_xyz[6][3], strip_st[6][2], strip_rgba[6][4];
static float fan_xyz[5][3], fan_st[5][2], fan_rgba[5][4];
static float sprite_xyz[4][3];
static const float quad_st[4][2] = { { 0, 1 }, { 0, 0 }, { 1, 0 }, { 1, 1 } };
#define NPART 300
static float part_xyz[NPART][3][3];
static GLubyte part_rgba[NPART][4];
static const float part_st[3][2] = { { 0.0625f, 0.0625f }, { 1.0625f, 0.0625f }, { 0.0625f, 1.0625f } };
static float alpha_xyz[4][3];
static const float alpha_rgba[4] = { 0.5f, 0.5f, 0.5f, 0.375f };
static const float pb_xyz[4][3] = {
    { 10, 100, 100 }, { 10, -100, 100 }, { 10, -100, -100 }, { 10, 100, -100 }
};
static const float pb_rgba[4] = { 1.0f, 0.5f, 0.25f, 0.375f };
static float fill_rgb[3];
#define NCHR 64
static const char text1[] = "MGLSMOKE 0.1: QUAKE II FRAME SHAPES - console text 1";
static const char text2[] = "FRAME 2";
typedef struct {
    float x, y, s, t;
} Chr;
static Chr chr1[NCHR], chr2[NCHR];
static int nchr1, nchr2;

static void eye_pt(const M4 *mv, double x, double y, double z, float o[3])
{
    double e[3];
    e[0] = x;
    e[1] = y;
    e[2] = z;
    eye_to_obj(mv, e, o);
}

static int text_quads(const char *s, float x0, float y0, Chr *out)
{
    int n = 0, i;
    for (i = 0; s[i] && n < NCHR; i++) {
        int num = (unsigned char)s[i];
        if ((num & 127) == 32)
            continue;               /* Draw_Char draws nothing for a space */
        out[n].x = x0 + 8.0f * (float)i;
        out[n].y = y0;
        out[n].s = (float)(num & 15) * 0.0625f;
        out[n].t = (float)(num >> 4) * 0.0625f;
        n++;
    }
    return n;
}

static void scene_geometry(void)
{
    static const double wp[2][4][2] = {
        { { -150, 60 }, { -20, 60 }, { -20, -60 }, { -150, -60 } },
        { { 10, 50 }, { 170, 50 }, { 170, -80 }, { 10, -80 } }
    };
    static const double wz[2] = { -200, -260 };
    static const float wst[2][4][2] = {
        { { 0, 0 }, { 2, 0 }, { 2, 1.5f }, { 0, 1.5f } },
        { { 0.5f, 0 }, { 1.5f, 0 }, { 1.5f, 1 }, { 0.5f, 1 } }
    };
    static const float wlst[2][4][2] = {
        { { 0.1f, 0.2f }, { 0.4f, 0.2f }, { 0.4f, 0.35f }, { 0.1f, 0.35f } },
        { { 0.5f, 0.5f }, { 0.9f, 0.5f }, { 0.9f, 0.6f }, { 0.5f, 0.6f } }
    };
    static const float cv[4] = { 0.25f, 0.5f, 0.75f, 1.0f };
    int i, k, f;

    m_frustum(&P3d, -4, 4, -3, 3, 4, 4096);
    m_ortho(&P2d, 0, VW, VH, 0, -99999, 99999);
    /* Quake II's world modelview: z up, then the view angles, then the origin */
    m_ident(&MVw);
    m_rot(&MVw, -90, 1, 0, 0);
    m_rot(&MVw, 90, 0, 0, 1);
    m_rot(&MVw, -view_ang[2], 1, 0, 0);
    m_rot(&MVw, -view_ang[0], 0, 1, 0);
    m_rot(&MVw, -view_ang[1], 0, 0, 1);
    m_trans(&MVw, -view_org[0], -view_org[1], -view_org[2]);
    /* the sky is drawn around the view origin, rotated by nothing */
    MVsky = MVw;
    m_trans(&MVsky, view_org[0], view_org[1], view_org[2]);
    /* R_PolyBlend's: z up only */
    m_ident(&MVpb);
    m_rot(&MVpb, -90, 1, 0, 0);
    m_rot(&MVpb, 90, 0, 0, 1);

    /* every 3D shape is laid out in eye space, clockwise as the viewer sees it - Quake II
       culls GL_FRONT, so its own polygons are clockwise - and taken back to object space */
    for (i = 0; i < 2; i++)
        for (k = 0; k < 4; k++) {
            eye_pt(&MVw, wp[i][k][0], wp[i][k][1], wz[i], world[i][k].xyz);
            world[i][k].st[0] = wst[i][k][0];
            world[i][k].st[1] = wst[i][k][1];
            world[i][k].lst[0] = wlst[i][k][0];
            world[i][k].lst[1] = wlst[i][k][1];
        }
    /* one vertex beyond the left plane */
    eye_pt(&MVw, -200, 40, -150, clip_xyz[0]);
    eye_pt(&MVw, -60, 40, -150, clip_xyz[1]);
    eye_pt(&MVw, -60, -30, -150, clip_xyz[2]);
    /* the sky box: each face counter-clockwise about its outward normal, so clockwise from
       inside; at 2300 every corner is nearer than the far plane (4096) */
    for (f = 0; f < 6; f++) {
        int a = f / 2, ua = (a + 1) % 3, va = (a + 2) % 3;
        double s = (f & 1) ? -1 : 1, c[3] = { 0, 0, 0 };
        static const double sg[4][2] = { { -1, -1 }, { 1, -1 }, { 1, 1 }, { -1, 1 } };
        if (s < 0) {
            int t = ua;
            ua = va;
            va = t;
        }
        c[a] = s * 2300;
        for (k = 0; k < 4; k++) {
            double p[3] = { c[0], c[1], c[2] };
            p[ua] += sg[k][0] * 2300;
            p[va] += sg[k][1] * 2300;
            sky_xyz[f][k][0] = (float)p[0];
            sky_xyz[f][k][1] = (float)p[1];
            sky_xyz[f][k][2] = (float)p[2];
        }
    }
    /* the alias model: Quake II's entity transform (origin, yaw about z, pitch about y,
       -roll about x) */
    eye_pt(&MVw, 60, -40, -180, ent_org);
    MVent = MVw;
    m_trans(&MVent, ent_org[0], ent_org[1], ent_org[2]);
    m_rot(&MVent, ent_ang[1], 0, 0, 1);
    m_rot(&MVent, ent_ang[0], 0, 1, 0);
    m_rot(&MVent, -ent_ang[2], 1, 0, 0);
    for (i = 0; i < 6; i++) {
        /* a strip zig-zagging right: (0,0) (0,1) (1,0) (1,1) (2,0) (2,1), clockwise */
        eye_pt(&MVent, 40 + 20 * (i / 2), -60 + 20 * (i & 1), -175 - 2 * i, strip_xyz[i]);
        strip_st[i][0] = 0.1f + 0.15f * (float)(i / 2);
        strip_st[i][1] = (i & 1) ? 0.1f : 0.6f;
        strip_rgba[i][0] = cv[i % 4];
        strip_rgba[i][1] = cv[(i + 1) % 4];
        strip_rgba[i][2] = cv[(i + 2) % 4];
        strip_rgba[i][3] = 1.0f;
    }
    {
        /* a fan about its centre, clockwise; drawn with glDepthRange(0, 0.3) like the
           weapon model */
        static const double fp[5][2] = { { 40, -50 }, { 25, -35 }, { 55, -35 }, { 62.5, -57.5 },
                                         { 40, -68 } };
        for (i = 0; i < 5; i++) {
            eye_pt(&MVent, fp[i][0], fp[i][1], -120, fan_xyz[i]);
            fan_st[i][0] = 0.2f + 0.125f * (float)i;
            fan_st[i][1] = 0.75f - 0.125f * (float)i;
            fan_rgba[i][0] = cv[(i + 3) % 4];
            fan_rgba[i][1] = cv[i % 4];
            fan_rgba[i][2] = cv[(i + 1) % 4];
            fan_rgba[i][3] = 1.0f;
        }
    }
    /* the sprite: bottom-left, top-left, top-right, bottom-right in the view plane */
    eye_pt(&MVw, -102, 54, -220, sprite_xyz[0]);
    eye_pt(&MVw, -102, 86, -220, sprite_xyz[1]);
    eye_pt(&MVw, -78, 86, -220, sprite_xyz[2]);
    eye_pt(&MVw, -78, 54, -220, sprite_xyz[3]);
    /* particles: p, p + up, p + right (clockwise), each in its own colour */
    for (i = 0; i < NPART; i++) {
        double x = -200 + (i % 30) * 13.5, y = -100 + (i / 30) * 20, z = -260 - (i % 7) * 3;
        eye_pt(&MVw, x, y, z, part_xyz[i][0]);
        eye_pt(&MVw, x, y + 4, z, part_xyz[i][1]);
        eye_pt(&MVw, x + 4, y, z, part_xyz[i][2]);
        part_rgba[i][0] = (GLubyte)(i * 7);
        part_rgba[i][1] = (GLubyte)(i * 13);
        part_rgba[i][2] = (GLubyte)(i * 29);
        part_rgba[i][3] = (GLubyte)(128 + (i & 127));
    }
    eye_pt(&MVw, -60, -110, -320, alpha_xyz[0]);
    eye_pt(&MVw, -60, -30, -320, alpha_xyz[1]);
    eye_pt(&MVw, 40, -30, -320, alpha_xyz[2]);
    eye_pt(&MVw, 40, -110, -320, alpha_xyz[3]);
    fill_rgb[0] = 200 / 255.0f;
    fill_rgb[1] = 100 / 255.0f;
    fill_rgb[2] = 50 / 255.0f;
    nchr1 = text_quads(text1, 8, 440, chr1);
    nchr2 = text_quads(text2, 8, 456, chr2);
}

/* ==== the draw phase ======================================================================= */
enum {
    P_START, P_LOADED, P_PROCS, P_PF, P_CREATED, P_CURRENT, P_STRINGS, P_EXTS, P_DEFSTATE,
    P_UPLOADS, P_F1_SETUP2D, P_F1_CLEAR,
    P_CV1, P_CV2, P_CV3, P_CV4, P_CV5A, P_CV5, P_CV6,
    P_SETUPGL, P_WORLD_A, P_LMSUB, P_WORLD_B, P_CLIPTRI, P_SKY, P_ALIAS, P_SPRITE, P_PARTICLES,
    P_ALPHA, P_BLEND, P_2D, P_ERR, P_SWAP1,
    P_F2_CLEAR, P_F2_WORLD, P_F2_2D, P_SWAP2,
    P_ACTIVATE, P_ALARM_PROC, P_ALARM_IS, P_ALARM_GEN,
    P_DELTEX, P_UNCURRENT, P_DELETED, P_WINGONE, P_FREED,
    NPT
};
typedef struct {
    DWORD g2, mx;
} Mark;
static Mark pt[4][NPT];
static int g_cyc;

static DWORD fsize(const char *path)
{
    WIN32_FILE_ATTRIBUTE_DATA a;
    if (!GetFileAttributesExA(path, GetFileExInfoStandard, &a))
        return 0;
    return a.nFileSizeLow;
}

#define MARK(p) (pt[g_cyc][p].g2 = fsize(g_g2log), pt[g_cyc][p].mx = fsize(g_mxlog))

/* what each cycle saw that is not in a log */
typedef struct {
    int ran, loaded, missing_n;
    DWORD load_err;
    char missing[600];
    int names_ok, names_null, ord_bad, dash_exported, exp_names, exp_funcs, exp_base;
    char first_null[64];
    int pf_choose, pf_desc, pf_desc2, pf_descnull;
    BOOL pf_set;
    PIXELFORMATDESCRIPTOR pfd;
    HWND hwnd;
    int client_w, client_h;
    HGLRC ctx;
    BOOL make;
    int cur_ok, dc_ok;
    char str[4][256];
    int str_null[4];
    void *ext[6];
    int ext_inside;
    BOOL swapint;
    float mv[16];
    GLenum err, err2;
    BOOL swap1, swap2;
    void *bad[3];
    GLboolean isen[2];
    GLuint genl;
    BOOL unmake, del;
    int cur_null;
    int mglx_left, glide_left;
} CycRes;
static CycRes R[4];

static HMODULE g_h;
static HWND g_hwnd;
static HDC g_hdc;
static HGLRC g_ctx;
static unsigned short g_cw0;

static unsigned short cw_get(void)
{
    unsigned short cw;
    __asm__ __volatile__("fnstcw %0" : "=m"(cw));
    return cw;
}

static void cw_set(unsigned short cw)
{
    __asm__ __volatile__("fldcw %0" : : "m"(cw));
}

/* exports.txt: "<ordinal> <name>@<pop> <owner>", ordinal "-" for the six names only
   wglGetProcAddress answers */
typedef struct {
    int ord;
    char name[64];
} ExpRow;
static ExpRow g_exp[512];
static int g_nexp, g_nexp_ord;

static int read_exports(void)
{
    char path[MAX_PATH + 64], line[256];
    FILE *f;
    snprintf(path, sizeof path, "%sexports.txt", g_dir);
    f = fopen(path, "r");
    if (!f)
        return 0;
    while (fgets(line, sizeof line, f) && g_nexp < 512) {
        char ord[16], nm[64], *at;
        if (line[0] == '#' || sscanf(line, "%15s %63s", ord, nm) != 2)
            continue;
        at = strchr(nm, '@');
        if (at)
            *at = 0;
        g_exp[g_nexp].ord = ord[0] == '-' ? 0 : atoi(ord);
        snprintf(g_exp[g_nexp].name, sizeof g_exp[g_nexp].name, "%s", nm);
        if (g_exp[g_nexp].ord)
            g_nexp_ord++;
        g_nexp++;
    }
    fclose(f);
    return g_nexp;
}

static LRESULT CALLBACK wnd_proc(HWND h, UINT m, WPARAM w, LPARAM l)
{
    return DefWindowProcA(h, m, w, l);
}

static void pump(void)
{
    MSG msg;
    while (PeekMessageA(&msg, NULL, 0, 0, PM_REMOVE)) {
        TranslateMessage(&msg);
        DispatchMessageA(&msg);
    }
}

static void tex_upload(const Tex *t)
{
    int k;
    p_glBindTexture(GL_TEXTURE_2D, t->id);
    for (k = 0; k < t->nlev; k++) {
        if (t->kind == K_P8)
            p_glTexImage2D(GL_TEXTURE_2D, k, GL_COLOR_INDEX8_EXT, lev_w(t, k), lev_h(t, k), 0,
                           GL_COLOR_INDEX, GL_UNSIGNED_BYTE, t->src[k]);
        else
            p_glTexImage2D(GL_TEXTURE_2D, k, t->kind == K_RGB ? 3 : 4, lev_w(t, k), lev_h(t, k), 0,
                           GL_RGBA, GL_UNSIGNED_BYTE, t->src[k]);
    }
    p_glTexParameterf(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, (GLfloat)t->minf);
    p_glTexParameterf(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, (GLfloat)GL_LINEAR);
}

static void texenv(GLenum mode)
{
    p_glTexEnvf(GL_TEXTURE_ENV, GL_TEXTURE_ENV_MODE, (GLfloat)mode);
}

/* R_BeginFrame's and R_SetGL2D's 2D setup */
static void set2d(void)
{
    p_glViewport(0, 0, VW, VH);
    p_glMatrixMode(GL_PROJECTION);
    p_glLoadIdentity();
    p_glOrtho(0, VW, VH, 0, -99999, 99999);
    p_glMatrixMode(GL_MODELVIEW);
    p_glLoadIdentity();
    p_glDisable(GL_DEPTH_TEST);
    p_glDisable(GL_CULL_FACE);
    p_glDisable(GL_BLEND);
    p_glEnable(GL_ALPHA_TEST);
    p_glColor4f(1, 1, 1, 1);
}

/* R_Clear without gl_ztrick: the depth buffer only, with GL_DEPTH_TEST off */
static void r_clear(void)
{
    p_glClear(GL_DEPTH_BUFFER_BIT);
    p_glDepthFunc(GL_LEQUAL);
    p_glDepthRange(0, 1);
}

/* R_SetupGL */
static void setup3d(float *mv_out)
{
    p_glViewport(0, 0, VW, VH);
    p_glMatrixMode(GL_PROJECTION);
    p_glLoadIdentity();
    p_glFrustum(-4, 4, -3, 3, 4, 4096);
    p_glCullFace(GL_FRONT);
    p_glMatrixMode(GL_MODELVIEW);
    p_glLoadIdentity();
    p_glRotatef(-90, 1, 0, 0);
    p_glRotatef(90, 0, 0, 1);
    p_glRotatef(-view_ang[2], 1, 0, 0);
    p_glRotatef(-view_ang[0], 0, 1, 0);
    p_glRotatef(-view_ang[1], 0, 0, 1);
    p_glTranslatef(-view_org[0], -view_org[1], -view_org[2]);
    p_glGetFloatv(GL_MODELVIEW_MATRIX, mv_out);
    p_glEnable(GL_CULL_FACE);
    p_glDisable(GL_BLEND);
    p_glDisable(GL_ALPHA_TEST);
    p_glEnable(GL_DEPTH_TEST);
}

/* GL_EnableMultitexture(true) and the world's environments: unit 0 the wall (replace),
   unit 1 the lightmap (modulate) */
static void world_begin(void)
{
    p_glSelectTextureSGIS(GL_TEXTURE1_SGIS);
    p_glEnable(GL_TEXTURE_2D);
    texenv(GL_REPLACE);
    p_glSelectTextureSGIS(GL_TEXTURE0_SGIS);
    texenv(GL_REPLACE);
    p_glSelectTextureSGIS(GL_TEXTURE1_SGIS);
    texenv(GL_MODULATE);
}

static void world_end(void)
{
    p_glSelectTextureSGIS(GL_TEXTURE1_SGIS);
    p_glDisable(GL_TEXTURE_2D);
    texenv(GL_REPLACE);
    p_glSelectTextureSGIS(GL_TEXTURE0_SGIS);
    texenv(GL_REPLACE);
}

/* one lightmapped polygon, as GL_RenderLightmappedPoly sends it */
static void world_poly(int i)
{
    int k;
    p_glSelectTextureSGIS(GL_TEXTURE0_SGIS);
    p_glBindTexture(GL_TEXTURE_2D, tex[T_WALL].id);
    p_glSelectTextureSGIS(GL_TEXTURE1_SGIS);
    p_glBindTexture(GL_TEXTURE_2D, tex[T_LM].id);
    p_glBegin(GL_POLYGON);
    for (k = 0; k < 4; k++) {
        if (i == 0) {
            p_glMTexCoord2fSGIS(GL_TEXTURE0_SGIS, world[i][k].st[0], world[i][k].st[1]);
            p_glMTexCoord2fSGIS(GL_TEXTURE1_SGIS, world[i][k].lst[0], world[i][k].lst[1]);
        } else {
            p_glMTexCoord2fvSGIS(GL_TEXTURE0_SGIS, world[i][k].st);
            p_glMTexCoord2fvSGIS(GL_TEXTURE1_SGIS, world[i][k].lst);
        }
        p_glVertex3fv(world[i][k].xyz);
    }
    p_glEnd();
}

static void chars(const Chr *c, int n)
{
    int i;
    p_glBindTexture(GL_TEXTURE_2D, tex[T_CHARS].id);
    for (i = 0; i < n; i++) {
        p_glBegin(GL_QUADS);
        p_glTexCoord2f(c[i].s, c[i].t);
        p_glVertex2f(c[i].x, c[i].y);
        p_glTexCoord2f(c[i].s + 0.0625f, c[i].t);
        p_glVertex2f(c[i].x + 8, c[i].y);
        p_glTexCoord2f(c[i].s + 0.0625f, c[i].t + 0.0625f);
        p_glVertex2f(c[i].x + 8, c[i].y + 8);
        p_glTexCoord2f(c[i].s, c[i].t + 0.0625f);
        p_glVertex2f(c[i].x, c[i].y + 8);
        p_glEnd();
    }
}

static int load_funcs(HMODULE h, CycRes *r)
{
    r->missing[0] = 0;
    r->missing_n = 0;
#define X_LOAD(rt, n, a) \
    p_##n = (T_##n)(void (*)(void))GetProcAddress(h, #n); \
    if (!p_##n) { \
        r->missing_n++; \
        if (strlen(r->missing) < sizeof r->missing - 64) { \
            strcat(r->missing, " "); \
            strcat(r->missing, #n); \
        } \
    }
    GL_FUNCS(X_LOAD)
#undef X_LOAD
    return r->missing_n == 0;
}

/* the PE export directory of the loaded module */
static void export_dir(HMODULE h, CycRes *r)
{
    const unsigned char *b = (const unsigned char *)h;
    const IMAGE_DOS_HEADER *dos = (const IMAGE_DOS_HEADER *)b;
    const IMAGE_NT_HEADERS32 *nt = (const IMAGE_NT_HEADERS32 *)(b + dos->e_lfanew);
    const IMAGE_DATA_DIRECTORY *dd = &nt->OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_EXPORT];
    const IMAGE_EXPORT_DIRECTORY *ed;
    if (!dd->VirtualAddress)
        return;
    ed = (const IMAGE_EXPORT_DIRECTORY *)(b + dd->VirtualAddress);
    r->exp_names = (int)ed->NumberOfNames;
    r->exp_funcs = (int)ed->NumberOfFunctions;
    r->exp_base = (int)ed->Base;
}

static int inside_module(HMODULE h, const void *p)
{
    const unsigned char *b = (const unsigned char *)h;
    const IMAGE_DOS_HEADER *dos = (const IMAGE_DOS_HEADER *)b;
    const IMAGE_NT_HEADERS32 *nt = (const IMAGE_NT_HEADERS32 *)(b + dos->e_lfanew);
    return (const unsigned char *)p >= b && (const unsigned char *)p < b + nt->OptionalHeader.SizeOfImage;
}

static int run_cycle(int c, int strict)
{
    CycRes *r = &R[c];
    WNDCLASSA wc;
    RECT rc;
    PIXELFORMATDESCRIPTOR want;
    int i, k;
    GLuint ids[NTEX];

    g_cyc = c;
    r->ran = 1;
    MARK(P_START);
    g_h = LoadLibraryA("mglx.dll");
    r->load_err = g_h ? 0 : GetLastError();
    MARK(P_LOADED);
    if (!g_h)
        return 0;
    r->loaded = 1;

    /* every exported name; the six extension names must not be exported */
    export_dir(g_h, r);
    for (i = 0; i < g_nexp; i++) {
        FARPROC a = GetProcAddress(g_h, g_exp[i].name);
        if (!g_exp[i].ord) {
            if (a)
                r->dash_exported++;
            continue;
        }
        if (!a) {
            if (!r->names_null++)
                snprintf(r->first_null, sizeof r->first_null, "%s", g_exp[i].name);
            continue;
        }
        r->names_ok++;
        if (c == 1 && GetProcAddress(g_h, (LPCSTR)(ULONG_PTR)g_exp[i].ord) != a)
            r->ord_bad++;
    }
    load_funcs(g_h, r);
    MARK(P_PROCS);
    if (r->missing_n)
        return 0;

    memset(&wc, 0, sizeof wc);
    wc.style = CS_OWNDC;
    wc.lpfnWndProc = wnd_proc;
    wc.hInstance = GetModuleHandleA(NULL);
    wc.lpszClassName = "mglsmoke";
    RegisterClassA(&wc);
    g_hwnd = CreateWindowExA(0, "mglsmoke", "mglsmoke", WS_POPUP | WS_VISIBLE, 0, 0, VW, VH,
                             NULL, NULL, wc.hInstance, NULL);
    r->hwnd = g_hwnd;
    pump();
    if (!g_hwnd)
        return 0;
    GetClientRect(g_hwnd, &rc);
    r->client_w = rc.right - rc.left;
    r->client_h = rc.bottom - rc.top;
    g_hdc = GetDC(g_hwnd);

    /* the pixel format, as Quake II asks a minidriver for it */
    memset(&want, 0, sizeof want);
    want.nSize = sizeof want;
    want.nVersion = 1;
    want.dwFlags = PFD_DRAW_TO_WINDOW | PFD_SUPPORT_OPENGL | PFD_DOUBLEBUFFER;
    want.iPixelType = PFD_TYPE_RGBA;
    want.cColorBits = 24;
    want.cDepthBits = 32;
    want.iLayerType = PFD_MAIN_PLANE;
    r->pf_choose = p_wglChoosePixelFormat(g_hdc, &want);
    r->pf_set = p_wglSetPixelFormat(g_hdc, r->pf_choose, &want);
    memset(&r->pfd, 0, sizeof r->pfd);
    r->pf_desc = p_wglDescribePixelFormat(g_hdc, r->pf_choose, sizeof r->pfd, &r->pfd);
    r->pf_descnull = p_wglDescribePixelFormat(g_hdc, 1, 0, NULL);
    MARK(P_PF);

    /* from here to wglDeleteContext: 24-bit precision, as the game runs; nothing below is
       computed, only handed over */
    g_cw0 = cw_get();
    cw_set(0x007f);
    g_ctx = p_wglCreateContext(g_hdc);
    r->ctx = g_ctx;
    MARK(P_CREATED);
    if (!g_ctx) {
        cw_set(g_cw0);
        return 0;
    }
    r->make = p_wglMakeCurrent(g_hdc, g_ctx);
    r->cur_ok = p_wglGetCurrentContext() == g_ctx;
    r->dc_ok = p_wglGetCurrentDC() == g_hdc;
    MARK(P_CURRENT);
    {
        static const GLenum names[4] = { GL_VENDOR, GL_RENDERER, GL_VERSION, GL_EXTENSIONS };
        for (i = 0; i < 4; i++) {
            const GLubyte *s = p_glGetString(names[i]);
            r->str_null[i] = !s;
            if (s)
                snprintf(r->str[i], sizeof r->str[i], "%s", (const char *)s);
        }
    }
    MARK(P_STRINGS);
    for (i = 0; i < 6; i++) {
        r->ext[i] = (void *)p_wglGetProcAddress(ext_names[i]);
        if (r->ext[i] && inside_module(g_h, r->ext[i]))
            r->ext_inside++;
    }
    p_wglSwapIntervalEXT = (T_wglSwapIntervalEXT)r->ext[0];
    p_glColorTableEXT = (T_glColorTableEXT)r->ext[1];
    p_glSelectTextureSGIS = (T_glSelectTextureSGIS)r->ext[2];
    p_glMTexCoord2fSGIS = (T_glMTexCoord2fSGIS)r->ext[3];
    p_glMTexCoord2fvSGIS = (T_glMTexCoord2fvSGIS)r->ext[4];
    p_gl3DfxSetPaletteEXT = (T_gl3DfxSetPaletteEXT)r->ext[5];
    MARK(P_EXTS);
    if (r->ext_inside != 6) {
        cw_set(g_cw0);
        return 0;
    }

    /* R_SetDefaultState */
    p_glClearColor(1, 0, 0.5f, 0.5f);
    p_glCullFace(GL_FRONT);
    p_glEnable(GL_TEXTURE_2D);
    p_glEnable(GL_ALPHA_TEST);
    p_glAlphaFunc(GL_GREATER, 0.666f);
    p_glDisable(GL_DEPTH_TEST);
    p_glDisable(GL_CULL_FACE);
    p_glDisable(GL_BLEND);
    p_glColor4f(1, 1, 1, 1);
    p_glPolygonMode(GL_FRONT_AND_BACK, GL_FILL);
    p_glShadeModel(GL_FLAT);
    p_glTexParameterf(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, (GLfloat)GL_LINEAR_MIPMAP_NEAREST);
    p_glTexParameterf(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, (GLfloat)GL_LINEAR);
    p_glTexParameterf(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, (GLfloat)GL_REPEAT);
    p_glTexParameterf(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, (GLfloat)GL_REPEAT);
    p_glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA);
    texenv(GL_REPLACE);
    p_glEnable(GL_SHARED_TEXTURE_PALETTE_EXT);
    if (c == 2)     /* Quake II's own form */
        p_glColorTableEXT(GL_SHARED_TEXTURE_PALETTE_EXT, GL_RGB, 256, GL_RGB, GL_UNSIGNED_BYTE,
                          pal_rgb);
    else            /* through its 3DFX_set_global_palette wrapper */
        p_gl3DfxSetPaletteEXT(pal_dw);
    r->swapint = p_wglSwapIntervalEXT(1);
    MARK(P_DEFSTATE);

    /* registration: every image on unit 0; the lightmap with unit 1 selected and enabled,
       as GL_BeginBuildingLightmaps does */
    for (i = 0; i < NTEX; i++)
        if (i != T_LM)
            tex_upload(&tex[i]);
    p_glSelectTextureSGIS(GL_TEXTURE1_SGIS);
    p_glEnable(GL_TEXTURE_2D);
    tex_upload(&tex[T_LM]);
    p_glDisable(GL_TEXTURE_2D);
    p_glSelectTextureSGIS(GL_TEXTURE0_SGIS);
    MARK(P_UPLOADS);

    /* ---- frame 1 ---- */
    set2d();
    p_glDrawBuffer(GL_BACK);
    MARK(P_F1_SETUP2D);
    r_clear();
    MARK(P_F1_CLEAR);
    if (c == 1) {
        /* RDF_NOWORLDMODEL's clear: a scissor box, GL_DEPTH_TEST off */
        p_glEnable(GL_SCISSOR_TEST);
        p_glScissor(100, 50, 200, 120);
        p_glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT);
        p_glDisable(GL_SCISSOR_TEST);
        MARK(P_CV1);
        /* the same with GL_DEPTH_TEST on */
        p_glEnable(GL_DEPTH_TEST);
        p_glEnable(GL_SCISSOR_TEST);
        p_glScissor(100, 50, 200, 120);
        p_glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT);
        p_glDisable(GL_SCISSOR_TEST);
        p_glDisable(GL_DEPTH_TEST);
        MARK(P_CV2);
        /* the viewport does not clip a clear */
        p_glViewport(10, 20, 300, 200);
        p_glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT);
        p_glViewport(0, 0, VW, VH);
        MARK(P_CV3);
        /* the colour buffer only */
        p_glClear(GL_COLOR_BUFFER_BIT);
        MARK(P_CV4);
        /* the depth buffer with the depth mask off: nothing to clear */
        p_glDepthMask(0);
        MARK(P_CV5A);
        p_glClear(GL_DEPTH_BUFFER_BIT);
        MARK(P_CV5);
        p_glDepthMask(1);
        /* the depth buffer only, with GL_DEPTH_TEST on */
        p_glEnable(GL_DEPTH_TEST);
        p_glClear(GL_DEPTH_BUFFER_BIT);
        p_glDisable(GL_DEPTH_TEST);
        MARK(P_CV6);
    } else {
        for (i = P_CV1; i <= P_CV6; i++)
            pt[c][i] = pt[c][P_F1_CLEAR];
    }
    setup3d(r->mv);
    MARK(P_SETUPGL);
    /* the world: two lightmapped polygons */
    world_begin();
    world_poly(0);
    world_poly(1);
    MARK(P_WORLD_A);
    /* a dynamic light changes the lightmap both polygons use: whole rows go to the TMU
       between its two draws */
    p_glSelectTextureSGIS(GL_TEXTURE1_SGIS);
    p_glBindTexture(GL_TEXTURE_2D, tex[T_LM].id);
    p_glTexSubImage2D(GL_TEXTURE_2D, 0, 16, 32, 16, 8, GL_RGBA, GL_UNSIGNED_BYTE, lm_red);
    MARK(P_LMSUB);
    world_poly(0);
    world_poly(1);
    world_end();
    MARK(P_WORLD_B);
    /* a single-textured triangle across the left plane */
    p_glBindTexture(GL_TEXTURE_2D, tex[T_WALL].id);
    p_glBegin(GL_TRIANGLES);
    for (k = 0; k < 3; k++) {
        p_glTexCoord2f(clip_st[k][0], clip_st[k][1]);
        p_glVertex3fv(clip_xyz[k]);
    }
    p_glEnd();
    MARK(P_CLIPTRI);
    /* R_DrawSkyBox: six GL_QUADS faces around the view origin */
    p_glPushMatrix();
    p_glTranslatef(view_org[0], view_org[1], view_org[2]);
    p_glRotatef(0, 0, 0, 0);
    p_glBindTexture(GL_TEXTURE_2D, tex[T_SKY].id);
    for (i = 0; i < 6; i++) {
        p_glBegin(GL_QUADS);
        for (k = 0; k < 4; k++) {
            p_glTexCoord2f(sky_st[k][0], sky_st[k][1]);
            p_glVertex3fv(sky_xyz[i][k]);
        }
        p_glEnd();
    }
    p_glPopMatrix();
    MARK(P_SKY);
    /* an alias model: a strip and a fan, smooth-shaded and modulated; the fan with the
       weapon's depth range */
    p_glPushMatrix();
    p_glTranslatef(ent_org[0], ent_org[1], ent_org[2]);
    p_glRotatef(ent_ang[1], 0, 0, 1);
    p_glRotatef(ent_ang[0], 0, 1, 0);
    p_glRotatef(-ent_ang[2], 1, 0, 0);
    p_glShadeModel(GL_SMOOTH);
    texenv(GL_MODULATE);
    p_glBindTexture(GL_TEXTURE_2D, tex[T_SKIN].id);
    p_glBegin(GL_TRIANGLE_STRIP);
    for (k = 0; k < 6; k++) {
        p_glTexCoord2f(strip_st[k][0], strip_st[k][1]);
        p_glColor4f(strip_rgba[k][0], strip_rgba[k][1], strip_rgba[k][2], strip_rgba[k][3]);
        p_glVertex3fv(strip_xyz[k]);
    }
    p_glEnd();
    p_glDepthRange(0, 0.3);
    p_glBegin(GL_TRIANGLE_FAN);
    for (k = 0; k < 5; k++) {
        p_glTexCoord2f(fan_st[k][0], fan_st[k][1]);
        p_glColor4f(fan_rgba[k][0], fan_rgba[k][1], fan_rgba[k][2], fan_rgba[k][3]);
        p_glVertex3fv(fan_xyz[k]);
    }
    p_glEnd();
    p_glDepthRange(0, 1);
    texenv(GL_REPLACE);
    p_glShadeModel(GL_FLAT);
    p_glPopMatrix();
    p_glColor4f(1, 1, 1, 1);
    MARK(P_ALIAS);
    /* R_DrawSpriteModel: one quad, alpha-tested */
    p_glColor4f(1, 1, 1, 1);
    p_glBindTexture(GL_TEXTURE_2D, tex[T_SPRITE].id);
    texenv(GL_MODULATE);
    p_glEnable(GL_ALPHA_TEST);
    p_glBegin(GL_QUADS);
    for (k = 0; k < 4; k++) {
        p_glTexCoord2f(quad_st[k][0], quad_st[k][1]);
        p_glVertex3fv(sprite_xyz[k]);
    }
    p_glEnd();
    p_glDisable(GL_ALPHA_TEST);
    texenv(GL_REPLACE);
    p_glColor4f(1, 1, 1, 1);
    MARK(P_SPRITE);
    /* GL_DrawParticles: every particle in one glBegin(GL_TRIANGLES) */
    p_glBindTexture(GL_TEXTURE_2D, tex[T_PART].id);
    p_glDepthMask(0);
    p_glEnable(GL_BLEND);
    texenv(GL_MODULATE);
    p_glBegin(GL_TRIANGLES);
    for (i = 0; i < NPART; i++) {
        p_glColor4ubv(part_rgba[i]);
        for (k = 0; k < 3; k++) {
            p_glTexCoord2f(part_st[k][0], part_st[k][1]);
            p_glVertex3fv(part_xyz[i][k]);
        }
    }
    p_glEnd();
    p_glDisable(GL_BLEND);
    p_glColor4f(1, 1, 1, 1);
    p_glDepthMask(1);
    texenv(GL_REPLACE);
    MARK(P_PARTICLES);
    /* R_DrawAlphaSurfaces: the saved world matrix, blended, modulated */
    p_glLoadMatrixf(r->mv);
    p_glEnable(GL_BLEND);
    texenv(GL_MODULATE);
    p_glBindTexture(GL_TEXTURE_2D, tex[T_WALL].id);
    p_glColor4f(alpha_rgba[0], alpha_rgba[1], alpha_rgba[2], alpha_rgba[3]);
    p_glBegin(GL_POLYGON);
    for (k = 0; k < 4; k++) {
        p_glTexCoord2f(quad_st[k][0], quad_st[k][1]);
        p_glVertex3fv(alpha_xyz[k]);
    }
    p_glEnd();
    texenv(GL_REPLACE);
    p_glColor4f(1, 1, 1, 1);
    p_glDisable(GL_BLEND);
    MARK(P_ALPHA);
    /* R_PolyBlend: a full-screen quad, texturing and the depth test off */
    p_glDisable(GL_ALPHA_TEST);
    p_glEnable(GL_BLEND);
    p_glDisable(GL_DEPTH_TEST);
    p_glDisable(GL_TEXTURE_2D);
    p_glLoadIdentity();
    p_glRotatef(-90, 1, 0, 0);
    p_glRotatef(90, 0, 0, 1);
    p_glColor4fv(pb_rgba);
    p_glBegin(GL_QUADS);
    for (k = 0; k < 4; k++)
        p_glVertex3fv(pb_xyz[k]);
    p_glEnd();
    p_glDisable(GL_BLEND);
    p_glEnable(GL_TEXTURE_2D);
    p_glEnable(GL_ALPHA_TEST);
    p_glColor4f(1, 1, 1, 1);
    MARK(P_BLEND);
    /* R_SetGL2D, then Draw_Pic, the console text and Draw_Fill */
    set2d();
    p_glBindTexture(GL_TEXTURE_2D, tex[T_PIC].id);
    p_glBegin(GL_QUADS);
    p_glTexCoord2f(0, 0);
    p_glVertex2f(16, 16);
    p_glTexCoord2f(1, 0);
    p_glVertex2f(48, 16);
    p_glTexCoord2f(1, 1);
    p_glVertex2f(48, 48);
    p_glTexCoord2f(0, 1);
    p_glVertex2f(16, 48);
    p_glEnd();
    chars(chr1, nchr1);
    p_glDisable(GL_TEXTURE_2D);
    p_glColor3f(fill_rgb[0], fill_rgb[1], fill_rgb[2]);
    p_glBegin(GL_QUADS);
    p_glVertex2f(100, 100);
    p_glVertex2f(150, 100);
    p_glVertex2f(150, 120);
    p_glVertex2f(100, 120);
    p_glEnd();
    p_glColor3f(1, 1, 1);
    p_glEnable(GL_TEXTURE_2D);
    MARK(P_2D);
    r->err = p_glGetError();
    MARK(P_ERR);
    r->swap1 = p_wglSwapBuffers(g_hdc);
    MARK(P_SWAP1);

    if (strict) {
        say("strict: frame 1 drawn; glIsEnabled is a stub, so MGLX_STRICT=1 must end the "
            "process here with exit code 3\n");
        k = p_glIsEnabled(GL_FOG);
        cw_set(g_cw0);
        g_fail++;
        say("FAIL strict: glIsEnabled returned %d and the process goes on: MGLX_STRICT=1 did "
            "not end it\n", k);
        return 0;
    }

    /* ---- frame 2 ---- */
    set2d();
    r_clear();
    MARK(P_F2_CLEAR);
    setup3d(r->mv);
    world_begin();
    world_poly(0);
    world_end();
    MARK(P_F2_WORLD);
    set2d();
    chars(chr2, nchr2);
    MARK(P_F2_2D);
    r->err2 = p_glGetError();
    r->swap2 = p_wglSwapBuffers(g_hdc);
    MARK(P_SWAP2);

    /* the pass-through follows the focus */
    SendMessageA(g_hwnd, WM_ACTIVATEAPP, FALSE, 0);
    SendMessageA(g_hwnd, WM_ACTIVATEAPP, TRUE, 0);
    MARK(P_ACTIVATE);
    /* the only lines that may say !!!: names and a pixel format mglx does not have */
    for (i = 0; i < 3; i++)
        r->bad[i] = (void *)p_wglGetProcAddress(bad_names[i]);
    {
        PIXELFORMATDESCRIPTOR tmp;
        r->pf_desc2 = p_wglDescribePixelFormat(g_hdc, 2, sizeof tmp, &tmp);
    }
    MARK(P_ALARM_PROC);
    r->isen[0] = p_glIsEnabled(GL_FOG);
    r->isen[1] = p_glIsEnabled(GL_FOG);
    MARK(P_ALARM_IS);
    r->genl = p_glGenLists(1);
    MARK(P_ALARM_GEN);

    /* GLimp_Shutdown's order */
    for (i = 0; i < NTEX; i++)
        ids[i] = tex[i].id;
    p_glDeleteTextures(NTEX, ids);
    MARK(P_DELTEX);
    r->unmake = p_wglMakeCurrent(NULL, NULL);
    r->cur_null = p_wglGetCurrentContext() == NULL;
    MARK(P_UNCURRENT);
    r->del = p_wglDeleteContext(g_ctx);
    MARK(P_DELETED);
    cw_set(g_cw0);
    ReleaseDC(g_hwnd, g_hdc);
    DestroyWindow(g_hwnd);
    pump();
    MARK(P_WINGONE);
    FreeLibrary(g_h);
    MARK(P_FREED);
    r->mglx_left = GetModuleHandleA("mglx.dll") != NULL;
    r->glide_left = GetModuleHandleA("glide2x.dll") != NULL;
    return 1;
}

/* ==== the logs ============================================================================= */
typedef struct {
    char *buf;
    char **s;
    DWORD *off;
    int n;
} Log;
static Log g2, mx;

static int log_read(const char *path, Log *L)
{
    HANDLE f;
    DWORD size, got = 0;
    char *p, *end;
    int cap = 0;
    memset(L, 0, sizeof *L);
    f = CreateFileA(path, GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE,
                    NULL, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, NULL);
    if (f == INVALID_HANDLE_VALUE)
        return 0;
    size = GetFileSize(f, NULL);
    L->buf = (char *)malloc(size + 1);
    if (size && !ReadFile(f, L->buf, size, &got, NULL))
        got = 0;
    CloseHandle(f);
    L->buf[got] = 0;
    p = L->buf;
    end = L->buf + got;
    while (p < end) {
        char *nl = memchr(p, '\n', (size_t)(end - p));
        if (L->n >= cap) {
            cap = cap ? cap * 2 : 1024;
            L->s = (char **)realloc(L->s, (size_t)cap * sizeof *L->s);
            L->off = (DWORD *)realloc(L->off, (size_t)cap * sizeof *L->off);
        }
        L->s[L->n] = p;
        L->off[L->n] = (DWORD)(p - L->buf);
        L->n++;
        if (!nl)
            break;
        *nl = 0;
        if (nl > p && nl[-1] == '\r')
            nl[-1] = 0;
        p = nl + 1;
    }
    return 1;
}

/* ---- g2rec's log replayed through a model of Glide 2's state --------------------------- */
typedef struct {
    int open, ncol;
    int depth_en, zfunc, aux, rgb, aplanes;
    unsigned clip[4];
    int cc[5], ac[5], tc[2][6];
    int blend[4], afunc, aref;
    struct {
        int set;
        unsigned addr;
        int small, large, aspect, fmt;
    } src[2];
} Gst;

#define MAXV 16
typedef struct {
    DWORD off;
    int line, tri, n, nlogged;
    float v[MAXV][15];
    Gst st;
} Draw;
typedef struct {
    DWORD off;
    int line;
    unsigned color, alpha, depth;
    Gst st;
} Clr;
typedef struct {
    DWORD off;
    int line, tmu, lod, large, aspect, fmt, t0, t1;
    unsigned addr, n;
    char md5[33], note[64];
} Dl;
typedef struct {
    DWORD off;
    int line, tmu, type;
    unsigned n;
    char md5[33];
} Tb;
typedef struct {
    DWORD off;
    int line;
    char name[40];
    const char *args;
} Call;

static Draw *draws;
static int ndraw, cdraw;
static Clr *clears;
static int nclear, cclear;
static Dl *dls;
static int ndl, cdl;
static Tb *tbs;
static int ntb, ctb;
static Call *calls;
static int ncall, ccall;
static int g2_alarms;
static char g2_alarm1[256];

#define GROW(arr, n, cap) \
    do { \
        if ((n) >= (cap)) { \
            (cap) = (cap) ? (cap) * 2 : 256; \
            (arr) = realloc((arr), (size_t)(cap) * sizeof *(arr)); \
            if (!(arr)) { \
                fputs("mglsmoke: out of memory\n", stderr); \
                exit(2); \
            } \
        } \
    } while (0)

static unsigned num(const char *t)
{
    if (t[0] == 'a' && t[1] == ':')
        return (unsigned)strtoul(t + 2, NULL, 16);
    if (t[0] == 'h' && t[1] == ':')
        return (unsigned)strtoul(t + 2, NULL, 16);
    if (t[0] == '0' && t[1] == 'x')
        return (unsigned)strtoul(t + 2, NULL, 16);
    return (unsigned)strtol(t, NULL, 10);
}

static int split(const char *s, char tok[][80], int max)
{
    int n = 0;
    while (*s && n < max) {
        int k = 0;
        while (*s == ' ')
            s++;
        if (!*s)
            break;
        while (*s && *s != ' ' && k < 79)
            tok[n][k++] = *s++;
        tok[n][k] = 0;
        while (*s && *s != ' ')
            s++;
        n++;
    }
    return n;
}

static void gst_open(Gst *g, int ncol)
{
    static const int cc0[5] = { GR_COMBINE_FUNCTION_SCALE_OTHER, GR_COMBINE_FACTOR_ONE, 0, 0, 0 };
    static const int ac0[5] = { GR_COMBINE_FUNCTION_SCALE_OTHER, GR_COMBINE_FACTOR_ONE, 1, 2, 0 };
    memset(g, 0, sizeof *g);
    g->open = 1;
    g->ncol = ncol;
    g->zfunc = GR_CMP_LESS;
    g->rgb = 1;
    g->clip[2] = VW;
    g->clip[3] = VH;
    memcpy(g->cc, cc0, sizeof cc0);
    memcpy(g->ac, ac0, sizeof ac0);
    g->blend[0] = GR_BLEND_ONE;
    g->blend[2] = GR_BLEND_ONE;
    g->afunc = GR_CMP_ALWAYS;
}

static void read_vertices(int i, Draw *d)
{
    int j;
    for (j = i + 1; j < g2.n && g2.s[j][0] == '.'; j++) {
        const char *s = g2.s[j];
        char tok[16][80];
        int n, k;
        if (strncmp(s, ".v ", 3) != 0 || s[3] == '+' || !strncmp(s, ".v bad", 6) ||
            !strncmp(s, ".v null", 7))
            continue;
        n = split(s + 3, tok, 16);
        if (n != 15)
            continue;
        if (d->nlogged < MAXV)
            for (k = 0; k < 15; k++) {
                unsigned u = (unsigned)strtoul(tok[k], NULL, 16);
                memcpy(&d->v[d->nlogged][k], &u, 4);
            }
        d->nlogged++;
    }
}

static void parse_g2(void)
{
    Gst g;
    int i;
    memset(&g, 0, sizeof g);
    for (i = 0; i < g2.n; i++) {
        const char *s = g2.s[i];
        char tok[16][80], name[40];
        const char *sp;
        int nt, k;
        if (!s[0] || s[0] == '.' || s[0] == '#' || s[0] == '@')
            continue;
        if (s[0] == '!') {
            if (!g2_alarms++)
                snprintf(g2_alarm1, sizeof g2_alarm1, "%s", s);
            continue;
        }
        sp = strchr(s, ' ');
        k = sp ? (int)(sp - s) : (int)strlen(s);
        if (k > 39)
            k = 39;
        memcpy(name, s, (size_t)k);
        name[k] = 0;
        nt = sp ? split(sp + 1, tok, 16) : 0;
        GROW(calls, ncall, ccall);
        calls[ncall].off = g2.off[i];
        calls[ncall].line = i;
        snprintf(calls[ncall].name, sizeof calls[ncall].name, "%s", name);
        calls[ncall].args = sp ? sp + 1 : "";
        ncall++;
        if (!strcmp(name, "grSstWinOpen") && nt >= 7) {
            gst_open(&g, (int)num(tok[5]));
        } else if (!strcmp(name, "grSstWinClose")) {
            g.open = 0;
        } else if (!strcmp(name, "grDepthBufferMode") && nt >= 1) {
            g.depth_en = num(tok[0]) != GR_DEPTHBUFFER_DISABLE;
        } else if (!strcmp(name, "grDepthMask") && nt >= 1) {
            g.aux = num(tok[0]) != 0;
        } else if (!strcmp(name, "grColorMask") && nt >= 2) {
            /* Glide 2: with depth buffering off (and not triple-buffered) the alpha mask
               switches the aux buffer to alpha planes, and its writes with it */
            g.rgb = num(tok[0]) != 0;
            if (!g.depth_en && g.ncol != 3)
                g.aplanes = g.aux = num(tok[1]) != 0;
        } else if (!strcmp(name, "grDepthBufferFunction") && nt >= 1) {
            g.zfunc = (int)num(tok[0]);
        } else if (!strcmp(name, "grClipWindow") && nt >= 4) {
            for (k = 0; k < 4; k++)
                g.clip[k] = num(tok[k]);
        } else if (!strcmp(name, "grColorCombine") && nt >= 5) {
            for (k = 0; k < 5; k++)
                g.cc[k] = (int)num(tok[k]);
        } else if (!strcmp(name, "grAlphaCombine") && nt >= 5) {
            for (k = 0; k < 5; k++)
                g.ac[k] = (int)num(tok[k]);
        } else if (!strcmp(name, "grTexCombine") && nt >= 7) {
            int t = (int)num(tok[0]);
            if (t == 0 || t == 1)
                for (k = 0; k < 6; k++)
                    g.tc[t][k] = (int)num(tok[k + 1]);
        } else if (!strcmp(name, "grAlphaBlendFunction") && nt >= 4) {
            for (k = 0; k < 4; k++)
                g.blend[k] = (int)num(tok[k]);
        } else if (!strcmp(name, "grAlphaTestFunction") && nt >= 1) {
            g.afunc = (int)num(tok[0]);
        } else if (!strcmp(name, "grAlphaTestReferenceValue") && nt >= 1) {
            g.aref = (int)num(tok[0]);
        } else if (!strcmp(name, "grTexSource") && nt >= 4) {
            int t = (int)num(tok[0]);
            int sm, lg, as, fm;
            if ((t == 0 || t == 1) && sscanf(tok[3], "ti:%d,%d,%d,%d", &sm, &lg, &as, &fm) == 4) {
                g.src[t].set = 1;
                g.src[t].addr = num(tok[1]);
                g.src[t].small = sm;
                g.src[t].large = lg;
                g.src[t].aspect = as;
                g.src[t].fmt = fm;
            }
        } else if ((!strcmp(name, "grDrawTriangle") || !strcmp(name, "grDrawPolygonVertexList")) &&
                   nt >= 1) {
            Draw *d;
            GROW(draws, ndraw, cdraw);
            d = &draws[ndraw++];
            memset(d, 0, sizeof *d);
            d->off = g2.off[i];
            d->line = i;
            d->tri = name[6] == 'T';
            d->n = d->tri ? 3 : (int)num(tok[0]);
            read_vertices(i, d);
            d->st = g;
        } else if (!strcmp(name, "grBufferClear") && nt >= 3) {
            Clr *cl;
            GROW(clears, nclear, cclear);
            cl = &clears[nclear++];
            cl->off = g2.off[i];
            cl->line = i;
            cl->color = num(tok[0]);
            cl->alpha = num(tok[1]);
            cl->depth = num(tok[2]);
            cl->st = g;
        } else if ((!strcmp(name, "grTexDownloadMipMapLevelPartial") && nt >= 10) ||
                   (!strcmp(name, "grTexDownloadMipMapLevel") && nt >= 8)) {
            Dl *d;
            int j;
            GROW(dls, ndl, cdl);
            d = &dls[ndl++];
            memset(d, 0, sizeof *d);
            d->off = g2.off[i];
            d->line = i;
            d->tmu = (int)num(tok[0]);
            d->addr = num(tok[1]);
            d->lod = (int)num(tok[2]);
            d->large = (int)num(tok[3]);
            d->aspect = (int)num(tok[4]);
            d->fmt = (int)num(tok[5]);
            d->t0 = nt >= 10 ? (int)num(tok[8]) : -1;
            d->t1 = nt >= 10 ? (int)num(tok[9]) : -1;
            for (j = i + 1; j < g2.n && g2.s[j][0] == '.'; j++)
                if (!strncmp(g2.s[j], ".md5 ", 5)) {
                    const char *q;
                    sscanf(g2.s[j], ".md5 %32s n=%u", d->md5, &d->n);
                    q = strstr(g2.s[j], " n=");
                    q = q ? strchr(q + 1, ' ') : NULL;
                    snprintf(d->note, sizeof d->note, "%s", q ? q + 1 : "");
                    break;
                }
        } else if (!strcmp(name, "grTexDownloadTable") && nt >= 2) {
            Tb *t;
            int j;
            GROW(tbs, ntb, ctb);
            t = &tbs[ntb++];
            memset(t, 0, sizeof *t);
            t->off = g2.off[i];
            t->line = i;
            t->tmu = (int)num(tok[0]);
            t->type = (int)num(tok[1]);
            for (j = i + 1; j < g2.n && g2.s[j][0] == '.'; j++)
                if (!strncmp(g2.s[j], ".md5 ", 5)) {
                    sscanf(g2.s[j], ".md5 %32s n=%u", t->md5, &t->n);
                    break;
                }
        }
    }
}

/* ---- spans: the log lines a step wrote, between the marks taken around it --------------- */
typedef struct {
    Mark a, b;
} Span;

static Span SP(int c, int pa, int pb)
{
    Span s;
    s.a = pt[c][pa];
    s.b = pt[c][pb];
    return s;
}

#define IN_G2(s, o) ((o) >= (s).a.g2 && (o) < (s).b.g2)
#define IN_MX(s, o) ((o) >= (s).a.mx && (o) < (s).b.mx)

static int span_draws(Span s, Draw **out, int max)
{
    int i, n = 0;
    for (i = 0; i < ndraw; i++)
        if (IN_G2(s, draws[i].off)) {
            if (n < max)
                out[n] = &draws[i];
            n++;
        }
    return n;
}

static int span_dls(Span s, Dl **out, int max)
{
    int i, n = 0;
    for (i = 0; i < ndl; i++)
        if (IN_G2(s, dls[i].off)) {
            if (n < max)
                out[n] = &dls[i];
            n++;
        }
    return n;
}

static int span_tbs(Span s, Tb **out)
{
    int i, n = 0;
    for (i = 0; i < ntb; i++)
        if (IN_G2(s, tbs[i].off)) {
            if (out && !n)
                *out = &tbs[i];
            n++;
        }
    return n;
}

static int span_clears(Span s, Clr **out, int max)
{
    int i, n = 0;
    for (i = 0; i < nclear; i++)
        if (IN_G2(s, clears[i].off)) {
            if (n < max)
                out[n] = &clears[i];
            n++;
        }
    return n;
}

/* the Glide calls in a span; the window hook's grSstControl answers a focus change that
   may come at any time, so it is left out unless asked for by name */
static int span_calls(Span s, const char *name, char *first, int firstn)
{
    int i, n = 0;
    for (i = 0; i < ncall; i++) {
        if (!IN_G2(s, calls[i].off))
            continue;
        if (name ? strcmp(calls[i].name, name) != 0 : !strcmp(calls[i].name, "grSstControl"))
            continue;
        if (!n && first)
            snprintf(first, (size_t)firstn, "%s %s", calls[i].name, calls[i].args);
        n++;
    }
    return n;
}

/* g2rec lines in a span starting with `prefix` */
static int g2_lines(Span s, const char *prefix, char *first, int firstn)
{
    int i, n = 0;
    size_t l = strlen(prefix);
    for (i = 0; i < g2.n; i++)
        if (IN_G2(s, g2.off[i]) && !strncmp(g2.s[i], prefix, l)) {
            if (!n && first)
                snprintf(first, (size_t)firstn, "%s", g2.s[i]);
            n++;
        }
    return n;
}

/* mglx lines in a span starting with `prefix` and holding `sub` */
static int mx_lines(Span s, const char *prefix, const char *sub, char *first, int firstn)
{
    int i, n = 0;
    size_t l = strlen(prefix);
    for (i = 0; i < mx.n; i++)
        if (IN_MX(s, mx.off[i]) && !strncmp(mx.s[i], prefix, l) && (!sub || strstr(mx.s[i], sub))) {
            if (!n && first)
                snprintf(first, (size_t)firstn, "%s", mx.s[i]);
            n++;
        }
    return n;
}

static int no_bang(Span s, const char *where)
{
    char first[300];
    int n = mx_lines(s, "!!!", NULL, first, sizeof first);
    if (n)
        W("%d !!! line(s) in mglx's log %s, the first: \"%s\"", n, where, first);
    return n == 0;
}

/* ---- what a draw reads (Glide 2's combine units) ----------------------------------------- */
static int fn_other(int fn) { return fn >= 3 && fn <= 8; }
static int fn_local(int fn) { return fn != 0 && fn != 3; }

/* does the FBI's colour or alpha combine read its texture input? */
static int fbi_tex(const Gst *g)
{
    int cf = g->cc[1] & 7, af = g->ac[1] & 7;
    return (fn_other(g->cc[0]) && g->cc[3] == GR_COMBINE_OTHER_TEXTURE) || cf == 4 || cf == 5 ||
           (cf == 2 && g->ac[3] == GR_COMBINE_OTHER_TEXTURE) ||
           (fn_other(g->ac[0]) && g->ac[3] == GR_COMBINE_OTHER_TEXTURE) || af == 4 || af == 5 ||
           (af == 2 && g->ac[3] == GR_COMBINE_OTHER_TEXTURE);
}

/* does TMU t's combine read its own texel, or the upstream TMU's output? */
static int tmu_local(const Gst *g, int t)
{
    const int *c = g->tc[t];
    return fn_local(c[0]) || (c[0] && ((c[1] & 7) == 1 || (c[1] & 7) == 3)) ||
           fn_local(c[2]) || (c[2] && ((c[3] & 7) == 1 || (c[3] & 7) == 3));
}

static int tmu_other(const Gst *g, int t)
{
    const int *c = g->tc[t];
    return fn_other(c[0]) || (c[0] && (c[1] & 7) == 2) || fn_other(c[2]) || (c[2] && (c[3] & 7) == 2);
}

/* the state a step's draws need */
typedef struct {
    int tex;            /* 0 untextured, 1 TMU 0 only, 2 TMU 0 and TMU 1 */
    int t0, t1;         /* the textures expected on TMU 0 and TMU 1 */
    int depth_en, aux;  /* depth test, depth writes */
    int bsf, bdf;       /* the RGB blend factors */
    int afunc, aref;    /* aref -1: not checked */
} Want;

static void check_state(const Draw *d, const Want *w, int c, const char *what, int *reported)
{
    const Gst *g = &d->st;
    char buf[400];
    int tex_r = fbi_tex(g), t0l = tex_r && tmu_local(g, 0), t1u = tex_r && tmu_other(g, 0);
    buf[0] = 0;
    if (!g->open)
        snprintf(buf, sizeof buf, "drawn with no Glide window open");
    else if (w->tex == 0 && tex_r)
        snprintf(buf, sizeof buf, "untextured, but the combine reads a TMU (cc %d %d %d %d, ac %d %d %d %d)",
                 g->cc[0], g->cc[1], g->cc[2], g->cc[3], g->ac[0], g->ac[1], g->ac[2], g->ac[3]);
    else if (w->tex >= 1 && !t0l)
        snprintf(buf, sizeof buf, "TMU 0's texel is not read (cc %d %d %d %d, tc0 %d %d %d %d)",
                 g->cc[0], g->cc[1], g->cc[2], g->cc[3], g->tc[0][0], g->tc[0][1], g->tc[0][2], g->tc[0][3]);
    else if (w->tex == 1 && t1u)
        snprintf(buf, sizeof buf, "one texture, but TMU 0 reads TMU 1 (tc0 %d %d %d %d)",
                 g->tc[0][0], g->tc[0][1], g->tc[0][2], g->tc[0][3]);
    else if (w->tex == 2 && !t1u)
        snprintf(buf, sizeof buf, "multitexture, but TMU 1 is not read (tc0 %d %d %d %d)",
                 g->tc[0][0], g->tc[0][1], g->tc[0][2], g->tc[0][3]);
    else if (g->depth_en != w->depth_en || g->aux != w->aux || g->aplanes)
        snprintf(buf, sizeof buf, "depth buffering %d, depth writes %d, alpha planes %d; want %d, %d, 0",
                 g->depth_en, g->aux, g->aplanes, w->depth_en, w->aux);
    else if (w->depth_en && g->zfunc != GR_CMP_LEQUAL)
        snprintf(buf, sizeof buf, "depth function %d, want GR_CMP_LEQUAL", g->zfunc);
    else if (!g->rgb)
        snprintf(buf, sizeof buf, "drawn with the RGB write mask off");
    else if (g->blend[0] != w->bsf || g->blend[1] != w->bdf)
        snprintf(buf, sizeof buf, "blend %d %d, want %d %d", g->blend[0], g->blend[1], w->bsf, w->bdf);
    else if (g->afunc != w->afunc || (w->aref >= 0 && g->aref != w->aref))
        snprintf(buf, sizeof buf, "alpha test %d ref %d, want %d ref %d", g->afunc, g->aref, w->afunc,
                 w->aref);
    else {
        int t;
        for (t = 0; t < (w->tex == 2 ? 2 : w->tex); t++) {
            const Tex *x = &tex[t ? w->t1 : w->t0];
            if (!g->src[t].set || g->src[t].addr != x->addr[c] || g->src[t].fmt != x->fmt ||
                g->src[t].large != x->large || g->src[t].small != x->small ||
                g->src[t].aspect != x->aspect) {
                snprintf(buf, sizeof buf, "TMU %d's grTexSource is %s 0x%x lods %d-%d aspect %d fmt %d; "
                         "want %s at 0x%x lods %d-%d aspect %d fmt %d", t,
                         g->src[t].set ? "" : "(none)", g->src[t].addr, g->src[t].large, g->src[t].small,
                         g->src[t].aspect, g->src[t].fmt, x->name, x->addr[c], x->large, x->small,
                         x->aspect, x->fmt);
                break;
            }
        }
    }
    if (buf[0] && !(*reported)++)
        W("%s (g2rec line %d): %s", what, d->line + 1, buf);
}

/* ---- vertices ------------------------------------------------------------------------------ */
typedef struct {
    Win w;
    float rgba[4];      /* the colour Glide gets, exactly */
    int tex;            /* 0 none, 1 unit 0, 2 units 0 and 1 */
    double st[2], ts[2], lst[2], lts[2];
    double ztol;
} Exp;

static float col255(float c)
{
    return (float)((double)c * 255.0);  /* 255 c, rounded once to float, as the caller's
                                           round-to-nearest gives it */
}

static void exp_colour(Exp *e, const float rgba[4])
{
    int k;
    for (k = 0; k < 4; k++)
        e->rgba[k] = col255(rgba[k]);
}

static int vmatch(const float *v, const Exp *e, char *why, int whyn)
{
    double tol_z = e->ztol > 0 ? e->ztol : 0.5;
    double oow = v[8];
    if (fabs(v[0] - e->w.x) > 0.05 || fabs(v[1] - e->w.y) > 0.05) {
        snprintf(why, (size_t)whyn, "at (%.3f, %.3f), want (%.3f, %.3f)", v[0], v[1], e->w.x, e->w.y);
        return 0;
    }
    if (fabs(v[6] - e->w.ooz) > tol_z) {
        snprintf(why, (size_t)whyn, "ooz %.3f, want %.3f", v[6], e->w.ooz);
        return 0;
    }
    if (fabs(oow - e->w.oow) > 1e-5 * fabs(e->w.oow) + 1e-9) {
        snprintf(why, (size_t)whyn, "oow %.9g, want %.9g", oow, e->w.oow);
        return 0;
    }
    if (v[3] != e->rgba[0] || v[4] != e->rgba[1] || v[5] != e->rgba[2] || v[7] != e->rgba[3]) {
        snprintf(why, (size_t)whyn, "colour %.6g %.6g %.6g %.6g, want %.6g %.6g %.6g %.6g", v[3], v[4],
                 v[5], v[7], e->rgba[0], e->rgba[1], e->rgba[2], e->rgba[3]);
        return 0;
    }
    if (e->tex >= 1) {
        double s = e->st[0] * e->ts[0] * oow, t = e->st[1] * e->ts[1] * oow;
        if (fabs(v[9] - s) > 1e-5 * fabs(s) + 1e-6 || fabs(v[10] - t) > 1e-5 * fabs(t) + 1e-6 ||
            v[11] != v[8]) {
            snprintf(why, (size_t)whyn, "TMU 0 s/w %.7g t/w %.7g w %.7g, want %.7g %.7g %.7g", v[9], v[10],
                     v[11], s, t, oow);
            return 0;
        }
    }
    if (e->tex == 2) {
        double s = e->lst[0] * e->lts[0] * oow, t = e->lst[1] * e->lts[1] * oow;
        if (fabs(v[12] - s) > 1e-5 * fabs(s) + 1e-6 || fabs(v[13] - t) > 1e-5 * fabs(t) + 1e-6 ||
            v[14] != v[8]) {
            snprintf(why, (size_t)whyn, "TMU 1 s/w %.7g t/w %.7g w %.7g, want %.7g %.7g %.7g", v[12],
                     v[13], v[14], s, t, oow);
            return 0;
        }
    }
    return 1;
}

/* a draw against its expected vertices, in order */
static int draw_match(const Draw *d, const Exp *e, int n, const char *what)
{
    char why[300];
    int k;
    if (d->n != n || d->nlogged != n) {
        W("%s (g2rec line %d): %d vertices (%d logged), want %d", what, d->line + 1, d->n, d->nlogged, n);
        return 0;
    }
    for (k = 0; k < n; k++)
        if (!vmatch(d->v[k], &e[k], why, sizeof why)) {
            W("%s (g2rec line %d) vertex %d: %s", what, d->line + 1, k, why);
            return 0;
        }
    return 1;
}

static double area(const Draw *d)
{
    double a = 0;
    int k, n = d->nlogged < MAXV ? d->nlogged : MAXV;
    for (k = 0; k < n; k++) {
        const float *p = d->v[k], *q = d->v[(k + 1) % n];
        a += (double)p[0] * q[1] - (double)q[0] * p[1];
    }
    return fabs(a) / 2;
}

static int inside_viewport(const Draw *d, double x0, double y0, double x1, double y1)
{
    int k;
    for (k = 0; k < d->nlogged && k < MAXV; k++)
        if (d->v[k][0] < x0 - 0.5 || d->v[k][0] > x1 + 0.5 || d->v[k][1] < y0 - 0.5 ||
            d->v[k][1] > y1 + 0.5)
            return 0;
    return 1;
}

/* ---- textures ---------------------------------------------------------------------------- */
/* the downloads of texture ti in a span: every level, its md5, one address; sets its
   address for the cycle */
static void check_tex_downloads(int c, Span s, int ti, int *used)
{
    Tex *t = &tex[ti];
    Dl *list[64];
    int n = span_dls(s, list, 64), i, k, found = 0;
    unsigned addr = 0;
    if (n > 64)
        n = 64;
    for (k = 0; k < t->nlev; k++) {
        Dl *hit = NULL;
        for (i = 0; i < n; i++)
            if (!strcmp(list[i]->md5, t->md5[k]) && list[i]->lod == t->large + k) {
                hit = list[i];
                used[i] = 1;
                break;
            }
        if (!hit) {
            W("%s level %d (md5 %s, lod %d) was not downloaded here", t->name, k, t->md5[k], t->large + k);
            continue;
        }
        found++;
        if (hit->tmu != t->tmu || hit->large != t->large || hit->aspect != t->aspect ||
            hit->fmt != t->fmt || hit->n != t->bytes[k] || hit->t0 != 0 || hit->t1 != lev_h(t, k) - 1)
            W("%s level %d: tmu %d large %d aspect %d fmt %d n=%u rows %d-%d; want %d %d %d %d n=%u "
              "rows 0-%d", t->name, k, hit->tmu, hit->large, hit->aspect, hit->fmt, hit->n, hit->t0,
              hit->t1, t->tmu, t->large, t->aspect, t->fmt, t->bytes[k], lev_h(t, k) - 1);
        if (!addr)
            addr = hit->addr;
        else if (hit->addr != addr)
            W("%s level %d went to 0x%x, level 0 to 0x%x", t->name, k, hit->addr, addr);
    }
    if (found)
        t->addr[c] = addr;
}

/* ==== the checks of one cycle ============================================================== */
static void want_set(Want *w, int tx, int t0, int t1, int depth, int aux, int bsf, int bdf, int af, int ar)
{
    w->tex = tx;
    w->t0 = t0;
    w->t1 = t1;
    w->depth_en = depth;
    w->aux = aux;
    w->bsf = bsf;
    w->bdf = bdf;
    w->afunc = af;
    w->aref = ar;
}

static void exp_3d(Exp *e, const M4 *MV, double dn, double df, const float xyz[3], const float rgba[4],
                   int tx, const float *st, int ti, const float *lst)
{
    memset(e, 0, sizeof *e);
    e->w = project(&P3d, MV, vp_full, dn, df, xyz);
    exp_colour(e, rgba);
    e->tex = tx;
    if (tx >= 1) {
        e->st[0] = st[0];
        e->st[1] = st[1];
        e->ts[0] = tex[ti].ts[0];
        e->ts[1] = tex[ti].ts[1];
    }
    if (tx == 2) {
        e->lst[0] = lst[0];
        e->lst[1] = lst[1];
        e->lts[0] = tex[T_LM].ts[0];
        e->lts[1] = tex[T_LM].ts[1];
    }
}

/* the clear rule: what the model of Glide's state says the clear wrote, against what GL
   asked for; and, as plan 6.3 states it for Quake II's depth-only clear, that before the
   clear the last grDepthMask comes after the last grColorMask and says the depth mask */
static void check_clear(int c, Span s, int want_n, int colour, int depth, const unsigned clip[4],
                        int textual)
{
    Clr *list[8];
    int n = span_clears(s, list, 8), i;
    (void)c;
    if (n != want_n) {
        W("%d grBufferClear call(s), want %d", n, want_n);
        return;
    }
    for (i = 0; i < n && i < 8; i++) {
        const Clr *cl = list[i];
        const Gst *g = &cl->st;
        int d = g->aux && !g->aplanes && g->depth_en, a = g->aux && g->aplanes;
        if (cl->color != 0x80ff0080u || cl->alpha != 0 || cl->depth != 65535)
            W("grBufferClear 0x%x %u %u, want 0x80ff0080 0 65535 (glClearColor(1, 0, 0.5, 0.5))",
              cl->color, cl->alpha, cl->depth);
        if (g->rgb != colour)
            W("the colour buffer %s cleared (RGB mask %d)", g->rgb ? "IS" : "is NOT", g->rgb);
        if (d != depth)
            W("the depth buffer %s cleared (depth buffering %d, aux writes %d, alpha planes %d)",
              d ? "IS" : "is NOT", g->depth_en, g->aux, g->aplanes);
        if (a)
            W("the aux buffer is cleared as ALPHA planes");
        if (g->clip[0] != clip[0] || g->clip[1] != clip[1] || g->clip[2] != clip[2] ||
            g->clip[3] != clip[3])
            W("clip window %u %u %u %u, want %u %u %u %u", g->clip[0], g->clip[1], g->clip[2],
              g->clip[3], clip[0], clip[1], clip[2], clip[3]);
        if (textual) {
            int k, ldm = -1, lcm = -1, dmv = -1;
            for (k = ncall - 1; k >= 0; k--) {
                if (calls[k].line >= cl->line)
                    continue;
                if (!strcmp(calls[k].name, "grSstWinOpen"))
                    break;
                if (ldm < 0 && !strcmp(calls[k].name, "grDepthMask")) {
                    ldm = calls[k].line;
                    dmv = (int)num(calls[k].args);
                }
                if (lcm < 0 && !strcmp(calls[k].name, "grColorMask"))
                    lcm = calls[k].line;
                if (ldm >= 0 && lcm >= 0)
                    break;
            }
            if (!g->depth_en)
                W("depth buffering is off at the clear");
            if (ldm < 0)
                W("no grDepthMask before the clear");
            else if (lcm > ldm)
                W("the last grColorMask (g2rec line %d) comes after the last grDepthMask (line %d)",
                  lcm + 1, ldm + 1);
            else if (dmv != 1)
                W("the last grDepthMask before the clear says %d; GL's depth mask is 1", dmv);
        }
    }
}

static void check_cycle(int c)
{
    CycRes *r = &R[c];
    Span s;
    char first[400], buf[400];
    int i, k, n;
    Draw *dl[512];
    Want w;
    Exp e[8];
    static const unsigned full[4] = { 0, 0, VW, VH }, box[4] = { 100, 310, 300, 430 };
    static const float white[4] = { 1, 1, 1, 1 };
    const unsigned vb = 1u;     /* g2rec line numbers are 1-based in messages */
    (void)vb;

    if (!r->ran)
        return;

    /* ---- the DLL and its exports ---- */
    s = SP(c, P_START, P_LOADED);
    if (!r->loaded)
        W("LoadLibrary(mglx.dll) failed, error %lu", (unsigned long)r->load_err);
    if (s.b.g2 != s.a.g2)
        W("g2rec's log grew by %lu bytes: Glide was called from DllMain",
          (unsigned long)(s.b.g2 - s.a.g2));
    if (s.b.mx != s.a.mx)
        W("mglx's log grew by %lu bytes in DllMain", (unsigned long)(s.b.mx - s.a.mx));
    done("c%d LoadLibrary: no Glide call and no log line from DllMain", c);
    if (!r->loaded)
        return;

    if (r->names_ok != g_nexp_ord || g_nexp_ord != 368)
        W("%d of %d exports.txt names resolve (want 368); the first missing: %s", r->names_ok,
          g_nexp_ord, r->first_null[0] ? r->first_null : "-");
    if (r->exp_names != 368 || r->exp_funcs != 368 || r->exp_base != 1)
        W("the export directory holds %d names and %d functions from ordinal %d; want 368, 368, 1",
          r->exp_names, r->exp_funcs, r->exp_base);
    if (r->dash_exported)
        W("%d of the six wglGetProcAddress-only names are exported", r->dash_exported);
    if (c == 1 && r->ord_bad)
        W("%d ordinals resolve to another address than their name", r->ord_bad);
    if (r->missing_n)
        W("%d function(s) mglsmoke calls are missing:%s", r->missing_n, r->missing);
    s = SP(c, P_LOADED, P_PROCS);
    if (s.b.g2 != s.a.g2 || s.b.mx != s.a.mx)
        W("GetProcAddress made a log grow");
    done("c%d exports: every name of exports.txt%s, exactly 368, none of the six", c,
         c == 1 ? " and every ordinal" : "");
    if (r->missing_n || !r->hwnd)
        return;

    /* ---- the pixel format ---- */
    s = SP(c, P_PROCS, P_PF);
    if (r->client_w != VW || r->client_h != VH)
        W("the window's client area is %dx%d, not 640x480", r->client_w, r->client_h);
    if (r->pf_choose != 1 || !r->pf_set || r->pf_desc != 1 || r->pf_descnull != 1)
        W("choose %d, set %d, describe(1) %d, describe(NULL) %d; want 1, TRUE, 1, 1", r->pf_choose,
          r->pf_set, r->pf_desc, r->pf_descnull);
    if ((r->pfd.dwFlags & (PFD_DRAW_TO_WINDOW | PFD_SUPPORT_OPENGL | PFD_DOUBLEBUFFER)) !=
            (PFD_DRAW_TO_WINDOW | PFD_SUPPORT_OPENGL | PFD_DOUBLEBUFFER) ||
        r->pfd.iPixelType != PFD_TYPE_RGBA || r->pfd.cColorBits != 16 || r->pfd.cRedBits != 5 ||
        r->pfd.cRedShift != 11 || r->pfd.cGreenBits != 6 || r->pfd.cGreenShift != 5 ||
        r->pfd.cBlueBits != 5 || r->pfd.cBlueShift != 0 || r->pfd.cAlphaBits != 0 ||
        r->pfd.cDepthBits != 16 || r->pfd.cStencilBits != 0)
        W("format 1: flags 0x%lx type %d colour %d (R%d@%d G%d@%d B%d@%d A%d) depth %d stencil %d",
          (unsigned long)r->pfd.dwFlags, r->pfd.iPixelType, r->pfd.cColorBits, r->pfd.cRedBits,
          r->pfd.cRedShift, r->pfd.cGreenBits, r->pfd.cGreenShift, r->pfd.cBlueBits,
          r->pfd.cBlueShift, r->pfd.cAlphaBits, r->pfd.cDepthBits, r->pfd.cStencilBits);
    if (span_calls(s, NULL, first, sizeof first))
        W("a Glide call: %s", first);
    done("c%d pixel format: one RGB565 double-buffered format with a 16-bit depth buffer", c);

    /* ---- the context ---- */
    s = SP(c, P_PF, P_CREATED);
    if (!r->ctx)
        W("wglCreateContext returned NULL");
    snprintf(buf, sizeof buf, "# g2rec 1 session=%d ", c);
    if (!g2_lines(s, buf, NULL, 0))
        W("no \"%s\" header: not g2rec's session %d", buf, c);
    if (span_calls(s, "grGlideInit", NULL, 0) != 1 || span_calls(s, "grSstQueryHardware", NULL, 0) != 1)
        W("grGlideInit %d, grSstQueryHardware %d times; want once each",
          span_calls(s, "grGlideInit", NULL, 0), span_calls(s, "grSstQueryHardware", NULL, 0));
    if (span_calls(s, "grSstSelect", first, sizeof first) != 1 || strcmp(first, "grSstSelect 0"))
        W("grSstSelect: \"%s\", want grSstSelect 0 once", first);
    n = span_calls(s, "grSstWinOpen", first, sizeof first);
    snprintf(buf, sizeof buf, "grSstWinOpen h:%08lx 7 0 0 0 2 1", (unsigned long)(ULONG_PTR)r->hwnd);
    if (n != 1 || strcmp(first, buf))
        W("%d grSstWinOpen, the first \"%s\"; want one \"%s\" (640x480, 60 Hz, ARGB, upper-left, "
          "two colour buffers, one aux)", n, n ? first : "", buf);
    if (n >= 1 && !g2_lines(s, ".ret 1", NULL, 0))
        W("grSstWinOpen did not return 1");
    for (i = P_LOADED; i <= P_CREATED; i++)
        ;
    s = SP(c, P_LOADED, P_CREATED);
    if (!mx_lines(s, "mglx ", "personality=332 exe=mglsmoke.exe", first, sizeof first))
        W("no \"mglx 0.1.N ... personality=332 exe=mglsmoke.exe\" first line in mglx's log");
    s = SP(c, P_PF, P_CREATED);
    if (!mx_lines(s, "wglCreateContext(", "640x480 (resolution 0x7)", NULL, 0))
        W("no \"wglCreateContext(...): ... 640x480 (resolution 0x7)\" line in mglx's log");
    no_bang(s, "at wglCreateContext");
    done("c%d wglCreateContext: one grSstWinOpen on the game's window", c);

    s = SP(c, P_CREATED, P_CURRENT);
    if (!r->make || !r->cur_ok || !r->dc_ok)
        W("wglMakeCurrent %d, current context %s, current DC %s", r->make, r->cur_ok ? "right" : "WRONG",
          r->dc_ok ? "right" : "WRONG");
    no_bang(s, "at wglMakeCurrent");
    done("c%d wglMakeCurrent", c);

    {
        static const char *const want_s[4] = {
            "3Dfx Interactive Inc.", "3Dfx Interactive Voodoo(tm)", "1.1",
            "3DFX_set_global_palette WGL_EXT_swap_control GL_EXT_paletted_texture "
            "GL_EXT_shared_texture_palette GL_SGIS_multitexture "
        };
        static const char *const nm[4] = { "GL_VENDOR", "GL_RENDERER", "GL_VERSION", "GL_EXTENSIONS" };
        s = SP(c, P_CURRENT, P_STRINGS);
        for (i = 0; i < 4; i++)
            if (r->str_null[i] || strcmp(r->str[i], want_s[i]))
                W("%s is \"%s\", want \"%s\"", nm[i], r->str_null[i] ? "(NULL)" : r->str[i], want_s[i]);
        if (s.b.g2 != s.a.g2 || s.b.mx != s.a.mx)
            W("glGetString wrote a log line");
        done("c%d glGetString: the four strings byte for byte", c);
    }

    s = SP(c, P_STRINGS, P_EXTS);
    for (i = 0; i < 6; i++)
        if (!r->ext[i])
            W("wglGetProcAddress(%s) is NULL", ext_names[i]);
    if (r->ext_inside != 6)
        W("%d of the six addresses are inside mglx.dll", r->ext_inside);
    no_bang(s, "at wglGetProcAddress");
    done("c%d wglGetProcAddress: the six extension names", c);
    if (r->ext_inside != 6)
        return;

    s = SP(c, P_EXTS, P_UPLOADS);
    if (!r->swapint)
        W("wglSwapIntervalEXT(1) returned FALSE");
    no_bang(s, "in the default state and the uploads");
    if (span_dls(s, NULL, 0) || span_tbs(s, NULL) || span_draws(s, NULL, 0))
        W("%d download(s), %d palette(s), %d draw(s) before any glBegin (tex.c sends texels at the "
          "first draw)", span_dls(s, NULL, 0), span_tbs(s, NULL), span_draws(s, NULL, 0));
    done("c%d default state, palette (%s) and texture uploads: nothing sent yet", c,
         c == 2 ? "glColorTableEXT" : "gl3DfxSetPaletteEXT");

    /* ---- frame 1 ---- */
    s = SP(c, P_UPLOADS, P_F1_SETUP2D);
    if (span_draws(s, NULL, 0) || span_clears(s, NULL, 0))
        W("the 2D setup drew or cleared");
    no_bang(s, "in the 2D setup");
    done("c%d frame 1: R_BeginFrame's 2D setup and glDrawBuffer(GL_BACK)", c);

    s = SP(c, P_F1_SETUP2D, P_F1_CLEAR);
    check_clear(c, s, 1, 0, 1, full, 1);
    no_bang(s, "at the clear");
    done("c%d frame 1: R_Clear's depth-only clear with GL_DEPTH_TEST off (the clear rule)", c);

    if (c == 1) {
        s = SP(c, P_F1_CLEAR, P_CV1);
        check_clear(c, s, 1, 1, 1, box, 0);
        done("c1 clear: scissor box (100,50 200x120), colour and depth, GL_DEPTH_TEST off");
        s = SP(c, P_CV1, P_CV2);
        check_clear(c, s, 1, 1, 1, box, 0);
        done("c1 clear: scissor box, colour and depth, GL_DEPTH_TEST on");
        s = SP(c, P_CV2, P_CV3);
        check_clear(c, s, 1, 1, 1, full, 0);
        done("c1 clear: a 300x200 viewport does not clip glClear");
        s = SP(c, P_CV3, P_CV4);
        check_clear(c, s, 1, 1, 0, full, 0);
        done("c1 clear: the colour buffer only");
        s = SP(c, P_CV5A, P_CV5);
        if (span_calls(s, NULL, first, sizeof first))
            W("a Glide call for a depth-only clear with the depth mask off: %s", first);
        done("c1 clear: depth only with glDepthMask(GL_FALSE) sends nothing");
        s = SP(c, P_CV5, P_CV6);
        check_clear(c, s, 1, 0, 1, full, 1);
        done("c1 clear: depth only with GL_DEPTH_TEST on");
        s = SP(c, P_F1_CLEAR, P_CV6);
        no_bang(s, "in the clears");
        done("c1 clears: no !!! line");
    }

    /* the modelview Quake II reads back */
    for (i = 0; i < 16; i++)
        if (fabs(r->mv[i] - MVw.m[i]) > 1e-5 + 2e-6 * fabs(MVw.m[i]))
            W("element %d is %.9g, want %.9g", i, r->mv[i], MVw.m[i]);
    done("c%d R_SetupGL: glGetFloatv(GL_MODELVIEW_MATRIX) is the world matrix", c);

    /* the world: two lightmapped polygons */
    s = SP(c, P_SETUPGL, P_WORLD_A);
    {
        int used[64] = { 0 };
        Tb *tb = NULL;
        int ntbs = span_tbs(s, &tb), nd = span_dls(s, NULL, 0), extra = 0;
        check_tex_downloads(c, s, T_WALL, used);
        check_tex_downloads(c, s, T_LM, used);
        for (i = 0; i < nd && i < 64; i++)
            extra += !used[i];
        if (extra)
            W("%d download(s) that are neither the wall's levels nor the lightmap", extra);
        if (ntbs != 1)
            W("%d palette download(s), want 1 (the TMUs held no palette)", ntbs);
        else if (strcmp(tb->md5, pal_md5) || tb->n != 1024 || tb->type != 2)
            W("the palette: type %d n=%u md5 %s; want type 2 (GR_TEXTABLE_PALETTE) n=1024 md5 %s",
              tb->type, tb->n, tb->md5, pal_md5);
    }
    done("c%d world A: the wall's 7 levels, the palette and the lightmap reach the TMUs", c);
    n = span_draws(s, dl, 512);
    want_set(&w, 2, T_WALL, T_LM, 1, 1, GR_BLEND_ONE, GR_BLEND_ZERO, GR_CMP_ALWAYS, -1);
    if (n != 2)
        W("%d draws, want 2 (one grDrawPolygonVertexList per polygon)", n);
    {
        int rep = 0;
        for (i = 0; i < n && i < 2; i++) {
            for (k = 0; k < 4; k++)
                exp_3d(&e[k], &MVw, 0, 1, world[i][k].xyz, white, 2, world[i][k].st, T_WALL,
                       world[i][k].lst);
            if (dl[i]->tri)
                W("polygon %d went as grDrawTriangle", i);
            draw_match(dl[i], e, 4, i ? "polygon 1" : "polygon 0");
            check_state(dl[i], &w, c, "world polygon", &rep);
        }
    }
    done("c%d world A: two multitextured polygons, wall on TMU 0 and lightmap on TMU 1", c);

    /* the lightmap update between its two draws */
    s = SP(c, P_WORLD_A, P_LMSUB);
    {
        Dl *one[4];
        Span a = SP(c, P_SETUPGL, P_WORLD_A), b = SP(c, P_LMSUB, P_WORLD_B);
        Draw *da[8], *db[8];
        int na = span_draws(a, da, 8), nb = span_draws(b, db, 8);
        n = span_dls(s, one, 4);
        if (span_draws(s, NULL, 0))
            W("glTexSubImage2D drew");
        if (n != 1)
            W("%d downloads, want exactly 1", n);
        else {
            const Dl *d = one[0];
            if (d->tmu != 1 || d->addr != tex[T_LM].addr[c] || d->lod != 1 || d->large != 1 ||
                d->aspect != GR_ASPECT_1x1 || d->fmt != GR_TEXFMT_RGB_565 || d->t0 != 32 || d->t1 != 39 ||
                d->n != 2048 || strcmp(d->md5, lm_sub_md5))
                W("got tmu %d a:%x lod %d/%d aspect %d fmt %d rows %d-%d n=%u md5 %s; want tmu 1 a:%x "
                  "lod 1/1 aspect 3 fmt 10 rows 32-39 n=2048 md5 %s", d->tmu, d->addr, d->lod, d->large,
                  d->aspect, d->fmt, d->t0, d->t1, d->n, d->md5, tex[T_LM].addr[c], lm_sub_md5);
            if (!na || !nb)
                W("the lightmap is not drawn both before (%d) and after (%d)", na, nb);
            else if (!(da[na - 1]->line < d->line && d->line < db[0]->line))
                W("the rows (g2rec line %d) are not between the last draw before (line %d) and the "
                  "first after (line %d)", d->line + 1, da[na - 1]->line + 1, db[0]->line + 1);
        }
    }
    no_bang(s, "at glTexSubImage2D");
    done("c%d lightmap update: glTexSubImage2D's rows 32-39 reach TMU 1 at once, between the "
         "lightmap's two draws", c);

    s = SP(c, P_LMSUB, P_WORLD_B);
    n = span_draws(s, dl, 512);
    if (n != 2)
        W("%d draws, want 2", n);
    if (span_dls(s, NULL, 0) || span_tbs(s, NULL))
        W("%d download(s) and %d palette(s): nothing should be sent again", span_dls(s, NULL, 0),
          span_tbs(s, NULL));
    {
        int rep = 0;
        for (i = 0; i < n && i < 2; i++) {
            for (k = 0; k < 4; k++)
                exp_3d(&e[k], &MVw, 0, 1, world[i][k].xyz, white, 2, world[i][k].st, T_WALL,
                       world[i][k].lst);
            draw_match(dl[i], e, 4, i ? "polygon 1" : "polygon 0");
            check_state(dl[i], &w, c, "world polygon", &rep);
        }
    }
    done("c%d world B: the same polygons again, nothing downloaded", c);

    /* the clipped triangle */
    s = SP(c, P_WORLD_B, P_CLIPTRI);
    n = span_draws(s, dl, 512);
    {
        Win wv[3];
        double poly[8][2], out[8][2], sum = 0, want = 0;
        int np = 3, no = 0, rep = 0;
        for (k = 0; k < 3; k++) {
            wv[k] = project(&P3d, &MVw, vp_full, 0, 1, clip_xyz[k]);
            poly[k][0] = wv[k].x;
            poly[k][1] = wv[k].y;
        }
        /* Sutherland-Hodgman against x >= 0, in window space (all three at one depth, so the
           projection keeps straight lines and the plane) */
        for (k = 0; k < np; k++) {
            const double *p = poly[k], *q = poly[(k + 1) % np];
            if (p[0] >= 0) {
                out[no][0] = p[0];
                out[no][1] = p[1];
                no++;
            }
            if ((p[0] >= 0) != (q[0] >= 0)) {
                double t = p[0] / (p[0] - q[0]);
                out[no][0] = 0;
                out[no][1] = p[1] + t * (q[1] - p[1]);
                no++;
            }
        }
        for (k = 0; k < no; k++)
            want += out[k][0] * out[(k + 1) % no][1] - out[(k + 1) % no][0] * out[k][1];
        want = fabs(want) / 2;
        want_set(&w, 1, T_WALL, 0, 1, 1, GR_BLEND_ONE, GR_BLEND_ZERO, GR_CMP_ALWAYS, -1);
        for (i = 0; i < n && i < 512; i++) {
            sum += area(dl[i]);
            if (!inside_viewport(dl[i], 0, 0, VW, VH))
                W("draw %d has a vertex outside the viewport", i);
            check_state(dl[i], &w, c, "clipped triangle", &rep);
        }
        if (!n)
            W("nothing drawn");
        if (fabs(sum - want) > 0.5)
            W("area %.3f, want %.3f (the triangle cut at the left edge)", sum, want);
        if (wv[0].x >= 0)
            W("mglsmoke's triangle does not cross the left plane (x %.1f)", wv[0].x);
    }
    if (span_dls(s, NULL, 0))
        W("the wall was downloaded again");
    done("c%d clipped triangle: cut at the left plane, area kept", c);

    /* the sky */
    s = SP(c, P_CLIPTRI, P_SKY);
    {
        int used[64] = { 0 }, rep = 0;
        double sum = 0;
        check_tex_downloads(c, s, T_SKY, used);
        if (span_dls(s, NULL, 0) != 1)
            W("%d downloads, want the sky's one level", span_dls(s, NULL, 0));
        if (span_tbs(s, NULL))
            W("the palette was sent again (the TMUs hold it already)");
        n = span_draws(s, dl, 512);
        want_set(&w, 1, T_SKY, 0, 1, 1, GR_BLEND_ONE, GR_BLEND_ZERO, GR_CMP_ALWAYS, -1);
        for (i = 0; i < n && i < 512; i++) {
            sum += area(dl[i]);
            if (!inside_viewport(dl[i], 0, 0, VW, VH))
                W("sky draw %d (g2rec line %d) has a vertex outside the viewport", i, dl[i]->line + 1);
            check_state(dl[i], &w, c, "sky", &rep);
        }
        if (fabs(sum - (double)VW * VH) > 4)
            W("the sky's draws cover %.2f pixels, want %d (the box around the eye fills the screen "
              "once)", sum, VW * VH);
    }
    done("c%d sky: six GL_QUADS faces, clipped, cover the screen exactly once", c);

    /* the alias model */
    s = SP(c, P_SKY, P_ALIAS);
    {
        int used[64] = { 0 }, rep = 0;
        static const int strip_order[4][3] = { { 0, 1, 2 }, { 2, 1, 3 }, { 2, 3, 4 }, { 4, 3, 5 } };
        check_tex_downloads(c, s, T_SKIN, used);
        if (span_dls(s, NULL, 0) != tex[T_SKIN].nlev)
            W("%d downloads, want the skin's %d levels", span_dls(s, NULL, 0), tex[T_SKIN].nlev);
        if (span_tbs(s, NULL))
            W("the palette was sent again");
        n = span_draws(s, dl, 512);
        want_set(&w, 1, T_SKIN, 0, 1, 1, GR_BLEND_ONE, GR_BLEND_ZERO, GR_CMP_ALWAYS, -1);
        if (n != 5)
            W("%d draws, want 4 strip triangles and 1 fan", n);
        else {
            for (i = 0; i < 4; i++) {
                for (k = 0; k < 3; k++) {
                    int v = strip_order[i][k];
                    exp_3d(&e[k], &MVent, 0, 1, strip_xyz[v], strip_rgba[v], 1, strip_st[v], T_SKIN, NULL);
                }
                snprintf(buf, sizeof buf, "strip triangle %d", i);
                if (!dl[i]->tri)
                    W("%s is not a grDrawTriangle", buf);
                draw_match(dl[i], e, 3, buf);
                check_state(dl[i], &w, c, buf, &rep);
            }
            for (k = 0; k < 5; k++) {
                exp_3d(&e[k], &MVent, 0, 0.3, fan_xyz[k], fan_rgba[k], 1, fan_st[k], T_SKIN, NULL);
                e[k].ztol = 0.5;
            }
            if (dl[4]->tri)
                W("the fan is not one grDrawPolygonVertexList");
            draw_match(dl[4], e, 5, "the fan (glDepthRange 0..0.3)");
            check_state(dl[4], &w, c, "fan", &rep);
        }
    }
    done("c%d alias model: the strip as 4 triangles in GL's winding, the fan as one list, "
         "smooth colours, a 2:1 skin, the weapon's depth range", c);

    /* the sprite */
    s = SP(c, P_ALIAS, P_SPRITE);
    {
        int used[64] = { 0 }, rep = 0;
        check_tex_downloads(c, s, T_SPRITE, used);
        if (span_dls(s, NULL, 0) != tex[T_SPRITE].nlev)
            W("%d downloads, want %d", span_dls(s, NULL, 0), tex[T_SPRITE].nlev);
        n = span_draws(s, dl, 512);
        want_set(&w, 1, T_SPRITE, 0, 1, 1, GR_BLEND_ONE, GR_BLEND_ZERO, GR_CMP_GREATER, 169);
        if (n != 1)
            W("%d draws, want 1", n);
        else {
            for (k = 0; k < 4; k++)
                exp_3d(&e[k], &MVw, 0, 1, sprite_xyz[k], white, 1, quad_st[k], T_SPRITE, NULL);
            draw_match(dl[0], e, 4, "the sprite quad");
            check_state(dl[0], &w, c, "sprite", &rep);
        }
    }
    done("c%d sprite: one GL_QUADS quad, alpha test GREATER 0.666 as GR_CMP_GREATER 169", c);

    /* the particles */
    s = SP(c, P_SPRITE, P_PARTICLES);
    {
        int used[64] = { 0 }, rep = 0, bad = 0;
        static Draw *pl[NPART + 8];
        check_tex_downloads(c, s, T_PART, used);
        if (span_dls(s, NULL, 0) != tex[T_PART].nlev)
            W("%d downloads, want %d", span_dls(s, NULL, 0), tex[T_PART].nlev);
        n = span_draws(s, pl, NPART + 8);
        want_set(&w, 1, T_PART, 0, 1, 0, GR_BLEND_SRC_ALPHA, GR_BLEND_ONE_MINUS_SRC_ALPHA, GR_CMP_ALWAYS, -1);
        if (n != NPART)
            W("%d draws, want %d grDrawTriangle", n, NPART);
        for (i = 0; i < n && i < NPART; i++) {
            float rgba[4];
            for (k = 0; k < 4; k++)
                rgba[k] = (float)part_rgba[i][k];
            for (k = 0; k < 3; k++) {
                exp_3d(&e[k], &MVw, 0, 1, part_xyz[i][k], white, 1, part_st[k], T_PART, NULL);
                memcpy(e[k].rgba, rgba, sizeof rgba);
            }
            if (!pl[i]->tri)
                W("particle %d is not a grDrawTriangle", i);
            snprintf(buf, sizeof buf, "particle %d", i);
            if (!bad && !draw_match(pl[i], e, 3, buf))
                bad = 1;
            check_state(pl[i], &w, c, buf, &rep);
        }
    }
    done("c%d particles: %d triangles from one glBegin(GL_TRIANGLES) arrive whole and in order, "
         "depth writes off, blended", c, NPART);

    /* the alpha surface, through glLoadMatrixf */
    s = SP(c, P_PARTICLES, P_ALPHA);
    {
        M4 mvf;
        int rep = 0;
        for (i = 0; i < 16; i++)
            mvf.m[i] = r->mv[i];
        n = span_draws(s, dl, 512);
        want_set(&w, 1, T_WALL, 0, 1, 1, GR_BLEND_SRC_ALPHA, GR_BLEND_ONE_MINUS_SRC_ALPHA, GR_CMP_ALWAYS, -1);
        if (span_dls(s, NULL, 0))
            W("the wall was downloaded again");
        if (n != 1)
            W("%d draws, want 1", n);
        else {
            for (k = 0; k < 4; k++)
                exp_3d(&e[k], &mvf, 0, 1, alpha_xyz[k], alpha_rgba, 1, quad_st[k], T_WALL, NULL);
            draw_match(dl[0], e, 4, "the alpha surface");
            check_state(dl[0], &w, c, "alpha surface", &rep);
        }
    }
    done("c%d alpha surface: glLoadMatrixf of the saved matrix, colour (0.5, 0.5, 0.5, 0.375)", c);

    /* R_PolyBlend */
    s = SP(c, P_ALPHA, P_BLEND);
    {
        double sum = 0;
        int rep = 0;
        float want_c[4];
        n = span_draws(s, dl, 512);
        want_set(&w, 0, 0, 0, 0, 0, GR_BLEND_SRC_ALPHA, GR_BLEND_ONE_MINUS_SRC_ALPHA, GR_CMP_ALWAYS, -1);
        for (k = 0; k < 4; k++)
            want_c[k] = col255(pb_rgba[k]);
        if (!n)
            W("nothing drawn");
        for (i = 0; i < n && i < 512; i++) {
            sum += area(dl[i]);
            if (!inside_viewport(dl[i], 0, 0, VW, VH))
                W("a vertex outside the viewport");
            for (k = 0; k < dl[i]->nlogged && k < MAXV; k++)
                if (dl[i]->v[k][3] != want_c[0] || dl[i]->v[k][4] != want_c[1] ||
                    dl[i]->v[k][5] != want_c[2] || dl[i]->v[k][7] != want_c[3]) {
                    W("vertex colour %.6g %.6g %.6g %.6g, want %.6g %.6g %.6g %.6g", dl[i]->v[k][3],
                      dl[i]->v[k][4], dl[i]->v[k][5], dl[i]->v[k][7], want_c[0], want_c[1], want_c[2],
                      want_c[3]);
                    break;
                }
            check_state(dl[i], &w, c, "R_PolyBlend", &rep);
        }
        if (fabs(sum - (double)VW * VH) > 4)
            W("the quad covers %.2f pixels, want %d (it crosses all four side planes)", sum, VW * VH);
    }
    done("c%d R_PolyBlend: the untextured full-screen quad, no TMU read, depth test off", c);

    /* the 2D */
    s = SP(c, P_BLEND, P_2D);
    {
        int used[64] = { 0 }, rep = 0, bad = 0;
        static Draw *ql[NCHR + 8];
        check_tex_downloads(c, s, T_PIC, used);
        check_tex_downloads(c, s, T_CHARS, used);
        if (span_dls(s, NULL, 0) != 2)
            W("%d downloads, want the picture and the characters", span_dls(s, NULL, 0));
        n = span_draws(s, ql, NCHR + 8);
        if (n != nchr1 + 2)
            W("%d draws, want %d (the picture, %d characters, the fill)", n, nchr1 + 2, nchr1);
        else {
            static const float pq[4][4] = { { 16, 16, 0, 0 }, { 48, 16, 1, 0 }, { 48, 48, 1, 1 }, { 16, 48, 0, 1 } };
            want_set(&w, 1, T_PIC, 0, 0, 0, GR_BLEND_ONE, GR_BLEND_ZERO, GR_CMP_GREATER, 169);
            for (k = 0; k < 4; k++) {
                memset(&e[k], 0, sizeof e[k]);
                e[k].w = project2d(pq[k][0], pq[k][1]);
                exp_colour(&e[k], white);
                e[k].tex = 1;
                e[k].st[0] = pq[k][2];
                e[k].st[1] = pq[k][3];
                e[k].ts[0] = e[k].ts[1] = 256;
            }
            draw_match(ql[0], e, 4, "Draw_Pic");
            check_state(ql[0], &w, c, "Draw_Pic", &rep);
            want_set(&w, 1, T_CHARS, 0, 0, 0, GR_BLEND_ONE, GR_BLEND_ZERO, GR_CMP_GREATER, 169);
            for (i = 0; i < nchr1; i++) {
                static const float o[4][2] = { { 0, 0 }, { 8, 0 }, { 8, 8 }, { 0, 8 } };
                for (k = 0; k < 4; k++) {
                    memset(&e[k], 0, sizeof e[k]);
                    e[k].w = project2d(chr1[i].x + o[k][0], chr1[i].y + o[k][1]);
                    exp_colour(&e[k], white);
                    e[k].tex = 1;
                    e[k].st[0] = chr1[i].s + o[k][0] / 8 * 0.0625;
                    e[k].st[1] = chr1[i].t + o[k][1] / 8 * 0.0625;
                    e[k].ts[0] = e[k].ts[1] = 256;
                }
                snprintf(buf, sizeof buf, "character %d", i);
                if (!bad && !draw_match(ql[1 + i], e, 4, buf))
                    bad = 1;
                check_state(ql[1 + i], &w, c, buf, &rep);
            }
            {
                static const float fq[4][2] = { { 100, 100 }, { 150, 100 }, { 150, 120 }, { 100, 120 } };
                float fc[4];
                fc[0] = fill_rgb[0];
                fc[1] = fill_rgb[1];
                fc[2] = fill_rgb[2];
                fc[3] = 1;
                want_set(&w, 0, 0, 0, 0, 0, GR_BLEND_ONE, GR_BLEND_ZERO, GR_CMP_GREATER, 169);
                for (k = 0; k < 4; k++) {
                    memset(&e[k], 0, sizeof e[k]);
                    e[k].w = project2d(fq[k][0], fq[k][1]);
                    exp_colour(&e[k], fc);
                }
                draw_match(ql[n - 1], e, 4, "Draw_Fill");
                check_state(ql[n - 1], &w, c, "Draw_Fill", &rep);
                if (e[0].rgba[0] != 200.0f || e[0].rgba[1] != 100.0f || e[0].rgba[2] != 50.0f)
                    W("mglsmoke: 255 x (k / 255) is not k here (%g %g %g)", e[0].rgba[0], e[0].rgba[1],
                      e[0].rgba[2]);
            }
        }
    }
    done("c%d 2D: Draw_Pic, %d characters and Draw_Fill at exact pixels, alpha-tested", c, nchr1);

    s = SP(c, P_CREATED, P_SWAP1);
    if (r->err != GL_NO_ERROR)
        W("glGetError is 0x%x", r->err);
    no_bang(s, "during frame 1");
    done("c%d frame 1: no STUB or UNSUPPORTED line, glGetError 0", c);

    s = SP(c, P_ERR, P_SWAP1);
    if (!r->swap1)
        W("wglSwapBuffers returned FALSE");
    n = g2_lines(s, "@swap ", first, sizeof first);
    if (n != 1 || strncmp(first, "@swap 1 interval=1 ", 19))
        W("%d @swap line(s), the first \"%s\"; want one \"@swap 1 interval=1 ...\"", n, first);
    if (span_calls(s, NULL, first, sizeof first))
        W("a Glide call besides grBufferSwap: %s", first);
    if (!mx_lines(s, "wglSwapBuffers: first frame, swap interval 1", NULL, NULL, 0))
        W("no \"wglSwapBuffers: first frame, swap interval 1\" line");
    done("c%d frame 1: wglSwapBuffers is one grBufferSwap(1)", c);

    /* ---- frame 2 ---- */
    s = SP(c, P_SWAP1, P_F2_CLEAR);
    check_clear(c, s, 1, 0, 1, full, 1);
    done("c%d frame 2: R_Clear again (the clear rule)", c);
    s = SP(c, P_F2_CLEAR, P_F2_2D);
    n = span_draws(s, dl, 512);
    if (n != 1 + nchr2)
        W("%d draws, want %d (one polygon, %d characters)", n, 1 + nchr2, nchr2);
    else {
        int rep = 0;
        want_set(&w, 2, T_WALL, T_LM, 1, 1, GR_BLEND_ONE, GR_BLEND_ZERO, GR_CMP_ALWAYS, -1);
        for (k = 0; k < 4; k++)
            exp_3d(&e[k], &MVw, 0, 1, world[0][k].xyz, white, 2, world[0][k].st, T_WALL, world[0][k].lst);
        draw_match(dl[0], e, 4, "frame 2's polygon");
        check_state(dl[0], &w, c, "frame 2's polygon", &rep);
    }
    if (span_dls(s, NULL, 0) || span_tbs(s, NULL))
        W("%d download(s), %d palette(s): everything is resident", span_dls(s, NULL, 0), span_tbs(s, NULL));
    done("c%d frame 2: the world polygon and text, nothing downloaded", c);
    s = SP(c, P_F2_2D, P_SWAP2);
    n = g2_lines(s, "@swap ", first, sizeof first);
    if (!r->swap2 || r->err2 != GL_NO_ERROR)
        W("wglSwapBuffers %d, glGetError 0x%x", r->swap2, r->err2);
    if (n != 1 || strncmp(first, "@swap 2 interval=1 ", 19))
        W("%d @swap line(s), the first \"%s\"; want one \"@swap 2 interval=1 ...\"", n, first);
    s = SP(c, P_SWAP1, P_SWAP2);
    no_bang(s, "during frame 2");
    done("c%d frame 2: no !!! line, one grBufferSwap", c);

    /* ---- the window hook ---- */
    s = SP(c, P_SWAP2, P_ACTIVATE);
    {
        int d = -1, a = -1;
        for (i = 0; i < ncall; i++)
            if (IN_G2(s, calls[i].off) && !strcmp(calls[i].name, "grSstControl")) {
                unsigned code = num(calls[i].args);
                if (code == GR_CONTROL_DEACTIVATE && d < 0)
                    d = calls[i].line;
                if (code == GR_CONTROL_ACTIVATE && d >= 0)
                    a = calls[i].line;
            }
        if (d < 0 || a < 0)
            W("no grSstControl(GR_CONTROL_DEACTIVATE) then grSstControl(GR_CONTROL_ACTIVATE)");
        if (!mx_lines(s, "WM_ACTIVATEAPP(0): grSstControl(GR_CONTROL_DEACTIVATE) TRUE", NULL, NULL, 0) ||
            !mx_lines(s, "WM_ACTIVATEAPP(1): grSstControl(GR_CONTROL_ACTIVATE) TRUE", NULL, NULL, 0))
            W("mglx did not log both WM_ACTIVATEAPP lines");
    }
    done("c%d window hook: WM_ACTIVATEAPP switches the pass-through off and on", c);

    /* ---- the !!! lines ---- */
    s = SP(c, P_ACTIVATE, P_ALARM_PROC);
    for (i = 0; i < 3; i++) {
        if (r->bad[i])
            W("wglGetProcAddress(%s) is not NULL", bad_names[i]);
        snprintf(buf, sizeof buf, "!!! UNSUPPORTED wglGetProcAddress(%s) 0x0000", bad_names[i]);
        if (mx_lines(s, buf, NULL, NULL, 0) != 1)
            W("no \"%s\" line", buf);
    }
    if (r->pf_desc2 != 0)
        W("wglDescribePixelFormat(2) returned %d; mglx has one format", r->pf_desc2);
    if (mx_lines(s, "!!! UNSUPPORTED wglDescribePixelFormat format 0x0002", NULL, NULL, 0) != 1)
        W("no \"!!! UNSUPPORTED wglDescribePixelFormat format 0x0002\" line");
    if (mx_lines(s, "!!!", NULL, NULL, 0) != 4)
        W("%d !!! lines, want these 4", mx_lines(s, "!!!", NULL, NULL, 0));
    if (span_calls(s, NULL, first, sizeof first))
        W("a Glide call: %s", first);
    done("c%d wglGetProcAddress of an unknown name and an unknown pixel format: NULL or 0, and one "
         "UNSUPPORTED line each", c);
    s = SP(c, P_ALARM_PROC, P_ALARM_IS);
    if (r->isen[0] || r->isen[1])
        W("glIsEnabled returned %d, %d; a stub returns 0", r->isen[0], r->isen[1]);
    if (mx_lines(s, "!!!", NULL, first, sizeof first) != 1 || strcmp(first, "!!! STUB glIsEnabled"))
        W("want exactly one \"!!! STUB glIsEnabled\" for two calls, got %d (\"%s\")",
          mx_lines(s, "!!!", NULL, NULL, 0), first);
    if (span_calls(s, NULL, first, sizeof first))
        W("a Glide call: %s", first);
    s = SP(c, P_ALARM_IS, P_ALARM_GEN);
    if (r->genl)
        W("glGenLists returned %u", r->genl);
    if (mx_lines(s, "!!! STUB glGenLists", NULL, NULL, 0) != 1)
        W("no \"!!! STUB glGenLists\" line");
    done("c%d a called stub: one \"!!! STUB <name>\" line per load and 0", c);

    /* ---- teardown ---- */
    s = SP(c, P_ALARM_GEN, P_DELTEX);
    no_bang(s, "at glDeleteTextures");
    if (span_draws(s, NULL, 0))
        W("glDeleteTextures drew");
    done("c%d glDeleteTextures", c);
    s = SP(c, P_DELTEX, P_DELETED);
    if (!r->unmake || !r->cur_null || !r->del)
        W("wglMakeCurrent(NULL, NULL) %d, current context %s, wglDeleteContext %d", r->unmake,
          r->cur_null ? "NULL" : "NOT NULL", r->del);
    {
        int wc = -1, gs = -1;
        for (i = 0; i < ncall; i++)
            if (IN_G2(s, calls[i].off)) {
                if (!strcmp(calls[i].name, "grSstWinClose") && wc < 0)
                    wc = calls[i].line;
                if (!strcmp(calls[i].name, "grGlideShutdown") && gs < 0)
                    gs = calls[i].line;
            }
        if (wc < 0 || gs < 0 || gs < wc)
            W("no grSstWinClose then grGlideShutdown at wglDeleteContext");
    }
    if (!g2_lines(s, "@end at=grGlideShutdown frame=3 ", first, sizeof first))
        W("no \"@end at=grGlideShutdown frame=3\" line (two swaps)");
    else if (!strstr(first, " capped=0 popbad=0"))
        W("g2rec says: %s", first);
    {
        static const char *const cnt[] = { "@count grGlideInit 1", "@count grSstWinOpen 1",
                                           "@count grSstWinClose 1", "@count grGlideShutdown 1",
                                           "@count grBufferSwap 2" };
        for (i = 0; i < 5; i++)
            if (g2_lines(s, cnt[i], NULL, 0) != 1)
                W("no \"%s\" line", cnt[i]);
    }
    if (!mx_lines(s, "context ", "destroyed (wglDeleteContext) after 2 frame(s)", NULL, 0))
        W("no \"context ... destroyed (wglDeleteContext) after 2 frame(s)\" line");
    {
        /* the summary's counters, joined from its "summary <why>:" and "(more):" lines */
        char sum[2048] = "";
        unsigned tris = 0, polys = 0, v;
        const char *p;
        for (i = 0; i < mx.n; i++)
            if (IN_MX(s, mx.off[i]) && !strncmp(mx.s[i], "summary wglDeleteContext", 24) &&
                strlen(sum) + strlen(mx.s[i]) + 2 < sizeof sum) {
                strcat(sum, " ");
                strcat(sum, strchr(mx.s[i], ':') ? strchr(mx.s[i], ':') + 1 : "");
            }
        if (!sum[0])
            W("no \"summary wglDeleteContext:\" line");
        else {
            /* a counter that is 0 is left out of the summary */
            static const char *const want_kv[] = { " frames=2 ", " stubs=3 ", " unsupported=4 " };
            strcat(sum, " ");
            for (i = 0; i < 3; i++)
                if (!strstr(sum, want_kv[i]))
                    W("the summary has no%s", want_kv[i]);
            if (strstr(sum, " culled=") || strstr(sum, " pkt_refused="))
                W("the summary counts culled or refused primitives: every shape here faces the "
                  "viewer and step C is not built");
            p = strstr(sum, " tris_api=");
            tris = p ? (unsigned)strtoul(p + 10, NULL, 10) : 0;
            p = strstr(sum, " polys_api=");
            polys = p ? (unsigned)strtoul(p + 11, NULL, 10) : 0;
            snprintf(buf, sizeof buf, "@count grDrawTriangle ");
            if (g2_lines(s, buf, first, sizeof first) != 1 || (v = (unsigned)strtoul(first + 22, NULL, 10)) != tris)
                W("mglx counted %u grDrawTriangle calls, g2rec saw \"%s\"", tris, first);
            if (g2_lines(s, "@count grDrawPolygonVertexList ", first, sizeof first) != 1 ||
                (v = (unsigned)strtoul(first + 31, NULL, 10)) != polys)
                W("mglx counted %u grDrawPolygonVertexList calls, g2rec saw \"%s\"", polys, first);
        }
        if (mx_lines(s, "!!! STUB glIsEnabled: 2 call(s)", NULL, NULL, 0) != 1 ||
            mx_lines(s, "!!! STUB glGenLists: 1 call(s)", NULL, NULL, 0) != 1)
            W("the summary does not list glIsEnabled: 2 call(s) and glGenLists: 1 call(s)");
        for (i = 0; i < 4; i++) {
            if (i < 3)
                snprintf(buf, sizeof buf, "!!! UNSUPPORTED wglGetProcAddress(%s) 0x0000: 1 time(s)",
                         bad_names[i]);
            else
                snprintf(buf, sizeof buf, "!!! UNSUPPORTED wglDescribePixelFormat format 0x0002: 1 time(s)");
            if (mx_lines(s, buf, NULL, NULL, 0) != 1)
                W("the summary has no \"%s\"", buf);
        }
    }
    done("c%d wglDeleteContext: grSstWinClose and grGlideShutdown, the summary counts what "
         "g2rec saw", c);

    /* the control word at every Glide call */
    {
        DWORD a = pt[c][P_LOADED].g2, b = pt[c][P_FREED].g2;
        int cws = 0, bad = 0;
        for (i = 0; i < g2.n; i++) {
            const char *l = g2.s[i];
            if (g2.off[i] < a || g2.off[i] >= b)
                continue;
            if (!strncmp(l, "@cw ", 4)) {
                cws++;
                if (strncmp(l, "@cw 007f ", 9) && !bad++)
                    W("%s", l);
            } else if (!strncmp(l, "@cwseen ", 8) && strncmp(l, "@cwseen 007f ", 13) && !bad++) {
                W("%s", l);
            } else if (!strncmp(l, "@swap ", 6) && !strstr(l, " cw=007f ") && !bad++) {
                W("%s", l);
            }
        }
        if (!cws)
            W("no @cw line in the session");
    }
    done("c%d x87: every Glide call made at 0x007F (24-bit precision, round to nearest)", c);

    s = SP(c, P_DELETED, P_FREED);
    if (s.b.g2 != s.a.g2)
        W("g2rec's log grew by %lu bytes after wglDeleteContext (a Glide call from DllMain?)",
          (unsigned long)(s.b.g2 - s.a.g2));
    if (!mx_lines(SP(c, P_WINGONE, P_FREED), "summary detach", NULL, NULL, 0))
        W("no \"summary detach\" line at FreeLibrary");
    if (r->mglx_left || r->glide_left)
        W("still loaded after FreeLibrary:%s%s", r->mglx_left ? " mglx.dll" : "",
          r->glide_left ? " glide2x.dll" : "");
    done("c%d FreeLibrary: no Glide call, both DLLs unloaded", c);
}

/* ==== strictcheck: what MGLX_STRICT=1 left behind =========================================== */
static int strictcheck(void)
{
    int i, first_bang = -1, exit_line = -1, destroyed = -1, summary = -1, swap = -1, wc = -1, gs = -1,
           end = -1, after_swap_calls = 0;
    char path[MAX_PATH + 64];
    snprintf(path, sizeof path, "%sg2rec_strict.log", g_dir);
    if (!log_read(path, &g2))
        W("no %s", path);
    snprintf(path, sizeof path, "%smglx_strict.log", g_dir);
    if (!log_read(path, &mx))
        W("no %s", path);
    done("strict: both logs exist");
    {
        Span all = { { 0, 0 }, { 0xffffffffu, 0xffffffffu } };
        if (mx_lines(all, "pkt: step B - _fxV2XGetTransport@4(1) returned NULL", NULL, NULL, 0) != 1 ||
            g2_lines(all, "@xport get abi=1 -> NULL: G2REC_XPORT=0", NULL, 0) != 1)
            W("not: g2rec's \"@xport get abi=1 -> NULL: G2REC_XPORT=0\" and mglx's \"pkt: step B - "
              "_fxV2XGetTransport@4(1) returned NULL\"");
        done("strict: G2REC_XPORT=0 - the fake refuses the transport and mglx draws step B");
    }
    for (i = 0; i < mx.n; i++) {
        const char *l = mx.s[i];
        if (!strncmp(l, "!!!", 3) && first_bang < 0)
            first_bang = i;
        if (!strcmp(l, "!!! MGLX_STRICT=1: ending the process with exit code 3") && exit_line < 0)
            exit_line = i;
        if (!strncmp(l, "context ", 8) && strstr(l, "destroyed (MGLX_STRICT) after 1 frame(s)") && destroyed < 0)
            destroyed = i;
        if (!strncmp(l, "summary MGLX_STRICT:", 20) && summary < 0)
            summary = i;
    }
    if (!mx_lines((Span){ { 0, 0 }, { 0xffffffffu, 0xffffffffu } }, "switches:", " strict=1 ", NULL, 0))
        W("mglx's switches line does not say strict=1");
    if (first_bang < 0 || strcmp(mx.s[first_bang], "!!! STUB glIsEnabled"))
        W("the first !!! line is \"%s\", want \"!!! STUB glIsEnabled\" (a STUB or UNSUPPORTED "
          "line before it means frame 1 hit one)", first_bang < 0 ? "(none)" : mx.s[first_bang]);
    if (exit_line < 0 || exit_line != first_bang + 1)
        W("no \"!!! MGLX_STRICT=1: ending the process with exit code 3\" right after it");
    if (destroyed < exit_line || summary < destroyed)
        W("not: the exit line, then \"context ... destroyed (MGLX_STRICT) after 1 frame(s)\", then "
          "\"summary MGLX_STRICT:\" (lines %d, %d, %d)", exit_line + 1, destroyed + 1, summary + 1);
    done("strict: mglx's log - the first !!! line is the stub, then MGLX_STRICT ends the process "
         "with the context destroyed and a summary");
    for (i = 0; i < g2.n; i++) {
        const char *l = g2.s[i];
        if (!strncmp(l, "@swap 1 interval=1 ", 19) && swap < 0)
            swap = i;
        else if (swap >= 0 && !strncmp(l, "grSstWinClose", 13) && wc < 0)
            wc = i;
        else if (swap >= 0 && !strncmp(l, "grGlideShutdown", 15) && gs < 0)
            gs = i;
        else if (swap >= 0 && !strncmp(l, "@end at=grGlideShutdown frame=2 ", 32) && end < 0)
            end = i;
        else if (swap >= 0 && wc < 0 && l[0] >= 'a' && l[0] <= 'z' && strncmp(l, "grSstControl", 12))
            after_swap_calls++;
        if (l[0] == '!')
            W("g2rec alarm: %s", l);
    }
    if (swap < 0 || wc < 0 || gs < wc || end < gs)
        W("not: @swap 1, grSstWinClose, grGlideShutdown, @end at=grGlideShutdown frame=2 (lines %d %d "
          "%d %d)", swap + 1, wc + 1, gs + 1, end + 1);
    if (after_swap_calls)
        W("%d Glide call(s) between the swap and grSstWinClose: the stub did more than log",
          after_swap_calls);
    done("strict: g2rec's log - one frame, then the stub ends the session with grSstWinClose "
         "and grGlideShutdown");
    say("RESULT pass=%d fail=%d\n", g_pass, g_fail);
    return g_fail ? 1 : 0;
}

/* ==== the pkt modes: step C (WP8) ========================================================== */
/*
 * mglsmoke.exe pkt | pktc | pktv | pktu   -> smoke_<mode>.txt, g2rec_<mode>.log, mglx_<mode>.log
 *
 * One load, one frame, one unload, with MGLX_STRICT=1, over g2rec's fake transport: a memory
 * FIFO whose every committed packet g2rec decodes into its log ("@pkt3" and one "@pv" line a
 * vertex) and checks - a hole, a word past the committed end, a header that does not count
 * the words written, packets under an LFB lock, and with vertex continuation live a Glide
 * draw after packets with no forget() (each a "!!! XPORT" line). pkt draws with the emitters
 * as built (the x87 bodies for the 7- and 9-word layouts), pktc with MGLX_EMIT=c, pktv with
 * MGLX_VALIDATE=1 and G2REC_XPORT_V2TC=1 - those three with the fake's colour PACKED
 * (G2REC_XPORT_PACKED=1: the GLIDE_PACKED_RGB=1 build, where the scene's layout is an x87
 * body's) - and run.sh compares their three packet streams word for word. pktu draws with the
 * emitters as built over the fake's default, UNPACKED colour: the form the shipping fork sends
 * (GLIDE_PACKED_RGB=0, e2706dd), where the scene's layout is 10 words and the C body writes it.
 *
 * The shapes, each between two marks, textured with GL_MODULATE and Z-tested, so Glide's
 * layout is X Y C Z Wb S0 T0 (an x87 body's) packed and X Y R G B A Z Wb S0 T0 unpacked; every
 * vertex has its own colour, which is how a vertex is told in the log:
 *   strip  a 40-vertex GL_TRIANGLE_STRIP: 38 triangles, a 15-vertex start then continuations
 *   fan    a 20-vertex GL_TRIANGLE_FAN: a 15-vertex fan start, then a fan continuation
 *   tris   12 GL_TRIANGLES: independent-triangle packets of 15, 15 and 6 vertices
 *   twist  GL_CULL_FACE on, a 16-vertex strip whose band twists, so triangles 3-8 face away:
 *          mglx culls them and starts again at triangle 9 - an odd start, the sign flipped
 *   degen  GL_CULL_FACE on, two bands joined by two repeated vertices: triangles 4-7 have no
 *          area and are culled; the start at triangle 8 is even, the sign kept
 *   clip   9 GL_TRIANGLES, the fifth with a vertex left of the screen: packets for the first
 *          four, then step B for the rest of the batch (the clipped polygon, the last four),
 *          in GL's order
 *   lfb    a strip, glReadPixels (grLfbLock/grLfbUnlock), a strip: the first strip's packets
 *          before the lock, none inside it, the second's after the unlock
 * Checked for each: the triangles in order (GL's, the culled ones left out) against the
 * packets and step B's draws unrolled; the packet forms, sizes and sign bits; every word - X
 * and Y within 0.05 of the vertex, the colour exact (one ARGB word packed, four float words
 * unpacked), Z 32767.5 (+-0.5) and Wb 1. And
 * over the run: mglx says step C with the mode's emitter and validator; g2rec answered the
 * transport, raised no alarm, and decoded as many packets and vertices as mglx says it wrote.
 */
#define PK_MAXV 48
#define PC_RGB (1u << 10)
#define PC_A (1u << 11)
#define PC_Z (1u << 12)
#define PC_WB (1u << 13)
#define PC_W0 (1u << 14)
#define PC_ST0 (1u << 15)
#define PC_W1 (1u << 16)
#define PC_ST1 (1u << 17)
#define PC_PC (1u << 28)
enum { PS_STRIP, PS_FAN, PS_TRIS, PS_TWIST, PS_DEGEN, PS_CLIP, PS_LFB1, PS_LFB2, PS_N };
static const char *const ps_name[PS_N] = { "strip", "fan", "tris", "twist", "degen", "clip", "lfb strip 1",
                                           "lfb strip 2" };
typedef struct {
    GLenum prim;
    int cull, n;
    float xy[PK_MAXV][2], st[PK_MAXV][2];
    GLubyte rgba[PK_MAXV][4];
    int ntri, keep[PK_MAXV];        /* GL's triangles and which of them GL draws */
} PkShape;
static PkShape pks[PS_N];
static Mark pkm[PS_N][2], pkm_lock[2], pkm_all[2];

/* vertex i of shape s: R 3 + 6i, G 40 + 20s, B 255 - 5i, A 255 */
static void ps_vert(int s, int i, double x, double y)
{
    PkShape *p = &pks[s];
    p->xy[i][0] = (float)x;
    p->xy[i][1] = (float)y;
    p->st[i][0] = (float)(x / 64.0);
    p->st[i][1] = (float)(y / 64.0);
    p->rgba[i][0] = (GLubyte)(3 + 6 * i);
    p->rgba[i][1] = (GLubyte)(40 + 20 * s);
    p->rgba[i][2] = (GLubyte)(255 - 5 * i);
    p->rgba[i][3] = 255;
    if (i >= p->n)
        p->n = i + 1;
}
static void band(int s, int first, int cols, double x0, int twist_from, int twist_to)
{
    int i;
    for (i = 0; i < cols; i++) {
        int tw = i >= twist_from && i < twist_to;
        ps_vert(s, first + 2 * i, x0 + 30 * i, tw ? 360 : 300);
        ps_vert(s, first + 2 * i + 1, x0 + 30 * i, tw ? 300 : 360);
    }
}

/* GL's triangle t of a shape, in GL's winding */
static int gl_tri(const PkShape *p, int t, int v[3])
{
    switch (p->prim) {
    case GL_TRIANGLES:
        v[0] = 3 * t, v[1] = 3 * t + 1, v[2] = 3 * t + 2;
        return 1;
    case GL_TRIANGLE_FAN:
        v[0] = 0, v[1] = t + 1, v[2] = t + 2;
        return 1;
    default:
        if (t & 1)
            v[0] = t + 1, v[1] = t, v[2] = t + 2;
        else
            v[0] = t, v[1] = t + 1, v[2] = t + 2;
        return 1;
    }
}

/* front-facing as GL decides it: counter-clockwise with y up; the 2D ortho puts y down */
static double gl_area(const PkShape *p, const int v[3])
{
    double ax = p->xy[v[0]][0], ay = 480 - p->xy[v[0]][1], bx = p->xy[v[1]][0], by = 480 - p->xy[v[1]][1],
           cx = p->xy[v[2]][0], cy = 480 - p->xy[v[2]][1];
    return (bx - ax) * (cy - ay) - (cx - ax) * (by - ay);
}

static void pk_scene(void)
{
    int i, s, t;
    memset(pks, 0, sizeof pks);
    for (i = 0; i < 40; i++)                                    /* strip */
        ps_vert(PS_STRIP, i, 20 + 30 * (i / 2), (i & 1) ? 70 : 20);
    ps_vert(PS_FAN, 0, 320, 160);                               /* fan */
    for (i = 1; i < 20; i++) {
        double a = (i - 1) * 15.0 * PI / 180.0;
        ps_vert(PS_FAN, i, floor(320 + 70 * cos(a) + 0.5), floor(160 + 70 * sin(a) + 0.5));
    }
    for (t = 0; t < 12; t++) {                                  /* independent triangles */
        double bx = 20 + 100 * (t % 6), by = 240 + 50 * (t / 6);
        ps_vert(PS_TRIS, 3 * t, bx, by);
        ps_vert(PS_TRIS, 3 * t + 1, bx + 40, by);
        ps_vert(PS_TRIS, 3 * t + 2, bx, by + 40);
    }
    band(PS_TWIST, 0, 8, 40, 2, 5);                             /* twisted for columns 2-4 */
    band(PS_DEGEN, 0, 3, 340, 0, 0);                            /* band A: vertices 0-5 */
    ps_vert(PS_DEGEN, 6, pks[PS_DEGEN].xy[5][0], pks[PS_DEGEN].xy[5][1]);
    ps_vert(PS_DEGEN, 7, 460, 300);                             /* band B's first, twice */
    band(PS_DEGEN, 8, 3, 460, 0, 0);
    for (t = 0; t < 9; t++) {                                   /* the clip batch */
        double bx = 20 + 66 * t;
        ps_vert(PS_CLIP, 3 * t, bx, 420);
        ps_vert(PS_CLIP, 3 * t + 1, bx + 40, 420);
        ps_vert(PS_CLIP, 3 * t + 2, t == 4 ? -50 : bx, 460);
    }
    for (i = 0; i < 4; i++) {                                   /* the two LFB strips */
        ps_vert(PS_LFB1, i, 420 + 30 * (i / 2), (i & 1) ? 160 : 130);
        ps_vert(PS_LFB2, i, 520 + 30 * (i / 2), (i & 1) ? 160 : 130);
    }
    pks[PS_STRIP].prim = pks[PS_TWIST].prim = pks[PS_DEGEN].prim = GL_TRIANGLE_STRIP;
    pks[PS_LFB1].prim = pks[PS_LFB2].prim = GL_TRIANGLE_STRIP;
    pks[PS_FAN].prim = GL_TRIANGLE_FAN;
    pks[PS_TRIS].prim = pks[PS_CLIP].prim = GL_TRIANGLES;
    pks[PS_TWIST].cull = pks[PS_DEGEN].cull = 1;
    for (s = 0; s < PS_N; s++) {
        PkShape *p = &pks[s];
        p->ntri = p->prim == GL_TRIANGLES ? p->n / 3 : p->n - 2;
        for (t = 0; t < p->ntri; t++) {
            int v[3];
            gl_tri(p, t, v);
            p->keep[t] = !p->cull || gl_area(p, v) > 0;    /* GL_BACK culled; no area: nothing */
        }
    }
}

static void pk_draw(int s)
{
    const PkShape *p = &pks[s];
    int i;
    if (p->cull)
        p_glEnable(GL_CULL_FACE);
    else
        p_glDisable(GL_CULL_FACE);
    p_glBegin(p->prim);
    for (i = 0; i < p->n; i++) {
        p_glColor4ubv(p->rgba[i]);
        p_glTexCoord2f(p->st[i][0], p->st[i][1]);
        p_glVertex2f(p->xy[i][0], p->xy[i][1]);
    }
    p_glEnd();
}

typedef void (WINAPI *T_glReadPixels)(GLint, GLint, GLsizei, GLsizei, GLenum, GLenum, GLvoid *);
typedef void (WINAPI *T_glFinish)(void);
static unsigned char pk_pixels[4 * 4 * 3];

/* the run: returns 0 when it stopped early (the checks say where) */
static int pk_run(const char *mode)
{
    WNDCLASSA wc;
    PIXELFORMATDESCRIPTOR want;
    CycRes *r = &R[0];
    T_glReadPixels rp;
    T_glFinish fin;
    int s;
    (void)mode;
    g_cyc = 0;
    pkm_all[0].g2 = fsize(g_g2log);
    pkm_all[0].mx = fsize(g_mxlog);
    g_h = LoadLibraryA("mglx.dll");
    if (!g_h) {
        W("LoadLibrary(mglx.dll) failed, error %lu", GetLastError());
        return 0;
    }
    if (!load_funcs(g_h, r)) {
        W("mglx.dll lacks%s", r->missing);
        return 0;
    }
    rp = (T_glReadPixels)(void (*)(void))GetProcAddress(g_h, "glReadPixels");
    fin = (T_glFinish)(void (*)(void))GetProcAddress(g_h, "glFinish");
    if (!rp || !fin) {
        W("mglx.dll has no glReadPixels or glFinish");
        return 0;
    }
    memset(&wc, 0, sizeof wc);
    wc.style = CS_OWNDC;
    wc.lpfnWndProc = wnd_proc;
    wc.hInstance = GetModuleHandleA(NULL);
    wc.lpszClassName = "mglsmoke";
    RegisterClassA(&wc);
    g_hwnd = CreateWindowExA(0, "mglsmoke", "mglsmoke", WS_POPUP | WS_VISIBLE, 0, 0, VW, VH, NULL, NULL,
                             wc.hInstance, NULL);
    pump();
    if (!g_hwnd) {
        W("no window");
        return 0;
    }
    g_hdc = GetDC(g_hwnd);
    memset(&want, 0, sizeof want);
    want.nSize = sizeof want;
    want.nVersion = 1;
    want.dwFlags = PFD_DRAW_TO_WINDOW | PFD_SUPPORT_OPENGL | PFD_DOUBLEBUFFER;
    want.iPixelType = PFD_TYPE_RGBA;
    want.cColorBits = 24;
    want.cDepthBits = 32;
    want.iLayerType = PFD_MAIN_PLANE;
    p_wglSetPixelFormat(g_hdc, p_wglChoosePixelFormat(g_hdc, &want), &want);

    /* from here to wglDeleteContext: 24-bit precision, nothing computed */
    g_cw0 = cw_get();
    cw_set(0x007f);
    g_ctx = p_wglCreateContext(g_hdc);
    if (!g_ctx || !p_wglMakeCurrent(g_hdc, g_ctx)) {
        cw_set(g_cw0);
        W("wglCreateContext/wglMakeCurrent failed");
        return 0;
    }
    set2d();
    p_glDisable(GL_ALPHA_TEST);
    p_glEnable(GL_DEPTH_TEST);
    p_glDepthFunc(GL_LEQUAL);
    p_glCullFace(GL_BACK);
    p_glShadeModel(GL_SMOOTH);
    p_glEnable(GL_TEXTURE_2D);
    tex_upload(&tex[T_PIC]);
    texenv(GL_MODULATE);
    p_glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT);
    for (s = 0; s < PS_N; s++) {
        pkm[s][0].g2 = fsize(g_g2log);
        pkm[s][0].mx = fsize(g_mxlog);
        pk_draw(s);
        if (s == PS_LFB1) {
            pkm_lock[0].g2 = fsize(g_g2log);
            pkm_lock[0].mx = fsize(g_mxlog);
            rp(0, 0, 4, 4, GL_RGB, GL_UNSIGNED_BYTE, pk_pixels);
            pkm_lock[1].g2 = fsize(g_g2log);
            pkm_lock[1].mx = fsize(g_mxlog);
        }
        /* a Glide call after each shape, so g2rec decodes its packets before the mark */
        if (s != PS_LFB1)
            fin();
        pkm[s][1].g2 = fsize(g_g2log);
        pkm[s][1].mx = fsize(g_mxlog);
    }
    p_wglSwapBuffers(g_hdc);
    p_wglMakeCurrent(NULL, NULL);
    p_wglDeleteContext(g_ctx);
    cw_set(g_cw0);
    ReleaseDC(g_hwnd, g_hdc);
    DestroyWindow(g_hwnd);
    pump();
    FreeLibrary(g_h);
    pkm_all[1].g2 = fsize(g_g2log);
    pkm_all[1].mx = fsize(g_mxlog);
    return 1;
}

/* ---- g2rec's log as events: packets, step B draws, the LFB lock --------------------------- */
enum { PE_PKT, PE_TRI, PE_POLY, PE_LOCK, PE_UNLOCK };
typedef struct {
    DWORD off;
    int line, kind;
    unsigned hdr, base, pm;         /* base: the cullStripHdr in force (the last layout line) */
    int cmd, k, nw, pc, nv, bad;
    float x[MAXV], y[MAXV], z[MAXV], wb[MAXV];
    unsigned col[MAXV];             /* 0xAARRGGBB; 0xFFFFFFFF when it has none */
    int hasz, haswb;
    int shape[MAXV], id[MAXV];      /* which vertex of which shape, -1 when none */
} PkEv;
static PkEv *pev;
static int npev, cpev;
static int pk_alarms, pk_layouts;
static char pk_alarm1[300];

static float f32(unsigned u)
{
    float f;
    memcpy(&f, &u, 4);
    return f;
}

/* the shape and vertex a colour names */
static void pk_ident(PkEv *e, int v)
{
    unsigned c = e->col[v], R8 = c >> 16 & 255, G8 = c >> 8 & 255, B8 = c & 255;
    int s, i;
    e->shape[v] = e->id[v] = -1;
    if (c == 0xFFFFFFFFu || G8 < 40 || (G8 - 40) % 20 || R8 < 3 || (R8 - 3) % 6)
        return;
    s = (int)(G8 - 40) / 20;
    i = (int)(R8 - 3) / 6;
    if (s >= PS_N || i >= pks[s].n || B8 != (unsigned)(255 - 5 * i))
        return;
    e->shape[v] = s;
    e->id[v] = i;
}

static unsigned col_of_floats(float r, float g, float b, float a)
{
    if (r != floorf(r) || g != floorf(g) || b != floorf(b) || a != floorf(a) || r < 0 || r > 255 ||
        g < 0 || g > 255 || b < 0 || b > 255 || a < 0 || a > 255)
        return 0xFFFFFFFFu;
    return (unsigned)a << 24 | (unsigned)r << 16 | (unsigned)g << 8 | (unsigned)b;
}

static void pk_parse(void)
{
    unsigned base = 0;
    int i;
    for (i = 0; i < g2.n; i++) {
        const char *s = g2.s[i];
        PkEv *e;
        if (!strncmp(s, "!!! XPORT", 9)) {
            if (!pk_alarms++)
                snprintf(pk_alarm1, sizeof pk_alarm1, "%s", s);
            continue;
        }
        if (!strncmp(s, "@xport layout ", 14)) {
            const char *q = strstr(s, "cullStripHdr=0x");
            if (q)
                base = (unsigned)strtoul(q + 15, NULL, 16);
            pk_layouts++;
            continue;
        }
        if (strncmp(s, "@pkt3 ", 6) && strncmp(s, "grDrawTriangle", 14) &&
            strncmp(s, "grDrawPolygonVertexList ", 24) && strcmp(s, "grLfbLock") &&
            strncmp(s, "grLfbLock ", 10) && strcmp(s, "grLfbUnlock") && strncmp(s, "grLfbUnlock ", 12))
            continue;
        GROW(pev, npev, cpev);
        e = &pev[npev++];
        memset(e, 0, sizeof *e);
        e->off = g2.off[i];
        e->line = i;
        e->base = base;
        if (!strncmp(s, "grLfbLock", 9)) {
            e->kind = PE_LOCK;
        } else if (!strncmp(s, "grLfbUnlock", 11)) {
            e->kind = PE_UNLOCK;
        } else if (s[0] == '@') {
            char cmd[16] = "";
            int j, v;
            e->kind = PE_PKT;
            if (sscanf(s, "@pkt3 hdr=0x%x cmd=%15s k=%d words=%d pmask=0x%x pc=%d", &e->hdr, cmd, &e->k, &e->nw,
                       &e->pm, &e->pc) != 6) {
                e->bad = 1;
                continue;
            }
            e->cmd = !strcmp(cmd, "tris") ? 0 : !strcmp(cmd, "start") ? 1 : !strcmp(cmd, "cont") ? 2 : -1;
            for (v = 0, j = i + 1; j < g2.n && !strncmp(g2.s[j], "@pv ", 4) && v < MAXV; j++, v++) {
                unsigned w[16];
                char tok[16][80];
                int n = split(g2.s[j] + 4, tok, 16), q, a;
                if (n != e->nw) {
                    e->bad = 1;
                    break;
                }
                for (q = 0; q < n; q++)
                    w[q] = (unsigned)strtoul(tok[q], NULL, 16);
                q = 0;
                e->x[v] = f32(w[q++]);
                e->y[v] = f32(w[q++]);
                e->col[v] = 0xFFFFFFFFu;
                if (e->pm & PC_PC) {
                    if (e->pm & (PC_RGB | PC_A))
                        e->col[v] = w[q++];
                } else {
                    float rr = 0, gg = 0, bb = 0, aa = 255;
                    int has = 0;
                    if (e->pm & PC_RGB) {
                        rr = f32(w[q]), gg = f32(w[q + 1]), bb = f32(w[q + 2]);
                        q += 3;
                        has = 1;
                    }
                    if (e->pm & PC_A)
                        aa = f32(w[q++]);
                    if (has)
                        e->col[v] = col_of_floats(rr, gg, bb, aa);
                }
                if ((e->hasz = (e->pm & PC_Z) != 0))
                    e->z[v] = f32(w[q++]);
                if ((e->haswb = (e->pm & PC_WB) != 0))
                    e->wb[v] = f32(w[q++]);
                a = q;
                (void)a;
                pk_ident(e, v);
            }
            e->nv = v;
            if (v != e->k)
                e->bad = 1;
        } else {
            Draw d;
            int v;
            memset(&d, 0, sizeof d);
            e->kind = s[6] == 'T' ? PE_TRI : PE_POLY;
            read_vertices(i, &d);
            e->nv = d.nlogged < MAXV ? d.nlogged : MAXV;
            for (v = 0; v < e->nv; v++) {
                e->x[v] = d.v[v][0];
                e->y[v] = d.v[v][1];
                e->z[v] = d.v[v][6];
                e->wb[v] = d.v[v][8];
                e->col[v] = col_of_floats(d.v[v][3], d.v[v][4], d.v[v][5], d.v[v][7]);
                pk_ident(e, v);
            }
            e->hasz = e->haswb = 1;
        }
    }
}

/* the triangles of a span, packets and step B unrolled, in log order; a step B polygon
   becomes one entry with poly set */
typedef struct {
    int ev, poly, v[3], shape;      /* v: vertex ids, -1 when a vertex is no shape's */
} PkTri;
static PkTri pk_tris[256];

static int pk_unroll(Span sp, int s, PkTri *out, int max, char *why, int whyn)
{
    int i, n = 0, a = -1, b = -1, centre = -1, fan = 0, have = 0;
    why[0] = 0;
    for (i = 0; i < npev; i++) {
        const PkEv *e = &pev[i];
        int j;
        if (!IN_G2(sp, e->off) || (e->kind != PE_PKT && e->kind != PE_TRI && e->kind != PE_POLY))
            continue;
        if (e->bad) {
            snprintf(why, (size_t)whyn, "g2rec line %d does not parse", e->line + 1);
            return -1;
        }
        for (j = 0; j < e->nv; j++)
            if (e->shape[j] >= 0 && e->shape[j] != s) {
                snprintf(why, (size_t)whyn, "g2rec line %d holds a vertex of %s", e->line + 1, ps_name[e->shape[j]]);
                return -1;
            }
#define EMIT(x, y, z) \
    do { \
        if (n < max) { \
            out[n].ev = i, out[n].poly = 0, out[n].shape = s; \
            out[n].v[0] = e->id[x], out[n].v[1] = e->id[y], out[n].v[2] = e->id[z]; \
        } \
        n++; \
    } while (0)
        if (e->kind == PE_TRI) {
            EMIT(0, 1, 2);
            have = 0;
        } else if (e->kind == PE_POLY) {
            if (n < max) {
                out[n].ev = i, out[n].poly = 1, out[n].shape = s;
                out[n].v[0] = out[n].v[1] = out[n].v[2] = -1;
            }
            n++;
            have = 0;
        } else if (e->cmd == 0) {
            for (j = 0; j + 2 < e->k; j += 3)
                EMIT(j, j + 1, j + 2);
            have = 0;
        } else if (e->cmd == 1) {
            fan = (e->hdr >> 22) & 1;
            for (j = 0; j + 2 < e->k; j++) {
                if (fan)
                    EMIT(0, j + 1, j + 2);
                else
                    EMIT(j, j + 1, j + 2);
            }
            centre = e->id[0];
            a = e->id[e->k - 2];
            b = e->id[e->k - 1];
            have = e->k >= 3;
        } else if (e->cmd == 2) {
            if (!have) {
                snprintf(why, (size_t)whyn, "g2rec line %d: a continuation with no strip or fan before it",
                         e->line + 1);
                return -1;
            }
            for (j = 0; j < e->k; j++) {
                if (n < max) {
                    out[n].ev = i, out[n].poly = 0, out[n].shape = s;
                    out[n].v[0] = fan ? centre : a;
                    out[n].v[1] = b;
                    out[n].v[2] = e->id[j];
                }
                n++;
                a = b;
                b = e->id[j];
            }
        } else {
            snprintf(why, (size_t)whyn, "g2rec line %d: command %d", e->line + 1, e->cmd);
            return -1;
        }
#undef EMIT
    }
    return n;
}

static int same_set(const int x[3], const int y[3])
{
    int a[3] = { x[0], x[1], x[2] }, b[3] = { y[0], y[1], y[2] }, i, j, t;
    for (i = 0; i < 3; i++)
        for (j = i + 1; j < 3; j++) {
            if (a[j] < a[i])
                t = a[i], a[i] = a[j], a[j] = t;
            if (b[j] < b[i])
                t = b[i], b[i] = b[j], b[j] = t;
        }
    return a[0] == b[0] && a[1] == b[1] && a[2] == b[2];
}

/* every word of every packet vertex in a span against its shape's vertex */
static void pk_words(Span sp, int s, int *nverts)
{
    const PkShape *p = &pks[s];
    int i, v, said = 0;
    for (i = 0; i < npev; i++) {
        const PkEv *e = &pev[i];
        if (!IN_G2(sp, e->off) || e->kind != PE_PKT)
            continue;
        for (v = 0; v < e->nv; v++) {
            int id = e->id[v];
            unsigned want;
            if (id < 0) {
                if (!said++)
                    W("g2rec line %d vertex %d: colour 0x%08x is no vertex of %s", e->line + 1, v, e->col[v],
                      ps_name[s]);
                continue;
            }
            (*nverts)++;
            want = (e->pm & PC_A ? (unsigned)p->rgba[id][3] << 24 : 0u) | (unsigned)p->rgba[id][0] << 16 |
                   (unsigned)p->rgba[id][1] << 8 | p->rgba[id][2];
            if (fabs(e->x[v] - p->xy[id][0]) > 0.05 || fabs(e->y[v] - p->xy[id][1]) > 0.05) {
                if (!said++)
                    W("%s vertex %d at (%.3f, %.3f), want (%.3f, %.3f) (g2rec line %d)", ps_name[s], id, e->x[v],
                      e->y[v], p->xy[id][0], p->xy[id][1], e->line + 1);
            } else if ((e->pm & PC_RGB) &&
                       (e->col[v] & (e->pm & PC_A ? 0xFFFFFFFFu : 0x00FFFFFFu)) != want) {
                if (!said++)
                    W("%s vertex %d: %s colour 0x%08x, want 0x%08x", ps_name[s], id,
                      e->pm & PC_PC ? "packed" : "unpacked", e->col[v], want);
            } else if (e->hasz && fabs(e->z[v] - 32767.5) > 0.5) {
                if (!said++)
                    W("%s vertex %d: Z %.3f, want 32767.5", ps_name[s], id, e->z[v]);
            } else if (e->haswb && fabs(e->wb[v] - 1.0) > 1e-6) {
                if (!said++)
                    W("%s vertex %d: Wb %.9g, want 1", ps_name[s], id, e->wb[v]);
            }
        }
    }
}

/* the packets of a span: their count, forms and sizes, as a string like "S15 C15 C10" */
static int pk_forms(Span sp, char *out, int outn, int *sumk, int *maxk)
{
    int i, n = 0;
    size_t l = 0;
    out[0] = 0;
    *sumk = *maxk = 0;
    for (i = 0; i < npev; i++) {
        const PkEv *e = &pev[i];
        if (!IN_G2(sp, e->off) || e->kind != PE_PKT)
            continue;
        if (l + 8 < (size_t)outn)
            l += (size_t)snprintf(out + l, (size_t)outn - l, "%s%c%s%d", n ? " " : "",
                                  e->cmd == 0 ? 'T' : e->cmd == 1 ? 'S' : 'C', (e->hdr >> 22 & 1) ? "f" : "", e->k);
        *sumk += e->k;
        if (e->k > *maxk)
            *maxk = e->k;
        n++;
    }
    return n;
}

/* the triangles of a shape against GL's (the culled ones left out), in order */
static void pk_sequence(Span sp, int s)
{
    const PkShape *p = &pks[s];
    char why[300];
    int n = pk_unroll(sp, s, pk_tris, 256, why, sizeof why), t, k = 0;
    if (n < 0) {
        W("%s", why);
        return;
    }
    for (t = 0; t < p->ntri; t++) {
        int v[3];
        if (!p->keep[t])
            continue;
        gl_tri(p, t, v);
        if (k >= n) {
            W("%d triangles drawn, GL draws more: the first missing is triangle %d", n, t);
            return;
        }
        if (pk_tris[k].poly || !same_set(pk_tris[k].v, v)) {
            W("triangle %d of those drawn is %s(%d %d %d), GL's next is triangle %d (%d %d %d)", k,
              pk_tris[k].poly ? "a polygon " : "", pk_tris[k].v[0], pk_tris[k].v[1], pk_tris[k].v[2], t, v[0], v[1],
              v[2]);
            return;
        }
        k++;
    }
    if (k != n)
        W("%d triangles drawn, GL draws %d", n, k);
}

/* the sign bit of each strip start: flipped when its first triangle is odd; a continuation
   keeps its start's */
static void pk_signs(Span sp, int s, int *odd_starts, int *even_starts)
{
    int i, run_neg = -1;
    for (i = 0; i < npev; i++) {
        const PkEv *e = &pev[i];
        int neg = (int)((e->hdr ^ e->base) >> 24 & 1);
        if (!IN_G2(sp, e->off) || e->kind != PE_PKT || e->cmd == 0)
            continue;
        if (e->cmd == 1) {
            int t = e->id[0];       /* a strip start's vertices are t, t+1, t+2 whatever the parity */
            if (e->k < 3 || e->id[1] != t + 1 || e->id[2] != t + 2) {
                W("%s: the start at g2rec line %d does not begin with three consecutive vertices", ps_name[s],
                  e->line + 1);
                continue;
            }
            if (neg != (t & 1))
                W("%s: the start at triangle %d has the cull sign %s (header 0x%08x, layout 0x%08x)", ps_name[s],
                  t, neg ? "flipped" : "kept", e->hdr, e->base);
            if (t & 1)
                (*odd_starts)++;
            else
                (*even_starts)++;
            run_neg = neg;
        } else if (run_neg >= 0 && neg != run_neg) {
            W("%s: a continuation's sign differs from its start's (g2rec line %d)", ps_name[s], e->line + 1);
        }
    }
}

static int pk_check(const char *mode)
{
    char forms[200], first[400];
    int s, nverts = 0, sumk, maxk, n, i;
    int unpacked = !strcmp(mode, "pktu"), words = unpacked ? 10 : 7;
    unsigned layout = unpacked ? 0x0000bc00u : 0x1000bc00u;
    Span sp;
    for (s = 0; s < PS_N; s++)                       /* the geometry is what the test needs */
        if (s == PS_TWIST || s == PS_DEGEN) {
            int t, firstkept = -1, gap = 0;
            for (t = 0; t < pks[s].ntri; t++) {
                if (!pks[s].keep[t])
                    gap = 1;
                else if (gap && firstkept < 0)
                    firstkept = t;
            }
            if (firstkept != (s == PS_TWIST ? 9 : 8))
                W("%s: GL keeps triangle %d first after the culled ones, the test is built for %d", ps_name[s],
                  firstkept, s == PS_TWIST ? 9 : 8);
        }
    done("%s: the scene - the twisted strip restarts at triangle 9 (odd), the joined strip at 8 (even)", mode);

    if (!log_read(g_g2log, &g2))
        W("g2rec's log %s cannot be read", g_g2log);
    if (!log_read(g_mxlog, &mx))
        W("mglx's log %s cannot be read", g_mxlog);
    pk_parse();
    done("%s: both logs written (g2rec %d lines, mglx %d lines)", mode, g2.n, mx.n);

    sp.a = pkm_all[0];
    sp.b = pkm_all[1];
    if (!strcmp(mode, "pktc")) {
        if (mx_lines(sp, "pkt: step C - transport ABI 1, flags 0x0 ", "emitter c (MGLX_EMIT=c), validator off",
                     NULL, 0) != 1)
            W("mglx's log has no \"pkt: step C ... emitter c (MGLX_EMIT=c), validator off\" line");
    } else if (!strcmp(mode, "pktv")) {
        if (mx_lines(sp, "pkt: step C - transport ABI 1, flags 0x1 (vertex continuation live",
                     "validator on (MGLX_VALIDATE=1)", NULL, 0) != 1)
            W("mglx's log has no \"pkt: step C ... flags 0x1 ... validator on\" line");
    } else if (mx_lines(sp, "pkt: step C - transport ABI 1, flags 0x0 ", "emitter x87 for the 7- and 9-word layouts",
                        NULL, 0) != 1) {
        W("mglx's log has no \"pkt: step C ... emitter x87 ...\" line");
    }
    no_bang(sp, "(no STUB, UNSUPPORTED or step C validator line)");
    done("%s: mglx draws step C with the mode's emitter and validator, and logs no !!! line", mode);

    n = g2_lines(sp, "@xport get abi=1 -> p:", first, sizeof first);
    if (n != 1)
        W("%d \"@xport get abi=1 -> p:\" lines, want 1", n);
    else if (!strstr(first, unpacked ? ", colour unpacked (" : ", colour packed ("))
        W("the \"@xport get\" line names another colour form than %s: %s", unpacked ? "unpacked" : "packed",
          first);
    if (pk_alarms)
        W("%d !!! XPORT line(s) in g2rec's log, the first: %s", pk_alarms, pk_alarm1);
    if (g2_lines(sp, "!!!", first, sizeof first))
        W("g2rec's log has a !!! line: %s", first);
    if (g2_lines(sp, "@xport end at=grGlideShutdown ", first, sizeof first) != 1 || !strstr(first, " alarms=0"))
        W("no \"@xport end ... alarms=0\" line: %s", first);
    done("%s: g2rec answered the transport and found no hole, no word past the committed end, no "
         "uncounted word and no packet under the LFB lock", mode);
    {
        unsigned pk = 0, pv = 0, mpk = 0, mpv = 0;
        const char *q;
        if ((q = strstr(first, " packets=")))
            pk = (unsigned)strtoul(q + 9, NULL, 10);
        if ((q = strstr(first, " vertices=")))
            pv = (unsigned)strtoul(q + 10, NULL, 10);
        if (mx_lines(sp, "summary wglDeleteContext: ", NULL, first, sizeof first) >= 1) {
            if ((q = strstr(first, " pkts=")))
                mpk = (unsigned)strtoul(q + 6, NULL, 10);
            if ((q = strstr(first, " pkt_verts=")))
                mpv = (unsigned)strtoul(q + 11, NULL, 10);
        }
        if (!pk || pk != mpk || pv != mpv)
            W("g2rec decoded %u packets of %u vertices; mglx's summary says pkts=%u pkt_verts=%u", pk, pv, mpk, mpv);
        done("%s: g2rec decoded the packets mglx says it wrote (%u packets, %u vertices)", mode, pk, pv);
    }

    for (i = 0, n = 0; i < npev; i++)
        if (pev[i].kind == PE_PKT && IN_G2(sp, pev[i].off) && (pev[i].pm != layout || pev[i].nw != words)) {
            if (!n++)
                W("a packet's mask is 0x%08x, %d words (g2rec line %d); the scene's layout is 0x%08x, %d words",
                  pev[i].pm, pev[i].nw, pev[i].line + 1, layout, words);
        }
    if (unpacked)
        done("%s: every packet in X Y R G B A Z Wb S0 T0 (unpacked colour, the 10-word layout the C body "
             "writes)", mode);
    else
        done("%s: every packet in X Y C Z Wb S0 T0 (packed ARGB, the 7-word layout of an x87 body)", mode);

    /* the shapes */
    for (s = 0; s < PS_N; s++) {
        int odd = 0, even = 0;
        sp.a = pkm[s][0];
        sp.b = pkm[s][1];
        n = pk_forms(sp, forms, sizeof forms, &sumk, &maxk);
        switch (s) {
        case PS_STRIP:
            if (strcmp(forms, "S15 C15 C10"))
                W("packets %s, want S15 C15 C10 (a strip start of 15 vertices, continuations)", forms);
            break;
        case PS_FAN:
            if (strcmp(forms, "Sf15 Cf5"))
                W("packets %s, want Sf15 Cf5 (a fan start of 15, a fan continuation of 5)", forms);
            break;
        case PS_TRIS:
            if (strcmp(forms, "T15 T15 T6"))
                W("packets %s, want T15 T15 T6 (independent triangles, 5 to a packet)", forms);
            break;
        case PS_TWIST:
            if (strcmp(forms, "S5 S7"))
                W("packets %s, want S5 S7 (triangles 0-2, then 9-13 after the culled ones)", forms);
            break;
        case PS_DEGEN:
            if (strcmp(forms, "S6 S6"))
                W("packets %s, want S6 S6 (triangles 0-3, then 8-11)", forms);
            break;
        case PS_CLIP:
            if (strcmp(forms, "T12"))
                W("packets %s, want T12 (the four triangles before the clipped one)", forms);
            break;
        default:
            if (strcmp(forms, "S4"))
                W("packets %s, want S4", forms);
            break;
        }
        if (maxk > 15)
            W("a packet of %d vertices", maxk);
        if (s == PS_CLIP)
            continue;   /* its sequence holds step B's polygon: below */
        pk_sequence(sp, s);
        pk_signs(sp, s, &odd, &even);
        if (s == PS_TWIST && odd != 1)
            W("%d odd strip start(s), want 1", odd);
        if (s == PS_DEGEN && (odd || even != 2))
            W("%d odd and %d even strip starts, want 0 and 2", odd, even);
        pk_words(sp, s, &nverts);
        done("%s %s: %s", mode, ps_name[s],
             s == PS_STRIP   ? "38 triangles in GL's order, a 15-vertex start then continuations"
             : s == PS_FAN   ? "18 triangles around vertex 0, a fan start of 15 and a fan continuation"
             : s == PS_TRIS  ? "12 triangles in independent-triangle packets of 15, 15 and 6 vertices"
             : s == PS_TWIST ? "the back faces culled, the strip started again at triangle 9 with the sign flipped"
             : s == PS_DEGEN ? "the triangles with no area culled, started again at triangle 8 with the sign kept"
                             : "4 vertices, one strip start");
    }

    /* the clipped triangle in the middle of the batch */
    sp.a = pkm[PS_CLIP][0];
    sp.b = pkm[PS_CLIP][1];
    {
        char why[300];
        int nt = pk_unroll(sp, PS_CLIP, pk_tris, 256, why, sizeof why), k, t = 0, polys = 0, after = 0;
        if (nt < 0)
            W("%s", why);
        for (k = 0; k < nt && k < 256; k++) {
            const PkEv *e = &pev[pk_tris[k].ev];
            int v[3];
            if (t == 4) {
                /* step B: the clipped triangle's pieces, every vertex on the screen, every
                   vertex it names one of triangle 4's two on-screen vertices */
                int j;
                if (e->kind == PE_PKT) {
                    W("triangle 4 reached a packet (g2rec line %d)", e->line + 1);
                    break;
                }
                for (j = 0; j < e->nv; j++)
                    if (e->x[j] < -0.05 || e->x[j] > VW + 0.05 || e->y[j] < -0.05 || e->y[j] > VH + 0.05 ||
                        (e->id[j] >= 0 && e->id[j] != 12 && e->id[j] != 13))
                        W("the clipped triangle's vertex %d (g2rec line %d) is (%.2f, %.2f), id %d", j, e->line + 1,
                          e->x[j], e->y[j], e->id[j]);
                polys++;
                if (k + 1 < nt && !pk_tris[k + 1].poly && pk_tris[k + 1].v[0] >= 0 &&
                    pk_tris[k + 1].v[0] / 3 == 5)
                    t = 5;
                continue;
            }
            if (t > 8) {
                W("a draw after triangle 8 (g2rec line %d)", e->line + 1);
                break;
            }
            gl_tri(&pks[PS_CLIP], t, v);
            if (pk_tris[k].poly || !same_set(pk_tris[k].v, v)) {
                W("draw %d is %s(%d %d %d), want triangle %d (%d %d %d)", k, pk_tris[k].poly ? "a polygon " : "",
                  pk_tris[k].v[0], pk_tris[k].v[1], pk_tris[k].v[2], t, v[0], v[1], v[2]);
                break;
            }
            if (t < 4 && e->kind != PE_PKT)
                W("triangle %d went through step B (g2rec line %d), want a packet", t, e->line + 1);
            if (t > 4 && e->kind == PE_PKT)
                after++;
            t++;
        }
        if (t != 9 || !polys)
            W("the batch ended at triangle %d with %d step B piece(s) of the clipped one", t, polys);
        pk_words(sp, PS_CLIP, &nverts);
        done("%s clip: triangles 0-3 in a packet, the clipped triangle 4 through step B on the screen, then "
             "5-8 through step B (%d in packets), in GL's order", mode, after);
    }

    /* the LFB lock between two strips */
    {
        int lock = -1, unlock = -1, last1 = -1, first2 = -1, inside = 0;
        for (i = 0; i < npev; i++) {
            const PkEv *e = &pev[i];
            if (e->off < pkm[PS_LFB1][0].g2 || e->off >= pkm[PS_LFB2][1].g2)
                continue;
            if (e->kind == PE_LOCK && lock < 0)
                lock = i;
            else if (e->kind == PE_UNLOCK && unlock < 0)
                unlock = i;
            else if (e->kind == PE_PKT) {
                if (e->shape[0] == PS_LFB1)
                    last1 = i;
                if (e->shape[0] == PS_LFB2 && first2 < 0)
                    first2 = i;
                if (lock >= 0 && unlock < 0)
                    inside++;
            }
        }
        if (lock < 0 || unlock < lock)
            W("glReadPixels: no grLfbLock then grLfbUnlock (%d, %d)", lock, unlock);
        else if (last1 < 0 || last1 > lock)
            W("the first strip's packet is not before the lock");
        else if (inside)
            W("%d packet(s) committed between grLfbLock and grLfbUnlock", inside);
        else if (first2 < unlock)
            W("the second strip's packet is not after the unlock");
        done("%s lfb: the first strip's packet before grLfbLock, none while locked, the second's after "
             "grLfbUnlock", mode);
    }
    (void)nverts;
    return 1;
}

static int pk_mode(const char *mode)
{
    SetEnvironmentVariableA("MGLX_STRICT", "1");
    SetEnvironmentVariableA("MGLX_TRANSPORT", NULL);
    SetEnvironmentVariableA("MGLX_EMIT", !strcmp(mode, "pktc") ? "c" : NULL);
    SetEnvironmentVariableA("MGLX_VALIDATE", !strcmp(mode, "pktv") ? "1" : NULL);
    SetEnvironmentVariableA("G2REC_XPORT_V2TC", !strcmp(mode, "pktv") ? "1" : NULL);
    SetEnvironmentVariableA("G2REC_XPORT", NULL);
    SetEnvironmentVariableA("G2REC_XPORT_PACKED", !strcmp(mode, "pktu") ? NULL : "1");
    scene_textures();
    pk_scene();
    if (pk_run(mode))
        pk_check(mode);
    say("RESULT pass=%d fail=%d\n", g_pass, g_fail);
    return g_fail || !g_pass ? 1 : 0;
}

/* ==== main ================================================================================= */
static void env_default(const char *name, const char *value)
{
    char tmp[8];
    if (!GetEnvironmentVariableA(name, tmp, sizeof tmp))
        SetEnvironmentVariableA(name, value);
}

int main(int argc, char **argv)
{
    const char *mode = argc > 1 ? argv[1] : "main";
    char path[MAX_PATH + 64], *slash;
    int strict = !strcmp(mode, "strict"), c, ncyc;
    int pkt = !strcmp(mode, "pkt") || !strcmp(mode, "pktc") || !strcmp(mode, "pktv") || !strcmp(mode, "pktu");

    if (strcmp(mode, "main") && strcmp(mode, "strict") && strcmp(mode, "strictcheck") && !pkt) {
        fprintf(stderr, "usage: mglsmoke.exe [main|strict|strictcheck|pkt|pktc|pktv|pktu]\n");
        return 2;
    }
    GetModuleFileNameA(NULL, g_dir, sizeof g_dir);
    slash = strrchr(g_dir, '\\');
    if (slash)
        slash[1] = 0;
    else
        g_dir[0] = 0;
    snprintf(path, sizeof path, "%ssmoke_%s.txt", g_dir, mode);
    g_outf = fopen(path, "wb");     /* "\n" lines: read on Linux by run.sh and the tests */
    say("mglsmoke %s: %s\n", mode, g_dir);
    if (!strcmp(mode, "strictcheck"))
        return strictcheck();

    /* g2rec and mglx log beside the exe, one pair of logs per mode; each line reaches the
       file at once, so a step can be found by the file sizes around it */
    snprintf(g_g2log, sizeof g_g2log, "%sg2rec_%s.log", g_dir, mode);
    snprintf(g_mxlog, sizeof g_mxlog, "%smglx_%s.log", g_dir, mode);
    DeleteFileA(g_g2log);
    DeleteFileA(g_mxlog);
    SetEnvironmentVariableA("G2REC_LOG", g_g2log);
    SetEnvironmentVariableA("MGLX_LOG", g_mxlog);
    env_default("G2REC_FLUSH", "1");
    env_default("G2REC_FRESH", "1");
    SetEnvironmentVariableA("MGLX_STRICT", strict ? "1" : "0");
    if (pkt)
        return pk_mode(mode);
    /* main checks step B's Glide calls: mglx is told not to take the fake's transport; strict
       has the fake refuse it, so mglx's NULL fallback is the one exercised there */
    SetEnvironmentVariableA("MGLX_TRANSPORT", strict ? NULL : "0");
    SetEnvironmentVariableA("G2REC_XPORT", strict ? "0" : NULL);

    {
        char h1[33], h2[33], h3[33];
        md5_of("", 0, h1);
        md5_of("abc", 3, h2);
        md5_of("The quick brown fox jumps over the lazy dog", 43, h3);
        if (strcmp(h1, "d41d8cd98f00b204e9800998ecf8427e") || strcmp(h2, "900150983cd24fb0d6963f7d28e17f72") ||
            strcmp(h3, "9e107d9d372bb6826bd81d3542a419d6"))
            W("md5(\"\") %s, md5(\"abc\") %s, md5(fox) %s", h1, h2, h3);
        done("md5: RFC 1321's test values");
    }
    read_exports();
    if (g_nexp != 374 || g_nexp_ord != 368)
        W("exports.txt: %d rows, %d with an ordinal; want 374 and 368", g_nexp, g_nexp_ord);
    done("exports.txt: 368 exported names and the six wglGetProcAddress-only ones");
    scene_textures();
    scene_geometry();

    ncyc = strict ? 1 : 3;
    for (c = 1; c <= ncyc; c++) {
        say("cycle %d: load, draw two frames, unload\n", c);
        if (!run_cycle(c, strict) && !strict)
            say("cycle %d stopped early (the checks below say where)\n", c);
    }
    if (strict) {
        say("RESULT pass=%d fail=%d\n", g_pass, g_fail);
        return 1;
    }

    if (!log_read(g_g2log, &g2))
        W("g2rec's log %s cannot be read", g_g2log);
    if (!log_read(g_mxlog, &mx))
        W("mglx's log %s cannot be read", g_mxlog);
    done("both logs written (g2rec %d lines, mglx %d lines)", g2.n, mx.n);
    {
        Span all = { { 0, 0 }, { 0xffffffffu, 0xffffffffu } };
        int b = mx_lines(all, "pkt: step B - MGLX_TRANSPORT=0", NULL, NULL, 0);
        if (b != ncyc || mx_lines(all, "pkt: step C", NULL, NULL, 0))
            W("%d \"pkt: step B - MGLX_TRANSPORT=0\" line(s), want %d, and no step C line", b, ncyc);
        done("MGLX_TRANSPORT=0: step B in every cycle, though the fake offers the transport");
    }
    parse_g2();
    for (c = 1; c <= ncyc; c++)
        check_cycle(c);
    if (g2_alarms)
        W("%d alarm line(s), the first: %s", g2_alarms, g2_alarm1);
    done("g2rec: no !!! alarm in its log");
    say("RESULT pass=%d fail=%d\n", g_pass, g_fail);
    return g_fail || !g_pass ? 1 : 0;
}
