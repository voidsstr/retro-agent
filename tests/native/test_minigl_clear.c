/* test_minigl_clear.c - TRUE-SOURCE test of voodoo-cleanroom/minigl/src/lfb.c: mglx's glClear
 * (the review's item 1, plan section 4.6) and the rest of the frame buffer - glClearColor,
 * glDrawBuffer, glFinish, glReadPixels (plan sections 4.5, 4.11). WP7 of
 * voodoo-cleanroom/docs/v2-minigl-plan.md, clean-room lane, 2026-12-22.
 *
 * The board is a fake that keeps fbzMode the way our Glide fork's calls change it (the
 * interface behaviour only): grDepthBufferMode sets or clears the depth enable;
 * grColorMask sets the RGB write mask and, ONLY while the depth enable is off (and not
 * triple buffered), sets or clears the alpha planes and the aux write mask with its alpha
 * argument; grDepthMask is the aux write mask. Its grBufferClear clears colour with the
 * RGB write mask, and the aux buffer with the aux write mask - as depth only with the depth
 * enable on and the alpha planes off. FASTFILL reads the clip rows from the bottom under
 * the lower-left origin (spec r1.16, section 5.22). state.c's setters are fakes that send
 * only a change, and mgl_gr_restore is a fake that puts back the state GL asks for.
 *
 * Asserted, each against the value the old code or a plausible slip would give:
 *   - Quake II's every frame: glClear(GL_DEPTH_BUFFER_BIT) with the depth test OFF clears
 *     the depth buffer over the whole window to 0xffff. The old sequence - GL's state call
 *     for call, grDepthBufferMode(DISABLE), grColorMask(TRUE, FALSE), grDepthMask(TRUE) -
 *     run on the same board clears no depth at all;
 *   - the order: depth-buffer mode, grColorMask(colour, FXFALSE), grDepthMask last, the clip
 *     window, grBufferClear, mgl_gr_restore - and nothing else (no direct Glide state call);
 *   - with the depth test ON a colour-only clear writes no depth (aux mask off);
 *   - the clip window is the scissor box while the scissor test is on, else the whole
 *     window - never the viewport (the old code's rectangle is asserted to differ);
 *   - under the lower-left origin the clip is GL's rows unflipped and the same screen rows
 *     are cleared;
 *   - GL's write masks: a masked buffer is not cleared; nothing at all is sent when both are
 *     masked, for an empty scissor box, for accumulation/stencil-only masks, inside
 *     glBegin/glEnd, for an unknown mask bit, without a context;
 *   - after the clear the board's fbzMode and clip and c->gr equal what they were before;
 *   - glClearColor(1, 0.5, 0.25, 0) is 0x00ff8040 (to nearest), not 0x00ff7f3f (truncated);
 *     out-of-range and NaN components clamp; the clear depth is 0xffff, not
 *     GR_ZDEPTHVALUE_FARTHEST (0);
 *   - glDrawBuffer: GL_BACK twice sends grRenderBuffer once at most, GL_FRONT sends the
 *     front buffer, GL_FRONT_AND_BACK / GL_NONE / GL_LEFT / GL_AUX0 change nothing and are
 *     logged once; glFinish is one grSstIdle;
 *   - glReadPixels: GL row 0 is the LFB's bottom row; 565 to bytes by GL's rounding
 *     (c5 = 3 gives 25, c6 = 15 gives 61; MSB replication would give 24 and 60, and does
 *     under option D7); rows padded to 4 bytes with the padding untouched; pixels outside
 *     the window 0; the lock path and the grLfbReadRegion path give the same bytes; the
 *     lock is always released; a failed read gives zeros and one log line; bad formats,
 *     types and sizes write nothing.
 */
#define _POSIX_C_SOURCE 200809L
#include <math.h>
#include <stdarg.h>
#include <stdio.h>
#include <string.h>
#include <sys/wait.h>
#include <unistd.h>

#include "munit.h"

#include "../../voodoo-cleanroom/minigl/src/mem.c"
#include "../../voodoo-cleanroom/minigl/src/log.c"
#include "../../voodoo-cleanroom/minigl/src/lfb.c"

MglCtx *mgl_live, *mgl_cur;
void *mgl_hinst;

/* ==========================================================================================
 * The log: lines to a buffer
 * ========================================================================================== */
#define MAXLINES 256
static char g_line[MAXLINES][1100];
static int  g_lines;

static void sink(const char *line, int len)
{
    if (g_lines < MAXLINES) {
        memcpy(g_line[g_lines], line, (size_t)len);
        g_line[g_lines][len] = 0;
    }
    g_lines++;
}

static const char *no_env(const char *name)
{
    (void)name;
    return 0;
}

static void no_exit(int code)
{
    (void)code;
}

static int count_lines(const char *prefix)
{
    int i, n = 0;
    for (i = 0; i < g_lines && i < MAXLINES; i++)
        n += strncmp(g_line[i], prefix, strlen(prefix)) == 0;
    return n;
}

/* fn in a child: the log's once table starts fresh there. 0 = every check in it passed. */
static int in_child(void (*fn)(void))
{
    pid_t pid;
    int status = 0;
    fflush(stdout);
    fflush(stderr);
    pid = fork();
    if (pid == 0) {
        munit_fails = 0;
        fn();
        fflush(stderr);
        _exit(munit_fails ? 1 : 0);
    }
    if (pid < 0 || waitpid(pid, &status, 0) != pid)
        return -1;
    return WIFEXITED(status) ? WEXITSTATUS(status) : -2;
}

/* ==========================================================================================
 * The fake board
 * ========================================================================================== */
static struct {
    FxU32 fbz;
    FxU32 clip[4];
    int   W, H;
    int   num_buffers;
    FxI32 render_buffer;
    int   idles;
    int   locks, unlocks, lock_fail, region_fail, regions;
    FxU32 region_y[64], region_h[64];
    FxU16 lfb[480][1024];   /* 2048 bytes a row, as the Voodoo 2's LFB (spec r1.16) */
} hw;

static struct {
    int   n;
    int   colour, depth, alpha;
    FxU32 color;
    FxU8  alpha_v;
    FxU16 depth_v;
    FxU32 x0, x1, row0, row1;   /* screen rows from the top, max exclusive */
} clr;

/* the two logs: the calls lfb.c makes (state.c's setters and grBufferClear), and every
   call that reached Glide */
static char g_seq[32][64];
static int  g_nseq;
static char g_gl[64][64];
static int  g_ngl;
static int  g_in_setter, g_direct, g_quiet;

static void seq(const char *fmt, ...) MGL_PRINTF(1, 2);
static void seq(const char *fmt, ...)
{
    va_list ap;
    if (g_quiet || g_nseq >= 32)
        return;
    va_start(ap, fmt);
    vsnprintf(g_seq[g_nseq++], 64, fmt, ap);
    va_end(ap);
}

static void glide(const char *fmt, ...) MGL_PRINTF(1, 2);
static void glide(const char *fmt, ...)
{
    va_list ap;
    if (g_ngl >= 64)
        return;
    va_start(ap, fmt);
    vsnprintf(g_gl[g_ngl++], 64, fmt, ap);
    va_end(ap);
}

static void logs_reset(void)
{
    g_nseq = g_ngl = g_direct = 0;
    memset(&clr, 0, sizeof clr);
}

/* fbzMode as our Glide's calls change it */
static FxU32 m_depth_mode(FxU32 fbz, FxI32 mode)
{
    fbz &= ~(MGL_FBZ_DEPTH_EN | MGL_FBZ_WBUFFER | MGL_FBZ_ZBIAS | MGL_FBZ_ZCMP_ZACOLOR);
    if (mode == GR_DEPTHBUFFER_ZBUFFER)
        fbz |= MGL_FBZ_DEPTH_EN | MGL_FBZ_ZBIAS;
    else if (mode == GR_DEPTHBUFFER_WBUFFER)
        fbz |= MGL_FBZ_DEPTH_EN | MGL_FBZ_WBUFFER | MGL_FBZ_ZBIAS;
    return fbz;
}

static FxU32 m_color_mask(FxU32 fbz, FxBool rgb, FxBool alpha, int num_buffers)
{
    fbz = rgb ? fbz | MGL_FBZ_RGB_WMASK : fbz & ~MGL_FBZ_RGB_WMASK;
    if (!(fbz & MGL_FBZ_DEPTH_EN) && num_buffers != 3)
        fbz = alpha ? fbz | MGL_FBZ_ALPHA_PLANES | MGL_FBZ_AUX_WMASK
                    : fbz & ~(MGL_FBZ_ALPHA_PLANES | MGL_FBZ_AUX_WMASK);
    return fbz;
}

static FxU32 m_depth_mask(FxU32 fbz, FxBool enable)
{
    return enable ? fbz | MGL_FBZ_AUX_WMASK : fbz & ~MGL_FBZ_AUX_WMASK;
}

void grDepthBufferMode(FxI32 mode)
{
    g_direct += !g_in_setter;
    glide("grDepthBufferMode(%d)", mode);
    hw.fbz = m_depth_mode(hw.fbz, mode);
}

void grColorMask(FxBool rgb, FxBool alpha)
{
    g_direct += !g_in_setter;
    glide("grColorMask(%d,%d)", rgb, alpha);
    hw.fbz = m_color_mask(hw.fbz, rgb, alpha, hw.num_buffers);
}

void grDepthMask(FxBool enable)
{
    g_direct += !g_in_setter;
    glide("grDepthMask(%d)", enable);
    hw.fbz = m_depth_mask(hw.fbz, enable);
}

void grClipWindow(FxU32 minx, FxU32 miny, FxU32 maxx, FxU32 maxy)
{
    g_direct += !g_in_setter;
    glide("grClipWindow(%u,%u,%u,%u)", minx, miny, maxx, maxy);
    hw.clip[0] = minx, hw.clip[1] = miny, hw.clip[2] = maxx, hw.clip[3] = maxy;
}

void grRenderBuffer(FxI32 buffer)
{
    g_direct += !g_in_setter;
    glide("grRenderBuffer(%d)", buffer);
    hw.render_buffer = buffer;
}

void grBufferClear(FxU32 color, FxU8 alpha, FxU16 depth)
{
    const FxU32 f = hw.fbz;
    seq("CLEAR");
    glide("grBufferClear(0x%08x,%u,0x%04x)", color, alpha, depth);
    clr.n++;
    clr.colour = (f & MGL_FBZ_RGB_WMASK) != 0;
    clr.alpha = (f & MGL_FBZ_AUX_WMASK) && (f & MGL_FBZ_ALPHA_PLANES);
    clr.depth = (f & MGL_FBZ_AUX_WMASK) && !(f & MGL_FBZ_ALPHA_PLANES) &&
                (f & MGL_FBZ_DEPTH_EN);
    clr.color = color, clr.alpha_v = alpha, clr.depth_v = depth;
    clr.x0 = hw.clip[0], clr.x1 = hw.clip[2];
    if (f & MGL_FBZ_YORIGIN) {   /* FASTFILL: the clip rows count from the bottom */
        clr.row0 = (FxU32)hw.H - hw.clip[3];
        clr.row1 = (FxU32)hw.H - hw.clip[1];
    } else {
        clr.row0 = hw.clip[1];
        clr.row1 = hw.clip[3];
    }
}

void grSstIdle(void)
{
    glide("grSstIdle()");
    hw.idles++;
}

FxBool grLfbLock(FxU32 lock_type, FxI32 buffer, FxI32 write_mode, FxI32 origin,
                 FxBool pixel_pipeline, GrLfbInfo_t *info)
{
    glide("grLfbLock(%u,%d,%d,%d,%d)", lock_type, buffer, write_mode, origin, pixel_pipeline);
    if (hw.lock_fail || info->size != (int)sizeof *info || lock_type != GR_LFB_READ_ONLY ||
        origin != GR_ORIGIN_UPPER_LEFT || pixel_pipeline)
        return FXFALSE;
    hw.locks++;
    info->lfbPtr = hw.lfb;
    info->strideInBytes = 2048;
    info->writeMode = GR_LFBWRITEMODE_565;
    info->origin = origin;
    return FXTRUE;
}

FxBool grLfbUnlock(FxU32 lock_type, FxI32 buffer)
{
    glide("grLfbUnlock(%u,%d)", lock_type, buffer);
    hw.unlocks++;
    return FXTRUE;
}

/* our Glide's region read: rows from the top, width * 2 bytes of each at dst_stride */
FxBool grLfbReadRegion(FxI32 buffer, FxU32 x, FxU32 y, FxU32 width, FxU32 height,
                       FxU32 dst_stride, void *dst)
{
    FxU32 j;
    if (hw.regions < 64)
        hw.region_y[hw.regions] = y, hw.region_h[hw.regions] = height;
    hw.regions++;
    if (hw.region_fail || buffer != GR_BUFFER_BACKBUFFER || x + width > (FxU32)hw.W ||
        y + height > (FxU32)hw.H)
        return FXFALSE;
    for (j = 0; j < height; j++)
        memcpy((char *)dst + j * dst_stride, &hw.lfb[y + j][x], width * 2u);
    return FXTRUE;
}

/* ==========================================================================================
 * state.c's interface, faked: the setters send only a change and keep c->gr.fbz true
 * ========================================================================================== */
void mgl_gr_depth_mode(MglCtx *c, FxI32 mode)
{
    seq("depth_mode(%d)", mode);
    if (mode != c->gr.depth_mode || m_depth_mode(c->gr.fbz, mode) != c->gr.fbz) {
        g_in_setter++;
        grDepthBufferMode(mode);
        g_in_setter--;
        c->gr.depth_mode = mode;
        c->gr.fbz = m_depth_mode(c->gr.fbz, mode);
    }
}

void mgl_gr_color_mask(MglCtx *c, FxBool rgb, FxBool alpha)
{
    seq("color_mask(%d,%d)", rgb, alpha);
    if (rgb != c->gr.rgb_mask || alpha != c->gr.alpha_mask ||
        m_color_mask(c->gr.fbz, rgb, alpha, hw.num_buffers) != c->gr.fbz) {
        g_in_setter++;
        grColorMask(rgb, alpha);
        g_in_setter--;
        c->gr.rgb_mask = rgb, c->gr.alpha_mask = alpha;
        c->gr.fbz = m_color_mask(c->gr.fbz, rgb, alpha, hw.num_buffers);
    }
}

void mgl_gr_depth_mask(MglCtx *c, FxBool enable)
{
    seq("depth_mask(%d)", enable);
    if (enable != c->gr.depth_mask || m_depth_mask(c->gr.fbz, enable) != c->gr.fbz) {
        g_in_setter++;
        grDepthMask(enable);
        g_in_setter--;
        c->gr.depth_mask = enable;
        c->gr.fbz = m_depth_mask(c->gr.fbz, enable);
    }
}

void mgl_gr_clip(MglCtx *c, FxU32 minx, FxU32 miny, FxU32 maxx, FxU32 maxy)
{
    seq("clip(%u,%u,%u,%u)", minx, miny, maxx, maxy);
    if (c->gr.clip[0] != minx || c->gr.clip[1] != miny || c->gr.clip[2] != maxx ||
        c->gr.clip[3] != maxy) {
        g_in_setter++;
        grClipWindow(minx, miny, maxx, maxy);
        g_in_setter--;
        c->gr.clip[0] = minx, c->gr.clip[1] = miny, c->gr.clip[2] = maxx, c->gr.clip[3] = maxy;
    }
}

int g_render_calls;
void mgl_gr_render_buffer(MglCtx *c, FxI32 buffer)
{
    g_render_calls++;
    seq("render_buffer(%d)", buffer);
    if (buffer != c->gr.render_buffer) {
        g_in_setter++;
        grRenderBuffer(buffer);
        g_in_setter--;
        c->gr.render_buffer = buffer;
    }
}

/* what GL's state asks for: the depth test on = zmode with GL's depth mask, off = disabled
   with no depth writes; the colour mask; the clip window the viewport (within the scissor
   box when the scissor test is on) - a rectangle the clear must NOT use. Order: the depth
   mode, the colour mask, the depth mask last (grColorMask rewrites the aux mask with the
   depth enable off). */
int g_restores;
static void restore_state(MglCtx *c)
{
    const int test = (c->gl.enables & MGL_EN_DEPTH_TEST) != 0;
    GLint x = c->mx.viewport[0], y = c->mx.viewport[1];
    GLint x1 = x + c->mx.viewport[2], y1 = y + c->mx.viewport[3];
    FxU32 r[4];
    mgl_gr_depth_mode(c, test ? c->gr.zmode : GR_DEPTHBUFFER_DISABLE);
    mgl_gr_color_mask(c, c->gl.color_mask ? FXTRUE : FXFALSE, FXFALSE);
    mgl_gr_depth_mask(c, test && c->gl.depth_mask ? FXTRUE : FXFALSE);
    if (c->gl.enables & MGL_EN_SCISSOR_TEST) {
        const GLint *s = c->gl.scissor;
        if (s[0] > x) x = s[0];
        if (s[1] > y) y = s[1];
        if (s[0] + s[2] < x1) x1 = s[0] + s[2];
        if (s[1] + s[3] < y1) y1 = s[1] + s[3];
    }
    if (x1 < x) x1 = x;
    if (y1 < y) y1 = y;
    mgl_rect_to_glide(c->wg.width, c->wg.height, x, y, x1 - x, y1 - y, r);
    mgl_gr_clip(c, r[0], r[1], r[2], r[3]);
}

void mgl_gr_restore(MglCtx *c)
{
    g_restores++;
    seq("restore");
    g_quiet++;
    restore_state(c);
    g_quiet--;
}

/* ==========================================================================================
 * A context as wglCreateContext leaves it (only the fields lfb.c reads)
 * ========================================================================================== */
static MglCtx g_ctx;
static const MglPersonality pers_lock = {
    MGL_PERS_332, "v", "r", "1.1", "", 2, 1, MGL_READBACK_LOCK
};
static const MglPersonality pers_region = {
    MGL_PERS_226, "v", "r", "1.1", "", 3, 1, MGL_READBACK_REGION
};

static FxU32 g_base_fbz, g_base_clip[4];

static void log_on(void)
{
    mgl_host_sink = sink;
    mgl_host_getenv = no_env;
    mgl_host_exit = no_exit;
}

/* W x H, the origin, the depth test, the viewport and (when sc is given) the scissor box */
static MglCtx *ctx_setup(int W, int H, FxI32 origin, int depth_test, const GLint vp[4],
                         const GLint sc[4])
{
    MglCtx *c = &g_ctx;
    log_on();
    memset(c, 0, sizeof *c);
    memset(&hw.fbz, 0, sizeof hw.fbz);
    c->magic = MGL_CTX_MAGIC;
    c->pers = &pers_lock;
    c->vx.prim = MGL_PRIM_NONE;
    c->wg.width = W, c->wg.height = H, c->wg.origin = origin;
    c->wg.open = 1, c->wg.color_buffers = 2, c->wg.aux_buffers = 1;
    c->gl.color_mask = GL_TRUE, c->gl.depth_mask = GL_TRUE;
    c->gl.enables = MGL_EN_DITHER | (depth_test ? MGL_EN_DEPTH_TEST : 0u) |
                    (sc ? MGL_EN_SCISSOR_TEST : 0u);
    c->gl.scissor[0] = sc ? sc[0] : 0, c->gl.scissor[1] = sc ? sc[1] : 0;
    c->gl.scissor[2] = sc ? sc[2] : W, c->gl.scissor[3] = sc ? sc[3] : H;
    c->mx.viewport[0] = vp ? vp[0] : 0, c->mx.viewport[1] = vp ? vp[1] : 0;
    c->mx.viewport[2] = vp ? vp[2] : W, c->mx.viewport[3] = vp ? vp[3] : H;
    c->gr.zmode = GR_DEPTHBUFFER_ZBUFFER;

    /* what grSstWinOpen leaves: colour writes on, depth off, the window as the clip */
    hw.W = W, hw.H = H, hw.num_buffers = 2;
    hw.fbz = MGL_FBZ_RECTCLIP | MGL_FBZ_RGB_WMASK | MGL_FBZ_DRAWBUF_BACK |
             (origin == GR_ORIGIN_LOWER_LEFT ? MGL_FBZ_YORIGIN : 0u);
    hw.clip[0] = 0, hw.clip[1] = 0, hw.clip[2] = (FxU32)W, hw.clip[3] = (FxU32)H;
    hw.render_buffer = GR_BUFFER_BACKBUFFER;
    c->gr.fbz = hw.fbz;
    c->gr.depth_mode = GR_DEPTHBUFFER_DISABLE;
    c->gr.rgb_mask = FXTRUE, c->gr.alpha_mask = FXFALSE, c->gr.depth_mask = FXFALSE;
    memcpy(c->gr.clip, hw.clip, sizeof c->gr.clip);
    c->gr.render_buffer = GR_BUFFER_BACKBUFFER;

    mgl_lfb_init(c);
    /* the state a draw validated before the clear */
    g_quiet++;
    restore_state(c);
    g_quiet--;
    g_base_fbz = hw.fbz;
    memcpy(g_base_clip, hw.clip, sizeof g_base_clip);
    logs_reset();
    g_restores = 0;
    mgl_live = mgl_cur = c;
    return c;
}

static int seq_is(const char *const *want, int n)
{
    int i, ok = g_nseq == n;
    for (i = 0; ok && i < n; i++)
        ok = strcmp(g_seq[i], want[i]) == 0;
    if (!ok) {
        fprintf(stderr, "    sequence:");
        for (i = 0; i < g_nseq; i++)
            fprintf(stderr, " [%s]", g_seq[i]);
        fprintf(stderr, "\n    wanted:  ");
        for (i = 0; i < n; i++)
            fprintf(stderr, " [%s]", want[i]);
        fprintf(stderr, "\n");
    }
    return ok;
}

static int gl_has(const char *call)
{
    int i;
    for (i = 0; i < g_ngl; i++)
        if (strcmp(g_gl[i], call) == 0)
            return 1;
    return 0;
}

/* after a clear: the board and the cache are back where they were */
static void check_restored(MglCtx *c)
{
    CHECK_EQ_I(g_restores, 1);
    CHECK_EQ_U(hw.fbz, g_base_fbz);
    CHECK_EQ_U(c->gr.fbz, hw.fbz);
    CHECK_EQ_U(hw.clip[0], g_base_clip[0]);
    CHECK_EQ_U(hw.clip[1], g_base_clip[1]);
    CHECK_EQ_U(hw.clip[2], g_base_clip[2]);
    CHECK_EQ_U(hw.clip[3], g_base_clip[3]);
    CHECK(memcmp(c->gr.clip, hw.clip, sizeof hw.clip) == 0, "c->gr.clip is the board's");
    CHECK_EQ_I(g_direct, 0);   /* lfb.c went through state.c for every state call */
    CHECK_EQ_I(c->fb.lfb_locked, 0);
}

/* ==========================================================================================
 * glClear
 * ========================================================================================== */

/* Quake II's R_Clear: GL_DEPTH_TEST is off (R_BeginFrame's 2D setup), the viewport is the
   whole window, glClear(GL_DEPTH_BUFFER_BIT) every frame */
TEST(clear_depth_with_the_depth_test_off_clears_depth)
{
    static const char *const want[] = {
        "depth_mode(1)", "color_mask(0,0)", "depth_mask(1)", "clip(0,0,640,480)", "CLEAR",
        "restore"
    };
    MglCtx *c = ctx_setup(640, 480, GR_ORIGIN_UPPER_LEFT, 0, 0, 0);
    CHECK(!(hw.fbz & MGL_FBZ_DEPTH_EN), "the depth test is off before the clear");
    glClear(GL_DEPTH_BUFFER_BIT);
    CHECK_EQ_I(clr.n, 1);
    CHECK_EQ_I(clr.depth, 1);
    CHECK_EQ_I(clr.colour, 0);
    CHECK_EQ_I(clr.alpha, 0);
    CHECK_EQ_U(clr.depth_v, 0xffff);
    CHECK(clr.depth_v != GR_ZDEPTHVALUE_FARTHEST, "GL's far plane is 0xffff in mglx's depth");
    CHECK_EQ_U(clr.x0, 0); CHECK_EQ_U(clr.x1, 640);
    CHECK_EQ_U(clr.row0, 0); CHECK_EQ_U(clr.row1, 480);
    CHECK(seq_is(want, 6), "depth mode, colour mask, depth mask, clip, clear, restore");
    CHECK(gl_has("grDepthBufferMode(1)") && gl_has("grDepthMask(1)"), "both reached Glide");
    CHECK_EQ_U(mgl_stats.clears, 1);
    check_restored(c);
    CHECK(!(hw.fbz & MGL_FBZ_DEPTH_EN) && !(hw.fbz & MGL_FBZ_AUX_WMASK),
          "the depth test is off again and depth writes too");
}

/* the same board, the old sequence: GL's state call for call */
TEST(the_old_sequence_clears_no_depth_on_the_same_board)
{
    MglCtx *c = ctx_setup(640, 480, GR_ORIGIN_UPPER_LEFT, 0, 0, 0);
    (void)c;
    grDepthBufferMode(GR_DEPTHBUFFER_DISABLE);   /* the depth test is off */
    grColorMask(FXTRUE, FXFALSE);
    grDepthMask(FXTRUE);
    grBufferClear(0, 0, 0xffff);
    CHECK_EQ_I(clr.n, 1);
    CHECK_EQ_I(clr.depth, 0);   /* the bug: Quake II's depth buffer is never cleared */
    CHECK_EQ_I(clr.colour, 1);
    /* the depth mask before the colour mask: grColorMask takes the aux mask away again */
    logs_reset();
    grDepthBufferMode(GR_DEPTHBUFFER_DISABLE);
    grDepthMask(FXTRUE);
    grColorMask(FXTRUE, FXFALSE);
    grBufferClear(0, 0, 0xffff);
    CHECK_EQ_I(clr.depth, 0);
    /* mglx's sequence on the same board: depth is cleared */
    ctx_setup(640, 480, GR_ORIGIN_UPPER_LEFT, 0, 0, 0);
    glClear(GL_DEPTH_BUFFER_BIT);
    CHECK_EQ_I(clr.depth, 1);
}

TEST(clear_colour_and_depth_with_the_depth_test_off)
{
    static const char *const want[] = {
        "depth_mode(1)", "color_mask(1,0)", "depth_mask(1)", "clip(0,0,640,480)", "CLEAR",
        "restore"
    };
    MglCtx *c = ctx_setup(640, 480, GR_ORIGIN_UPPER_LEFT, 0, 0, 0);
    glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT);
    CHECK_EQ_I(clr.colour, 1);
    CHECK_EQ_I(clr.depth, 1);
    CHECK_EQ_U(clr.color, 0x00000000);
    CHECK(seq_is(want, 6), "the order");
    check_restored(c);
}

/* the depth test on and GL's depth mask on: a colour-only clear must not write depth */
TEST(clear_colour_only_with_the_depth_test_on_writes_no_depth)
{
    static const char *const want[] = {
        "depth_mode(1)", "color_mask(1,0)", "depth_mask(0)", "clip(0,0,640,480)", "CLEAR",
        "restore"
    };
    MglCtx *c = ctx_setup(640, 480, GR_ORIGIN_UPPER_LEFT, 1, 0, 0);
    CHECK((hw.fbz & MGL_FBZ_DEPTH_EN) && (hw.fbz & MGL_FBZ_AUX_WMASK),
          "depth test and depth writes on before the clear");
    glClear(GL_COLOR_BUFFER_BIT);
    CHECK_EQ_I(clr.colour, 1);
    CHECK_EQ_I(clr.depth, 0);
    CHECK(seq_is(want, 6), "the order");
    CHECK(gl_has("grDepthMask(0)"), "the depth mask went off for the clear");
    CHECK(!gl_has("grDepthBufferMode(1)"), "the depth mode was already on: not sent again");
    check_restored(c);
    CHECK(hw.fbz & MGL_FBZ_AUX_WMASK, "depth writes on again after the clear");
}

TEST(clear_depth_with_the_depth_test_on)
{
    MglCtx *c = ctx_setup(640, 480, GR_ORIGIN_UPPER_LEFT, 1, 0, 0);
    glClear(GL_DEPTH_BUFFER_BIT);
    CHECK_EQ_I(clr.depth, 1);
    CHECK_EQ_I(clr.colour, 0);
    CHECK_EQ_I(g_ngl, 3);   /* grColorMask(0,0), grBufferClear, grColorMask(1,0) */
    check_restored(c);
}

/* the scissor box, not the viewport: GL's clear never looks at the viewport */
TEST(clear_uses_the_scissor_box_not_the_viewport)
{
    static const GLint vp[4] = { 100, 50, 200, 100 };
    static const GLint sc[4] = { 10, 20, 300, 400 };
    FxU32 vr[4];
    MglCtx *c = ctx_setup(640, 480, GR_ORIGIN_UPPER_LEFT, 0, vp, sc);
    glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT);
    /* GL rows 20..419 from the bottom are screen rows 60..459 from the top */
    CHECK_EQ_U(clr.x0, 10); CHECK_EQ_U(clr.x1, 310);
    CHECK_EQ_U(clr.row0, 60); CHECK_EQ_U(clr.row1, 460);
    CHECK(clr.colour && clr.depth, "both buffers");
    /* the old code cleared the viewport (within the scissor box): another rectangle */
    mgl_rect_to_glide(640, 480, 100, 50, 200, 100, vr);
    CHECK(vr[0] != clr.x0 || vr[1] != clr.row0 || vr[2] != clr.x1 || vr[3] != clr.row1,
          "the viewport's rectangle is not the clear's");
    check_restored(c);
}

TEST(clear_scissor_box_partly_outside_the_window_is_clamped)
{
    static const GLint sc[4] = { -50, 400, 100, 200 };
    MglCtx *c = ctx_setup(640, 480, GR_ORIGIN_UPPER_LEFT, 0, 0, sc);
    glClear(GL_COLOR_BUFFER_BIT);
    CHECK_EQ_U(clr.x0, 0); CHECK_EQ_U(clr.x1, 50);
    CHECK_EQ_U(clr.row0, 0); CHECK_EQ_U(clr.row1, 80);
    check_restored(c);
}

/* the scissor test off: the whole window, even with a smaller viewport (3D view under the
   status bar) */
TEST(clear_without_the_scissor_test_is_the_whole_window)
{
    static const GLint vp[4] = { 0, 48, 640, 432 };
    MglCtx *c = ctx_setup(640, 480, GR_ORIGIN_UPPER_LEFT, 1, vp, 0);
    CHECK_EQ_U(hw.clip[3], 432);   /* drawing is clipped to the viewport */
    glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT);
    CHECK_EQ_U(clr.x0, 0); CHECK_EQ_U(clr.x1, 640);
    CHECK_EQ_U(clr.row0, 0); CHECK_EQ_U(clr.row1, 480);
    CHECK(clr.row1 != 432, "not the viewport's rows");
    check_restored(c);
}

/* the lower-left origin: FASTFILL counts the clip rows from the bottom */
TEST(clear_under_the_lower_left_origin_clears_the_same_rows)
{
    static const GLint sc[4] = { 10, 20, 300, 400 };
    MglCtx *c = ctx_setup(640, 480, GR_ORIGIN_LOWER_LEFT, 0, 0, sc);
    FxU32 top[4];
    glClear(GL_COLOR_BUFFER_BIT);
    CHECK(gl_has("grClipWindow(10,20,310,420)"), "GL's rows, unflipped");
    CHECK_EQ_U(clr.row0, 60); CHECK_EQ_U(clr.row1, 460);   /* as under the upper-left origin */
    /* the upper-left rectangle here would clear rows 20..419 from the top instead */
    mgl_rect_to_glide(640, 480, 10, 20, 300, 400, top);
    CHECK_EQ_U(top[1], 60);
    CHECK((FxU32)480 - top[3] != clr.row0, "the unflipped rule matters");
    CHECK_EQ_I(g_restores, 1);
    CHECK_EQ_U(c->gr.fbz, hw.fbz);
}

TEST(clear_honours_gl_write_masks)
{
    MglCtx *c = ctx_setup(640, 480, GR_ORIGIN_UPPER_LEFT, 0, 0, 0);
    c->gl.depth_mask = GL_FALSE;
    glClear(GL_DEPTH_BUFFER_BIT);
    CHECK_EQ_I(g_nseq, 0);      /* nothing to clear: nothing is sent */
    CHECK_EQ_I(g_ngl, 0);
    glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT);
    CHECK_EQ_I(clr.colour, 1);
    CHECK_EQ_I(clr.depth, 0);
    logs_reset();
    g_restores = 0;
    c->gl.depth_mask = GL_TRUE;
    c->gl.color_mask = GL_FALSE;
    ctx_setup(640, 480, GR_ORIGIN_UPPER_LEFT, 0, 0, 0);
    g_ctx.gl.color_mask = GL_FALSE;
    glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT);
    CHECK_EQ_I(clr.colour, 0);
    CHECK_EQ_I(clr.depth, 1);
}

TEST(clear_sends_nothing_for_an_empty_scissor_box)
{
    static const GLint sc[4] = { 10, 10, 0, 100 };
    static const GLint off[4] = { 700, 10, 50, 50 };
    ctx_setup(640, 480, GR_ORIGIN_UPPER_LEFT, 0, 0, sc);
    glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT);
    CHECK_EQ_I(g_nseq, 0);
    CHECK_EQ_I(g_ngl, 0);
    ctx_setup(640, 480, GR_ORIGIN_UPPER_LEFT, 0, 0, off);   /* wholly outside the window */
    glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT);
    CHECK_EQ_I(g_ngl, 0);
}

static void scn_clear_refusals(void)
{
    MglCtx *c = ctx_setup(640, 480, GR_ORIGIN_UPPER_LEFT, 0, 0, 0);
    g_lines = 0;
    mgl_stats.clears = 0;
    /* accumulation and stencil: legal, nothing there; logged once, not UNSUPPORTED */
    glClear(GL_ACCUM_BUFFER_BIT | GL_STENCIL_BUFFER_BIT);
    glClear(GL_STENCIL_BUFFER_BIT);
    CHECK_EQ_I(g_ngl, 0);
    CHECK_EQ_U(mgl_stats.clears, 2);
    CHECK_EQ_I(count_lines("glClear(0x600): mglx has no accumulation or stencil buffer"), 1);
    CHECK_EQ_I(count_lines("!!! UNSUPPORTED glClear"), 0);
    /* an unknown bit: GL_INVALID_VALUE, nothing cleared, not even the known bits */
    glClear(GL_COLOR_BUFFER_BIT | 0x1u);
    CHECK_EQ_I(g_ngl, 0);
    CHECK_EQ_I(count_lines("!!! UNSUPPORTED glClear mask 0x4001"), 1);
    /* inside glBegin/glEnd */
    c->vx.prim = 4;
    glClear(GL_COLOR_BUFFER_BIT);
    CHECK_EQ_I(g_ngl, 0);
    CHECK_EQ_I(count_lines("!!! UNSUPPORTED glClear inside glBegin/glEnd 0x4000"), 1);
    c->vx.prim = MGL_PRIM_NONE;
    /* with the frame buffer locked */
    c->fb.lfb_locked = 1;
    glClear(GL_COLOR_BUFFER_BIT);
    CHECK_EQ_I(g_ngl, 0);
    c->fb.lfb_locked = 0;
    /* no context */
    mgl_cur = 0;
    glClear(GL_COLOR_BUFFER_BIT);
    glClear(GL_COLOR_BUFFER_BIT);
    CHECK_EQ_I(g_ngl, 0);
    CHECK_EQ_I(count_lines("!!! UNSUPPORTED glClear without a current context"), 1);
    CHECK_EQ_U(mgl_stats.clears, 2);
    /* a zmode of DISABLE (no state.c): the clear still turns the depth enable on, loudly */
    mgl_cur = c;
    c->gr.zmode = GR_DEPTHBUFFER_DISABLE;
    glClear(GL_DEPTH_BUFFER_BIT);
    CHECK_EQ_I(clr.depth, 1);
    CHECK_EQ_I(count_lines("!!! glClear: c->gr.zmode is GR_DEPTHBUFFER_DISABLE"), 1);
}

TEST(clear_refusals_send_nothing_and_log_once)
{
    CHECK_EQ_I(in_child(scn_clear_refusals), 0);
}

TEST(clear_color_is_packed_to_nearest_and_clamped)
{
    MglCtx *c = ctx_setup(640, 480, GR_ORIGIN_UPPER_LEFT, 0, 0, 0);
    glClearColor(1.0f, 0.5f, 0.25f, 0.0f);
    glClear(GL_COLOR_BUFFER_BIT);
    CHECK_EQ_U(clr.color, 0x00ff8040u);
    CHECK(clr.color != 0x00ff7f3fu, "not truncated");
    CHECK_EQ_U(clr.alpha_v, 0);
    glClearColor(2.0f, -1.0f, NAN, 1.0f);
    CHECK(c->fb.clear_color[0] == 1.0f && c->fb.clear_color[1] == 0.0f &&
          c->fb.clear_color[2] == 0.0f && c->fb.clear_color[3] == 1.0f, "clamped, NaN to 0");
    logs_reset();
    glClear(GL_COLOR_BUFFER_BIT);
    CHECK_EQ_U(clr.color, 0xffff0000u);
    glClearColor(0.2f, 0.4f, 0.6f, 0.8f);
    logs_reset();
    glClear(GL_COLOR_BUFFER_BIT);
    /* 51, 102, 153, 204 */
    CHECK_EQ_U(clr.color, 0xcc336699u);
    /* the pure helpers */
    CHECK_EQ_U(lfb_depth16(1.0), 0xffff);
    CHECK_EQ_U(lfb_depth16(0.5), 0x8000);
    CHECK_EQ_U(lfb_depth16(0.0), 0);
    CHECK_EQ_U(lfb_depth16(-1.0), 0);
    CHECK_EQ_U(lfb_depth16(2.0), 0xffff);
    CHECK_EQ_U(lfb_depth16(NAN), 0);
    mgl_cur = 0;
    glClearColor(1, 1, 1, 1);   /* no context: nothing changes */
    CHECK(c->fb.clear_color[0] == 0.2f, "unchanged without a context");
}

/* ==========================================================================================
 * glDrawBuffer, glFinish
 * ========================================================================================== */
static void scn_draw_buffer(void)
{
    MglCtx *c = ctx_setup(640, 480, GR_ORIGIN_UPPER_LEFT, 0, 0, 0);
    static const GLenum bad[] = { GL_FRONT_AND_BACK, GL_NONE, GL_LEFT, GL_RIGHT, GL_AUX0,
                                  GL_FRONT_RIGHT, GL_BACK_RIGHT, 0x1234 };
    unsigned i;
    g_lines = 0;
    g_render_calls = 0;
    glDrawBuffer(GL_BACK);   /* Quake II, every frame */
    glDrawBuffer(GL_BACK);
    CHECK_EQ_I(g_render_calls, 2);
    CHECK(!gl_has("grRenderBuffer(1)"), "already the back buffer: nothing sent");
    CHECK_EQ_I(c->fb.draw_buffer, GL_BACK);
    glDrawBuffer(GL_FRONT);
    CHECK(gl_has("grRenderBuffer(0)"), "the front buffer");
    CHECK_EQ_I(hw.render_buffer, GR_BUFFER_FRONTBUFFER);
    CHECK_EQ_I(c->fb.draw_buffer, GL_FRONT);
    glDrawBuffer(GL_BACK_LEFT);
    CHECK_EQ_I(hw.render_buffer, GR_BUFFER_BACKBUFFER);
    CHECK_EQ_I(c->fb.draw_buffer, GL_BACK_LEFT);
    glDrawBuffer(GL_FRONT_LEFT);
    CHECK_EQ_I(hw.render_buffer, GR_BUFFER_FRONTBUFFER);
    glDrawBuffer(GL_BACK);
    logs_reset();
    g_render_calls = 0;
    for (i = 0; i < sizeof bad / sizeof bad[0]; i++) {
        glDrawBuffer(bad[i]);
        glDrawBuffer(bad[i]);
    }
    CHECK_EQ_I(g_render_calls, 0);
    CHECK_EQ_I(g_ngl, 0);
    CHECK_EQ_I(c->fb.draw_buffer, GL_BACK);
    CHECK_EQ_I(count_lines("!!! UNSUPPORTED glDrawBuffer 0x"), 8);   /* once per value */
    CHECK_EQ_I(count_lines("!!! UNSUPPORTED glDrawBuffer 0x0408"), 1);
    c->vx.prim = 0;
    glDrawBuffer(GL_FRONT);
    CHECK_EQ_I(g_render_calls, 0);
    CHECK_EQ_I(c->fb.draw_buffer, GL_BACK);
    c->vx.prim = MGL_PRIM_NONE;
    /* glFinish: one idle */
    hw.idles = 0;
    glFinish();
    CHECK_EQ_I(hw.idles, 1);
    mgl_cur = 0;
    glFinish();
    glDrawBuffer(GL_FRONT);
    CHECK_EQ_I(hw.idles, 1);
    CHECK_EQ_I(g_render_calls, 0);
    CHECK_EQ_I(count_lines("!!! UNSUPPORTED glFinish without a current context"), 1);
}

TEST(draw_buffer_and_finish)
{
    CHECK_EQ_I(in_child(scn_draw_buffer), 0);
}

/* ==========================================================================================
 * glReadPixels
 * ========================================================================================== */
static FxU16 pat(int x, int row)
{
    FxU32 r = (FxU32)(x + row) & 31u, g = (FxU32)(x * 3 + row) & 63u,
          b = (FxU32)(row * 5 + x) & 31u;
    return (FxU16)(r << 11 | g << 5 | b);
}

static void fill_lfb(void)
{
    int x, y;
    for (y = 0; y < 480; y++)
        for (x = 0; x < 1024; x++)
            hw.lfb[y][x] = pat(x, y);
}

/* independent of lfb.c's tables: GL's round(c * 255 / max) */
static unsigned exact(unsigned c, unsigned max)
{
    return (unsigned)floor(c * 255.0 / max + 0.5);
}

static FxU8 g_px[640 * 480 * 4 + 64];

/* every pixel of a w x h read at x, y against the fake LFB; out-of-window pixels 0 */
static int check_read(GLint x, GLint y, int w, int h, int comps, int replicate)
{
    int pitch = (w * comps + 3) & ~3, i, j, bad = 0;
    for (j = 0; j < h && bad < 5; j++) {
        for (i = 0; i < w && bad < 5; i++) {
            const FxU8 *p = g_px + j * pitch + i * comps;
            int gx = x + i, gy = y + j;
            unsigned want[4] = { 0, 0, 0, 0 };
            int k;
            if (gx >= 0 && gx < 640 && gy >= 0 && gy < 480) {
                FxU16 v = hw.lfb[479 - gy][gx];
                unsigned r = v >> 11, g = (v >> 5) & 63u, b = v & 31u;
                want[0] = replicate ? (r << 3 | r >> 2) : exact(r, 31);
                want[1] = replicate ? (g << 2 | g >> 4) : exact(g, 63);
                want[2] = replicate ? (b << 3 | b >> 2) : exact(b, 31);
                want[3] = 255;
            }
            for (k = 0; k < comps; k++)
                if (p[k] != want[k]) {
                    fprintf(stderr, "    pixel %d,%d comp %d: %u, want %u\n", gx, gy, k, p[k],
                            want[k]);
                    bad++;
                    break;
                }
        }
    }
    return bad == 0;
}

TEST(read_pixels_full_window_through_the_lock)
{
    MglCtx *c = ctx_setup(640, 480, GR_ORIGIN_UPPER_LEFT, 0, 0, 0);
    fill_lfb();
    hw.locks = hw.unlocks = hw.regions = 0;
    memset(g_px, 0xab, sizeof g_px);
    glReadPixels(0, 0, 640, 480, GL_RGB, GL_UNSIGNED_BYTE, g_px);
    CHECK(check_read(0, 0, 640, 480, 3, 0), "every pixel, GL row 0 = the bottom row");
    CHECK_EQ_I(hw.locks, 1);
    CHECK_EQ_I(hw.unlocks, 1);
    CHECK_EQ_I(hw.regions, 0);
    CHECK(gl_has("grLfbLock(0,1,255,0,0)"), "read-only, back buffer, upper-left, no pipeline");
    CHECK_EQ_I(c->fb.lfb_locked, 0);
    CHECK_EQ_U(g_px[640 * 480 * 3], 0xab);   /* nothing past the image */
    /* the first byte is the bottom-left pixel's red */
    CHECK_EQ_U(g_px[0], exact((unsigned)(hw.lfb[479][0] >> 11), 31));
    CHECK_EQ_U(mgl_stats.readpixels, 1);
}

TEST(read_pixels_converts_565_by_gl_rounding)
{
    MglCtx *c = ctx_setup(640, 480, GR_ORIGIN_UPPER_LEFT, 0, 0, 0);
    /* r5 = 3, g6 = 15, b5 = 3 at the bottom-left; white beside it */
    hw.lfb[479][0] = (FxU16)(3u << 11 | 15u << 5 | 3u);
    hw.lfb[479][1] = 0xffff;
    glReadPixels(0, 0, 2, 1, GL_RGB, GL_UNSIGNED_BYTE, g_px);
    CHECK_EQ_U(g_px[0], 25); CHECK_EQ_U(g_px[1], 61); CHECK_EQ_U(g_px[2], 25);
    CHECK(g_px[0] != 24 && g_px[1] != 60, "not MSB replication");
    CHECK_EQ_U(g_px[3], 255); CHECK_EQ_U(g_px[4], 255); CHECK_EQ_U(g_px[5], 255);
    /* option D7: replication */
    mgl_sw.opt = MGL_OPT(7);
    mgl_lfb_init(c);
    glReadPixels(0, 0, 2, 1, GL_RGB, GL_UNSIGNED_BYTE, g_px);
    CHECK_EQ_U(g_px[0], 24); CHECK_EQ_U(g_px[1], 60); CHECK_EQ_U(g_px[2], 24);
    CHECK_EQ_U(g_px[3], 255);
    fill_lfb();
    glReadPixels(0, 0, 640, 480, GL_RGB, GL_UNSIGNED_BYTE, g_px);
    CHECK(check_read(0, 0, 640, 480, 3, 1), "D7 everywhere");
    mgl_sw.opt = 0;
    mgl_lfb_init(c);
    /* the tables against the formula, every value */
    {
        unsigned i, bad = 0;
        for (i = 0; i < 32; i++)
            bad += lfb_c5[i] != exact(i, 31);
        for (i = 0; i < 64; i++)
            bad += lfb_c6[i] != exact(i, 63);
        CHECK_EQ_U(bad, 0);
    }
}

TEST(read_pixels_pads_rows_and_zeroes_outside_the_window)
{
    int j, k;
    ctx_setup(640, 480, GR_ORIGIN_UPPER_LEFT, 0, 0, 0);
    fill_lfb();
    memset(g_px, 0xab, sizeof g_px);
    /* 3 x 4 at (-1, 478): column -1 and GL rows 480, 481 are outside */
    glReadPixels(-1, 478, 3, 4, GL_RGB, GL_UNSIGNED_BYTE, g_px);
    CHECK(check_read(-1, 478, 3, 4, 3, 0), "inside converted, outside 0");
    for (j = 0; j < 4; j++)
        for (k = 9; k < 12; k++)
            CHECK_EQ_U(g_px[j * 12 + k], 0xab);   /* the padding is not written */
    CHECK_EQ_U(g_px[48], 0xab);
    /* RGBA: alpha 255 inside, rows of 4 * w need no padding */
    memset(g_px, 0xab, sizeof g_px);
    glReadPixels(638, -2, 5, 3, GL_RGBA, GL_UNSIGNED_BYTE, g_px);
    CHECK(check_read(638, -2, 5, 3, 4, 0), "RGBA");
    CHECK_EQ_U(g_px[60], 0xab);
    /* wholly outside: zeros, no lock */
    hw.locks = 0;
    memset(g_px, 0xab, sizeof g_px);
    glReadPixels(700, 10, 2, 2, GL_RGB, GL_UNSIGNED_BYTE, g_px);
    CHECK_EQ_I(hw.locks, 0);
    CHECK(g_px[0] == 0 && g_px[5] == 0 && g_px[8] == 0 && g_px[13] == 0, "zeros");
    CHECK(g_px[6] == 0xab && g_px[7] == 0xab, "padding untouched");
    /* a width near INT_MAX does not wrap */
    memset(g_px, 0xab, sizeof g_px);
    glReadPixels(2147483000, 0, 1, 1, GL_RGB, GL_UNSIGNED_BYTE, g_px);
    CHECK(g_px[0] == 0 && g_px[3] == 0xab, "outside, no wrap");
}

TEST(read_pixels_region_path_gives_the_same_bytes)
{
    static FxU8 a[640 * 480 * 3], b[640 * 480 * 3];
    MglCtx *c = ctx_setup(640, 480, GR_ORIGIN_UPPER_LEFT, 0, 0, 0);
    fill_lfb();
    glReadPixels(5, 7, 600, 400, GL_RGB, GL_UNSIGNED_BYTE, a);
    c->pers = &pers_region;
    c->wg.color_buffers = 3;
    hw.locks = hw.regions = 0;
    glReadPixels(5, 7, 600, 400, GL_RGB, GL_UNSIGNED_BYTE, b);
    CHECK_EQ_I(hw.locks, 0);
    CHECK(hw.regions > 1, "banded");
    CHECK(memcmp(a, b, 600 * 3 * 400) == 0, "the same bytes");
    /* the bands: 8192 / 600 = 13 rows; GL rows 7..19 are LFB rows 460..472 */
    CHECK_EQ_U(hw.region_h[0], 13);
    CHECK_EQ_U(hw.region_y[0], 480 - 7 - 13);
    /* three colour buffers read through the region call even with a lock personality */
    c->pers = &pers_lock;
    hw.locks = hw.regions = 0;
    glReadPixels(0, 0, 640, 480, GL_RGB, GL_UNSIGNED_BYTE, g_px);
    CHECK_EQ_I(hw.locks, 0);
    CHECK(hw.regions > 0, "region");
    CHECK(check_read(0, 0, 640, 480, 3, 0), "and right");
    CHECK_EQ_I(c->fb.lfb_locked, 0);
}

static void scn_read_failures(void)
{
    MglCtx *c = ctx_setup(640, 480, GR_ORIGIN_UPPER_LEFT, 0, 0, 0);
    static const struct { GLenum f, t; } bad[] = {
        { 0x1909, GL_UNSIGNED_BYTE },   /* GL_LUMINANCE */
        { 0x1902, GL_UNSIGNED_BYTE },   /* GL_DEPTH_COMPONENT */
        { GL_RGB, 0x1406 },             /* GL_FLOAT */
        { GL_RGBA, 0x1403 },            /* GL_UNSIGNED_SHORT */
    };
    unsigned i;
    fill_lfb();
    g_lines = 0;
    /* a failed lock: zeros and one line */
    hw.lock_fail = 1;
    memset(g_px, 0xab, sizeof g_px);
    glReadPixels(0, 0, 4, 2, GL_RGB, GL_UNSIGNED_BYTE, g_px);
    glReadPixels(0, 0, 4, 2, GL_RGB, GL_UNSIGNED_BYTE, g_px);
    CHECK(g_px[0] == 0 && g_px[11] == 0 && g_px[12] == 0 && g_px[23] == 0, "zeros");
    CHECK_EQ_I(count_lines("!!! glReadPixels: the frame buffer could not be read"), 1);
    CHECK_EQ_I(c->fb.lfb_locked, 0);
    hw.lock_fail = 0;
    /* bad formats, types, sizes, NULL, inside glBegin/glEnd: nothing written, no lock */
    hw.locks = 0;
    memset(g_px, 0xab, sizeof g_px);
    for (i = 0; i < sizeof bad / sizeof bad[0]; i++)
        glReadPixels(0, 0, 4, 2, bad[i].f, bad[i].t, g_px);
    glReadPixels(0, 0, -1, 2, GL_RGB, GL_UNSIGNED_BYTE, g_px);
    glReadPixels(0, 0, 4, -2, GL_RGB, GL_UNSIGNED_BYTE, g_px);
    glReadPixels(0, 0, 4, 2, GL_RGB, GL_UNSIGNED_BYTE, 0);
    c->vx.prim = 1;
    glReadPixels(0, 0, 4, 2, GL_RGB, GL_UNSIGNED_BYTE, g_px);
    c->vx.prim = MGL_PRIM_NONE;
    mgl_cur = 0;
    glReadPixels(0, 0, 4, 2, GL_RGB, GL_UNSIGNED_BYTE, g_px);
    mgl_cur = c;
    CHECK_EQ_I(hw.locks, 0);
    CHECK_EQ_U(g_px[0], 0xab);
    CHECK_EQ_U(g_px[23], 0xab);
    CHECK_EQ_I(count_lines("!!! UNSUPPORTED glReadPixels format 0x1909"), 1);
    CHECK_EQ_I(count_lines("!!! UNSUPPORTED glReadPixels type 0x1406"), 1);
    CHECK_EQ_I(count_lines("!!! UNSUPPORTED glReadPixels without a current context"), 1);
    /* a zero size: nothing read, nothing written */
    glReadPixels(0, 0, 0, 5, GL_RGB, GL_UNSIGNED_BYTE, g_px);
    CHECK_EQ_I(hw.locks, 0);
    CHECK_EQ_U(g_px[0], 0xab);
}

TEST(read_pixels_failures)
{
    CHECK_EQ_I(in_child(scn_read_failures), 0);
}

MUNIT_MAIN("minigl lfb.c: glClear, glClearColor, glDrawBuffer, glFinish, glReadPixels",
    RUN(clear_depth_with_the_depth_test_off_clears_depth);
    RUN(the_old_sequence_clears_no_depth_on_the_same_board);
    RUN(clear_colour_and_depth_with_the_depth_test_off);
    RUN(clear_colour_only_with_the_depth_test_on_writes_no_depth);
    RUN(clear_depth_with_the_depth_test_on);
    RUN(clear_uses_the_scissor_box_not_the_viewport);
    RUN(clear_scissor_box_partly_outside_the_window_is_clamped);
    RUN(clear_without_the_scissor_test_is_the_whole_window);
    RUN(clear_under_the_lower_left_origin_clears_the_same_rows);
    RUN(clear_honours_gl_write_masks);
    RUN(clear_sends_nothing_for_an_empty_scissor_box);
    RUN(clear_refusals_send_nothing_and_log_once);
    RUN(clear_color_is_packed_to_nearest_and_clamped);
    RUN(draw_buffer_and_finish);
    RUN(read_pixels_full_window_through_the_lock);
    RUN(read_pixels_converts_565_by_gl_rounding);
    RUN(read_pixels_pads_rows_and_zeroes_outside_the_window);
    RUN(read_pixels_region_path_gives_the_same_bytes);
    RUN(read_pixels_failures);
)
