/* SPDX-License-Identifier: MIT */
/*
 * mgl_pkt.h - WP8's own header (plan sections 3.3 and 9.1): what emit_pkt.c and emit_x87.S
 * share. Part of mglx (voodoo-cleanroom/minigl), MIT licence: see ../README.md.
 *
 * Included only by emit_pkt.c, emit_x87.S and their host test (tests/native/
 * test_minigl_packet.c). What another package calls is in src/mgl.h (mgl_emit_pkt,
 * mgl_pkt_attach, mgl_pkt_detach, mgl_pkt_sync), not here.
 *
 * Step C writes Glide's command FIFO through the transport (mgl_transport.h) one packet at a
 * time. emit_pkt.c owns the packet: the room, the header, the commit and every refusal. A
 * BODY fills one packet's vertex words and reports how many it wrote. emit_pkt.c has a C
 * body for every layout and form; emit_x87.S, when it is built, adds bodies for the two
 * layouts Quake II draws most, and emit_pkt.c picks one body per batch (pk_choose):
 *   7 words   X Y C Z Wb S0 T0           (MGL_PKT_ASM_7: alias models, one-texture passes)
 *   9 words   X Y C Z Wb S0 T0 S1 T1     (MGL_PKT_ASM_9: the multitextured world)
 * where C is the packed ARGB word, the packed RGB word (alpha byte 0) or the alpha float.
 * MGLX_EMIT=c forces the C body; MGLX_EMIT=asm asks for the asm (the default when built).
 *
 * THE BODY CONTRACT - what a body must do, word for word and cursor for cursor as the C body
 * does - is the comment block at the top of emit_pkt.c ("THE BODY CONTRACT"). It is written
 * once, there; this header holds only the values and the structure it names.
 */
#ifndef MGL_PKT_H
#define MGL_PKT_H

/* ---- values emit_x87.S takes too (it includes this file with __ASSEMBLER__ defined) ---- */

/* the forms (MglPktRun.form) */
#define MGL_PKT_TRIS   0
#define MGL_PKT_STRIP  1
#define MGL_PKT_FAN    2
#define MGL_PKT_QUADS  3

/* why a body ended its packet (MglPktRun.stop) */
#define MGL_PKT_FULL   0
#define MGL_PKT_END    1
#define MGL_PKT_NEXT   2
#define MGL_PKT_STOP   3

/* flat shading (MglPktRun.flat): whose colour every vertex of a primitive carries */
#define MGL_PKT_FLAT_NONE  0    /* each vertex its own (smooth, or a strip or fan whose
                                   vertices all share one colour) */
#define MGL_PKT_FLAT_TRI   1    /* independent triangle t: slot 3t+2 */
#define MGL_PKT_FLAT_QUAD  2    /* quad q: slot 4q+3 */
#define MGL_PKT_FLAT_FIRST 3    /* GL_POLYGON: slot 0 */

/* a vertex word's source (MglPktRun.src): 0..14 a float of the GrVertex (mgl_glide.h:
 * x 0, y 1, ooz 6, oow 8, tmuvtx[0] 9-11, tmuvtx[1] 12-14), else a colour of the slot */
#define MGL_PKT_SRC_X      0
#define MGL_PKT_SRC_Y      1
#define MGL_PKT_SRC_OOZ    6
#define MGL_PKT_SRC_OOW    8
#define MGL_PKT_SRC_SOW0   9
#define MGL_PKT_SRC_TOW0   10
#define MGL_PKT_SRC_OOW0   11
#define MGL_PKT_SRC_SOW1   12
#define MGL_PKT_SRC_TOW1   13
#define MGL_PKT_SRC_OOW1   14
#define MGL_PKT_SRC_R      16   /* the slot's r, g, b, a floats (0..255), bit for bit */
#define MGL_PKT_SRC_G      17
#define MGL_PKT_SRC_B      18
#define MGL_PKT_SRC_A      19
#define MGL_PKT_SRC_ARGB   20   /* the packed colour word, alpha in bits 31:24 */
#define MGL_PKT_SRC_PRGB   21   /* the packed colour word without alpha: bits 31:24 are 0 */

/* the layouts an asm body takes (PkLayout.asm_id in emit_pkt.c): N, the words per vertex */
#define MGL_PKT_ASM_7      7    /* X Y C Z Wb S0 T0 */
#define MGL_PKT_ASM_9      9    /* X Y C Z Wb S0 T0 S1 T1 */
#define MGL_PKT_ASM_10     10   /* X Y R G B A Z Wb S0 T0 (emit_x87u.S, MGLX_EMIT=asmu) */

#define MGL_PKT_MAXW       14   /* words per vertex: X Y R G B A Z Wb W0 S0 T0 W1 S1 T1 */
#define MGL_PKT_XY_LIM     0x45000000u  /* bits of 2048.0f: |x|, |y| below it */
#define MGL_PKT_Z_LIM      0x477FFF00u  /* bits of 65535.0f: ooz at most it */
#define MGL_PKT_R8_LIM     0x45F00000u  /* bits of 7680.0f, emit_api.c's API_R8_LIMIT */

/* MglPktRun's offsets on i686 (32-bit pointers); the _Static_asserts below hold them */
#define MGL_PKTRUN_XF       0
#define MGL_PKTRUN_S        4
#define MGL_PKTRUN_WIN      8
#define MGL_PKTRUN_N        12
#define MGL_PKTRUN_FORM     16
#define MGL_PKTRUN_WORDS    20
#define MGL_PKTRUN_SRC      24
#define MGL_PKTRUN_CULLMASK 28
#define MGL_PKTRUN_SWCULL   32
#define MGL_PKTRUN_R8LIM    36
#define MGL_PKTRUN_R8TMUS   40
#define MGL_PKTRUN_FLAT     44
#define MGL_PKTRUN_ODD      48
#define MGL_PKTRUN_TRI      52
#define MGL_PKTRUN_CONT     56
#define MGL_PKTRUN_RUN_ODD  60
#define MGL_PKTRUN_AX       64
#define MGL_PKTRUN_AY       68
#define MGL_PKTRUN_BX       72
#define MGL_PKTRUN_BY       76
#define MGL_PKTRUN_STOP     80
#define MGL_PKTRUN_CULLED   84
#define MGL_PKTRUN_SIZE     88

/* MglXf's and MglSlot's offsets (mgl.h) on i686, for emit_x87.S, which transforms the slots
 * itself, and three values whose homes are C headers; the _Static_asserts below hold them */
#define MGL_PKT_KMAX     15     /* MGL_PKT3_NVERT_MAX (mgl_transport.h) */
#define MGL_PKT_XF_ORTHO 0      /* MGL_XF_ORTHO (mgl.h) */
#define MGL_PKT_XF_PERSP 1      /* MGL_XF_PERSP (mgl.h) */
#define MGL_XFO_M        0      /* float m[16], column-major */
#define MGL_XFO_KIND     64
#define MGL_XFO_WNEAR    68
#define MGL_XFO_WFAR     72
#define MGL_XFO_PX0      76
#define MGL_XFO_PX1      80
#define MGL_XFO_PY0      84
#define MGL_XFO_PY1      88
#define MGL_XFO_ZA       92
#define MGL_XFO_ZB       96
#define MGL_XFO_TS       100    /* float ts[2][2]: unit u's s scale at 100 + 8u, t at 104 + 8u */
#define MGL_XFO_FARCLIP  120
#define MGL_XFO_TMU      124    /* FxI32 tmu[2] */
#define MGL_SLOTO_X      0
#define MGL_SLOTO_Y      4
#define MGL_SLOTO_Z      8
#define MGL_SLOTO_S0     12     /* unit u's s at 12 + 8u, t at 16 + 8u */
#define MGL_SLOTO_T0     16
#define MGL_SLOTO_S1     20
#define MGL_SLOTO_T1     24
#define MGL_SLOTO_R      28
#define MGL_SLOTO_G      32
#define MGL_SLOTO_B      36
#define MGL_SLOTO_A      40
#define MGL_SLOT_BYTES   48

/* MglPktPrep (below): the per-state block emit_x87.S's bodies read by name (mgl_pkt_prep).
 * emit_pkt.c makes it from the run's transform and layout (pk_prep_build) and keeps it while
 * they stand (pk_prep_for: rebuilt when mgl_fold has run - c->xf_serial - or the texture
 * scales, the TMU map or the layout differ), so a body's setup is its per-call fields alone
 * (WP8 review: setup and exit were 225-267 instructions at every call, ~1,100 calls a
 * frame; 97-116 since) */
#define MGL_PREP_M       0      /* float m[16]: xf->m */
#define MGL_PREP_XLO     64     /* the side planes' factors (bits), ordered as xform.c orders */
#define MGL_PREP_XHI     68
#define MGL_PREP_YLO     72
#define MGL_PREP_YHI     76
#define MGL_PREP_NZ      80     /* zb - za and za + zb as floats (the depth planes; else 0) */
#define MGL_PREP_FZ      84
#define MGL_PREP_TS0S    88     /* the s and t scales (bits) of the unit TMU 0 draws */
#define MGL_PREP_TS0T    92
#define MGL_PREP_TS1S    96     /* ... and of the unit TMU 1 draws */
#define MGL_PREP_TS1T    100
#define MGL_PREP_OFF0    104    /* that unit's s in the slot (12 or 20; t follows) */
#define MGL_PREP_OFF1    108
#define MGL_PREP_K15     112    /* 32768.0f: f + 2^15 rounds f to 1/256 */
#define MGL_PREP_K23     116    /* 8388608.0f: f + 2^23 rounds f to an integer */
#define MGL_PREP_ONE     120    /* 1.0f */
#define MGL_PREP_WLOB    124    /* the W bounds as biased (xor 0x80000000) integers */
#define MGL_PREP_WHIB    128
#define MGL_PREP_LIM0    132    /* the R8 limit per TMU, 0x7FFFFFFF when unchecked */
#define MGL_PREP_LIM1    136
#define MGL_PREP_AMASK   140    /* the colour word: packed & AMASK | a & ABITS */
#define MGL_PREP_ABITS   144
#define MGL_PREP_FLAGS   148    /* MGL_PREP_FL_* */
#define MGL_PREP_WORDS   152    /* the layout it was made for (7 or 9; 10: emit_x87u.S's);
                                   0: outside the asm's contract, and a body STOPs */
#define MGL_PREP_SIZE    156
#define MGL_PREP_FL_ORTHO 1
#define MGL_PREP_FL_ZPL   2     /* the depth planes (ORTHO, GENERIC with A != 0) */
#define MGL_PREP_FL_ZFAR  4     /* ... and the far one (MGLX_FARCLIP) */
#define MGL_PREP_FL_ZNEG  8     /* A < 0 */
#define MGL_PREP_FL_HAVE1 16    /* layout 7 (or 10), and TMU 1's s and t are checked (R8) */

#ifndef __ASSEMBLER__

#include "mgl.h"

/* one batch going through step C, and the cursor the bodies advance (see the top) */
typedef struct MglPktRun {
    const MglXf   *xf;          /* the folded transform */
    const MglSlot *s;           /* the batch's slots */
    const MglWin  *win;         /* the C body's: the batch through mgl_xform; NULL for asm */
    FxI32          n;           /* slots in the batch */
    FxI32          form;        /* MGL_PKT_TRIS .. MGL_PKT_QUADS */
    FxI32          words;       /* N, dwords per vertex */
    const FxU8    *src;         /* N word sources (MGL_PKT_SRC_*) in packet order */
    FxU32          cullmask;    /* r->swcull: 0x80000000 or 0, as emit_api.c's */
    FxI32          swcull;      /* 1: mglx culls (MGLX_CULL=sw with GL_CULL_FACE on) */
    FxU32          r8lim;       /* MGL_PKT_R8_LIM */
    FxU32          r8tmus;      /* bit t: TMU t draws a unit, so its s and t are checked */
    FxI32          flat;        /* MGL_PKT_FLAT_* */
    FxI32          odd;         /* strips: the parity of the batch's triangle 0 (c->vx.odd) */
    /* the cursor */
    FxI32          tri;         /* the next triangle (or quad) to handle */
    FxI32          cont;        /* 1: the next packet continues the open strip or fan */
    FxI32          run_odd;     /* the open strip's first triangle's parity */
    float          ax, ay;      /* window x, y: strip vertex t, or fan vertex 0 */
    float          bx, by;      /* window x, y: strip vertex t+1, or fan vertex t+1 */
    FxI32          stop;        /* MGL_PKT_FULL .. MGL_PKT_STOP */
    FxU32          culled;      /* triangles culled in this batch */
} MglPktRun;

/* a packet body (see the top) */
typedef int (*MglPktBody)(MglPktRun *r, FxU32 *dst, int kmax);

/* the asm bodies' per-state block (MGL_PREP_*, above): emit_pkt.c's, read by emit_x87.S */
typedef struct MglPktPrep {
    float  m[16];
    FxU32  xlo, xhi, ylo, yhi;
    float  nz, fz;
    FxU32  ts0s, ts0t, ts1s, ts1t;
    FxU32  off0, off1;
    FxU32  k15, k23, one;
    FxU32  wlob, whib;
    FxU32  lim0, lim1;
    FxU32  amask, abits;
    FxU32  flags;
    FxI32  words;
} MglPktPrep;
extern MglPktPrep mgl_pkt_prep;

_Static_assert(offsetof(MglPktPrep, xlo) == MGL_PREP_XLO && offsetof(MglPktPrep, yhi) ==
               MGL_PREP_YHI && offsetof(MglPktPrep, nz) == MGL_PREP_NZ &&
               offsetof(MglPktPrep, fz) == MGL_PREP_FZ && offsetof(MglPktPrep, ts0s) ==
               MGL_PREP_TS0S && offsetof(MglPktPrep, ts1t) == MGL_PREP_TS1T &&
               offsetof(MglPktPrep, off0) == MGL_PREP_OFF0 && offsetof(MglPktPrep, off1) ==
               MGL_PREP_OFF1 && offsetof(MglPktPrep, k15) == MGL_PREP_K15 &&
               offsetof(MglPktPrep, one) == MGL_PREP_ONE && offsetof(MglPktPrep, wlob) ==
               MGL_PREP_WLOB && offsetof(MglPktPrep, whib) == MGL_PREP_WHIB &&
               offsetof(MglPktPrep, lim0) == MGL_PREP_LIM0 && offsetof(MglPktPrep, lim1) ==
               MGL_PREP_LIM1 && offsetof(MglPktPrep, amask) == MGL_PREP_AMASK &&
               offsetof(MglPktPrep, abits) == MGL_PREP_ABITS && offsetof(MglPktPrep, flags) ==
               MGL_PREP_FLAGS && offsetof(MglPktPrep, words) == MGL_PREP_WORDS &&
               sizeof(MglPktPrep) == MGL_PREP_SIZE, "MglPktPrep as emit_x87.S reads it");

#if defined(__i386__) || defined(_M_IX86)
_Static_assert(offsetof(MglPktRun, xf) == MGL_PKTRUN_XF, "MglPktRun.xf");
_Static_assert(offsetof(MglPktRun, s) == MGL_PKTRUN_S, "MglPktRun.s");
_Static_assert(offsetof(MglPktRun, win) == MGL_PKTRUN_WIN, "MglPktRun.win");
_Static_assert(offsetof(MglPktRun, n) == MGL_PKTRUN_N, "MglPktRun.n");
_Static_assert(offsetof(MglPktRun, form) == MGL_PKTRUN_FORM, "MglPktRun.form");
_Static_assert(offsetof(MglPktRun, words) == MGL_PKTRUN_WORDS, "MglPktRun.words");
_Static_assert(offsetof(MglPktRun, src) == MGL_PKTRUN_SRC, "MglPktRun.src");
_Static_assert(offsetof(MglPktRun, cullmask) == MGL_PKTRUN_CULLMASK, "MglPktRun.cullmask");
_Static_assert(offsetof(MglPktRun, swcull) == MGL_PKTRUN_SWCULL, "MglPktRun.swcull");
_Static_assert(offsetof(MglPktRun, r8lim) == MGL_PKTRUN_R8LIM, "MglPktRun.r8lim");
_Static_assert(offsetof(MglPktRun, r8tmus) == MGL_PKTRUN_R8TMUS, "MglPktRun.r8tmus");
_Static_assert(offsetof(MglPktRun, flat) == MGL_PKTRUN_FLAT, "MglPktRun.flat");
_Static_assert(offsetof(MglPktRun, odd) == MGL_PKTRUN_ODD, "MglPktRun.odd");
_Static_assert(offsetof(MglPktRun, tri) == MGL_PKTRUN_TRI, "MglPktRun.tri");
_Static_assert(offsetof(MglPktRun, cont) == MGL_PKTRUN_CONT, "MglPktRun.cont");
_Static_assert(offsetof(MglPktRun, run_odd) == MGL_PKTRUN_RUN_ODD, "MglPktRun.run_odd");
_Static_assert(offsetof(MglPktRun, ax) == MGL_PKTRUN_AX, "MglPktRun.ax");
_Static_assert(offsetof(MglPktRun, ay) == MGL_PKTRUN_AY, "MglPktRun.ay");
_Static_assert(offsetof(MglPktRun, bx) == MGL_PKTRUN_BX, "MglPktRun.bx");
_Static_assert(offsetof(MglPktRun, by) == MGL_PKTRUN_BY, "MglPktRun.by");
_Static_assert(offsetof(MglPktRun, stop) == MGL_PKTRUN_STOP, "MglPktRun.stop");
_Static_assert(offsetof(MglPktRun, culled) == MGL_PKTRUN_CULLED, "MglPktRun.culled");
_Static_assert(sizeof(MglPktRun) == MGL_PKTRUN_SIZE, "MglPktRun is 88 bytes on i686");
_Static_assert(MGL_PKT_XF_ORTHO == MGL_XF_ORTHO && MGL_PKT_XF_PERSP == MGL_XF_PERSP,
               "the transform kinds emit_x87.S tests");
_Static_assert(MGL_PKT_KMAX == MGL_PKT3_NVERT_MAX, "a packet's vertices, as emit_x87.S caps them");
_Static_assert(offsetof(MglXf, m) == MGL_XFO_M, "MglXf.m");
_Static_assert(offsetof(MglXf, kind) == MGL_XFO_KIND, "MglXf.kind");
_Static_assert(offsetof(MglXf, wnear) == MGL_XFO_WNEAR, "MglXf.wnear");
_Static_assert(offsetof(MglXf, wfar) == MGL_XFO_WFAR, "MglXf.wfar");
_Static_assert(offsetof(MglXf, px0) == MGL_XFO_PX0, "MglXf.px0");
_Static_assert(offsetof(MglXf, px1) == MGL_XFO_PX1, "MglXf.px1");
_Static_assert(offsetof(MglXf, py0) == MGL_XFO_PY0, "MglXf.py0");
_Static_assert(offsetof(MglXf, py1) == MGL_XFO_PY1, "MglXf.py1");
_Static_assert(offsetof(MglXf, za) == MGL_XFO_ZA, "MglXf.za");
_Static_assert(offsetof(MglXf, zb) == MGL_XFO_ZB, "MglXf.zb");
_Static_assert(offsetof(MglXf, ts) == MGL_XFO_TS && sizeof(((MglXf *)0)->ts) == 16,
               "MglXf.ts: two units, s then t");
_Static_assert(offsetof(MglXf, farclip) == MGL_XFO_FARCLIP, "MglXf.farclip");
_Static_assert(offsetof(MglXf, tmu) == MGL_XFO_TMU && sizeof(((MglXf *)0)->tmu) == 8,
               "MglXf.tmu: two units");
_Static_assert(offsetof(MglSlot, x) == MGL_SLOTO_X && offsetof(MglSlot, y) == MGL_SLOTO_Y &&
               offsetof(MglSlot, z) == MGL_SLOTO_Z, "MglSlot x, y, z");
_Static_assert(offsetof(MglSlot, s0) == MGL_SLOTO_S0 && offsetof(MglSlot, t0) == MGL_SLOTO_T0 &&
               offsetof(MglSlot, s1) == MGL_SLOTO_S1 && offsetof(MglSlot, t1) == MGL_SLOTO_T1,
               "MglSlot s0, t0, s1, t1");
_Static_assert(offsetof(MglSlot, r) == MGL_SLOTO_R && offsetof(MglSlot, g) == MGL_SLOTO_G &&
               offsetof(MglSlot, b) == MGL_SLOTO_B && offsetof(MglSlot, a) == MGL_SLOTO_A,
               "MglSlot r, g, b, a");
_Static_assert(sizeof(MglSlot) == MGL_SLOT_BYTES, "MglSlot is 48 bytes");
#endif

/* @owner emit_x87.S (WP8): the asm bodies, called only when emit_x87.S is built
 * (the Makefile then compiles emit_pkt.c with MGL_EMIT_X87=1) */
int  mgl_pkt_x87_7(MglPktRun *r, FxU32 *dst, int kmax);  /* the 7-word layout X Y C Z Wb S0 T0; forms TRIS, STRIP, FAN */
int  mgl_pkt_x87_9(MglPktRun *r, FxU32 *dst, int kmax);  /* the 9-word layout X Y C Z Wb S0 T0 S1 T1; forms TRIS, STRIP, FAN */

/* @end */

#endif /* __ASSEMBLER__ */
#endif /* MGL_PKT_H */
