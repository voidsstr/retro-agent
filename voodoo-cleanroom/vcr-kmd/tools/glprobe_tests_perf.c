/*
 * glprobe_tests_perf.c - `glprobe perf`: frames per second for A/B of a driver
 * change. NEVER part of correctness: the status is "ran" (or "fail" on a GL
 * error), the numbers are in the entry. Each test draws the WHOLE window
 * (--res; 640x480 by default) and swaps every frame, so the vertical retrace
 * paces it unless the stack's swap interval is 0 (FX_GLIDE_SWAPINTERVAL=0 for
 * Glide - glprobe_run.py --env sets it) - the entry says nothing about which:
 * hold A against B only from the same switches.
 *
 *   perf_fill      --fill L full-window textured quads a frame (256x256 RGB565-
 *                  sized checker, MODULATE, bilinear): "mpix_s" = L w h fps
 *   perf_tris_va   a grid of --tris triangles in glDrawElements calls of at
 *                  most 60,000 indices (16-bit), client vertex arrays
 *   perf_tris_vbo  the same from ARB_vertex_buffer_object buffers
 *   perf_doom3     DOOM 3's frame shape: a depth pre-pass, then two lights x
 *                  (a stencil clear, shadow volumes - two-sided in one draw
 *                  where EXT_stencil_two_side is, two passes otherwise - and
 *                  three interaction passes at DepthFunc EQUAL under the
 *                  stencil test: falloff -> alpha, DOT3 -> alpha (where
 *                  ARB_texture_env_dot3 and a cube map are; skipped and said
 *                  otherwise), diffuse x projection x DST_ALPHA added), from
 *                  VBOs where there are any, 32-bit indices as DOOM 3's
 */
#include "glprobe.h"

static GLuint checker_tex(int size)
{
    static unsigned char px[256 * 256 * 4];
    int x, y;
    for (y = 0; y < size; y++)
        for (x = 0; x < size; x++) {
            unsigned char *p = px + (y * size + x) * 4;
            int on = ((x >> 4) + (y >> 4)) & 1;
            p[0] = (unsigned char)(on ? 230 : 40);
            p[1] = (unsigned char)(on ? 200 : 60);
            p[2] = (unsigned char)(on ? 90 : 160);
            p[3] = 255;
        }
    return gp_tex2d(size, size, px, GL_LINEAR, GL_LINEAR, GL_REPEAT);
}

void gpt_perf_fill(void)
{
    int f, l, L = gp.fill_layers;
    double t0, dt;
    gp_frame(0, 0, 0, 0);
    gp_window_matrices();
    glEnable(GL_TEXTURE_2D);
    checker_tex(256);
    glTexEnvi(GL_TEXTURE_ENV, GL_TEXTURE_ENV_MODE, GL_MODULATE);
    glColor4f(1, 1, 1, 1);
    glFinish();
    t0 = gp_now();
    for (f = 0; f < gp.frames && gp_running(); f++) {
        glClear(GL_COLOR_BUFFER_BIT);
        for (l = 0; l < L; l++)
            gp_rect_uv(0, 0, (GLfloat)gp.w, (GLfloat)gp.h, 0.5f, (GLfloat)(l * 0.125),
                       0, (GLfloat)(gp.w / 256.0 + l * 0.125), (GLfloat)(gp.h / 256.0));
        gp_show();
    }
    glFinish();
    dt = gp_now() - t0;
    glDisable(GL_TEXTURE_2D);
    gp_perf_frames_done(f, dt);
    gp_extra(",\"layers\":%d,\"w\":%d,\"h\":%d,\"mpix_s\":%.2f", L, gp.w, gp.h,
             dt > 0 ? (double)L * gp.w * gp.h * f / dt / 1e6 : 0.0);
    gp_say("  perf_fill: %d layers, %d frames in %.2f s = %.1f fps, %.1f Mpix/s", L, f, dt,
           dt > 0 ? f / dt : 0.0, dt > 0 ? (double)L * gp.w * gp.h * f / dt / 1e6 : 0.0);
}

/* ---- triangles ---------------------------------------------------------------------------------- */
typedef struct { GLfloat x, y, z; GLubyte c[4]; } pvtx;

/* a grid of about n triangles over the window: (cols x rows) cells */
static int tri_grid(int n, pvtx **pv, GLushort **pi, int *nv, int *ni)
{
    int cols = 2, rows, r, c, k = 0;
    while ((cols + 1) * (cols + 1) * 2 < n)
        cols++;
    rows = n / (2 * cols) + 1;
    *nv = (cols + 1) * (rows + 1);
    if (*nv > 65536)
        return 0;
    *pv = (pvtx *)malloc(sizeof(pvtx) * (size_t)*nv);
    *pi = (GLushort *)malloc(sizeof(GLushort) * (size_t)(cols * rows * 6));
    if (!*pv || !*pi)
        return 0;
    for (r = 0; r <= rows; r++)
        for (c = 0; c <= cols; c++) {
            pvtx *v = &(*pv)[r * (cols + 1) + c];
            v->x = (GLfloat)gp.w * c / cols;
            v->y = (GLfloat)gp.h * r / rows;
            v->z = 0.5f;
            v->c[0] = (GLubyte)(c * 255 / cols);
            v->c[1] = (GLubyte)(r * 255 / rows);
            v->c[2] = 128;
            v->c[3] = 255;
        }
    for (r = 0; r < rows; r++)
        for (c = 0; c < cols; c++) {
            GLushort a = (GLushort)(r * (cols + 1) + c), b = (GLushort)(a + 1),
                     d = (GLushort)(a + cols + 1), e = (GLushort)(d + 1);
            GLushort *q = &(*pi)[k];
            q[0] = a; q[1] = b; q[2] = e;
            q[3] = a; q[4] = e; q[5] = d;
            k += 6;
        }
    *ni = k;
    return 1;
}

static void tris_run(int vbo)
{
    pvtx *v = NULL;
    GLushort *ix = NULL;
    GLuint bufs[2] = { 0, 0 };
    int nv, ni, f, k;
    double t0, dt;
    const char *vbase = NULL;
    const GLushort *ibase = NULL;
    if (vbo && (!gp_need("GL_ARB_vertex_buffer_object") ||
                !gp_need_fn((const void *)gpgl.p_glGenBuffersARB, "glGenBuffersARB")))
        return;
    if (!tri_grid(gp.tris, &v, &ix, &nv, &ni)) {
        gp_skip("--tris %d needs more than 65,536 vertices or memory", gp.tris);
        free(v);
        free(ix);
        return;
    }
    gp_frame(0, 0, 0, 0);
    gp_window_matrices();
    if (vbo) {
        glGenBuffersARB(2, bufs);
        gp_track_buf(bufs[0]);
        gp_track_buf(bufs[1]);
        glBindBufferARB(GL_ARRAY_BUFFER_ARB, bufs[0]);
        glBufferDataARB(GL_ARRAY_BUFFER_ARB, (GLsizeiptrARB)(sizeof(pvtx) * (size_t)nv), v,
                        GL_STATIC_DRAW_ARB);
        glBindBufferARB(GL_ELEMENT_ARRAY_BUFFER_ARB, bufs[1]);
        glBufferDataARB(GL_ELEMENT_ARRAY_BUFFER_ARB, (GLsizeiptrARB)(sizeof(GLushort) * (size_t)ni), ix,
                        GL_STATIC_DRAW_ARB);
    } else {
        vbase = (const char *)v;
        ibase = ix;
    }
    glEnableClientState(GL_VERTEX_ARRAY);
    glEnableClientState(GL_COLOR_ARRAY);
    glVertexPointer(3, GL_FLOAT, sizeof(pvtx), vbase);
    glColorPointer(4, GL_UNSIGNED_BYTE, sizeof(pvtx), vbase + 12);
    glFinish();
    t0 = gp_now();
    for (f = 0; f < gp.frames && gp_running(); f++) {
        glClear(GL_COLOR_BUFFER_BIT);
        for (k = 0; k < ni; k += 60000) {
            int n = ni - k < 60000 ? ni - k : 60000;
            glDrawElements(GL_TRIANGLES, n, GL_UNSIGNED_SHORT, ibase + k);
        }
        gp_show();
    }
    glFinish();
    dt = gp_now() - t0;
    glDisableClientState(GL_VERTEX_ARRAY);
    glDisableClientState(GL_COLOR_ARRAY);
    if (vbo) {
        glBindBufferARB(GL_ARRAY_BUFFER_ARB, 0);
        glBindBufferARB(GL_ELEMENT_ARRAY_BUFFER_ARB, 0);
    }
    gp_perf_frames_done(f, dt);
    gp_extra(",\"tris_per_frame\":%d,\"vertices\":%d,\"mtris_s\":%.3f", ni / 3, nv,
             dt > 0 ? (double)ni / 3 * f / dt / 1e6 : 0.0);
    gp_say("  %s: %d triangles x %d frames in %.2f s = %.1f fps, %.2f Mtri/s", vbo ? "VBO" : "arrays",
           ni / 3, f, dt, dt > 0 ? f / dt : 0.0, dt > 0 ? (double)ni / 3 * f / dt / 1e6 : 0.0);
    free(v);
    free(ix);
}

void gpt_perf_tris_va(void)
{
    tris_run(0);
}

void gpt_perf_tris_vbo(void)
{
    tris_run(1);
}

/* ---- a DOOM-3-shaped frame ------------------------------------------------------------------------ */
typedef struct { GLfloat x, y, z; GLfloat s, t; GLfloat lx, ly, lz; } d3vtx;  /* pos, st, light vector */

void gpt_perf_doom3(void)
{
    enum { GC = 64, GR = 48 };
    static d3vtx wv[(GC + 1) * (GR + 1)];
    static GLuint wi[GC * GR * 6];
    static GLfloat sv[2000 * 3];
    static GLuint si[2000];
    static unsigned char tex[64 * 64 * 4];
    GLuint bufs[2] = { 0, 0 }, tdiff, tfall, cube = 0;
    int r, c, k, nwi = 0, nsv = 0, nsi = 0, f, light, two = 0, dot3 = 0, vbo = 0;
    double t0, dt;
    const char *vb;
    static const GLfloat FS[4] = { 1.0f / 640.0f, 0, 0, 0 }, FT[4] = { 0, 0, 0, 0.5f },
                         FQ[4] = { 0, 0, 0, 1.0f }, PS[4] = { 0.0016f, 0, 0, 0 },
                         PT[4] = { 0, 0.002f, 0, 0 }, PQ[4] = { 0, 0, 0, 1.0f };
    if (!gp_need_bits("stencil", gp.sbits, 1) || !gp_need_bits("depth", gp.dbits, 16))
        return;
    two = gp_has("GL_EXT_stencil_two_side") && gpgl.p_glActiveStencilFaceEXT &&
          (gp_has("GL_EXT_stencil_wrap") || gp_version_at_least(1, 4));
    dot3 = (gp_has("GL_ARB_texture_env_dot3") || gp_version_at_least(1, 3)) &&
           (gp_has("GL_ARB_texture_cube_map") || gp_has("GL_EXT_texture_cube_map") ||
            gp_version_at_least(1, 3)) && gp.tex_units >= 2 && gpgl.p_glActiveTextureARB &&
           gpgl.p_glClientActiveTextureARB;
    vbo = gp_has("GL_ARB_vertex_buffer_object") && gpgl.p_glGenBuffersARB != NULL;
    /* the world: a bumpy grid over the window */
    for (r = 0; r <= GR; r++)
        for (c = 0; c <= GC; c++) {
            d3vtx *v = &wv[r * (GC + 1) + c];
            v->x = (GLfloat)gp.w * c / GC;
            v->y = (GLfloat)gp.h * r / GR;
            v->z = (GLfloat)(0.5 + 0.02 * ((c * 7 + r * 3) % 5));
            v->s = (GLfloat)c / 4.0f;
            v->t = (GLfloat)r / 4.0f;
            v->lx = (GLfloat)(gp.w * 0.5 - v->x);
            v->ly = (GLfloat)(gp.h * 0.5 - v->y);
            v->lz = 200.0f;
        }
    for (r = 0; r < GR; r++)
        for (c = 0; c < GC; c++) {
            GLuint a = (GLuint)(r * (GC + 1) + c), b = a + 1, d = a + GC + 1, e = d + 1;
            wi[nwi++] = a; wi[nwi++] = b; wi[nwi++] = e;
            wi[nwi++] = a; wi[nwi++] = e; wi[nwi++] = d;
        }
    /* shadow volumes: quads in front of the world, half front-facing, half back */
    for (k = 0; k < 160 && nsv < 2000 * 3 - 12; k++) {
        GLfloat x0 = (GLfloat)((k * 37) % (gp.w - 60)), y0 = (GLfloat)((k * 53) % (gp.h - 60));
        GLfloat z = (GLfloat)(0.3 + 0.004 * (k % 50));
        GLfloat q[4][2] = { { x0, y0 }, { x0 + 50, y0 }, { x0 + 50, y0 + 40 }, { x0, y0 + 40 } };
        static const int fr[6] = { 0, 1, 2, 0, 2, 3 }, bk[6] = { 0, 2, 1, 0, 3, 2 };
        int base = nsv / 3, j;
        for (j = 0; j < 4; j++) {
            sv[nsv++] = q[j][0];
            sv[nsv++] = q[j][1];
            sv[nsv++] = z;
        }
        for (j = 0; j < 6; j++)
            si[nsi++] = (GLuint)(base + ((k & 1) ? bk[j] : fr[j]));
    }
    gp_frame(0, 0, 0, 0);
    gp_window_matrices();
    for (k = 0; k < 64 * 64; k++) {
        tex[k * 4 + 0] = (unsigned char)(100 + (k * 13) % 150);
        tex[k * 4 + 1] = (unsigned char)(80 + (k * 7) % 170);
        tex[k * 4 + 2] = (unsigned char)(60 + (k * 3) % 190);
        tex[k * 4 + 3] = (unsigned char)(255 - (k % 64) * 4);
    }
    tdiff = gp_tex2d(64, 64, tex, GL_LINEAR, GL_LINEAR, GL_REPEAT);
    tfall = gp_tex2d(64, 64, tex, GL_LINEAR, GL_LINEAR, gp_clamp());
    if (dot3) {
        static unsigned char face[32 * 32 * 4];
        int fc, i, j;
        glGenTextures(1, &cube);
        gp_track_tex(cube);
        glBindTexture(GL_TEXTURE_CUBE_MAP_ARB, cube);
        glTexParameteri(GL_TEXTURE_CUBE_MAP_ARB, GL_TEXTURE_MIN_FILTER, GL_LINEAR);
        glTexParameteri(GL_TEXTURE_CUBE_MAP_ARB, GL_TEXTURE_MAG_FILTER, GL_LINEAR);
        for (fc = 0; fc < 6; fc++) {
            for (j = 0; j < 32; j++)
                for (i = 0; i < 32; i++) {
                    gpm_normcube_texel(fc, 32, i, j, face + (j * 32 + i) * 4);
                    face[(j * 32 + i) * 4 + 3] = 255;
                }
            glTexImage2D(GL_TEXTURE_CUBE_MAP_POSITIVE_X_ARB + fc, 0, GL_RGBA8, 32, 32, 0, GL_RGBA,
                         GL_UNSIGNED_BYTE, face);
        }
        glBindTexture(GL_TEXTURE_CUBE_MAP_ARB, 0);
    }
    if (vbo) {
        glGenBuffersARB(2, bufs);
        gp_track_buf(bufs[0]);
        gp_track_buf(bufs[1]);
        glBindBufferARB(GL_ARRAY_BUFFER_ARB, bufs[0]);
        glBufferDataARB(GL_ARRAY_BUFFER_ARB, (GLsizeiptrARB)sizeof wv, wv, GL_STATIC_DRAW_ARB);
        glBindBufferARB(GL_ELEMENT_ARRAY_BUFFER_ARB, bufs[1]);
        glBufferDataARB(GL_ELEMENT_ARRAY_BUFFER_ARB, (GLsizeiptrARB)(sizeof(GLuint) * (size_t)nwi), wi,
                        GL_STATIC_DRAW_ARB);
        glBindBufferARB(GL_ARRAY_BUFFER_ARB, 0);
        glBindBufferARB(GL_ELEMENT_ARRAY_BUFFER_ARB, 0);
    }
    vb = vbo ? (const char *)0 : (const char *)wv;
#define WORLD_ARRAYS() do {                                                                        \
        if (vbo) {                                                                                 \
            glBindBufferARB(GL_ARRAY_BUFFER_ARB, bufs[0]);                                         \
            glBindBufferARB(GL_ELEMENT_ARRAY_BUFFER_ARB, bufs[1]);                                 \
        }                                                                                          \
        glEnableClientState(GL_VERTEX_ARRAY);                                                      \
        glVertexPointer(3, GL_FLOAT, sizeof(d3vtx), vb);                                           \
    } while (0)
#define WORLD_DRAW() glDrawElements(GL_TRIANGLES, nwi, GL_UNSIGNED_INT, vbo ? (const void *)0 : (const void *)wi)
    glFinish();
    t0 = gp_now();
    for (f = 0; f < gp.frames && gp_running(); f++) {
        glDepthMask(GL_TRUE);
        glStencilMask(~0u);
        glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT | GL_STENCIL_BUFFER_BIT);
        glEnable(GL_DEPTH_TEST);
        /* the depth pre-pass */
        glDepthFunc(GL_LESS);
        glColorMask(GL_FALSE, GL_FALSE, GL_FALSE, GL_FALSE);
        WORLD_ARRAYS();
        WORLD_DRAW();
        for (light = 0; light < 2; light++) {
            /* the shadow volumes, depth-fail */
            glClear(GL_STENCIL_BUFFER_BIT);
            if (vbo) {
                glBindBufferARB(GL_ARRAY_BUFFER_ARB, 0);
                glBindBufferARB(GL_ELEMENT_ARRAY_BUFFER_ARB, 0);
            }
            glEnableClientState(GL_VERTEX_ARRAY);
            glVertexPointer(3, GL_FLOAT, 0, sv);
            glDepthMask(GL_FALSE);
            glEnable(GL_STENCIL_TEST);
            glStencilFunc(GL_ALWAYS, 0, ~0u);
            if (two) {
                glEnable(GL_STENCIL_TEST_TWO_SIDE_EXT);
                glActiveStencilFaceEXT(GL_BACK);
                glStencilOp(GL_KEEP, GL_INCR_WRAP_EXT, GL_KEEP);
                glActiveStencilFaceEXT(GL_FRONT);
                glStencilOp(GL_KEEP, GL_DECR_WRAP_EXT, GL_KEEP);
                glDrawElements(GL_TRIANGLES, nsi, GL_UNSIGNED_INT, si);
                glDisable(GL_STENCIL_TEST_TWO_SIDE_EXT);
            } else {
                glEnable(GL_CULL_FACE);
                glCullFace(GL_FRONT);
                glStencilOp(GL_KEEP, GL_INCR, GL_KEEP);
                glDrawElements(GL_TRIANGLES, nsi, GL_UNSIGNED_INT, si);
                glCullFace(GL_BACK);
                glStencilOp(GL_KEEP, GL_DECR, GL_KEEP);
                glDrawElements(GL_TRIANGLES, nsi, GL_UNSIGNED_INT, si);
                glDisable(GL_CULL_FACE);
            }
            /* the interaction, lit where the stencil is 0 */
            glStencilFunc(GL_EQUAL, 0, ~0u);
            glStencilOp(GL_KEEP, GL_KEEP, GL_KEEP);
            glDepthFunc(GL_EQUAL);
            WORLD_ARRAYS();
            /* falloff -> alpha */
            glColorMask(GL_FALSE, GL_FALSE, GL_FALSE, GL_TRUE);
            glEnable(GL_TEXTURE_2D);
            glBindTexture(GL_TEXTURE_2D, tfall);
            glTexGeni(GL_S, GL_TEXTURE_GEN_MODE, GL_OBJECT_LINEAR);
            glTexGeni(GL_T, GL_TEXTURE_GEN_MODE, GL_OBJECT_LINEAR);
            glTexGeni(GL_Q, GL_TEXTURE_GEN_MODE, GL_OBJECT_LINEAR);
            glTexGenfv(GL_S, GL_OBJECT_PLANE, FS);
            glTexGenfv(GL_T, GL_OBJECT_PLANE, FT);
            glTexGenfv(GL_Q, GL_OBJECT_PLANE, FQ);
            glEnable(GL_TEXTURE_GEN_S);
            glEnable(GL_TEXTURE_GEN_T);
            glEnable(GL_TEXTURE_GEN_Q);
            WORLD_DRAW();
            glDisable(GL_TEXTURE_GEN_S);
            glDisable(GL_TEXTURE_GEN_T);
            glDisable(GL_TEXTURE_GEN_Q);
            glEnable(GL_BLEND);
            /* DOT3 -> alpha x DST_ALPHA */
            if (dot3) {
                glBlendFunc(GL_DST_ALPHA, GL_ZERO);
                glBindTexture(GL_TEXTURE_2D, tdiff);
                glClientActiveTextureARB(GL_TEXTURE0_ARB);
                glEnableClientState(GL_TEXTURE_COORD_ARRAY);
                glTexCoordPointer(2, GL_FLOAT, sizeof(d3vtx), vb + 12);
                glActiveTextureARB(GL_TEXTURE1_ARB);
                glClientActiveTextureARB(GL_TEXTURE1_ARB);
                glEnable(GL_TEXTURE_CUBE_MAP_ARB);
                glBindTexture(GL_TEXTURE_CUBE_MAP_ARB, cube);
                glEnableClientState(GL_TEXTURE_COORD_ARRAY);
                glTexCoordPointer(3, GL_FLOAT, sizeof(d3vtx), vb + 20);
                glTexEnvi(GL_TEXTURE_ENV, GL_TEXTURE_ENV_MODE, GL_COMBINE_ARB);
                glTexEnvi(GL_TEXTURE_ENV, GL_COMBINE_RGB_ARB, GL_DOT3_RGBA_ARB);
                glTexEnvi(GL_TEXTURE_ENV, GL_SOURCE0_RGB_ARB, GL_TEXTURE);
                glTexEnvi(GL_TEXTURE_ENV, GL_SOURCE1_RGB_ARB, GL_PREVIOUS_ARB);
                glTexEnvi(GL_TEXTURE_ENV, GL_OPERAND0_RGB_ARB, GL_SRC_COLOR);
                glTexEnvi(GL_TEXTURE_ENV, GL_OPERAND1_RGB_ARB, GL_SRC_COLOR);
                WORLD_DRAW();
                glTexEnvi(GL_TEXTURE_ENV, GL_TEXTURE_ENV_MODE, GL_MODULATE);
                glDisableClientState(GL_TEXTURE_COORD_ARRAY);
                glDisable(GL_TEXTURE_CUBE_MAP_ARB);
                glActiveTextureARB(GL_TEXTURE0_ARB);
                glClientActiveTextureARB(GL_TEXTURE0_ARB);
            }
            /* diffuse x projection x DST_ALPHA, added */
            glBlendFunc(GL_DST_ALPHA, GL_ONE);
            glColorMask(GL_TRUE, GL_TRUE, GL_TRUE, GL_FALSE);
            glBindTexture(GL_TEXTURE_2D, tdiff);
            if (gpgl.p_glClientActiveTextureARB)
                glClientActiveTextureARB(GL_TEXTURE0_ARB);
            glEnableClientState(GL_TEXTURE_COORD_ARRAY);
            glTexCoordPointer(2, GL_FLOAT, sizeof(d3vtx), vb + 12);
            if (gp.tex_units >= 2 && gpgl.p_glActiveTextureARB) {
                glActiveTextureARB(GL_TEXTURE1_ARB);
                glEnable(GL_TEXTURE_2D);
                glBindTexture(GL_TEXTURE_2D, tfall);
                glTexGenfv(GL_S, GL_OBJECT_PLANE, PS);
                glTexGenfv(GL_T, GL_OBJECT_PLANE, PT);
                glTexGenfv(GL_Q, GL_OBJECT_PLANE, PQ);
                glTexGeni(GL_S, GL_TEXTURE_GEN_MODE, GL_OBJECT_LINEAR);
                glTexGeni(GL_T, GL_TEXTURE_GEN_MODE, GL_OBJECT_LINEAR);
                glTexGeni(GL_Q, GL_TEXTURE_GEN_MODE, GL_OBJECT_LINEAR);
                glEnable(GL_TEXTURE_GEN_S);
                glEnable(GL_TEXTURE_GEN_T);
                glEnable(GL_TEXTURE_GEN_Q);
                WORLD_DRAW();
                glDisable(GL_TEXTURE_GEN_S);
                glDisable(GL_TEXTURE_GEN_T);
                glDisable(GL_TEXTURE_GEN_Q);
                glDisable(GL_TEXTURE_2D);
                glActiveTextureARB(GL_TEXTURE0_ARB);
            } else {
                WORLD_DRAW();
            }
            glDisableClientState(GL_TEXTURE_COORD_ARRAY);
            glDisable(GL_TEXTURE_2D);
            glDisable(GL_BLEND);
            glDisable(GL_STENCIL_TEST);
            glDepthFunc(GL_LESS);
        }
        glDisableClientState(GL_VERTEX_ARRAY);
        if (vbo) {
            glBindBufferARB(GL_ARRAY_BUFFER_ARB, 0);
            glBindBufferARB(GL_ELEMENT_ARRAY_BUFFER_ARB, 0);
        }
        glColorMask(GL_TRUE, GL_TRUE, GL_TRUE, GL_TRUE);
        glDepthMask(GL_TRUE);
        glDisable(GL_DEPTH_TEST);
        gp_show();
    }
#undef WORLD_ARRAYS
#undef WORLD_DRAW
    glFinish();
    dt = gp_now() - t0;
    gp_perf_frames_done(f, dt);
    gp_extra(",\"world_tris\":%d,\"volume_tris\":%d,\"two_sided\":%s,\"dot3\":%s,\"vbo\":%s", nwi / 3,
             nsi / 3, two ? "true" : "false", dot3 ? "true" : "false", vbo ? "true" : "false");
    gp_say("  perf_doom3: %d frames in %.2f s = %.1f fps (two-sided %d, DOT3 %d, VBO %d)", f, dt,
           dt > 0 ? f / dt : 0.0, two, dot3, vbo);
}
