/* SPDX-License-Identifier: MIT */
/*
 * emit_x87.S - step C's asm bodies (plan sections 3.3 and 9.1, work package WP8): the
 * packet 3 vertex words of the two layouts Quake II draws most, written for the Pentium P54C.
 * Part of mglx (voodoo-cleanroom/minigl), MIT licence: see ../README.md.
 *
 *   int mgl_pkt_x87_7(MglPktRun *r, FxU32 *dst, int kmax);   X Y C Z Wb S0 T0
 *   int mgl_pkt_x87_9(MglPktRun *r, FxU32 *dst, int kmax);   X Y C Z Wb S0 T0 S1 T1
 *
 * Written from THE BODY CONTRACT at the top of emit_pkt.c, mgl_pkt.h, mgl.h (MglXf, MglSlot),
 * xform.c (mgl_xform, whose bits these bodies reproduce), the Voodoo 2 specification (11.3.6
 * packet type 3, 11.3.1.2 hole counting) and WP13's FIFO measurement on .243
 * (voodoo2/results/20261222-100457_fiforate: a CMDFIFO word costs 7.56 clocks back to back,
 * 1.64 exposed when it is spread between x87 work).
 *
 * ---- Bit for bit what the C body writes ---------------------------------------------------
 * emit_pkt.c's C body runs mgl_xform over the batch and copies the GrVertex words; these
 * bodies transform each slot themselves (r->win is NULL) with the same operations in the
 * same order at the caller's precision (PC24, round to nearest - mgl_flush sets it), and keep
 * each value where gcc keeps it in xform.c (checked against its -O2 code):
 *   cx, cy, cw    in x87 registers: ((m[r]x + m[4+r]y) + m[8+r]z) + m[12+r]; cw = 1 for ORTHO
 *   cz            stored as a float at once (cz_f); every later use reads cz_f
 *   cw_f          cw stored as a float; the W tests, the depth planes and the divide read it
 *   side planes   cx - xlo cw, xhi cw - cx, cy - ylo cw, yhi cw - cy on the registers, each
 *                 stored as a float and its sign taken
 *   depth planes  nz cw_f - cz_f or cz_f - nz cw_f (and fz), nz and fz floats (ORTHO, GENERIC)
 *   oow           1 / cw_f, one FDIV, kept in a register: x = cx oow, y = cy oow,
 *                 ooz = cz_f oow, s = (s_u ts_u) oow, t = (t_u ts_u) oow
 *   ooz           clamped as an integer to [0.5f, 65534.5f]
 * and the packed colour exactly as pk_c256 / pk_c1 (until observed: Q11): a channel goes to
 * the clamp's stubs only when its bits, unsigned, are above 255.0f's - 0.0 and 255.0 pack
 * right through the sums, so Quake II's alpha 255 and its full-intensity channels stay on the
 * common path (WP8 review: they took the stubs). The R8 limit, the
 * outcodes and the W tests are emit_pkt.c's and xform.c's. pk_vok's "ooz <= 65535" cannot
 * fail after the clamp (0x477FFE80 < 0x477FFF00) and is not tested. X and Y are the GrVertex
 * x and y bit for bit (until observed: Q12), Z is ooz (until observed: Q1).
 * tests/python/test_minigl_x87_emit.py runs both bodies on the same input at PC24 on the host
 * (a 32-bit process) and compares every word and every cursor field.
 *
 * ---- Never abandon a packet (plan section 9.1) --------------------------------------------
 * A vertex's words cannot go to the FIFO until its tests and its triangle's cull test have
 * passed, and a FIFO word must be written exactly once and never past the words the header
 * counts (11.3.1.2: the chip counts the writes). So each vertex is built in a STAGE record
 * on the stack, and a record goes to the FIFO only once it is accepted: the next vertex's
 * work stores it, one word at a time, between its x87 instructions (the drain); whatever is
 * accepted and not drained when the packet ends is stored back to back on the way out. Every
 * record is drained once, in order, to dst + j * N; nothing is ever stored at or past
 * dst[k * N]. A vertex with no accepted record to drain stores into a SINK on the stack.
 *
 * ---- What the caller sees -------------------------------------------------------------------
 * Exactly the C body's words, return value and cursor (r->tri, r->cont, r->run_odd, r->ax..by,
 * r->stop, r->culled), for every input the contract allows. Beyond it: an input the contract
 * does not allow (another layout, form or colour source, flat shading, kmax outside 1..15, a
 * new strip or fan with kmax < 3, a TMU the layout reads that no unit draws, r8tmus naming a
 * TMU no unit draws, a negative n or r->tri) ends step C: r->stop = MGL_PKT_STOP, return 0,
 * nothing written. The run's state (its sources, its colour word, its TMU map) is judged when
 * the prepared block is made (below: words 0), the call's own fields here. pk_choose never
 * makes such a call.
 * The x87 work of a vertex runs whole before its tests are read, so a vertex outside the view
 * still divides (1/0 and the like); mgl_flush's control word masks all six exceptions (vtx.c,
 * since the WP8 review: before it the invalid, zero-divide and denormal ones were whatever the
 * caller's were), so that sets only sticky status flags, as does packing the colour of a
 * vertex whose colour clamps.
 *
 * ---- The prepared state (mgl_pkt.h: MglPktPrep, emit_pkt.c: mgl_pkt_prep) -----------------
 * What does not change from call to call - the matrix, the side planes ordered, the W bounds,
 * the depth planes, the texture scales and slot offsets of the units the TMUs draw, the R8
 * limits, the colour word's masks, the flags - is made once per state by emit_pkt.c
 * (pk_prep_build: the same derivation this setup made at every call until the WP8 review) and
 * kept until mgl_fold runs (c->xf_serial) or a texture scale, the TMU map or the layout
 * changes (pk_prep_for). The bodies read it by name (P_*: absolute addresses, no register);
 * the stack frame holds only the call's own state and the vertices' scratch. A call's setup
 * and exit are 97-116 instructions (the x87 test counts them, single-stepped); they were
 * 225-267 when the setup derived the state at every call (~1,100 calls a frame). The object's
 * code went from 9,504 bytes to 7,312: both layouts' bodies, setups and stubs together now fit
 * the P54C's 8 KB code cache, which they share with the rest of the flush.
 *
 * ---- The P54C schedule (clock figures are estimates from the P5 timing tables, not
 *      measurements: none of this has run on .243 yet) ------------------------------------
 * FMUL issues every 2 clocks (3 latency), FADD/FSUB every clock (3 latency), FLD m32 1 clock
 * and FXCH pairs with the x87 instruction before it (free), FST(P) m32 2 clocks with its value
 * ready a clock earlier, FDIV 19 clocks at PC24 during which only integer instructions run.
 * Integer instructions do not pair with x87 ones but fill the clocks an x87 instruction waits
 * for its operand. So one vertex (VTX below) is laid out as: the four rows interleaved two by
 * two; the four side planes and the four colour sums interleaved to hide their latency; the
 * texture products; the divide, with every integer test that does not need it (the outcodes,
 * the W tests, the colour clamp and packing, two drain words) in its shadow; the products by
 * oow; the stores; then the tests of the stored words. The drain's N words are spread through
 * it (VTX: word 0 first, 1 and 2 in the x and y rows, 3 in the side planes, 4 and 5 in the
 * divide's shadow, 6 (7, 8) among the products): 5 to 46 clocks apart in the estimate below
 * and never three within two bus times (15 clocks), so the two write buffers never fill.
 * No control-word access, no CMOV, MMX or SSE, no multi-byte NOP: audit.py checks.
 *
 * Instruction counts (the built object's disassembly, along each common path: no clamp, no
 * stop) and clock estimates (the model above applied instruction by instruction, with U/V
 * pairing, AGI and two write buffers draining a word per 7.56 clocks - ESTIMATES, not measured
 * on .243). Since the WP8 review the colour clamp has no DECL - 4 instructions fewer a
 * vertex, all of them in the divide's shadow, which the estimate already overfilled, so at
 * most ~2 clocks; the clock figures below were not made again - and the constants are the
 * prepared block's (the same instructions with absolute operands, no register):
 *   VTX fast, layout 7   200 instructions: 107 x87 (23 FMUL, 16 FADD, 4 FSUB, 1 FDIV,
 *                        17 FST(P), 24 FLD, 22 FXCH) and 93 integer, 7 of them FIFO stores.
 *                        Estimate ~181 clocks, none of them waiting for the FIFO (the same
 *                        estimate with a free bus).
 *   VTX fast, layout 9   222 instructions: 116 x87 (27 FMUL, 16 FADD, 4 FSUB, 1 FDIV,
 *                        19 FST(P), 26 FLD, 23 FXCH) and 106 integer, 9 FIFO stores: ~204.
 *   VTX slow             PERSP without depth planes 206 / 226 instructions (layout 7 / 9),
 *                        ~187 / ~208 clocks; ORTHO ~182 / ~203; depth planes ~206 / ~227;
 *                        layout 7 with TMU 1's s and t checked ~214.
 *   per triangle         TRIS: 3 VTX and 33 instructions of control (~40 clocks), 54 with
 *                        swcull's area and test (~68). STRIP/FAN once continued: 1 VTX and 27
 *                        (~26 clocks), 53 with swcull (~61); a fan skips 4 (no A/B shift).
 *   per call             the setup (the call's own fields; the state is prepared, above) and
 *                        the exit: 97-116 instructions, counted single-stepped by the x87
 *                        test; ~70-85 clocks at the old estimate's rate (~218 + ~21
 *                        instructions were ~160 + ~12 clocks), not modelled again. Then the
 *                        records still held are stored back to back (the flush, below).
 *   the flush            a packet's last records cannot be spread: no later vertex of the
 *                        packet does x87 work to hide them in. It holds the last triangle's 3
 *                        records for TRIS and for a new strip or fan (the start triangle's
 *                        three become drainable together, at its third vertex, and each later
 *                        vertex drains one), 1 for a continued one: 21 / 27 words for a start
 *                        or TRIS packet (layout 7 / 9), ~159 / ~204 clocks; 7 / 9 words, ~53 /
 *                        ~68, for a continued one. With demo1's mix (456.9 layout-7 and 179.6
 *                        layout-9 starts, 69.7 TRIS packets and ~11 continued ones a frame)
 *                        that is ~16,200 of the frame's 28,711 FIFO words, ~0.12M clocks,
 *                        against ~0.03M if they could be spread (1.64 clocks a word): ~0.1M a
 *                        frame. TRIS's 3 are inherent. A start's could be 1 or 2 by draining
 *                        two records a vertex once two are pending (k = 4: 2, k >= 5: 1;
 *                        ~0.03-0.04M a frame), at the price of a second copy of each fast VTX
 *                        (~1 KB a layout on the P54C's 8 KB code cache) - an open decision
 *                        until .243 times these bodies (README, step C).
 *                        tests/python/test_minigl_x87_emit.py pins this schedule: in every
 *                        traced call no store run but the last is longer than 2, and the last
 *                        is at most these records.
 * So inside a packet a vertex costs about 3.4 (layout 7) and 3.0 (layout 9) times the time
 * its words take on the bus back to back (52.9 and 68.0 clocks): these bodies are bound by
 * their x87 work, not by the FIFO - but for the flush at a packet's end, above, which waits
 * on the bus word for word. The C body was not estimated.
 */

#include "mgl_pkt.h"

        .file   "emit_x87.S"
        .arch   i586            /* the P54C: no CMOV, no long NOP in the padding */
        .text

/* ---- the prepared state and the frame -------------------------------------------------- */
/* the per-state block, emit_pkt.c's mgl_pkt_prep (mgl_pkt.h: MglPktPrep, made by
   pk_prep_build when the transform, a texture scale, the TMU map or the layout changed),
   addressed by name */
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
#define P_K15    _mgl_pkt_prep+MGL_PREP_K15
#define P_K23    _mgl_pkt_prep+MGL_PREP_K23
#define P_ONE    _mgl_pkt_prep+MGL_PREP_ONE
#define P_WLOB   _mgl_pkt_prep+MGL_PREP_WLOB
#define P_WHIB   _mgl_pkt_prep+MGL_PREP_WHIB
#define P_LIM0   _mgl_pkt_prep+MGL_PREP_LIM0
#define P_LIM1   _mgl_pkt_prep+MGL_PREP_LIM1
#define P_AMASK  _mgl_pkt_prep+MGL_PREP_AMASK
#define P_ABITS  _mgl_pkt_prep+MGL_PREP_ABITS
#define P_FLAGS  _mgl_pkt_prep+MGL_PREP_FLAGS
#define P_WORDS  _mgl_pkt_prep+MGL_PREP_WORDS

/* the frame (ESP-relative, below the four saved registers): this call's own state and the
   vertices' scratch */
#define F_CWF    0      /* cw_f, cz_f */
#define F_CZF    4
#define F_T0     8      /* the side planes, stored: sign = outcode */
#define F_T1     12
#define F_T2     16
#define F_T3     20
#define F_TZN    24     /* the depth planes (0 when there are none) */
#define F_TZF    28
#define F_SR     32     /* the colour sums */
#define F_SG     36
#define F_SB     40
#define F_SA     44
#define F_AREA   48     /* the cull's signed area */
#define F_OOZ    52
#define F_REJ1   56     /* sign set: an outcode or a W test */
#define F_S1X    60     /* layout 7 with TMU 1 checked: its s and t */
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
#define F_POS    144
#define F_SINK   148    /* 36 bytes */
#define F_STAGE  184    /* 15 records of up to 9 words */
#define FRAME    724
#define ARG_R    (FRAME + 20)
#define ARG_DST  (FRAME + 24)
#define ARG_KMAX (FRAME + 28)

#define FL_ORTHO MGL_PREP_FL_ORTHO
#define FL_ZPL   MGL_PREP_FL_ZPL
#define FL_ZFAR  MGL_PREP_FL_ZFAR
#define FL_ZNEG  MGL_PREP_FL_ZNEG
#define FL_HAVE1 MGL_PREP_FL_HAVE1     /* layout 7, and TMU 1's s and t are checked (R8) */

/* one word of the record being drained: ESI the record, EDI its place in the FIFO */
.macro DR w, reg
        movl    4*\w(%esi), \reg
        movl    \reg, 4*\w(%edi)
.endm

/* one record copied inside the stage area (a culled strip or fan start moving up) */
.macro COPYREC n, from, to
    .irp w, 0,1,2,3,4,5,6,7,8
    .if \w < \n
        movl    \from+4*\w(%esp), %ecx
        movl    %ecx, \to+4*\w(%esp)
    .endif
    .endr
.endm

/* emit_api.c's cull test on the x, y at 0 and 4 of U, V, C (GL's order):
 * area = (U.x - V.x)(V.y - C.y) - (V.x - C.x)(U.y - V.y), one float; kept when its bits are
 * not +-0 and (bits ^ cullmask) is negative. Every operation rounds as gcc's pk_keep does:
 * the differences and products in registers, the area stored once */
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
 * VTX - one vertex: slot EBX into the stage record EBP, draining one accepted record (or the
 * sink) on the way. Returns through F_RET with EBX and EBP unchanged and the x87 stack empty;
 * a vertex that cannot be sent jumps to the layout's STOP exit instead (its drain is
 * complete by then). SLOW = 1 adds ORTHO's rows, the depth planes and layout 7's TMU 1
 * check; the batch picks SLOW = 0 when it needs none of them (Quake II's 3D view).
 */
.macro VTX n, lay, slow, id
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
        DR      0, %eax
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
        fxch    %st(1)
        faddp   %st, %st(3)             /* zx + zy */
        faddp   %st, %st(1)             /* wx + wy */
        flds    MGL_SLOTO_Z(%ebx)
        fmuls   P_M+40
        flds    MGL_SLOTO_Z(%ebx)
        fmuls   P_M+44            /* [wz zz w z] */
        fxch    %st(1)
        faddp   %st, %st(3)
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
        DR      1, %eax                 /* in FMUL's second clock */
        flds    MGL_SLOTO_Y(%ebx)
        fmuls   P_M+20            /* [yy xy yx xx cw] */
        fxch    %st(1)
        faddp   %st, %st(3)
        faddp   %st, %st(1)             /* [y x cw] */
        flds    MGL_SLOTO_Z(%ebx)
        fmuls   P_M+32
        flds    MGL_SLOTO_Z(%ebx)
        fmuls   P_M+36
        fxch    %st(1)
        faddp   %st, %st(3)
        faddp   %st, %st(1)             /* [y x cw] */
        fxch    %st(1)
        fadds   P_M+48            /* cx */
        fxch    %st(1)
        fadds   P_M+52            /* [cy cx cw] */
        DR      2, %eax
        /* the side planes' products: xlo cw, xhi cw, ylo cw, yhi cw */
        fld     %st(2)
        fmuls   P_XLO
        fld     %st(3)
        fmuls   P_XHI             /* [p1 p0 cy cx cw] */
        DR      3, %eax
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
        /* the colour sums fill the planes' latency: f + 2^15 (r, g, a), f + 2^23 (b) */
        flds    MGL_SLOTO_R(%ebx)
        fadds   P_K15
        fxch    %st(3)                  /* [X0 Y1 X1 rs Y0 cy cx cw] */
        fstps   F_T0(%esp)
        fxch    %st(1)
        fstps   F_T1(%esp)
        fxch    %st(1)                  /* [rs Y1 Y0 cy cx cw] */
        fstps   F_SR(%esp)
        flds    MGL_SLOTO_G(%ebx)
        fadds   P_K15
        fxch    %st(2)                  /* [Y0 Y1 gs cy cx cw] */
        fstps   F_T2(%esp)
        fstps   F_T3(%esp)              /* [gs cy cx cw] */
        flds    MGL_SLOTO_B(%ebx)
        fadds   P_K23
        fxch    %st(1)
        fstps   F_SG(%esp)              /* [bs cy cx cw] */
        flds    MGL_SLOTO_A(%ebx)
        fadds   P_K15
        fxch    %st(1)
        fstps   F_SB(%esp)              /* [as cy cx cw] */
    .if \n == 9
        movl    P_OFF1, %edx      /* while the alpha sum completes */
    .endif
        fstps   F_SA(%esp)
        fstp    %st(2)                  /* cw goes: [cx cy] */
    .if \slow
        testb   $FL_ZPL, P_FLAGS
        jnz     .Lv_\id\()_zpl
.Lv_\id\()_zr:
    .endif
        /* the texture products (s_u ts_u), (t_u ts_u) of the units the TMUs draw */
        flds    (%ebx,%ecx)
        fmuls   P_TS0S
        flds    4(%ebx,%ecx)
        fmuls   P_TS0T            /* [t0 s0 cx cy] */
    .if \n == 9
        flds    (%ebx,%edx)
        fmuls   P_TS1S
        flds    4(%ebx,%edx)
        fmuls   P_TS1T            /* [t1 s1 t0 s0 cx cy] */
    .endif
        flds    P_ONE
        fdivs   F_CWF(%esp)             /* oow = 1 / cw_f: 19 clocks of integer work follow */
        DR      4, %eax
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
        /* the colour: a channel whose bits, unsigned, are above 255.0f's - a negative value,
           -0.0, a NaN, an infinity or more than 255 - takes 0 (sign set) or 255; 0.0 and
           255.0 themselves pack right through the sums (2^15 + 255 = 0x4700FF00, 2^23 + 255 =
           0x4B0000FF), so the common full-intensity channel stays on this path (WP8 review) */
        movl    MGL_SLOTO_R(%ebx), %eax
        movl    MGL_SLOTO_G(%ebx), %ecx
        cmpl    $0x437F0001, %eax
        jae     .Lv_\id\()_cr
.Lv_\id\()_crr:
        cmpl    $0x437F0001, %ecx
        jae     .Lv_\id\()_cg
.Lv_\id\()_cgr:
        movl    MGL_SLOTO_B(%ebx), %eax
        movl    MGL_SLOTO_A(%ebx), %ecx
        cmpl    $0x437F0001, %eax
        jae     .Lv_\id\()_cb
.Lv_\id\()_cbr:
        cmpl    $0x437F0001, %ecx
        jae     .Lv_\id\()_ca
.Lv_\id\()_car:
        DR      5, %edx
        movb    F_SA+1(%esp), %ah       /* A << 24 | R << 16 | G << 8 | B */
        movb    F_SR+1(%esp), %al
        shll    $16, %eax
        movb    F_SG+1(%esp), %ah
        movb    F_SB(%esp), %al
        movl    MGL_SLOTO_A(%ebx), %ecx
        andl    P_AMASK, %eax
        andl    P_ABITS, %ecx
        orl     %ecx, %eax
        movl    %eax, 8(%ebp)           /* C */
        /* the products by oow */
    .if \n == 9
        fmul    %st, %st(5)             /* x */
        fmul    %st, %st(6)             /* y */
        DR      6, %eax
        fmul    %st, %st(4)             /* s0 */
        fmul    %st, %st(3)             /* t0 */
        DR      7, %eax
        fmul    %st, %st(2)             /* s1 */
        fmul    %st, %st(1)             /* t1 */
        flds    F_CZF(%esp)
        fmul    %st(1), %st             /* ooz = cz_f oow */
        fxch    %st(1)                  /* [oow ooz t1 s1 t0 s0 x y] */
        fstps   16(%ebp)                /* Wb */
        fxch    %st(5)
        fstps   0(%ebp)                 /* X */
        fxch    %st(5)
        fstps   4(%ebp)                 /* Y   [s1 t0 s0 ooz t1] */
        DR      8, %eax
        fxch    %st(2)
        fstps   20(%ebp)                /* S0 */
        fstps   24(%ebp)                /* T0 */
        fstps   28(%ebp)                /* S1 */
        fstps   F_OOZ(%esp)
        fstps   32(%ebp)                /* T1 */
    .else
        fmul    %st, %st(3)             /* x */
        fmul    %st, %st(4)             /* y */
        DR      6, %eax
        fmul    %st, %st(2)             /* s0 */
        fmul    %st, %st(1)             /* t0   [oow t0 s0 x y] */
      .if \slow
        testb   $FL_HAVE1, P_FLAGS
        jnz     .Lv_\id\()_h1
.Lv_\id\()_h1r:
      .endif
        flds    F_CZF(%esp)
        fmul    %st(1), %st             /* ooz */
        fxch    %st(1)
        fstps   16(%ebp)                /* Wb */
        fxch    %st(3)
        fstps   0(%ebp)                 /* X */
        fxch    %st(3)
        fstps   4(%ebp)                 /* Y   [s0 ooz t0] */
        fstps   20(%ebp)                /* S0 */
        fstps   F_OOZ(%esp)
        fstps   24(%ebp)                /* T0 */
    .endif
        /* ooz clamped to [0.5f, 65534.5f] as an integer, then the tests of the words */
        movl    F_OOZ(%esp), %eax
        movl    0(%ebp), %ecx
        cmpl    $0x3F000000, %eax
        jl      .Lv_\id\()_zlo
        cmpl    $0x477FFE80, %eax
        jg      .Lv_\id\()_zhi
.Lv_\id\()_zst:
        movl    %eax, 12(%ebp)          /* Z */
        movl    4(%ebp), %edx
        andl    $0x7FFFFFFF, %ecx
        andl    $0x7FFFFFFF, %edx
        cmpl    $MGL_PKT_XY_LIM, %ecx
        jae     .Lstop_\lay
        cmpl    $MGL_PKT_XY_LIM, %edx
        jae     .Lstop_\lay
        movl    16(%ebp), %eax
        movl    20(%ebp), %ecx
        decl    %eax
        andl    $0x7FFFFFFF, %ecx
        cmpl    $0x7F7FFFFF, %eax       /* oow: 0 < oow, finite */
        jae     .Lstop_\lay
        cmpl    P_LIM0, %ecx
        ja      .Lstop_\lay
        movl    24(%ebp), %edx
        andl    $0x7FFFFFFF, %edx
        cmpl    P_LIM0, %edx
        ja      .Lstop_\lay
    .if \n == 9
        movl    28(%ebp), %ecx
        movl    32(%ebp), %edx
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

        /* ---- VTX's cold paths ---- */
.Lv_\id\()_sink:
        leal    F_SINK(%esp), %esi
        movl    %esi, %edi
        jmp     .Lv_\id\()_dr
.Lv_\id\()_cr:                          /* eax = r's bits: 0 when the sign is set, else 255 */
        movb    $0xFF, F_SR+1(%esp)
        testl   %eax, %eax
        jns     .Lv_\id\()_crr
        movb    $0, F_SR+1(%esp)
        jmp     .Lv_\id\()_crr
.Lv_\id\()_cg:
        movb    $0xFF, F_SG+1(%esp)
        testl   %ecx, %ecx
        jns     .Lv_\id\()_cgr
        movb    $0, F_SG+1(%esp)
        jmp     .Lv_\id\()_cgr
.Lv_\id\()_cb:
        movb    $0xFF, F_SB(%esp)
        testl   %eax, %eax
        jns     .Lv_\id\()_cbr
        movb    $0, F_SB(%esp)
        jmp     .Lv_\id\()_cbr
.Lv_\id\()_ca:
        movb    $0xFF, F_SA+1(%esp)
        testl   %ecx, %ecx
        jns     .Lv_\id\()_car
        movb    $0, F_SA+1(%esp)
        jmp     .Lv_\id\()_car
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
      .if \n == 7
.Lv_\id\()_h1:                          /* layout 7 with TMU 1 checked: its s and t (R8 only) */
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
 * BODY - one layout's body: the setup (the contract checked, the transform's constants on the
 * stack), the independent triangles, the strips and fans, the exits.
 */
.macro BODY n
        .globl  _mgl_pkt_x87_\n
        .def    _mgl_pkt_x87_\n; .scl 2; .type 32; .endef
        .p2align 4
_mgl_pkt_x87_\n:
        pushl   %ebp
        pushl   %ebx
        pushl   %esi
        pushl   %edi
        subl    $FRAME, %esp
        movl    ARG_R(%esp), %ebp
        /* ---- the contract: this call's fields. The run's state - its sources, its colour
           word, its TMU map, the transform - was checked and derived when emit_pkt.c made
           the prepared block (pk_prep_build); words 0 there, or another layout's, is a
           state outside the contract ---- */
        movl    ARG_KMAX(%esp), %eax
        leal    -1(%eax), %ecx
        cmpl    $MGL_PKT_KMAX - 1, %ecx
        ja      .Lbad_\n
        movl    %eax, F_KMAX(%esp)
        cmpl    $\n, P_WORDS
        jne     .Lbad_\n
        cmpl    $\n, MGL_PKTRUN_WORDS(%ebp)
        jne     .Lbad_\n
        cmpl    $MGL_PKT_FLAT_NONE, MGL_PKTRUN_FLAT(%ebp)
        jne     .Lbad_\n
        movl    MGL_PKTRUN_FORM(%ebp), %eax
        cmpl    $MGL_PKT_FAN, %eax
        ja      .Lbad_\n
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
        jl      .Lbad_\n
2:      movl    MGL_PKTRUN_N(%ebp), %ecx
        movl    MGL_PKTRUN_TRI(%ebp), %edx
        testl   %ecx, %ecx
        js      .Lbad_\n
        testl   %edx, %edx
        js      .Lbad_\n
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
        movl    $.Lv_\n\()f, %eax
        testl   $FL_ORTHO | FL_ZPL | FL_HAVE1, %ecx
        je      19f
        movl    $.Lv_\n\()s, %eax
        testl   $FL_ORTHO, %ecx
        je      19f
        movl    $0x3F800000, F_CWF(%esp)        /* ORTHO: no W rows, w' = 1 */
19:     movl    %eax, F_VTX(%esp)
        cmpl    $MGL_PKT_TRIS, MGL_PKTRUN_FORM(%ebp)
        jne     .Lr_\n

        /* ---- TRIS: whole triangles while k + 3 <= kmax ---- */
        movl    $.Lt_\n\()_ret, F_RET(%esp)
.Lt_\n\()_top:
        movl    F_TRI(%esp), %eax
        movl    F_K(%esp), %ecx
        cmpl    F_NTRI(%esp), %eax
        jge     .Lend_\n
        addl    $3, %ecx
        cmpl    F_KMAX(%esp), %ecx
        jg      .Lfull_\n
        leal    (%eax,%eax,8), %ebx
        movl    F_KEND(%esp), %ebp      /* stage[K], [K + 1], [K + 2] */
        shll    $4, %ebx                /* 3 tri slots of 48 bytes */
        movl    $3, F_POS(%esp)
        addl    F_S(%esp), %ebx
        jmp     *F_VTX(%esp)
.Lt_\n\()_ret:
        addl    $48, %ebx
        addl    $4*\n, %ebp
        decl    F_POS(%esp)
        jz      .Lt_\n\()_tri
        jmp     *F_VTX(%esp)
.Lt_\n\()_tri:                          /* the three vertices can be sent */
        incl    F_TRI(%esp)
        cmpl    $0, F_SWCULL(%esp)
        jne     .Lt_\n\()_cull
.Lt_\n\()_keep:
        addl    $3, F_K(%esp)
        addl    $3*4*\n, F_KEND(%esp)
        jmp     .Lt_\n\()_top
.Lt_\n\()_cull:
        movl    F_KEND(%esp), %esi
        leal    4*\n(%esi), %edi
        leal    2*4*\n(%esi), %edx
        CULL    %esi, %edi, %edx, .Lt_\n\()_keep, .Lt_\n\()_culled
.Lt_\n\()_culled:
        incl    F_CULLED(%esp)
        jmp     .Lt_\n\()_top

        /* ---- STRIP and FAN ---- */
.Lr_\n:
        cmpl    $0, MGL_PKTRUN_CONT(%ebp)
        jne     .Lr_\n\()_resume
.Lr_\n\()_start:                        /* a new strip or fan: (a, t + 1, t + 2) */
        movl    F_TRI(%esp), %eax
        cmpl    F_NTRI(%esp), %eax
        jge     .Lend_\n
        movl    F_PMASK(%esp), %ecx
        negl    %ecx
        andl    %eax, %ecx              /* a = t for a strip, 0 for a fan */
        leal    (%ecx,%ecx,2), %ebx
        shll    $4, %ebx
        addl    F_S(%esp), %ebx
        leal    F_STAGE(%esp), %ebp
        movl    $.Lr_\n\()_sa, F_RET(%esp)
        jmp     *F_VTX(%esp)
.Lr_\n\()_sa:
        movl    F_TRI(%esp), %eax
        leal    3(%eax,%eax,2), %ebx    /* t + 1 */
        shll    $4, %ebx
        addl    F_S(%esp), %ebx
        leal    F_STAGE+4*\n(%esp), %ebp
        movl    $.Lr_\n\()_sb, F_RET(%esp)
        jmp     *F_VTX(%esp)
.Lr_\n\()_sb:
        addl    $48, %ebx               /* t + 2 */
        addl    $4*\n, %ebp
        movl    $.Lr_\n\()_sc, F_RET(%esp)
        jmp     *F_VTX(%esp)
.Lr_\n\()_sc:                           /* the start triangle's three vertices can be sent */
        cmpl    $0, F_SWCULL(%esp)
        je      .Lr_\n\()_skeep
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
        CULL    %esi, %edi, %edx, .Lr_\n\()_skeep, .Lr_\n\()_sculled
.Lr_\n\()_sculled:                      /* culled: the next triangle starts instead */
        incl    F_CULLED(%esp)
        movl    F_TRI(%esp), %eax
        incl    %eax
        movl    %eax, F_TRI(%esp)
        cmpl    F_NTRI(%esp), %eax
        jge     .Lend_\n
        cmpl    $0, F_PMASK(%esp)
        je      20f
        COPYREC \n, F_STAGE+4*\n, F_STAGE               /* a strip: t + 1 becomes a */
20:     COPYREC \n, F_STAGE+2*4*\n, F_STAGE+4*\n        /* t + 2 becomes t + 1 */
        leal    6(%eax,%eax,2), %ebx                    /* the new t + 2 */
        shll    $4, %ebx
        addl    F_S(%esp), %ebx
        leal    F_STAGE+2*4*\n(%esp), %ebp
        movl    $.Lr_\n\()_sc, F_RET(%esp)
        jmp     *F_VTX(%esp)
.Lr_\n\()_skeep:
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
        jmp     .Lr_\n\()_cont
.Lr_\n\()_resume:                       /* a continued one: A and B from the last packet */
        movl    MGL_PKTRUN_AX(%ebp), %eax
        movl    MGL_PKTRUN_AY(%ebp), %ecx
        movl    %eax, F_AX(%esp)
        movl    %ecx, F_AY(%esp)
        movl    MGL_PKTRUN_BX(%ebp), %eax
        movl    MGL_PKTRUN_BY(%ebp), %ecx
        movl    %eax, F_BX(%esp)
        movl    %ecx, F_BY(%esp)
.Lr_\n\()_cont:                         /* one vertex a triangle */
        movl    $.Lr_\n\()_cret, F_RET(%esp)
.Lr_\n\()_ctop:
        movl    F_TRI(%esp), %eax
        movl    F_K(%esp), %ecx
        cmpl    F_NTRI(%esp), %eax
        jge     .Lend_\n
        cmpl    F_KMAX(%esp), %ecx
        jge     .Lfull_\n
        leal    6(%eax,%eax,2), %ebx    /* t + 2 */
        shll    $4, %ebx
        movl    F_KEND(%esp), %ebp
        addl    F_S(%esp), %ebx
        jmp     *F_VTX(%esp)
.Lr_\n\()_cret:
        cmpl    $0, F_SWCULL(%esp)
        je      .Lr_\n\()_ckeep
        movl    F_TRI(%esp), %eax
        xorl    F_ODD(%esp), %eax
        andl    F_PMASK(%esp), %eax
        negl    %eax
        andl    $8, %eax
        leal    F_AX(%esp,%eax), %esi   /* (A, B, C), or (B, A, C) for an odd strip triangle */
        leal    F_BX(%esp), %edi
        subl    %eax, %edi
        CULL    %esi, %edi, %ebp, .Lr_\n\()_ckeep, .Lr_\n\()_cculled
.Lr_\n\()_cculled:                      /* a culled triangle ends the strip or fan */
        incl    F_CULLED(%esp)
        incl    F_TRI(%esp)
        jmp     .Lnext_\n
.Lr_\n\()_ckeep:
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
        jmp     .Lr_\n\()_ctop

        /* ---- the exits: the cursor, then the records not drained yet, back to back ---- */
.Lfull_\n:
        movl    $MGL_PKT_FULL, %edx
        jmp     .Lexit_\n
.Lend_\n:
        movl    $MGL_PKT_END, %edx
        jmp     .Lexit_\n
.Lnext_\n:
        movl    $MGL_PKT_NEXT, %edx
        jmp     .Lexit_\n
.Lstop_\n:
        movl    $MGL_PKT_STOP, %edx
.Lexit_\n:
        movl    ARG_R(%esp), %ebp
        movl    F_TRI(%esp), %eax
        movl    F_CULLED(%esp), %ecx
        movl    %edx, MGL_PKTRUN_STOP(%ebp)
        movl    %eax, MGL_PKTRUN_TRI(%ebp)
        movl    %ecx, MGL_PKTRUN_CULLED(%ebp)
        cmpl    $MGL_PKT_TRIS, MGL_PKTRUN_FORM(%ebp)
        je      .Lflush_\n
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
.Lflush_\n:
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
.Lret_\n:
        addl    $FRAME, %esp
        popl    %edi
        popl    %esi
        popl    %ebx
        popl    %ebp
        ret
.Lbad_\n:                               /* outside the contract: STOP, nothing written */
        movl    $MGL_PKT_STOP, MGL_PKTRUN_STOP(%ebp)
        xorl    %eax, %eax
        jmp     .Lret_\n

        /* the two VTX of this layout: without and with the rarer cases */
        .p2align 4
        VTX     \n, \n, 0, \n\()f
        .p2align 4
        VTX     \n, \n, 1, \n\()s
.endm

        BODY    7
        BODY    9
