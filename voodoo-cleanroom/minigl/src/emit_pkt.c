/* SPDX-License-Identifier: MIT */
/*
 * emit_pkt.c - step C: mglx writes its own packet 3 triangles into Glide's command FIFO
 * (plan sections 3.3 and 9.1, work package WP8). Part of mglx (voodoo-cleanroom/minigl),
 * MIT licence: see ../README.md.
 *
 * Written from the Voodoo 2 spec (11.3.6 packet type 3, 5.69 sSetupMode, 5.71 sARGB,
 * 5.72-5.81 the setup vertex registers), mgl_transport.h (the transport, ABI 1) and plan
 * section 9.1. The packed colour's rounding and the alpha byte were measured by running the
 * fork's packet oracle (fork_pktref, a host build of the fork's Glide 2) as a black box.
 *
 * ---- What it does --------------------------------------------------------------------
 * mgl_pkt_attach (after every grSstWinOpen) looks the transport up with
 * GetProcAddress(GetModuleHandleA("glide2x.dll"), "_fxV2XGetTransport@4") and logs which
 * step draws: C when the export answered, otherwise B and why. mgl_pkt_sync (the end of every
 * mgl_validate) records Glide's state serial and works out the vertex layout from Glide's
 * paramMask, cullStripHdr and vertexBytes. mgl_emit_pkt (vtx.c's flush, before steps A/B)
 * writes the batch as packets and returns how far it got; vtx.c sends the rest through step B.
 *
 * ---- The never-abandon contract (plan section 9.1) ------------------------------------
 * The chip's hole counting (spec 11.3.1.2) releases a packet only when every dword up to the
 * header is written, which is why the header goes LAST - and why a packet with any vertex word
 * written can never be taken back. So:
 *  - 0 is returned only when nothing at all was written (*fifoPtr unchanged). Everything that
 *    refuses a whole packet is checked before its first store: the transport present, no LFB
 *    lock, the state serial unchanged since mgl_validate, Glide's layout the one checked, the
 *    TMUs the layout reads drawn by a unit, room for the whole packet after makeRoom (and
 *    *fifoPtr re-read after it, since it may wrap).
 *  - A vertex's own tests run before its first word is stored. A vertex that fails ends the
 *    packet in front of it; nothing is stored past the words the header counts.
 *  - A packet with k > 0 vertices is closed with a header counting exactly k, then *fifoPtr
 *    and *fifoRoom are committed - once per packet.
 *  - Glide is never called while a packet is open: makeRoom only between packets, forget()
 *    once at the end when V2TC is live (FXV2X_FLAG_V2TC) and a packet was written, before
 *    vtx.c's steps A/B can call grDraw*.
 *  - MGLX_VALIDATE=1: each packet is built in a ring copy (reads of the CMDFIFO are undefined,
 *    spec 11.2), re-parsed against the layout, and copied to the FIFO only when it is right,
 *    header last. A wrong packet is never written: "!!!" lines, mgl_unsupported (MGLX_STRICT
 *    ends the process), step C off until the next attach, and the batch goes on through step
 *    B from that packet's first triangle.
 *  - MGLX_HDRFIRST=1 (an EMULATOR only - never silicon): each packet is built whole in the
 *    ring copy too, then stored header FIRST and its words after it in address order. 86Box's
 *    Voodoo 2 (and, by the WP8 review's reading, MAME's) executes CMDFIFO words in the order
 *    they arrive - it has no hole counting - so the header-last order hands its FIFO thread
 *    the header slot's stale word (0, a NOP, on the first lap; later a vertex's X). With the
 *    switch the VM proves the packets' CONTENTS; the store order silicon gets (header last,
 *    including a packet at fifoStart right after a makeRoom wrap) is proven on silicon only:
 *    until observed: Q25 (plan 6.4, R5).
 *
 * ---- What mgl_emit_pkt returns (vtx.c's vtx_resume reads it) --------------------------
 * The vertices of the batch whose triangles are done, sent or culled: 3t after t independent
 * triangles, 4q after q quads, t + 2 after t strip or fan triangles (0 when t is 0). A batch
 * done entirely returns n. Culled triangles count as done (mgl_stats.culled), as in step B,
 * so a batch whose first triangles are culled can return non-zero with no packet written.
 * mgl_stats.pkt_refused counts the calls that wrote no packet (mgl.h).
 *
 * ---- Which primitives, and what steps A/B would have done -----------------------------
 * GL_TRIANGLES: independent triangles (BDDBDD), whole triangles; a culled one is skipped.
 * GL_TRIANGLE_STRIP and GL_QUAD_STRIP: strips, with GL's alternating winding for the cull
 * test; a packet that starts on an odd triangle flips the cull sign (mgl_pkt3_hdr_start), and
 * its continuations keep that sign (until observed: Q3, Q21). GL_TRIANGLE_FAN and GL_POLYGON:
 * fans around vertex 0, which every start sends again. GL_QUADS: one fan packet a quad.
 * With mglx culling (MGLX_CULL=sw, GL_CULL_FACE on) a culled triangle ends the strip or fan
 * and the next kept one starts a new packet - the triangles step B's runs draw. A vertex that
 * cannot be sent (an outcode, a W test, R8) ends step C at the primitive boundary before it:
 * an independent triangle or quad is never split, a strip or fan stops before the triangle
 * that vertex completes. A GL_POLYGON stopped there leaves step B the rest as a polygon, which
 * its clipper clips as one (plan section 4.8; until observed: Q13).
 * Flat shading: when every vertex of the batch has one colour it changes nothing. Otherwise
 * independent triangles take vertex 3t+2's colour, quads 4q+3's, a polygon vertex 0's (as
 * emit_api.c), and a strip or fan is refused whole: its triangles share vertices, so no packet
 * can give each one its provoking vertex's colour.
 *
 * ---- The vertex words (spec 11.3.6) --------------------------------------------------
 * X, Y, then the colour, Z, Wb, W0, S0 T0, W1, S1 T1, each only when Glide's paramMask names
 * it. Every word is a float of the GrVertex mgl_xform makes - the fields Glide reads for the
 * same parameter in step B - except the colour, which is the slot's (or the provoking slot's
 * under flat shading):
 *   X, Y       GrVertex x, y, bit for bit (until observed: Q12 - whether 3dfx's Glide snaps)
 *   colour     packed (paramMask bit 28 with RGB): one dword A<<24 | R<<16 | G<<8 | B (spec
 *              5.71). R, G and A are the integer part of the value rounded to 1/256, B the
 *              value rounded to the nearest integer, ties to even; each clamped to 0..255
 *              first; A is 0 when the mask has no alpha. That is what the fork's Glide C path
 *              writes, measured with its packet oracle: (0.5, 1.5, 2.5, 3.5) packs to
 *              0x03000102 (until observed: Q11 - what 3dfx's own Glide writes). Unpacked:
 *              the slot's r, g, b, a floats (0..255), bit for bit.
 *   Z          ooz (until observed: Q1)
 *   Wb, W0, W1 oow, tmuvtx[0].oow, tmuvtx[1].oow
 *   S0 T0      tmuvtx[0].sow, .tow;  S1 T1: tmuvtx[1].sow, .tow
 * A vertex is sent only when: no outcode; 0 < oow, finite; |x| and |y| below 2048; 0 <= ooz
 * <= 65535; and on each TMU a unit draws through, |s/w| and |t/w| at most 7680 (emit_api.c's
 * R8 limit: steps A/B shift such a primitive by whole repeats).
 *
 * ---- THE BODY CONTRACT (what an asm body in emit_x87.S must do) -----------------------
 * mgl_emit_pkt owns the packet; a BODY fills one packet's vertex words. The C body
 * (pk_body_c) handles every layout and form; emit_x87.S, when built (the Makefile then
 * compiles this file with MGL_EMIT_X87=1), adds bodies for two layouts, chosen per batch by
 * pk_choose unless MGLX_EMIT=c:
 *     mgl_pkt_x87_7   X Y C Z Wb S0 T0           (layout id MGL_PKT_ASM_7)
 *     mgl_pkt_x87_9   X Y C Z Wb S0 T0 S1 T1     (layout id MGL_PKT_ASM_9)
 * where C, r->src[2], is MGL_PKT_SRC_ARGB (packed, with alpha), MGL_PKT_SRC_PRGB (packed,
 * alpha byte 0) or MGL_PKT_SRC_A (the alpha float). Forms TRIS, STRIP and FAN only, and
 * r->flat is always MGL_PKT_FLAT_NONE: quads and flat batches go to the C body.
 * emit_x87u.S (plan F7, MGL_EMIT_X87U=1 when built) adds three more under the same contract,
 * chosen only under MGLX_EMIT=asmu: mgl_pkt_x87_10 (X Y R G B A Z Wb S0 T0, the colour floats
 * copied as bits; MGL_PKT_ASM_10) and mgl_pkt_x87_a7 / _a9 (the 7- and 9-word layouts when C
 * is MGL_PKT_SRC_A, without the colour packing emit_x87.S masks away).
 *   int body(MglPktRun *r, FxU32 *dst, int kmax);   cdecl (symbols _mgl_pkt_x87_7, _9)
 * Entry. Called inside mgl_flush: x87 precision PC24, round to nearest, all six exceptions
 * masked (vtx.c: a body may divide by a w the vertex's tests then reject - emit_x87.S does,
 * where xform.c divides only after them), the register stack empty on entry and on return; EBX
 * ESI EDI EBP preserved; DF clear. A body calls nothing (no Glide, no Win32, no log), never
 * loads or stores the control word, never reads the FIFO, and writes no field of *r but the
 * cursor below. r->win is NULL: the body transforms each slot itself, and must get mgl_xform's
 * bits exactly (xform.c: the same operations in the same order at the caller's precision, the
 * same outcodes, the same ooz clamp, tmuvtx[xf->tmu[u]] for each unit u that draws). Inputs
 * fixed for the batch: r->xf, r->s[0 .. r->n), r->form, r->words, r->src, r->swcull,
 * r->cullmask, r->r8lim, r->r8tmus, r->odd, and mgl_pkt_prep (mgl_pkt.h: what r->xf, r->words,
 * r->src, r->r8lim and r->r8tmus give, prepared by pk_prep_for before the batch's first call -
 * the asm reads those through it, the C body from r; its words 0 means the asm STOPs at once).
 * dst is the packet's first vertex word (the header slot dst[-1] is written by the caller
 * afterwards); room for exactly kmax vertices (1..15; a multiple of 3 for TRIS) is reserved,
 * and nothing may be stored at or beyond dst[kmax * r->words].
 * Per vertex, before its first word is stored, the tests above; a failing vertex ends the
 * packet in front of it with r->stop = MGL_PKT_STOP. The tests of a triangle's vertices come
 * before its cull test: a culled triangle with a vertex that cannot be sent stops step C too.
 * Per triangle with r->swcull, before the vertex that completes it is stored: with A, B, C in
 * GL's order
 *     area = (A.x - B.x) * (B.y - C.y) - (B.x - C.x) * (A.y - B.y)      (one float)
 * keeps it when (bits(area) & 0x7FFFFFFF) != 0 and (FxI32)(bits(area) ^ r->cullmask) < 0 -
 * emit_api.c's test, operands in that order. GL's order: strip triangle t is (t, t+1, t+2),
 * or (t+1, t, t+2) when (t ^ r->odd) & 1; fan triangle t is (0, t+1, t+2); independent
 * triangle t is (3t, 3t+1, 3t+2). The packet order of a strip or fan start is (t, t+1, t+2),
 * or (0, t+1, t+2), whatever the parity.
 *   TRIS   whole triangles while k + 3 <= kmax: the three vertices tested, the triangle
 *          culled (skipped, r->culled++) or its three vertices written.
 *   STRIP, FAN   r->cont == 0 (kmax is then at least 3): a new strip or fan. Culled
 *          triangles in front of the first kept one are skipped; that one's three vertices are
 *          written; r->run_odd = (t ^ r->odd) & 1 for a strip, 0 for a fan. Then, and with
 *          r->cont == 1 from the start (r->run_odd then left alone), one vertex per triangle:
 *          the vertex completing triangle r->tri is tested, the triangle culled or kept, the
 *          vertex written. A triangle culled after a vertex was written ends the packet: r->tri
 *          past it, r->cont = 0, r->stop = MGL_PKT_NEXT.
 * The packed colour, exactly: for each of R, G, B and A, with u the float's bits, u as an
 * FxI32 <= 0 gives 0 and u >= 0x437F0000 (255.0f; +inf and positive NaNs too) gives 255;
 * otherwise R, G and A are (bits(f + 32768.0f) >> 8) & 0xFF and B is bits(f + 8388608.0f)
 * & 0xFF, each sum rounded to single precision, to nearest (PC24 does that in the register).
 * The words of vertex j go to dst[j * N .. j * N + N) in r->src order (N = r->words).
 * On return: r->tri = the next triangle not yet sent or culled; r->culled += triangles
 * culled; r->cont = 1 only with MGL_PKT_FULL in a strip or fan; and then r->ax, r->ay, r->bx,
 * r->by hold the window x and y of the two vertices the next triangle reuses (strip: r->tri,
 * r->tri + 1; fan: 0, r->tri + 1), for the same body's next call in the same batch (one body
 * draws a whole batch). r->stop:
 *   MGL_PKT_FULL  kmax reached and triangles remain (the next packet continues a strip/fan);
 *   MGL_PKT_END   every triangle is sent or culled;
 *   MGL_PKT_NEXT  a culled triangle ended a strip or fan: the next packet starts a new one;
 *   MGL_PKT_STOP  the next vertex cannot be sent: step C ends here.
 * Return k, the vertices written: 0..kmax, a multiple of 3 for TRIS, 0 or at least 3 for a
 * start. Spread the stores between FP instructions; never batch a vertex's words at its end
 * (plan section 3.3: WP13 measured 1.64 clocks exposed per spread word, 7.56 back to back).
 * test_minigl_packet.c runs the C body against these rules; an asm body must match it word
 * for word and cursor for cursor.
 *
 * Nothing here converts a float to an integer with a C cast or touches the x87 control word.
 */
#ifdef _WIN32
#  define MGL_WIN32_GLUE
#endif
#include "mgl_pkt.h"

#ifndef _WIN32
/* the two Win32 names the attach uses, for the host test (which defines them) */
typedef void *HMODULE;
typedef void (*FARPROC)(void);
HMODULE GetModuleHandleA(const char *name);
FARPROC GetProcAddress(HMODULE module, const char *name);
#endif

#ifndef MGL_EMIT_X87
#define MGL_EMIT_X87 0          /* the Makefile sets 1 when src/emit_x87.S is built */
#endif

/* plan item F7: emit_x87u.S's bodies for the unpacked colour layouts - the 10-word X Y R G B
 * A Z Wb S0 T0, and the 7- and 9-word ones whose colour word is the alpha float (a7, a9:
 * emit_x87.S's bodies without the colour packing they mask away). OPT-IN: pk_choose takes
 * them only under MGLX_EMIT=asmu, which also lets a flat-shaded GL_TRIANGLES batch whose
 * every triangle has one colour (Quake II's particles) be written as a smooth one - the
 * same words. The default and MGLX_EMIT=asm are what they were. */
#ifndef MGL_EMIT_X87U
#define MGL_EMIT_X87U 0         /* the Makefile sets 1 when src/emit_x87u.S is built */
#endif
#if MGL_EMIT_X87U && !MGL_EMIT_X87
#error "emit_x87u.S reads emit_x87.S's prepared state: build both (MGL_EMIT_X87=1)"
#endif
#if MGL_EMIT_X87U
int mgl_pkt_x87_10(MglPktRun *r, FxU32 *dst, int kmax);    /* X Y R G B A Z Wb S0 T0 */
int mgl_pkt_x87_a7(MglPktRun *r, FxU32 *dst, int kmax);    /* X Y A Z Wb S0 T0 */
int mgl_pkt_x87_a9(MglPktRun *r, FxU32 *dst, int kmax);    /* X Y A Z Wb S0 T0 S1 T1 */
#endif

typedef union PkBits {
    float f;
    FxU32 u;
    FxI32 i;
} PkBits;

typedef FxU32 __attribute__((__may_alias__)) PkWord;
#define PK_BITS(x) (((const PkWord *)&(x))[0])

/* the layout Glide's state gives the vertices (mgl_pkt_sync) */
typedef struct PkLayout {
    int   known;                /* the values below were read since the attach */
    int   ok;                   /* 1: step C can write this layout */
    FxU32 serial;               /* *stateSerial when read */
    FxU32 pmask;                /* *paramMask */
    FxU32 hdr;                  /* *cullStripHdr */
    FxI32 vbytes;               /* *vertexBytes */
    int   words;                /* N */
    FxU8  src[MGL_PKT_MAXW];    /* the words' sources, in packet order */
    FxU32 tmus;                 /* bit t: a word of TMU t's (W0/S0/T0 for 0, W1/S1/T1 for 1) */
    int   asm_id;               /* MGL_PKT_ASM_7, _9 or _10 (run under asmu only), or 0 */
    const char *why;            /* !ok: the reason */
} PkLayout;

#define PK_EMIT_DEFAULT 0
#define PK_EMIT_C       1
#define PK_EMIT_ASM     2
#define PK_EMIT_ASMU    3       /* MGLX_EMIT=asmu: emit_x87u.S's bodies too (F7) */

static PkLayout pk_lay;
static int      pk_emit;                    /* MGLX_EMIT, read at each attach */
static MglWin   pk_win[MGL_VTX_SLOTS];      /* the C body's transformed batch */
static FxU32    pk_ring[1 + MGL_PKT3_NVERT_MAX * MGL_PKT_MAXW];  /* MGLX_VALIDATE's and
                                                                    MGLX_HDRFIRST's copy */

/* one-time log lines, per attach */
static int pk_said_layout, pk_said_serial, pk_said_room, pk_said_tmu, pk_said_r8;
static int pk_said_flat, pk_said_big, pk_said_vtx, pk_said_drift, pk_said_check;
static int pk_said_cull, pk_said_stale;

/* the asm bodies' per-state block (mgl_pkt.h): emit_x87.S reads it by name, so it lives
 * here whether or not the asm is built; pk_prep_for keeps it, and pk_pkey records what it
 * was made from */
MglPktPrep mgl_pkt_prep;
static struct {
    const MglCtx *c;
    FxU32 serial, words, src0, src1, src8, r8lim, r8tmus;
    FxU32 ts[4], tmu[2];
#if MGL_EMIT_X87U
    FxU32 src9;                 /* the 10-word layout's last source */
#endif
    int   valid;
} pk_pkey;

/* ---- the packed colour (see the top; until observed: Q11) ---------------------------- */

/* R, G and A: the integer part of f rounded to 1/256. 2^15 + f has 8 fraction bits */
static inline FxU32 pk_c256(float f)
{
    PkBits b, t;
    b.f = f;
    if (b.i <= 0)
        return 0;
    if (b.u >= 0x437F0000u)     /* 255 and above, +inf, NaN */
        return 255;
    t.f = b.f + 32768.0f;
    return (t.u >> 8) & 0xFFu;
}

/* B: f rounded to the nearest integer, ties to even. 2^23 + f has no fraction bits */
static inline FxU32 pk_c1(float f)
{
    PkBits b, t;
    b.f = f;
    if (b.i <= 0)
        return 0;
    if (b.u >= 0x437F0000u)
        return 255;
    t.f = b.f + 8388608.0f;
    return t.u & 0xFFu;
}

static inline FxU32 pk_argb(const MglSlot *cs, int alpha)
{
    FxU32 w = (pk_c256(cs->r) << 16) | (pk_c256(cs->g) << 8) | pk_c1(cs->b);
    if (alpha)
        w |= pk_c256(cs->a) << 24;
    return w;
}

/* ---- the layout ------------------------------------------------------------------------ */

#define PK_HDR_PMASK (0xFFFu << MGL_PKT3_PMASK_SHIFT | MGL_PKT3_PACKEDCOLOR)

/* Glide's three values -> the word sources; NULL when step C can write it, else why not */
static const char *pk_layout(PkLayout *L, FxU32 pm, FxU32 hdr, FxI32 vbytes)
{
    int n = 0;

    L->ok = 0;
    L->pmask = pm;
    L->hdr = hdr;
    L->vbytes = vbytes;
    L->words = 0;
    L->tmus = 0;
    L->asm_id = 0;
    if (pm & ~((0xFFu << MGL_PKT3_PMASK_SHIFT) | MGL_PKT3_PACKEDCOLOR))
        return "paramMask has bits outside 17:10 and 28";
    if ((hdr & 7u) != MGL_PKT3_TYPE)
        return "cullStripHdr is not a packet 3 header";
    if (hdr & 0x3F8u)
        return "cullStripHdr has command or vertex-count bits set";
    if ((hdr & PK_HDR_PMASK) != pm)
        return "cullStripHdr's parameter mask is not paramMask";
    if (hdr & 0xE0000000u)
        return "cullStripHdr asks for dummy words (bits 31:29)";
    if (hdr & 0x0C000000u)
        return "cullStripHdr sets sSetupMode bits 21:20, which the spec does not define";
    if (hdr & MGL_PKT3_FAN)
        return "cullStripHdr has the fan bit";
    if ((hdr & MGL_PKT3_CULL) && (hdr & MGL_PKT3_NOPINGPONG))
        return "culling with ping-pong off would cull every other strip triangle wrongly";
    L->src[n++] = MGL_PKT_SRC_X;
    L->src[n++] = MGL_PKT_SRC_Y;
    if (pm & MGL_PKT3_PACKEDCOLOR) {
        if (!(pm & MGL_PKT3_P_RGB))
            return "packed colour without RGB (Glide sends alpha alone as a float)";
        L->src[n++] = (pm & MGL_PKT3_P_A) ? MGL_PKT_SRC_ARGB : MGL_PKT_SRC_PRGB;
    } else {
        if (pm & MGL_PKT3_P_RGB) {
            L->src[n++] = MGL_PKT_SRC_R;
            L->src[n++] = MGL_PKT_SRC_G;
            L->src[n++] = MGL_PKT_SRC_B;
        }
        if (pm & MGL_PKT3_P_A)
            L->src[n++] = MGL_PKT_SRC_A;
    }
    if (pm & MGL_PKT3_P_Z)
        L->src[n++] = MGL_PKT_SRC_OOZ;              /* until observed: Q1 */
    if (pm & MGL_PKT3_P_WFBI)
        L->src[n++] = MGL_PKT_SRC_OOW;
    if (pm & MGL_PKT3_P_W0)
        L->src[n++] = MGL_PKT_SRC_OOW0;
    if (pm & MGL_PKT3_P_ST0) {
        L->src[n++] = MGL_PKT_SRC_SOW0;
        L->src[n++] = MGL_PKT_SRC_TOW0;
    }
    if (pm & MGL_PKT3_P_W1)
        L->src[n++] = MGL_PKT_SRC_OOW1;
    if (pm & MGL_PKT3_P_ST1) {
        L->src[n++] = MGL_PKT_SRC_SOW1;
        L->src[n++] = MGL_PKT_SRC_TOW1;
    }
    if (vbytes != 4 * n)
        return "vertexBytes is not 4 x the words paramMask names";
    L->words = n;
    if (pm & (MGL_PKT3_P_W0 | MGL_PKT3_P_ST0))
        L->tmus |= 1u;
    if (pm & (MGL_PKT3_P_W1 | MGL_PKT3_P_ST1))
        L->tmus |= 2u;
    if ((n == 7 || n == 9) && L->src[3] == MGL_PKT_SRC_OOZ && L->src[4] == MGL_PKT_SRC_OOW &&
        L->src[5] == MGL_PKT_SRC_SOW0 && L->src[6] == MGL_PKT_SRC_TOW0 &&
        (L->src[2] == MGL_PKT_SRC_ARGB || L->src[2] == MGL_PKT_SRC_PRGB ||
         L->src[2] == MGL_PKT_SRC_A) &&
        (n == 7 || (L->src[7] == MGL_PKT_SRC_SOW1 && L->src[8] == MGL_PKT_SRC_TOW1)))
        L->asm_id = n == 7 ? MGL_PKT_ASM_7 : MGL_PKT_ASM_9;
#if MGL_EMIT_X87U
    if (n == 10 && L->src[2] == MGL_PKT_SRC_R && L->src[3] == MGL_PKT_SRC_G &&
        L->src[4] == MGL_PKT_SRC_B && L->src[5] == MGL_PKT_SRC_A && L->src[6] == MGL_PKT_SRC_OOZ &&
        L->src[7] == MGL_PKT_SRC_OOW && L->src[8] == MGL_PKT_SRC_SOW0 &&
        L->src[9] == MGL_PKT_SRC_TOW0)
        L->asm_id = MGL_PKT_ASM_10;         /* emit_x87u.S, under MGLX_EMIT=asmu only */
#endif
    L->ok = 1;
    return 0;
}

/* ---- attach, detach, sync ------------------------------------------------------------ */

/* MGLX_EMIT: unset = the default (asm when built), "c" or "asm"; anything else is noted */
static int pk_read_emit(int *bad)
{
    char buf[16];
    *bad = 0;
#ifdef _WIN32
    {
        DWORD n = GetEnvironmentVariableA("MGLX_EMIT", buf, (DWORD)sizeof buf);
        if (n == 0)
            return PK_EMIT_DEFAULT;
        if (n >= (DWORD)sizeof buf) {
            *bad = 1;
            return PK_EMIT_DEFAULT;
        }
    }
#else
    {
        const char *v = mgl_host_getenv ? mgl_host_getenv("MGLX_EMIT") : 0;
        if (!v || !v[0])
            return PK_EMIT_DEFAULT;
        if (mgl_strlen(v) >= (int)sizeof buf) {
            *bad = 1;
            return PK_EMIT_DEFAULT;
        }
        mgl_strcpyn(buf, (int)sizeof buf, v);
    }
#endif
    if (!mgl_stricmp(buf, "c"))
        return PK_EMIT_C;
    if (!mgl_stricmp(buf, "asm"))
        return PK_EMIT_ASM;
#if MGL_EMIT_X87U
    if (!mgl_stricmp(buf, "asmu"))
        return PK_EMIT_ASMU;
#endif
    *bad = 1;
    return PK_EMIT_DEFAULT;
}

static const char *pk_emitter_name(void)
{
    if (!MGL_EMIT_X87)
        return pk_emit == PK_EMIT_ASM ? "c (MGLX_EMIT=asm, but emit_x87.S is not built)"
                                      : "c (emit_x87.S not built)";
    if (pk_emit == PK_EMIT_C)
        return "c (MGLX_EMIT=c)";
#if MGL_EMIT_X87U
    if (pk_emit == PK_EMIT_ASMU)
        return "x87 for the 7-, 9- and 10-word layouts (MGLX_EMIT=asmu: the unpacked bodies, "
               "flat triangles of one colour each as smooth), c for the rest";
#endif
    return "x87 for the 7- and 9-word layouts, c for the rest";
}

void mgl_pkt_attach(MglCtx *c)
{
    const FxV2XTransport *tp;
    MglGetTransportFn get;
    HMODULE glide;
    int bad;

    c->em.tp = 0;
    c->em.serial = 0;
    pk_lay.known = 0;
    pk_lay.ok = 0;
    pk_said_layout = pk_said_serial = pk_said_room = pk_said_tmu = pk_said_r8 = 0;
    pk_said_flat = pk_said_big = pk_said_vtx = pk_said_drift = pk_said_check = 0;
    pk_said_cull = pk_said_stale = 0;
    pk_pkey.valid = 0;
    pk_emit = pk_read_emit(&bad);
#if MGL_EMIT_X87U
    if (bad)
        mgl_log("!!! MGLX_EMIT: not \"c\", \"asm\" or \"asmu\" - the default kept");
#else
    if (bad)
        mgl_log("!!! MGLX_EMIT: not \"c\" or \"asm\" - the default kept");
#endif
    if (!mgl_sw.transport) {
        mgl_log("pkt: step B - MGLX_TRANSPORT=0");
        return;
    }
    glide = GetModuleHandleA("glide2x.dll");
    if (!glide) {
        mgl_log("pkt: step B - no glide2x.dll module in the process");
        return;
    }
    get = (MglGetTransportFn)(void (*)(void))GetProcAddress(glide, MGL_TRANSPORT_EXPORT);
    if (!get) {
        mgl_log("pkt: step B - glide2x.dll has no %s (3dfx's Glide, or a fork without "
                "the transport)", MGL_TRANSPORT_EXPORT);
        return;
    }
    tp = get(FXV2X_ABI);
    if (!tp) {
        mgl_log("pkt: step B - %s(%d) returned NULL (no open window, SSTV2_CMDFIFO_NOHOLES "
                "or SSTV2_CMDFIFO_DIRECT set, or FX_V2_CMD_TRANSPORT=0)", MGL_TRANSPORT_EXPORT,
                FXV2X_ABI);
        return;
    }
    if (tp->abi != FXV2X_ABI || tp->size != (FxU32)sizeof(FxV2XTransport)) {
        mgl_log("!!! pkt: step B - the transport is ABI %u, %u bytes; mglx wants ABI %d, "
                "%u bytes", (unsigned)tp->abi, (unsigned)tp->size, FXV2X_ABI,
                (unsigned)sizeof(FxV2XTransport));
        return;
    }
    if (!tp->fifoPtr || !tp->fifoRoom || !tp->cullStripHdr || !tp->paramMask ||
        !tp->vertexBytes || !tp->stateSerial || !tp->makeRoom || !tp->forget) {
        mgl_log("!!! pkt: step B - the transport has a NULL member");
        return;
    }
    if (mgl_sw.transport == MGL_TRANSPORT_PROBE) {
        /* the zero-packet probe: the lookup, the call and the checks above are step C's own;
         * now log what the fork answered and stay at step B. Only the gc fields the pointers
         * name are read (host memory) - never a FIFO word, never makeRoom or forget - and
         * em.tp stays 0, so no packet can be written by this context. A non-NULL answer is
         * itself the CMDFIFO mode: the fork returns the transport only when its init recorded
         * hole counting in a CMDFIFO held in memory (fbiInit7 bits 8 and 9 set, 10 clear) */
        mgl_log("pkt: step B - MGLX_TRANSPORT=2 (probe): transport ABI %u, %u bytes, flags 0x%x, "
                "serial %u, paramMask 0x%08x, cullStripHdr 0x%08x, vertexBytes %d, fifoRoom %d, "
                "fifoPtr %p, CMDFIFO mode as step C needs; nothing written",
                (unsigned)tp->abi, (unsigned)tp->size, (unsigned)tp->flags,
                (unsigned)*tp->stateSerial, (unsigned)*tp->paramMask,
                (unsigned)*tp->cullStripHdr, (int)*tp->vertexBytes, (int)*tp->fifoRoom,
                (void *)*tp->fifoPtr);
        return;
    }
    c->em.tp = tp;
    mgl_log("pkt: step C - transport ABI %d, flags 0x%x (vertex continuation %s), "
            "emitter %s, validator %s%s", FXV2X_ABI, (unsigned)tp->flags,
            (tp->flags & FXV2X_FLAG_V2TC) ? "live: forget() after mglx's packets" : "off",
            pk_emitter_name(), mgl_sw.validate ? "on (MGLX_VALIDATE=1)" : "off",
            mgl_sw.hdrfirst ? ", store order HEADER FIRST (MGLX_HDRFIRST=1: for an emulator "
                              "without CMDFIFO hole counting - the packets' contents are "
                              "proven, not the header-last order silicon gets)" : "");
}

void mgl_pkt_detach(MglCtx *c)
{
    c->em.tp = 0;
    pk_lay.known = 0;
    pk_lay.ok = 0;
    pk_pkey.valid = 0;
}

void mgl_pkt_sync(MglCtx *c)
{
    const FxV2XTransport *tp = c->em.tp;
    FxU32 ser, pm, hdr;
    FxI32 vb;
    const char *why;

    if (!tp)
        return;
    ser = *tp->stateSerial;
    pm = *tp->paramMask;
    hdr = *tp->cullStripHdr;
    vb = *tp->vertexBytes;
    c->em.serial = ser;
    if (pk_lay.known && pk_lay.serial == ser && pk_lay.pmask == pm && pk_lay.hdr == hdr &&
        pk_lay.vbytes == vb)
        return;
    why = pk_layout(&pk_lay, pm, hdr, vb);
    pk_lay.known = 1;
    pk_lay.serial = ser;
    pk_lay.why = why;
    if (why && !pk_said_layout) {
        pk_said_layout = 1;
        mgl_log("!!! pkt: Glide's layout cannot be written by step C: %s (paramMask 0x%08x, "
                "cullStripHdr 0x%08x, vertexBytes %d) - step B draws it", why, (unsigned)pm,
                (unsigned)hdr, (int)vb);
    }
}

/* ---- the C body ------------------------------------------------------------------------ */

/* the vertex's own tests (see the top); 1 = it can be sent */
static int pk_vok(const MglPktRun *r, int v)
{
    const MglWin *w = &r->win[v];
    FxU32 oow, x, y, z;
    int t;

    if (w->out)
        return 0;
    oow = PK_BITS(w->v.oow);
    x = PK_BITS(w->v.x) & 0x7FFFFFFFu;
    y = PK_BITS(w->v.y) & 0x7FFFFFFFu;
    z = PK_BITS(w->v.ooz);
    if (oow - 1u >= 0x7F7FFFFFu || x >= MGL_PKT_XY_LIM || y >= MGL_PKT_XY_LIM ||
        z > MGL_PKT_Z_LIM) {
        if (!pk_said_vtx) {
            pk_said_vtx = 1;
            mgl_log("!!! pkt: a vertex inside the view cannot be sent (x 0x%08x, y 0x%08x, "
                    "ooz 0x%08x, oow 0x%08x) - step B takes the batch from there",
                    (unsigned)PK_BITS(w->v.x), (unsigned)PK_BITS(w->v.y), (unsigned)z,
                    (unsigned)oow);
        }
        return 0;
    }
    for (t = 0; t < MGL_GR_TMUS; t++) {
        if (!(r->r8tmus & (1u << t)))
            continue;
        if ((PK_BITS(w->v.tmuvtx[t].sow) & 0x7FFFFFFFu) > r->r8lim ||
            (PK_BITS(w->v.tmuvtx[t].tow) & 0x7FFFFFFFu) > r->r8lim) {
            if (!pk_said_r8) {
                pk_said_r8 = 1;
                mgl_log("pkt: a vertex beyond the R8 limit on TMU %d - steps A/B take the "
                        "batch from there (once per attach)", t);
            }
            return 0;
        }
    }
    return 1;
}

/* emit_api.c's cull test, operands in its order: 1 = draw */
static int pk_keep(const MglWin *a, const MglWin *b, const MglWin *c3, FxU32 cullmask)
{
    float dxab = a->v.x - b->v.x, dxbc = b->v.x - c3->v.x;
    float dyab = a->v.y - b->v.y, dybc = b->v.y - c3->v.y;
    PkBits area;
    area.f = dxab * dybc - dxbc * dyab;
    if (!(area.u & 0x7FFFFFFFu))
        return 0;
    return (FxI32)(area.u ^ cullmask) < 0;
}

/* strip or fan triangle t, in GL's order */
static int pk_keep_t(const MglPktRun *r, int t)
{
    const MglWin *w = r->win;
    if (r->form == MGL_PKT_FAN)
        return pk_keep(&w[0], &w[t + 1], &w[t + 2], r->cullmask);
    if ((t ^ r->odd) & 1)
        return pk_keep(&w[t + 1], &w[t], &w[t + 2], r->cullmask);
    return pk_keep(&w[t], &w[t + 1], &w[t + 2], r->cullmask);
}

/* vertex v's words into d; the colour from slot cs (flat), or v's own when cs < 0 */
static void pk_put(const MglPktRun *r, FxU32 *d, int v, int cs)
{
    const PkWord *g = (const PkWord *)&r->win[v].v;
    const MglSlot *col = &r->s[cs < 0 ? v : cs];
    int i;
    for (i = 0; i < r->words; i++) {
        unsigned k = r->src[i];
        FxU32 u;
        if (k < 16) {
            u = g[k];
        } else {
            switch (k) {
            case MGL_PKT_SRC_R:
                u = PK_BITS(col->r);
                break;
            case MGL_PKT_SRC_G:
                u = PK_BITS(col->g);
                break;
            case MGL_PKT_SRC_B:
                u = PK_BITS(col->b);
                break;
            case MGL_PKT_SRC_A:
                u = PK_BITS(col->a);
                break;
            case MGL_PKT_SRC_ARGB:
                u = pk_argb(col, 1);
                break;
            default:                            /* MGL_PKT_SRC_PRGB */
                u = pk_argb(col, 0);
                break;
            }
        }
        d[i] = u;
    }
}

/* the cursor's window x, y of the two vertices the next strip or fan triangle reuses */
static void pk_ab(MglPktRun *r)
{
    int a = r->form == MGL_PKT_FAN ? 0 : r->tri, b = r->tri + 1;
    r->ax = r->win[a].v.x;
    r->ay = r->win[a].v.y;
    r->bx = r->win[b].v.x;
    r->by = r->win[b].v.y;
}

static int pk_c_tris(MglPktRun *r, FxU32 *dst, int kmax)
{
    const int ntri = r->n / 3, N = r->words;
    int k = 0;

    while (r->tri < ntri) {
        int a = 3 * r->tri, cs;
        if (k + 3 > kmax) {
            r->stop = MGL_PKT_FULL;
            return k;
        }
        if (!pk_vok(r, a) || !pk_vok(r, a + 1) || !pk_vok(r, a + 2)) {
            r->stop = MGL_PKT_STOP;
            return k;
        }
        r->tri++;
        if (r->swcull && !pk_keep(&r->win[a], &r->win[a + 1], &r->win[a + 2], r->cullmask)) {
            r->culled++;
            continue;
        }
        cs = r->flat == MGL_PKT_FLAT_TRI ? a + 2 : -1;
        pk_put(r, dst + k * N, a, cs);
        pk_put(r, dst + (k + 1) * N, a + 1, cs);
        pk_put(r, dst + (k + 2) * N, a + 2, cs);
        k += 3;
    }
    r->stop = MGL_PKT_END;
    return k;
}

/* strips (GL_TRIANGLE_STRIP, GL_QUAD_STRIP) and fans (GL_TRIANGLE_FAN, GL_POLYGON) */
static int pk_c_run(MglPktRun *r, FxU32 *dst, int kmax)
{
    const int fan = r->form == MGL_PKT_FAN, ntri = r->n - 2, N = r->words;
    const int cs0 = r->flat == MGL_PKT_FLAT_FIRST ? 0 : -1;
    int k = 0;

    if (!r->cont) {
        int t, a;
        for (;;) {
            if (r->tri >= ntri) {
                r->stop = MGL_PKT_END;
                return 0;
            }
            t = r->tri;
            a = fan ? 0 : t;
            if (!pk_vok(r, a) || !pk_vok(r, t + 1) || !pk_vok(r, t + 2)) {
                r->stop = MGL_PKT_STOP;
                return 0;
            }
            if (!r->swcull || pk_keep_t(r, t))
                break;
            r->culled++;
            r->tri++;
        }
        r->run_odd = fan ? 0 : (t ^ r->odd) & 1;
        pk_put(r, dst, a, cs0);
        pk_put(r, dst + N, t + 1, cs0);
        pk_put(r, dst + 2 * N, t + 2, cs0);
        k = 3;
        r->tri = t + 1;
    }
    while (r->tri < ntri) {
        int t = r->tri;
        if (k >= kmax) {
            r->cont = 1;
            pk_ab(r);
            r->stop = MGL_PKT_FULL;
            return k;
        }
        if (!pk_vok(r, t + 2)) {
            r->cont = 0;
            r->stop = MGL_PKT_STOP;
            return k;
        }
        if (r->swcull && !pk_keep_t(r, t)) {
            r->culled++;
            r->tri++;
            r->cont = 0;
            r->stop = MGL_PKT_NEXT;
            return k;
        }
        pk_put(r, dst + k * N, t + 2, cs0);
        k++;
        r->tri++;
    }
    r->cont = 0;
    r->stop = MGL_PKT_END;
    return k;
}

/* one quad (GL_QUADS) as a fan: both triangles, one of them, or none */
static int pk_c_quad(MglPktRun *r, FxU32 *dst)
{
    const int N = r->words, a = 4 * r->tri;
    int k0 = 1, k1 = 1, k = 0, cs;

    if (r->tri >= r->n / 4) {
        r->stop = MGL_PKT_END;
        return 0;
    }
    if (!pk_vok(r, a) || !pk_vok(r, a + 1) || !pk_vok(r, a + 2) || !pk_vok(r, a + 3)) {
        r->stop = MGL_PKT_STOP;
        return 0;
    }
    cs = r->flat == MGL_PKT_FLAT_QUAD ? a + 3 : -1;
    if (r->swcull) {
        /* emit_api.c's api_polygon on (a, b, c, d): triangles (a, b, c) and (a, c, d) */
        k0 = pk_keep(&r->win[a], &r->win[a + 1], &r->win[a + 2], r->cullmask);
        k1 = pk_keep(&r->win[a], &r->win[a + 2], &r->win[a + 3], r->cullmask);
        r->culled += (FxU32)(!k0 + !k1);
    }
    if (k0) {
        pk_put(r, dst, a, cs);
        pk_put(r, dst + N, a + 1, cs);
        pk_put(r, dst + 2 * N, a + 2, cs);
        k = 3;
        if (k1) {
            pk_put(r, dst + 3 * N, a + 3, cs);
            k = 4;
        }
    } else if (k1) {
        pk_put(r, dst, a, cs);
        pk_put(r, dst + N, a + 2, cs);
        pk_put(r, dst + 2 * N, a + 3, cs);
        k = 3;
    }
    r->tri++;
    r->stop = r->tri >= r->n / 4 ? MGL_PKT_END : MGL_PKT_NEXT;
    return k;
}

static int pk_body_c(MglPktRun *r, FxU32 *dst, int kmax)
{
    switch (r->form) {
    case MGL_PKT_TRIS:
        return pk_c_tris(r, dst, kmax);
    case MGL_PKT_QUADS:
        return pk_c_quad(r, dst);
    default:
        return pk_c_run(r, dst, kmax);
    }
}

/* ---- the validator (MGLX_VALIDATE=1) --------------------------------------------------- */

/* pkt[0 .. 1 + k * N): one packet as it would be written; NULL when right, else what is
 * wrong; *at = the word index (0 = the header) */
static const char *pk_check(const MglPktRun *r, const FxU32 *pkt, int k, FxU32 cmd,
                            int odd, int *at)
{
    const FxU32 h = pkt[0], g = pk_lay.hdr;
    const int fan = r->form == MGL_PKT_FAN || r->form == MGL_PKT_QUADS;
    const int N = r->words;
    FxU32 sign;
    int i, j;

    *at = 0;
    if ((h & 7u) != MGL_PKT3_TYPE)
        return "not a packet 3 header";
    if ((h & (7u << MGL_PKT3_CMD_SHIFT)) != cmd)
        return "the command is not the one written";
    if ((int)((h >> MGL_PKT3_NVERT_SHIFT) & 15u) != k || k < 1)
        return "the vertex count is not the vertices written";
    if (cmd == MGL_PKT3_BDDBDD && k % 3)
        return "independent triangles that are not a multiple of 3";
    if (cmd == MGL_PKT3_BDDDDD && k < 3)
        return "a strip or fan that starts with fewer than 3 vertices";
    if ((h & PK_HDR_PMASK) != pk_lay.pmask)
        return "the parameter mask or packed-colour bit is not Glide's";
    if (h & 0xE0000000u)
        return "dummy words (bits 31:29)";
    if (h & 0x0C000000u)
        return "sSetupMode bits 21:20";
    if (!(h & MGL_PKT3_FAN) != !(fan && cmd != MGL_PKT3_BDDBDD))
        return "the fan bit";
    if ((h & MGL_PKT3_CULL) != (g & MGL_PKT3_CULL))
        return "the cull-enable bit is not Glide's";
    sign = (g & MGL_PKT3_CULL_NEG) ^ (odd ? MGL_PKT3_CULL_NEG : 0u);
    if ((h & MGL_PKT3_CULL_NEG) != sign)
        return "the cull sign";
    if ((h & MGL_PKT3_NOPINGPONG) !=
        (cmd == MGL_PKT3_BDDBDD ? MGL_PKT3_NOPINGPONG : (g & MGL_PKT3_NOPINGPONG)))
        return "the ping-pong bit";
    for (i = 0; i < k; i++) {
        for (j = 0; j < N; j++) {
            FxU32 u = pkt[1 + i * N + j], m = u & 0x7FFFFFFFu;
            int okw;
            *at = 1 + i * N + j;
            switch (r->src[j]) {
            case MGL_PKT_SRC_X:
            case MGL_PKT_SRC_Y:
                okw = m < MGL_PKT_XY_LIM;
                break;
            case MGL_PKT_SRC_R:
            case MGL_PKT_SRC_G:
            case MGL_PKT_SRC_B:
            case MGL_PKT_SRC_A:
                okw = u <= 0x437F0000u;
                break;
            case MGL_PKT_SRC_ARGB:
                okw = 1;
                break;
            case MGL_PKT_SRC_PRGB:
                okw = (u >> 24) == 0;
                break;
            case MGL_PKT_SRC_OOZ:
                okw = u <= MGL_PKT_Z_LIM;
                break;
            case MGL_PKT_SRC_OOW:
            case MGL_PKT_SRC_OOW0:
            case MGL_PKT_SRC_OOW1:
                okw = u - 1u < 0x7F7FFFFFu;
                break;
            default:                            /* s and t */
                okw = m <= r->r8lim;
                break;
            }
            if (!okw)
                return "a vertex word out of its range";
        }
    }
    return 0;
}

/* ---- mgl_emit_pkt ------------------------------------------------------------------------ */

static int pk_same_colour(const MglSlot *s, int n)
{
    const PkWord *a = (const PkWord *)&s[0].r;
    int i;
    for (i = 1; i < n; i++) {
        const PkWord *b = (const PkWord *)&s[i].r;
        if (a[0] != b[0] || a[1] != b[1] || a[2] != b[2] || a[3] != b[3])
            return 0;
    }
    return 1;
}

#if MGL_EMIT_X87U
/* every whole triangle's three vertices carry the same colour bits (GL_TRIANGLES: the
 * vertices past the last whole triangle are never drawn) */
static int pk_tris_uniform(const MglSlot *s, int n)
{
    int i;
    for (i = 0; i + 2 < n; i += 3) {
        const PkWord *a = (const PkWord *)&s[i].r, *b = (const PkWord *)&s[i + 1].r,
                     *c = (const PkWord *)&s[i + 2].r;
        if (a[0] != b[0] || a[1] != b[1] || a[2] != b[2] || a[3] != b[3] || a[0] != c[0] ||
            a[1] != c[1] || a[2] != c[2] || a[3] != c[3])
            return 0;
    }
    return 1;
}
#endif

/* the most vertices the next packet can hold; 0 = nothing left */
static int pk_kmax(const MglPktRun *r)
{
    int need;
    switch (r->form) {
    case MGL_PKT_TRIS:
        need = 3 * (r->n / 3 - r->tri);
        break;
    case MGL_PKT_QUADS:
        return r->tri < r->n / 4 ? 4 : 0;
    default:
        if (r->tri >= r->n - 2)
            return 0;
        need = r->n - 2 - r->tri + (r->cont ? 0 : 2);
        break;
    }
    return need > MGL_PKT3_NVERT_MAX ? MGL_PKT3_NVERT_MAX : need;
}

/* the vertices of the batch whose triangles are done (see the top) */
static int pk_done(const MglPktRun *r)
{
    switch (r->form) {
    case MGL_PKT_TRIS:
        return 3 * r->tri;
    case MGL_PKT_QUADS:
        return 4 * r->tri;
    default:
        return r->tri > 0 ? r->tri + 2 : 0;
    }
}

static MglPktBody pk_choose(const MglPktRun *r)
{
#if MGL_EMIT_X87U
    /* MGLX_EMIT=asmu: the unpacked bodies, under the same conditions as emit_x87.S's */
    if (pk_emit == PK_EMIT_ASMU && r->flat == MGL_PKT_FLAT_NONE && r->form != MGL_PKT_QUADS) {
        if (pk_lay.asm_id == MGL_PKT_ASM_10)
            return mgl_pkt_x87_10;
        if (pk_lay.asm_id == MGL_PKT_ASM_7)
            return pk_lay.src[2] == MGL_PKT_SRC_A ? mgl_pkt_x87_a7 : mgl_pkt_x87_7;
        if (pk_lay.asm_id == MGL_PKT_ASM_9)
            return pk_lay.src[2] == MGL_PKT_SRC_A ? mgl_pkt_x87_a9 : mgl_pkt_x87_9;
        return pk_body_c;
    }
#endif
#if MGL_EMIT_X87
    if (pk_emit != PK_EMIT_C && r->flat == MGL_PKT_FLAT_NONE && r->form != MGL_PKT_QUADS) {
        if (pk_lay.asm_id == MGL_PKT_ASM_7)
            return mgl_pkt_x87_7;
        if (pk_lay.asm_id == MGL_PKT_ASM_9)
            return mgl_pkt_x87_9;
    }
#else
    (void)r;
#endif
    return pk_body_c;
}

#if MGL_EMIT_X87
/* ---- the asm bodies' prepared state (mgl_pkt.h, MglPktPrep) ----------------------------
 *
 * What emit_x87.S's setup derived at every call until the WP8 review - the matrix, the side
 * planes ordered, the W bounds and depth planes, the TMU map's scales and slot offsets, the
 * R8 limits, the colour word's masks, the flags - made once per state here and read by name
 * (mgl_pkt_prep) by the bodies, whose setup is then the call's own fields. The derivation is
 * the setup's, step for step; the x87 operations (zb - za, za + zb, the side planes' order)
 * are the same single-precision ones it made at the caller's precision, and every other word
 * is copied as bits (an x87 load would quiet a signalling NaN). 0, and p->words 0: r is
 * outside the asm's contract (its sources, its TMU map), and the body STOPs with nothing
 * written - as its setup did. noipa: the x87 test calls it by name, so its ABI stays C's. */
static __attribute__((noipa)) int pk_prep_build(MglPktPrep *p, const MglPktRun *r)
{
    const MglXf *xf = r->xf;
    const PkWord *xw = (const PkWord *)xf;
    PkWord *pm = (PkWord *)p->m;
    const FxU8 *src = r->src;
    int N = r->words, u0, u1, i;
    FxU32 lo, hi, za, flags = 0;

    p->words = 0;
#if MGL_EMIT_X87U
    if (N == MGL_PKT_ASM_10) {              /* emit_x87u.S's X Y R G B A Z Wb S0 T0 */
        if (src[0] != MGL_PKT_SRC_X || src[1] != MGL_PKT_SRC_Y || src[2] != MGL_PKT_SRC_R ||
            src[3] != MGL_PKT_SRC_G || src[4] != MGL_PKT_SRC_B || src[5] != MGL_PKT_SRC_A ||
            src[6] != MGL_PKT_SRC_OOZ || src[7] != MGL_PKT_SRC_OOW ||
            src[8] != MGL_PKT_SRC_SOW0 || src[9] != MGL_PKT_SRC_TOW0)
            return 0;
        p->amask = 0;                       /* the colour is copied as bits: no packing */
        p->abits = 0;
    } else
#endif
    {
    if (N != MGL_PKT_ASM_7 && N != MGL_PKT_ASM_9)
        return 0;
    if (src[0] != MGL_PKT_SRC_X || src[1] != MGL_PKT_SRC_Y || src[3] != MGL_PKT_SRC_OOZ ||
        src[4] != MGL_PKT_SRC_OOW || src[5] != MGL_PKT_SRC_SOW0 || src[6] != MGL_PKT_SRC_TOW0)
        return 0;
    if (N == MGL_PKT_ASM_9 && (src[7] != MGL_PKT_SRC_SOW1 || src[8] != MGL_PKT_SRC_TOW1))
        return 0;
    switch (src[2]) {                       /* the colour word */
    case MGL_PKT_SRC_ARGB:
        p->amask = 0xFFFFFFFFu;
        p->abits = 0;
        break;
    case MGL_PKT_SRC_PRGB:
        p->amask = 0x00FFFFFFu;
        p->abits = 0;
        break;
    case MGL_PKT_SRC_A:
        p->amask = 0;
        p->abits = 0xFFFFFFFFu;
        break;
    default:
        return 0;
    }
    }
    /* the TMUs: the unit TMU t draws is unit 0 when tmu[0] == t, else unit 1 when
       tmu[1] == t (xform.c: tmuvtx[tmu[u]], tmu[1] dropped when it equals tmu[0]) */
    u0 = xf->tmu[0] == 0 ? 0 : xf->tmu[1] == 0 ? 1 : -1;
    if (u0 < 0)
        return 0;                           /* no unit draws TMU 0 */
    u1 = xf->tmu[0] == 1 ? 0 : xf->tmu[1] == 1 ? 1 : -1;
    p->ts0s = xw[(MGL_XFO_TS >> 2) + 2 * u0];
    p->ts0t = xw[(MGL_XFO_TS >> 2) + 2 * u0 + 1];
    p->off0 = (FxU32)(MGL_SLOTO_S0 + 8 * u0);
    p->lim0 = (r->r8tmus & 1u) ? r->r8lim : 0x7FFFFFFFu;
    p->lim1 = 0x7FFFFFFFu;
    if (r->r8tmus & 2u) {
        p->lim1 = r->r8lim;
        if (u1 < 0)
            return 0;                       /* TMU 1 checked and no unit draws it */
#if MGL_EMIT_X87U
        if (N == MGL_PKT_ASM_7 || N == MGL_PKT_ASM_10)
#else
        if (N == MGL_PKT_ASM_7)
#endif
            flags |= MGL_PREP_FL_HAVE1;
    }
    if (u1 < 0) {
        if (N == MGL_PKT_ASM_9)
            return 0;                       /* the layout reads TMU 1 */
        u1 = 0;                             /* nothing reads it */
    }
    p->ts1s = xw[(MGL_XFO_TS >> 2) + 2 * u1];
    p->ts1t = xw[(MGL_XFO_TS >> 2) + 2 * u1 + 1];
    p->off1 = (FxU32)(MGL_SLOTO_S0 + 8 * u1);
    p->k15 = 0x47000000u;                   /* 32768.0f */
    p->k23 = 0x4B000000u;                   /* 8388608.0f */
    p->one = 0x3F800000u;                   /* 1.0f */
    for (i = 0; i < 16; i++)
        pm[i] = xw[(MGL_XFO_M >> 2) + i];
    /* the side planes' factors, swapped as xform.c swaps them (when px0 > px1; a NaN
       swaps nothing) */
    lo = xw[MGL_XFO_PX0 >> 2];
    hi = xw[MGL_XFO_PX1 >> 2];
    if (xf->px1 < xf->px0) {
        FxU32 t = lo;
        lo = hi;
        hi = t;
    }
    p->xlo = lo;
    p->xhi = hi;
    lo = xw[MGL_XFO_PY0 >> 2];
    hi = xw[MGL_XFO_PY1 >> 2];
    if (xf->py1 < xf->py0) {
        FxU32 t = lo;
        lo = hi;
        hi = t;
    }
    p->ylo = lo;
    p->yhi = hi;
    /* the W bounds and the depth planes (xform.c) */
    ((PkWord *)&p->nz)[0] = 0;
    ((PkWord *)&p->fz)[0] = 0;
    if (xf->kind == MGL_PKT_XF_PERSP) {
        lo = xw[MGL_XFO_WNEAR >> 2];        /* PERSP: w' >= wnear's bits (at least 1) */
        if ((FxI32)lo <= 0)
            lo = 1;
        hi = xf->farclip ? xw[MGL_XFO_WFAR >> 2] : 0x7FFFFFFFu;   /* and <= wfar's */
    } else {
        za = xw[MGL_XFO_ZA >> 2];
        if (za & 0x7FFFFFFFu) {
            flags |= MGL_PREP_FL_ZPL;
            if ((FxI32)za < 0)
                flags |= MGL_PREP_FL_ZNEG;
            if (xf->farclip)
                flags |= MGL_PREP_FL_ZFAR;
            p->nz = xf->zb - xf->za;        /* B - A */
            p->fz = xf->za + xf->zb;        /* A + B */
        }
        lo = 0x37800000u;                   /* GENERIC: w' below 1/65536 is NEAR */
        hi = 0x7FFFFFFFu;
        if (xf->kind == MGL_PKT_XF_ORTHO) {
            flags |= MGL_PREP_FL_ORTHO;
            lo = 0x80000000u;               /* ORTHO: no W test, w' = 1 */
        }
    }
    p->wlob = lo ^ 0x80000000u;
    p->whib = hi ^ 0x80000000u;
    p->flags = flags;
    p->words = N;
    return 1;
}

/* mgl_pkt_prep for this batch, made again only when what it was made from changed: the
 * context, mgl_fold's serial (it writes everything in c->xf but ts and tmu), the texture
 * scales and the TMU map (tex.c and state.c write those: compared as values), the layout's
 * words and sources, the R8 limit and the TMUs it checks. An attach or a detach starts
 * again. MGLX_VALIDATE=1 makes it again at every batch and says so, loudly, if the kept
 * one differed */
static __attribute__((noipa)) void pk_prep_for(const MglCtx *c, const MglPktRun *r)
{
    const PkWord *ts = (const PkWord *)c->xf.ts, *tmu = (const PkWord *)c->xf.tmu;
    const PkWord *sw = (const PkWord *)r->src;

    if (pk_pkey.valid && pk_pkey.c == c && pk_pkey.serial == c->xf_serial &&
        pk_pkey.words == (FxU32)r->words && pk_pkey.src0 == sw[0] && pk_pkey.src1 == sw[1] &&
        pk_pkey.src8 == r->src[8] && pk_pkey.r8lim == r->r8lim &&
        pk_pkey.r8tmus == r->r8tmus && pk_pkey.ts[0] == ts[0] && pk_pkey.ts[1] == ts[1] &&
        pk_pkey.ts[2] == ts[2] && pk_pkey.ts[3] == ts[3] && pk_pkey.tmu[0] == tmu[0] &&
        pk_pkey.tmu[1] == tmu[1]
#if MGL_EMIT_X87U
        && pk_pkey.src9 == r->src[9]
#endif
        ) {
        if (mgl_sw.validate) {
            MglPktPrep chk;
            const PkWord *a = (const PkWord *)&chk, *b = (const PkWord *)&mgl_pkt_prep;
            unsigned i;
            pk_prep_build(&chk, r);
            for (i = 0; i < sizeof chk / 4; i++)
                if (a[i] != b[i])
                    break;
            if (i < sizeof chk / 4) {
                if (!pk_said_stale) {
                    pk_said_stale = 1;
                    mgl_log("!!! pkt: MGLX_VALIDATE: the asm's prepared state was stale "
                            "(word %u: 0x%08x kept, 0x%08x now) - made again", i,
                            (unsigned)b[i], (unsigned)a[i]);
                }
                pk_prep_build(&mgl_pkt_prep, r);
                mgl_stats.pkt_preps++;
            }
        }
        return;
    }
    pk_prep_build(&mgl_pkt_prep, r);
    mgl_stats.pkt_preps++;
    pk_pkey.c = c;
    pk_pkey.serial = c->xf_serial;
    pk_pkey.words = (FxU32)r->words;
    pk_pkey.src0 = sw[0];
    pk_pkey.src1 = sw[1];
    pk_pkey.src8 = r->src[8];
    pk_pkey.r8lim = r->r8lim;
    pk_pkey.r8tmus = r->r8tmus;
    pk_pkey.ts[0] = ts[0];
    pk_pkey.ts[1] = ts[1];
    pk_pkey.ts[2] = ts[2];
    pk_pkey.ts[3] = ts[3];
    pk_pkey.tmu[0] = tmu[0];
    pk_pkey.tmu[1] = tmu[1];
#if MGL_EMIT_X87U
    pk_pkey.src9 = r->src[9];
#endif
    pk_pkey.valid = 1;
}
#endif

/* the run's view of the context; 0 = step C cannot take this batch (nothing written) */
static int pk_setup(MglCtx *c, MglPktRun *r, int prim, const MglSlot *s, int n)
{
    FxU32 mapped = 0;
    int u;

    switch (prim) {
    case GL_TRIANGLES:
        r->form = MGL_PKT_TRIS;
        break;
    case GL_TRIANGLE_STRIP:
    case GL_QUAD_STRIP:
        r->form = MGL_PKT_STRIP;
        break;
    case GL_TRIANGLE_FAN:
    case GL_POLYGON:
        r->form = MGL_PKT_FAN;
        break;
    case GL_QUADS:
        r->form = MGL_PKT_QUADS;
        break;
    default:
        return 0;
    }
    r->xf = &c->xf;
    r->s = s;
    r->win = 0;
    r->n = n;
    r->words = pk_lay.words;
    r->src = pk_lay.src;
    r->swcull = 0;
    r->cullmask = 0;
    r->r8lim = MGL_PKT_R8_LIM;
    r->odd = r->form == MGL_PKT_STRIP ? (c->vx.odd & 1) : 0;
    r->flat = MGL_PKT_FLAT_NONE;
    r->tri = 0;
    r->cont = 0;
    r->run_odd = 0;
    r->ax = r->ay = r->bx = r->by = 0.0f;
    r->stop = MGL_PKT_END;
    r->culled = 0;
    if (c->gl.shade_model == GL_FLAT && !pk_same_colour(s, n)) {
        if (prim == GL_TRIANGLES) {
            r->flat = MGL_PKT_FLAT_TRI;
#if MGL_EMIT_X87U
            /* MGLX_EMIT=asmu: a triangle whose three vertices have one colour is written the
               same flat or smooth (pk_put's cs only picks which slot the colour words come
               from), so a batch of such triangles - Quake II's particles - is a smooth one
               and can take an asm body */
            if (pk_emit == PK_EMIT_ASMU && pk_tris_uniform(s, n))
                r->flat = MGL_PKT_FLAT_NONE;
#endif
        } else if (prim == GL_QUADS) {
            r->flat = MGL_PKT_FLAT_QUAD;
        } else if (prim == GL_POLYGON) {
            r->flat = MGL_PKT_FLAT_FIRST;
        } else {
            if (!pk_said_flat) {
                pk_said_flat = 1;
                mgl_log("pkt: a flat-shaded strip or fan with several colours goes through "
                        "step B (once per attach)");
            }
            return 0;
        }
    }
    if (c->gl.enables & MGL_EN_CULL_FACE) {
        if (c->gl.cull_face == GL_FRONT_AND_BACK)
            return 0;                               /* step B counts and drops it */
        if (c->em.cull != MGL_CULL_HW) {
            int neg = 1;                            /* emit_api.c's cull sign */
            if (c->gl.front_face == GL_CW)
                neg ^= 1;
            if (c->gl.cull_face == GL_FRONT)
                neg ^= 1;
            if (c->wg.origin == GR_ORIGIN_UPPER_LEFT)
                neg ^= 1;
            r->swcull = 1;
            r->cullmask = neg ? 0x80000000u : 0u;
            if (pk_lay.hdr & MGL_PKT3_CULL) {
                /* state.c keeps grCullMode off while mglx culls: the chip would cull again */
                if (!pk_said_cull) {
                    pk_said_cull = 1;
                    mgl_log("!!! pkt: mglx culls and Glide's header has the cull bit (0x%08x) "
                            "- step B draws it", (unsigned)pk_lay.hdr);
                }
                return 0;
            }
        }
    }
    for (u = 0; u < MGL_UNITS; u++) {
        FxI32 t = c->xf.tmu[u];
        if (t >= 0 && t < MGL_GR_TMUS)
            mapped |= 1u << t;
    }
    r->r8tmus = mapped;
    if (pk_lay.tmus & ~mapped) {
        if (!pk_said_tmu) {
            pk_said_tmu = 1;
            mgl_log("!!! pkt: Glide's layout reads TMU mask 0x%x and the units draw through "
                    "0x%x - step B draws it", (unsigned)pk_lay.tmus, (unsigned)mapped);
        }
        return 0;
    }
    return 1;
}

int mgl_emit_pkt(MglCtx *c, int prim, const MglSlot *s, int n)
{
    const FxV2XTransport *tp = c->em.tp;
    MglPktRun r, save;
    MglPktBody body;
    int wrote = 0, done;

    if (!tp || c->fb.lfb_locked || !c->wg.open || n <= 0)
        goto refused;
    if (n > MGL_VTX_SLOTS) {
        if (!pk_said_big) {
            pk_said_big = 1;
            mgl_log("!!! pkt: a batch of %d vertices (the buffer holds %d) - step B", n,
                    MGL_VTX_SLOTS);
        }
        goto refused;
    }
    if (*tp->stateSerial != c->em.serial) {
        if (!pk_said_serial) {
            pk_said_serial = 1;
            mgl_log("!!! pkt: Glide's state serial moved after mgl_validate (0x%x, recorded "
                    "0x%x) - step B for that batch", (unsigned)*tp->stateSerial,
                    (unsigned)c->em.serial);
        }
        goto refused;
    }
    if (!pk_lay.known || !pk_lay.ok)
        goto refused;
    if (*tp->paramMask != pk_lay.pmask || *tp->cullStripHdr != pk_lay.hdr ||
        *tp->vertexBytes != pk_lay.vbytes) {
        if (!pk_said_drift) {
            pk_said_drift = 1;
            mgl_log("!!! pkt: Glide's layout changed without a new state serial - step B "
                    "until the next mgl_validate");
        }
        goto refused;
    }
    if (!pk_setup(c, &r, prim, s, n))
        goto refused;
    body = pk_choose(&r);
    if (body == pk_body_c) {
        mgl_xform(&c->xf, s, n, pk_win);
        r.win = pk_win;
    }
#if MGL_EMIT_X87
    else
        pk_prep_for(c, &r);                 /* the asm's per-state block */
#endif
    for (;;) {
        const int was_cont = r.cont;
        const int N = r.words;
        FxI32 need;
        FxU32 *p, *dst, hdr;
        int kmax = pk_kmax(&r), k, odd = 0;

        if (kmax <= 0)
            break;
        need = (FxI32)(1 + kmax * N) * 4;
        if (*tp->fifoRoom < need) {
            tp->makeRoom(need);
            if (*tp->stateSerial != c->em.serial) {
                if (!pk_said_serial) {
                    pk_said_serial = 1;
                    mgl_log("!!! pkt: Glide's state serial moved in makeRoom - step B for "
                            "the rest of that batch");
                }
                break;
            }
            if (*tp->fifoRoom < need) {
                if (!pk_said_room) {
                    pk_said_room = 1;
                    mgl_log("!!! pkt: makeRoom(%d) left %d bytes - step B for the rest of "
                            "that batch", (int)need, (int)*tp->fifoRoom);
                }
                break;
            }
        }
        p = *tp->fifoPtr;                           /* after makeRoom: it may have wrapped */
        dst = (mgl_sw.validate || mgl_sw.hdrfirst ? pk_ring : p) + 1;
        if (mgl_sw.validate)
            save = r;
        k = body(&r, dst, kmax);
        if (k > 0) {
            FxU32 cmd;
            switch (r.form) {
            case MGL_PKT_TRIS:
                hdr = mgl_pkt3_hdr_tris(pk_lay.hdr, (unsigned)k);
                cmd = MGL_PKT3_BDDBDD;
                break;
            case MGL_PKT_QUADS:
                hdr = mgl_pkt3_hdr_start(pk_lay.hdr, (unsigned)k, 1, 0);
                cmd = MGL_PKT3_BDDDDD;
                break;
            default:
                odd = r.run_odd;                    /* until observed: Q3, Q21 */
                if (was_cont) {
                    hdr = mgl_pkt3_hdr_cont(pk_lay.hdr ^ (odd ? MGL_PKT3_CULL_NEG : 0u),
                                            (unsigned)k, r.form == MGL_PKT_FAN);
                    cmd = MGL_PKT3_DDDDDD;
                } else {
                    hdr = mgl_pkt3_hdr_start(pk_lay.hdr, (unsigned)k, r.form == MGL_PKT_FAN,
                                             odd);
                    cmd = MGL_PKT3_BDDDDD;
                }
                break;
            }
            if (mgl_sw.validate) {
                const char *why;
                int at, i, nw = k * N;
                pk_ring[0] = hdr;
                why = pk_check(&r, pk_ring, k, cmd, odd, &at);
                if (why) {
                    if (!pk_said_check) {
                        pk_said_check = 1;
                        mgl_log("!!! pkt: step C validator: %s (header 0x%08x, word %d = "
                                "0x%08x) - nothing written, step C off until the next attach",
                                why, (unsigned)hdr, at, (unsigned)pk_ring[at]);
                    }
                    mgl_unsupported("step C validator", hdr);
                    c->em.tp = 0;
                    r = save;
                    break;
                }
                if (!mgl_sw.hdrfirst)
                    for (i = 0; i < nw; i++)
                        p[1 + i] = pk_ring[1 + i];
            }
            if (mgl_sw.hdrfirst) {
                /* MGLX_HDRFIRST=1, for an emulator only: the packet was staged whole in pk_ring;
                 * its header goes FIRST, then the words in address order. 86Box's Voodoo 2
                 * stores a CMDFIFO word and counts it (vid_voodoo.c), and its FIFO thread reads
                 * in address order as soon as the count moves (vid_voodoo_fifo.c cmdfifo_get):
                 * no hole counting (spec 11.3.1.2), so header-last makes it parse the header
                 * slot's stale word. The VM then proves the packets' contents; the header-last
                 * order below is proven on silicon only (plan 6.4; until observed: Q25). */
                int i, nw = k * N;
                p[0] = hdr;
                __asm__ __volatile__("" ::: "memory");
                for (i = 0; i < nw; i++)
                    p[1 + i] = pk_ring[1 + i];
            } else {
                /* the vertex words are stored; the header that releases them goes last
                 * (spec 11.3.1.2's hole counting; until observed: Q25) */
                __asm__ __volatile__("" ::: "memory");
                p[0] = hdr;
            }
            *tp->fifoPtr = p + 1 + k * N;
            *tp->fifoRoom -= (FxI32)(1 + k * N) * 4;
            mgl_stats.pkts++;
            mgl_stats.pkt_verts += (FxU32)k;
            wrote = 1;
        }
        if (r.stop != MGL_PKT_FULL && r.stop != MGL_PKT_NEXT)
            break;
    }
    if (wrote && (tp->flags & FXV2X_FLAG_V2TC))
        tp->forget();
    mgl_stats.culled += r.culled;
    done = pk_done(&r);
    if (!wrote)
        mgl_stats.pkt_refused++;
    return done;
refused:
    mgl_stats.pkt_refused++;
    return 0;
}
