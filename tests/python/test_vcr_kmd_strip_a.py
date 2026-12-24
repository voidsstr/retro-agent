"""vcr-kmd D3D HAL (clean-room lane): G49 PART A - explicit strips and fans
continued on the chip, Diag\\D3DFastSetup bit 2 (VCR_FS_STRIP), default OFF
(2026-12-24). Host-proven here; NOT yet run on silicon.

Design voodoo-cleanroom/vcr-kmd/evidence/d3dplan_1112/designs/G49.md sections
4.2 and 4.3. Three proofs, all from the driver's TRUE source - the walk's
drawing cases, tri()/imm_tri()/prepare(), the census, strip_a()/strip_a_end(),
vertex_seq()/emit()/VcrDd3dTriangle()/VcrDd3dStripStart()/Next()/SetupMode(),
room_loop()/VcrDd3dRoom() and fast_arm() - pasted into one host program per
tree around a traced model of the PCI FIFO:

1. DEFAULT OFF IS EXACT. The same DP2 streams (every primitive type, cull
   NONE/CW/CCW, 0/1/2 texture stages, fog, flat and wireframe, out of range,
   n = 0, truncated streams, big S/W vertices, two calls on one context, a
   slow chip, a stalled chip) run on the BASE commit's tree (origin/master
   25830b52, the build before part A; git archive into a scratch dir) and on
   this one, with Diag\\D3DFastSetup ABSENT (VCR_FS_DEFAULT, 0x11) and with
   every explicit word that has bit 2 clear: every register write and every
   status read, in order, the same - and the counters, the census and every
   log line. A clone without that commit compares against the frozen digest
   of the base tree's run (FROZEN_DIGEST) instead. Bit 3 is G49 part B's
   since 2026-12-24 (indexed lists, VCR_FS_AUTOSTRIP), so the words here
   have it clear too - its own proofs, against part A's tree, are
   tests/python/test_vcr_kmd_strip_b.py; this side pastes part B's
   functions (strip_b, strip_b_end, strip_b_log, cs_b_count), unarmed.

2. THE SAME TRIANGLES. With bit 2 set, the register stream is fed to an
   independent model of the setup unit (the register-level twin of
   tests/native/test_vcr_kmd_strip.c's: three physical slots with ages,
   sBeginTriCMD fills them, each sDrawTriCMD stores over the oldest slot -
   strip - or the second-oldest - fan - and every third vertex sets up a
   triangle in slot order, culled by its area sign under sSetupMode's cull
   bits, inverted while the ping-pong is odd). It must form exactly the
   triangles the three-vertex stream forms - the same vertices' words, the
   same culling decision, the same parameters - with fewer vertex commands
   where continuation applies, sSetupMode's fan bit clear outside a strip or
   fan, every triangle after a vertex whose S/W or T/W passes 256 (or is not
   a number) a START, the census counting what was sent, and the 513 what 51
   and 52 lines as documented.

3. A RECOVERED STALL COSTS ONE TRIANGLE. The FIFO guard (G01: armed by
   Diag\\D3DSafe bit 0, absent = 0) can RECOVER a stall - one the status shows
   is the command stream's, on a command FIFO no live Glide program owns, at
   most VCR_FG_MAX_RECOVERIES (3) times per PDEV: the engine reset, the stalled
   operation dropped, acceleration kept on. Proof 3's give-up does that
   (k->recover: the reset's bookkeeping that the drawing path reads,
   g_vcr_eng_resets moved; the chip's FIFO emptied, and while recoveries are
   left the chip stalls again `restall` writes on). At every write of one
   stream (every part A primitive, a list between, two calls) and every third
   write of a longer one, once and three times, and in 240 random streams, both
   paths - bit 2 and the three-vertex stream - are checked against the
   three-vertex stream with no stall: in the DRIVER's view (every write it
   made, as if the chip ran it) a path forms that stream's own triangles in its
   order and loses at most one per recovery - today's loop's cost: after a
   recovered FAIL at triangle k strip_a() hands k + 1..n-1 to today's loop (the
   first part A build stopped the primitive there and lost them: the 2026-12-24
   review's finding, mutant recovery-stops-the-primitive); in the CHIP's view
   (what the PCI FIFO still held at a reset never ran) the chip still sets up
   only that stream's triangles; after a reset no vertex command comes before
   the state is sent again, nor a DRAW before its BEGIN; the census counts what
   was drawn. The base tree recovers exactly as this tree's three-vertex path.
   What the chip loses besides the dropped triangle - what its 31-entry FIFO
   held - is measured, not hidden: STATS3 chip1_c and chip1_a, the most one
   recovery cost the chip on each path (3 and 6: more continued triangles fit
   in 31 entries).

Each check names a category (P1_TRACE, P2_TRIS, P2_FAN, P2_GUARD, P3_LOST,
...); the mutation tests at the end break the driver on purpose and assert
which category catches each breakage, and STATS/STATS3 say how much each
proof saw. Everything else in these programs is the driver's own code: the
fakes are the chip, the give-up, the log, compute_regs' texture lookups and
the target/state sends.
"""
import hashlib
import io
import platform
import re
import shutil
import subprocess
import tarfile
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
KMD_REL = "voodoo-cleanroom/vcr-kmd"
KMD = REPO / KMD_REL
BASE = "25830b52"           # origin/master 2026-12-24: the census, no part A
# md5 of the base tree's proof-1 lines (its register stream, counters and log
# lines, case by case: the program's E lines, which must equal its D lines) -
# what a clone without BASE compares against. Changing the streams or the
# fakes changes them: recompute with BASE present, from the E lines. Changed
# 2026-12-24 by G49 part B, which took bit 3: the words with bit 3 set (0x08,
# 0x18b, 0xfffffffb in P1W; 0x0c, 0x1f, 0xffffffff in P2W) became 0x200,
# 0x183, 0xfffffff3 and 0x24, 0x37, 0xfffffff7 - the old digests were
# 7dde39f6c5e2648e517bcb52cec79487 and 912ff401a9b6ba4e2bd2162ba4a880f3, the
# line count is the same
FROZEN_DIGEST = "8a15939e290c43af0b6cb9faa4eedb84"
FROZEN_LINES = 21712
FROZEN_QUICK = "43267506899c89cca7c6d21d93252897"   # the shorter run the mutation tests use
# what the full run exercised at least (STATS) - so a proof that quietly stops
# seeing continuations, culling, the guard or stalls fails instead of passing
FLOORS = {"live": 15000, "cont": 40000, "cont_cull_drawn": 12000, "cont_culled": 12000,
          "fan_cont": 20000, "trips": 3000, "gave_live": 1000, "refused": 2000,
          "mode_writes": 15000}
# proof 3 (STATS3): runs, stalls recovered on each path (_a bit 2, _c the three-vertex
# stream), and part A primitives drawn on after a recovery in their middle
FLOORS3 = {"p3": 10000, "recov_a": 10000, "recov_c": 20000, "rec_mid": 1800}
# the most ONE recovery cost the chip - the dropped triangle and what the 31-entry PCI
# FIFO held at the reset - on each path, over proof 3's streams: measured 2026-12-24 as 3
# today and 6 with bit 2, the bounds the plan's "Limits that stay" states
CHIP1 = {"chip1_c": 3, "chip1_a": 6}


def _code(src):
    """the C without comments"""
    src = re.sub(r"/\*.*?\*/", "", src, flags=re.S)
    return re.sub(r"//[^\n]*", "", src)


def _fn(src, sig):
    """the function DEFINED by sig (a line starting with it) through its closing brace"""
    m = re.search(r"^" + re.escape(sig), src, re.M)
    assert m, f"no definition starting with {sig!r}"
    return src[m.start():src.index("\n}\n", m.start()) + 3]


def _has_fn(src, sig):
    return re.search(r"^" + re.escape(sig), src, re.M) is not None


def _struct(src, name):
    m = re.search(rf"^typedef struct {name} \{{.*?^\}} {name};\n", src, re.S | re.M)
    assert m, f"no struct {name}"
    return m.group(0)


def _define(src, name):
    m = re.search(rf"^#define {name}(?:\([^)]*\))?\s+[^\n]+\n", src, re.M)
    assert m, f"no #define {name}"
    return m.group(0)


def _cases(walk):
    """the walk's drawing cases: TRIANGLELIST through TRIANGLEFAN_IMM"""
    return walk[walk.index("        case D3DNTDP2OP_TRIANGLELIST: {"):
                walk.index("        case D3DNTDP2OP_LINELIST_IMM:")]


def _rs_case(walk):
    return walk[walk.index("        case D3DNTDP2OP_RENDERSTATE:"):
                walk.index("        case D3DNTDP2OP_TEXTURESTAGESTATE:")]


def _setup_mode_lines(d3d):
    """compute_regs' sSetupMode: the parameters and the cull bits, its true lines"""
    f = _fn(d3d, "static void compute_regs(")
    m = re.search(r"    r->setupMode = SM_RGB.*?\n        r->setupMode \|= SM_CULL;\n", f, re.S)
    assert m, "compute_regs: no sSetupMode lines"
    return m.group(0)


FILES = ("display/vcrdd_d3d.c", "display/vcrdd_3d.c", "display/vcrdd_3d.h", "display/vcrdd_2d.c")


def _new_tree():
    return {rel: (KMD / rel).read_text(encoding="latin-1") for rel in FILES}, KMD


def _base_tree(dst):
    """BASE's include/, common/ and display/ under dst, or None when this clone lacks it"""
    r = subprocess.run(["git", "-C", str(REPO), "archive", "--format=tar", BASE,
                        f"{KMD_REL}/include", f"{KMD_REL}/common", f"{KMD_REL}/display"],
                       capture_output=True)
    if r.returncode != 0:
        return None
    with tarfile.open(fileobj=io.BytesIO(r.stdout)) as t:
        try:
            t.extractall(dst, filter="data")
        except TypeError:                   # a Python without extraction filters
            t.extractall(dst)
    root = Path(dst) / KMD_REL
    return {rel: (root / rel).read_text(encoding="latin-1") for rel in FILES}, root


# ---- the program -------------------------------------------------------------------------

COMMON_H = r'''
/* the interface between the model (model.c) and the two sides (drv_*.c) */
#ifndef H_H
#define H_H
typedef unsigned int hu32;
/* a register write, a status read, a DP2 command's start, a call's start; proof 3's
 * engine reset (the FIFO guard's recovery), and a write that reset discarded */
enum { T_W = 1, T_R = 2, T_M = 3, T_C = 4, T_X = 5, T_D = 6 };
typedef struct { int k; hu32 off, val; } tr_ent;
#define TRMAX (1 << 17)
extern tr_ent g_tr[TRMAX];
extern int g_ntr;
void tr_add(int k, hu32 off, hu32 val);
void chip_write(hu32 off, hu32 val);
hu32 chip_read(hu32 off);
void chip_reset(int again);
typedef struct { hu32 lv, code, a, b, c, d; char msg[128]; char full[512]; } hlog;
#define LGMAX 64
extern hlog g_lg[LGMAX];
extern int g_nlg;
void lg_add(hu32 lv, hu32 code, hu32 a, hu32 b, hu32 c, hu32 d, const char *msg, const char *full);
#define HV_STRIDE_MAX 44
#define HV_MAX 128
#define HCMD_MAX 4096
typedef struct {
    unsigned char cmds[2][HCMD_MAX];
    hu32 len[2], ncalls;
    unsigned char vb[HV_MAX * HV_STRIDE_MAX];
    hu32 nverts, stride, stages, word, absent, prof_on, cf_on, period, stall_at;
    hu32 xstart[2];     /* the builder's command index where each call begins */
    hu32 recover;       /* proof 3: how many stalls the FIFO guard recovers (0: a stall gives up) */
    hu32 restall;       /* proof 3: after a recovery the chip stalls again this many writes on */
} hcase;
typedef struct {
    hu32 rc[2], prepared, d3d_fast, fs_default;
    hu32 tris, payload, vtx_sent, prof_tris, g2d_ok, busy, give_ups, pk3, dp2s;
    hu32 cs_cmds[8], cs_tris[8], st[6], au[6], cs_first, cs_mid;
    hu32 live[4];       /* part A sent: prims, tris, vertices, S/W trips (0 on the base side) */
    hu32 recov;         /* proof 3: the stalls the guard recovered (after live[]: not in h_res) */
    hu32 blive[4];      /* part B sent: lists, tris, vertices, S/W trips (0 where it is absent) */
} hres;
int run_base(const hcase *k, hres *r);
int run_new(const hcase *k, hres *r);
#endif
'''

DRV_C = r'''
/* ONE SIDE of the proof: the driver's TRUE functions from one tree (the base
 * commit, or this one), pasted in by tests/python/test_vcr_kmd_strip_a.py,
 * around what is faked - the chip (w3/regrd: model.c's traced PCI FIFO), the
 * give-up, the log, the callees of prepare() that are not the drawing path
 * (compute_regs: every handle a usable texture, with compute_regs' own
 * sSetupMode lines pasted in; the target and state sends: room first, the
 * state's sSetupMode write as the true VcrDd3dState writes it) and the stubs
 * ctx_free() calls. Everything here is static but RUN_NAME. */
#pragma GCC diagnostic ignored "-Wunused-function"
#include <stdio.h>
#include <string.h>
#include <stdarg.h>
#include "h.h"
#include "vcr_fmt.h"
#include "vcr_fog.h"
#include "vcr_log.h"
#include "vcr_events.h"
#include "vcr_ioctl.h"
#include "vcr_3dregs.h"
#include "vcr_3dseq.h"
#include "vcr_prof.h"
#include "vcr_fifocredit.h"
#include "vcr_vtxplan.h"
#include "vcr_cmdfifo.h"
#include "vcr_legacyrs.h"
#include "vcr_3dstrip.h"

typedef unsigned int ULONG;
typedef unsigned int DWORD;
typedef unsigned short WORD;
typedef unsigned char UCHAR;
typedef unsigned char BYTE;
typedef int BOOL;
typedef int HRESULT;
typedef DWORD *LPDWORD;
typedef void *PVOID;
typedef void *PDD_SURFACE_LOCAL;
typedef void *PDD_DIRECTDRAW_LOCAL;
#define TRUE 1
#define FALSE 0
/* the DX7 DDK's values (d3dtypes.h, d3dnthal.h) */
#define D3DRENDERSTATE_TEXTUREHANDLE 1
#define D3DRENDERSTATE_ZENABLE 7
#define D3DRENDERSTATE_FILLMODE 8
#define D3DRENDERSTATE_SHADEMODE 9
#define D3DRENDERSTATE_CULLMODE 22
#define D3DRENDERSTATE_FOGENABLE 28
#define D3DSHADE_FLAT 1
#define D3DSHADE_GOURAUD 2
#define D3DSHADE_PHONG 3
#define D3DFILL_POINT 1
#define D3DFILL_WIREFRAME 2
#define D3DFILL_SOLID 3
#define D3DCULL_NONE 1
#define D3DCULL_CW 2
#define D3DCULL_CCW 3
#define D3DTSS_TEXCOORDINDEX 11
#define D3DNTDP2OP_INDEXEDTRIANGLELIST 3
#define D3DNTDP2OP_RENDERSTATE 8
#define D3DNTDP2OP_TRIANGLELIST 18
#define D3DNTDP2OP_TRIANGLESTRIP 19
#define D3DNTDP2OP_INDEXEDTRIANGLESTRIP 20
#define D3DNTDP2OP_TRIANGLEFAN 21
#define D3DNTDP2OP_INDEXEDTRIANGLEFAN 22
#define D3DNTDP2OP_TRIANGLEFAN_IMM 23
#define D3DNTDP2OP_INDEXEDTRIANGLELIST2 26
/*@CONSTS@*/
#define SPIN_CAP 4096u          /* vcrdd_2d.c's is 2000000: it only bounds how long a stall spins */

typedef struct VCR_PDEV {
    ULONG g2d_ok, g2d_busy, g2d_fifo_full, napalm, prof_on, d3d_fast, d3d_base, trt;
    vcr_prof prof;
    vcr_credit cr;
    ULONG vtx_sent;
    vcr_cf cf;
} VCR_PDEV;
/*@TYPES@*/

static VCR_PDEV P;
static vcr_d3dctx g_ctx[MAX_CTX];
static ULONG g_vcr_eng_resets, g_tex_writes;
static int give_ups, pk3_calls, recover_left, recoveries;

/* the chip: model.c's traced FIFO. regrd is vcrdd_2d.c's rd(pd, off),
 * renamed - vcrdd_d3d.c's rd(p) reads the command stream */
static void w3(VCR_PDEV *pd, ULONG off, ULONG v) { (void)pd; chip_write(off, v); }
static ULONG regrd(VCR_PDEV *pd, ULONG off) { (void)pd; return chip_read(off); }
/* the give-up (vcrdd_2d.c give_up): the credit dropped, then the engine off.
 * In proof 3 (k->recover) the stall is one the G01 FIFO guard RECOVERS -
 * give_up's VCR_FG_RESET branch: the engine reset, the stalled operation
 * dropped, the engine kept on. Of VcrDdEngineWasReset, what the drawing
 * path reads: g2d_busy clear, the credit stale with the PDEV's full count,
 * g_vcr_eng_resets moved (prepare() then re-sends target and state); the
 * reset itself is model.c's chip_reset (the PCI FIFO emptied, what it held
 * discarded). Not here: fog_valid (this harness loads no fog table), the 64
 * status reads that learn the free count again (31 either way) and the
 * guard's own log lines (proof 3 reads no log) */
static void give_up(VCR_PDEV *pd, ULONG why, ULONG status)
{
    (void)why;
    (void)status;
    vcr_cr_drop(&pd->cr);
    if (recover_left > 0) {
        recover_left--;
        recoveries++;
        pd->g2d_busy = 0;
        vcr_cr_reserve_stale(&pd->cr);
        pd->cr.full = pd->g2d_fifo_full;
        g_vcr_eng_resets++;
        chip_reset(recover_left > 0);
        return;
    }
    pd->g2d_ok = 0;
    give_ups++;
}
/* the log: what the ring keeps (msg), and the whole line */
static void VcrDd(ULONG lv, ULONG code, ULONG a, ULONG b, ULONG c, ULONG d, const char *fmt, ...)
{
    char msg[VCR_LOG_MSG_LEN], full[512];
    va_list ap;
    va_start(ap, fmt);
    vcr_vsnprintf(msg, sizeof msg, fmt, ap);
    va_end(ap);
    va_start(ap, fmt);
    vcr_vsnprintf(full, sizeof full, fmt, ap);
    va_end(ap);
    lg_add(lv, code, a, b, c, d, msg, full);
}
/* the Direct3D command FIFO: never armed here - a call is a failure */
static BOOL VcrDdCfDisarm(VCR_PDEV *pd, ULONG why) { (void)pd; (void)why; pk3_calls++; return FALSE; }
static BOOL VcrDdCfStageRoom(VCR_PDEV *pd, ULONG n) { (void)pd; (void)n; pk3_calls++; return FALSE; }
static BOOL tri_pk3(VCR_PDEV *pd, const vcr3d_draw *d, const UCHAR *a, const UCHAR *b,
                    const UCHAR *c)
{ (void)pd; (void)d; (void)a; (void)b; (void)c; pk3_calls++; return FALSE; }
/* prepare()'s callees off the drawing path: nothing armed */
static void trt_check(dp2walk *w) { (void)w; }
static void flip_check(dp2walk *w) { (void)w; }
static BOOL baseline(dp2walk *w) { (void)w; return TRUE; }
static void flush_written(vcr_d3dctx *c, PDD_SURFACE_LOCAL s) { (void)c; (void)s; }
/* compute_regs: every texture handle one the chip takes; the sSetupMode
 * lines are compute_regs' own */
static void compute_regs(vcr_d3dctx *c)
{
    vcr3d_regs *r = &c->regs;
    int tex = c->tex_handle != 0, two = tex && c->tex_handle1 != 0;
    DWORD cull = c->rs[D3DRENDERSTATE_CULLMODE];
    memset(r, 0, sizeof *r);
    r->fbzColorPath = 0x0c000035u | (tex ? CP_TEXTURE : 0u);
    r->fbzMode = 0x00000310u | (c->rs[D3DRENDERSTATE_ZENABLE] ? 0x10u : 0u);
    r->textured = (ULONG)tex;
    r->textured1 = (ULONG)two;
    r->textureMode = tex ? 0x0824u : 0u;
    c->tex_ok = (ULONG)tex;
    c->tex_w = 64;
    c->tex_h = 32;
    c->tex1_w = 16;
    c->tex1_h = 128;
    c->fog_vertex = c->rs[D3DRENDERSTATE_FOGENABLE] != 0;
/*@SETUPMODE@*/
    c->dirty = 0;
}
static BOOL VcrDd3dRoom(VCR_PDEV *pd, ULONG n);
/* the target and the state, room first; the state's sSetupMode write is
 * the true VcrDd3dState's line (pinned by the test) */
static BOOL VcrDd3dTarget(VCR_PDEV *pd, const vcr3d_target *t)
{
    if (!VcrDd3dRoom(pd, 7))
        return FALSE;
    w3(pd, 0x1ec, t->rt_off);           /* stand-ins: colBufferAddr, auxBufferAddr */
    w3(pd, 0x1f4, t->z_off);
    return TRUE;
}
static BOOL VcrDd3dState(VCR_PDEV *pd, const vcr3d_regs *r)
{
    if (!VcrDd3dRoom(pd, 12))
        return FALSE;
    w3(pd, V3D_FBZCOLORPATH, r->fbzColorPath);
    w3(pd, V3D_FBZMODE, r->fbzMode);
    w3(pd, V3D_SSETUPMODE, r->setupMode);
    w3(pd, V3D_TMU0 + V3D_TEXTUREMODE, r->textureMode);
    return TRUE;
}
/* ctx_free()'s other callees */
static void VcrDd2dSync(VCR_PDEV *pd) { (void)pd; }
static void VcrDdTrtCtxGone(VCR_PDEV *pd, ULONG ctx) { (void)pd; (void)ctx; }
static void VcrDdProfLog(VCR_PDEV *pd, const char *at) { (void)pd; (void)at; }
static void EngFreeMem(PVOID p) { (void)p; }

/*@FUNCS@*/

/* the walk around this side's TRUE cases: the header as walk() reads it; the
 * start of every command is marked in the trace for the model */
static int walk_mini(dp2walk *w, const UCHAR *cmds, ULONG len)
{
    const UCHAR *p = cmds, *end = cmds + len;
    vcr_d3dctx *c = w->c;
    cs_prim cp;
    LPDWORD rstates = NULL;
    while (p < end) {
        BYTE op;
        ULONG n, i;
        NEED(4);
        op = p[0];
        n = rw(p + 2);
        p += 4;
        tr_add(T_M, op, n);
        switch (op) {
/*@RS@*/
/*@CASES@*/
        default:
            return -2;
        }
    }
    return 0;
bad:
    return -1;
}

/* one context, one or two DP2 calls - as D3d_DrawPrimitives2 sets the walk up */
int RUN_NAME(const hcase *k, hres *r)
{
    vcr_d3dctx *c = &g_ctx[3];
    ULONG call, i;
    memset(r, 0, sizeof *r);
    memset(&P, 0, sizeof P);
    P.g2d_ok = 1;
    P.g2d_fifo_full = 31;
    P.napalm = 1;
    P.prof_on = k->prof_on;
    give_ups = pk3_calls = recoveries = 0;
    recover_left = (int)k->recover;
    g_vcr_eng_resets = 0;               /* as when this context was created */
    fast_arm(&P, k->absent ? VCR_FS_DEFAULT : k->word);     /* the TRUE arming */
    r->d3d_fast = P.d3d_fast;
    r->fs_default = VCR_FS_DEFAULT;
    P.cf.on = k->cf_on;
    memset(c, 0, sizeof *c);
    c->in_use = 1;
    c->pd = &P;
    c->rs[D3DRENDERSTATE_CULLMODE] = D3DCULL_CCW;           /* ctx_defaults */
    c->tex_handle = k->stages >= 1 ? 5 : 0;
    c->tex_handle1 = k->stages >= 2 ? 9 : 0;
    c->tss1[D3DTSS_TEXCOORDINDEX] = k->stages >= 2 ? 1 : 0;
    c->dirty = 1;
    c->target.fmt = VCR_RT_16;
    c->target.rt_off = 0x00100000u;
    c->target.rt_pitch = 2048;
    c->target.z_off = 0x00300000u;
    c->target.z_pitch = 2048;
    c->target.z_on = 1;
    c->target.width = 640;
    c->target.height = 480;
    for (call = 0; call < k->ncalls && call < 2; call++) {
        dp2walk w;
        vcr_cr_drop(&P.cr);             /* the credit lives inside one call */
        c->dp2s++;
        memset(&w, 0, sizeof w);
        w.c = c;
        w.vb = k->vb;
        w.nverts = k->nverts;
        w.stride = k->stride;
        w.set_off[0] = 24;
        w.set_off[1] = 32;
        w.nsets = 2;
        w.drawable = P.g2d_ok != 0;
        VcrDd3dDrawInit(&w.d, &c->target);
        w.d.diff_off = 16;
        w.d.tex_off = 24;
        w.d.spec_off = 20;
        tr_add(T_C, call, 0);
        r->rc[call] = (hu32)walk_mini(&w, k->cmds[call], k->len[call]);
        vcr_cr_drop(&P.cr);
        r->prepared = (hu32)w.prepared;
    }
    r->tris = c->tris;
    r->payload = c->payload;
    r->vtx_sent = P.vtx_sent;
    r->prof_tris = (hu32)P.prof.tris;
    r->g2d_ok = P.g2d_ok;
    r->busy = P.g2d_busy;
    r->give_ups = (hu32)give_ups;
    r->dp2s = c->dp2s;
    for (i = 0; i < 8; i++) {
        r->cs_cmds[i] = c->cs_cmds[i];
        r->cs_tris[i] = c->cs_tris[i];
    }
    r->st[0] = c->st_prims; r->st[1] = c->st_tris; r->st[2] = c->st_verts;
    r->st[3] = c->st_modes; r->st[4] = c->st_ref_state; r->st[5] = c->st_ref_range;
    r->au[0] = c->au_tris; r->au[1] = c->au_start; r->au[2] = c->au_cont;
    r->au[3] = c->au_modes; r->au[4] = c->au_cull; r->au[5] = c->au_refused;
    r->cs_first = c->cs_first;
    r->cs_mid = c->cs_mid;
#ifdef HAVE_PART_A
    r->live[0] = c->st_live_prims; r->live[1] = c->st_live_tris;
    r->live[2] = c->st_live_verts; r->live[3] = c->st_live_trips;
#endif
#ifdef HAVE_PART_B
    r->blive[0] = c->au_live_prims; r->blive[1] = c->au_live_tris;
    r->blive[2] = c->au_live_verts; r->blive[3] = c->au_live_trips;
#endif
    ctx_free(c);                        /* 513 what 2, the census, 51, 34/35 */
    r->pk3 = (hu32)pk3_calls;
    r->recov = (hu32)recoveries;
    return 0;
}
'''

MODEL_C = r'''
/* the model: the traced PCI FIFO both sides write, the DP2 streams, an
 * INDEPENDENT model of the setup unit, and every check. A failure prints
 * "FAIL <category> ..." - the test reads the categories */
#include <stdio.h>
#include <string.h>
#include <stdarg.h>
#include <stdlib.h>
#include <math.h>
#include "h.h"
#include "vcr_fmt.c"
#include "vcr_fog.c"
#include "vcr_log.h"
#include "vcr_events.h"
#include "vcr_regs.h"
#include "vcr_3dregs.h"

tr_ent g_tr[TRMAX];
int g_ntr;
hlog g_lg[LGMAX];
int g_nlg;

/* ---- the PCI FIFO: 31 entries, an entry retired every `period` accesses (0:
 * at once); from write `stall_at` on, nothing more retires: the room loop
 * spins out and the engine is given up - or, in proof 3, the guard's reset
 * (chip_reset) empties it and, while recoveries are left, the chip stalls
 * again `restall` writes later ---- */
#define DEPTH 31u
static hu32 f_used, f_period, f_tick, f_stall_at, f_writes, f_stalled, f_restall;
void tr_add(int k, hu32 off, hu32 val)
{
    if (g_ntr < TRMAX) {
        g_tr[g_ntr].k = k;
        g_tr[g_ntr].off = off;
        g_tr[g_ntr].val = val;
    }
    g_ntr++;
}
static void f_step(void)
{
    if (f_stalled)
        return;
    if (!f_period) {
        f_used = 0;
        return;
    }
    if (++f_tick >= f_period) {
        f_tick = 0;
        if (f_used)
            f_used--;
    }
}
void chip_write(hu32 off, hu32 val)
{
    if (f_used < DEPTH)
        f_used++;
    tr_add(T_W, off, val);
    f_writes++;
    if (f_stall_at && f_writes >= f_stall_at)
        f_stalled = 1;
    f_step();
}
hu32 chip_read(hu32 off)
{
    hu32 s = DEPTH - f_used;
    if (off == VCR_R_PCIINIT0) {        /* pciInit0: the FIFO mark 10 (as the fastsetup model) */
        tr_add(T_R, off, 0x01841328u);
        return 0x01841328u;
    }
    tr_add(T_R, off, s);
    f_step();
    return s;
}
/* proof 3: the engine reset the FIFO guard's recovery runs (VcrHwResetEngine:
 * graphics core, FBI FIFO, 2D). The writes the PCI FIFO still held never
 * reach the setup unit - marked T_D, which the chip's view of the model
 * skips - and the setup unit starts again (T_X) */
void chip_reset(int again)
{
    int i = g_ntr < TRMAX ? g_ntr : TRMAX;
    hu32 q = f_used;
    while (q && i > 0) {
        i--;
        if (g_tr[i].k == T_W) {
            g_tr[i].k = T_D;
            q--;
        }
    }
    tr_add(T_X, f_used, 0);
    f_used = f_tick = f_stalled = 0;
    f_stall_at = again && f_restall ? f_writes + f_restall : 0;
}
void lg_add(hu32 lv, hu32 code, hu32 a, hu32 b, hu32 c, hu32 d, const char *msg, const char *full)
{
    if (g_nlg < LGMAX) {
        hlog *e = &g_lg[g_nlg];
        e->lv = lv; e->code = code; e->a = a; e->b = b; e->c = c; e->d = d;
        snprintf(e->msg, sizeof e->msg, "%s", msg);
        snprintf(e->full, sizeof e->full, "%s", full);
    }
    g_nlg++;
}

/* ---- checks ---- */
static int fails, quiet_from = 60, ncats;
static const char *cname = "", *cats[64];
static hu32 cword;
/* the first 60 failures in full; after that each category once more, so the
 * test still sees every category that failed */
static void fail(const char *cat, const char *fmt, ...)
{
    va_list ap;
    int i;
    fails++;
    if (fails > quiet_from) {
        for (i = 0; i < ncats; i++)
            if (!strcmp(cats[i], cat))
                return;
        if (ncats < 64)
            cats[ncats++] = cat;
        printf("FAIL %s (and more not printed)\n", cat);
        return;
    }
    printf("FAIL %s case=%s word=%x: ", cat, cname, cword);
    va_start(ap, fmt);
    vprintf(fmt, ap);
    va_end(ap);
    printf("\n");
}

/* ---- one run, kept ---- */
typedef struct {
    tr_ent *t;
    int n, nlg, stalled;
    hlog lg[LGMAX];
    hres r;
} snap;
static tr_ent BUF[4][TRMAX];
static void run(int side, const hcase *k, snap *s, int buf)
{
    int n;
    g_ntr = g_nlg = 0;
    f_used = f_tick = f_writes = f_stalled = 0;
    f_period = k->period;
    f_stall_at = k->stall_at;
    f_restall = k->restall;
#ifdef HAVE_BASE
    if (!side)
        run_base(k, &s->r);
    else
#endif
        run_new(k, &s->r);
    n = g_ntr < TRMAX ? g_ntr : TRMAX;
    memcpy(BUF[buf], g_tr, (size_t)n * sizeof(tr_ent));
    s->t = BUF[buf];
    s->n = g_ntr;
    memcpy(s->lg, g_lg, sizeof g_lg);
    s->nlg = g_nlg;
    s->stalled = (int)f_stalled;
    if (g_ntr >= TRMAX || g_nlg >= LGMAX)
        fail("HARNESS", "trace %d or log %d full", g_ntr, g_nlg);
}

typedef unsigned long long u64;
static u64 fnv(u64 h, hu32 v)
{
    int i;
    for (i = 0; i < 4; i++) {
        h ^= (v >> (8 * i)) & 0xffu;
        h *= 0x100000001b3ull;
    }
    return h;
}
static u64 fnvs(u64 h, const char *s)
{
    for (; *s; s++) {
        h ^= (unsigned char)*s;
        h *= 0x100000001b3ull;
    }
    return fnv(h, 0);
}
static u64 h_trace(const snap *s)
{
    u64 h = 1469598103934665603ull;
    int i;
    for (i = 0; i < s->n && i < TRMAX; i++)
        h = fnv(fnv(fnv(h, (hu32)s->t[i].k), s->t[i].off), s->t[i].val);
    return h;
}
/* the counters both trees have (live[] is this tree's alone) */
static u64 h_res(const hres *r)
{
    const hu32 *p = &r->rc[0];
    u64 h = 1469598103934665603ull;
    size_t i, n = (size_t)(&r->live[0] - p);
    for (i = 0; i < n; i++)
        h = fnv(h, p[i]);
    return h;
}
static u64 h_log(const snap *s)
{
    u64 h = 1469598103934665603ull;
    int i;
    for (i = 0; i < s->nlg && i < LGMAX; i++) {
        const hlog *e = &s->lg[i];
        h = fnv(fnv(fnv(fnv(fnv(fnv(h, e->lv), e->code), e->a), e->b), e->c), e->d);
        h = fnvs(fnvs(h, e->msg), e->full);
    }
    return h;
}

/* ---- the setup unit, register by register (independent of the driver) ---- */
typedef struct { int n; hu32 off[20], val[20]; } mvtx;
/* h: the vertex SET (sorted hashes); s: the vertices as the setup unit takes them - sorted by
 * sVy, a tie the higher slot first (86Box's voodoo_setup.c): its A (the start values) and the
 * (A, B, C) its gradients are taken in. Part A's proofs compare h; part B's compare s too */
typedef struct { u64 h[3], s[3]; int drawn, start, big, span, j; hu32 mode, raw; } mtri;
#define MSPAN 160
#define MTRI 8192
typedef struct {
    mtri tri[MTRI];
    int ntri, cmds, fan_marks, payload, mode_writes, mode_fan_writes, bad;
    int span_big[MSPAN], span_tris[MSPAN], span_cmds[MSPAN];
    hu32 final_mode;
    /* proof 3: engine resets seen; vertex commands after one before the state
     * was sent again (or a DRAW before its BEGIN); spans drawn on after a
     * reset that came after one of their triangles */
    int resets, stale;
    unsigned char span_mid[MSPAN];
} mrun;
static mrun MA, MB, MR;
/* the view: 0 - the driver's, every write it made as if the chip ran it; 1 -
 * the chip's, what a reset discarded (T_D) never ran */
static int m_chip;
static const hcase *MK;                 /* the case the model reads, for its command index */

static float fb(hu32 u) { union { hu32 u; float f; } x; x.u = u; return x.f; }
static int is_param(hu32 off) { return off >= V3D_SVX && off <= V3D_STOW1; }
static int is_st(hu32 off)
{
    return off == V3D_SSOW0 || off == V3D_STOW0 || off == V3D_SSOW1 || off == V3D_STOW1;
}
/* the model's own guard: a texture coordinate written past 256 in magnitude, or NaN */
static int big_word(hu32 off, hu32 val)
{
    float f = fb(val);
    return is_st(off) && (isnan(f) || fabsf(f) > 256.0f);
}
static u64 vhash(const mvtx *v)
{
    u64 h = 1469598103934665603ull;
    int i;
    for (i = 0; i < v->n; i++)
        h = fnv(fnv(h, v->off[i]), v->val[i]);
    return h;
}
static double vget(const mvtx *v, hu32 off, int *ok)
{
    int i;
    for (i = 0; i < v->n; i++)
        if (v->off[i] == off)
            return (double)fb(v->val[i]);
    *ok = 0;
    return 0.0;
}
/* a triangle set up from the three slots, in slot order: the area's sign, the
 * cull bits, the ping-pong */
static void form(mrun *m, const mvtx *slot, hu32 mode, unsigned *pp, int start, int span)
{
    int ok = 1, drawn, i, j;
    double x0 = vget(&slot[0], V3D_SVX, &ok), y0 = vget(&slot[0], V3D_SVY, &ok);
    double x1 = vget(&slot[1], V3D_SVX, &ok), y1 = vget(&slot[1], V3D_SVY, &ok);
    double x2 = vget(&slot[2], V3D_SVX, &ok), y2 = vget(&slot[2], V3D_SVY, &ok);
    double ar = (x1 - x0) * (y2 - y0) - (x2 - x0) * (y1 - y0);
    if (!ok || span < 0)
        m->bad++;
    drawn = ar != 0.0;
    if (drawn && (mode & SM_CULL)) {
        int neg = (mode & SM_CULL_NEGATIVE) != 0;
        if (!(mode & SM_NO_PINGPONG) && *pp)
            neg = !neg;
        if (neg ? ar < 0.0 : ar > 0.0)
            drawn = 0;
    }
    *pp = !*pp;
    if (m->ntri < MTRI) {
        mtri *t = &m->tri[m->ntri];
        double ys[3];
        int o3[3] = { 2, 1, 0 }, x;
        ys[0] = y0;
        ys[1] = y1;
        ys[2] = y2;
        for (i = 1; i < 3; i++)             /* the y sort: stable, from 2 1 0 */
            for (j = i; j > 0 && ys[o3[j]] < ys[o3[j - 1]]; j--) {
                x = o3[j];
                o3[j] = o3[j - 1];
                o3[j - 1] = x;
            }
        for (i = 0; i < 3; i++) {
            t->h[i] = vhash(&slot[i]);
            t->s[i] = vhash(&slot[o3[i]]);
        }
        for (i = 0; i < 2; i++)             /* the vertex SET: sorted */
            for (j = 0; j < 2 - i; j++)
                if (t->h[j] > t->h[j + 1]) {
                    u64 x = t->h[j];
                    t->h[j] = t->h[j + 1];
                    t->h[j + 1] = x;
                }
        t->drawn = drawn;
        t->start = start;
        t->span = span;
        t->big = span >= 0 && m->span_big[span];
        t->j = span >= 0 ? m->span_tris[span] : 0;
        t->mode = mode & ~SM_FAN;
        t->raw = mode;
    }
    if (span >= 0)
        m->span_tris[span]++;
    m->ntri++;
}
/* every write and marker in order: three physical slots with ages; a BEGIN
 * fills all three; a DRAW stores in the next fresh slot, then over the oldest
 * (a strip) or the second-oldest (a fan, SM_FAN); every vertex from the third
 * sets up a triangle. A span is one DP2 command, numbered as the builder made
 * it (a call's first marker is its xstart) */
static void model(const snap *s, mrun *m)
{
    hu32 mode = 0;
    mvtx cur, slot[3];
    unsigned age[3] = { 0, 0, 0 }, next_age = 0, held = 0, pp = 0;
    int i, since_begin = 0, in_state = 0, span = -1, next_x = 0, cur_big = 0;
    /* proof 3: after a reset the state must be sent and a BEGIN must come
     * before any vertex command; sSetupMode is the chip's again only once
     * written */
    int need_state = 0, need_begin = 0, mode_known = 1, x_span = -1, x_tris = 0;
    memset(m, 0, sizeof *m);
    memset(&cur, 0, sizeof cur);
    memset(slot, 0, sizeof slot);
    for (i = 0; i < s->n && i < TRMAX; i++) {
        const tr_ent *e = &s->t[i];
        int kind = e->k == T_D && !m_chip ? T_W : e->k;
        if (kind == T_X) {                  /* proof 3: the engine reset */
            m->resets++;
            cur.n = 0;
            cur_big = 0;
            held = next_age = pp = 0;
            since_begin = 0;
            in_state = 0;
            need_state = need_begin = 1;
            mode_known = 0;
            x_span = span;
            x_tris = span >= 0 ? m->span_tris[span] : 0;
            continue;
        }
        if (kind == T_M || kind == T_C) {
            if ((mode & SM_FAN) && mode_known)
                m->fan_marks++;
            x_span = -1;
            if (kind == T_C) {
                next_x = e->off < 2 ? (int)MK->xstart[e->off] : 0;
            } else {
                span = next_x < MSPAN ? next_x : -1;
                next_x++;
            }
            continue;
        }
        if (kind != T_W)
            continue;
        if (e->off == V3D_FBZCOLORPATH) {   /* a state send begins */
            in_state = 1;
            need_state = 0;
            continue;
        }
        if (e->off == V3D_SSETUPMODE) {
            mode = e->val;
            mode_known = 1;
            if (in_state) {
                in_state = 0;
            } else {
                m->payload++;               /* a mode write emit() sent */
                m->mode_writes++;
                if (mode & SM_FAN)
                    m->mode_fan_writes++;
            }
            continue;
        }
        if (is_param(e->off)) {
            if (cur.n < 20) {
                cur.off[cur.n] = e->off;
                cur.val[cur.n] = e->val;
                cur.n++;
            } else {
                m->bad++;
            }
            cur_big |= big_word(e->off, e->val);
            m->payload++;
            continue;
        }
        if (e->off == V3D_SBEGINTRICMD || e->off == V3D_SDRAWTRICMD) {
            if (need_state || (need_begin && e->off == V3D_SDRAWTRICMD))
                m->stale++;
            m->payload++;
            m->cmds++;
            if (span >= 0) {
                m->span_cmds[span]++;
                if (cur_big)
                    m->span_big[span] = 1;
            }
            if (e->off == V3D_SBEGINTRICMD) {
                need_begin = 0;
                slot[0] = slot[1] = slot[2] = cur;
                next_age = 0;
                age[0] = next_age++;
                held = 1;
                pp = 0;
                since_begin = 0;
            } else {
                unsigned k2, j, lo = 0, mid = 0;
                if (next_age < 3) {
                    k2 = next_age;
                } else {
                    for (j = 1; j < 3; j++)             /* the oldest slot */
                        if (age[j] < age[lo])
                            lo = j;
                    for (j = 0; j < 3; j++)             /* the second-oldest */
                        if (j != lo && (mid == lo || age[j] < age[mid]))
                            mid = j;
                    k2 = (mode & SM_FAN) ? mid : lo;
                }
                slot[k2] = cur;
                age[k2] = next_age++;
                since_begin++;
                if (++held == 3) {
                    form(m, slot, mode, &pp, since_begin == 2, span);
                    held = 2;
                    if (span >= 0 && span == x_span && x_tris > 0)
                        m->span_mid[span] = 1;      /* drawn on after a mid-primitive reset */
                }
            }
            cur.n = 0;
            cur_big = 0;
            continue;
        }
        /* any other write: the target, the state's other registers */
    }
    m->final_mode = mode;
    if ((mode & SM_FAN) && mode_known)
        m->fan_marks++;                     /* the end of the run */
}

/* ---- the streams, and what the builder knows of each command ---- */
typedef struct { hu32 op, n, elig; } hcmd;
static hcase K;
static hcmd X[MSPAN];
static int nx;
static hu32 bshade, bfill, bcall;
static unsigned char *bp;
static hu32 bn;
static hu32 rng = 0x2545f491u;
static hu32 rnd(void) { rng ^= rng << 13; rng ^= rng >> 17; rng ^= rng << 5; return rng; }

static void put8(hu32 v) { if (bn < HCMD_MAX) bp[bn] = (unsigned char)v; bn++; }
static void put16(hu32 v) { put8(v & 0xff); put8((v >> 8) & 0xff); }
static void put32(hu32 v) { put16(v & 0xffff); put16(v >> 16); }
static void hdr(hu32 op, hu32 n) { put8(op); put8(0); put16(n); }
static void ex(hu32 op, hu32 n, hu32 elig)
{
    if (nx < MSPAN) {
        X[nx].op = op;
        X[nx].n = n;
        X[nx].elig = elig;
    }
    nx++;
}
/* part A's state test (strip_ok), as the builder set the states */
static int b_ok(void) { return bshade != 1 && bfill != 1 && bfill != 2; }
static void b_begin(hu32 nverts, hu32 stride, hu32 stages)
{
    memset(&K, 0, sizeof K);
    K.nverts = nverts;
    K.stride = stride;
    K.stages = stages;
    K.ncalls = 1;
    nx = 0;
    bshade = bfill = 0;
    bcall = 0;
    bp = K.cmds[0];
    bn = 0;
}
static void b_call(void)              /* the second DP2 call on the same context */
{
    K.len[bcall] = bn;
    K.xstart[1] = (hu32)nx;
    bcall = 1;
    K.ncalls = 2;
    bp = K.cmds[1];
    bn = 0;
}
static void b_end(void) { K.len[bcall] = bn > HCMD_MAX ? HCMD_MAX : bn; }
static void b_rs(hu32 st, hu32 v)
{
    hdr(8, 1);
    put32(st);
    put32(v);
    ex(8, 1, 0);
    if (st == 9)
        bshade = v;
    if (st == 8)
        bfill = v;
}
static void b_sf(hu32 op, hu32 s, hu32 n)        /* TRIANGLESTRIP 19, TRIANGLEFAN 21 */
{
    hdr(op, n);
    put16(s);
    ex(op, n, b_ok() && n && s + n + 1 < K.nverts);
}
static void b_list(hu32 s, hu32 n)                 /* TRIANGLELIST 18 */
{
    hdr(18, n);
    put16(s);
    ex(18, n, 0);
}
static void b_ix(hu32 op, hu32 s, hu32 n, const hu32 *ix)   /* INDEXEDTRIANGLESTRIP 20 / FAN 22 */
{
    hu32 j, in = 1;
    hdr(op, n);
    put16(s);
    for (j = 0; j < n + 2; j++) {
        put16(ix[j]);
        in = in && s + ix[j] < K.nverts;
    }
    ex(op, n, b_ok() && n && in);
}
static void b_il(hu32 n, const hu32 *ix)           /* INDEXEDTRIANGLELIST 3 */
{
    hu32 j;
    hdr(3, n);
    for (j = 0; j < n; j++) {
        put16(ix[3 * j]);
        put16(ix[3 * j + 1]);
        put16(ix[3 * j + 2]);
        put16(0);
    }
    ex(3, n, 0);
}
static void b_il2(hu32 s, hu32 n, const hu32 *ix)  /* INDEXEDTRIANGLELIST2 26 */
{
    hu32 j;
    hdr(26, n);
    put16(s);
    for (j = 0; j < 3 * n; j++)
        put16(ix[j]);
    ex(26, n, 0);
}
static void b_imm(hu32 n, const hu32 *vi)          /* TRIANGLEFAN_IMM 23 */
{
    hu32 j, b;
    hdr(23, n);
    put32(0);                                       /* edge flags */
    while (bn & 3)
        put8(0);                                    /* DWORD aligned */
    for (j = 0; j < n + 2; j++)
        for (b = 0; b < K.stride; b++)
            put8(K.vb[(vi[j] % (K.nverts ? K.nverts : 1)) * K.stride + b]);
    ex(23, n, b_ok() && n && K.stride);
}

/* ---- vertices: XYZRHW | DIFFUSE | SPECULAR | TEX2 (40 bytes; 44 with a pad) ---- */
typedef struct { float x, y, z, rhw; hu32 diff, spec; float u0, v0, u1, v1; } hvtx;
static void v_put(hu32 i, const hvtx *v) { memcpy(K.vb + i * K.stride, v, sizeof *v); }
static void v_get(hu32 i, hvtx *v) { memcpy(v, K.vb + i * K.stride, sizeof *v); }
static void v_random(int bigs)
{
    hu32 i;
    for (i = 0; i < K.nverts; i++) {
        hvtx v;
        v.x = (float)(rnd() % 2560) * 0.25f;
        v.y = (float)(rnd() % 1920) * 0.25f;
        v.z = (float)(rnd() % 1000) * 0.001f;
        v.rhw = 0.125f + (float)(rnd() % 896) * (1.0f / 1024.0f);
        v.diff = rnd();
        v.spec = rnd();
        v.u0 = (float)(rnd() % 1024) * (1.0f / 1024.0f);
        v.v0 = (float)(rnd() % 1024) * (1.0f / 1024.0f);
        v.u1 = (float)(rnd() % 1024) * (1.0f / 1024.0f);
        v.v1 = (float)(rnd() % 1024) * (1.0f / 1024.0f);
        if (bigs && rnd() % 100 < 8) {               /* a coordinate the guard must see */
            hu32 w = rnd() % 6;
            float f = 1.5f + (float)(rnd() % 64) * 0.125f;
            if (rnd() % 3 == 0)
                f = -f;
            if (w == 0) v.u0 = f; else if (w == 1) v.v0 = 2.0f * f; else if (w == 2) v.u1 = 8.0f * f;
            else if (w == 3) v.v1 = f;
            else if (w == 4) v.u0 = rnd() & 1 ? INFINITY : -INFINITY;
            else v.v1 = NAN;
            v.rhw = 1.0f;
        }
        v_put(i, &v);
    }
}
/* a vertex whose stage-0 S/W (u0 * 256 * rhw - TMU0 takes set 0 with fewer than two stages,
 * set 1 with two) is exactly `s` */
static void v_s0(hu32 i, float s)
{
    hvtx v;
    v_get(i, &v);
    v.rhw = 1.0f;
    if (K.stages >= 2)
        v.u1 = s / 256.0f;
    else
        v.u0 = s / 256.0f;
    v_put(i, &v);
}
/* stage 1's T/W (TMU1 takes set 0; t_scale1 is 256): exactly `t` */
static void v_t1(hu32 i, float t)
{
    hvtx v;
    v_get(i, &v);
    v.rhw = 1.0f;
    v.v0 = t / 256.0f;
    v_put(i, &v);
}

/* ---- the words ---- */
#define FS_STRIP 0x04u
#define FS_AUTOSTRIP 0x08u
#define FS_NOGUARD 0x100u
/* fast_arm's rule (since 2026-12-24 bit 3 is implemented: part B, NOGUARD with bit 2 or 3).
 * Every word below has bit 3 CLEAR - part B is test_vcr_kmd_strip_b.py's - so the base
 * tree, which had no bit 3, is still the whole answer for each of them */
static hu32 armed_new(hu32 w)
{
    hu32 f = w & 0x17fu;
    if (!(f & 0x02u))
        f &= ~0x60u;
    if (!(f & (FS_STRIP | FS_AUTOSTRIP)))
        f &= ~FS_NOGUARD;
    return f;
}
/* bit 2 clear (and bit 3): 0x200 a free bit, 0x183 and 0xfffffff3 every other */
static const hu32 P1W[] = { 0x00, 0x01, 0x02, 0x03, 0x200, 0x10, 0x11, 0x12, 0x13, 0x22, 0x42,
                            0x53, 0x80, 0x100, 0x111, 0x183, 0xfffffff3u };
/* bit 2 set, bit 3 clear: 0x24 (VERIFY without the credit), 0x37, 0xfffffff7 every other */
static const hu32 P2W[] = { 0x04, 0x05, 0x06, 0x07, 0x24, 0x14, 0x15, 0x16, 0x17, 0x37, 0x26,
                            0x56, 0x84, 0x104, 0x115, 0x117, 0xfffffff7u };
#define NP1 (int)(sizeof P1W / sizeof P1W[0])
#define NP2 (int)(sizeof P2W / sizeof P2W[0])
static int have_base;
static snap SA, SB, SC;
/* what the proofs exercised - the test asserts each is well above zero */
static struct {
    long p1, p1_base, p2, live, cont, cont_cull_drawn, cont_culled, fan_cont, trips, gave, gave_live,
        refused, mode_writes;
    /* proof 3, [0] the three-vertex path and [1] bit 2: stalls recovered, triangles lost
     * (the driver's view; the chip's), the most the chip lost to ONE recovery, and spans
     * drawn on after a reset in their middle */
    long p3, recov[2], lost[2], chip_lost[2], chip1[2], rec_mid;
} ST;

/* ---- proof 1: bit 2 clear (or the value absent) - the base tree's run, exactly ---- */
static void proof1(hu32 word, int absent)
{
    hu32 w0 = K.word, a0 = K.absent;
    int i;
    K.word = word;
    K.absent = (hu32)absent;
    cword = absent ? 0xabu : word;
    run(1, &K, &SB, 1);
    if (SB.r.live[0] || SB.r.live[1] || SB.r.live[2] || SB.r.live[3])
        fail("P1_LIVE", "part A sent with bit 2 clear: %u prims", SB.r.live[0]);
    if (SB.r.blive[0] || SB.r.blive[1] || SB.r.blive[2] || SB.r.blive[3])
        fail("P1_LIVE", "part B sent with bit 3 clear: %u lists", SB.r.blive[0]);
    for (i = 0; i < SB.nlg && i < LGMAX; i++)
        if (SB.lg[i].code == VCR_EV_DD_D3D && SB.lg[i].a >= 51 && SB.lg[i].a <= 54)
            fail("P1_LOG", "513 what %u with bits 2 and 3 clear: %s", SB.lg[i].a, SB.lg[i].msg);
    if (absent && SB.r.fs_default != 0x11u)
        fail("P1_DEFAULT", "VCR_FS_DEFAULT is %x", SB.r.fs_default);
    printf("D %s %x %d %016llx %d %016llx %016llx\n", cname, word, absent, h_trace(&SB), SB.n,
           h_res(&SB.r), h_log(&SB));
    ST.p1++;
    if (have_base) {
        ST.p1_base++;
        run(0, &K, &SA, 0);
        printf("E %s %x %d %016llx %d %016llx %016llx\n", cname, word, absent, h_trace(&SA), SA.n,
               h_res(&SA.r), h_log(&SA));
        if (SA.n != SB.n) {
            fail("P1_TRACE", "%d entries on the base tree, %d here", SA.n, SB.n);
        } else {
            for (i = 0; i < SA.n && i < TRMAX; i++)
                if (SA.t[i].k != SB.t[i].k || SA.t[i].off != SB.t[i].off || SA.t[i].val != SB.t[i].val) {
                    fail("P1_TRACE", "entry %d: base %d %x %x, here %d %x %x", i, SA.t[i].k,
                         SA.t[i].off, SA.t[i].val, SB.t[i].k, SB.t[i].off, SB.t[i].val);
                    break;
                }
        }
        if (h_res(&SA.r) != h_res(&SB.r))
            fail("P1_RES", "counters: tris %u/%u payload %u/%u fast %x/%x st %u/%u", SA.r.tris,
                 SB.r.tris, SA.r.payload, SB.r.payload, SA.r.d3d_fast, SB.r.d3d_fast, SA.r.st[2],
                 SB.r.st[2]);
        if (SA.nlg != SB.nlg) {
            fail("P1_LOG", "%d lines on the base tree, %d here", SA.nlg, SB.nlg);
        } else {
            for (i = 0; i < SA.nlg && i < LGMAX; i++)
                if (strcmp(SA.lg[i].full, SB.lg[i].full) || SA.lg[i].a != SB.lg[i].a ||
                    SA.lg[i].b != SB.lg[i].b || SA.lg[i].c != SB.lg[i].c || SA.lg[i].d != SB.lg[i].d) {
                    fail("P1_LOG", "line %d: base \"%s\", here \"%s\"", i, SA.lg[i].full, SB.lg[i].full);
                    break;
                }
        }
    }
    K.word = w0;
    K.absent = a0;
}

/* ---- proof 2: bit 2 set - the same triangles as the three-vertex stream ---- */
static int span_live(int sp, hu32 word)
{
    return sp >= 0 && sp < nx && sp < MSPAN && X[sp].elig && (armed_new(word) & FS_STRIP) &&
           !K.cf_on;
}
static int same_tri(const mtri *a, const mtri *b)
{
    return a->h[0] == b->h[0] && a->h[1] == b->h[1] && a->h[2] == b->h[2] && a->drawn == b->drawn &&
           a->mode == b->mode && a->span == b->span;
}
static int same_trace(const snap *a, const snap *b)
{
    return a->n == b->n && !memcmp(a->t, b->t, (size_t)(a->n < TRMAX ? a->n : TRMAX) * sizeof(tr_ent));
}
static void proof2(hu32 word, const char *count_name)
{
    hu32 w0 = K.word;
    int i, sp, any_live = 0, guard = !(word & FS_NOGUARD), live_spans = 0, big_live = 0;
    int live_tris = 0, live_cmds = 0, gave;
    K.word = word;
    K.absent = 0;
    cword = word;
    MK = &K;
    run(1, &K, &SB, 1);                     /* bit 2 */
    K.word = word & ~(FS_STRIP | FS_NOGUARD);
    run(1, &K, &SC, 2);                     /* the three-vertex stream, this tree */
    K.word = word;
    gave = SB.r.give_ups || SC.r.give_ups;
    ST.p2++;
    ST.gave += gave;
    ST.gave_live += gave && SB.r.live[0];
    if (SB.r.d3d_fast != armed_new(word))
        fail("P2_ARM", "armed %x, want %x", SB.r.d3d_fast, armed_new(word));
    if (SB.r.pk3 || SC.r.pk3)
        fail("P2_CF", "the command FIFO was called");
    if (have_base) {                        /* the base tree ignores bit 2: it IS the old stream */
        run(0, &K, &SA, 0);
        if (!same_trace(&SA, &SC))
            fail("P2_BASE", "the base tree's stream with bit 2 is not this tree's with it clear");
    }
    model(&SB, &MB);
    model(&SC, &MA);
    if (MA.bad || MB.bad)
        fail("P2_MODEL", "a vertex without x/y, or outside a command: %d %d", MA.bad, MB.bad);
    /* what emit() counted (513 what 35) is what was written - mode words included */
    if (MB.payload != (int)SB.r.payload)
        fail("P2_PAYLOAD", "payload %u counted, %d written", SB.r.payload, MB.payload);
    if ((SC.r.d3d_fast || K.prof_on) && MA.payload != (int)SC.r.payload)
        fail("P2_PAYLOAD", "reference payload %u counted, %d written", SC.r.payload, MA.payload);
    /* the 513 what 51 / 52 lines */
    {
        int n51 = 0, n52 = 0;
        for (i = 0; i < SB.nlg && i < LGMAX; i++) {
            const hlog *e = &SB.lg[i];
            if (e->code != VCR_EV_DD_D3D || (e->a != 51 && e->a != 52))
                continue;
            if (strcmp(e->msg, e->full) || strlen(e->full) > 95)
                fail("P2_LOG", "a line the ring cuts: %s", e->full);
            if (e->a == 52) {
                n52++;
                if (e->b != SB.r.d3d_fast || e->c != word || e->d != (hu32)guard)
                    fail("P2_LOG", "52: %x %x %u", e->b, e->c, e->d);
            } else {
                n51++;
                if (e->c != SB.r.live[1] || e->d != SB.r.live[2])
                    fail("P2_LOG", "51: %u %u", e->c, e->d);
            }
        }
        if (n52 != 1 || n51 != (SB.r.live[0] != 0))
            fail("P2_LOG", "%d lines 52 (want 1), %d lines 51 (want %d)", n52, n51, SB.r.live[0] != 0);
        for (i = 0; i < SB.nlg && i < LGMAX; i++)       /* bit 3 clear: part B says nothing */
            if (SB.lg[i].code == VCR_EV_DD_D3D && (SB.lg[i].a == 53 || SB.lg[i].a == 54))
                fail("P2_LOG", "513 what %u with bit 3 clear: %s", SB.lg[i].a, SB.lg[i].msg);
        if (SB.r.blive[0] || SB.r.blive[1] || SB.r.blive[2] || SB.r.blive[3])
            fail("P2_LOG", "part B sent with bit 3 clear: %u lists", SB.r.blive[0]);
    }
    if (gave) {                             /* the engine given up part-way: once, and off */
        if (SB.r.give_ups > 1 || SC.r.give_ups > 1 || !SB.r.give_ups != !!SB.r.g2d_ok ||
            !SC.r.give_ups != !!SC.r.g2d_ok)
            fail("P2_STALL", "%u/%u give-ups, engine %u/%u", SB.r.give_ups, SC.r.give_ups,
                 SB.r.g2d_ok, SC.r.g2d_ok);
        if ((MB.final_mode & SM_FAN) && SB.r.prepared)
            fail("P2_STALL", "the fan bit left on and the walk still prepared");
        goto done;
    }
    /* the reference is the three-vertex path: STARTs only, the fan bit never */
    for (i = 0; i < MA.ntri && i < MTRI; i++)
        if (!MA.tri[i].start || (MA.tri[i].raw & SM_FAN)) {
            fail("P2_REF", "the three-vertex stream continued a triangle (%d)", i);
            break;
        }
    if (MA.fan_marks || MA.mode_writes)
        fail("P2_REF", "the three-vertex stream wrote sSetupMode outside a state send");
    if (MB.fan_marks)
        fail("P2_FAN", "sSetupMode's fan bit on at %d command or call boundaries", MB.fan_marks);
    if (MA.ntri != MB.ntri) {
        fail("P2_TRIS", "%d triangles; the three-vertex stream %d", MB.ntri, MA.ntri);
    } else {
        for (i = 0; i < MA.ntri && i < MTRI; i++)
            if (!same_tri(&MA.tri[i], &MB.tri[i])) {
                fail("P2_TRIS", "triangle %d (span %d): drawn %d/%d mode %x/%x", i, MB.tri[i].span,
                     MB.tri[i].drawn, MA.tri[i].drawn, MB.tri[i].mode, MA.tri[i].mode);
                break;
            }
    }
    if (SB.r.tris != SC.r.tris)
        fail("P2_TRIS", "%u triangles counted, %u in the three-vertex stream", SB.r.tris, SC.r.tris);
    if (MB.cmds > MA.cmds)
        fail("P2_CMDS", "%d vertex commands, more than the three-vertex stream's %d", MB.cmds, MA.cmds);
    if ((hu32)MB.cmds != 3u * (SB.r.tris - SB.r.live[1]) + SB.r.live[2])
        fail("P2_CMDS", "%d vertex commands, %u tris %u live %u vertices", MB.cmds, SB.r.tris,
             SB.r.live[1], SB.r.live[2]);
    /* each triangle: START or CONT where part A puts it, the fan bit for a fan */
    for (i = 0; i < MB.ntri && i < MTRI; i++) {
        const mtri *t = &MB.tri[i];
        int live = span_live(t->span, word), want;
        int fan = t->span >= 0 && (X[t->span].op == 21 || X[t->span].op == 22 || X[t->span].op == 23);
        want = !live || t->j == 0 || (guard && t->big);
        if (t->start != want) {
            fail(guard && t->big && !t->start ? "P2_GUARD" : "P2_PATTERN",
                 "span %d (op %u) triangle %d: %s, want %s", t->span, X[t->span].op, t->j,
                 t->start ? "START" : "CONT", want ? "START" : "CONT");
            break;
        }
        if (((t->raw & SM_FAN) != 0) != (live && fan)) {
            fail("P2_MODE", "span %d (op %u) triangle %d: fan bit %d", t->span, X[t->span].op, t->j,
                 (t->raw & SM_FAN) != 0);
            break;
        }
    }
    for (i = 0; i < MB.ntri && i < MTRI; i++)
        if (!MB.tri[i].start) {
            ST.cont++;
            ST.fan_cont += (MB.tri[i].raw & SM_FAN) != 0;
            if (MB.tri[i].mode & SM_CULL) {
                ST.cont_cull_drawn += MB.tri[i].drawn;
                ST.cont_culled += !MB.tri[i].drawn;
            }
        }
    ST.live += SB.r.live[0];
    ST.trips += SB.r.live[3];
    ST.mode_writes += MB.mode_writes;
    for (sp = 0; sp < nx && sp < MSPAN; sp++)
        if (sp < MSPAN && X[sp].elig == 0 && (X[sp].op == 19 || X[sp].op == 20 || X[sp].op == 21 ||
                                              X[sp].op == 22 || X[sp].op == 23))
            ST.refused++;
    for (sp = 0; sp < nx && sp < MSPAN; sp++)
        if (span_live(sp, word)) {
            any_live = 1;
            if (MB.span_tris[sp]) {
                live_spans++;
                big_live += MB.span_big[sp];
                live_tris += MB.span_tris[sp];
                live_cmds += MB.span_cmds[sp];
            }
        }
    /* the census counts what was sent, and 51 says it */
    if (!K.cf_on && ((int)SB.r.st[1] != live_tris || (int)SB.r.st[2] != live_cmds))
        fail("P2_CENSUS", "census %u tris %u vertices, the live spans sent %d %d", SB.r.st[1],
             SB.r.st[2], live_tris, live_cmds);
    if ((int)SB.r.live[1] != live_tris || (int)SB.r.live[2] != live_cmds)
        fail("P2_CENSUS", "51 says %u tris %u vertices, the live spans sent %d %d", SB.r.live[1],
             SB.r.live[2], live_tris, live_cmds);
    if (SB.r.live[0] != (hu32)live_spans || SB.r.live[3] != (hu32)(guard ? big_live : 0))
        fail("P2_CENSUS", "%u prims %u trips sent, %d live spans %d with a big vertex",
             SB.r.live[0], SB.r.live[3], live_spans, big_live);
    if (!any_live && !same_trace(&SB, &SC))
        fail("P2_REFUSED", "nothing for part A, yet the stream is not the three-vertex one");
    if (count_name) {
        char pat[256];
        int np = 0;
        for (i = 0; i < MB.ntri && i < MTRI && np < 255; i++)
            pat[np++] = MB.tri[i].start ? 'S' : 'C';
        pat[np] = 0;
        printf("COUNT %s %x %d %d %d %u %u %s\n", count_name, word, MA.cmds, MB.cmds,
               MB.mode_writes, SB.r.payload, SC.r.payload, pat);
    }
done:
    K.word = w0;
}

static void all_words(void)
{
    int i;
    proof1(0, 1);
    for (i = 0; i < NP1; i++)
        proof1(P1W[i], 0);
    for (i = 0; i < NP2; i++)
        proof2(P2W[i], NULL);
}

/* ---- the targeted streams ---- */
static const hu32 OPS_A[5] = { 19, 21, 20, 22, 23 };
static void prim(hu32 op, hu32 s, hu32 n)
{
    hu32 ix[64], j;
    for (j = 0; j < n + 2 && j < 64; j++)
        ix[j] = j;
    if (op == 19 || op == 21)
        b_sf(op, s, n);
    else if (op == 20 || op == 22)
        b_ix(op, s, n, ix);
    else
        b_imm(n, ix);
}
static void t_primitives(void)
{
    hu32 o, n, st, cull;
    char nm[64];
    for (o = 0; o < 5; o++) for (n = 1; n <= 7; n++) for (st = 0; st < 3; st++)
      for (cull = 0; cull < 4; cull++) {
        b_begin(16, (n & 1) ? 40 : 44, st);
        v_random(0);
        b_rs(22, cull);
        prim(OPS_A[o], 1, n);
        b_end();
        K.period = n % 3 == 0 ? 0 : n % 3 == 1 ? 3 : 7;
        K.prof_on = (n & 2) != 0;
        snprintf(nm, sizeof nm, "prim-%u-n%u-st%u-cull%u", OPS_A[o], n, st, cull);
        cname = nm;
        all_words();
      }
}
/* a big S/W or T/W at vertex j of every primitive kind, and at the edge of the guard */
static void t_guard(void)
{
    static const float vals[] = { 257.0f, -300.0f, 256.0f, 255.75f, 1.0e30f, -256.0f };
    hu32 o, j, st, kind;
    char nm[80];
    for (o = 0; o < 5; o++) for (st = 1; st < 3; st++) for (kind = 0; kind < 8; kind++)
      for (j = 0; j < 7; j++) {
        b_begin(12, 40, st);
        v_random(0);
        if (kind < 6) {
            v_s0(j, vals[kind]);
        } else if (kind == 6) {
            hvtx v;
            v_get(j, &v);
            v.u0 = NAN;                     /* NaN in set 0: TMU0 or TMU1 takes it */
            v.u1 = NAN;
            v_put(j, &v);
        } else {
            if (st < 2)
                continue;
            v_t1(j, 400.0f);                /* stage 1 only */
        }
        b_rs(22, 3);
        prim(OPS_A[o], 0, 5);
        b_end();
        snprintf(nm, sizeof nm, "guard-%u-st%u-kind%u-v%u", OPS_A[o], st, kind, j);
        cname = nm;
        all_words();
      }
}
/* the refusals: flat, wireframe, point, out of range, the command FIFO on, n = 0, no stride */
static void t_refused(void)
{
    hu32 o, r;
    char nm[64];
    for (o = 0; o < 5; o++) for (r = 0; r < 7; r++) {
        hu32 ix[8] = { 0, 1, 2, 3, 4, 5, 6, 7 };
        b_begin(r == 6 ? 0 : 10, r == 6 ? 0 : 40, 1);
        v_random(0);
        if (r == 0) b_rs(9, 1);             /* D3DSHADE_FLAT */
        if (r == 1) b_rs(8, 2);             /* D3DFILL_WIREFRAME */
        if (r == 2) b_rs(8, 1);             /* D3DFILL_POINT */
        if (r == 3) {                       /* one past the buffer */
            if (OPS_A[o] == 19 || OPS_A[o] == 21) {
                b_sf(OPS_A[o], 4, 5);       /* 4 + 5 + 1 = 10 = nverts */
            } else if (OPS_A[o] != 23) {
                ix[6] = 6;
                b_ix(OPS_A[o], 4, 4, ix);   /* 4 + 6 */
            } else {
                prim(23, 0, 4);
            }
        } else if (r == 5) {
            prim(OPS_A[o], 0, 0);           /* n = 0 */
        } else {
            prim(OPS_A[o], 0, 6);
        }
        b_end();
        K.cf_on = r == 4;
        snprintf(nm, sizeof nm, "refused-%u-r%u", OPS_A[o], r);
        cname = nm;
        all_words();
      }
    /* the states put back: Gouraud again after flat - part A takes it again */
    b_begin(12, 40, 2);
    v_random(0);
    b_rs(9, 1);
    prim(21, 0, 4);
    b_rs(9, 2);
    prim(21, 0, 4);
    b_rs(8, 2);
    prim(19, 1, 5);
    b_rs(8, 3);
    prim(19, 1, 5);
    b_end();
    cname = "refused-then-taken";
    all_words();
}
/* sequences: a fan then a strip (the fan bit must be back), list kinds between, two calls */
static void t_sequences(void)
{
    hu32 ix9[9] = { 0, 1, 2, 3, 2, 1, 4, 5, 6 }, lst[9] = { 0, 1, 2, 2, 1, 3, 3, 4, 5 };
    hu32 vi[6] = { 7, 1, 2, 3, 4, 5 };
    hu32 st;
    char nm[64];
    for (st = 0; st < 3; st++) {
        b_begin(14, 40, st);
        v_random(0);
        b_rs(22, 2);
        prim(21, 0, 5);
        prim(19, 2, 5);
        b_list(1, 2);
        prim(22, 3, 4);
        b_il(3, lst);
        prim(23, 0, 3);
        b_rs(22, 1);
        b_ix(20, 0, 7, ix9);                /* repeated indices: zero-area triangles */
        b_il2(2, 3, lst);
        prim(21, 4, 6);
        b_rs(1, 0);                         /* the texture off: the state changes between */
        prim(21, 1, 3);
        b_rs(28, 1);                        /* vertex fog */
        prim(19, 0, 6);
        b_call();
        prim(21, 2, 4);
        b_rs(22, 3);
        prim(23, 0, 4);
        b_imm(4, vi);
        prim(19, 5, 3);
        b_end();
        K.period = st == 1 ? 3 : 0;
        snprintf(nm, sizeof nm, "sequence-st%u", st);
        cname = nm;
        all_words();
    }
}
/* the numbers the test reads: STARTs, CONTs and vertex commands */
static void t_counts(void)
{
    static const struct { const char *name; hu32 op, n; int big, bigv, flat; } c[] = {
        { "strip6", 19, 6, 0, 0, 0 },         { "fan6", 21, 6, 0, 0, 0 },
        { "istrip6", 20, 6, 0, 0, 0 },        { "ifan6", 22, 6, 0, 0, 0 },
        { "imm6", 23, 6, 0, 0, 0 },           { "strip6-big4", 19, 6, 1, 4, 0 },
        { "fan5-big0", 21, 5, 1, 0, 0 },      { "fan5-big4", 21, 5, 1, 4, 0 },
        { "strip6-flat", 19, 6, 0, 0, 1 },    { "strip1", 19, 1, 0, 0, 0 },
    };
    int i;
    for (i = 0; i < (int)(sizeof c / sizeof c[0]); i++) {
        b_begin(12, 40, 2);
        v_random(0);
        if (c[i].big)
            v_s0((hu32)c[i].bigv, 300.0f);
        if (c[i].flat)
            b_rs(9, 1);
        prim(c[i].op, 0, c[i].n);
        b_end();
        cname = c[i].name;
        proof2(0x15, c[i].name);
        proof2(0x115, c[i].name);
        proof1(0x11, 0);
        proof1(0, 1);
    }
    /* a fan, then a strip: the restore between */
    b_begin(12, 40, 2);
    v_random(0);
    prim(21, 0, 4);
    prim(19, 0, 4);
    b_end();
    cname = "fan4-strip4";
    proof2(0x15, "fan4-strip4");
}
/* a chip that stops: at every write of a stream with each primitive kind */
static void t_stalls(void)
{
    hu32 at, total;
    char nm[64];
    b_begin(14, 40, 2);
    v_random(0);
    prim(21, 0, 4);
    prim(19, 1, 4);
    prim(23, 0, 3);
    b_list(2, 2);
    prim(22, 0, 3);
    b_call();
    prim(21, 0, 3);
    b_end();
    K.period = 3;
    K.word = 0x11;
    run(1, &K, &SB, 1);
    total = 0;
    {
        int i;
        for (i = 0; i < SB.n && i < TRMAX; i++)
            total += SB.t[i].k == T_W;
    }
    for (at = 1; at <= total + 1; at++) {
        K.stall_at = at;
        snprintf(nm, sizeof nm, "stall-at%u", at);
        cname = nm;
        proof1(0x11, 0);
        proof1(0x13, 0);
        proof2(0x15, NULL);
        proof2(0x17, NULL);
        proof2(0x115, NULL);
    }
    K.stall_at = 0;
}
/* random streams: every drawing family, render states, truncation, two calls */
static void t_random(int ncases)
{
    int k;
    char nm[64];
    for (k = 0; k < ncases; k++) {
        hu32 ncmd, call, j, ncalls = 1 + (rnd() % 4 == 0);
        b_begin(8 + rnd() % 56, rnd() % 4 == 0 ? 44 : 40, rnd() % 3);
        v_random(1);
        for (call = 0; call < ncalls; call++) {
            if (call)
                b_call();
            ncmd = 1 + rnd() % 10;
            for (j = 0; j < ncmd; j++) {
                hu32 r = rnd() % 100, n = rnd() % 9, s, q, ix[3 * 9 + 2];
                s = rnd() % 10 < 9 && K.nverts > n + 2 ? rnd() % (K.nverts - n - 1) : rnd() % 64;
                for (q = 0; q < 3 * 9 + 2; q++)
                    ix[q] = rnd() % 10 == 0 ? rnd() % 70 : rnd() % (K.nverts > s ? K.nverts - s : 1);
                if (r < 25) {
                    static const hu32 st[] = { 22, 22, 9, 9, 8, 1, 28, 7 };
                    hu32 which = st[rnd() % 8], v;
                    if (which == 22) v = rnd() % 4;
                    else if (which == 9) v = rnd() % 10 == 0 ? 1 : 2;
                    else if (which == 8) v = rnd() % 12 == 0 ? 1 + rnd() % 2 : 3;
                    else if (which == 1) v = rnd() % 3 ? 5 : 0;
                    else v = rnd() % 2;
                    b_rs(which, v);
                } else if (r < 40) {
                    b_sf(19, s, n);
                } else if (r < 55) {
                    b_sf(21, s, n);
                } else if (r < 65) {
                    b_ix(20, s % 8, n, ix);
                } else if (r < 75) {
                    b_ix(22, s % 8, n, ix);
                } else if (r < 85) {
                    b_imm(n % 7, ix);
                } else if (r < 90) {
                    b_list(s, n % 4);
                } else if (r < 95) {
                    b_il(n % 4, ix);
                } else {
                    b_il2(s % 8, n % 4, ix);
                }
            }
            if (rnd() % 20 == 0 && bn > 4)
                bn -= 1 + rnd() % 5;        /* a stream that ends inside a command */
        }
        b_end();
        K.period = (hu32)(k % 3 == 0 ? 0 : k % 3 == 1 ? 3 : 7);
        K.prof_on = (k >> 1) & 1;
        K.cf_on = k % 29 == 0;
        snprintf(nm, sizeof nm, "random-%d", k);
        cname = nm;
        proof1(0, 1);
        proof1(P1W[k % NP1], 0);
        proof1(P1W[(k * 7 + 3) % NP1], 0);
        proof2(0x15, NULL);
        proof2(P2W[k % NP2], NULL);
        proof2(P2W[(k * 5 + 1) % NP2], NULL);
    }
}

/* ---- proof 3: a stall the FIFO guard RECOVERS (G01: armed by Diag\D3DSafe bit 0, it
 * recovers only a stall that is a Glide command FIFO's) - the engine reset and kept on,
 * the stalled operation dropped. Each recovery costs at most ONE triangle, on either path:
 * in the driver's view (every write it made, as if the chip ran it) each path forms the
 * three-vertex stream's own triangles in its order, at most one short a recovery; in the
 * chip's view (what the PCI FIFO held at a reset never ran) still only the reference's
 * triangles; after a reset no vertex command comes before the state is sent again, and a
 * BEGIN before any DRAW. Runs after every other proof: it consumes rnd() and prints no D
 * line, so FROZEN_DIGEST and FROZEN_QUICK do not see it ---- */
static snap SR;
/* the reference: the three-vertex stream with no stall at all */
static void p3_reference(hu32 word)
{
    hu32 w0 = K.word, s0 = K.stall_at, r0 = K.recover;
    K.word = word & ~(FS_STRIP | FS_NOGUARD);
    K.absent = 0;
    K.stall_at = 0;
    K.recover = 0;
    cword = word;
    MK = &K;
    m_chip = 0;
    run(1, &K, &SR, 3);
    model(&SR, &MR);
    if (SR.r.give_ups || SR.r.recov || MR.resets || MR.bad || MR.ntri > MTRI ||
        MR.ntri != (int)SR.r.tris)
        fail("P3_HARNESS", "the reference: %u give-ups, %u recoveries, %d formed, %u counted",
             SR.r.give_ups, SR.r.recov, MR.ntri, SR.r.tris);
    K.word = w0;
    K.stall_at = s0;
    K.recover = r0;
}
/* b's triangles are the reference's, in its order: none new, none changed, none moved
 * (the earliest match each time: if any embedding exists, that one does) */
static int subseq(const mrun *a, const mrun *b)
{
    int i, j = 0;
    if (a->ntri > MTRI || b->ntri > MTRI)
        return 0;
    for (i = 0; i < b->ntri; i++) {
        while (j < a->ntri && !same_tri(&a->tri[j], &b->tri[i]))
            j++;
        if (j == a->ntri)
            return 0;
        j++;
    }
    return 1;
}
static void p3_path(const char *path, const snap *s, mrun *m, hu32 word, int bit2)
{
    int lost, sp;
    m_chip = 0;                             /* the driver's view */
    model(s, m);
    if (s->r.give_ups || m->resets != (int)s->r.recov)
        fail("P3_HARNESS", "%s: %u give-ups, %d resets traced for %u recoveries", path,
             s->r.give_ups, m->resets, s->r.recov);
    if (m->bad)
        fail("P3_MODEL", "%s: a vertex without x/y, or outside a command: %d", path, m->bad);
    if (m->ntri != (int)s->r.tris)
        fail("P3_COUNT", "%s: %d triangles formed, %u counted", path, m->ntri, s->r.tris);
    if (!subseq(&MR, m))
        fail("P3_TRIS", "%s: %d triangles, not the three-vertex stream's %d in order", path,
             m->ntri, MR.ntri);
    lost = MR.ntri - m->ntri;
    if (lost > (int)s->r.recov)
        fail("P3_LOST", "%s: %d triangle(s) lost to %u recovered stall(s)", path, lost, s->r.recov);
    if (m->stale)
        fail("P3_RESET", "%s: %d vertex command(s) after a reset before the state was sent "
             "again, or a DRAW before its BEGIN", path, m->stale);
    if (m->fan_marks)
        fail("P3_FAN", "%s: sSetupMode's fan bit on at %d boundaries", path, m->fan_marks);
    if ((s->r.d3d_fast || K.prof_on) && m->payload != (int)s->r.payload)
        fail("P3_PAYLOAD", "%s: payload %u counted, %d written", path, s->r.payload, m->payload);
    if (bit2) {
        /* the census counts what was drawn - a START three vertices, a CONT one - and not
         * the triangle a recovery dropped (nor what it wrote of it); 51 counts the
         * primitives part A took, so no more */
        int i, spans = 0, live_tris = 0, live_verts = 0;
        for (sp = 0; sp < nx && sp < MSPAN; sp++)
            if (span_live(sp, word)) {
                spans++;
                live_tris += m->span_tris[sp];
                ST.rec_mid += m->span_mid[sp];
            }
        for (i = 0; i < m->ntri && i < MTRI; i++)
            if (span_live(m->tri[i].span, word))
                live_verts += m->tri[i].start ? 3 : 1;
        if ((int)s->r.st[1] != live_tris || (int)s->r.st[2] != live_verts ||
            s->r.live[1] > s->r.st[1] || s->r.live[2] > s->r.st[2] || (int)s->r.live[0] > spans)
            fail("P3_CENSUS", "%s: census %u tris %u vertices, 51 %u prims %u tris %u vertices; "
                 "the live spans formed %d (%d vertices) in %d", path, s->r.st[1], s->r.st[2],
                 s->r.live[0], s->r.live[1], s->r.live[2], live_tris, live_verts, spans);
    }
    ST.recov[bit2] += s->r.recov;
    ST.lost[bit2] += lost;
    /* the chip's view. Its fan bit is judged by the triangles it set up, not at the
     * boundaries: those are the driver's, and a write still queued at one runs - or is
     * discarded with everything after it - before any later vertex */
    m_chip = 1;
    model(s, m);
    m_chip = 0;
    if (!subseq(&MR, m))
        fail("P3_CHIP", "%s: the chip set up %d triangles, not the three-vertex stream's %d in "
             "order", path, m->ntri, MR.ntri);
    if (m->stale)
        fail("P3_RESET", "%s, the chip's view: %d stale vertex command(s)", path, m->stale);
    ST.chip_lost[bit2] += MR.ntri - m->ntri;
    if (s->r.recov == 1 && MR.ntri - m->ntri > ST.chip1[bit2])
        ST.chip1[bit2] = MR.ntri - m->ntri;
}
static void proof3(hu32 word, hu32 recover, hu32 restall)
{
    hu32 w0 = K.word;
    K.absent = 0;
    K.recover = recover;
    K.restall = restall;
    cword = word;
    MK = &K;
    K.word = word;
    run(1, &K, &SB, 1);                     /* bit 2 */
    K.word = word & ~(FS_STRIP | FS_NOGUARD);
    run(1, &K, &SC, 2);                     /* the three-vertex stream, this tree */
    if (have_base) {                        /* the base tree recovers as the three-vertex path */
        K.word = word;
        run(0, &K, &SA, 0);
        if (!same_trace(&SA, &SC) || SA.r.tris != SC.r.tris || SA.r.recov != SC.r.recov)
            fail("P3_BASE", "the base tree's run is not this tree's with bit 2 clear");
    }
    K.word = word;
    ST.p3++;
    p3_path("bit 2", &SB, &MB, word, 1);
    p3_path("three-vertex", &SC, &MA, word, 0);
    K.word = w0;
    K.recover = K.restall = 0;
}
/* at every `step`th write of the stream in K: once, and three times (the next stall 1 or
 * 23 writes after each reset) */
static void p3_every_write(const char *name, hu32 step)
{
    static const hu32 W3[] = { 0x15, 0x17, 0x04, 0x56, 0x115 };
    hu32 at, total, wi;
    int i;
    char nm[80];
    for (wi = 0; wi < sizeof W3 / sizeof W3[0]; wi++) {
        p3_reference(W3[wi]);
        total = 0;
        for (i = 0; i < SR.n && i < TRMAX; i++)
            total += SR.t[i].k == T_W;
        for (at = 1; at <= total + 1; at += step) {
            K.stall_at = at;
            snprintf(nm, sizeof nm, "%s-at%u", name, at);
            cname = nm;
            proof3(W3[wi], 1, 0);
            proof3(W3[wi], 3, at & 1 ? 1 : 23);
        }
        K.stall_at = 0;
    }
}
static void t_recover(int quick)
{
    int k;
    char nm[64];
    /* the stall stream: every part A primitive, a list between, two calls */
    b_begin(14, 40, 2);
    v_random(0);
    prim(21, 0, 4);
    prim(19, 1, 4);
    prim(23, 0, 3);
    b_list(2, 2);
    prim(22, 0, 3);
    b_call();
    prim(21, 0, 3);
    b_end();
    K.period = 3;
    p3_every_write("recover", quick ? 5 : 1);
    /* long ones: a stall in the middle has a long rest */
    b_begin(40, 44, 1);
    v_random(0);
    b_rs(22, 2);
    prim(19, 0, 20);
    prim(21, 3, 16);
    prim(20, 1, 9);
    prim(22, 2, 9);
    prim(23, 0, 8);
    b_end();
    K.period = 7;
    p3_every_write("recover-long", quick ? 19 : 3);
    /* random streams, random stall positions, one to three recoveries */
    for (k = 0; k < (quick ? 24 : 240); k++) {
        hu32 j, ncmd = 2 + rnd() % 8, total;
        int i;
        b_begin(12 + rnd() % 40, rnd() % 4 == 0 ? 44 : 40, rnd() % 3);
        v_random(1);
        for (j = 0; j < ncmd; j++) {
            static const hu32 ops[] = { 19, 21, 20, 22, 23, 18 };
            hu32 op = ops[rnd() % 6], n = 1 + rnd() % 12, s = 0;
            if (K.nverts > n + 2)
                s = rnd() % (K.nverts - n - 1);
            if (rnd() % 4 == 0)
                b_rs(22, rnd() % 4);
            if (op == 18)
                b_list(s, n % 4);
            else if (op == 23)
                prim(23, 0, n % 9);
            else if (op == 20 || op == 22)
                prim(op, s % 8, n);
            else
                prim(op, s, n);
        }
        if (rnd() % 3 == 0) {
            b_call();
            prim(19 + 2 * (rnd() % 2), 0, 1 + rnd() % 6);
        }
        b_end();
        K.period = (hu32)(k % 3 == 0 ? 3 : k % 3 == 1 ? 7 : 1);
        K.prof_on = (hu32)(k & 1);
        {
            hu32 word = P2W[rnd() % NP2], rec = 1 + rnd() % 3, re = rnd() % 40;
            p3_reference(word);
            total = 0;
            for (i = 0; i < SR.n && i < TRMAX; i++)
                total += SR.t[i].k == T_W;
            K.stall_at = 1 + rnd() % (total + 1);
            snprintf(nm, sizeof nm, "recover-random-%d", k);
            cname = nm;
            proof3(word, rec, re);
            K.stall_at = 0;
        }
    }
    K.prof_on = 0;
}

int main(int argc, char **argv)
{
    int quick = argc > 1 && !strcmp(argv[1], "quick");
#ifdef HAVE_BASE
    have_base = 1;
#endif
    printf("BASE %d\n", have_base);
    t_counts();
    t_primitives();
    t_guard();
    t_refused();
    t_sequences();
    t_stalls();
    t_random(quick ? 150 : 900);
    t_recover(quick);                   /* last: see proof 3 */
    printf("STATS p1=%ld p1_base=%ld p2=%ld live=%ld cont=%ld cont_cull_drawn=%ld cont_culled=%ld "
           "fan_cont=%ld trips=%ld gave=%ld gave_live=%ld refused=%ld mode_writes=%ld\n", ST.p1,
           ST.p1_base, ST.p2, ST.live, ST.cont, ST.cont_cull_drawn, ST.cont_culled, ST.fan_cont,
           ST.trips, ST.gave, ST.gave_live, ST.refused, ST.mode_writes);
    printf("STATS3 p3=%ld recov_a=%ld recov_c=%ld lost_a=%ld lost_c=%ld rec_mid=%ld chip_lost_a=%ld "
           "chip_lost_c=%ld chip1_a=%ld chip1_c=%ld\n", ST.p3, ST.recov[1], ST.recov[0], ST.lost[1],
           ST.lost[0], ST.rec_mid, ST.chip_lost[1], ST.chip_lost[0], ST.chip1[1], ST.chip1[0]);
    printf("%s: %d failure(s)\n", fails ? "FAILED" : "PASSED", fails);
    return fails != 0;
}
'''

# the true functions pasted into a side, in an order that declares each before its use; a
# leading '+' marks part A's (absent from BASE), a leading '*' part B's (absent from BASE and
# from part A's tree too: test_vcr_kmd_strip_b.py builds that side)
D2_FUNCS = ("static BOOL room_loop(", "static void credit_miss(", "static ULONG fifo_mark(",
            "static BOOL credit_follow(", "BOOL VcrDd3dRoom(", "static void fast_arm(")
D3_FUNCS = ("static void wu(", "static void wf(", "static ULONG vertex_seq(", "static BOOL emit(",
            "BOOL VcrDd3dTriangle(", "+static ULONG st_vertex(", "+static ULONG st_big(",
            "+ULONG VcrDd3dStripStart(", "+ULONG VcrDd3dStripNext(", "*ULONG VcrDd3dStripY(",
            "+BOOL VcrDd3dSetupMode(",
            "void VcrDd3dTexScale(", "void VcrDd3dTexScale1(", "void VcrDd3dDrawTarget(",
            "void VcrDd3dDrawInit(")
D3D_FUNCS = ("static WORD rw(", "static DWORD rd(", "static void vtx_plan(", "static BOOL prepare(",
             "static void payload(", "static void tri(", "static const UCHAR *imm_tri(",
             "static ULONG cs_sat(", "static ULONG cs_x3(", "static void fast_log(",
             "static void census_log(", "+static void strip_a_log(", "*static void strip_b_log(",
             "static void ctx_free(",
             "static int strip_ok(", "static int cs_idx_ok(", "static void cs_begin(",
             "static ULONG cs_family(", "static void cs_a_begin(", "+static void cs_a_count(",
             "static void cs_a_tri(", "static void cs_a_end(", "static void cs_b_begin(",
             "*static void cs_b_count(", "static void cs_b_tri(", "static void cs_b_end(",
             "+static const UCHAR *st_vtx(", "+static ULONG strip_a(", "+static void strip_a_end(",
             "*static ULONG strip_b(", "*static void strip_b_end(", "static void set_rs(")
D3D_CONSTS = ("MAX_CTX", "RS_MAX", "TSS_MAX", "TEXREFUSE_LOGGED", "VCR_CS_L", "VCR_CS_S", "VCR_CS_F",
              "VCR_CS_IL", "VCR_CS_IL2", "VCR_CS_IS", "VCR_CS_IF", "VCR_CS_IMM", "VCR_CS_FAMILIES",
              "VCR_CS_NONE", "VCR_CS_A", "VCR_CS_A_STATE", "VCR_CS_A_RANGE", "VCR_CS_B",
              "VCR_CS_B_STATE", "NEED", "NEED_PAD4")
D3H_CONSTS_A = ("VCR3D_NO_MODE", "VCR3D_ST_FAIL", "VCR3D_ST_OK", "VCR3D_ST_BIG", "VCR3D_ST_RESTART")


def _level(part):
    """a side's level: 0 the base tree, 1 part A's, 2 part B's (this one) - a bool is 0 or 2"""
    return 2 if part is True else 0 if part is False else int(part)


def _paste(src, sigs, part, rename_rd=False):
    out = []
    lvl = _level(part)
    for sig in sigs:
        need = 2 if sig.startswith("*") else 1 if sig.startswith("+") else 0
        sig = sig.lstrip("+*")
        if need > lvl:
            assert not _has_fn(src, sig), f"a tree of level {lvl} already has {sig!r}"
            continue
        text = _fn(src, sig)
        if not text.startswith("static "):
            text = "static " + text         # one side's copy: no symbol for the other to meet
        if rename_rd:
            text, k = re.subn(r"\brd\(pd, ", "regrd(pd, ", text)
            assert k == len(re.findall(r"\brd\(", _fn(src, sig))), sig
        out.append(f"/* ---- {sig.strip('(')} */\n{text}")
    return "\n".join(out)


def _side(srcs, part_a):
    """one side's program; part_a: False the base tree, 1 part A's tree, True (or 2) this one"""
    d3d, d3, d3h, d2 = (srcs[r] for r in FILES)
    walk = _fn(d3d, "static HRESULT walk(")
    consts = [_define(d3d, n) for n in D3D_CONSTS] + [_define(d2, "ST_FIFO_FREE")]
    if _level(part_a) >= 1:
        consts += [_define(d3h, n) for n in D3H_CONSTS_A]
    types = [_struct(d3h, n) for n in ("vcr3d_target", "vcr3d_regs", "vcr3d_draw")]
    types += [_struct(d3, "vtx_seq")]
    types += [_struct(d3d, n) for n in ("vcr_d3dctx", "dp2walk", "cs_prim")]
    funcs = [_paste(d2, D2_FUNCS, part_a, rename_rd=True), _paste(d3, D3_FUNCS, part_a),
             _paste(d3d, D3D_FUNCS, part_a)]
    return (DRV_C.replace("/*@CONSTS@*/", "".join(consts)).replace("/*@TYPES@*/", "\n".join(types))
            .replace("/*@FUNCS@*/", "\n".join(funcs)).replace("/*@SETUPMODE@*/", _setup_mode_lines(d3d))
            .replace("/*@RS@*/", _rs_case(walk)).replace("/*@CASES@*/", _cases(walk)))


def _cc():
    cc = shutil.which("gcc") or shutil.which("cc")
    if not cc:
        pytest.skip("no host C compiler - G49 part A's proofs were NOT run")
    return cc


FLAGS = ["-std=c11", "-O0", "-g", "-Wall", "-ffp-contract=off"]


def _compile(tmp, name, text, root, extra, strict=True):
    tmp = Path(tmp)
    c = tmp / f"{name}.c"
    c.write_text(text)
    o = tmp / f"{name}.o"
    r = subprocess.run([_cc(), *FLAGS, *extra, "-I", str(tmp), "-I", str(Path(root) / "include"),
                        "-I", str(Path(root) / "common"), "-c", str(c), "-o", str(o)],
                       capture_output=True, text=True)
    assert r.returncode == 0, f"{name} did not build:\n{r.stderr[-6000:]}"
    assert not strict or "warning" not in r.stderr, r.stderr[-6000:]
    return str(o)


def _link(tmp, objs):
    exe = Path(tmp) / "proof"
    r = subprocess.run([_cc(), *objs, "-lm", "-o", str(exe)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return exe


def _fixed(tmp):
    """the parts every build shares: the model, and BASE's side when this clone has it"""
    tmp = Path(tmp)
    tmp.mkdir(parents=True, exist_ok=True)
    (tmp / "h.h").write_text(COMMON_H)
    b = _base_tree(tmp / "base")
    if b is None:
        return [_compile(tmp, "model", MODEL_C, KMD, [])], False
    base_srcs, base_root = b
    return [_compile(tmp, "model", MODEL_C, KMD, ["-DHAVE_BASE"]),
            _compile(tmp, "drv_base", _side(base_srcs, False), base_root,
                     ["-DRUN_NAME=run_base"])], True


def _with(tmp, fixed, srcs, root, strict=True):
    """the program with this side (this tree, or a mutant of it: a warning allowed)"""
    tmp = Path(tmp)
    tmp.mkdir(parents=True, exist_ok=True)
    (tmp / "h.h").write_text(COMMON_H)
    o = _compile(tmp, "drv_new", _side(srcs, True), root,
                 ["-DRUN_NAME=run_new", "-DHAVE_PART_A", "-DHAVE_PART_B"], strict)
    return _link(tmp, fixed + [o])


def _run(exe, *args):
    r = subprocess.run([str(exe), *args], capture_output=True, text=True, timeout=900)
    return r.returncode, r.stdout + r.stderr


def _digest(out, tag):
    lines = [ln[2:] for ln in out.splitlines() if ln.startswith(tag + " ")]
    return hashlib.md5("\n".join(lines).encode()).hexdigest(), len(lines)


def _counts(out):
    got = {}
    for ln in out.splitlines():
        if ln.startswith("COUNT "):
            _, name, word, ref, new, modew, pay, payref, pat = ln.split()
            got[(name, word)] = (int(ref), int(new), int(modew), int(pay), int(payref), pat)
    return got


@pytest.fixture(scope="module")
def fixed(tmp_path_factory):
    return _fixed(tmp_path_factory.mktemp("strip_a_fixed"))


@pytest.fixture(scope="module")
def proof(fixed, tmp_path_factory):
    objs, have_base = fixed
    srcs, root = _new_tree()
    exe = _with(tmp_path_factory.mktemp("strip_a"), objs, srcs, root)
    rc, out = _run(exe)
    return rc, out, have_base


def test_part_a_from_its_true_source_default_off_is_exact_and_on_forms_the_same_triangles(proof):
    """The three proofs (module docstring) over: every primitive kind x n 1-7 x
    0/1/2 stages x every cull mode; a big S/W or T/W at every vertex of every
    kind, and at the guard's edge (256.0 exactly is NOT big, nor 255.75 or
    -256; 257, -300, 1e30, NaN and stage 1's own T/W are); flat, wireframe,
    point, out of range, the command FIFO on, n = 0, no stride; fans, strips
    and lists in sequence over two calls; a chip that stops at every write of
    a stream; 900 random streams (render-state changes, truncation, two
    calls). Every explicit word with bit 2 clear, and the absent value,
    against the base tree; seventeen words with bit 2 set against the model;
    and proof 3, a stall the FIFO guard recovers, once or three times, at
    every write of one stream, every third of a longer one, and in 240
    random streams."""
    rc, out, have_base = proof
    tail = "\n".join(out.splitlines()[-40:])
    assert "FAIL " not in out and rc == 0 and "PASSED: 0 failure(s)" in out, tail
    assert f"BASE {int(have_base)}" in out


def test_default_off_against_the_base_tree_or_its_frozen_digest(proof):
    """Proof 1's record. With BASE in the clone the program compared every run
    with the base tree's, entry by entry, and the base tree's own digest is the
    frozen one; without it, this tree's digest must be the frozen one - the
    base tree's, recorded when part A was built."""
    rc, out, have_base = proof
    if platform.machine().lower() in ("i386", "i486", "i586", "i686", "x86"):
        pytest.skip("a 32-bit x86 host may compute the vertex floats in x87 precision - the digest "
                    "was NOT compared (the base-tree comparison above still ran)")
    here, n = _digest(out, "D")
    assert n == FROZEN_LINES, n
    if have_base:
        base, nb = _digest(out, "E")
        assert nb == n and base == here
        assert base == FROZEN_DIGEST, base
    else:
        assert here == FROZEN_DIGEST, ("BASE " + BASE + " is not in this clone and this tree's "
                                       "default-off digest is not the base tree's: " + here)


def test_the_proof_exercised_what_it_claims(proof):
    """STATS: continued triangles (strip and fan), continued triangles culled
    and drawn under every cull mode, guard trips, engines given up with part A
    live, refused primitives - and, with BASE, every proof-1 run compared.
    STATS3 (proof 3): stalls recovered on each path, and part A primitives
    drawn on after a recovery in their middle - the case the review found."""
    rc, out, have_base = proof
    m = re.search(r"^STATS (.*)$", out, re.M)
    assert m, out[-2000:]
    st = {k: int(v) for k, v in (kv.split("=") for kv in m.group(1).split())}
    for k, floor in FLOORS.items():
        assert st[k] >= floor, (k, st[k], floor)
    assert st["p1"] == FROZEN_LINES and st["p2"] > 15000
    assert st["p1_base"] == (st["p1"] if have_base else 0)
    m3 = re.search(r"^STATS3 (.*)$", out, re.M)
    assert m3, out[-2000:]
    s3 = {k: int(v) for k, v in (kv.split("=") for kv in m3.group(1).split())}
    for k, floor in FLOORS3.items():
        assert s3[k] >= floor, (k, s3[k], floor)


def test_a_recovered_stall_costs_one_triangle_and_what_the_chip_lost_is_measured(proof):
    """Proof 3's totals. Today's loop loses exactly the stalled triangle to
    each recovery; part A at most that (a recovery in its put-back of the
    fan bit costs nothing). What the CHIP lost to one recovery - the dropped
    triangle and what the 31-entry PCI FIFO still held, which the reset
    discards - is the documented residual: at most 3 triangles today, at
    most 6 with bit 2, over these streams (evidence/g49a_1224/README.md)."""
    rc, out, _ = proof
    m3 = re.search(r"^STATS3 (.*)$", out, re.M)
    assert m3, out[-2000:]
    s3 = {k: int(v) for k, v in (kv.split("=") for kv in m3.group(1).split())}
    assert s3["lost_c"] == s3["recov_c"], s3
    assert s3["lost_a"] <= s3["recov_a"], s3
    assert all(s3[k] <= v for k, v in CHIP1.items()), (s3, CHIP1)
    assert s3["chip1_a"] > s3["chip1_c"] >= 1, s3       # the residual is real, and measured


def test_the_fake_recovery_stands_for_the_guards_true_one():
    """Proof 3's give-up does what the true one does on a recovered stall, as
    far as the drawing path can see: vcrdd_2d.c's give_up() returns with the
    engine ON after VcrDdFifoGuard() answers RESET, before the line that turns
    it off; VcrDdEngineWasReset() - the guard's bookkeeping - moves
    g_vcr_eng_resets (prepare() then sends target and state again), clears
    g2d_busy, marks the room reservation stale and takes the FIFO's full
    count again; the miniport's reset resets the graphics core and the FBI
    FIFO (the queued writes never run). The guard is armed by Diag\\D3DSafe
    bit 0 only, absent = 0."""
    d2 = (KMD / "display/vcrdd_2d.c").read_text(encoding="latin-1")
    gu = _code(_fn(d2, "static void give_up("))
    rec = gu.index("VcrDdFifoGuard(pd, VCR_FG_AT_STALL) == VCR_FG_RESET")
    ret = gu.index("return;", rec)
    off = gu.index("pd->g2d_ok = 0;")
    assert rec < ret < off and "vcr_cr_drop(&pd->cr);" in gu[:rec]
    assert "pd->fifo_recoveries++" in gu[rec:ret]
    er = _code(_fn(d2, "void VcrDdEngineWasReset("))
    for s in ("g_vcr_eng_resets++", "pd->g2d_busy = 0;", "vcr_cr_reserve_stale(&pd->cr);",
              "pd->cr.full = pd->g2d_fifo_full;"):
        assert s in er, s
    for s in ("g_vcr_eng_resets++;", "pd->g2d_busy = 0;", "vcr_cr_reserve_stale(&pd->cr);",
              "pd->cr.full = pd->g2d_fifo_full;", "vcr_cr_drop(&pd->cr);"):
        assert s in DRV_C, s
    assert "pd->fifo_guard = (safe & VCR_D3DSAFE_FIFO) ? 1 : 0;" in d2
    assert 'VcrDiagGet(L"D3DSafe", 0)' in (KMD / "miniport/vcrmp.c").read_text(encoding="latin-1")
    hw = _code(_fn((KMD / "miniport/vcrmp_hw.c").read_text(encoding="latin-1"),
                   "ULONG VcrHwResetEngine("))
    assert "VCR_MI0_GRX_RESET" in hw and "VCR_MI0_FBI_FIFO_RESET" in hw
    d3 = _code(_fn((KMD / "display/vcrdd_d3d.c").read_text(encoding="latin-1"),
                   "static BOOL prepare("))
    assert "g_vcr_eng_resets != c->eng_resets_seen" in d3


def test_the_short_run_the_mutants_use_is_pinned_too(fixed, tmp_path):
    """The mutation tests run the program with 'quick' (150 random streams,
    not 900): unmutated, that run passes too and its default-off digest is
    FROZEN_QUICK - the base tree's, when this clone has BASE."""
    objs, have_base = fixed
    srcs, root = _new_tree()
    rc, out = _run(_with(tmp_path, objs, srcs, root), "quick")
    assert rc == 0 and "PASSED: 0 failure(s)" in out, out[-3000:]
    if platform.machine().lower() in ("i386", "i486", "i586", "i686", "x86"):
        pytest.skip("32-bit x86 host: the digest was NOT compared")
    here, _ = _digest(out, "D")
    if have_base:
        assert _digest(out, "E")[0] == here
    assert here == FROZEN_QUICK, here


def test_continuation_sends_fewer_vertices_and_starts_where_the_guard_trips(proof):
    """The numbers: a 6-triangle strip, fan, indexed strip/fan and IMM fan send
    8 vertex commands instead of 18; a fan writes sSetupMode twice (the fan
    bit, then put back), a strip never; a strip whose vertex 4 passes 256 is
    START CONT then STARTs (16 commands); a fan whose pivot passes it, all
    STARTs (15); the guard off (0x115, test only) continues through it; a
    flat strip is today's 18. The payload (513 what 35) is what was
    written."""
    rc, out, _ = proof
    got = _counts(out)
    want = {
        ("strip6", "15"): (18, 8, 0, "SCCCCC"), ("fan6", "15"): (18, 8, 2, "SCCCCC"),
        ("istrip6", "15"): (18, 8, 0, "SCCCCC"), ("ifan6", "15"): (18, 8, 2, "SCCCCC"),
        ("imm6", "15"): (18, 8, 2, "SCCCCC"), ("strip6-big4", "15"): (18, 16, 0, "SCSSSS"),
        ("fan5-big0", "15"): (15, 15, 2, "SSSSS"), ("fan5-big4", "15"): (15, 13, 2, "SCSSS"),
        ("strip6-flat", "15"): (18, 18, 0, "SSSSSS"), ("strip1", "15"): (3, 3, 0, "S"),
        ("strip6-big4", "115"): (18, 8, 0, "SCCCCC"), ("fan5-big0", "115"): (15, 7, 2, "SCCCC"),
        ("fan4-strip4", "15"): (24, 12, 2, "SCCCSCCC"),
    }
    for key, (ref, new, modew, pat) in want.items():
        assert key in got, (key, sorted(got))
        g = got[key]
        assert (g[0], g[1], g[2], g[5]) == (ref, new, modew, pat), (key, g)
    # 0x15 sends packed colour and one W for two stages: 11 words a vertex with
    # its command (X Y ARGB Z Wfbi W0 S0 T0 S1 T1 + CMD), and each mode word
    assert got[("strip6", "15")][3] == 8 * 11 and got[("strip6", "15")][4] == 18 * 11
    assert got[("fan6", "15")][3] == 8 * 11 + 2


# ---- the source: what is pinned so that the harness's fakes stand for the driver -----------

def test_the_faked_state_send_writes_ssetupmode_as_the_true_one():
    d3 = (KMD / "display/vcrdd_3d.c").read_text(encoding="latin-1")
    st = _code(_fn(d3, "BOOL VcrDd3dState("))
    assert st.count("V3D_SSETUPMODE") == 1
    assert "w3(pd, V3D_SSETUPMODE, r->setupMode);" in st
    assert "w3(pd, V3D_SSETUPMODE, r->setupMode);" in DRV_C


def test_only_the_expected_definitions_changed_since_the_base_commit(tmp_path):
    """Everything the change touched is in the harness: against BASE, the
    only functions, structs and macros that differ are part A's (and the
    walk, the census helpers it shares, ctx_free and fast_arm, all pasted
    TRUE above); vcrdd_3d.c's VcrDd3dState/Target, compute_regs, D3d_*
    and every other function are byte for byte the base tree's."""
    b = _base_tree(tmp_path)
    if b is None:
        pytest.skip(f"commit {BASE} is not in this clone - the inventory was NOT compared")
    base_srcs, base_root = b

    def defs(src):
        out = {}
        for m in re.finditer(r"^(?![#\s/*}])([^\n;]*?\b([A-Za-z_]\w*)\s*\([^;{]*?\)\s*)\n?\{",
                             src, re.M):
            out["fn:" + m.group(2)] = src[m.start():src.index("\n}\n", m.start()) + 3]
        for m in re.finditer(r"^typedef struct (\w+) \{.*?^\} \1;\n", src, re.M | re.S):
            out["struct:" + m.group(1)] = m.group(0)
        for m in re.finditer(r"^#define (\w+)(?:.*\\\n)*.*", src, re.M):
            out["def:" + m.group(1)] = m.group(0)
        return out

    want = {
        "display/vcrdd_d3d.c": {"fn:cs_a_count", "fn:cs_a_tri", "fn:ctx_free", "fn:st_vtx",
                                "fn:strip_a", "fn:strip_a_end", "fn:strip_a_log", "fn:walk",
                                "struct:cs_prim", "struct:vcr_d3dctx",
                                # part B (2026-12-24, test_vcr_kmd_strip_b.py)
                                "fn:cs_b_count", "fn:cs_b_tri", "fn:strip_b", "fn:strip_b_end",
                                "fn:strip_b_log"},
        "display/vcrdd_3d.c": {"fn:VcrDd3dSetupMode", "fn:VcrDd3dStripNext",
                               "fn:VcrDd3dStripStart", "fn:st_big", "fn:st_vertex",
                               # part B's y-tie rule (2026-12-24 review): the sVy word
                               "fn:VcrDd3dStripY"},
        "display/vcrdd_2d.c": {"fn:fast_arm"},
        "display/vcrdd_3d.h": {"def:VCR3D_NO_MODE", "def:VCR3D_ST_BIG", "def:VCR3D_ST_FAIL",
                               "def:VCR3D_ST_OK", "def:VCR3D_ST_RESTART"},
    }
    for rel, names in want.items():
        a, b2 = defs(base_srcs[rel]), defs((KMD / rel).read_text(encoding="latin-1"))
        changed = {k for k in set(a) | set(b2) if a.get(k) != b2.get(k)}
        assert changed == names, (rel, sorted(changed ^ names))
    # the walk changed in its drawing cases only
    wb = _fn(base_srcs["display/vcrdd_d3d.c"], "static HRESULT walk(")
    wn = _fn((KMD / "display/vcrdd_d3d.c").read_text(encoding="latin-1"), "static HRESULT walk(")
    assert wb.replace(_cases(wb), "@") == wn.replace(_cases(wn), "@")
    # the headers the sides include: only the switch's bits, the guard's helper and part B's tie rule
    for rel, names in (("include/vcr_ioctl.h", {"def:VCR_FS_STRIP", "def:VCR_FS_AUTOSTRIP",
                                                "def:VCR_FS_NOGUARD", "def:VCR_FS_IMPLEMENTED",
                                                "def:VCR_FS_RESERVED"}),
                       ("include/vcr_3dstrip.h", {"def:VCR_ST_GUARD_BITS", "fn:vcr_strip_big",
                                                  # part B's y-tie rule (2026-12-24 review)
                                                  "def:VCR_ST_WHY_TIE", "struct:vcr_strip",
                                                  "fn:vcr_strip_open", "fn:vcr_strip_start_",
                                                  "fn:vcr_strip_cont_", "fn:vcr_strip_tri",
                                                  "fn:vcr_strip_yeq", "fn:vcr_strip_ynan",
                                                  "fn:vcr_strip_slot_", "fn:vcr_strip_ytie_"}),
                       ("include/vcr_events.h", {"def:VCR_EVENT_TABLE"})):
        a = defs((base_root / rel).read_text(encoding="latin-1"))
        b2 = defs((KMD / rel).read_text(encoding="latin-1"))
        assert {k for k in set(a) | set(b2) if a.get(k) != b2.get(k)} == names, rel
    for rel in ("include/vcr_3dregs.h", "include/vcr_vtxplan.h", "include/vcr_fifocredit.h",
                "include/vcr_3dseq.h", "include/vcr_cmdfifo.h", "common/vcr_fmt.c", "common/vcr_fog.c"):
        assert (base_root / rel).read_bytes() == (KMD / rel).read_bytes(), rel


# ---- mutations: each deliberate breakage, and the check that catches it ---------------------

MUTANTS = {
    # name: (file, old, new, categories any one of which must report it)
    "never-put-the-fan-bit-back": (
        "display/vcrdd_d3d.c", "    if (!VcrDd3dSetupMode(pd, cp->mode))\n        w->prepared = 0;",
        "    if (0 && !VcrDd3dSetupMode(pd, cp->mode))\n        w->prepared = 0;", {"P2_FAN"}),
    "no-restore-after-a-restart": (
        "display/vcrdd_d3d.c", "    if (!cp->st.fan)\n        return;\n    sent = pd->vtx_sent;",
        "    if (!cp->st.fan || cp->st.single)\n        return;\n    sent = pd->vtx_sent;", {"P2_FAN"}),
    "ignore-the-guard": (
        "display/vcrdd_3d.c", "    if (pd->d3d_fast & VCR_FS_NOGUARD)\n        return 0;",
        "    return 0;", {"P2_GUARD"}),
    "write-before-the-guard": (
        "display/vcrdd_3d.c",
        "    if (st_big(pd, w, n))\n        return VCR3D_ST_RESTART;\n    if (!emit(pd, w, n))\n"
        "        return VCR3D_ST_FAIL;",
        "    if (!emit(pd, w, n))\n        return VCR3D_ST_FAIL;\n    if (st_big(pd, w, n))\n"
        "        return VCR3D_ST_RESTART;", {"P2_GUARD", "P2_TRIS"}),
    "no-single-after-a-big-start": (
        "display/vcrdd_d3d.c",
        "            vcr_strip_break(&cp->st);\n            cp->st.single = 1;\n            trips++;",
        "            trips++;", {"P2_GUARD"}),
    "guard-at-or-above-256": (
        "include/vcr_3dstrip.h", "return (bits & 0x7fffffffu) > VCR_ST_GUARD_BITS;",
        "return (bits & 0x7fffffffu) >= VCR_ST_GUARD_BITS;", {"P2_PATTERN"}),
    "guard-at-512": (
        "include/vcr_3dstrip.h", "#define VCR_ST_GUARD_BITS 0x43800000u",
        "#define VCR_ST_GUARD_BITS 0x44000000u", {"P2_GUARD"}),
    "wrong-parity-no-swap-on-odd-starts": (
        "display/vcrdd_d3d.c",
        "ULONG j0 = cp->fan ? 0 : (k & 1) ? k + 1 : k, j1 = cp->fan || !(k & 1) ? k + 1 : k;",
        "ULONG j0 = cp->fan ? 0 : k, j1 = k + 1;", {"P2_TRIS"}),
    "wrong-fan-pivot": (
        "display/vcrdd_d3d.c", "ULONG j0 = cp->fan ? 0 : (k & 1) ? k + 1 : k,",
        "ULONG j0 = cp->fan ? k : (k & 1) ? k + 1 : k,", {"P2_TRIS"}),
    "fan-bit-never-set": (
        "display/vcrdd_d3d.c", "o.fan ? cp->mode | SM_FAN : cp->mode;", "o.fan ? cp->mode : cp->mode;",
        {"P2_TRIS", "P2_MODE"}),
    "cont-sends-the-wrong-vertex": (
        "display/vcrdd_d3d.c", "r = VcrDd3dStripNext(pd, &w->d, smode, v2);",
        "r = VcrDd3dStripNext(pd, &w->d, smode, v1);", {"P2_TRIS"}),
    "arm-with-bit-2-clear": (
        "display/vcrdd_d3d.c", "    if (!(pd->d3d_fast & VCR_FS_STRIP))\n        return 0;\n", "",
        {"P1_TRACE", "P1_LIVE"}),
    "default-includes-bit-2": (
        "include/vcr_ioctl.h", "#define VCR_FS_DEFAULT          (VCR_FS_PACKED | VCR_FS_W1SHARE)",
        "#define VCR_FS_DEFAULT          (VCR_FS_PACKED | VCR_FS_W1SHARE | VCR_FS_STRIP)",
        {"P1_TRACE", "P1_DEFAULT", "P1_LIVE"}),
    "noguard-without-bit-2": (
        "display/vcrdd_2d.c",
        "    if (!(fast & (VCR_FS_STRIP | VCR_FS_AUTOSTRIP)))\n        fast &= ~VCR_FS_NOGUARD;", "",
        {"P1_RES", "P1_LOG"}),
    "line-52-without-bit-2": (
        "display/vcrdd_2d.c", "    if (fast & VCR_FS_STRIP)\n        VcrDd(VCR_LV_INFO, VCR_EV_DD_D3D, 52,",
        "    if (1)\n        VcrDd(VCR_LV_INFO, VCR_EV_DD_D3D, 52,", {"P1_LOG"}),
    "refusal-by-state-or-range-ignored": (
        "display/vcrdd_d3d.c", "cp->part != VCR_CS_A || !n", "cp->part == VCR_CS_B || !n",
        {"P2_REFUSED", "P2_PATTERN", "P2_TRIS"}),
    "command-fifo-not-refused": (
        "display/vcrdd_d3d.c", "if (pd->cf.on || pd->cf.armed || cp->part",
        "if (pd->cf.armed || cp->part", {"P2_REFUSED", "P2_PATTERN"}),
    "census-counts-nothing-sent": (
        "display/vcrdd_d3d.c",
        "        cs_a_count(cp, &o);                 /* the census counts what was sent */\n", "",
        {"P2_CENSUS", "P2_CMDS"}),
    "payload-not-counted": (
        "display/vcrdd_d3d.c", "    payload(w, sent);\n    c->st_live_prims", "    c->st_live_prims",
        {"P2_PAYLOAD"}),
    # proof 3 - a stall the FIFO guard recovers. The first: the first part A build, which
    # stopped the primitive at a recovered FAIL and lost the rest (the 2026-12-24 review)
    "recovery-stops-the-primitive": (
        "display/vcrdd_d3d.c", "            } else if (pd->g2d_ok) {\n",
        "            } else if (0) {\n", {"P3_LOST"}),
    "recovery-keeps-continuing": (
        "display/vcrdd_d3d.c", "                cp->st.single = 1;\n                next = k + 1;\n",
        "                continue;\n", {"P3_RESET", "P3_CHIP"}),
    "census-counts-the-dropped-triangle": (
        "display/vcrdd_d3d.c", "                cp->st.single = 1;\n                next = k + 1;\n",
        "                cs_a_count(cp, &o);\n                cp->st.single = 1;\n"
        "                next = k + 1;\n", {"P3_CENSUS"}),
}


@pytest.mark.parametrize("name", sorted(MUTANTS))
def test_each_breakage_is_caught(name, fixed, tmp_path):
    """Each mutant of the driver (or of a header it includes) fails the proof
    in the category named - so the proof can see the defect it exists for.
    A clone without BASE sees proof 1's mutants through the frozen digest."""
    objs, have_base = fixed
    rel, old, new, cats = MUTANTS[name]
    root = tmp_path / "mutant"
    for d in ("include", "common", "display"):
        shutil.copytree(KMD / d, root / d)
    path = root / rel
    text = path.read_text(encoding="latin-1")
    assert text.count(old) == 1, f"{name}: the mutation's anchor is not in {rel} exactly once"
    path.write_text(text.replace(old, new), encoding="latin-1")
    srcs = {r: (root / r).read_text(encoding="latin-1") for r in FILES}
    exe = _with(tmp_path / "b", objs, srcs, root, strict=False)
    rc, out = _run(exe, "quick")
    seen = set(re.findall(r"^FAIL (\w+)", out, re.M))
    if not have_base and cats <= {"P1_TRACE", "P1_RES", "P1_LOG"}:
        here, _ = _digest(out, "D")
        assert here != FROZEN_QUICK, f"{name}: the default-off digest did not move"
        return
    assert rc != 0 and seen & cats, f"{name}: caught by {sorted(seen)}, want one of {sorted(cats)}"
