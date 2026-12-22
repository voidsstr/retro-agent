/* SPDX-License-Identifier: MIT */
/*
 * tex.c - texture objects, uploads, binds and palettes (plan section 4.9). WP6.
 * Part of mglx (voodoo-cleanroom/minigl), MIT licence: see ../README.md.
 *
 * Every level of every texture is kept in host memory in its Glide format (the shadow,
 * texconv.c converts into it), and a texture is sent to a TMU only when a draw needs it:
 * mgl_tex_ready, which state.c calls at each glBegin for each unit with GL_TEXTURE_2D on,
 * makes the bound texture resident on the unit's TMU (texmem.c), sends its levels, its
 * palette and grTexSource and the filter, clamp and mipmap modes that changed, and sets the
 * unit's coordinate scale c->xf.ts. Until something changes, the next call is a check and a
 * frame stamp.
 *
 * The rules, and where each one comes from:
 *   - glTexImage2D marks every TMU copy stale; the texels go to the TMU at the next draw.
 *     A copy drawn in the current frame is not overwritten: the texture gets a new block and
 *     the old one is retired until the frame ends, because a triangle the chip has not drawn
 *     yet may still read it. Only when no block is free does it go back in place, logged once
 *     (until observed: Q19). The cinematic (name 0, specified every frame) goes back in place
 *     each frame, as plan 4.9 has it;
 *   - glTexSubImage2D converts the rectangle into the shadow and sends its whole rows to
 *     every resident copy at once, with grTexDownloadMipMapLevelPartial: never deferred past
 *     a later draw. Between glEnd and glBegin no vertex is pending (vtx.c flushes at glEnd),
 *     so the rows reach the FIFO after every triangle drawn before them (until observed: Q19
 *     on stock glide2x; Q20 for the row traffic);
 *   - a complete mip chain (GL 1.1's consistency rule) is sent whole, else level 0 alone;
 *     filters only choose the TMU modes, so changing one never resends texels. A mipmap
 *     filter on an incomplete chain leaves the unit untextured, GL 1.1's rule (until
 *     observed: plan 4.9 gives it no Q number). *_MIPMAP_LINEAR is drawn as
 *     GR_MIPMAP_NEAREST with no LOD blend (until observed: plan 4.9, no Q number); the LOD
 *     bias is never sent;
 *   - sides are powers of two from 1 to 256 (plan 4.9), no border, at most 8:1 (until
 *     observed: Q18); anything else is refused and logged (mgl_unsupported);
 *   - unit u draws through TMU u when the board has two, unit 1 not at all on one (until
 *     observed: Q8);
 *   - GL_TEXTURE_2D's palette: the shared palette (glColorTableEXT on
 *     GL_SHARED_TEXTURE_PALETTE_EXT, or gl3DfxSetPaletteEXT), or the texture's own
 *     (glColorTableEXT on GL_TEXTURE_2D) while GL_SHARED_TEXTURE_PALETTE_EXT is off; a
 *     texture without one uses the shared palette (until observed: Q9). The palette is sent
 *     with grTexDownloadTable when a paletted texture is made ready and the TMUs hold another
 *     one; Glide sends it to both TMUs. P_8 has no palette alpha: an alpha below 255 is
 *     logged once (Q9);
 *   - glDeleteTextures frees the texture's TMU blocks; one drawn in the current frame is
 *     retired until the frame ends (until observed: Q16, Q19). A deleted bound texture
 *     leaves the unit on texture 0, as GL 1.1 says;
 *   - glBindTexture, glTexImage2D, glTexSubImage2D, glDeleteTextures and glColorTableEXT
 *     inside glBegin/glEnd are GL errors and are refused. glTexParameterf is accepted there
 *     (Hexen II sets GL_CLAMP between glBegin and the first vertex, plan section 10, M3) and
 *     takes effect from the next glBegin, logged once (what 3dfx does is unmeasured).
 * Texture names below 4096 are a direct table, larger ones a hash (one log line).
 */
#include "mgl_tex.h"

#define TX_DIRECT 4096u    /* names below it: a direct table; Quake II uses 0 to about 2200 */
#define TX_HASH   64u      /* buckets for the larger names (a power of two) */

/* the layout of a texture on a TMU */
typedef struct TxLayout {
    GrTexInfo info;        /* smallLod, largeLod, aspectRatio, format (data unused) */
    int       nlev;        /* GL levels held: 0 .. nlev - 1 */
    FxU32     key;         /* the four as one word; never 0 */
} TxLayout;

/* a texture's copy on one TMU */
typedef struct TexCopy {
    FxU32    h;            /* texmem's handle; 0 = not resident. texmem zeroes it when it
                              evicts the block, so a nonzero handle is a live block */
    TxLayout lay;          /* the layout the copy was sent in */
    int      stale;        /* glTexImage2D changed a level since it was sent */
} TexCopy;

typedef struct TexObj {
    GLuint   name;
    struct TexObj *next;   /* the hash chain (names from TX_DIRECT up) */
    GLenum   min, mag, wrap_s, wrap_t;
    int      w[MGL_TC_MAX_LEVELS], h[MGL_TC_MAX_LEVELS];   /* 0 = the level has no image */
    MglTcFmt lf[MGL_TC_MAX_LEVELS];                         /* each level's format */
    FxU8    *lv[MGL_TC_MAX_LEVELS];                         /* each level's shadow */
    FxU32    sz[MGL_TC_MAX_LEVELS];                         /* its bytes */
    FxU32   *pal;          /* its own palette (256 x 0xAARRGGBB); NULL = none */
    FxU32    pal_serial;
    TexCopy  cp[MGL_GR_TMUS];
} TexObj;

/* what tex.c last sent to a TMU: only changes are sent */
typedef struct TxHw {
    int       valid;
    FxU32     addr;
    GrTexInfo info;
    FxI32     minf, magf, cs, ct, mip;
} TxHw;

/* one-time log lines */
#define TX_ONCE_HASH     0x01u
#define TX_ONCE_INCOMPL  0x02u
#define TX_ONCE_INPLACE  0x04u
#define TX_ONCE_NOMEM    0x08u
#define TX_ONCE_INBEGIN  0x10u
#define TX_ONCE_PALCLASH 0x20u
#define TX_ONCE_UNPACK   0x40u

static struct {
    TexObj  def;                       /* name 0: the default texture (Q2's cinematic) */
    TexObj *dir[TX_DIRECT];
    TexObj *hash[TX_HASH];
    TexObj *cur[MGL_UNITS];            /* the texture bound on each unit */
    MglTmu  tmu[MGL_GR_TMUS];
    TxHw    hw[MGL_GR_TMUS];
    int     ntmu;
    FxU32   shared[256];               /* the shared palette, 0xAARRGGBB */
    FxU32   tmp[256];                  /* glColorTableEXT converts here first */
    FxU32   shared_serial;
    FxU32   serial;                    /* the last palette serial handed out */
    FxU32   pal_loaded;                /* the serial of the palette on the TMUs; 0 = none */
    FxU32   shadow_now, shadow_peak;   /* bytes of shadows (plan R10) */
    int     objects, objects_peak;
    FxU32   once;
} tx;

/* ---- objects ------------------------------------------------------------------------------- */

static int tx_unit(const MglCtx *c)
{
    return (unsigned)c->unit < MGL_UNITS ? c->unit : 0;
}

static int tx_round(void)
{
    return (mgl_sw.opt & MGL_OPT(1)) != 0;      /* texround (D1) */
}

static void tx_obj_init(TexObj *o, GLuint name)
{
    memset(o, 0, sizeof *o);
    o->name = name;
    o->min = GL_NEAREST_MIPMAP_LINEAR;          /* GL 1.1's defaults */
    o->mag = GL_LINEAR;
    o->wrap_s = GL_REPEAT;
    o->wrap_t = GL_REPEAT;
}

static void tx_level_free(TexObj *o, int l)
{
    if (o->lv[l]) {
        mgl_free(o->lv[l]);
        tx.shadow_now -= o->sz[l];
    }
    o->lv[l] = NULL;
    o->sz[l] = 0;
    o->w[l] = o->h[l] = 0;
}

/* the shadow for level l, bytes long (kept when the size is the same) */
static int tx_level_alloc(TexObj *o, int l, FxU32 bytes)
{
    if (o->lv[l] && o->sz[l] == bytes)
        return 1;
    tx_level_free(o, l);
    o->lv[l] = (FxU8 *)mgl_alloc(bytes);        /* a failure is logged by mgl_alloc */
    if (!o->lv[l])
        return 0;
    o->sz[l] = bytes;
    tx.shadow_now += bytes;
    if (tx.shadow_now > tx.shadow_peak)
        tx.shadow_peak = tx.shadow_now;
    return 1;
}

/* everything o holds: its TMU blocks (retired when drawn in this frame), shadows, palette */
static void tx_obj_free(TexObj *o)
{
    int t, l;
    for (t = 0; t < MGL_GR_TMUS; t++)
        if (o->cp[t].h)
            mgl_tm_release(&tx.tmu[t], o->cp[t].h);   /* until observed: Q16 */
    for (l = 0; l < MGL_TC_MAX_LEVELS; l++)
        tx_level_free(o, l);
    mgl_free(o->pal);
    o->pal = NULL;
}

static TexObj **tx_slot(GLuint name)
{
    TexObj **pp;
    if (name < TX_DIRECT)
        return &tx.dir[name];
    for (pp = &tx.hash[name & (TX_HASH - 1u)]; *pp; pp = &(*pp)->next)
        if ((*pp)->name == name)
            break;
    return pp;
}

static TexObj *tx_find(GLuint name, int create)
{
    TexObj **pp = tx_slot(name), *o;
    if (*pp || !create)
        return *pp;
    if (name >= TX_DIRECT && !(tx.once & TX_ONCE_HASH)) {
        tx.once |= TX_ONCE_HASH;
        mgl_log("tex: texture name %u is %u or more: such names go to a hash", name, TX_DIRECT);
    }
    o = (TexObj *)mgl_alloc(sizeof *o);
    if (!o)
        return NULL;
    tx_obj_init(o, name);
    *pp = o;                    /* the end of the chain, or the table entry */
    if (++tx.objects > tx.objects_peak)
        tx.objects_peak = tx.objects;
    return o;
}

static void tx_unlink(TexObj *o)
{
    TexObj **pp = tx_slot(o->name);
    if (*pp == o)
        *pp = o->next;
}

static void tx_free_all(void)
{
    unsigned i;
    for (i = 1; i < TX_DIRECT; i++)
        if (tx.dir[i]) {
            tx_obj_free(tx.dir[i]);
            mgl_free(tx.dir[i]);
            tx.dir[i] = NULL;
        }
    for (i = 0; i < TX_HASH; i++)
        while (tx.hash[i]) {
            TexObj *o = tx.hash[i];
            tx.hash[i] = o->next;
            tx_obj_free(o);
            mgl_free(o);
        }
    tx_obj_free(&tx.def);
}

/* ---- layout and completeness ------------------------------------------------------------ */

static int tx_mip(GLenum min)
{
    return min != GL_NEAREST && min != GL_LINEAR;
}

/* o's layout on a TMU: the whole chain when every level is there with the size and format
 * GL 1.1's consistency rule asks for, else level 0 alone. 0 when level 0 has no image. */
static int tx_layout(const TexObj *o, TxLayout *L)
{
    int i, n, w0 = o->w[0], h0 = o->h[0], large;
    if (!w0)
        return 0;
    large = mgl_tc_lod(w0 > h0 ? w0 : h0);
    n = GR_LOD_1 - large + 1;
    for (i = 1; i < n; i++) {
        int wi = w0 >> i, hi = h0 >> i;
        if (wi < 1)
            wi = 1;
        if (hi < 1)
            hi = 1;
        if (o->w[i] != wi || o->h[i] != hi || o->lf[i].gfmt != o->lf[0].gfmt ||
            o->lf[i].base != o->lf[0].base)
            break;
    }
    if (i < n)
        n = 1;
    L->info.largeLod = large;
    L->info.smallLod = large + n - 1;
    L->info.aspectRatio = mgl_tc_aspect(w0, h0);
    L->info.format = o->lf[0].gfmt;
    L->info.data = NULL;
    L->nlev = n;
    L->key = 0x80000000u | (FxU32)L->info.format << 12 | (FxU32)L->info.largeLod << 8 |
             (FxU32)L->info.smallLod << 4 | (FxU32)L->info.aspectRatio;
    return 1;
}

/* drawable under its filter (GL 1.1): an image, and a whole chain for a mipmap filter */
static int tx_complete(const TexObj *o)
{
    TxLayout L;
    if (!tx_layout(o, &L))
        return 0;
    return !tx_mip(o->min) || L.info.smallLod == GR_LOD_1;
}

/* unit u's texture or its state changed: mgl_tex_ready starts again */
static void tx_unit_changed(MglCtx *c, int u)
{
    MglTexUnit *tu = &c->tx.unit[u];
    TexObj *o = tx.cur[u];
    GLenum base = o->w[0] ? o->lf[0].base : 0;
    if (tu->base != base)
        c->dirty |= MGL_DIRTY_COMBINE;
    tu->bound = o->name;
    tu->base = base;
    tu->complete = tx_complete(o);
    tu->ready = 0;
    c->dirty |= MGL_DIRTY_TEX0 << u;
}

static void tx_obj_changed(MglCtx *c, const TexObj *o)
{
    int u;
    for (u = 0; u < MGL_UNITS; u++)
        if (tx.cur[u] == o)
            tx_unit_changed(c, u);
}

/* a palette changed: every unit drawing a paletted texture looks again */
static void tx_pal_changed(MglCtx *c)
{
    int u;
    for (u = 0; u < MGL_UNITS; u++) {
        const TexObj *o = tx.cur[u];
        if (o->w[0] && o->lf[0].gfmt == GR_TEXFMT_P_8 && c->tx.unit[u].ready) {
            c->tx.unit[u].ready = 0;
            c->dirty |= MGL_DIRTY_TEX0 << u;
        }
    }
}

/* the palette o draws with, and its serial */
static FxU32 tx_pal_need(const MglCtx *c, const TexObj *o, const FxU32 **table)
{
    if (o->pal && !(c->gl.enables & MGL_EN_SHARED_PALETTE)) {
        *table = o->pal;
        return o->pal_serial;
    }
    *table = tx.shared;         /* also a texture with no palette of its own (until observed: Q9) */
    return tx.shared_serial;
}

/* ---- the TMU ------------------------------------------------------------------------------- */

static void tx_send(const TexObj *o, int t, FxU32 addr, const TxLayout *L)
{
    int i;
    for (i = 0; i < L->nlev; i++) {
        grTexDownloadMipMapLevelPartial(t, addr, L->info.largeLod + i, L->info.largeLod,
                                        L->info.aspectRatio, L->info.format,
                                        GR_MIPMAPLEVELMASK_BOTH, o->lv[i], 0, o->h[i] - 1);
        mgl_stats.tex_bytes += o->sz[i];
    }
}

/* units whose copy on TMU t was just evicted stop being ready */
static void tx_evicted(MglCtx *c, int t)
{
    int u;
    for (u = 0; u < MGL_UNITS; u++)
        if (c->tx.unit[u].tmu == t && c->tx.unit[u].ready && !tx.cur[u]->cp[t].h) {
            c->tx.unit[u].ready = 0;
            c->dirty |= MGL_DIRTY_TEX0 << u;
        }
}

/* o's copy on TMU t, current and stamped with this frame; 0 if it cannot be */
static int tx_resident(MglCtx *c, TexObj *o, int t, const TxLayout *L)
{
    TexCopy *cp = &o->cp[t];
    MglTmu *m = &tx.tmu[t];
    GrTexInfo info = L->info;
    FxU32 size;
    int evicts = 0;
    if (cp->h && cp->lay.key == L->key && !cp->stale) {
        mgl_tm_touch(m, cp->h);
        return 1;
    }
    size = grTexTextureMemRequired(GR_MIPMAPLEVELMASK_BOTH, &info);
    if (cp->h && cp->lay.key == L->key) {
        /* new texels in the same layout: in place, unless the copy was drawn in this
           frame - then a new block, the old one retired (until observed: Q19) */
        if (mgl_tm_busy(m, cp->h)) {
            FxU32 old = cp->h, got = mgl_tm_alloc(m, size, &cp->h);
            evicts = m->last_evicts;
            if (got)
                mgl_tm_release(m, old);         /* retired: cp->h holds the new handle */
            else if (!(tx.once & TX_ONCE_INPLACE)) {
                tx.once |= TX_ONCE_INPLACE;
                mgl_log("tex: TMU%d full: texture %u rewritten in place in the frame that drew "
                        "it (until observed: Q19)", t, o->name);
            }
        }
    } else {
        FxU32 got;
        if (cp->h)
            mgl_tm_release(m, cp->h);           /* zeroes cp->h; retired if drawn this frame */
        got = mgl_tm_alloc(m, size, &cp->h);
        evicts = m->last_evicts;
        if (!got) {
            if (evicts)
                tx_evicted(c, t);
            if (!(tx.once & TX_ONCE_NOMEM)) {
                tx.once |= TX_ONCE_NOMEM;
                mgl_log("!!! tex: no room on TMU%d for texture %u (%u bytes): drawn untextured",
                        t, o->name, size);
            }
            return 0;
        }
    }
    if (evicts)
        tx_evicted(c, t);
    mgl_tm_touch(m, cp->h);
    tx_send(o, t, mgl_tm_addr(m, cp->h), L);
    cp->lay = *L;
    cp->stale = 0;
    return 1;
}

/* the TMU's source and modes; only what changed is sent */
static void tx_hw(int t, FxU32 addr, const TxLayout *L, const TexObj *o)
{
    TxHw *hw = &tx.hw[t];
    FxI32 minf = (o->min == GL_NEAREST || o->min == GL_NEAREST_MIPMAP_NEAREST ||
                  o->min == GL_NEAREST_MIPMAP_LINEAR) ? GR_TEXTUREFILTER_POINT_SAMPLED
                                                      : GR_TEXTUREFILTER_BILINEAR;
    FxI32 magf = o->mag == GL_NEAREST ? GR_TEXTUREFILTER_POINT_SAMPLED : GR_TEXTUREFILTER_BILINEAR;
    FxI32 cs = o->wrap_s == GL_CLAMP ? GR_TEXTURECLAMP_CLAMP : GR_TEXTURECLAMP_WRAP;
    FxI32 ct = o->wrap_t == GL_CLAMP ? GR_TEXTURECLAMP_CLAMP : GR_TEXTURECLAMP_WRAP;
    /* *_MIPMAP_LINEAR as *_MIPMAP_NEAREST, no LOD blend (until observed: plan 4.9) */
    FxI32 mip = tx_mip(o->min) && L->info.smallLod == GR_LOD_1 ? GR_MIPMAP_NEAREST
                                                                : GR_MIPMAP_DISABLE;
    if (!hw->valid || hw->addr != addr || hw->info.smallLod != L->info.smallLod ||
        hw->info.largeLod != L->info.largeLod || hw->info.aspectRatio != L->info.aspectRatio ||
        hw->info.format != L->info.format) {
        GrTexInfo info = L->info;
        grTexSource(t, addr, GR_MIPMAPLEVELMASK_BOTH, &info);
        hw->addr = addr;
        hw->info = L->info;
    }
    if (!hw->valid || hw->minf != minf || hw->magf != magf) {
        grTexFilterMode(t, minf, magf);
        hw->minf = minf;
        hw->magf = magf;
    }
    if (!hw->valid || hw->cs != cs || hw->ct != ct) {
        grTexClampMode(t, cs, ct);
        hw->cs = cs;
        hw->ct = ct;
    }
    if (!hw->valid || hw->mip != mip) {
        grTexMipMapMode(t, mip, FXFALSE);
        hw->mip = mip;
    }
    hw->valid = 1;
}

static int tx_make_ready(MglCtx *c, int u)
{
    MglTexUnit *tu = &c->tx.unit[u];
    TexObj *o = tx.cur[u];
    FxI32 t = tu->tmu;
    TxLayout L;
    tu->ready = 0;
    if (t < 0 || t >= tx.ntmu || !tx_layout(o, &L))
        return 0;
    tu->complete = !tx_mip(o->min) || L.info.smallLod == GR_LOD_1;
    if (!tu->complete) {
        if (!(tx.once & TX_ONCE_INCOMPL)) {
            tx.once |= TX_ONCE_INCOMPL;
            mgl_log("tex: texture %u has a mipmap filter and no whole chain: drawn untextured, "
                    "as GL 1.1 says (until observed: plan 4.9)", o->name);
        }
        return 0;
    }
    if (!tx_resident(c, o, t, &L))
        return 0;
    if (L.info.format == GR_TEXFMT_P_8) {
        const FxU32 *table;
        FxU32 s = tx_pal_need(c, o, &table);
        if (s != tx.pal_loaded) {
            int v;
            grTexDownloadTable(t, GR_TEXTABLE_PALETTE, (void *)table);   /* both TMUs */
            tx.pal_loaded = s;
            for (v = 0; v < MGL_UNITS; v++) {
                const FxU32 *other;
                const TexObj *ov = tx.cur[v];
                if (v == u || !c->tx.unit[v].ready || !ov->w[0] ||
                    ov->lf[0].gfmt != GR_TEXFMT_P_8 || tx_pal_need(c, ov, &other) == s)
                    continue;
                c->tx.unit[v].ready = 0;    /* it needs the other palette */
                c->dirty |= MGL_DIRTY_TEX0 << v;
                if (!(tx.once & TX_ONCE_PALCLASH)) {
                    tx.once |= TX_ONCE_PALCLASH;
                    mgl_log("tex: units %d and %d draw paletted textures with different "
                            "palettes; the TMUs hold one", u, v);
                }
            }
        }
    }
    tx_hw(t, mgl_tm_addr(&tx.tmu[t], o->cp[t].h), &L, o);
    mgl_tc_ts(o->w[0], o->h[0], c->xf.ts[u]);    /* until observed: Q12 */
    tu->ready = 1;
    return 1;
}

/* ---- mgl.h's tex.c functions ---------------------------------------------------------------- */

void mgl_tex_init(MglCtx *c)
{
    int t, u;
    tx_free_all();
    memset(&tx, 0, sizeof tx);
    tx_obj_init(&tx.def, 0);
    tx.dir[0] = &tx.def;
    tx.ntmu = c->wg.ntmu < 0 ? 0 : c->wg.ntmu > MGL_GR_TMUS ? MGL_GR_TMUS : c->wg.ntmu;
    for (t = 0; t < tx.ntmu; t++) {
        mgl_tm_init(&tx.tmu[t], grTexMinAddress(t), (FxU32)c->wg.tmu_ram[t] << 20);
        mgl_log("tex: TMU%d 0x%06x-0x%06x (%d MB)", t, tx.tmu[t].base, tx.tmu[t].top,
                c->wg.tmu_ram[t]);
    }
    for (u = 0; u < MGL_UNITS; u++) {
        c->tx.unit[u].tmu = u < tx.ntmu ? u : -1;    /* until observed: Q8 */
        tx.cur[u] = &tx.def;
        tx_unit_changed(c, u);
    }
    tx.shared_serial = tx.serial = 1;                /* the shared palette starts black */
    if (tx.ntmu < MGL_UNITS)
        mgl_log("tex: %d TMU(s): unit 1 draws untextured", tx.ntmu);
}

void mgl_tex_shutdown(MglCtx *c)
{
    int u;
    mgl_log("tex: %d texture(s) at the end, %d at most; shadows %u bytes at most; "
            "%u eviction(s)", tx.objects, tx.objects_peak, tx.shadow_peak,
            tx.tmu[0].evicts + tx.tmu[1].evicts);
    tx_free_all();
    memset(&tx, 0, sizeof tx);
    tx_obj_init(&tx.def, 0);            /* a late GL call finds texture 0, not NULL */
    tx.dir[0] = &tx.def;
    for (u = 0; u < MGL_UNITS; u++) {
        tx.cur[u] = &tx.def;
        c->tx.unit[u].bound = 0;
        c->tx.unit[u].base = 0;
        c->tx.unit[u].complete = 0;
        c->tx.unit[u].ready = 0;
        c->tx.unit[u].tmu = -1;         /* tx.ntmu is 0: nothing is drawn textured */
    }
}

int mgl_tex_ready(MglCtx *c, int u)
{
    MglTexUnit *tu;
    if ((unsigned)u >= MGL_UNITS || !tx.cur[u])
        return 0;
    tu = &c->tx.unit[u];
    if (tu->ready && (unsigned)tu->tmu < (unsigned)tx.ntmu) {
        const TexObj *o = tx.cur[u];
        FxU32 h = o->cp[tu->tmu].h;
        if (h) {
            const FxU32 *table;
            if (o->lf[0].gfmt != GR_TEXFMT_P_8 || tx_pal_need(c, o, &table) == tx.pal_loaded) {
                mgl_tm_touch(&tx.tmu[tu->tmu], h);
                return 1;
            }
        }
    }
    return tx_make_ready(c, u);
}

void mgl_tex_frame(MglCtx *c)
{
    int t;
    (void)c;
    for (t = 0; t < tx.ntmu; t++)
        mgl_tm_frame(&tx.tmu[t]);       /* retired blocks come back; stamps age by one */
}

/* ---- GL entry points ------------------------------------------------------------------------ */

static int tx_inside(const MglCtx *c, const char *what)
{
    if (c->vx.prim == MGL_PRIM_NONE)
        return 0;
    mgl_unsupported(what, GL_TEXTURE_2D);       /* GL_INVALID_OPERATION */
    return 1;
}

void MGLAPI glBindTexture(GLenum target, GLuint texture)
{
    MglCtx *c = mgl_cur;
    TexObj *o;
    int u;
    if (!c) {
        mgl_nocontext("glBindTexture");
        return;
    }
    if (target != GL_TEXTURE_2D) {
        mgl_unsupported("glBindTexture target", target);
        return;
    }
    if (tx_inside(c, "glBindTexture inside glBegin"))
        return;
    u = tx_unit(c);
    o = tx_find(texture, 1);
    if (!o || o == tx.cur[u])
        return;
    tx.cur[u] = o;
    tx_unit_changed(c, u);
}

void MGLAPI glDeleteTextures(GLsizei n, const GLuint *textures)
{
    MglCtx *c = mgl_cur;
    GLsizei i;
    if (!c) {
        mgl_nocontext("glDeleteTextures");
        return;
    }
    if (n < 0) {
        mgl_unsupported("glDeleteTextures n", (FxU32)n);   /* GL_INVALID_VALUE */
        return;
    }
    if (!n || tx_inside(c, "glDeleteTextures inside glBegin"))
        return;
    if (!textures) {
        mgl_unsupported("glDeleteTextures NULL", (FxU32)n);
        return;
    }
    for (i = 0; i < n; i++) {
        TexObj *o;
        int u;
        if (!textures[i])
            continue;                   /* texture 0 is never deleted */
        o = tx_find(textures[i], 0);
        if (!o)
            continue;
        for (u = 0; u < MGL_UNITS; u++)
            if (tx.cur[u] == o) {
                tx.cur[u] = &tx.def;    /* the binding goes back to 0 (GL 1.1) */
                tx_unit_changed(c, u);
            }
        tx_unlink(o);
        tx_obj_free(o);
        mgl_free(o);
        tx.objects--;
    }
}

/* the source rows' stride: GL 1.1's default unpack alignment of 4, because glPixelStorei is
 * a stub (until observed: Q9). Quake II packs every 1-byte mip level tightly and sets no
 * alignment (its demo1 over mglx under Wine logs a 2x2), so where the two rules part - more
 * than one row, each not a multiple of 4 bytes: a 1-byte level narrower than 4 texels, such
 * as the 2x2 of a paletted chain - rows after the first are read from other bytes than the
 * game wrote. Logged once per context, so a game's log says whether it sends one (review
 * 2026-12-22) */
static int tx_stride(const char *fn, GLsizei width, GLsizei height, int src_bpp)
{
    int stride = mgl_tc_stride(width, src_bpp);
    if (height > 1 && stride != width * src_bpp && !(tx.once & TX_ONCE_UNPACK)) {
        tx.once |= TX_ONCE_UNPACK;
        mgl_log("tex: %s %dx%d of %d-byte texels: rows read %d bytes apart, as "
                "GL_UNPACK_ALIGNMENT 4 says, not %d (until observed: Q9)", fn, (int)width,
                (int)height, src_bpp, stride, (int)width * src_bpp);
    }
    return stride;
}

void MGLAPI glTexImage2D(GLenum target, GLint level, GLint internalformat, GLsizei width,
                         GLsizei height, GLint border, GLenum format, GLenum type,
                         const GLvoid *pixels)
{
    MglCtx *c = mgl_cur;
    TexObj *o;
    MglTcFmt f;
    FxU32 bytes;
    int r;
    if (!c) {
        mgl_nocontext("glTexImage2D");
        return;
    }
    if (target != GL_TEXTURE_2D) {
        mgl_unsupported("glTexImage2D target", target);
        return;
    }
    if (tx_inside(c, "glTexImage2D inside glBegin"))
        return;
    if (level < 0 || level >= MGL_TC_MAX_LEVELS) {
        mgl_unsupported("glTexImage2D level", (FxU32)level);
        return;
    }
    if (border != 0) {
        mgl_unsupported("glTexImage2D border", (FxU32)border);
        return;
    }
    if (mgl_tc_lod(width) < 0 || mgl_tc_lod(height) < 0) {
        /* a power of two from 1 to 256 (plan 4.9): larger sides are refused */
        mgl_unsupported("glTexImage2D size (width << 16 | height)",
                        (FxU32)width << 16 | ((FxU32)height & 0xFFFFu));
        return;
    }
    if (mgl_tc_aspect(width, height) < 0) {
        mgl_unsupported("glTexImage2D wider than 8:1 (width << 16 | height)",   /* Q18 */
                        (FxU32)width << 16 | (FxU32)height);
        return;
    }
    r = mgl_tc_choose(internalformat, format, type, &f);
    if (r == MGL_TC_BAD_INTERNAL) {
        mgl_unsupported("glTexImage2D internalformat", (FxU32)internalformat);
        return;
    }
    if (r == MGL_TC_BAD_TYPE) {
        mgl_unsupported("glTexImage2D type", type);
        return;
    }
    if (r != MGL_TC_OK) {
        mgl_unsupported("glTexImage2D format", format);
        return;
    }
    o = tx.cur[tx_unit(c)];
    bytes = (FxU32)(width * height * f.bpp);
    if (!tx_level_alloc(o, level, bytes)) {
        o->cp[0].stale = o->cp[1].stale = 1;
        tx_obj_changed(c, o);
        return;
    }
    if (pixels)
        mgl_tc_convert(&f, (const FxU8 *)pixels,
                       tx_stride("glTexImage2D", width, height, f.src_bpp), width, height,
                       o->lv[level], width * f.bpp, tx_round());
    else
        memset(o->lv[level], 0, bytes);
    o->w[level] = width;
    o->h[level] = height;
    o->lf[level] = f;
    o->cp[0].stale = o->cp[1].stale = 1;        /* every TMU copy */
    mgl_stats.tex_images++;
    tx_obj_changed(c, o);
}

void MGLAPI glTexSubImage2D(GLenum target, GLint level, GLint xoffset, GLint yoffset,
                            GLsizei width, GLsizei height, GLenum format, GLenum type,
                            const GLvoid *pixels)
{
    MglCtx *c = mgl_cur;
    TexObj *o;
    MglTcFmt f;
    int t, row;
    FxU8 *first;
    if (!c) {
        mgl_nocontext("glTexSubImage2D");
        return;
    }
    if (target != GL_TEXTURE_2D) {
        mgl_unsupported("glTexSubImage2D target", target);
        return;
    }
    if (tx_inside(c, "glTexSubImage2D inside glBegin"))
        return;
    o = tx.cur[tx_unit(c)];
    if (level < 0 || level >= MGL_TC_MAX_LEVELS || !o->w[level]) {
        mgl_unsupported("glTexSubImage2D level without an image", (FxU32)level);
        return;
    }
    if (xoffset < 0 || yoffset < 0 || width < 0 || height < 0 || xoffset > o->w[level] ||
        yoffset > o->h[level] || width > o->w[level] - xoffset ||
        height > o->h[level] - yoffset) {
        mgl_unsupported("glTexSubImage2D rectangle (x << 16 | y)",
                        (FxU32)xoffset << 16 | ((FxU32)yoffset & 0xFFFFu));
        return;
    }
    f = o->lf[level];
    f.src = format;
    f.src_bpp = mgl_tc_src_bpp(format, type);
    if (!f.src_bpp || (f.base == GL_COLOR_INDEX) != (format == GL_COLOR_INDEX)) {
        mgl_unsupported(type != GL_UNSIGNED_BYTE ? "glTexSubImage2D type" : "glTexSubImage2D format",
                        type != GL_UNSIGNED_BYTE ? type : format);
        return;
    }
    if (!width || !height)
        return;
    if (!pixels) {
        mgl_unsupported("glTexSubImage2D NULL pixels", (FxU32)level);
        return;
    }
    row = o->w[level] * f.bpp;
    first = o->lv[level] + yoffset * row;
    mgl_tc_convert(&f, (const FxU8 *)pixels,
                   tx_stride("glTexSubImage2D", width, height, f.src_bpp), width, height,
                   first + xoffset * f.bpp, row, tx_round());
    mgl_stats.tex_subs++;
    /* whole rows to every resident copy, now (until observed: Q19, Q20) */
    for (t = 0; t < tx.ntmu; t++) {
        const TexCopy *cp = &o->cp[t];
        if (!cp->h || cp->stale || level >= cp->lay.nlev)
            continue;
        grTexDownloadMipMapLevelPartial(t, mgl_tm_addr(&tx.tmu[t], cp->h),
                                        cp->lay.info.largeLod + level, cp->lay.info.largeLod,
                                        cp->lay.info.aspectRatio, cp->lay.info.format,
                                        GR_MIPMAPLEVELMASK_BOTH, first, yoffset,
                                        yoffset + height - 1);
        mgl_stats.tex_bytes += (FxU32)(row * height);
    }
}

/* param as one of n GL enums, 0 if none (a float compare: no float-to-int conversion) */
static GLenum tx_penum(GLfloat param, const GLenum *list, int n)
{
    int i;
    for (i = 0; i < n; i++)
        if (param == (GLfloat)list[i])
            return list[i];
    return 0;
}

static FxU32 tx_fbits(GLfloat f)
{
    union { GLfloat f; FxU32 u; } b;
    b.f = f;
    return b.u;
}

void MGLAPI glTexParameterf(GLenum target, GLenum pname, GLfloat param)
{
    static const GLenum mins[6] = { GL_NEAREST, GL_LINEAR, GL_NEAREST_MIPMAP_NEAREST,
                                    GL_LINEAR_MIPMAP_NEAREST, GL_NEAREST_MIPMAP_LINEAR,
                                    GL_LINEAR_MIPMAP_LINEAR };
    static const GLenum wraps[2] = { GL_REPEAT, GL_CLAMP };
    MglCtx *c = mgl_cur;
    TexObj *o;
    GLenum v, *field;
    if (!c) {
        mgl_nocontext("glTexParameterf");
        return;
    }
    if (target != GL_TEXTURE_2D) {
        mgl_unsupported("glTexParameterf target", target);
        return;
    }
    o = tx.cur[tx_unit(c)];
    switch (pname) {
    case GL_TEXTURE_MIN_FILTER:
        v = tx_penum(param, mins, 6);
        field = &o->min;
        break;
    case GL_TEXTURE_MAG_FILTER:
        v = tx_penum(param, mins, 2);
        field = &o->mag;
        break;
    case GL_TEXTURE_WRAP_S:
        v = tx_penum(param, wraps, 2);
        field = &o->wrap_s;
        break;
    case GL_TEXTURE_WRAP_T:
        v = tx_penum(param, wraps, 2);
        field = &o->wrap_t;
        break;
    case GL_TEXTURE_PRIORITY:
        return;                         /* accepted; texmem's LRU decides */
    default:
        mgl_unsupported("glTexParameterf pname", pname);
        return;
    }
    if (!v) {
        mgl_unsupported(pname == GL_TEXTURE_MIN_FILTER ? "glTexParameterf MIN_FILTER (float bits)"
                        : pname == GL_TEXTURE_MAG_FILTER ? "glTexParameterf MAG_FILTER (float bits)"
                        : "glTexParameterf WRAP (float bits)", tx_fbits(param));
        return;
    }
    if (c->vx.prim != MGL_PRIM_NONE && !(tx.once & TX_ONCE_INBEGIN)) {
        tx.once |= TX_ONCE_INBEGIN;
        mgl_log("tex: glTexParameterf inside glBegin/glEnd: applies from the next glBegin "
                "(plan 10, M3: unmeasured)");
    }
    if (*field == v)
        return;
    *field = v;
    tx_obj_changed(c, o);
}

void MGLAPI glColorTableEXT(GLenum target, GLenum internalformat, GLsizei width, GLenum format,
                            GLenum type, const GLvoid *table)
{
    MglCtx *c = mgl_cur;
    TexObj *o = NULL;
    int r;
    if (!c) {
        mgl_nocontext("glColorTableEXT");
        return;
    }
    if (target != GL_SHARED_TEXTURE_PALETTE_EXT && target != GL_TEXTURE_2D) {
        mgl_unsupported("glColorTableEXT target", target);
        return;
    }
    if (tx_inside(c, "glColorTableEXT inside glBegin"))
        return;
    if (width < 1 || width > 256 || (width & (width - 1))) {
        mgl_unsupported("glColorTableEXT width", (FxU32)width);  /* a power of two (EXT) */
        return;
    }
    r = mgl_tc_palette((GLint)internalformat, format, type, (const FxU8 *)table, width, tx.tmp);
    if (r == MGL_TC_PAL_REFUSED) {
        mgl_unsupported("glColorTableEXT internalformat, format or type", internalformat);
        return;
    }
    if (r == MGL_TC_PAL_NOALPHA)
        mgl_unsupported("glColorTableEXT alpha: P_8 draws alpha 255 (Q9)", internalformat);
    if (target == GL_TEXTURE_2D) {
        o = tx.cur[tx_unit(c)];
        if (!o->pal) {
            o->pal = (FxU32 *)mgl_alloc(sizeof tx.tmp);
            if (!o->pal)
                return;
        }
        memcpy(o->pal, tx.tmp, sizeof tx.tmp);
        o->pal_serial = ++tx.serial;
    } else {
        memcpy(tx.shared, tx.tmp, sizeof tx.tmp);
        tx.shared_serial = ++tx.serial;
    }
    tx_pal_changed(c);
}

void MGLAPI gl3DfxSetPaletteEXT(GLuint *palette)
{
    MglCtx *c = mgl_cur;
    if (!c) {
        mgl_nocontext("gl3DfxSetPaletteEXT");
        return;
    }
    if (!palette) {
        mgl_unsupported("gl3DfxSetPaletteEXT NULL", 0);
        return;
    }
    if (tx_inside(c, "gl3DfxSetPaletteEXT inside glBegin"))
        return;
    /* 256 entries 0xAARRGGBB, Glide's own palette layout (until observed: Q9) */
    memcpy(tx.shared, palette, sizeof tx.shared);
    tx.shared_serial = ++tx.serial;
    tx_pal_changed(c);
}
