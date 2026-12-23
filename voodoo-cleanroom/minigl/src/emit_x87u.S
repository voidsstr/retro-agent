/* SPDX-License-Identifier: MIT */
/*
 * emit_x87u.S - step C's asm bodies for the UNPACKED colour layouts (plan item F7,
 * 2026-12-23): what Quake II sends once Glide's packed colour is off (fork e2706dd,
 * glide2x cff8df2d), written for the Pentium P54C. Part of mglx (voodoo-cleanroom/minigl),
 * MIT licence: see ../README.md.
 *
 *   int mgl_pkt_x87_10(MglPktRun *r, FxU32 *dst, int kmax);  X Y R G B A Z Wb S0 T0
 *   int mgl_pkt_x87_a7(MglPktRun *r, FxU32 *dst, int kmax);  X Y A Z Wb S0 T0
 *   int mgl_pkt_x87_a9(MglPktRun *r, FxU32 *dst, int kmax);  X Y A Z Wb S0 T0 S1 T1
 *
 * OPT-IN. emit_pkt.c calls these only when MGLX_EMIT=asmu (pk_choose; the Makefile compiles
 * emit_pkt.c with MGL_EMIT_X87U=1 when this file is built). The default and MGLX_EMIT=asm
 * keep emit_x87.S's two bodies for the 7- and 9-word layouts and the C body for the rest,
 * exactly as before: nothing here runs until .243 has timed it (plan_243.md in
 * voodoo2/results/f7_1223).
 *
 * Written from THE BODY CONTRACT at the top of emit_pkt.c and from emit_x87.S, whose vertex
 * arithmetic these bodies repeat operation for operation (the same rows, the same register
 * and memory homes, the same order, at the caller's PC24): mgl_xform's bits, and so the C
 * body's words. What differs is only the colour:
 *   - the 10-word layout sends the slot's r, g, b and a floats as they are (pk_put:
 *     MGL_PKT_SRC_R..A, bits, no clamp): four dword copies, no x87 work;
 *   - the a7 and a9 bodies are emit_x87.S's 7- and 9-word bodies for MGL_PKT_SRC_A (the
 *     alpha float): emit_x87.S computes all four colour sums, clamps and packs them and then
 *     masks the packed word away (P_AMASK 0); these copy the alpha's bits and do none of it.
 * And the schedule: with no colour sums to fill the side planes' latency, the texture
 * products move up into it; after the divide the products by oow are issued back to back
 * and the stores follow in stack order. No FXCH follows an FST or an integer instruction:
 * the P54C pairs FXCH only after an FLD or an arithmetic x87 instruction.
 *
 * Contract, unchanged from emit_x87.S: cdecl; EBX ESI EDI EBP preserved; called at PC24,
 * round to nearest, all exceptions masked, the x87 stack empty on entry and on return; the
 * control word is never read or written; nothing is called. A vertex's words reach the FIFO
 * only after its tests and its triangle's cull test passed: each vertex is built in a stage
 * record on the stack and accepted records are drained two words at a time between the next
 * vertex's x87 instructions (DRL and DRS below), the rest back to back on the way out; nothing is
 * stored at or past dst[kmax * N]. A vertex that cannot be sent ends the packet in front of
 * it (MGL_PKT_STOP); a call outside the contract (another layout or colour source, flat
 * shading, a form past FAN, kmax outside 1..15, a new strip or fan with kmax < 3, negative n
 * or tri) STOPs with nothing written. tests/python/test_mglx_f7_bodies.py runs each body
 * against the C body on the same input at PC24 and compares every word and cursor field,
 * on demo1's recorded batches and on edge cases; pkttime (tools/pkttime, pass UX) compares
 * them on the whole recording.
 *
 * Instruction counts and clocks: see voodoo2/results/f7_1223/WHY.md (the P5 model over the
 * traced instruction stream - estimates, not .243 measurements).
 */

#include "mgl_pkt.h"

        .file   "emit_x87u.S"
        .arch   i586            /* the P54C: no CMOV, no long NOP in the padding */
        .text

/* ---- the prepared state (emit_pkt.c pk_prep_build, read by name) ------------------------ */
#define P_M      _mgl_pkt_prep+MGL_PREP_M
#define P_XLO    _mgl_pkt_prep+MGL_PREP_XLO
#define P_XHI    _mgl_pkt_prep+MGL_PREP_XHI
#define P_YLO    _mgl_pkt_prep+MGL_PREP_YLO
#define P_YHI    _mgl_pkt_prep+MGL_PREP_YHI
#define P_NZ     _mgl_pkt_prep+MGL_PREP_NZ
#define P_FZ     _mgl_pkt_prep+MGL_PREP_FZ
#define P_TS0S   _mgl_pkt_prep+MGL_PREP_TS0S
#define P_TS0T   _mgl_pkt_prep+MGL_PREP_TS0T
#define P_TS1S   _mgl_pkt_prep+MGL_PREP_TS1S
#define P_TS1T   _mgl_pkt_prep+MGL_PREP_TS1T
#define P_OFF0   _mgl_pkt_prep+MGL_PREP_OFF0
#define P_OFF1   _mgl_pkt_prep+MGL_PREP_OFF1
#define P_ONE    _mgl_pkt_prep+MGL_PREP_ONE
#define P_WLOB   _mgl_pkt_prep+MGL_PREP_WLOB
#define P_WHIB   _mgl_pkt_prep+MGL_PREP_WHIB
#define P_LIM0   _mgl_pkt_prep+MGL_PREP_LIM0
#define P_LIM1   _mgl_pkt_prep+MGL_PREP_LIM1
#define P_AMASK  _mgl_pkt_prep+MGL_PREP_AMASK
#define P_ABITS  _mgl_pkt_prep+MGL_PREP_ABITS
#define P_FLAGS  _mgl_pkt_prep+MGL_PREP_FLAGS
#define P_WORDS  _mgl_pkt_prep+MGL_PREP_WORDS

/* the frame (ESP-relative, below the four saved registers): emit_x87.S's, with records of up
   to 10 words */
#define F_CWF    0      /* cw_f, cz_f */
#define F_CZF    4
#define F_T0     8      /* the side planes, stored: sign = outcode */
#define F_T1     12
#define F_T2     16
#define F_T3     20
#define F_TZN    24     /* the depth planes (0 when there are none) */
#define F_TZF    28
#define F_AREA   48     /* the cull's signed area */
#define F_OOZ    52
#define F_REJ1   56     /* sign set: an outcode or a W test */
#define F_S1X    60     /* a one-TMU layout with TMU 1 checked: its s and t */
#define F_T1X    64
#define F_K      68     /* the vertices accepted */
#define F_KMAX   72
#define F_KEND   76     /* &stage[K] */
#define F_DSRC   80     /* the next accepted record to drain, and its FIFO address */
#define F_DDST   84
#define F_TRI    88
#define F_NTRI   92
#define F_CULLED 96
#define F_S      100
#define F_AX     104    /* the strip's or fan's two reused vertices: A then B, x then y */
#define F_AY     108
#define F_BX     112
#define F_BY     116
#define F_CULLM  120
#define F_SWCULL 124
#define F_ODD    128    /* r->odd & 1 */
#define F_PMASK  132    /* 1 for a strip, 0 for a fan */
#define F_RET    136    /* where VTX returns */
#define F_VTX    140    /* which VTX the batch uses */
#define F_POS    144    /* TRIS: the end of the triangle's three records */
#define F_SINK   148    /* 40 bytes */
#define F_STAGE  188    /* 15 records of up to 10 words */
#define FRAME    788
#define ARG_R    (FRAME + 20)
#define ARG_DST  (FRAME + 24)
#define ARG_KMAX (FRAME + 28)

#define FL_ORTHO MGL_PREP_FL_ORTHO
#define FL_ZPL   MGL_PREP_FL_ZPL
#define FL_ZFAR  MGL_PREP_FL_ZFAR
#define FL_ZNEG  MGL_PREP_FL_ZNEG
#define FL_HAVE1 MGL_PREP_FL_HAVE1     /* a one-TMU layout, and TMU 1's s and t are checked */

/* words w and w + 1 of the record being drained (ESI the record, EDI its place in the FIFO):
   DRL loads them into R1 and R2 (one clock, U and V), DRS stores them (one clock: both of the
   P54C's write buffers, in order); one word when the layout has only w + 1, none when it has
   fewer. DRP is the two together. The pair's two loads, and its two stores, are in different
   cache banks (w is even). */
.macro DRL n, w, r1, r2
    .if \w + 1 < \n
        movl    4*\w(%esi), \r1
        movl    4*\w+4(%esi), \r2
    .elseif \w < \n
        movl    4*\w(%esi), \r1
    .endif
.endm

.macro DRS n, w, r1, r2
    .if \w + 1 < \n
        movl    \r1, 4*\w(%edi)
        movl    \r2, 4*\w+4(%edi)
    .elseif \w < \n
        movl    \r1, 4*\w(%edi)
    .endif
.endm

.macro DRP n, w, r1, r2
    .if \w + 1 < \n
        movl    4*\w(%esi), \r1
        movl    4*\w+4(%esi), \r2
        movl    \r1, 4*\w(%edi)
        movl    \r2, 4*\w+4(%edi)
    .elseif \w < \n
        movl    4*\w(%esi), \r1
        movl    \r1, 4*\w(%edi)
    .endif
.endm

/* one record copied inside the stage area (a culled strip or fan start moving up) */
.macro COPYREC n, from, to
    .irp w, 0,1,2,3,4,5,6,7,8,9
    .if \w < \n
        movl    \from+4*\w(%esp), %ecx
        movl    %ecx, \to+4*\w(%esp)
    .endif
    .endr
.endm

/* emit_api.c's cull test on the x, y at 0 and 4 of U, V, C (GL's order), as emit_x87.S */
.macro CULL u, v, c, keep, culled
        flds    0(\u)
        fsubs   0(\v)                   /* dxab */
        flds    4(\v)
        fsubs   4(\c)                   /* dybc */
        fmulp   %st, %st(1)             /* dxab dybc */
        flds    0(\v)
        fsubs   0(\c)                   /* dxbc */
        flds    4(\u)
        fsubs   4(\v)                   /* dyab */
        fmulp   %st, %st(1)             /* dxbc dyab */
        fsubr   %st(1), %st             /* dxab dybc - dxbc dyab */
        fstps   F_AREA(%esp)
        fstp    %st(0)
        movl    F_AREA(%esp), %eax
        testl   $0x7FFFFFFF, %eax
        jz      \culled
        xorl    F_CULLM(%esp), %eax
        js      \keep
        /* falls through: \culled follows every use */
.endm

/*
 * VTXU - one vertex: slot EBX into the stage record EBP, draining one accepted record (or
 * the sink) on the way. N words; NC colour words copied from the slot (4: r g b a, 1: a);
 * NT TMUs (1: S0 T0, 2: S0 T0 S1 T1); OZ the record offset of Z (Wb, S0, T0, S1, T1 follow).
 * Returns through F_RET with EBX and EBP unchanged and the x87 stack empty, or jumps to the
 * layout's STOP exit. SLOW = 1 adds ORTHO's rows, the depth planes and a one-TMU layout's
 * TMU 1 check (emit_x87.S's, unchanged).
 * The drain moves its N words two at a time, and each load pair and store pair sits in a
 * clock where an x87 instruction waits (a result's latency, FMUL's second clock, the divide):
 * words 0 and 1 after the Z and W rows' products, 2 and 3 loaded in those rows and stored in
 * the X and Y rows, 4 and 5 loaded there and stored in the side planes, 6 and 7 in the
 * divide's shadow, 8 and 9 between the products by oow (a7, whose last word is 6, drains 6
 * there instead; ORTHO's rows drain 0 and 1 and load 2 and 3 at their end). The model
 * (voodoo2/results/f7_1223) puts the stores 15 or more clocks apart, so each pair finds both
 * write buffers empty when the CMDFIFO takes 7.56 clocks a word (WP13). Between a DRL and
 * its DRS, EAX and EDX are not touched. Every path drains all N words BEFORE the first test
 * that can STOP: the exit flushes from the next record on, so a word of the record in flight
 * not drained by then would never reach the FIFO (the first build drained 9 after the X and Y
 * test, and ORTHO skipped 1: tests/python/test_mglx_f7_bodies.py's edge cases found both;
 * demo1's recording reaches neither).
 */
.macro VTXU n, nc, nt, oz, lay, slow, id
.Lv_\id:
        movl    F_DSRC(%esp), %esi
        movl    F_KEND(%esp), %eax
        movl    F_DDST(%esp), %edi
        movl    P_OFF0, %ecx
        cmpl    %eax, %esi
        jae     .Lv_\id\()_sink         /* nothing accepted to drain */
        leal    4*\n(%esi), %eax
        leal    4*\n(%edi), %edx
        movl    %eax, F_DSRC(%esp)
        movl    %edx, F_DDST(%esp)
.Lv_\id\()_dr:
    .if \slow
        testb   $FL_ORTHO, P_FLAGS
        jnz     .Lv_\id\()_ortho
    .endif
        /* rows Z and W, interleaved: ((m2 x + m6 y) + m10 z) + m14 and m3.. m15 */
        flds    MGL_SLOTO_X(%ebx)
        fmuls   P_M+8
        flds    MGL_SLOTO_X(%ebx)
        fmuls   P_M+12            /* [wx zx] */
        flds    MGL_SLOTO_Y(%ebx)
        fmuls   P_M+24
        flds    MGL_SLOTO_Y(%ebx)
        fmuls   P_M+28            /* [wy zy wx zx] */
        DRP     \n, 0, %eax, %edx       /* words 0, 1: the FADD waits for wy */
        faddp   %st, %st(2)             /* wx + wy */
        faddp   %st, %st(2)             /* zx + zy */
        flds    MGL_SLOTO_Z(%ebx)
        fmuls   P_M+40
        flds    MGL_SLOTO_Z(%ebx)
        fmuls   P_M+44            /* [wz zz w z] */
        fxch    %st(1)
        faddp   %st, %st(3)
        DRL     \n, 2, %eax, %edx       /* words 2, 3 in EAX, EDX until the X and Y rows */
        faddp   %st, %st(1)             /* [w z] */
        fxch    %st(1)
        fadds   P_M+56            /* cz */
        fxch    %st(1)
        fadds   P_M+60            /* cw */
        fxch    %st(1)                  /* [cz cw] */
        fstps   F_CZF(%esp)             /* cz_f */
        fsts    F_CWF(%esp)             /* cw_f; cw stays in the register */
.Lv_\id\()_xy:
        /* rows X and Y, interleaved */
        flds    MGL_SLOTO_X(%ebx)
        fmuls   P_M+0
        flds    MGL_SLOTO_X(%ebx)
        fmuls   P_M+4             /* [yx xx cw] */
        flds    MGL_SLOTO_Y(%ebx)
        fmuls   P_M+16
        flds    MGL_SLOTO_Y(%ebx)
        fmuls   P_M+20            /* [yy xy yx xx cw] */
        fxch    %st(1)
        faddp   %st, %st(3)
        DRS     \n, 2, %eax, %edx
        faddp   %st, %st(1)             /* [y x cw] */
        flds    MGL_SLOTO_Z(%ebx)
        fmuls   P_M+32
        flds    MGL_SLOTO_Z(%ebx)
        fmuls   P_M+36
        fxch    %st(1)
        faddp   %st, %st(3)
        DRL     \n, 4, %eax, %edx       /* words 4, 5, stored in the side planes */
        faddp   %st, %st(1)             /* [y x cw] */
        fxch    %st(1)
        fadds   P_M+48            /* cx */
        fxch    %st(1)
        fadds   P_M+52            /* [cy cx cw] */
        /* the side planes' products: xlo cw, xhi cw, ylo cw, yhi cw */
        fld     %st(2)
        fmuls   P_XLO
        fld     %st(3)
        fmuls   P_XHI             /* [p1 p0 cy cx cw] */
        DRS     \n, 4, %eax, %edx
    .if \nt == 2
        movl    P_OFF1, %edx
    .endif
        fld     %st(4)
        fmuls   P_YLO
        fld     %st(5)
        fmuls   P_YHI             /* [p3 p2 p1 p0 cy cx cw] */
        fxch    %st(3)
        fsubr   %st(5), %st             /* X0 = cx - xlo cw */
        fxch    %st(2)
        fsub    %st(5), %st             /* X1 = xhi cw - cx */
        fxch    %st(1)
        fsubr   %st(4), %st             /* Y0 = cy - ylo cw */
        fxch    %st(3)
        fsub    %st(4), %st             /* Y1 = yhi cw - cy   [Y1 X1 X0 Y0 cy cx cw] */
        /* TMU 0's texture products (s_u ts_u), (t_u ts_u) fill the planes' latency */
        flds    (%ebx,%ecx)
        fmuls   P_TS0S            /* [s0 Y1 X1 X0 Y0 cy cx cw] */
        fxch    %st(3)
        fstps   F_T0(%esp)              /* X0   [Y1 X1 s0 Y0 cy cx cw] */
        fstps   F_T1(%esp)              /* Y1   [X1 s0 Y0 cy cx cw] */
        fstps   F_T2(%esp)              /* X1   [s0 Y0 cy cx cw] */
        flds    4(%ebx,%ecx)
        fmuls   P_TS0T            /* [t0 s0 Y0 cy cx cw] */
        fxch    %st(2)                  /* [Y0 s0 t0 cy cx cw] */
        fstps   F_T3(%esp)              /* Y0   [s0 t0 cy cx cw] */
    .if \nt == 2
        flds    (%ebx,%edx)
        fmuls   P_TS1S            /* [s1 s0 t0 cy cx cw] */
        flds    4(%ebx,%edx)
        fmuls   P_TS1T            /* [t1 s1 s0 t0 cy cx cw] */
        fstp    %st(6)                  /* cw goes: [s1 s0 t0 cy cx t1] */
    .else
        fstp    %st(4)                  /* cw goes: [t0 cy cx s0] */
    .endif
    .if \slow
        testb   $FL_ZPL, P_FLAGS
        jnz     .Lv_\id\()_zpl
.Lv_\id\()_zr:
    .endif
        flds    P_ONE
        fdivs   F_CWF(%esp)             /* oow = 1 / cw_f: 19 clocks of integer work follow */
    .if \n > 7
        DRP     \n, 6, %eax, %edx       /* words 6, 7 (a7: 6 goes between the products) */
    .endif
        /* the outcodes and the W tests, into the sign of REJ1 */
        movl    F_T0(%esp), %ecx
        movl    F_T1(%esp), %edx
        orl     F_T2(%esp), %ecx
        orl     F_T3(%esp), %edx
        orl     F_TZN(%esp), %ecx
        orl     F_TZF(%esp), %edx
        orl     %edx, %ecx
        movl    F_CWF(%esp), %eax
        xorl    $0x80000000, %eax       /* cw_f's bits, biased: signed order as unsigned */
        cmpl    P_WLOB, %eax
        sbbl    %edx, %edx              /* -1: below the near bound */
        orl     %edx, %ecx
        movl    P_WHIB, %edx
        cmpl    %eax, %edx
        sbbl    %edx, %edx              /* -1: above the far bound */
        orl     %edx, %ecx
        movl    %ecx, F_REJ1(%esp)
        /* the colour: the slot's floats as bits (pk_put: no clamp, no packing); the 10-word
           layout's B and A go between the products by oow */
    .if \nc == 4
        movl    MGL_SLOTO_R(%ebx), %eax
        movl    MGL_SLOTO_G(%ebx), %ecx
        movl    %eax, 8(%ebp)           /* R */
        movl    %ecx, 12(%ebp)          /* G */
    .else
        movl    MGL_SLOTO_A(%ebx), %eax
        movl    %eax, 8(%ebp)           /* A */
    .endif
    .if \nt == 1
      .if \slow
        testb   $FL_HAVE1, P_FLAGS
        jnz     .Lv_\id\()_h1
.Lv_\id\()_h1r:
      .endif
        /* [oow t0 cy cx s0]: the products by oow, back to back, then the stores in stack
           order */
        flds    F_CZF(%esp)
        fmul    %st(1), %st             /* ooz = cz_f oow */
        fxch    %st(1)                  /* [oow ooz t0 cy cx s0] */
    .if \n > 7
        DRL     \n, 8, %eax, %edx       /* words 8, 9; a7: word 6 */
    .else
        DRL     \n, 6, %eax, %edx
    .endif
        fmul    %st, %st(2)             /* t0 */
    .if \n > 7
        DRS     \n, 8, %eax, %edx
    .else
        DRS     \n, 6, %eax, %edx
    .endif
        fmul    %st, %st(3)             /* y */
      .if \nc == 4
        movl    MGL_SLOTO_B(%ebx), %eax
        movl    MGL_SLOTO_A(%ebx), %ecx
      .endif
        fmul    %st, %st(4)             /* x */
      .if \nc == 4
        movl    %eax, 16(%ebp)          /* B */
        movl    %ecx, 20(%ebp)          /* A */
      .endif
        fmul    %st, %st(5)             /* s0 */
        fstps   \oz+4(%ebp)             /* Wb   [ooz t0 y x s0] */
        fstps   F_OOZ(%esp)
        fstps   \oz+12(%ebp)            /* T0 */
        fstps   4(%ebp)                 /* Y */
        fstps   0(%ebp)                 /* X */
        fstps   \oz+8(%ebp)             /* S0 */
    .else
        /* [oow s1 s0 t0 cy cx t1] */
        flds    F_CZF(%esp)
        fmul    %st(1), %st             /* ooz = cz_f oow */
        fxch    %st(1)                  /* [oow ooz s1 s0 t0 cy cx t1] */
        DRL     \n, 8, %eax, %edx       /* word 8 */
        fmul    %st, %st(2)             /* s1 */
        DRS     \n, 8, %eax, %edx
        fmul    %st, %st(3)             /* s0 */
        fmul    %st, %st(4)             /* t0 */
        fmul    %st, %st(5)             /* y */
        fmul    %st, %st(6)             /* x */
        fmul    %st, %st(7)             /* t1 */
        fstps   \oz+4(%ebp)             /* Wb   [ooz s1 s0 t0 y x t1] */
        fstps   F_OOZ(%esp)
        fstps   \oz+16(%ebp)            /* S1 */
        fstps   \oz+8(%ebp)             /* S0 */
        fstps   \oz+12(%ebp)            /* T0 */
        fstps   4(%ebp)                 /* Y */
        fstps   0(%ebp)                 /* X */
        fstps   \oz+20(%ebp)            /* T1 */
    .endif
        /* ooz clamped to [0.5f, 65534.5f] as an integer, then the tests of the words */
        movl    F_OOZ(%esp), %eax
        movl    0(%ebp), %ecx
        cmpl    $0x3F000000, %eax
        jl      .Lv_\id\()_zlo
        cmpl    $0x477FFE80, %eax
        jg      .Lv_\id\()_zhi
.Lv_\id\()_zst:
        movl    %eax, \oz(%ebp)         /* Z */
        movl    4(%ebp), %edx
        andl    $0x7FFFFFFF, %ecx
        andl    $0x7FFFFFFF, %edx
        cmpl    $MGL_PKT_XY_LIM, %ecx
        jae     .Lstop_\lay
        cmpl    $MGL_PKT_XY_LIM, %edx
        jae     .Lstop_\lay
        movl    \oz+4(%ebp), %eax
        movl    \oz+8(%ebp), %ecx
        decl    %eax
        andl    $0x7FFFFFFF, %ecx
        cmpl    $0x7F7FFFFF, %eax       /* oow: 0 < oow, finite */
        jae     .Lstop_\lay
        cmpl    P_LIM0, %ecx
        ja      .Lstop_\lay
        movl    \oz+12(%ebp), %edx
        andl    $0x7FFFFFFF, %edx
        cmpl    P_LIM0, %edx
        ja      .Lstop_\lay
    .if \nt == 2
        movl    \oz+16(%ebp), %ecx
        movl    \oz+20(%ebp), %edx
        andl    $0x7FFFFFFF, %ecx
        andl    $0x7FFFFFFF, %edx
        cmpl    P_LIM1, %ecx
        ja      .Lstop_\lay
        cmpl    P_LIM1, %edx
        ja      .Lstop_\lay
    .endif
        movl    F_REJ1(%esp), %eax
        testl   %eax, %eax
        js      .Lstop_\lay
        jmp     *F_RET(%esp)

        /* ---- VTXU's cold paths ---- */
.Lv_\id\()_sink:
        leal    F_SINK(%esp), %esi
        movl    %esi, %edi
        jmp     .Lv_\id\()_dr
.Lv_\id\()_zlo:
        movl    $0x3F000000, %eax
        jmp     .Lv_\id\()_zst
.Lv_\id\()_zhi:
        movl    $0x477FFE80, %eax
        jmp     .Lv_\id\()_zst
    .if \slow
.Lv_\id\()_ortho:                       /* cz only; cw = 1 (cw_f was stored at setup) */
        flds    MGL_SLOTO_X(%ebx)
        fmuls   P_M+8
        flds    MGL_SLOTO_Y(%ebx)
        fmuls   P_M+24
        faddp   %st, %st(1)
        flds    MGL_SLOTO_Z(%ebx)
        fmuls   P_M+40
        faddp   %st, %st(1)
        fadds   P_M+56
        fstps   F_CZF(%esp)
        DRP     \n, 0, %eax, %edx       /* words 0, 1, as the Z and W rows drain them */
        DRL     \n, 2, %eax, %edx       /* words 2, 3: the X and Y rows store them */
        fld1
        jmp     .Lv_\id\()_xy
.Lv_\id\()_zpl:                         /* the near depth plane, and the far one */
        flds    P_NZ
        fmuls   F_CWF(%esp)
        testb   $FL_ZNEG, P_FLAGS
        jnz     1f
        fsubrs  F_CZF(%esp)             /* cz_f - nz cw_f */
        jmp     2f
1:      fsubs   F_CZF(%esp)             /* nz cw_f - cz_f */
2:      fstps   F_TZN(%esp)
        testb   $FL_ZFAR, P_FLAGS
        jz      .Lv_\id\()_zr
        flds    P_FZ
        fmuls   F_CWF(%esp)
        testb   $FL_ZNEG, P_FLAGS
        jnz     3f
        fsubs   F_CZF(%esp)             /* fz cw_f - cz_f */
        jmp     4f
3:      fsubrs  F_CZF(%esp)             /* cz_f - fz cw_f */
4:      fstps   F_TZF(%esp)
        jmp     .Lv_\id\()_zr
      .if \nt == 1
.Lv_\id\()_h1:                          /* TMU 1 checked (R8 only): its s and t, by oow */
        movl    P_OFF1, %edx
        flds    (%ebx,%edx)
        fmuls   P_TS1S
        fmul    %st(1), %st
        fstps   F_S1X(%esp)
        flds    4(%ebx,%edx)
        fmuls   P_TS1T
        fmul    %st(1), %st
        fstps   F_T1X(%esp)
        movl    F_S1X(%esp), %eax
        movl    F_T1X(%esp), %ecx
        andl    $0x7FFFFFFF, %eax
        andl    $0x7FFFFFFF, %ecx
        cmpl    P_LIM1, %eax
        ja      5f
        cmpl    P_LIM1, %ecx
        jbe     .Lv_\id\()_h1r
5:      orl     $0x80000000, F_REJ1(%esp)
        jmp     .Lv_\id\()_h1r
      .endif
    .endif
.endm

/*
 * BODYU - one layout's body: emit_x87.S's BODY (the setup, the independent triangles, the
 * strips and fans, the exits) for NAME's N-word records; NC = 1 also checks that the
 * prepared block was made for the alpha float (P_AMASK 0: pk_prep_build's MGL_PKT_SRC_A).
 */
.macro BODYU name, n, nc, nt, oz
        .globl  _mgl_pkt_x87_\name
        .def    _mgl_pkt_x87_\name; .scl 2; .type 32; .endef
        .p2align 4
_mgl_pkt_x87_\name:
        pushl   %ebp
        pushl   %ebx
        pushl   %esi
        pushl   %edi
        subl    $FRAME, %esp
        movl    ARG_R(%esp), %ebp
        /* ---- the contract: this call's fields, and the prepared block's layout ---- */
        movl    ARG_KMAX(%esp), %eax
        leal    -1(%eax), %ecx
        cmpl    $MGL_PKT_KMAX - 1, %ecx
        ja      .Lbad_\name
        movl    %eax, F_KMAX(%esp)
        cmpl    $\n, P_WORDS
        jne     .Lbad_\name
    .if \nc == 1
        cmpl    $0, P_AMASK             /* made for the alpha float, not a packed colour */
        jne     .Lbad_\name
    .endif
        cmpl    $\n, MGL_PKTRUN_WORDS(%ebp)
        jne     .Lbad_\name
        cmpl    $MGL_PKT_FLAT_NONE, MGL_PKTRUN_FLAT(%ebp)
        jne     .Lbad_\name
        movl    MGL_PKTRUN_FORM(%ebp), %eax
        cmpl    $MGL_PKT_FAN, %eax
        ja      .Lbad_\name
        xorl    %ecx, %ecx
        cmpl    $MGL_PKT_STRIP, %eax
        jne     1f
        incl    %ecx
1:      movl    %ecx, F_PMASK(%esp)
        cmpl    $MGL_PKT_TRIS, %eax
        je      2f
        cmpl    $0, MGL_PKTRUN_CONT(%ebp)
        jne     2f
        cmpl    $3, F_KMAX(%esp)        /* a new strip or fan writes its first three */
        jl      .Lbad_\name
2:      movl    MGL_PKTRUN_N(%ebp), %ecx
        movl    MGL_PKTRUN_TRI(%ebp), %edx
        testl   %ecx, %ecx
        js      .Lbad_\name
        testl   %edx, %edx
        js      .Lbad_\name
        movl    %edx, F_TRI(%esp)
        cmpl    $MGL_PKT_TRIS, %eax
        jne     4f
        movl    $0xAAAAAAAB, %eax
        mull    %ecx
        shrl    $1, %edx                /* n / 3 */
        jmp     5f
4:      leal    -2(%ecx), %edx          /* n - 2 */
5:      movl    %edx, F_NTRI(%esp)
        /* ---- the batch: nothing can refuse from here on ---- */
        movl    MGL_PKTRUN_CULLED(%ebp), %eax
        movl    MGL_PKTRUN_S(%ebp), %ecx
        movl    %eax, F_CULLED(%esp)
        movl    %ecx, F_S(%esp)
        movl    MGL_PKTRUN_CULLMASK(%ebp), %eax
        movl    MGL_PKTRUN_SWCULL(%ebp), %ecx
        movl    %eax, F_CULLM(%esp)
        movl    %ecx, F_SWCULL(%esp)
        movl    MGL_PKTRUN_ODD(%ebp), %eax
        andl    $1, %eax
        movl    %eax, F_ODD(%esp)
        leal    F_STAGE(%esp), %eax
        movl    ARG_DST(%esp), %ecx
        movl    %eax, F_KEND(%esp)
        movl    %eax, F_DSRC(%esp)
        movl    %ecx, F_DDST(%esp)
        xorl    %eax, %eax
        movl    %eax, F_K(%esp)
        movl    %eax, F_TZN(%esp)       /* the depth planes' scratch: 0 without them */
        movl    %eax, F_TZF(%esp)
        movl    P_FLAGS, %ecx
        movl    $.Lv_\name\()f, %eax
        testl   $FL_ORTHO | FL_ZPL | FL_HAVE1, %ecx
        je      19f
        movl    $.Lv_\name\()s, %eax
        testl   $FL_ORTHO, %ecx
        je      19f
        movl    $0x3F800000, F_CWF(%esp)        /* ORTHO: no W rows, w' = 1 */
19:     movl    %eax, F_VTX(%esp)
        cmpl    $MGL_PKT_TRIS, MGL_PKTRUN_FORM(%ebp)
        jne     .Lr_\name

        /* ---- TRIS: whole triangles while k + 3 <= kmax ---- */
        movl    $.Lt_\name\()_ret, F_RET(%esp)
.Lt_\name\()_top:
        movl    F_TRI(%esp), %eax
        movl    F_K(%esp), %ecx
        cmpl    F_NTRI(%esp), %eax
        jge     .Lend_\name
        addl    $3, %ecx
        movl    F_KEND(%esp), %ebp      /* stage[K], [K + 1], [K + 2] */
        cmpl    F_KMAX(%esp), %ecx
        jg      .Lfull_\name
        leal    (%eax,%eax,8), %ebx
        leal    3*4*\n(%ebp), %edx      /* the triangle's end */
        shll    $4, %ebx                /* 3 tri slots of 48 bytes */
        movl    %edx, F_POS(%esp)
        addl    F_S(%esp), %ebx
        jmp     *F_VTX(%esp)
.Lt_\name\()_ret:
        addl    $48, %ebx
        addl    $4*\n, %ebp
        cmpl    F_POS(%esp), %ebp       /* a compare, not a 3-clock decrement in memory */
        je      .Lt_\name\()_tri
        jmp     *F_VTX(%esp)
.Lt_\name\()_tri:                       /* the three vertices can be sent */
        incl    F_TRI(%esp)
        cmpl    $0, F_SWCULL(%esp)
        jne     .Lt_\name\()_cull
.Lt_\name\()_keep:
        addl    $3, F_K(%esp)
        addl    $3*4*\n, F_KEND(%esp)
        jmp     .Lt_\name\()_top
.Lt_\name\()_cull:
        movl    F_KEND(%esp), %esi
        leal    4*\n(%esi), %edi
        leal    2*4*\n(%esi), %edx
        CULL    %esi, %edi, %edx, .Lt_\name\()_keep, .Lt_\name\()_culled
.Lt_\name\()_culled:
        incl    F_CULLED(%esp)
        jmp     .Lt_\name\()_top

        /* ---- STRIP and FAN ---- */
.Lr_\name:
        cmpl    $0, MGL_PKTRUN_CONT(%ebp)
        jne     .Lr_\name\()_resume
.Lr_\name\()_start:                     /* a new strip or fan: (a, t + 1, t + 2) */
        movl    F_TRI(%esp), %eax
        cmpl    F_NTRI(%esp), %eax
        jge     .Lend_\name
        movl    F_PMASK(%esp), %ecx
        negl    %ecx
        andl    %eax, %ecx              /* a = t for a strip, 0 for a fan */
        leal    (%ecx,%ecx,2), %ebx
        shll    $4, %ebx
        addl    F_S(%esp), %ebx
        leal    F_STAGE(%esp), %ebp
        movl    $.Lr_\name\()_sa, F_RET(%esp)
        jmp     *F_VTX(%esp)
.Lr_\name\()_sa:
        movl    F_TRI(%esp), %eax
        leal    3(%eax,%eax,2), %ebx    /* t + 1 */
        shll    $4, %ebx
        addl    F_S(%esp), %ebx
        leal    F_STAGE+4*\n(%esp), %ebp
        movl    $.Lr_\name\()_sb, F_RET(%esp)
        jmp     *F_VTX(%esp)
.Lr_\name\()_sb:
        addl    $48, %ebx               /* t + 2 */
        addl    $4*\n, %ebp
        movl    $.Lr_\name\()_sc, F_RET(%esp)
        jmp     *F_VTX(%esp)
.Lr_\name\()_sc:                        /* the start triangle's three vertices can be sent */
        cmpl    $0, F_SWCULL(%esp)
        je      .Lr_\name\()_skeep
        movl    F_TRI(%esp), %eax
        xorl    F_ODD(%esp), %eax
        andl    F_PMASK(%esp), %eax     /* p: GL's order is (t + 1, t, t + 2) */
        leal    F_STAGE(%esp), %esi
        leal    F_STAGE+4*\n(%esp), %edi
        leal    F_STAGE+2*4*\n(%esp), %edx
        negl    %eax
        andl    $4*\n, %eax
        addl    %eax, %esi
        subl    %eax, %edi
        CULL    %esi, %edi, %edx, .Lr_\name\()_skeep, .Lr_\name\()_sculled
.Lr_\name\()_sculled:                   /* culled: the next triangle starts instead */
        incl    F_CULLED(%esp)
        movl    F_TRI(%esp), %eax
        incl    %eax
        movl    %eax, F_TRI(%esp)
        cmpl    F_NTRI(%esp), %eax
        jge     .Lend_\name
        cmpl    $0, F_PMASK(%esp)
        je      20f
        COPYREC \n, F_STAGE+4*\n, F_STAGE               /* a strip: t + 1 becomes a */
20:     COPYREC \n, F_STAGE+2*4*\n, F_STAGE+4*\n        /* t + 2 becomes t + 1 */
        leal    6(%eax,%eax,2), %ebx                    /* the new t + 2 */
        shll    $4, %ebx
        addl    F_S(%esp), %ebx
        leal    F_STAGE+2*4*\n(%esp), %ebp
        movl    $.Lr_\name\()_sc, F_RET(%esp)
        jmp     *F_VTX(%esp)
.Lr_\name\()_skeep:
        movl    F_TRI(%esp), %eax
        movl    ARG_R(%esp), %ecx
        movl    %eax, %edx
        xorl    F_ODD(%esp), %edx
        andl    F_PMASK(%esp), %edx
        movl    %edx, MGL_PKTRUN_RUN_ODD(%ecx)
        incl    %eax
        movl    %eax, F_TRI(%esp)
        movl    $3, F_K(%esp)
        leal    F_STAGE+3*4*\n(%esp), %edx
        movl    %edx, F_KEND(%esp)
        movl    F_PMASK(%esp), %eax     /* A: t + 1 (strip) or 0 (fan); B: t + 2 */
        negl    %eax
        andl    $4*\n, %eax
        movl    F_STAGE(%esp,%eax), %ecx
        movl    F_STAGE+4(%esp,%eax), %edx
        movl    %ecx, F_AX(%esp)
        movl    %edx, F_AY(%esp)
        movl    F_STAGE+2*4*\n(%esp), %ecx
        movl    F_STAGE+2*4*\n+4(%esp), %edx
        movl    %ecx, F_BX(%esp)
        movl    %edx, F_BY(%esp)
        jmp     .Lr_\name\()_cont
.Lr_\name\()_resume:                    /* a continued one: A and B from the last packet */
        movl    MGL_PKTRUN_AX(%ebp), %eax
        movl    MGL_PKTRUN_AY(%ebp), %ecx
        movl    %eax, F_AX(%esp)
        movl    %ecx, F_AY(%esp)
        movl    MGL_PKTRUN_BX(%ebp), %eax
        movl    MGL_PKTRUN_BY(%ebp), %ecx
        movl    %eax, F_BX(%esp)
        movl    %ecx, F_BY(%esp)
.Lr_\name\()_cont:                      /* one vertex a triangle */
        movl    $.Lr_\name\()_cret, F_RET(%esp)
.Lr_\name\()_ctop:
        movl    F_TRI(%esp), %eax
        movl    F_K(%esp), %ecx
        cmpl    F_NTRI(%esp), %eax
        jge     .Lend_\name
        cmpl    F_KMAX(%esp), %ecx
        jge     .Lfull_\name
        leal    6(%eax,%eax,2), %ebx    /* t + 2 */
        shll    $4, %ebx
        movl    F_KEND(%esp), %ebp
        addl    F_S(%esp), %ebx
        jmp     *F_VTX(%esp)
.Lr_\name\()_cret:
        cmpl    $0, F_SWCULL(%esp)
        je      .Lr_\name\()_ckeep
        movl    F_TRI(%esp), %eax
        xorl    F_ODD(%esp), %eax
        andl    F_PMASK(%esp), %eax
        negl    %eax
        andl    $8, %eax
        leal    F_AX(%esp,%eax), %esi   /* (A, B, C), or (B, A, C) for an odd strip triangle */
        leal    F_BX(%esp), %edi
        subl    %eax, %edi
        CULL    %esi, %edi, %ebp, .Lr_\name\()_ckeep, .Lr_\name\()_cculled
.Lr_\name\()_cculled:                   /* a culled triangle ends the strip or fan */
        incl    F_CULLED(%esp)
        incl    F_TRI(%esp)
        jmp     .Lnext_\name
.Lr_\name\()_ckeep:
        incl    F_K(%esp)
        addl    $4*\n, F_KEND(%esp)
        incl    F_TRI(%esp)
        cmpl    $0, F_PMASK(%esp)
        je      21f
        movl    F_BX(%esp), %ecx        /* a strip moves on: A = B */
        movl    F_BY(%esp), %edx
        movl    %ecx, F_AX(%esp)
        movl    %edx, F_AY(%esp)
21:     movl    0(%ebp), %ecx           /* B = the new vertex */
        movl    4(%ebp), %edx
        movl    %ecx, F_BX(%esp)
        movl    %edx, F_BY(%esp)
        jmp     .Lr_\name\()_ctop

        /* ---- the exits: the cursor, then the records not drained yet, back to back ---- */
.Lfull_\name:
        movl    $MGL_PKT_FULL, %edx
        jmp     .Lexit_\name
.Lend_\name:
        movl    $MGL_PKT_END, %edx
        jmp     .Lexit_\name
.Lnext_\name:
        movl    $MGL_PKT_NEXT, %edx
        jmp     .Lexit_\name
.Lstop_\name:
        movl    $MGL_PKT_STOP, %edx
.Lexit_\name:
        movl    ARG_R(%esp), %ebp
        movl    F_TRI(%esp), %eax
        movl    F_CULLED(%esp), %ecx
        movl    %edx, MGL_PKTRUN_STOP(%ebp)
        movl    %eax, MGL_PKTRUN_TRI(%ebp)
        movl    %ecx, MGL_PKTRUN_CULLED(%ebp)
        cmpl    $MGL_PKT_TRIS, MGL_PKTRUN_FORM(%ebp)
        je      .Lflush_\name
        xorl    %eax, %eax
        cmpl    $MGL_PKT_FULL, %edx
        jne     22f
        incl    %eax                    /* cont = 1, and the two vertices it reuses */
        movl    F_AX(%esp), %ecx
        movl    F_AY(%esp), %edx
        movl    %ecx, MGL_PKTRUN_AX(%ebp)
        movl    %edx, MGL_PKTRUN_AY(%ebp)
        movl    F_BX(%esp), %ecx
        movl    F_BY(%esp), %edx
        movl    %ecx, MGL_PKTRUN_BX(%ebp)
        movl    %edx, MGL_PKTRUN_BY(%ebp)
22:     movl    %eax, MGL_PKTRUN_CONT(%ebp)
.Lflush_\name:
        movl    F_DSRC(%esp), %esi
        movl    F_DDST(%esp), %edi
        movl    F_KEND(%esp), %edx
        cmpl    %edx, %esi
        jae     24f
23:
    .irp w, 0,2,4,6,8
      .if \w + 1 < \n
        movl    4*\w(%esi), %eax
        movl    4*\w+4(%esi), %ecx
        movl    %eax, 4*\w(%edi)
        movl    %ecx, 4*\w+4(%edi)
      .elseif \w < \n
        movl    4*\w(%esi), %eax
        movl    %eax, 4*\w(%edi)
      .endif
    .endr
        addl    $4*\n, %esi
        addl    $4*\n, %edi
        cmpl    %edx, %esi
        jb      23b
24:     movl    F_K(%esp), %eax
.Lret_\name:
        addl    $FRAME, %esp
        popl    %edi
        popl    %esi
        popl    %ebx
        popl    %ebp
        ret
.Lbad_\name:                            /* outside the contract: STOP, nothing written */
        movl    $MGL_PKT_STOP, MGL_PKTRUN_STOP(%ebp)
        xorl    %eax, %eax
        jmp     .Lret_\name

        /* the two VTXU of this layout: without and with the rarer cases */
        .p2align 4
        VTXU    \n, \nc, \nt, \oz, \name, 0, \name\()f
        .p2align 4
        VTXU    \n, \nc, \nt, \oz, \name, 1, \name\()s
.endm

        /* Placed for the P54C's code cache (8 KB, 2-way, 128 sets of 32-byte lines). A model of
           that cache over demo1's traced calls (tools/icache.py; voodoo2/results/f7_1223) had
           lines of these bodies in sets that mgl_emit_pkt's and pk_prep_for's per-call code
           also fill, three lines to a set: reloaded every call, 3 lines a call for the 10-word
           body and about 6 for a9 (21 with a9 after a7, so a9 comes first). 6 lines of fill
           before the 10-word body and 25 more before a9 give 0 for both, in pkttime.exe and in
           mglx.dll, and fewer for the C path too (pkttime.exe 14.4 -> 0, mglx.dll 28.4 -> 6.5
           a call, 10 words). The fill is never run: NOP bytes, which audit.py allows in a body
           (it refuses an int3 there). It holds while the objects keep their places and sizes
           in the link (the Makefile's SRC order, pkttime's build.sh): code added or removed
           before these bodies moves them, so check again with tools/icache.py after such a
           change. A model, not a timing (review, 2026-12-23). */
        .skip   6*32, 0x90
        BODYU   10, 10, 4, 1, 24        /* X Y R G B A Z Wb S0 T0 */
        .skip   25*32, 0x90
        BODYU   a9, 9, 1, 2, 12         /* X Y A Z Wb S0 T0 S1 T1 */
        BODYU   a7, 7, 1, 1, 12         /* X Y A Z Wb S0 T0 */
