"""mglx (voodoo-cleanroom/minigl) WP8 step C: emit_x87.S's packet bodies AS MINGW BUILDS THEM
FOR THE DLL, run as x87 code on this host against emit_pkt.c's C body (plan
voodoo-cleanroom/docs/v2-minigl-plan.md, sections 3.3 and 9.1; clean-room lane, 2026-12-22).

emit_pkt.c (with MGL_EMIT_X87=1, as the Makefile builds it when emit_x87.S is in src/), xform.c
and emit_x87.S are built by i686-w64-mingw32-gcc with the CFLAGS of voodoo-cleanroom/minigl/
Makefile, turned into ELF (objcopy -I pe-i386 -O elf32-i386, '@' renamed, emit_pkt.c's static
pk_body_c made global, PC-relative fields moved as tests/python/test_minigl_x87_xform.py
explains) and linked with a freestanding 32-bit driver (ld -m elf_i386 -nostdlib, Linux system
calls only). For each batch the driver runs mgl_emit_pkt's loop - kmax as pk_kmax gives it
(or smaller), a call, the cursor carried to the next packet while the stop is FULL or NEXT -
calling the C body (mgl_xform's window vertices, as mgl_emit_pkt gives it) and the asm body
(r->win NULL: it transforms the slots itself) on copies of the same MglPktRun, at PC24 round to
nearest (mgl_flush's word). Every C source is in this file and written to pytest's tmp_path.

Asserted, for every packet of thousands of random batches (Python's random, seeded, so a run
is repeatable) - both layouts the asm handles (7 and 9 words) x the three colour words (packed
ARGB, packed RGB, the alpha float), independent triangles, strips and fans, perspective,
orthographic and generic transforms, depth planes near and far and reversed, every TMU mapping
a layout allows, the R8 limit, software culling either way round, strip parity, packets
continued with cont = 1, kmax 1..15, and adversarial values (zeros, denormals, infinities,
NaNs, colours at and past 0 and 255, a whole transform scaled by 2^+-100..127 so cx, cw leave
the float range while x = cx/cw does not):
* the asm returns the C body's k and writes the C body's words, bit for bit, and nothing else in
  the buffer (guard words on both sides);
* the cursor after the call is the C body's - tri, cont, run_odd, ax, ay, bx, by, stop, culled -
  and the asm wrote no other field;
* EBX, ESI, EDI, EBP and ESP come back, DF is clear, the x87 control word is unchanged and the
  x87 stack is empty (tag word 0xFFFF);
* on the traced batches the FIFO page is mapped PROT_NONE during the asm call and every access
  is logged (SIGSEGV, the page opened, one instruction single-stepped, SIGTRAP, the page closed):
  the body READ no FIFO word and wrote exactly words 0 .. k*N-1, each once, in order;
* a call outside the contract (another form or layout, flat shading, a colour source the asm
  does not take, kmax outside 1..15, a new strip with kmax < 3, a TMU the layout reads that no
  unit draws, an R8 TMU no unit draws, n or tri negative) returns 0 with stop = STOP, writes no
  other field and touches no FIFO word;
* the coverage the batches reached (every stop, every k, the clamps, each kind of rejection,
  culls, continued packets) is above a floor - a test whose cases never reach a path does not
  test it;
* audit.py's cpu and x87 checks and its asm-body check pass on the object.

SKIPs loudly without i686-w64-mingw32 gcc/nm/objdump, without emit_x87.S in src/, and (the
32-bit run) without a host gcc that builds -m32, objcopy that reads pe-i386 and ld -m elf_i386.
"""
import functools
import importlib.util
import math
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
SEED = 0x5EED_0C87
BATCHES = 16000         # random batches (generated in ~2 s, run in ~1 s)
TRACED_SHARE = 0.2      # of them, the share whose asm calls are traced access by access

# mgl_pkt.h's values (read from it below, and checked against these)
TRIS, STRIP, FAN, QUADS = 0, 1, 2, 3
FULL, END, NEXT, STOP = 0, 1, 2, 3
S_X, S_Y, S_OOZ, S_OOW, S_SOW0, S_TOW0, S_OOW0, S_SOW1, S_TOW1, S_OOW1 = 0, 1, 6, 8, 9, 10, 11, 12, 13, 14
S_R, S_G, S_B, S_A, S_ARGB, S_PRGB = 16, 17, 18, 19, 20, 21
PERSP, ORTHO, GENERIC = 1, 0, 2
R8_LIM = 0x45F00000

LAYOUT_CHECK_C = r"""/* x87e_layout.c - written by tests/python/test_minigl_x87_emit.py: the MglWin offsets the
 * driver's coverage counters read, checked against mgl.h as mingw lays it out */
#include <stddef.h>
#include "mgl_pkt.h"
_Static_assert(sizeof(MglWin) == 84, "MglWin");
_Static_assert(offsetof(MglWin, v) == 16, "MglWin.v");
_Static_assert(offsetof(MglWin, out) == 76, "MglWin.out");
_Static_assert(offsetof(GrVertex, x) == 0 && offsetof(GrVertex, y) == 4, "GrVertex x y");
_Static_assert(offsetof(GrVertex, ooz) == 24 && offsetof(GrVertex, oow) == 32, "GrVertex ooz oow");
_Static_assert(offsetof(GrVertex, tmuvtx) == 36 && sizeof(GrTmuVertex) == 12, "GrVertex tmuvtx");
_Static_assert(sizeof(MglXf) == 132, "MglXf");
_Static_assert(sizeof(MglSlot) == 48, "MglSlot");
"""

DRIVER_C = r"""/* x87e_drv.c - written by tests/python/test_minigl_x87_emit.py: a freestanding 32-bit Linux
 * driver for emit_pkt.c's C body and emit_x87.S's bodies as mingw built them. Linux i386
 * system calls only (int $0x80), no libc. */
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

/* ---- the objects under test (the test renamed emit_x87.S's and xform.c's symbols) ---- */
extern int body_c(struct run *r, u32 *dst, int kmax) __asm__("_pk_body_c");
/* emit_pkt.c's prepared state for the asm bodies: built for each batch before its asm calls,
 * where mgl_emit_pkt builds it (pk_prep_for) */
extern u32 prep_block[] __asm__("_mgl_pkt_prep");
extern int prep_build(u32 *p, const struct run *r) __asm__("_pk_prep_build");
extern int body_7(struct run *r, u32 *dst, int kmax) __asm__("_x87real_7");
extern int body_9(struct run *r, u32 *dst, int kmax) __asm__("_x87real_9");
extern u32 xform(const u32 *xf, const u32 *in, int n, u8 *out) __asm__("_xform_real");
extern void *shim_getter(void) __asm__("_shim_getter");
extern u32 shim_prepkey(u32 *nprobes) __asm__("_shim_prepkey");
extern int shim_batch(const u32 *h, const u32 *xf, const u32 *s, u32 *fifo,
                      void (*ev)(int, u32, i32), u32 *out) __asm__("_shim_batch");

/* what mgl_emit_pkt reaches: counted, then the real code */
static u32 n7, n9, nxf;
int w7(struct run *r, u32 *dst, int kmax) __asm__("_mgl_pkt_x87_7");
int w7(struct run *r, u32 *dst, int kmax) { n7++; return body_7(r, dst, kmax); }
int w9(struct run *r, u32 *dst, int kmax) __asm__("_mgl_pkt_x87_9");
int w9(struct run *r, u32 *dst, int kmax) { n9++; return body_9(r, dst, kmax); }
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
static int nlog;
static const char *last_emitter;
#define STEP_C_FMT "pkt: step C - transport ABI %d, flags 0x%x (vertex continuation %s), emitter %s"
void fake_log(const char *f, ...) __asm__("_mgl_log");
void fake_log(const char *f, ...)
{
    const char *p = f, *q = STEP_C_FMT;
    nlog++;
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
static int sys4(int n, int a, int b, int c, int d)
{
    int r;
    __asm__ volatile("int $0x80" : "=a"(r) : "a"(n), "b"(a), "c"(b), "d"(c), "S"(d) : "memory");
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

/* ---- the access tracer: the FIFO page PROT_NONE, each access logged and single-stepped ---- */
struct ksa {
    void *h;
    u32 flags;
    void *restorer;
    u32 mask[2];
};
extern void drv_restorer(void) __asm__("drv_restorer");
__asm__(".text\n.globl drv_restorer\ndrv_restorer:\n\tmovl $173, %eax\n\tint $0x80\n");
static u32 fifo[1024] __attribute__((aligned(4096)));
static volatile u32 tr_n, tr_on;
#define TR_MAX 4096
#define TR_WRITE 0
#define TR_READ 1
#define TR_ROOM 2               /* makeRoom: addr = *fifoPtr's offset in words, room = *fifoRoom */
#define TR_FORGET 3
static u32 tr_addr[TR_MAX], tr_kind[TR_MAX], tr_room[TR_MAX];
/* the instruction counter (a traced asm call): TF from the call on, every instruction trapped
 * and counted; tr_step_at[i] is the count at FIFO access i (the store-run check) */
static volatile u32 tr_steps, tr_open, tr_all;
static u32 tr_step_at[TR_MAX];
#define UC_ERR   ((20 + 52) / 4)  /* ucontext: uc_mcontext at 20; sigcontext err, eip, eflags */
#define UC_EIP   ((20 + 56) / 4)
#define UC_FLAGS ((20 + 64) / 4)
static void on_segv(int sig, u32 *info, u32 *uc)
{
    u32 a = info[3];
    (void)sig;
    if (!tr_on || a < (u32)fifo || a >= (u32)fifo + 4096) {
        os("CRASH sigsegv");
        okh("addr", a);
        okh("eip", uc[UC_EIP]);
        oc('\n');
        oflush();
        sys_exit(97);
    }
    if (tr_n < TR_MAX) {
        tr_addr[tr_n] = a;
        tr_kind[tr_n] = (uc[UC_ERR] & 2) ? TR_WRITE : TR_READ;
        tr_step_at[tr_n] = tr_steps;
    }
    tr_n++;
    sys3(125, (int)fifo, 4096, 3);
    tr_open = 1;
    uc[UC_FLAGS] |= 0x100u;                                 /* TF: one instruction */
}
static void on_trap(int sig, u32 *info, u32 *uc)
{
    (void)sig;
    (void)info;
    if (tr_open || !tr_all) {                               /* the access done: close again */
        sys3(125, (int)fifo, 4096, 0);
        tr_open = 0;
    }
    tr_steps++;                                             /* one instruction ran */
    if (tr_on && tr_all)
        uc[UC_FLAGS] |= 0x100u;
    else
        uc[UC_FLAGS] &= ~0x100u;
}
static volatile int cur_case = -1;
static void on_alarm(int sig, u32 *info, u32 *uc)
{
    (void)sig;
    (void)info;
    os("HANG");                                             /* a case ran for 20 s */
    okv("case", cur_case);
    okh("eip", uc[UC_EIP]);
    oc('\n');
    oflush();
    sys_exit(93);
}
static void tracer_init(void)
{
    struct ksa a;
    a.flags = 4u | 0x04000000u;                             /* SA_SIGINFO | SA_RESTORER */
    a.restorer = (void *)drv_restorer;
    a.mask[0] = a.mask[1] = 0;
    a.h = (void *)on_segv;
    if (sys4(174, 11, (int)&a, 0, 8) != 0)
        sys_exit(96);
    a.h = (void *)on_trap;
    if (sys4(174, 5, (int)&a, 0, 8) != 0)
        sys_exit(96);
    a.h = (void *)on_alarm;
    if (sys4(174, 14, (int)&a, 0, 8) != 0)
        sys_exit(96);
}

/* ---- the cases ---- */
#define DATA_WORDS (9 << 20)
static u32 data[DATA_WORDS];
static u8 win[64 * 84];
static u32 bufc[1024];
#define G 64                    /* guard words before dst */
#define HDR 50                  /* a record's words before its slots */
enum { C_PKTS, C_TRACED, C_TWORDS, C_CONT, C_CULLED, C_V, C_VOUT, C_VOOW, C_VXY, C_VR8, C_ZLO,
       C_ZHI, C_CLO, C_CHI, C_GUARD, C_KMAXLOW, C_LOG, C_NCOUNT };
static const char *cname[C_NCOUNT] = { "pkts", "traced", "traced_words", "cont", "culled",
    "verts", "v_out", "v_oow", "v_xy", "v_r8", "ooz_lo", "ooz_hi", "colour_lo", "colour_hi",
    "guard", "kmax_reduced", "logs" };
static u32 cnt[C_NCOUNT], cstop[3][4], ck[3][16], ckmax[3][16];
static int nbad;
static u32 case_k[65536];       /* vertices the C body (and so the asm) wrote, per case */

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
static void fill(u32 *b)
{
    int i;
    for (i = 0; i < 1024; i++)
        b[i] = 0xF1F00000u | (u32)i;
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
    os(" what=");
    os(what);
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
static void count_verts(const u32 *slots, int n, u32 r8tmus, u32 r8lim)
{
    int i, j;
    for (i = 0; i < n; i++) {
        const u32 *w = (const u32 *)(win + 84 * i);
        u32 oow = w[(16 + 32) / 4], x = w[16 / 4] & 0x7FFFFFFFu, y = w[20 / 4] & 0x7FFFFFFFu;
        u32 z = w[(16 + 24) / 4];
        cnt[C_V]++;
        for (j = 0; j < 4; j++) {
            i32 c = (i32)slots[12 * i + 7 + j];
            if (c <= 0)
                cnt[C_CLO]++;
            else if ((u32)c >= 0x437F0000u)
                cnt[C_CHI]++;
        }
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
            if ((r8tmus >> j & 1) && ((t[0] & 0x7FFFFFFFu) > r8lim || (t[1] & 0x7FFFFFFFu) > r8lim)) {
                cnt[C_VR8]++;
                break;
            }
        }
    }
}

/* a body that returns 0 at once: the instructions call_checked and the trace add to a call */
extern int null_body(struct run *r, u32 *dst, int kmax);
__asm__(".text\n.globl null_body\nnull_body:\n\txorl %eax, %eax\n\tret\n");

/* the store runs of a traced call. A run is FIFO writes each at most 8 instructions after the
 * one before it: the P54C's two write buffers take two, the third waits for the bus (7.56
 * clocks a word on .243, WP13). The drain spreads a record through the next vertex's work, so
 * every run but the last is at most 2 (emit_x87.S: words 2 and 3, and 6 and 7, sit a few
 * instructions apart); the last one is the records the exit stores back to back - at most
 * 3 records for independent triangles and a new strip or fan, 1 for a continued one (the
 * schedule emit_x87.S's header gives; a never-drained record would show here) */
static u32 sr_mid[2], sr_last[2][2], sr_calls;
static const char *store_runs(int N, int form, int was_cont)
{
    u32 i, run = 0, mid = 0, last, n = tr_n < TR_MAX ? tr_n : TR_MAX;
    u32 cap = (form != MGL_PKT_TRIS && was_cont ? 1u : 3u) * (u32)N;
    int l = N == 9, c = form != MGL_PKT_TRIS && was_cont;
    for (i = 0; i < n; i++) {
        if (i > 0 && tr_step_at[i] - tr_step_at[i - 1] <= 8) {
            run++;
        } else {
            if (run > mid)
                mid = run;
            run = 1;
        }
    }
    last = n ? run : 0;
    sr_calls++;
    if (mid > sr_mid[l])
        sr_mid[l] = mid;
    if (last > sr_last[l][c])
        sr_last[l][c] = last;
    if (mid > 2)
        return "store-run-inside";
    if (last > cap)
        return "store-run-at-exit";
    return 0;
}

/* one asm call, traced or not: returns k; *why set on a fault of the call itself. A traced call
 * runs single-stepped from the call on: each FIFO access logged, each instruction counted
 * (last_steps) */
static u32 last_steps;
static void tf_on(void)
{
    __asm__ volatile("pushfl\n\torl $0x100, (%%esp)\n\tpopfl" ::: "memory", "cc");
}
static int call_asm(struct run *ra, int N, int kmax, int traced, const char **why)
{
    int ka, i, was_cont = ra->cont, form = ra->form;
    u16 tag;
    fill(fifo);
    setcw(0x007F);
    if (traced) {
        tr_n = 0;
        tr_steps = 0;
        tr_open = 0;
        tr_all = 1;
        tr_on = 1;
        sys3(125, (int)fifo, 4096, 0);
        tf_on();
    }
    ka = call_checked(N == 7 ? (void *)body_7 : (void *)body_9, ra, fifo + G, kmax);
    if (traced) {
        tr_on = 0;
        tr_all = 0;
        last_steps = tr_steps;
        sys3(125, (int)fifo, 4096, 3);
    }
    tag = tagword();
    *why = 0;
    if (!regs_ok())
        *why = "registers";
    else if (getcw() != 0x007F)
        *why = "control-word";
    else if (tag != 0xFFFF)
        *why = "x87-stack";
    else if (ka > (kmax > 0 ? kmax : 0))
        *why = "k-over-kmax";
    else if (traced) {
        u32 want = ka > 0 ? (u32)ka * (u32)N : 0;
        cnt[C_TRACED]++;
        cnt[C_TWORDS] += tr_n;
        if (tr_n != want)
            *why = "trace-count";
        for (i = 0; i < (int)tr_n && i < TR_MAX && !*why; i++) {
            if (tr_kind[i] != TR_WRITE)
                *why = "trace-read";
            else if (tr_addr[i] != (u32)(fifo + G + i))
                *why = "trace-order";
        }
        if (!*why)
            *why = store_runs(N, form, was_cont);
    }
    setcw(0x007F);
    return ka;
}

/* ---- mgl_emit_pkt, whole: attach, sync and one batch, with the shim's transport ---- */
#define EB 16                           /* the emit runs' FIFO starts at fifo + EB */
#define X87NAME "x87 for the 7- and 9-word layouts, c for the rest"
static const char *const envs[6] = { 0, "c", "asm", "C", "x87", "ASM" };
static u32 fifo_c[1024];                /* the MGLX_EMIT=c run's FIFO */
static u32 ev_rooms, ev_forgets;
static void on_event(int kind, u32 ptrw, i32 room)
{
    if (kind == 1)
        ev_rooms++;
    else
        ev_forgets++;
    if (!tr_on)
        return;
    if (tr_n < TR_MAX) {
        tr_kind[tr_n] = kind == 1 ? TR_ROOM : TR_FORGET;
        tr_addr[tr_n] = ptrw;
        tr_room[tr_n] = (u32)room;
    }
    tr_n++;
}
struct eres {
    u32 out[8];                         /* done, words, room, pkts, verts, culled, refused, tp */
    u32 n7, n9, nxf, rooms, forgets;
    int emitter;                        /* 1 X87NAME, 2 "c (MGLX_EMIT=c)", 3 another, 0 none */
};
static u32 ecnt[16];
enum { E_CASES, E_ASM7, E_ASM9, E_C, E_REFUSED, E_TRACED, E_ROOMS, E_PKTS, E_FORGETS, E_CULLED,
       E_VALIDATED, E_HDRFIRST, E_NCOUNT };
static const char *ename[E_NCOUNT] = { "cases", "asm7", "asm9", "c", "refused", "traced",
    "makerooms", "pkts", "forgets", "culled", "validated", "hdrfirst" };
static int ebad;

/* the traced run: every FIFO access and transport call, in order, against the rule - no read;
 * packets back to back from the start, each written word by word in order and then its header
 * (with MGLX_HDRFIRST=1, hf: its header first, then its words in order, as many as the header's
 * k counts); every write inside the room makeRoom (or the start) gave; forget() only after the
 * last packet; *fifoPtr and *fifoRoom where the packets leave them */
static const char *emit_trace(u32 room0, u32 N, const struct eres *e, int hf)
{
    u32 a = 0, next = 1, open = 0, end = room0, i, forgot = 0;    /* end: bytes from the start */
    u32 left = 0;                       /* hf: the words the open packet's header still counts */
    if (tr_n > TR_MAX)
        return "trace-overflow";
    for (i = 0; i < tr_n; i++) {
        u32 off;
        if (tr_kind[i] == TR_READ)
            return "fifo-read";
        if (tr_kind[i] == TR_ROOM) {
            if (open)
                return "makeroom-inside-a-packet";
            end = tr_addr[i] * 4 + tr_room[i];
            continue;
        }
        if (tr_kind[i] == TR_FORGET) {
            if (open)
                return "forget-inside-a-packet";
            forgot++;
            continue;
        }
        if (tr_addr[i] < (u32)(fifo + EB) || (tr_addr[i] - (u32)(fifo + EB)) & 3)
            return "write-before-the-fifo";
        off = (tr_addr[i] - (u32)(fifo + EB)) / 4;
        if (forgot)
            return "write-after-forget";
        if (off * 4 + 4 > end)
            return "write-past-the-room";
        if (hf) {
            if (!open) {
                if (off != a)
                    return "words-before-their-header";
                left = ((fifo[EB + a] >> 6) & 15u) * N;
                if (!left)
                    return "packet-size";
                next = a + 1;
                open = 1;
                continue;
            }
            if (off != next)
                return off == a ? "header-written-twice" : "write-order";
            next++;
            if (--left == 0) {
                a = next;
                open = 0;
            }
            continue;
        }
        if (off == a) {
            if (!open)
                return "header-before-its-words";
            if ((next - a - 1) % N)
                return "packet-size";
            a = next;
            next = a + 1;
            open = 0;
            continue;
        }
        if (off != next)
            return "write-order";
        next++;
        open = 1;
    }
    if (open)
        return "packet-without-header";
    if (a != e->out[1])
        return "fifoPtr";
    if (a * 4 + e->out[2] != end)
        return "fifoRoom";
    return 0;
}
static const char *emit_run(const u32 *h, const u32 *xf, const u32 *sl, int env, int traced,
                            u32 *buf, struct eres *e)
{
    const char *why = 0;
    u16 tag;
    int i;
    for (i = 0; i < 1024; i++)
        buf[i] = 0xF1F00000u | (u32)i;
    env_emit = envs[env];
    n7 = n9 = nxf = ev_rooms = ev_forgets = 0;
    last_emitter = 0;
    for (i = 0; i < 8; i++)
        e->out[i] = 0xDEADBEEFu;
    setcw(0x007F);
    if (traced) {
        tr_n = 0;
        tr_on = 1;
        sys3(125, (int)fifo, 4096, 0);
    }
    call_checked((void *)shim_batch, h, xf, sl, buf + EB, (void *)on_event, e->out);
    if (traced) {
        sys3(125, (int)fifo, 4096, 3);
        tr_on = 0;
    }
    tag = tagword();
    e->n7 = n7;
    e->n9 = n9;
    e->nxf = nxf;
    e->rooms = ev_rooms;
    e->forgets = ev_forgets;
    e->emitter = !last_emitter ? 0 : streq(last_emitter, X87NAME) ? 1
                 : streq(last_emitter, "c (MGLX_EMIT=c)") ? 2 : 3;
    if (!regs_ok())
        why = "registers";
    else if (getcw() != 0x007F)
        why = "control-word";
    else if (tag != 0xFFFF)
        why = "x87-stack";
    else if (e->out[1] > 1024 - EB)
        why = "words";
    else {
        for (i = 0; i < 1024 && !why; i++)
            if ((i < EB || i >= EB + (int)e->out[1]) && buf[i] != (0xF1F00000u | (u32)i))
                why = "outside-the-packets";
    }
    if (!why && traced) {
        ecnt[E_TRACED]++;
        why = emit_trace(h[8], h[13] / 4, e, h[14] != 0);
    }
    setcw(0x007F);
    return why;
}
static void ebad_line(int ci, const char *what, const struct eres *a, const struct eres *c)
{
    if (++ebad > 12)
        return;
    os("EMISMATCH");
    okv("case", ci);
    os(" what=");
    os(what);
    okv("done", (int)a->out[0]);
    okv("words", (int)a->out[1]);
    okv("n7", (int)a->n7);
    okv("n9", (int)a->n9);
    okv("nxf", (int)a->nxf);
    okv("emitter", a->emitter);
    if (c) {
        okv("c_done", (int)c->out[0]);
        okv("c_words", (int)c->out[1]);
        okv("c_nxf", (int)c->nxf);
        okv("c_emitter", c->emitter);
    }
    oc('\n');
    oflush();
}
/* one emit case: its MGLX_EMIT, then MGLX_EMIT=c; the same packets, the body the rule names */
static void emit_case(int ci, const u32 *h, const u32 *xf, const u32 *sl)
{
    struct eres a, c;
    const char *why;
    i32 expect = (i32)h[1];
    int env = (int)h[12], i, traced = (h[0] & 1) != 0, forced_c = env == 1 || env == 3;
    ecnt[E_CASES]++;
    why = emit_run(h, xf, sl, env, traced, fifo, &a);
    if (why) {
        ebad_line(ci, why, &a, 0);
        return;
    }
    why = emit_run(h, xf, sl, 1, 0, fifo_c, &c);
    if (why) {
        ebad_line(ci, why, &a, &c);
        return;
    }
    if (a.emitter != (forced_c ? 2 : 1))
        why = "emitter-named";
    else if (c.emitter != 2)
        why = "c-emitter-named";
    else if (expect == -1 && (a.out[0] || a.out[1] || a.out[6] != 1 || a.n7 || a.n9 || a.nxf))
        why = "not-refused";
    else if (expect == 0 && (a.n7 || a.n9 || a.nxf != 1))
        why = "not-the-c-body";
    else if (expect == 7 && (!a.n7 || a.n9 || a.nxf))
        why = "not-the-7-word-asm";
    else if (expect == 9 && (!a.n9 || a.n7 || a.nxf))
        why = "not-the-9-word-asm";
    else if (c.n7 || c.n9 || c.nxf != (expect == -1 ? 0u : 1u))
        why = "MGLX_EMIT=c-ran-the-asm";
    else {
        for (i = 0; i < 8 && !why; i++)
            if (a.out[i] != c.out[i])
                why = "result-differs-from-MGLX_EMIT=c";
        if (!why && (a.rooms != c.rooms || a.forgets != c.forgets))
            why = "transport-calls-differ";
        for (i = EB; i < EB + (int)a.out[1] && !why; i++)
            if (fifo[i] != fifo_c[i]) {
                why = "fifo-differs-from-MGLX_EMIT=c";
                if (ebad < 12) {
                    os("EWORDDIFF");
                    okv("case", ci);
                    okv("word", i - EB);
                    okh("asm", fifo[i]);
                    okh("c", fifo_c[i]);
                    oc('\n');
                }
            }
    }
    if (why) {
        ebad_line(ci, why, &a, &c);
        return;
    }
    ecnt[expect == 7 ? E_ASM7 : expect == 9 ? E_ASM9 : expect == 0 ? E_C : E_REFUSED]++;
    ecnt[E_ROOMS] += a.rooms;
    ecnt[E_FORGETS] += a.forgets;
    ecnt[E_PKTS] += a.out[3];
    ecnt[E_CULLED] += a.out[5];
    if (h[11])
        ecnt[E_VALIDATED]++;
    if (h[14] && (h[0] & 1) && a.out[3])
        ecnt[E_HDRFIRST]++;             /* traced, with packets, header first */
}

void _start(void)
{
    int fd, nw = 0, r, ci = 0;
    u32 at = 0;

    tracer_init();
    setcw(0x007F);
    {
        u32 np = 0, pk;
        struct run nr;
        tr_n = 0;                       /* the trace's own cost: a body of two instructions */
        tr_steps = 0;
        tr_open = 0;
        tr_all = 1;
        tr_on = 1;
        tf_on();
        call_checked((void *)null_body, &nr, fifo + G, 1);
        tr_on = 0;
        tr_all = 0;
        os("WRAP");
        okv("steps", (int)tr_steps);
        okv("body", 2);
        oc('\n');
        pk = shim_prepkey(&np);         /* the prepared block's key (emit_pkt.c) */
        os("PREPKEY");
        okv("probes", (int)np);
        okv("bad", (int)pk);
        oc('\n');
    }
    fd = sys3(5, (int)"x87e_cases.bin", 0, 0);
    if (fd < 0)
        sys_exit(95);
    while ((r = sys3(3, fd, (int)((u8 *)data + nw), DATA_WORDS * 4 - nw)) > 0)
        nw += r;
    sys3(6, fd, 0, 0);
    nw /= 4;
    setcw(0x007F);
    while (at + HDR <= (u32)nw) {
        const u32 *h = data + at;
        u32 flags = h[0] & 0xFFu, seed = h[13];
        u32 probe = h[16] >> 24;        /* src byte 11 (a body reads 9): 1 a colour group's */
        int N = (int)h[1], n = (int)h[4], pk = 0, guard = (flags & 2) != 0;
        int traced = (flags & 1) != 0;
        const u32 *xf = h + 17, *slots = h + HDR;
        u8 src[12];
        struct run r0, rc, ra;
        int i;

        if ((h[0] & 0xFFFFFF00u) != 0x58374500u) {
            os("BADFILE");
            okv("case", ci);
            oc('\n');
            oflush();
            sys_exit(94);
        }
        for (i = 0; i < 9; i++)
            src[i] = (u8)(h[14 + i / 4] >> (8 * (i & 3)));
        r0.xf = xf;
        r0.s = slots;
        r0.win = 0;
        r0.n = n;
        r0.form = (i32)h[3];
        r0.words = (i32)h[2];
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
        cur_case = ci;
        sys3(27, 20, 0, 0);                                 /* alarm(20): the watchdog */
        if (!(flags & 32)) {            /* the batch's prepared state, as mgl_emit_pkt makes it */
            setcw(0x007F);
            prep_build(prep_block, &r0);
            setcw(0x007F);
        }

        if (flags & 32) {               /* a whole mgl_emit_pkt case */
            emit_case(ci, h, xf, slots);
            ci++;
            continue;
        }

        if (probe == 2) {               /* a setup probe: the batch ends at once (tri = ntri) */
            const char *why;
            int ka;
            ra = r0;
            ka = call_asm(&ra, N, MGL_PKT_KMAX, 1, &why);
            if (!why && (ka != 0 || ra.stop != MGL_PKT_END))
                why = "setup-probe-result";
            if (!why && tr_n != 0)
                why = "setup-probe-touched";
            if (why)
                bad(ci, 0, why, MGL_PKT_KMAX, &r0, 0, 0, &ra, ka);
            os("SETUP");
            okv("case", ci);
            okv("n", N);
            okv("form", r0.form);
            okv("cont", r0.cont);
            okv("kind", (int)xf[16]);
            okv("steps", (int)last_steps);
            oc('\n');
            ci++;
            continue;
        }

        if (guard) {                    /* outside the contract: refused, nothing touched */
            const char *why;
            int kmax = (i32)seed, ka;
            ra = r0;
            ka = call_asm(&ra, N, kmax, 1, &why);
            cnt[C_GUARD]++;
            if (!why && (ka != 0 || ra.stop != MGL_PKT_STOP))
                why = "guard-result";
            if (!why) {
                struct run t = ra;
                t.stop = r0.stop;
                if (cursor_differs(&t, &r0) || fixed_differs(&t, &r0))
                    why = "guard-fields";
            }
            if (!why && tr_n != 0)
                why = "guard-touched";
            if (why)
                bad(ci, 0, why, kmax, &r0, 0, 0, &ra, ka);
            ci++;
            continue;
        }

        for (i = 0; i < 64 * 84 / 4; i++)
            ((u32 *)win)[i] = 0xFFA5A5A5u;
        setcw(0x007F);
        xform(xf, slots, n, win);
        count_verts(slots, n, r0.r8tmus, r0.r8lim);
        for (;;) {
            int kmax = kmax_of(&r0), kc, ka, f = r0.form;
            const char *why = 0;
            u16 tag;
            if (kmax <= 0)
                break;
            if (seed) {
                seed = seed * 1103515245u + 12345u;
                if ((seed >> 16) & 1) {
                    int lo = f == MGL_PKT_TRIS ? 3 : r0.cont ? 1 : 3;
                    int k2 = lo + (int)((seed >> 17) % (u32)(kmax - lo + 1));
                    if (f == MGL_PKT_TRIS)
                        k2 -= k2 % 3;
                    if (k2 < kmax)
                        cnt[C_KMAXLOW]++;
                    kmax = k2;
                }
            }
            cnt[C_PKTS]++;
            if (r0.cont)
                cnt[C_CONT]++;
            ckmax[f][kmax]++;
            rc = r0;
            rc.win = win;
            fill(bufc);
            setcw(0x007F);
            kc = call_checked((void *)body_c, &rc, bufc + G, kmax);
            tag = tagword();
            if (!regs_ok() || getcw() != 0x007F || tag != 0xFFFF) {
                bad(ci, pk, "c-body-abi", kmax, &r0, &rc, kc, &rc, kc);
                break;
            }
            setcw(0x007F);
            ra = r0;
            ka = call_asm(&ra, N, kmax, traced, &why);
            if (probe == 1 && traced) {     /* a colour group's call: its instructions */
                os("ICOUNT");
                okv("case", ci);
                okv("pkt", pk);
                okv("k", ka);
                okv("steps", (int)last_steps);
                oc('\n');
            }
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
                    if (fifo[i] != bufc[i])
                        break;
                if (i < 1024) {
                    why = "words";
                    if (nbad < 12) {
                        os("WORDDIFF");
                        okv("case", ci);
                        okv("pkt", pk);
                        okv("word", i - G);
                        okh("c", bufc[i]);
                        okh("asm", fifo[i]);
                        oc('\n');
                    }
                }
            }
            if (why) {
                bad(ci, pk, why, kmax, &r0, &rc, kc, &ra, ka);
                break;
            }
            cstop[f][rc.stop]++;
            ck[f][kc]++;
            if (ci < 65536)
                case_k[ci] += (u32)kc;
            cnt[C_CULLED] += rc.culled - r0.culled;
            r0 = rc;
            r0.win = 0;
            pk++;
            if (rc.stop != MGL_PKT_FULL && rc.stop != MGL_PKT_NEXT)
                break;
        }
        ci++;
    }
    sys3(27, 0, 0, 0);
    cnt[C_LOG] = (u32)nlog;
    os("CASES");
    okv("n", ci);
    okv("bad", nbad);
    oc('\n');
    os("COUNT");
    for (r = 0; r < C_NCOUNT; r++)
        okv(cname[r], (int)cnt[r]);
    oc('\n');
    os("STORERUN");
    okv("calls", (int)sr_calls);
    okv("inside7", (int)sr_mid[0]);
    okv("inside9", (int)sr_mid[1]);
    okv("exit7", (int)sr_last[0][0]);
    okv("exit9", (int)sr_last[1][0]);
    okv("exit7cont", (int)sr_last[0][1]);
    okv("exit9cont", (int)sr_last[1][1]);
    oc('\n');
    for (r = 0; r < 3; r++) {
        int j;
        os("FORM");
        okv("form", r);
        for (j = 0; j < 4; j++)
            okv(j == 0 ? "full" : j == 1 ? "end" : j == 2 ? "next" : "stop", (int)cstop[r][j]);
        os(" k=");
        for (j = 0; j < 16; j++) {
            odec((int)ck[r][j]);
            oc(j == 15 ? ' ' : ',');
        }
        os("kmax=");
        for (j = 0; j < 16; j++) {
            odec((int)ckmax[r][j]);
            oc(j == 15 ? '\n' : ',');
        }
    }
    os("EMIT");
    okv("bad", ebad);
    for (r = 0; r < E_NCOUNT; r++)
        okv(ename[r], (int)ecnt[r]);
    oc('\n');
    os("KS ");
    for (r = 0; r < ci && r < 65536; r++) {
        odec((int)case_k[r]);
        oc(r + 1 == ci ? '\n' : ',');
    }
    os("END\n");
    oflush();
    sys_exit(0);
}
"""


SHIM_C = r"""/* x87e_shim.c - written by tests/python/test_minigl_x87_emit.py: mgl_emit_pkt's whole path
 * (mgl_pkt_attach, mgl_pkt_sync, one batch, mgl_pkt_detach) for the 32-bit driver, with Glide's
 * side of the transport played here over the driver's memory FIFO. Compiled by mingw with the
 * DLL's flags, as emit_pkt.c is. */
#include "mgl.h"
#include "mgl_pkt.h"

typedef void (*ShimEvent)(int kind, FxU32 ptr_words, FxI32 room);

static MglCtx sh_ctx;
static FxV2XTransport sh_tp;
static FxU32 *sh_ptr, *sh_base;
static FxI32 sh_room, sh_vb;
static FxU32 sh_pm, sh_hdr, sh_serial = 0x5E1A10u;
static ShimEvent sh_ev;

/* makeRoom makes the room in place (the driver's FIFO holds any batch): no wrap */
static void MGL_GRAPI sh_makeroom(FxI32 bytes)
{
    if (sh_room < bytes)
        sh_room = bytes;
    sh_ev(1, (FxU32)(sh_ptr - sh_base), sh_room);
}
static void MGL_GRAPI sh_forget(void)
{
    sh_ev(2, (FxU32)(sh_ptr - sh_base), sh_room);
}
static const FxV2XTransport *MGL_GRAPI sh_get(FxU32 abi)
{
    return abi == FXV2X_ABI ? &sh_tp : 0;
}
void *shim_getter(void)
{
    return (void *)sh_get;
}

/* pk_prep_for (emit_pkt.c), driven directly: the prepared block is made again when one
 * input it was made from changes - mgl_fold's serial, a texture scale, the TMU map, the
 * layout's words or a source, the R8 limit or its TMUs, the context, an attach or a detach -
 * and kept while nothing does; MGLX_VALIDATE=1 finds a kept block that went stale. A made
 * block is marked (words 0x5EED) so that a kept one shows. Returns a bit per failed probe */
void pk_prep_for(const MglCtx *c, const MglPktRun *r);
typedef FxU32 __attribute__((__may_alias__)) ShWord;
static int sh_made(void)
{
    int made = mgl_pkt_prep.words != 0x5EED;
    mgl_pkt_prep.words = 0x5EED;
    return made;
}
FxU32 shim_prepkey(FxU32 *nprobes)
{
    static MglCtx c2;
    volatile FxU32 *c2w = (volatile FxU32 *)&c2;
    static FxU8 src[12] = {MGL_PKT_SRC_X, MGL_PKT_SRC_Y, MGL_PKT_SRC_ARGB, MGL_PKT_SRC_OOZ,
                           MGL_PKT_SRC_OOW, MGL_PKT_SRC_SOW0, MGL_PKT_SRC_TOW0,
                           MGL_PKT_SRC_SOW1, MGL_PKT_SRC_TOW1};
    volatile FxU32 *cw = (volatile FxU32 *)&sh_ctx;
    FxU32 bad = 0, m0;
    ShWord *ts = (ShWord *)sh_ctx.xf.ts;
    MglPktRun r;
    unsigned i;
    int bit = 0;
#define SH_EXPECT(made) do { if (sh_made() != (made)) bad |= 1u << bit; bit++; } while (0)

    for (i = 0; i < sizeof sh_ctx / 4; i++)
        cw[i] = 0;
    for (i = 0; i < 16; i++)
        sh_ctx.xf.m[i] = (i % 5) ? 0.0f : 1.0f;
    sh_ctx.xf.kind = MGL_XF_PERSP;
    sh_ctx.xf.wnear = 1.0f;
    sh_ctx.xf.wfar = 1000.0f;
    sh_ctx.xf.px1 = 640.0f;
    sh_ctx.xf.py1 = 480.0f;
    sh_ctx.xf.ts[0][0] = sh_ctx.xf.ts[0][1] = 256.0f;
    sh_ctx.xf.ts[1][0] = sh_ctx.xf.ts[1][1] = 128.0f;
    sh_ctx.xf.tmu[0] = 0;
    sh_ctx.xf.tmu[1] = 1;
    for (i = 0; i < sizeof c2 / 4; i++)
        c2w[i] = cw[i];
    r.xf = &sh_ctx.xf;
    r.words = MGL_PKT_ASM_9;
    r.src = src;
    r.r8lim = MGL_PKT_R8_LIM;
    r.r8tmus = 3;
    mgl_sw.validate = 0;
    mgl_pkt_detach(&sh_ctx);
    mgl_pkt_prep.words = 0x5EED;
    pk_prep_for(&sh_ctx, &r);
    SH_EXPECT(1);                           /* 0: the first */
    pk_prep_for(&sh_ctx, &r);
    SH_EXPECT(0);                           /* 1: nothing changed: kept */
    sh_ctx.xf_serial++;                     /* mgl_fold ran */
    pk_prep_for(&sh_ctx, &r);
    SH_EXPECT(1);                           /* 2 */
    pk_prep_for(&sh_ctx, &r);
    SH_EXPECT(0);                           /* 3 */
    for (i = 0; i < 4; i++) {               /* 4-11: each texture scale, alone */
        ts[i] ^= 0x10000u;
        pk_prep_for(&sh_ctx, &r);
        SH_EXPECT(1);
        pk_prep_for(&sh_ctx, &r);
        SH_EXPECT(0);
    }
    sh_ctx.xf.tmu[0] = 1;                   /* 12: the TMU map */
    sh_ctx.xf.tmu[1] = 0;
    pk_prep_for(&sh_ctx, &r);
    SH_EXPECT(1);
    sh_ctx.xf.tmu[1] = -1;                  /* 13: unit 1 off */
    pk_prep_for(&sh_ctx, &r);
    SH_EXPECT(1);
    sh_ctx.xf.tmu[0] = 0;
    sh_ctx.xf.tmu[1] = 1;
    pk_prep_for(&sh_ctx, &r);
    SH_EXPECT(1);                           /* 14 */
    r.words = MGL_PKT_ASM_7;                /* 15: the layout's words */
    pk_prep_for(&sh_ctx, &r);
    SH_EXPECT(1);
    src[2] = MGL_PKT_SRC_PRGB;              /* 16: the colour source */
    pk_prep_for(&sh_ctx, &r);
    SH_EXPECT(1);
    src[0] = MGL_PKT_SRC_Y;                 /* 17: a source in the first word */
    pk_prep_for(&sh_ctx, &r);
    SH_EXPECT(1);
    src[0] = MGL_PKT_SRC_X;
    pk_prep_for(&sh_ctx, &r);
    SH_EXPECT(1);                           /* 18 */
    r.words = MGL_PKT_ASM_9;
    pk_prep_for(&sh_ctx, &r);
    SH_EXPECT(1);                           /* 19 */
    src[8] = MGL_PKT_SRC_SOW1;              /* 20: the ninth word's source */
    pk_prep_for(&sh_ctx, &r);
    SH_EXPECT(1);
    src[8] = MGL_PKT_SRC_TOW1;
    pk_prep_for(&sh_ctx, &r);
    SH_EXPECT(1);                           /* 21 */
    r.r8lim = 0x45000000u;                  /* 22: the R8 limit */
    pk_prep_for(&sh_ctx, &r);
    SH_EXPECT(1);
    r.r8tmus = 1;                           /* 23: the TMUs it checks */
    pk_prep_for(&sh_ctx, &r);
    SH_EXPECT(1);
    pk_prep_for(&c2, &r);                   /* 24: another context, the same values */
    SH_EXPECT(1);
    pk_prep_for(&c2, &r);
    SH_EXPECT(0);                           /* 25 */
    mgl_pkt_detach(&c2);                    /* 26: a detach */
    pk_prep_for(&c2, &r);
    SH_EXPECT(1);
    mgl_sw.transport = 0;                   /* 27: an attach (it finds no transport) */
    mgl_pkt_attach(&c2);
    pk_prep_for(&c2, &r);
    SH_EXPECT(1);
    /* 28-30: a kept block gone stale (its matrix changed under an unchanged key): kept as it
       is without MGLX_VALIDATE, made again with it */
    m0 = ((ShWord *)mgl_pkt_prep.m)[0];
    pk_prep_for(&c2, &r);
    SH_EXPECT(0);
    mgl_pkt_prep.words = MGL_PKT_ASM_9;
    ((ShWord *)mgl_pkt_prep.m)[0] = m0 ^ 1u;
    pk_prep_for(&c2, &r);
    if (((ShWord *)mgl_pkt_prep.m)[0] != (m0 ^ 1u))
        bad |= 1u << bit;
    bit++;
    mgl_sw.validate = 1;
    pk_prep_for(&c2, &r);
    if (((ShWord *)mgl_pkt_prep.m)[0] != m0)
        bad |= 1u << bit;
    bit++;
    mgl_sw.validate = 0;
    mgl_pkt_detach(&c2);
    mgl_pkt_detach(&sh_ctx);
#undef SH_EXPECT
    *nprobes = (FxU32)bit;
    return bad;
}

/* h: the case's header words (the driver documents them), xf: MglXf's 33 words, s: the
 * slots; out: done, words written, room left, and the stats' pkts, pkt_verts, culled and
 * pkt_refused deltas, and whether the transport was still attached after the batch */
int shim_batch(const FxU32 *h, const FxU32 *xf, const MglSlot *s, FxU32 *fifo, ShimEvent ev,
               FxU32 *out)
{
    volatile FxU32 *cw = (volatile FxU32 *)&sh_ctx;
    FxU32 *dx = (FxU32 *)&sh_ctx.xf;
    FxU32 st[4];
    unsigned i;
    int done, tp_after;

    for (i = 0; i < sizeof sh_ctx / 4; i++)
        cw[i] = 0;
    for (i = 0; i < sizeof sh_ctx.xf / 4; i++)
        dx[i] = xf[i];
    sh_ev = ev;
    sh_base = sh_ptr = fifo;
    sh_room = (FxI32)h[8];
    sh_pm = h[2];
    sh_hdr = MGL_PKT3_NOPINGPONG | sh_pm | MGL_PKT3_TYPE;
    sh_vb = (FxI32)h[13];
    sh_tp.abi = FXV2X_ABI;
    sh_tp.size = (FxU32)sizeof sh_tp;
    sh_tp.fifoPtr = &sh_ptr;
    sh_tp.fifoRoom = &sh_room;
    sh_tp.cullStripHdr = &sh_hdr;
    sh_tp.paramMask = &sh_pm;
    sh_tp.vertexBytes = &sh_vb;
    sh_tp.stateSerial = &sh_serial;
    sh_tp.flags = h[9];
    sh_tp.makeRoom = sh_makeroom;
    sh_tp.forget = sh_forget;
    mgl_sw.transport = 1;
    mgl_sw.validate = (int)h[11];
    mgl_sw.hdrfirst = (int)h[14];       /* MGLX_HDRFIRST: header first (an emulator's order) */
    sh_ctx.wg.open = 1;
    sh_ctx.wg.origin = (h[7] & 4) ? GR_ORIGIN_UPPER_LEFT : GR_ORIGIN_LOWER_LEFT;
    sh_ctx.gl.shade_model = h[10] ? GL_FLAT : GL_SMOOTH;
    sh_ctx.gl.cull_face = (h[7] & 2) ? GL_FRONT : GL_BACK;
    sh_ctx.gl.front_face = (h[7] & 1) ? GL_CW : GL_CCW;
    if (h[6]) {
        sh_ctx.gl.enables |= MGL_EN_CULL_FACE;
        sh_ctx.em.cull = MGL_CULL_SW;
    }
    sh_ctx.vx.odd = (int)h[5];
    st[0] = mgl_stats.pkts;
    st[1] = mgl_stats.pkt_verts;
    st[2] = mgl_stats.culled;
    st[3] = mgl_stats.pkt_refused;
    mgl_pkt_attach(&sh_ctx);
    mgl_pkt_sync(&sh_ctx);
    done = mgl_emit_pkt(&sh_ctx, (int)h[3], s, (int)h[4]);
    tp_after = sh_ctx.em.tp != 0;
    mgl_pkt_detach(&sh_ctx);
    out[0] = (FxU32)done;
    out[1] = (FxU32)(sh_ptr - fifo);
    out[2] = (FxU32)sh_room;
    out[3] = mgl_stats.pkts - st[0];
    out[4] = mgl_stats.pkt_verts - st[1];
    out[5] = mgl_stats.culled - st[2];
    out[6] = mgl_stats.pkt_refused - st[3];
    out[7] = (FxU32)tp_after;
    return done;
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


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    """emit_pkt.c (MGL_EMIT_X87=1), xform.c and emit_x87.S, built by mingw with the DLL's flags"""
    if MINGW is None or MNM is None or MOBJDUMP is None:
        pytest.skip("i686-w64-mingw32 gcc/nm/objdump absent - emit_x87.S was NOT built or run")
    if not (SRC / "emit_x87.S").is_file():
        pytest.skip("voodoo-cleanroom/minigl/src/emit_x87.S is absent - nothing to test")
    d = tmp_path_factory.mktemp("x87e")
    flags = _dll_cflags()
    (d / "x87e_layout.c").write_text(LAYOUT_CHECK_C)
    r = _run([MINGW, *flags, "-I", SRC, "-fsyntax-only", d / "x87e_layout.c"])
    assert r.returncode == 0, "MglWin/MglXf/MglSlot moved - the driver's offsets: " + r.stderr
    (d / "x87e_shim.c").write_text(SHIM_C)
    objs = {}
    for name, extra, src in (("emit_pkt", ["-DMGL_EMIT_X87=1"], SRC / "emit_pkt.c"),
                             ("xform", [], SRC / "xform.c"),
                             ("emit_x87", ["-x", "assembler-with-cpp"], SRC / "emit_x87.S"),
                             ("shim", ["-fno-tree-loop-distribute-patterns"],
                              d / "x87e_shim.c")):
        o = d / f"{name}.obj"
        r = _run([MINGW, *flags, *extra, "-I", SRC, "-c", src, "-o", o])
        assert r.returncode == 0, r.stderr
        assert "warning" not in r.stderr, r.stderr
        objs[name] = o
    return d, objs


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
    0), change nothing when they show ELF's (all -4), fail on anything else (see
    tests/python/test_minigl_x87_xform.py, which found this the hard way)"""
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


# ---- the cases ------------------------------------------------------------------------------

def _w(x):
    """the float32 word nearest to x (Python float; overflow to infinity)"""
    try:
        return struct.unpack("<I", struct.pack("<f", x))[0]
    except OverflowError:
        return 0x7F800000 if x > 0 else 0xFF800000


def _step32(w, k):
    """the float32 word k ulps from w, through zero"""
    key = -(w & 0x7FFFFFFF) if w & 0x80000000 else w
    key += k
    return (0x80000000 | -key) if key < 0 else key


_HALF = Fraction(1, 2)
GEN_STATS = {"plane edges tried": 0, "plane edges": 0, "stored w' decides otherwise": 0}


def _r24(q):
    """q (a Fraction) rounded to a 24-bit significand, to nearest even, its exponent unbounded:
    an x87 register at PC24, where xform.c rounds each product and sum"""
    if q == 0:
        return Fraction(0)
    a = abs(q)
    e = a.numerator.bit_length() - a.denominator.bit_length()
    if Fraction(2) ** e > a:
        e -= 1
    scale = Fraction(2) ** (23 - e)
    n = a * scale
    f = n.numerator // n.denominator
    r = n - f
    if r > _HALF or (r == _HALF and f & 1):
        f += 1
    v = Fraction(f) / scale
    return v if q > 0 else -v


def _row(m, r, p):
    """xform.c's row r, ((m[r] x + m[r + 4] y) + m[r + 8] z) + m[r + 12], at PC24"""
    s = _r24(_r24(m[r] * p[0]) + _r24(m[r + 4] * p[1]))
    s = _r24(s + _r24(m[r + 8] * p[2]))
    return _r24(s + m[r + 12])


def _outside(i, k, c, w):
    """xform.c's outcode bit for side plane i (x low, x high, y low, y high) of factor k, from
    cx or cy and w' at PC24: the sign of c - k w (low) or k w - c (high)"""
    d = _r24(c - _r24(k * w)) if i in (0, 2) else _r24(_r24(k * w) - c)
    return d < 0


def _to_plane_edge(pw, mw, plw, rnd):
    """the vertex (its object x y z words) moved one float ulp at a time, along the object axis
    that moves it most across its nearest side plane, onto that plane's rounding edge: where
    xform.c's decision changes, or - preferred - where the decision with w' as the register
    holds it (xform.c's) and the one with w' as a float would hold it differ (a W row that
    makes w' a float denormal: its stored float has lost bits). Unchanged when the words hold
    no finite numbers or no edge is found within 16 ulps."""
    GEN_STATS["plane edges tried"] += 1
    try:
        m = [Fraction(_f32(w)) for w in mw]
        p = [Fraction(_f32(w)) for w in pw]
        xlo, xhi, ylo, yhi = (Fraction(_f32(w)) for w in plw)
    except (OverflowError, ValueError):                 # an infinity or a NaN
        return pw
    if xhi < xlo:                                       # xform.c orders them
        xlo, xhi = xhi, xlo
    if yhi < ylo:
        ylo, yhi = yhi, ylo
    planes = (xlo, xhi, ylo, yhi)
    fm, fp = [float(v) for v in m], [float(v) for v in p]
    cx = fm[0] * fp[0] + fm[4] * fp[1] + fm[8] * fp[2] + fm[12]
    cy = fm[1] * fp[0] + fm[5] * fp[1] + fm[9] * fp[2] + fm[13]
    cw = fm[3] * fp[0] + fm[7] * fp[1] + fm[11] * fp[2] + fm[15]
    fpl = [float(v) for v in planes]
    dist = [cx - fpl[0] * cw, fpl[1] * cw - cx, cy - fpl[2] * cw, fpl[3] * cw - cy]
    best = None
    for i in range(4):
        r = 0 if i < 2 else 1
        for j in range(3):
            g = fm[4 * j + r] - fpl[i] * fm[4 * j + 3]
            if i in (1, 3):
                g = -g
            u = abs(_f32(_step32(pw[j], 1)) - fp[j])
            if g == 0 or u == 0 or not math.isfinite(g * u):
                continue
            n = -dist[i] / (g * u)
            if abs(n) < 1 << 20 and (best is None or abs(n) < abs(best[2])):
                best = (i, j, n)
    if best is None:
        return pw
    i, j, n = best
    w0 = _step32(pw[j], round(n))

    def at(k):                      # (xform.c's decision, the one with w' stored as a float)
        q = list(p)
        q[j] = Fraction(_f32(_step32(w0, k)))
        c, w = _row(m, 0 if i < 2 else 1, q), _row(m, 3, q)
        a = _outside(i, planes[i], c, w)
        try:
            return a, _outside(i, planes[i], c, Fraction(_f32(_w(float(w)))))
        except (OverflowError, ValueError):
            return a, a

    ks = range(-16, 17)
    seen = [at(k) for k in ks]
    out = list(pw)
    differ = [k for k, (a, b) in zip(ks, seen) if a != b]
    if differ:
        GEN_STATS["plane edges"] += 1
        GEN_STATS["stored w' decides otherwise"] += 1
        out[j] = _step32(w0, rnd.choice(differ))
        return out
    for x in range(1, len(seen)):
        if seen[x][0] != seen[x - 1][0]:
            GEN_STATS["plane edges"] += 1
            out[j] = _step32(w0, ks[x] - rnd.randint(0, 1))
            return out
    return pw


SPECIALS = (0x00000000, 0x80000000, 0x00000001, 0x80000001, 0x007FFFFF, 0x00800000, 0x80800000,
            0x7F7FFFFF, 0xFF7FFFFF, 0x7F800000, 0xFF800000, 0x7FC00000, 0xFFC00000, 0x7FA00000,
            0x3F800000, 0xBF800000, 0x437F0000, 0x437EFFFF, 0x437F0001, 0x45000000, 0x44FFFFFF,
            0xC5000000, 0x45F00000, 0x45F00001, 0x3F000000, 0x477FFE80, 0x477FFF00, 0x37800000,
            0x377FFFFF, 0x4B000000, 0x47000000, 0x2F800000, 0x5F800000, 0x0DA24260, 0x7149F2CA,
            0x3EFFFFFF, 0x477FFE81)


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


def _scene(rnd, layout, band=False, kind=None, near=False):
    """one transform (MglXf words) and a function giving eye-space points mapped to object space;
    band: a perspective one whose W row makes w' a float denormal near the eye; kind: forced;
    near: a view near the eye (a small translation), so that points a few 2^-16 from it keep
    their bits in object space"""
    if band:
        kind = PERSP
    elif kind is None:
        kind = rnd.choices([PERSP, ORTHO, GENERIC, 3, -1], [58, 20, 14, 4, 4])[0]
    vw, vh = rnd.choice([(640, 480), (800, 600), (1024, 768), (512, 384), (320, 240),
                         (1600, 1200)])
    x0, y0 = rnd.choice([0, 0, 16, -8]), rnd.choice([0, 0, 24])
    flip = rnd.random() < 0.5
    near, far = rnd.uniform(1.0, 8.0), rnd.uniform(256.0, 8192.0)
    aspect = vw / vh
    tany = math.tan(math.radians(rnd.uniform(30, 100)) / 2)
    tanx = tany * aspect
    if kind == ORTHO:
        hw, hh = rnd.uniform(50, 2000), rnd.uniform(50, 2000)
        P = [[1 / hw, 0, 0, 0], [0, 1 / hh, 0, 0], [0, 0, -2 / (far - near), -(far + near) / (far - near)],
             [0, 0, 0, 1]]
    else:
        P = [[1 / tanx, 0, 0, 0], [0, 1 / tany, 0, 0],
             [0, 0, -(far + near) / (far - near), -2 * far * near / (far - near)], [0, 0, -1, 0]]
        if kind != PERSP:
            P = [[v + rnd.uniform(-0.02, 0.02) * (1 if v == 0 else v) for v in row] for row in P]
    scale_e = None
    if band:
        scale_e = rnd.choice([-120, -126, -127, -128, -140])
    elif rnd.random() < 0.12:               # cx, cw out of the float range, x = cx / cw not
        scale_e = rnd.choice([100, 120, 126, 127, 128, -100, -120, -126, -127, -128, -140])
    # w' a float denormal (below): a rotated view near the eye, so that w' keeps its 24 bits -
    # a translation of hundreds cancels in its sum, an unrotated W row has one bit - and its
    # stored float has lost some of them
    near_eye = near or band or (scale_e is not None and scale_e <= -120 and rnd.random() < 0.7)
    R = _rot(rnd) if near_eye or rnd.random() < 0.7 else [[1, 0, 0], [0, 1, 0], [0, 0, 1]]
    tr = [rnd.uniform(-2.0, 2.0) if near_eye else rnd.uniform(-500, 500) for _ in range(3)]
    MV = [R[0] + [tr[0]], R[1] + [tr[1]], R[2] + [tr[2]], [0, 0, 0, 1]]
    sy = -vh / 2 if flip else vh / 2
    V = [[vw / 2, 0, 0, x0 + vw / 2], [0, sy, 0, y0 + vh / 2], [0, 0, 32767.5, 32767.5], [0, 0, 0, 1]]
    M = _mat_mul(V, _mat_mul(P, MV))
    m = [M[row][col] for col in range(4) for row in range(4)]       # column-major
    scaled = scale_e is not None
    if scaled:
        m = [v * 2.0 ** scale_e for v in m]
    mw = [_w(v) for v in m]
    if kind == ORTHO:                       # row 3 is not read: junk there
        for i in (3, 7, 11, 15):
            mw[i] = rnd.choice([rnd.getrandbits(32), 0x7FC00000, _w(rnd.uniform(-9, 9))])
    if rnd.random() < 0.05:
        for _ in range(rnd.randint(1, 2)):
            mw[rnd.randrange(16)] = rnd.choice(SPECIALS)
    guard = rnd.choice([0, 0, 16, 64, 512, 2048, 4096])
    px0, px1 = x0 - guard, x0 + vw + guard
    if flip:
        py0, py1 = y0 + vh + guard, y0 - guard
    else:
        py0, py1 = y0 - guard, y0 + vh + guard
    if rnd.random() < 0.3:
        px0, px1 = px1, px0                 # xform orders them
    pw = [_w(px0), _w(px1), _w(py0), _w(py1)]
    if rnd.random() < 0.03:
        pw[rnd.randrange(4)] = rnd.choice((0x7FC00000, 0xFFC00000, 0x7F800000))
    wnear, wfar = near, far
    farclip = rnd.random() < 0.5
    if rnd.random() < 0.08:
        wnear = rnd.choice([0.0, -1.0, -0.0])
    if scaled:
        wnear, farclip = 0.0, False
    za = zb = 0.0
    if kind != PERSP and rnd.random() < 0.85:
        ne, fe = sorted((rnd.uniform(0, 0.3), rnd.uniform(0.7, 1.0)))
        if rnd.random() < 0.3:
            ne, fe = fe, ne                 # gl_ztrick's reversed range: A < 0
        nz, fz = 65535 * ne, 65535 * fe
        za, zb = (fz - nz) / 2, (fz + nz) / 2
    zaw = _w(za)
    if kind != PERSP and rnd.random() < 0.05:
        zaw = rnd.choice((0x80000000, 0x00000001, 0x80000001))
    if layout == 9:
        tmu = rnd.choice([(0, 1), (0, 1), (1, 0)])
    else:
        tmu = rnd.choice([(0, 1), (1, 0), (0, -1), (0, -1), (-1, 0), (0, 0), (0, 5), (7, 0),
                          (0, 1)])
    ts = [rnd.choice([(256.0, 256.0), (64.0, 128.0), (1.0, 1.0), (1024.0, 512.0),
                      (rnd.uniform(0.5, 2048), rnd.uniform(0.5, 2048))]) for _ in range(2)]
    xf = mw + [kind & 0xFFFFFFFF, _w(wnear), _w(wfar)] + pw + [zaw, _w(zb)]
    xf += [_w(ts[0][0]), _w(ts[0][1]), _w(ts[1][0]), _w(ts[1][1])]
    xf += [_w(rnd.uniform(0, 4096)), 1 if farclip else 0, tmu[0] & 0xFFFFFFFF, tmu[1] & 0xFFFFFFFF]
    assert len(xf) == 33

    def to_obj(pe):
        q = [pe[i] - tr[i] for i in range(3)]
        return [sum(R[k][i] * q[k] for k in range(3)) for i in range(3)]

    def eye_point(inside, uv=None, ze=None):
        """a point inside the view volume (or anywhere around it); uv: its place across the
        view (-1..1) and ze its eye z, when the caller chooses them"""
        if ze is None:
            if inside:
                ze = -rnd.uniform(near * 1.2, far * 0.9) if kind != ORTHO else \
                    -rnd.uniform(near + 1, far - 1)
            elif rnd.random() < 0.95:
                ze = -rnd.uniform(near * 0.3, far * 1.3)
            else:
                ze = rnd.uniform(0, 50)
        if uv is None:
            span = 0.9 if inside else 1.6
            uv = (rnd.uniform(-span, span), rnd.uniform(-span, span))
        if kind == ORTHO:
            return [uv[0] * hw, uv[1] * hh, ze]
        return [-ze * uv[0] * tanx, -ze * uv[1] * tany, ze]

    def clip_point(a, b, w):
        """the eye point whose clip coordinates are (a w, b w, ., w) under P as built - GENERIC's
        perturbed rows included: across the view at a and b (-1..1) with w' = w"""
        A = [[P[r][0], P[r][1], P[r][2]] for r in (0, 1, 3)]
        y = [a * w - P[0][3], b * w - P[1][3], w - P[3][3]]

        def det(M):
            return (M[0][0] * (M[1][1] * M[2][2] - M[1][2] * M[2][1]) -
                    M[0][1] * (M[1][0] * M[2][2] - M[1][2] * M[2][0]) +
                    M[0][2] * (M[1][0] * M[2][1] - M[1][1] * M[2][0]))
        d = det(A)
        return [det([[y[r] if c == i else A[r][c] for c in range(3)] for r in range(3)]) / d
                for i in range(3)]

    eye_point.clip = clip_point

    def edge_point():
        """a point on one of the planes xform.c tests - a side plane, the W bounds, a depth
        plane, GENERIC's W floor - moved off it by a few ulps either way: where a different
        order of operations or a rounding of its own would first decide otherwise"""
        nudge = 1 + rnd.choice([-1, 1]) * rnd.choice([0.0, 2.0 ** -24, 2.0 ** -23, 2.0 ** -21,
                                                       2.0 ** -18, 2.0 ** -14])
        which = rnd.choice(["x", "x", "y", "y", "w", "z", "g"])
        ze = eye_point(True)[2]
        uv = [rnd.uniform(-0.9, 0.9), rnd.uniform(-0.9, 0.9)]
        edge_point.band = False
        if kind == PERSP and scale_e is not None and scale_e <= -120 and rnd.random() < 0.6:
            # w' a float denormal with 1 / w' finite: (2^-128, 2^-126) after the scaling. The
            # side planes take w' as the register holds it (xform.c), its stored float has
            # lost bits there, and a point on a plane's rounding edge is decided by those bits
            # (_slots moves it there: _to_plane_edge)
            ze = -(2.0 ** (-128 - scale_e)) * rnd.uniform(1.3, 3.0)
            which = rnd.choice(["x", "y"])
            edge_point.band = True
        if which == "x":
            uv[0] = (rnd.choice([px0, px1]) - x0 - vw / 2) / (vw / 2) * nudge
        elif which == "y":
            uv[1] = (rnd.choice([py0, py1]) - y0 - vh / 2) / sy * nudge
        elif which == "w" and kind != ORTHO:
            ze = -rnd.choice([max(wnear, 1e-3), wfar]) * nudge
        elif which == "z" and kind == ORTHO and zaw & 0x7FFFFFFF:
            zw = rnd.choice([zb - za, za + zb])                 # the window z of a depth plane
            zn = zw / 32767.5 - 1                               # its z_ndc
            ze = (zn + (far + near) / (far - near)) / (-2 / (far - near)) * nudge
        elif which == "g":
            ze = -(2.0 ** -16) * rnd.uniform(0.5, 2.5)
        return eye_point(True, tuple(uv), ze)

    edge_point.band = False
    edge_point.refine = lambda pw_: _to_plane_edge(pw_, mw, pw, rnd)
    mapped = {t for t in tmu if 0 <= t < 2}
    return xf, to_obj, eye_point, mapped, scaled, edge_point


def _colour(rnd):
    p = rnd.random()
    if p < 0.8:
        return _w(rnd.uniform(0.0, 255.0))
    if p < 0.93:
        return _w(float(rnd.randint(0, 255)))
    return rnd.choice(SPECIALS + (_w(-3.5), _w(255.5), _w(1000.0), _w(0.25), _w(254.999)))


def _texc(rnd, clean):
    p = rnd.random()
    if p < 0.86 or clean:
        return _w(rnd.uniform(-2.0, 2.0))
    if p < 0.96:
        return _w(rnd.uniform(-60.0, 60.0))
    return rnd.choice(SPECIALS)


def _batch(rnd, traced):
    """one random batch: the record's words"""
    N = rnd.choice([7, 9])
    xf, to_obj, eye_point, mapped, scaled, edge_point = _scene(rnd, N)
    form = rnd.choice([TRIS, STRIP, FAN])
    if form == TRIS:
        n = rnd.choice([3, 6, 9, 12, 15, 18, 24, 33, 47, 63, 64, rnd.randint(3, 64)])
    else:
        n = rnd.choice([3, 4, 5, 6, 8, 12, 16, 17, 18, 24, 33, 47, 63, 64, rnd.randint(3, 64),
                        rnd.randint(16, 64)])
    slots, coherent, clean = _slots(rnd, to_obj, eye_point, edge_point, form, n)
    colour = rnd.choice([S_ARGB, S_ARGB, S_PRGB, S_A])
    src = [S_X, S_Y, colour, S_OOZ, S_OOW, S_SOW0, S_TOW0] + ([S_SOW1, S_TOW1] if N == 9 else [])
    r8tmus = sum(1 << t for t in mapped)
    if rnd.random() < 0.1:
        r8tmus &= rnd.choice([0, 1, 2])
    r8lim = R8_LIM if rnd.random() < 0.9 else rnd.choice([0x45000000, 0x46000000, 0x7F800000, 0])
    swcull = 1 if rnd.random() < 0.5 else 0
    cullmask = rnd.choice([0x80000000, 0]) if swcull else 0
    odd = rnd.randint(0, 1) if form == STRIP else 0
    ntri = n // 3 if form == TRIS else n - 2
    tri0 = 0 if rnd.random() < 0.9 else rnd.randint(0, max(ntri, 0))
    seed = 0 if rnd.random() < 0.5 else rnd.getrandbits(32) | 1
    flags = (1 if traced else 0) | (4 if scaled else 0) | (8 if coherent else 0) | \
        (16 if clean else 0)
    return _record(flags, N, N, form, n, odd, swcull, cullmask, r8lim, r8tmus, 0, tri0, 0, seed,
                   src, xf, slots)


def _slots(rnd, to_obj, eye_point, edge_point, form, n):
    """n slots (12 words each: x y z s0 t0 s1 t1 r g b a, a spare word) for a batch of this
    form: scattered or a coherent strip or fan, clean or with adversarial values"""
    clean = rnd.random() < 0.5             # no point outside, no adversarial value
    adv = 0.0 if clean else rnd.choice([0.0, 0.0, 0.02, 0.06])
    inside_rate = 1.0 if clean else rnd.choice([0.97, 0.9, 0.75, 0.5])
    edge_rate = 0.0 if clean else rnd.choice([0.0, 0.1, 0.3])
    slots = []
    coherent = rnd.random() < 0.6 and form != TRIS
    if coherent:                            # a strip or fan of one winding
        cu, cv = rnd.uniform(-0.3, 0.3), rnd.uniform(-0.3, 0.3)
        zc = eye_point(True)[2]
        wob = rnd.choice([0.0, 0.05, 0.3])  # how far each vertex's depth strays
    for i in range(n):
        band = False
        if rnd.random() < edge_rate:
            p = to_obj(edge_point())
            band = edge_point.band
        elif coherent:
            if form == FAN:
                if i == 0:
                    uv = (cu, cv)
                else:
                    a = (i - 1) * 2 * math.pi / max(n - 1, 3) * 0.95
                    uv = (cu + 0.5 * math.cos(a), cv + 0.5 * math.sin(a))
            else:
                uv = (-0.8 + 1.6 * (i // 2) / max((n - 1) // 2, 1), cv + (0.3 if i & 1 else -0.3))
            if rnd.random() < inside_rate:
                p = to_obj(eye_point(True, uv, zc * (1 + rnd.uniform(-wob, wob) * 0.5)))
            else:
                p = to_obj(eye_point(False))
        else:
            p = to_obj(eye_point(rnd.random() < inside_rate))
        pw = [_w(v) for v in p]
        if band:
            pw = edge_point.refine(pw)
        rgba = [_colour(rnd) for _ in range(4)]
        st = [_texc(rnd, clean) for _ in range(4)]
        for j in range(3):
            if rnd.random() < adv:
                pw[j] = rnd.choice(SPECIALS)
        slots += pw + st + rgba + [rnd.getrandbits(32)]
    if rnd.random() < 0.08 and n >= 2:       # a repeated vertex: a zero-area triangle
        i = rnd.randrange(1, n)
        slots[12 * i:12 * i + 3] = slots[12 * (i - 1):12 * (i - 1) + 3]
    return slots, coherent, clean


def _to_w_edge(pw, mw, bound, rnd):
    """the vertex (its object x y z words) moved one float ulp at a time, along the object axis
    that moves w' most, onto the edge of a W bound xform.c tests on w's float bits (PERSP's near
    and far planes, GENERIC's 2^-16): w' exactly the bound, or just either side of it.
    Unchanged when the words hold no finite numbers or no edge is found within 16 ulps."""
    GEN_STATS["w edges tried"] = GEN_STATS.get("w edges tried", 0) + 1
    try:
        m = [Fraction(_f32(w)) for w in mw]
        p = [Fraction(_f32(w)) for w in pw]
    except (OverflowError, ValueError):
        return pw
    fm, fp = [float(v) for v in m], [float(v) for v in p]
    cw = fm[3] * fp[0] + fm[7] * fp[1] + fm[11] * fp[2] + fm[15]
    best = None
    for j in range(3):
        u = abs(_f32(_step32(pw[j], 1)) - fp[j])
        g = fm[4 * j + 3] * u
        if g == 0 or not math.isfinite(g):
            continue
        n = (_f32(bound) - cw) / g
        if abs(n) < 1 << 20 and (best is None or abs(n) < abs(best[1])):
            best = (j, n)
    if best is None:
        return pw
    j, n = best
    w0 = _step32(pw[j], round(n))

    def bits(k):
        q = list(p)
        q[j] = Fraction(_f32(_step32(w0, k)))
        b = _w(float(_row(m, 3, q)))
        return b - (1 << 32) if b & 0x80000000 else b

    ks = range(-16, 17)
    seen = [bits(k) for k in ks]
    out = list(pw)
    at = [k for k, b in zip(ks, seen) if b == bound]
    if at and rnd.random() < 0.6:
        GEN_STATS["w edges"] = GEN_STATS.get("w edges", 0) + 1
        out[j] = _step32(w0, rnd.choice(at))
        return out
    for x in range(1, len(seen)):
        if (seen[x] < bound) != (seen[x - 1] < bound) or (seen[x] > bound) != (seen[x - 1] > bound):
            GEN_STATS["w edges"] = GEN_STATS.get("w edges", 0) + 1
            out[j] = _step32(w0, ks[x] - rnd.randint(0, 1))
            return out
    return pw


COLOUR_GROUPS = 150      # batches run three times, their colours alone changed


def _colour_groups(rnd):
    """COLOUR_GROUPS traced batches, each three times with only the colours changed: every
    channel inside (1, 254); every channel exactly 0.0 or 255.0 (Quake II's alpha 255 and the
    full-intensity channels - 72% of the 7-word vertices in demo1 have one, all 565,797 9-word
    ones have alpha 255); every channel outside [0, 255] (the clamp's slow path). Marked with
    src byte 11 = 1, which the driver answers with an ICOUNT line per asm call"""
    out = []
    for _ in range(COLOUR_GROUPS):
        base = _batch(rnd, True)
        n = base[4]
        variants = (lambda: _w(rnd.uniform(1.0, 254.0)),
                    lambda: rnd.choice((0x00000000, 0x437F0000)),
                    lambda: rnd.choice((_w(-1.0), _w(255.5), _w(1000.0), 0x80000000,
                                        0x7FC00000, 0x7F800000, 0xFF800000, 0xFFC00000)))
        for pick in variants:
            rec = list(base)
            rec[0] |= 1                                 # traced
            rec[16] = (rec[16] & 0x00FFFFFF) | 1 << 24  # the probe byte
            for i in range(n):
                for c in range(4):
                    rec[50 + 12 * i + 7 + c] = pick()          # r g b a
            out.append(rec)
    return out


SETUP_PROBES = 240
SETUP_MAX = 120          # the body's setup and exit, the test's wrapper taken off: 97-116
#                          with the prepared block; 225-267 when the setup derived the state
#                          at every call (the WP8 review's finding, measured the same way)


def _setup_probes(rnd):
    """SETUP_PROBES traced batches that end at once (tri = ntri): the asm call does its setup
    and its exit and nothing else - no vertex, no record. Marked with src byte 11 = 2; the
    driver prints each call's instruction count (a SETUP line)"""
    out = []
    while len(out) < SETUP_PROBES:
        rec = _batch(rnd, True)
        form, n = rec[3], rec[4]
        ntri = n // 3 if form == TRIS else n - 2
        if ntri <= 0:
            continue
        rec[0] |= 1
        rec[11] = ntri
        rec[12] = 1 if form != TRIS and rnd.random() < 0.5 else 0   # a continued one, too
        rec[13] = 0
        rec[16] = (rec[16] & 0x00FFFFFF) | 2 << 24
        out.append(rec)
    return out


def _edge_batches(rnd, count=800):
    """one-triangle batches whose first vertex sits on the edge of a test xform.c makes - a side
    plane's rounding edge under a W row that makes w' a float denormal (_to_plane_edge), PERSP's
    near or far W bound, GENERIC's 2^-16 (_to_w_edge; placed in clip space, because GENERIC's W
    row has terms of its own and a point at eye z -2^-16 is nowhere near w' = 2^-16) - and
    whose other two vertices are inside, at about its depth, with no R8 limit and texture
    coordinates that keep s / w' finite. A body reaches the first vertex of every batch, and
    whether it sends it decides the batch: the triangle drawn or culled, or STOP"""
    out = []
    while len(out) < count:
        N = rnd.choice([7, 9])
        edge = rnd.choice(["side", "side", "near", "far", "floor"])
        if edge == "side":
            xf, to_obj, eye_point, mapped, _, edge_point = _scene(rnd, N, band=True)
            for _ in range(40):
                e = edge_point()
                if edge_point.band:
                    break
            else:
                continue
            depth, tex = (0.9, 1.1), 2.0 ** -127
            refine = edge_point.refine
            pts = [e] + [eye_point(True, (rnd.uniform(-0.8, 0.8), rnd.uniform(-0.8, 0.8)),
                                   e[2] * rnd.uniform(*depth)) for _ in range(2)]
            flags, swcull = 4 | 128, rnd.randint(0, 1)
        else:
            xf, to_obj, eye_point, mapped, scaled, _ = _scene(
                rnd, N, kind=GENERIC if edge == "floor" else PERSP, near=edge == "floor")
            xf = list(xf)
            if scaled or any(not math.isfinite(_f32(w)) for w in xf[:16]):
                continue
            uv = [(rnd.uniform(-0.8, 0.8), rnd.uniform(-0.8, 0.8)) for _ in range(3)]
            if edge == "floor":                 # GENERIC's 2^-16, no depth plane in the way:
                xf[23] = 0                      # placed in clip space, as GENERIC's W row
                bound = 0x37800000              # has terms of its own
                pts = [eye_point.clip(*uv[i], 2.0 ** -16 * (1 if i == 0 else rnd.uniform(1.5, 3)))
                       for i in range(3)]
            else:
                if not _f32(xf[17]) > 0:
                    continue
                if edge == "far":
                    xf[30] = 1                  # MGLX_FARCLIP
                bound = xf[17] if edge == "near" else xf[18]
                depth = (1.03, 1.2) if edge == "near" else (0.85, 0.97)
                pts = [eye_point(True, uv[i], -_f32(bound) * (1 if i == 0 else rnd.uniform(*depth)))
                       for i in range(3)]
            tex = 1.0
            refine = (lambda b, m_: lambda pw_: _to_w_edge(pw_, m_, b, rnd))(bound, xf[:16])
            flags, swcull = 64, 0               # the first vertex alone decides the batch
        slots = []
        for i in range(3):
            pw = [_w(v) for v in to_obj(pts[i])]
            if i == 0:
                pw = refine(pw)
            slots += pw + [_w(rnd.uniform(-2.0, 2.0) * tex) for _ in range(4)] + \
                [_colour(rnd) for _ in range(4)] + [rnd.getrandbits(32)]
        colour = rnd.choice([S_ARGB, S_PRGB, S_A])
        src = [S_X, S_Y, colour, S_OOZ, S_OOW, S_SOW0, S_TOW0] + \
            ([S_SOW1, S_TOW1] if N == 9 else [])
        cullmask = rnd.choice([0x80000000, 0]) if swcull else 0
        out.append(_record(flags, N, N, TRIS, 3, 0, swcull, cullmask, R8_LIM, 0, 0, 0, 0, 0,
                           src, xf, slots))
    return out


def _record(flags, N, words, form, n, odd, swcull, cullmask, r8lim, r8tmus, flat, tri0, cont0,
            seed, src, xf, slots):
    s = list(src) + [0] * (12 - len(src))
    srcw = [s[i] | s[i + 1] << 8 | s[i + 2] << 16 | s[i + 3] << 24 for i in (0, 4, 8)]
    h = [0x58374500 | flags, N, words & 0xFFFFFFFF, form & 0xFFFFFFFF, n & 0xFFFFFFFF, odd,
         swcull, cullmask, r8lim, r8tmus, flat, tri0 & 0xFFFFFFFF, cont0, seed & 0xFFFFFFFF]
    h += srcw
    assert len(h) == 17 and len(xf) == 33
    assert len(slots) == 12 * max(n, 0)
    return h + xf + slots


def _guards(rnd):
    """calls outside the contract, each with what it breaks"""
    out = []

    def base(N=9, tmu=(0, 1)):
        while True:
            xf, to_obj, eye_point, mapped, _, _ = _scene(rnd, N)
            xf = list(xf)
            xf[31], xf[32] = tmu[0] & 0xFFFFFFFF, tmu[1] & 0xFFFFFFFF
            slots = []
            for _ in range(9):
                slots += [_w(v) for v in to_obj(eye_point(True))] + [_w(0.5)] * 4 + \
                    [_w(128.0)] * 4 + [0]
            return xf, slots

    def src_of(N, colour=S_ARGB):
        return [S_X, S_Y, colour, S_OOZ, S_OOW, S_SOW0, S_TOW0] + ([S_SOW1, S_TOW1] if N == 9 else [])

    def add(why, N=9, words=None, form=STRIP, n=9, flat=0, tri0=0, cont0=0, kmax=9, src=None,
            tmu=None, r8tmus=None):
        tmu = tmu if tmu is not None else ((0, 1) if N == 9 else (0, -1))
        xf, slots = base(N, tmu)
        mapped = sum(1 << t for t in tmu if 0 <= t < 2)
        r8 = mapped if r8tmus is None else r8tmus
        out.append((why, _record(3, N, N if words is None else words, form, n, 0, 0, 0, R8_LIM, r8,
                                 flat, tri0, cont0, kmax, src or src_of(N), xf,
                                 slots[:12 * max(n, 0)])))

    for N in (7, 9):
        add("form QUADS", N, form=QUADS, kmax=4)
        add("form 7", N, form=7)
        add("form -1", N, form=-1)
        for fl in (1, 2, 3):
            add(f"flat {fl}", N, flat=fl, form=TRIS, kmax=9)
        add("words N-2", N, words=N - 2)
        add("words N+1", N, words=N + 1)
        add("words 14", N, words=14)
        for pos in range(N):
            s = src_of(N)
            s[pos] = {0: S_Y, 1: S_X, 2: S_R, 3: S_OOW, 4: S_OOZ, 5: S_SOW1, 6: S_OOW0, 7: S_OOW1,
                      8: S_SOW1}[pos]
            add(f"src[{pos}] {s[pos]}", N, src=s)
        for c in (S_R, S_G, S_B, 22, 0xFF):
            add(f"colour source {c}", N, src=src_of(N, c))
        for k in (0, 16, -1, 100, -100):
            add(f"kmax {k}", N, kmax=k)
            add(f"kmax {k} tris", N, kmax=k, form=TRIS)
        for k in (1, 2):
            add(f"a new strip with kmax {k}", N, kmax=k)
            add(f"a new fan with kmax {k}", N, kmax=k, form=FAN)
        add("n negative", N, n=-3, form=TRIS)
        add("n negative strip", N, n=-1)
        add("tri negative", N, tri0=-5, form=TRIS)
        add("tri negative strip", N, tri0=-1)
        add("TMU 0 drawn by no unit", N, tmu=(1, -1))
        add("TMU 0 drawn by no unit, invalid units", N, tmu=(5, -3))
        add("R8 on TMU 1, drawn by no unit", N, tmu=(0, -1), r8tmus=2)
        add("R8 on TMU 1 and 0, TMU 1 drawn by no unit", N, tmu=(0, 0), r8tmus=3)
    add("layout 9, TMU 1 drawn by no unit", 9, tmu=(0, -1))
    add("layout 9, both units on TMU 0", 9, tmu=(0, 0))
    add("layout 9, TMU 1 by unit 0 only", 9, tmu=(1, 1))
    return out


# ---- whole mgl_emit_pkt cases ----------------------------------------------------------------

GL_TRIANGLES, GL_TRIANGLE_STRIP, GL_TRIANGLE_FAN, GL_QUADS, GL_QUAD_STRIP, GL_POLYGON = range(4, 10)
P_RGB, P_A, P_Z, P_WB, P_W0, P_ST0, P_W1, P_ST1 = (1 << b for b in range(10, 18))
P_PACKED = 1 << 28
ENVS = (None, "c", "asm", "C", "x87", "ASM")     # the driver's table: MGLX_EMIT per index
COLOUR_PMS = (P_PACKED | P_RGB, P_PACKED | P_RGB | P_A, 0, P_RGB, P_A, P_RGB | P_A,
              P_PACKED | P_A, P_PACKED)          # the last two: packed without RGB, refused


def _sources(pm):
    """the words Glide sends for a paramMask, in packet order (spec 11.3: X, Y, the colour,
    Z, Wb, W0, S0 T0, W1, S1 T1); None for a mask step C refuses"""
    if pm & ~(P_PACKED | 0xFF << 10):
        return None
    src = ["X", "Y"]
    if pm & P_PACKED:
        if not pm & P_RGB:
            return None
        src.append("ARGB" if pm & P_A else "PRGB")
    else:
        src += ["R", "G", "B"] if pm & P_RGB else []
        src += ["A"] if pm & P_A else []
    for bit, names in ((P_Z, ["OOZ"]), (P_WB, ["OOW"]), (P_W0, ["OOW0"]),
                       (P_ST0, ["SOW0", "TOW0"]), (P_W1, ["OOW1"]), (P_ST1, ["SOW1", "TOW1"])):
        src += names if pm & bit else []
    return src


def _asm_words(src):
    """the layouts emit_x87.S takes, from its contract: X Y C Z Wb S0 T0, and that with S1 T1,
    C one colour word (packed ARGB, packed RGB or the alpha float); 0 for any other"""
    if src and len(src) in (7, 9) and src[:2] == ["X", "Y"] and src[2] in ("ARGB", "PRGB", "A") and \
            src[3:7] == ["OOZ", "OOW", "SOW0", "TOW0"] and src[7:] in ([], ["SOW1", "TOW1"]):
        return len(src)
    return 0


def _expect(pm, tmu, prim, flat, same_colour, env):
    """the body mgl_emit_pkt must run: 7 or 9 (the asm), 0 (the C body), -1 (none: refused)"""
    src = _sources(pm)
    if src is None:
        return -1
    need = (1 if pm & (P_W0 | P_ST0) else 0) | (2 if pm & (P_W1 | P_ST1) else 0)
    mapped = sum(1 << t for t in set(tmu) if 0 <= t < 2)
    if need & ~mapped:
        return -1
    flat_colours = flat and not same_colour
    if flat_colours and prim in (GL_TRIANGLE_STRIP, GL_TRIANGLE_FAN, GL_QUAD_STRIP):
        return -1
    a = _asm_words(src)
    if a and ENVS[env] not in ("c", "C") and not flat_colours and prim != GL_QUADS:
        return a
    return 0


def _emit_case(rnd, pm, traced, env=None, prim=None):
    src = _sources(pm)
    xf, to_obj, eye_point, _, scaled, edge_point = _scene(rnd, 9)
    prim = prim if prim is not None else rnd.choice(range(GL_TRIANGLES, GL_POLYGON + 1))
    form = {GL_TRIANGLES: TRIS, GL_QUADS: QUADS, GL_TRIANGLE_FAN: FAN, GL_POLYGON: FAN}.get(prim, STRIP)
    n = rnd.choice([3, 4, 5, 6, 7, 8, 9, 12, 15, 16, 17, 18, 24, 31, 33, 47, 64,
                    rnd.randint(3, 64)])
    slots, coherent, clean = _slots(rnd, to_obj, eye_point, edge_point,
                                    FAN if form == QUADS else form, n)
    tmu = (0, 1) if rnd.random() < 0.85 else rnd.choice([(0, -1), (1, 0), (-1, 1), (1, 1),
                                                         (0, 0), (-1, -1)])
    xf[31], xf[32] = tmu[0] & 0xFFFFFFFF, tmu[1] & 0xFFFFFFFF
    flat = rnd.random() < 0.2
    same = rnd.random() < 0.3
    if same:
        for i in range(1, n):
            slots[12 * i + 7:12 * i + 11] = slots[7:11]
    env = env if env is not None else rnd.randrange(len(ENVS))
    expect = _expect(pm, tmu, prim, flat, same, env)
    cull = 1 if rnd.random() < 0.5 else 0
    bits = rnd.randrange(8)
    room0 = rnd.choice([0, 4, 40, 100, 300, 1000, 4000])
    v2tc = rnd.randint(0, 1)
    validate = 1 if rnd.random() < 0.15 else 0
    odd = rnd.randint(0, 1) if form == STRIP else 0
    vb = 4 * (len(src) if src else 7)
    h = [0x58374500 | 32 | (1 if traced else 0), expect & 0xFFFFFFFF, pm, prim, n, odd, cull, bits,
         room0, v2tc, 1 if flat else 0, validate, env, vb, 0, 0, 0]
    assert len(h) == 17 and len(xf) == 33 and len(slots) == 12 * n
    return h + xf + slots


def _emit_cases(rnd):
    """every paramMask Glide's 8 parameter bits and the packed-colour bit can make - accepted or
    refused - twice each, then many more of the six layouts the asm takes, and three masks with
    bits outside the parameter mask"""
    out = []
    for colour in COLOUR_PMS:
        for rest in range(64):
            pm = colour | sum(bit for i, bit in enumerate((P_Z, P_WB, P_W0, P_ST0, P_W1, P_ST1))
                              if rest >> i & 1)
            for _ in range(2):
                out.append(_emit_case(rnd, pm, rnd.random() < 0.3))
    asm = [P_PACKED | P_RGB, P_PACKED | P_RGB | P_A, P_A]
    for colour in asm:
        for tex in (P_Z | P_WB | P_ST0, P_Z | P_WB | P_ST0 | P_ST1):
            for env in range(len(ENVS)):
                for prim in range(GL_TRIANGLES, GL_POLYGON + 1):
                    for _ in range(8):
                        out.append(_emit_case(rnd, colour | tex, rnd.random() < 0.3, env, prim))
    for stray in (1 << 9, 1 << 18, 1 << 29):
        out.append(_emit_case(rnd, stray | P_PACKED | P_RGB | P_A | P_Z | P_WB | P_ST0, True))
    # MGLX_HDRFIRST=1 (plan 6.4: an emulator without hole counting), every one traced: the
    # header stored first, then the words in address order (h[14] = 1; drawn last, so the
    # cases above keep their random draws)
    for pm in (P_PACKED | P_RGB | P_A | P_Z | P_WB | P_ST0, P_A | P_Z | P_WB | P_ST0 | P_ST1,
               P_RGB | P_A | P_Z | P_WB):
        for prim in range(GL_TRIANGLES, GL_POLYGON + 1):
            for _ in range(12):
                rec = _emit_case(rnd, pm, True, None, prim)
                rec[14] = 1
                out.append(rec)
    return out


@pytest.fixture(scope="module")
def cases():
    rnd = random.Random(SEED)
    recs = []
    for i in range(BATCHES):
        recs.append(_batch(rnd, rnd.random() < TRACED_SHARE))
    recs += _edge_batches(rnd)
    recs += _colour_groups(random.Random(SEED ^ 0xC0105))
    recs += _setup_probes(random.Random(SEED ^ 0x5E7))
    guards = _guards(rnd)
    emits = _emit_cases(rnd)
    return recs, guards, emits


@pytest.fixture(scope="module")
def x87run(built, cases):
    """the 32-bit run: the driver's report"""
    if HOSTCC is None or LD is None or OBJCOPY is None:
        pytest.skip("host gcc / ld / objcopy absent - the 32-bit x87 run did NOT happen")
    d, objs = built
    defs = _pkt_defines()
    for k, v in (("MGL_PKT_TRIS", TRIS), ("MGL_PKT_STRIP", STRIP), ("MGL_PKT_FAN", FAN),
                 ("MGL_PKT_FULL", FULL), ("MGL_PKT_END", END), ("MGL_PKT_NEXT", NEXT),
                 ("MGL_PKT_STOP", STOP), ("MGL_PKT_SRC_ARGB", S_ARGB), ("MGL_PKT_SRC_PRGB", S_PRGB),
                 ("MGL_PKT_SRC_A", S_A), ("MGL_PKT_SRC_SOW1", S_SOW1), ("MGL_PKT_R8_LIM", R8_LIM),
                 ("MGL_PKT_XF_ORTHO", ORTHO), ("MGL_PKT_XF_PERSP", PERSP)):
        assert defs.get(k) == v, f"mgl_pkt.h's {k} is {defs.get(k)}, this test has {v}"
    names = set()
    for o in objs.values():
        for ln in _run([MNM, o]).stdout.splitlines():
            parts = ln.split()
            if parts and "@" in parts[-1]:
                names.add(parts[-1])
    (d / "rename.txt").write_text("".join(f"{n} {n.replace('@', '_at_')}\n" for n in sorted(names)))
    elfs = []
    renames = {"emit_pkt": ["--globalize-symbol=_pk_body_c",
                            "--globalize-symbol=_pk_prep_build",
                            "--globalize-symbol=_pk_prep_for"],
               "xform": ["--redefine-sym", "_mgl_xform=_xform_real"],
               "emit_x87": ["--redefine-sym", "_mgl_pkt_x87_7=_x87real_7",
                            "--redefine-sym", "_mgl_pkt_x87_9=_x87real_9"]}
    for k, o in objs.items():
        e = d / f"{k}.o"
        extra = renames.get(k, [])
        r = _run([OBJCOPY, "-I", "pe-i386", "-O", "elf32-i386", "--redefine-syms", d / "rename.txt",
                  *extra, o, e])
        if r.returncode != 0:
            pytest.skip("this objcopy cannot turn pe-i386 into elf32-i386 - the x87 run did NOT "
                        "happen: " + r.stderr.strip())
        elfs.append(e)
    _fix_pe_pcrel(elfs)
    (d / "x87e_drv.c").write_text(DRIVER_C)
    drv = d / "drv.o"
    r = _run([HOSTCC, *X86_CFLAGS, "-I", SRC, "-c", d / "x87e_drv.c", "-o", drv])
    if r.returncode != 0 and ("-m32" in r.stderr or "elf_i386" in r.stderr):
        pytest.skip("no 32-bit host build - the x87 run did NOT happen: " + r.stderr[-400:])
    assert r.returncode == 0, r.stderr
    exe = d / "x87e"
    r = _run([LD, "-m", "elf_i386", "-static", "-nostdlib", "-e", "_start", "-o", exe, drv, *elfs])
    assert r.returncode == 0, r.stderr
    recs, guards, emits = cases
    blob = bytearray()
    for rec in recs:
        blob += struct.pack(f"<{len(rec)}I", *rec)
    for _, rec in guards:
        blob += struct.pack(f"<{len(rec)}I", *rec)
    for rec in emits:
        blob += struct.pack(f"<{len(rec)}I", *rec)
    assert len(blob) <= (9 << 20) * 4, "the cases outgrew the driver's buffer"
    (d / "x87e_cases.bin").write_bytes(bytes(blob))
    r = _run([exe], cwd=d, timeout=300)
    assert r.returncode == 0, (r.returncode, r.stdout[-3000:], r.stderr[-2000:])
    lines = r.stdout.splitlines()
    assert lines and lines[-1] == "END", r.stdout[-3000:]
    return lines, recs, guards, emits


def _kv(line):
    return dict(p.split("=", 1) for p in line.split()[1:] if "=" in p)


def _report(lines, recs, guards):
    out = []
    for ln in lines:
        if ln.startswith(("MISMATCH", "WORDDIFF", "  ")):
            out.append(ln)
            m = re.search(r"case=(\d+)", ln)
            if m and ln.startswith("MISMATCH"):
                ci = int(m.group(1))
                if ci >= len(recs):
                    out.append(f"    guard case: {guards[ci - len(recs)][0]}")
                else:
                    h = recs[ci][:17]
                    out.append(f"    N={h[1]} form={h[3]} n={h[4]} odd={h[5]} swcull={h[6]} "
                               f"cullmask={h[7]:#x} r8lim={h[8]:#x} r8tmus={h[9]} tri0={h[11]} "
                               f"kind={recs[ci][17 + 16]:#x} tmu={recs[ci][17 + 31]:#x},"
                               f"{recs[ci][17 + 32]:#x} colour={h[14] >> 16 & 0xFF}")
    return "\n".join(out)


# ---- the tests -------------------------------------------------------------------------------

def test_the_asm_body_matches_the_c_body_word_for_word(x87run):
    lines, recs, guards, emits = x87run
    cases = [ln for ln in lines if ln.startswith("CASES")]
    assert cases, lines[-5:]
    kv = _kv(cases[0])
    assert int(kv["n"]) == len(recs) + len(guards) + len(emits)
    assert int(kv["bad"]) == 0, _report(lines, recs, guards)


def test_mgl_emit_pkt_runs_the_asm_for_its_layouts_and_c_for_the_rest(x87run):
    """the whole of mgl_emit_pkt (attach, sync, a batch) over every paramMask: the asm body for
    X Y C Z Wb S0 T0 and X Y C Z Wb S0 T0 S1 T1 unless MGLX_EMIT=c (any case), flat colours or
    quads; the C body for every other layout; nothing for a layout or TMU mapping step C
    refuses; attach's log names the emitter; and the packets - headers, words, *fifoPtr,
    *fifoRoom, the counters, the transport calls - are MGLX_EMIT=c's, word for word. On the
    traced runs: no FIFO read, every write inside the room reserved before it, each packet's
    words in order and then its header - or, with MGLX_HDRFIRST=1 (an emulator's order, plan
    6.4), its header and then its words in order - forget() after the last packet."""
    lines, _, _, emits = x87run
    em = _kv(next(ln for ln in lines if ln.startswith("EMIT")))
    if int(em["bad"]):
        pytest.fail("\n".join(ln for ln in lines if ln.startswith(("EMISMATCH", "EWORDDIFF"))))
    assert int(em["cases"]) == len(emits)
    by = {}
    for rec in emits:
        e = rec[1] if rec[1] < 0x80000000 else rec[1] - (1 << 32)
        by[e] = by.get(e, 0) + 1
    assert int(em["asm7"]) == by.get(7, 0) and int(em["asm9"]) == by.get(9, 0)
    assert int(em["c"]) == by.get(0, 0) and int(em["refused"]) == by.get(-1, 0)
    floors = {"asm7": 250, "asm9": 250, "c": 1000, "refused": 400, "traced": 600,
              "makerooms": 1500, "pkts": 1500, "forgets": 300, "culled": 1500, "validated": 250,
              "hdrfirst": 60}
    low = {k: (int(em[k]), v) for k, v in floors.items() if int(em[k]) < v}
    assert not low, f"coverage below the floor (got, floor): {low}"


def test_the_emit_cases_cover_every_layout_and_switch(emits_only):
    """every paramMask (512, refused ones included) reaches mgl_emit_pkt; each of the asm's six
    layouts with every MGLX_EMIT value and every primitive"""
    seen, asm_combos = set(), set()
    for rec in emits_only:
        seen.add(rec[2])
        if _asm_words(_sources(rec[2])):
            asm_combos.add((rec[2], rec[12], rec[3]))
    assert len({pm for pm in seen if pm & ~(P_PACKED | 0xFF << 10) == 0}) == 512
    assert len(asm_combos) == 6 * len(ENVS) * 6, len(asm_combos)


def _counts(lines):
    kv = {k: int(v) for k, v in _kv(next(ln for ln in lines if ln.startswith("COUNT"))).items()}
    forms = {}
    for ln in lines:
        if ln.startswith("FORM"):
            f = _kv(ln)
            forms[int(f["form"])] = {
                "stop": {s: int(f[s]) for s in ("full", "end", "next", "stop")},
                "k": [int(v) for v in f["k"].split(",")],
                "kmax": [int(v) for v in f["kmax"].split(",")],
            }
    return kv, forms


@pytest.fixture(scope="module")
def emits_only(cases):
    return cases[2]


def test_the_cases_reach_every_path(x87run):
    """a floor under what the random batches reached: every stop of every form, every k and
    kmax a form can have, each reason a vertex cannot be sent, the clamps, culls, continued
    packets and the traced calls"""
    lines, _, guards, _ = x87run
    kv, forms = _counts(lines)
    floors = {"pkts": 15000, "traced": 3000, "traced_words": 100000, "cont": 2500,
              "culled": 15000, "v_out": 60000, "v_oow": 1000, "v_xy": 250, "v_r8": 10000,
              "ooz_lo": 1000, "ooz_hi": 8000, "colour_lo": 15000, "colour_hi": 25000,
              "kmax_reduced": 3000, "guard": len(guards)}
    low = {k: (kv.get(k), v) for k, v in floors.items() if kv.get(k, 0) < v}
    assert not low, f"coverage below the floor (got, floor): {low}"
    for f, name in ((TRIS, "tris"), (STRIP, "strip"), (FAN, "fan")):
        st = forms[f]["stop"]
        want = ("full", "end", "stop") if f == TRIS else ("full", "end", "next", "stop")
        thin = {s: st[s] for s in want if st[s] < 500}
        assert not thin, f"{name}: stops reached too rarely: {st}"
        if f == TRIS:
            assert st["next"] == 0, st
            ks = [k for k in range(0, 16, 3)]
        else:
            ks = list(range(0, 16))
        thin = [k for k in ks if forms[f]["k"][k] < 30]
        assert not thin, f"{name}: these k were returned fewer than 30 times: {thin} " \
                         f"({forms[f]['k']})"
        kms = [k for k in (range(3, 16, 3) if f == TRIS else range(1, 16))
               if forms[f]["kmax"][k] < 100]
        assert not kms, f"{name}: these kmax were used fewer than 100 times: {kms}"


def _f32(w):
    return struct.unpack("<f", struct.pack("<I", w))[0]


def test_the_prepared_state_is_made_again_exactly_when_its_inputs_change(x87run):
    """emit_pkt.c's pk_prep_for, driven by the shim: made again when the context, mgl_fold's
    serial, any of the four texture scales, the TMU map, the layout's words, a source the
    asm reads, the R8 limit or the TMUs it checks changes, or after an attach or a detach;
    kept while nothing changed; and a kept block that went stale is found by MGLX_VALIDATE=1
    (and only by it - the probe shows the key cannot see a change it was not built from)"""
    lines, _, _, _ = x87run
    kv = {k: int(v) for k, v in _kv(next(ln for ln in lines if ln.startswith("PREPKEY")))
          .items()}
    print("prepared-state key:", kv)
    assert kv["probes"] == 31, kv
    assert kv["bad"] == 0, "failed probes (bit = probe; see shim_prepkey): " + bin(kv["bad"])


def test_a_calls_setup_costs_what_emit_x87s_header_says(x87run):
    """the setup probes: calls that end at once, so their instructions are the setup and the
    exit alone - what every one of the ~1,100 calls a frame pays before its first vertex"""
    lines, recs, _, _ = x87run
    got = []
    for ln in lines:
        if ln.startswith("SETUP"):
            got.append({k: int(v) for k, v in _kv(ln).items()})
    assert len(got) == SETUP_PROBES, len(got)
    wrap = {k: int(v) for k, v in _kv(next(ln for ln in lines if ln.startswith("WRAP"))).items()}
    extra = wrap["steps"] - wrap["body"]     # call_checked's and the trace's own instructions
    print(f"the test's wrapper adds {extra} instructions to every count")
    by = {}
    for g in got:
        key = (g["n"], {0: "tris", 1: "strip", 2: "fan"}[g["form"]] + ("+cont" if g["cont"]
                                                                      else ""))
        by.setdefault(key, []).append(g["steps"])
    print("setup + exit, the body's own instructions (min..max):",
          {k: f"{min(v) - extra}..{max(v) - extra}" for k, v in sorted(by.items())})
    worst = max(g["steps"] for g in got) - extra
    assert worst <= SETUP_MAX, (worst, SETUP_MAX)


def test_the_drain_spreads_its_stores_and_holds_back_only_the_schedules_backlog(x87run):
    """every traced asm call was single-stepped: a store run is FIFO writes each at most 8
    instructions after the one before (the P54C's two write buffers take two; the third waits
    for the bus, 7.56 clocks a word on .243). Inside a call no run is longer than 2 - the drain
    spreads each accepted record through the next vertex's x87 work - and the last run, the
    records still held when the packet ends and stored back to back, is at most 3 records for
    independent triangles and a new strip or fan, 1 for a continued one: emit_x87.S's
    schedule. A record left to the exit (a drain that never runs) shows as a longer run"""
    lines, recs, guards, _ = x87run
    sr = _kv(next(ln for ln in lines if ln.startswith("STORERUN")))
    print("store runs:", sr)
    bad = [ln for ln in lines if ln.startswith("MISMATCH") and "store-run" in ln]
    assert not bad, "\n".join(bad[:12]) + "\n" + _report(lines, recs, guards)
    got = {k: int(v) for k, v in sr.items()}
    assert got["calls"] >= 3000, got
    assert got["inside7"] <= 2 and got["inside9"] <= 2, got
    # the cases reach the whole backlog of each kind of packet, and never more
    assert got["exit7"] == 3 * 7 and got["exit9"] == 3 * 9, got
    assert got["exit7cont"] == 7 and got["exit9cont"] == 9, got


def test_a_channel_of_exactly_0_or_255_takes_the_colour_clamps_fast_path(x87run):
    """the colour groups: one batch three times, its colours alone changed. With every channel
    exactly 0.0 or 255.0 each asm call runs exactly as many instructions as with every channel
    inside (1, 254) - 0.0 and 255.0 pack right through the sums, and the clamp's slow path is
    only for what lies outside [0, 255]; the third run, every channel outside, shows the slow
    path costs instructions the counter sees. Quake II's 9-word vertices all carry alpha 255"""
    lines, recs, _, _ = x87run
    by = {}
    for ln in lines:
        if ln.startswith("ICOUNT"):
            kv = {k: int(v) for k, v in _kv(ln).items()}
            by.setdefault(kv["case"], []).append((kv["pkt"], kv["k"], kv["steps"]))
    group = [i for i, r in enumerate(recs) if r[16] >> 24 == 1]
    assert len(group) == 3 * COLOUR_GROUPS, len(group)
    calls = same = slower = 0
    worst = []
    for g in range(COLOUR_GROUPS):
        inside, edge, outside = (by.get(group[3 * g + v], []) for v in range(3))
        assert [c[:2] for c in inside] == [c[:2] for c in edge] == [c[:2] for c in outside], g
        calls += len(inside)
        for a, b, c in zip(inside, edge, outside):
            if a[2] == b[2]:
                same += 1
            else:
                worst.append((group[3 * g], a[0], a[1], a[2], b[2]))
            if c[1] and c[2] > a[2]:
                slower += 1
    print(f"colour groups: {calls} asm calls; 0/255 as fast as inside in {same}, "
          f"outside slower in {slower}")
    assert calls >= 100, calls
    assert not worst, "calls where 0.0 or 255.0 ran more instructions (case, pkt, k, inside, " \
                      f"0/255): {worst[:10]}"
    assert slower >= calls // 2, (slower, calls)


def test_every_kind_of_batch_sent_vertices(x87run):
    """the vertices written by each kind of batch - per layout, colour word, transform kind,
    depth planes, TMU mapping, R8 on TMU 1 in layout 7, swapped side planes and a transform
    scaled out of the float range: a class of batch whose every vertex was refused would test
    nothing of the arithmetic it needs"""
    lines, recs, _, _ = x87run
    ks = [int(v) for v in next(ln for ln in lines if ln.startswith("KS ")).split()[1].split(",")]
    assert len(ks) >= len(recs)
    sent = {}

    def add(cls, k):
        sent[cls] = sent.get(cls, 0) + k

    for rec, k in zip(recs, ks):
        xf = rec[17:50]
        kind = xf[16] if xf[16] < 0x80000000 else xf[16] - (1 << 32)
        N, colour = rec[1], rec[14] >> 16 & 0xFF
        add(f"layout {N}", k)
        add(f"layout {N} colour {colour}", k)
        add({PERSP: "persp", ORTHO: "ortho", GENERIC: "generic"}.get(kind, "generic (other)"), k)
        if kind != PERSP and xf[23] & 0x7FFFFFFF:
            add("depth planes" + (" reversed" if xf[23] >> 31 else "") +
                (" far" if xf[30] else ""), k)
        if kind == PERSP and xf[30]:
            add("persp far", k)
        tmu = tuple(t if t < 0x80000000 else t - (1 << 32) for t in xf[31:33])
        if tmu[0] != 0:
            add("TMU 0 from unit 1", k)
        if N == 7 and rec[9] & 2:
            add("layout 7, R8 on TMU 1", k)
        if _f32(xf[19]) > _f32(xf[20]) or _f32(xf[21]) > _f32(xf[22]):
            add("side planes swapped", k)
        if rec[0] & 4:
            add("scaled out of the float range", k)
        if rec[6]:
            add("software cull", k)
        if rec[3] == STRIP and rec[5]:
            add("strip, odd", k)
        if rec[0] & (64 | 128):                 # an edge batch (_edge_batches)
            if rec[0] & 128:
                which = "side plane, w' a float denormal"
            elif kind == GENERIC:
                which = "GENERIC's W floor"
            else:
                m = [_f32(w) for w in xf[0:16]]
                x, y, z = (_f32(w) for w in rec[50:53])
                cw = m[3] * x + m[7] * y + m[11] * z + m[15]
                which = "near W bound" if abs(cw - _f32(xf[17])) < abs(cw - _f32(xf[18])) \
                    else "far W bound"
            add(f"edge, {which}: sent", 1 if k == 3 else 0)
            add(f"edge, {which}: refused", 1 if k == 0 else 0)
        if kind == PERSP and rec[0] & 4:
            n = rec[4]
            m = [_f32(w) for w in xf[0:16]]
            reach = 0
            for i in range(min(n, k + 3)):
                x, y, z = (_f32(w) for w in rec[50 + 12 * i:53 + 12 * i])
                try:
                    cw = m[3] * x + m[7] * y + m[11] * z + m[15]
                except (OverflowError, ValueError):
                    continue
                if 2.0 ** -128 < cw < 2.0 ** -126:
                    reach += 1
            add("persp, w' a float denormal", reach)
    floors = {"layout 7": 20000, "layout 9": 20000, "persp": 20000, "ortho": 5000,
              "generic": 3000, "generic (other)": 1000, "depth planes": 2000,
              "depth planes reversed": 600, "depth planes far": 1500,
              "depth planes reversed far": 600, "persp far": 5000, "TMU 0 from unit 1": 5000,
              "layout 7, R8 on TMU 1": 3000, "side planes swapped": 5000,
              "scaled out of the float range": 500, "software cull": 10000, "strip, odd": 3000,
              "persp, w' a float denormal": 50}
    for which in ("side plane, w' a float denormal", "GENERIC's W floor", "near W bound",
                  "far W bound"):                # its first vertex decided it, both ways
        floors[f"edge, {which}: sent"] = 30
        floors[f"edge, {which}: refused"] = 15
    for N in (7, 9):
        for c in (S_ARGB, S_PRGB, S_A):
            floors[f"layout {N} colour {c}"] = 3000
    low = {c: (sent.get(c, 0), f) for c, f in floors.items() if sent.get(c, 0) < f}
    assert not low, f"vertices sent per class of batch below the floor (sent, floor): {low}"
    # and those denormal-w' vertices sit on a side plane's rounding edge (_to_plane_edge), some
    # where a w' read back from its stored float would decide the other way
    assert GEN_STATS["plane edges"] >= 100 and GEN_STATS["stored w' decides otherwise"] >= 40, \
        GEN_STATS
    assert GEN_STATS.get("w edges", 0) >= 200, GEN_STATS


# ---- the object -----------------------------------------------------------------------------

@functools.lru_cache(maxsize=1)
def _audit():
    """voodoo-cleanroom/minigl/audit.py (imported, not run), without a __pycache__ in the tree"""
    spec = importlib.util.spec_from_file_location("mglx_audit_wp8", MGL / "audit.py")
    mod = importlib.util.module_from_spec(spec)
    old = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        spec.loader.exec_module(mod)
    finally:
        sys.dont_write_bytecode = old
    return mod


def _functions(obj):
    return _audit().parse_disasm(_run([MOBJDUMP, "-d", obj]).stdout)


def test_audit_py_passes_the_asm_object(built):
    """audit.py's cpu check (nothing a P54C lacks), x87 check (no control-word access in a loop)
    and asm-body check (an emit_x87.S body calls nothing and touches no x87 environment) - the
    checks the DLL build runs on the linked DLL"""
    _, objs = built
    audit = _audit()
    funcs = _functions(objs["emit_x87"])
    names = sorted(f["name"] for f in funcs)
    assert names == ["_mgl_pkt_x87_7", "_mgl_pkt_x87_9"], names
    file_of = audit.parse_file_map(_run([MOBJDUMP, "-t", objs["emit_x87"]]).stdout)
    assert {file_of.get(n) for n in names} == {"emit_x87.S"}, file_of
    assert audit.cpu_findings(funcs) == []
    assert audit.x87_findings(funcs, file_of) == []
    assert audit.asm_body_findings(funcs, file_of) == []
    # and the asm-body check fires: a call, a software interrupt and each instruction that
    # reads, writes or resets the control word or the environment, in an emit_x87.S function;
    # not fnstsw (the setup's compares), and not in a function of another file
    banned = ("call", "calll", "lcall", "int", "int3", "into", "sysenter", "fldcw", "fnstcw",
              "fstcw", "fldenv", "fnstenv", "fstenv", "frstor", "fnsave", "fsave", "fninit",
              "finit", "fnclex", "fclex")
    probe = [{"name": "_mgl_pkt_x87_7",
              "insns": [(0x100 + 4 * i, m, "x") for i, m in enumerate(banned + ("fnstsw",))]},
             {"name": "_mgl_emit_pkt", "insns": [(0x400, "call", "x"), (0x404, "fldcw", "x")]}]
    hits = audit.asm_body_findings(probe, {"_mgl_pkt_x87_7": "emit_x87.S",
                                           "_mgl_emit_pkt": "emit_pkt.c"})
    assert [h.split(": ", 1)[1].split()[0] for h in hits] == list(banned), hits


def test_the_asm_object_needs_nothing_and_exports_two_bodies(built):
    """emit_x87.S needs one thing from outside itself: emit_pkt.c's prepared block,
    mgl_pkt_prep (data, read by name - no call), and exports the two bodies"""
    _, objs = built
    und = [ln.split()[-1] for ln in _run([MNM, "-u", objs["emit_x87"]]).stdout.splitlines()
           if ln.strip()]
    assert und == ["_mgl_pkt_prep"], und
    defined = _run([MNM, "--defined-only", objs["emit_pkt"]]).stdout
    assert re.search(r"^[0-9a-f]+ B _mgl_pkt_prep$", defined, re.M), defined
    glob = sorted(ln.split()[-1] for ln in
                  _run([MNM, "-g", "--defined-only", objs["emit_x87"]]).stdout.splitlines()
                  if ln.strip())
    assert glob == ["_mgl_pkt_x87_7", "_mgl_pkt_x87_9"], glob
