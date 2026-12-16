/* d3pal_probe.c - drive our OpenGL ICD (LoadLibrary'd by path, so Windows'
 * opengl32 is not involved) through DOOM 3-shaped DOT3 bump draws over a
 * RECORDING fake glide3x (tools/glide3pal_gen.py: a Voodoo5 with no hardware,
 * hashing per step the vertices the ICD sends and, at every draw call, the
 * palette table as the card would hold it), for ICD 0.1.94's RETROGL_DOT3PAL
 * (tools/d3pal_wine.sh).
 *
 * The draws: unit 0 a paletted normal map (GL_COLOR_INDEX8 through DOOM 3's
 * shared palette, or its own palette), unit 1 a cube map under COMBINE
 * DOT3_RGBA(TEXTURE, PREVIOUS) over the per-vertex light vectors (a client
 * array, as DOOM 3's ARB path sends them) - the shape fxd3PaletteForDraw
 * draws with a per-draw palette (RETROGL_EMULATE=all: the probe is no
 * doom3*.exe). The steps: coherent light vectors with the light texel
 * repeating and changing; a run of incoherent draws (the flat palette);
 * an ordinary paletted draw between (the real table back); DOOM 3's ambient
 * one-colour cube; a cube the ICD does not recognise (the per-vertex cube
 * lookup); a 2-component light vector; an unrelated texture deleted between
 * two equal draws (0.1.94's generation moves: rebuilt, equal at 6666, not
 * sent); and the two cases 0.1.94 FIXED, so the 0.1.93 r10 release must
 * differ there: a constant (stride-0) light vector, and a texture's own
 * palette rewritten in place between two draws with the same light texel.
 *
 * After each step:
 *
 *   STEP <nn> <name> vh=<16 hex> th=<16 hex> verts=<n> calls=<n> dl=<n>
 *
 * vh = the vertices sent (the bytes the vertex layout enables, incl. the
 * per-vertex DOT3 term in the colour's alpha), th = the texture state each
 * draw call was drawn with (the palette table as the card holds it, its type,
 * the TMUs' sources), dl = palette table downloads in the step. Steps whose
 * name starts with '!' are the 0.1.93 fixes (expected to differ from r10).
 *
 *   d3pal_probe.exe <icd.dll>
 *
 * Public Win32 / WGL / OpenGL 1.2 + ARB_multitexture, ARB_texture_cube_map,
 * ARB_texture_env_combine/dot3, EXT_paletted_texture and
 * EXT_shared_texture_palette names only. */
#include <windows.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>

typedef unsigned int GLenum_;
#define P_GL_TRIANGLES          0x0004
#define P_GL_DEPTH_TEST         0x0B71
#define P_GL_LEQUAL             0x0203
#define P_GL_MODELVIEW          0x1700
#define P_GL_PROJECTION         0x1701
#define P_GL_VERTEX_ARRAY       0x8074
#define P_GL_FLOAT              0x1406
#define P_GL_UNSIGNED_INT       0x1405
#define P_GL_COLOR_BUFFER_BIT   0x4000
#define P_GL_DEPTH_BUFFER_BIT   0x0100
#define P_GL_VERSION            0x1F02
#define P_GL_RENDERER           0x1F01
#define P_GL_EXTENSIONS         0x1F03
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
#define P_GL_NEAREST            0x2600
#define P_GL_LINEAR             0x2601
#define P_GL_RGB                0x1907
#define P_GL_RGB8               0x8051
#define P_GL_RGBA               0x1908
#define P_GL_UNSIGNED_BYTE      0x1401
#define P_GL_COLOR_INDEX        0x1900
#define P_GL_COLOR_INDEX8       0x80E5
#define P_GL_SHARED_PALETTE     0x81FB   /* GL_SHARED_TEXTURE_PALETTE_EXT */

typedef int (WINAPI *PFN_CHOOSE)(HDC, const PIXELFORMATDESCRIPTOR *);
typedef BOOL (WINAPI *PFN_SETPF)(HDC, int, const PIXELFORMATDESCRIPTOR *);
typedef HGLRC (WINAPI *PFN_CREATE)(HDC);
typedef BOOL (WINAPI *PFN_MAKECUR)(HDC, HGLRC);
typedef BOOL (WINAPI *PFN_DELETE)(HGLRC);
typedef void (__cdecl *PFN_REPORT)(unsigned long long *, unsigned long long *, unsigned long *,
                                   unsigned long *, unsigned long *);

#define GLF(ret, name, args) typedef ret (WINAPI *PFN_##name) args; static PFN_##name p_##name;
GLF(void, glViewport, (int, int, int, int))
GLF(void, glMatrixMode, (GLenum_))
GLF(void, glLoadIdentity, (void))
GLF(void, glFrustum, (double, double, double, double, double, double))
GLF(void, glEnable, (GLenum_))
GLF(void, glDisable, (GLenum_))
GLF(void, glDepthFunc, (GLenum_))
GLF(void, glColor4f, (float, float, float, float))
GLF(void, glClear, (unsigned))
GLF(void, glColorMask, (unsigned char, unsigned char, unsigned char, unsigned char))
GLF(void, glEnableClientState, (GLenum_))
GLF(void, glDisableClientState, (GLenum_))
GLF(void, glVertexPointer, (int, GLenum_, int, const void *))
GLF(void, glDrawElements, (GLenum_, int, GLenum_, const void *))
GLF(void, glFinish, (void))
GLF(const unsigned char *, glGetString, (GLenum_))
GLF(void, glActiveTextureARB, (GLenum_))
GLF(void, glClientActiveTextureARB, (GLenum_))
GLF(void, glMultiTexCoord3fARB, (GLenum_, float, float, float))
GLF(void, glGenTextures, (int, unsigned *))
GLF(void, glDeleteTextures, (int, const unsigned *))
GLF(void, glBindTexture, (GLenum_, unsigned))
GLF(void, glTexImage2D, (GLenum_, int, int, int, int, int, GLenum_, GLenum_, const void *))
GLF(void, glTexParameteri, (GLenum_, GLenum_, int))
GLF(void, glTexEnvi, (GLenum_, GLenum_, int))
GLF(void, glTexCoordPointer, (int, GLenum_, int, const void *))
GLF(void, glColorTableEXT, (GLenum_, GLenum_, int, GLenum_, GLenum_, const void *))

static HMODULE icd;
static PFN_REPORT report;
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

/* the surface: NX x NY vertices, position + unit 0's st */
#define NX 16
#define NY 12
#define NV (NX * NY)
#define NI (6 * (NX - 1) * (NY - 1))
struct vert { float xyz[3], st[2]; };
static struct vert grid[NV];
static unsigned idx[NI];
static float lv[NV][3];                  /* unit 1: the per-vertex light vectors */

/* textures: DOOM 3's normal palette (Image_init.cpp SetNormalPalette, RGB),
 * a second palette (x and y swapped), two paletted normal maps, a plain
 * paletted texture, three cubes */
static unsigned char pal_d3[256 * 3], pal_b[256 * 3], nidx[16 * 16], pidx[8 * 8];
static unsigned tex_n1, tex_n2, tex_plain, cube_norm, cube_const, cube_any;

static unsigned long rs = 2463534242u;
static float frand(void)                 /* [-1, 1), deterministic */
{
   rs ^= rs << 13; rs ^= rs >> 17; rs ^= rs << 5;
   return (float) ((rs >> 8) & 0xffff) / 32768.0f - 1.0f;
}

static void build(void)
{
   int i, j, n = 0, c2o[16];
   for (j = 0; j < NY; j++)
      for (i = 0; i < NX; i++) {
         struct vert *v = &grid[j * NX + i];
         v->xyz[0] = (i - 7.5f) * 0.4f;
         v->xyz[1] = (j - 5.5f) * 0.4f;
         v->xyz[2] = -6.0f + 0.2f * (float) sin(i * 0.7) * (float) cos(j * 0.9);
         v->st[0] = i / (float) (NX - 1);
         v->st[1] = j / (float) (NY - 1);
      }
   for (j = 0; j < NY - 1; j++)
      for (i = 0; i < NX - 1; i++) {
         unsigned v00 = j * NX + i, v10 = v00 + 1, v01 = v00 + NX, v11 = v01 + 1;
         idx[n++] = v00; idx[n++] = v10; idx[n++] = v11;
         idx[n++] = v00; idx[n++] = v11; idx[n++] = v01;
      }
   for (i = 0; i < 8; i++) {
      double f = (i + 1) / 8.5, y = 1.0 - sqrt(1.0 - f * f);
      c2o[7 - i] = 127 - (int) (y * 127 + 0.5);
      c2o[8 + i] = 128 + (int) (y * 127 + 0.5);
   }
   for (i = 0; i < 16; i++)
      for (j = 0; j < 16; j++) {
         double v0 = (c2o[i] - 127.5) / 128, v1 = (c2o[j] - 127.5) / 128;
         double t = 1.0 - (v0 * v0 + v1 * v1), v2 = sqrt(t < 0 ? 0 : t);
         unsigned char *p = &pal_d3[3 * (i * 16 + j)], *q = &pal_b[3 * (i * 16 + j)];
         p[0] = (unsigned char) (128 + floor(127 * v0 + 0.5));
         p[1] = (unsigned char) (128 + floor(127 * v1));
         p[2] = (unsigned char) (128 + floor(127 * v2));
         q[0] = p[1]; q[1] = p[0]; q[2] = p[2];
      }
   pal_d3[3 * 255] = pal_d3[3 * 255 + 1] = pal_d3[3 * 255 + 2] = 128;
   pal_b[3 * 255] = pal_b[3 * 255 + 1] = pal_b[3 * 255 + 2] = 128;
   for (i = 0; i < 16 * 16; i++)
      nidx[i] = (unsigned char) ((i * 13 + 7) & 0xff);
   for (i = 0; i < 8 * 8; i++)
      pidx[i] = (unsigned char) ((i * 29) & 0xff);
}

/* coherent: a distant light - every vector near dir (a small spread, so the
 * per-vertex term varies but the mean stays long) */
static void light_coherent(float x, float y, float z)
{
   int k;
   for (k = 0; k < NV; k++) {
      lv[k][0] = x + 0.04f * (float) sin(k * 0.37);
      lv[k][1] = y + 0.04f * (float) cos(k * 0.23);
      lv[k][2] = z + 0.03f * (float) sin(k * 0.11);
   }
}
/* incoherent: unit vectors all over the sphere (a skinned model's light
 * vectors, each in its own tangent frame): their mean is short (the flat
 * palette) and points somewhere new each time */
static void light_incoherent(void)
{
   int k;
   for (k = 0; k < NV; k++) {
      float x, y, z, l;
      do {
         x = frand(); y = frand(); z = frand();
         l = x * x + y * y + z * z;
      } while (l < 0.05f || l > 1.0f);
      l = (float) sqrt(l);
      lv[k][0] = x / l; lv[k][1] = y / l; lv[k][2] = z / l;
   }
}

static void tex_paletted(unsigned *t, int w, int h, const unsigned char *ix,
                         const unsigned char *own)
{
   p_glGenTextures(1, t);
   p_glBindTexture(P_GL_TEXTURE_2D, *t);
   p_glTexParameteri(P_GL_TEXTURE_2D, P_GL_TEXTURE_MIN_FILTER, P_GL_NEAREST);
   p_glTexParameteri(P_GL_TEXTURE_2D, P_GL_TEXTURE_MAG_FILTER, P_GL_NEAREST);
   if (own)
      p_glColorTableEXT(P_GL_TEXTURE_2D, P_GL_RGB, 256, P_GL_RGB, P_GL_UNSIGNED_BYTE, own);
   p_glTexImage2D(P_GL_TEXTURE_2D, 0, P_GL_COLOR_INDEX8, w, h, 0, P_GL_COLOR_INDEX,
                  P_GL_UNSIGNED_BYTE, ix);
}

/* kind 0: DOOM 3's normalisation cube (32 x 32 GL_RGB8 a face, 128 + 127 x
 * the unit direction through each texel centre); 1: one colour on every face
 * (DOOM 3's ambient cube; 4 x 4 here - a 2 x 2 GL_RGB face has 6-byte rows,
 * which GL's default 4-byte unpack alignment reads padded: the first run of
 * this probe stored a cube that was not one colour); 2: a cube the ICD
 * cannot classify. Every row is a multiple of 4 bytes. */
static void tex_cube(unsigned *t, int kind)
{
   static unsigned char face[32 * 32 * 3];
   int f, x, y, n = kind == 0 ? 32 : kind == 1 ? 4 : 8;
   p_glGenTextures(1, t);
   p_glBindTexture(P_GL_TEXTURE_CUBE_MAP, *t);
   p_glTexParameteri(P_GL_TEXTURE_CUBE_MAP, P_GL_TEXTURE_MIN_FILTER, P_GL_LINEAR);
   p_glTexParameteri(P_GL_TEXTURE_CUBE_MAP, P_GL_TEXTURE_MAG_FILTER, P_GL_LINEAR);
   for (f = 0; f < 6; f++) {
      for (y = 0; y < n; y++)
         for (x = 0; x < n; x++) {
            unsigned char *p = &face[3 * (y * n + x)];
            if (kind == 0) {
               double s = (x + 0.5) / 16.0 - 1.0, tt = (y + 0.5) / 16.0 - 1.0, v[3], l;
               int c;
               switch (f) {   /* ARB_texture_cube_map table 3.21 inverted */
               case 0: v[0] = 1;  v[1] = -tt; v[2] = -s; break;
               case 1: v[0] = -1; v[1] = -tt; v[2] = s;  break;
               case 2: v[0] = s;  v[1] = 1;   v[2] = tt; break;
               case 3: v[0] = s;  v[1] = -1;  v[2] = -tt; break;
               case 4: v[0] = s;  v[1] = -tt; v[2] = 1;  break;
               default: v[0] = -s; v[1] = -tt; v[2] = -1; break;
               }
               l = sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2]);
               for (c = 0; c < 3; c++)
                  p[c] = (unsigned char) (128.0 + 127.0 * v[c] / l);
            }
            else if (kind == 1) {
               p[0] = 150; p[1] = 170; p[2] = 240;
            }
            else {
               p[0] = (unsigned char) (x * 31 + f * 40);
               p[1] = (unsigned char) (200 - y * 23);
               p[2] = (unsigned char) (90 + f * 27 + x * y);
            }
         }
      p_glTexImage2D(P_GL_CUBE_POSITIVE_X + f, 0, P_GL_RGB8, n, n, 0, P_GL_RGB,
                     P_GL_UNSIGNED_BYTE, face);
   }
}

/* unit 0: a 2D texture over the grid's st; unit 1: the cube under DOT3 over
 * the light vectors (size components of lv), or off */
static void units(unsigned t0, unsigned cube, int lsize)
{
   p_glActiveTextureARB(P_GL_TEXTURE0);
   p_glClientActiveTextureARB(P_GL_TEXTURE0);
   p_glBindTexture(P_GL_TEXTURE_2D, t0);
   p_glEnable(P_GL_TEXTURE_2D);
   p_glTexEnvi(P_GL_TEXTURE_ENV, P_GL_TEXTURE_ENV_MODE, P_GL_MODULATE);
   p_glEnableClientState(P_GL_TEXTURE_COORD_ARRAY);
   p_glTexCoordPointer(2, P_GL_FLOAT, sizeof(struct vert), grid[0].st);
   p_glActiveTextureARB(P_GL_TEXTURE1);
   p_glClientActiveTextureARB(P_GL_TEXTURE1);
   if (cube) {
      p_glBindTexture(P_GL_TEXTURE_CUBE_MAP, cube);
      p_glEnable(P_GL_TEXTURE_CUBE_MAP);
      p_glTexEnvi(P_GL_TEXTURE_ENV, P_GL_TEXTURE_ENV_MODE, P_GL_COMBINE);
      p_glTexEnvi(P_GL_TEXTURE_ENV, P_GL_COMBINE_RGB, P_GL_DOT3_RGBA);
      p_glTexEnvi(P_GL_TEXTURE_ENV, P_GL_SOURCE0_RGB, P_GL_TEXTURE);
      p_glTexEnvi(P_GL_TEXTURE_ENV, P_GL_OPERAND0_RGB, P_GL_SRC_COLOR);
      p_glTexEnvi(P_GL_TEXTURE_ENV, P_GL_SOURCE1_RGB, P_GL_PREVIOUS);
      p_glTexEnvi(P_GL_TEXTURE_ENV, P_GL_OPERAND1_RGB, P_GL_SRC_COLOR);
      p_glTexEnvi(P_GL_TEXTURE_ENV, P_GL_RGB_SCALE, 1);
      if (lsize) {
         p_glEnableClientState(P_GL_TEXTURE_COORD_ARRAY);
         p_glTexCoordPointer(lsize, P_GL_FLOAT, 3 * sizeof(float), lv);
      }
      else   /* the current texture coordinate: a stride-0 vector in Mesa */
         p_glDisableClientState(P_GL_TEXTURE_COORD_ARRAY);
   }
   else {
      p_glDisable(P_GL_TEXTURE_CUBE_MAP);
      p_glDisableClientState(P_GL_TEXTURE_COORD_ARRAY);
   }
   p_glActiveTextureARB(P_GL_TEXTURE0);
   p_glClientActiveTextureARB(P_GL_TEXTURE0);
}

static void draw(void)
{
   p_glDrawElements(P_GL_TRIANGLES, NI, P_GL_UNSIGNED_INT, idx);
}

static int stepno;
static void step(const char *name)
{
   unsigned long long vh, th;
   unsigned long nv, nc, dl;
   p_glFinish();
   report(&vh, &th, &nv, &nc, &dl);
   printf("STEP %02d %-26s vh=%016llx th=%016llx verts=%lu calls=%lu dl=%lu\n", ++stepno, name,
          vh, th, nv, nc, dl);
   fflush(stdout);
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
   int n, k;
   unsigned junk;
   const char *e1 = getenv("RETROGL_DOT3PAL"), *e2 = getenv("RETROGL_DOT3");

   if (argc < 2) {
      fprintf(stderr, "usage: %s icd.dll\n", argv[0]);
      return 2;
   }
   build();
   icd = LoadLibraryA(argv[1]);
   if (!icd) {
      printf("RESULT {\"error\":\"LoadLibrary %lu\"}\n", GetLastError());
      return 1;
   }
   rec = GetModuleHandleA("glide3x.dll");
   report = rec ? (PFN_REPORT) GetProcAddress(rec, "palrec_report") : NULL;
   if (!report) {
      printf("RESULT {\"error\":\"the recording glide3x.dll (glide3pal) is not the one loaded\"}\n");
      return 1;
   }
   choose = (PFN_CHOOSE) need("wglChoosePixelFormat");
   setpf = (PFN_SETPF) need("wglSetPixelFormat");
   create = (PFN_CREATE) need("wglCreateContext");
   makecur = (PFN_MAKECUR) need("wglMakeCurrent");
   del = (PFN_DELETE) need("wglDeleteContext");
   LOAD(glViewport); LOAD(glMatrixMode); LOAD(glLoadIdentity); LOAD(glFrustum);
   LOAD(glEnable); LOAD(glDisable); LOAD(glDepthFunc); LOAD(glColor4f); LOAD(glClear);
   LOAD(glColorMask);
   LOAD(glEnableClientState); LOAD(glDisableClientState); LOAD(glVertexPointer);
   LOAD(glDrawElements); LOAD(glFinish); LOAD(glGetString); LOAD(glActiveTextureARB);
   LOAD(glClientActiveTextureARB); LOAD(glMultiTexCoord3fARB); LOAD(glGenTextures);
   LOAD(glDeleteTextures); LOAD(glBindTexture); LOAD(glTexImage2D); LOAD(glTexParameteri);
   LOAD(glTexEnvi); LOAD(glTexCoordPointer); LOAD(glColorTableEXT);
   if (failed)
      return 1;

   memset(&wc, 0, sizeof(wc));
   wc.lpfnWndProc = DefWindowProcA;
   wc.hInstance = GetModuleHandleA(NULL);
   wc.lpszClassName = "d3pal";
   RegisterClassA(&wc);
   w = CreateWindowA("d3pal", "d3pal", WS_OVERLAPPEDWINDOW | WS_VISIBLE, 0, 0, 640, 480,
                     NULL, NULL, wc.hInstance, NULL);
   dc = GetDC(w);
   memset(&pfd, 0, sizeof(pfd));
   pfd.nSize = sizeof(pfd);
   pfd.nVersion = 1;
   pfd.dwFlags = PFD_DRAW_TO_WINDOW | PFD_SUPPORT_OPENGL | PFD_DOUBLEBUFFER;
   pfd.iPixelType = PFD_TYPE_RGBA;
   pfd.cColorBits = 32;                      /* DOOM 3: 32-bit, Z24 S8 */
   pfd.cDepthBits = 24;
   pfd.cStencilBits = 8;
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
   printf("ICD %s | %s | RETROGL_DOT3PAL=%s RETROGL_DOT3=%s\n",
          (const char *) p_glGetString(P_GL_VERSION), (const char *) p_glGetString(P_GL_RENDERER),
          e1 ? e1 : "(unset)", e2 ? e2 : "(unset)");
   {
      /* refuse to report draws that never took the DOT3 palette path */
      static const char *const ext_need[] = { "GL_ARB_texture_cube_map", "GL_ARB_texture_env_dot3",
                                               "GL_ARB_texture_env_combine",
                                               "GL_EXT_paletted_texture",
                                               "GL_EXT_shared_texture_palette", 0 };
      const char *ext = (const char *) p_glGetString(P_GL_EXTENSIONS);
      for (k = 0; ext_need[k]; k++)
         if (!ext || !strstr(ext, ext_need[k])) {
            printf("RESULT {\"error\":\"%s is not advertised (RETROGL_EMULATE=all?)\"}\n",
                   ext_need[k]);
            return 1;
         }
   }

   p_glViewport(0, 0, 640, 480);
   p_glMatrixMode(P_GL_PROJECTION);
   p_glLoadIdentity();
   p_glFrustum(-1.0, 1.0, -0.75, 0.75, 1.0, 100.0);
   p_glMatrixMode(P_GL_MODELVIEW);
   p_glLoadIdentity();
   p_glEnable(P_GL_DEPTH_TEST);
   p_glDepthFunc(P_GL_LEQUAL);
   p_glClear(P_GL_COLOR_BUFFER_BIT | P_GL_DEPTH_BUFFER_BIT);
   p_glColor4f(1.0f, 1.0f, 1.0f, 0.75f);
   /* [0.1.94 integration] DOOM 3's bump pass writes ALPHA only (its ARB path's
    * GLS_COLORMASK): since the auditfix group (fxdoom3.h fxd3_state_served) the
    * vertex mode draws a DOT3 state only with no R, G or B written - the palette
    * holds half a ratio that only the alpha combine doubles - and drops any
    * other. With RGB writes on, every vertex-mode draw of this probe was dropped */
   p_glColorMask(0, 0, 0, 1);
   p_glEnableClientState(P_GL_VERTEX_ARRAY);
   p_glVertexPointer(3, P_GL_FLOAT, sizeof(struct vert), grid[0].xyz);

   /* DOOM 3 at init: one shared palette for every normal map */
   p_glColorTableEXT(P_GL_SHARED_PALETTE, P_GL_RGB, 256, P_GL_RGB, P_GL_UNSIGNED_BYTE, pal_d3);
   p_glEnable(P_GL_SHARED_PALETTE);
   tex_paletted(&tex_n1, 16, 16, nidx, NULL);
   tex_paletted(&tex_plain, 8, 8, pidx, NULL);
   tex_cube(&cube_norm, 0);
   tex_cube(&cube_const, 1);
   tex_cube(&cube_any, 2);
   step("setup");

   units(tex_n1, cube_norm, 3);
   light_coherent(0.3f, 0.4f, 0.85f); draw();
   step("coherent L1");
   draw();
   step("coherent L1 again");
   light_coherent(-0.5f, 0.2f, 0.8f); draw();
   light_coherent(0.1f, -0.6f, 0.75f); draw();
   light_coherent(0.3f, 0.4f, 0.85f); draw();
   step("coherent L2 L3 L1");
   for (k = 0; k < 5; k++) {
      light_incoherent(); draw();
   }
   step("incoherent x5 (flat)");
   light_coherent(-0.5f, 0.2f, 0.8f); draw();
   light_incoherent(); draw();
   light_coherent(-0.5f, 0.2f, 0.8f); draw();
   step("coherent flat coherent");
   units(tex_plain, 0, 0); draw();         /* an ordinary paletted draw: the real table back */
   units(tex_n1, cube_norm, 3); draw();
   step("plain paletted between");
   units(tex_n1, cube_const, 3);
   light_coherent(0.3f, 0.4f, 0.85f); draw();
   light_coherent(0.7f, -0.1f, 0.6f); draw();
   step("ambient cube x2");
   units(tex_n1, cube_any, 3);
   light_coherent(0.3f, 0.4f, 0.85f); draw();
   light_incoherent(); draw();
   step("unrecognised cube");
   units(tex_n1, cube_norm, 2);
   light_coherent(0.3f, 0.4f, 0.85f); draw();
   step("2-component light");
   units(tex_n1, cube_norm, 3);
   light_coherent(0.1f, -0.6f, 0.75f); draw();
   p_glGenTextures(1, &junk);              /* an unrelated texture made and deleted */
   p_glBindTexture(P_GL_TEXTURE_2D, junk);
   p_glTexImage2D(P_GL_TEXTURE_2D, 0, P_GL_COLOR_INDEX8, 8, 8, 0, P_GL_COLOR_INDEX,
                  P_GL_UNSIGNED_BYTE, pidx);
   p_glDeleteTextures(1, &junk);
   units(tex_n1, cube_norm, 3); draw();
   step("texture deleted between");

   /* the two cases 0.1.94 fixed: the 0.1.93 r10 release differs here */
   units(tex_n1, cube_norm, 0);            /* unit 1's array off: one light for the draw */
   p_glMultiTexCoord3fARB(P_GL_TEXTURE1, 0.7f, -0.1f, 0.6f);
   draw();
   step("!constant light (stride 0)");
   p_glDisable(P_GL_SHARED_PALETTE);       /* the map's own palette */
   tex_paletted(&tex_n2, 16, 16, nidx, pal_d3);
   units(tex_n2, cube_norm, 3);
   light_coherent(0.3f, 0.4f, 0.85f); draw();
   step("own palette");
   p_glBindTexture(P_GL_TEXTURE_2D, tex_n2);
   p_glColorTableEXT(P_GL_TEXTURE_2D, P_GL_RGB, 256, P_GL_RGB, P_GL_UNSIGNED_BYTE, pal_b);
   draw();                                 /* the same light texel, other normals */
   step("!own palette rewritten");

   makecur(NULL, NULL);
   del(ctx);
   ReleaseDC(w, dc);
   DestroyWindow(w);
   printf("DONE %d steps\n", stepno);
   return 0;
}
