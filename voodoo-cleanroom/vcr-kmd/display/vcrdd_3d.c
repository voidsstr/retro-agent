/*
 * vcrdd_3d.c - the 3D engine (Banshee / Voodoo3 / VSA-100), driven from the
 * display driver for its Direct3D HAL (vcrdd_d3d.c).
 *
 * Straight register writes through the PCI FIFO, the same transport as the
 * 2D engine (vcrdd_2d.c: the sync rules). Every room check here is
 * VcrDd3dRoom's, the 3D emitters' own entry: VcrDdRoom's loop with
 * Diag\\D3DFastSetup bit 1 clear, the FIFO credit with it (G48,
 * include/vcr_fifocredit.h). Every site asks for at least the entries it then
 * writes - the credit rests on that. Triangles go through the
 * triangle setup unit: a vertex is written to the s* registers and the unit
 * computes the gradients itself - sBeginTriCMD after a triangle's first
 * vertex, sDrawTriCMD after each of the other two. Clears are fastfillCMD
 * (colour from c1, depth from zaColor) inside the clip rectangle.
 *
 * THIS FILE USES THE FPU. It is compiled without -mgeneral-regs-only (see
 * the Makefile), and every entry point is called between
 * EngSaveFloatingPointState and EngRestoreFloatingPointState by the HAL: a
 * display driver runs in kernel mode, where the FPU state belongs to the
 * interrupted thread.
 */
#include "vcrdd.h"
#include "vcrdd_3d.h"
#include "../include/vcr_fog.h"
#include "../include/vcr_3dseq.h"
#include "../include/vcr_texlod.h"
#include "../include/vcr_tiled.h"    /* the tiled buffer lab's stride words */
#include "../include/vcr_vtxplan.h"  /* what a vertex carries (D3DFastSetup bits 0, 4) */
#include "../include/vcr_3dstrip.h"  /* vcr_strip_big: G49's S/W guard (bits 2 and 3) */

/* one 3D register write. With the Direct3D command FIFO armed
 * (Diag\\D3DCmdFifo, vcrdd_cmdfifo.c) it is collected instead, in order, and
 * goes out as packet 1; off (the default) it is the store it always was */
static void w3(VCR_PDEV *pd, ULONG off, ULONG v)
{
    if (pd->cf.staging) {
        VcrDdCfStage(pd, off, v);
        return;
    }
    *(volatile ULONG *)(pd->pjRegs + V3D_BASE + off) = v;
}

static float fbits(ULONG u)
{
    union { float f; ULONG u; } x;
    x.u = u;
    return x.f;
}

/* ---- the render target ----------------------------------------------------------- */

BOOL VcrDd3dTarget(VCR_PDEV *pd, const vcr3d_target *t)
{
    /* the writes are vcr_3dseq.h's, where the host test checks them one by
     * one. VSA-100: the 3D pixel size (16, or 32 with a 32-bit 24+8 aux
     * buffer - only with Diag\\D3D32) and every channel written, as
     * _grRenderMode does; a 32 bpp target then writes stencilMode =
     * stencilOp = 0: the stencil byte of its aux buffer is live, and whatever
     * a Glide/OpenGL session left there must neither fail nor rewrite our
     * pixels. A 16 bpp target is the proven sequence, write for write. A
     * Banshee/Voodoo3 has neither register and renders 16 bpp only. Any
     * format but 16 (or 32 where it is allowed) is refused on every chip,
     * before a write. */
    vcr_regw w[VCR_3D_TARGET_MAX];
    ULONG n = vcr_3d_target_seq(pd->napalm, pd->rt32, t->fmt, t->rt_off, t->rt_pitch, t->z_off,
                                t->z_pitch, t->width, t->height, w), i, tiled;
    if (!n)
        return FALSE;
    /* the first 3D write of a prepare (vcrdd_d3d.c): the Direct3D command FIFO
     * armed here when it is on and is not (Diag\\D3DCmdFifo, vcrdd_cmdfifo.c) -
     * refused, the writes below are the direct path's */
    if (pd->cf.on && !pd->cf.armed)
        VcrDdCfWant(pd);
    /* the tiled buffer lab (vcrdd_lab.c, measurement only): words of 0 - the
     * lab off, or a buffer it refused - change no write (vcr_tiled.h) */
    tiled = vcr_tiled_patch(w, n, t->col_word, t->aux_word);
    /* 7: what every 16 bpp target has always waited for (6 writes on a
     * Banshee/Voodoo3, 7 on a VSA-100); a 32 bpp target waits for its 9 */
    if (!VcrDd3dRoom(pd, n > 7 ? n : 7))
        return FALSE;
    for (i = 0; i < n; i++)
        w3(pd, w[i].off, w[i].val);
    pd->g2d_busy = 1;
    if (tiled)
        g_vcr_lab_writes++;
    return TRUE;
}

/* ---- state -------------------------------------------------------------------------- */

BOOL VcrDd3dState(VCR_PDEV *pd, const vcr3d_regs *r)
{
    if (!VcrDd3dRoom(pd, 12))
        return FALSE;
    w3(pd, V3D_FBZCOLORPATH, r->fbzColorPath);
    w3(pd, V3D_FBZMODE, r->fbzMode);
    w3(pd, V3D_ALPHAMODE, r->alphaMode);
    w3(pd, V3D_FOGMODE, r->fogMode);
    w3(pd, V3D_FOGCOLOR, r->fogColor);
    w3(pd, V3D_C0, r->c0);
    w3(pd, V3D_C1, r->c1);
    w3(pd, V3D_SSETUPMODE, r->setupMode);
    if ((r->fogMode & FM_ENABLE) &&
        (!pd->fog_valid || memcmp(pd->fog_loaded, r->fog_table, sizeof pd->fog_loaded))) {
        unsigned char t[VCR_FOG_TABLE_ENTRIES];
        ULONG i;
        vcr_fog_table((int)r->fog_table[0], fbits(r->fog_table[1]), fbits(r->fog_table[2]),
                      fbits(r->fog_table[3]), t);
        for (i = 0; i < 32; i++) {
            if ((i & 7) == 0 && !VcrDd3dRoom(pd, 8))
                return FALSE;
            w3(pd, V3D_FOGTABLE + 4 * i, vcr_fog_reg(t, (int)i));
        }
        memcpy(pd->fog_loaded, r->fog_table, sizeof pd->fog_loaded);
        pd->fog_valid = 1;
        if (!VcrDd3dRoom(pd, 4))
            return FALSE;
    }
    /* a compressed texture (VSA-100, Diag\\D3DBigTex bit 1): 3dfx's h5 Glide
     * idles the TMUs first - "a minor hardware bug when switching from a
     * non-compressed texture to a compressed one" (gtex.c grTexSource: nopCMD
     * to TMU0|TMU1). Before EVERY compressed state write here, which covers
     * each such switch. Never on a Voodoo3: nothing sets TM_COMPRESSED there */
    if ((r->textured && (r->textureMode & TM_COMPRESSED)) ||
        (r->textured1 && (r->textureMode1 & TM_COMPRESSED))) {
        if (!VcrDd3dRoom(pd, 5))
            return FALSE;
        w3(pd, V3D_TMU0 + V3D_TMU1 + V3D_NOPCMD, 0);
    }
    if (r->textured) {
        w3(pd, V3D_TMU0 + V3D_TEXTUREMODE, r->textureMode);
        w3(pd, V3D_TMU0 + V3D_TLOD, r->tLOD);
        w3(pd, V3D_TMU0 + V3D_TDETAIL, 0);
        w3(pd, V3D_TMU0 + V3D_TEXBASEADDR, r->texBaseAddr);
    }
    if (r->textured1) {
        if (!VcrDd3dRoom(pd, 4))
            return FALSE;
        w3(pd, V3D_TMU1 + V3D_TEXTUREMODE, r->textureMode1);
        w3(pd, V3D_TMU1 + V3D_TLOD, r->tLOD1);
        w3(pd, V3D_TMU1 + V3D_TDETAIL, 0);
        w3(pd, V3D_TMU1 + V3D_TEXBASEADDR, r->texBaseAddr1);
    }
    pd->g2d_busy = 1;
    return TRUE;
}

/* ---- clear --------------------------------------------------------------------------- */

/* fastfill every rectangle: colour from c1, depth from zaColor, only where
 * the fbzMode write masks allow. Leaves fbzMode, c1, the clip changed - the
 * HAL re-sends its state before the next draw. */
BOOL VcrDd3dClear(VCR_PDEV *pd, const vcr3d_target *t, ULONG what, ULONG argb, ULONG zbits,
                  const RECTL *rc, ULONG n)
{
    ULONG i, mode = FZ_RECTCLIP;
    float z;
    ULONG zv;
    if (what & VCR3D_CLEAR_COLOR)
        mode |= FZ_RGBWRITE;
    if ((what & VCR3D_CLEAR_Z) && t->z_on)      /* z_on, not z_off: a Z may sit at 0 */
        mode |= FZ_ZAWRITE;
    z = fbits(zbits);
    z = z < 0.0f ? 0.0f : z > 1.0f ? 1.0f : z;
    /* zaColor[23:0] is the depth (h3defs.h SST_ZACOLOR_DEPTH): 16 bits of it
     * at 16 bpp, all 24 at 32 bpp. [31:24] is SST_ZACOLOR_ALPHA - NOT the
     * stencil: with stencilMode 0 (VcrDd3dTarget writes it for every 32 bpp
     * target, the only kind with a 24+8 aux buffer) a clear leaves the
     * stencil byte untouched, and nothing here ever reads it */
    zv = t->fmt == VCR_RT_32 ? (ULONG)(z * 16777215.0f + 0.5f) : (ULONG)(z * 65535.0f + 0.5f);
    if (zv > vcr_rt_zmax(t->fmt))
        zv = vcr_rt_zmax(t->fmt);
    if (!VcrDd3dRoom(pd, 3))
        return FALSE;
    w3(pd, V3D_FBZMODE, mode);
    w3(pd, V3D_C1, argb);
    w3(pd, V3D_ZACOLOR, zv);
    for (i = 0; i < n; i++) {
        LONG l = rc[i].left < 0 ? 0 : rc[i].left, tp = rc[i].top < 0 ? 0 : rc[i].top;
        LONG r = rc[i].right > (LONG)t->width ? (LONG)t->width : rc[i].right;
        LONG b = rc[i].bottom > (LONG)t->height ? (LONG)t->height : rc[i].bottom;
        if (r <= l || b <= tp)
            continue;
        if (!VcrDd3dRoom(pd, 3))
            return FALSE;
        w3(pd, V3D_CLIPLEFTRIGHT, ((ULONG)l << 16) | (ULONG)r);
        w3(pd, V3D_CLIPBOTTOMTOP, ((ULONG)tp << 16) | (ULONG)b);
        w3(pd, V3D_FASTFILLCMD, 0);
    }
    if (!VcrDd3dRoom(pd, 2))
        return FALSE;
    w3(pd, V3D_CLIPLEFTRIGHT, t->width & 0xfff);
    w3(pd, V3D_CLIPBOTTOMTOP, t->height & 0xfff);
    pd->g2d_busy = 1;
    return TRUE;
}

/* ---- triangles ------------------------------------------------------------------------ */

/* A vertex is BUILT, then EMITTED (designs G48/G58, the "vertex diet"): the
 * builder makes the (register, value) list of one vertex and the command
 * after it; the emitter writes the list. With Diag\\D3DFastSetup 0 the two
 * together are the proven vertex(), write for write: VcrDd3dRoom(9/12/15) -
 * VcrDdRoom's own loop - then sVx, sVy, the four colour floats, sVz, sOowfbi
 * [, sOow0 sSow0 sTow0] [, sOow1 sSow1 sTow1], then sBeginTriCMD or
 * sDrawTriCMD (tests/python/test_vcr_kmd_fastsetup.py runs both against the
 * build before this, c41a4608, and compares every register write and status
 * read). One builder with switchable branches, not a second copy of
 * vertex(): G49, G25, G23 and G92 all change what a vertex sends, and two
 * copies would drift. */
typedef struct vtx_seq {
    vcr_regw   *w;
    ULONG       n;
} vtx_seq;

static void wu(vtx_seq *q, ULONG off, ULONG v)
{
    q->w[q->n].off = off;
    q->w[q->n].val = v;
    q->n++;
}

static void wf(vtx_seq *q, ULONG off, float f)
{
    union { float f; ULONG u; } x;
    x.f = f;
    wu(q, off, x.u);
}

/* one vertex and the command after it, in the setup unit's order
 * (include/vcr_vtxplan.h vcr_vtx_layout): exactly the parameters d->sm - the
 * sSetupMode VcrDd3dState sent, decided in vcrdd_d3d.c vtx_plan() - names.
 * With D3DFastSetup 0, sm is RGB|A|Z|WFBI plus W0|ST0 exactly when
 * d->textured and W1|ST1 exactly when d->textured1 (prepare()), so these are
 * the proven writes. Returns the count: vcr_vtx_words(d->sm, d->packed) + 1 */
static ULONG vertex_seq(const vcr3d_draw *d, const UCHAR *v, ULONG cmd, vcr_regw *w)
{
    const float *p = (const float *)v;          /* x, y, z, rhw: D3DFVF_XYZRHW */
    float oow = p[3];
    ULONG sm = d->sm;
    ULONG argb = d->diff_off ? *(const ULONG *)(v + d->diff_off) : 0xffffffffu;
    vtx_seq q;
    q.w = w;
    q.n = 0;
    wf(&q, V3D_SVX, p[0] + d->xy_bias);
    wf(&q, V3D_SVY, p[1] + d->xy_bias);
    if (d->packed) {
        /* Diag\\D3DFastSetup bit 0 (G58 part A): ONE write, the raw D3DCOLOR -
         * sARGB is A R G B in bits 31:0, D3DCOLOR's own layout (spec 8.61), as
         * 3dfx's NT V5 HAL sends it; and it reaches the FBI and the TMUs,
         * where sRed..sAlpha reach the FBI only (spec register table) */
        if (sm & (SM_RGB | SM_A))
            wu(&q, V3D_SARGB, argb);
    } else {
        /* The colour as four FLOATS (0..255), as 3dfx's h5 Glide feeds the
         * setup unit (built GLIDE_PACKED_RGB=0: sRed/sGreen/sBlue/sAlpha,
         * gxdraw.c); the vendor's D3D HAL sends the packed D3DCOLOR, and both
         * work. (A gouraud failure on .124 was blamed on sARGB first; it was
         * the missing PARMADJUST - vcrdd_d3d.c compute_regs.) */
        if (sm & SM_RGB) {
            wf(&q, V3D_SRED, (float)((argb >> 16) & 0xff));
            wf(&q, V3D_SGREEN, (float)((argb >> 8) & 0xff));
            wf(&q, V3D_SBLUE, (float)(argb & 0xff));
        }
        if (sm & SM_A)
            wf(&q, V3D_SALPHA, (float)(argb >> 24));
    }
    if (sm & SM_Z)
        wf(&q, V3D_SVZ, p[2] * d->z_scale);
    if (sm & SM_WFBI) {
        if (d->fog_vertex) {
            /* the fog factor rides in the specular alpha (255 = no fog): the
             * chip's fog table is a ramp, and 1/W is chosen to land on it */
            ULONG sa = (*(const ULONG *)(v + d->spec_off)) >> 24;
            wf(&q, V3D_SOOWFBI, vcr_fog_ramp_oow(1.0f - (float)sa * (1.0f / 255.0f)));
        } else {
            wf(&q, V3D_SOOWFBI, oow);
        }
    }
    if (sm & SM_W0)
        wf(&q, V3D_SOOW0, oow);
    if (sm & SM_ST0) {
        const float *uv = (const float *)(v + d->tex_off);
        wf(&q, V3D_SSOW0, uv[0] * d->s_scale * oow);
        wf(&q, V3D_STOW0, uv[1] * d->t_scale * oow);
    }
    /* Diag\\D3DFastSetup bit 4 (G58 part B) clears W1 in sm: TMU1 then takes
     * W0 - which this HAL always made the same rhw anyway */
    if (sm & SM_W1)
        wf(&q, V3D_SOOW1, oow);
    if (sm & SM_ST1) {
        const float *uv = (const float *)(v + d->tex1_off);
        wf(&q, V3D_SSOW1, uv[0] * d->s_scale1 * oow);
        wf(&q, V3D_STOW1, uv[1] * d->t_scale1 * oow);
    }
    wu(&q, cmd, 0);
    return q.n;
}

/* one built vertex to the chip. Diag\\D3DFastSetup bit 1 clear (the default):
 * the proven transport - one room check for all n, then the n writes. Set
 * (G48, include/vcr_fifocredit.h): the PCI FIFO's free count as credit - the
 * whole vertex out of it when it holds n, else a write at a time, a status
 * read only when it has run out (a read in the middle of a vertex changes
 * nothing for the chip: the entries are independent register writes, and the
 * fog table load already reads part-way through). VCR_FS_VERIFY: one checked
 * read before every vertex. Every take is VcrDd3dRoom's, bounded by SPIN_CAP.
 * pd->vtx_sent counts the words really WRITTEN - 513 what 35's numerator, the
 * post-condition of bits 0 and 4 - with D3DFastSetup or D3DFeat bit 1 armed
 * (the credit path is armed by definition); with both off the proven path
 * stores nothing more than it ever did */
static BOOL emit(VCR_PDEV *pd, const vcr_regw *w, ULONG n)
{
    ULONG i;
    if (!(pd->d3d_fast & VCR_FS_CREDIT)) {
        if (!VcrDd3dRoom(pd, n))
            return FALSE;
        for (i = 0; i < n; i++)
            w3(pd, w[i].off, w[i].val);
        if (pd->d3d_fast || pd->prof_on)
            pd->vtx_sent += n;
        return TRUE;
    }
    if (pd->d3d_fast & VCR_FS_VERIFY) {
        if (!VcrDd3dRoom(pd, 0))
            return FALSE;
    } else if (vcr_cr_charge(&pd->cr, n)) {
        for (i = 0; i < n; i++)
            w3(pd, w[i].off, w[i].val);
        pd->vtx_sent += n;
        return TRUE;
    }
    for (i = 0; i < n; i++) {
        if (!vcr_cr_charge(&pd->cr, 1) && !VcrDd3dRoom(pd, 1)) {
            pd->vtx_sent += i;              /* a give-up part-way: what did go out */
            return FALSE;
        }
        w3(pd, w[i].off, w[i].val);
    }
    pd->vtx_sent += n;
    return TRUE;
}

/* a triangle as ONE packet 3 into the Direct3D command FIFO (Diag\\D3DCmdFifo,
 * design G47 3.4): the header writes sSetupMode - exactly the state's
 * (vcr_cf_pk3_ok) - and the three vertices follow, each the words the direct
 * path writes to sVx .. sTow1 (vertex_seq: the same builder, the command
 * write left off - code 0 is sBeginTriCMD after the first vertex and
 * sDrawTriCMD after the others). The whole packet is built here before the
 * first word is stored: the chip counts every store into the ring */
static BOOL tri_pk3(VCR_PDEV *pd, const vcr3d_draw *d, const UCHAR *a, const UCHAR *b,
                    const UCHAR *c)
{
    vcr_regw w[VCR_VTX_SEQ_MAX];
    vcr_u32 pk[1 + 3 * VCR_VTX_WORDS_MAX];
    const UCHAR *v[3];
    ULONG nw = vcr_vtx_words(d->sm, d->packed), ndw = 1, i, j;
    volatile vcr_u32 *p;
    v[0] = a;
    v[1] = b;
    v[2] = c;
    pk[0] = vcr_cf_pk3(pd->cf.smode, 3, VCR_CF_PK3_INDEPENDENT, d->packed);
    if (!pk[0] || nw > VCR_VTX_WORDS_MAX)
        return FALSE;
    for (i = 0; i < 3; i++) {
        if (vertex_seq(d, v[i], V3D_SDRAWTRICMD, w) != nw + 1)
            return FALSE;
        for (j = 0; j < nw; j++)
            pk[ndw++] = w[j].val;
    }
    p = VcrDdCfBegin(pd, ndw);
    if (!p)
        return FALSE;
    for (i = 0; i < ndw; i++)
        p[i] = pk[i];
    VcrDdCfEnd(pd, ndw);
    pd->cf.cnt[VCR_CF_C_TRIS]++;
    if (pd->d3d_fast || pd->prof_on)
        pd->vtx_sent += ndw;
    pd->g2d_busy = 1;
    return TRUE;
}

BOOL VcrDd3dTriangle(VCR_PDEV *pd, const vcr3d_draw *d, const UCHAR *a, const UCHAR *b,
                     const UCHAR *c)
{
    vcr_regw w[VCR_VTX_SEQ_MAX];
    if (pd->cf.armed && pd->cf.smode_ok && vcr_cf_pk3_ok(pd->cf.smode, d->sm, d->packed))
        return tri_pk3(pd, d, a, b, c);
    if (!emit(pd, w, vertex_seq(d, a, V3D_SBEGINTRICMD, w)))
        return FALSE;
    if (!emit(pd, w, vertex_seq(d, b, V3D_SDRAWTRICMD, w)))
        return FALSE;
    if (!emit(pd, w, vertex_seq(d, c, V3D_SDRAWTRICMD, w)))
        return FALSE;
    pd->g2d_busy = 1;
    return TRUE;
}

/* ---- G49 parts A and B: strips and fans continued on the chip (Diag\D3DFastSetup bits 2, 3) ----
 * Design evidence/d3dplan_1112/designs/G49.md 4.2. vcrdd_d3d.c strip_a() (bit
 * 2, explicit strips and fans) and strip_b() (bit 3, indexed lists
 * autostripped) decide each step with the planner (include/vcr_3dstrip.h) and
 * call these only with their bit armed and the command FIFO off. Each vertex is
 * vertex_seq()'s words - VcrDd3dTriangle's - through emit(), so packed colour
 * (G58), the credit (G48) and the payload count change both paths at once;
 * an sSetupMode write, when asked, goes in front of the vertex and in the same
 * emit, so one reservation carries both */

/* a vertex and its command, an sSetupMode write first when smode asks for one
 * (w holds VCR_VTX_SEQ_MAX + 1): the count */
static ULONG st_vertex(const vcr3d_draw *d, const UCHAR *v, ULONG cmd, ULONG smode, vcr_regw *w)
{
    ULONG n = 0;
    if (smode != VCR3D_NO_MODE) {
        w[0].off = V3D_SSETUPMODE;
        w[0].val = smode;
        n = 1;
    }
    return n + vertex_seq(d, v, cmd, w + n);
}

/* the S/W guard (4.2) on a built vertex: a texture coordinate it sends -
 * sSow0/sTow0, sSow1/sTow1, i.e. exactly the active stages' - above 256 in
 * magnitude, or not a number. VCR_FS_NOGUARD (test only, experiment E4):
 * nothing is big */
static ULONG st_big(const VCR_PDEV *pd, const vcr_regw *w, ULONG n)
{
    ULONG i;
    if (pd->d3d_fast & VCR_FS_NOGUARD)
        return 0;
    for (i = 0; i < n; i++)
        if ((w[i].off == V3D_SSOW0 || w[i].off == V3D_STOW0 || w[i].off == V3D_SSOW1 ||
             w[i].off == V3D_STOW1) && vcr_strip_big(w[i].val))
            return 1;
    return 0;
}

/* a START: VcrDd3dTriangle's sequence, sSetupMode first when asked. It draws
 * whatever its vertices hold; BIG says one of them passed the guard */
ULONG VcrDd3dStripStart(VCR_PDEV *pd, const vcr3d_draw *d, ULONG smode, const UCHAR *a,
                        const UCHAR *b, const UCHAR *c)
{
    vcr_regw w[VCR_VTX_SEQ_MAX + 1];
    ULONG n, big;
    n = st_vertex(d, a, V3D_SBEGINTRICMD, smode, w);
    big = st_big(pd, w, n);
    if (!emit(pd, w, n))
        return VCR3D_ST_FAIL;
    n = st_vertex(d, b, V3D_SDRAWTRICMD, VCR3D_NO_MODE, w);
    big |= st_big(pd, w, n);
    if (!emit(pd, w, n))
        return VCR3D_ST_FAIL;
    n = st_vertex(d, c, V3D_SDRAWTRICMD, VCR3D_NO_MODE, w);
    big |= st_big(pd, w, n);
    if (!emit(pd, w, n))
        return VCR3D_ST_FAIL;
    pd->g2d_busy = 1;
    return big ? VCR3D_ST_BIG : VCR3D_ST_OK;
}

/* a CONT: one vertex and sDrawTriCMD - the chip forms the next triangle from
 * the two it keeps. A vertex past the guard is never written: RESTART */
ULONG VcrDd3dStripNext(VCR_PDEV *pd, const vcr3d_draw *d, ULONG smode, const UCHAR *v)
{
    vcr_regw w[VCR_VTX_SEQ_MAX + 1];
    ULONG n = st_vertex(d, v, V3D_SDRAWTRICMD, smode, w);
    if (st_big(pd, w, n))
        return VCR3D_ST_RESTART;
    if (!emit(pd, w, n))
        return VCR3D_ST_FAIL;
    pd->g2d_busy = 1;
    return VCR3D_ST_OK;
}

/* the sVy word vertex_seq writes for vertex v - the key the setup unit's y
 * sort compares - for part B's tie rule (vcr_3dstrip.h vcr_strip_tri). The
 * same expression, stored through the same union, so the bits are the
 * register's: the bias can make two y's one (2^23 + 1 and 2^23 + 2 both give
 * 2^23 + 2), so the raw y would miss a tie the chip sees */
ULONG VcrDd3dStripY(const vcr3d_draw *d, const UCHAR *v)
{
    union { float f; ULONG u; } x;
    x.f = ((const float *)v)[1] + d->xy_bias;
    return x.u;
}

/* sSetupMode alone: the fan bit put back after a fan (design 4.3) */
BOOL VcrDd3dSetupMode(VCR_PDEV *pd, ULONG smode)
{
    vcr_regw w[1];
    w[0].off = V3D_SSETUPMODE;
    w[0].val = smode;
    return emit(pd, w, 1);
}

/* The TMU's texture cache does not see the CPU write texture memory. Glide's
 * download-coherency sequence (h3 GR_TEX_FLUSH_PRE/POST): a 2D NOP, the TMUs
 * pointed away and back with a nopCMD between - what the silicon needs; then
 * one dword written back through the texture port at the texture's first
 * texel - the write 86Box's texture cache watches (it ignores LFB writes).
 * The port decodes linearly from TMU0's texBaseAddr on Banshee and later, so
 * the written-back dword lands exactly where it was read.
 * `base` is the REGISTER value; on the VSA-100 texture path (Diag\\D3DBigTex)
 * that is the munged 26-bit form (vcr_texlod.h), so the port offset is taken
 * from its linear address `lin` - on every other path the two are one value.
 * addr ~0: no port write (the VSA-100 path passes it for what the write has
 * never been proven on: a TBIG, 32-bit or compressed texture). */
BOOL VcrDd3dTexFlush(VCR_PDEV *pd, ULONG base, ULONG addr)
{
    ULONG lin = pd->tex_ext ? vcr_tex_unmunge(base) : base;
    /* direct 2D and texture-port writes follow: never with the Direct3D
     * command FIFO armed (vcrdd_cmdfifo.c) - drained and off first. Off either
     * way after it (a failed disarm reset the engine), so the flush below is
     * the direct path's - the callers ignore FALSE, and a flush skipped would
     * leave a stale texture in the TMU's cache */
    if (pd->cf.armed)
        VcrDdCfDisarm(pd, VCR_CF_D_TEXFLUSH);
    if (!VcrDd3dRoom(pd, 7))
        return FALSE;
    *(volatile ULONG *)(pd->pjRegs + 0x100070) = 0x100;         /* 2D: NOP | GO */
    w3(pd, V3D_TEXBASEADDR, ~base & 0x00fffff0u);               /* chip field 0: every TMU */
    w3(pd, V3D_NOPCMD, 0);
    w3(pd, V3D_TEXBASEADDR, base);
    *(volatile ULONG *)(pd->pjRegs + 0x100070) = 0x100;
    if (!pd->no_texport && addr >= lin && addr - lin < 0x200000) {
        ULONG v = *(volatile ULONG *)((PUCHAR)pd->pvRamBase + addr);
        w3(pd, V3D_TMU0 + V3D_TEXBASEADDR, base);
        *(volatile ULONG *)(pd->pjRegs + 0x600000 + (addr - lin)) = v;
    }
    pd->g2d_busy = 1;
    return TRUE;
}

/* the S/T scales for a w x h texture: the wider side spans 256 */
void VcrDd3dTexScale(vcr3d_draw *d, ULONG w, ULONG h)
{
    ULONG big = w > h ? w : h;
    d->s_scale = 256.0f * (float)w / (float)big;
    d->t_scale = 256.0f * (float)h / (float)big;
}

void VcrDd3dTexScale1(vcr3d_draw *d, ULONG w, ULONG h)
{
    ULONG big = w > h ? w : h;
    d->s_scale1 = 256.0f * (float)w / (float)big;
    d->t_scale1 = 256.0f * (float)h / (float)big;
}

/* the depth the setup unit iterates spans the aux buffer: 16 bits, or 24 in
 * 32 bpp (Glide's GR_ZDEPTH_MIN_MAX on a 4-byte pixel). Again at every
 * SETRENDERTARGET: the new target may be the other size. */
void VcrDd3dDrawTarget(vcr3d_draw *d, const vcr3d_target *t)
{
    d->z_scale = t && t->fmt == VCR_RT_32 ? 16777215.0f : 65535.0f;
}

void VcrDd3dDrawInit(vcr3d_draw *d, const vcr3d_target *t)
{
    /* Direct3D puts a pixel's centre on the integer coordinate; the Voodoo
     * samples it at +0.5. 3dfx's own H5 HAL adds 0.5 to x and y by default
     * (D3RSTATE.C pixelOffset, PIXELCENTER=1). At 0 every triangle was half a
     * pixel up-left, and a texture drawn one texel a pixel (UI text, fonts)
     * sampled each pixel on a texel EDGE - point sampling took texel
     * (x+1, y+1): d3dprobe rgb565_decode1 1024/1024 wrong on .124, and
     * UT2003's menu text came out as noise (2026-11-08). */
    d->xy_bias = 0.5f;
    d->s_scale = d->t_scale = 256.0f;
    VcrDd3dDrawTarget(d, t);
}

/* ---- the Direct3D baseline (VSA-100, Diag\\D3DSafe bit 1: G03) ------------------------ */

static ULONG r3(VCR_PDEV *pd, ULONG off)
{
    return *(volatile ULONG *)(pd->pjRegs + V3D_BASE + off);
}

/* vcr_3dseq.h's 22 writes (vcr_3d_d3d_baseline_seq: what, in which order, and
 * why), in the chunks the release reset (VcrDdGlideReset3d) has always used:
 * never more than 8 free PCI FIFO entries asked for at once - g2d_fifo_full is
 * learned at init, not assumed, and a request for 22 could spin into a give-up
 * on a FIFO that reports fewer - so 3 status reads. No idle pre-check: unlike
 * the reset at a release, this runs on a chip the HAL is about to draw on
 * anyway, through the same transport and the same give-up (VcrDd3dRoom -
 * VcrDdRoom's loop unless D3DFastSetup bit 1 is set: bounded, acceleration off
 * - or, with the FIFO guard, the engine reset - and FALSE). Each chunk asks
 * for exactly the writes it makes, so under the credit it is one take each.
 * A Banshee/Voodoo3 gets nothing, and the caller never asks there. */
BOOL VcrDd3dBaseline(VCR_PDEV *pd)
{
    vcr_regw w[VCR_3D_BASE_MAX];
    ULONG n = vcr_3d_d3d_baseline_seq(pd->napalm, w), i;
    if (!n)
        return TRUE;
    for (i = 0; i < n; i++) {
        if ((i & 7) == 0 && !VcrDd3dRoom(pd, n - i < 8 ? n - i : 8))
            return FALSE;
        w3(pd, w[i].off, w[i].val);
    }
    pd->g2d_busy = 1;
    return TRUE;
}

/* the residue read (log-only; vcr_3dseq.h says why these six): BEFORE the
 * context's first baseline writes anything, after a sync - a register read
 * behind queued writes would not be the last writer's value. A sync that
 * failed (the engine given up, or reset by the FIFO guard in between) reads
 * nothing: what the chip holds then is not evidence of anyone. */
BOOL VcrDd3dResidue(VCR_PDEV *pd, ULONG *v)
{
    ULONG resets = g_vcr_eng_resets;
    if (!pd->g2d_ok)
        return FALSE;
    VcrDd2dSync(pd);
    if (!pd->g2d_ok || g_vcr_eng_resets != resets)
        return FALSE;
    v[0] = r3(pd, V3D_RENDERMODE);
    v[1] = r3(pd, V3D_FBZMODE);
    v[2] = r3(pd, V3D_STENCILMODE);
    v[3] = r3(pd, V3D_STENCILOP);
    v[4] = r3(pd, V3D_CLIPLEFTRIGHT1);
    v[5] = r3(pd, V3D_CLIPBOTTOMTOP1);
    return TRUE;
}
