/* SPDX-License-Identifier: MIT */
/*
 * lfb.c - the frame buffer (WP7): glClear, glClearColor, glDrawBuffer, glFinish and
 * glReadPixels. Plan sections 4.5 (glDrawBuffer every frame), 4.6 (the clear) and 4.11
 * (screenshots). Part of mglx (voodoo-cleanroom/minigl), MIT licence: see ../README.md.
 *
 * glClear (plan section 4.6, the review's item 1). grBufferClear clears what the fbzMode
 * bits allow, not what it is asked for: colour only with the RGB write mask set, the aux
 * buffer only with the aux write mask set, and that buffer as depth only while the depth
 * enable is on (with the alpha-planes bit it is alpha). And grColorMask rewrites the
 * alpha-planes bit and the aux write mask whenever the depth enable is off. So a clear
 * that followed GL's state call for call - the depth test off as
 * grDepthBufferMode(DISABLE), then grColorMask, then grDepthMask - clears no depth at
 * all, and Quake II clears depth with the depth test off on every frame. glClear
 * therefore sends, always through state.c's setters (each sends only a change and keeps
 * c->gr equal to what Glide holds):
 *   1. the depth-buffer mode on (c->gr.zmode);
 *   2. grColorMask(colour bit && GL colour mask, FXFALSE): with the depth enable on it
 *      leaves the aux bits alone;
 *   3. grDepthMask(depth bit && GL depth mask), last, so that nothing after it changes
 *      the aux write mask;
 *   4. the clip window: the scissor box while GL_SCISSOR_TEST is on, else the whole
 *      window. Never the viewport: GL's clear does not look at it;
 *   5. grBufferClear(the clear colour, 0, clear_depth * MGL_DEPTH_SCALE);
 *   6. mgl_gr_restore: the depth mode, masks and clip window GL's state asks for.
 * The Glide calls 3dfx's MiniGL makes around a clear are Q23; until they are observed
 * this is the GL 1.1 rule made to work on our Glide.
 *
 * The clip window of a clear. For drawing, the clip registers count rows from the top of
 * the screen whatever the Y origin. FASTFILL, which grBufferClear runs, reads them in the
 * orientation of fbzMode's Y-origin bit instead (spec r1.16, section 5.22, the note after
 * the register tables; our Glide's blit clear reads them the same way). Under
 * GR_ORIGIN_UPPER_LEFT, which wgl.c opens Glide with, the two agree and a clear uses
 * mgl_rect_to_glide like the scissor. Under GR_ORIGIN_LOWER_LEFT a clear uses GL's rows
 * as they are (lfb_clear_rect).
 *
 * glReadPixels (plan section 4.11). The read buffer is GL_BACK, as GL 1.1 has it for a
 * double-buffered context (glReadBuffer is a stub in M1); the 3dfx builds' choice is Q17.
 * The personality says how to read: 332ee07b locks the LFB (grLfbLock/grLfbUnlock), the
 * later builds call grLfbReadRegion, which also handles the third colour buffer's tile
 * order. Every LFB read is 16-bit 565 (spec r1.16, section 5.21.2), with rows counted from
 * the top under the GR_ORIGIN_UPPER_LEFT this file asks for, so GL row r is LFB row
 * H - 1 - r. The conversion to bytes is GL's: round(c * 255 / 31) for 5 bits and
 * round(c * 255 / 63) for 6 (until observed: Q17); option D7 (MGLX_D7=1, plan section 7.2)
 * replicates the high bits instead. Rows are packed to GL_PACK_ALIGNMENT 4, GL's default:
 * glPixelStore is a stub in M1. Pixels outside the window are undefined in GL; mglx
 * writes 0.
 */
#include "mgl.h"

/* the clear values as grBufferClear takes them, kept beside c->fb (which holds them as GL
 * gave them) so that glClear converts nothing. File statics of this module (mgl.h's
 * rules), reset by mgl_lfb_init. */
static FxU32 lfb_argb;          /* glClearColor as 0xAARRGGBB: wgl.c opens Glide with
                                   GR_COLORFORMAT_ARGB (until observed: Q4) */
static FxU16 lfb_z;             /* clear_depth * MGL_DEPTH_SCALE (until observed: Q1, Q23) */
static FxU32 lfb_said;          /* one-time log lines */
static FxU8  lfb_c5[32];        /* glReadPixels: a 5-bit channel as a byte */
static FxU8  lfb_c6[64];        /* a 6-bit channel as a byte */

#define LFB_SAID_NOBUF 0x1u     /* glClear named the accumulation or stencil bit */
#define LFB_SAID_ZMODE 0x2u     /* c->gr.zmode was DISABLE */
#define LFB_SAID_READ  0x4u     /* the first glReadPixels */
#define LFB_SAID_FAIL  0x8u     /* a frame-buffer read failed */
#define LFB_SAID_ALPHA 0x10u    /* glClear found the aux buffer in alpha mode */

/* glReadPixels' staging: a span of one LFB row (lock), or a band of rows from
 * grLfbReadRegion. 8192 pixels hold more than one row of any Glide 2 resolution; the slack
 * covers a region read that ends on a half word. 16 KB in .bss, never on the stack. */
#define LFB_STAGE 8192
static FxU16 lfb_stage[LFB_STAGE + 32];

#define LFB_CLEAR_BITS (GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT | GL_ACCUM_BUFFER_BIT | \
                        GL_STENCIL_BUFFER_BIT)

/* ======================================================================================
 * Pure helpers (the host tests call them directly)
 * ====================================================================================== */

/* GL's clamp of a GLclampf to 0..1; NaN becomes 0 */
static GLclampf lfb_clamp(GLclampf v)
{
    if (!(v > 0.0f))
        return 0.0f;
    return v < 1.0f ? v : 1.0f;
}

/* a clamped colour component as a byte, to nearest with halves up (until observed: Q23) */
static FxU32 lfb_byte(GLclampf v)
{
    return (FxU32)(v * 255.0f + 0.5f);
}

/* GL's clear colour (clamped) as grBufferClear's colour under GR_COLORFORMAT_ARGB */
static FxU32 lfb_pack_argb(const GLclampf c[4])
{
    return lfb_byte(c[3]) << 24 | lfb_byte(c[0]) << 16 | lfb_byte(c[1]) << 8 | lfb_byte(c[2]);
}

/* GL's clear depth as grBufferClear's 16-bit depth: depth * MGL_DEPTH_SCALE rounded, so
 * 1.0 (GL's default, the far plane) is 0xffff (until observed: Q1, Q23) */
static FxU16 lfb_depth16(GLclampd d)
{
    if (!(d > 0.0))
        return 0;
    if (d >= 1.0)
        return 0xffff;
    return (FxU16)(d * MGL_DEPTH_SCALE + 0.5);
}

/* the 5- and 6-bit channel tables: GL's rounding, or MSB replication under option D7 */
static void lfb_tables(int replicate)
{
    FxU32 i;
    for (i = 0; i < 32; i++)
        lfb_c5[i] = (FxU8)(replicate ? (i << 3 | i >> 2) : (i * 255u + 15u) / 31u);
    for (i = 0; i < 64; i++)
        lfb_c6[i] = (FxU8)(replicate ? (i << 2 | i >> 4) : (i * 255u + 31u) / 63u);
}

/* The grClipWindow arguments of a clear of the GL window rectangle x, y, w, h in a W x H
 * window opened with origin (see the top of this file). An empty rectangle gives
 * min == max. */
static void lfb_clear_rect(FxI32 origin, int W, int H, GLint x, GLint y, GLsizei w,
                           GLsizei h, FxU32 r[4])
{
    mgl_rect_to_glide(W, H, x, y, w, h, r);
    if (origin == GR_ORIGIN_LOWER_LEFT) {
        /* FASTFILL counts rows from the bottom here: GL's rows, unflipped */
        FxU32 top = r[1];
        r[1] = (FxU32)H - r[3];
        r[3] = (FxU32)H - top;
    }
}

/* n converted pixels: 565 to R, G, B (and A = 255: no alpha planes, so GL reads alpha as
 * 1) */
static void lfb_convert(const FxU16 *src, int n, FxU8 *dst, int comps)
{
    int i;
    for (i = 0; i < n; i++, dst += comps) {
        FxU32 p = src[i];
        dst[0] = lfb_c5[p >> 11];
        dst[1] = lfb_c6[(p >> 5) & 63u];
        dst[2] = lfb_c5[p & 31u];
        if (comps == 4)
            dst[3] = 255;
    }
}

static void lfb_zero(FxU8 *p, long n)
{
    while (n-- > 0)
        *p++ = 0;
}

/* pixels x0 .. x1 - 1 of one LFB row into dst: 32-bit reads where aligned, half the bus
 * reads of 16-bit ones (every LFB read waits for the chip: spec r1.16, section 9.2). The
 * low half of a 32-bit read is the left pixel (Glide's lfbMode leaves bit 15 clear). */
static void lfb_span(const volatile FxU8 *row, int x0, int x1, FxU16 *dst)
{
    int x = x0;
    if ((x & 1) && x < x1) {
        *dst++ = *(const volatile FxU16 *)(row + 2 * x);
        x++;
    }
    for (; x + 1 < x1; x += 2) {
        FxU32 v = *(const volatile FxU32 *)(row + 2 * x);
        dst[0] = (FxU16)v;
        dst[1] = (FxU16)(v >> 16);
        dst += 2;
    }
    if (x < x1)
        *dst = *(const volatile FxU16 *)(row + 2 * x);
}

/* grLfbReadRegion when the personality reads that way - and always with three colour
 * buffers: our Glide's grLfbReadRegion has its own path for the third buffer's memory
 * layout, a plain lock read has none */
static int lfb_use_region(const MglCtx *c)
{
    return (c->pers && c->pers->readback == MGL_READBACK_REGION) || c->wg.color_buffers > 2;
}

/* ======================================================================================
 * The context's part
 * ====================================================================================== */

void mgl_lfb_init(MglCtx *c)
{
    c->fb.clear_color[0] = c->fb.clear_color[1] = 0.0f;
    c->fb.clear_color[2] = c->fb.clear_color[3] = 0.0f;
    c->fb.clear_depth = 1.0;
    c->fb.draw_buffer = GL_BACK;
    c->fb.read_buffer = GL_BACK;            /* until observed: Q17 */
    c->fb.lfb_locked = 0;
    lfb_argb = lfb_pack_argb(c->fb.clear_color);
    lfb_z = lfb_depth16(c->fb.clear_depth);
    lfb_said = 0;
    lfb_tables((mgl_sw.opt & MGL_OPT(7)) != 0);
    mgl_log("lfb: clear colour 0x%08x, clear depth 0x%04x; glReadPixels reads the back "
            "buffer through %s, 565 to bytes %s", lfb_argb, lfb_z,
            lfb_use_region(c) ? "grLfbReadRegion" : "grLfbLock",
            (mgl_sw.opt & MGL_OPT(7)) ? "by MSB replication (MGLX_D7)" : "by GL's rounding");
}

/* ======================================================================================
 * GL entry points
 * ====================================================================================== */

void MGLAPI glClear(GLbitfield mask)
{
    MglCtx *c = mgl_cur;
    FxBool colour, depth;
    FxI32 zmode;
    FxU32 r[4];

    if (!c) {
        mgl_nocontext("glClear");
        return;
    }
    if (c->vx.prim != MGL_PRIM_NONE) {
        mgl_unsupported("glClear inside glBegin/glEnd", mask);   /* GL: INVALID_OPERATION */
        return;
    }
    if (mask & ~(GLbitfield)LFB_CLEAR_BITS) {
        mgl_unsupported("glClear mask", mask);                    /* GL: INVALID_VALUE */
        return;
    }
    if (c->fb.lfb_locked) {
        mgl_unsupported("glClear with the frame buffer locked", mask);
        return;
    }
    mgl_stats.clears++;
    if ((mask & (GL_ACCUM_BUFFER_BIT | GL_STENCIL_BUFFER_BIT)) &&
        !(lfb_said & LFB_SAID_NOBUF)) {
        lfb_said |= LFB_SAID_NOBUF;
        mgl_log("glClear(0x%x): mglx has no accumulation or stencil buffer, so those bits "
                "clear nothing (GL 1.1: clearing a buffer that is not there has no effect)",
                mask);
    }

    colour = (mask & GL_COLOR_BUFFER_BIT) && c->gl.color_mask ? FXTRUE : FXFALSE;
    depth = (mask & GL_DEPTH_BUFFER_BIT) && c->gl.depth_mask ? FXTRUE : FXFALSE;
    if (!colour && !depth)
        return;                       /* the write masks leave nothing: nothing is sent */

    if (c->gl.enables & MGL_EN_SCISSOR_TEST)
        lfb_clear_rect(c->wg.origin, c->wg.width, c->wg.height, c->gl.scissor[0],
                       c->gl.scissor[1], c->gl.scissor[2], c->gl.scissor[3], r);
    else
        lfb_clear_rect(c->wg.origin, c->wg.width, c->wg.height, 0, 0, c->wg.width,
                       c->wg.height, r);
    if (r[0] == r[2] || r[1] == r[3])
        return;                       /* an empty scissor box: nothing is sent */

    zmode = c->gr.zmode;
    if (zmode == GR_DEPTHBUFFER_DISABLE) {
        /* state.c's mode for the depth test is never DISABLE; were it, no depth would clear */
        if (!(lfb_said & LFB_SAID_ZMODE)) {
            lfb_said |= LFB_SAID_ZMODE;
            mgl_log("!!! glClear: c->gr.zmode is GR_DEPTHBUFFER_DISABLE: clearing with "
                    "GR_DEPTHBUFFER_ZBUFFER");
        }
        zmode = GR_DEPTHBUFFER_ZBUFFER;
    }
    if (depth && (c->gr.fbz & MGL_FBZ_ALPHA_PLANES) && !(lfb_said & LFB_SAID_ALPHA)) {
        /* only grColorMask(x, FXTRUE) sets it, and mglx's format has no alpha planes */
        lfb_said |= LFB_SAID_ALPHA;
        mgl_log("!!! glClear: the aux buffer is in alpha mode (fbzMode 0x%x): grBufferClear "
                "writes alpha there, not depth", c->gr.fbz);
    }
    /* the sequence of plan section 4.6 (until observed: Q23) */
    mgl_gr_depth_mode(c, zmode);                /* 1. the depth enable on */
    mgl_gr_color_mask(c, colour, FXFALSE);      /* 2. the aux bits stay as they are */
    mgl_gr_depth_mask(c, depth);                /* 3. the last mask */
    mgl_gr_clip(c, r[0], r[1], r[2], r[3]);     /* 4. the scissor box or the window */
    grBufferClear(lfb_argb, 0, lfb_z);          /* 5. */
    mgl_gr_restore(c);                          /* 6. GL's state back */
}

void MGLAPI glClearColor(GLclampf red, GLclampf green, GLclampf blue, GLclampf alpha)
{
    MglCtx *c = mgl_cur;
    if (!c) {
        mgl_nocontext("glClearColor");
        return;
    }
    if (c->vx.prim != MGL_PRIM_NONE) {
        mgl_unsupported("glClearColor inside glBegin/glEnd", 0);
        return;
    }
    c->fb.clear_color[0] = lfb_clamp(red);
    c->fb.clear_color[1] = lfb_clamp(green);
    c->fb.clear_color[2] = lfb_clamp(blue);
    c->fb.clear_color[3] = lfb_clamp(alpha);
    lfb_argb = lfb_pack_argb(c->fb.clear_color);
}

/* Quake II calls glDrawBuffer(GL_BACK) on every frame: the setter sends grRenderBuffer
 * only when the buffer changes, and nothing is logged. */
void MGLAPI glDrawBuffer(GLenum mode)
{
    MglCtx *c = mgl_cur;
    FxI32 buffer;
    if (!c) {
        mgl_nocontext("glDrawBuffer");
        return;
    }
    if (c->vx.prim != MGL_PRIM_NONE) {
        mgl_unsupported("glDrawBuffer inside glBegin/glEnd", mode);
        return;
    }
    switch (mode) {
    case GL_BACK:
    case GL_BACK_LEFT:
        buffer = GR_BUFFER_BACKBUFFER;
        break;
    case GL_FRONT:
    case GL_FRONT_LEFT:
        buffer = GR_BUFFER_FRONTBUFFER;   /* gl_drawbuffer GL_FRONT; GLQuake while loading */
        break;
    default:
        /* GL_NONE, and GL_LEFT and GL_FRONT_AND_BACK, two buffers at once where Glide draws
           into one; the right and aux buffers do not exist (no stereo, no aux buffers in
           mglx's pixel format); anything else is not a buffer. The draw buffer stays. */
        mgl_unsupported("glDrawBuffer", mode);
        return;
    }
    c->fb.draw_buffer = mode;
    mgl_gr_render_buffer(c, buffer);
}

void MGLAPI glFinish(void)
{
    MglCtx *c = mgl_cur;
    if (!c) {
        mgl_nocontext("glFinish");
        return;
    }
    if (c->vx.prim != MGL_PRIM_NONE) {
        mgl_unsupported("glFinish inside glBegin/glEnd", 0);
        return;
    }
    grSstIdle();   /* glEnd has sent every vertex: idle is "complete" */
}

/* rows j0 .. j1 - 1 and columns x0 .. x1 - 1 (window pixels) of the GL rectangle at x, y
 * through the LFB lock; 0 when the lock fails */
static int lfb_read_lock(MglCtx *c, FxI32 buffer, GLint x, GLint y, long x0, long x1,
                         long j0, long j1, FxU32 pitch, int comps, FxU8 *out)
{
    GrLfbInfo_t info;
    long j;
    info.size = (int)sizeof info;
    if (!grLfbLock(GR_LFB_READ_ONLY, buffer, GR_LFBWRITEMODE_ANY, GR_ORIGIN_UPPER_LEFT,
                   FXFALSE, &info))
        return 0;
    c->fb.lfb_locked = 1;
    for (j = j0; j < j1; j++) {
        const volatile FxU8 *row = (const volatile FxU8 *)info.lfbPtr +
                                   (FxU32)(c->wg.height - 1 - (y + j)) * info.strideInBytes;
        lfb_span(row, (int)x0, (int)x1, lfb_stage);
        lfb_convert(lfb_stage, (int)(x1 - x0), out + (FxU32)j * pitch + (FxU32)(x0 - x) * comps,
                    comps);
    }
    grLfbUnlock(GR_LFB_READ_ONLY, buffer);
    c->fb.lfb_locked = 0;
    return 1;
}

/* the same through grLfbReadRegion, a band of rows at a time: GL rows ja .. ja + k - 1 are
 * the LFB rows H - y - ja - k .. H - y - ja - 1, top first */
static int lfb_read_region(MglCtx *c, FxI32 buffer, GLint x, GLint y, long x0, long x1,
                           long j0, long j1, FxU32 pitch, int comps, FxU8 *out)
{
    const long sw = x1 - x0;
    const long band = LFB_STAGE / sw;
    long ja, j, k;
    for (ja = j0; ja < j1; ja += k) {
        long top;
        k = j1 - ja < band ? j1 - ja : band;
        top = (long)c->wg.height - y - ja - k;
        if (!grLfbReadRegion(buffer, (FxU32)x0, (FxU32)top, (FxU32)sw, (FxU32)k,
                             (FxU32)sw * 2u, lfb_stage))
            return 0;
        for (j = ja; j < ja + k; j++)
            lfb_convert(lfb_stage + (ja + k - 1 - j) * sw, (int)sw,
                        out + (FxU32)j * pitch + (FxU32)(x0 - x) * comps, comps);
    }
    return 1;
}

void MGLAPI glReadPixels(GLint x, GLint y, GLsizei width, GLsizei height, GLenum format,
                         GLenum type, GLvoid *pixels)
{
    MglCtx *c = mgl_cur;
    FxU8 *out = (FxU8 *)pixels;
    int comps, region, ok;
    FxI32 buffer;
    FxU32 pitch;
    long x0, x1, j0, j1, j;

    if (!c) {
        mgl_nocontext("glReadPixels");
        return;
    }
    if (c->vx.prim != MGL_PRIM_NONE) {
        mgl_unsupported("glReadPixels inside glBegin/glEnd", format);
        return;
    }
    if (width < 0 || height < 0) {
        mgl_unsupported("glReadPixels with a negative size", (FxU32)(width < 0 ? width : height));
        return;   /* GL: INVALID_VALUE */
    }
    if (format == GL_RGB)
        comps = 3;
    else if (format == GL_RGBA)
        comps = 4;
    else {
        mgl_unsupported("glReadPixels format", format);
        return;
    }
    if (type != GL_UNSIGNED_BYTE) {
        mgl_unsupported("glReadPixels type", type);
        return;
    }
    if (!pixels) {
        mgl_unsupported("glReadPixels into NULL", 0);
        return;
    }
    if (c->fb.lfb_locked) {
        mgl_unsupported("glReadPixels with the frame buffer locked", 0);
        return;
    }
    mgl_stats.readpixels++;
    if (width == 0 || height == 0)
        return;

    /* the read buffer (until observed: Q17) and the path the personality reads through */
    buffer = c->fb.read_buffer == GL_FRONT || c->fb.read_buffer == GL_FRONT_LEFT ?
             GR_BUFFER_FRONTBUFFER : GR_BUFFER_BACKBUFFER;
    region = lfb_use_region(c);
    pitch = ((FxU32)width * (FxU32)comps + 3u) & ~3u;   /* GL_PACK_ALIGNMENT 4 */
    if (!(lfb_said & LFB_SAID_READ)) {
        lfb_said |= LFB_SAID_READ;
        mgl_log("glReadPixels(%d, %d, %d, %d, %s): the %s buffer through %s", x, y, width,
                height, comps == 3 ? "GL_RGB" : "GL_RGBA",
                buffer == GR_BUFFER_FRONTBUFFER ? "front" : "back",
                region ? "grLfbReadRegion" : "grLfbLock");
    }

    /* the part inside the window: columns x0 .. x1 - 1 and GL rows y + j0 .. y + j1 - 1
       (64-bit sums: x + width may not fit an int) */
    {
        long long e;
        x0 = x < 0 ? 0 : x;
        e = (long long)x + width;
        x1 = e > c->wg.width ? c->wg.width : (long)e;
        e = y < 0 ? -(long long)y : 0;
        j0 = e > height ? height : (long)e;
        e = (long long)c->wg.height - y;
        j1 = e > height ? height : (long)e;
        if (x1 < x0)
            x1 = x0;
        if (j1 < j0)
            j1 = j0;
    }

    /* what lies outside it is 0 */
    for (j = 0; j < height; j++) {
        FxU8 *row = out + (FxU32)j * pitch;
        if (j < j0 || j >= j1 || x1 == x0) {
            lfb_zero(row, (long)width * comps);
            continue;
        }
        lfb_zero(row, (x0 - x) * comps);
        lfb_zero(row + (x1 - x) * comps, ((long)x + width - x1) * comps);
    }
    if (x1 == x0 || j1 == j0)
        return;
    if (x1 - x0 > LFB_STAGE) {
        ok = 0;   /* wider than any Glide 2 window */
    } else if (region) {
        ok = lfb_read_region(c, buffer, x, y, x0, x1, j0, j1, pitch, comps, out);
    } else {
        ok = lfb_read_lock(c, buffer, x, y, x0, x1, j0, j1, pitch, comps, out);
    }
    if (!ok) {
        for (j = j0; j < j1; j++)
            lfb_zero(out + (FxU32)j * pitch + (x0 - x) * comps, (x1 - x0) * comps);
        if (!(lfb_said & LFB_SAID_FAIL)) {
            lfb_said |= LFB_SAID_FAIL;
            mgl_log("!!! glReadPixels: the frame buffer could not be read (%s failed): the "
                    "pixels are 0", region ? "grLfbReadRegion" : "grLfbLock");
        }
    }
}
