"""mglx (voodoo-cleanroom/minigl) WP5 in L0b: the transform, the clipper, the API emitters and
immediate mode AS MINGW BUILDS THEM FOR THE DLL, run as x87 code on this host (plan
voodoo-cleanroom/docs/v2-minigl-plan.md, sections 3.3, 3.4, 5.2 and 6.2; clean-room lane,
2026-12-22).

xform.c, clip.c, emit_api.c and vtx.c are compiled one by one by i686-w64-mingw32-gcc with the
CFLAGS of voodoo-cleanroom/minigl/Makefile (read from it, so a flag change reaches this test),
together with a mingw-compiled wrapper that stands in for the rest of mglx and for Glide's four draw
calls. The objects are turned into ELF (objcopy -I pe-i386 -O elf32-i386, every '@' in a symbol
renamed, and every PC-relative field moved by 4: see _fix_pe_pcrel) and linked with a freestanding
32-bit driver (ld -m elf_i386 -nostdlib), which sets the caller's x87 control word, calls in, and
reads the word and the x87 tag word back after every call. The same wrapper built natively
(x86-64, SSE: every float operation rounded to float once, as PC24 rounds) is the reference. Every
C source is in this file and written to pytest's tmp_path.

Asserted:

* the four objects need nothing but each other and the fakes; audit.py's own cpu and x87 checks
  (the ones the DLL build runs) pass on each object; the control word is saved and loaded in
  mgl_flush and nowhere else (one save, two loads, never inlined); glVertex*, glTexCoord2f and
  glMTexCoord2f[v]SGIS hold no x87 instruction (the coordinates are copied as integer words;
  before vtx_word GCC moved them with fld/fstp); mgl_xform's one divide is followed by integer
  work - the colour word copies - before its next x87 instruction, which the P5 holds until
  the FDIV ends (before the review of 2026-12-22 the dependent fmul came right after it);
* mgl_xform and mgl_clip called at the caller's PC24 (Quake II's word) give the reference's bits
  for every word of 6 transforms x 64 vertices and 48 polygons - window x, y, ooz, oow, colour,
  sow/tow, outcodes and the clipper's new vertices - and at PC53 and PC64 they give other bits:
  the reason mgl_flush loads PC24 (plan section 3.4);
* through glBegin/glColor4f/glTexCoord2f/glMTexCoord2fSGIS/glVertex3f/glEnd (every mode, batches
  split at 64 slots, smooth, then flat with the default cull, which is software; clipping and the
  R8 shift included), every Glide call runs at PC24 round-to-nearest with all six exceptions
  masked whatever the caller's word - the 12 of 3 precisions x 4 rounding modes, and three with
  exceptions unmasked (WP8 review: the packet bodies divide before the W test, so mgl_flush's
  word masks them); the caller's word comes back and the x87 stack is
  empty after every call; what Glide gets at PC24 is the reference's, bit for bit, and the same at
  PC53 and PC64; under a directed rounding mode only colour words move (glColor scales by 255 at
  the caller's word, as mgl.h's MglSlot contract has it), by a few ulps;
* the k round trip in the DLL's own code: glColor4f(fl(k / 255)) draws exactly k for every k with
  the caller rounding to nearest, down or toward zero, and k or the float above it rounding up;
* glVertex3f, glTexCoord2f and glMTexCoord2fSGIS put every bit pattern into the slot unchanged at
  every caller word: zeros, denormals, infinities, quiet NaNs with payloads and signalling NaNs (an
  fld would quiet those).

SKIPs loudly without i686-w64-mingw32 gcc/nm/objdump, and (the 32-bit run) without a host gcc
that builds -m32, objcopy that reads pe-i386 and ld -m elf_i386.
"""
import functools
import importlib.util
import random
import re
import shutil
import struct
import subprocess
import sys
from fractions import Fraction
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
MGL = ROOT / "voodoo-cleanroom" / "minigl"
SRC = MGL / "src"
STUBS = ROOT / "tests" / "native" / "stubs"
MODULES = ("xform", "clip", "emit_api", "vtx")
MINGW = shutil.which("i686-w64-mingw32-gcc")
MNM = shutil.which("i686-w64-mingw32-nm")
MOBJDUMP = shutil.which("i686-w64-mingw32-objdump")
HOSTCC = shutil.which("gcc") or shutil.which("cc")
OBJCOPY = shutil.which("objcopy")
LD = shutil.which("ld")
# tests/python/test_icd_d3palsse_source.py's freestanding 32-bit flags
X86_CFLAGS = ["-m32", "-std=gnu11", "-O1", "-Wall", "-ffreestanding", "-fno-builtin", "-fno-pie",
              "-fno-stack-protector", "-fno-asynchronous-unwind-tables",
              "-fno-tree-loop-distribute-patterns", "-mno-sse"]
# the caller's control words: PC24, PC53, PC64 x round to nearest, down, up, toward zero
CALLER_CWS = [0x007F | pc << 8 | rc << 10 for rc in range(4) for pc in (0, 2, 3)]
# and, for the flush only, callers with exceptions unmasked: ZE (0x007B), and IE + ZE + OE
# (0x0072) - mgl_flush masks all six inside (WP8 review: the packet bodies divide before the W
# test); the caller's word, unmasked, comes back after
MASK_CWS = [0x007B, 0x0072, 0x0272]
GL = {"POINTS": 0, "LINES": 1, "LINE_LOOP": 2, "LINE_STRIP": 3, "TRIANGLES": 4,
      "TRIANGLE_STRIP": 5, "TRIANGLE_FAN": 6, "QUADS": 7, "QUAD_STRIP": 8, "POLYGON": 9}
# the undefined symbols each module may have: each other and the wrapper's fakes
ALLOWED_UNDEF = {
    "xform": set(),
    "clip": {"_mgl_log"},
    "emit_api": {"__imp__grDrawLine@8", "__imp__grDrawPoint@4",
                 "__imp__grDrawPolygonVertexList@8", "__imp__grDrawTriangle@12", "_mgl_clip",
                 "_mgl_log", "_mgl_stats"},
    "vtx": {"_mgl_cur", "_mgl_emit_api", "_mgl_emit_pkt", "_mgl_fold", "_mgl_log",
            "_mgl_nocontext", "_mgl_stats", "_mgl_sw", "_mgl_unsupported", "_mgl_validate",
            "_mgl_xform"},
}

# ---- the C sources -------------------------------------------------------------------------

WRAP_C = r"""/* wp5_wrap.c - written by tests/python/test_minigl_x87_xform.py: the rest of mglx and Glide's
 * draw calls for WP5's modules, built by mingw (with them, x87) and natively (WP5_HOST, the
 * reference). */
#include "mgl.h"
#include "wp5_cases.h"

typedef FxU32 __attribute__((__may_alias__)) W5Word;
typedef union { FxU32 u; float f; } W5Bits;

static float w5f(FxU32 u)
{
    W5Bits b;
    b.u = u;
    return b.f;
}

MglCtx *mgl_cur;
MglSwitches mgl_sw;
MglStats mgl_stats;

void mgl_log(const char *fmt, ...)
{
    (void)fmt;
}
void mgl_unsupported(const char *what, FxU32 value)
{
    (void)what;
    (void)value;
    mgl_stats.unsupported++;
}
void mgl_nocontext(const char *name)
{
    (void)name;
    mgl_stats.unsupported++;
}
void mgl_fold(MglCtx *c)
{
    c->dirty &= ~MGL_DIRTY_XF;
}
void mgl_validate(MglCtx *c)
{
    c->dirty = 0;
}
int mgl_emit_pkt(MglCtx *c, int prim, const MglSlot *s, int n)
{
    (void)c;
    (void)prim;
    (void)s;
    (void)n;
    return 0;
}

static void w5_zero(void *p, unsigned n)
{
    unsigned char *q = (unsigned char *)p;
    while (n--)
        *q++ = 0;
}
static void w5_fill(void *p, unsigned nwords, FxU32 w)
{
    W5Word *q = (W5Word *)p;
    while (nwords--)
        *q++ = w;
}
static void w5_copyw(void *d, const void *s, unsigned nwords)
{
    W5Word *p = (W5Word *)d;
    const W5Word *q = (const W5Word *)s;
    while (nwords--)
        *p++ = *q++;
}

/* ---- the record of what Glide is given ---- */
static FxU32 *w5g_out;
static int w5g_n, w5g_cap, w5g_over;
static FxU32 w5g_calls, w5g_bad, w5g_firstbad, w5g_want;

static void w5_put(FxU32 w)
{
    if (w5g_n < w5g_cap)
        w5g_out[w5g_n++] = w;
    else
        w5g_over = 1;
}
static void w5_putv(const void *p, int nwords)
{
    const W5Word *q = (const W5Word *)p;
    int i;
    for (i = 0; i < nwords; i++)
        w5_put(q[i]);
}
static void w5_seen(void)
{
#ifndef WP5_HOST
    unsigned short cw;
    __asm__ volatile("fnstcw %0" : "=m"(cw));
    if ((FxU32)cw != w5g_want) {
        if (!w5g_bad)
            w5g_firstbad = cw;
        w5g_bad++;
    }
#endif
    w5g_calls++;
}
static void w5_tri(const GrVertex *a, const GrVertex *b, const GrVertex *c)
{
    w5_seen();
    w5_put(0x54000003u);
    w5_putv(a, 15);
    w5_putv(b, 15);
    w5_putv(c, 15);
}
static void w5_poly(int n, const GrVertex *v)
{
    int i;
    w5_seen();
    w5_put(0x50000000u | (FxU32)n);
    for (i = 0; i < n; i++)
        w5_putv(&v[i], 15);
}
static void w5_line(const GrVertex *a, const GrVertex *b)
{
    w5_seen();
    w5_put(0x4C000002u);
    w5_putv(a, 15);
    w5_putv(b, 15);
}
static void w5_point(const GrVertex *p)
{
    w5_seen();
    w5_put(0x44000001u);
    w5_putv(p, 15);
}

#ifdef WP5_HOST
void grDrawTriangle(const GrVertex *a, const GrVertex *b, const GrVertex *c)
{
    w5_tri(a, b, c);
}
void grDrawPolygonVertexList(int count, const GrVertex list[])
{
    w5_poly(count, list);
}
void grDrawLine(const GrVertex *a, const GrVertex *b)
{
    w5_line(a, b);
}
void grDrawPoint(const GrVertex *p)
{
    w5_point(p);
}
#else
#define W5_STD __attribute__((__stdcall__))
static void W5_STD w5s_tri(const GrVertex *a, const GrVertex *b, const GrVertex *c)
{
    w5_tri(a, b, c);
}
static void W5_STD w5s_poly(int count, const GrVertex list[])
{
    w5_poly(count, list);
}
static void W5_STD w5s_line(const GrVertex *a, const GrVertex *b)
{
    w5_line(a, b);
}
static void W5_STD w5s_point(const GrVertex *p)
{
    w5_point(p);
}
/* the import slots emit_api.o calls through (dllimport), under their names in the object */
void (W5_STD *w5_imp_tri)(const GrVertex *, const GrVertex *, const GrVertex *)
    __asm__("__imp__grDrawTriangle@12") = w5s_tri;
void (W5_STD *w5_imp_poly)(int, const GrVertex *)
    __asm__("__imp__grDrawPolygonVertexList@8") = w5s_poly;
void (W5_STD *w5_imp_line)(const GrVertex *, const GrVertex *)
    __asm__("__imp__grDrawLine@8") = w5s_line;
void (W5_STD *w5_imp_point)(const GrVertex *) __asm__("__imp__grDrawPoint@4") = w5s_point;
typedef void (W5_STD *W5T2)(FxU32, FxU32);
typedef void (W5_STD *W5M2)(GLenum, FxU32, FxU32);
typedef void (W5_STD *W5V3)(FxU32, FxU32, FxU32);
#endif

/* ---- program A: mgl_xform and mgl_clip, called directly ---- */
static MglXf w5g_xf;
static MglSlot w5g_s[64];
static MglWin w5g_w[64], w5g_in[8], w5g_o[80];

static void w5_load(int t)
{
    MglXf *xf = &w5g_xf;
    int i, k;
    w5_zero(xf, sizeof *xf);
    for (k = 0; k < 16; k++)
        xf->m[k] = w5f(wp5_xf_m[t][k]);
    xf->kind = wp5_xf_kind[t];
    xf->wnear = w5f(wp5_xf_w[t][0]);
    xf->wfar = w5f(wp5_xf_w[t][1]);
    xf->px0 = w5f(wp5_xf_p[t][0]);
    xf->px1 = w5f(wp5_xf_p[t][1]);
    xf->py0 = w5f(wp5_xf_p[t][2]);
    xf->py1 = w5f(wp5_xf_p[t][3]);
    xf->za = w5f(wp5_xf_z[t][0]);
    xf->zb = w5f(wp5_xf_z[t][1]);
    xf->ts[0][0] = w5f(wp5_xf_ts[t][0]);
    xf->ts[0][1] = w5f(wp5_xf_ts[t][1]);
    xf->ts[1][0] = w5f(wp5_xf_ts[t][2]);
    xf->ts[1][1] = w5f(wp5_xf_ts[t][3]);
    xf->farclip = wp5_xf_farclip[t];
    xf->tmu[0] = wp5_xf_tmu[t][0];
    xf->tmu[1] = wp5_xf_tmu[t][1];
    for (i = 0; i < 64; i++) {
        w5_copyw(&w5g_s[i], wp5_slot[t][i], 11);
        w5g_s[i].pad = 0.0f;
    }
}

int wp5_run_pure(FxU32 *out, int cap)
{
    int t, p, j, k;
    w5g_out = out;
    w5g_cap = cap;
    w5g_n = 0;
    w5g_over = 0;
    for (t = 0; t < WP5_NXF; t++) {
        w5_load(t);
        w5_fill(w5g_w, sizeof w5g_w / 4, 0xA5A5A5A5u);
        w5_put(mgl_xform(&w5g_xf, w5g_s, 64, w5g_w));
        w5_putv(w5g_w, (int)(sizeof w5g_w / 4));
        for (p = 0; p < WP5_NPOLY; p++) {
            int n = wp5_poly_n[p];
            for (j = 0; j < n; j++)
                w5_copyw(&w5g_in[j], &w5g_w[wp5_poly_i[p][j]], sizeof(MglWin) / 4);
            w5_fill(w5g_o, sizeof w5g_o / 4, 0x5A5A5A5Au);
            k = mgl_clip(&w5g_xf, w5g_s, w5g_in, n, w5g_o, 80);
            w5_put((FxU32)k);
            if (k > 0)
                w5_putv(w5g_o, k * (int)(sizeof(MglWin) / 4));
        }
    }
    return w5g_over ? -1 : w5g_n;
}

/* ---- program B: immediate mode through mgl_flush ---- */
static MglCtx w5g_c;

static void w5_ctx(int open)
{
    MglCtx *c = &w5g_c;
    w5_zero(c, sizeof *c);
    w5_zero(&mgl_stats, sizeof mgl_stats);
    w5_zero(&mgl_sw, sizeof mgl_sw);
    c->magic = MGL_CTX_MAGIC;
    c->wg.open = open;
    c->wg.origin = GR_ORIGIN_UPPER_LEFT;
    c->wg.width = 640;
    c->wg.height = 480;
    c->gl.shade_model = GL_SMOOTH;
    c->gl.cull_face = GL_BACK;
    c->gl.front_face = GL_CCW;
    c->gr.cull = GR_CULL_DISABLE;
    w5_load(0);
    w5_copyw(&c->xf, &w5g_xf, sizeof w5g_xf / 4);
    c->xf.tmu[0] = 0;
    c->xf.tmu[1] = 1;
    mgl_cur = c;
    mgl_vtx_init(c);
}

static void w5_vertex(int j)
{
    glColor4f(w5f(wp5_bcol[j][0]), w5f(wp5_bcol[j][1]), w5f(wp5_bcol[j][2]),
              w5f(wp5_bcol[j][3]));
    glTexCoord2f(w5f(wp5_btex[j][0]), w5f(wp5_btex[j][1]));
    glMTexCoord2fSGIS(GL_TEXTURE1_SGIS, w5f(wp5_btex[j][2]), w5f(wp5_btex[j][3]));
    glVertex3f(w5f(wp5_bpos[j][0]), w5f(wp5_bpos[j][1]), w5f(wp5_bpos[j][2]));
}

int wp5_run_flush(FxU32 *out, int cap, FxU32 want, FxU32 *stat)
{
    MglCtx *c = &w5g_c;
    int i, m, pass;
    w5_ctx(1);
    w5g_out = out;
    w5g_cap = cap;
    w5g_n = 0;
    w5g_over = 0;
    w5g_calls = 0;
    w5g_bad = 0;
    w5g_firstbad = 0;
    w5g_want = want;
    /* the k round trip: 64 points inside the view, colours fl(k / 255) */
    w5_put(0xB0000000u | 64u);
    glBegin(GL_POINTS);
    for (i = 0; i < 64; i++) {
        glColor4f(w5f(wp5_ptcol[i][0]), w5f(wp5_ptcol[i][1]), w5f(wp5_ptcol[i][2]),
                  w5f(wp5_ptcol[i][3]));
        glVertex3f(w5f(wp5_ptpos[i][0]), w5f(wp5_ptpos[i][1]), w5f(wp5_ptpos[i][2]));
    }
    glEnd();
    for (pass = 0; pass < 2; pass++) {
        c->gl.shade_model = pass ? GL_FLAT : GL_SMOOTH;
        if (pass)
            c->gl.enables |= MGL_EN_CULL_FACE;
        else
            c->gl.enables &= ~MGL_EN_CULL_FACE;
        for (m = 0; m < WP5_NMODE; m++) {
            int mode = wp5_mode[m][0], n = wp5_mode[m][1], base = wp5_mode[m][2] + pass * 7;
            w5_put(0xB0000000u | (FxU32)mode << 16 | (FxU32)n);
            glBegin((GLenum)mode);
            for (i = 0; i < n; i++)
                w5_vertex((base + i) % WP5_NB);
            glEnd();
        }
    }
    stat[0] = w5g_calls;
    stat[1] = w5g_bad;
    stat[2] = w5g_firstbad;
    stat[3] = (FxU32)w5g_over;
    stat[4] = mgl_stats.flushes;
    stat[5] = mgl_stats.clipped;
    stat[6] = mgl_stats.culled;
    stat[7] = mgl_stats.unsupported;
    mgl_cur = 0;
    return w5g_n;
}

/* ---- program C: the words a vertex call stores (32-bit only: the arguments go in as words) ---- */
int wp5_run_words(FxU32 *out, int cap)
{
#ifdef WP5_HOST
    (void)out;
    (void)cap;
    return 0;
#else
    /* the entry points called with integer arguments: the words go onto the stack as given,
     * as a caller's float arguments do, and no x87 instruction of ours touches them */
    static W5T2 volatile tc;
    static W5M2 volatile mtc;
    static W5V3 volatile v3;
    MglCtx *c = &w5g_c;
    int i;
    tc = (W5T2)(void (*)(void))glTexCoord2f;
    mtc = (W5M2)(void (*)(void))glMTexCoord2fSGIS;
    v3 = (W5V3)(void (*)(void))glVertex3f;
    w5_ctx(0);                  /* no window: glEnd draws nothing */
    w5g_out = out;
    w5g_cap = cap;
    w5g_n = 0;
    w5g_over = 0;
    glBegin(GL_POINTS);
    for (i = 0; i < WP5_NWORDS; i++) {
        tc(wp5_words[i][3], wp5_words[i][4]);
        mtc(GL_TEXTURE1_SGIS, wp5_words[i][5], wp5_words[i][6]);
        v3(wp5_words[i][0], wp5_words[i][1], wp5_words[i][2]);
    }
    for (i = 0; i < WP5_NWORDS; i++)
        w5_putv(&c->vx.slot[i], 7);
    glEnd();
    mgl_cur = 0;
    return w5g_over ? -1 : w5g_n;
#endif
}
"""

REF_C = r"""/* wp5_ref.c - written by tests/python/test_minigl_x87_xform.py: the host reference (x86-64,
 * SSE float arithmetic) of the same modules and wrapper. */
#define WP5_HOST 1
#include <stdio.h>
#include "mgl.h"
#include "xform.c"
#include "clip.c"
#include "emit_api.c"
#include "vtx.c"
#include "wp5_wrap.c"

static FxU32 buf[1 << 18];

static void data(const FxU32 *w, int n)
{
    int i;
    printf("DATA\n");
    for (i = 0; i < n; i++)
        printf("%08x%c", w[i], (i & 7) == 7 ? '\n' : ' ');
    if (n & 7)
        printf("\n");
    printf("ENDDATA\n");
}

int main(void)
{
    FxU32 st[8];
    int n = wp5_run_pure(buf, 1 << 18);
    printf("PURE n=%d\n", n);
    data(buf, n);
    n = wp5_run_flush(buf, 1 << 18, 0, st);
    printf("FLUSH n=%d calls=%u bad=%u over=%u flushes=%u clipped=%u culled=%u unsup=%u\n", n,
           st[0], st[1], st[3], st[4], st[5], st[6], st[7]);
    data(buf, n);
    printf("END\n");
    return 0;
}
"""

DRIVER_C = r"""/* wp5_drv.c - written by tests/python/test_minigl_x87_xform.py: a freestanding 32-bit Linux
 * driver for the mingw-built WP5 modules. Linux i386 system calls only (int $0x80), no libc. */
typedef unsigned int u32;
typedef unsigned short u16;

extern int wp5_run_pure(u32 *out, int cap) __asm__("_wp5_run_pure");
extern int wp5_run_flush(u32 *out, int cap, u32 want, u32 *stat) __asm__("_wp5_run_flush");
extern int wp5_run_words(u32 *out, int cap) __asm__("_wp5_run_words");

static int sys3(int n, int a, int b, int c)
{
    int r;
    __asm__ volatile("int $0x80" : "=a"(r) : "a"(n), "b"(a), "c"(b), "d"(c) : "memory");
    return r;
}
static void sys_exit(int code)
{
    for (;;)
        __asm__ volatile("int $0x80" : : "a"(1), "b"(code) : "memory");
}

#define CAP (1 << 18)
static u32 ba[CAP], bb[CAP];
static char ob[1 << 16];
static int on;

static void oflush(void)
{
    int off = 0;
    while (off < on) {
        int r = sys3(4, 1, (int)(ob + off), on - off);
        if (r <= 0)
            break;
        off += r;
    }
    on = 0;
}
static void oc(char c)
{
    if (on == (int)sizeof ob)
        oflush();
    ob[on++] = c;
}
static void os(const char *s)
{
    while (*s)
        oc(*s++);
}
static void ohex(u32 v, int nd)
{
    int i;
    for (i = nd - 1; i >= 0; i--)
        oc("0123456789abcdef"[(v >> (4 * i)) & 15]);
}
static void odec(int v)
{
    char t[12];
    int i = 0;
    u32 u = v < 0 ? (u32)0 - (u32)v : (u32)v;
    if (v < 0)
        oc('-');
    do {
        t[i++] = (char)('0' + u % 10);
        u /= 10;
    } while (u);
    while (i)
        oc(t[--i]);
}
static void okh(const char *k, u32 v)
{
    oc(' ');
    os(k);
    oc('=');
    ohex(v, 4);
}
static void okd(const char *k, int v)
{
    oc(' ');
    os(k);
    oc('=');
    odec(v);
}
static void odata(const u32 *w, int n)
{
    int i;
    os("DATA\n");
    for (i = 0; i < n; i++) {
        ohex(w[i], 8);
        oc((i & 7) == 7 ? '\n' : ' ');
    }
    if (n & 7)
        oc('\n');
    os("ENDDATA\n");
}

static void setcw(u16 cw)
{
    __asm__ volatile("fldcw %0" : : "m"(cw));
}
static u16 getcw(void)
{
    u16 cw;
    __asm__ volatile("fnstcw %0" : "=m"(cw));
    return cw;
}
struct fenv {
    u16 cw, r0, sw, r1, tw, r2;
    u32 ip, cs, dp, ds;
};
static u16 tagword(void)
{
    struct fenv e;
    u16 cw = getcw();
    __asm__ volatile("fnstenv %0" : "=m"(e));
    setcw(cw);
    return e.tw;
}
static int diff(const u32 *a, int na, const u32 *b, int nb)
{
    int i, d = 0, n = na < nb ? na : nb;
    for (i = 0; i < n; i++)
        d += a[i] != b[i];
    return d + (na > nb ? na - nb : nb - na);
}

static const u16 cws[12] = { CALLER_CWS };
static const u16 mcws[3] = { MASK_CWS };

void _start(void)
{
    static const u16 pure_cws[3] = { 0x007F, 0x027F, 0x037F };
    u32 st[8];
    int na = 0, n, i;
    u16 after, tag;

    for (i = 0; i < 3; i++) {
        setcw(pure_cws[i]);
        n = wp5_run_pure(i ? bb : ba, CAP);
        after = getcw();
        tag = tagword();
        if (i == 0)
            na = n;
        os("PURE");
        okh("cw", pure_cws[i]);
        okh("after", after);
        okh("tag", tag);
        okd("n", n);
        okd("diff", i ? diff(ba, na, bb, n) : 0);
        oc('\n');
        if (i == 0)
            odata(ba, na);
        oflush();
    }
    for (i = 0; i < 12 + 3; i++) {
        u16 cw = i < 12 ? cws[i] : mcws[i - 12];
        setcw(cw);
        n = wp5_run_flush(i ? bb : ba, CAP, (cw & 0xF0FFu) | 0x003Fu, st);
        after = getcw();
        tag = tagword();
        if (i == 0)
            na = n;
        os("FLUSH");
        okh("cw", cw);
        okh("after", after);
        okh("tag", tag);
        okd("n", n);
        okd("calls", (int)st[0]);
        okd("bad", (int)st[1]);
        okh("firstbad", st[2]);
        okd("over", (int)st[3]);
        okd("flushes", (int)st[4]);
        okd("clipped", (int)st[5]);
        okd("culled", (int)st[6]);
        okd("unsup", (int)st[7]);
        okd("diff", i ? diff(ba, na, bb, n) : 0);
        oc('\n');
        odata(i ? bb : ba, n);
        oflush();
    }
    for (i = 0; i < 12; i++) {
        setcw(cws[i]);
        n = wp5_run_words(bb, CAP);
        after = getcw();
        tag = tagword();
        os("WORDS");
        okh("cw", cws[i]);
        okh("after", after);
        okh("tag", tag);
        okd("n", n);
        oc('\n');
        odata(bb, n);
        oflush();
    }
    setcw(0x037F);
    os("END\n");
    oflush();
    sys_exit(0);
}
"""


# ---- the cases -----------------------------------------------------------------------------

def _w(x):
    """the float32 word nearest to x (a Python float)"""
    return struct.unpack("<I", struct.pack("<f", x))[0]


def _f(w):
    return struct.unpack("<f", struct.pack("<I", w))[0]


def _w_exact(q):
    """the float32 word nearest to the rational q (ties to even), for 0 <= q <= 1: what a C
    k / 255.0f gives (float(q) alone would round twice, through a double)"""
    w = _w(float(q))
    best = None
    for c in (w - 1, w, w + 1):
        if not 0 <= c <= 0x3F800000:
            continue
        d = abs(Fraction(_f(c)) - q)
        if best is None or d < best[0] or (d == best[0] and c % 2 == 0):
            best = (d, c)
    return best[1]


def _mat_mul(a, b):
    r = [0.0] * 16
    for j in range(4):
        for i in range(4):
            r[j * 4 + i] = sum(a[k * 4 + i] * b[j * 4 + k] for k in range(4))
    return r


def _frustum(l, r, b, t, n, f):
    p = [0.0] * 16
    p[0] = 2 * n / (r - l)
    p[5] = 2 * n / (t - b)
    p[8] = (r + l) / (r - l)
    p[9] = (t + b) / (t - b)
    p[10] = -(f + n) / (f - n)
    p[11] = -1.0
    p[14] = -2 * f * n / (f - n)
    return p


def _ortho(l, r, b, t, n, f):
    p = [0.0] * 16
    p[0] = 2 / (r - l)
    p[5] = 2 / (t - b)
    p[10] = -2 / (f - n)
    p[12] = -(r + l) / (r - l)
    p[13] = -(t + b) / (t - b)
    p[14] = -(f + n) / (f - n)
    p[15] = 1.0
    return p


IDENT = [1.0, 0, 0, 0, 0, 1.0, 0, 0, 0, 0, 1.0, 0, 0, 0, 0, 1.0]
Q2MV = [0, 0, -1.0, 0, -1.0, 0, 0, 0, 0, 1.0, 0, 0, 0, 0, 0, 1.0]   # eye = (-y, z, -x)


def _fold(P, MV, vp, upper, dn, df, H=480):
    """plan section 3.3's M (depth range . viewport . P . MV), in double, as float32 words"""
    vx, vy, vw, vh = vp
    pm = _mat_mul(P, MV)
    sx, ox = vw / 2.0, vx + vw / 2.0
    sy, oy = (-vh / 2.0, H - vy - vh / 2.0) if upper else (vh / 2.0, vy + vh / 2.0)
    za, zb = 65535.0 * (df - dn) / 2, 65535.0 * (df + dn) / 2
    m = []
    for k in range(4):
        r0, r1, r2, r3 = pm[k * 4:k * 4 + 4]
        m += [sx * r0 + ox * r3, sy * r1 + oy * r3, za * r2 + zb * r3, r3]
    if upper:
        py = (H - vy - vh, H - vy)
    else:
        py = (vy, vy + vh)
    return [_w(v) for v in m], (vx, vx + vw) + py, (za, zb)


def _cases_header():
    rnd = random.Random(20261222)
    q2p = _frustum(-4, 4, -3, 3, 4, 4096)
    generic_mv = list(Q2MV)
    generic_mv[3] = 0.0005                      # w' picks up x: not affine, so MGL_XF_GENERIC
    # (P, MV, viewport, upper, depth range, kind, farclip, tmu, ts)
    xfs = [
        (q2p, Q2MV, (0, 0, 640, 480), 1, (0.0, 1.0), 1, 1, (0, 1), (256, 256, 128, 64)),
        (q2p, Q2MV, (0, 0, 640, 480), 1, (0.0, 0.3), 1, 1, (1, -1), (64, 256, 256, 256)),
        (q2p, Q2MV, (0, 0, 640, 480), 1, (1.0, 0.5), 1, 0, (0, -1), (256, 128, 256, 256)),
        (_ortho(0, 640, 480, 0, -99999, 99999), IDENT, (0, 0, 640, 480), 1, (0.0, 1.0), 0, 1,
         (0, 1), (256, 256, 32, 32)),
        (q2p, generic_mv, (0, 0, 640, 480), 1, (0.0, 1.0), 2, 1, (1, 0), (256, 256, 256, 256)),
        (q2p, Q2MV, (32, 16, 576, 448), 0, (0.0, 1.0), 1, 1, (0, 1), (128, 128, 256, 256)),
    ]
    xm, xk, xw, xp, xz, xts, xfc, xtmu, slots = [], [], [], [], [], [], [], [], []
    for P, MV, vp, upper, (dn, df), kind, farclip, tmu, ts in xfs:
        m, planes, (za, zb) = _fold(P, MV, vp, upper, dn, df)
        xm.append(m)
        xk.append(kind)
        xw.append((_w(4.0), _w(4096.0)))
        xp.append(tuple(_w(float(v)) for v in planes))
        xz.append((_w(za), _w(zb)))
        xts.append(tuple(_w(float(v)) for v in ts))
        xfc.append(farclip)
        xtmu.append(tmu)
        ss = []
        for i in range(64):
            if kind == 0:
                pos = (rnd.uniform(-60, 700), rnd.uniform(-60, 540), rnd.uniform(-130000, 130000))
            else:
                u = rnd.random()
                if u < 0.7:
                    W = rnd.uniform(5, 3000)
                elif u < 0.8:
                    W = rnd.uniform(3000, 6000)
                else:
                    W = rnd.uniform(-50, 4)
                if W > 0:
                    xe, ye = W * rnd.uniform(-1.6, 1.6), 0.75 * W * rnd.uniform(-1.6, 1.6)
                else:
                    xe, ye = rnd.uniform(-50, 50), rnd.uniform(-50, 50)
                special = {56: (3.0, -2.0, 4.0), 57: (100.0, 50.0, 4096.0), 58: (100.0, 0.0, 100.0),
                           59: (1.0, 1.0, 0.0)}
                if i in special:
                    xe, ye, W = special[i]
                pos = (W, -xe, ye)                    # object space: x = -z_eye, y = -x_eye
                if 60 <= i <= 63:                     # R_PolyBlend's quad
                    pos = (10.0, 100.0 if i in (60, 63) else -100.0, 100.0 if i < 62 else -100.0)
            col = [rnd.uniform(0, 255) for _ in range(4)]
            tex = [rnd.uniform(-3, 3) for _ in range(4)]
            if rnd.random() < 0.1:
                tex[0] = rnd.choice((-1, 1)) * rnd.uniform(100, 400)
            ss.append([_w(v) for v in (*pos, *tex, *col)])
        slots.append(ss)
    polys = [[60, 61, 62, 63]]
    sizes = [1] * 4 + [2] * 4 + [3] * 20 + [4] * 9 + [5, 6, 7, 8] * 2 + [3, 4]
    for n in sizes:
        polys.append(rnd.sample(range(64), n))
    # program B: 128 vertices around Quake II's view, colours fl(k / 255)
    bpos, bcol, btex = [], [], []
    for i in range(128):
        u = rnd.random()
        if u < 0.8:
            W, a, b = rnd.uniform(8, 2500), rnd.uniform(-0.95, 0.95), rnd.uniform(-0.95, 0.95)
        elif u < 0.92:
            W, a, b = rnd.uniform(8, 2500), rnd.uniform(1.1, 3) * rnd.choice((-1, 1)), \
                rnd.uniform(-1.5, 1.5)
        else:
            W, a, b = rnd.uniform(-30, 3.5), rnd.uniform(-2, 2), rnd.uniform(-2, 2)
        xe, ye = (W * a, 0.75 * W * b) if W > 0 else (a * 10, b * 10)
        bpos.append([_w(v) for v in (W, -xe, ye)])
        bcol.append([_w_exact(Fraction(rnd.randrange(256), 255)) for _ in range(4)])
        tex = [rnd.uniform(-4, 4) for _ in range(4)]
        if rnd.random() < 0.1:
            tex[0] = rnd.choice((-1, 1)) * rnd.uniform(100, 300)
        btex.append([_w(v) for v in tex])
    ptpos, ptcol = [], []
    for i in range(64):
        W = rnd.uniform(10, 1000)
        xe, ye = W * rnd.uniform(-0.9, 0.9), 0.75 * W * rnd.uniform(-0.9, 0.9)
        ptpos.append([_w(v) for v in (W, -xe, ye)])
        ptcol.append([_w_exact(Fraction(4 * i + j, 255)) for j in range(4)])
    modes = [(GL["POINTS"], 10, 3), (GL["LINES"], 20, 11), (GL["LINE_STRIP"], 30, 19),
             (GL["LINE_LOOP"], 70, 27), (GL["TRIANGLES"], 99, 5), (GL["TRIANGLE_STRIP"], 100, 13),
             (GL["TRIANGLE_FAN"], 100, 21), (GL["QUADS"], 100, 29), (GL["QUAD_STRIP"], 100, 37),
             (GL["POLYGON"], 40, 45)]
    words = _word_patterns()

    def arr(name, ctype, rows):
        def fmt(v):
            if isinstance(v, (list, tuple)):
                return "{" + ", ".join(fmt(x) for x in v) + "}"
            return f"0x{v:08x}u" if ctype == "FxU32" else str(v)
        dims = ""
        r = rows
        while isinstance(r, (list, tuple)):
            dims += f"[{len(r)}]"
            r = r[0]
        return f"static const {ctype} {name}{dims} = {fmt(rows)};\n"

    out = ["/* wp5_cases.h - written by tests/python/test_minigl_x87_xform.py (seed 20261222) */\n",
           f"#define WP5_NXF {len(xfs)}\n#define WP5_NPOLY {len(polys)}\n#define WP5_NB 128\n",
           f"#define WP5_NMODE {len(modes)}\n#define WP5_NWORDS {len(words)}\n",
           arr("wp5_xf_m", "FxU32", xm), arr("wp5_xf_kind", "int", xk),
           arr("wp5_xf_w", "FxU32", xw), arr("wp5_xf_p", "FxU32", xp),
           arr("wp5_xf_z", "FxU32", xz), arr("wp5_xf_ts", "FxU32", xts),
           arr("wp5_xf_farclip", "int", xfc), arr("wp5_xf_tmu", "int", xtmu),
           arr("wp5_slot", "FxU32", slots),
           arr("wp5_poly_n", "int", [len(p) for p in polys]),
           arr("wp5_poly_i", "int", [p + [0] * (8 - len(p)) for p in polys]),
           arr("wp5_bpos", "FxU32", bpos), arr("wp5_bcol", "FxU32", bcol),
           arr("wp5_btex", "FxU32", btex), arr("wp5_ptpos", "FxU32", ptpos),
           arr("wp5_ptcol", "FxU32", ptcol), arr("wp5_mode", "int", [list(m) for m in modes]),
           arr("wp5_words", "FxU32", words)]
    return "".join(out)


def _word_patterns():
    """rows of (x, y, z, s0, t0, s1, t1) words: every kind of float32 bit pattern"""
    special = [0x00000000, 0x80000000, 0x00000001, 0x807FFFFF, 0x00800000, 0x7F7FFFFF,
               0x7F800000, 0xFF800000, 0x7FC00000, 0x7FC12345, 0xFFC00001, 0x7F800001,
               0x7FBFFFFF, 0xFF800123, 0x3F800000, 0xC2C80000, 0x3EAAAAAB, 0x4B400000]
    rnd = random.Random(7)
    rows = []
    for i in range(40):
        rows.append([special[(i * 7 + k) % len(special)] if (i + k) % 3 else rnd.getrandbits(32)
                     for k in range(7)])
    return rows


# ---- building ---------------------------------------------------------------------------

def _run(cmd, **kw):
    return subprocess.run([str(c) for c in cmd], capture_output=True, text=True, **kw)


def _dll_cflags():
    """the CFLAGS of voodoo-cleanroom/minigl/Makefile, without its path-dependent entries"""
    text = (MGL / "Makefile").read_text()
    m = re.search(r"^CFLAGS\s*:=\s*((?:[^\n]*\\\n)*[^\n]*)$", text, re.M)
    assert m, "no CFLAGS := line in voodoo-cleanroom/minigl/Makefile"
    flags = [f for f in m.group(1).replace("\\\n", " ").split() if "$(" not in f]
    for want in ("-O2", "-mfpmath=387", "-march=pentium", "-mno-sse", "-ffreestanding"):
        assert want in flags, f"the DLL's CFLAGS lost {want}: re-check what this test assumes"
    return flags


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    """the four modules and the wrapper, compiled by mingw with the DLL's flags"""
    if MINGW is None or MNM is None or MOBJDUMP is None:
        pytest.skip("i686-w64-mingw32 gcc/nm/objdump absent - WP5's modules were NOT built or "
                    "run as the DLL's x87 code")
    d = tmp_path_factory.mktemp("wp5_x87")
    (d / "wp5_cases.h").write_text(_cases_header())
    (d / "wp5_wrap.c").write_text(WRAP_C)
    flags = _dll_cflags()
    objs = {}
    for m in MODULES:
        o = d / f"{m}.obj"
        r = _run([MINGW, *flags, "-c", SRC / f"{m}.c", "-o", o])
        assert r.returncode == 0, r.stderr
        assert "warning" not in r.stderr, r.stderr
        objs[m] = o
    o = d / "wrap.obj"
    r = _run([MINGW, *flags, "-fno-tree-loop-distribute-patterns", "-I", SRC, "-I", d, "-c",
              d / "wp5_wrap.c", "-o", o])
    assert r.returncode == 0, r.stderr
    assert "warning" not in r.stderr, r.stderr
    objs["wrap"] = o
    return d, objs


def _parse(text):
    """[(tag, {key: value}, words or None)] from the driver's or the reference's report"""
    out, lines, i = [], text.splitlines(), 0
    while i < len(lines):
        ln = lines[i]
        i += 1
        if not ln.strip():
            continue
        parts = ln.split()
        kv = dict(p.split("=", 1) for p in parts[1:])
        words = None
        if i < len(lines) and lines[i] == "DATA":
            i += 1
            words = []
            while lines[i] != "ENDDATA":
                words.extend(int(t, 16) for t in lines[i].split())
                i += 1
            i += 1
        out.append((parts[0], kv, words))
    return out


@pytest.fixture(scope="module")
def reference(built):
    """the host build's report (x86-64 SSE: every float operation rounded to float once, as
    the x87 at PC24 rounds it; no fused multiply-add, which a host compiler targeting a CPU
    with FMA would otherwise use for a * b + c)"""
    if HOSTCC is None:
        pytest.skip("no host C compiler - the reference was NOT built")
    d, _ = built
    (d / "wp5_ref.c").write_text(REF_C)
    exe = d / "wp5_ref"
    r = _run([HOSTCC, "-std=gnu11", "-O0", "-ffp-contract=off", "-w", "-I", SRC, "-I", STUBS,
              "-I", d, d / "wp5_ref.c", "-lm", "-o", exe])
    assert r.returncode == 0, r.stderr
    r = _run([exe], timeout=300)
    assert r.returncode == 0, r.stderr
    rep = _parse(r.stdout)
    assert rep[-1][0] == "END", r.stdout[-2000:]
    return rep


def _pcrel_fields(path):
    """(the file offsets of every R_386_PC32 field in the ELF object at path, the values of the
    fields whose relocation names a symbol rather than a section)"""
    b = path.read_bytes()
    assert b[:4] == b"\x7fELF" and b[4] == 1 and b[5] == 1, path
    shoff, = struct.unpack_from("<I", b, 0x20)
    shentsize, shnum = struct.unpack_from("<HH", b, 0x2E)
    secs = [struct.unpack_from("<10I", b, shoff + i * shentsize) for i in range(shnum)]
    fields, named = [], []
    for sh in secs:
        sh_type, sh_offset, sh_size, sh_link, sh_info = sh[1], sh[4], sh[5], sh[6], sh[7]
        assert sh_type != 4, f"{path.name}: SHT_RELA - the fix below assumes REL"
        if sh_type != 9:
            continue
        target_off, symtab = secs[sh_info][4], secs[sh_link]
        for k in range(sh_offset, sh_offset + sh_size, 8):
            r_offset, r_info = struct.unpack_from("<II", b, k)
            if r_info & 0xFF != 2:                       # R_386_PC32 only
                continue
            at = target_off + r_offset
            fields.append(at)
            st_name, _, _, st_info = struct.unpack_from("<IIIB", b, symtab[4] + (r_info >> 8) * 16)
            if st_name and st_info & 0xF != 3:           # a named symbol, not a section's
                named.append(struct.unpack_from("<i", b, at)[0])
    return fields, named


def _fix_pe_pcrel(paths):
    """objcopy carries a PE object's PC-relative relocations into ELF with the field unchanged,
    and the two disagree about the field: PE's REL32 counts from the END of the 4-byte field
    (a call to a symbol holds 0), ELF's R_386_PC32 adds the field to (symbol - start of the
    field) (the same call holds -4). Left alone, every call from one of these objects to a
    function outside its own section lands 4 bytes in (measured: the wrapper's call entered
    mgl_xform at +4, past its pushes, and the run died). This moves every R_386_PC32 field by -4
    - but only when the fields against named symbols show the PE convention (all 0); when they
    show ELF's already (all -4: an objcopy that converts them) it changes nothing, and anything
    else fails loudly. Returns {path: fields moved}."""
    found = {q: _pcrel_fields(q) for q in paths}
    named = [v for _, vals in found.values() for v in vals]
    if named and all(v == -4 for v in named):
        return {q: 0 for q in paths}
    assert named and all(v == 0 for v in named), \
        f"PC-relative fields against symbols hold {sorted(set(named))[:8]} - neither PE's 0 " \
        f"nor ELF's -4: the conversion is not understood"
    moved = {}
    for q, (fields, _) in found.items():
        b = bytearray(q.read_bytes())
        for at in fields:
            v, = struct.unpack_from("<i", b, at)
            struct.pack_into("<i", b, at, v - 4)
        q.write_bytes(bytes(b))
        moved[q] = len(fields)
    return moved


@pytest.fixture(scope="module")
def x87(built):
    """the 32-bit run of the mingw objects: the driver's report"""
    if HOSTCC is None or LD is None or OBJCOPY is None:
        pytest.skip("host gcc / ld / objcopy absent - the 32-bit x87 run did NOT happen")
    d, objs = built
    names = set()
    for o in objs.values():
        for ln in _run([MNM, o]).stdout.splitlines():
            parts = ln.split()
            if parts and "@" in parts[-1]:
                names.add(parts[-1])
    (d / "rename.txt").write_text("".join(f"{n} {n.replace('@', '_at_')}\n" for n in sorted(names)))
    elfs = []
    for k, o in objs.items():
        e = d / f"{k}.o"
        r = _run([OBJCOPY, "-I", "pe-i386", "-O", "elf32-i386", "--redefine-syms",
                  d / "rename.txt", o, e])
        if r.returncode != 0:
            pytest.skip("this objcopy cannot turn pe-i386 into elf32-i386 - the x87 run did NOT "
                        "happen: " + r.stderr.strip())
        elfs.append(e)
    _fix_pe_pcrel(elfs)
    cws = ", ".join(f"0x{c:04X}" for c in CALLER_CWS)
    mcws = ", ".join(f"0x{c:04X}" for c in MASK_CWS)
    (d / "wp5_drv.c").write_text(DRIVER_C.replace("CALLER_CWS", cws).replace("MASK_CWS", mcws))
    drv = d / "drv.o"
    r = _run([HOSTCC, *X86_CFLAGS, "-c", d / "wp5_drv.c", "-o", drv])
    if r.returncode != 0 and ("-m32" in r.stderr or "elf_i386" in r.stderr):
        pytest.skip("no 32-bit host build - the x87 run did NOT happen: " + r.stderr[-400:])
    assert r.returncode == 0, r.stderr
    exe = d / "wp5_x87"
    r = _run([LD, "-m", "elf_i386", "-static", "-nostdlib", "-e", "_start", "-o", exe, drv,
              *elfs])
    assert r.returncode == 0, r.stderr
    dis = _run(["objdump", "-d", exe]).stdout if shutil.which("objdump") else ""
    inside = re.findall(r"\scall\s+[0-9a-f]+ <([^>]+\+0x[0-9a-f]+)>", dis)
    assert not inside, f"calls land inside functions after the conversion: {inside[:6]}"
    r = _run([exe], timeout=300)
    assert r.returncode == 0, (r.returncode, r.stdout[-3000:], r.stderr[-2000:])
    rep = _parse(r.stdout)
    assert rep and rep[-1][0] == "END", r.stdout[-3000:]
    return rep


def _section(rep, tag):
    return [(kv, w) for t, kv, w in rep if t == tag]


def _first_diff(a, b):
    for i, (x, y) in enumerate(zip(a, b)):
        if x != y:
            return i, x, y
    return min(len(a), len(b)), None, None


# ---- the objects ----------------------------------------------------------------------------

def test_the_modules_need_only_each_other_and_the_fakes(built):
    _, objs = built
    for m in MODULES:
        und = {ln.split()[-1] for ln in _run([MNM, "-u", objs[m]]).stdout.splitlines()
               if ln.strip() and not ln.endswith(":")}
        assert und <= ALLOWED_UNDEF[m], (m, sorted(und - ALLOWED_UNDEF[m]))


@functools.lru_cache(maxsize=1)
def _audit():
    """voodoo-cleanroom/minigl/audit.py, the checks the DLL build runs (imported, not run),
    without writing a __pycache__ into the tree (test_minigl_build.py checks there is none)"""
    spec = importlib.util.spec_from_file_location("mglx_audit_wp5", MGL / "audit.py")
    mod = importlib.util.module_from_spec(spec)
    old = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        spec.loader.exec_module(mod)
    finally:
        sys.dont_write_bytecode = old
    return mod


def _functions(obj):
    """audit.py's parse of objdump -d: [{name, start, insns: [(address, mnemonic, operands)]}]"""
    return _audit().parse_disasm(_run([MOBJDUMP, "-d", obj]).stdout)


# everything that reads or writes the x87 control word
CW_INSN = re.compile(r"^(fldcw|fnstcw|fstcw|fldenv|fnstenv|fstenv|frstor|fnsave|fsave|fninit|"
                     r"finit|fnclex|fclex)$")


def test_audit_py_passes_the_objects(built):
    """audit.py's cpu and x87 checks on the four objects, with every function's source file
    known - the DLL build applies the same two checks to the linked DLL"""
    _, objs = built
    audit = _audit()
    for m in MODULES:
        funcs = _functions(objs[m])
        assert funcs, m
        assert audit.cpu_findings(funcs) == [], m
        file_of = {f["name"]: f"{m}.c" for f in funcs}
        assert audit.x87_findings(funcs, file_of) == [], m


def test_only_mgl_flush_touches_the_control_word(built):
    """the control word is saved and loaded in mgl_flush and nowhere else in WP5's modules:
    xform, clip, the emitters and every entry point run in the word mgl_flush set (or, outside
    a flush, touch no float but the colour scale)"""
    _, objs = built
    where = {}
    for m in MODULES:
        for f in _functions(objs[m]):
            cw = [op for _, op, _ in f["insns"] if CW_INSN.match(op)]
            if cw:
                where[f["name"]] = cw
    assert list(where) == ["_mgl_flush"], where
    assert sorted(where["_mgl_flush"]) == ["fldcw", "fldcw", "fnstcw"], where


def test_the_coordinates_never_pass_through_the_x87(built):
    """glVertex*, glTexCoord2f and glMTexCoord2f[v]SGIS copy their arguments as integer words
    (vtx_word): before that GCC moved them with fld/fstp, which quiets a signalling NaN and does
    not pair on the P5"""
    _, objs = built
    fns = {f["name"]: f["insns"] for f in _functions(objs["vtx"])}
    for fn in ("_glVertex2f@8", "_glVertex3f@12", "_glVertex3fv@4", "_glTexCoord2f@8",
               "_glMTexCoord2fSGIS@12", "_glMTexCoord2fvSGIS@8"):
        x87 = [op for _, op, _ in fns[fn] if op.startswith("f")]
        assert not x87, f"{fn} moves the caller's words through the x87: {x87}"


def _int_run_after(insns, k):
    """the integer instructions after insns[k] before the next x87 instruction, a branch or
    a call: what the P5 runs while an FDIV at insns[k] is in flight"""
    n = 0
    for _a, op, _o in insns[k + 1:]:
        if op.startswith("f") or op.startswith("j") or op in ("call", "ret", "wait", "fwait"):
            break
        n += 1
    return n


def test_the_divide_runs_under_the_integer_copies(built):
    """the P5's FDIV takes 19 clocks at PC24 (Quake II's word); integer instructions run while
    it is in flight, the next x87 instruction waits for it. mgl_xform has one divide per
    vertex (1 / w'), and the integer word copies of r, g, b, a and z are issued after it and
    before anything reads oow. The old order (x, y, ooz first) put the dependent fmul right
    after the fdivr and the copies after that: 0 integer instructions under the divide"""
    _, objs = built
    fns = {f["name"]: f["insns"] for f in _functions(objs["xform"])}
    insns = fns["_mgl_xform"]
    divs = [k for k, (_a, op, _o) in enumerate(insns) if op.startswith("fdiv")]
    assert len(divs) == 1, [insns[k] for k in divs]
    for k in divs:
        n = _int_run_after(insns, k)
        assert n >= 5, ("only %d integer instruction(s) under the divide: %s"
                        % (n, insns[k:k + 8]))


# ---- the 32-bit run -------------------------------------------------------------------------

def test_xform_and_clip_at_pc24_give_the_reference_bits(x87, reference):
    pure = _section(x87, "PURE")
    kv, words = pure[0]
    assert int(kv["cw"], 16) == 0x007F
    assert int(kv["after"], 16) == 0x007F and int(kv["tag"], 16) == 0xFFFF, kv
    ref = _section(reference, "PURE")[0][1]
    assert int(kv["n"]) == len(ref) > 6 * (1 + 64 * 21)
    i, a, b = _first_diff(words, ref)
    assert words == ref, f"word {i}: x87 PC24 {a and hex(a)}, reference {b and hex(b)}"


def test_pc53_and_pc64_give_other_bits_so_the_flush_loads_pc24(x87):
    for kv, _ in _section(x87, "PURE")[1:]:
        cw = int(kv["cw"], 16)
        assert int(kv["after"], 16) == cw and int(kv["tag"], 16) == 0xFFFF, kv
        assert int(kv["diff"]) > 0, f"at 0x{cw:04x} xform and clip gave PC24's bits: the " \
                                    f"comparison has no teeth"


def _vertex_fields(words):
    """for each word of a flush stream, its GrVertex field 0-14, or -1 (a marker or a header)"""
    out, i = [], 0
    while i < len(words):
        w = words[i]
        out.append(-1)
        i += 1
        if w >> 28 == 0xB:
            continue
        n = w & 0xFFFF
        out.extend(list(range(15)) * n)
        i += 15 * n
    return out


COLOUR_FIELDS = (3, 4, 5, 7)          # GrVertex r, g, b, a


def test_mgl_flush_runs_at_pc24_rn_for_every_caller_word_and_gives_it_back(x87, reference):
    runs = _section(x87, "FLUSH")
    assert [int(kv["cw"], 16) for kv, _ in runs] == CALLER_CWS + MASK_CWS
    rkv = _section(reference, "FLUSH")[0][0]
    for kv, _ in runs:
        cw = int(kv["cw"], 16)
        assert int(kv["bad"]) == 0, f"caller 0x{cw:04x}: a Glide call ran at {kv['firstbad']}, " \
                                    f"not 0x{cw & 0xF0FF | 0x3F:04x}"
        assert int(kv["after"], 16) == cw, f"caller 0x{cw:04x}: came back with {kv['after']}"
        assert int(kv["tag"], 16) == 0xFFFF, f"caller 0x{cw:04x}: x87 stack left {kv['tag']}"
        assert int(kv["over"]) == 0
        for k in ("n", "calls", "flushes", "clipped", "culled", "unsup"):
            assert kv[k] == rkv[k], (cw, k, kv[k], rkv[k])
    assert int(rkv["clipped"]) > 0 and int(rkv["culled"]) > 0, rkv
    assert int(rkv["flushes"]) > 2 * 10, "the modes never split a batch"
    assert int(rkv["unsup"]) == 0, rkv


def test_glide_gets_the_same_words_whatever_the_callers_word(x87):
    """at round to nearest the caller's precision changes nothing Glide gets (PC24, PC53, PC64);
    under a directed rounding mode only the colour may move, because glColor scales it by 255 at
    the caller's word (mgl.h: MglSlot colours are already scaled): an ulp at a vertex (rounding
    up, fl(k / 255) * 255 lies above k), measured 2 where the clipper interpolates such colours,
    bounded here by 2^-12 where one colour step is 1. Positions, ooz, oow and the texture
    coordinates are computed inside mgl_flush, at PC24 round to nearest, and never move."""
    runs = _section(x87, "FLUSH")
    base = runs[0][1]
    fields = _vertex_fields(base)
    assert len(fields) == len(base)
    moved = {}
    for kv, words in runs[1:]:
        cw = int(kv["cw"], 16)
        assert len(words) == len(base), cw
        diffs = [i for i, (a, b) in enumerate(zip(words, base)) if a != b]
        if cw & 0x0C00 == 0:
            assert not diffs, f"caller 0x{cw:04x} (round to nearest): {len(diffs)} words differ"
            continue
        for i in diffs:
            assert fields[i] in COLOUR_FIELDS, \
                f"caller 0x{cw:04x}: word {i} (GrVertex field {fields[i]}) moved: " \
                f"0x{words[i]:08x} against 0x{base[i]:08x}"
            assert abs(_f(words[i]) - _f(base[i])) <= 2.0 ** -12, \
                (cw, i, _f(words[i]), _f(base[i]))
        moved[cw] = len(diffs)
    assert len(moved) == 9, moved


def test_the_flush_draws_the_reference_bits(x87, reference):
    """what Glide gets with the caller at Quake II's PC24 is what the host reference computes"""
    words = _section(x87, "FLUSH")[0][1]
    ref = _section(reference, "FLUSH")[0][1]
    i, a, b = _first_diff(words, ref)
    assert words == ref, f"word {i}: x87 {a and hex(a)}, reference {b and hex(b)}"


def _records(words):
    """[(marker, [(kind, [GrVertex words])])] from a flush stream"""
    out, i = [], 0
    while i < len(words):
        w = words[i]
        i += 1
        if w >> 28 == 0xB:
            out.append((w, []))
            continue
        n = w & 0xFFFF
        out[-1][1].append((w >> 24, [words[i + 15 * k:i + 15 * k + 15] for k in range(n)]))
        i += 15 * n
    return out


def test_the_k_round_trip_in_the_dlls_code(x87):
    """glColor4f(fl(k / 255)) draws exactly k for every k with the caller rounding to nearest
    (Quake II's word, and PC53/PC64), down or toward zero; rounding up it may draw the float
    above k (fl(k / 255) lies above k / 255 for every 0 < k < 255)"""
    for kv, words in _section(x87, "FLUSH"):
        cw = int(kv["cw"], 16)
        recs = _records(words)
        marker, draws = recs[0]
        assert marker == 0xB0000000 | 64 and len(draws) == 64
        bad = []
        for i, (kind, (v,)) in enumerate(draws):
            assert kind == 0x44
            got = [v[3], v[4], v[5], v[7]]                     # GrVertex r, g, b, a
            want = [_w(float(4 * i + j)) for j in range(4)]
            ok = got == want if cw & 0x0C00 != 0x0800 else \
                all(g in (w, w + 1) for g, w in zip(got, want))
            if not ok:
                bad.append((want, got))
        assert not bad, f"caller 0x{cw:04x}: glColor4f(fl(k / 255)) did not draw k: {bad[:4]}"


def test_vertex_and_texture_words_arrive_bit_for_bit(x87):
    rows = _word_patterns()
    runs = _section(x87, "WORDS")
    assert len(runs) == len(CALLER_CWS)
    for kv, words in runs:
        cw = int(kv["cw"], 16)
        assert int(kv["after"], 16) == cw and int(kv["tag"], 16) == 0xFFFF, kv
        assert len(words) == 7 * len(rows), kv
        for i, row in enumerate(rows):
            got = words[7 * i:7 * i + 7]
            assert got == row, (f"caller 0x{cw:04x}, row {i}: slot {[hex(g) for g in got]}, "
                                f"given {[hex(r) for r in row]}")
