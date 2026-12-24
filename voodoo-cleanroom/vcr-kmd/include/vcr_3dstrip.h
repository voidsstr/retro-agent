/*
 * vcr_3dstrip.h - the strip and fan planner of gap G49 (design
 * evidence/d3dplan_1112/designs/G49.md section 4.1): per triangle, whether
 * the setup unit gets a 3-vertex START (vertex, sBeginTriCMD, vertex,
 * sDrawTriCMD, vertex, sDrawTriCMD - today's sequence, VcrDd3dTriangle) or a
 * 1-vertex CONT (vertex, sDrawTriCMD: the chip forms the next triangle from
 * the two vertices it keeps), and whether sSetupMode's fan bit (SM_FAN, bit
 * 16) must change before the step's first vertex.
 *
 * The model (section 3.4). The chip holds three vertices by AGE: a oldest
 * (a fan's pivot), b, c newest.
 *   - a strip update is (a,b,c) <- (b,c,n) and toggles the ping-pong parity;
 *   - a fan update is (a,b,c) <- (a,c,n) and keeps it;
 *   - a START (sBeginTriCMD) holds the triangle as sent, parity 0;
 *   - the chip takes the area sign in (a,b,c) order, inverted at parity 1.
 * So a continued triangle culls as Direct3D culls it exactly when its D3D
 * winding relation to the new slots equals the new parity. 86Box's model
 * (physical slots, the oldest / second-oldest overwritten, the ping-pong
 * toggled after every triangle) is the same machine;
 * tests/native/test_vcr_kmd_strip.c checks this planner against a port of it.
 *
 * One rule the caller keeps (4.3): outside a strip or fan primitive the
 * chip's sSetupMode has SM_FAN clear. vcr_strip_open assumes it and
 * vcr_strip_close says when the fan bit must be put back.
 *
 * The y sort (part B's autostrip, vcr_strip_tri with y keys; 2026-12-24
 * review). The setup unit sets a triangle up from its vertices sorted by
 * sVy: the start values are vertex A's and the gradients are taken in
 * (A, B, C) order, so a triangle formed from another (A, B, C) gets other
 * roundings - 1 LSB here and there, and other depths, which a second pass
 * at D3DCMP_EQUAL would show. With every sVy distinct the order is the
 * vertices' own; two on one y are ordered by the PHYSICAL slots that hold
 * them (86Box's network, voodoo_setup.c, puts the higher slot first). A
 * START fills slots 0 1 2 with the triangle in D3D order; a continuation
 * leaves the kept two where they were and writes the new vertex over the
 * slot it replaces - so the planner tracks which slot each age sits in
 * (pa pb pc) and continues a triangle only if every pair of its vertices on
 * one y keeps the slot order a START would give it. That is the same
 * (A, B, C) as the START under either fixed slot priority, higher or lower
 * first. It is NOT the same under a setup unit that keeps its vertices in
 * age order and breaks a tie by age: silicon decides (the y-tie A/B,
 * evidence/g49b_1224/README.md). Part A (vcr_strip_seq) does not apply it:
 * its stream is part A's, proven and unchanged.
 *
 * What it does NOT know: the continuation guard (4.2, a vertex whose S/W or
 * T/W passes 256 forces START for the rest of the primitive) is decided in
 * the float emitter (vcrdd_3d.c, on the words it built: vcr_strip_big below);
 * the caller reports a trip with vcr_strip_break and sets `single`. Integer
 * only, Win32-free, no state outside the two structs: the host test compiles
 * this file as it is.
 *
 * Use (2026-12-24): display/vcrdd_d3d.c's census runs it in SHADOW beside the
 * walk for every strip, fan and indexed list (513 what 45-50). With
 * Diag\D3DFastSetup bit 2 (VCR_FS_STRIP, G49 part A, default OFF) the same
 * planner drives the chip for the explicit strips and fans (strip_a()), and
 * 513 what 51 says what it sent; with bit 3 (VCR_FS_AUTOSTRIP, G49 part B,
 * default OFF, independent of bit 2) vcr_strip_tri drives it for the indexed
 * lists (strip_b()), and 513 what 53 says what that sent.
 */
#ifndef VCR_3DSTRIP_H
#define VCR_3DSTRIP_H

#define VCR_ST_NONE   0xffffffffu   /* empty slot: no strip open */
#define VCR_ST_START  1u            /* send v[0], v[1], v[2]: sBeginTriCMD, sDrawTriCMD, sDrawTriCMD */
#define VCR_ST_CONT   2u            /* send v[0]: sDrawTriCMD - the chip forms the next triangle */

/* why a step is what it is (vcr_strip_step.why). Not in section 4.1: the
 * census counts the culling restarts by it, and the tests name each rule */
#define VCR_ST_WHY_CONT     0u      /* a continuation */
#define VCR_ST_WHY_OPEN     1u      /* no strip open: a primitive's first triangle, or after a break */
#define VCR_ST_WHY_SINGLE   2u      /* `single`: no more continuation in this primitive */
#define VCR_ST_WHY_REPEAT   3u      /* the triangle repeats an index (and closes the strip) */
#define VCR_ST_WHY_EDGE     4u      /* not exactly one new vertex, or the newest slot not shared */
#define VCR_ST_WHY_CULL     5u      /* culling on and wound against the slots: the chip would cull wrong */
#define VCR_ST_WHY_TIE      6u      /* two vertices on one y the chip's sort would order otherwise than a START */

typedef struct vcr_strip {
    unsigned a, b, c;    /* the setup unit's vertices by age: a oldest (a fan's pivot), c newest */
    unsigned pa, pb, pc; /* the physical slot (0-2) each of a, b, c is in: 0 1 2 after a START */
    unsigned odd;        /* the parity of the triangle the slots form: 1 = the chip inverts its sign */
    unsigned fan;        /* the SM_FAN value the chip holds */
    unsigned single;     /* no more continuation in this primitive (wrap guard, or a START inside one) */
} vcr_strip;

typedef struct vcr_strip_step {
    unsigned kind;       /* VCR_ST_START or VCR_ST_CONT */
    unsigned set_mode;   /* 1: write sSetupMode = base | (fan ? SM_FAN : 0) before the first vertex */
    unsigned fan;
    unsigned v[3];       /* vertex ids in send order (v[0] only for a CONT; v[1], v[2] NONE) */
    unsigned why;        /* VCR_ST_WHY_* */
} vcr_strip_step;

/* a primitive begins; the chip holds fan 0 (the 4.3 invariant) */
static __inline void vcr_strip_open(vcr_strip *s)
{
    s->a = s->b = s->c = VCR_ST_NONE;
    s->pa = 0;
    s->pb = 1;
    s->pc = 2;
    s->odd = 0;
    s->fan = 0;
    s->single = 0;
}

/* a START: the triangle as sent, parity 0. A START draws the same triangle
 * in either mode, so the fan bit changes only when the caller asks for one */
static __inline void vcr_strip_start_(vcr_strip *s, unsigned fan, unsigned v0, unsigned v1,
                                      unsigned v2, unsigned why, vcr_strip_step *o)
{
    o->kind = VCR_ST_START;
    o->set_mode = fan != s->fan;
    o->fan = s->fan = fan;
    o->v[0] = v0;
    o->v[1] = v1;
    o->v[2] = v2;
    o->why = why;
    s->a = v0;
    s->b = v1;
    s->c = v2;
    s->pa = 0;                      /* sBeginTriCMD's vertex, then the two sDrawTriCMDs */
    s->pb = 1;
    s->pc = 2;
    s->odd = 0;
}

/* a CONT with the new vertex n: the strip or the fan update. The chip
 * writes n over the slot it drops - the oldest's (a strip) or the second
 * oldest's (a fan) - and the kept two stay where they are */
static __inline void vcr_strip_cont_(vcr_strip *s, unsigned fan, unsigned n, unsigned odd,
                                     vcr_strip_step *o)
{
    unsigned p = fan ? s->pb : s->pa;   /* the slot n goes to */
    o->kind = VCR_ST_CONT;
    o->set_mode = fan != s->fan;
    o->fan = s->fan = fan;
    o->v[0] = n;
    o->v[1] = o->v[2] = VCR_ST_NONE;
    o->why = VCR_ST_WHY_CONT;
    if (!fan) {
        s->a = s->b;                /* (a,b,c) <- (b,c,n) */
        s->pa = s->pb;
    }
    s->b = s->c;                    /* fan: (a,b,c) <- (a,c,n) */
    s->pb = s->pc;
    s->c = n;
    s->pc = p;
    s->odd = odd;
}

/* the setup unit's y compare on two sVy words (IEEE singles): equal - neither
 * is less - when the bits are, or both are zero (-0 is +0). A NaN compares
 * false both ways in a float compare, and a chip may do anything with it:
 * the tie rule refuses to continue a triangle with one (vcr_strip_ytie_) */
static __inline unsigned vcr_strip_yeq(unsigned p, unsigned q)
{
    return p == q || !((p | q) & 0x7fffffffu);
}

static __inline unsigned vcr_strip_ynan(unsigned p)
{
    return (p & 0x7fffffffu) > 0x7f800000u;
}

/* the physical slot vertex v of the continued triangle is in after the step
 * that writes n over slot p - before the step updates the planner */
static __inline unsigned vcr_strip_slot_(const vcr_strip *s, unsigned n, unsigned p, unsigned v)
{
    return v == n ? p : v == s->a ? s->pa : v == s->b ? s->pb : s->pc;
}

/* 1: the continuation (strip, or fan) with new vertex n would be set up
 * from another (A, B, C) than the START of triangle v[0] v[1] v[2] (D3D
 * order, sVy words y[0..2]): a pair on one y in the other slot order, or a
 * NaN. A START holds v[k] in slot k */
static __inline unsigned vcr_strip_ytie_(const vcr_strip *s, unsigned fan, unsigned n,
                                         const unsigned v[3], const unsigned *y)
{
    unsigned p = fan ? s->pb : s->pa, i, j;
    for (i = 0; i < 3; i++)
        if (vcr_strip_ynan(y[i]))
            return 1;
    for (i = 0; i < 3; i++)
        for (j = i + 1; j < 3; j++)
            if (vcr_strip_yeq(y[i], y[j]) &&
                vcr_strip_slot_(s, n, p, v[i]) > vcr_strip_slot_(s, n, p, v[j]))
                return 1;
    return 0;
}

/* Part A, an explicit strip (fan 0) or fan (fan 1): triangle k of the
 * primitive with its D3D vertices v0 v1 v2 (today's tri() order: a strip's
 * odd triangle has its first two swapped, a fan's is v_0 v_k+1 v_k+2) - so
 * the new vertex is always v2.
 *   k = 0: START in D3D order; a fan sets the fan bit on this step (a START
 *          draws the same triangle either way; the bit matters from the
 *          first continuation on);
 *   k >= 1: CONT with v2. Stitched (degenerate) triangles are ordinary
 *          continuations and count towards the parity, as in D3D and in the
 *          hardware;
 *   single, or no strip open (a break): START with the D3D vertices - and
 *          single from then on: a START inside the primitive leaves the
 *          slots in the triangle's D3D order, which the next strip update
 *          would pair wrongly (an odd triangle's swap) */
static __inline void vcr_strip_seq(vcr_strip *s, unsigned fan, unsigned k, unsigned v0,
                                   unsigned v1, unsigned v2, vcr_strip_step *o)
{
    fan = fan != 0;
    if (k == 0 || s->single || s->c == VCR_ST_NONE) {
        unsigned why = k != 0 && s->single ? VCR_ST_WHY_SINGLE : VCR_ST_WHY_OPEN;
        if (k != 0)
            s->single = 1;
        vcr_strip_start_(s, fan, v0, v1, v2, why, o);
        return;
    }
    vcr_strip_cont_(s, fan, v2, fan ? s->odd : s->odd ^ 1u, o);
}

/* Part B, autostrip: the next triangle of an indexed list, in D3D order, with
 * culling on (cull: SM_CULL in the state) or off, and y - the three sVy
 * words the chip gets for a b c, or NULL (the census's shadow: no tie rule).
 *   1. START if the triangle repeats an index (which also closes the strip:
 *      a degenerate triangle never seeds a continuation), if single, or if
 *      no strip is open;
 *   2. START unless exactly one vertex is new AND the newest slot c is one of
 *      the other two: the chip keeps (b,c) or (a,c), never (a,b);
 *   3. the triangle rotated so the new vertex is last, (x, y, n): a rotation
 *      keeps the winding;
 *   4. the other shared vertex b: the strip update, odd ^= 1, relation
 *      r = (x == b) ? 0 : 1; the other shared vertex a: the fan update, odd
 *      kept, r = (x == a) ? 0 : 1;
 *   5. culling on and r != the new parity: START (an inconsistently wound
 *      pair - the chip would cull the wrong one);
 *   6. y given and two of the vertices on one y in the other slot order than
 *      a START's, or a NaN (vcr_strip_ytie_): START - the y sort would set
 *      the triangle up from another (A, B, C);
 *   7. else CONT n, set_mode when the fan bit must change.
 * After any START the slots hold the triangle as sent, parity 0, and the
 * fan bit is left as it is */
static __inline void vcr_strip_tri(vcr_strip *s, unsigned a, unsigned b, unsigned c,
                                   unsigned cull, const unsigned *y, vcr_strip_step *o)
{
    unsigned in_a, in_b, in_c, n, x, z, other, v[3];
    if (a == b || b == c || a == c) {
        vcr_strip_start_(s, s->fan, a, b, c, VCR_ST_WHY_REPEAT, o);
        s->a = s->b = s->c = VCR_ST_NONE;
        return;
    }
    if (s->single || s->c == VCR_ST_NONE) {
        vcr_strip_start_(s, s->fan, a, b, c, s->single ? VCR_ST_WHY_SINGLE : VCR_ST_WHY_OPEN, o);
        return;
    }
    in_a = a == s->a || a == s->b || a == s->c;
    in_b = b == s->a || b == s->b || b == s->c;
    in_c = c == s->a || c == s->b || c == s->c;
    if (in_a + in_b + in_c != 2) {
        vcr_strip_start_(s, s->fan, a, b, c, VCR_ST_WHY_EDGE, o);
        return;
    }
    if (!in_a) {
        x = b; z = c; n = a;
    } else if (!in_b) {
        x = c; z = a; n = b;
    } else {
        x = a; z = b; n = c;
    }
    if (x != s->c && z != s->c) {
        vcr_strip_start_(s, s->fan, a, b, c, VCR_ST_WHY_EDGE, o);
        return;
    }
    v[0] = a;
    v[1] = b;
    v[2] = c;
    other = x == s->c ? z : x;
    if (other == s->b) {                            /* (b, c, n): strip */
        if (cull && (x == s->b ? 0u : 1u) != (s->odd ^ 1u)) {
            vcr_strip_start_(s, s->fan, a, b, c, VCR_ST_WHY_CULL, o);
            return;
        }
        if (y && vcr_strip_ytie_(s, 0, n, v, y)) {
            vcr_strip_start_(s, s->fan, a, b, c, VCR_ST_WHY_TIE, o);
            return;
        }
        vcr_strip_cont_(s, 0, n, s->odd ^ 1u, o);
    } else {                                        /* (a, c, n): fan */
        if (cull && (x == s->a ? 0u : 1u) != s->odd) {
            vcr_strip_start_(s, s->fan, a, b, c, VCR_ST_WHY_CULL, o);
            return;
        }
        if (y && vcr_strip_ytie_(s, 1, n, v, y)) {
            vcr_strip_start_(s, s->fan, a, b, c, VCR_ST_WHY_TIE, o);
            return;
        }
        vcr_strip_cont_(s, 1, n, s->odd, o);
    }
}

/* the continuation guard (4.2): a vertex is BIG when a texture coordinate it
 * sends - S/W or T/W, the value written to sSow0/sTow0/sSow1/sTow1 for an
 * active stage - is above 256.0 in magnitude, or not a number. Decided on
 * the IEEE single's bits, so no float is needed here: magnitude bits above
 * 256.0f's (0x43800000), which counts +-Inf and every NaN as big. 3dfx's NT
 * HAL forced single triangles past 257.0, positive only, after its texel
 * offset (design 4.2); 256 on either sign is the conservative side of it */
#define VCR_ST_GUARD_BITS 0x43800000u   /* 256.0f */

static __inline unsigned vcr_strip_big(unsigned bits)
{
    return (bits & 0x7fffffffu) > VCR_ST_GUARD_BITS;
}

/* the next triangle is a START: one was skipped (out of range, or it never
 * reached the chip) or the continuation guard tripped. The fan bit the chip
 * holds is unchanged */
static __inline void vcr_strip_break(vcr_strip *s)
{
    s->a = s->b = s->c = VCR_ST_NONE;
}

/* the primitive is over. 1: the chip holds the fan bit and sSetupMode must
 * be put back (fan 0) before anything else draws; the planner is open again */
static __inline unsigned vcr_strip_close(vcr_strip *s)
{
    unsigned restore = s->fan != 0;
    vcr_strip_open(s);
    return restore;
}

#endif /* VCR_3DSTRIP_H */
