/* SPDX-License-Identifier: MIT */
/*
 * combine.c - GL 1.1's texture environment on the Voodoo 2's colour path (plan section 4.6;
 * WP4, a pure module). From what each GL unit draws (GL_TEXTURE_2D on and its texture ready),
 * its GL_TEXTURE_ENV_MODE, the base format of its texture and the TMU it draws through,
 * mgl_combine gives the arguments of grTexCombine for each TMU, of grColorCombine and of
 * grAlphaCombine, which TMUs sample a texture, and the vertex parameters Glide derives from
 * that state. state.c sends the arguments; nothing here calls Glide.
 * Part of mglx (voodoo-cleanroom/minigl), MIT licence: see ../README.md.
 *
 * The table is GL 1.1's (until observed: Q8, the arguments 3dfx's build passes):
 *
 *   base             REPLACE        MODULATE         DECAL                BLEND (Cc = 0)
 *   ALPHA            Cf, At         Cf, Af.At        undefined            Cf, Af.At
 *   LUMINANCE        Lt, Af         Cf.Lt, Af        undefined            Cf(1-Lt), Af
 *   LUMINANCE_ALPHA  Lt, At         Cf.Lt, Af.At     undefined            Cf(1-Lt), Af.At
 *   INTENSITY        It, It         Cf.It, Af.It     undefined            Cf(1-It), Af(1-It)
 *   RGB              Ct, Af         Cf.Ct, Af        Ct, Af               Cf(1-Ct), Af
 *   RGBA             Ct, At         Cf.Ct, Af.At     Cf(1-At)+Ct.At, Af   Cf(1-Ct), Af.At
 *
 * GL_TEXTURE_ENV_COLOR stays (0,0,0,0) in milestone 1 (glTexEnvfv is a stub), which turns
 * BLEND into a multiply by (1 - texel): the TMU's inverted output or a ONE_MINUS factor.
 * A GL_COLOR_INDEX texture draws as RGB: Quake II's shared palette is an RGB one.
 *
 * Each colour channel (RGB, and alpha) of the composite is kept in one of three forms while
 * the units are applied in GL order:
 *   - a product: the fragment value or not, times up to two texels, each possibly inverted;
 *   - "decal over the fragment": one RGBA unit's DECAL applied to Cf;
 *   - "decal over a texel": one unit's DECAL applied to another unit's plain texel.
 * The hardware runs TMU1 (upstream) into TMU0 into the FBI: a product of two texels is
 * TMU1's texel scaled by TMU0's (other x (local + 1), truncated, spec - so which texture sits
 * on which TMU decides the low bit: quality reading A11; that assignment is tex.c's), and the
 * fragment value enters only in the FBI. What no TMU arrangement can draw - two units on one
 * TMU, a TMU number outside 0..1, or a pair of environments the chain cannot express - is
 * logged once and drawn as unit 0 alone.
 */
#include "mgl.h"

/* Glide drops TMU1's s/t from the vertex when both TMUs need s/t, unless this hint says
 * they differ; state.c sends exactly this hint once per context before the first combine,
 * and test_minigl_combine.c holds the two together (until observed: Q6). */
#define COMBINE_STW_HINT GR_STWHINT_ST_DIFF_TMU1

/* what one unit does to one channel */
enum {
    OP_PASS,    /* the channel is left as it is */
    OP_TEX,     /* replaced by the texel */
    OP_MUL,     /* multiplied by the texel */
    OP_INV,     /* multiplied by (1 - texel): GL_BLEND with a zero environment colour */
    OP_DECAL    /* RGB only: prev (1 - At) + Ct At */
};

/* the forms a channel can be in */
enum { FORM_PRODUCT, FORM_DECAL_CF, FORM_DECAL_TEX };

typedef struct {
    int form;
    int cf;         /* FORM_PRODUCT: the fragment value (Cf or Af) is one of the factors */
    int n;          /* FORM_PRODUCT: how many texels are factors */
    int unit[2];    /* FORM_PRODUCT: their units, in GL order. FORM_DECAL_*: [0] the DECAL
                       unit, [1] (FORM_DECAL_TEX) the unit whose texel lies under it */
    int inv[2];     /* FORM_PRODUCT: factor i is (1 - texel) */
} Chan;

/* GL 1.1's table above, rows ALPHA, LUMINANCE, LUMINANCE_ALPHA, INTENSITY, RGB, RGBA and
 * columns REPLACE, MODULATE, DECAL, BLEND; -1 marks the undefined DECALs */
static const signed char op_rgb[6][4] = {
    { OP_PASS, OP_PASS, -1,       OP_PASS },
    { OP_TEX,  OP_MUL,  -1,       OP_INV  },
    { OP_TEX,  OP_MUL,  -1,       OP_INV  },
    { OP_TEX,  OP_MUL,  -1,       OP_INV  },
    { OP_TEX,  OP_MUL,  OP_TEX,   OP_INV  },
    { OP_TEX,  OP_MUL,  OP_DECAL, OP_INV  },
};
static const signed char op_alpha[6][4] = {
    { OP_TEX,  OP_MUL,  -1,       OP_MUL  },
    { OP_PASS, OP_PASS, -1,       OP_PASS },
    { OP_TEX,  OP_MUL,  -1,       OP_MUL  },
    { OP_TEX,  OP_MUL,  -1,       OP_INV  },
    { OP_PASS, OP_PASS, OP_PASS,  OP_PASS },
    { OP_TEX,  OP_MUL,  OP_PASS,  OP_MUL  },
};

static int base_row(GLenum base)
{
    switch (base) {
    case GL_ALPHA:           return 0;
    case GL_LUMINANCE:       return 1;
    case GL_LUMINANCE_ALPHA: return 2;
    case GL_INTENSITY:       return 3;
    case GL_RGB:             return 4;
    case GL_COLOR_INDEX:     return 4;   /* an RGB palette (Quake II's) */
    case GL_RGBA:            return 5;
    default:                 return -1;
    }
}

static int env_col(GLenum env)
{
    switch (env) {
    case GL_REPLACE:  return 0;
    case GL_MODULATE: return 1;
    case GL_DECAL:    return 2;
    case GL_BLEND:    return 3;
    default:          return -1;
    }
}

/* one unit's operations on the two channels */
static void unit_ops(GLenum env, GLenum base, int *rgb, int *alpha)
{
    int row = base_row(base), col = env_col(env);
    if (col < 0) {
        mgl_unsupported("combine: texture environment", env);   /* drawn as MODULATE */
        col = 1;
    }
    if (row < 0) {
        mgl_unsupported("combine: texture base format", base);  /* drawn as RGBA */
        row = 5;
    }
    *rgb = op_rgb[row][col];
    *alpha = op_alpha[row][col];
    if (*rgb < 0) {
        /* GL 1.1 leaves DECAL undefined for these formats: the unit changes nothing */
        mgl_unsupported("texenv GL_DECAL on base format", base);
        *rgb = OP_PASS;
        *alpha = OP_PASS;
    }
}

/* apply one unit's operation to a channel; 0 when the result has no form the chain draws */
static int apply(Chan *ch, int op, int u)
{
    switch (op) {
    case OP_PASS:
        return 1;
    case OP_TEX:
        ch->form = FORM_PRODUCT;
        ch->cf = 0;
        ch->n = 1;
        ch->unit[0] = u;
        ch->inv[0] = 0;
        return 1;
    case OP_MUL:
    case OP_INV:
        if (ch->form != FORM_PRODUCT || ch->n >= 2)
            return 0;
        ch->unit[ch->n] = u;
        ch->inv[ch->n] = op == OP_INV;
        ch->n++;
        return 1;
    case OP_DECAL:
        if (ch->form != FORM_PRODUCT)
            return 0;
        if (ch->cf && ch->n == 0) {
            ch->form = FORM_DECAL_CF;
            ch->unit[0] = u;
            return 1;
        }
        if (!ch->cf && ch->n == 1 && !ch->inv[0]) {
            ch->form = FORM_DECAL_TEX;
            ch->unit[1] = ch->unit[0];
            ch->unit[0] = u;
            return 1;
        }
        return 0;
    default:
        return 0;
    }
}

/* one channel's part of the TMU chain for a product: per TMU the function, the factor and
 * the output inversion. TMU1's "other" input is zero; TMU0's is TMU1's output. */
static void chain_product(const Chan *ch, const FxI32 *tmu, FxI32 fn[2], FxI32 fac[2],
                          FxI32 inv[2])
{
    fn[0] = fn[1] = GR_COMBINE_FUNCTION_ZERO;
    fac[0] = fac[1] = GR_COMBINE_FACTOR_NONE;
    inv[0] = inv[1] = 0;
    if (ch->n == 1) {
        if (tmu[ch->unit[0]] == 0) {
            fn[0] = GR_COMBINE_FUNCTION_LOCAL;
            inv[0] = ch->inv[0];
        } else {
            /* TMU1 samples, TMU0 passes TMU1's output through unchanged */
            fn[1] = GR_COMBINE_FUNCTION_LOCAL;
            inv[1] = ch->inv[0];
            fn[0] = GR_COMBINE_FUNCTION_SCALE_OTHER;
            fac[0] = GR_COMBINE_FACTOR_ONE;
        }
    } else if (ch->n == 2) {
        /* the two units are on different TMUs (mgl_combine checked): the upstream texel,
           scaled by the downstream one */
        int up = tmu[ch->unit[0]] == 1 ? 0 : 1, dn = 1 - up;
        fn[1] = GR_COMBINE_FUNCTION_LOCAL;
        inv[1] = ch->inv[up];
        fn[0] = GR_COMBINE_FUNCTION_SCALE_OTHER;
        fac[0] = ch->inv[dn] ? GR_COMBINE_FACTOR_ONE_MINUS_LOCAL : GR_COMBINE_FACTOR_LOCAL;
    }
}

/* the FBI's combine for a channel's form: the fragment value, the texture, or both */
static void fbi(const Chan *ch, FxI32 out[5])
{
    out[4] = FXFALSE;
    if (ch->form == FORM_DECAL_CF) {
        /* (texture - Cf) . At + Cf */
        out[0] = GR_COMBINE_FUNCTION_BLEND;
        out[1] = GR_COMBINE_FACTOR_TEXTURE_ALPHA;
        out[2] = GR_COMBINE_LOCAL_ITERATED;
        out[3] = GR_COMBINE_OTHER_TEXTURE;
    } else if (ch->form == FORM_PRODUCT && ch->n == 0) {
        out[0] = GR_COMBINE_FUNCTION_LOCAL;
        out[1] = GR_COMBINE_FACTOR_NONE;
        out[2] = GR_COMBINE_LOCAL_ITERATED;
        out[3] = GR_COMBINE_OTHER_NONE;
    } else if (ch->form == FORM_PRODUCT && ch->cf) {
        /* the texture scaled by the iterated value */
        out[0] = GR_COMBINE_FUNCTION_SCALE_OTHER;
        out[1] = GR_COMBINE_FACTOR_LOCAL;
        out[2] = GR_COMBINE_LOCAL_ITERATED;
        out[3] = GR_COMBINE_OTHER_TEXTURE;
    } else {
        /* the texture alone (a product without Cf, or a decal over a texel) */
        out[0] = GR_COMBINE_FUNCTION_SCALE_OTHER;
        out[1] = GR_COMBINE_FACTOR_ONE;
        out[2] = GR_COMBINE_LOCAL_NONE;
        out[3] = GR_COMBINE_OTHER_TEXTURE;
    }
}

/* the arguments for the units in act[]; 0 when the chain cannot draw them */
static int build(const MglCombineIn *in, const int act[MGL_UNITS], MglCombineOut *out)
{
    Chan rgb, alpha;
    FxI32 fn[2], fac[2], inv[2], afn[2], afac[2], ainv[2];
    int u, t, op_c, op_a;

    rgb.form = alpha.form = FORM_PRODUCT;
    rgb.cf = alpha.cf = 1;
    rgb.n = alpha.n = 0;
    for (u = 0; u < MGL_UNITS; u++) {
        if (!act[u])
            continue;
        unit_ops(in->env[u], in->base[u], &op_c, &op_a);
        if (!apply(&rgb, op_c, u) || !apply(&alpha, op_a, u))
            return 0;
    }
    if (alpha.form != FORM_PRODUCT)
        return 0;   /* cannot happen: DECAL only ever acts on RGB */

    /* the alpha chain */
    chain_product(&alpha, in->tmu, afn, afac, ainv);

    /* the RGB chain */
    if (rgb.form == FORM_PRODUCT) {
        chain_product(&rgb, in->tmu, fn, fac, inv);
    } else if (rgb.form == FORM_DECAL_CF) {
        /* the TMUs deliver the decal unit's texel and its alpha; the FBI blends. So the
           alpha chain must be free (the composite alpha takes nothing from a texture). */
        Chan one;
        if (alpha.n != 0)
            return 0;
        one.form = FORM_PRODUCT;
        one.cf = 0;
        one.n = 1;
        one.unit[0] = rgb.unit[0];
        one.inv[0] = 0;
        chain_product(&one, in->tmu, fn, fac, inv);
        chain_product(&one, in->tmu, afn, afac, ainv);
    } else {
        /* FORM_DECAL_TEX: prev texel Tv (unit[1]) under the decal texel Td (unit[0]):
           Tv (1 - Ad) + Td Ad, with BLEND = (other - local) . factor + local */
        int td = in->tmu[rgb.unit[0]];
        fn[1] = GR_COMBINE_FUNCTION_LOCAL;
        fac[1] = GR_COMBINE_FACTOR_NONE;
        inv[0] = inv[1] = 0;
        fn[0] = GR_COMBINE_FUNCTION_BLEND;
        if (td == 0) {
            /* the decal texel is TMU0's own: local = Td, other = Tv */
            fac[0] = GR_COMBINE_FACTOR_ONE_MINUS_LOCAL_ALPHA;
        } else {
            /* the decal texel comes from TMU1: other = Td, its alpha from TMU1's alpha
               output, which must therefore be Td's alpha. That is free when the alpha chain
               does not read TMU1 (TMU0's alpha function ignores its other input) or
               already reads Td's alpha plainly. */
            int tmu0_reads_other = afn[0] != GR_COMBINE_FUNCTION_ZERO &&
                                   afn[0] != GR_COMBINE_FUNCTION_LOCAL &&
                                   afn[0] != GR_COMBINE_FUNCTION_LOCAL_ALPHA;
            int tmu1_plain = afn[1] == GR_COMBINE_FUNCTION_LOCAL &&
                             afac[1] == GR_COMBINE_FACTOR_NONE && !ainv[1];
            if (tmu0_reads_other && !tmu1_plain)
                return 0;
            afn[1] = GR_COMBINE_FUNCTION_LOCAL;
            afac[1] = GR_COMBINE_FACTOR_NONE;
            ainv[1] = 0;
            fac[0] = GR_COMBINE_FACTOR_OTHER_ALPHA;
        }
    }

    for (t = 0; t < MGL_GR_TMUS; t++) {
        out->tc[t][0] = fn[t];
        out->tc[t][1] = fac[t];
        out->tc[t][2] = afn[t];
        out->tc[t][3] = afac[t];
        out->tc[t][4] = inv[t];
        out->tc[t][5] = ainv[t];
    }
    fbi(&rgb, out->cc);
    fbi(&alpha, out->ac);
    return 1;
}

/* Glide's own rule for which TMUs sample a texture (its tmuMask): a TMU takes part when its
 * combine reads its local texel - a LOCAL or LOCAL_ALPHA factor, or any function but ZERO
 * and SCALE_OTHER. A pass-through TMU0 (SCALE_OTHER by ONE) does not. */
static int reads_local(FxI32 fn, FxI32 fac)
{
    FxI32 f = fac & 7;
    if (f == GR_COMBINE_FACTOR_LOCAL || f == GR_COMBINE_FACTOR_LOCAL_ALPHA)
        return 1;
    return fn != GR_COMBINE_FUNCTION_ZERO && fn != GR_COMBINE_FUNCTION_SCALE_OTHER;
}

/* the vertex parameters Glide iterates for this combine state, under COMBINE_STW_HINT -
 * the combine's share of paramIndex: the depth buffer's share (Z in Z mode, W in W mode)
 * belongs to the depth state, not to this table */
static FxU32 param_mask(const MglCombineOut *o)
{
    FxU32 m = 0;
    FxI32 cfac = o->cc[1] & 7, afac = o->ac[1] & 7;
    int texture = cfac == GR_COMBINE_FACTOR_TEXTURE_ALPHA ||
                  cfac == GR_COMBINE_FACTOR_TEXTURE_RGB ||
                  o->cc[3] == GR_COMBINE_OTHER_TEXTURE ||
                  afac == GR_COMBINE_FACTOR_TEXTURE_ALPHA ||
                  o->ac[3] == GR_COMBINE_OTHER_TEXTURE;
    if (texture) {
        m |= MGL_PKT3_P_WFBI;
        if (o->tmus & 1u)
            m |= MGL_PKT3_P_W0 | MGL_PKT3_P_ST0;
        if (o->tmus & 2u)
            m |= MGL_PKT3_P_W1 | MGL_PKT3_P_ST1;
    }
    if (o->cc[2] == GR_COMBINE_LOCAL_ITERATED || o->cc[3] == GR_COMBINE_OTHER_ITERATED)
        m |= MGL_PKT3_P_RGB;
    if (o->ac[2] == GR_COMBINE_LOCAL_ITERATED || o->ac[3] == GR_COMBINE_OTHER_ITERATED)
        m |= MGL_PKT3_P_A;
    if (o->ac[2] == GR_COMBINE_LOCAL_DEPTH)
        m |= MGL_PKT3_P_Z;
    /* Glide's pruning: a TMU's own W only with its W_DIFF hint; TMU1's s/t only with
       ST_DIFF_TMU1 while TMU0 also takes s/t */
    if (!(COMBINE_STW_HINT & GR_STWHINT_W_DIFF_TMU0))
        m &= ~MGL_PKT3_P_W0;
    if ((m & (MGL_PKT3_P_ST0 | MGL_PKT3_P_ST1)) == (MGL_PKT3_P_ST0 | MGL_PKT3_P_ST1) &&
        !(COMBINE_STW_HINT & GR_STWHINT_ST_DIFF_TMU1))
        m &= ~MGL_PKT3_P_ST1;
    if (!(COMBINE_STW_HINT & GR_STWHINT_W_DIFF_TMU1))
        m &= ~MGL_PKT3_P_W1;
    return m;
}

/* the units as a number for the log: bits 15:12 unit 0's environment, 11:8 its base,
 * 7:4 unit 1's environment, 3:0 its base (environment REPLACE 0, MODULATE 1, DECAL 2,
 * BLEND 3; base ALPHA 0, LUMINANCE 1, LUMINANCE_ALPHA 2, INTENSITY 3, RGB 4, RGBA 5) */
static FxU32 pair_code(const MglCombineIn *in)
{
    FxU32 v = 0;
    int u;
    for (u = 0; u < MGL_UNITS; u++) {
        int e = env_col(in->env[u]), b = base_row(in->base[u]);
        v = (v << 8) | ((FxU32)(e & 15) << 4) | (FxU32)(b & 15);
    }
    return v;
}

void mgl_combine(const MglCombineIn *in, MglCombineOut *out)
{
    int act[MGL_UNITS], u, t;

    for (u = 0; u < MGL_UNITS; u++) {
        act[u] = in->tex[u] != 0;
        if (act[u] && (in->tmu[u] < 0 || in->tmu[u] >= MGL_GR_TMUS)) {
            mgl_unsupported("combine: a texture unit on TMU", (FxU32)in->tmu[u]);
            act[u] = 0;
        }
    }
    if (act[0] && act[1] && in->tmu[0] == in->tmu[1]) {
        mgl_unsupported("combine: both texture units on TMU", (FxU32)in->tmu[0]);
        act[1] = 0;
    }
    if (!build(in, act, out)) {
        mgl_unsupported("combine: texture environments the TMUs cannot draw", pair_code(in));
        act[1] = 0;
        if (!build(in, act, out)) {
            act[0] = 0;
            build(in, act, out);   /* the colour alone always builds */
        }
    }

    out->tmus = 0;
    for (t = 0; t < MGL_GR_TMUS; t++)
        if (reads_local(out->tc[t][0], out->tc[t][1]) ||
            reads_local(out->tc[t][2], out->tc[t][3]))
            out->tmus |= 1u << t;
    out->pmask = param_mask(out);
}
