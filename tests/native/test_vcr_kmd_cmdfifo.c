/* test_vcr_kmd_cmdfifo.c - TRUE-SOURCE test of voodoo-cleanroom/vcr-kmd/
 * include/vcr_cmdfifo.h: the Direct3D HAL's own command FIFO (Diag\D3DCmdFifo,
 * design evidence/d3dplan_1112/designs/G47.md phase 1a, 2026-12-22; DEFAULT
 * OFF, NOT YET RUN ON SILICON).
 *
 * What it pins, each fact with the value a plausible mistake would give:
 *   - the ten stores that start the ring are h5 Glide's hwcInitFifo values in
 *     its order, the enable LAST (baseSize 0x1fe: 255 pages, enabled, holes
 *     counted, not AGP), the threshold 0x1e8 (0x122 on a Banshee); the
 *     read-back accepts only that state;
 *   - packet-1 headers for the registers the HAL writes (fbzMode 0x10221,
 *     TMU0 textureMode 0x11601, the TMU0|TMU1 nopCMD 0x13241, the 32-entry
 *     fog table 0x2082c1), and every header the chip could misread refused;
 *   - packet-3 headers: sSetupMode [19:16] at header [25:22] (GL5 fxcmd.h
 *     SSTCP_PKT3_SMODE_SHIFT, 86Box) - 0x0183fcc3 / 0x0180fcc3, NEVER
 *     0x1800fcc3 (the spec text's "27:10" read as setupMode << 10, which puts
 *     the cull bits into bit 28 = packed colour); the vertex words a header
 *     announces (a model of the decoder) are exactly what vcr_vtxplan.h's
 *     builder sends, for every parameter mask the transport accepts;
 *   - the packer: adjacent ascending registers merged, the input order kept
 *     (decoded back, write for write, for 20000 random stages);
 *   - the ring against a MODEL CHIP that fetches behind the writer, follows
 *     the JMP and checks every dword's sequence number: no unread dword is
 *     ever overwritten, nothing is fetched twice or out of order, the reader is
 *     never ahead of the writer, a stalled chip is a STALL (never a write), and
 *     a drain ends with the read pointer at the write position - at every
 *     reader speed, across thousands of laps' worth of wraps;
 *   - the drain's budget (review 2026-12-22, vcr_cf_drain_budget): a chip that
 *     fetches a whole lap slower than one VCR_CF_SPIN_CAP of reads DRAINS (the
 *     build before the review called it a wedge - an engine reset mid-frame),
 *     a standing one fails after exactly VCR_CF_SPIN_CAP reads, one that stops
 *     part-way VCR_CF_SPIN_CAP reads after its last progress, and one that
 *     creeps without arriving at VCR_CF_DRAIN_CAP; the bytes outstanding
 *     (vcr_cf_outstanding) are 0 when drained and fall at every step the chip
 *     takes, the JMP included;
 *   - the arm decision's order (the cheap tests first, a foreign FIFO never
 *     re-initialised), the layout test, and the per-chip switch bits.
 * tests/python/test_vcr_kmd_cmdfifo.py pins the wiring in the true sources and
 * runs the TRUE triangle emitter (vcrdd_3d.c tri_pk3) against the direct path.
 */
#include <string.h>
#include <stdlib.h>
#include "munit.h"
#include "../../voodoo-cleanroom/vcr-kmd/include/vcr_cmdfifo.h"
#include "../../voodoo-cleanroom/vcr-kmd/include/vcr_vtxplan.h"
#include "../../voodoo-cleanroom/vcr-kmd/include/vcr_ddheap.h"

/* ---- constants ---------------------------------------------------------------- */

TEST(the_window_is_glides_and_the_heap_floor_is_past_it) {
    CHECK_EQ_U(VCR_CF_BASE, 0x18000u);              /* minihwc.c: a 96 KB pad below */
    CHECK_EQ_U(VCR_CF_SIZE, 0xff000u);              /* MAXFIFOSIZE_16MB: 255 pages */
    CHECK_EQ_U(VCR_CF_HEAP_FLOOR, 0x118000u);       /* tramOffset 0x117000 + a page */
    CHECK(VCR_CF_HEAP_FLOOR >= VCR_CF_BASE + VCR_CF_SIZE, "no surface inside the ring");
    CHECK(VCR_CF_HEAP_FLOOR > VCR_DD_HEAP_FLOOR, "the ring's floor is above DdHeapFloor's page");
    CHECK_EQ_U(VCR_CF_END_ADJUST, 32u);             /* fifo.c FIFO_END_ADJUST */
    CHECK_EQ_U(VCR_CF_THRESH, 0x1e8u);              /* (0xf << 5) | 8 */
    CHECK_EQ_U(VCR_CF_THRESH_H3, 0x122u);           /* (0x9 << 5) | 2 */
    CHECK_EQ_U(VCR_CF_PACK_MAX, 2u * VCR_CF_STAGE_MAX);
    CHECK(VCR_CF_MAX_REQ < VCR_CF_SIZE - VCR_CF_END_ADJUST, "a lap holds any request");
    /* the CMDAGP block, h3regs.h SstCRegs */
    CHECK_EQ_U(VCR_CF_BASEADDR0, 0x80020u);
    CHECK_EQ_U(VCR_CF_BASESIZE0, 0x80024u);
    CHECK_EQ_U(VCR_CF_BUMP0, 0x80028u);
    CHECK_EQ_U(VCR_CF_READPTRL0, 0x8002cu);
    CHECK_EQ_U(VCR_CF_READPTRH0, 0x80030u);
    CHECK_EQ_U(VCR_CF_AMIN0, 0x80034u);
    CHECK_EQ_U(VCR_CF_AMAX0, 0x8003cu);
    CHECK_EQ_U(VCR_CF_DEPTH0, 0x80044u);
    CHECK_EQ_U(VCR_CF_HOLES0, 0x80048u);
    CHECK_EQ_U(VCR_CF_BASESIZE1, 0x80054u);
    CHECK_EQ_U(VCR_CF_THRESHREG, 0x80080u);
}

/* ---- the arm --------------------------------------------------------------------- */

TEST(the_init_stores_are_glides_in_glides_order_enable_last) {
    static const unsigned want[10][2] = {
        { 0x80024u, 0x0u },         /* the FIFO off first */
        { 0x80020u, 0x18u },        /* baseAddrL: the base's page */
        { 0x8002cu, 0x18000u },     /* readPtrL at the base */
        { 0x80030u, 0x0u },
        { 0x80034u, 0x17ffcu },     /* aMin = aMax = base - 4: nothing written yet */
        { 0x8003cu, 0x17ffcu },
        { 0x80044u, 0x0u },         /* depth */
        { 0x80048u, 0x0u },         /* holeCount */
        { 0x80080u, 0x1e8u },       /* cmdFifoThresh */
        { 0x80024u, 0x1feu },       /* baseSize: 255 pages, enable - LAST */
    };
    vcr_regw w[16];
    unsigned n = vcr_cf_init_seq(VCR_CF_BASE, VCR_CF_SIZE, VCR_CF_THRESH, w), i, enables = 0;
    CHECK_EQ_U(n, 10u);
    for (i = 0; i < n && i < 10; i++) {
        CHECK_EQ_U(w[i].off, want[i][0]);
        CHECK_EQ_U(w[i].val, want[i][1]);
        if (w[i].off == VCR_CF_BASESIZE0 && (w[i].val & VCR_CMDFIFO_EN))
            enables++;
    }
    CHECK_EQ_U(enables, 1u);
    CHECK(w[n - 1].off == VCR_CF_BASESIZE0 && (w[n - 1].val & VCR_CMDFIFO_EN), "the enable is the last store");
    CHECK_EQ_U(vcr_cf_basesize(VCR_CF_SIZE), 0x1feu);
    CHECK((vcr_cf_basesize(VCR_CF_SIZE) & (VCR_CF_SIZE_BIT_AGP | VCR_CF_SIZE_BIT_NOHOLES)) == 0,
          "not AGP, holes counted");
    /* a Banshee's threshold */
    n = vcr_cf_init_seq(VCR_CF_BASE, VCR_CF_SIZE, VCR_CF_THRESH_H3, w);
    CHECK_EQ_U(w[8].val, 0x122u);
}

TEST(the_read_back_accepts_only_the_state_written) {
    CHECK(vcr_cf_init_ok(0x18000u, 0, 0x1feu, VCR_CF_BASE, VCR_CF_SIZE), "as written");
    CHECK(!vcr_cf_init_ok(0x18004u, 0, 0x1feu, VCR_CF_BASE, VCR_CF_SIZE), "read pointer moved");
    CHECK(!vcr_cf_init_ok(0xffffffffu, 0, 0x1feu, VCR_CF_BASE, VCR_CF_SIZE), "a dead bus");
    CHECK(!vcr_cf_init_ok(0x18000u, 1, 0x1feu, VCR_CF_BASE, VCR_CF_SIZE), "something queued");
    CHECK(!vcr_cf_init_ok(0x18000u, 0, 0x0feu, VCR_CF_BASE, VCR_CF_SIZE), "not enabled");
    CHECK(!vcr_cf_init_ok(0x18000u, 0, 0x3feu, VCR_CF_BASE, VCR_CF_SIZE), "AGP set");
    CHECK(!vcr_cf_init_ok(0x18000u, 0, 0x5feu, VCR_CF_BASE, VCR_CF_SIZE), "holes off");
}

/* ---- packets -------------------------------------------------------------------- */

TEST(packet_one_headers) {
    unsigned off;
    CHECK_EQ_U(vcr_cf_pk1(V3D_FBZMODE, 1, 0), 0x10221u);
    CHECK_EQ_U(vcr_cf_pk1(V3D_TMU0 + V3D_TEXTUREMODE, 1, 0), 0x11601u);
    CHECK_EQ_U(vcr_cf_pk1(V3D_TMU01 + V3D_NOPCMD, 1, 0), 0x13241u);
    CHECK_EQ_U(vcr_cf_pk1(V3D_FOGTABLE, 32, 1), 0x2082c1u);
    /* the register base field [14:3]: chip field [10:8], register [7:0] */
    for (off = 0; off < 0x2000u; off += 4) {
        unsigned h = vcr_cf_pk1(off, 1, 0);
        CHECK((h & 7u) == 1u, "type 1");
        CHECK(((h >> 3) & 0xfffu) == (off >> 2), "the register base is off >> 2");
        CHECK(((h >> 3) & 0xffu) == ((off >> 2) & 0xffu) && ((h >> 11) & 7u) == ((off >> 10) & 7u),
              "register and chip field");
        CHECK(!(h & (1u << 14)), "never the 2D bit");
    }
    /* refused: 0, never a valid header */
    CHECK_EQ_U(vcr_cf_pk1(V3D_FBZMODE + 1, 1, 0), 0u);     /* unaligned */
    CHECK_EQ_U(vcr_cf_pk1(0x2000u, 1, 0), 0u);             /* the 2D bit */
    CHECK_EQ_U(vcr_cf_pk1(0x100070u, 1, 0), 0u);           /* a 2D register */
    CHECK_EQ_U(vcr_cf_pk1(V3D_FBZMODE, 0, 0), 0u);         /* no count */
    CHECK_EQ_U(vcr_cf_pk1(V3D_FBZMODE, 0x10000u, 0), 0u);  /* a count over 16 bits */
    CHECK_EQ_U(vcr_cf_pk1(0x3fcu, 2, 1), 0u);              /* a run past register 0xff */
    CHECK_EQ_U(vcr_cf_pk1(0x3fcu, 1, 1), (1u << 16) | (1u << 15) | (0x3fcu << 1) | 1u);
}

TEST(packet_three_headers_carry_setupmode_19_16_at_25_22) {
    unsigned full = 0xffu | SM_CULL | SM_CULL_NEGATIVE;
    unsigned d3d = SM_RGB | SM_A | SM_Z | SM_WFBI | SM_W0 | SM_ST0 | SM_CULL | SM_CULL_NEGATIVE;
    unsigned h = vcr_cf_pk3(full, 3, VCR_CF_PK3_INDEPENDENT, 0);
    CHECK_EQ_U(h, 0x0183fcc3u);
    h = vcr_cf_pk3(d3d, 3, VCR_CF_PK3_INDEPENDENT, 0);
    CHECK_EQ_U(h, 0x0180fcc3u);
    /* old-buggy: the spec text's "27:10" taken as setupMode << 10 */
    CHECK(h != (((d3d << 10) | (3u << 6) | 3u) & 0xffffffffu), "not setupMode << 10");
    CHECK(((d3d << 10) | (3u << 6) | 3u) == 0x1800fcc3u, "which is this value");
    CHECK(!(h & VCR_CF_PK3_PACKED), "the cull bits never reach bit 28");
    CHECK_EQ_U(vcr_cf_pk3(d3d, 3, 0, 1), 0x0180fcc3u | VCR_CF_PK3_PACKED);
    CHECK_EQ_U((h >> 6) & 0xfu, 3u);                /* three vertices */
    CHECK_EQ_U((h >> 3) & 7u, 0u);                  /* code 000: independent triangles */
    CHECK_EQ_U(h & 7u, 3u);
    CHECK_EQ_U((h >> 10) & 0xffu, d3d & 0xffu);     /* the parameter mask */
    CHECK_EQ_U((h >> 22) & 0xfu, (d3d >> 16) & 0xfu);
    CHECK_EQ_U(vcr_cf_pk3(d3d, 0, 0, 0), 0u);
    CHECK_EQ_U(vcr_cf_pk3(d3d, 16, 0, 0), 0u);
    CHECK_EQ_U(vcr_cf_pk3(d3d, 15, 0, 0) >> 6 & 0xfu, 15u);
    CHECK_EQ_U(vcr_cf_pk3(d3d, 3, 8, 0), 0u);
}

/* the decoder's view (spec 13.1.6, 86Box vid_voodoo_fifo.c): the words a
 * packet-3 vertex carries for a parameter mask - the packed colour read only
 * with the RGB bit, as one ARGB word */
static unsigned decoder_words(unsigned mask, unsigned packed)
{
    unsigned n = 2;
    if (packed)
        n += (mask & SM_RGB) ? 1u : 0u;
    else
        n += ((mask & SM_RGB) ? 3u : 0u) + ((mask & SM_A) ? 1u : 0u);
    n += (mask & SM_Z) ? 1u : 0u;
    n += (mask & SM_WFBI) ? 1u : 0u;
    n += (mask & SM_W0) ? 1u : 0u;
    n += (mask & SM_ST0) ? 2u : 0u;
    n += (mask & SM_W1) ? 1u : 0u;
    n += (mask & SM_ST1) ? 2u : 0u;
    return n;
}

TEST(a_header_announces_exactly_the_words_the_builder_sends) {
    unsigned sm, packed, accepted = 0, refused = 0;
    for (packed = 0; packed < 2; packed++)
        for (sm = 0; sm < 256; sm++) {
            unsigned reg[VCR_VTX_WORDS_MAX], n = vcr_vtx_layout(sm, packed, reg), i;
            for (i = 1; i < n; i++)
                CHECK(reg[i] > reg[i - 1], "packet 3's order is the setup registers' ascending order");
            if (!vcr_cf_pk3_ok(sm | SM_CULL, sm, packed)) {
                refused++;
                /* refused only for a packed colour with one of RGB, A */
                CHECK(packed && ((sm & (SM_RGB | SM_A)) == SM_RGB || (sm & (SM_RGB | SM_A)) == SM_A),
                      "refused only for a half packed colour");
                continue;
            }
            accepted++;
            CHECK_EQ_U(vcr_vtx_words(sm, packed), decoder_words(sm, packed));
        }
    CHECK_EQ_U(accepted, 512u - 128u);
    CHECK_EQ_U(refused, 128u);
}

TEST(packet_three_carries_the_states_setupmode_or_nothing) {
    unsigned sm = SM_RGB | SM_A | SM_Z | SM_WFBI | SM_W0 | SM_ST0;
    CHECK(vcr_cf_pk3_ok(sm | SM_CULL | SM_CULL_NEGATIVE, sm, 0), "the HAL's usual state");
    CHECK(vcr_cf_pk3_ok(sm | SM_FAN | SM_NO_PINGPONG, sm, 1), "every bit packet 3 carries");
    CHECK(!vcr_cf_pk3_ok(sm | (1u << 20), sm, 0), "a bit packet 3 cannot carry");
    CHECK(!vcr_cf_pk3_ok(sm | (1u << 8), sm, 0), "bit 8 either");
    CHECK(!vcr_cf_pk3_ok(sm, sm & ~SM_ST0, 0), "the plan's mask is not the state's");
    CHECK(!vcr_cf_pk3_ok(sm & ~SM_A, sm & ~SM_A, 1), "packed with RGB alone");
    CHECK(!vcr_cf_pk3_ok(sm & ~SM_RGB, sm & ~SM_RGB, 1), "packed with A alone");
    CHECK(vcr_cf_pk3_ok(sm & ~SM_A, sm & ~SM_A, 0), "floats with RGB alone");
    CHECK(vcr_cf_pk3_ok(sm & ~(SM_RGB | SM_A), sm & ~(SM_RGB | SM_A), 1), "packed, no colour");
}

/* packet 0: [2:0] = 0, [5:3] the function (3 = JMP to local memory), the
 * address [25:2] in [29:6] - i.e. a dword address << 4 */
TEST(the_jump_is_packet_zero_code_three) {
    CHECK_EQ_U(vcr_cf_jmp(VCR_CF_BASE), 0x00180018u);
    CHECK_EQ_U(vcr_cf_jmp(VCR_CF_BASE) & 7u, 0u);           /* packet 0 */
    CHECK_EQ_U((vcr_cf_jmp(VCR_CF_BASE) >> 3) & 7u, 3u);    /* JMP to local memory */
    CHECK_EQ_U((vcr_cf_jmp(VCR_CF_BASE) >> 6) << 2, VCR_CF_BASE);
    CHECK_EQ_U(vcr_cf_jmp(VCR_CF_BASE) & 0x3fu, 0x18u);
}

/* ---- the packer ----------------------------------------------------------------- */

/* the chip's view of a packet-1 stream: the writes it makes, in order */
static unsigned decode_pk1(const vcr_u32 *p, unsigned ndw, vcr_regw *out, unsigned max)
{
    unsigned i = 0, n = 0, k, cnt, inc, base;
    while (i < ndw) {
        vcr_u32 h = p[i++];
        if ((h & 7u) != 1u || (h & (1u << 14)))
            return 0xffffffffu;
        cnt = h >> 16;
        inc = (h >> 15) & 1u;
        base = ((h >> 3) & 0xfffu) << 2;
        for (k = 0; k < cnt; k++) {
            if (i >= ndw || n >= max)
                return 0xffffffffu;
            out[n].off = base + (inc ? 4u * k : 0u);
            out[n].val = p[i++];
            n++;
        }
    }
    return n;
}

TEST(the_packer_keeps_every_write_in_order) {
    /* VcrDd3dState's first eight: c0/c1 merged, nothing else adjacent */
    static const unsigned state[8] = { V3D_FBZCOLORPATH, V3D_FBZMODE, V3D_ALPHAMODE, V3D_FOGMODE,
                                       V3D_FOGCOLOR, V3D_C0, V3D_C1, V3D_SSETUPMODE };
    vcr_regw w[VCR_CF_STAGE_MAX], back[VCR_CF_STAGE_MAX];
    vcr_u32 out[VCR_CF_PACK_MAX];
    unsigned i, n, ndw, iter;
    for (i = 0; i < 8; i++) {
        w[i].off = state[i];
        w[i].val = 0x1000u + i;
    }
    ndw = vcr_cf_pack(w, 8, out);
    CHECK_EQ_U(ndw, 8u + 7u);                       /* 7 packets: c0 c1 one */
    CHECK_EQ_U(vcr_cf_pack_size(w, 8), ndw);
    CHECK_EQ_U(decode_pk1(out, ndw, back, VCR_CF_STAGE_MAX), 8u);
    CHECK(!memcmp(back, w, 8 * sizeof w[0]), "the same writes, in order");
    CHECK_EQ_U(out[0], vcr_cf_pk1(V3D_FBZCOLORPATH, 1, 0));
    /* the fog table: one packet of 32 */
    for (i = 0; i < 32; i++) {
        w[i].off = V3D_FOGTABLE + 4 * i;
        w[i].val = i * 0x01010101u;
    }
    ndw = vcr_cf_pack(w, 32, out);
    CHECK_EQ_U(ndw, 33u);
    CHECK_EQ_U(out[0], 0x2082c1u);
    /* a vertex, as the direct path stages it when packet 3 cannot carry it:
     * sVx sVy | sRed .. sTow0 (sARGB, 0x26c, lies between) | sDrawTriCMD -
     * three packets */
    n = 0;
    {
        unsigned reg[VCR_VTX_WORDS_MAX], nw = vcr_vtx_layout(0x3fu, 0, reg);
        for (i = 0; i < nw; i++) {
            w[n].off = reg[i];
            w[n++].val = i;
        }
        w[n].off = V3D_SDRAWTRICMD;
        w[n++].val = 0;
    }
    ndw = vcr_cf_pack(w, n, out);
    CHECK_EQ_U(n, 12u);
    CHECK_EQ_U(ndw, n + 3u);
    CHECK_EQ_U(out[0], vcr_cf_pk1(V3D_SVX, 2, 1));
    CHECK_EQ_U(out[3], vcr_cf_pk1(V3D_SRED, 9, 1));
    CHECK_EQ_U(out[13], vcr_cf_pk1(V3D_SDRAWTRICMD, 1, 0));
    /* a write no packet carries: refused whole */
    w[3].off = 0x2000u;
    CHECK_EQ_U(vcr_cf_pack(w, n, out), 0u);
    CHECK_EQ_U(vcr_cf_pack_size(w, n), 0u);
    /* the same register twice: two packets, never one "inc 0" run that would
     * reorder nothing but hide a write */
    w[0].off = V3D_FBZMODE; w[0].val = 1;
    w[1].off = V3D_FBZMODE; w[1].val = 2;
    ndw = vcr_cf_pack(w, 2, out);
    CHECK_EQ_U(ndw, 4u);
    CHECK_EQ_U(decode_pk1(out, ndw, back, 4), 2u);
    CHECK(back[0].val == 1 && back[1].val == 2, "both writes, in order");
    /* a run never crosses into the next chip field */
    w[0].off = 0x3fcu; w[0].val = 1;
    w[1].off = 0x400u; w[1].val = 2;
    CHECK_EQ_U(vcr_cf_pack(w, 2, out), 4u);
    /* random stages: decoded back write for write; never past PACK_MAX */
    srand(47);
    for (iter = 0; iter < 20000; iter++) {
        unsigned cnt = 1u + (unsigned)rand() % VCR_CF_STAGE_MAX, got;
        for (i = 0; i < cnt; i++) {
            unsigned r = (unsigned)rand() % 4u;
            if (i && r < 2)             /* often the next register, as the HAL writes */
                w[i].off = (w[i - 1].off + 4u) & 0x1ffcu;
            else
                w[i].off = ((unsigned)rand() % 0x800u) << 2;
            w[i].val = (vcr_u32)rand() ^ ((vcr_u32)rand() << 16);
        }
        ndw = vcr_cf_pack(w, cnt, out);
        CHECK(ndw > cnt && ndw <= VCR_CF_PACK_MAX, "a header per packet, never past PACK_MAX");
        CHECK_EQ_U(vcr_cf_pack_size(w, cnt), ndw);
        got = decode_pk1(out, ndw, back, VCR_CF_STAGE_MAX);
        CHECK_EQ_U(got, cnt);
        if (got == cnt && memcmp(back, w, cnt * sizeof w[0])) {
            CHECK(0, "a random stage decoded to other writes");
            break;
        }
    }
}

/* ---- the ring against a model chip ------------------------------------------------ */

#define RDW (VCR_CF_SIZE / 4u)
enum { FREE = 0, DATA = 1, JUMP = 2 };

typedef struct chip {
    unsigned char st[RDW];      /* per dword of the ring */
    unsigned seq[RDW];          /* DATA: the order it was written in */
    unsigned rpos;              /* the fetch position, bytes from the base */
    unsigned next_read;         /* the sequence number the next fetch must carry */
    unsigned speed;             /* dwords fetched per tick; 0 = stalled */
    unsigned fetched, jumps, bad;
} chip;

static chip CH;

/* one tick: fetch up to `speed` dwords, stopping at a dword not yet written
 * (hole counting: the chip never runs past the writes) */
static void chip_tick(chip *c)
{
    unsigned k;
    for (k = 0; k < c->speed; k++) {
        unsigned d = c->rpos >> 2;
        if (c->st[d] == FREE)
            return;
        if (c->st[d] == JUMP) {
            c->st[d] = FREE;
            c->rpos = 0;
            c->jumps++;
            continue;
        }
        if (c->seq[d] != c->next_read)
            c->bad++;
        c->next_read++;
        c->st[d] = FREE;
        c->rpos += 4;
        c->fetched++;
        if (c->rpos >= VCR_CF_SIZE)
            c->bad++;               /* ran off the end: a missing JMP */
    }
}

typedef struct writer {
    vcr_cf_ring r;
    unsigned next_write, overwrites, polls, wraps, stalls, implausible;
} writer;

/* the transport's room loop (display/vcrdd_cmdfifo.c cf_ring_begin), against
 * the model: 1 = written, 0 = stalled (no room after `budget` polls) */
static int write_req(writer *w, chip *c, unsigned nbytes, unsigned budget)
{
    int wrapped = 0;
    for (;;) {
        int r = vcr_cf_check(&w->r, nbytes);
        if (r == VCR_CF_OK)
            break;
        if (r == VCR_CF_TOOBIG)
            return -1;
        if (r == VCR_CF_WRAP) {
            unsigned d = w->r.wofs >> 2;
            if (wrapped)
                return -1;
            if (c->st[d] != FREE)
                w->overwrites++;
            c->st[d] = JUMP;
            vcr_cf_wrap(&w->r);
            w->wraps++;
            wrapped = 1;
            continue;
        }
        /* STALL: poll the read pointer */
        if (!budget--) {
            w->stalls++;
            return 0;
        }
        chip_tick(c);
        w->polls++;
        {
            vcr_u32 rp = VCR_CF_BASE + c->rpos;
            if (!vcr_cf_readptr_sane(&w->r, rp) || !vcr_cf_readptr_plausible(&w->r, rp))
                w->implausible++;
            vcr_cf_update_read(&w->r, rp);
        }
    }
    {
        unsigned i, d = w->r.wofs >> 2;
        for (i = 0; i < nbytes / 4; i++) {
            if (c->st[d + i] != FREE)
                w->overwrites++;
            c->st[d + i] = DATA;
            c->seq[d + i] = w->next_write++;
        }
    }
    vcr_cf_advance(&w->r, nbytes);
    return 1;
}

/* the drain (cf: VcrDdCfDrain): poll until the read pointer is at the write
 * position */
static int drain(writer *w, chip *c, unsigned budget)
{
    for (;;) {
        vcr_u32 rp;
        chip_tick(c);
        rp = VCR_CF_BASE + c->rpos;
        if (!vcr_cf_readptr_plausible(&w->r, rp))
            w->implausible++;
        vcr_cf_update_read(&w->r, rp);
        if (vcr_cf_drained(&w->r, rp))
            return 1;
        if (!budget--)
            return 0;
    }
}

/* the drain as display/vcrdd_cmdfifo.c VcrDdCfDrain runs it since the
 * 2026-12-22 review, against the model: the chip fetches `speed` dwords every
 * `every` reads and stops for good once it has fetched `stop` (0 = never);
 * one read a poll (the driver's cf_readptr spends two or more - the budgets
 * count reads either way). `restart` 0 is the build before the review: one
 * VCR_CF_SPIN_CAP for the whole wait. 1 = drained, 0 = failed; *reads = the
 * reads it spent */
static int drain_budgeted(writer *w, chip *c, unsigned every, unsigned stop, int restart,
                          unsigned *reads)
{
    vcr_u32 budget = VCR_CF_SPIN_CAP, total = VCR_CF_DRAIN_CAP, had;
    vcr_i32 left = vcr_cf_outstanding(&w->r), last = left;
    unsigned n = 0;
    for (;;) {
        vcr_u32 rp;
        vcr_i32 now;
        had = budget;
        if (!budget) {                  /* cf_readptr: the budget ran out first */
            *reads = n;
            return 0;
        }
        budget--;
        n++;
        if (n % every == 0)
            chip_tick(c);
        if (stop && c->fetched >= stop)
            c->speed = 0;
        rp = VCR_CF_BASE + c->rpos;
        total -= had - budget;
        if (!vcr_cf_readptr_plausible(&w->r, rp))
            w->implausible++;
        vcr_cf_update_read(&w->r, rp);
        now = vcr_cf_outstanding(&w->r);
        if (now > last || now < 0)
            w->implausible++;           /* the count never grows during a drain */
        last = now;
        if (vcr_cf_drained(&w->r, rp)) {
            *reads = n;
            return 1;
        }
        if (restart)
            budget = vcr_cf_drain_budget(&w->r, &left, budget, total);
        if (budget > total)
            w->implausible++;           /* the invariant the helper keeps */
    }
}

/* a lap queued behind a stalled chip, from a fresh ring: the bytes written */
static unsigned fill_lap(writer *w)
{
    unsigned written = 0;
    memset(&CH, 0, sizeof CH);
    memset(w, 0, sizeof *w);
    vcr_cf_reset(&w->r, VCR_CF_BASE, VCR_CF_SIZE);
    while (write_req(w, &CH, 4096, 1) == 1)
        written += 4096;
    return written;
}

static void ring_run(unsigned speed, unsigned reqs, unsigned seed, unsigned maxreq)
{
    writer w;
    unsigned i, tick = 0;
    memset(&CH, 0, sizeof CH);
    memset(&w, 0, sizeof w);
    CH.speed = speed;
    vcr_cf_reset(&w.r, VCR_CF_BASE, VCR_CF_SIZE);
    srand(seed);
    for (i = 0; i < reqs; i++) {
        unsigned nbytes = 4u * (1u + (unsigned)rand() % (maxreq / 4u));
        int r = write_req(&w, &CH, nbytes, 4u * RDW);
        CHECK_EQ_I(r, 1);
        /* the first fault ends the run: a broken model must FAIL, not spin
         * a million polls on every request that follows */
        if (r != 1 || w.overwrites || w.implausible || CH.bad)
            break;
        if (++tick % 3 == 0)
            chip_tick(&CH);
    }
    CHECK_EQ_U(drain(&w, &CH, 4u * RDW), 1u);
    CHECK_EQ_U(w.overwrites, 0u);
    CHECK_EQ_U(w.implausible, 0u);
    CHECK_EQ_U(CH.bad, 0u);
    CHECK_EQ_U(CH.next_read, w.next_write);         /* everything fetched, once, in order */
    CHECK_EQ_U(CH.jumps, w.wraps);
    CHECK_EQ_U(w.wraps, w.r.laps);
}

TEST(the_ring_never_overwrites_what_the_chip_has_not_read) {
    ring_run(1, 30000, 1, 4096);        /* a slow chip: the writer waits on it */
    ring_run(7, 60000, 2, 4096);
    ring_run(64, 60000, 3, 512);
    ring_run(1000000, 200000, 4, 4096); /* a chip that keeps up: never a poll needed? still safe */
    ring_run(3, 100000, 5, 160);        /* triangle-sized packets (1 + 3 x 14 dwords at most) */
}

TEST(a_stalled_chip_is_a_stall_never_a_write) {
    writer w;
    unsigned i, written = 0;
    int r = 1;
    memset(&CH, 0, sizeof CH);
    memset(&w, 0, sizeof w);
    CH.speed = 0;
    vcr_cf_reset(&w.r, VCR_CF_BASE, VCR_CF_SIZE);
    for (i = 0; i < 2 * RDW && r == 1; i++) {
        r = write_req(&w, &CH, 4096, 50);
        if (r == 1)
            written += 4096;
    }
    CHECK_EQ_I(r, 0);
    CHECK_EQ_U(w.overwrites, 0u);
    CHECK(written <= VCR_CF_SIZE - VCR_CF_END_ADJUST - VCR_CF_MARGIN, "never past the margin");
    CHECK(written + 4096 > VCR_CF_SIZE - VCR_CF_END_ADJUST - VCR_CF_MARGIN, "and used the lap");
    CHECK_EQ_U(w.stalls, 1u);
    /* the chip comes back: the same request goes in, nothing lost */
    CH.speed = 1000000;
    CHECK_EQ_I(write_req(&w, &CH, 4096, 50), 1);
    CHECK_EQ_U(drain(&w, &CH, 1000), 1u);
    CHECK_EQ_U(CH.next_read, w.next_write);
    CHECK_EQ_U(CH.bad + w.overwrites, 0u);
}

TEST(the_room_model_at_its_edges) {
    vcr_cf_ring r;
    vcr_cf_reset(&r, VCR_CF_BASE, VCR_CF_SIZE);
    CHECK_EQ_U(r.jmp, 0x00180018u);
    CHECK_EQ_I(r.room_end, (int)(VCR_CF_SIZE - VCR_CF_END_ADJUST));
    CHECK_EQ_I(r.room_read, (int)(VCR_CF_SIZE - VCR_CF_END_ADJUST - VCR_CF_MARGIN));
    CHECK_EQ_I(vcr_cf_check(&r, 0), VCR_CF_TOOBIG);
    CHECK_EQ_I(vcr_cf_check(&r, 2), VCR_CF_TOOBIG);
    CHECK_EQ_I(vcr_cf_check(&r, VCR_CF_MAX_REQ + 4), VCR_CF_TOOBIG);
    CHECK_EQ_I(vcr_cf_check(&r, VCR_CF_MAX_REQ), VCR_CF_OK);
    /* the read pointer: inside the ring, aligned */
    CHECK(vcr_cf_readptr_sane(&r, VCR_CF_BASE), "the base");
    CHECK(vcr_cf_readptr_sane(&r, VCR_CF_BASE + VCR_CF_SIZE - 4), "the last dword");
    CHECK(!vcr_cf_readptr_sane(&r, VCR_CF_BASE + VCR_CF_SIZE), "past the end");
    CHECK(!vcr_cf_readptr_sane(&r, VCR_CF_BASE - 4), "below");
    CHECK(!vcr_cf_readptr_sane(&r, VCR_CF_BASE + 2), "unaligned");
    CHECK(!vcr_cf_readptr_sane(&r, 0xffffffffu), "a dead bus");
    /* ahead of the writer: implausible */
    vcr_cf_advance(&r, 64);
    CHECK(vcr_cf_readptr_plausible(&r, VCR_CF_BASE + 64), "at the writer");
    CHECK(!vcr_cf_readptr_plausible(&r, VCR_CF_BASE + 68), "past the writer");
    /* the drain after a wrap with nothing since: the base, not the jump */
    vcr_cf_update_read(&r, VCR_CF_BASE + 64);
    while (vcr_cf_check(&r, 4096) == VCR_CF_OK) {
        vcr_cf_advance(&r, 4096);
        vcr_cf_update_read(&r, VCR_CF_BASE + r.wofs);
    }
    CHECK_EQ_I(vcr_cf_check(&r, 4096), VCR_CF_WRAP);
    {
        vcr_u32 jmp_at = VCR_CF_BASE + r.wofs;
        vcr_cf_wrap(&r);
        CHECK_EQ_U(r.wofs, 0u);
        CHECK(!vcr_cf_drained(&r, jmp_at), "the chip still at the JMP has not drained");
        CHECK(vcr_cf_readptr_plausible(&r, jmp_at), "but it is where it may be");
        CHECK(vcr_cf_drained(&r, VCR_CF_BASE), "through the JMP: drained");
        vcr_cf_update_read(&r, VCR_CF_BASE);
        CHECK_EQ_I(r.room_read, (int)(VCR_CF_SIZE - VCR_CF_END_ADJUST - VCR_CF_MARGIN));
    }
    /* the 64K-dword fence rule */
    r.since_fence = VCR_CF_FENCE_DW - 10;
    CHECK(!vcr_cf_fence_due(&r, 10), "exactly 64K");
    CHECK(vcr_cf_fence_due(&r, 11), "one over");
}

/* ---- the arm decision, the layout, the switch ------------------------------------- */

TEST(the_drains_budget_restarts_only_on_progress) {
    vcr_cf_ring r, bad;
    vcr_i32 left, l2;
    /* the bounds: 8 SPIN_CAPs, about 10 s at .124's ~0.6 us a read - a third
     * of XP's display watchdog (V56K-SLI-FINDINGS section 22) */
    CHECK_EQ_U(VCR_CF_SPIN_CAP, 2000000u);
    CHECK_EQ_U(VCR_CF_DRAIN_CAP, 16000000u);
    vcr_cf_reset(&r, VCR_CF_BASE, VCR_CF_SIZE);
    CHECK_EQ_I(vcr_cf_outstanding(&r), 0);
    vcr_cf_advance(&r, 4096);
    CHECK_EQ_I(vcr_cf_outstanding(&r), 4096);
    left = vcr_cf_outstanding(&r);
    /* the chip stood: the budget runs on down */
    CHECK_EQ_U(vcr_cf_drain_budget(&r, &left, 17, 1000), 17u);
    CHECK_EQ_I(left, 4096);
    /* 64 bytes nearer: a fresh SPIN_CAP */
    vcr_cf_update_read(&r, VCR_CF_BASE + 64);
    CHECK_EQ_I(vcr_cf_outstanding(&r), 4096 - 64);
    CHECK_EQ_U(vcr_cf_drain_budget(&r, &left, 17, VCR_CF_DRAIN_CAP - 100), VCR_CF_SPIN_CAP);
    CHECK_EQ_I(left, 4096 - 64);
    /* the same place again: no restart */
    CHECK_EQ_U(vcr_cf_drain_budget(&r, &left, 5, VCR_CF_DRAIN_CAP - 105), 5u);
    /* progress with less than a SPIN_CAP of the cap left: only the cap's rest */
    vcr_cf_update_read(&r, VCR_CF_BASE + 128);
    CHECK_EQ_U(vcr_cf_drain_budget(&r, &left, 5, 1234), 1234u);
    CHECK_EQ_U(vcr_cf_drain_budget(&r, &left, 0, 0), 0u);      /* and none once it is spent */
    /* a pointer credited past the writer (negative) is never progress */
    bad = r;
    l2 = left;
    bad.room_read = (vcr_i32)(vcr_cf_lap(&bad) - VCR_CF_MARGIN) + 8;
    CHECK_EQ_I(vcr_cf_outstanding(&bad), -8);
    CHECK_EQ_U(vcr_cf_drain_budget(&bad, &l2, 9, 1000), 9u);
    CHECK_EQ_I(l2, left);
    /* across the JMP: the tail it skips counts until the chip jumps, and the
     * jump is progress */
    vcr_cf_reset(&r, VCR_CF_BASE, VCR_CF_SIZE);
    while (vcr_cf_check(&r, 4096) == VCR_CF_OK) {
        vcr_cf_advance(&r, 4096);
        vcr_cf_update_read(&r, VCR_CF_BASE + r.wofs);
    }
    CHECK_EQ_I(vcr_cf_outstanding(&r), 0);
    {
        vcr_u32 jmp_at = VCR_CF_BASE + r.wofs, tail = vcr_cf_lap(&r) - r.wofs;
        vcr_cf_wrap(&r);
        vcr_cf_advance(&r, 64);
        CHECK_EQ_I(vcr_cf_outstanding(&r), (vcr_i32)(tail + 64));
        left = vcr_cf_outstanding(&r);
        vcr_cf_update_read(&r, jmp_at);                 /* still at the JMP */
        CHECK_EQ_U(vcr_cf_drain_budget(&r, &left, 3, 1000), 3u);
        vcr_cf_update_read(&r, VCR_CF_BASE + 32);       /* through it */
        CHECK_EQ_I(vcr_cf_outstanding(&r), 32);
        CHECK_EQ_U(vcr_cf_drain_budget(&r, &left, 3, VCR_CF_DRAIN_CAP), VCR_CF_SPIN_CAP);
        CHECK_EQ_I(left, 32);
        vcr_cf_update_read(&r, VCR_CF_BASE + 64);
        CHECK(vcr_cf_drained(&r, VCR_CF_BASE + 64), "at the writer");
        CHECK_EQ_I(vcr_cf_outstanding(&r), 0);
    }
}

TEST(a_slow_chip_drains_a_standing_one_fails) {
    writer w;
    unsigned written, dw, reads = 0;
    /* a lap queued, the chip fetching one dword every 16 reads: about 4.2
     * million reads, twice one SPIN_CAP. The build before the review spent
     * ONE SPIN_CAP on the whole wait and called it a wedge */
    written = fill_lap(&w);
    dw = written / 4u;
    CHECK(written + 4096 > VCR_CF_SIZE - VCR_CF_END_ADJUST - VCR_CF_MARGIN, "a whole lap queued");
    CHECK_EQ_I(vcr_cf_outstanding(&w.r), (vcr_i32)written);
    CHECK(dw * 16u > VCR_CF_SPIN_CAP, "slower than one SPIN_CAP");
    CH.speed = 1;
    CHECK_EQ_I(drain_budgeted(&w, &CH, 16, 0, 0, &reads), 0);
    CHECK_EQ_U(reads, VCR_CF_SPIN_CAP);
    /* ... and now: drained, every dword fetched once and in order */
    written = fill_lap(&w);
    CH.speed = 1;
    CHECK_EQ_I(drain_budgeted(&w, &CH, 16, 0, 1, &reads), 1);
    CHECK_EQ_U(reads, dw * 16u);
    CHECK_EQ_U(CH.next_read, w.next_write);
    CHECK_EQ_U(CH.bad + w.overwrites + w.implausible, 0u);
    CHECK_EQ_I(vcr_cf_outstanding(&w.r), 0);
    /* a chip that stands: exactly one SPIN_CAP, nothing fetched */
    fill_lap(&w);
    CHECK_EQ_I(drain_budgeted(&w, &CH, 16, 0, 1, &reads), 0);
    CHECK_EQ_U(reads, VCR_CF_SPIN_CAP);
    CHECK_EQ_U(CH.fetched, 0u);
    /* one that stops half-way: a SPIN_CAP after its last step */
    fill_lap(&w);
    CH.speed = 1;
    CHECK_EQ_I(drain_budgeted(&w, &CH, 16, dw / 2u, 1, &reads), 0);
    CHECK_EQ_U(CH.fetched, dw / 2u);
    CHECK_EQ_U(reads, (dw / 2u) * 16u + VCR_CF_SPIN_CAP);
    CHECK_EQ_U(CH.bad + w.overwrites + w.implausible, 0u);
    /* one that creeps without arriving: the cap, to the read */
    fill_lap(&w);
    CH.speed = 1;
    CHECK(dw * 64u > VCR_CF_DRAIN_CAP, "slower than the cap");
    CHECK_EQ_I(drain_budgeted(&w, &CH, 64, 0, 1, &reads), 0);
    CHECK_EQ_U(reads, VCR_CF_DRAIN_CAP);
    CHECK(CH.fetched > 0 && CH.fetched < dw, "moving, not arrived");
    CHECK_EQ_U(CH.bad + w.overwrites + w.implausible, 0u);
}

TEST(a_slow_drain_through_the_jumps) {
    writer w;
    unsigned i, reads = 0;
    /* a ring that has wrapped many times, a lap queued, the drain slow
     * enough to need its budget restarted across the JMP */
    memset(&CH, 0, sizeof CH);
    memset(&w, 0, sizeof w);
    vcr_cf_reset(&w.r, VCR_CF_BASE, VCR_CF_SIZE);
    CH.speed = 3;
    srand(12);
    for (i = 0; i < 3000; i++) {
        vcr_i32 out;
        CHECK_EQ_I(write_req(&w, &CH, 4u * (1u + (unsigned)rand() % 1024u), 4u * RDW), 1);
        out = vcr_cf_outstanding(&w.r);
        if (out < (vcr_i32)((w.next_write - CH.next_read) * 4u) ||
            out > (vcr_i32)(VCR_CF_SIZE - VCR_CF_END_ADJUST - VCR_CF_MARGIN)) {
            CHECK(0, "the outstanding count left what the model holds");
            break;
        }
    }
    CHECK(w.wraps > 4, "wrapped");
    CH.speed = 1;
    CHECK_EQ_I(drain_budgeted(&w, &CH, 16, 0, 1, &reads), 1);
    CHECK(reads > VCR_CF_SPIN_CAP, "a wait the old single budget would have failed");
    CHECK_EQ_U(CH.next_read, w.next_write);
    CHECK_EQ_U(CH.jumps, w.wraps);
    CHECK_EQ_U(CH.bad + w.overwrites + w.implausible, 0u);
    CHECK_EQ_I(vcr_cf_outstanding(&w.r), 0);
}

TEST(the_arm_decision_cheap_tests_first) {
    unsigned on = 0x1feu, off = 0;
    CHECK_EQ_U(vcr_cf_arm_why(0, 1, 1, 4, 0, on, on, 0), VCR_CF_R_OFF);
    CHECK_EQ_U(vcr_cf_arm_why(1, 1, 1, 4, 0, on, on, 0), VCR_CF_R_FAILED);
    CHECK_EQ_U(vcr_cf_arm_why(1, 0, 1, 4, 0, on, on, 0), VCR_CF_R_OWNER);
    CHECK_EQ_U(vcr_cf_arm_why(1, 0, 0, 4, 0, on, on, 0), VCR_CF_R_SLI);
    CHECK_EQ_U(vcr_cf_arm_why(1, 0, 0, 0, 0, on, on, 0), VCR_CF_R_ENGINE);
    CHECK_EQ_U(vcr_cf_arm_why(1, 0, 0, 0, 1, on, off, 3), VCR_CF_R_FOREIGN);
    CHECK_EQ_U(vcr_cf_arm_why(1, 0, 0, 0, 1, off, on, 3), VCR_CF_R_FOREIGN);   /* cmdFifo1 too */
    CHECK_EQ_U(vcr_cf_arm_why(1, 0, 0, 0, 1, off, off, 2), VCR_CF_R_BUSY);
    CHECK_EQ_U(vcr_cf_arm_why(1, 0, 0, 0, 1, off, off, VCR_IDLE_READS), 0u);
    /* a dead bus reads all ones: the enable bit is set, so FOREIGN - refused
     * either way, and the 515/2 line carries the 0xffffffff */
    CHECK_EQ_U(vcr_cf_arm_why(1, 0, 0, 0, 1, 0xffffffffu, off, 0), VCR_CF_R_FOREIGN);
    CHECK_EQ_U(VCR_CF_R_NMAX, 9u);              /* a bit each in refused_seen */
}

TEST(the_window_must_lie_clear_of_the_desktop) {
    /* .124, one chip of 32 MB, a 1024x768x16 desktop at the top */
    CHECK(vcr_cf_layout_ok(0x2000000u - 0x180000u, 0x2000000u), "the desktop at the top");
    CHECK(vcr_cf_layout_ok(VCR_CF_HEAP_FLOOR, 0x2000000u), "exactly at the floor");
    CHECK(!vcr_cf_layout_ok(VCR_CF_HEAP_FLOOR - 0x1000u, 0x2000000u), "a desktop inside it");
    CHECK(!vcr_cf_layout_ok(0, 0x1000000u), "the desktop at 0 (the VM's layout)");
    CHECK(!vcr_cf_layout_ok(0x100000u, 0x100000u), "too little memory");
    CHECK(!vcr_cf_layout_ok(0x2000000u, 0x2000000u), "a desktop past the memory");
}

TEST(the_switch_is_a_bit_per_chip) {
    CHECK(vcr_cf_switch_on(VCR_D3DCMDFIFO_ARM, 1), "VSA-100, bit 0");
    CHECK(!vcr_cf_switch_on(VCR_D3DCMDFIFO_V3, 1), "VSA-100, bit 1 alone: off");
    CHECK(vcr_cf_switch_on(VCR_D3DCMDFIFO_V3, 0), "Banshee/Voodoo3 (86Box), bit 1");
    CHECK(!vcr_cf_switch_on(VCR_D3DCMDFIFO_ARM, 0), "Banshee/Voodoo3, bit 0 alone: off");
    CHECK(vcr_cf_switch_on(VCR_D3DCMDFIFO_ARM | VCR_D3DCMDFIFO_V3, 0), "3: both");
    CHECK(vcr_cf_switch_on(VCR_D3DCMDFIFO_ARM | VCR_D3DCMDFIFO_V3, 1), "3: both");
    CHECK(!vcr_cf_switch_on(0, 1) && !vcr_cf_switch_on(0, 0), "absent: off everywhere");
    CHECK(!vcr_cf_switch_on(VCR_D3DCMDFIFO_TEXFLUSH | VCR_D3DCMDFIFO_PARANOID | VCR_D3DCMDFIFO_BISECT, 1),
          "the other bits arm nothing");
}

MUNIT_MAIN("vcr-kmd Direct3D command FIFO (vcr_cmdfifo.h, D3DCmdFifo)", {
    RUN(the_window_is_glides_and_the_heap_floor_is_past_it);
    RUN(the_init_stores_are_glides_in_glides_order_enable_last);
    RUN(the_read_back_accepts_only_the_state_written);
    RUN(packet_one_headers);
    RUN(packet_three_headers_carry_setupmode_19_16_at_25_22);
    RUN(a_header_announces_exactly_the_words_the_builder_sends);
    RUN(packet_three_carries_the_states_setupmode_or_nothing);
    RUN(the_jump_is_packet_zero_code_three);
    RUN(the_packer_keeps_every_write_in_order);
    RUN(the_ring_never_overwrites_what_the_chip_has_not_read);
    RUN(a_stalled_chip_is_a_stall_never_a_write);
    RUN(the_room_model_at_its_edges);
    RUN(the_drains_budget_restarts_only_on_progress);
    RUN(a_slow_chip_drains_a_standing_one_fails);
    RUN(a_slow_drain_through_the_jumps);
    RUN(the_arm_decision_cheap_tests_first);
    RUN(the_window_must_lie_clear_of_the_desktop);
    RUN(the_switch_is_a_bit_per_chip);
})
