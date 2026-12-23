/*
** v2iter.c - the iterated-colour and FPU black-box test for a Voodoo 2 Glide: draw fixed scenes
** with FRACTIONAL vertex colours through ANY Glide 2 or Glide 3 DLL, read every frame back, and
** log the x87 FPU control and status words around every Glide call that might touch them.
**
** MIT licence. retro-agent, Voodoo 2 lane (clean-room stack), written 2026-12-22 for .243
** (Compaq Deskpro 2000, P54C 166, Windows 98 SE, Voodoo 2 12 MB). A sibling of ../v2dither
** (same rules): no Glide header and no 3dfx code. The entry points are found with GetProcAddress by
** their stdcall-decorated names (_grFoo@N) and the constants are the documented Glide API values,
** written out below. 3dfx's DLLs are only loaded and called.
**
**   V2ITER <2|3> <tag>
**
** loads glide2x.dll (2) or glide3x.dll (3) the normal way - beside the exe first, then SYSTEM -
** opens 640x480 (Glide 2 with hWnd 0; Glide 3 with a hidden window of its own) and writes beside
** the exe:
**   <tag>.LOG       which DLL loaded (path and size), "fpu <where> cw=.... sw=...." lines, every
**                   frame's settings and FNV-1a checksum, and "done" last
**   <tag><nn>.RAW   frame nn: a 32-byte header + 640x480 RGB 565 as grLfbReadRegion returns it
**
** THE FPU. The process starts by logging the control word Windows gave it, then sets 0x027F - the
** state an MSVC program starts in (53-bit precision, round to nearest, every exception masked) -
** and logs the control word (fnstcw) and status word (fnstsw) after LoadLibrary, grGlideInit,
** grSstQueryHardware, grSstSelect, grSstWinOpen, the state calls, the texture download, the first
** grDrawTriangle, the first grBufferSwap, grSstWinClose and grGlideShutdown, and before and after
** every frame. Frames then run under control words a game may set (FRAMES below): 0x027F, 0x037F
** (64-bit), 0x007F (24-bit, nearest), 0x0C7F (24-bit, chop), 0x0E7F (53-bit, chop), and "inherit"
** (whatever the DLL left after it opened). So the log shows whether a Glide sets the control word,
** and the frames show whether its output depends on it.
**
** THE COLOURS. Every vertex colour is precomputed ONCE, at start-up under 0x027F, before the DLL
** is loaded - so both DLLs, and every frame, get bit-identical floats. Four colour modes:
**   exact   the colours as computed: fractional (37.3, 200.71, ...)
**   model   R, G and A as the float-bias trick "+2^15, keep bits 8-15" gives them (the fraction
**           dropped), B as "+2^23, keep bits 0-7" (rounded to nearest) - what the fork's packed-
**           colour triangle setup (GLIDE_PACKED_RGB) sends the chip, under round-to-nearest
**   round   every channel rounded to the nearest integer (floor(v + 0.5))
**   floor   every channel truncated down (floor(v))
** "model", "round" and "floor" hand the DLL WHOLE numbers, which every Glide passes on exactly,
** however it converts. So comparing a DLL's exact frame with its own model/round/floor frames
** says what it does with a fraction, black-box.
**
** THE SCENE (one 640x480 frame, regions with their own clip window):
**   y   0-127  comb: 32 rows x 4 px, each a 640-px Gouraud gradient whose start colour carries a
**              different fraction per row and channel (R k/32, G (11k mod 32)/32, B (19k mod 32)/32)
**              - with dither off, where each row steps from one 565 value to the next pins its
**              start value to a fraction of a step
**   y 128-255  192 triangles of six shapes (long thin both ways, tiny, medium, large, sub-pixel
**              unsnapped), random fractional colours; shapes 0-4 snapped as Glide programs do
**              (+3*2^18, a 1/16-pixel grid)
**   y 256-383  five 128-px columns, textured (a 64x64 RGB 565 texture, bilinear):
**              modulate (colour = iterated x texture), opaque; modulate with iterated alpha,
**              SRC_ALPHA/ONE_MINUS_SRC_ALPHA; modulate ONE/ONE; untextured "particles" with
**              iterated colour and alpha, SRC_ALPHA/ONE_MINUS_SRC_ALPHA; and the same textured
**              blend with WHOLE-number colours and alpha (a control: equal unless the combine or
**              blend registers differ)
**   y 384-447  alpha comb: 16 rows, white with an iterated alpha 64+f .. 96+f (f = k/16) over
**              black, SRC_ALPHA/ONE_MINUS_SRC_ALPHA - the alpha fraction, read the same way
**   y 448-479  flat values: v - 0.001, v - 0.5, v - 0.25, v + 0.001 at the 565 steps v = 48, 80,
**              ... 240; out of range (255.5, 255.999, 256, 300, -0.5, -10); a whole-number Gouraud
**              control; and the 256 byte colours after a GL-style round trip (k / 255.0f * 255.0f,
**              rounded to float at each step)
**
** Every frame starts from black: the clip window is reset to the whole screen before
** grBufferClear, which clears only the clip window (v2iter 1, 2026-12-22, left it at the last
** region's, so its alpha comb blended over the previous frame's and drifted from frame 2 on).
**
** SCENE B (v2iter 3, 2026-12-23), frames 15-20: POINTS AND LINES (grDrawPoint, grDrawLine), which
** a Glide sends through its own paths, not the triangle setup. Built after scene A from the same
** LCG, so frames 0-14 are v2iter 2's, pixel for pixel. Untextured, iterated colour:
**   y   0- 95  48 horizontal Gouraud lines (y = 2k + 0.5), the comb's colours and fractions
**   y  96-191  96 lines in every direction and length, random fractional colours, snapped
**   y 192-287  3,840 points on a 4-px grid, random fractional colours
**   y 288-319  points in 4x2 blocks at the 565 steps (v - 0.5, -0.25, -0.001, +0.001, +0.25, +0.5)
**              and out of range (255.5, 255.999, 256, 300, -0.5, -10: all three channels, and R
**              alone with G 128, B 64)
**   y 320-351  lines with the same out-of-range colours, flat and as gradients that cross the range
**   y 352-415  lines with iterated fractional alpha over a grey quad, SRC_ALPHA/ONE_MINUS_SRC_ALPHA
**   y 416-479  points with random fractional colour and alpha over a grey quad, the same blend
**
** Deterministic: no timer, no random source but a fixed LCG. No C runtime: kernel32 + user32 only.
** Built for a P54C by build.sh (no CMOV, MMX, SSE, FCOMI).
*/
#include <windows.h>
#include <stdarg.h>

#define W 640
#define H 480

/* ---- the Glide API values used (glide.h of the Glide 2.x and 3.x SDKs) ------------------- */
#define GR_RESOLUTION_640x480 0x7
#define GR_REFRESH_60Hz       0x0
#define GR_COLORFORMAT_ARGB   0x0
#define GR_ORIGIN_UPPER_LEFT  0x0
#define GR_BUFFER_BACKBUFFER  0x1
#define GR_DITHER_DISABLE     0x0
#define GR_DITHER_2x2         0x1
#define GR_DITHER_4x4         0x2
#define CF_ZERO   0x0      /* GR_COMBINE_FUNCTION_ */
#define CF_LOCAL  0x1
#define CF_SCALE_OTHER 0x3
#define CX_NONE   0x0      /* GR_COMBINE_FACTOR_ */
#define CX_LOCAL  0x1
#define CL_ITERATED 0x0    /* GR_COMBINE_LOCAL_ */
#define CO_ITERATED 0x0    /* GR_COMBINE_OTHER_ */
#define CO_TEXTURE 0x1
#define CO_NONE   0x2
#define GR_CMP_ALWAYS         0x7
#define B_ZERO   0x0
#define B_SA     0x1      /* GR_BLEND_SRC_ALPHA */
#define B_ONE    0x4
#define B_OMSA   0x5      /* GR_BLEND_ONE_MINUS_SRC_ALPHA */
#define GR_TMU0  0x0
#define GR_MIPMAPLEVELMASK_BOTH 0x3
#define GR_TEXTUREFILTER_BILINEAR 0x1
#define GR_TEXTURECLAMP_WRAP 0x0
#define GR_MIPMAP_DISABLE 0x0
#define GR_TEXFMT_RGB_565 0xa
#define G2_LOD_64      0x2      /* Glide 2 GR_LOD_64 */
#define G2_ASPECT_1x1  0x3      /* Glide 2 GR_ASPECT_1x1 */
#define G3_LOD_LOG2_64 0x6      /* Glide 3 GR_LOD_LOG2_64 */
#define G3_ASPECT_LOG2_1x1 0x0
#define GR_PARAM_XY      0x01   /* Glide 3 grVertexLayout */
#define GR_PARAM_Q       0x04
#define GR_PARAM_A       0x10
#define GR_PARAM_RGB     0x20
#define GR_PARAM_ST0     0x40
#define GR_PARAM_ENABLE  0x01
#define GR_VERSION       0xa4   /* Glide 3 grGetString */
#define SNAP 786432.0f          /* 3*2^18: x + SNAP - SNAP lands on a 1/16-pixel grid */

/* Glide 2's GrVertex (x, y, z, r, g, b, ooz, a, oow, then 3 TMUs of s/w t/w 1/w). Glide 3 is told
** the same layout with grVertexLayout: XY 0, RGB 12, A 28, Q 32, ST0 36. */
typedef struct { float x, y, z, r, g, b, ooz, a, oow, tmu[9]; } Vtx;
typedef struct { int smallLod, largeLod, aspect, format; void *data; } TexInfo;

typedef void  (__stdcall *fv0)(void);
typedef int   (__stdcall *fi1)(int);
typedef void  (__stdcall *fv1)(int);
typedef void  (__stdcall *fv3)(int, int, int);
typedef void  (__stdcall *fv4)(int, int, int, int);
typedef void  (__stdcall *fv5)(int, int, int, int, int);
typedef void  (__stdcall *fv7)(int, int, int, int, int, int, int);
typedef int   (__stdcall *fptr)(void *);
typedef void  (__stdcall *fvptr)(char *);
typedef const char *(__stdcall *fstr)(int);
typedef unsigned long (__stdcall *fu1)(int);
typedef void  (__stdcall *ftex)(int, unsigned long, unsigned long, TexInfo *);
typedef unsigned long (__stdcall *fopen7)(unsigned long, int, int, int, int, int, int);
typedef void  (__stdcall *ftri)(const void *, const void *, const void *);
typedef void  (__stdcall *fpt)(const void *);
typedef void  (__stdcall *fln)(const void *, const void *);
typedef int   (__stdcall *fread7)(int, unsigned long, unsigned long, unsigned long, unsigned long,
                                  unsigned long, void *);

static struct {
    fv0 init, shut, idle, fin, close2;
    fv1 close3, swap;
    fptr query;
    fi1 sel;
    fopen7 open;
    ftri tri;
    fpt point;
    fln line;
    fv5 ccomb, acomb;
    fv4 blendf, clip;
    fv1 dither, dbmode, dmask, cull, atest, fog, chroma;
    fv3 clear, vlayout, tfilter, tclamp, tmipmap;
    fv7 tcomb;
    fu1 tminaddr;
    ftex tdownload, tsource;
    fread7 read;
    fvptr version2;
    fstr string3;
} G;

static int api;                 /* 2 or 3 */
static HMODULE glide;
static HANDLE logf;
static char dir[MAX_PATH], tag[16];
static unsigned short *px;

static void lg(const char *fmt, ...)
{
    char line[600];
    DWORD n;
    int k;
    va_list ap;
    va_start(ap, fmt);
    k = wvsprintfA(line, fmt, ap);
    va_end(ap);
    if (k < 0) k = 0;
    if (k > (int)sizeof line - 3) k = sizeof line - 3;
    line[k++] = '\r';
    line[k++] = '\n';
    WriteFile(logf, line, (DWORD)k, &n, NULL);
    FlushFileBuffers(logf);
}

/* ---- the x87 control and status words ------------------------------------------------------ */
static unsigned short fpu_cw(void)
{
    unsigned short w;
    __asm__ __volatile__("fnstcw %0" : "=m"(w));
    return w;
}

static unsigned short fpu_sw(void)
{
    unsigned short w;
    __asm__ __volatile__("fnstsw %0" : "=m"(w));
    return w;
}

static void fpu_set(unsigned short w)
{
    __asm__ __volatile__("fnclex\n\tfldcw %0" : : "m"(w));
}

static void fpu_log(const char *where)
{
    unsigned short c = fpu_cw(), s = fpu_sw();   /* read first: lg() itself uses no FPU */
    lg("fpu %s cw=%04x sw=%04x", where, (unsigned)c, (unsigned)s);
}

static void *sym(const char *name)
{
    FARPROC p = GetProcAddress(glide, name);
    if (!p) lg("MISSING %s", name);
    return (void *)p;
}

static void env(const char *name)
{
    char v[128];
    DWORD n = GetEnvironmentVariableA(name, v, sizeof v);
    if (n && n < sizeof v) lg("env %s=%s", name, v);
    else lg("env %s (unset)", name);
}

/* ---- the scene, built once ------------------------------------------------------------------ */
#define MAXV 16384
#define MAXOP 16384
enum { OP_TRI, OP_BLEND, OP_CC, OP_AC, OP_CLIP, OP_POINT, OP_LINE };
typedef struct { int t, p[5]; } Op;
enum { M_EXACT, M_MODEL, M_ROUND, M_FLOOR, NMODES };
static const char *mode_name[NMODES] = { "exact", "model", "round", "floor" };

static Vtx *VX[NMODES];         /* the vertex pool, once per colour mode */
static int nv, nop, overflow;
static int nopA;                /* ops [0, nopA) are scene A (frames 0-14), [nopA, nop) scene B */
static Op *OPS;
static unsigned long lcg = 0x2610u;
static unsigned short tex[64 * 64];

static float rnd(void)          /* [0, 1) with 24 bits */
{
    lcg = lcg * 1664525u + 1013904223u;
    return (float)(lcg >> 8) * (1.0f / 16777216.0f);
}

static float snapv(float v)
{
    volatile float t = v + SNAP;
    return t - SNAP;
}

static float grid256(float v)   /* the nearest lower 1/256: an unsnapped sub-pixel position */
{
    int i = (int)(v * 256.0f);
    return (float)i * (1.0f / 256.0f);
}

static int vtx(float x, float y, float r, float g, float b, float a, float s, float t)
{
    Vtx *v;
    int i;
    if (nv >= MAXV) { overflow = 1; return 0; }
    v = &VX[M_EXACT][nv];
    for (i = 0; i < 9; i++) v->tmu[i] = 0.0f;
    v->x = x; v->y = y; v->z = 0.0f;
    v->r = r; v->g = g; v->b = b; v->a = a;
    v->ooz = 0.0f; v->oow = 1.0f;
    v->tmu[0] = s; v->tmu[1] = t; v->tmu[2] = 1.0f;
    return nv++;
}

static void op(int t, int a, int b, int c, int d, int e)
{
    if (nop >= MAXOP) { overflow = 1; return; }
    OPS[nop].t = t;
    OPS[nop].p[0] = a; OPS[nop].p[1] = b; OPS[nop].p[2] = c; OPS[nop].p[3] = d; OPS[nop].p[4] = e;
    nop++;
}

static void tri(int a, int b, int c) { op(OP_TRI, a, b, c, 0, 0); }
static void point(int a) { op(OP_POINT, a, 0, 0, 0, 0); }
static void line(int a, int b) { op(OP_LINE, a, b, 0, 0, 0); }
static void blend(int sf, int df) { op(OP_BLEND, sf, df, B_ONE, B_ZERO, 0); }
static void clip(int x0, int y0, int x1, int y1) { op(OP_CLIP, x0, y0, x1, y1, 0); }
static void untextured(void)
{
    op(OP_CC, CF_LOCAL, CX_NONE, CL_ITERATED, CO_NONE, 0);
    op(OP_AC, CF_LOCAL, CX_NONE, CL_ITERATED, CO_NONE, 0);
}
static void modulate(int texalpha)  /* Quake II's GL_MODULATE through a MiniGL: iterated x texture */
{
    op(OP_CC, CF_SCALE_OTHER, CX_LOCAL, CL_ITERATED, CO_TEXTURE, 0);
    if (texalpha) op(OP_AC, CF_SCALE_OTHER, CX_LOCAL, CL_ITERATED, CO_TEXTURE, 0);
    else op(OP_AC, CF_LOCAL, CX_NONE, CL_ITERATED, CO_NONE, 0);
}

/* a w x h rectangle, colour linear in x: c0 at the left edge, c1 at the right; s, t follow x, y */
static void hquad(float x0, float y0, float x1, float y1, const float c0[4], const float c1[4])
{
    int a = vtx(x0, y0, c0[0], c0[1], c0[2], c0[3], x0, y0);
    int b = vtx(x1, y0, c1[0], c1[1], c1[2], c1[3], x1, y0);
    int c = vtx(x1, y1, c1[0], c1[1], c1[2], c1[3], x1, y1);
    int d = vtx(x0, y1, c0[0], c0[1], c0[2], c0[3], x0, y1);
    tri(a, b, c);
    tri(a, c, d);
}

static void flatq(float x0, float y0, float x1, float y1, float r, float g, float b, float a)
{
    float c[4];
    c[0] = r; c[1] = g; c[2] = b; c[3] = a;
    hquad(x0, y0, x1, y1, c, c);
}

/* a quad with its own colour at each corner and texture coordinates s = 2x + s0, t = 2y + t0 */
static void cquad(float x0, float y0, float x1, float y1, const float *c4x4, float s0, float t0)
{
    int a = vtx(x0, y0, c4x4[0], c4x4[1], c4x4[2], c4x4[3], 2.0f * x0 + s0, 2.0f * y0 + t0);
    int b = vtx(x1, y0, c4x4[4], c4x4[5], c4x4[6], c4x4[7], 2.0f * x1 + s0, 2.0f * y0 + t0);
    int c = vtx(x1, y1, c4x4[8], c4x4[9], c4x4[10], c4x4[11], 2.0f * x1 + s0, 2.0f * y1 + t0);
    int d = vtx(x0, y1, c4x4[12], c4x4[13], c4x4[14], c4x4[15], 2.0f * x0 + s0, 2.0f * y1 + t0);
    tri(a, b, c);
    tri(a, c, d);
}

static void build_texture(void)
{
    int x, y;
    for (y = 0; y < 64; y++)
        for (x = 0; x < 64; x++) {
            unsigned r = (unsigned)(x * 31 / 63), g = (unsigned)(16 + y * 47 / 63);
            unsigned b = (unsigned)(((x ^ y) & 15) + 12);
            tex[y * 64 + x] = (unsigned short)((r << 11) | (g << 5) | b);
        }
}

static void build_scene(void)
{
    int i, j, k;
    float c0[4], c1[4], c4[16];

    /* y 0-127: the comb -------------------------------------------------------------------- */
    clip(0, 0, 640, 128);
    untextured();
    blend(B_ONE, B_ZERO);
    for (k = 0; k < 32; k++) {
        float fr = (float)k / 32.0f, fg = (float)((k * 11) & 31) / 32.0f;
        float fb = (float)((k * 19) & 31) / 32.0f, fa = (float)((k * 7) & 31) / 32.0f;
        c0[0] = 32.0f + fr; c0[1] = 64.0f + fg; c0[2] = 96.0f + fb; c0[3] = 128.0f + fa;
        c1[0] = 56.0f + fr; c1[1] = 80.0f + fg; c1[2] = 120.0f + fb; c1[3] = 192.0f + fa;
        hquad(0.0f, (float)(4 * k), 640.0f, (float)(4 * k + 4), c0, c1);
    }

    /* y 128-255: six shapes, random fractional colours ------------------------------------- */
    clip(0, 128, 640, 256);
    for (i = 0; i < 192; i++) {
        int kind = i % 6, v[3];
        float x[3], y[3], cx, cy, s;
        cx = 20.0f + rnd() * 600.0f;
        cy = 128.0f + rnd() * 128.0f;
        switch (kind) {
        case 0:                                   /* long, thin, nearly horizontal */
            s = 200.0f + rnd() * 400.0f;
            x[0] = cx - s / 2; y[0] = cy;
            x[1] = cx + s / 2; y[1] = cy + (rnd() - 0.5f) * 8.0f;
            x[2] = cx - s / 2 + rnd() * 4.0f; y[2] = cy + 0.5f + rnd() * 3.0f;
            break;
        case 1:                                   /* long, thin, nearly vertical */
            s = 60.0f + rnd() * 120.0f;
            x[0] = cx; y[0] = cy - s / 2;
            x[1] = cx + (rnd() - 0.5f) * 6.0f; y[1] = cy + s / 2;
            x[2] = cx + 0.5f + rnd() * 3.0f; y[2] = cy - s / 2 + rnd() * 4.0f;
            break;
        case 2:                                   /* tiny */
            for (j = 0; j < 3; j++) { x[j] = cx + (rnd() - 0.5f) * 4.0f; y[j] = cy + (rnd() - 0.5f) * 4.0f; }
            break;
        case 3:                                   /* medium */
            for (j = 0; j < 3; j++) { x[j] = cx + (rnd() - 0.5f) * 80.0f; y[j] = cy + (rnd() - 0.5f) * 80.0f; }
            break;
        case 4:                                   /* large */
            for (j = 0; j < 3; j++) { x[j] = cx + (rnd() - 0.5f) * 300.0f; y[j] = cy + (rnd() - 0.5f) * 300.0f; }
            break;
        default:                                  /* medium, sub-pixel and NOT snapped */
            for (j = 0; j < 3; j++) { x[j] = cx + (rnd() - 0.5f) * 60.0f; y[j] = cy + (rnd() - 0.5f) * 60.0f; }
            break;
        }
        for (j = 0; j < 3; j++) {
            float r, g, b, a;
            r = rnd() * 255.0f;
            g = rnd() * 255.0f;
            b = rnd() * 255.0f;
            a = rnd() * 255.0f;
            if (kind < 5) { x[j] = snapv(x[j]); y[j] = snapv(y[j]); }
            else { x[j] = grid256(x[j]); y[j] = grid256(y[j]); }
            v[j] = vtx(x[j], y[j], r, g, b, a, 0.0f, 0.0f);
        }
        tri(v[0], v[1], v[2]);
    }

    /* y 256-383: textured columns ---------------------------------------------------------- */
    for (k = 0; k < 5; k++) {
        float x0 = 128.0f * (float)k, y0 = 256.0f;
        clip(128 * k, 256, 128 * k + 128, 384);
        if (k == 3) {                             /* particles over an untextured gradient */
            untextured();
            blend(B_ONE, B_ZERO);
            c0[0] = 20; c0[1] = 40; c0[2] = 60; c0[3] = 255;
            c1[0] = 148; c1[1] = 104; c1[2] = 60; c1[3] = 255;
            hquad(x0, y0, x0 + 128, y0 + 128, c0, c1);
            blend(B_SA, B_OMSA);
            for (i = 0; i < 96; i++) {
                float px0, py0, sz, pc[12];
                int v[3], q;
                px0 = x0 + 4.0f + rnd() * 116.0f;
                py0 = y0 + 4.0f + rnd() * 116.0f;
                sz = 3.0f + rnd() * 6.0f;
                for (q = 0; q < 12; q++) pc[q] = (q & 3) == 3 ? 20.0f + rnd() * 230.0f : 40.0f + rnd() * 215.0f;
                v[0] = vtx(snapv(px0), snapv(py0), pc[0], pc[1], pc[2], pc[3], 0, 0);
                v[1] = vtx(snapv(px0 + sz), snapv(py0), pc[4], pc[5], pc[6], pc[7], 0, 0);
                v[2] = vtx(snapv(px0), snapv(py0 + sz), pc[8], pc[9], pc[10], pc[11], 0, 0);
                tri(v[0], v[1], v[2]);
            }
            continue;
        }
        if (k != 0) {                             /* an opaque textured background, whole numbers */
            modulate(0);
            blend(B_ONE, B_ZERO);
            for (i = 0; i < 16; i++) c4[i] = 255.0f;
            cquad(x0, y0, x0 + 128, y0 + 128, c4, 0.0f, 0.0f);
        }
        if (k == 0) { modulate(0); blend(B_ONE, B_ZERO); }
        else if (k == 1 || k == 4) { modulate(1); blend(B_SA, B_OMSA); }
        else { modulate(0); blend(B_ONE, B_ONE); }
        for (j = 0; j < 4; j++)
            for (i = 0; i < 4; i++) {
                int q;
                for (q = 0; q < 4; q++) {
                    if (k == 4) {                 /* the control: whole numbers */
                        c4[q * 4 + 0] = (float)(int)(40 + rnd() * 215);
                        c4[q * 4 + 1] = (float)(int)(40 + rnd() * 215);
                        c4[q * 4 + 2] = (float)(int)(40 + rnd() * 215);
                        c4[q * 4 + 3] = (float)(int)(30 + rnd() * 200);
                    } else if (k == 2) {          /* additive: dim */
                        c4[q * 4 + 0] = 10 + rnd() * 70;
                        c4[q * 4 + 1] = 10 + rnd() * 70;
                        c4[q * 4 + 2] = 10 + rnd() * 70;
                        c4[q * 4 + 3] = 255.0f;
                    } else {
                        c4[q * 4 + 0] = 40 + rnd() * 215;
                        c4[q * 4 + 1] = 40 + rnd() * 215;
                        c4[q * 4 + 2] = 40 + rnd() * 215;
                        c4[q * 4 + 3] = k == 1 ? 30 + rnd() * 200 : 255.0f;
                    }
                }
                {
                    float s0, t0;
                    s0 = rnd() * 64.0f;
                    t0 = rnd() * 64.0f;
                    cquad(x0 + 32 * i, y0 + 32 * j, x0 + 32 * i + 32, y0 + 32 * j + 32, c4, s0, t0);
                }
            }
    }

    /* y 384-447: the alpha comb ------------------------------------------------------------ */
    clip(0, 384, 640, 448);
    untextured();
    blend(B_SA, B_OMSA);
    for (k = 0; k < 16; k++) {
        float f = (float)k / 16.0f;
        c0[0] = c0[1] = c0[2] = 255.0f; c0[3] = 64.0f + f;
        c1[0] = c1[1] = c1[2] = 255.0f; c1[3] = 96.0f + f;
        hquad(0.0f, (float)(384 + 4 * k), 640.0f, (float)(388 + 4 * k), c0, c1);
    }

    /* y 448-479: flat values --------------------------------------------------------------- */
    blend(B_ONE, B_ZERO);
    clip(0, 448, 160, 480);                       /* just around the 565 steps */
    for (k = 0; k < 7; k++) {
        static const float d[4] = { -0.001f, -0.5f, -0.25f, 0.001f };
        float v = 48.0f + 32.0f * (float)k;
        for (j = 0; j < 4; j++)
            flatq(20.0f * (float)k, 448.0f + 8.0f * (float)j, 20.0f * (float)k + 20.0f, 456.0f + 8.0f * (float)j,
                  v + d[j], v + d[j], v + d[j], 255.0f);
    }
    clip(160, 448, 320, 480);                     /* out of range */
    {
        static const float o[6] = { 255.5f, 255.999f, 256.0f, 300.0f, -0.5f, -10.0f };
        for (k = 0; k < 6; k++) {
            flatq(160.0f + 26.0f * (float)k, 448.0f, 186.0f + 26.0f * (float)k, 464.0f, o[k], o[k], o[k], 255.0f);
            flatq(160.0f + 26.0f * (float)k, 464.0f, 186.0f + 26.0f * (float)k, 480.0f, o[k], 128.0f, 64.0f, 255.0f);
        }
    }
    clip(320, 448, 480, 480);                     /* a whole-number Gouraud control */
    c0[0] = 0; c0[1] = 32; c0[2] = 255; c0[3] = 255;
    c1[0] = 255; c1[1] = 224; c1[2] = 0; c1[3] = 255;
    hquad(320.0f, 448.0f, 480.0f, 464.0f, c0, c1);
    c0[0] = 17; c0[1] = 200; c0[2] = 33; c1[0] = 241; c1[1] = 9; c1[2] = 190;
    hquad(320.0f, 464.0f, 480.0f, 480.0f, c0, c1);
    clip(480, 448, 640, 480);                     /* byte colours after a GL-style round trip */
    for (k = 0; k < 256; k++) {
        volatile float u, v;
        u = (float)k / 255.0f;
        v = u * 255.0f;
        flatq(480.0f + 10.0f * (float)(k & 15), 448.0f + 2.0f * (float)(k >> 4),
              490.0f + 10.0f * (float)(k & 15), 450.0f + 2.0f * (float)(k >> 4), v, v, v, 255.0f);
    }
}

/* ---- scene B: points and lines (frames 15-20) ----------------------------------------------- */
static void block_points(float x0, float y0, int w, int h, float r, float g, float b, float a)
{
    int i, j;
    for (j = 0; j < h; j++)
        for (i = 0; i < w; i++)
            point(vtx(x0 + (float)i + 0.5f, y0 + (float)j + 0.5f, r, g, b, a, 0, 0));
}

static void build_scene_b(void)
{
    int i, j, k;
    float c0[4], c1[4];
    static const float oor[6] = { 255.5f, 255.999f, 256.0f, 300.0f, -0.5f, -10.0f };

    nopA = nop;
    untextured();
    blend(B_ONE, B_ZERO);

    /* y 0-95: the comb as lines */
    clip(0, 0, 640, 96);
    for (k = 0; k < 48; k++) {
        float fr = (float)(k & 31) / 32.0f, fg = (float)((k * 11) & 31) / 32.0f;
        float fb = (float)((k * 19) & 31) / 32.0f;
        float y = (float)(2 * k) + 0.5f;
        c0[0] = 32.0f + fr; c0[1] = 64.0f + fg; c0[2] = 96.0f + fb;
        c1[0] = 56.0f + fr; c1[1] = 80.0f + fg; c1[2] = 120.0f + fb;
        line(vtx(0.5f, y, c0[0], c0[1], c0[2], 255.0f, 0, 0), vtx(639.5f, y, c1[0], c1[1], c1[2], 255.0f, 0, 0));
    }

    /* y 96-191: lines in every direction and length, snapped */
    clip(0, 96, 640, 192);
    for (i = 0; i < 96; i++) {
        float x0, y0, x1, y1, ang, len;
        x0 = 8.0f + rnd() * 624.0f;
        y0 = 100.0f + rnd() * 88.0f;
        ang = rnd() * 6.2831853f;
        len = (i % 3 == 0) ? 2.0f + rnd() * 8.0f : 20.0f + rnd() * 300.0f;
        {
            /* cos/sin without a C runtime: a short series is enough for a direction */
            float a2 = ang - 3.14159265f, s2 = a2 * a2;
            float cs = -(1.0f - s2 / 2 + s2 * s2 / 24 - s2 * s2 * s2 / 720 + s2 * s2 * s2 * s2 / 40320);
            float sn = -(a2 - a2 * s2 / 6 + a2 * s2 * s2 / 120 - a2 * s2 * s2 * s2 / 5040 + a2 * s2 * s2 * s2 * s2 / 362880);
            x1 = x0 + cs * len;
            y1 = y0 + sn * len * 0.3f;
        }
        /* both ends on the screen, inside the region: Glide does not clip a vertex */
        if (x1 < 1.0f) x1 = 1.0f;
        if (x1 > 638.0f) x1 = 638.0f;
        if (y1 < 97.0f) y1 = 97.0f;
        if (y1 > 190.0f) y1 = 190.0f;
        line(vtx(snapv(x0), snapv(y0), rnd() * 255.0f, rnd() * 255.0f, rnd() * 255.0f, 255.0f, 0, 0),
             vtx(snapv(x1), snapv(y1), rnd() * 255.0f, rnd() * 255.0f, rnd() * 255.0f, 255.0f, 0, 0));
    }

    /* y 192-287: a grid of points, random fractional colours */
    clip(0, 192, 640, 288);
    for (j = 0; j < 24; j++)
        for (i = 0; i < 160; i++)
            point(vtx(4.0f * (float)i + 1.5f, 192.0f + 4.0f * (float)j + 1.5f,
                      rnd() * 255.0f, rnd() * 255.0f, rnd() * 255.0f, 255.0f, 0, 0));

    /* y 288-319: points at the 565 steps, and out of range */
    clip(0, 288, 640, 320);
    for (k = 0; k < 7; k++) {
        static const float d[6] = { -0.5f, -0.25f, -0.001f, 0.001f, 0.25f, 0.5f };
        float v = 48.0f + 32.0f * (float)k;
        for (j = 0; j < 6; j++)
            block_points(40.0f * (float)k + 4.0f * (float)j, 288.0f, 4, 2, v + d[j], v + d[j], v + d[j], 255.0f);
        for (j = 0; j < 6; j++)          /* green steps every 4 */
            block_points(40.0f * (float)k + 4.0f * (float)j, 292.0f, 4, 2, 0.0f, v + 2.0f + d[j], 0.0f, 255.0f);
    }
    for (k = 0; k < 6; k++) {
        block_points(320.0f + 48.0f * (float)k, 288.0f, 8, 4, oor[k], oor[k], oor[k], 255.0f);
        block_points(320.0f + 48.0f * (float)k, 296.0f, 8, 4, oor[k], 128.0f, 64.0f, 255.0f);
        block_points(320.0f + 48.0f * (float)k, 304.0f, 8, 4, 64.0f, oor[k], 128.0f, 255.0f);
        block_points(320.0f + 48.0f * (float)k, 312.0f, 8, 4, 128.0f, 64.0f, oor[k], 255.0f);
    }

    /* y 320-351: lines with out-of-range colours */
    clip(0, 320, 640, 352);
    for (k = 0; k < 6; k++) {
        float y = 320.0f + 2.0f * (float)k + 0.5f;
        line(vtx(0.5f, y, oor[k], oor[k], oor[k], 255.0f, 0, 0), vtx(639.5f, y, oor[k], oor[k], oor[k], 255.0f, 0, 0));
        line(vtx(0.5f, y + 12.0f, oor[k], 128.0f, 64.0f, 255.0f, 0, 0),
             vtx(639.5f, y + 12.0f, 64.0f, oor[k], 128.0f, 255.0f, 0, 0));
    }
    for (k = 0; k < 4; k++) {           /* gradients that cross out of the range and back */
        float y = 344.0f + 2.0f * (float)k + 0.5f;
        line(vtx(0.5f, y, -10.0f + (float)k * 0.25f, 300.0f, 128.0f + (float)k * 0.5f, 255.0f, 0, 0),
             vtx(639.5f, y, 300.0f, -10.0f + (float)k * 0.375f, 128.0f, 255.0f, 0, 0));
    }

    /* y 352-415: lines with iterated fractional alpha over grey */
    clip(0, 352, 640, 416);
    flatq(0.0f, 352.0f, 640.0f, 416.0f, 96.0f, 96.0f, 96.0f, 255.0f);
    blend(B_SA, B_OMSA);
    for (k = 0; k < 32; k++) {
        float f = (float)k / 32.0f, y = 352.0f + 2.0f * (float)k + 0.5f;
        line(vtx(0.5f, y, 250.0f, 200.0f + f, 40.0f + f, 32.0f + f, 0, 0),
             vtx(639.5f, y, 250.0f, 200.0f + f, 40.0f + f, 224.0f + f, 0, 0));
    }

    /* y 416-479: points with fractional colour and alpha over grey */
    clip(0, 416, 640, 480);
    blend(B_ONE, B_ZERO);
    flatq(0.0f, 416.0f, 640.0f, 480.0f, 96.0f, 96.0f, 96.0f, 255.0f);
    blend(B_SA, B_OMSA);
    for (j = 0; j < 16; j++)
        for (i = 0; i < 160; i++)
            point(vtx(4.0f * (float)i + 1.5f, 416.0f + 4.0f * (float)j + 1.5f,
                      rnd() * 255.0f, rnd() * 255.0f, rnd() * 255.0f, rnd() * 255.0f, 0, 0));
}

/* ---- the colour modes: whole numbers made from the exact floats, once ----------------------- */
static float fl(float v)
{
    int i = (int)v;
    if ((float)i > v) i--;
    return (float)i;
}

static float pack_hi(float v)   /* +2^15, keep mantissa bits 8-15 (the packed R, G and A) */
{
    volatile float t = v + 32768.0f;
    union { float f; unsigned long u; } c;
    c.f = t;
    return (float)((c.u >> 8) & 0xFF);
}

static float pack_lo(float v)   /* +2^23, keep mantissa bits 0-7 (the packed B) */
{
    volatile float t = v + 8388608.0f;
    union { float f; unsigned long u; } c;
    c.f = t;
    return (float)(c.u & 0xFF);
}

static void make_modes(void)
{
    int m, i;
    for (m = 1; m < NMODES; m++)
        for (i = 0; i < nv; i++) {
            const Vtx *s = &VX[M_EXACT][i];
            Vtx *d = &VX[m][i];
            int k;
            for (k = 0; k < 9; k++) d->tmu[k] = s->tmu[k];
            d->x = s->x; d->y = s->y; d->z = s->z; d->ooz = s->ooz; d->oow = s->oow;
            if (m == M_MODEL) {
                d->r = pack_hi(s->r); d->g = pack_hi(s->g); d->b = pack_lo(s->b); d->a = pack_hi(s->a);
            } else if (m == M_ROUND) {
                d->r = fl(s->r + 0.5f); d->g = fl(s->g + 0.5f); d->b = fl(s->b + 0.5f); d->a = fl(s->a + 0.5f);
            } else {
                d->r = fl(s->r); d->g = fl(s->g); d->b = fl(s->b); d->a = fl(s->a);
            }
        }
}

/* ---- drawing -------------------------------------------------------------------------------- */
static int tri_logged, point_logged, line_logged;

static void replay(const Vtx *v, int from, int to)
{
    int i;
    for (i = from; i < to; i++) {
        const Op *o = &OPS[i];
        switch (o->t) {
        case OP_TRI:
            G.tri(&v[o->p[0]], &v[o->p[1]], &v[o->p[2]]);
            if (!tri_logged) { tri_logged = 1; fpu_log("after-first-grDrawTriangle"); }
            break;
        case OP_POINT:
            G.point(&v[o->p[0]]);
            if (!point_logged) { point_logged = 1; fpu_log("after-first-grDrawPoint"); }
            break;
        case OP_LINE:
            G.line(&v[o->p[0]], &v[o->p[1]]);
            if (!line_logged) { line_logged = 1; fpu_log("after-first-grDrawLine"); }
            break;
        case OP_BLEND: G.blendf(o->p[0], o->p[1], o->p[2], o->p[3]); break;
        case OP_CC: G.ccomb(o->p[0], o->p[1], o->p[2], o->p[3], o->p[4]); break;
        case OP_AC: G.acomb(o->p[0], o->p[1], o->p[2], o->p[3], o->p[4]); break;
        case OP_CLIP: G.clip(o->p[0], o->p[1], o->p[2], o->p[3]); break;
        }
    }
}

/* the frames: control word (-1 = leave what the DLL left), dither, colour mode, scene (0 = A, 1 = B) */
#define INHERIT (-1)
static const int FRAMES[][4] = {
    { INHERIT, GR_DITHER_4x4, M_EXACT, 0 },
    { 0x027F, GR_DITHER_4x4, M_EXACT, 0 },
    { 0x027F, GR_DITHER_2x2, M_EXACT, 0 },
    { 0x027F, GR_DITHER_DISABLE, M_EXACT, 0 },
    { 0x027F, GR_DITHER_DISABLE, M_MODEL, 0 },
    { 0x027F, GR_DITHER_DISABLE, M_ROUND, 0 },
    { 0x027F, GR_DITHER_DISABLE, M_FLOOR, 0 },
    { 0x027F, GR_DITHER_4x4, M_MODEL, 0 },
    { 0x007F, GR_DITHER_DISABLE, M_EXACT, 0 },
    { 0x007F, GR_DITHER_4x4, M_EXACT, 0 },
    { 0x0C7F, GR_DITHER_DISABLE, M_EXACT, 0 },
    { 0x0C7F, GR_DITHER_4x4, M_EXACT, 0 },
    { 0x037F, GR_DITHER_DISABLE, M_EXACT, 0 },
    { 0x0E7F, GR_DITHER_DISABLE, M_EXACT, 0 },
    { 0x027F, GR_DITHER_DISABLE, M_EXACT, 0 },
    /* scene B: points and lines */
    { 0x027F, GR_DITHER_DISABLE, M_EXACT, 1 },
    { 0x027F, GR_DITHER_4x4, M_EXACT, 1 },
    { 0x027F, GR_DITHER_DISABLE, M_MODEL, 1 },
    { 0x027F, GR_DITHER_DISABLE, M_ROUND, 1 },
    { 0x0C7F, GR_DITHER_DISABLE, M_EXACT, 1 },
    { 0x027F, GR_DITHER_DISABLE, M_EXACT, 1 },
};
#define NFRAMES ((int)(sizeof FRAMES / sizeof FRAMES[0]))

static void p32(unsigned char *b, unsigned long v)
{
    b[0] = (unsigned char)v; b[1] = (unsigned char)(v >> 8);
    b[2] = (unsigned char)(v >> 16); b[3] = (unsigned char)(v >> 24);
}

static unsigned long fnv(const unsigned char *p, unsigned long n)
{
    unsigned long h = 2166136261UL;
    while (n--) { h ^= *p++; h *= 16777619UL; }
    return h;
}

static void frame(int n)
{
    char path[MAX_PATH + 32], where[48];
    unsigned char hdr[32];
    HANDLE f;
    DWORD wr;
    int ok, i, fcw = FRAMES[n][0], dither = FRAMES[n][1], mode = FRAMES[n][2], scene = FRAMES[n][3];
    unsigned long sum;

    if (fcw != INHERIT) fpu_set((unsigned short)fcw);
    wsprintfA(where, "frame%02d-before", n);
    fpu_log(where);
    G.clip(0, 0, W, H);          /* grBufferClear clears only the clip window (v2iter 1 did not */
    G.clear(0, 0, 0);            /* reset it, so its alpha comb blended over the last frame's)   */
    G.dither(dither);
    if (scene) replay(VX[mode], nopA, nop);
    else replay(VX[mode], 0, nopA);
    wsprintfA(where, "frame%02d-drawn", n);
    fpu_log(where);
    if (api == 2) G.idle(); else G.fin();      /* the chip has finished the frame */
    for (i = 0; i < W * H; i++) px[i] = 0;
    ok = G.read(GR_BUFFER_BACKBUFFER, 0, 0, W, H, W * 2, px);
    wsprintfA(where, "frame%02d-read", n);
    fpu_log(where);
    sum = fnv((const unsigned char *)px, (unsigned long)W * H * 2);
    for (i = 0; i < 32; i++) hdr[i] = 0;
    hdr[0] = 'V'; hdr[1] = '2'; hdr[2] = 'I'; hdr[3] = '1';
    p32(hdr + 4, (unsigned long)api);
    p32(hdr + 8, (unsigned long)n);
    p32(hdr + 12, (unsigned long)fcw);          /* 0xffffffff = inherited */
    p32(hdr + 16, (unsigned long)dither);
    p32(hdr + 20, (unsigned long)mode | ((unsigned long)scene << 8));   /* scene in bits 8-15 */
    p32(hdr + 24, (unsigned long)(ok != 0));
    p32(hdr + 28, sum);
    wsprintfA(path, "%s\\%s%02d.RAW", dir, tag, n);
    f = CreateFileA(path, GENERIC_WRITE, 0, NULL, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, NULL);
    if (f == INVALID_HANDLE_VALUE) { lg("frame %d: cannot create %s", n, path); return; }
    i = WriteFile(f, hdr, 32, &wr, NULL) && wr == 32 &&
        WriteFile(f, px, W * H * 2, &wr, NULL) && wr == W * H * 2;
    CloseHandle(f);
    lg("frame %d fcw=%04x dither=%d mode=%s read=%d fnv=%08lx file=%s write=%s scene=%c", n,
       fcw == INHERIT ? 0xffff : fcw, dither, mode_name[mode], ok, sum, path, i ? "ok" : "FAILED",
       scene ? 'B' : 'A');
}

static int arg_next(const char **s, char *out, int max)
{
    int n = 0;
    while (**s == ' ' || **s == '\t') (*s)++;
    if (!**s) return 0;
    if (**s == '"') { (*s)++; while (**s && **s != '"') { if (n < max - 1) out[n++] = **s; (*s)++; } if (**s) (*s)++; }
    else while (**s && **s != ' ' && **s != '\t') { if (n < max - 1) out[n++] = **s; (*s)++; }
    out[n] = 0;
    return 1;
}

void WINAPI _start(void)
{
    unsigned short cw0 = fpu_cw(), sw0 = fpu_sw();
    const char *cl = GetCommandLineA();
    char a[MAX_PATH], path[MAX_PATH + 32], mod[MAX_PATH];
    unsigned long ctx = 0, taddr;
    HWND wnd = NULL;
    TexInfo ti;
    char *p;
    int m, n;

    fpu_set(0x027F);                             /* the state an MSVC program starts in */
    GetModuleFileNameA(NULL, dir, sizeof dir);
    for (p = dir + lstrlenA(dir); p > dir && p[-1] != '\\'; p--) ;
    if (p > dir) p[-1] = 0;
    arg_next(&cl, a, sizeof a);                  /* the exe */
    api = arg_next(&cl, a, sizeof a) && a[0] == '3' ? 3 : 2;
    if (!arg_next(&cl, tag, 7)) lstrcpyA(tag, "OUT");
    wsprintfA(path, "%s\\%s.LOG", dir, tag);
    logf = CreateFileA(path, GENERIC_WRITE, FILE_SHARE_READ, NULL, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, NULL);
    if (logf == INVALID_HANDLE_VALUE) ExitProcess(9);
    lg("v2iter 3 api=%d tag=%s dir=%s frames=%d", api, tag, dir, NFRAMES);
    lg("fpu entry cw=%04x sw=%04x", (unsigned)cw0, (unsigned)sw0);
    fpu_log("set-027F");
    env("FX_GLIDE_NO_SPLASH");
    env("SSTH3_ALPHADITHERMODE");
    env("FX_GLIDE_NO_DITHER_SUB");

    /* the scene and its colour modes, before any DLL is loaded */
    for (m = 0; m < NMODES; m++) {
        VX[m] = (Vtx *)VirtualAlloc(NULL, MAXV * sizeof(Vtx), MEM_COMMIT, PAGE_READWRITE);
        if (!VX[m]) { lg("FAIL: no memory"); ExitProcess(6); }
    }
    OPS = (Op *)VirtualAlloc(NULL, MAXOP * sizeof(Op), MEM_COMMIT, PAGE_READWRITE);
    px = (unsigned short *)VirtualAlloc(NULL, W * H * 2, MEM_COMMIT, PAGE_READWRITE);
    if (!OPS || !px) { lg("FAIL: no memory"); ExitProcess(6); }
    build_texture();
    build_scene();
    {
        unsigned long h = fnv((const unsigned char *)VX[M_EXACT], (unsigned long)nv * sizeof(Vtx));
        lg("scene A vertices=%d ops=%d fnv exact=%08lx", nv, nop, h);   /* v2iter 2's scene line */
    }
    build_scene_b();
    if (overflow) { lg("FAIL: the scene overflows MAXV/MAXOP"); ExitProcess(8); }
    make_modes();
    {
        unsigned long h[NMODES];
        for (m = 0; m < NMODES; m++) h[m] = fnv((const unsigned char *)VX[m], (unsigned long)nv * sizeof(Vtx));
        lg("scene vertices=%d ops=%d fnv exact=%08lx model=%08lx round=%08lx floor=%08lx", nv, nop,
           h[0], h[1], h[2], h[3]);
    }
    fpu_log("after-scene-build");
    fpu_set(0x027F);

    glide = LoadLibraryA(api == 3 ? "glide3x.dll" : "glide2x.dll");
    fpu_log("after-LoadLibrary");
    if (!glide) { lg("FAIL: LoadLibrary glide%dx.dll error %lu", api, GetLastError()); ExitProcess(2); }
    mod[0] = 0;
    GetModuleFileNameA(glide, mod, sizeof mod);
    {
        HANDLE h = CreateFileA(mod, GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE, NULL, OPEN_EXISTING,
                               FILE_ATTRIBUTE_NORMAL, NULL);
        DWORD sz = h != INVALID_HANDLE_VALUE ? GetFileSize(h, NULL) : 0xffffffffUL;
        if (h != INVALID_HANDLE_VALUE) CloseHandle(h);
        lg("module %s size=%lu", mod, (unsigned long)sz);
    }
    G.init   = (fv0)sym("_grGlideInit@0");
    G.shut   = (fv0)sym("_grGlideShutdown@0");
    G.sel    = (fi1)sym("_grSstSelect@4");
    G.open   = (fopen7)sym("_grSstWinOpen@28");
    G.tri    = (ftri)sym("_grDrawTriangle@12");
    G.point  = (fpt)sym("_grDrawPoint@4");
    G.line   = (fln)sym("_grDrawLine@8");
    G.ccomb  = (fv5)sym("_grColorCombine@20");
    G.acomb  = (fv5)sym("_grAlphaCombine@20");
    G.blendf = (fv4)sym("_grAlphaBlendFunction@16");
    G.clip   = (fv4)sym("_grClipWindow@16");
    G.dither = (fv1)sym("_grDitherMode@4");
    G.dbmode = (fv1)sym("_grDepthBufferMode@4");
    G.dmask  = (fv1)sym("_grDepthMask@4");
    G.cull   = (fv1)sym("_grCullMode@4");
    G.atest  = (fv1)sym("_grAlphaTestFunction@4");
    G.fog    = (fv1)sym("_grFogMode@4");
    G.chroma = (fv1)sym("_grChromakeyMode@4");
    G.clear  = (fv3)sym("_grBufferClear@12");
    G.swap   = (fv1)sym("_grBufferSwap@4");
    G.read   = (fread7)sym("_grLfbReadRegion@28");
    G.tcomb  = (fv7)sym("_grTexCombine@28");
    G.tfilter = (fv3)sym("_grTexFilterMode@12");
    G.tclamp = (fv3)sym("_grTexClampMode@12");
    G.tmipmap = (fv3)sym("_grTexMipMapMode@12");
    G.tminaddr = (fu1)sym("_grTexMinAddress@4");
    G.tdownload = (ftex)sym("_grTexDownloadMipMap@16");
    G.tsource = (ftex)sym("_grTexSource@16");
    if (api == 2) {
        G.query    = (fptr)sym("_grSstQueryHardware@4");
        G.idle     = (fv0)sym("_grSstIdle@0");
        G.close2   = (fv0)sym("_grSstWinClose@0");
        G.version2 = (fvptr)sym("_grGlideGetVersion@4");
    } else {
        G.vlayout = (fv3)sym("_grVertexLayout@12");
        G.fin     = (fv0)sym("_grFinish@0");
        G.close3  = (fv1)sym("_grSstWinClose@4");
        G.string3 = (fstr)sym("_grGetString@4");
    }
    if (!G.init || !G.shut || !G.sel || !G.open || !G.tri || !G.point || !G.line || !G.ccomb || !G.acomb || !G.blendf ||
        !G.clip || !G.dither || !G.dbmode || !G.dmask || !G.cull || !G.atest || !G.fog || !G.chroma ||
        !G.clear || !G.swap || !G.read || !G.tcomb || !G.tfilter || !G.tclamp || !G.tmipmap ||
        !G.tminaddr || !G.tdownload || !G.tsource ||
        (api == 2 && (!G.query || !G.idle || !G.close2 || !G.version2)) ||
        (api == 3 && (!G.vlayout || !G.fin || !G.close3 || !G.string3))) {
        lg("FAIL: an entry point is missing");
        ExitProcess(3);
    }
    if (api == 2) {
        char v[96];
        v[0] = 0;
        G.version2(v);
        v[80] = 0;
        lg("grGlideGetVersion %s", v);
        fpu_log("after-grGlideGetVersion");
    }
    G.init();
    fpu_log("after-grGlideInit");
    if (api == 2) {
        static char hwbuf[8192];
        int *hw = (int *)hwbuf;
        if (!G.query(hwbuf)) { lg("FAIL: grSstQueryHardware found no board"); G.shut(); ExitProcess(4); }
        fpu_log("after-grSstQueryHardware");
        lg("hw num_sst=%d type=%d fbRam=%d fbiRev=%d nTexelfx=%d sli=%d tmu0=%d/%d tmu1=%d/%d",
           hw[0], hw[1], hw[2], hw[3], hw[4], hw[5], hw[6], hw[7], hw[8], hw[9]);
    }
    G.sel(0);
    fpu_log("after-grSstSelect");
    if (api == 3) {
        /* Glide 3's grSstWinOpen refuses hWnd 0 (3dfx's and ours): a hidden window of our own */
        wnd = CreateWindowExA(0, "STATIC", "v2iter", WS_POPUP, 0, 0, 16, 16, NULL, NULL,
                              GetModuleHandleA(NULL), NULL);
        lg("window %08lx", (unsigned long)(ULONG_PTR)wnd);
        if (!wnd) { lg("FAIL: CreateWindowEx error %lu", GetLastError()); G.shut(); ExitProcess(7); }
    }
    ctx = G.open((unsigned long)(ULONG_PTR)wnd, GR_RESOLUTION_640x480, GR_REFRESH_60Hz, GR_COLORFORMAT_ARGB,
                 GR_ORIGIN_UPPER_LEFT, 2, 1);
    fpu_log("after-grSstWinOpen");
    lg("grSstWinOpen 640x480 60Hz 2 colour + 1 aux -> %lu", ctx);
    if (!ctx) { lg("FAIL: grSstWinOpen refused"); G.shut(); ExitProcess(5); }
    if (api == 3) {
        const char *s = G.string3(GR_VERSION);
        lg("grGetString(GR_VERSION) %s", s ? s : "(null)");
        G.vlayout(GR_PARAM_XY, 0, GR_PARAM_ENABLE);
        G.vlayout(GR_PARAM_RGB, 12, GR_PARAM_ENABLE);
        G.vlayout(GR_PARAM_A, 28, GR_PARAM_ENABLE);
        G.vlayout(GR_PARAM_Q, 32, GR_PARAM_ENABLE);
        G.vlayout(GR_PARAM_ST0, 36, GR_PARAM_ENABLE);
    }
    /* the state every frame shares - the API's documented defaults, set explicitly */
    G.dbmode(0);
    G.dmask(0);
    G.cull(0);
    G.atest(GR_CMP_ALWAYS);
    G.fog(0);
    G.chroma(0);
    fpu_log("after-state");
    ti.smallLod = api == 2 ? G2_LOD_64 : G3_LOD_LOG2_64;
    ti.largeLod = ti.smallLod;
    ti.aspect = api == 2 ? G2_ASPECT_1x1 : G3_ASPECT_LOG2_1x1;
    ti.format = GR_TEXFMT_RGB_565;
    ti.data = tex;
    taddr = G.tminaddr(GR_TMU0);
    G.tdownload(GR_TMU0, taddr, GR_MIPMAPLEVELMASK_BOTH, &ti);
    G.tsource(GR_TMU0, taddr, GR_MIPMAPLEVELMASK_BOTH, &ti);
    G.tcomb(GR_TMU0, CF_LOCAL, CX_NONE, CF_LOCAL, CX_NONE, 0, 0);
    G.tfilter(GR_TMU0, GR_TEXTUREFILTER_BILINEAR, GR_TEXTUREFILTER_BILINEAR);
    G.tclamp(GR_TMU0, GR_TEXTURECLAMP_WRAP, GR_TEXTURECLAMP_WRAP);
    G.tmipmap(GR_TMU0, GR_MIPMAP_DISABLE, 0);
    fpu_log("after-texture");
    lg("texture at %08lx", taddr);
    for (n = 0; n < NFRAMES; n++) {
        frame(n);
        if (n == 0) {
            G.swap(1);
            fpu_log("after-grBufferSwap");
        }
    }
    if (api == 2) G.close2(); else G.close3(ctx);
    fpu_log("after-grSstWinClose");
    G.shut();
    fpu_log("after-grGlideShutdown");
    if (wnd) DestroyWindow(wnd);
    lg("closed");
    lg("done");
    CloseHandle(logf);
    ExitProcess(0);
}
