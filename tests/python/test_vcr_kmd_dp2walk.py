"""vcr-kmd D3D HAL (clean-room lane): the DrawPrimitives2 walk ends a stream
that stops inside an IMM command's alignment pad as SHORT, and reads nothing
past the end of any stream (fixed 2026-12-23).

walk() in display/vcrdd_d3d.c aligned p to the next DWORD for the inline
vertices of TRIANGLEFAN_IMM and LINELIST_IMM BEFORE checking that the pad
was in the stream. A stream that ended inside the pad left p past end, and
NEED() reads that negative remainder as a huge unsigned length, so every
later check passed: a 14-byte stream answered DD_OK and drew 100 triangles
from the 3,264 bytes after it. That code runs in kernel mode on the Voodoo 5
6000 in .124, where a read off the end of the runtime's buffer can bug-check
the box. The bad: path logged p[0] as well, one byte past the end whenever
the failing NEED() stood at the end. Now NEED_PAD4() NEEDs the pad like any
other bytes, and bad: logs the opcode the walk saved.

What is pinned here:
- the source: both IMM cases NEED the pad before p steps over it; bad: logs
  the saved opcode, and the walk reads p[0] only while p < end;
- the WHOLE walk, today's against a frozen copy of origin/master eb7d0ce5's
  (byte for byte, md5 pinned), both compiled from their true source on the
  true callees (set_rs, prepare, tri, imm_tri, payload, rec_size, rw, rd,
  the census helpers, G49 part A's strip_a/strip_a_end and part B's
  strip_b/strip_b_end - with Diag\\D3DFastSetup bits 2 and 3 CLEAR and every
  other bit set, so neither part sends anything: their chip calls are faked
  to trace and count, and never run).
  Every other callee is faked and traced: N random DP2
  streams over every opcode. A well-formed stream walks the same: the same
  answer and error offset, the same ordered trace of every callee call with
  its arguments (triangles, their vertex pointers and the bytes read from
  them, state sends, target changes, clears, TEXBLTs, parse-unknown calls,
  log lines), and the same context afterwards. A stream cut inside an IMM pad
  is now short at the pad, having done exactly what the frozen walk did on
  the stream without that command. Every other cut ends where it ended
  before, and only the 513/6 line's b changes: it is now the opcode;
- the guard: every stream is also walked at the end of a mapping whose next
  8 MB are PROT_NONE. Today's walk never faults. The frozen walk faults
  exactly where it drew from past the end, or logged p[0] at the end;
- short streams: both IMM pads, pads of 1, 2 and 3 bytes at every cut
  position, and a stream that ends where the failing NEED() stands. Today's
  walk takes the bad path, draws nothing and reads nothing past the end. The
  frozen walk gets every one wrong;
- the harness's DDK values are the DDK's, whenever mingw and the DDK
  headers are on this host.
"""
import hashlib
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
KMD = REPO / "voodoo-cleanroom" / "vcr-kmd"
D3D = (KMD / "display" / "vcrdd_d3d.c").read_text(encoding="latin-1")
D3H = (KMD / "display" / "vcrdd_3d.h").read_text(encoding="latin-1")
FGH = (KMD / "include" / "vcr_fifoguard.h").read_text(encoding="latin-1")
IOH = (KMD / "include" / "vcr_ioctl.h").read_text(encoding="latin-1")
FROZEN_AT = "eb7d0ce5"


def _code(src):
    """the C without comments"""
    src = re.sub(r"/\*.*?\*/", "", src, flags=re.S)
    return re.sub(r"//[^\n]*", "", src)


def _fn(src, sig):
    """the function DEFINED by sig (a line starting with it) through its closing brace"""
    m = re.search(r"^" + re.escape(sig), src, re.M)
    assert m, f"no definition starting with {sig!r}"
    return src[m.start():src.index("\n}\n", m.start()) + 3]


def _struct(src, name):
    m = re.search(rf"^typedef struct {name} \{{.*?^\}} {name};\n", src, re.S | re.M)
    assert m, f"no struct {name}"
    return m.group(0)


def _define(src, name):
    m = re.search(rf"^#define {name}(?:\([^)]*\))?\s+[^\n]+\n", src, re.M)
    assert m, f"no #define {name}"
    return m.group(0)


def _case(code, label):
    """one case of the walk's switch: its label through the next label"""
    i = code.index(label)
    ends = [j for j in (code.find("\n        case ", i + len(label)),
                        code.find("\n        default:", i)) if j > 0]
    return code[i:min(ends)]


WALK = _fn(D3D, "static HRESULT walk(")

# display/vcrdd_d3d.c walk() at origin/master eb7d0ce5 (2026-12-23), the last
# build before the IMM pad fix, byte for byte (md5 of the slice
# a918aacb8e88f1225d0db45ba65275a7; a1604742 carries the same walk). What
# every well-formed stream must still do.
FROZEN_OLD_WALK = r'''static HRESULT walk(dp2walk *w, const UCHAR *cmds, ULONG len, LPDWORD rstates, DWORD *erroff)
{
    const UCHAR *p = cmds, *end = cmds + len;
    vcr_d3dctx *c = w->c;
    cs_prim cp;                 /* G49's census: the drawing case's shadow (counts only) */
    while (p < end) {
        const UCHAR *hdr = p;
        BYTE op;
        ULONG n, i, sz;
        NEED(sizeof(D3DNTHAL_DP2COMMAND));
        op = p[0];
        n = rw(p + 2);
        p += sizeof(D3DNTHAL_DP2COMMAND);
        switch (op) {
        case D3DNTDP2OP_RENDERSTATE:
            NEED(n * 8);
            for (i = 0; i < n; i++)
                set_rs(w, rd(p + i * 8), rd(p + i * 8 + 4), rstates);
            p += n * 8;
            break;
        case D3DNTDP2OP_TEXTURESTAGESTATE:
            NEED(n * 8);
            for (i = 0; i < n; i++) {
                WORD stage = rw(p + i * 8), st = rw(p + i * 8 + 2);
                DWORD v = rd(p + i * 8 + 4);
                DWORD *ts = stage == 0 ? c->tss : stage == 1 ? c->tss1 : NULL;
                DWORD *th = stage == 0 ? &c->tex_handle : &c->tex_handle1;
                if (!ts || st >= TSS_MAX)
                    continue;
                if (st == D3DTSS_TEXTUREMAP) {
                    *th = v;
                    c->dirty = 1;
                    VcrDd(VCR_LV_DEBUG, VCR_EV_DD_D3D, 14, stage, v, 0, "stage %u texture %u",
                          stage, v);
                } else if (ts[st] != v) {
                    ts[st] = v;
                    c->dirty = 1;
                }
            }
            p += n * 8;
            break;
        case D3DNTDP2OP_TRIANGLELIST: {
            ULONG s;
            NEED(2);
            s = rw(p);
            p += 2;
            cs_begin(c, &cp, VCR_CS_NONE);          /* census: counted, never stripped */
            for (i = 0; i < n; i++)
                tri(w, s + 3 * i, s + 3 * i + 1, s + 3 * i + 2);
            cs_family(c, &cp, VCR_CS_L);
            break;
        }
        case D3DNTDP2OP_TRIANGLESTRIP: {
            ULONG s;
            NEED(2);
            s = rw(p);
            p += 2;
            cs_a_begin(c, &cp, s + n + 1 < w->nverts, 0);       /* census: part A */
            for (i = 0; i < n; i++) {
                ULONG t0 = c->tris;
                if (i & 1)
                    tri(w, s + i + 1, s + i, s + i + 2);    /* keep the winding */
                else
                    tri(w, s + i, s + i + 1, s + i + 2);
                cs_a_tri(&cp, i, (i & 1) ? s + i + 1 : s + i, (i & 1) ? s + i : s + i + 1,
                         s + i + 2, c->tris != t0);
            }
            cs_a_end(c, &cp, VCR_CS_S);
            break;
        }
        case D3DNTDP2OP_TRIANGLEFAN: {
            ULONG s;
            NEED(2);
            s = rw(p);
            p += 2;
            cs_a_begin(c, &cp, s + n + 1 < w->nverts, 1);       /* census: part A */
            for (i = 0; i < n; i++) {
                ULONG t0 = c->tris;
                tri(w, s, s + i + 1, s + i + 2);
                cs_a_tri(&cp, i, s, s + i + 1, s + i + 2, c->tris != t0);
            }
            cs_a_end(c, &cp, VCR_CS_F);
            break;
        }
        case D3DNTDP2OP_INDEXEDTRIANGLELIST:          /* absolute v1 v2 v3 wFlags */
            NEED(n * 8);
            cs_b_begin(c, &cp);                     /* census: part B */
            for (i = 0; i < n; i++) {
                ULONG t0 = c->tris;
                tri(w, rw(p + i * 8), rw(p + i * 8 + 2), rw(p + i * 8 + 4));
                cs_b_tri(&cp, rw(p + i * 8), rw(p + i * 8 + 2), rw(p + i * 8 + 4), c->tris != t0);
            }
            cs_b_end(c, &cp, VCR_CS_IL);
            p += n * 8;
            break;
        case D3DNTDP2OP_INDEXEDTRIANGLELIST2: {       /* start, then v1 v2 v3 relative */
            ULONG s;
            NEED(2 + n * 6);
            s = rw(p);
            p += 2;
            cs_b_begin(c, &cp);                     /* census: part B */
            for (i = 0; i < n; i++) {
                ULONG t0 = c->tris;
                tri(w, s + rw(p + i * 6), s + rw(p + i * 6 + 2), s + rw(p + i * 6 + 4));
                cs_b_tri(&cp, s + rw(p + i * 6), s + rw(p + i * 6 + 2), s + rw(p + i * 6 + 4),
                         c->tris != t0);
            }
            cs_b_end(c, &cp, VCR_CS_IL2);
            p += n * 6;
            break;
        }
        case D3DNTDP2OP_INDEXEDTRIANGLESTRIP:
        case D3DNTDP2OP_INDEXEDTRIANGLEFAN: {         /* start, then n + 2 relative indices */
            ULONG s, fan = op == D3DNTDP2OP_INDEXEDTRIANGLEFAN;
            NEED(2 + (n + 2) * 2);
            s = rw(p);
            p += 2;
            cs_a_begin(c, &cp, cs_idx_ok(p, n + 2, s, w->nverts), fan);    /* census: part A */
            for (i = 0; i < n; i++) {
                ULONG a = s + rw(p + i * 2), b = s + rw(p + (i + 1) * 2),
                      cc = s + rw(p + (i + 2) * 2);
                ULONG t0 = c->tris;
                if (op == D3DNTDP2OP_INDEXEDTRIANGLEFAN)
                    tri(w, s + rw(p), b, cc);
                else if (i & 1)
                    tri(w, b, a, cc);
                else
                    tri(w, a, b, cc);
                cs_a_tri(&cp, i, fan ? s + rw(p) : (i & 1) ? b : a, fan ? b : (i & 1) ? a : b, cc,
                         c->tris != t0);
            }
            cs_a_end(c, &cp, fan ? VCR_CS_IF : VCR_CS_IS);
            p += (n + 2) * 2;
            break;
        }
        case D3DNTDP2OP_TRIANGLEFAN_IMM: {            /* edge flags, then n + 2 inline vertices */
            const UCHAR *v;
            NEED(4);
            p += 4;
            p = cmds + ((p - cmds + 3) & ~3);       /* vertex data is DWORD aligned */
            NEED((n + 2) * w->stride);
            v = p;
            cs_a_begin(c, &cp, 1, 1);               /* census: part A, inline: in range */
            for (i = 0; i < n && w->stride; i++) {
                ULONG t0 = c->tris;
                imm_tri(w, v, v + (i + 1) * w->stride, v + (i + 2) * w->stride);
                cs_a_tri(&cp, i, 0, i + 1, i + 2, c->tris != t0);  /* ids: the inline positions */
            }
            cs_a_end(c, &cp, VCR_CS_IMM);
            p += (n + 2) * w->stride;
            break;
        }
        case D3DNTDP2OP_LINELIST_IMM:                 /* 2n inline vertices: not drawn yet */
            p = cmds + ((p - cmds + 3) & ~3);
            NEED(2 * n * w->stride);
            p += 2 * n * w->stride;
            break;
        case D3DNTDP2OP_POINTS:                       /* n x {wCount, wVStart}: not drawn yet */
            NEED(n * 4);
            p += n * 4;
            break;
        case D3DNTDP2OP_LINELIST:
        case D3DNTDP2OP_LINESTRIP:
            NEED(2);
            p += 2;
            break;
        case D3DNTDP2OP_INDEXEDLINELIST:
            NEED(n * 4);
            p += n * 4;
            break;
        case D3DNTDP2OP_INDEXEDLINELIST2:
            NEED(2 + n * 4);
            p += 2 + n * 4;
            break;
        case D3DNTDP2OP_INDEXEDLINESTRIP:
            NEED(2 + (n + 1) * 2);
            p += 2 + (n + 1) * 2;
            break;
        case D3DNTDP2OP_UPDATEPALETTE:
            for (i = 0; i < n; i++) {
                NEED(8);
                sz = rw(p + 6);
                p += 8;
                NEED(sz * 4);
                p += sz * 4;
            }
            break;
        case D3DNTDP2OP_SETRENDERTARGET:
            NEED(n * 8);
            for (i = 0; i < n; i++) {
                PDD_SURFACE_LOCAL rt = handle_get(c->ddlcl, rd(p + i * 8)),
                                  zb = handle_get(c->ddlcl, rd(p + i * 8 + 4));
                if (!rt)
                    VcrDd(VCR_LV_WARN, VCR_EV_DD_D3D, 4, rd(p + i * 8), rd(p + i * 8 + 4), 0,
                          "SETRENDERTARGET: no surface for handle %u", rd(p + i * 8));
                if (rt) {
                    ULONG bits;
                    c->rt = rt;
                    c->zb = zb;
                    bits = target_of(c);
                    if (in_vidmem(rt) && !c->target.fmt)
                        target_refused(c, bits, "SETRENDERTARGET (not drawn)");
                    VcrDd3dDrawTarget(&w->d, &c->target);   /* the Z scale follows it */
                    c->dirty = 1;
                    w->prepared = 0;
                    w->flip_ok = 0;     /* the new target is checked against a flip too */
                    w->trt_ok = 0;      /* and has its own DRAW use (tiled targets) */
                    /* drawable follows the NEW target: one refused (or not in
                     * video memory) is empty (fmt 0), and a walk that could
                     * draw into the old one must not carry on into it. An
                     * accepted target at offset 0 IS drawable - the heap
                     * starts there (vcrdd_3d.h) */
                    w->drawable = c->pd->g2d_ok && !c->pd->exclusive_pid &&
                                  c->target.fmt && (c->target.rt_pitch & 0xf) == 0;
                    w->drawable = w->drawable && !fifo_blocked(w, VCR_FG_AT_SETRT);
                }
            }
            p += n * 8;
            break;
        case D3DNTDP2OP_CLEAR: {                      /* flags color depth stencil, n RECTs */
            NEED(16 + n * sizeof(RECT));
            clear_rects(w, rd(p), rd(p + 4), rd(p + 8), (const RECTL *)(p + 16), n);
            p += 16 + n * sizeof(RECT);
            break;
        }
        case D3DNTDP2OP_TEXBLT:
            NEED(n * sizeof(D3DNTHAL_DP2TEXBLT));
            for (i = 0; i < n; i++) {
                D3DNTHAL_DP2TEXBLT t;
                memcpy(&t, p + i * sizeof t, sizeof t);
                VcrDd(VCR_LV_DEBUG, VCR_EV_DD_D3D, 13, t.dwDDDestSurface, t.dwDDSrcSurface,
                      ((ULONG)t.rSrc.right << 16) | (ULONG)t.rSrc.bottom,
                      "TEXBLT %u <- %u (%dx%d)", t.dwDDDestSurface, t.dwDDSrcSurface,
                      t.rSrc.right - t.rSrc.left, t.rSrc.bottom - t.rSrc.top);
                texblt(w, &t);
            }
            p += n * sizeof(D3DNTHAL_DP2TEXBLT);
            break;
        case VCR_D3DOP_EXIT:
            /* DX5 execute-buffer EXIT (D3DOP_EXIT = 11): DP2 reuses the execute
             * buffer's opcode numbers (1/2/3/8 are the same instructions), so
             * an execute-buffer title's stream arrives here ending in EXIT.
             * It ends the stream - it is not an unknown command. Answering
             * COMMAND_UNPARSED at it sent Jedi Knight (DX5) down D3DIM's
             * fallback, which reallocated the buffer and crashed in a rep
             * movsd to 0xbf7ffffc (.124, V5 6000, 2026-09-28); every one of
             * the 47 "unparsed" was 4 bytes before the end of its stream. */
            return DD_OK;
        case D3DNTDP2OP_EXT:
            NEED(8);
            sz = rd(p + 4);
            NEED(8 + sz);
            p += 8 + sz;
            break;
        default:
            sz = rec_size(op);
            if (sz) {
                NEED(n * sz);
                p += n * sz;
                break;
            }
            /* unknown: the runtime parses it, and tells us where to resume */
            if (g_parse_unknown) {
                PVOID next = NULL;
                HRESULT hr = g_parse_unknown((LPVOID)hdr, &next);
                c->unparsed++;
                if (SUCCEEDED(hr) && next && (const UCHAR *)next > hdr &&
                    (const UCHAR *)next <= end) {
                    p = (const UCHAR *)next;
                    break;
                }
            }
            *erroff = (DWORD)(hdr - cmds);
            VcrDd(VCR_LV_WARN, VCR_EV_DD_D3D, 5, op, *erroff, len, "DP2: opcode %u unparsed at %u",
                  op, *erroff);
            return D3DNTERR_COMMAND_UNPARSED;
        }
    }
    return DD_OK;
bad:
    VcrDd(VCR_LV_WARN, VCR_EV_DD_D3D, 6, p[0], (ULONG)(p - cmds), len,
          "DP2: stream ends inside a command at %u of %u", (ULONG)(p - cmds), len);
    *erroff = (DWORD)(p - cmds);
    return D3DNTERR_COMMAND_UNPARSED;
}
'''

# its NEED(), as it stood beside it
FROZEN_NEED = "#define NEED(n)  do { if ((ULONG)(end - p) < (ULONG)(n)) goto bad; } while (0)\n"

# The DX7 DDK values the harness types by hand (d3dtypes.h, d3dnthal.h,
# ddraw.h), checked against the DDK's own headers by
# test_the_harness_ddk_values_are_the_ddks
DDK_VALUES = r'''#define DD_OK 0
#define D3DNTERR_COMMAND_UNPARSED ((HRESULT)0x88760BB8u)
#define D3DRENDERSTATE_TEXTUREHANDLE 1
#define D3DRENDERSTATE_FILLMODE 8
#define D3DRENDERSTATE_SHADEMODE 9
#define D3DRENDERSTATE_CULLMODE 22
#define D3DSHADE_FLAT 1
#define D3DFILL_POINT 1
#define D3DFILL_WIREFRAME 2
#define D3DCULL_NONE 1
#define D3DCULL_CW 2
#define D3DCULL_CCW 3
#define D3DTSS_TEXTUREMAP 0
#define D3DTSS_TEXCOORDINDEX 11
#define D3DNTDP2OP_POINTS 1
#define D3DNTDP2OP_INDEXEDLINELIST 2
#define D3DNTDP2OP_INDEXEDTRIANGLELIST 3
#define D3DNTDP2OP_RENDERSTATE 8
#define D3DNTDP2OP_LINELIST 15
#define D3DNTDP2OP_LINESTRIP 16
#define D3DNTDP2OP_INDEXEDLINESTRIP 17
#define D3DNTDP2OP_TRIANGLELIST 18
#define D3DNTDP2OP_TRIANGLESTRIP 19
#define D3DNTDP2OP_INDEXEDTRIANGLESTRIP 20
#define D3DNTDP2OP_TRIANGLEFAN 21
#define D3DNTDP2OP_INDEXEDTRIANGLEFAN 22
#define D3DNTDP2OP_TRIANGLEFAN_IMM 23
#define D3DNTDP2OP_LINELIST_IMM 24
#define D3DNTDP2OP_TEXTURESTAGESTATE 25
#define D3DNTDP2OP_INDEXEDTRIANGLELIST2 26
#define D3DNTDP2OP_INDEXEDLINELIST2 27
#define D3DNTDP2OP_VIEWPORTINFO 28
#define D3DNTDP2OP_WINFO 29
#define D3DNTDP2OP_SETPALETTE 30
#define D3DNTDP2OP_UPDATEPALETTE 31
#define D3DNTDP2OP_ZRANGE 32
#define D3DNTDP2OP_SETMATERIAL 33
#define D3DNTDP2OP_SETLIGHT 34
#define D3DNTDP2OP_CREATELIGHT 35
#define D3DNTDP2OP_SETTRANSFORM 36
#define D3DNTDP2OP_EXT 37
#define D3DNTDP2OP_TEXBLT 38
#define D3DNTDP2OP_STATESET 39
#define D3DNTDP2OP_SETPRIORITY 40
#define D3DNTDP2OP_SETRENDERTARGET 41
#define D3DNTDP2OP_CLEAR 42
#define D3DNTDP2OP_SETTEXLOD 43
#define D3DNTDP2OP_SETCLIPPLANE 44
'''

# the fixed-size records rec_size() knows, and their DDK sizes
REC_SIZES = {"VIEWPORTINFO": 16, "WINFO": 8, "SETPALETTE": 12, "ZRANGE": 8, "SETMATERIAL": 68,
             "CREATELIGHT": 4, "SETTRANSFORM": 68, "STATESET": 12, "SETPRIORITY": 8,
             "SETTEXLOD": 8, "SETCLIPPLANE": 20}

HARNESS = r'''
/* walk() WHOLE from its true source: today's (walk_new) and the frozen copy
 * of origin/master eb7d0ce5 (walk_old), with the true set_rs(), prepare(),
 * tri(), imm_tri(), payload(), rec_size(), rw(), rd(), the census helpers,
 * structs and limits, all pasted in by the test. Every other callee is
 * faked, and records its call and arguments in one ordered trace:
 * prepare()'s callees; the chip (VcrDd3dTarget/State, and VcrDd3dTriangle,
 * which READS every byte of its three vertices, as the setup unit is fed
 * them); the handle table; the target; the stale-FIFO guard; the clears;
 * TEXBLT; the runtime's parse-unknown callback; and the log, which formats
 * with the driver's own vcr_vsnprintf into a ring-sized message. The guard: a
 * stream can be put at the end of a mapping whose next 8 MB are PROT_NONE,
 * so a read at or past its end faults, and is caught with its address. */
#define _GNU_SOURCE
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdarg.h>
#include <stddef.h>
#include <stdint.h>
#include <setjmp.h>
#include <signal.h>
#include <sys/mman.h>
#include "vcr_fmt.c"
#include "vcr_log.h"
#include "vcr_events.h"
#include "vcr_3dregs.h"
#include "vcr_legacyrs.h"
#include "vcr_3dstrip.h"

typedef unsigned int ULONG;
typedef unsigned int DWORD;
typedef unsigned short WORD;
typedef unsigned char UCHAR;
typedef unsigned char BYTE;
typedef int BOOL;
typedef int LONG;
typedef int HRESULT;
typedef DWORD *LPDWORD;
typedef void *PVOID;
typedef void *LPVOID;
typedef void *PDD_SURFACE_LOCAL;
typedef void *PDD_DIRECTDRAW_LOCAL;
#define TRUE 1
#define FALSE 0
#define SUCCEEDED(hr) ((HRESULT)(hr) >= 0)
/*@DDK@*/
typedef struct { BYTE bCommand, bReserved; WORD wCount; } D3DNTHAL_DP2COMMAND;
typedef struct { LONG x, y; } POINT;
typedef struct { LONG left, top, right, bottom; } RECT;
typedef struct { LONG left, top, right, bottom; } RECTL;
typedef struct {
    DWORD dwDDDestSurface, dwDDSrcSurface;
    POINT pDest;
    RECTL rSrc;
    DWORD dwFlags;
} D3DNTHAL_DP2TEXBLT;
/*@RECS@*/
typedef HRESULT (*PFND3DNTPARSEUNKNOWNCOMMAND)(LPVOID cmds, LPVOID *next);
_Static_assert(sizeof(D3DNTHAL_DP2COMMAND) == 4, "DP2COMMAND");
_Static_assert(sizeof(D3DNTHAL_DP2TEXBLT) == 36, "DP2TEXBLT");
_Static_assert(sizeof(RECT) == 16, "RECT");
/*@CONSTS@*/

typedef struct VCR_PDEV {
    ULONG g2d_ok, exclusive_pid, vtx_sent, prof_on, d3d_fast;
    struct { unsigned long tris; } prof;
    struct { int on, armed; } cf;
} VCR_PDEV;
/*@TYPES@*/

ULONG g_vcr_eng_resets;
static ULONG g_tex_writes;
static PFND3DNTPARSEUNKNOWNCOMMAND g_parse_unknown;

/* ---- the trace ---- */
enum { EV_TRT = 1, EV_FLIP, EV_BASE, EV_REGS, EV_FLUSH, EV_TS0, EV_TS1, EV_VPLAN, EV_TARGET,
       EV_STATE, EV_TRI, EV_HGET, EV_VIDMEM, EV_TOF, EV_TREF, EV_DRAWT, EV_FIFO, EV_CLEAR,
       EV_TEXBLT, EV_PARSE, EV_LOG, EV_PARTA };
typedef struct { ULONG kind, a, b, c, d, e, f; char msg[VCR_LOG_MSG_LEN]; } ev_t;
#define EV_MAX 16384
typedef struct {
    HRESULT rc;
    DWORD erroff;
    int faulted, nev, lost;
    ULONG fault_at;                 /* the faulting read, as an offset from the stream's start */
    vcr_d3dctx c;
    dp2walk w;
    VCR_PDEV pd;
    DWORD rst[RS_MAX];
    ULONG resets, texw;
    ev_t ev[EV_MAX];
} run_t;
static run_t *cur;

static ev_t *ev_add(ULONG kind, ULONG a, ULONG b, ULONG c, ULONG d, ULONG e, ULONG f)
{
    ev_t *x;
    if (cur->nev >= EV_MAX) {
        cur->lost++;
        return NULL;
    }
    x = &cur->ev[cur->nev++];
    memset(x, 0, sizeof *x);
    x->kind = kind;
    x->a = a;
    x->b = b;
    x->c = c;
    x->d = d;
    x->e = e;
    x->f = f;
    return x;
}

static ULONG h32(const void *p, size_t n)           /* FNV-1a */
{
    const UCHAR *u = p;
    ULONG h = 2166136261u;
    while (n--)
        h = (h ^ *u++) * 16777619u;
    return h;
}

/* a pointer, as the trace keeps it: into the vertex buffer, or an offset from
 * the stream's first byte (at or past its end too) - so a stream walked at
 * another address traces the same */
static UCHAR vb[64 * 48];                           /* 63 vertices of 44 bytes fit */
static const UCHAR *g_cmds;
static ULONG g_len, g_stride;
#define PK_VB   1u
#define PK_CMD  2u
#define PK_ELSE 3u
#define PK_OFF(code) ((code) & 0x0fffffffu)
static ULONG pcode(const void *q)
{
    uintptr_t u = (uintptr_t)q, v = (uintptr_t)vb, s = (uintptr_t)g_cmds;
    if (u >= v && u < v + sizeof vb)
        return PK_VB << 28 | (ULONG)(u - v);
    if (g_cmds && u >= s && u - s < (1u << 28))
        return PK_CMD << 28 | (ULONG)(u - s);
    return PK_ELSE << 28;
}

static int surf[32];                                /* the surfaces handle_get() hands out */
static ULONG sidx(const void *s)
{
    return s ? (ULONG)((const int *)s - surf) + 1 : 0;
}

/* what a world plans to go wrong, and the counts that decide when */
static int fail_mod, fail_at, base_mod, send_mod, fifo_mod, parse_mode;
static int n_tri, n_base, n_send, n_fifo;

/* ---- prepare()'s callees ---- */
static void trt_check(dp2walk *w)
{
    ev_add(EV_TRT, (ULONG)w->trt_ok, 0, 0, 0, 0, 0);
    w->trt_ok = 1;
}
static void flip_check(dp2walk *w)
{
    ev_add(EV_FLIP, (ULONG)w->flip_ok, 0, 0, 0, 0, 0);
    w->flip_ok = 1;
}
static BOOL baseline(dp2walk *w)
{
    BOOL ok = !(base_mod && ++n_base % base_mod == 0);
    ev_add(EV_BASE, (ULONG)w->based, (ULONG)ok, 0, 0, 0, 0);
    w->based = 1;
    return ok;
}
static void compute_regs(vcr_d3dctx *c)             /* the chip's state: the context's alone */
{
    ev_add(EV_REGS, c->dirty, c->tex_handle, c->tex_handle1, h32(c->rs, sizeof c->rs),
           h32(c->tss, sizeof c->tss), h32(c->tss1, sizeof c->tss1));
    memset(&c->regs, 0, sizeof c->regs);
    c->regs.textured = c->tex_handle != 0;
    c->regs.textured1 = (c->tex_handle1 & 1) != 0;
    c->regs.fbzColorPath = c->regs.textured ? CP_TEXTURE : 0;
    c->regs.setupMode = SM_W0 | SM_ST0 | (c->regs.textured1 ? SM_W1 | SM_ST1 : 0);
    c->regs.fbzMode = c->rs[D3DRENDERSTATE_CULLMODE];
    c->regs.fogMode = c->rs[28] & 3;
    c->fog_vertex = c->rs[28] & 1;
    c->tex_ok = c->tex_handle % 3 != 0;
    c->tex_w = 8u << (c->tex_handle & 3);
    c->tex_h = 8u << (c->tex_handle >> 2 & 3);
    c->tex1_w = c->tex1_h = 16;
    c->tex_surf0 = c->tex_handle ? (PDD_SURFACE_LOCAL)&surf[c->tex_handle % 32] : NULL;
    c->tex_surf1 = c->tex_handle1 ? (PDD_SURFACE_LOCAL)&surf[c->tex_handle1 % 32] : NULL;
    c->dirty = 0;
}
static void flush_written(vcr_d3dctx *c, PDD_SURFACE_LOCAL s)
{
    (void)c;
    ev_add(EV_FLUSH, sidx(s), 0, 0, 0, 0, 0);
}
static void VcrDd3dTexScale(vcr3d_draw *d, ULONG w, ULONG h)
{
    ev_add(EV_TS0, w, h, 0, 0, 0, 0);
    d->s_scale = (float)w;
    d->t_scale = (float)h;
}
static void VcrDd3dTexScale1(vcr3d_draw *d, ULONG w, ULONG h)
{
    ev_add(EV_TS1, w, h, 0, 0, 0, 0);
    d->s_scale1 = (float)w;
    d->t_scale1 = (float)h;
}
static void vtx_plan(dp2walk *w)
{
    ev_add(EV_VPLAN, w->d.textured, w->d.textured1, w->d.tex_off, w->d.tex1_off, w->d.fog_vertex,
           w->stride);
    w->d.sm = 3u | (w->d.textured ? 8u : 0u);
    w->d.packed = (w->stride & 4) != 0;
}

/* ---- the chip ---- */
static BOOL VcrDd3dTarget(VCR_PDEV *pd, const vcr3d_target *t)
{
    BOOL ok = pd->g2d_ok && !(send_mod && ++n_send % send_mod == 0);
    ev_add(EV_TARGET, h32(t, sizeof *t), (ULONG)ok, 0, 0, 0, 0);
    return ok;
}
static BOOL VcrDd3dState(VCR_PDEV *pd, const vcr3d_regs *r)
{
    BOOL ok = pd->g2d_ok && !(send_mod && ++n_send % send_mod == 0);
    ev_add(EV_STATE, h32(r, sizeof *r), (ULONG)ok, 0, 0, 0, 0);
    return ok;
}
static BOOL VcrDd3dTriangle(VCR_PDEV *pd, const vcr3d_draw *d, const UCHAR *a, const UCHAR *b,
                            const UCHAR *v2)
{
    ULONG i, s = 0;
    BOOL ok;
    for (i = 0; i < g_stride; i++)                  /* every byte of the three vertices, in order */
        s = s * 31u + a[i];
    for (i = 0; i < g_stride; i++)
        s = s * 31u + b[i];
    for (i = 0; i < g_stride; i++)
        s = s * 31u + v2[i];
    ok = !(fail_mod && ++n_tri % fail_mod == fail_at);
    ev_add(EV_TRI, pcode(a), pcode(b), pcode(v2), s, h32(d, sizeof *d), (ULONG)ok);
    pd->vtx_sent += 3 * (g_stride / 4 + 1);
    return ok;
}

/* G49 parts A's and B's chip calls (vcrdd_3d.c): D3DFastSetup bits 2 and 3
 * are clear in this program, so strip_a() and strip_b() must never reach them
 * - traced (the frozen walk has no such event) and counted, never reset */
static int n_part_a;
static ULONG VcrDd3dStripStart(VCR_PDEV *pd, const vcr3d_draw *d, ULONG smode, const UCHAR *a,
                               const UCHAR *b, const UCHAR *v2)
{
    (void)pd; (void)d;
    ev_add(EV_PARTA, smode, pcode(a), pcode(b), pcode(v2), 0, 0);
    n_part_a++;
    return VCR3D_ST_FAIL;
}
static ULONG VcrDd3dStripNext(VCR_PDEV *pd, const vcr3d_draw *d, ULONG smode, const UCHAR *v)
{
    (void)pd; (void)d;
    ev_add(EV_PARTA, smode, pcode(v), 0, 0, 1, 0);
    n_part_a++;
    return VCR3D_ST_FAIL;
}
static ULONG VcrDd3dStripY(const vcr3d_draw *d, const UCHAR *v)   /* part B's y keys */
{
    (void)d;
    ev_add(EV_PARTA, 0, pcode(v), 0, 0, 3, 0);
    n_part_a++;
    return 0;
}
static BOOL VcrDd3dSetupMode(VCR_PDEV *pd, ULONG smode)
{
    (void)pd;
    ev_add(EV_PARTA, smode, 0, 0, 0, 2, 0);
    n_part_a++;
    return FALSE;
}

/* ---- the walk's own callees ---- */
static PDD_SURFACE_LOCAL handle_get(PDD_DIRECTDRAW_LOCAL l, DWORD h)
{
    PDD_SURFACE_LOCAL s = h == 0 || h % 7 == 0 ? NULL : (PDD_SURFACE_LOCAL)&surf[h % 32];
    ev_add(EV_HGET, l != NULL, h, sidx(s), 0, 0, 0);
    return s;
}
static int in_vidmem(PDD_SURFACE_LOCAL s)
{
    int r = sidx(s) % 3 != 0;
    ev_add(EV_VIDMEM, sidx(s), (ULONG)r, 0, 0, 0, 0);
    return r;
}
static ULONG target_of(vcr_d3dctx *c)
{
    ULONG i = sidx(c->rt), z = sidx(c->zb), bits = i & 1 ? 32 : 16;
    memset(&c->target, 0, sizeof c->target);
    c->target.fmt = i % 4;                          /* 0: refused - nothing is drawn */
    c->target.rt_off = i << 16;
    c->target.rt_pitch = i % 5 == 0 ? i * 64 + 8 : i * 64;     /* some not 16-aligned */
    c->target.z_off = z << 17;
    c->target.z_pitch = z * 64;
    c->target.z_on = z != 0;
    c->target.width = 64 * i;
    c->target.height = 48 * i;
    c->target_why = c->target.fmt ? 0 : 2;
    ev_add(EV_TOF, i, z, bits, c->target.fmt, c->target.rt_pitch, 0);
    return bits;
}
static void target_refused(vcr_d3dctx *c, ULONG bits, const char *where)
{
    ev_add(EV_TREF, bits, h32(where, strlen(where)), c->target_why, 0, 0, 0);
}
static void VcrDd3dDrawTarget(vcr3d_draw *d, const vcr3d_target *t)
{
    ev_add(EV_DRAWT, h32(t, sizeof *t), 0, 0, 0, 0, 0);
    d->z_scale = t->fmt == 2 ? 16777215.0f : 65535.0f;
}
static int fifo_blocked(dp2walk *w, ULONG where)
{
    int r = fifo_mod && ++n_fifo % fifo_mod == 0;
    ev_add(EV_FIFO, where, (ULONG)w->fifo_checked, (ULONG)r, 0, 0, 0);
    w->fifo_checked = 1;
    w->fifo_skip = r;
    if (r)
        g_vcr_eng_resets++;                         /* as if the guard reset the engine */
    return r;
}
static void clear_rects(dp2walk *w, DWORD flags, DWORD color, DWORD zbits, const RECTL *r, ULONG n)
{
    ULONG i, h = 0;
    for (i = 0; i < n; i++) {                       /* every rectangle read */
        RECTL x;
        memcpy(&x, (const UCHAR *)r + i * sizeof x, sizeof x);
        h = h * 31u + h32(&x, sizeof x);
    }
    ev_add(EV_CLEAR, flags, color, zbits, n, h, pcode(r));
    w->c->clears++;
}
static void texblt(dp2walk *w, const D3DNTHAL_DP2TEXBLT *t)
{
    (void)w;
    ev_add(EV_TEXBLT, h32(t, sizeof *t), 0, 0, 0, 0, 0);
    g_tex_writes++;                                 /* a texture written: prepare() flushes */
}
static HRESULT parse_unknown(LPVOID cmds, LPVOID *next)    /* the runtime's callback */
{
    const UCHAR *h = cmds;
    ULONG n = (ULONG)h[2] | (ULONG)h[3] << 8;       /* the header only: the payload is the runtime's */
    ev_add(EV_PARSE, pcode(h), h[0], n, (ULONG)parse_mode, 0, 0);
    switch (parse_mode) {
    case 1:
        *next = (LPVOID)(h + 4 + n);                /* skipped: its n bytes */
        return 0;
    case 2:
        return (HRESULT)0x80004005u;                /* failed */
    case 3:
        *next = NULL;                               /* no resume point */
        return 0;
    case 4:
        *next = (LPVOID)h;                          /* not past the command */
        return 0;
    default:
        *next = (LPVOID)(h + 4 + n + 0x10000);      /* past the end */
        return 0;
    }
}
static void VcrDd(ULONG lv, ULONG code, ULONG a, ULONG b, ULONG c, ULONG d, const char *fmt, ...)
{
    va_list ap;
    ev_t *x = ev_add(EV_LOG, lv, code, a, b, c, d);
    if (!x)
        return;
    va_start(ap, fmt);
    vcr_vsnprintf(x->msg, sizeof x->msg, fmt, ap);
    va_end(ap);
}

/*@FUNCS@*/

/* ---- today's walk ---- */
/*@NEED_NEW@*/
/*@WALK_NEW@*/
/* ---- origin/master eb7d0ce5's, frozen ---- */
#undef NEED
/*@NEED_OLD@*/
/*@WALK_OLD@*/

static int fails;
static const char *sect = "";
#define CHECK(x) do { if (!(x)) { printf("  FAIL [%s] line %d: %s\n", sect, __LINE__, #x); fails++; } } while (0)

static ULONG rng = 0x9e3779b9u;
static ULONG rnd(void) { rng ^= rng << 13; rng ^= rng >> 17; rng ^= rng << 5; return rng; }

/* ---- a world: the walk's starting state, and what is planned to go wrong ---- */
typedef struct {
    ULONG nverts, stride, nsets, set_off[8];
    int drawable, g2d_ok, excl, prof_on, rstates_on;
    int fail_mod, fail_at, base_mod, send_mod, fifo_mod, parse_mode;
    ULONG resets0, texw0, seed;
} world_t;
static VCR_PDEV P;
static vcr_d3dctx C;
static dp2walk W;
static DWORD RST[RS_MAX];

static ULONG xs(ULONG *r) { *r ^= *r << 13; *r ^= *r >> 17; *r ^= *r << 5; return *r; }

static void world(const world_t *wd)
{
    ULONG r = wd->seed | 1, i, at;
    memset(&P, 0, sizeof P);
    memset(&C, 0, sizeof C);
    memset(&W, 0, sizeof W);
    memset(RST, 0, sizeof RST);
    P.g2d_ok = (ULONG)wd->g2d_ok;
    P.exclusive_pid = (ULONG)wd->excl;
    P.prof_on = (ULONG)wd->prof_on;
    P.d3d_fast = ~(VCR_FS_STRIP | VCR_FS_AUTOSTRIP);    /* every D3DFastSetup bit but G49's */
    C.in_use = 1;
    C.pd = &P;
    C.ddlcl = (PDD_DIRECTDRAW_LOCAL)&P;
    C.dirty = 1;
    C.rs[D3DRENDERSTATE_CULLMODE] = D3DCULL_CCW;
    for (i = 0; i < 10; i++) {
        at = xs(&r) % RS_MAX;
        C.rs[at] = xs(&r) % 5;
    }
    for (i = 0; i < 6; i++) {
        at = xs(&r) % TSS_MAX;
        C.tss[at] = xs(&r) % 5;
    }
    for (i = 0; i < 4; i++) {
        at = xs(&r) % TSS_MAX;
        C.tss1[at] = xs(&r) % 5;
    }
    C.tex_handle = xs(&r) % 6;
    C.tex_handle1 = xs(&r) % 4;
    C.tris = xs(&r) % 3;
    C.cs_first = xs(&r) % 5 == 0 ? 0xffffffffu : 0;    /* saturated, now and then */
    g_vcr_eng_resets = wd->resets0;
    C.eng_resets_seen = xs(&r) & 1 ? wd->resets0 : 0;
    g_tex_writes = wd->texw0;
    C.tex_writes_seen = xs(&r) & 1 ? wd->texw0 : 0;
    W.c = &C;
    W.vb = vb;
    W.nverts = wd->nverts;
    W.stride = wd->stride;
    W.drawable = wd->drawable;
    W.nsets = wd->nsets;
    memcpy(W.set_off, wd->set_off, sizeof W.set_off);
    g_stride = wd->stride;
    fail_mod = wd->fail_mod;
    fail_at = wd->fail_at;
    base_mod = wd->base_mod;
    send_mod = wd->send_mod;
    fifo_mod = wd->fifo_mod;
    parse_mode = wd->parse_mode;
    g_parse_unknown = parse_mode ? parse_unknown : NULL;
    n_tri = n_base = n_send = n_fifo = 0;
}

static void random_world(world_t *wd)
{
    static const ULONG strides[] = { 16, 20, 24, 28, 32, 36, 40, 44 };
    ULONG i;
    memset(wd, 0, sizeof *wd);
    wd->nverts = rnd() % 64;
    wd->stride = rnd() % 12 == 0 ? 0 : strides[rnd() % 8];
    wd->drawable = rnd() % 10 != 0;
    wd->g2d_ok = rnd() % 20 != 0;
    wd->excl = rnd() % 20 == 0 ? 1234 : 0;
    wd->prof_on = (int)(rnd() & 1);
    wd->rstates_on = rnd() % 4 != 0;
    wd->fail_mod = rnd() % 3 == 0 ? 3 + (int)(rnd() % 5) : 0;
    wd->fail_at = wd->fail_mod ? (int)(rnd() % (ULONG)wd->fail_mod) : 0;
    wd->base_mod = rnd() % 8 == 0 ? 2 + (int)(rnd() % 4) : 0;
    wd->send_mod = rnd() % 8 == 0 ? 2 + (int)(rnd() % 6) : 0;
    wd->fifo_mod = rnd() % 4 == 0 ? 1 + (int)(rnd() % 3) : 0;
    wd->parse_mode = (int)(rnd() % 6);
    wd->nsets = rnd() % 4;
    for (i = 0; i < 8; i++)
        wd->set_off[i] = 4 * (rnd() % 10);
    wd->resets0 = rnd() % 3;
    wd->texw0 = rnd() % 3;
    wd->seed = rnd();
}

/* ---- the guard, and a walk run on it or off it ---- */
typedef HRESULT (*walkfn)(dp2walk *, const UCHAR *, ULONG, LPDWORD, DWORD *);
static sigjmp_buf jb;
static volatile sig_atomic_t armed;
static volatile uintptr_t fault_addr;
static UCHAR *gend;                                 /* read-write below, PROT_NONE from here */
#define GRW   (1u << 16)
#define GUARD (8u << 20)

static void on_fault(int sig, siginfo_t *si, void *uc)
{
    (void)uc;
    if (!armed) {                                   /* not the guard's: crash as it would have */
        signal(sig, SIG_DFL);
        raise(sig);
        return;
    }
    armed = 0;
    fault_addr = (uintptr_t)si->si_addr;
    siglongjmp(jb, 1);
}

static void guard_init(void)
{
    struct sigaction sa;
    UCHAR *m = mmap(NULL, GRW + GUARD, PROT_NONE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
    if (m == MAP_FAILED || mprotect(m, GRW, PROT_READ | PROT_WRITE)) {
        perror("the guard");
        exit(2);
    }
    gend = m + GRW;
    memset(&sa, 0, sizeof sa);
    sa.sa_sigaction = on_fault;
    sa.sa_flags = SA_SIGINFO;
    sigemptyset(&sa.sa_mask);
    sigaction(SIGSEGV, &sa, NULL);
    sigaction(SIGBUS, &sa, NULL);
}

static DWORD g_erroff;
/* walk len bytes of s with f in world wd: the stream where it is (s), or
 * copied to the end of the guard */
static void run(run_t *r, walkfn f, const world_t *wd, const UCHAR *s, ULONG len, int guarded)
{
    const UCHAR *cmds = s;
    memset(r, 0, offsetof(run_t, ev));
    cur = r;
    world(wd);
    if (guarded) {
        memcpy(gend - len, s, len);
        cmds = gend - len;
    }
    g_cmds = cmds;
    g_len = len;
    g_erroff = 0xdeadbeefu;
    r->rc = 0x7fffffff;
    if (sigsetjmp(jb, 1)) {
        r->faulted = 1;
        r->fault_at = (ULONG)(fault_addr - (uintptr_t)cmds);
    } else {
        armed = guarded;
        r->rc = f(&W, cmds, len, wd->rstates_on ? RST : NULL, &g_erroff);
        armed = 0;
    }
    r->erroff = g_erroff;
    memcpy(&r->c, &C, sizeof C);
    memcpy(&r->w, &W, sizeof W);
    memcpy(&r->pd, &P, sizeof P);
    memcpy(r->rst, RST, sizeof RST);
    r->resets = g_vcr_eng_resets;
    r->texw = g_tex_writes;
    g_cmds = NULL;
}

static int same_state(const run_t *a, const run_t *b)
{
    return !memcmp(&a->c, &b->c, sizeof a->c) && !memcmp(&a->w, &b->w, sizeof a->w) &&
           !memcmp(&a->pd, &b->pd, sizeof a->pd) && !memcmp(a->rst, b->rst, sizeof a->rst) &&
           a->resets == b->resets && a->texw == b->texw;
}
static int same_events(const run_t *a, const run_t *b, int from, int to)
{
    return to <= from || !memcmp(a->ev + from, b->ev + from, (size_t)(to - from) * sizeof(ev_t));
}
static int past_end(ULONG code, ULONG len)
{
    return code >> 28 == PK_CMD && PK_OFF(code) >= len;
}
/* the triangles of a run; those with a vertex at or past the end, and the
 * bytes those vertices span */
static int count_tris(const run_t *r, ULONG len, int *past, ULONG *lo, ULONG *hi)
{
    int i, n = 0, p = 0;
    for (i = 0; i < r->nev; i++) {
        const ev_t *x = &r->ev[i];
        ULONG v[3], j;
        if (x->kind != EV_TRI)
            continue;
        n++;
        v[0] = x->a;
        v[1] = x->b;
        v[2] = x->c;
        if (past_end(v[0], len) || past_end(v[1], len) || past_end(v[2], len)) {
            p++;
            for (j = 0; j < 3; j++) {
                if (lo && PK_OFF(v[j]) < *lo)
                    *lo = PK_OFF(v[j]);
                if (hi && PK_OFF(v[j]) + g_stride - 1 > *hi)
                    *hi = PK_OFF(v[j]) + g_stride - 1;
            }
        }
    }
    if (past)
        *past = p;
    return n;
}
static int count_inline(const run_t *r)
{
    int i, n = 0;
    for (i = 0; i < r->nev; i++)
        n += r->ev[i].kind == EV_TRI && r->ev[i].a >> 28 == PK_CMD;
    return n;
}
/* every vertex a triangle was drawn from: in the vertex buffer, or in the stream */
static int vertices_in(const run_t *r, ULONG len)
{
    int i;
    for (i = 0; i < r->nev; i++) {
        const ev_t *x = &r->ev[i];
        if (x->kind == EV_TRI && (x->a >> 28 == PK_ELSE || x->b >> 28 == PK_ELSE ||
                                  x->c >> 28 == PK_ELSE || past_end(x->a, len) ||
                                  past_end(x->b, len) || past_end(x->c, len)))
            return 0;
    }
    return 1;
}
/* the bad: path's line: 513, what 6, b=opcode c=offset d=length */
static int is_short_log(const ev_t *x, ULONG op, ULONG off, ULONG len)
{
    char want[VCR_LOG_MSG_LEN];
    snprintf(want, sizeof want, "DP2: stream ends inside a command at %u of %u", off, len);
    return x->kind == EV_LOG && x->a == VCR_LV_WARN && x->b == VCR_EV_DD_D3D && x->c == 6 &&
           x->d == op && x->e == off && x->f == len && !strcmp(x->msg, want);
}

/* ---- streams ---- */
#define CMD_MAX 48
static UCHAR buf[1 << 16];
static ULONG blen;
static int ncmd, cterm;                     /* commands; the first that ends the walk, or -1 */
static int gen_ops[256];                    /* the commands generated, by opcode */
static ULONG cstart[CMD_MAX], cend[CMD_MAX], cpre[CMD_MAX], cpad[CMD_MAX];
static BYTE cop[CMD_MAX];
static void put8(ULONG v) { buf[blen++] = (UCHAR)v; }
static void put16(ULONG v) { put8(v & 0xff); put8(v >> 8 & 0xff); }
static void put32(ULONG v) { put16(v & 0xffff); put16(v >> 16); }
static void putn(ULONG n) { while (n--) put8(rnd()); }
static void hdr(ULONG op, ULONG n) { put8(op); put8(rnd()); put16(n); }   /* bReserved: anything */
static void hdr0(ULONG op, ULONG n) { put8(op); put8(0); put16(n); }

/* opcodes walk() does not know: the runtime's to parse */
static const BYTE unknown_ops[] = { 0, 4, 5, 6, 7, 9, 10, 12, 13, 14, D3DNTDP2OP_SETLIGHT, 45, 50,
                                    67, 99, 200 };
static const BYTE rec_ops[] = { D3DNTDP2OP_VIEWPORTINFO, D3DNTDP2OP_WINFO, D3DNTDP2OP_SETPALETTE,
                                D3DNTDP2OP_ZRANGE, D3DNTDP2OP_SETMATERIAL, D3DNTDP2OP_CREATELIGHT,
                                D3DNTDP2OP_SETTRANSFORM, D3DNTDP2OP_STATESET,
                                D3DNTDP2OP_SETPRIORITY, D3DNTDP2OP_SETTEXLOD,
                                D3DNTDP2OP_SETCLIPPLANE };

/* one whole command, as the DDK lays it out; 1 when it ends the walk */
static int gen_cmd(const world_t *wd, int allow_term)
{
    ULONG nv = wd->nverts + 3, n, i, r = rnd() % 100;   /* indices: some out of range */
    int k = ncmd++, term = 0;
    if (allow_term && rnd() % 3)
        r = 94 + rnd() % 6;
    cstart[k] = blen;
    cpre[k] = cpad[k] = 0;
    if (r < 7) {
        static const ULONG sts[] = { 1, 3, 7, 8, 9, 17, 18, 22, 28, 44, 45 };
        hdr(D3DNTDP2OP_RENDERSTATE, n = rnd() % 5);
        for (i = 0; i < n; i++) {
            put32(rnd() % 4 ? sts[rnd() % 11] : rnd() % 300);     /* some past RS_MAX */
            put32(rnd() % 4 ? rnd() % 6 : rnd());
        }
    } else if (r < 11) {
        hdr(D3DNTDP2OP_TEXTURESTAGESTATE, n = rnd() % 5);
        for (i = 0; i < n; i++) {
            put16(rnd() % 3);                               /* stage 2: not the HAL's */
            put16(rnd() % 3 == 0 ? D3DTSS_TEXTUREMAP : rnd() % 3 == 0 ? D3DTSS_TEXCOORDINDEX
                                                                      : rnd() % 40);
            put32(rnd() % 6);
        }
    } else if (r < 19) {
        static const BYTE ops[] = { D3DNTDP2OP_TRIANGLELIST, D3DNTDP2OP_TRIANGLESTRIP,
                                    D3DNTDP2OP_TRIANGLEFAN };
        hdr(ops[rnd() % 3], rnd() % 12);
        put16(rnd() % nv);
    } else if (r < 23) {
        hdr(D3DNTDP2OP_INDEXEDTRIANGLELIST, n = rnd() % 10);
        for (i = 0; i < n; i++) {
            put16(rnd() % nv);
            put16(rnd() % nv);
            put16(rnd() % nv);
            put16(rnd());
        }
    } else if (r < 27) {
        hdr(D3DNTDP2OP_INDEXEDTRIANGLELIST2, n = rnd() % 10);
        put16(rnd() % nv);
        for (i = 0; i < 3 * n; i++)
            put16(rnd() % 8);
    } else if (r < 32) {
        hdr(rnd() & 1 ? D3DNTDP2OP_INDEXEDTRIANGLESTRIP : D3DNTDP2OP_INDEXEDTRIANGLEFAN,
            n = rnd() % 10);
        put16(rnd() % nv);
        for (i = 0; i < n + 2; i++)
            put16(rnd() % nv);
    } else if (r < 46) {
        hdr(D3DNTDP2OP_TRIANGLEFAN_IMM, n = rnd() % 10);
        put32(rnd());                                       /* edge flags */
        cpre[k] = blen;
        while (blen & 3)
            put8(rnd());
        cpad[k] = blen - cpre[k];
        putn((n + 2) * wd->stride);
    } else if (r < 54) {
        hdr(D3DNTDP2OP_LINELIST_IMM, n = rnd() % 8);
        cpre[k] = blen;
        while (blen & 3)
            put8(rnd());
        cpad[k] = blen - cpre[k];
        putn(2 * n * wd->stride);
    } else if (r < 57) {
        hdr(D3DNTDP2OP_POINTS, n = rnd() % 6);
        putn(4 * n);
    } else if (r < 61) {
        hdr(rnd() & 1 ? D3DNTDP2OP_LINELIST : D3DNTDP2OP_LINESTRIP, rnd() % 6);
        put16(rnd());
    } else if (r < 63) {
        hdr(D3DNTDP2OP_INDEXEDLINELIST, n = rnd() % 6);
        putn(4 * n);
    } else if (r < 65) {
        hdr(D3DNTDP2OP_INDEXEDLINELIST2, n = rnd() % 6);
        putn(2 + 4 * n);
    } else if (r < 67) {
        hdr(D3DNTDP2OP_INDEXEDLINESTRIP, n = rnd() % 6);
        putn(2 + 2 * (n + 1));
    } else if (r < 70) {
        hdr(D3DNTDP2OP_UPDATEPALETTE, n = rnd() % 3);
        for (i = 0; i < n; i++) {
            ULONG e = rnd() % 5;
            put32(rnd() % 8);
            put16(rnd() % 256);
            put16(e);
            putn(4 * e);
        }
    } else if (r < 74) {
        hdr(D3DNTDP2OP_SETRENDERTARGET, n = rnd() % 3);
        for (i = 0; i < n; i++) {
            put32(rnd() % 40);
            put32(rnd() % 40);
        }
    } else if (r < 77) {
        hdr(D3DNTDP2OP_CLEAR, n = rnd() % 3);
        put32(rnd() % 8);
        put32(rnd());
        put32(rnd());
        put32(rnd());
        putn(16 * n);
    } else if (r < 79) {
        hdr(D3DNTDP2OP_TEXBLT, n = rnd() % 3);
        putn(n * (ULONG)sizeof(D3DNTHAL_DP2TEXBLT));
    } else if (r < 88) {                                    /* any length: every pad follows it */
        ULONG sz = rnd() % 8;
        hdr(D3DNTDP2OP_EXT, rnd() % 4);
        put32(rnd());
        put32(sz);
        putn(sz);
    } else if (r < 94) {
        BYTE op = rec_ops[rnd() % 11];
        hdr(op, n = rnd() % 3);
        putn(n * rec_size(op));
    } else if (r < 97 && (wd->parse_mode == 1 || allow_term)) {
        hdr(unknown_ops[rnd() % sizeof unknown_ops], n = rnd() % 10);
        putn(n);                                            /* the runtime skips n bytes */
        term = wd->parse_mode != 1;
    } else if (allow_term) {
        hdr(VCR_D3DOP_EXIT, rnd() % 4);                     /* the DX5 execute buffer's EXIT */
        term = 1;
    } else {
        hdr(D3DNTDP2OP_EXT, 0);
        put32(rnd());
        put32(1);
        putn(1);
    }
    cop[k] = buf[cstart[k]];
    cend[k] = blen;
    gen_ops[cop[k]]++;
    if (term && cterm < 0)
        cterm = k;
    return term;
}

static void gen_stream(const world_t *wd)
{
    int i, want = 1 + (int)(rnd() % 40), mid = rnd() % 8 == 0 ? (int)(rnd() % (ULONG)want) : -1;
    blen = 0;
    ncmd = 0;
    cterm = -1;
    for (i = 0; i < want && blen < 28000 && ncmd < CMD_MAX; i++) {
        int allow = i == mid || (i == want - 1 && rnd() % 8 == 0);
        if (gen_cmd(wd, allow) && rnd() % 2)
            break;                          /* the stream ends at it, or carries on past it */
    }
}

/* where the stream is cut: 0 nowhere, 1 anywhere, 2 inside an IMM's pad,
 * 3 right after a header, 4 inside a header */
static ULONG choose_cut(int *why)
{
    ULONG r = rnd() % 100;
    int k, cand[CMD_MAX], nc = 0;
    if (r < 35 || !blen) {
        *why = 0;
        return blen;
    }
    if (r >= 50 && r < 80)
        for (k = 0; k < ncmd; k++)
            if (cpad[k])
                cand[nc++] = k;
    if (r >= 80 && r < 90)
        for (k = 0; k < ncmd; k++)
            if (cend[k] > cstart[k] + 4)
                cand[nc++] = k;
    if (r >= 90) {
        k = (int)(rnd() % (ULONG)ncmd);
        *why = 4;
        return cstart[k] + 1 + rnd() % 3;
    }
    if (!nc) {
        *why = 1;
        return rnd() % blen;
    }
    k = cand[rnd() % (ULONG)nc];
    if (r < 80) {
        *why = 2;
        return cpre[k] + rnd() % cpad[k];
    }
    *why = 3;
    return cstart[k] + 4;
}

enum { CL_WHOLE, CL_UNREACHED, CL_PAD, CL_OTHER, CL_N };
static int classify(ULONG len, int *kk)
{
    int k;
    for (k = 0; k < ncmd; k++)
        if (len > cstart[k] && len < cend[k])
            break;
    *kk = k;
    if (k == ncmd)
        return CL_WHOLE;                    /* the stream ends between commands */
    if (cterm >= 0 && cterm < k)
        return CL_UNREACHED;                /* a command before the cut ends the walk */
    if (cpad[k] && len >= cpre[k] && len < cpre[k] + cpad[k])
        return CL_PAD;
    return CL_OTHER;
}

static run_t RO, RN, RP, RG, RT;

static void show(const char *what, const run_t *a, const run_t *b, ULONG len)
{
    int i;
    printf("    %s: len %u, rc %d/%d, erroff %u/%u, events %d/%d, faulted %d/%d at %u/%u, state %s\n",
           what, len, a->rc, b->rc, a->erroff, b->erroff, a->nev, b->nev, a->faulted, b->faulted,
           a->fault_at, b->fault_at, same_state(a, b) ? "same" : "DIFFERENT");
    for (i = 0; i < a->nev && i < b->nev; i++)
        if (memcmp(&a->ev[i], &b->ev[i], sizeof a->ev[i])) {
            printf("    first different event %d: kind %u/%u a %x/%x b %x/%x c %x/%x d %x/%x\n", i,
                   a->ev[i].kind, b->ev[i].kind, a->ev[i].a, b->ev[i].a, a->ev[i].b, b->ev[i].b,
                   a->ev[i].c, b->ev[i].c, a->ev[i].d, b->ev[i].d);
            break;
        }
}

/* ---- 1. the guard ---- */
static int probe(const UCHAR *q)
{
    if (sigsetjmp(jb, 1))
        return 1;
    armed = 1;
    (void)*(const volatile UCHAR *)q;
    armed = 0;
    return 0;
}

static void t_the_guard(void)
{
    sect = "guard";
    CHECK(!probe(gend - 1));
    CHECK(probe(gend) && fault_addr == (uintptr_t)gend);
    CHECK(probe(gend + GUARD - 1));
    printf("[guard] the byte before it reads; its first and its last byte fault (%u MB PROT_NONE)\n",
           GUARD >> 20);
}

/* ---- 2. the short streams ---- */
typedef struct { int cases, wrong, rc_ok, drew, read; } tally_t;

/* the stream in buf[0..len) through f, off the guard (to see what it does
 * where a read past the end is harmless) and on it; right = short at off,
 * the 513/6 line naming op, nothing drawn, nothing read past the end */
static void one_short(walkfn f, const char *who, const char *what, ULONG len, ULONG stride,
                      ULONG off, BYTE op, tally_t *t)
{
    world_t wd;
    int nt, past = 0, right;
    ULONG lo = 0xffffffffu, hi = 0;
    memset(&wd, 0, sizeof wd);
    wd.nverts = 64;
    wd.stride = stride;
    wd.drawable = wd.g2d_ok = wd.rstates_on = 1;
    wd.seed = 7;
    memset(buf + len, 0xa5, 8192);                  /* what lies past the end: not the stream */
    run(&RT, f, &wd, buf, len, 0);
    nt = count_tris(&RT, len, &past, &lo, &hi);
    run(&RG, f, &wd, buf, len, 1);
    right = !RG.faulted && !RT.faulted && RT.rc == D3DNTERR_COMMAND_UNPARSED &&
            RG.rc == RT.rc && RT.erroff == off && RG.erroff == off && nt == 0 && RT.nev &&
            is_short_log(&RT.ev[RT.nev - 1], op, off, len) && RG.nev &&
            is_short_log(&RG.ev[RG.nev - 1], op, off, len);
    t->cases++;
    t->wrong += !right;
    t->rc_ok += RT.rc == DD_OK;
    t->drew += past > 0;
    t->read += RG.faulted;
    printf("[short] %s, %s: ", who, what);
    if (RT.rc == D3DNTERR_COMMAND_UNPARSED)
        printf("short at %u", RT.erroff);
    else
        printf("%s", RT.rc == DD_OK ? "DD_OK" : "another answer");
    if (RT.nev && RT.ev[RT.nev - 1].kind == EV_LOG && RT.ev[RT.nev - 1].c == 6)
        printf(", 513/6 b=%u c=%u d=%u", RT.ev[RT.nev - 1].d, RT.ev[RT.nev - 1].e,
               RT.ev[RT.nev - 1].f);
    if (past)
        printf(", %d triangle(s) from bytes %u-%u", past, lo, hi);
    else
        printf(", no triangle");
    if (RG.faulted)
        printf(", on the guard: a read at byte %u", RG.fault_at);
    else
        printf(", on the guard: nothing read past the end");
    printf(" - %s\n", right ? "right" : "WRONG");
}

static ULONG lead_trilist(void)                     /* TRIANGLELIST n=0: 6 bytes */
{
    blen = 0;
    hdr0(D3DNTDP2OP_TRIANGLELIST, 0);
    put16(0);
    return blen;
}
static ULONG lead_ext(ULONG sz)                     /* EXT: 12 + sz bytes */
{
    ULONG i;
    blen = 0;
    hdr0(D3DNTDP2OP_EXT, 0);
    put32(0);
    put32(sz);
    for (i = 0; i < sz; i++)
        put8(0);
    return blen;
}
static void fan_imm(ULONG n, ULONG stride, ULONG *pre, ULONG *pad)
{
    hdr0(D3DNTDP2OP_TRIANGLEFAN_IMM, n);
    put32(0);
    *pre = blen;
    while (blen & 3)
        put8(0);
    *pad = blen - *pre;
    putn((n + 2) * stride);
}
static void line_imm(ULONG n, ULONG stride, ULONG *pre, ULONG *pad)
{
    hdr0(D3DNTDP2OP_LINELIST_IMM, n);
    *pre = blen;
    while (blen & 3)
        put8(0);
    *pad = blen - *pre;
    putn(2 * n * stride);
}

static void both_short(const char *what, ULONG len, ULONG stride, ULONG off, BYTE op, tally_t *tn,
                       tally_t *to)
{
    one_short(walk_new, "today's walk", what, len, stride, off, op, tn);
    one_short(walk_old, "the frozen walk", what, len, stride, off, op, to);
}

static void t_the_short_streams(void)
{
    tally_t tn = { 0, 0, 0, 0, 0 }, to = { 0, 0, 0, 0, 0 };
    ULONG cut, s, pre, pad, full, lead;
    char what[160];
    world_t wd;
    int nt;
    sect = "short";
    /* the review's: TRIANGLEFAN_IMM n=100 after a 6-byte TRIANGLELIST, the
     * stream ending in its 2-byte pad - 14 and 15 bytes */
    for (cut = 0; cut < 2; cut++) {
        lead_trilist();
        fan_imm(100, 32, &pre, &pad);
        snprintf(what, sizeof what, "TRIANGLEFAN_IMM n=100 at 6, ending at %u of its pad %u-%u",
                 pre + cut, pre, pre + pad - 1);
        both_short(what, pre + cut, 32, pre, D3DNTDP2OP_TRIANGLEFAN_IMM, &tn, &to);
    }
    /* LINELIST_IMM n=5 after the same 6 bytes, ending in its 2-byte pad */
    for (cut = 0; cut < 2; cut++) {
        lead_trilist();
        line_imm(5, 32, &pre, &pad);
        snprintf(what, sizeof what, "LINELIST_IMM n=5 at 6, ending at %u of its pad %u-%u",
                 pre + cut, pre, pre + pad - 1);
        both_short(what, pre + cut, 32, pre, D3DNTDP2OP_LINELIST_IMM, &tn, &to);
    }
    /* pads of 3, 2 and 1 bytes (an EXT of 13, 14, 15 bytes before), every cut in each */
    for (s = 1; s <= 3; s++) {
        lead = lead_ext(s);
        fan_imm(3, 32, &pre, &pad);
        CHECK(pad == 4 - s);
        for (cut = pre; cut < pre + pad; cut++) {
            snprintf(what, sizeof what, "TRIANGLEFAN_IMM n=3 at %u, ending at %u of its pad %u-%u",
                     lead, cut, pre, pre + pad - 1);
            lead_ext(s);
            fan_imm(3, 32, &pre, &pad);
            both_short(what, cut, 32, pre, D3DNTDP2OP_TRIANGLEFAN_IMM, &tn, &to);
        }
        lead = lead_ext(s);
        line_imm(5, 32, &pre, &pad);
        CHECK(pad == 4 - s);
        for (cut = pre; cut < pre + pad; cut++) {
            snprintf(what, sizeof what, "LINELIST_IMM n=5 at %u, ending at %u of its pad %u-%u",
                     lead, cut, pre, pre + pad - 1);
            lead_ext(s);
            line_imm(5, 32, &pre, &pad);
            both_short(what, cut, 32, pre, D3DNTDP2OP_LINELIST_IMM, &tn, &to);
        }
    }
    /* where the failing NEED stands at the end: the bad: path read p[0] there */
    blen = 0;
    hdr0(D3DNTDP2OP_RENDERSTATE, 1);
    both_short("RENDERSTATE n=1, its header the whole stream (4 bytes)", 4, 32, 4,
               D3DNTDP2OP_RENDERSTATE, &tn, &to);
    lead = lead_ext(0);
    fan_imm(1, 32, &pre, &pad);
    CHECK(pad == 0);
    snprintf(what, sizeof what, "TRIANGLEFAN_IMM n=1 at %u, no pad, ending before its vertices at %u",
             lead, pre);
    lead_ext(0);
    fan_imm(1, 32, &pre, &pad);
    both_short(what, pre, 32, pre, D3DNTDP2OP_TRIANGLEFAN_IMM, &tn, &to);
    /* and the review's stream WHOLE: both walks the same, 100 triangles */
    memset(&wd, 0, sizeof wd);
    wd.nverts = 64;
    wd.stride = 32;
    wd.drawable = wd.g2d_ok = wd.rstates_on = 1;
    wd.seed = 7;
    lead_trilist();
    fan_imm(100, 32, &pre, &pad);
    full = blen;
    run(&RN, walk_new, &wd, buf, full, 1);
    run(&RO, walk_old, &wd, buf, full, 1);
    nt = count_tris(&RN, full, NULL, NULL, NULL);
    CHECK(!RN.faulted && !RO.faulted && RN.rc == DD_OK && RO.rc == DD_OK && RN.nev == RO.nev &&
          same_events(&RN, &RO, 0, RN.nev) && same_state(&RN, &RO) && nt == 100 &&
          count_inline(&RN) == 100 && vertices_in(&RN, full));
    printf("[short] whole, the same stream (%u bytes): both walks DD_OK, %d triangles from the "
           "stream, the same %d traced calls\n", full, nt, RN.nev);
    printf("[short] today's walk right in %d of %d; the frozen walk WRONG in %d of %d "
           "(%d answered DD_OK, %d drew from past the end, %d read past the end on the guard)\n",
           tn.cases - tn.wrong, tn.cases, to.wrong, to.cases, to.rc_ok, to.drew, to.read);
    CHECK(tn.cases == 18 && tn.wrong == 0 && tn.read == 0 && tn.drew == 0 && tn.rc_ok == 0);
    CHECK(to.cases == 18 && to.wrong == to.cases);  /* the frozen walk gets every one wrong */
}

/* ---- 3. every stream, against the frozen walk ---- */
#define NTRIALS 40000
/* every opcode walk() knows */
static const BYTE known_ops[] = {
    D3DNTDP2OP_POINTS, D3DNTDP2OP_INDEXEDLINELIST, D3DNTDP2OP_INDEXEDTRIANGLELIST,
    D3DNTDP2OP_RENDERSTATE, VCR_D3DOP_EXIT, D3DNTDP2OP_LINELIST, D3DNTDP2OP_LINESTRIP,
    D3DNTDP2OP_INDEXEDLINESTRIP, D3DNTDP2OP_TRIANGLELIST, D3DNTDP2OP_TRIANGLESTRIP,
    D3DNTDP2OP_INDEXEDTRIANGLESTRIP, D3DNTDP2OP_TRIANGLEFAN, D3DNTDP2OP_INDEXEDTRIANGLEFAN,
    D3DNTDP2OP_TRIANGLEFAN_IMM, D3DNTDP2OP_LINELIST_IMM, D3DNTDP2OP_TEXTURESTAGESTATE,
    D3DNTDP2OP_INDEXEDTRIANGLELIST2, D3DNTDP2OP_INDEXEDLINELIST2, D3DNTDP2OP_VIEWPORTINFO,
    D3DNTDP2OP_WINFO, D3DNTDP2OP_SETPALETTE, D3DNTDP2OP_UPDATEPALETTE, D3DNTDP2OP_ZRANGE,
    D3DNTDP2OP_SETMATERIAL, D3DNTDP2OP_CREATELIGHT, D3DNTDP2OP_SETTRANSFORM, D3DNTDP2OP_EXT,
    D3DNTDP2OP_TEXBLT, D3DNTDP2OP_STATESET, D3DNTDP2OP_SETPRIORITY, D3DNTDP2OP_SETRENDERTARGET,
    D3DNTDP2OP_CLEAR, D3DNTDP2OP_SETTEXLOD, D3DNTDP2OP_SETCLIPPLANE };
static void t_every_stream(void)
{
    int trial, n[CL_N] = { 0, 0, 0, 0 }, why[5] = { 0, 0, 0, 0, 0 }, shown = 0, bad_trials = 0;
    long tris = 0, inl = 0, events = 0, pad_past = 0;
    int pad_ok = 0, pad_drew = 0, pad_faults = 0, other_b = 0, other_end = 0, other_bad = 0;
    sect = "streams";
    for (trial = 0; trial < NTRIALS; trial++) {
        world_t wd;
        ULONG len;
        int k, cls, w_, ok, past = 0;
        random_world(&wd);
        gen_stream(&wd);
        len = choose_cut(&w_);
        why[w_]++;
        cls = classify(len, &k);
        n[cls]++;
        run(&RN, walk_new, &wd, buf, len, 1);       /* today's walk, always on the guard */
        ok = !RN.faulted && !RN.lost && vertices_in(&RN, len);
        switch (cls) {
        case CL_WHOLE:
        case CL_UNREACHED:
            run(&RO, walk_old, &wd, buf, len, 1);
            ok = ok && !RO.faulted && !RO.lost && RO.rc == RN.rc && RO.erroff == RN.erroff &&
                 RO.nev == RN.nev && same_events(&RO, &RN, 0, RN.nev) && same_state(&RO, &RN);
            tris += count_tris(&RN, len, NULL, NULL, NULL);
            inl += count_inline(&RN);
            events += RN.nev;
            if (!ok && shown++ < 4)
                show(cls == CL_WHOLE ? "whole" : "unreached", &RO, &RN, len);
            break;
        case CL_PAD:
            /* today's: short at the pad, having done what the frozen walk
             * does on the stream WITHOUT that command */
            run(&RP, walk_old, &wd, buf, cstart[k], 1);
            ok = ok && !RP.faulted && RP.rc == DD_OK && RN.rc == D3DNTERR_COMMAND_UNPARSED &&
                 RN.erroff == cpre[k] && RN.nev == RP.nev + 1 && same_events(&RN, &RP, 0, RP.nev) &&
                 same_state(&RN, &RP) && is_short_log(&RN.ev[RP.nev], cop[k], cpre[k], len);
            if (!ok && shown++ < 4)
                show("pad, the frozen walk without the command / today's", &RP, &RN, len);
            /* the frozen walk on the cut stream: off the guard, then on it */
            run(&RO, walk_old, &wd, buf, len, 0);
            count_tris(&RO, len, &past, NULL, NULL);
            run(&RG, walk_old, &wd, buf, len, 1);
            ok = ok && RO.rc == DD_OK && RG.faulted == (past > 0) &&
                 (!RG.faulted || RG.fault_at >= len);
            pad_ok += RO.rc == DD_OK;
            pad_drew += past > 0;
            pad_past += past;
            pad_faults += RG.faulted;
            break;
        case CL_OTHER: {
            int last = RN.nev - 1, isbad = last >= 0 && RN.ev[last].kind == EV_LOG &&
                                           RN.ev[last].b == VCR_EV_DD_D3D && RN.ev[last].c == 6;
            run(&RO, walk_old, &wd, buf, len, 0);
            ok = ok && RN.rc == D3DNTERR_COMMAND_UNPARSED && RO.rc == RN.rc &&
                 RO.erroff == RN.erroff && RO.nev == RN.nev && same_state(&RO, &RN);
            if (ok && isbad) {                      /* the same, but the 513/6 line's b */
                ev_t x = RO.ev[last];
                other_bad++;
                other_b += x.d != cop[k];
                x.d = RN.ev[last].d;
                ok = same_events(&RO, &RN, 0, last) && !memcmp(&x, &RN.ev[last], sizeof x) &&
                     RN.ev[last].d == cop[k] && RN.ev[last].e == RN.erroff;
            } else if (ok) {
                ok = same_events(&RO, &RN, 0, RN.nev);
            }
            if (!ok && shown++ < 4)
                show("other", &RO, &RN, len);
            run(&RG, walk_old, &wd, buf, len, 1);
            ok = ok && RG.faulted == (isbad && RN.erroff == len) &&
                 (!RG.faulted || RG.fault_at == len);
            other_end += RG.faulted;
            break;
        }
        }
        if (!ok)
            bad_trials++;
    }
    CHECK(bad_trials == 0);
    {
        int i, few = 0, unknown = 0;
        for (i = 0; i < (int)sizeof known_ops; i++)
            few += gen_ops[known_ops[i]] < 200;
        for (i = 0; i < (int)sizeof unknown_ops; i++)
            unknown += gen_ops[unknown_ops[i]];
        CHECK(few == 0 && unknown > 1000);
        printf("[streams] %d random DP2 streams: every one of the %d opcodes walk() knows, 200 times "
               "or more, and %d commands it does not (the runtime's to parse)\n", NTRIALS,
               (int)sizeof known_ops, unknown);
    }
    printf("[streams] cut: %d nowhere, %d anywhere, %d in an IMM pad, %d after a header, %d in a "
           "header\n", why[0], why[1], why[2], why[3], why[4]);
    printf("[streams] %d whole and %d cut after a command that ends the walk: today's walk the "
           "same as the frozen walk - answer, error offset, the same %ld traced calls in the same "
           "order (%ld triangles, %ld of them inline), the same context after\n", n[CL_WHOLE],
           n[CL_UNREACHED], events, tris, inl);
    printf("[streams] %d cut inside an IMM's pad: today's walk short at the pad (513/6), having done "
           "exactly what the frozen walk did without that command; the frozen walk answered DD_OK "
           "in %d, drew %ld triangles from past the end in %d, and read past the end on the guard "
           "in %d\n", n[CL_PAD], pad_ok, pad_past, pad_drew, pad_faults);
    printf("[streams] %d cut elsewhere: the same answer, offset, calls and context; %d took the bad: "
           "path, its 513/6 b now the opcode (the frozen walk's p[0] was another byte in %d); "
           "the frozen walk read the byte at the end on the guard in %d\n", n[CL_OTHER], other_bad,
           other_b, other_end);
    printf("[streams] today's walk read nothing past the end of any of the %d streams, and drew "
           "from nowhere but the vertex buffer and the stream\n", NTRIALS);
    CHECK(n[CL_WHOLE] > NTRIALS / 4 && n[CL_UNREACHED] > 300 && n[CL_PAD] > NTRIALS / 6 &&
          n[CL_OTHER] > NTRIALS / 6);
    CHECK(tris > 100000 && inl > 10000 && pad_ok == n[CL_PAD] && pad_drew > 500 &&
          pad_faults == pad_drew && other_end > 500 && other_b > 500);
}

int main(void)
{
    ULONG i;
    guard_init();
    for (i = 0; i < sizeof vb; i++)
        vb[i] = (UCHAR)rnd();
    for (i = 0; i < sizeof buf; i++)
        buf[i] = (UCHAR)rnd();
    t_the_guard();
    t_the_short_streams();
    t_every_stream();
    CHECK(n_part_a == 0);                               /* parts A and B sent nothing, anywhere */
    printf("%s: %d failure(s)\n", fails ? "FAILED" : "PASSED", fails);
    return fails != 0;
}
'''

# the true functions pasted into the harness, in an order that declares each before its use
HARNESS_FUNCS = ("static WORD rw(", "static DWORD rd(", "static ULONG cs_sat(", "static void payload(",
                 "static BOOL prepare(", "static void tri(", "static const UCHAR *imm_tri(",
                 "static void set_rs(", "static int strip_ok(", "static int cs_idx_ok(",
                 "static void cs_begin(", "static ULONG cs_family(", "static void cs_a_begin(",
                 "static void cs_a_count(",
                 "static void cs_a_tri(", "static void cs_a_end(", "static void cs_b_begin(",
                 "static void cs_b_count(", "static void cs_b_tri(", "static void cs_b_end(",
                 "static ULONG rec_size(",
                 # G49 part A (D3DFastSetup bit 2, 2026-12-24): clear here
                 "static const UCHAR *st_vtx(", "static ULONG strip_a(", "static void strip_a_end(",
                 # G49 part B (D3DFastSetup bit 3, 2026-12-24): clear here too
                 "static ULONG strip_b(", "static void strip_b_end(")
HARNESS_CONSTS = ("RS_MAX", "TSS_MAX", "VCR_CS_L", "VCR_CS_S", "VCR_CS_F", "VCR_CS_IL",
                  "VCR_CS_IL2", "VCR_CS_IS", "VCR_CS_IF", "VCR_CS_IMM", "VCR_CS_FAMILIES",
                  "VCR_CS_NONE", "VCR_CS_A", "VCR_CS_A_STATE", "VCR_CS_A_RANGE", "VCR_CS_B",
                  "VCR_CS_B_STATE", "VCR_D3DOP_EXIT")


def _fg_at_setrt():
    m = re.search(r"\bVCR_FG_AT_SETRT\s*=\s*(\d+)", FGH)
    assert m, "no VCR_FG_AT_SETRT in vcr_fifoguard.h"
    return f"#define VCR_FG_AT_SETRT {m.group(1)}\n"


def _program():
    consts = [_define(D3D, n) for n in HARNESS_CONSTS] + [_fg_at_setrt()]
    consts += [_define(IOH, "VCR_FS_STRIP"), _define(IOH, "VCR_FS_AUTOSTRIP")]
    consts += [_define(D3H, n) for n in ("VCR3D_NO_MODE", "VCR3D_ST_FAIL", "VCR3D_ST_OK",
                                         "VCR3D_ST_BIG", "VCR3D_ST_RESTART")]
    types = [_struct(D3H, n) for n in ("vcr3d_target", "vcr3d_regs", "vcr3d_draw")]
    types += [_struct(D3D, n) for n in ("vcr_d3dctx", "dp2walk", "cs_prim")]
    recs = "".join(f"typedef struct {{ BYTE b[{size}]; }} D3DNTHAL_DP2{name};\n"
                   for name, size in REC_SIZES.items())
    funcs = [f"/* ---- vcrdd_d3d.c: {sig.strip('(')} */\n" + _fn(D3D, sig) for sig in HARNESS_FUNCS]
    new = WALK.replace("static HRESULT walk(", "static HRESULT walk_new(", 1)
    old = FROZEN_OLD_WALK.replace("static HRESULT walk(", "static HRESULT walk_old(", 1)
    return (HARNESS.replace("/*@DDK@*/", DDK_VALUES).replace("/*@RECS@*/", recs)
            .replace("/*@CONSTS@*/", "".join(consts)).replace("/*@TYPES@*/", "\n".join(types))
            .replace("/*@FUNCS@*/", "\n".join(funcs))
            .replace("/*@NEED_NEW@*/", _define(D3D, "NEED") + _define(D3D, "NEED_PAD4"))
            .replace("/*@WALK_NEW@*/", new).replace("/*@NEED_OLD@*/", FROZEN_NEED)
            .replace("/*@WALK_OLD@*/", old))


# ---- the source ----

def test_the_imm_pads_are_needed_before_p_steps_over_them():
    code = _code(WALK)
    fan = _case(code, "case D3DNTDP2OP_TRIANGLEFAN_IMM:")
    line = _case(code, "case D3DNTDP2OP_LINELIST_IMM:")
    for c in (fan, line):
        assert c.count("NEED_PAD4();") == 1, c
    # the edge flags, the pad, the vertices: each NEEDed before the walk steps over it or draws
    assert (fan.index("NEED(4);") < fan.index("p += 4;") < fan.index("NEED_PAD4();")
            < fan.index("NEED((n + 2) * w->stride);") < fan.index("imm_tri("))
    assert line.index("NEED_PAD4();") < line.index("NEED(2 * n * w->stride);")
    # nothing in the walk aligns p by hand any more
    assert "& ~3" not in code and not re.search(r"p\s*=\s*cmds\s*\+", code)
    # the pad: the bytes to the stream's next DWORD, NEEDed, then stepped over
    pad = _define(D3D, "NEED_PAD4")
    m = re.search(r"ULONG (\w+) = \(0u - \(ULONG\)\(p - cmds\)\) & 3; NEED\(\1\); p \+= \1;", pad)
    assert m, pad


def test_bad_logs_the_saved_opcode_and_p0_is_read_only_inside_the_stream():
    code = _code(WALK)
    bad = code[code.index("\nbad:"):]
    assert "p[0]" not in bad, bad
    assert re.search(r"VcrDd\(VCR_LV_WARN, VCR_EV_DD_D3D, 6, op,", bad), bad
    # op lives at function scope, so bad: can log it, and is read while p < end -
    # before the header's NEED, so a stream that ends inside a header names its opcode
    assert re.search(r"\n    BYTE op = 0;", code)
    loop = code[code.index("while (p < end) {"):code.index("switch (op) {")]
    assert loop.index("op = p[0];") < loop.index("NEED(sizeof(D3DNTHAL_DP2COMMAND));")


def test_the_513_6_line_is_documented_as_naming_the_opcode():
    evh = (KMD / "include" / "vcr_events.h").read_text(encoding="latin-1")
    line = next(l for l in evh.splitlines() if "VCR_EV_DD_D3D," in l)
    assert "5 unparsed and 6 short: b=opcode c=offset d=length" in line


# ---- the walk, whole, against the frozen one, and on the guard ----

@pytest.fixture(scope="module")
def harness(tmp_path_factory):
    cc = shutil.which("gcc") or shutil.which("cc")
    if not cc:
        pytest.skip("no host C compiler - walk() was NOT run and the guard NOT tried")
    d = tmp_path_factory.mktemp("dp2walk")
    src = d / "dp2walk.c"
    src.write_text(_program(), encoding="latin-1")
    exe = d / "dp2walk"
    r = subprocess.run([cc, "-std=c11", "-O0", "-g", "-Wall", "-I", str(KMD / "include"),
                        "-I", str(KMD / "common"), str(src), "-o", str(exe)],
                       capture_output=True, text=True)
    assert r.returncode == 0, f"the walk harness did not build:\n{r.stderr}"
    assert "warning" not in r.stderr, r.stderr
    r = subprocess.run([str(exe)], capture_output=True, text=True, timeout=600)
    return r.returncode, r.stdout + r.stderr


def _lines(out, tag):
    return [l for l in out.splitlines() if l.startswith(f"[{tag}] ")]


def test_the_harness_passes(harness):
    rc, out = harness
    assert rc == 0 and "PASSED: 0 failure(s)" in out, out


def test_the_guard_faults_at_the_end_of_the_stream(harness):
    rc, out = harness
    assert "FAIL [guard]" not in out, out
    assert _lines(out, "guard"), out


def test_every_wellformed_stream_walks_as_the_frozen_walk(harness):
    """the same answer, error offset, ordered trace and context - and every
    other cut too, but for the 513/6 line's b"""
    rc, out = harness
    assert "FAIL [streams]" not in out, out
    s = "\n".join(_lines(out, "streams"))
    assert re.search(r"\d+ whole and \d+ cut after a command that ends the walk: today's walk the "
                     r"same as the frozen walk", s), out
    assert re.search(r"\d+ cut elsewhere: the same answer, offset, calls and context", s), out


def test_a_stream_ending_in_an_imm_pad_is_short_today(harness):
    rc, out = harness
    assert "FAIL [short]" not in out and "FAIL [streams]" not in out, out
    today = [l for l in _lines(out, "short") if l.startswith("[short] today's walk, ")]
    assert len(today) == 18 and all(l.endswith(" - right") for l in today), out
    assert ("[short] today's walk, TRIANGLEFAN_IMM n=100 at 6, ending at 14 of its pad 14-15: "
            "short at 14, 513/6 b=23 c=14 d=14, no triangle, on the guard: nothing read past the "
            "end - right") in today, out
    assert ("[short] today's walk, LINELIST_IMM n=5 at 6, ending at 10 of its pad 10-11: short at "
            "10, 513/6 b=24 c=10 d=10, no triangle, on the guard: nothing read past the end - "
            "right") in today, out
    assert re.search(r"\[streams\] \d+ cut inside an IMM's pad: today's walk short at the pad", out)


def test_todays_walk_reads_nothing_past_the_end(harness):
    rc, out = harness
    assert "FAIL [streams]" not in out and "FAIL [short]" not in out, out
    assert re.search(r"\[streams\] today's walk read nothing past the end of any of the \d+ "
                     r"streams", out), out


def test_the_frozen_walk_fails_the_guard(harness):
    """the old code fails the same tests: it answers DD_OK at an IMM pad, draws
    from past the end, and reads past the end on the guard"""
    rc, out = harness
    frozen = [l for l in _lines(out, "short") if l.startswith("[short] the frozen walk, ")]
    assert len(frozen) == 18 and all(l.endswith(" - WRONG") for l in frozen), out
    assert ("[short] the frozen walk, TRIANGLEFAN_IMM n=100 at 6, ending at 14 of its pad 14-15: "
            "DD_OK, 100 triangle(s) from bytes 16-3279, on the guard: a read at byte 16 - WRONG"
            ) in frozen, out
    assert ("[short] the frozen walk, LINELIST_IMM n=5 at 6, ending at 10 of its pad 10-11: DD_OK, "
            "no triangle, on the guard: nothing read past the end - WRONG") in frozen, out
    assert any(l.startswith("[short] the frozen walk, RENDERSTATE n=1, its header the whole stream")
               and "on the guard: a read at byte 4 - WRONG" in l for l in frozen), out
    m = re.search(r"the frozen walk WRONG in (\d+) of (\d+) \((\d+) answered DD_OK, (\d+) drew from "
                  r"past the end, (\d+) read past the end on the guard\)", out)
    assert m and m.group(1) == m.group(2) == "18" and int(m.group(4)) > 0 and int(m.group(5)) > 0, out
    m = re.search(r"the frozen walk answered DD_OK in (\d+), drew (\d+) triangles from past the end "
                  r"in (\d+), and read past the end on the guard in (\d+)", out)
    assert m and int(m.group(3)) > 0 and m.group(3) == m.group(4), out


def test_the_frozen_walk_is_pinned():
    assert hashlib.md5(FROZEN_OLD_WALK.encode("latin-1")).hexdigest() == "a918aacb8e88f1225d0db45ba65275a7"


def test_the_frozen_walk_is_origin_masters_when_git_has_it():
    """the frozen walk really is eb7d0ce5's - skips loudly in a clone that
    does not carry that commit"""
    r = subprocess.run(["git", "-C", str(REPO), "show",
                        f"{FROZEN_AT}:voodoo-cleanroom/vcr-kmd/display/vcrdd_d3d.c"],
                       capture_output=True)
    if r.returncode != 0:
        pytest.skip(f"commit {FROZEN_AT} is not in this clone - the frozen walk was NOT compared")
    old = r.stdout.decode("latin-1")
    assert _fn(old, "static HRESULT walk(") == FROZEN_OLD_WALK
    assert _define(old, "NEED") == FROZEN_NEED


# ---- the harness's hand-typed DDK values ----

DDI_HEADERS = ("xpddk/inc/wxp/ddrawint.h", "xpddk/inc/crt/dvp.h", "xpddk/inc/crt/ddkernel.h",
               "dx8ddk/inc/d3dnthal.h")


def test_the_harness_ddk_values_are_the_ddks(tmp_path):
    """every value the harness types by hand, and the record sizes rec_size()
    reads, against Microsoft's own headers - skips loudly where the DDK (not
    committed: the Makefile's MSDDK) or mingw is not on this host"""
    cc = shutil.which("i686-w64-mingw32-gcc")
    ddkinc = Path("/usr/i686-w64-mingw32/include/ddk")
    if not cc or not ddkinc.is_dir():
        pytest.skip("no i686-w64-mingw32-gcc / mingw DDK - the harness's DDK values were NOT checked")
    ddi = tmp_path / "ddi"
    ddi.mkdir()
    msddk = Path(os.environ.get("MSDDK", str(Path.home() / "retro3dfx-toolchain" / "devtools")))
    for h in DDI_HEADERS:
        name = Path(h).name
        for cand in (msddk / h, KMD / "out" / "ddi" / name):
            if cand.is_file():
                shutil.copy(cand, ddi / name)
                break
        else:
            pytest.skip(f"no {name} on this host - the harness's DDK values were NOT checked")
    asserts = [f'_Static_assert(({m.group(1)}) == ({m.group(2)}), "{m.group(1)}");'
               for m in re.finditer(r"^#define (\w+) (.+)$", DDK_VALUES, re.M)]
    assert len(asserts) > 40
    asserts += [f'_Static_assert(sizeof(D3DNTHAL_DP2{n}) == {s}, "{n}");' for n, s in REC_SIZES.items()]
    asserts += ['_Static_assert(sizeof(D3DNTHAL_DP2COMMAND) == 4, "DP2COMMAND");',
                '_Static_assert(sizeof(D3DNTHAL_DP2TEXBLT) == 36, "DP2TEXBLT");',
                '_Static_assert(offsetof(D3DNTHAL_DP2TEXBLT, pDest) == 8, "pDest");',
                '_Static_assert(offsetof(D3DNTHAL_DP2TEXBLT, rSrc) == 16, "rSrc");',
                '_Static_assert(offsetof(D3DNTHAL_DP2TEXBLT, dwFlags) == 32, "dwFlags");',
                '_Static_assert(sizeof(RECT) == 16 && sizeof(RECTL) == 16, "RECT");']
    probe = tmp_path / "probe.c"
    probe.write_text("#define DIRECT3D_VERSION 0x0700\n#include \"vcrdd.h\"\n#include <d3dnthal.h>\n"
                     "#include <stddef.h>\n" + "\n".join(asserts) + "\n")
    r = subprocess.run([cc, "-fsyntax-only", f"-I{ddi}", "-DVCR_HAVE_DDI", "-D_X86_", "-Di386",
                        "-DSTD_CALL", "-D_WIN32_WINNT=0x0501", f"-I{ddkinc}", "-Icompat",
                        "-Iinclude", "-Idisplay", str(probe)],
                       cwd=KMD, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
