/* tnlreuse_probe.c - drive our OpenGL ICD (LoadLibrary'd by path, so Windows'
 * opengl32 is not involved) over a RECORDING fake glide3x (tools/
 * glide3rec_gen.py) through draws shaped like DOOM 3's - a depth fill and two
 * or three passes over the same vertex-buffer range - and through every input
 * that must stop ICD 0.1.94's RETROGL_TNL_REUSE from reusing a draw's
 * transformed positions: a matrix, a glBufferSubData / glBufferData / mapped
 * write, client memory, a user clip plane, the depth range, locked arrays, an
 * immediate-mode draw between, everything clipped away, w = 0 shadow-volume
 * vertices through the clipper, 16-bit indices, eye-space lighting.
 *
 * After each step it prints the recorder's running hash of every vertex the
 * ICD sent to Glide (the bytes the vertex layout enables):
 *
 *   STEP <n> <name> hash=<16 hex> verts=<n> calls=<n>
 *
 * Run once with RETROGL_TNL_REUSE unset and once with it =1: every line must
 * be the same (tools/tnlreuse_wine.sh). The expected reuse counts are in
 * EXPECT lines, checked against the ICD's own totals in C:\retrogl.log.
 *
 *   tnlreuse_probe.exe <icd.dll>
 *
 * Public Win32 / WGL / OpenGL 1.2 + ARB_vertex_buffer_object +
 * EXT_compiled_vertex_array names only. */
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

typedef int (WINAPI *PFN_CHOOSE)(HDC, const PIXELFORMATDESCRIPTOR *);
typedef BOOL (WINAPI *PFN_SETPF)(HDC, int, const PIXELFORMATDESCRIPTOR *);
typedef HGLRC (WINAPI *PFN_CREATE)(HDC);
typedef BOOL (WINAPI *PFN_MAKECUR)(HDC, HGLRC);
typedef BOOL (WINAPI *PFN_DELETE)(HGLRC);
typedef void (__cdecl *PFN_REPORT)(unsigned long long *, unsigned long *, unsigned long *);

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
   printf("STEP %02d %-22s hash=%016llx verts=%lu calls=%lu\n", ++stepno, name, h, nv, nc);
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
   const char *env = getenv("RETROGL_TNL_REUSE");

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
   report = rec ? (PFN_REPORT) GetProcAddress(rec, "stubrec_report") : NULL;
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
   pfd.cColorBits = 16;
   pfd.cDepthBits = 16;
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
   printf("ICD %s | %s | RETROGL_TNL_REUSE=%s\n", (const char *) p_glGetString(P_GL_VERSION),
          (const char *) p_glGetString(P_GL_RENDERER), env ? env : "(unset)");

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
   begin_step(1); color(0); DRAW(full, nfull); step("fill");
   /* 2-4: a surface's passes - only the colour and the blend change */
   begin_step(2); p_glDepthMask(0); p_glEnable(P_GL_BLEND);
   for (k = 0; k < 3; k++) { color(k); p_glBlendFunc(k ? P_GL_ONE : P_GL_ZERO, P_GL_ONE); DRAW(sparse, nsparse); }
   step("3 passes gathered");
   begin_step(3);
   for (k = 0; k < 3; k++) { color(k + 3); DRAW(dense, ndense); }
   step("3 passes rebased");
   begin_step(4);
   for (k = 0; k < 2; k++) { color(k + 6); DRAW(full, nfull); }
   step("2 passes range");
   /* 5: a matrix between two passes */
   begin_step(5); DRAW(sparse, nsparse); p_glRotatef(1.0f, 0.0f, 1.0f, 0.0f);
   DRAW(sparse, nsparse); DRAW(sparse, nsparse); step("matrix between");
   /* 6: the positions rewritten between two passes */
   begin_step(6); DRAW(sparse, nsparse);
   for (k = 0; k < NV; k++) grid[k].xyz[2] -= 0.05f;
   p_glBindBufferARB(P_GL_ARRAY_BUFFER, vbo);
   p_glBufferSubDataARB(P_GL_ARRAY_BUFFER, 0, sizeof(grid), grid);
   DRAW(sparse, nsparse); DRAW(sparse, nsparse); step("subdata between");
   /* 7: the buffer re-specified with the same bytes */
   begin_step(7); DRAW(sparse, nsparse);
   p_glBufferDataARB(P_GL_ARRAY_BUFFER, sizeof(grid), grid, P_GL_STATIC_DRAW);
   use_grid_vbo(); DRAW(sparse, nsparse); step("bufferdata between");
   /* 8: client memory is never keyed */
   begin_step(8); p_glBindBufferARB(P_GL_ARRAY_BUFFER, 0);
   p_glVertexPointer(3, P_GL_FLOAT, sizeof(struct vert), grid);
   DRAW(dense, ndense); DRAW(dense, ndense); use_grid_vbo(); step("client memory");
   /* 9-10: glDrawArrays (one chunk) and glDrawRangeElements */
   begin_step(9); p_glDrawArrays(P_GL_TRIANGLES, 0, 192); p_glDrawArrays(P_GL_TRIANGLES, 0, 192);
   step("drawarrays");
   begin_step(10);
   p_glDrawRangeElements(P_GL_TRIANGLES, 0, NV - 1, nfull, P_GL_UNSIGNED_INT, full);
   p_glDrawRangeElements(P_GL_TRIANGLES, 0, NV - 1, nfull, P_GL_UNSIGNED_INT, full);
   step("drawrangeelements");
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
   step("clip plane");
   /* 12: the depth range between two passes */
   begin_step(12); DRAW(sparse, nsparse); p_glDepthRange(0.0, 0.5);
   DRAW(sparse, nsparse); DRAW(sparse, nsparse); p_glDepthRange(0.0, 1.0); step("depth range");
   /* 13: locked arrays - Mesa's own replay, never keyed */
   begin_step(13); p_glLockArraysEXT(0, NV); DRAW(full, nfull); DRAW(full, nfull);
   p_glUnlockArraysEXT(); step("locked arrays");
   /* 14: an immediate-mode draw between two passes */
   begin_step(14); DRAW(sparse, nsparse);
   p_glBegin(P_GL_TRIANGLES); p_glVertex3f(0, 0, -5); p_glVertex3f(1, 0, -5); p_glVertex3f(0, 1, -5);
   p_glEnd(); DRAW(sparse, nsparse); step("immediate between");
   /* 15: everything behind the eye (all clipped) */
   begin_step(15); p_glTranslatef(0.0f, 0.0f, 50.0f); DRAW(sparse, nsparse); DRAW(sparse, nsparse);
   step("all clipped");
   /* 16: w = 0 extrusions through the clipper (a shadow volume) */
   begin_step(16); p_glBindBufferARB(P_GL_ARRAY_BUFFER, vbo4);
   p_glVertexPointer(4, P_GL_FLOAT, 16, (const void *) 0);
   p_glDrawElements(P_GL_TRIANGLES, 6 * NR, P_GL_UNSIGNED_INT, volidx);
   p_glDrawElements(P_GL_TRIANGLES, 6 * NR, P_GL_UNSIGNED_INT, volidx);
   use_grid_vbo(); step("w=0 volume clipped");
   /* 17: 16-bit indices */
   begin_step(17);
   p_glDrawElements(P_GL_TRIANGLES, nsparse, P_GL_UNSIGNED_SHORT, sparse16);
   p_glDrawElements(P_GL_TRIANGLES, nsparse, P_GL_UNSIGNED_SHORT, sparse16);
   step("ushort indices");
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
   step("lighting eye coords");
   /* 19: a write through a mapped buffer between two passes */
   begin_step(19); DRAW(sparse, nsparse);
   {
      struct vert *m = (struct vert *) p_glMapBufferARB(P_GL_ARRAY_BUFFER, P_GL_WRITE_ONLY);
      if (m)
         for (k = 0; k < NV; k++) m[k].xyz[0] += 0.03f;
      p_glUnmapBufferARB(P_GL_ARRAY_BUFFER);
   }
   DRAW(sparse, nsparse); DRAW(sparse, nsparse); step("mapped write between");
   /* 20: one entry: a, b, a */
   begin_step(20); DRAW(sparse, nsparse); DRAW(dense, ndense); DRAW(sparse, nsparse);
   step("a b a");

   /* the ICD's totals line for this run is written at context destruction;
    * with the switch on these are the counts it must report */
   printf("EXPECT keyed=44 reused=16 transformed=28 client=2 other=0\n");
   makecur(NULL, NULL);
   del(ctx);
   ReleaseDC(w, dc);
   DestroyWindow(w);
   return 0;
}
