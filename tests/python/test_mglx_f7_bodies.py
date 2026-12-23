"""mglx (voodoo-cleanroom/minigl) plan item F7: emit_x87u.S's three bodies for the UNPACKED
colour layouts - mgl_pkt_x87_10 (X Y R G B A Z Wb S0 T0, Quake II's 0x0000bc00),
mgl_pkt_x87_a7 (X Y A Z Wb S0 T0, 0x0000b800) and mgl_pkt_x87_a9 (X Y A Z Wb S0 T0 S1 T1,
0x0002b800) - AS MINGW BUILDS THEM FOR THE DLL, run as x87 code on this host against
emit_pkt.c's C body (clean-room lane, 2026-12-23; evidence voodoo-cleanroom/voodoo2/results/
f7_1223).

emit_pkt.c (MGL_EMIT_X87=1 MGL_EMIT_X87U=1, as the Makefile builds it when emit_x87u.S is in
src/), xform.c, emit_x87.S, emit_x87u.S and a shim are built by i686-w64-mingw32-gcc with the
CFLAGS of voodoo-cleanroom/minigl/Makefile, turned into ELF (objcopy -I pe-i386 -O elf32-i386,
'@' renamed, emit_pkt.c's static pk_body_c and pk_prep_build made global, PC-relative fields
moved as tests/python/test_minigl_x87_xform.py explains) and linked with a freestanding 32-bit
driver (ld -m elf_i386 -nostdlib, Linux system calls only). Every C source is in this file.
Everything runs at PC24, round to nearest, all exceptions masked (mgl_flush's word).

Part 1 - demo1's RECORDED Quake II batches (tools/pkttime's demo1.pktrec, md5-checked: 19,160
mgl_emit_pkt calls, unpacked colour), replayed through mgl_emit_pkt the way pkttime replays
them - one mgl_pkt_attach per pass, the batches in recorded order, Glide's layout synced only
when it changes - under MGLX_EMIT=c, asmu, ASMU, asm and unset. For every batch, every pass
writes the c pass's words, bit for bit, returns its count, and counts the same packets,
vertices, refusals and culls as the recording says the recorder's mglx did; nothing outside
the packets is touched; EBX ESI EDI EBP ESP come back, the control word is unchanged and the
x87 stack is empty. asmu runs mgl_pkt_x87_10 and mgl_pkt_x87_a9 on the recording; the default
and asm never run an emit_x87u.S body. Hand-built batches appended to the recording pin the
dispatch rule (pk_choose) per MGLX_EMIT: which body each layout, form and shading reaches.

Part 2 - EDGE CASES, each body called directly on a MglPktRun next to the C body (mgl_xform's
window vertices, as mgl_emit_pkt gives it): random transforms (perspective, orthographic and
generic; depth planes near and far and reversed; every TMU map a layout allows; the R8 limit;
software culling either way round; strip parity; kmax 1..15 so packets end FULL and continue)
with w just above and below the near bound and W_MIN, negative and denormal w, vertices the C
body rejects for each reason it has, colours at exactly 0 and 1.0 and 255.0 and past them
(negative, NaN quiet and signalling, infinities, denormals - copied as bits, so they must
survive), texture coordinates of k + 0.5 texels and products that are exact PC24 TIES (the
probe cases check the words hold the round-to-even result and that rounding half up would
have given another word). Each call: the C body's k, its words (and nothing else: guard
words), its cursor; the ABI as above. Calls outside the contract return 0 with stop = STOP,
change no other field and touch no word. Last, 120 cases with R8 textures on TMU 1 only
(r8tmus = 2: TMU 1's limit is r8lim, TMU 0 has none), a TMU 1 coordinate past or at the limit
or special: the random cases never had the two limits differ (review, 2026-12-23).

Part 3 - MUTANTS: emit_x87u.S with one instruction changed (B read from G's slot; the alpha
read from B's slot; T1 scaled by S1's scale) or with one of the first build's two faults put
back in the drain as it is now (the last drain pair moved after the X and Y test; ORTHO's
words 0 and 1 never drained) is built and run the same way, and the run must FAIL at the word
that instruction writes - a test that cannot see one wrong word proves nothing. demo1's
recording sees only B read from G's slot (its 0x2b800 slots all carry b = a = 255.0, TMU 1's
two scales are equal and no vertex of it is refused by the X and Y test or drawn ORTHO); the
hand-built dispatch batches see that one and the alpha one; the edge cases see all of them.
One more: the 7- and 10-word bodies' TMU 1 check (_h1) made to use TMU 0's limit passes every
edge case but the r8tmus = 2 ones, and fails those (the review found it passed all of them).

Part 4 - the .243 plan's tools against fakes: run243.py --ux runs pkttime's checku and timeu
and passes only on reports that name those modes and carry pass UX; it leaves the chat client
running (a PROCKILL of a console program on Win98 orphans its DOS VM, and Windows then will
not shut down); when DONE.TXT never comes it logs WINLIST and PROCLIST and keeps the box held
instead of releasing it. pktcost.py reads pass UX from a report and from a trace index (pass 4)
and prices emit_x87u.S's bodies as they are; a drain into the SINK on the stack is not a FIFO
word.

SKIPs loudly without i686-w64-mingw32 gcc/nm/objdump, without emit_x87u.S in src/, without a
host gcc that builds -m32, objcopy that reads pe-i386 and ld -m elf_i386, and (part 1 only)
without the recording: MGLX_F7_PKTREC=<path>, or a copy under voodoo-cleanroom/minigl/out/
pkttime3, out/pkttime_f7 or ~/.retro-fleet/v2-evidence/2026-12-23/mglx1223 with its md5.
"""
import functools
import hashlib
import importlib.util
import math
import os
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
MINGW = shutil.which("i686-w64-mingw32-gcc")
MNM = shutil.which("i686-w64-mingw32-nm")
MOBJDUMP = shutil.which("i686-w64-mingw32-objdump")
HOSTCC = shutil.which("gcc") or shutil.which("cc")
OBJCOPY = shutil.which("objcopy")
LD = shutil.which("ld")
X86_CFLAGS = ["-m32", "-std=gnu11", "-O1", "-Wall", "-ffreestanding", "-fno-builtin", "-fno-pie",
              "-fno-stack-protector", "-fno-asynchronous-unwind-tables",
              "-fno-tree-loop-distribute-patterns", "-mno-sse"]
SEED = 0x5EED_F7F7
CASES = 3200            # random direct-call batches (generated in ~1 s)

REC_MD5 = "e18f7e4a2d8376f62b61bed1e8691bc7"     # demo1.pktrec (mglx 3e915aa5's recorder)
REC_PLACES = (MGL / "out" / "pkttime3" / "demo1.pktrec",
              MGL / "out" / "pkttime_f7" / "demo1.pktrec",
              Path.home() / ".retro-fleet" / "v2-evidence" / "2026-12-23" / "mglx1223" /
              "demo1.pktrec")

# mgl_pkt.h's values (read from it below, and checked against these)
TRIS, STRIP, FAN, QUADS = 0, 1, 2, 3
FULL, END, NEXT, STOP = 0, 1, 2, 3
S_X, S_Y, S_OOZ, S_OOW, S_SOW0, S_TOW0, S_SOW1, S_TOW1 = 0, 1, 6, 8, 9, 10, 12, 13
S_R, S_G, S_B, S_A, S_ARGB, S_PRGB = 16, 17, 18, 19, 20, 21
PERSP, ORTHO, GENERIC = 1, 0, 2
R8_LIM = 0x45F00000
FLAT_NONE, FLAT_TRI = 0, 1

# the three bodies: their words, sources, TMUs
LAYOUTS = {
    10: (S_X, S_Y, S_R, S_G, S_B, S_A, S_OOZ, S_OOW, S_SOW0, S_TOW0),
    7: (S_X, S_Y, S_A, S_OOZ, S_OOW, S_SOW0, S_TOW0),
    9: (S_X, S_Y, S_A, S_OOZ, S_OOW, S_SOW0, S_TOW0, S_SOW1, S_TOW1),
}
# the record offsets of a vertex's S0 T0 (S1 T1)
ST_WORDS = {10: (8, 9), 7: (5, 6), 9: (5, 6, 7, 8)}

# GL's enums, Glide's paramMask bits (mgl_transport.h)
GL_TRIANGLES, GL_TRIANGLE_STRIP, GL_TRIANGLE_FAN, GL_QUADS, GL_POLYGON = 4, 5, 6, 7, 9
GL_FLAT, GL_SMOOTH = 0x1D00, 0x1D01
PM_10 = 0x0000BC00      # RGB A Z Wb ST0: X Y R G B A Z Wb S0 T0
PM_A7 = 0x0000B800      # A Z Wb ST0: X Y A Z Wb S0 T0 (Quake II's sky box: GL_QUADS)
PM_A9 = 0x0002B800      # A Z Wb ST0 ST1: X Y A Z Wb S0 T0 S1 T1
PM_P7 = 0x1000BC00      # packed ARGB Z Wb ST0: X Y ARGB Z Wb S0 T0 (emit_x87.S's)
HDR_PMASK = (0xFFF << 10) | (1 << 28)


SHIM_C = r"""/* f7_shim.c - written by tests/python/test_mglx_f7_bodies.py: mgl_emit_pkt driven the
 * way tools/pkttime/pkttime.c drives it - one mgl_pkt_attach per pass, the batches in recorded
 * order, Glide's layout changed (a new state serial and mgl_pkt_sync) only when a batch's
 * differs - over the driver's memory FIFO. Compiled by mingw with the DLL's flags, as
 * emit_pkt.c is. */
#include "mgl.h"
#include "mgl_pkt.h"

static MglCtx sh_ctx;
static FxU32 *sh_ptr;
static FxI32 sh_room, sh_vb;
static FxU32 sh_pm, sh_hdr, sh_serial = 0x5E1A10u, sh_rooms, sh_forgets;
static FxI32 sh_xfi = -1;
static FxV2XTransport sh_tp;

static void MGL_GRAPI sh_makeroom(FxI32 bytes)
{
    sh_rooms++;
    if (sh_room < bytes)
        sh_room = bytes;
}
static void MGL_GRAPI sh_forget(void)
{
    sh_forgets++;
}
static const FxV2XTransport *MGL_GRAPI sh_get(FxU32 abi)
{
    return abi == FXV2X_ABI ? &sh_tp : 0;
}
void *shim_getter(void)
{
    return (void *)sh_get;
}

/* a pass: MGLX_EMIT as the driver's GetEnvironmentVariableA gives it, then mgl_pkt_attach;
   1 = step C attached */
int shim_attach(void)
{
    volatile FxU32 *cw = (volatile FxU32 *)&sh_ctx;
    unsigned i;
    for (i = 0; i < sizeof sh_ctx / 4; i++)
        cw[i] = 0;
    sh_tp.abi = FXV2X_ABI;
    sh_tp.size = (FxU32)sizeof sh_tp;
    sh_tp.fifoPtr = &sh_ptr;
    sh_tp.fifoRoom = &sh_room;
    sh_tp.cullStripHdr = &sh_hdr;
    sh_tp.paramMask = &sh_pm;
    sh_tp.vertexBytes = &sh_vb;
    sh_tp.stateSerial = &sh_serial;
    sh_tp.flags = 0;
    sh_tp.makeRoom = sh_makeroom;
    sh_tp.forget = sh_forget;
    mgl_sw.transport = 1;
    mgl_sw.validate = 0;
    mgl_sw.hdrfirst = 0;
    sh_ctx.wg.open = 1;
    sh_pm = sh_hdr = 0;
    sh_vb = 0;
    sh_serial += 0x100;
    sh_xfi = -1;
    mgl_pkt_attach(&sh_ctx);
    return sh_ctx.em.tp != 0;
}

int shim_detach(void)
{
    mgl_pkt_detach(&sh_ctx);
    return 0;
}

/* b: a batch record (the driver documents it), xf its MglXf's 33 words, s its slots, fifo
   and room (bytes) the FIFO; out: the return, words written, and the stats' pkts,
   pkt_verts, pkt_refused, culled deltas, makeRoom and forget calls */
int shim_batch(const FxU32 *b, const FxU32 *xf, const MglSlot *s, FxU32 *fifo, FxU32 *out,
               FxI32 room)
{
    FxU32 p0 = mgl_stats.pkts, v0 = mgl_stats.pkt_verts, f0 = mgl_stats.pkt_refused;
    FxU32 c0 = mgl_stats.culled, r0 = sh_rooms, g0 = sh_forgets;
    int ret;

    if (b[10] != sh_pm || b[11] != sh_hdr || (FxI32)b[12] != sh_vb) {
        sh_pm = b[10];
        sh_hdr = b[11];
        sh_vb = (FxI32)b[12];
        sh_serial++;
        mgl_pkt_sync(&sh_ctx);
    }
    if ((FxI32)b[14] != sh_xfi) {
        volatile FxU32 *dx = (volatile FxU32 *)&sh_ctx.xf;
        unsigned i;
        for (i = 0; i < sizeof sh_ctx.xf / 4; i++)
            dx[i] = xf[i];
        sh_xfi = (FxI32)b[14];
    }
    sh_ctx.xf_serial = b[13];
    sh_ctx.gl.shade_model = b[3];
    sh_ctx.gl.enables = b[4];
    sh_ctx.gl.cull_face = b[5];
    sh_ctx.gl.front_face = b[6];
    sh_ctx.em.cull = (int)b[7];
    sh_ctx.wg.origin = (FxI32)b[8];
    sh_ctx.vx.odd = (int)b[9];
    sh_ptr = fifo;
    sh_room = room;
    ret = mgl_emit_pkt(&sh_ctx, (int)b[1], s, (int)b[2]);
    out[0] = (FxU32)ret;
    out[1] = (FxU32)(sh_ptr - fifo);
    out[2] = mgl_stats.pkts - p0;
    out[3] = mgl_stats.pkt_verts - v0;
    out[4] = mgl_stats.pkt_refused - f0;
    out[5] = mgl_stats.culled - c0;
    out[6] = sh_rooms - r0;
    out[7] = sh_forgets - g0;
    return ret;
}
"""

DRIVER_C = r"""/* f7_drv.c - written by tests/python/test_mglx_f7_bodies.py: a freestanding 32-bit Linux
 * driver for emit_pkt.c (MGL_EMIT_X87=1 MGL_EMIT_X87U=1), xform.c, emit_x87.S and emit_x87u.S
 * as mingw built them. Linux i386 system calls only (int $0x80), no libc. */
#define __ASSEMBLER__ 1         /* mgl_pkt.h's values only, not its C part */
#include "mgl_pkt.h"
#undef __ASSEMBLER__

typedef unsigned int u32;
typedef int i32;
typedef unsigned short u16;
typedef unsigned char u8;

struct run {                    /* MglPktRun, checked against mgl_pkt.h's offsets */
    const void *xf, *s, *win;
    i32 n, form, words;
    const u8 *src;
    u32 cullmask;
    i32 swcull;
    u32 r8lim, r8tmus;
    i32 flat, odd, tri, cont, run_odd;
    u32 ax, ay, bx, by;
    i32 stop;
    u32 culled;
};
#define OFF(f) __builtin_offsetof(struct run, f)
_Static_assert(OFF(xf) == MGL_PKTRUN_XF && OFF(s) == MGL_PKTRUN_S && OFF(win) == MGL_PKTRUN_WIN &&
               OFF(n) == MGL_PKTRUN_N && OFF(form) == MGL_PKTRUN_FORM &&
               OFF(words) == MGL_PKTRUN_WORDS && OFF(src) == MGL_PKTRUN_SRC &&
               OFF(cullmask) == MGL_PKTRUN_CULLMASK && OFF(swcull) == MGL_PKTRUN_SWCULL &&
               OFF(r8lim) == MGL_PKTRUN_R8LIM && OFF(r8tmus) == MGL_PKTRUN_R8TMUS &&
               OFF(flat) == MGL_PKTRUN_FLAT && OFF(odd) == MGL_PKTRUN_ODD &&
               OFF(tri) == MGL_PKTRUN_TRI && OFF(cont) == MGL_PKTRUN_CONT &&
               OFF(run_odd) == MGL_PKTRUN_RUN_ODD && OFF(ax) == MGL_PKTRUN_AX &&
               OFF(ay) == MGL_PKTRUN_AY && OFF(bx) == MGL_PKTRUN_BX && OFF(by) == MGL_PKTRUN_BY &&
               OFF(stop) == MGL_PKTRUN_STOP && OFF(culled) == MGL_PKTRUN_CULLED &&
               sizeof(struct run) == MGL_PKTRUN_SIZE, "MglPktRun as mgl_pkt.h has it");

/* ---- the objects under test (the test renamed the bodies' and xform.c's symbols) ---- */
extern int body_c(struct run *r, u32 *dst, int kmax) __asm__("_pk_body_c");
extern u32 prep_block[] __asm__("_mgl_pkt_prep");
extern int prep_build(u32 *p, const struct run *r) __asm__("_pk_prep_build");
extern int real_7(struct run *r, u32 *dst, int kmax) __asm__("_x87real_7");
extern int real_9(struct run *r, u32 *dst, int kmax) __asm__("_x87real_9");
extern int real_10(struct run *r, u32 *dst, int kmax) __asm__("_x87ureal_10");
extern int real_a7(struct run *r, u32 *dst, int kmax) __asm__("_x87ureal_a7");
extern int real_a9(struct run *r, u32 *dst, int kmax) __asm__("_x87ureal_a9");
extern u32 xform(const u32 *xf, const u32 *in, int n, u8 *out) __asm__("_xform_real");
extern void *shim_getter(void) __asm__("_shim_getter");
extern int shim_attach(void) __asm__("_shim_attach");
extern int shim_detach(void) __asm__("_shim_detach");
extern int shim_batch(const u32 *b, const u32 *xf, const u32 *s, u32 *fifo, u32 *out,
                      i32 room) __asm__("_shim_batch");

/* what mgl_emit_pkt reaches: counted, then the real code */
static u32 n7, n9, n10, na7, na9, nxf;
int w7(struct run *r, u32 *dst, int kmax) __asm__("_mgl_pkt_x87_7");
int w7(struct run *r, u32 *dst, int kmax) { n7++; return real_7(r, dst, kmax); }
int w9(struct run *r, u32 *dst, int kmax) __asm__("_mgl_pkt_x87_9");
int w9(struct run *r, u32 *dst, int kmax) { n9++; return real_9(r, dst, kmax); }
int w10(struct run *r, u32 *dst, int kmax) __asm__("_mgl_pkt_x87_10");
int w10(struct run *r, u32 *dst, int kmax) { n10++; return real_10(r, dst, kmax); }
int wa7(struct run *r, u32 *dst, int kmax) __asm__("_mgl_pkt_x87_a7");
int wa7(struct run *r, u32 *dst, int kmax) { na7++; return real_a7(r, dst, kmax); }
int wa9(struct run *r, u32 *dst, int kmax) __asm__("_mgl_pkt_x87_a9");
int wa9(struct run *r, u32 *dst, int kmax) { na9++; return real_a9(r, dst, kmax); }
u32 wx(const u32 *xf, const u32 *in, int n, u8 *out) __asm__("_mgl_xform");
u32 wx(const u32 *xf, const u32 *in, int n, u8 *out) { nxf++; return xform(xf, in, n, out); }

/* ---- what emit_pkt.c links against: log.c's mgl_log, mgl_stricmp, mgl_unsupported, the
 * counters and switches, and KERNEL32's three functions (stdcall, through __imp__ pointers) */
static int streq(const char *a, const char *b)
{
    while (*a && *a == *b)
        a++, b++;
    return *a == *b;
}
static int nlog, nbang;
static const char *last_emitter;
#define STEP_C_FMT "pkt: step C - transport ABI %d, flags 0x%x (vertex continuation %s), emitter %s"
void fake_log(const char *f, ...) __asm__("_mgl_log");
void fake_log(const char *f, ...)
{
    const char *p = f, *q = STEP_C_FMT;
    nlog++;
    if (f[0] == '!' && f[1] == '!' && f[2] == '!')
        nbang++;
    while (*q && *p == *q)
        p++, q++;
    if (!*q) {                          /* attach's line: keep the emitter it names */
        __builtin_va_list ap;
        __builtin_va_start(ap, f);
        (void)__builtin_va_arg(ap, int);
        (void)__builtin_va_arg(ap, unsigned);
        (void)__builtin_va_arg(ap, const char *);
        last_emitter = __builtin_va_arg(ap, const char *);
        __builtin_va_end(ap);
    }
}
int fake_stricmp(const char *a, const char *b) __asm__("_mgl_stricmp");
int fake_stricmp(const char *a, const char *b)
{
    for (;; a++, b++) {
        int x = *a >= 'A' && *a <= 'Z' ? *a + 32 : *a, y = *b >= 'A' && *b <= 'Z' ? *b + 32 : *b;
        if (x != y || !x)
            return x - y;
    }
}
void fake_unsupported(const char *w, u32 v) __asm__("_mgl_unsupported");
void fake_unsupported(const char *w, u32 v) { (void)w; (void)v; }
static const char *env_emit;            /* MGLX_EMIT as GetEnvironmentVariableA gives it */
#define FAKE_GLIDE ((void *)0x6E000000)
static u32 __attribute__((stdcall)) fake_gev(const char *name, char *buf, u32 size)
{
    u32 n = 0, i;
    if (!env_emit || !streq(name, "MGLX_EMIT"))
        return 0;
    while (env_emit[n])
        n++;
    if (n + 1 > size)
        return n + 1;
    for (i = 0; i <= n; i++)
        buf[i] = env_emit[i];
    return n;
}
static void *__attribute__((stdcall)) fake_gmh(const char *name)
{
    return streq(name, "glide2x.dll") ? FAKE_GLIDE : 0;
}
static void *__attribute__((stdcall)) fake_gpa(void *h, const char *name)
{
    return h == FAKE_GLIDE && streq(name, "_fxV2XGetTransport@4") ? shim_getter() : 0;
}
void *imp_gev __asm__("__imp__GetEnvironmentVariableA_at_12") = (void *)fake_gev;
void *imp_gmh __asm__("__imp__GetModuleHandleA_at_4") = (void *)fake_gmh;
void *imp_gpa __asm__("__imp__GetProcAddress_at_8") = (void *)fake_gpa;
u32 fake_stats[1024] __asm__("_mgl_stats");
u32 fake_sw[1024] __asm__("_mgl_sw");

/* ---- system calls, output ---- */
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
static void ohex(u32 v)
{
    int i;
    for (i = 7; i >= 0; i--)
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
static void okv(const char *k, int v)
{
    oc(' ');
    os(k);
    oc('=');
    odec(v);
}
static void okh(const char *k, u32 v)
{
    oc(' ');
    os(k);
    oc('=');
    ohex(v);
}
static void oks(const char *k, const char *v)
{
    oc(' ');
    os(k);
    oc('=');
    os(v);
}
static void die(const char *why)
{
    os("DIE ");
    os(why);
    oc('\n');
    oflush();
    sys_exit(90);
}

/* ---- the x87 ---- */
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

/* ---- a call with the callee-saved registers, ESP and DF watched ---- */
u32 ck_out[4], ck_esp_in, ck_esp_out, ck_flags;
extern int call_checked(void *fn, ...) __asm__("call_checked");     /* fn and up to 6 args */
__asm__(".text\n"
        ".globl call_checked\n"
        "call_checked:\n"
        "\tpushl %ebp\n\tpushl %ebx\n\tpushl %esi\n\tpushl %edi\n"
        "\tmovl 20(%esp), %eax\n"
        "\tpushl 44(%esp)\n\tpushl 44(%esp)\n\tpushl 44(%esp)\n"
        "\tpushl 44(%esp)\n\tpushl 44(%esp)\n\tpushl 44(%esp)\n"
        "\tmovl $0x5EB05EB0, %ebx\n\tmovl $0x5E115E11, %esi\n"
        "\tmovl $0xD1D1D1D1, %edi\n\tmovl $0xB9B9B9B9, %ebp\n"
        "\tmovl %esp, ck_esp_in\n"
        "\tcld\n"
        "\tcall *%eax\n"
        "\tmovl %esp, ck_esp_out\n"
        "\tmovl %ebx, ck_out\n\tmovl %esi, ck_out+4\n\tmovl %edi, ck_out+8\n\tmovl %ebp, ck_out+12\n"
        "\tpushfl\n\tpopl ck_flags\n"
        "\taddl $24, %esp\n"
        "\tpopl %edi\n\tpopl %esi\n\tpopl %ebx\n\tpopl %ebp\n"
        "\tret\n");
static int regs_ok(void)
{
    return ck_out[0] == 0x5EB05EB0u && ck_out[1] == 0x5E115E11u && ck_out[2] == 0xD1D1D1D1u &&
           ck_out[3] == 0xB9B9B9B9u && ck_esp_in == ck_esp_out && !(ck_flags & 0x400u);
}
static const char *abi_fault(void)
{
    u16 tag = tagword();
    if (!regs_ok())
        return "registers";
    if (getcw() != 0x007F)
        return "control-word";
    if (tag != 0xFFFF)
        return "x87-stack";
    return 0;
}

static int load(const char *path, u32 *buf, u32 cap)
{
    int fd = sys3(5, (int)path, 0, 0), r, nb = 0;
    if (fd < 0)
        return -1;
    while ((r = sys3(3, fd, (int)((u8 *)buf + nb), (int)(cap * 4) - nb)) > 0)
        nb += r;
    sys3(6, fd, 0, 0);
    if (nb >= (int)(cap * 4))
        die("an input file outgrew its buffer");
    return nb / 4;
}
static void fill(u32 *b, int n)
{
    int i;
    for (i = 0; i < n; i++)
        b[i] = 0xF1F00000u | (u32)i;
}

/* ---- part 1: the recording (and the dispatch batches) through mgl_emit_pkt ----
 * The file: nxf, nxf MglXf (33 words each), nb, then nb batch records, each RB words and its
 * n slots (12 words each):
 *   0 0x46375200 | flags (1: a dispatch batch - its own line, not in the totals)
 *   1 prim  2 n  3 shade_model  4 enables  5 cull_face  6 front_face  7 em_cull  8 origin
 *   9 odd  10 paramMask  11 cullStripHdr  12 vertexBytes  13 xf_serial  14 its MglXf's index
 *   15 the recorded return (0xFFFFFFFF: none)  16..19 the recorded pkts, verts, refused,
 *   culled */
#define RB 20
#define DATA_WORDS (3 << 20)
static u32 data[DATA_WORDS];
#define CW_WORDS (3 << 20)
static u32 cwords[CW_WORDS];            /* the MGLX_EMIT=c pass's words, batch after batch */
#define MAXB 32768
static u32 coff[MAXB + 1], cres[MAXB][6];
static const u32 *bat[MAXB];
#define G 64                            /* guard words before dst */
#define FW 8192
static u32 fifo[FW];
static const char *const env_val[5] = { "c", "asmu", 0, "asm", "ASMU" };
static const char *const env_tag[5] = { "c", "asmu", "default", "asm", "ASMU" };

/* word j of a batch's packets: the word of its vertex (0..N-1), -1 for a header */
static int vword(const u32 *w, u32 nw, u32 j, u32 N)
{
    u32 a = 0;
    while (a < nw) {
        u32 k = (w[a] >> 6) & 15u;
        if (j == a)
            return -1;
        if (j < a + 1 + k * N)
            return (int)((j - a - 1) % N);
        a += 1 + k * N;
    }
    return -2;
}

static void part1(u32 nw)
{
    const u32 *p = data, *xft;
    u32 nx, nb, i, e;
    nx = *p++;
    xft = p;
    p += 33 * nx;
    nb = *p++;
    if (nb > MAXB)
        die("too many batches");
    for (i = 0; i < nb; i++) {
        if ((p[0] & 0xFFFFFF00u) != 0x46375200u || p[14] >= nx || p[2] > 64)
            die("a bad batch record");
        bat[i] = p;
        p += RB + p[2] * 12u;
    }
    if (p != data + nw)
        die("the recording's records do not end at the file's end");
    coff[0] = 0;
    for (e = 0; e < 5; e++) {
        u32 abi = 0, outside = 0, res = 0, wbad = 0, dbad = 0, rec = 0, shown = 0, nrec = 0;
        u32 words = 0, verts = 0, pkts = 0, refused = 0, culled = 0, rooms = 0, forgets = 0;
        u32 t7 = 0, t9 = 0, t10 = 0, ta7 = 0, ta9 = 0, txf = 0, b10 = 0, ba7 = 0, ba9 = 0;
        int att, bang0 = nbang;
        env_emit = env_val[e];
        last_emitter = 0;
        setcw(0x007F);
        att = call_checked((void *)shim_attach);
        if (abi_fault())
            abi++;
        setcw(0x007F);
        for (i = 0; i < nb; i++) {
            const u32 *b = bat[i];
            u32 out[8], j, nwr, c7 = n7, c9 = n9, c10 = n10, ca7 = na7, ca9 = na9, cxf = nxf;
            int same = 1;
            const char *why;
            fill(fifo, FW);
            setcw(0x007F);
            call_checked((void *)shim_batch, b, xft + 33 * b[14], b + RB, fifo + G, out,
                         (FW - 2 * G) * 4);
            why = abi_fault();
            if (why) {
                if (abi++ < 4) {
                    os("ABI part=rec");
                    oks("env", env_tag[e]);
                    okv("batch", (int)i);
                    oks("what", why);
                    oc('\n');
                }
            }
            setcw(0x007F);
            nwr = out[1];
            if (nwr > FW - 2 * G) {
                outside++;
                continue;
            }
            for (j = 0; j < FW; j++)
                if ((j < G || j >= G + nwr) && fifo[j] != (0xF1F00000u | j)) {
                    outside++;
                    break;
                }
            if (b[15] != 0xFFFFFFFFu && (out[0] != b[15] || out[2] != b[16] || out[3] != b[17] ||
                                         out[4] != b[18] || out[5] != b[19]))
                rec++;
            if (e == 0) {
                if (coff[i] + nwr > CW_WORDS)
                    die("the c pass's words outgrew their buffer");
                for (j = 0; j < nwr; j++)
                    cwords[coff[i] + j] = fifo[G + j];
                coff[i + 1] = coff[i] + nwr;
                for (j = 0; j < 6; j++)
                    cres[i][j] = out[j];
            } else {
                u32 cn = coff[i + 1] - coff[i];
                for (j = 0; j < 6; j++)
                    if (out[j] != cres[i][j]) {
                        res++;
                        break;
                    }
                for (j = 0; j < nwr && j < cn; j++)
                    if (fifo[G + j] != cwords[coff[i] + j])
                        break;
                if (j < nwr || nwr != cn) {
                    same = 0;
                    if (b[0] & 1)
                        dbad++;
                    else
                        wbad++;
                    if (shown++ < 6) {
                        os(b[0] & 1 ? "WORDDIFF part=disp" : "WORDDIFF part=rec");
                        oks("env", env_tag[e]);
                        okv("batch", (int)i);
                        okv("word", (int)j);
                        okv("vword", j < cn ? vword(cwords + coff[i], cn, j, b[12] / 4) : -3);
                        okh("c", j < cn ? cwords[coff[i] + j] : 0);
                        okh("got", j < nwr ? fifo[G + j] : 0);
                        okh("pmask", b[10]);
                        okv("prim", (int)b[1]);
                        oc('\n');
                    }
                }
            }
            if (b[0] & 1) {
                os("DISPATCH");
                okv("batch", (int)i);
                oks("env", env_tag[e]);
                okv("ret", (int)out[0]);
                okv("words", (int)nwr);
                okv("refused", (int)out[4]);
                okv("n7", (int)(n7 - c7));
                okv("n9", (int)(n9 - c9));
                okv("n10", (int)(n10 - c10));
                okv("na7", (int)(na7 - ca7));
                okv("na9", (int)(na9 - ca9));
                okv("nxf", (int)(nxf - cxf));
                okv("same", same);
                oc('\n');
                continue;
            }
            nrec++;
            words += nwr;
            pkts += out[2];
            verts += out[3];
            refused += out[4];
            culled += out[5];
            rooms += out[6];
            forgets += out[7];
            t7 += n7 - c7;
            t9 += n9 - c9;
            t10 += n10 - c10;
            ta7 += na7 - ca7;
            ta9 += na9 - ca9;
            txf += nxf - cxf;
            b10 += n10 != c10;
            ba7 += na7 != ca7;
            ba9 += na9 != ca9;
        }
        setcw(0x007F);
        call_checked((void *)shim_detach);
        os("PASS");
        oks("env", env_tag[e]);
        okv("attached", att);
        okv("batches", (int)nrec);
        okv("abi_bad", (int)abi);
        okv("outside_bad", (int)outside);
        okv("res_bad", (int)res);
        okv("words_bad", (int)wbad);
        okv("disp_bad", (int)dbad);
        okv("rec_bad", (int)rec);
        okv("words", (int)words);
        okv("pkts", (int)pkts);
        okv("verts", (int)verts);
        okv("refused", (int)refused);
        okv("culled", (int)culled);
        okv("rooms", (int)rooms);
        okv("forgets", (int)forgets);
        okv("bangs", nbang - bang0);
        okv("n7", (int)t7);
        okv("n9", (int)t9);
        okv("n10", (int)t10);
        okv("na7", (int)ta7);
        okv("na9", (int)ta9);
        okv("nxf", (int)txf);
        okv("b10", (int)b10);
        okv("ba7", (int)ba7);
        okv("ba9", (int)ba9);
        os(" emitter=");
        os(last_emitter ? last_emitter : "(none)");
        oc('\n');
        oflush();
    }
}

/* ---- part 2: each body called directly, against the C body ----
 * A case: HDR words, then its n slots:
 *   0 0x46374500 | flags (1: outside the contract; 2: the prepared block made from words
 *     17..20 instead; 4: a probe - print the packets' words; 8: the batch already ended - one
 *     call anyway)
 *   1 the body (10, 7, 9)  2 r->words  3 form  4 n  5 odd  6 swcull  7 cullmask  8 r8lim
 *   9 r8tmus  10 flat  11 tri  12 cont  13 a seed for smaller kmax (0: none), or a call
 *   outside the contract's kmax  14..16 the sources (12 bytes)  17 the prepared block's
 *   words  18..20 its sources  21 the case's kind (the generator's index)  22 0
 *   23..55 the MglXf (33 words) */
#define HDR 56
#define EDATA_WORDS (4 << 20)
static u32 edata[EDATA_WORDS];
static u8 win[64 * 84];
static u32 bufc[1024], bufa[1024];
enum { C_CASES, C_GUARD, C_PKTS, C_CONT, C_CULLED, C_V, C_VOUT, C_VOOW, C_VXY, C_VR80, C_VR81,
       C_ZLO, C_ZHI, C_KMAXLOW, C_PROBE, C_ENDED, C_NCOUNT };
static const char *cname[C_NCOUNT] = { "cases", "guard", "pkts", "cont", "culled", "verts",
    "v_out", "v_oow", "v_xy", "v_r8_0", "v_r8_1", "ooz_lo", "ooz_hi", "kmax_reduced", "probes",
    "ended" };
static u32 cnt[C_NCOUNT], cstop[3][3][4], ck[3][16], ccol[3][9], cpk[3];
static int nbad, gbad;
static const char *colname[9] = { "zero", "one", "c255", "inf", "qnan", "snan", "den", "neg",
                                  "other" };

static int bidx(u32 body)
{
    return body == 10 ? 0 : body == 7 ? 1 : 2;
}
static void *bfn(u32 body)
{
    return body == 10 ? (void *)real_10 : body == 7 ? (void *)real_a7 : (void *)real_a9;
}
static int cclass(u32 w)
{
    u32 e = w & 0x7F800000u, m = w & 0x007FFFFFu;
    if (!(w & 0x7FFFFFFFu))
        return 0;
    if (w == 0x3F800000u)
        return 1;
    if (w == 0x437F0000u)
        return 2;
    if (e == 0x7F800000u)
        return !m ? 3 : (m & 0x00400000u) ? 4 : 5;
    if (!e)
        return 6;
    if (w & 0x80000000u)
        return 7;
    return 8;
}
static int kmax_of(const struct run *r)
{
    int need;
    if (r->form == MGL_PKT_TRIS) {
        need = 3 * (r->n / 3 - r->tri);
    } else {
        if (r->tri >= r->n - 2)
            return 0;
        need = r->n - 2 - r->tri + (r->cont ? 0 : 2);
    }
    return need > MGL_PKT_KMAX ? MGL_PKT_KMAX : need;
}
static void show_run(const char *tag, const struct run *r)
{
    os(tag);
    okv("tri", r->tri);
    okv("cont", r->cont);
    okv("run_odd", r->run_odd);
    okh("ax", r->ax);
    okh("ay", r->ay);
    okh("bx", r->bx);
    okh("by", r->by);
    okv("stop", r->stop);
    okv("culled", (int)r->culled);
    oc('\n');
}
static void bad(int ci, int pk, const char *what, int kmax, const struct run *in,
                const struct run *rc, int kc, const struct run *ra, int ka)
{
    if (++nbad > 12)
        return;
    os("MISMATCH");
    okv("case", ci);
    okv("pkt", pk);
    oks("what", what);
    okv("kmax", kmax);
    okv("kc", kc);
    okv("ka", ka);
    oc('\n');
    show_run("  in ", in);
    if (rc)
        show_run("  c  ", rc);
    show_run("  asm", ra);
    oflush();
}
static int cursor_differs(const struct run *a, const struct run *b)
{
    return a->tri != b->tri || a->cont != b->cont || a->run_odd != b->run_odd ||
           a->ax != b->ax || a->ay != b->ay || a->bx != b->bx || a->by != b->by ||
           a->stop != b->stop || a->culled != b->culled;
}
static int fixed_differs(const struct run *a, const struct run *b)
{
    return a->xf != b->xf || a->s != b->s || a->win != b->win || a->n != b->n ||
           a->form != b->form || a->words != b->words || a->src != b->src ||
           a->cullmask != b->cullmask || a->swcull != b->swcull || a->r8lim != b->r8lim ||
           a->r8tmus != b->r8tmus || a->flat != b->flat || a->odd != b->odd;
}
static void count_verts(int n, u32 r8tmus, u32 r8lim)
{
    int i, j;
    for (i = 0; i < n; i++) {
        const u32 *w = (const u32 *)(win + 84 * i);
        u32 oow = w[(16 + 32) / 4], x = w[16 / 4] & 0x7FFFFFFFu, y = w[20 / 4] & 0x7FFFFFFFu;
        u32 z = w[(16 + 24) / 4];
        cnt[C_V]++;
        if (w[76 / 4]) {
            cnt[C_VOUT]++;
            continue;
        }
        if (oow - 1u >= 0x7F7FFFFFu) {
            cnt[C_VOOW]++;
            continue;
        }
        if (x >= MGL_PKT_XY_LIM || y >= MGL_PKT_XY_LIM) {
            cnt[C_VXY]++;
            continue;
        }
        if (z == 0x3F000000u)
            cnt[C_ZLO]++;
        if (z == 0x477FFE80u)
            cnt[C_ZHI]++;
        for (j = 0; j < 2; j++) {
            const u32 *t = w + (16 + 36 + 12 * j) / 4;
            if ((r8tmus >> j & 1) &&
                ((t[0] & 0x7FFFFFFFu) > r8lim || (t[1] & 0x7FFFFFFFu) > r8lim)) {
                cnt[C_VR80 + j]++;
                break;
            }
        }
    }
}

static void part2(u32 nw)
{
    u32 at = 0;
    int ci = 0;
    while (at + HDR <= nw) {
        const u32 *h = edata + at;
        u32 flags = h[0] & 0xFFu, seed = h[13], body = h[1];
        int n = (int)h[4], pk = 0, i, bi, N = (int)h[2];
        const u32 *xf = h + 23, *slots = h + HDR;
        u8 src[12], psrc[12];
        struct run r0, rc, ra, rp;
        void *fn;

        if ((h[0] & 0xFFFFFF00u) != 0x46374500u || (body != 10 && body != 7 && body != 9))
            die("a bad edge-case record");
        bi = bidx(body);
        fn = bfn(body);
        for (i = 0; i < 12; i++) {
            src[i] = (u8)(h[14 + i / 4] >> (8 * (i & 3)));
            psrc[i] = (u8)(h[18 + i / 4] >> (8 * (i & 3)));
        }
        r0.xf = xf;
        r0.s = slots;
        r0.win = 0;
        r0.n = n;
        r0.form = (i32)h[3];
        r0.words = N;
        r0.src = src;
        r0.odd = (i32)h[5];
        r0.swcull = (i32)h[6];
        r0.cullmask = h[7];
        r0.r8lim = h[8];
        r0.r8tmus = h[9];
        r0.flat = (i32)h[10];
        r0.tri = (i32)h[11];
        r0.cont = (i32)h[12];
        r0.run_odd = 0;
        r0.ax = r0.ay = r0.bx = r0.by = 0x7FC0DEADu;
        r0.stop = MGL_PKT_END;
        r0.culled = 0;
        at += HDR + (u32)(n > 0 ? n : 0) * 12u;
        cnt[C_CASES]++;
        /* the prepared block, as mgl_emit_pkt makes it for the batch - or (2) made for
           another layout, as a body must never trust */
        rp = r0;
        if (flags & 2) {
            rp.words = (i32)h[17];
            rp.src = psrc;
        }
        setcw(0x007F);
        prep_build(prep_block, &rp);
        setcw(0x007F);

        if (flags & 1) {                /* outside the contract: refused, nothing touched */
            const char *why;
            int kmax = (i32)seed, ka;
            cnt[C_GUARD]++;
            ra = r0;
            fill(bufa, 1024);
            ka = call_checked(fn, &ra, bufa + G, kmax);
            why = abi_fault();
            if (!why && (ka != 0 || ra.stop != MGL_PKT_STOP))
                why = "guard-result";
            if (!why) {
                struct run t = ra;
                t.stop = r0.stop;
                if (cursor_differs(&t, &r0) || fixed_differs(&t, &r0))
                    why = "guard-fields";
            }
            for (i = 0; i < 1024 && !why; i++)
                if (bufa[i] != (0xF1F00000u | (u32)i))
                    why = "guard-touched";
            if (why) {
                gbad++;
                bad(ci, 0, why, kmax, &r0, 0, 0, &ra, ka);
            }
            setcw(0x007F);
            ci++;
            continue;
        }

        for (i = 0; i < 64 * 84 / 4; i++)
            ((u32 *)win)[i] = 0xFFA5A5A5u;
        setcw(0x007F);
        xform(xf, slots, n, win);
        setcw(0x007F);
        count_verts(n, r0.r8tmus, r0.r8lim);
        if (flags & 8)
            cnt[C_ENDED]++;
        for (;;) {
            int kmax = kmax_of(&r0), kc, ka, f = r0.form, v;
            const char *why = 0;
            if (kmax <= 0) {
                if (!(flags & 8) || pk)
                    break;
                kmax = MGL_PKT_KMAX;    /* the batch has ended: the call must say so */
            }
            if (seed) {
                seed = seed * 1103515245u + 12345u;
                if ((seed >> 16) & 1) {
                    int lo = f == MGL_PKT_TRIS ? 3 : r0.cont ? 1 : 3;
                    if (kmax > lo) {
                        int k2 = lo + (int)((seed >> 17) % (u32)(kmax - lo + 1));
                        if (f == MGL_PKT_TRIS)
                            k2 -= k2 % 3;
                        if (k2 < kmax)
                            cnt[C_KMAXLOW]++;
                        kmax = k2;
                    }
                }
            }
            cnt[C_PKTS]++;
            if (r0.cont)
                cnt[C_CONT]++;
            rc = r0;
            rc.win = win;
            fill(bufc, 1024);
            setcw(0x007F);
            kc = call_checked((void *)body_c, &rc, bufc + G, kmax);
            if (abi_fault()) {
                bad(ci, pk, "c-body-abi", kmax, &r0, &rc, kc, &rc, kc);
                break;
            }
            setcw(0x007F);
            ra = r0;
            fill(bufa, 1024);
            ka = call_checked(fn, &ra, bufa + G, kmax);
            why = abi_fault();
            setcw(0x007F);
            if (!why && ka != kc)
                why = "k";
            if (!why) {
                struct run t = ra;
                t.win = win;
                if (cursor_differs(&rc, &ra))
                    why = "cursor";
                else if (fixed_differs(&t, &rc))
                    why = "fixed-fields";
            }
            if (!why) {
                for (i = 0; i < 1024; i++)
                    if (bufa[i] != bufc[i])
                        break;
                if (i < 1024) {
                    why = "words";
                    if (nbad < 12) {
                        os("WORDDIFF part=edge");
                        okv("case", ci);
                        okv("body", (int)body);
                        okv("pkt", pk);
                        okv("word", i - G);
                        okv("vword", i >= G ? (i - G) % N : -1);
                        okh("c", bufc[i]);
                        okh("asm", bufa[i]);
                        oc('\n');
                    }
                }
            }
            if (why) {
                bad(ci, pk, why, kmax, &r0, &rc, kc, &ra, ka);
                break;
            }
            cpk[bi]++;
            cstop[bi][f][rc.stop]++;
            ck[bi][kc]++;
            cnt[C_CULLED] += rc.culled - r0.culled;
            for (v = 0; v < kc; v++) {
                if (body == 10) {
                    int c;
                    for (c = 2; c < 6; c++)
                        ccol[bi][cclass(bufa[G + v * N + c])]++;
                } else {
                    ccol[bi][cclass(bufa[G + v * N + 2])]++;
                }
            }
            if (flags & 4) {
                cnt[C_PROBE]++;
                os("PROBE");
                okv("case", ci);
                okv("body", (int)body);
                okv("pkt", pk);
                okv("k", kc);
                os(" words=");
                for (i = 0; i < kc * N; i++) {
                    ohex(bufa[G + i]);
                    if (i + 1 < kc * N)
                        oc(',');
                }
                oc('\n');
            }
            r0 = rc;
            r0.win = 0;
            pk++;
            if (rc.stop != MGL_PKT_FULL && rc.stop != MGL_PKT_NEXT)
                break;
        }
        ci++;
    }
    if (at != nw)
        die("the edge cases do not end at the file's end");
    os("EDGE");
    okv("cases", ci);
    okv("bad", nbad);
    okv("gbad", gbad);
    oc('\n');
    os("ECOUNT");
    for (ci = 0; ci < C_NCOUNT; ci++)
        okv(cname[ci], (int)cnt[ci]);
    oc('\n');
    for (ci = 0; ci < 3; ci++) {
        int f, j;
        os("EBODY");
        okv("body", ci == 0 ? 10 : ci == 1 ? 7 : 9);
        okv("pkts", (int)cpk[ci]);
        for (f = 0; f < 3; f++) {
            os(f == 0 ? " tris=" : f == 1 ? " strip=" : " fan=");
            for (j = 0; j < 4; j++) {
                odec((int)cstop[ci][f][j]);
                if (j < 3)
                    oc(',');
            }
        }
        os(" k=");
        for (j = 0; j < 16; j++) {
            odec((int)ck[ci][j]);
            if (j < 15)
                oc(',');
        }
        oc('\n');
        os("ECOLOUR");
        okv("body", ci == 0 ? 10 : ci == 1 ? 7 : 9);
        for (j = 0; j < 9; j++)
            okv(colname[j], (int)ccol[ci][j]);
        oc('\n');
    }
}

void _start(void)
{
    int nw;
    setcw(0x007F);
    nw = load("f7_rec.bin", data, DATA_WORDS);
    if (nw > 0)
        part1((u32)nw);
    else
        os("NOREC\n");
    oflush();
    nw = load("f7_edge.bin", edata, EDATA_WORDS);
    if (nw < 0)
        die("no f7_edge.bin");
    part2((u32)nw);
    os("END\n");
    oflush();
    sys_exit(0);
}
"""


# ---- building -------------------------------------------------------------------------------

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


def _pkt_defines():
    """mgl_pkt.h's #define NAME value lines (decimal or hex), as {name: int}"""
    out = {}
    for m in re.finditer(r"^#define\s+(MGL_\w+)\s+(0x[0-9A-Fa-f]+|\d+)u?\b",
                         (SRC / "mgl_pkt.h").read_text(), re.M):
        out[m.group(1)] = int(m.group(2), 0)
    return out


def _pcrel_fields(path):
    """(the file offsets of every R_386_PC32 field in the ELF object at path, the values of the
    fields whose relocation names a symbol rather than a section) - as in
    tests/python/test_minigl_x87_xform.py"""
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
    """PE's REL32 counts from the end of the field, ELF's R_386_PC32 from its start: move every
    PC-relative field by -4 when the fields against named symbols show the PE convention (all
    0), change nothing when they show ELF's (all -4), fail on anything else"""
    found = {q: _pcrel_fields(q) for q in paths}
    named = [v for _, vals in found.values() for v in vals]
    if named and all(v == -4 for v in named):
        return
    assert named and all(v == 0 for v in named), \
        f"PC-relative fields against symbols hold {sorted(set(named))[:8]} - not understood"
    for q, (fields, _) in found.items():
        b = bytearray(q.read_bytes())
        for at in fields:
            v, = struct.unpack_from("<i", b, at)
            struct.pack_into("<i", b, at, v - 4)
        q.write_bytes(bytes(b))


def _mingw(d, flags, name, extra, src):
    o = d / f"{name}.obj"
    r = _run([MINGW, *flags, *extra, "-I", SRC, "-c", src, "-o", o])
    assert r.returncode == 0, r.stderr
    assert "warning" not in r.stderr, r.stderr
    return o


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    """emit_pkt.c (MGL_EMIT_X87=1 MGL_EMIT_X87U=1), xform.c, emit_x87.S, emit_x87u.S and the
    shim, built by mingw with the DLL's flags"""
    if MINGW is None or MNM is None or MOBJDUMP is None:
        pytest.skip("i686-w64-mingw32 gcc/nm/objdump absent - emit_x87u.S was NOT built or run")
    if not (SRC / "emit_x87u.S").is_file():
        pytest.skip("voodoo-cleanroom/minigl/src/emit_x87u.S is absent - nothing to test")
    d = tmp_path_factory.mktemp("f7")
    flags = _dll_cflags()
    (d / "f7_shim.c").write_text(SHIM_C)
    asm = ["-x", "assembler-with-cpp"]
    objs = {"emit_pkt": _mingw(d, flags, "emit_pkt", ["-DMGL_EMIT_X87=1", "-DMGL_EMIT_X87U=1"],
                               SRC / "emit_pkt.c"),
            "xform": _mingw(d, flags, "xform", [], SRC / "xform.c"),
            "emit_x87": _mingw(d, flags, "emit_x87", asm, SRC / "emit_x87.S"),
            "emit_x87u": _mingw(d, flags, "emit_x87u", asm, SRC / "emit_x87u.S"),
            "shim": _mingw(d, flags, "shim", ["-fno-tree-loop-distribute-patterns"],
                           d / "f7_shim.c")}
    return d, flags, objs


RENAMES = {"emit_pkt": ["--globalize-symbol=_pk_body_c", "--globalize-symbol=_pk_prep_build"],
           "xform": ["--redefine-sym", "_mgl_xform=_xform_real"],
           "emit_x87": ["--redefine-sym", "_mgl_pkt_x87_7=_x87real_7",
                        "--redefine-sym", "_mgl_pkt_x87_9=_x87real_9"],
           "emit_x87u": ["--redefine-sym", "_mgl_pkt_x87_10=_x87ureal_10",
                         "--redefine-sym", "_mgl_pkt_x87_a7=_x87ureal_a7",
                         "--redefine-sym", "_mgl_pkt_x87_a9=_x87ureal_a9"]}


def _link(d, objs, tag):
    """the 32-bit executable from the mingw objects (objs: name -> .obj) and the driver"""
    if HOSTCC is None or LD is None or OBJCOPY is None:
        pytest.skip("host gcc / ld / objcopy absent - the 32-bit x87 run did NOT happen")
    names = set()
    for o in objs.values():
        for ln in _run([MNM, o]).stdout.splitlines():
            parts = ln.split()
            if parts and "@" in parts[-1]:
                names.add(parts[-1])
    ren = d / f"rename_{tag}.txt"
    ren.write_text("".join(f"{n} {n.replace('@', '_at_')}\n" for n in sorted(names)))
    elfs = []
    for k, o in objs.items():
        e = d / f"{tag}_{k}.o"
        r = _run([OBJCOPY, "-I", "pe-i386", "-O", "elf32-i386", "--redefine-syms", ren,
                  *RENAMES.get(k, []), o, e])
        if r.returncode != 0:
            pytest.skip("this objcopy cannot turn pe-i386 into elf32-i386 - the x87 run did NOT "
                        "happen: " + r.stderr.strip())
        elfs.append(e)
    _fix_pe_pcrel(elfs)
    drv = d / "drv.o"
    if not drv.exists():
        (d / "f7_drv.c").write_text(DRIVER_C)
        r = _run([HOSTCC, *X86_CFLAGS, "-I", SRC, "-c", d / "f7_drv.c", "-o", drv])
        if r.returncode != 0 and ("-m32" in r.stderr or "elf_i386" in r.stderr):
            pytest.skip("no 32-bit host build - the x87 run did NOT happen: " + r.stderr[-400:])
        assert r.returncode == 0, r.stderr
    exe = d / f"f7_{tag}"
    r = _run([LD, "-m", "elf_i386", "-static", "-nostdlib", "-e", "_start", "-o", exe, drv,
              *elfs])
    assert r.returncode == 0, r.stderr
    return exe


# ---- floats ---------------------------------------------------------------------------------

def _w(x):
    """the float32 word nearest to x (Python float; overflow to infinity)"""
    try:
        return struct.unpack("<I", struct.pack("<f", x))[0]
    except OverflowError:
        return 0x7F800000 if x > 0 else 0xFF800000


def _f32(w):
    return struct.unpack("<f", struct.pack("<I", w & 0xFFFFFFFF))[0]


def _exp2(q):
    """e with 2^e <= |q| < 2^(e+1), q a nonzero Fraction"""
    a = abs(q)
    e = a.numerator.bit_length() - a.denominator.bit_length()
    if Fraction(2) ** e > a:
        e -= 1
    return e


def _r24(q, even=True):
    """q (a Fraction) rounded to a 24-bit significand, to nearest - ties to even, or (even
    False) away from zero - its exponent unbounded: an x87 register at PC24"""
    if q == 0:
        return Fraction(0)
    scale = Fraction(2) ** (23 - _exp2(q))
    n = abs(q) * scale
    f = n.numerator // n.denominator
    r = n - f
    if r > Fraction(1, 2) or (r == Fraction(1, 2) and (not even or f & 1)):
        f += 1
    v = Fraction(f) / scale
    return v if q > 0 else -v


def _is_tie(q):
    """q lies exactly halfway between two neighbouring 24-bit significands"""
    n = abs(q) * Fraction(2) ** (23 - _exp2(q))
    return n - n.numerator // n.denominator == Fraction(1, 2)


def _fw(q):
    """the float32 word of a Fraction that is one exactly (24 bits, in range)"""
    w = _w(float(q))
    assert Fraction(_f32(w)) == q, q
    return w


# ---- part 1's input: the recording, and the dispatch batches ---------------------------------

def _find_rec():
    places = [Path(os.environ["MGLX_F7_PKTREC"])] if os.environ.get("MGLX_F7_PKTREC") else []
    for p in [*places, *REC_PLACES]:
        if p.is_file() and hashlib.md5(p.read_bytes()).hexdigest() == REC_MD5:
            return p
    return None


@functools.lru_cache(maxsize=1)
def _recording():
    """demo1.pktrec parsed: (xfs [(the X record's xf_serial, 33 words)], batches [(fields 19, xf
    index, slot words)]) - a batch takes the xf_serial of the X record before it, as
    tools/pkttime does"""
    p = _find_rec()
    if p is None:
        return None
    b = p.read_bytes()
    m0, m1, ver, hb, sb, xb, bb = struct.unpack_from("<7I", b, 0)
    assert (m0, m1, ver, hb, sb, xb, bb) == (0x584C474D, 0x31544B50, 1, 64, 48, 132, 76), \
        "demo1.pktrec's head is not the one this test reads"
    at, xfs, batches, cur, end = 64, [], [], None, None
    while at < len(b):
        tag, = struct.unpack_from("<I", b, at)
        at += 4
        if tag == 0x58:
            ser, = struct.unpack_from("<I", b, at)
            at += 4
            xfs.append((ser, list(struct.unpack_from("<33I", b, at))))
            at += 132
            cur = len(xfs) - 1
        elif tag == 0x42:
            f = struct.unpack_from("<19I", b, at)
            at += 76
            n = f[2]
            batches.append((f, cur, list(struct.unpack_from(f"<{12 * n}I", b, at))))
            at += 48 * n
        elif tag == 0x45:
            end = struct.unpack_from("<3I", b, at)
            at += 12
            break
        else:
            raise AssertionError(f"demo1.pktrec: an unknown record {tag:#x} at {at - 4}")
    assert at == len(b) and end and end[0] == len(batches) and end[1] == len(xfs), end
    assert all(x is not None for _, x, _ in batches)
    return xfs, batches


def _batch_rec(flags, f, xi, ser, slots, prim=None, n=None, shade=None, pm=None, ret=None):
    """part 1's record of a batch: the recorded fields f (PktRecBatch's 19), overridden; xi
    and ser its X record's index and xf_serial"""
    pm_old, hdr = f[10], f[11]
    pm = pm_old if pm is None else pm
    hdr = (hdr & ~HDR_PMASK) | pm
    words = len(_pm_sources(pm))
    n = f[2] if n is None else n
    rec = [0x46375200 | flags, f[1] if prim is None else prim, n,
           f[3] if shade is None else shade, f[4], f[5], f[6], f[7], f[8], f[9], pm, hdr,
           4 * words, ser, xi]
    if ret is None and prim is None and shade is None and pm is None:
        rec += list(f[14:19])
    else:
        rec += [0xFFFFFFFF, 0, 0, 0, 0]
    assert len(rec) == 20 and len(slots) == 12 * n
    return rec + list(slots)


def _pm_sources(pm):
    """emit_pkt.c pk_layout's sources for paramMask pm"""
    src = [S_X, S_Y]
    if pm & (1 << 28):
        src.append(S_ARGB if pm & (1 << 11) else S_PRGB)
    else:
        if pm & (1 << 10):
            src += [S_R, S_G, S_B]
        if pm & (1 << 11):
            src.append(S_A)
    if pm & (1 << 12):
        src.append(S_OOZ)
    if pm & (1 << 13):
        src.append(S_OOW)
    if pm & (1 << 14):
        src.append(11)
    if pm & (1 << 15):
        src += [S_SOW0, S_TOW0]
    if pm & (1 << 16):
        src.append(14)
    if pm & (1 << 17):
        src += [S_SOW1, S_TOW1]
    return src


# the dispatch batches: (name, made from the first recorded batch of this paramMask and
# prim, then: prim, shading, paramMask, the slot edit) and the body each MGLX_EMIT must reach
# ("c": the C body, "-": refused before a body; otherwise the counter's name)
DISPATCH = (
    ("smooth triangles 0xbc00", PM_10, GL_TRIANGLES, None, GL_SMOOTH, None, None,
     {"c": "c", "asmu": "n10", "ASMU": "n10", "default": "c", "asm": "c"}),
    ("flat triangles, each of one colour", PM_10, GL_TRIANGLES, None, GL_FLAT, None, "tri",
     {"c": "c", "asmu": "n10", "ASMU": "n10", "default": "c", "asm": "c"}),
    ("flat triangles, one of two colours", PM_10, GL_TRIANGLES, None, GL_FLAT, None, "tri1",
     {"c": "c", "asmu": "c", "ASMU": "c", "default": "c", "asm": "c"}),
    ("smooth quads 0xbc00", PM_10, GL_TRIANGLES, GL_QUADS, GL_SMOOTH, None, "quads",
     {"c": "c", "asmu": "c", "ASMU": "c", "default": "c", "asm": "c"}),
    ("smooth fan 0xbc00", PM_10, GL_TRIANGLES, GL_TRIANGLE_FAN, GL_SMOOTH, None, None,
     {"c": "c", "asmu": "n10", "ASMU": "n10", "default": "c", "asm": "c"}),
    ("smooth strip 0xbc00", PM_10, GL_TRIANGLES, GL_TRIANGLE_STRIP, GL_SMOOTH, None, None,
     {"c": "c", "asmu": "n10", "ASMU": "n10", "default": "c", "asm": "c"}),
    ("flat polygon of one colour", PM_10, GL_TRIANGLES, GL_POLYGON, GL_FLAT, None, "one",
     {"c": "c", "asmu": "n10", "ASMU": "n10", "default": "c", "asm": "c"}),
    ("flat polygon of several colours", PM_10, GL_TRIANGLES, GL_POLYGON, GL_FLAT, None, "multi",
     {"c": "c", "asmu": "c", "ASMU": "c", "default": "c", "asm": "c"}),
    ("lightmapped strip 0x2b800", PM_A9, GL_POLYGON, GL_TRIANGLE_STRIP, None, None, None,
     {"c": "c", "asmu": "na9", "ASMU": "na9", "default": "n9", "asm": "n9"}),
    ("alpha fan 0xb800", PM_10, GL_TRIANGLES, GL_TRIANGLE_FAN, GL_SMOOTH, PM_A7, None,
     {"c": "c", "asmu": "na7", "ASMU": "na7", "default": "n7", "asm": "n7"}),
    ("alpha triangles 0xb800", PM_10, GL_TRIANGLES, None, GL_SMOOTH, PM_A7, None,
     {"c": "c", "asmu": "na7", "ASMU": "na7", "default": "n7", "asm": "n7"}),
    ("packed ARGB fan 0x1000bc00", PM_10, GL_TRIANGLES, GL_TRIANGLE_FAN, GL_SMOOTH, PM_P7, None,
     {"c": "c", "asmu": "n7", "ASMU": "n7", "default": "n7", "asm": "n7"}),
)


def _dispatch_batches(xfs, batches):
    out = []
    for name, pm, prim0, prim, shade, pm_new, edit, _ in DISPATCH:
        src = next((b for b in batches if b[0][10] == pm and b[0][1] == prim0 and
                    b[0][14] == b[0][2] and b[0][2] >= 12), None)
        assert src is not None, f"no whole recorded batch for the dispatch batch {name}"
        f, xi, slots = src
        n = f[2] - f[2] % 12 if prim == GL_QUADS or edit else f[2]
        sl = list(slots[:12 * n])
        if edit in ("tri", "tri1", "one", "multi"):
            for v in range(n):
                t = {"tri": v // 3, "tri1": v // 3, "one": 0, "multi": v}[edit]
                sl[12 * v + 7:12 * v + 11] = [_w(10.0 + 7 * t), _w(20.0 + 3 * t), _w(30.0 + t),
                                              _w(255.0)]
            if edit == "tri1":
                sl[12 * 4 + 8] = _w(99.0)       # triangle 1's middle vertex: another green
        out.append(_batch_rec(1, f, xi, xfs[xi][0], sl, prim=prim, n=n, shade=shade,
                              pm=pm_new, ret=-1))
    return out


@functools.lru_cache(maxsize=1)
def _rec_input():
    """part 1's file, and what it holds"""
    rec = _recording()
    if rec is None:
        return None
    xfs, batches = rec
    words = [len(xfs)]
    for _, x in xfs:
        words += x
    recs = [_batch_rec(0, f, xi, xfs[xi][0], sl) for f, xi, sl in batches]
    disp = _dispatch_batches(xfs, batches)
    words.append(len(recs) + len(disp))
    for r in recs + disp:
        words += r
    layouts = {}
    for f, _, _ in batches:
        layouts[(f[10], f[1])] = layouts.get((f[10], f[1]), 0) + 1
    return struct.pack(f"<{len(words)}I", *words), len(recs), len(disp), layouts


# ---- part 2's input: the edge cases ---------------------------------------------------------

RES = ((640, 480), (800, 600), (1024, 768), (320, 240), (1600, 1200), (512, 384))
SPECIALS = (0x00000000, 0x80000000, 0x00000001, 0x80000001, 0x007FFFFF, 0x00800000, 0x7F7FFFFF,
            0xFF7FFFFF, 0x7F800000, 0xFF800000, 0x7FC00000, 0xFFC00000, 0x7FA00000, 0x3F800000,
            0xBF800000, 0x45000000, 0x44FFFFFF, 0xC5000000, 0x45F00000, 0x45F00001, 0x3F000000,
            0x477FFE80, 0x477FFF00, 0x37800000, 0x377FFFFF, 0x4B000000, 0x2F800000, 0x5F800000)
COLOURS = (0x00000000, 0x80000000, 0x3F800000, 0x437F0000, 0x3F000000, 0x42FF0000, 0x437E8000,
           0xBF800000, 0x43800000, 0x4E6E6B28, 0x7FC00000, 0x7FA00000, 0xFFC00000, 0x7F800000,
           0xFF800000, 0x00000001, 0x80000001, 0x007FFFFF, 0x437F0001, 0x437EFFFF)
TS_CHOICES = (256.0, 128.0, 64.0, 512.0, 1024.0, 384.0, 96.0, 32.0, 2048.0)
KIND_NAMES = ["random", "guard", "probe", "ended"]


def _mat_mul(a, b):
    return [[sum(a[i][k] * b[k][j] for k in range(4)) for j in range(4)] for i in range(4)]


def _rot(rnd):
    ax = [rnd.uniform(-1, 1) for _ in range(3)]
    n = math.sqrt(sum(v * v for v in ax)) or 1.0
    x, y, z = (v / n for v in ax)
    a = rnd.uniform(-math.pi, math.pi)
    c, s = math.cos(a), math.sin(a)
    t = 1 - c
    return [[t * x * x + c, t * x * y - s * z, t * x * z + s * y],
            [t * x * y + s * z, t * y * y + c, t * y * z - s * x],
            [t * x * z - s * y, t * y * z + s * x, t * z * z + c]]


class _Scene:
    """one transform: its MglXf words, and window position + depth -> object-space words"""

    def __init__(self, rnd, kind, tmu, ts, identity=None, near=None, guard=None,
                 farclip=None):
        self.kind = kind
        vw, vh = rnd.choice(RES)
        x0, y0 = rnd.choice([0, 0, 16, -8]), rnd.choice([0, 0, 24])
        flip = rnd.random() < 0.5
        g = rnd.choice([0.0, 64.0, 64.0, 256.0, 1024.0, 4096.0]) if guard is None else guard
        f = vw / 2 / math.tan(math.radians(rnd.uniform(60, 110)) / 2)
        sx, sy = f, (-f if flip else f)
        cx0, cy0 = x0 + vw / 2, y0 + vh / 2
        self.box = (x0, y0, vw, vh, g)
        if identity is None:            # an identity modelview keeps a tiny w exact (w' = -z)
            identity = rnd.random() < 0.2
        if identity:
            R, T = [[1, 0, 0], [0, 1, 0], [0, 0, 1]], [0.0, 0.0, 0.0]
        else:
            R, T = _rot(rnd), [rnd.uniform(-300, 300) for _ in range(3)]
        self.R, self.T = R, T
        za = zb = 0.0
        self.wx = self.wy = 0.0
        if kind == PERSP:
            self.near = rnd.choice([4.0, 4.0, 1.0, rnd.uniform(0.5, 8.0), 0.0, 2.0 ** -130,
                                    0.0, 2.0 ** -130]) if near is None else near
            self.far = rnd.uniform(256.0, 8192.0)
            zs = rnd.choice([65535.0, 65600.0, 32768.0])
            ne = max(self.near, 1.0)
            P = [[sx, 0, -cx0, 0], [0, sy, -cy0, 0], [0, 0, -zs, -zs * ne], [0, 0, -1, 0]]
        elif kind == ORTHO:
            self.near, self.far = 1.0, 1.0
            sxo, syo = rnd.uniform(0.25, 4.0), rnd.choice([-1, 1]) * rnd.uniform(0.25, 4.0)
            zn, zf = rnd.uniform(-100.0, 0.0), rnd.uniform(1.0, 1000.0)
            self.pz, self.qz = -2.0 / (zf - zn), -(zf + zn) / (zf - zn)
            za = rnd.choice([32767.5, -32767.5, 0.0, 16384.0])
            zb = 32767.5
            P = [[sxo, 0, 0, cx0], [0, syo, 0, cy0], [0, 0, za * self.pz, za * self.qz + zb],
                 [0, 0, 0, 1]]
            self.so = (sxo, syo)
        else:
            self.near, self.far = rnd.uniform(0.5, 4.0), rnd.uniform(256.0, 4096.0)
            self.wx, self.wy = rnd.uniform(-0.002, 0.002), rnd.uniform(-0.002, 0.002)
            za = rnd.choice([0.0, 32767.5, -32767.5])
            zb = 32767.5
            n_, f_ = self.near, self.far
            a_, b_ = -(f_ + n_) / (f_ - n_), -2 * f_ * n_ / (f_ - n_)
            P = [[sx + cx0 * self.wx, cx0 * self.wy, -cx0, 0],
                 [cy0 * self.wx, sy + cy0 * self.wy, -cy0, 0],
                 [zb * self.wx, zb * self.wy, za * a_ - zb, za * b_],
                 [self.wx, self.wy, -1, 0]]
        self.proj = (sx, sy, cx0, cy0)
        MV = [R[0] + [T[0]], R[1] + [T[1]], R[2] + [T[2]], [0, 0, 0, 1]]
        M = _mat_mul(P, MV)
        m = [M[r][c] for c in range(4) for r in range(4)]
        px = [x0 - g, x0 + vw + g]
        py = [y0 - g, y0 + vh + g]
        if rnd.random() < 0.2:
            px.reverse()
        if rnd.random() < 0.2:
            py.reverse()
        self.farclip = (1 if rnd.random() < 0.3 else 0) if farclip is None else farclip
        self.ts = ts
        self.xf = ([_w(v) for v in m] + [kind, _w(self.near), _w(self.far)] +
                   [_w(v) for v in px + py] + [_w(za), _w(zb)] + list(ts) +
                   [_w(g), self.farclip, tmu[0] & 0xFFFFFFFF, tmu[1] & 0xFFFFFFFF])
        assert len(self.xf) == 33

    def obj(self, wx, wy, w=None, zc=None):
        """object-space words of the eye point at window (wx, wy), depth w (or, orthographic,
        the clip z zc)"""
        sx, sy, cx0, cy0 = self.proj
        if self.kind == ORTHO:
            xe = (wx - cx0) / self.so[0]
            ye = (wy - cy0) / self.so[1]
            ze = (zc - self.qz) / self.pz
        else:
            xe = (wx - cx0) * w / sx
            ye = (wy - cy0) * w / sy
            ze = self.wx * xe + self.wy * ye - w
        e = [xe - self.T[0], ye - self.T[1], ze - self.T[2]]
        R = self.R
        return [_w(R[0][i] * e[0] + R[1][i] * e[1] + R[2][i] * e[2]) for i in range(3)]


BAD_REASONS = ("side", "behind", "near", "far", "tiny", "big", "r8", "special", "limit",
               "oowbig")
BAD_WEIGHTS = (10, 10, 10, 10, 10, 10, 10, 10, 10, 25)


def _vertex_place(rnd, sc, bad):
    """(window x, y, depth w or None, clip z or None) for one vertex: a good one (inside, or
    in the guard band, or exactly at a bound the C body accepts), or one meant to fail for
    the reason bad names (an outcode, a W bound, the X and Y limit - or, for the reasons the
    texture and the slot decide, a good place)"""
    x0, y0, vw, vh, g = sc.box
    wx, wy = rnd.uniform(x0 + 1, x0 + vw - 1), rnd.uniform(y0 + 1, y0 + vh - 1)
    if bad is None and g > 0 and rnd.random() < 0.06:
        wx = rnd.choice([rnd.uniform(x0 - g * 0.99, x0), rnd.uniform(x0 + vw, x0 + vw + g * 0.99)])
    elif bad == "side":
        wx = rnd.choice([x0 - g - rnd.uniform(1, 100), x0 + vw + g + rnd.uniform(1, 100)])
    elif bad == "big":
        wx = rnd.choice([1, -1]) * rnd.choice([2048.0, rnd.uniform(2048.0, 2200.0)])
    if sc.kind == ORTHO:
        zc = rnd.uniform(-0.99, 0.99)
        if bad in ("near", "far", "behind", "tiny"):
            zc = rnd.choice([-1, 1]) * rnd.choice([1.0 + 2.0 ** -22, rnd.uniform(1.0, 1.5)])
        elif bad is None and rnd.random() < 0.03:
            zc = rnd.choice([-1.0, 1.0, 1.0 - 2.0 ** -23])
        return wx, wy, None, zc
    lo = max(sc.near, 0.5) if sc.kind == PERSP else 0.5
    w = math.exp(rnd.uniform(math.log(lo * 1.001), math.log(sc.far * 0.98)))
    if bad == "behind":
        w = -rnd.choice([rnd.uniform(0.01, 100.0), 2.0 ** -140, 0.0])
    elif bad == "near":
        if sc.kind == PERSP:
            w = sc.near * (1.0 - 2.0 ** -20) if sc.near > 0 else 0.0
        else:
            w = 2.0 ** -16 * (1.0 - 2.0 ** -10)
    elif bad == "far":
        w = sc.far * rnd.uniform(1.0 + 2.0 ** -20, 1.5)
    elif bad == "tiny":
        w = 2.0 ** -rnd.uniform(100, 149) if sc.kind == PERSP else 2.0 ** -rnd.uniform(17, 40)
    elif bad == "oowbig":
        if sc.kind == PERSP and sc.near < 2.0 ** -129:
            w = 2.0 ** -rnd.uniform(128.1, 130.0)   # accepted, and 1/w overflows: oow = inf
        else:
            w = 2.0 ** -rnd.uniform(4, 15)          # 1/w past the R8 limit
    elif bad is None and rnd.random() < 0.03:
        if sc.kind == PERSP:        # exactly at the near bound, or one ulp above: accepted
            w = max(sc.near, 2.0 ** -149) * rnd.choice([1.0, 1.0 + 2.0 ** -23]) \
                if sc.near >= 0.5 else w
        else:
            w = 2.0 ** -16 * rnd.choice([1.0, 1.0 + 2.0 ** -23, 4.0])
    return wx, wy, w, None


def _texc(rnd, ts_w, oow, r8lim, bad):
    """one texture coordinate for the scale word ts_w at 1/w = oow: good (a product by oow
    well inside the R8 limit, k + 0.5 texels, a PC24 tie at a scale of 1.5 x 2^k), or past
    the limit (bad "r8"), at it (bad "limit": either side), a special word (bad "special")"""
    ts = _f32(ts_w)
    lim = _f32(r8lim)
    scale = abs(ts * oow) if math.isfinite(ts * oow) and ts * oow != 0 else 1.0
    if bad == "r8":
        return _w(rnd.choice([1, -1]) * lim * rnd.uniform(1.001, 3.0) / scale)
    if bad == "limit":
        return _w(rnd.choice([1, -1]) * lim * rnd.choice([1.0, 1.0 + 2 ** -23, 1.0 - 2 ** -23])
                  / scale)
    if bad == "special":
        return rnd.choice(SPECIALS)
    k = rnd.choices(["norm", "half", "tie", "zero"], [80, 8, 8, 4])[0]
    if k == "half":
        return _w((rnd.randint(-64, 64) + 0.5) / ts)
    if k == "zero":
        return rnd.choice([0x00000000, 0x80000000])
    if k == "tie":                       # an odd significand: x 1.5 * 2^k is a PC24 tie
        mant = rnd.randrange(1 << 23, 11184810) | 1
        e = math.floor(math.log2(1000.0 / scale)) - 1
        return _w(mant * 2.0 ** (e - 23) * rnd.choice([1, -1]))
    return _w(rnd.uniform(-lim, lim) * 0.25 / scale)


def _colour(rnd):
    return rnd.choice(COLOURS) if rnd.random() < 0.35 else _w(rnd.uniform(0.0, 255.0))


def _slots(rnd, sc, n, r8lim, p_rej=0.02, reasons=None, coords=None):
    """n slots, each vertex bad with probability p_rej (a reason from BAD_REASONS, or one of
    `reasons`); a texture reason spoils one of the four coordinates (one of `coords`). Without
    the two the random draws are the ones every earlier case was made with."""
    out = []
    ts = sc.ts
    for _ in range(n):
        if reasons is None:
            bad = rnd.choices(BAD_REASONS, BAD_WEIGHTS)[0] if rnd.random() < p_rej else None
        else:
            bad = rnd.choice(reasons) if rnd.random() < p_rej else None
        wx, wy, w, zc = _vertex_place(rnd, sc, bad)
        xyz = sc.obj(wx, wy, w, zc)
        oow = 1.0 / w if w else 1.0
        if not math.isfinite(oow):
            oow = 1.0
        which = rnd.randrange(4) if coords is None else rnd.choice(coords)
        tex = [_texc(rnd, ts[i], oow, r8lim, bad if i == which and bad in
                     ("r8", "limit", "special") else None) for i in range(4)]
        col = [_colour(rnd) for _ in range(4)]
        v = xyz + tex + col + [0x5A5A5A5A]
        if bad == "special" and rnd.random() < 0.5:
            v[rnd.randrange(3)] = rnd.choice(SPECIALS)
        out += v
    return out


def _tmu_choice(rnd, body):
    if body == 9:
        return rnd.choices([(0, 1), (1, 0)], [4, 2])[0]
    return rnd.choices([(0, -1), (0, 1), (1, 0), (-1, 0)], [4, 3, 1, 1])[0]


def _src_words(src):
    b = bytes(src) + bytes(12 - len(src))
    return list(struct.unpack("<3I", b))


def _case(flags, body, form, n, odd, swcull, cullmask, r8lim, r8tmus, flat, tri, cont, seed,
          src, xf, slots, kind, prep=None):
    words = len(src)
    if prep:
        flags |= 2
    psrc = prep[1] if prep else src
    pw = prep[0] if prep else words
    h = ([0x46374500 | flags, body, words, form & 0xFFFFFFFF, n & 0xFFFFFFFF, odd, swcull,
          cullmask, r8lim, r8tmus, flat, tri & 0xFFFFFFFF, cont, seed & 0xFFFFFFFF] +
         _src_words(src) + [pw] + _src_words(psrc) + [kind, 0] + xf)
    assert len(h) == 56
    return h + slots


def _mapped(tmu):
    return sum(1 << t for t in tmu if 0 <= t < 2)


def _random_case(rnd, body=None):
    body = body or rnd.choices([10, 7, 9], [5, 2, 3])[0]
    tmu = _tmu_choice(rnd, body)
    ts = [_w(rnd.choice(TS_CHOICES)) if rnd.random() < 0.8 else _w(rnd.uniform(1.0, 2048.0))
          for _ in range(4)]
    kind = rnd.choices([PERSP, ORTHO, GENERIC], [60, 22, 18])[0]
    sc = _Scene(rnd, kind, tmu, ts)
    form = rnd.choice([TRIS, STRIP, FAN])
    if form == TRIS:
        n = 3 * rnd.randint(1, 21) + rnd.choice([0, 0, 0, 1, 2])
    else:
        n = rnd.choice([rnd.randint(3, 64), rnd.randint(3, 24), 64, rnd.randint(1, 2)])
    n = min(n, 64)
    r8lim = R8_LIM if rnd.random() < 0.85 else rnd.choice([0x45000000, 0x44000000, 0x43800000])
    r8tmus = _mapped(tmu) if rnd.random() < 0.9 else rnd.choice([0, 1])
    swcull = 1 if rnd.random() < 0.4 else 0
    cullmask = rnd.choice([0, 0x80000000]) if swcull else rnd.choice([0, 0, 0x80000000])
    odd = rnd.randint(0, 1) if form == STRIP else 0
    seed = rnd.getrandbits(31) | 1 if rnd.random() < 0.6 else 0
    p_rej = rnd.choices([0.0, 0.01, 0.05, 0.3], [25, 40, 25, 10])[0]
    slots = _slots(rnd, sc, n, r8lim, p_rej)
    return _case(0, body, form, n, odd, swcull, cullmask, r8lim, r8tmus, FLAT_NONE, 0, 0, seed,
                 LAYOUTS[body], sc.xf, slots, 0)


def _guard_cases(rnd):
    """calls outside the contract: each must return 0 with stop = STOP and touch nothing"""
    out = []
    other = {10: (9, LAYOUTS[9]), 7: (10, LAYOUTS[10]), 9: (7, LAYOUTS[7])}
    packed = {7: (7, (S_X, S_Y, S_ARGB, S_OOZ, S_OOW, S_SOW0, S_TOW0)),
              9: (9, (S_X, S_Y, S_PRGB, S_OOZ, S_OOW, S_SOW0, S_TOW0, S_SOW1, S_TOW1))}
    for body in (10, 7, 9):
        for what in ("quads", "form4", "formneg", "flat1", "flat2", "flat3", "kmax0", "kmaxneg",
                     "kmax16", "kmaxbig", "strip1", "fan2", "nneg", "trineg", "words",
                     "prepother", "prepnone", "tmu0none", "r8none", "packed"):
            if what == "packed" and body == 10:
                continue
            if what == "tmu0none":           # no unit draws TMU 0 (a9: none draws TMU 1)
                tmu = (1, -1) if body != 9 else (0, -1)
            elif what == "r8none":           # TMU 1 checked (R8) and no unit draws it
                tmu = (0, -1)
            else:
                tmu = _tmu_choice(rnd, body)
            ts = [_w(256.0)] * 4
            sc = _Scene(rnd, PERSP, tmu, ts, near=4.0)
            form = rnd.choice([TRIS, STRIP, FAN])
            n, tri, flat, kmax, cont, prep = 12, 0, FLAT_NONE, 15, 0, None
            src = LAYOUTS[body]
            r8tmus = _mapped(tmu)
            if what == "quads":
                form = QUADS
            elif what == "form4":
                form = 4
            elif what == "formneg":
                form = -1
            elif what.startswith("flat"):
                flat = int(what[-1])
            elif what == "kmax0":
                kmax = 0
            elif what == "kmaxneg":
                kmax = -1
            elif what == "kmax16":
                kmax = 16
            elif what == "kmaxbig":
                kmax = 1000
            elif what == "strip1":
                form, kmax = STRIP, 1
            elif what == "fan2":
                form, kmax = FAN, 2
            elif what == "nneg":
                n = -1
            elif what == "trineg":
                tri = -1
            elif what == "words":                # r->words is another layout's
                prep = (len(src), src)
                src = other[body][1]
            elif what == "prepother":            # a block made for another layout
                prep = other[body]
            elif what == "packed":               # the same words, a packed colour
                prep = packed[body]
            elif what == "prepnone":             # sources pk_prep_build refuses: words 0
                prep = (len(src), tuple(src[:3]) + (S_R,) + tuple(src[4:]))
            elif what == "r8none":
                r8tmus = 3
            slots = _slots(rnd, sc, max(n, 0), R8_LIM)
            h = _case(1, body, form, n, 0, 0, 0, R8_LIM, r8tmus, flat, tri, cont, kmax,
                      src, sc.xf, slots, 1,
                      prep=(prep[0], prep[1]) if prep else None)
            out.append((f"{body}:{what}", h))
    return out


def _probe_cases(rnd):
    """independent triangles whose texture products are exact PC24 ties - S0 (S1) a tie in the
    product by oow, T0 (T1) a tie in the product by the scale (1.5 x 2^k): (case, the words
    expected at each vertex's S/T places, and whether rounding half up would have given
    another word)"""
    out = []
    ts = [_w(256.0), _w(384.0), _w(128.0), _w(192.0)]
    for i in range(48):
        body = (10, 7, 9)[i % 3]
        down = i % 2 == 0                   # round-to-even rounds down: half up would not
        tmu = (0, 1) if body == 9 else (0, -1)
        sc = _Scene(rnd, PERSP, tmu, ts, identity=True, near=1.0, guard=64.0, farclip=0)
        x0, y0, vw, vh, _ = sc.box
        slots, expect = [], []
        for v in range(3):
            for _ in range(200):
                w = _f32(_w(rnd.choice([3.0, 5.0, 7.0, 10.0, 12.5, 100.0, 37.25, 1000.0]) *
                             rnd.uniform(0.9, 1.1)))
                oow = _r24(1 / Fraction(w))
                st = []
                ok = True
                for u, (tss, tst) in enumerate(((256.0, 384.0), (128.0, 192.0))):
                    s = _tie_by_oow(rnd, oow, Fraction(tss), down)
                    t = _tie_by_scale(rnd, Fraction(tst), down)
                    if s is None:
                        ok = False
                        break
                    st.append((s, t))
                if ok:
                    break
            else:
                raise AssertionError("no tie found")
            xyz = sc.obj(rnd.uniform(x0 + 8, x0 + vw - 8), rnd.uniform(y0 + 8, y0 + vh - 8), w)
            (s0, t0), (s1, t1) = st
            slot = xyz + [_fw(s0), _fw(t0), _fw(s1), _fw(t1)] + \
                [_w(rnd.uniform(0, 255)) for _ in range(4)] + [0]
            slots += slot
            exp = []
            for (s, t), (tss, tst) in zip(st, ((256.0, 384.0), (128.0, 192.0))):
                ps, pt = _r24(s * Fraction(tss)), _r24(t * Fraction(tst))
                assert _is_tie(ps * oow) and _is_tie(t * Fraction(tst)), "not a tie"
                es, et = _r24(ps * oow), _r24(pt * oow)
                us = _r24(_r24(s * Fraction(tss), even=False) * oow, even=False)
                ut = _r24(_r24(t * Fraction(tst), even=False) * oow, even=False)
                exp.append((_fw(es), _fw(et), _fw(us) != _fw(es), _fw(ut) != _fw(et)))
            expect.append(exp)
        h = _case(4, body, TRIS, 3, 0, 0, 0, R8_LIM, _mapped(tmu), FLAT_NONE, 0, 0, 0,
                  LAYOUTS[body], sc.xf, slots, 2)
        out.append((body, h, expect))
    return out


def _tie_by_oow(rnd, oow, ts, down):
    """s (a Fraction, s ts exact) with (s ts) oow an exact tie at PC24: round-to-even rounding
    down when down, up otherwise; None if this oow has none"""
    e_o = _exp2(oow)
    Mo = int(oow * Fraction(2) ** (23 - e_o))
    v = (Mo & -Mo).bit_length() - 1
    o = Mo >> v
    for k in (23, 24):                      # the bits a 47- or 48-bit product drops
        if v >= k:
            continue
        mod = 1 << (k - v)
        r = ((1 << (k - 1 - v)) * pow(o, -1, mod)) % mod
        lo, hi = 1 << 23, 1 << 24
        if k == 23:
            hi = min(hi, -(-(1 << 47) // Mo))
        else:
            lo = max(lo, -(-(1 << 47) // Mo))
        cands = []
        j0 = (lo - r + mod - 1) // mod
        for j in range(j0, j0 + 64):
            Mp = r + j * mod
            if Mp >= hi:
                break
            P = Mo * Mp
            keep = P >> k
            if (keep & 1 == 0) == down:     # even: round-to-even rounds down
                cands.append(Mp)
        if cands:
            Mp = rnd.choice(cands)
            p = Fraction(Mp, 1 << 23) * Fraction(2) ** rnd.randint(-2, 8)
            return p / ts
    return None


def _tie_by_scale(rnd, ts, down):
    """t with t ts an exact tie at PC24 (ts = 1.5 x 2^k): an odd significand below 2^25 / 3"""
    while True:
        Mt = rnd.randrange(1 << 23, 11184810) | 1
        if (((3 * Mt) >> 1) & 1 == 0) == down:
            return Fraction(Mt, 1 << 23) * Fraction(2) ** rnd.randint(-6, 1)


def _ended_cases(rnd):
    """batches whose cursor is already at their end: one call returns 0 with stop END, as the
    C body's"""
    out = []
    for body in (10, 7, 9):
        for form in (TRIS, STRIP, FAN):
            for cont in (0, 1):
                tmu = _tmu_choice(rnd, body)
                sc = _Scene(rnd, PERSP, tmu, [_w(256.0)] * 4, near=4.0)
                n = 9
                tri = n // 3 if form == TRIS else n - 2
                out.append(_case(8, body, form, n, 0, 0, 0, R8_LIM, _mapped(tmu), FLAT_NONE,
                                 tri, cont if form != TRIS else 0, 0, LAYOUTS[body], sc.xf,
                                 _slots(rnd, sc, n, R8_LIM), 3))
    return out


TMU1_CASES = 40         # per body


def _tmu1_limit_cases(rnd):
    """R8 textures on TMU 1 only (r8tmus = 2): pk_prep_build gives TMU 1 the limit r8lim and
    TMU 0 none (0x7FFFFFFF). The random cases set a TMU's R8 bit only with both mapped, so the
    two limits were always equal there, and a body checking TMU 1 against TMU 0's limit passed
    them all (review corr-h1-lim-mutant-survives, 2026-12-23). Here a vertex is bad with a
    TMU 1 coordinate past or at r8lim, or special; in one case of four the bad coordinate is
    TMU 0's instead, which the body must let through. Bodies 10, 7, 9: TMU1_CASES each."""
    out = []
    for body in (10, 7, 9):
        for k in range(TMU1_CASES):
            tmu = ((0, 1), (1, 0))[k % 2]
            t1 = (2, 3) if tmu == (0, 1) else (0, 1)     # the slot coordinates TMU 1 draws
            t0 = (0, 1) if tmu == (0, 1) else (2, 3)
            ts = [_w(rnd.choice(TS_CHOICES)) for _ in range(4)]
            kind = rnd.choices([PERSP, ORTHO, GENERIC], [60, 22, 18])[0]
            sc = _Scene(rnd, kind, tmu, ts)
            form = rnd.choice([TRIS, STRIP, FAN])
            n = 3 * rnd.randint(1, 21) if form == TRIS else rnd.randint(3, 64)
            r8lim = rnd.choice([R8_LIM, R8_LIM, 0x45000000, 0x44000000, 0x43800000])
            swcull = 1 if rnd.random() < 0.4 else 0
            cullmask = rnd.choice([0, 0x80000000])
            odd = rnd.randint(0, 1) if form == STRIP else 0
            seed = rnd.getrandbits(31) | 1 if rnd.random() < 0.5 else 0
            slots = _slots(rnd, sc, n, r8lim, rnd.choice([0.05, 0.15, 0.3]),
                           ("r8", "limit", "special"), t0 if k % 4 == 3 else t1)
            out.append(_case(0, body, form, n, odd, swcull, cullmask, r8lim, 2, FLAT_NONE, 0, 0,
                             seed, LAYOUTS[body], sc.xf, slots, 4))
    return out


@functools.lru_cache(maxsize=1)
def _edge_input():
    """(the file's bytes, the random cases' count, the guards, the probes, the ended cases'
    count, the TMU 1 cases): every case after the random ones is appended, so a case's index
    never moves when a later block is added"""
    rnd = random.Random(SEED)
    cases = [_random_case(rnd) for _ in range(CASES)]
    guards = _guard_cases(rnd)
    probes = _probe_cases(rnd)
    ended = _ended_cases(rnd)
    tmu1 = _tmu1_limit_cases(rnd)
    words = []
    for c in cases:
        words += c
    for _, g in guards:
        words += g
    for _, p, _ in probes:
        words += p
    for e in ended:
        words += e
    for c in tmu1:
        words += c
    return (struct.pack(f"<{len(words)}I", *words), len(cases), guards, probes, len(ended), tmu1)


# ---- running -------------------------------------------------------------------------------

def _write_inputs(d):
    rec = _rec_input()
    if rec is not None:
        (d / "f7_rec.bin").write_bytes(rec[0])
    elif (d / "f7_rec.bin").exists():
        (d / "f7_rec.bin").unlink()
    (d / "f7_edge.bin").write_bytes(_edge_input()[0])


def _exec(exe, d):
    r = _run([exe], cwd=d, timeout=600)
    lines = r.stdout.splitlines()
    return r.returncode, lines, r.stderr


def _kv(line):
    head, _, emitter = line.partition(" emitter=")
    out = dict(p.split("=", 1) for p in head.split()[1:] if "=" in p)
    if emitter:
        out["emitter"] = emitter
    return out


@pytest.fixture(scope="module")
def f7run(built):
    d, _, objs = built
    defs = _pkt_defines()
    for k, v in (("MGL_PKT_TRIS", TRIS), ("MGL_PKT_STRIP", STRIP), ("MGL_PKT_FAN", FAN),
                 ("MGL_PKT_FULL", FULL), ("MGL_PKT_END", END), ("MGL_PKT_NEXT", NEXT),
                 ("MGL_PKT_STOP", STOP), ("MGL_PKT_SRC_R", S_R), ("MGL_PKT_SRC_G", S_G),
                 ("MGL_PKT_SRC_B", S_B), ("MGL_PKT_SRC_A", S_A), ("MGL_PKT_SRC_ARGB", S_ARGB),
                 ("MGL_PKT_SRC_PRGB", S_PRGB), ("MGL_PKT_SRC_SOW1", S_SOW1),
                 ("MGL_PKT_SRC_TOW1", S_TOW1), ("MGL_PKT_SRC_OOZ", S_OOZ),
                 ("MGL_PKT_SRC_OOW", S_OOW), ("MGL_PKT_R8_LIM", R8_LIM),
                 ("MGL_PKT_XF_ORTHO", ORTHO), ("MGL_PKT_XF_PERSP", PERSP),
                 ("MGL_PKT_FLAT_NONE", FLAT_NONE), ("MGL_PKT_FLAT_TRI", FLAT_TRI),
                 ("MGL_PKT_ASM_10", 10)):
        assert defs.get(k) == v, f"mgl_pkt.h's {k} is {defs.get(k)}, this test has {v}"
    exe = _link(d, objs, "real")
    _write_inputs(d)
    code, lines, err = _exec(exe, d)
    assert code == 0 and lines and lines[-1] == "END", (code, "\n".join(lines[-40:]), err[-2000:])
    return lines


def _passes(lines):
    return {kv["env"]: kv for kv in (_kv(ln) for ln in lines if ln.startswith("PASS "))}


def _need_rec(lines):
    if "NOREC" in lines:
        pytest.skip("demo1.pktrec (md5 " + REC_MD5 + ") not found - the recording was NOT "
                    "replayed; set MGLX_F7_PKTREC or keep a copy at one of: " +
                    ", ".join(str(p) for p in REC_PLACES))


# ---- part 1 --------------------------------------------------------------------------------

def test_every_pass_writes_the_c_bodys_words_on_the_recording(f7run):
    """the recording through mgl_emit_pkt under each MGLX_EMIT: the c pass's words, bit for bit,
    for every batch; the recorder's counts; nothing outside the packets; the ABI"""
    _need_rec(f7run)
    _, nrec, _, _ = _rec_input()
    ps = _passes(f7run)
    assert set(ps) == {"c", "asmu", "default", "asm", "ASMU"}, ps.keys()
    diffs = [ln for ln in f7run if ln.startswith(("WORDDIFF", "ABI"))]
    for env, kv in ps.items():
        assert kv["attached"] == "1", (env, kv)
        assert int(kv["batches"]) == nrec, (env, kv)
        for k in ("abi_bad", "outside_bad", "res_bad", "words_bad", "disp_bad", "rec_bad",
                  "rooms", "forgets", "bangs"):
            assert kv[k] == "0", (env, k, kv, diffs[:8])
    c = ps["c"]
    for env, kv in ps.items():
        for k in ("words", "pkts", "verts", "refused", "culled"):
            assert kv[k] == c[k], (env, k, kv[k], c[k])
    assert int(c["verts"]) > 80000 and int(c["pkts"]) > 14000, c


def test_asmu_runs_the_unpacked_bodies_and_the_default_never_does(f7run):
    """MGLX_EMIT=asmu (any case) sends the recording's 10-word batches through mgl_pkt_x87_10
    and its 9-word lightmapped ones through mgl_pkt_x87_a9; the default and asm keep
    emit_x87.S's 9-word body for the latter and the C body for the former, exactly as before
    F7; MGLX_EMIT=c runs no asm"""
    _need_rec(f7run)
    ps = _passes(f7run)
    _, _, _, layouts = _rec_input()
    assert layouts.get((PM_10, GL_TRIANGLES)) and layouts.get((PM_A9, GL_POLYGON)), layouts
    old = "x87 for the 7- and 9-word layouts, c for the rest"
    new = ("x87 for the 7-, 9- and 10-word layouts (MGLX_EMIT=asmu: the unpacked bodies, flat "
           "triangles of one colour each as smooth), c for the rest")
    assert ps["c"]["emitter"] == "c (MGLX_EMIT=c)"
    assert ps["default"]["emitter"] == ps["asm"]["emitter"] == old
    assert ps["asmu"]["emitter"] == ps["ASMU"]["emitter"] == new
    c, u, d, a = ps["c"], ps["asmu"], ps["default"], ps["asm"]
    for k in ("n7", "n9", "n10", "na7", "na9"):
        assert c[k] == "0", ("MGLX_EMIT=c ran an asm body", k, c)
    for kv in (d, a):
        assert kv["n10"] == kv["na7"] == kv["na9"] == "0", kv
        assert int(kv["n9"]) > 0 and kv["n7"] == "0", kv
    for kv in (u, ps["ASMU"]):
        assert int(kv["n10"]) > 5000 and int(kv["na9"]) > 1000, kv
        assert kv["n7"] == kv["n9"] == "0", kv
        # the sky box (0xb800) is GL_QUADS, outside every asm body: a7 never runs on demo1
        assert kv["na7"] == "0", kv
        # the 9-word batches take a9 packet for packet where the default takes x87_9
        assert kv["na9"] == d["n9"], (kv, d)
        # every batch x87_10 took is one the C body (mgl_xform once a batch) took before
        assert int(d["nxf"]) - int(kv["nxf"]) == int(kv["b10"]), (kv, d)
    assert u == {**ps["ASMU"], "env": "asmu"}, (u, ps["ASMU"])


def test_each_layout_form_and_shading_reaches_the_body_the_rule_names(f7run):
    """the hand-built batches appended to the recording: per MGLX_EMIT, the body (or the C
    body) pk_choose names for 0xbc00 smooth and flat (triangles of one colour each, and not),
    quads, fans, strips, polygons, 0xb800 and 0x2b800 (the alpha float) and packed ARGB - and
    every pass writes the same words for them (the words test above covers these batches)"""
    _need_rec(f7run)
    _, nrec, ndisp, _ = _rec_input()
    seen = {}
    for ln in f7run:
        if ln.startswith("DISPATCH "):
            kv = _kv(ln)
            seen[(int(kv["batch"]) - nrec, kv["env"])] = kv
    assert len(seen) == 5 * ndisp == 5 * len(DISPATCH), len(seen)
    for i, (name, *_, want) in enumerate(DISPATCH):
        ref = seen[(i, "c")]
        assert int(ref["ret"]) > 0, (name, ref)
        for env, body in want.items():
            kv = seen[(i, env)]
            ran = {k for k in ("n7", "n9", "n10", "na7", "na9") if kv[k] != "0"}
            if body == "c":
                assert not ran and int(kv["nxf"]) == 1, (name, env, kv)
            else:
                assert ran == {body} and kv["nxf"] == "0", (name, env, body, kv)
            assert (kv["ret"], kv["words"], kv["refused"], kv["same"]) == \
                (ref["ret"], ref["words"], ref["refused"], "1"), (name, env, kv, ref)


# ---- part 2 --------------------------------------------------------------------------------

def _edge(lines):
    e = [_kv(ln) for ln in lines if ln.startswith("EDGE ")]
    assert len(e) == 1, lines[-20:]
    return e[0]


def test_each_body_matches_the_c_body_on_the_edge_cases(f7run):
    """every packet of every edge case: the C body's k, words (guard words both sides) and
    cursor; the ABI; and calls outside the contract refused untouched"""
    e = _edge(f7run)
    _, ncases, guards, probes, nended, tmu1 = _edge_input()
    report = "\n".join(ln for ln in f7run if ln.startswith(("MISMATCH", "WORDDIFF", "  ")))
    assert int(e["cases"]) == ncases + len(guards) + len(probes) + nended + len(tmu1)
    assert e["bad"] == "0" and e["gbad"] == "0", report


def test_the_edge_cases_reach_every_path(f7run):
    """the vertices the C body rejects for each of its reasons, the clamps, culls, continued
    and reduced packets, each stop of each form for each body, k from 1 to 15, and the colour
    words a body must copy as bits"""
    c = _kv(next(ln for ln in f7run if ln.startswith("ECOUNT ")))
    _, _, guards, probes, nended, _ = _edge_input()
    assert (int(c["guard"]), int(c["probes"]), int(c["ended"])) == \
        (len(guards), len(probes), nended), c
    # about 60 % of what this generator reaches (2026-12-23: pkts 8224, cont 1273, culled
    # 6991, verts 96277, v_out 5176, v_oow 83, v_xy 654, v_r8_0 992, v_r8_1 529, ooz_lo 3210,
    # ooz_hi 2010, kmax_reduced 2183): a weakened generator fails here
    floors = {"pkts": 5000, "cont": 750, "culled": 4000, "verts": 60000, "v_out": 3000,
              "v_oow": 40, "v_xy": 350, "v_r8_0": 550, "v_r8_1": 300, "ooz_lo": 1800,
              "ooz_hi": 1200, "kmax_reduced": 1300}
    low = {k: c[k] for k, v in floors.items() if int(c[k]) < v}
    assert not low, (low, c)
    bodies = {int(kv["body"]): kv for kv in (_kv(ln) for ln in f7run if ln.startswith("EBODY "))}
    cols = {int(kv["body"]): kv for kv in (_kv(ln) for ln in f7run if ln.startswith("ECOLOUR "))}
    for b in (10, 7, 9):
        kv = bodies[b]
        for form in ("tris", "strip", "fan"):
            stops = [int(x) for x in kv[form].split(",")]
            assert stops[FULL] >= 20 and stops[END] >= 20 and stops[STOP] >= 20, (b, form, kv)
            if form != "tris":
                assert stops[NEXT] >= 5, (b, form, kv)
        ks = [int(x) for x in kv["k"].split(",")]
        assert all(ks[k] > 0 for k in range(1, 16)), (b, ks)
        col = cols[b]
        for name in ("zero", "one", "c255", "inf", "qnan", "snan", "den", "neg", "other"):
            assert int(col[name]) >= 5, (b, name, col)


def test_texture_products_that_tie_round_to_even_in_both_bodies(f7run):
    """the probe triangles: S0 (S1) = (s ts) oow and T0 (T1) = (t ts) oow, each product an
    exact PC24 tie, hold the round-to-even words - and half of them a word rounding half up
    would not have given, so a body computing at another precision or in another order would
    show here"""
    _, ncases, guards, probes, _, _ = _edge_input()
    base = ncases + len(guards)
    got = {}
    for ln in f7run:
        if ln.startswith("PROBE "):
            kv = _kv(ln)
            got[int(kv["case"]) - base] = kv
    assert len(got) == len(probes), (len(got), len(probes))
    differs = 0
    for i, (body, _, expect) in enumerate(probes):
        kv = got[i]
        assert kv["k"] == "3", ("a probe triangle was not sent whole", i, kv)
        words = [int(x, 16) for x in kv["words"].split(",")]
        N = len(LAYOUTS[body])
        assert len(words) == 3 * N
        for v in range(3):
            st = ST_WORDS[body]
            for u, (es, et, ds, dt) in enumerate(expect[v][:len(st) // 2]):
                assert words[v * N + st[2 * u]] == es, (i, v, u, "S", hex(es))
                assert words[v * N + st[2 * u + 1]] == et, (i, v, u, "T", hex(et))
                differs += ds + dt
    assert differs >= 60, differs


# ---- part 3: mutants -------------------------------------------------------------------------

# (the line, the line instead, {body: the vertex word it spoils}, which part 1 counter must
# see it besides the edge cases: "words_bad" the recorded batches, "disp_bad" the hand-built
# ones, None neither; a tuple of lines and a tuple of their replacements is several edits,
# each made once). Measured on demo1: every slot of its 0x2b800 batches carries
# b = a = 255.0 and TMU 1's two scales are equal (256), so the recorded batches cannot see
# the last two - the edge cases are what stand behind a7's and a9's colour and T1 words.
MUTANTS = {
    # the 10-word body's B word read from G's slot: word 4
    "b_from_g": ("        movl    MGL_SLOTO_B(%ebx), %eax\n",
                 "        movl    MGL_SLOTO_G(%ebx), %eax\n", {10: 4}, "words_bad"),
    # a7's and a9's alpha word read from B's slot: word 2
    "a_from_b": ("        movl    MGL_SLOTO_A(%ebx), %eax\n        movl    %eax, 8(%ebp)",
                 "        movl    MGL_SLOTO_B(%ebx), %eax\n        movl    %eax, 8(%ebp)",
                 {7: 2, 9: 2}, "disp_bad"),
    # a9's T1 scaled by TMU 1's s scale: word 8
    "t1_by_s1": ("        fmuls   P_TS1T            /* [t1 s1 s0 t0 cy cx cw] */",
                 "        fmuls   P_TS1S            /* [t1 s1 s0 t0 cy cx cw] */", {9: 8}, None),
    # the first build's two faults, put back into the drain as it is now (two words at a time,
    # 2026-12-23 review): the record in flight loses the drain words a STOP skips - the last
    # pair (10: 8 and 9, a9: 8, a7: 6) when it is drained only after the X and Y test, which
    # can stop the next vertex, and ORTHO's words 0 and 1 when ORTHO's rows do not drain them
    "last_pair_after_xy": (
        ("    .if \\n > 7\n"
         "        DRL     \\n, 8, %eax, %edx       /* words 8, 9; a7: word 6 */\n"
         "    .else\n"
         "        DRL     \\n, 6, %eax, %edx\n"
         "    .endif\n"
         "        fmul    %st, %st(2)             /* t0 */\n"
         "    .if \\n > 7\n"
         "        DRS     \\n, 8, %eax, %edx\n"
         "    .else\n"
         "        DRS     \\n, 6, %eax, %edx\n"
         "    .endif\n",
         "        DRL     \\n, 8, %eax, %edx       /* word 8 */\n"
         "        fmul    %st, %st(2)             /* s1 */\n"
         "        DRS     \\n, 8, %eax, %edx\n",
         "        cmpl    $MGL_PKT_XY_LIM, %edx\n"
         "        jae     .Lstop_\\lay\n"),
        ("        fmul    %st, %st(2)             /* t0 */\n",
         "        fmul    %st, %st(2)             /* s1 */\n",
         "        cmpl    $MGL_PKT_XY_LIM, %edx\n"
         "        jae     .Lstop_\\lay\n"
         "    .if \\n > 7\n"
         "        DRP     \\n, 8, %eax, %edx\n"
         "    .else\n"
         "        DRP     \\n, 6, %eax, %edx\n"
         "    .endif\n"),
        {10: 8, 9: 8, 7: 6}, None),
    "ortho_no_pair0": ("        DRP     \\n, 0, %eax, %edx       /* words 0, 1, as the Z and W rows "
                       "drain them */\n", "", {10: 0, 7: 0, 9: 0}, None),
}


@pytest.mark.parametrize("name", sorted(MUTANTS))
def test_a_body_that_writes_one_word_wrong_fails(built, f7run, name):
    """emit_x87u.S with ONE instruction changed, built and run the same way: the edge cases
    (and, for a word the recording exercises, the recording) must report the wrong word - at
    the place in the vertex that instruction writes - and nothing else"""
    d, flags, objs = built
    old, new, where, part1 = MUTANTS[name]
    text = (SRC / "emit_x87u.S").read_text()
    for o, nw in zip(*((old, new) if isinstance(old, tuple) else ((old,), (new,)))):
        assert text.count(o) == 1, f"the mutant {name} no longer applies to emit_x87u.S"
        text = text.replace(o, nw)
    src = d / f"emit_x87u_{name}.S"
    src.write_text(text)
    mobjs = dict(objs)
    mobjs["emit_x87u"] = _mingw(d, flags, f"emit_x87u_{name}", ["-x", "assembler-with-cpp"], src)
    exe = _link(d, mobjs, f"mut_{name}")
    code, lines, err = _exec(exe, d)
    assert code == 0 and lines and lines[-1] == "END", (code, lines[-20:], err[-2000:])
    e = _edge(lines)
    assert e["bad"] != "0", f"the mutant {name} passed the edge cases"
    diffs = [_kv(ln) for ln in lines if ln.startswith("WORDDIFF part=edge")]
    assert diffs, lines[-30:]
    for kv in diffs:
        body = int(kv["body"])
        assert body in where and int(kv["vword"]) == where[body], (name, kv)
    assert e["gbad"] == "0", e
    rdiffs = [_kv(ln) for ln in lines if ln.startswith(("WORDDIFF part=rec",
                                                         "WORDDIFF part=disp"))]
    for kv in rdiffs:
        assert kv["env"] in ("asmu", "ASMU"), (name, kv)
        assert int(kv["vword"]) in where.values(), (name, kv)
    if "NOREC" not in lines:
        ps = _passes(lines)
        for env in ("c", "default", "asm"):
            assert ps[env]["words_bad"] == ps[env]["disp_bad"] == "0", (name, env, ps[env])
        if part1:
            assert int(ps["asmu"][part1]) > 0 and int(ps["ASMU"][part1]) > 0, \
                (name, part1, "did not see it", ps["asmu"])


H1_LIM = "        cmpl    P_LIM1, %eax\n        ja      5f\n        cmpl    P_LIM1, %ecx\n"


def test_a_body_that_checks_tmu1_against_tmu0s_limit_fails(built, f7run):
    """the 7- and 10-word bodies' TMU 1 check (_h1: R8 textures on TMU 1, which the layout
    does not send) made to compare with TMU 0's limit: it passed every edge case the review
    had (corr-h1-lim-mutant-survives, 2026-12-23), and it still passes all but the r8tmus = 2
    ones; those catch it, in the 7- and 10-word bodies only"""
    d, flags, objs = built
    text = (SRC / "emit_x87u.S").read_text()
    assert text.count(H1_LIM) == 1, "the _h1 mutant no longer applies to emit_x87u.S"
    src = d / "emit_x87u_h1_lim0.S"
    src.write_text(text.replace(H1_LIM, H1_LIM.replace("P_LIM1", "P_LIM0")))
    mobjs = dict(objs)
    mobjs["emit_x87u"] = _mingw(d, flags, "emit_x87u_h1_lim0", ["-x", "assembler-with-cpp"], src)
    exe = _link(d, mobjs, "mut_h1_lim0")
    blob, ncases, guards, probes, nended, tmu1 = _edge_input()
    first = ncases + len(guards) + len(probes) + nended
    # every case before the TMU 1 block, without the recording: the mutant passes them all
    sub = d / "h1_before"
    sub.mkdir(exist_ok=True)
    (sub / "f7_edge.bin").write_bytes(blob[:len(blob) - 4 * sum(len(c) for c in tmu1)])
    code, lines, err = _exec(exe, sub)
    assert code == 0 and lines and lines[-1] == "END", (code, lines[-20:], err[-2000:])
    assert "NOREC" in lines
    e = _edge(lines)
    assert int(e["cases"]) == first and e["bad"] == "0" and e["gbad"] == "0", e
    # with the block: it fails there, and only in the bodies that have the _h1 check
    code, lines, err = _exec(exe, d)
    assert code == 0 and lines and lines[-1] == "END", (code, lines[-20:], err[-2000:])
    e = _edge(lines)
    assert e["bad"] != "0" and e["gbad"] == "0", e
    cases = [int(_kv(ln)["case"]) for ln in lines if ln.startswith("MISMATCH ")]
    assert cases and min(cases) >= first, (first, cases)
    assert {(10, 7, 9)[(c - first) // TMU1_CASES] for c in cases} <= {10, 7}, cases
    if "NOREC" not in lines:
        ps = _passes(lines)
        for env in ("c", "default", "asm"):
            assert ps[env]["words_bad"] == ps[env]["disp_bad"] == "0", (env, ps[env])


# ---- the object ------------------------------------------------------------------------------

@functools.lru_cache(maxsize=1)
def _audit():
    """voodoo-cleanroom/minigl/audit.py (imported, not run), without a __pycache__ in the tree"""
    spec = importlib.util.spec_from_file_location("mglx_audit_f7", MGL / "audit.py")
    mod = importlib.util.module_from_spec(spec)
    old = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        spec.loader.exec_module(mod)
    finally:
        sys.dont_write_bytecode = old
    return mod


def test_the_unpacked_object_exports_three_bodies_and_passes_audit(built):
    """emit_x87u.S needs only mgl_pkt_prep (data, read by name - no call), exports the three
    bodies, and passes audit.py's cpu, x87 and asm-body checks (what the DLL build runs). The
    code-cache fill (review, 2026-12-23: 6 lines before x87_10, 25 before a9) is NOP bytes only;
    the first has no symbol, so objdump names it after the section"""
    _, _, objs = built
    o = objs["emit_x87u"]
    und = [ln.split()[-1] for ln in _run([MNM, "-u", o]).stdout.splitlines() if ln.strip()]
    assert und == ["_mgl_pkt_prep"], und
    glob = sorted(ln.split()[-1] for ln in
                  _run([MNM, "-g", "--defined-only", o]).stdout.splitlines() if ln.strip())
    assert glob == ["_mgl_pkt_x87_10", "_mgl_pkt_x87_a7", "_mgl_pkt_x87_a9"], glob
    audit = _audit()
    funcs = audit.parse_disasm(_run([MOBJDUMP, "-d", o]).stdout)
    fill = [f for f in funcs if f["name"] == ".text"]
    assert len(fill) == 1 and [m for _, m, _ in fill[0]["insns"]] == ["nop"] * (6 * 32), fill
    run = best = 0                       # the fill before a9 ends the 10-word body's block,
    for _, m, _ in [f for f in funcs if f["name"] == "_mgl_pkt_x87_10"][0]["insns"]:
        run = run + 1 if m == "nop" else 0          # before a9's own alignment (under 16 bytes)
        best = max(best, run)
    assert 25 * 32 <= best < 25 * 32 + 16, best
    funcs = [f for f in funcs if f["name"] != ".text"]
    names = sorted(f["name"] for f in funcs)
    assert names == glob, names
    file_of = audit.parse_file_map(_run([MOBJDUMP, "-t", o]).stdout)
    assert {file_of.get(n) for n in names} == {"emit_x87u.S"}, file_of
    assert audit.cpu_findings(funcs) == []
    assert audit.x87_findings(funcs, file_of) == []
    assert audit.asm_body_findings(funcs, file_of) == []


def test_without_emit_x87u_emit_pkt_is_the_build_it_was(built):
    """MGL_EMIT_X87U=0 (emit_x87u.S not in src/) compiles emit_pkt.c to the same code as a
    build that never heard of it, and that code names none of the new bodies"""
    d, flags, _ = built
    a = _mingw(d, flags, "emit_pkt_x87only", ["-DMGL_EMIT_X87=1"], SRC / "emit_pkt.c")
    b = _mingw(d, flags, "emit_pkt_x87u0", ["-DMGL_EMIT_X87=1", "-DMGL_EMIT_X87U=0"],
               SRC / "emit_pkt.c")
    da = _run([MOBJDUMP, "-d", "-r", a]).stdout.split("\n", 3)[-1]
    db = _run([MOBJDUMP, "-d", "-r", b]).stdout.split("\n", 3)[-1]
    assert da == db
    syms = _run([MNM, a]).stdout
    for s in ("_mgl_pkt_x87_10", "_mgl_pkt_x87_a7", "_mgl_pkt_x87_a9"):
        assert s not in syms, s


# ---- part 4: run243.py --ux and pktcost.py's pass UX, against fakes ------------------------------
PT = MGL / "tools" / "pkttime"


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _c_format(src, head):
    """the format string of pkttime.c's rp("<head>..." call: its adjacent literals joined"""
    i = src.index('rp("' + head) + 3
    out = ""
    while True:
        m = re.match(r'\s*"((?:[^"\\]|\\.)*)"', src[i:])
        if not m:
            return out
        out += m.group(1)
        i += m.end()


def _ureport(mode, run, ux=True, family=5):
    """a pkttime report in pkttime.c's own format: the four passes, and pass UX when ux"""
    src = (PT / "pkttime.c").read_text()
    head = _c_format(src, "pkttime 1 mode=") % (mode, "DEMO1.PKR", "c03e7529+", 300, 703, 19160, 722, 5)
    runl = _c_format(src, "run nonce=") % run
    cpu = _c_format(src, "cpu vendor=") % ("GenuineIntel", family, 2, 12, 0x52c, 13)
    pas = _c_format(src, "pass %s emit=")
    lay = _c_format(src, "layout %s pmask=")
    rows = []
    for p, emit, pm, words, verts, clk in (
            ("UA", "default", 0x0000bc00, 10, 70259, 56750000), ("UA", "default", 0x0002b800, 9, 14482, 7983000),
            ("UC", "c", 0x0000bc00, 10, 70259, 56800000), ("UC", "c", 0x0002b800, 9, 14482, 12506000),
            ("PA", "default", 0x1000bc00, 7, 70259, 41780000), ("PC", "c", 0x1000bc00, 7, 70259, 55740000)) + \
            ((("UX", "asmu", 0x0000bc00, 10, 70259, 29500000), ("UX", "asmu", 0x0002b800, 9, 14482, 7400000))
             if ux else ()):
        rows.append(pas % (p, emit, "packed" if p[0] == "P" else "unpacked", 100, 10, verts, 7,
                           verts * words, 3, str(clk), str(clk + 99), "%.1f" % (clk / verts)))
        rows.append(lay % (p, pm, words, 100, 10, verts, 7, verts * words, 3, str(clk), str(clk + 99),
                           "%.1f" % (clk / verts), "%.1f" % (clk / 100)))
    check = _c_format(src, "check recorded_ret_mismatch=") % (0, 0, 0, 0, 0, 0, -1, "PASS")
    return "\r\n".join([head, runl, cpu] + rows + [check, "END"]) + "\r\n"


class _Agent:
    """the agent and RUN.BAT: LAUNCH joins the pieces and writes the outputs in the modes the
    batch names; `ux` False: a pkttime.exe without emit_x87u.S (no pass UX in its reports);
    `procs`: more running programs; `done` False: the batch never finishes"""

    def __init__(self, ux=True, procs=(), done=True):
        self.cmds, self.files, self.ux = [], {}, ux
        self.procs, self.done = list(procs), done

    async def command_text(self, cmd):
        self.cmds.append(cmd)
        verb = cmd.split()[0]
        if verb in ("WINLIST",):
            return '{"windows": []}'
        if verb == "PROCLIST":
            import json as _j
            return _j.dumps([{"name": n, "pid": 4 + k} for k, n in enumerate(["KERNEL32.DLL"] + self.procs)])
        if verb == "DIRLIST":
            import json as _j
            return _j.dumps([{"name": n, "size": len(b), "is_dir": False} for n, b in self.files.items()])
        if verb == "DELETE":
            self.files.pop(cmd.split("\\")[-1], None)
        if verb == "LAUNCH" and "RUN.BAT" in cmd and self.done:
            nonce = cmd.split()[-1]
            bat = self.files["RUN.BAT"].decode()
            parts = re.search(r"copy /b (\S+) DEMO1\.PKR", bat).group(1).split("+")
            rec = b"".join(self.files[x] for x in parts)
            run = (nonce, len(rec), hashlib.md5(rec).hexdigest())
            cm = re.search(r"PKTTIME\.EXE (\w+) DEMO1\.PKR CHECK\.TXT", bat).group(1)
            tm = re.search(r"PKTTIME\.EXE (\w+) DEMO1\.PKR TIME\.TXT", bat).group(1)
            self.files["CHECK.TXT"] = _ureport(cm, run, self.ux and cm.endswith("u")).encode()
            self.files["TIME.TXT"] = _ureport(tm, run, self.ux and tm.endswith("u")).encode()
            self.files["DONE.TXT"] = ("done %s\r\n" % nonce).encode()
        return "OK"

    async def send_command(self, cmd, binary_payload=None):
        self.cmds.append(cmd)
        self.files[cmd.split("\\")[-1]] = binary_payload
        return 0, b"OK"

    async def command_binary(self, cmd):
        self.cmds.append(cmd)
        name = cmd.split("\\")[-1]
        if name not in self.files:
            raise RuntimeError("no such file")
        return self.files[name]

    async def close(self):
        pass


def _drive243(tmp_path, agent, ux, holds=None):
    import asyncio
    run243 = _load("run243_f7", PT / "run243.py")
    (tmp_path / "pkttime.exe").write_bytes(b"MZ" + b"\0" * 100)
    (tmp_path / "demo1.pktrec").write_bytes(bytes(range(256)) * 8200)
    logs = []

    async def connect(host):
        return agent

    async def sleep(s):
        pass

    def hold(what, host):
        if holds is not None:
            holds.append((what, host))

    ok = asyncio.run(run243.run(str(tmp_path), "192.168.1.243", 5, 150, connect, hold, sleep,
                                log=logs.append, nonce="f7f7f7f7", ux=ux))
    return ok, logs, run243


def test_run243_ux_runs_checku_and_timeu_and_needs_pass_ux(tmp_path):
    ag = _Agent()
    (tmp_path / "a").mkdir()
    ok, logs, run243 = _drive243(tmp_path / "a", ag, True)
    assert ok is True, logs
    launches = [c for c in ag.cmds if c.startswith("LAUNCH")]
    assert launches == ["LAUNCH C:\\PKTTIME\\RUN.BAT f7f7f7f7"]
    assert "EXEC" not in [c.split()[0] for c in ag.cmds]
    bat = run243.run_bat(5, 3, True).decode()
    assert "PKTTIME.EXE checku DEMO1.PKR CHECK.TXT 1 %1" in bat
    assert "PKTTIME.EXE timeu DEMO1.PKR TIME.TXT 5 %1" in bat
    assert all(len(ln) < 127 for ln in bat.splitlines()) and bat.rstrip().endswith("cls")
    # without --ux the batch is the one plan (c) ran, line for line
    assert run243.run_bat(5, 3) == run243.run_bat(5, 3, False)
    assert b"PKTTIME.EXE check DEMO1.PKR" in run243.run_bat(5, 3) and b"checku" not in run243.run_bat(5, 3)
    # a pkttime.exe without emit_x87u.S: its reports have no pass UX - NOT a pass
    (tmp_path / "b").mkdir()
    ok2, logs2, _ = _drive243(tmp_path / "b", _Agent(ux=False), True)
    assert ok2 is False and any("no pass UX" in x for x in logs2), logs2
    # the same reports without --ux pass as before (the u reports are not asked for)
    (tmp_path / "c").mkdir()
    ok3, logs3, _ = _drive243(tmp_path / "c", _Agent(ux=False), False)
    assert ok3 is True, logs3
    assert run243.ux_problems("TIME.TXT", _ureport("time", ("x", 1, "0" * 32), False), "timeu")


CHATEXE = "C:\\RETRO_AGENT\\RETRO_CHAT.EXE"
H243 = "192.168.1.243"


def test_run243_ux_leaves_the_chat_client_running(tmp_path):
    """the F7 review (p5-run243-prockills-console-chat, 2026-12-23): RETRO_CHAT.EXE is a console
    program, and on Win98 a PROCKILL of one orphans its DOS VM - Windows then refuses to shut
    down (agent 1.85.4, agent/src/handlers.c). With --ux the run leaves it running and says so"""
    ag, holds = _Agent(procs=[CHATEXE]), []
    ok, logs, run243 = _drive243(tmp_path, ag, True, holds)
    assert ok is True, logs
    assert not [c for c in ag.cmds if c.startswith(("PROCKILL", "EXEC"))]
    assert [c for c in ag.cmds if c.startswith("LAUNCH")] == ["LAUNCH C:\\PKTTIME\\RUN.BAT f7f7f7f7"]
    assert any("retro_chat.exe runs (pid 5): left running" in x for x in logs), logs
    assert holds == [("hold", H243)] * 2 + [("release", H243)]
    plan = "\n".join(run243.steps(H243, 5, 150, True))
    assert "leave retro_chat.exe running" in plan and run243.CHAT_LAUNCH not in plan


def _giveup243(d, ux):
    """a run whose batch never writes DONE.TXT, the chat client running: (the Refused, the agent,
    the holds, the log)"""
    import asyncio
    run243 = _load("run243_f7", PT / "run243.py")
    d.mkdir()
    (d / "pkttime.exe").write_bytes(b"MZ" + b"\0" * 100)
    (d / "demo1.pktrec").write_bytes(bytes(range(256)) * 8200)
    ag, holds, logs = _Agent(done=False, procs=[CHATEXE]), [], []

    async def connect(host):
        return ag

    async def sleep(s):
        pass
    with pytest.raises(run243.Refused) as e:
        asyncio.run(run243.run(str(d), H243, 5, 150, connect, lambda w, h: holds.append((w, h)), sleep,
                               log=logs.append, nonce="f7f7f7f7", ux=ux))
    return e.value, ag, holds, logs, run243


def test_run243_keeps_the_hold_when_done_never_comes(tmp_path):
    """the F7 review (p5-giveup-releases-hold): no DONE.TXT after the last wait means pkttime may
    still be running - the run looks (WINLIST, PROCLIST, logged; nothing closed or killed),
    starts nothing, and KEEPS the box held instead of releasing it"""
    err, ag, holds, logs, run243 = _giveup243(tmp_path / "ux", True)
    n = run243.MORE_WAITS
    assert "no DONE.TXT" in str(err) and "hold" in str(err), err
    assert holds == [("hold", H243)] * (2 + n) + [("keep", H243)]          # never released
    verbs = [c.split()[0] for c in ag.cmds]
    assert verbs[-2:] == ["WINLIST", "PROCLIST"] and verbs.count("DOWNLOAD") == 1 + n
    assert not [c for c in ag.cmds if c.startswith(("PROCKILL", "EXEC"))]
    assert [c for c in ag.cmds if c.startswith("LAUNCH")] == ["LAUNCH C:\\PKTTIME\\RUN.BAT f7f7f7f7"]
    assert any(x.startswith("no DONE.TXT - WINLIST: ") for x in logs), logs
    assert any(x.startswith("no DONE.TXT - PROCLIST: ") and "RETRO_CHAT.EXE (5)" in x for x in logs), logs
    assert any("KEPT for %d minutes" % run243.KEEP_MIN in x for x in logs), logs
    # without --ux (plan c's run, which stops the chat client): nothing is started again either
    err, ag, holds, logs, run243 = _giveup243(tmp_path / "plain", False)
    assert [c for c in ag.cmds if c.startswith("LAUNCH")] == ["LAUNCH C:\\PKTTIME\\RUN.BAT f7f7f7f7"]
    assert holds[-1] == ("keep", H243) and ("release", H243) not in holds
    assert not [c for c in ag.cmds if c.startswith("PROCKILL")] or \
        any("NOT started again" in x for x in logs), logs


def test_pktcost_reads_pass_ux_from_a_report_and_a_trace():
    pktcost = _load("pktcost_f7", MGL / "tools" / "pktcost.py")
    assert pktcost.PASSES == ("UA", "UC", "PA", "PC")            # the plain modes' four, unchanged
    assert pktcost.PASSES_ALL == ("UA", "UC", "PA", "PC", "UX")
    # MGLX_EMIT=asmu's bodies (pk_choose's ASMU branch) for demo1's four layouts and the packed one
    assert [pktcost.body_of("UX", pm) for pm in (0x0000bc00, 0x0002b800, 0x0000b800, 0x0000a000, 0x1000bc00)] \
        == ["x87u", "x87u", "x87u", "c", "x87"]
    assert [pktcost.body_of("UA", pm) for pm in (0x0000bc00, 0x0002b800, 0x0000a000)] == ["c", "x87", "c"]
    r = pktcost.pkttime_report(_ureport("timeu", ("f7f7f7f7", 1234, "0" * 32)))
    ux = [x for x in r["rows"] if x["pass"] == "UX"]
    assert len(ux) == 2 and {x["body"] for x in ux} == {"x87u"} and ux[0]["form"] == "unpacked"
    rt, lab = pktcost.rates(r)
    mix = {"layouts": [
        {"pmask": "0x0000bc00", "words": 10, "packed_twin": "0x1000bc00", "twin_words": 7,
         "per_frame": {"vertices": 2907.1}},
        {"pmask": "0x0002b800", "words": 9, "packed_twin": "0x0002b800", "twin_words": 9,
         "per_frame": {"vertices": 824.7}},
        # demo1's sky-box layout: refused in every call, so no pass has a rate for it
        {"pmask": "0x0000b800", "words": 7, "packed_twin": "0x0000b800", "twin_words": 7,
         "per_frame": {"vertices": 0.0}}]}
    c = pktcost.cost(mix, rt, lab, 0.5)
    a = c["assumptions"]
    assert a["asmu"]["clocks_per_frame"] == pytest.approx(2907.1 * 29500000 / 70259 + 824.7 * 7400000 / 14482)
    assert a["as_built"]["clocks_per_frame"] == pytest.approx(2907.1 * 56750000 / 70259 + 824.7 * 7983000 / 14482)
    assert a["asmu"]["missing"] == a["as_built"]["missing"] == ["0x0000b800"]
    g = a["as_built"]["clocks_per_frame"] - a["asmu"]["clocks_per_frame"]
    line = [x for x in pktcost.cost_text(c).splitlines() if x.startswith("emit_x87u.S's bodies")]
    assert line == ["emit_x87u.S's bodies (pass UX, MGLX_EMIT=asmu) save %.0f clocks a frame against as built "
                    "(%.1f%% of the reference frame); both leave out 0x0000b800" % (g, 100 * g / c["ref_frame_clocks"])]
    # without pass UX in the rates: no asmu line, the four assumptions as they were
    r4 = pktcost.pkttime_report(_ureport("time", ("f7f7f7f7", 1234, "0" * 32), ux=False))
    c4 = pktcost.cost(mix, pktcost.rates(r4)[0], "t", 0.5)
    assert sorted(c4["assumptions"]) == ["as_built", "c_all", "packed_as_built", "x87_all"]
    # a traceu trace: the index's pass 4 is UX, and the model runs over it
    dis = ("00401000 <_mgl_pkt_x87_10>:\n"
           "  401000:\t8b 06                \tmov    eax,DWORD PTR [esi]\n"
           "  401002:\t89 07                \tmov    DWORD PTR [edi],eax\n"
           "  401004:\tc3                   \tret    \n")
    tr = struct.pack("<6I", 0xFFFFFFFF, 0, 0x401000, 0x401002, 0x401004, 0xFFFFFFFE)
    idx = struct.pack("<8I", 0, 4, 0, 0x0000bc00, 3, 1, 3, 31)
    res = pktcost.p5(dis, tr, idx)
    assert [(x["pass"], x["body"], x["vertices"]) for x in res["rows"]] == [("UX", "x87u", 3)]
    assert res["rows"][0]["fifo_stores_seen"] == 1          # the drain's store through EDI counts


def test_pktcost_counts_no_fifo_word_for_a_drain_into_the_sink():
    """the F7 review (p5-bus-per-word-counts-sink): a vertex with no accepted record to drain
    runs the drain into the SINK on the stack (lea esi,[esp+F_SINK]; mov edi,esi), and those
    stores never reach the FIFO; until EDI is loaded from F_DDST again they are not counted.
    The bus clocks never changed; the words they were divided by did (demo1, the F7 build: UX
    0x0000bc00 28,400 stores -> 15,580, the C body's count)."""
    pktcost = _load("pktcost_f7", MGL / "tools" / "pktcost.py")
    dis = ("00401000 <_mgl_pkt_x87_10>:\n"
           "  401000:\t8d b4 24 94 00 00 00 \tlea    esi,[esp+0x94]\n"
           "  401007:\t89 f7                \tmov    edi,esi\n"
           "  401009:\t89 07                \tmov    DWORD PTR [edi],eax\n"
           "  40100b:\t8b 7c 24 54          \tmov    edi,DWORD PTR [esp+0x54]\n"
           "  40100f:\t89 07                \tmov    DWORD PTR [edi],eax\n"
           "  401011:\tc3                   \tret    \n")
    eips = [0x401000, 0x401007, 0x401009, 0x40100b, 0x40100f, 0x401011]
    tr = struct.pack("<%dI" % (len(eips) + 3), 0xFFFFFFFF, 0, *eips, 0xFFFFFFFE)
    idx = struct.pack("<8I", 0, 4, 0, 0x0000bc00, 3, 1, 3, 31)
    res = pktcost.p5(dis, tr, idx)
    assert res["rows"][0]["fifo_stores_seen"] == 1             # the FIFO's store; not the sink's
    # the classifier alone (no per-call state), as pktcost counted before: both stores
    p5model = _load("p5model_f7", MGL / "tools" / "p5model.py")
    ins = p5model.load_disasm(dis)
    assert sum(1 for e in eips if pktcost.fifo_store(ins[e])) == 2
    fs = pktcost.FifoStores()
    seen = []
    for e in eips:
        seen.append(fs(ins[e]) if ins[e].store else None)
        fs.see(ins[e])
    assert seen == [None, None, False, None, True, None]
    # the C body's pk_put loop counts as before
    put = p5model.load_disasm("00401000 <_pk_put>:\n"
                              "  401000:\t89 04 8a             \tmov    DWORD PTR [edx+ecx*4],eax\n")
    assert pktcost.FifoStores()(put[0x401000])
