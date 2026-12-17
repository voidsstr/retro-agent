/* tnlreuse_probe.c - drive our OpenGL ICD (LoadLibrary'd by path, so Windows'
 * opengl32 is not involved) over a RECORDING fake glide3x (tools/
 * glide3rec_gen.py) through draws shaped like DOOM 3's - a depth fill and two
 * or three passes over the same vertex-buffer range - and through every input
 * that must stop ICD 0.1.94's RETROGL_TNL_REUSE from reusing a draw's
 * transformed positions: a matrix, a glBufferSubData / glBufferData / mapped
 * write, client memory, a user clip plane, the depth range, locked arrays, an
 * immediate-mode draw between, everything clipped away, w = 0 shadow-volume
 * vertices through the clipper, 16-bit indices, eye-space lighting, two user
 * clip planes, and a vertex whose clip code Mesa's clipper CHANGES (a -0.0
 * plane distance: the clip test calls it inside, the clipper's sign-bit test
 * outside) - the case the clip-code copy t_vb_vertex.c puts back exists for.
 *
 * With --doom3 (run it with RETROGL_EMULATE=all over the fake's Napalm board,
 * GLIDE3REC_BOARD=napalm: 32-bit, hardware stencil, the COMBINE extension) it
 * adds DOOM 3's own paths with reuse in play: a DOT3 bump pass on an
 * unpaletted normal map (the per-vertex term, FXD3S_DOT3V) and on a paletted
 * one (the per-draw palette, fxd3PaletteForDraw) as the REUSED pass of a
 * surface, a cube-map draw dropped before T&L between two passes (keyed, never
 * transformed), and a two-sided stencil shadow volume (fxs2Begin walks the
 * same transform twice) drawn twice.
 *
 * After each step it prints the recorder's running hash of every vertex the
 * ICD sent to Glide (the bytes the vertex layout enables) and - when the
 * recorder has it (stubrec_state, 2026-12-16) - its running hash of the
 * effective Glide state each draw saw (state calls, enables, texture sources by
 * format and LOD, palettes and the fog table by content):
 *
 *   STEP <n> <name> hash=<16 hex> verts=<n> calls=<n> [state=<16 hex> draws=<n>]
 *
 * Run once with RETROGL_TNL_REUSE unset and once with it on: every line must
 * be the same (tools/tnlreuse_wine.sh). The expected reuse counts are in the
 * EXPECT line (each step adds its own), checked against the ICD's own totals
 * in C:\retrogl.log.
 *
 *   tnlreuse_probe.exe <icd.dll> [--doom3]
 *
 * Public Win32 / WGL / OpenGL 1.2 + ARB_vertex_buffer_object +
 * EXT_compiled_vertex_array (+ ARB_multitexture, ARB_texture_cube_map,
 * ARB_texture_env_combine/dot3, EXT_paletted_texture, EXT_stencil_two_side
 * with --doom3) names only. */
#include <windows.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>

typedef unsigned int GLenum_;
#define P_GL_TRIANGLES          0x0004
#define P_GL_DEPTH_TEST         0x0B71
#define P_GL_BLEND              0x0BE2
#define P_GL_LEQUAL             0x0203
#define P_GL_ONE                1
#define P_GL_ZERO               0
#define P_GL_MODELVIEW          0x1700
#define P_GL_PROJECTION         0x1701
#define P_GL_VERTEX_ARRAY       0x8074
#define P_GL_NORMAL_ARRAY       0x8075
#define P_GL_FLOAT              0x1406
#define P_GL_UNSIGNED_INT       0x1405
#define P_GL_UNSIGNED_SHORT     0x1403
#define P_GL_CLIP_PLANE0        0x3000
#define P_GL_LIGHTING           0x0B50
#define P_GL_LIGHT0             0x4000
#define P_GL_POSITION           0x1203
#define P_GL_COLOR_BUFFER_BIT   0x4000
#define P_GL_DEPTH_BUFFER_BIT   0x0100
#define P_GL_VERSION            0x1F02
#define P_GL_RENDERER           0x1F01
#define P_GL_ARRAY_BUFFER       0x8892
#define P_GL_STATIC_DRAW        0x88E4
#define P_GL_WRITE_ONLY         0x88B9
#define P_GL_EXTENSIONS         0x1F03
#define P_GL_CLIP_PLANE1        0x3001
#define P_GL_TEXTURE_2D         0x0DE1
#define P_GL_TEXTURE_CUBE_MAP   0x8513
#define P_GL_CUBE_POSITIVE_X    0x8515
#define P_GL_TEXTURE0           0x84C0
#define P_GL_TEXTURE1           0x84C1
#define P_GL_TEXTURE_COORD_ARRAY 0x8078
#define P_GL_TEXTURE_ENV        0x2300
#define P_GL_TEXTURE_ENV_MODE   0x2200
#define P_GL_MODULATE           0x2100
#define P_GL_COMBINE            0x8570
#define P_GL_COMBINE_RGB        0x8571
#define P_GL_RGB_SCALE          0x8573
#define P_GL_SOURCE0_RGB        0x8580
#define P_GL_SOURCE1_RGB        0x8581
#define P_GL_OPERAND0_RGB       0x8590
#define P_GL_OPERAND1_RGB       0x8591
#define P_GL_DOT3_RGBA          0x86AF
#define P_GL_PREVIOUS           0x8578
#define P_GL_TEXTURE            0x1702
#define P_GL_SRC_COLOR          0x0300
#define P_GL_TEXTURE_MIN_FILTER 0x2801
#define P_GL_TEXTURE_MAG_FILTER 0x2800
#define P_GL_LINEAR             0x2601
#define P_GL_RGBA               0x1908
#define P_GL_UNSIGNED_BYTE      0x1401
#define P_GL_COLOR_INDEX        0x1900
#define P_GL_COLOR_INDEX8       0x80E5
#define P_GL_STENCIL_TEST       0x0B90
#define P_GL_STENCIL_TWO_SIDE   0x8910
#define P_GL_ALWAYS             0x0207
#define P_GL_KEEP               0x1E00
#define P_GL_INCR_WRAP          0x8507
#define P_GL_DECR_WRAP          0x8508
#define P_GL_FRONT              0x0404
#define P_GL_BACK               0x0405
#define P_GL_CULL_FACE          0x0B44
#define P_GL_STENCIL_BUFFER_BIT 0x0400

typedef int (WINAPI *PFN_CHOOSE)(HDC, const PIXELFORMATDESCRIPTOR *);
typedef BOOL (WINAPI *PFN_SETPF)(HDC, int, const PIXELFORMATDESCRIPTOR *);
typedef HGLRC (WINAPI *PFN_CREATE)(HDC);
typedef BOOL (WINAPI *PFN_MAKECUR)(HDC, HGLRC);
typedef BOOL (WINAPI *PFN_DELETE)(HGLRC);
typedef void (__cdecl *PFN_REPORT)(unsigned long long *, unsigned long *, unsigned long *);
typedef void (__cdecl *PFN_STATE)(unsigned long long *, unsigned long *);

#define GLF(ret, name, args) typedef ret (WINAPI *PFN_##name) args; static PFN_##name p_##name;
GLF(void, glViewport, (int, int, int, int))
GLF(void, glMatrixMode, (GLenum_))
GLF(void, glLoadIdentity, (void))
GLF(void, glFrustum, (double, double, double, double, double, double))
GLF(void, glTranslatef, (float, float, float))
GLF(void, glRotatef, (float, float, float, float))
GLF(void, glEnable, (GLenum_))
GLF(void, glDisable, (GLenum_))
GLF(void, glDepthFunc, (GLenum_))
GLF(void, glDepthMask, (unsigned char))
GLF(void, glDepthRange, (double, double))
GLF(void, glBlendFunc, (GLenum_, GLenum_))
GLF(void, glColor4f, (float, float, float, float))
GLF(void, glClear, (unsigned))
GLF(void, glEnableClientState, (GLenum_))
GLF(void, glDisableClientState, (GLenum_))
GLF(void, glVertexPointer, (int, GLenum_, int, const void *))
GLF(void, glNormalPointer, (GLenum_, int, const void *))
GLF(void, glDrawElements, (GLenum_, int, GLenum_, const void *))
GLF(void, glDrawArrays, (GLenum_, int, int))
GLF(void, glDrawRangeElements, (GLenum_, unsigned, unsigned, int, GLenum_, const void *))
GLF(void, glClipPlane, (GLenum_, const double *))
GLF(void, glLightfv, (GLenum_, GLenum_, const float *))
GLF(void, glBegin, (GLenum_))
GLF(void, glEnd, (void))
GLF(void, glVertex3f, (float, float, float))
GLF(void, glFinish, (void))
GLF(const unsigned char *, glGetString, (GLenum_))
GLF(void, glLockArraysEXT, (int, int))
GLF(void, glUnlockArraysEXT, (void))
GLF(void, glGenBuffersARB, (int, unsigned *))
GLF(void, glBindBufferARB, (GLenum_, unsigned))
GLF(void, glBufferDataARB, (GLenum_, ptrdiff_t, const void *, GLenum_))
GLF(void, glBufferSubDataARB, (GLenum_, ptrdiff_t, ptrdiff_t, const void *))
GLF(void *, glMapBufferARB, (GLenum_, GLenum_))
GLF(unsigned char, glUnmapBufferARB, (GLenum_))
GLF(void, glActiveTextureARB, (GLenum_))
GLF(void, glClientActiveTextureARB, (GLenum_))
GLF(void, glGenTextures, (int, unsigned *))
GLF(void, glBindTexture, (GLenum_, unsigned))
GLF(void, glTexImage2D, (GLenum_, int, int, int, int, int, GLenum_, GLenum_, const void *))
GLF(void, glTexParameteri, (GLenum_, GLenum_, int))
GLF(void, glTexEnvi, (GLenum_, GLenum_, int))
GLF(void, glTexCoordPointer, (int, GLenum_, int, const void *))
GLF(void, glColorTableEXT, (GLenum_, GLenum_, int, GLenum_, GLenum_, const void *))
GLF(void, glStencilFunc, (GLenum_, int, unsigned))
GLF(void, glStencilOp, (GLenum_, GLenum_, GLenum_))
GLF(void, glStencilMask, (unsigned))
GLF(void, glActiveStencilFaceEXT, (GLenum_))
GLF(void, glColorMask, (unsigned char, unsigned char, unsigned char, unsigned char))

static HMODULE icd;
static PFN_REPORT report;
static PFN_STATE report_state;      /* NULL: an older recorder, vertices only */
static int failed;

/* what the switch-on run's totals line must say: each step adds the draws it
 * keys (k), of them reused (r), transformed (t) and dropped before the
 * transform (d), and the draws it does not key (c: positions in client
 * memory, o: other) */
static int ek, er, et, ec, eo, ed;
#define EXP(k, r, t, c, o, d) (ek += (k), er += (r), et += (t), ec += (c), eo += (o), ed += (d))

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

/* the grid: NX x NY vertices of DOOM 3's idDrawVert size (60 bytes) */
#define NX 24
#define NY 20
#define NV (NX * NY)
struct vert { float xyz[3], st[2], n[3], pad[7]; };
static struct vert grid[NV];
static unsigned full[6 * (NX - 1) * (NY - 1)], sparse[6 * (NX - 1) * (NY - 1)],
                dense[6 * (NX - 1) * (NY - 1)];
static unsigned short sparse16[6 * (NX - 1) * (NY - 1)];
static int nfull, nsparse, ndense;
/* a shadow-volume-like 4-component buffer: a ring and its extrusions (w = 0) */
#define NR 16
static float vol[2 * NR][4];
static unsigned volidx[6 * NR];
/* step 22: four clip-space vertices (both matrices identity). V = (+0, +0,
 * +0, 1) lies ON the plane (-1, -1, -1, -0): the user clip test computes
 * -0.0 and calls it inside (dp < 0 is false), Mesa's clipper tests the sign
 * BIT (IS_NEGATIVE) and calls it outside - so clipping T1 = (V, B, C), C
 * outside, ORs the plane bit into V's clip code and it stays set. T0 =
 * (V, A, B), drawn first, is then clipped in the next pass unless the codes
 * are put back as the clip test left them. */
static const float vz[4][4] = {
   { 0.0f, 0.0f, 0.0f, 1.0f },          /* V: on the plane, as -0.0 */
   { -0.5f, -0.2f, 0.1f, 1.0f },        /* A: inside (0.6) */
   { -0.1f, -0.6f, -0.1f, 1.0f },       /* B: inside (0.8) */
   { 0.5f, 0.5f, 0.5f, 1.0f } };        /* C: outside (-1.5) */
static const unsigned vzidx[6] = { 0, 1, 2, 0, 2, 3 };
/* --doom3: the light vector of each grid vertex (unit 1's texture coordinates,
 * in client memory as DOOM 3's ARB path sends them) and the textures */
static float lvec[NV][3];
static unsigned char nmap[16 * 16 * 4], diff[16 * 16 * 4], cubef[8 * 8 * 4],
                     nidx[16 * 16], npal[256 * 4];

static void quad(unsigned *out, int *n, int i, int j)
{
   unsigned v00 = j * NX + i, v10 = v00 + 1, v01 = v00 + NX, v11 = v01 + 1;
   out[(*n)++] = v00; out[(*n)++] = v10; out[(*n)++] = v11;
   out[(*n)++] = v00; out[(*n)++] = v11; out[(*n)++] = v01;
}

static void build(void)
{
   int i, j, k;
   for (j = 0; j < NY; j++)
      for (i = 0; i < NX; i++) {
         struct vert *v = &grid[j * NX + i];
         memset(v, 0, sizeof(*v));
         v->xyz[0] = (i - 11.5f) * 0.5f;                 /* wider than the frustum */
         v->xyz[1] = (j - 9.5f) * 0.5f;
         v->xyz[2] = -6.0f + 0.3f * (float) sin(i * 0.7) * (float) cos(j * 0.9);
         v->st[0] = i / (float) NX;
         v->st[1] = j / (float) NY;
         v->n[2] = 1.0f;
      }
   for (j = 0; j < NY - 1; j++)
      for (i = 0; i < NX - 1; i++) {
         quad(full, &nfull, i, j);
         if ((i + 3 * j) % 7 == 0)
            quad(sparse, &nsparse, i, j);    /* spread: gathered (r07 T1) */
         if (j >= 8 && j <= 10)
            quad(dense, &ndense, i, j);      /* dense, away from 0: rebased */
      }
   for (k = 0; k < nsparse; k++)
      sparse16[k] = (unsigned short) sparse[k];
   for (k = 0; k < NR; k++) {
      float a = k * 6.2831853f / NR;
      float d[3];
      vol[k][0] = 1.5f * (float) cos(a);
      vol[k][1] = 1.5f * (float) sin(a);
      vol[k][2] = -4.0f;
      vol[k][3] = 1.0f;
      /* extrusion directions: half into the view, half back past the eye */
      d[0] = vol[k][0]; d[1] = vol[k][1]; d[2] = (k & 1) ? -3.0f : 4.0f;
      vol[NR + k][0] = d[0]; vol[NR + k][1] = d[1]; vol[NR + k][2] = d[2];
      vol[NR + k][3] = 0.0f;
   }
   for (k = 0; k < NV; k++) {
      lvec[k][0] = 2.0f - grid[k].xyz[0];
      lvec[k][1] = 3.0f - grid[k].xyz[1];
      lvec[k][2] = 1.0f - grid[k].xyz[2];
   }
   for (k = 0; k < 16 * 16; k++) {
      nmap[4 * k + 0] = (unsigned char) (128 + 40 * sin(k * 0.3));   /* a bumpy normal map */
      nmap[4 * k + 1] = (unsigned char) (128 + 40 * cos(k * 0.2));
      nmap[4 * k + 2] = 230;
      nmap[4 * k + 3] = 255;
      diff[4 * k + 0] = (unsigned char) (k & 0xff);
      diff[4 * k + 1] = (unsigned char) ((k * 3) & 0xff);
      diff[4 * k + 2] = (unsigned char) ((k * 7) & 0xff);
      diff[4 * k + 3] = 255;
      nidx[k] = (unsigned char) ((k * 13) & 0xff);
   }
   for (k = 0; k < 256; k++) {                  /* the paletted normal map's palette */
      npal[4 * k + 0] = (unsigned char) (128 + 60 * sin(k * 0.1));
      npal[4 * k + 1] = (unsigned char) (128 + 60 * cos(k * 0.1));
      npal[4 * k + 2] = 220;
      npal[4 * k + 3] = 255;
   }
   for (k = 0; k < 8 * 8; k++) {
      cubef[4 * k + 0] = (unsigned char) (100 + k);
      cubef[4 * k + 1] = (unsigned char) (200 - k);
      cubef[4 * k + 2] = 128;
      cubef[4 * k + 3] = 255;
   }
   for (k = 0; k < NR; k++) {
      unsigned a = k, b = (k + 1) % NR, ea = NR + a, eb = NR + b;
      volidx[6 * k + 0] = a; volidx[6 * k + 1] = b; volidx[6 * k + 2] = eb;
      volidx[6 * k + 3] = a; volidx[6 * k + 4] = eb; volidx[6 * k + 5] = ea;
   }
}

static int stepno;
static void step(const char *name)
{
   unsigned long long h;
   unsigned long nv, nc;
   p_glFinish();
   report(&h, &nv, &nc);
   printf("STEP %02d %-22s hash=%016llx verts=%lu calls=%lu", ++stepno, name, h, nv, nc);
   if (report_state) {
      unsigned long long sh;
      unsigned long nd;
      report_state(&sh, &nd);
      printf(" state=%016llx draws=%lu", sh, nd);
   }
   printf("\n");
   fflush(stdout);
}

/* each step starts from its own modelview: no reuse across steps */
static void begin_step(int k)
{
   p_glMatrixMode(P_GL_MODELVIEW);
   p_glLoadIdentity();
   p_glTranslatef(0.01f * k, -0.007f * k, 0.0f);
   p_glRotatef(3.0f + k, 0.2f, 1.0f, 0.1f);
}

static unsigned vbo, vbo4;
static void use_grid_vbo(void)
{
   p_glBindBufferARB(P_GL_ARRAY_BUFFER, vbo);
   p_glVertexPointer(3, P_GL_FLOAT, sizeof(struct vert), (const void *) 0);
}

static void color(int k)
{
   p_glColor4f(0.1f * (k % 10), 0.5f, 1.0f - 0.05f * k, 0.25f + 0.05f * (k % 5));
}

#define DRAW(list, n) p_glDrawElements(P_GL_TRIANGLES, (n), P_GL_UNSIGNED_INT, (list))

/* --doom3: textures and the units of a DOOM 3 ARB-path interaction */
static unsigned tex_nmap, tex_npal, tex_diff, tex_cube;

static void tex2d(unsigned *t, int fmt, int w, int h, int srcfmt, const void *pix)
{
   p_glGenTextures(1, t);
   p_glBindTexture(P_GL_TEXTURE_2D, *t);
   p_glTexParameteri(P_GL_TEXTURE_2D, P_GL_TEXTURE_MIN_FILTER, P_GL_LINEAR);
   p_glTexParameteri(P_GL_TEXTURE_2D, P_GL_TEXTURE_MAG_FILTER, P_GL_LINEAR);
   if (fmt == P_GL_COLOR_INDEX8)
      p_glColorTableEXT(P_GL_TEXTURE_2D, P_GL_RGBA, 256, P_GL_RGBA, P_GL_UNSIGNED_BYTE, npal);
   p_glTexImage2D(P_GL_TEXTURE_2D, 0, fmt, w, h, 0, srcfmt, P_GL_UNSIGNED_BYTE, pix);
}

static void make_textures(void)
{
   int f;
   tex2d(&tex_nmap, P_GL_RGBA, 16, 16, P_GL_RGBA, nmap);
   tex2d(&tex_npal, P_GL_COLOR_INDEX8, 16, 16, P_GL_COLOR_INDEX, nidx);
   tex2d(&tex_diff, P_GL_RGBA, 16, 16, P_GL_RGBA, diff);
   p_glGenTextures(1, &tex_cube);
   p_glBindTexture(P_GL_TEXTURE_CUBE_MAP, tex_cube);
   p_glTexParameteri(P_GL_TEXTURE_CUBE_MAP, P_GL_TEXTURE_MIN_FILTER, P_GL_LINEAR);
   p_glTexParameteri(P_GL_TEXTURE_CUBE_MAP, P_GL_TEXTURE_MAG_FILTER, P_GL_LINEAR);
   for (f = 0; f < 6; f++)
      p_glTexImage2D(P_GL_CUBE_POSITIVE_X + f, 0, P_GL_RGBA, 8, 8, 0, P_GL_RGBA,
                     P_GL_UNSIGNED_BYTE, cubef);
}

/* a texture-coordinate array in CLIENT memory: with a buffer bound, the
 * pointer would be an offset into that buffer (ARB_vertex_buffer_object), and
 * Mesa would read whatever lies there - so unbind for the call; the position
 * array keeps the buffer it was specified with */
static void client_texcoords3(const float (*tc)[3])
{
   p_glBindBufferARB(P_GL_ARRAY_BUFFER, 0);
   p_glTexCoordPointer(3, P_GL_FLOAT, 0, tc);
   p_glBindBufferARB(P_GL_ARRAY_BUFFER, vbo);
}

/* unit 0: a 2D texture over the grid's st (in the VBO, at offset 12) */
static void unit0_2d(unsigned t)
{
   p_glActiveTextureARB(P_GL_TEXTURE0);
   p_glClientActiveTextureARB(P_GL_TEXTURE0);
   p_glBindTexture(P_GL_TEXTURE_2D, t);
   p_glEnable(P_GL_TEXTURE_2D);
   p_glTexEnvi(P_GL_TEXTURE_ENV, P_GL_TEXTURE_ENV_MODE, P_GL_MODULATE);
   p_glEnableClientState(P_GL_TEXTURE_COORD_ARRAY);
   p_glTexCoordPointer(2, P_GL_FLOAT, sizeof(struct vert), (const void *) (3 * sizeof(float)));
}

/* unit 1: DOOM 3's bump pass - the normalisation cube over the light vector,
 * DOT3 of it with the normal map (fxdd.c fxd3_unit_doom3_dot3) */
static void unit1_dot3(int on)
{
   p_glActiveTextureARB(P_GL_TEXTURE1);
   p_glClientActiveTextureARB(P_GL_TEXTURE1);
   if (on) {
      p_glBindTexture(P_GL_TEXTURE_CUBE_MAP, tex_cube);
      p_glEnable(P_GL_TEXTURE_CUBE_MAP);
      p_glTexEnvi(P_GL_TEXTURE_ENV, P_GL_TEXTURE_ENV_MODE, P_GL_COMBINE);
      p_glTexEnvi(P_GL_TEXTURE_ENV, P_GL_COMBINE_RGB, P_GL_DOT3_RGBA);
      p_glTexEnvi(P_GL_TEXTURE_ENV, P_GL_SOURCE0_RGB, P_GL_TEXTURE);
      p_glTexEnvi(P_GL_TEXTURE_ENV, P_GL_OPERAND0_RGB, P_GL_SRC_COLOR);
      p_glTexEnvi(P_GL_TEXTURE_ENV, P_GL_SOURCE1_RGB, P_GL_PREVIOUS);
      p_glTexEnvi(P_GL_TEXTURE_ENV, P_GL_OPERAND1_RGB, P_GL_SRC_COLOR);
      p_glTexEnvi(P_GL_TEXTURE_ENV, P_GL_RGB_SCALE, 1);
      p_glEnableClientState(P_GL_TEXTURE_COORD_ARRAY);
      client_texcoords3(lvec);                           /* client memory, as DOOM 3 */
   }
   else {
      p_glDisable(P_GL_TEXTURE_CUBE_MAP);
      p_glDisableClientState(P_GL_TEXTURE_COORD_ARRAY);
   }
   p_glActiveTextureARB(P_GL_TEXTURE0);
   p_glClientActiveTextureARB(P_GL_TEXTURE0);
}

/* [0.1.94 integration] DOOM 3's bump pass: alpha written alone (its ARB path's
 * GLS_COLORMASK) under a white primary colour. Since the auditfix group
 * (fxdoom3.h fxd3_state_served) the vertex mode draws a DOT3 state only with
 * no R, G or B written, and drops any other - with this probe's RGBA writes
 * both DOT3 passes were dropped and their steps no longer exercised the paths
 * they name (steps 23/24). */
static void bump_state(int on)
{
   if (on) {
      p_glColorMask(0, 0, 0, 1);
      p_glColor4f(1.0f, 1.0f, 1.0f, 1.0f);
   }
   else
      p_glColorMask(1, 1, 1, 1);
}

static void units_off(void)
{
   unit1_dot3(0);
   p_glDisable(P_GL_TEXTURE_2D);
   p_glDisable(P_GL_TEXTURE_CUBE_MAP);
   p_glDisableClientState(P_GL_TEXTURE_COORD_ARRAY);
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
   int n, k, doom3;
   const char *env = getenv("RETROGL_TNL_REUSE");

   if (argc < 2) {
      fprintf(stderr, "usage: %s icd.dll [--doom3]\n", argv[0]);
      return 2;
   }
   doom3 = argc > 2 && strcmp(argv[2], "--doom3") == 0;
   build();
   icd = LoadLibraryA(argv[1]);
   if (!icd) {
      printf("RESULT {\"error\":\"LoadLibrary %lu\"}\n", GetLastError());
      return 1;
   }
   rec = GetModuleHandleA("glide3x.dll");
   report = rec ? (PFN_REPORT) GetProcAddress(rec, "stubrec_report") : NULL;
   report_state = rec ? (PFN_STATE) GetProcAddress(rec, "stubrec_state") : NULL;
   if (!report) {
      printf("RESULT {\"error\":\"the recording glide3x.dll is not the one loaded\"}\n");
      return 1;
   }
   choose = (PFN_CHOOSE) need("wglChoosePixelFormat");
   setpf = (PFN_SETPF) need("wglSetPixelFormat");
   create = (PFN_CREATE) need("wglCreateContext");
   makecur = (PFN_MAKECUR) need("wglMakeCurrent");
   del = (PFN_DELETE) need("wglDeleteContext");
   LOAD(glViewport); LOAD(glMatrixMode); LOAD(glLoadIdentity); LOAD(glFrustum);
   LOAD(glTranslatef); LOAD(glRotatef); LOAD(glEnable); LOAD(glDisable);
   LOAD(glDepthFunc); LOAD(glDepthMask); LOAD(glDepthRange); LOAD(glBlendFunc);
   LOAD(glColor4f); LOAD(glClear); LOAD(glEnableClientState); LOAD(glDisableClientState);
   LOAD(glVertexPointer); LOAD(glNormalPointer); LOAD(glDrawElements); LOAD(glDrawArrays);
   LOAD(glDrawRangeElements); LOAD(glClipPlane); LOAD(glLightfv); LOAD(glBegin);
   LOAD(glEnd); LOAD(glVertex3f); LOAD(glFinish); LOAD(glGetString);
   LOAD(glLockArraysEXT); LOAD(glUnlockArraysEXT); LOAD(glGenBuffersARB);
   LOAD(glBindBufferARB); LOAD(glBufferDataARB); LOAD(glBufferSubDataARB);
   LOAD(glMapBufferARB); LOAD(glUnmapBufferARB);
   LOAD(glActiveTextureARB); LOAD(glClientActiveTextureARB); LOAD(glGenTextures);
   LOAD(glBindTexture); LOAD(glTexImage2D); LOAD(glTexParameteri); LOAD(glTexEnvi);
   LOAD(glTexCoordPointer); LOAD(glColorTableEXT); LOAD(glStencilFunc); LOAD(glStencilOp);
   LOAD(glStencilMask); LOAD(glActiveStencilFaceEXT); LOAD(glColorMask);
   if (failed)
      return 1;

   memset(&wc, 0, sizeof(wc));
   wc.lpfnWndProc = DefWindowProcA;
   wc.hInstance = GetModuleHandleA(NULL);
   wc.lpszClassName = "tnlreuse";
   RegisterClassA(&wc);
   w = CreateWindowA("tnlreuse", "tnlreuse", WS_OVERLAPPEDWINDOW | WS_VISIBLE, 0, 0, 640, 480,
                     NULL, NULL, wc.hInstance, NULL);
   dc = GetDC(w);
   memset(&pfd, 0, sizeof(pfd));
   pfd.nSize = sizeof(pfd);
   pfd.nVersion = 1;
   pfd.dwFlags = PFD_DRAW_TO_WINDOW | PFD_SUPPORT_OPENGL | PFD_DOUBLEBUFFER;
   pfd.iPixelType = PFD_TYPE_RGBA;
   pfd.cColorBits = doom3 ? 32 : 16;         /* DOOM 3: 32-bit, Z24 S8 */
   pfd.cDepthBits = doom3 ? 24 : 16;
   pfd.cStencilBits = doom3 ? 8 : 0;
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
   printf("ICD %s | %s | RETROGL_TNL_REUSE=%s | %s\n", (const char *) p_glGetString(P_GL_VERSION),
          (const char *) p_glGetString(P_GL_RENDERER), env ? env : "(unset)",
          doom3 ? "--doom3" : "plain");
   if (doom3) {
      /* the DOOM 3 steps need what DOOM 3 needs: refuse to report a pass
       * that never took the paths it is for */
      static const char *const need[] = { "GL_ARB_texture_cube_map", "GL_ARB_texture_env_dot3",
                                           "GL_ARB_texture_env_combine", "GL_EXT_stencil_two_side",
                                           "GL_EXT_paletted_texture", "GL_EXT_stencil_wrap", 0 };
      const char *ext = (const char *) p_glGetString(P_GL_EXTENSIONS);
      for (k = 0; need[k]; k++)
         if (!ext || !strstr(ext, need[k])) {
            printf("RESULT {\"error\":\"--doom3 but %s is not advertised (RETROGL_EMULATE=all "
                   "and the fake's Napalm board, GLIDE3REC_BOARD=napalm?)\"}\n", need[k]);
            return 1;
         }
   }

   p_glViewport(0, 0, 640, 480);
   p_glMatrixMode(P_GL_PROJECTION);
   p_glLoadIdentity();
   p_glFrustum(-1.0, 1.0, -0.75, 0.75, 1.0, 100.0);
   p_glEnable(P_GL_DEPTH_TEST);
   p_glDepthFunc(P_GL_LEQUAL);
   p_glClear(P_GL_COLOR_BUFFER_BIT | P_GL_DEPTH_BUFFER_BIT);

   p_glGenBuffersARB(1, &vbo);
   p_glBindBufferARB(P_GL_ARRAY_BUFFER, vbo);
   p_glBufferDataARB(P_GL_ARRAY_BUFFER, sizeof(grid), grid, P_GL_STATIC_DRAW);
   p_glGenBuffersARB(1, &vbo4);
   p_glBindBufferARB(P_GL_ARRAY_BUFFER, vbo4);
   p_glBufferDataARB(P_GL_ARRAY_BUFFER, sizeof(vol), vol, P_GL_STATIC_DRAW);
   p_glEnableClientState(P_GL_VERTEX_ARRAY);
   use_grid_vbo();

   /* 1: the depth fill (Mesa's own range path) */
   begin_step(1); color(0); DRAW(full, nfull); step("fill"); EXP(1, 0, 1, 0, 0, 0);
   /* 2-4: a surface's passes - only the colour and the blend change */
   begin_step(2); p_glDepthMask(0); p_glEnable(P_GL_BLEND);
   for (k = 0; k < 3; k++) { color(k); p_glBlendFunc(k ? P_GL_ONE : P_GL_ZERO, P_GL_ONE); DRAW(sparse, nsparse); }
   step("3 passes gathered"); EXP(3, 2, 1, 0, 0, 0);
   begin_step(3);
   for (k = 0; k < 3; k++) { color(k + 3); DRAW(dense, ndense); }
   step("3 passes rebased"); EXP(3, 2, 1, 0, 0, 0);
   begin_step(4);
   for (k = 0; k < 2; k++) { color(k + 6); DRAW(full, nfull); }
   step("2 passes range"); EXP(2, 1, 1, 0, 0, 0);
   /* 5: a matrix between two passes */
   begin_step(5); DRAW(sparse, nsparse); p_glRotatef(1.0f, 0.0f, 1.0f, 0.0f);
   DRAW(sparse, nsparse); DRAW(sparse, nsparse); step("matrix between"); EXP(3, 1, 2, 0, 0, 0);
   /* 6: the positions rewritten between two passes */
   begin_step(6); DRAW(sparse, nsparse);
   for (k = 0; k < NV; k++) grid[k].xyz[2] -= 0.05f;
   p_glBindBufferARB(P_GL_ARRAY_BUFFER, vbo);
   p_glBufferSubDataARB(P_GL_ARRAY_BUFFER, 0, sizeof(grid), grid);
   DRAW(sparse, nsparse); DRAW(sparse, nsparse); step("subdata between"); EXP(3, 1, 2, 0, 0, 0);
   /* 7: the buffer re-specified with the same bytes */
   begin_step(7); DRAW(sparse, nsparse);
   p_glBufferDataARB(P_GL_ARRAY_BUFFER, sizeof(grid), grid, P_GL_STATIC_DRAW);
   use_grid_vbo(); DRAW(sparse, nsparse); step("bufferdata between"); EXP(2, 0, 2, 0, 0, 0);
   /* 8: client memory is never keyed */
   begin_step(8); p_glBindBufferARB(P_GL_ARRAY_BUFFER, 0);
   p_glVertexPointer(3, P_GL_FLOAT, sizeof(struct vert), grid);
   DRAW(dense, ndense); DRAW(dense, ndense); use_grid_vbo(); step("client memory"); EXP(0, 0, 0, 2, 0, 0);
   /* 9-10: glDrawArrays (one chunk) and glDrawRangeElements */
   begin_step(9); p_glDrawArrays(P_GL_TRIANGLES, 0, 192); p_glDrawArrays(P_GL_TRIANGLES, 0, 192);
   step("drawarrays"); EXP(2, 1, 1, 0, 0, 0);
   begin_step(10);
   p_glDrawRangeElements(P_GL_TRIANGLES, 0, NV - 1, nfull, P_GL_UNSIGNED_INT, full);
   p_glDrawRangeElements(P_GL_TRIANGLES, 0, NV - 1, nfull, P_GL_UNSIGNED_INT, full);
   step("drawrangeelements"); EXP(2, 1, 1, 0, 0, 0);
   /* 11: a user clip plane - on, moved, off */
   begin_step(11);
   {
      double pl[4] = { 1.0, 0.2, 0.0, 1.0 }, pl2[4] = { 1.0, 0.2, 0.0, 0.5 };
      p_glClipPlane(P_GL_CLIP_PLANE0, pl);
      p_glEnable(P_GL_CLIP_PLANE0);
      DRAW(sparse, nsparse); DRAW(sparse, nsparse);
      p_glClipPlane(P_GL_CLIP_PLANE0, pl2);
      DRAW(sparse, nsparse);
      p_glDisable(P_GL_CLIP_PLANE0);
      DRAW(sparse, nsparse);
   }
   step("clip plane"); EXP(4, 1, 3, 0, 0, 0);
   /* 12: the depth range between two passes */
   begin_step(12); DRAW(sparse, nsparse); p_glDepthRange(0.0, 0.5);
   DRAW(sparse, nsparse); DRAW(sparse, nsparse); p_glDepthRange(0.0, 1.0); step("depth range"); EXP(3, 1, 2, 0, 0, 0);
   /* 13: locked arrays - Mesa's own replay, never keyed */
   begin_step(13); p_glLockArraysEXT(0, NV); DRAW(full, nfull); DRAW(full, nfull);
   p_glUnlockArraysEXT(); step("locked arrays"); EXP(0, 0, 0, 0, 0, 0);
   /* 14: an immediate-mode draw between two passes */
   begin_step(14); DRAW(sparse, nsparse);
   p_glBegin(P_GL_TRIANGLES); p_glVertex3f(0, 0, -5); p_glVertex3f(1, 0, -5); p_glVertex3f(0, 1, -5);
   p_glEnd(); DRAW(sparse, nsparse); step("immediate between"); EXP(2, 0, 2, 0, 0, 0);
   /* 15: everything behind the eye (all clipped) */
   begin_step(15); p_glTranslatef(0.0f, 0.0f, 50.0f); DRAW(sparse, nsparse); DRAW(sparse, nsparse);
   step("all clipped"); EXP(2, 1, 1, 0, 0, 0);
   /* 16: w = 0 extrusions through the clipper (a shadow volume) */
   begin_step(16); p_glBindBufferARB(P_GL_ARRAY_BUFFER, vbo4);
   p_glVertexPointer(4, P_GL_FLOAT, 16, (const void *) 0);
   p_glDrawElements(P_GL_TRIANGLES, 6 * NR, P_GL_UNSIGNED_INT, volidx);
   p_glDrawElements(P_GL_TRIANGLES, 6 * NR, P_GL_UNSIGNED_INT, volidx);
   use_grid_vbo(); step("w=0 volume clipped"); EXP(2, 1, 1, 0, 0, 0);
   /* 17: 16-bit indices */
   begin_step(17);
   p_glDrawElements(P_GL_TRIANGLES, nsparse, P_GL_UNSIGNED_SHORT, sparse16);
   p_glDrawElements(P_GL_TRIANGLES, nsparse, P_GL_UNSIGNED_SHORT, sparse16);
   step("ushort indices"); EXP(2, 1, 1, 0, 0, 0);
   /* 18: lighting with a positional light (eye coordinates) */
   begin_step(18);
   {
      float pos[4] = { 2.0f, 3.0f, 1.0f, 1.0f };
      p_glLightfv(P_GL_LIGHT0, P_GL_POSITION, pos);
      p_glEnable(P_GL_LIGHTING); p_glEnable(P_GL_LIGHT0);
      p_glEnableClientState(P_GL_NORMAL_ARRAY);
      p_glNormalPointer(P_GL_FLOAT, sizeof(struct vert), (const void *) (5 * sizeof(float)));
      DRAW(sparse, nsparse); DRAW(sparse, nsparse);
      p_glDisableClientState(P_GL_NORMAL_ARRAY);
      p_glDisable(P_GL_LIGHTING); p_glDisable(P_GL_LIGHT0);
   }
   step("lighting eye coords"); EXP(2, 1, 1, 0, 0, 0);
   /* 19: a write through a mapped buffer between two passes */
   begin_step(19); DRAW(sparse, nsparse);
   {
      struct vert *m = (struct vert *) p_glMapBufferARB(P_GL_ARRAY_BUFFER, P_GL_WRITE_ONLY);
      if (m)
         for (k = 0; k < NV; k++) m[k].xyz[0] += 0.03f;
      p_glUnmapBufferARB(P_GL_ARRAY_BUFFER);
   }
   DRAW(sparse, nsparse); DRAW(sparse, nsparse); step("mapped write between"); EXP(3, 1, 2, 0, 0, 0);
   /* 20: one entry: a, b, a */
   begin_step(20); DRAW(sparse, nsparse); DRAW(dense, ndense); DRAW(sparse, nsparse);
   step("a b a"); EXP(3, 0, 3, 0, 0, 0);

   /* 21: two user clip planes (one clip-code bit for both: CLIP_USER_BIT) */
   begin_step(21);
   {
      double p0[4] = { 1.0, 0.2, 0.0, 1.0 }, p1[4] = { -0.3, 1.0, 0.0, 0.8 };
      p_glClipPlane(P_GL_CLIP_PLANE0, p0);
      p_glClipPlane(P_GL_CLIP_PLANE1, p1);
      p_glEnable(P_GL_CLIP_PLANE0); p_glEnable(P_GL_CLIP_PLANE1);
      DRAW(sparse, nsparse); DRAW(sparse, nsparse);
      p_glDisable(P_GL_CLIP_PLANE0); p_glDisable(P_GL_CLIP_PLANE1);
   }
   step("two clip planes"); EXP(2, 1, 1, 0, 0, 0);
   /* 22: a clip code the clipper changes (vz above): both matrices identity,
    * so the clip coordinates ARE the positions and the clip-space plane is
    * (-1, -1, -1, -0.0) exactly */
   begin_step(22);
   {
      static const double pz[4] = { -1.0, -1.0, -1.0, -0.0 };
      unsigned vbz;
      p_glLoadIdentity();
      p_glMatrixMode(P_GL_PROJECTION);
      p_glLoadIdentity();
      p_glMatrixMode(P_GL_MODELVIEW);
      p_glClipPlane(P_GL_CLIP_PLANE0, pz);
      p_glEnable(P_GL_CLIP_PLANE0);
      p_glGenBuffersARB(1, &vbz);
      p_glBindBufferARB(P_GL_ARRAY_BUFFER, vbz);
      p_glBufferDataARB(P_GL_ARRAY_BUFFER, sizeof(vz), vz, P_GL_STATIC_DRAW);
      p_glVertexPointer(4, P_GL_FLOAT, 16, (const void *) 0);
      p_glDrawElements(P_GL_TRIANGLES, 6, P_GL_UNSIGNED_INT, vzidx);
      p_glDrawElements(P_GL_TRIANGLES, 6, P_GL_UNSIGNED_INT, vzidx);
      p_glDisable(P_GL_CLIP_PLANE0);
      p_glMatrixMode(P_GL_PROJECTION);
      p_glLoadIdentity();
      p_glFrustum(-1.0, 1.0, -0.75, 0.75, 1.0, 100.0);
      p_glMatrixMode(P_GL_MODELVIEW);
      use_grid_vbo();
   }
   step("clipper-changed code"); EXP(2, 1, 1, 0, 0, 0);

   if (doom3) {
      make_textures();
      /* 23: DOOM 3's interaction passes with the bump pass REUSED: a plain
       * pass, the DOT3 pass on an unpaletted normal map (FXD3S_DOT3V: the
       * per-vertex term), the diffuse pass */
      begin_step(23); color(1); DRAW(sparse, nsparse);
      unit0_2d(tex_nmap); unit1_dot3(1); bump_state(1); DRAW(sparse, nsparse); bump_state(0);
      unit1_dot3(0); unit0_2d(tex_diff); color(2); DRAW(sparse, nsparse);
      units_off(); step("dot3 vertex reused"); EXP(3, 2, 1, 0, 0, 0);
      /* 24: the same on a paletted normal map (FXD3S_DOT3: fxd3PaletteForDraw
       * builds the draw's palette at its render start) */
      begin_step(24); color(3); DRAW(dense, ndense);
      unit0_2d(tex_npal); unit1_dot3(1); bump_state(1); DRAW(dense, ndense); bump_state(0);
      unit1_dot3(0); unit0_2d(tex_diff); color(4); DRAW(dense, ndense);
      units_off(); step("dot3 palette reused"); EXP(3, 2, 1, 0, 0, 0);
      /* 25: a cube-map draw between two passes is dropped before T&L
       * (FXD3S_SKIP): keyed, never transformed, and the store still holds the
       * first pass for the third */
      begin_step(25); color(5); DRAW(sparse, nsparse);
      p_glActiveTextureARB(P_GL_TEXTURE0);
      p_glClientActiveTextureARB(P_GL_TEXTURE0);
      p_glBindTexture(P_GL_TEXTURE_CUBE_MAP, tex_cube);
      p_glEnable(P_GL_TEXTURE_CUBE_MAP);
      p_glEnableClientState(P_GL_TEXTURE_COORD_ARRAY);
      client_texcoords3(lvec);
      DRAW(sparse, nsparse);
      units_off(); color(6); DRAW(sparse, nsparse);
      step("cube skip between"); EXP(3, 1, 1, 0, 0, 1);
      /* 26: a two-sided stencil shadow volume, drawn twice (fxs2Begin walks
       * the one transform twice, back faces then front faces) */
      begin_step(26);
      p_glBindBufferARB(P_GL_ARRAY_BUFFER, vbo4);
      p_glVertexPointer(4, P_GL_FLOAT, 16, (const void *) 0);
      p_glClear(P_GL_STENCIL_BUFFER_BIT);
      p_glColorMask(0, 0, 0, 0);
      p_glDisable(P_GL_CULL_FACE);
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
      p_glDrawElements(P_GL_TRIANGLES, 6 * NR, P_GL_UNSIGNED_INT, volidx);
      p_glDrawElements(P_GL_TRIANGLES, 6 * NR, P_GL_UNSIGNED_INT, volidx);
      p_glDisable(P_GL_STENCIL_TWO_SIDE);
      p_glDisable(P_GL_STENCIL_TEST);
      p_glColorMask(1, 1, 1, 1);
      use_grid_vbo();
      step("two-sided stencil"); EXP(2, 1, 1, 0, 0, 0);
   }

   /* the ICD's totals line for this run is written at context destruction;
    * with the switch on these are the counts it must report */
   printf("EXPECT keyed=%d reused=%d transformed=%d client=%d other=%d dropped=%d\n",
          ek, er, et, ec, eo, ed);
   makecur(NULL, NULL);
   del(ctx);
   ReleaseDC(w, dc);
   DestroyWindow(w);
   return 0;
}
