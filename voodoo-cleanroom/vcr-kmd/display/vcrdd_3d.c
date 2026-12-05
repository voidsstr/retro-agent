/*
 * vcrdd_3d.c - the 3D engine (Banshee / Voodoo3 / VSA-100), driven from the
 * display driver for its Direct3D HAL (vcrdd_d3d.c).
 *
 * Straight register writes through the PCI FIFO, the same transport as the
 * 2D engine (vcrdd_2d.c: VcrDdRoom / the sync rules). Triangles go through the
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

static void w3(VCR_PDEV *pd, ULONG off, ULONG v)
{
    *(volatile ULONG *)(pd->pjRegs + V3D_BASE + off) = v;
}

static void wf(VCR_PDEV *pd, ULONG off, float f)
{
    union { float f; ULONG u; } x;
    x.f = f;
    w3(pd, off, x.u);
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
    /* the tiled buffer lab (vcrdd_lab.c, measurement only): words of 0 - the
     * lab off, or a buffer it refused - change no write (vcr_tiled.h) */
    tiled = vcr_tiled_patch(w, n, t->col_word, t->aux_word);
    /* 7: what every 16 bpp target has always waited for (6 writes on a
     * Banshee/Voodoo3, 7 on a VSA-100); a 32 bpp target waits for its 9 */
    if (!VcrDdRoom(pd, n > 7 ? n : 7))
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
    if (!VcrDdRoom(pd, 12))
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
            if ((i & 7) == 0 && !VcrDdRoom(pd, 8))
                return FALSE;
            w3(pd, V3D_FOGTABLE + 4 * i, vcr_fog_reg(t, (int)i));
        }
        memcpy(pd->fog_loaded, r->fog_table, sizeof pd->fog_loaded);
        pd->fog_valid = 1;
        if (!VcrDdRoom(pd, 4))
            return FALSE;
    }
    /* a compressed texture (VSA-100, Diag\\D3DBigTex bit 1): 3dfx's h5 Glide
     * idles the TMUs first - "a minor hardware bug when switching from a
     * non-compressed texture to a compressed one" (gtex.c grTexSource: nopCMD
     * to TMU0|TMU1). Before EVERY compressed state write here, which covers
     * each such switch. Never on a Voodoo3: nothing sets TM_COMPRESSED there */
    if ((r->textured && (r->textureMode & TM_COMPRESSED)) ||
        (r->textured1 && (r->textureMode1 & TM_COMPRESSED))) {
        if (!VcrDdRoom(pd, 5))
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
        if (!VcrDdRoom(pd, 4))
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
    if (!VcrDdRoom(pd, 3))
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
        if (!VcrDdRoom(pd, 3))
            return FALSE;
        w3(pd, V3D_CLIPLEFTRIGHT, ((ULONG)l << 16) | (ULONG)r);
        w3(pd, V3D_CLIPBOTTOMTOP, ((ULONG)tp << 16) | (ULONG)b);
        w3(pd, V3D_FASTFILLCMD, 0);
    }
    if (!VcrDdRoom(pd, 2))
        return FALSE;
    w3(pd, V3D_CLIPLEFTRIGHT, t->width & 0xfff);
    w3(pd, V3D_CLIPBOTTOMTOP, t->height & 0xfff);
    pd->g2d_busy = 1;
    return TRUE;
}

/* ---- triangles ------------------------------------------------------------------------ */

static BOOL vertex(VCR_PDEV *pd, const vcr3d_draw *d, const UCHAR *v)
{
    const float *p = (const float *)v;          /* x, y, z, rhw: D3DFVF_XYZRHW */
    float oow = p[3];
    ULONG argb = d->diff_off ? *(const ULONG *)(v + d->diff_off) : 0xffffffffu;
    if (!VcrDdRoom(pd, 9 + (d->textured ? 3 : 0) + (d->textured1 ? 3 : 0)))
        return FALSE;
    wf(pd, V3D_SVX, p[0] + d->xy_bias);
    wf(pd, V3D_SVY, p[1] + d->xy_bias);
    /* The colour as four FLOATS (0..255), as 3dfx's h5 Glide feeds the setup
     * unit (built GLIDE_PACKED_RGB=0: sRed/sGreen/sBlue/sAlpha, gxdraw.c);
     * the vendor's D3D HAL sends the packed D3DCOLOR, and both work. (A
     * gouraud failure on .124 was blamed on sARGB first; it was the missing
     * PARMADJUST - vcrdd_d3d.c compute_regs.) */
    wf(pd, V3D_SRED, (float)((argb >> 16) & 0xff));
    wf(pd, V3D_SGREEN, (float)((argb >> 8) & 0xff));
    wf(pd, V3D_SBLUE, (float)(argb & 0xff));
    wf(pd, V3D_SALPHA, (float)(argb >> 24));
    wf(pd, V3D_SVZ, p[2] * d->z_scale);
    if (d->fog_vertex) {
        /* the fog factor rides in the specular alpha (255 = no fog): the
         * chip's fog table is a ramp, and 1/W is chosen to land on it */
        ULONG sa = (*(const ULONG *)(v + d->spec_off)) >> 24;
        wf(pd, V3D_SOOWFBI, vcr_fog_ramp_oow(1.0f - (float)sa * (1.0f / 255.0f)));
    } else {
        wf(pd, V3D_SOOWFBI, oow);
    }
    if (d->textured) {
        const float *uv = (const float *)(v + d->tex_off);
        wf(pd, V3D_SOOW0, oow);
        wf(pd, V3D_SSOW0, uv[0] * d->s_scale * oow);
        wf(pd, V3D_STOW0, uv[1] * d->t_scale * oow);
    }
    if (d->textured1) {
        const float *uv = (const float *)(v + d->tex1_off);
        wf(pd, V3D_SOOW1, oow);
        wf(pd, V3D_SSOW1, uv[0] * d->s_scale1 * oow);
        wf(pd, V3D_STOW1, uv[1] * d->t_scale1 * oow);
    }
    return TRUE;
}

BOOL VcrDd3dTriangle(VCR_PDEV *pd, const vcr3d_draw *d, const UCHAR *a, const UCHAR *b,
                     const UCHAR *c)
{
    if (!vertex(pd, d, a))
        return FALSE;
    w3(pd, V3D_SBEGINTRICMD, 0);
    if (!vertex(pd, d, b))
        return FALSE;
    w3(pd, V3D_SDRAWTRICMD, 0);
    if (!vertex(pd, d, c))
        return FALSE;
    w3(pd, V3D_SDRAWTRICMD, 0);
    pd->g2d_busy = 1;
    return TRUE;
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
    if (!VcrDdRoom(pd, 7))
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
 * anyway, through the same transport and the same give-up (VcrDdRoom: bounded,
 * acceleration off - or, with the FIFO guard, the engine reset - and FALSE).
 * A Banshee/Voodoo3 gets nothing, and the caller never asks there. */
BOOL VcrDd3dBaseline(VCR_PDEV *pd)
{
    vcr_regw w[VCR_3D_BASE_MAX];
    ULONG n = vcr_3d_d3d_baseline_seq(pd->napalm, w), i;
    if (!n)
        return TRUE;
    for (i = 0; i < n; i++) {
        if ((i & 7) == 0 && !VcrDdRoom(pd, n - i < 8 ? n - i : 8))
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
