/* nv10_probe.c - drive our OpenGL ICD (LoadLibrary'd by path, so Windows'
 * opengl32 is not involved) over a RECORDING fake glide3x (tools/
 * glide3rec_gen.py) for ICD 0.1.107-nv10's stage S1 (fork retro3dfx-gl,
 * branch retro3dfx-0107-nv10): GL_NV_register_combiners, advertised under
 * RETROGL_NV10 in RETROGL_EMULATE's scope with cube maps and DOT3, where S1
 * has no classifier yet - a draw under combiners that writes no R, G or B is
 * drawn untextured with source alpha 0, any other is dropped
 * (voodoo-cleanroom/docs/research/doom3-v5/impl-nv10-design.md, 5.5 and 7).
 *
 *   nv10_probe.exe <icd.dll> [--nv]
 *
 * Without --nv it calls no GL_NV_register_combiners entry point at all: in
 * ICD 0.1.105, and in this build with RETROGL_NV10 unset, those dispatch
 * slots are Mesa's argument-less no-op, and a stdcall caller that pushes
 * arguments to it is left with a wrong stack. --nv is passed only where the
 * switch names a mode (the entry points are installed). Every run:
 *
 *   ICD <GL_VERSION> | <GL_RENDERER> | RETROGL_NV10=<value> | <--nv|plain>
 *   EXTSTR <GL_EXTENSIONS, verbatim>
 *   NVEXT <0|1>                 GL_NV_register_combiners is a whole token
 *   PROC <name> wgl=<0|1> drv=<0|1> export=<0|1> same=<0|1>   x13
 *   PROCS <n>/13                the names wglGetProcAddress resolves
 *   SAFE ...                    REGISTER_COMBINERS_NV through glEnable,
 *                               glDisable, glIsEnabled and the four Get forms
 *                               (GL 1.1 entry points: safe in every build)
 *   STEP <nn> <name> hash=<16 hex> verts=<n> calls=<n> state=<16 hex> draws=<n>
 *   ERR <phase> <hex>           glGetError at the end of a phase
 *
 * Phase A (every run): draws with no combiner call - DOOM 3's ARB-path shapes
 * (falloff into alpha, DOT3 on an unpaletted and a paletted normal map, the
 * diffuse pass, a cube draw that is dropped, a two-sided stencil volume) and
 * plain ones; a step whose extension is not advertised prints "n/a".
 *
 * With --nv, where GL_NV_register_combiners is advertised, phase B replays
 * DOOM 3's NV10 passes of the design's section 2 (A, P1-P5, the three
 * vertex-colour variants of P3, the translucent list) with their GL state,
 * one draw each, between glEnable/glDisable(GL_REGISTER_COMBINERS_NV), and
 * prints SEQ <pass> err=<hex> for the calls before each draw; then a draw
 * that raises a software fallback under combiners (glDrawBuffer
 * GL_FRONT_AND_BACK) alpha-only and with RGB, one in feedback mode, the
 * seven setters in all their forms, the six getters, a set of spec errors,
 * Push/PopAttrib and display lists, each as CHECK <name> ok|FAIL <detail>.
 * Where it is NOT advertised, --nv calls each of the 13 once with valid
 * arguments: NVOFF <name> err=<hex> wrote=<0|1> (must be
 * GL_INVALID_OPERATION, nothing written).
 *
 * Public Win32 / WGL / OpenGL 1.2 + ARB_multitexture, ARB_texture_cube_map,
 * ARB_texture_env_combine/dot3, ARB_vertex_buffer_object,
 * EXT_paletted_texture, EXT_stencil_two_side, NV_register_combiners names
 * only. Our own code (MIT, as the ICD). */
#include <windows.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>

typedef unsigned int GLenum_;
#define P_GL_NO_ERROR           0
#define P_GL_INVALID_ENUM       0x0500
#define P_GL_INVALID_VALUE      0x0501
#define P_GL_INVALID_OPERATION  0x0502
#define P_GL_TRIANGLES          0x0004
#define P_GL_DEPTH_TEST         0x0B71
#define P_GL_BLEND              0x0BE2
#define P_GL_LEQUAL             0x0203
#define P_GL_EQUAL              0x0202
#define P_GL_LESS               0x0201
#define P_GL_ALWAYS             0x0207
#define P_GL_ONE                1
#define P_GL_ZERO               0
#define P_GL_NONE               0
#define P_GL_SRC_ALPHA          0x0302
#define P_GL_DST_ALPHA          0x0304
#define P_GL_MODELVIEW          0x1700
#define P_GL_PROJECTION         0x1701
#define P_GL_VERTEX_ARRAY       0x8074
#define P_GL_COLOR_ARRAY        0x8076
#define P_GL_TEXTURE_COORD_ARRAY 0x8078
#define P_GL_FLOAT              0x1406
#define P_GL_UNSIGNED_BYTE      0x1401
#define P_GL_UNSIGNED_INT       0x1405
#define P_GL_COLOR_BUFFER_BIT   0x4000
#define P_GL_DEPTH_BUFFER_BIT   0x0100
#define P_GL_STENCIL_BUFFER_BIT 0x0400
#define P_GL_ENABLE_BIT         0x00002000
#define P_GL_TEXTURE_BIT        0x00040000
#define P_GL_VERSION            0x1F02
#define P_GL_RENDERER           0x1F01
#define P_GL_EXTENSIONS         0x1F03
#define P_GL_ARRAY_BUFFER       0x8892
#define P_GL_STATIC_DRAW        0x88E4
#define P_GL_TEXTURE_2D         0x0DE1
#define P_GL_TEXTURE_CUBE_MAP   0x8513
#define P_GL_CUBE_POSITIVE_X    0x8515
#define P_GL_TEXTURE0           0x84C0
#define P_GL_TEXTURE1           0x84C1
#define P_GL_TEXTURE2           0x84C2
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
#define P_GL_TEXTURE_WRAP_S     0x2802
#define P_GL_TEXTURE_WRAP_T     0x2803
#define P_GL_CLAMP              0x2900
#define P_GL_LINEAR             0x2601
#define P_GL_RGBA               0x1908
#define P_GL_RGB                0x1907
#define P_GL_ALPHA              0x1906
#define P_GL_BLUE               0x1905
#define P_GL_FOG                0x0B60
#define P_GL_COLOR_INDEX        0x1900
#define P_GL_COLOR_INDEX8       0x80E5
#define P_GL_STENCIL_TEST       0x0B90
#define P_GL_STENCIL_TWO_SIDE   0x8910
#define P_GL_KEEP               0x1E00
#define P_GL_INCR_WRAP          0x8507
#define P_GL_DECR_WRAP          0x8508
#define P_GL_FRONT              0x0404
#define P_GL_BACK               0x0405
#define P_GL_FRONT_AND_BACK     0x0408
#define P_GL_CULL_FACE          0x0B44
#define P_GL_S                  0x2000
#define P_GL_T                  0x2001
#define P_GL_Q                  0x2003
#define P_GL_TEXTURE_GEN_MODE   0x2500
#define P_GL_OBJECT_LINEAR      0x2401
#define P_GL_OBJECT_PLANE       0x2501
#define P_GL_TEXTURE_GEN_S      0x0C60
#define P_GL_TEXTURE_GEN_T      0x0C61
#define P_GL_TEXTURE_GEN_Q      0x0C63
#define P_GL_FEEDBACK           0x1C01
#define P_GL_RENDER             0x1C00
#define P_GL_3D                 0x0601
#define P_GL_COMPILE            0x1300
#define P_GL_COMPILE_AND_EXECUTE 0x1301
/* GL_NV_register_combiners (the design's Appendix A) */
#define NV_REGISTER_COMBINERS   0x8522
#define NV_VARIABLE_A           0x8523
#define NV_VARIABLE_B           0x8524
#define NV_VARIABLE_C           0x8525
#define NV_VARIABLE_D           0x8526
#define NV_VARIABLE_E           0x8527
#define NV_VARIABLE_F           0x8528
#define NV_VARIABLE_G           0x8529
#define NV_CONSTANT_COLOR0      0x852A
#define NV_CONSTANT_COLOR1      0x852B
#define NV_PRIMARY_COLOR        0x852C
#define NV_SPARE0               0x852E
#define NV_SPARE1               0x852F
#define NV_DISCARD              0x8530
#define NV_E_TIMES_F            0x8531
#define NV_SPARE0_PLUS_SECONDARY 0x8532
#define NV_UNSIGNED_IDENTITY    0x8536
#define NV_UNSIGNED_INVERT      0x8537
#define NV_EXPAND_NORMAL        0x8538
#define NV_SCALE_BY_TWO         0x853E
#define NV_SCALE_BY_ONE_HALF    0x8540
#define NV_BIAS_BY_NEG_HALF     0x8541
#define NV_COMBINER_INPUT       0x8542
#define NV_COMBINER_MAPPING     0x8543
#define NV_COMBINER_USAGE       0x8544
#define NV_COMBINER_AB_DOT      0x8545
#define NV_COMBINER_CD_DOT      0x8546
#define NV_COMBINER_MUX_SUM     0x8547
#define NV_COMBINER_SCALE       0x8548
#define NV_COMBINER_BIAS        0x8549
#define NV_COMBINER_AB_OUTPUT   0x854A
#define NV_COMBINER_CD_OUTPUT   0x854B
#define NV_MAX_GENERAL          0x854D
#define NV_NUM_GENERAL          0x854E
#define NV_COLOR_SUM_CLAMP      0x854F
#define NV_COMBINER0            0x8550
#define NV_COMBINER1            0x8551
#define NV_COMBINER2            0x8552

typedef int (WINAPI *PFN_CHOOSE)(HDC, const PIXELFORMATDESCRIPTOR *);
typedef BOOL (WINAPI *PFN_SETPF)(HDC, int, const PIXELFORMATDESCRIPTOR *);
typedef HGLRC (WINAPI *PFN_CREATE)(HDC);
typedef BOOL (WINAPI *PFN_MAKECUR)(HDC, HGLRC);
typedef BOOL (WINAPI *PFN_DELETE)(HGLRC);
typedef PROC (WINAPI *PFN_GETPROC)(LPCSTR);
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
GLF(unsigned char, glIsEnabled, (GLenum_))
GLF(unsigned, glGetError, (void))
GLF(void, glGetIntegerv, (GLenum_, int *))
GLF(void, glGetFloatv, (GLenum_, float *))
GLF(void, glGetBooleanv, (GLenum_, unsigned char *))
GLF(void, glGetDoublev, (GLenum_, double *))
GLF(void, glDepthFunc, (GLenum_))
GLF(void, glDepthMask, (unsigned char))
GLF(void, glBlendFunc, (GLenum_, GLenum_))
GLF(void, glColor4f, (float, float, float, float))
GLF(void, glColorMask, (unsigned char, unsigned char, unsigned char, unsigned char))
GLF(void, glClear, (unsigned))
GLF(void, glDrawBuffer, (GLenum_))
GLF(void, glEnableClientState, (GLenum_))
GLF(void, glDisableClientState, (GLenum_))
GLF(void, glVertexPointer, (int, GLenum_, int, const void *))
GLF(void, glColorPointer, (int, GLenum_, int, const void *))
GLF(void, glTexCoordPointer, (int, GLenum_, int, const void *))
GLF(void, glDrawElements, (GLenum_, int, GLenum_, const void *))
GLF(void, glBegin, (GLenum_))
GLF(void, glEnd, (void))
GLF(void, glTexCoord2f, (float, float))
GLF(void, glFinish, (void))
GLF(const unsigned char *, glGetString, (GLenum_))
GLF(void, glGenBuffersARB, (int, unsigned *))
GLF(void, glBindBufferARB, (GLenum_, unsigned))
GLF(void, glBufferDataARB, (GLenum_, ptrdiff_t, const void *, GLenum_))
GLF(void, glActiveTextureARB, (GLenum_))
GLF(void, glClientActiveTextureARB, (GLenum_))
GLF(void, glGenTextures, (int, unsigned *))
GLF(void, glBindTexture, (GLenum_, unsigned))
GLF(void, glTexImage2D, (GLenum_, int, int, int, int, int, GLenum_, GLenum_, const void *))
GLF(void, glTexParameteri, (GLenum_, GLenum_, int))
GLF(void, glTexEnvi, (GLenum_, GLenum_, int))
GLF(void, glTexGeni, (GLenum_, GLenum_, int))
GLF(void, glTexGenfv, (GLenum_, GLenum_, const float *))
GLF(void, glColorTableEXT, (GLenum_, GLenum_, int, GLenum_, GLenum_, const void *))
GLF(void, glStencilFunc, (GLenum_, int, unsigned))
GLF(void, glStencilOp, (GLenum_, GLenum_, GLenum_))
GLF(void, glStencilMask, (unsigned))
GLF(void, glActiveStencilFaceEXT, (GLenum_))
GLF(void, glPushAttrib, (unsigned))
GLF(void, glPopAttrib, (void))
GLF(unsigned, glGenLists, (int))
GLF(void, glNewList, (unsigned, GLenum_))
GLF(void, glEndList, (void))
GLF(void, glCallList, (unsigned))
GLF(void, glFeedbackBuffer, (int, GLenum_, float *))
GLF(int, glRenderMode, (GLenum_))

/* the 13 entry points, never called without --nv */
typedef void (WINAPI *PFN_CPfv)(GLenum_, const float *);
typedef void (WINAPI *PFN_CPiv)(GLenum_, const int *);
typedef void (WINAPI *PFN_CPf)(GLenum_, float);
typedef void (WINAPI *PFN_CPi)(GLenum_, int);
typedef void (WINAPI *PFN_CIn)(GLenum_, GLenum_, GLenum_, GLenum_, GLenum_, GLenum_);
typedef void (WINAPI *PFN_COut)(GLenum_, GLenum_, GLenum_, GLenum_, GLenum_, GLenum_, GLenum_,
                                unsigned char, unsigned char, unsigned char);
typedef void (WINAPI *PFN_FIn)(GLenum_, GLenum_, GLenum_, GLenum_);
typedef void (WINAPI *PFN_GInfv)(GLenum_, GLenum_, GLenum_, GLenum_, float *);
typedef void (WINAPI *PFN_GIniv)(GLenum_, GLenum_, GLenum_, GLenum_, int *);
typedef void (WINAPI *PFN_GOutfv)(GLenum_, GLenum_, GLenum_, float *);
typedef void (WINAPI *PFN_GOutiv)(GLenum_, GLenum_, GLenum_, int *);
typedef void (WINAPI *PFN_GFinfv)(GLenum_, GLenum_, float *);
typedef void (WINAPI *PFN_GFiniv)(GLenum_, GLenum_, int *);
static PFN_CPfv nv_CPfv;
static PFN_CPiv nv_CPiv;
static PFN_CPf nv_CPf;
static PFN_CPi nv_CPi;
static PFN_CIn nv_CIn;
static PFN_COut nv_COut;
static PFN_FIn nv_FIn;
static PFN_GInfv nv_GInfv;
static PFN_GIniv nv_GIniv;
static PFN_GOutfv nv_GOutfv;
static PFN_GOutiv nv_GOutiv;
static PFN_GFinfv nv_GFinfv;
static PFN_GFiniv nv_GFiniv;
static const char *const nvname[13] = {
   "glCombinerParameterfvNV", "glCombinerParameterivNV", "glCombinerParameterfNV",
   "glCombinerParameteriNV", "glCombinerInputNV", "glCombinerOutputNV",
   "glFinalCombinerInputNV", "glGetCombinerInputParameterfvNV",
   "glGetCombinerInputParameterivNV", "glGetCombinerOutputParameterfvNV",
   "glGetCombinerOutputParameterivNV", "glGetFinalCombinerInputParameterfvNV",
   "glGetFinalCombinerInputParameterivNV" };

static HMODULE icd;
static PFN_REPORT report;
static PFN_STATE report_state;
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
static int nfull, nsparse, ndense;
#define NR 16
static float vol[2 * NR][4];
static unsigned volidx[6 * NR];
/* unit 1's arrays as DOOM 3 sends them: the light vector (3 floats, stride
 * 12, P2) and the half-angle vector (4 floats, GL stride 0 = packed, P4) */
static float lvec[NV][3], hvec[NV][4];
static unsigned char vcol[NV][4];
static unsigned char nmap[16 * 16 * 4], diff[16 * 16 * 4], cubef[8 * 8 * 4], fall[16 * 16 * 4],
                     light[16 * 16 * 4], nidx[16 * 16], npal[256 * 4];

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
         v->xyz[0] = (i - 11.5f) * 0.5f;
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
            quad(sparse, &nsparse, i, j);
         if (j >= 8 && j <= 10)
            quad(dense, &ndense, i, j);
      }
   for (k = 0; k < NR; k++) {
      float a = k * 6.2831853f / NR;
      vol[k][0] = 1.5f * (float) cos(a);
      vol[k][1] = 1.5f * (float) sin(a);
      vol[k][2] = -4.0f;
      vol[k][3] = 1.0f;
      vol[NR + k][0] = vol[k][0];
      vol[NR + k][1] = vol[k][1];
      vol[NR + k][2] = (k & 1) ? -3.0f : 4.0f;
      vol[NR + k][3] = 0.0f;
   }
   for (k = 0; k < NR; k++) {
      unsigned a = k, b = (k + 1) % NR, ea = NR + a, eb = NR + b;
      volidx[6 * k + 0] = a; volidx[6 * k + 1] = b; volidx[6 * k + 2] = eb;
      volidx[6 * k + 3] = a; volidx[6 * k + 4] = eb; volidx[6 * k + 5] = ea;
   }
   for (k = 0; k < NV; k++) {
      lvec[k][0] = 2.0f - grid[k].xyz[0];
      lvec[k][1] = 3.0f - grid[k].xyz[1];
      lvec[k][2] = 1.0f - grid[k].xyz[2];
      hvec[k][0] = 0.3f * lvec[k][0];
      hvec[k][1] = 0.3f * lvec[k][1];
      hvec[k][2] = 0.3f * lvec[k][2] + 1.0f;
      hvec[k][3] = 1.0f;
      vcol[k][0] = (unsigned char) (k * 7);
      vcol[k][1] = (unsigned char) (255 - k);
      vcol[k][2] = (unsigned char) (k * 3);
      vcol[k][3] = 255;
   }
   for (k = 0; k < 16 * 16; k++) {
      nmap[4 * k + 0] = (unsigned char) (128 + 40 * sin(k * 0.3));
      nmap[4 * k + 1] = (unsigned char) (128 + 40 * cos(k * 0.2));
      nmap[4 * k + 2] = 230;
      nmap[4 * k + 3] = 255;
      diff[4 * k + 0] = (unsigned char) (k & 0xff);
      diff[4 * k + 1] = (unsigned char) ((k * 3) & 0xff);
      diff[4 * k + 2] = (unsigned char) ((k * 7) & 0xff);
      diff[4 * k + 3] = 255;
      fall[4 * k + 0] = fall[4 * k + 1] = fall[4 * k + 2] = 255;
      fall[4 * k + 3] = (unsigned char) (255 - (k & 15) * 16);   /* the falloff ramp in alpha */
      light[4 * k + 0] = (unsigned char) (200 - (k & 15) * 8);
      light[4 * k + 1] = (unsigned char) (180 - (k >> 4) * 8);
      light[4 * k + 2] = 160;
      light[4 * k + 3] = 255;
      nidx[k] = (unsigned char) ((k * 13) & 0xff);
   }
   for (k = 0; k < 256; k++) {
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
}

#define DRAW(list, n) p_glDrawElements(P_GL_TRIANGLES, (n), P_GL_UNSIGNED_INT, (list))

static int stepno;
static unsigned long last_draws;
static void step(const char *name, int na)
{
   unsigned long long h, sh = 0;
   unsigned long nv, nc, nd = 0;
   p_glFinish();
   report(&h, &nv, &nc);
   if (report_state)
      report_state(&sh, &nd);
   printf("STEP %02d %s%s hash=%016llx verts=%lu calls=%lu state=%016llx draws=%lu\n",
          ++stepno, name, na ? " n/a" : "", h, nv, nc, sh, nd);
   fflush(stdout);
   last_draws = nd;
}

static void begin_step(int k)
{
   p_glMatrixMode(P_GL_MODELVIEW);
   p_glLoadIdentity();
   p_glTranslatef(0.01f * k, -0.007f * k, 0.0f);
   p_glRotatef(3.0f + k, 0.2f, 1.0f, 0.1f);
}

static void color(int k)
{
   p_glColor4f(0.1f * (k % 10), 0.5f, 1.0f - 0.05f * k, 0.25f + 0.05f * (k % 5));
}

static unsigned vbo, vbo4;
static void use_grid_vbo(void)
{
   p_glBindBufferARB(P_GL_ARRAY_BUFFER, vbo);
   p_glVertexPointer(3, P_GL_FLOAT, sizeof(struct vert), (const void *) 0);
}

static int has_ext(const char *ext, const char *name)
{
   size_t n = strlen(name);
   const char *p = ext;
   while (p && (p = strstr(p, name)) != NULL) {
      if ((p == ext || p[-1] == ' ') && (p[n] == ' ' || p[n] == 0))
         return 1;
      p += n;
   }
   return 0;
}

static unsigned tex_nmap, tex_npal, tex_diff, tex_cube, tex_fall, tex_light;

static void tex2d(unsigned *t, int fmt, int srcfmt, const void *pix, int clamp)
{
   p_glGenTextures(1, t);
   p_glBindTexture(P_GL_TEXTURE_2D, *t);
   p_glTexParameteri(P_GL_TEXTURE_2D, P_GL_TEXTURE_MIN_FILTER, P_GL_LINEAR);
   p_glTexParameteri(P_GL_TEXTURE_2D, P_GL_TEXTURE_MAG_FILTER, P_GL_LINEAR);
   if (clamp) {
      p_glTexParameteri(P_GL_TEXTURE_2D, P_GL_TEXTURE_WRAP_S, P_GL_CLAMP);
      p_glTexParameteri(P_GL_TEXTURE_2D, P_GL_TEXTURE_WRAP_T, P_GL_CLAMP);
   }
   if (fmt == P_GL_COLOR_INDEX8)
      p_glColorTableEXT(P_GL_TEXTURE_2D, P_GL_RGBA, 256, P_GL_RGBA, P_GL_UNSIGNED_BYTE, npal);
   p_glTexImage2D(P_GL_TEXTURE_2D, 0, fmt, 16, 16, 0, srcfmt, P_GL_UNSIGNED_BYTE, pix);
}

static void make_textures(int cube, int paletted)
{
   int f;
   tex2d(&tex_nmap, P_GL_RGBA, P_GL_RGBA, nmap, 0);
   tex2d(&tex_diff, P_GL_RGBA, P_GL_RGBA, diff, 0);
   tex2d(&tex_fall, P_GL_RGBA, P_GL_RGBA, fall, 1);      /* falloffs clamp */
   tex2d(&tex_light, P_GL_RGBA, P_GL_RGBA, light, 1);
   if (paletted)
      tex2d(&tex_npal, P_GL_COLOR_INDEX8, P_GL_COLOR_INDEX, nidx, 0);
   if (cube) {
      p_glGenTextures(1, &tex_cube);
      p_glBindTexture(P_GL_TEXTURE_CUBE_MAP, tex_cube);
      p_glTexParameteri(P_GL_TEXTURE_CUBE_MAP, P_GL_TEXTURE_MIN_FILTER, P_GL_LINEAR);
      p_glTexParameteri(P_GL_TEXTURE_CUBE_MAP, P_GL_TEXTURE_MAG_FILTER, P_GL_LINEAR);
      for (f = 0; f < 6; f++)
         p_glTexImage2D(P_GL_CUBE_POSITIVE_X + f, 0, P_GL_RGBA, 8, 8, 0, P_GL_RGBA,
                        P_GL_UNSIGNED_BYTE, cubef);
   }
}

/* an array in CLIENT memory: unbind the buffer for the pointer call (with a
 * buffer bound, the pointer is an offset into it) */
static void client_tc(int size, int stride, const void *tc)
{
   p_glBindBufferARB(P_GL_ARRAY_BUFFER, 0);
   p_glTexCoordPointer(size, P_GL_FLOAT, stride, tc);
   p_glBindBufferARB(P_GL_ARRAY_BUFFER, vbo);
}

static void client_colors(int on)
{
   if (on) {
      p_glBindBufferARB(P_GL_ARRAY_BUFFER, 0);
      p_glColorPointer(4, P_GL_UNSIGNED_BYTE, 0, vcol);
      p_glBindBufferARB(P_GL_ARRAY_BUFFER, vbo);
      p_glEnableClientState(P_GL_COLOR_ARRAY);
   }
   else
      p_glDisableClientState(P_GL_COLOR_ARRAY);
}

static void unit(int u)
{
   p_glActiveTextureARB(P_GL_TEXTURE0 + u);
   p_glClientActiveTextureARB(P_GL_TEXTURE0 + u);
}

/* a 2D texture on unit u with the grid's st (in the VBO, at offset 12) */
static void unit_2d_st(int u, unsigned t)
{
   unit(u);
   p_glBindTexture(P_GL_TEXTURE_2D, t);
   p_glEnable(P_GL_TEXTURE_2D);
   p_glTexEnvi(P_GL_TEXTURE_ENV, P_GL_TEXTURE_ENV_MODE, P_GL_MODULATE);
   p_glEnableClientState(P_GL_TEXTURE_COORD_ARRAY);
   p_glTexCoordPointer(2, P_GL_FLOAT, sizeof(struct vert), (const void *) (3 * sizeof(float)));
   unit(0);
}

/* object-linear texgen on unit u: S (and T, Q when stq), as DOOM 3's light
 * projection; the texcoord array off */
static void unit_2d_texgen(int u, unsigned t, int stq)
{
   static const float ps[4] = { 0.05f, 0.0f, 0.0f, 0.5f }, pt[4] = { 0.0f, 0.05f, 0.0f, 0.5f },
                      pq[4] = { 0.0f, 0.0f, 0.0f, 1.0f };
   unit(u);
   p_glBindTexture(P_GL_TEXTURE_2D, t);
   p_glEnable(P_GL_TEXTURE_2D);
   p_glTexEnvi(P_GL_TEXTURE_ENV, P_GL_TEXTURE_ENV_MODE, P_GL_MODULATE);
   p_glDisableClientState(P_GL_TEXTURE_COORD_ARRAY);
   p_glTexGeni(P_GL_S, P_GL_TEXTURE_GEN_MODE, P_GL_OBJECT_LINEAR);
   p_glTexGenfv(P_GL_S, P_GL_OBJECT_PLANE, ps);
   p_glEnable(P_GL_TEXTURE_GEN_S);
   if (stq) {
      p_glTexGeni(P_GL_T, P_GL_TEXTURE_GEN_MODE, P_GL_OBJECT_LINEAR);
      p_glTexGenfv(P_GL_T, P_GL_OBJECT_PLANE, pt);
      p_glEnable(P_GL_TEXTURE_GEN_T);
      p_glTexGeni(P_GL_Q, P_GL_TEXTURE_GEN_MODE, P_GL_OBJECT_LINEAR);
      p_glTexGenfv(P_GL_Q, P_GL_OBJECT_PLANE, pq);
      p_glEnable(P_GL_TEXTURE_GEN_Q);
   }
   unit(0);
}

/* the normalisation cube on unit u over a client-memory array */
static void unit_cube(int u, int size, int stride, const void *tc)
{
   unit(u);
   p_glBindTexture(P_GL_TEXTURE_CUBE_MAP, tex_cube);
   p_glEnable(P_GL_TEXTURE_CUBE_MAP);
   p_glTexEnvi(P_GL_TEXTURE_ENV, P_GL_TEXTURE_ENV_MODE, P_GL_MODULATE);
   p_glEnableClientState(P_GL_TEXTURE_COORD_ARRAY);
   client_tc(size, stride, tc);
   unit(0);
}

/* unit 1 as DOOM 3's ARB bump pass: DOT3_RGBA of the cube and PREVIOUS */
static void unit1_dot3(void)
{
   unit_cube(1, 3, 0, lvec);
   unit(1);
   p_glTexEnvi(P_GL_TEXTURE_ENV, P_GL_TEXTURE_ENV_MODE, P_GL_COMBINE);
   p_glTexEnvi(P_GL_TEXTURE_ENV, P_GL_COMBINE_RGB, P_GL_DOT3_RGBA);
   p_glTexEnvi(P_GL_TEXTURE_ENV, P_GL_SOURCE0_RGB, P_GL_TEXTURE);
   p_glTexEnvi(P_GL_TEXTURE_ENV, P_GL_OPERAND0_RGB, P_GL_SRC_COLOR);
   p_glTexEnvi(P_GL_TEXTURE_ENV, P_GL_SOURCE1_RGB, P_GL_PREVIOUS);
   p_glTexEnvi(P_GL_TEXTURE_ENV, P_GL_OPERAND1_RGB, P_GL_SRC_COLOR);
   p_glTexEnvi(P_GL_TEXTURE_ENV, P_GL_RGB_SCALE, 1);
   unit(0);
}

/* both units off: targets, texgen, arrays, env back to MODULATE */
static void units_off(int cube)
{
   int u;
   for (u = 1; u >= 0; u--) {
      unit(u);
      p_glDisable(P_GL_TEXTURE_2D);
      if (cube)
         p_glDisable(P_GL_TEXTURE_CUBE_MAP);
      p_glDisable(P_GL_TEXTURE_GEN_S);
      p_glDisable(P_GL_TEXTURE_GEN_T);
      p_glDisable(P_GL_TEXTURE_GEN_Q);
      p_glTexEnvi(P_GL_TEXTURE_ENV, P_GL_TEXTURE_ENV_MODE, P_GL_MODULATE);
      p_glDisableClientState(P_GL_TEXTURE_COORD_ARRAY);
   }
   client_colors(0);
}

/* the frame-buffer state of the passes */
static void state(int blend, GLenum_ s, GLenum_ d, int r, int a)
{
   if (blend) {
      p_glEnable(P_GL_BLEND);
      p_glBlendFunc(s, d);
   }
   else
      p_glDisable(P_GL_BLEND);
   p_glColorMask((unsigned char) r, (unsigned char) r, (unsigned char) r, (unsigned char) a);
}

/* ---- GL_NV_register_combiners ---------------------------------------------------------- */

static int checks, checks_failed;
static void check(const char *name, int ok, const char *fmt, ...)
{
   char buf[256];
   va_list ap;
   va_start(ap, fmt);
   vsnprintf(buf, sizeof(buf), fmt, ap);
   va_end(ap);
   checks++;
   if (!ok)
      checks_failed++;
   printf("CHECK %s %s %s\n", name, ok ? "ok" : "FAIL", buf);
}

static unsigned seq_err(const char *pass)
{
   unsigned e = p_glGetError();
   printf("SEQ %s err=%x\n", pass, e);
   return e;
}

static void final_abcd_zero(void)
{
   nv_FIn(NV_VARIABLE_A, P_GL_ZERO, NV_UNSIGNED_IDENTITY, P_GL_RGB);
   nv_FIn(NV_VARIABLE_B, P_GL_ZERO, NV_UNSIGNED_IDENTITY, P_GL_RGB);
   nv_FIn(NV_VARIABLE_C, P_GL_ZERO, NV_UNSIGNED_IDENTITY, P_GL_RGB);
   nv_FIn(NV_VARIABLE_D, P_GL_ZERO, NV_UNSIGNED_IDENTITY, P_GL_RGB);
}

/* section 2.7 A: the ambient pass */
static void prog_A(void)
{
   static const float amb[4] = { 0.5f, 0.115f, 0.8925f, 1.0f };
   nv_CPi(NV_NUM_GENERAL, 2);
   nv_CPfv(NV_CONSTANT_COLOR0, amb);
   nv_CIn(NV_COMBINER0, P_GL_RGB, NV_VARIABLE_A, NV_CONSTANT_COLOR0, NV_EXPAND_NORMAL, P_GL_RGB);
   nv_CIn(NV_COMBINER0, P_GL_RGB, NV_VARIABLE_B, P_GL_TEXTURE0, NV_EXPAND_NORMAL, P_GL_RGB);
   nv_COut(NV_COMBINER0, P_GL_RGB, NV_PRIMARY_COLOR, NV_DISCARD, NV_DISCARD, P_GL_NONE,
           P_GL_NONE, 1, 0, 0);
   nv_CIn(NV_COMBINER1, P_GL_ALPHA, NV_VARIABLE_A, NV_PRIMARY_COLOR, NV_UNSIGNED_IDENTITY,
          P_GL_BLUE);
   nv_CIn(NV_COMBINER1, P_GL_ALPHA, NV_VARIABLE_B, P_GL_TEXTURE1, NV_UNSIGNED_IDENTITY,
          P_GL_ALPHA);
   nv_COut(NV_COMBINER1, P_GL_ALPHA, NV_PRIMARY_COLOR, NV_DISCARD, NV_DISCARD, P_GL_NONE,
           P_GL_NONE, 0, 0, 0);
   final_abcd_zero();
   nv_FIn(NV_VARIABLE_G, NV_PRIMARY_COLOR, NV_UNSIGNED_IDENTITY, P_GL_ALPHA);
}

/* 2.2 P1: the falloff into destination alpha */
static void prog_P1(void)
{
   nv_CPi(NV_NUM_GENERAL, 1);
   nv_COut(NV_COMBINER0, P_GL_ALPHA, NV_DISCARD, NV_DISCARD, NV_DISCARD, P_GL_NONE, P_GL_NONE,
           0, 0, 0);
   final_abcd_zero();
   nv_FIn(NV_VARIABLE_G, P_GL_TEXTURE0, NV_UNSIGNED_IDENTITY, P_GL_ALPHA);
}

/* 2.3 P2: bump.L, N.L into destination alpha */
static void prog_P2(void)
{
   nv_CPi(NV_NUM_GENERAL, 1);
   nv_CIn(NV_COMBINER0, P_GL_RGB, NV_VARIABLE_A, P_GL_TEXTURE1, NV_EXPAND_NORMAL, P_GL_RGB);
   nv_CIn(NV_COMBINER0, P_GL_RGB, NV_VARIABLE_B, P_GL_TEXTURE0, NV_EXPAND_NORMAL, P_GL_RGB);
   nv_COut(NV_COMBINER0, P_GL_RGB, NV_SPARE0, NV_DISCARD, NV_DISCARD, P_GL_NONE, P_GL_NONE,
           1, 0, 0);
   nv_FIn(NV_VARIABLE_G, NV_SPARE0, NV_UNSIGNED_IDENTITY, P_GL_BLUE);
}

/* 2.4 P3 / 2.6 P5: the colour pass; vc 0 modulate, 1 inverse modulate, 2 ignore */
static void prog_P3(int vc, const float c1[4])
{
   nv_CPi(NV_NUM_GENERAL, 1);
   nv_CIn(NV_COMBINER0, P_GL_RGB, NV_VARIABLE_A, P_GL_TEXTURE0, NV_UNSIGNED_IDENTITY, P_GL_RGB);
   if (vc == 0)
      nv_CIn(NV_COMBINER0, P_GL_RGB, NV_VARIABLE_B, NV_PRIMARY_COLOR, NV_UNSIGNED_IDENTITY,
             P_GL_RGB);
   else if (vc == 1)
      nv_CIn(NV_COMBINER0, P_GL_RGB, NV_VARIABLE_B, NV_PRIMARY_COLOR, NV_UNSIGNED_INVERT,
             P_GL_RGB);
   else
      nv_CIn(NV_COMBINER0, P_GL_RGB, NV_VARIABLE_B, P_GL_ZERO, NV_UNSIGNED_INVERT, P_GL_RGB);
   nv_CIn(NV_COMBINER0, P_GL_RGB, NV_VARIABLE_C, P_GL_TEXTURE1, NV_UNSIGNED_IDENTITY, P_GL_RGB);
   nv_CIn(NV_COMBINER0, P_GL_RGB, NV_VARIABLE_D, NV_CONSTANT_COLOR1, NV_UNSIGNED_IDENTITY,
          P_GL_RGB);
   nv_COut(NV_COMBINER0, P_GL_RGB, NV_SPARE0, NV_SPARE1, NV_DISCARD, P_GL_NONE, P_GL_NONE,
           0, 0, 0);
   nv_FIn(NV_VARIABLE_A, NV_SPARE1, NV_UNSIGNED_IDENTITY, P_GL_RGB);
   nv_FIn(NV_VARIABLE_B, NV_SPARE0, NV_UNSIGNED_IDENTITY, P_GL_RGB);
   nv_FIn(NV_VARIABLE_C, P_GL_ZERO, NV_UNSIGNED_IDENTITY, P_GL_RGB);
   nv_FIn(NV_VARIABLE_D, P_GL_ZERO, NV_UNSIGNED_IDENTITY, P_GL_RGB);
   nv_FIn(NV_VARIABLE_G, P_GL_ZERO, NV_UNSIGNED_IDENTITY, P_GL_ALPHA);
   nv_CPfv(NV_CONSTANT_COLOR1, c1);               /* per light stage */
}

/* 2.5 P4: bump.H, the specular exponent in destination alpha */
static void prog_P4(void)
{
   nv_CPi(NV_NUM_GENERAL, 2);
   nv_CIn(NV_COMBINER0, P_GL_RGB, NV_VARIABLE_A, P_GL_TEXTURE1, NV_EXPAND_NORMAL, P_GL_RGB);
   nv_CIn(NV_COMBINER0, P_GL_RGB, NV_VARIABLE_B, P_GL_TEXTURE0, NV_EXPAND_NORMAL, P_GL_RGB);
   nv_COut(NV_COMBINER0, P_GL_RGB, NV_PRIMARY_COLOR, NV_DISCARD, NV_DISCARD, NV_SCALE_BY_TWO,
           NV_BIAS_BY_NEG_HALF, 1, 0, 0);
   nv_COut(NV_COMBINER0, P_GL_ALPHA, NV_DISCARD, NV_DISCARD, NV_DISCARD, P_GL_NONE, P_GL_NONE,
           0, 0, 0);
   nv_COut(NV_COMBINER1, P_GL_RGB, NV_PRIMARY_COLOR, NV_DISCARD, NV_DISCARD, P_GL_NONE,
           P_GL_NONE, 0, 0, 0);
   nv_CIn(NV_COMBINER1, P_GL_ALPHA, NV_VARIABLE_A, NV_PRIMARY_COLOR, NV_UNSIGNED_IDENTITY,
          P_GL_BLUE);
   nv_CIn(NV_COMBINER1, P_GL_ALPHA, NV_VARIABLE_B, NV_PRIMARY_COLOR, NV_UNSIGNED_IDENTITY,
          P_GL_BLUE);
   nv_COut(NV_COMBINER1, P_GL_ALPHA, NV_PRIMARY_COLOR, NV_DISCARD, NV_DISCARD, NV_SCALE_BY_TWO,
           NV_BIAS_BY_NEG_HALF, 0, 0, 0);
   nv_FIn(NV_VARIABLE_A, P_GL_ZERO, NV_UNSIGNED_IDENTITY, P_GL_RGB);
   nv_FIn(NV_VARIABLE_B, P_GL_ZERO, NV_UNSIGNED_IDENTITY, P_GL_RGB);
   nv_FIn(NV_VARIABLE_C, P_GL_ZERO, NV_UNSIGNED_IDENTITY, P_GL_RGB);
   nv_FIn(NV_VARIABLE_D, NV_PRIMARY_COLOR, NV_UNSIGNED_IDENTITY, P_GL_RGB);
   nv_FIn(NV_VARIABLE_G, NV_PRIMARY_COLOR, NV_UNSIGNED_IDENTITY, P_GL_ALPHA);
}

/* one interaction pass: its GL state (section 2), its program, ONE draw */
enum { PA, PP1, PP2, PP3, PP4, PP5 };
static void pass(int kind, int vc, const char *label, int k)
{
   static const float diffc[4] = { 0.8f, 0.6f, 0.4f, 1.0f }, specc[4] = { 0.3f, 0.3f, 0.5f, 1.0f };
   begin_step(k);
   switch (kind) {
   case PA:                                          /* blend off, alpha only */
      state(0, P_GL_ONE, P_GL_ZERO, 0, 1);
      unit_2d_st(0, tex_nmap);
      unit_2d_texgen(1, tex_fall, 0);
      unit(1);
      p_glTexCoord2f(0.0f, 0.5f);                    /* sets UNIT 0's current coordinate */
      unit(0);
      client_colors(0);
      prog_A();
      break;
   case PP1:                                         /* ONE, ZERO; alpha only */
      state(0, P_GL_ONE, P_GL_ZERO, 0, 1);
      unit_2d_texgen(0, tex_fall, 0);
      p_glTexCoord2f(0.0f, 0.5f);
      client_colors(0);
      prog_P1();
      break;
   case PP2:                                         /* DST_ALPHA, ZERO; alpha only */
      state(1, P_GL_DST_ALPHA, P_GL_ZERO, 0, 1);
      unit_2d_st(0, tex_nmap);
      unit_cube(1, 3, 12, lvec);
      client_colors(0);
      prog_P2();
      break;
   case PP3:
   case PP5:                                         /* DST_ALPHA, ONE; RGB only */
      state(1, P_GL_DST_ALPHA, P_GL_ONE, 1, 0);
      unit_2d_st(0, kind == PP3 ? tex_diff : tex_light);
      unit_2d_texgen(1, tex_light, 1);
      client_colors(vc != 2);
      prog_P3(vc, kind == PP3 ? diffc : specc);
      break;
   case PP4:                                         /* DST_ALPHA, SRC_ALPHA; alpha only */
      state(1, P_GL_DST_ALPHA, P_GL_SRC_ALPHA, 0, 1);
      unit_2d_st(0, tex_nmap);
      unit_cube(1, 4, 0, hvec);                      /* GL stride 0: packed, 16 bytes */
      client_colors(0);
      prog_P4();
      break;
   }
   seq_err(label);
   DRAW(sparse, nsparse);
   units_off(1);
   step(label, 0);
}

/* the stencil shadow volume (combiners disabled), as phase A's */
static void shadow_volume(void)
{
   p_glBindBufferARB(P_GL_ARRAY_BUFFER, vbo4);
   p_glVertexPointer(4, P_GL_FLOAT, 16, (const void *) 0);
   p_glColorMask(0, 0, 0, 0);
   p_glDepthMask(0);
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
}

/* the interaction list's frame state: depth EQUAL (LESS for the translucent
 * list), no depth writes, the stencil test per light (ALWAYS translucent) */
static void list_state(int translucent)
{
   p_glDepthMask(0);
   p_glDepthFunc(translucent ? P_GL_LESS : P_GL_EQUAL);
   p_glEnable(P_GL_STENCIL_TEST);
   p_glStencilFunc(translucent ? P_GL_ALWAYS : P_GL_EQUAL, 128, 255);
   p_glStencilOp(P_GL_KEEP, P_GL_KEEP, P_GL_KEEP);
}

static void list_end(void)
{
   p_glDisable(P_GL_STENCIL_TEST);
   p_glDepthFunc(P_GL_LEQUAL);
   p_glDepthMask(1);
   state(0, P_GL_ONE, P_GL_ZERO, 1, 1);
}

/* getters with a sentinel: did the call write its parameter? */
#define SENT_I 0x5a5a5a5a
static int gin_i(GLenum_ st, GLenum_ por, GLenum_ var, GLenum_ pn)
{
   int v = SENT_I;
   nv_GIniv(st, por, var, pn, &v);
   return v;
}
static int gout_i(GLenum_ st, GLenum_ por, GLenum_ pn)
{
   int v = SENT_I;
   nv_GOutiv(st, por, pn, &v);
   return v;
}
static int gfin_i(GLenum_ var, GLenum_ pn)
{
   int v = SENT_I;
   nv_GFiniv(var, pn, &v);
   return v;
}
static int geti(GLenum_ pn)
{
   int v[4] = { SENT_I, SENT_I, SENT_I, SENT_I };
   p_glGetIntegerv(pn, v);
   return v[0];
}

/* a float from its bits (no hex-float literal needed) */
static float f_bits(unsigned u)
{
   float f;
   memcpy(&f, &u, sizeof(f));
   return f;
}

/* expect error e from the last call(s) */
static void want_err(const char *name, unsigned e)
{
   unsigned got = p_glGetError();
   check(name, got == e, "err=%x want=%x", got, e);
}

static void nv_forms_and_getters(void)
{
   float f4[4], g4[4];
   int i4[4];
   unsigned char b4[4];
   double d4[4];
   int v;
   float fv;
   p_glGetError();
   /* NUM_GENERAL_COMBINERS in every setter form */
   nv_CPf(NV_NUM_GENERAL, 2.0f);
   check("num.f=2", geti(NV_NUM_GENERAL) == 2, "num=%d", geti(NV_NUM_GENERAL));
   nv_CPf(NV_NUM_GENERAL, 1.0f);
   check("num.f=1", geti(NV_NUM_GENERAL) == 1, "num=%d", geti(NV_NUM_GENERAL));
   v = 2;
   nv_CPiv(NV_NUM_GENERAL, &v);
   check("num.iv=2", geti(NV_NUM_GENERAL) == 2, "num=%d", geti(NV_NUM_GENERAL));
   f4[0] = 1.0f;
   nv_CPfv(NV_NUM_GENERAL, f4);
   check("num.fv=1", geti(NV_NUM_GENERAL) == 1, "num=%d", geti(NV_NUM_GENERAL));
   check("max=2", geti(NV_MAX_GENERAL) == 2, "max=%d", geti(NV_MAX_GENERAL));
   /* the colour-sum clamp, read back through all four Get forms */
   nv_CPi(NV_COLOR_SUM_CLAMP, 1);
   b4[0] = 0x55;
   p_glGetBooleanv(NV_COLOR_SUM_CLAMP, b4);
   d4[0] = -3.0;
   p_glGetDoublev(NV_COLOR_SUM_CLAMP, d4);
   g4[0] = -3.0f;
   p_glGetFloatv(NV_COLOR_SUM_CLAMP, g4);
   check("clamp=1", b4[0] == 1 && d4[0] == 1.0 && g4[0] == 1.0f && geti(NV_COLOR_SUM_CLAMP) == 1,
         "b=%d d=%g f=%g i=%d", b4[0], d4[0], g4[0], geti(NV_COLOR_SUM_CLAMP));
   nv_CPi(NV_COLOR_SUM_CLAMP, 0);
   /* review F5: the clamp's getter answers the clamp, not the enable - FALSE under combiners */
   p_glEnable(NV_REGISTER_COMBINERS);
   b4[0] = 0x55;
   p_glGetBooleanv(NV_COLOR_SUM_CLAMP, b4);
   check("clamp=0 under combiners", b4[0] == 0 && geti(NV_COLOR_SUM_CLAMP) == 0, "b=%d i=%d",
         b4[0], geti(NV_COLOR_SUM_CLAMP));
   p_glDisable(NV_REGISTER_COMBINERS);
   /* NUM from a float is rounded on the float: 0x1.fffffep-2 (0.49999997) is 0, refused -
    * bfda3c6's (int) (v + 0.5f) took it to 1 and accepted it */
   nv_CPf(NV_NUM_GENERAL, f_bits(0x3EFFFFFFu));
   want_err("num.f=0.49999997 INVALID_VALUE", P_GL_INVALID_VALUE);
   check("num.f=0.49999997 changed nothing", geti(NV_NUM_GENERAL) == 1, "num=%d",
         geti(NV_NUM_GENERAL));
   /* constants are clamped to [0, 1] when set (fv), and the iv form maps ints */
   f4[0] = 2.0f; f4[1] = -1.0f; f4[2] = 0.5f; f4[3] = 1.5f;
   nv_CPfv(NV_CONSTANT_COLOR0, f4);
   memset(g4, 0x55, sizeof(g4));
   p_glGetFloatv(NV_CONSTANT_COLOR0, g4);
   check("c0.fv clamped", g4[0] == 1.0f && g4[1] == 0.0f && g4[2] == 0.5f && g4[3] == 1.0f,
         "%g %g %g %g", g4[0], g4[1], g4[2], g4[3]);
   memset(i4, 0x55, sizeof(i4));
   p_glGetIntegerv(NV_CONSTANT_COLOR0, i4);
   check("c0 as int", i4[0] == 0x7fffffff && i4[1] == 0 && i4[2] >= 0x3ffffffe
         && i4[2] <= 0x40000000 && i4[3] == 0x7fffffff, "%x %x %x %x", i4[0], i4[1], i4[2], i4[3]);
   memset(b4, 0x55, sizeof(b4));
   p_glGetBooleanv(NV_CONSTANT_COLOR0, b4);
   check("c0 as bool", b4[0] == 1 && b4[1] == 0 && b4[2] == 1 && b4[3] == 1, "%d %d %d %d",
         b4[0], b4[1], b4[2], b4[3]);
   i4[0] = 0x7fffffff; i4[1] = 0; i4[2] = 0x3fffffff; i4[3] = -5;
   nv_CPiv(NV_CONSTANT_COLOR1, i4);
   memset(d4, 0x55, sizeof(d4));
   p_glGetDoublev(NV_CONSTANT_COLOR1, d4);
   check("c1.iv", d4[0] == 1.0 && fabs(d4[1]) < 1e-6 && fabs(d4[2] - 0.5) < 1e-6 && d4[3] == 0.0,
         "%g %g %g %g", d4[0], d4[1], d4[2], d4[3]);
   /* the six getters on the state P4 left (re-issued here) */
   prog_P4();
   check("in.iv", gin_i(NV_COMBINER0, P_GL_RGB, NV_VARIABLE_A, NV_COMBINER_INPUT) == P_GL_TEXTURE1
         && gin_i(NV_COMBINER0, P_GL_RGB, NV_VARIABLE_A, NV_COMBINER_MAPPING) == NV_EXPAND_NORMAL
         && gin_i(NV_COMBINER1, P_GL_ALPHA, NV_VARIABLE_B, NV_COMBINER_USAGE) == P_GL_BLUE,
         "%x %x %x", gin_i(NV_COMBINER0, P_GL_RGB, NV_VARIABLE_A, NV_COMBINER_INPUT),
         gin_i(NV_COMBINER0, P_GL_RGB, NV_VARIABLE_A, NV_COMBINER_MAPPING),
         gin_i(NV_COMBINER1, P_GL_ALPHA, NV_VARIABLE_B, NV_COMBINER_USAGE));
   fv = -1.0f;
   nv_GInfv(NV_COMBINER0, P_GL_RGB, NV_VARIABLE_B, NV_COMBINER_INPUT, &fv);
   check("in.fv", fv == (float) P_GL_TEXTURE0, "%g", fv);
   check("out.iv", gout_i(NV_COMBINER0, P_GL_RGB, NV_COMBINER_AB_OUTPUT) == NV_PRIMARY_COLOR
         && gout_i(NV_COMBINER0, P_GL_RGB, NV_COMBINER_SCALE) == NV_SCALE_BY_TWO
         && gout_i(NV_COMBINER0, P_GL_RGB, NV_COMBINER_BIAS) == NV_BIAS_BY_NEG_HALF
         && gout_i(NV_COMBINER0, P_GL_RGB, NV_COMBINER_AB_DOT) == 1
         && gout_i(NV_COMBINER0, P_GL_ALPHA, NV_COMBINER_AB_OUTPUT) == NV_DISCARD,
         "%x %x %x %x", gout_i(NV_COMBINER0, P_GL_RGB, NV_COMBINER_AB_OUTPUT),
         gout_i(NV_COMBINER0, P_GL_RGB, NV_COMBINER_SCALE),
         gout_i(NV_COMBINER0, P_GL_RGB, NV_COMBINER_BIAS),
         gout_i(NV_COMBINER0, P_GL_RGB, NV_COMBINER_AB_DOT));
   fv = -1.0f;
   nv_GOutfv(NV_COMBINER1, P_GL_ALPHA, NV_COMBINER_SCALE, &fv);
   check("out.fv", fv == (float) NV_SCALE_BY_TWO, "%g", fv);
   /* review F5: a GLboolean other than 0 or 1 is stored, and read back, as TRUE */
   nv_COut(NV_COMBINER1, P_GL_RGB, NV_SPARE1, NV_SPARE0, NV_DISCARD, P_GL_NONE, P_GL_NONE,
           7, 7, 7);
   check("out dots and mux read 1", gout_i(NV_COMBINER1, P_GL_RGB, NV_COMBINER_AB_DOT) == 1
         && gout_i(NV_COMBINER1, P_GL_RGB, NV_COMBINER_CD_DOT) == 1
         && gout_i(NV_COMBINER1, P_GL_RGB, NV_COMBINER_MUX_SUM) == 1, "%x %x %x",
         gout_i(NV_COMBINER1, P_GL_RGB, NV_COMBINER_AB_DOT),
         gout_i(NV_COMBINER1, P_GL_RGB, NV_COMBINER_CD_DOT),
         gout_i(NV_COMBINER1, P_GL_RGB, NV_COMBINER_MUX_SUM));
   check("fin.iv", gfin_i(NV_VARIABLE_D, NV_COMBINER_INPUT) == NV_PRIMARY_COLOR
         && gfin_i(NV_VARIABLE_G, NV_COMBINER_USAGE) == P_GL_ALPHA
         && gfin_i(NV_VARIABLE_E, NV_COMBINER_INPUT) == P_GL_ZERO
         && gfin_i(NV_VARIABLE_F, NV_COMBINER_MAPPING) == NV_UNSIGNED_IDENTITY,
         "%x %x %x %x", gfin_i(NV_VARIABLE_D, NV_COMBINER_INPUT),
         gfin_i(NV_VARIABLE_G, NV_COMBINER_USAGE), gfin_i(NV_VARIABLE_E, NV_COMBINER_INPUT),
         gfin_i(NV_VARIABLE_F, NV_COMBINER_MAPPING));
   fv = -1.0f;
   nv_GFinfv(NV_VARIABLE_A, NV_COMBINER_INPUT, &fv);
   check("fin.fv", fv == (float) P_GL_ZERO, "%g", fv);
   want_err("forms no error", P_GL_NO_ERROR);
}

static void nv_errors(void)
{
   int n0;
   p_glGetError();
   prog_P4();                                        /* a known state: 2 combiners */
   n0 = geti(NV_NUM_GENERAL);
   nv_CPi(NV_NUM_GENERAL, 3);
   want_err("num=3 INVALID_VALUE", P_GL_INVALID_VALUE);
   check("num=3 changed nothing", geti(NV_NUM_GENERAL) == n0, "num=%d", geti(NV_NUM_GENERAL));
   nv_CPi(NV_NUM_GENERAL, 0);
   want_err("num=0 INVALID_VALUE", P_GL_INVALID_VALUE);
   nv_CPi(NV_NUM_GENERAL, 1);
   nv_CPi(NV_NUM_GENERAL, 2);
   want_err("num=2 accepted", P_GL_NO_ERROR);
   check("num=2 set", geti(NV_NUM_GENERAL) == 2, "num=%d", geti(NV_NUM_GENERAL));
   nv_CIn(NV_COMBINER0, P_GL_ALPHA, NV_VARIABLE_A, P_GL_TEXTURE0, NV_UNSIGNED_IDENTITY, P_GL_RGB);
   want_err("rgb usage on alpha", P_GL_INVALID_OPERATION);
   check("alpha input unchanged",
         gin_i(NV_COMBINER0, P_GL_ALPHA, NV_VARIABLE_A, NV_COMBINER_USAGE) == P_GL_ALPHA, "%x",
         gin_i(NV_COMBINER0, P_GL_ALPHA, NV_VARIABLE_A, NV_COMBINER_USAGE));
   nv_CIn(NV_COMBINER0, P_GL_RGB, NV_VARIABLE_A, P_GL_TEXTURE0, NV_UNSIGNED_IDENTITY, P_GL_BLUE);
   want_err("blue on rgb", P_GL_INVALID_OPERATION);
   nv_CIn(NV_COMBINER0, P_GL_RGB, NV_VARIABLE_C, P_GL_FOG, NV_UNSIGNED_IDENTITY, P_GL_ALPHA);
   want_err("fog alpha", P_GL_INVALID_OPERATION);
   /* review F3: FOG with ALPHA usage is refused on the alpha portion too */
   nv_CIn(NV_COMBINER1, P_GL_ALPHA, NV_VARIABLE_B, P_GL_FOG, NV_UNSIGNED_INVERT, P_GL_ALPHA);
   want_err("fog alpha on the alpha portion", P_GL_INVALID_OPERATION);
   nv_COut(NV_COMBINER0, P_GL_ALPHA, NV_SPARE0, NV_DISCARD, NV_DISCARD, P_GL_NONE, P_GL_NONE,
           1, 0, 0);
   want_err("dot on alpha", P_GL_INVALID_VALUE);
   nv_COut(NV_COMBINER0, P_GL_RGB, NV_SPARE0, NV_DISCARD, NV_DISCARD, NV_SCALE_BY_ONE_HALF,
           NV_BIAS_BY_NEG_HALF, 0, 0, 0);
   want_err("half scale with bias", P_GL_INVALID_OPERATION);
   check("rgb output unchanged",
         gout_i(NV_COMBINER0, P_GL_RGB, NV_COMBINER_AB_OUTPUT) == NV_PRIMARY_COLOR
         && gout_i(NV_COMBINER0, P_GL_RGB, NV_COMBINER_SCALE) == NV_SCALE_BY_TWO, "%x %x",
         gout_i(NV_COMBINER0, P_GL_RGB, NV_COMBINER_AB_OUTPUT),
         gout_i(NV_COMBINER0, P_GL_RGB, NV_COMBINER_SCALE));
   nv_COut(NV_COMBINER0, P_GL_RGB, NV_SPARE0, NV_SPARE0, NV_DISCARD, P_GL_NONE, P_GL_NONE, 0, 0, 0);
   want_err("duplicate output", P_GL_INVALID_OPERATION);
   nv_FIn(NV_VARIABLE_G, P_GL_TEXTURE0, NV_UNSIGNED_IDENTITY, P_GL_RGB);
   want_err("final G rgb", P_GL_INVALID_OPERATION);
   nv_FIn(NV_VARIABLE_A, NV_SPARE0_PLUS_SECONDARY, NV_UNSIGNED_IDENTITY, P_GL_RGB);
   want_err("final A spare0+secondary", P_GL_INVALID_OPERATION);
   nv_FIn(NV_VARIABLE_E, NV_E_TIMES_F, NV_UNSIGNED_IDENTITY, P_GL_RGB);
   want_err("final E e_times_f", P_GL_INVALID_OPERATION);
   /* review F3: G takes neither pseudo-register, whatever the usage */
   nv_FIn(NV_VARIABLE_G, NV_E_TIMES_F, NV_UNSIGNED_IDENTITY, P_GL_BLUE);
   want_err("final G e_times_f blue", P_GL_INVALID_OPERATION);
   nv_FIn(NV_VARIABLE_G, NV_SPARE0_PLUS_SECONDARY, NV_UNSIGNED_INVERT, P_GL_BLUE);
   want_err("final G spare0+secondary blue", P_GL_INVALID_OPERATION);
   check("final G unchanged", gfin_i(NV_VARIABLE_G, NV_COMBINER_USAGE) == P_GL_ALPHA, "%x",
         gfin_i(NV_VARIABLE_G, NV_COMBINER_USAGE));
   nv_FIn(NV_VARIABLE_A, P_GL_TEXTURE0, NV_EXPAND_NORMAL, P_GL_RGB);
   want_err("final mapping", P_GL_INVALID_ENUM);
   check("final A unchanged", gfin_i(NV_VARIABLE_A, NV_COMBINER_INPUT) == P_GL_ZERO, "%x",
         gfin_i(NV_VARIABLE_A, NV_COMBINER_INPUT));
   nv_CIn(NV_COMBINER2, P_GL_RGB, NV_VARIABLE_A, P_GL_TEXTURE0, NV_UNSIGNED_IDENTITY, P_GL_RGB);
   want_err("stage 2 of 2", P_GL_INVALID_ENUM);
   nv_CIn(NV_COMBINER0, P_GL_RGB, NV_VARIABLE_E, P_GL_TEXTURE0, NV_UNSIGNED_IDENTITY, P_GL_RGB);
   want_err("general variable E", P_GL_INVALID_ENUM);
   nv_CIn(NV_COMBINER0, P_GL_RGB, NV_VARIABLE_A, P_GL_TEXTURE2, NV_UNSIGNED_IDENTITY, P_GL_RGB);
   want_err("texture2 of 2 units", P_GL_INVALID_ENUM);
   nv_CPi(NV_CONSTANT_COLOR0, 1);
   want_err("scalar form of a colour", P_GL_INVALID_ENUM);
   check("bad getter writes nothing", gin_i(NV_COMBINER0, P_GL_RGB, NV_VARIABLE_A, 0x1234) == SENT_I,
         "wrote");
   want_err("bad getter pname", P_GL_INVALID_ENUM);
   p_glBegin(P_GL_TRIANGLES);
   nv_CPi(NV_NUM_GENERAL, 1);
   p_glEnd();
   want_err("inside begin/end", P_GL_INVALID_OPERATION);
   check("begin/end changed nothing", geti(NV_NUM_GENERAL) == 2, "num=%d", geti(NV_NUM_GENERAL));
}

static void nv_attrib_and_lists(void)
{
   static const float c0a[4] = { 0.1f, 0.2f, 0.3f, 0.4f }, c0b[4] = { 0.9f, 0.8f, 0.7f, 0.6f },
                      half[4] = { 0.5f, 0.5f, 0.5f, 0.5f };
   float g4[4];
   unsigned l;
   int v;
   p_glGetError();
   /* GL_TEXTURE_BIT | GL_ENABLE_BIT: everything comes back */
   nv_CPi(NV_NUM_GENERAL, 2);
   nv_CPfv(NV_CONSTANT_COLOR0, c0a);
   nv_CIn(NV_COMBINER1, P_GL_ALPHA, NV_VARIABLE_B, P_GL_TEXTURE1, NV_UNSIGNED_IDENTITY, P_GL_ALPHA);
   p_glEnable(NV_REGISTER_COMBINERS);
   p_glPushAttrib(P_GL_TEXTURE_BIT | P_GL_ENABLE_BIT);
   nv_CPi(NV_NUM_GENERAL, 1);
   nv_CPfv(NV_CONSTANT_COLOR0, c0b);
   nv_CIn(NV_COMBINER1, P_GL_ALPHA, NV_VARIABLE_B, P_GL_ZERO, NV_UNSIGNED_INVERT, P_GL_ALPHA);
   p_glDisable(NV_REGISTER_COMBINERS);
   p_glPopAttrib();
   p_glGetFloatv(NV_CONSTANT_COLOR0, g4);
   check("pop texture|enable", geti(NV_NUM_GENERAL) == 2 && fabs(g4[0] - 0.1f) < 1e-6
         && fabs(g4[3] - 0.4f) < 1e-6
         && gin_i(NV_COMBINER1, P_GL_ALPHA, NV_VARIABLE_B, NV_COMBINER_INPUT) == P_GL_TEXTURE1
         && p_glIsEnabled(NV_REGISTER_COMBINERS) == 1, "num=%d c0=%g..%g in=%x en=%d",
         geti(NV_NUM_GENERAL), g4[0], g4[3],
         gin_i(NV_COMBINER1, P_GL_ALPHA, NV_VARIABLE_B, NV_COMBINER_INPUT),
         p_glIsEnabled(NV_REGISTER_COMBINERS));
   /* GL_ENABLE_BIT alone: only the enable comes back */
   p_glPushAttrib(P_GL_ENABLE_BIT);
   nv_CPi(NV_NUM_GENERAL, 1);
   p_glDisable(NV_REGISTER_COMBINERS);
   p_glPopAttrib();
   check("pop enable only", geti(NV_NUM_GENERAL) == 1 && p_glIsEnabled(NV_REGISTER_COMBINERS) == 1,
         "num=%d en=%d", geti(NV_NUM_GENERAL), p_glIsEnabled(NV_REGISTER_COMBINERS));
   /* review F2: GL_TEXTURE_BIT alone - the spec's attribute is texture/enable, so the enable
    * comes back with the program */
   nv_CPi(NV_NUM_GENERAL, 2);
   p_glPushAttrib(P_GL_TEXTURE_BIT);
   nv_CPi(NV_NUM_GENERAL, 1);
   p_glDisable(NV_REGISTER_COMBINERS);
   p_glPopAttrib();
   check("pop texture only", geti(NV_NUM_GENERAL) == 2 && p_glIsEnabled(NV_REGISTER_COMBINERS) == 1,
         "num=%d en=%d", geti(NV_NUM_GENERAL), p_glIsEnabled(NV_REGISTER_COMBINERS));
   nv_CPi(NV_NUM_GENERAL, 1);
   p_glDisable(NV_REGISTER_COMBINERS);
   want_err("attrib no error", P_GL_NO_ERROR);

   /* display lists: setters compiled, getters run at once */
   l = p_glGenLists(3);
   p_glNewList(l, P_GL_COMPILE);
   nv_CPi(NV_NUM_GENERAL, 2);
   nv_CIn(NV_COMBINER0, P_GL_RGB, NV_VARIABLE_C, NV_SPARE1, NV_UNSIGNED_INVERT, P_GL_RGB);
   nv_COut(NV_COMBINER0, P_GL_ALPHA, NV_SPARE1, NV_DISCARD, NV_DISCARD, P_GL_NONE, P_GL_NONE,
           0, 0, 0);
   nv_FIn(NV_VARIABLE_F, NV_SPARE1, NV_UNSIGNED_INVERT, P_GL_RGB);
   nv_CPfv(NV_CONSTANT_COLOR1, half);
   v = gin_i(NV_COMBINER0, P_GL_RGB, NV_VARIABLE_C, NV_COMBINER_INPUT);   /* runs now */
   p_glEndList();
   check("compile changed nothing", geti(NV_NUM_GENERAL) == 1 && v != SENT_I
         && v != NV_SPARE1 && gfin_i(NV_VARIABLE_F, NV_COMBINER_INPUT) != NV_SPARE1,
         "num=%d getter=%x", geti(NV_NUM_GENERAL), v);
   want_err("compile no error", P_GL_NO_ERROR);
   p_glCallList(l);
   p_glGetFloatv(NV_CONSTANT_COLOR1, g4);
   check("call list", geti(NV_NUM_GENERAL) == 2
         && gin_i(NV_COMBINER0, P_GL_RGB, NV_VARIABLE_C, NV_COMBINER_INPUT) == NV_SPARE1
         && gin_i(NV_COMBINER0, P_GL_RGB, NV_VARIABLE_C, NV_COMBINER_MAPPING) == NV_UNSIGNED_INVERT
         && gout_i(NV_COMBINER0, P_GL_ALPHA, NV_COMBINER_AB_OUTPUT) == NV_SPARE1
         && gfin_i(NV_VARIABLE_F, NV_COMBINER_INPUT) == NV_SPARE1 && g4[0] == 0.5f,
         "num=%d c1=%g", geti(NV_NUM_GENERAL), g4[0]);
   p_glNewList(l + 1, P_GL_COMPILE_AND_EXECUTE);
   nv_CPi(NV_NUM_GENERAL, 1);
   p_glEndList();
   check("compile and execute", geti(NV_NUM_GENERAL) == 1, "num=%d", geti(NV_NUM_GENERAL));
   nv_CPi(NV_NUM_GENERAL, 2);
   p_glCallList(l + 1);
   check("call list 2", geti(NV_NUM_GENERAL) == 1, "num=%d", geti(NV_NUM_GENERAL));
   p_glNewList(l + 2, P_GL_COMPILE);
   nv_CPi(NV_NUM_GENERAL, 3);
   p_glEndList();
   want_err("bad value compiles", P_GL_NO_ERROR);
   p_glCallList(l + 2);
   want_err("bad value at execute", P_GL_INVALID_VALUE);
   check("bad list changed nothing", geti(NV_NUM_GENERAL) == 1, "num=%d", geti(NV_NUM_GENERAL));
}

/* the extension NOT advertised: every entry point raises INVALID_OPERATION
 * and writes nothing */
static void nv_off(void)
{
   static const float c[4] = { 0.5f, 0.5f, 0.5f, 0.5f };
   static const int ci[4] = { 1, 2, 3, 4 };
   float f = -7.0f;
   int i = SENT_I, k;
   unsigned e[13];
   int wrote[13];
   p_glGetError();
   memset(wrote, 0, sizeof(wrote));
   nv_CPfv(NV_CONSTANT_COLOR0, c); e[0] = p_glGetError();
   nv_CPiv(NV_CONSTANT_COLOR0, ci); e[1] = p_glGetError();
   nv_CPf(NV_NUM_GENERAL, 1.0f); e[2] = p_glGetError();
   nv_CPi(NV_NUM_GENERAL, 1); e[3] = p_glGetError();
   nv_CIn(NV_COMBINER0, P_GL_RGB, NV_VARIABLE_A, P_GL_TEXTURE0, NV_UNSIGNED_IDENTITY, P_GL_RGB);
   e[4] = p_glGetError();
   nv_COut(NV_COMBINER0, P_GL_RGB, NV_SPARE0, NV_DISCARD, NV_DISCARD, P_GL_NONE, P_GL_NONE, 0, 0, 0);
   e[5] = p_glGetError();
   nv_FIn(NV_VARIABLE_A, P_GL_ZERO, NV_UNSIGNED_IDENTITY, P_GL_RGB); e[6] = p_glGetError();
   nv_GInfv(NV_COMBINER0, P_GL_RGB, NV_VARIABLE_A, NV_COMBINER_INPUT, &f);
   e[7] = p_glGetError(); wrote[7] = f != -7.0f; f = -7.0f;
   nv_GIniv(NV_COMBINER0, P_GL_RGB, NV_VARIABLE_A, NV_COMBINER_INPUT, &i);
   e[8] = p_glGetError(); wrote[8] = i != SENT_I; i = SENT_I;
   nv_GOutfv(NV_COMBINER0, P_GL_RGB, NV_COMBINER_AB_OUTPUT, &f);
   e[9] = p_glGetError(); wrote[9] = f != -7.0f; f = -7.0f;
   nv_GOutiv(NV_COMBINER0, P_GL_RGB, NV_COMBINER_AB_OUTPUT, &i);
   e[10] = p_glGetError(); wrote[10] = i != SENT_I; i = SENT_I;
   nv_GFinfv(NV_VARIABLE_A, NV_COMBINER_INPUT, &f);
   e[11] = p_glGetError(); wrote[11] = f != -7.0f;
   nv_GFiniv(NV_VARIABLE_A, NV_COMBINER_INPUT, &i);
   e[12] = p_glGetError(); wrote[12] = i != SENT_I;
   for (k = 0; k < 13; k++)
      printf("NVOFF %s err=%x wrote=%d\n", nvname[k], e[k], wrote[k]);
}

/* SAFE: REGISTER_COMBINERS_NV and the combiner queries through GL 1.1 entry
 * points only - the same calls in every build and every arm */
static void safe_line(void)
{
   unsigned e_en, e_dis, e_is, e_num, e_max, e_clamp, e_c0, e_c1, e_reg;
   unsigned char is, clamp = 0x55;
   int num = SENT_I, max = SENT_I, reg = SENT_I;
   float c0[4] = { -7.0f, -7.0f, -7.0f, -7.0f };
   double c1[4] = { -7.0, -7.0, -7.0, -7.0 };
   p_glGetError();
   p_glEnable(NV_REGISTER_COMBINERS); e_en = p_glGetError();
   p_glDisable(NV_REGISTER_COMBINERS); e_dis = p_glGetError();
   is = p_glIsEnabled(NV_REGISTER_COMBINERS); e_is = p_glGetError();
   p_glGetIntegerv(NV_NUM_GENERAL, &num); e_num = p_glGetError();
   p_glGetIntegerv(NV_MAX_GENERAL, &max); e_max = p_glGetError();
   p_glGetBooleanv(NV_COLOR_SUM_CLAMP, &clamp); e_clamp = p_glGetError();
   p_glGetFloatv(NV_CONSTANT_COLOR0, c0); e_c0 = p_glGetError();
   p_glGetDoublev(NV_CONSTANT_COLOR1, c1); e_c1 = p_glGetError();
   p_glGetIntegerv(NV_REGISTER_COMBINERS, &reg); e_reg = p_glGetError();
   printf("SAFE enable=%x disable=%x isenabled=%d/%x num=%x/%x max=%x/%x clamp=%x/%x "
          "c0=%g,%g,%g,%g/%x c1=%g,%g,%g,%g/%x reg=%x/%x\n", e_en, e_dis, is, e_is, num, e_num,
          max, e_max, clamp, e_clamp, c0[0], c0[1], c0[2], c0[3], e_c0, c1[0], c1[1], c1[2], c1[3],
          e_c1, reg, e_reg);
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
   int k, nvarg, nvext, nproc = 0, cube, dot3, pal, s2;
   const char *env = getenv("RETROGL_NV10");
   const char *ext;
   void *nvp[13];

   if (argc < 2) {
      fprintf(stderr, "usage: %s icd.dll [--nv]\n", argv[0]);
      return 2;
   }
   nvarg = argc > 2 && strcmp(argv[2], "--nv") == 0;
   build();
   icd = LoadLibraryA(argv[1]);
   if (!icd) {
      printf("RESULT {\"error\":\"LoadLibrary %lu\"}\n", GetLastError());
      return 1;
   }
   rec = GetModuleHandleA("glide3x.dll");
   report = rec ? (PFN_REPORT) GetProcAddress(rec, "stubrec_report") : NULL;
   report_state = rec ? (PFN_STATE) GetProcAddress(rec, "stubrec_state") : NULL;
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
   LOAD(glFeedbackBuffer); LOAD(glRenderMode);
   if (failed)
      return 1;

   memset(&wc, 0, sizeof(wc));
   wc.lpfnWndProc = DefWindowProcA;
   wc.hInstance = GetModuleHandleA(NULL);
   wc.lpszClassName = "nv10probe";
   RegisterClassA(&wc);
   w = CreateWindowA("nv10probe", "nv10probe", WS_OVERLAPPEDWINDOW | WS_VISIBLE, 0, 0, 640, 480,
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
   printf("ICD %s | %s | RETROGL_NV10=%s | %s\n", (const char *) p_glGetString(P_GL_VERSION),
          (const char *) p_glGetString(P_GL_RENDERER), env ? env : "(unset)",
          nvarg ? "--nv" : "plain");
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
   nv_CPfv = (PFN_CPfv) nvp[0]; nv_CPiv = (PFN_CPiv) nvp[1]; nv_CPf = (PFN_CPf) nvp[2];
   nv_CPi = (PFN_CPi) nvp[3]; nv_CIn = (PFN_CIn) nvp[4]; nv_COut = (PFN_COut) nvp[5];
   nv_FIn = (PFN_FIn) nvp[6]; nv_GInfv = (PFN_GInfv) nvp[7]; nv_GIniv = (PFN_GIniv) nvp[8];
   nv_GOutfv = (PFN_GOutfv) nvp[9]; nv_GOutiv = (PFN_GOutiv) nvp[10];
   nv_GFinfv = (PFN_GFinfv) nvp[11]; nv_GFiniv = (PFN_GFiniv) nvp[12];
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

   /* ---- phase A: no combiner call, the same in every arm ---- */
   begin_step(1); color(0); DRAW(full, nfull); step("A fill", 0);
   begin_step(2); state(0, P_GL_ONE, P_GL_ZERO, 0, 1);
   unit_2d_texgen(0, tex_fall, 0); p_glTexCoord2f(0.0f, 0.5f); DRAW(sparse, nsparse);
   units_off(cube); state(0, P_GL_ONE, P_GL_ZERO, 1, 1); step("A falloff alpha", 0);
   begin_step(3);
   if (cube && dot3) {
      state(1, P_GL_DST_ALPHA, P_GL_ZERO, 0, 1); p_glColor4f(1.0f, 1.0f, 1.0f, 1.0f);
      unit_2d_st(0, tex_nmap); unit1_dot3(); DRAW(sparse, nsparse);
      units_off(cube); state(0, P_GL_ONE, P_GL_ZERO, 1, 1);
   }
   step("A dot3 vertex", !(cube && dot3));
   begin_step(4);
   if (cube && dot3 && pal) {
      state(1, P_GL_DST_ALPHA, P_GL_ZERO, 0, 1); p_glColor4f(1.0f, 1.0f, 1.0f, 1.0f);
      unit_2d_st(0, tex_npal); unit1_dot3(); DRAW(dense, ndense);
      units_off(cube); state(0, P_GL_ONE, P_GL_ZERO, 1, 1);
   }
   step("A dot3 palette", !(cube && dot3 && pal));
   begin_step(5); state(1, P_GL_DST_ALPHA, P_GL_ONE, 1, 0); unit_2d_st(0, tex_diff);
   unit_2d_texgen(1, tex_light, 1); client_colors(1); DRAW(sparse, nsparse);
   units_off(cube); state(0, P_GL_ONE, P_GL_ZERO, 1, 1); step("A diffuse", 0);
   begin_step(6);
   if (cube) {
      color(6); unit_cube(0, 3, 0, lvec); DRAW(sparse, nsparse); units_off(cube);
   }
   step("A cube dropped", !cube);
   begin_step(7);
   if (s2)
      shadow_volume();
   step("A two-sided stencil", !s2);
   begin_step(8); color(8); unit_2d_st(0, tex_diff); DRAW(dense, ndense); units_off(cube);
   step("A plain textured", 0);
   printf("ERR phaseA %x\n", p_glGetError());

   /* ---- phase B: DOOM 3's NV10 passes (only where installed and advertised) ---- */
   if (nvarg && nvext) {
      static const float wh[4] = { 1.0f, 1.0f, 1.0f, 1.0f };
      float fb[4096];
      int nfb;
      p_glGetError();
      begin_step(9);
      if (s2)
         shadow_volume();                            /* combiners disabled */
      step("B shadows (combiners off)", !s2);
      list_state(0);
      p_glEnable(NV_REGISTER_COMBINERS);
      seq_err("enable");
      pass(PA, 0, "B A ambient", 10);
      pass(PP3, 0, "B P3 after A", 11);
      pass(PP1, 0, "B P1 falloff", 12);
      pass(PP2, 0, "B P2 bump.L", 13);
      pass(PP3, 0, "B P3 modulate", 14);
      pass(PP3, 1, "B P3 inverse", 15);
      pass(PP3, 2, "B P3 ignore", 16);
      pass(PP4, 0, "B P4 bump.H", 17);
      pass(PP5, 0, "B P5 specular", 18);
      p_glDisable(NV_REGISTER_COMBINERS);
      seq_err("disable");
      list_end();
      begin_step(19);
      if (s2)
         shadow_volume();
      step("B shadows between", !s2);
      list_state(1);                                 /* the translucent list */
      p_glEnable(NV_REGISTER_COMBINERS);
      pass(PP1, 0, "B P1 translucent", 20);
      pass(PP2, 0, "B P2 translucent", 21);
      pass(PP3, 0, "B P3 translucent", 22);
      pass(PP4, 0, "B P4 translucent", 23);
      pass(PP5, 0, "B P5 translucent", 24);
      p_glDisable(NV_REGISTER_COMBINERS);
      list_end();
      /* a software-fallback bit under combiners: alpha only is drawn with
       * source alpha 0 (counted soft), with RGB dropped */
      p_glEnable(NV_REGISTER_COMBINERS);
      begin_step(25); prog_P1(); state(0, P_GL_ONE, P_GL_ZERO, 0, 1);
      p_glDrawBuffer(P_GL_FRONT_AND_BACK); DRAW(sparse, nsparse); p_glDrawBuffer(P_GL_BACK);
      state(0, P_GL_ONE, P_GL_ZERO, 1, 1); step("B fallback alpha-only", 0);
      begin_step(26); prog_P3(2, wh); state(0, P_GL_ONE, P_GL_ZERO, 1, 1);
      p_glDrawBuffer(P_GL_FRONT_AND_BACK); DRAW(sparse, nsparse); p_glDrawBuffer(P_GL_BACK);
      step("B fallback rgb", 0);
      /* feedback under combiners: the render-mode fallback is NOT converted */
      begin_step(27); state(0, P_GL_ONE, P_GL_ZERO, 0, 1);
      p_glFeedbackBuffer(4096, P_GL_3D, fb); p_glRenderMode(P_GL_FEEDBACK);
      DRAW(dense, ndense); nfb = p_glRenderMode(P_GL_RENDER);
      state(0, P_GL_ONE, P_GL_ZERO, 1, 1);
      check("feedback under combiners", nfb > 0, "values=%d", nfb);
      step("B feedback", 0);
      p_glDisable(NV_REGISTER_COMBINERS);
      /* combiners off again: drawn as before, textured */
      begin_step(28); color(8); unit_2d_st(0, tex_diff); DRAW(dense, ndense); units_off(cube);
      step("B off again", 0);
      printf("ERR phaseB %x\n", p_glGetError());
      nv_forms_and_getters();
      nv_errors();
      nv_attrib_and_lists();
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
