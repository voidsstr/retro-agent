/*
 * glprobe_tests_draw.c - exactness of the ICD's glDrawElements paths.
 *
 * Why: our ICD (0.1.93) rebases a dense referenced index range and gathers a
 * sparse one into compact arrays (RETROGL_TNL_COMPACT) instead of Mesa 6.2's
 * per-index glArrayElement loopback for a glDrawElements whose largest index
 * is 3000 or more, and turns glPolygonOffset(0, units) into the chip's depth
 * bias (RETROGL_ZBIAS). DOOM 3's own captures drift from run to run, so they
 * cannot prove either path draws the SAME picture; these scenes can. Every
 * frame here is exact and analytic, and its CRC-32 is in the RESULT - run
 * glprobe twice (switch on, switch off) with glprobe_run.py --dump and
 * `glprobe_run.py --compare A.json B.json` says, pixel for pixel, whether the
 * card drew the same thing.
 *
 * The scenes: meshes of w x h pixel cells with w - h ODD (6 x 5, 4 x 3, 3 x 2,
 * 9 x 8), every corner on an integer pixel edge, so no pixel centre lies on a
 * cell edge or diagonal and every pixel has exactly ONE triangle
 * (glprobe_math.h gpm_tri_side); FLAT shading, so a pixel's colour is its
 * triangle's PROVOKING vertex colour (the last vertex; vertex k+2 of a strip
 * or fan) - and every vertex has its own colour, so an index fetched wrong
 * draws the wrong colour. Vertices nothing should reference are POISON - far
 * off the scene, magenta - so a stray index draws a sliver across it. Each
 * frame is checked whole against the CPU's picture, and the frames of one
 * scene drawn different ways (UBYTE / USHORT / UINT indices, client arrays /
 * VBOs / element buffers, DrawElements / DrawRangeElements) must also be
 * IDENTICAL to each other (CRC).
 */
#include "glprobe.h"

#define NV 20000
typedef struct {
    GLfloat x, y, z;
    GLubyte c[4];
    GLfloat s, t;
} dvtx;                         /* 24 bytes, DOOM 3's idDrawVert is interleaved the same way */

static dvtx g_v[NV];

#define MAXI 40000
static GLuint g_iu[MAXI];
static GLushort g_is[MAXI];
static GLubyte g_ib[MAXI];
static int g_ni;

typedef struct {
    GLenum prim;
    int first, count;
    GLuint lo, hi;
} dcall;

static dcall g_calls[96];
static int g_ncalls;

/* ---- vertices ------------------------------------------------------------------------------- */
static void vcolor(int i, GLubyte c[4])
{
    c[0] = (GLubyte)((i * 73 + 41) & 255);
    c[1] = (GLubyte)(((i * 151 + 17) & 0xef) | 0x10);   /* never near the black background */
    c[2] = (GLubyte)((i * 29 + 99) & 255);
    c[3] = 255;
}

static void poison_all(void)
{
    int i;
    for (i = 0; i < NV; i++) {
        g_v[i].x = -1500.0f;
        g_v[i].y = 2500.0f;
        g_v[i].z = 0.5f;
        g_v[i].c[0] = 255;
        g_v[i].c[1] = 0;
        g_v[i].c[2] = 255;
        g_v[i].c[3] = 255;
        g_v[i].s = g_v[i].t = 0.0f;
    }
}

/* a cols x rows grid of vertices at index `base`, cells cw x ch from (x0, y0);
 * vertex k of the grid gets colour cseed + k (cseed = base: every vertex of the
 * 20,000 its own colour; draw_big gives both copies of its mesh the same) */
static void put_grid(int base, int cols, int rows, int x0, int y0, int cw, int ch, int cseed)
{
    int r, c;
    for (r = 0; r < rows; r++)
        for (c = 0; c < cols; c++) {
            dvtx *v = &g_v[base + r * cols + c];
            v->x = (GLfloat)(x0 + c * cw);
            v->y = (GLfloat)(y0 + r * ch);
            v->z = 0.5f;
            vcolor(cseed + r * cols + c, v->c);
            v->s = (GLfloat)c / (GLfloat)(cols - 1);
            v->t = (GLfloat)r / (GLfloat)(rows - 1);
        }
}

/* ---- index lists and draw calls ----------------------------------------------------------------- */
static void idx_reset(void)
{
    g_ni = 0;
    g_ncalls = 0;
}

static void idx_push(GLuint i)
{
    if (g_ni < MAXI)
        g_iu[g_ni++] = i;
}

static void call_add(GLenum prim, int first)
{
    dcall *c;
    int k;
    if (g_ncalls >= (int)(sizeof g_calls / sizeof g_calls[0]) || g_ni <= first)
        return;
    c = &g_calls[g_ncalls++];
    c->prim = prim;
    c->first = first;
    c->count = g_ni - first;
    c->lo = c->hi = g_iu[first];
    for (k = first; k < g_ni; k++) {
        if (g_iu[k] < c->lo) c->lo = g_iu[k];
        if (g_iu[k] > c->hi) c->hi = g_iu[k];
    }
}

/* a grid's cells as TRIANGLES: (v00, v10, v11) and (v00, v11, v01), counter-
 * clockwise; only triangle k with k % every == 0 when every > 1 */
static void call_grid(int base, int cols, int rows, int every)
{
    int r, c, k = 0, first = g_ni;
    for (r = 0; r + 1 < rows; r++)
        for (c = 0; c + 1 < cols; c++) {
            GLuint v00 = (GLuint)(base + r * cols + c), v10 = v00 + 1, v01 = v00 + (GLuint)cols,
                   v11 = v01 + 1;
            if (every <= 1 || k % every == 0) {
                idx_push(v00); idx_push(v10); idx_push(v11);
            }
            k++;
            if (every <= 1 || k % every == 0) {
                idx_push(v00); idx_push(v11); idx_push(v01);
            }
            k++;
        }
    call_add(GL_TRIANGLES, first);
}

/* one TRIANGLE_STRIP per row pair: v(r,0), v(r+1,0), v(r,1), v(r+1,1), ... */
static void call_strips(int base, int cols, int rows)
{
    int r, c, first;
    for (r = 0; r + 1 < rows; r++) {
        first = g_ni;
        for (c = 0; c < cols; c++) {
            idx_push((GLuint)(base + r * cols + c));
            idx_push((GLuint)(base + (r + 1) * cols + c));
        }
        call_add(GL_TRIANGLE_STRIP, first);
    }
}

/* a TRIANGLE_FAN: the centre at `base`, the ring around the w x h rectangle at
 * (x0, y0) every `step` pixels, closed by repeating the ring's first index.
 * The centre sits on a quarter pixel: a spoke may still pass a pixel centre -
 * the CPU marks those ambiguous (gpm_tri_side -1), never checked. */
static int put_fan(int base, int x0, int y0, int w, int h, int step)
{
    int n = 0, k, first = g_ni;
    dvtx *c = &g_v[base];
    c->x = (GLfloat)(x0 + w * 0.5 + 0.25);
    c->y = (GLfloat)(y0 + h * 0.5 - 0.25);
    c->z = 0.5f;
    vcolor(base, c->c);
    /* the ring, counter-clockwise from (x0, y0) */
#define RING(px, py) do { dvtx *v = &g_v[base + 1 + n]; v->x = (GLfloat)(px); v->y = (GLfloat)(py); \
                          v->z = 0.5f; vcolor(base + 1 + n, v->c); n++; } while (0)
    for (k = 0; k < w; k += step) RING(x0 + k, y0);
    for (k = 0; k < h; k += step) RING(x0 + w, y0 + k);
    for (k = w; k > 0; k -= step) RING(x0 + k, y0 + h);
    for (k = h; k > 0; k -= step) RING(x0, y0 + k);
#undef RING
    idx_push((GLuint)base);
    for (k = 0; k < n; k++)
        idx_push((GLuint)(base + 1 + k));
    idx_push((GLuint)(base + 1));
    call_add(GL_TRIANGLE_FAN, first);
    return n + 1;
}

/* the same triangles as independent TRIANGLES, each in its primitive's own
 * vertex order (so the provoking vertex is the same): the cross-check */
static void calls_as_triangles(void)
{
    static GLuint src[MAXI];
    static dcall cs[96];
    int nc = g_ncalls, c, k, ntri, e[3], q, first, prim;
    memcpy(src, g_iu, sizeof(GLuint) * (size_t)g_ni);
    memcpy(cs, g_calls, sizeof(dcall) * (size_t)nc);
    idx_reset();
    first = 0;
    for (c = 0; c < nc; c++) {
        prim = cs[c].prim == GL_TRIANGLES ? GPM_TRIANGLES : cs[c].prim == GL_TRIANGLE_STRIP ? GPM_STRIP
                                                                                            : GPM_FAN;
        ntri = prim == GPM_TRIANGLES ? cs[c].count / 3 : cs[c].count - 2;
        for (k = 0; k < ntri; k++) {
            gpm_tri_elems(prim, k, e);
            for (q = 0; q < 3; q++)
                idx_push(src[cs[c].first + e[q]]);
        }
    }
    call_add(GL_TRIANGLES, first);
}

static void idx_narrow(void)
{
    int k;
    for (k = 0; k < g_ni; k++) {
        g_is[k] = (GLushort)g_iu[k];
        g_ib[k] = (GLubyte)g_iu[k];
    }
}

/* ---- the CPU's picture ------------------------------------------------------------------------- */
static unsigned char g_want[GP_BB * GP_BB][3];
static unsigned char g_st[GP_BB * GP_BB];     /* 0 background, 1 a triangle's, 2 ambiguous */

static void expect_clear(void)
{
    memset(g_st, 0, sizeof g_st);
}

static void expect_tri(const dvtx *a, const dvtx *b, const dvtx *c, const dvtx *prov)
{
    double A[2], B[2], C[2], minx, maxx, miny, maxy;
    int x, y, x0, x1, y0, y1, side;
    A[0] = a->x; A[1] = a->y;
    B[0] = b->x; B[1] = b->y;
    C[0] = c->x; C[1] = c->y;
    minx = A[0] < B[0] ? A[0] : B[0]; minx = C[0] < minx ? C[0] : minx;
    maxx = A[0] > B[0] ? A[0] : B[0]; maxx = C[0] > maxx ? C[0] : maxx;
    miny = A[1] < B[1] ? A[1] : B[1]; miny = C[1] < miny ? C[1] : miny;
    maxy = A[1] > B[1] ? A[1] : B[1]; maxy = C[1] > maxy ? C[1] : maxy;
    x0 = minx < 0 ? 0 : (int)floor(minx);
    y0 = miny < 0 ? 0 : (int)floor(miny);
    x1 = maxx > GP_BB - 1 ? GP_BB - 1 : (int)ceil(maxx);
    y1 = maxy > GP_BB - 1 ? GP_BB - 1 : (int)ceil(maxy);
    for (y = y0; y <= y1; y++)
        for (x = x0; x <= x1; x++) {
            side = gpm_tri_side(A, B, C, x + 0.5, y + 0.5);
            if (side == 1) {
                if (g_st[y * GP_BB + x] != 2) {
                    g_st[y * GP_BB + x] = 1;   /* a later triangle overwrites (no depth test) */
                    g_want[y * GP_BB + x][0] = prov->c[0];
                    g_want[y * GP_BB + x][1] = prov->c[1];
                    g_want[y * GP_BB + x][2] = prov->c[2];
                }
            } else if (side < 0) {
                g_st[y * GP_BB + x] = 2;
            }
        }
}

/* every call of the scene, its indices relative to vertex `voff` */
static void expect_calls(int voff)
{
    int c, k, ntri, e[3], prim;
    for (c = 0; c < g_ncalls; c++) {
        const dcall *d = &g_calls[c];
        prim = d->prim == GL_TRIANGLES ? GPM_TRIANGLES : d->prim == GL_TRIANGLE_STRIP ? GPM_STRIP : GPM_FAN;
        ntri = prim == GPM_TRIANGLES ? d->count / 3 : d->count - 2;
        for (k = 0; k < ntri; k++) {
            const dvtx *v[3];
            gpm_tri_elems(prim, k, e);
            v[0] = &g_v[voff + g_iu[d->first + e[0]]];
            v[1] = &g_v[voff + g_iu[d->first + e[1]]];
            v[2] = &g_v[voff + g_iu[d->first + e[2]]];
            expect_tri(v[0], v[1], v[2], &g_v[voff + g_iu[d->first + gpm_provoking(prim, k)]]);
        }
    }
}

/* the whole scene against the CPU's picture */
static int check_picture(const char *what)
{
    int x, y, amb = 0;
    for (y = 0; y < GP_BB; y++)
        for (x = 0; x < GP_BB; x++) {
            unsigned char s = g_st[y * GP_BB + x];
            if (s == 2) {
                amb++;
                continue;
            }
            if (s == 1)
                gp_check_rgb(what, x, y, g_want[y * GP_BB + x][0], g_want[y * GP_BB + x][1],
                             g_want[y * GP_BB + x][2]);
            else
                gp_check_rgb(what, x, y, 0, 0, 0);
        }
    return amb;
}

/* ---- the ways to draw a scene -------------------------------------------------------------------- */
typedef struct {
    GLenum type;                /* GL_UNSIGNED_BYTE / SHORT / INT */
    int vbo;                    /* the vertices from an ARRAY_BUFFER */
    int ebo;                    /* the indices from an ELEMENT_ARRAY_BUFFER */
    int range;                  /* glDrawRangeElements */
    const char *label;
} variant;

static GLuint g_vbo, g_ebo[3];
static int g_have_vbo, g_have_range;
static char g_parts[256];

static int type_slot(GLenum t)
{
    return t == GL_UNSIGNED_BYTE ? 0 : t == GL_UNSIGNED_SHORT ? 1 : 2;
}

static int type_size(GLenum t)
{
    return t == GL_UNSIGNED_BYTE ? 1 : t == GL_UNSIGNED_SHORT ? 2 : 4;
}

static const void *type_data(GLenum t)
{
    return t == GL_UNSIGNED_BYTE ? (const void *)g_ib : t == GL_UNSIGNED_SHORT ? (const void *)g_is
                                                                                : (const void *)g_iu;
}

/* what this run can draw: VBOs (ARB_vertex_buffer_object) and
 * glDrawRangeElements (GL 1.2, EXT_draw_range_elements); either absent drops
 * those variants and says so in "parts_skipped" - never a failure */
static void draw_caps(void)
{
    g_parts[0] = 0;
    g_have_vbo = gp_has("GL_ARB_vertex_buffer_object") && gpgl.p_glGenBuffersARB &&
                 gpgl.p_glBindBufferARB && gpgl.p_glBufferDataARB && gpgl.p_glDeleteBuffersARB;
    if (gp_has("GL_ARB_vertex_buffer_object") && !g_have_vbo)
        gp_need_fn(NULL, "glGenBuffersARB/glBindBufferARB/glBufferDataARB/glDeleteBuffersARB");
    g_have_range = (gp_version_at_least(1, 2) || gp_has("GL_EXT_draw_range_elements")) &&
                   gpgl.p_glDrawRangeElements != NULL;
    if (!g_have_vbo)
        strcat(g_parts, "VBO variants: ARB_vertex_buffer_object not exposed; ");
    if (!g_have_range)
        strcat(g_parts, "DrawRangeElements variants: GL 1.2 / EXT_draw_range_elements not exposed; ");
    g_vbo = g_ebo[0] = g_ebo[1] = g_ebo[2] = 0;
}

static void vbo_upload(void)
{
    if (!g_have_vbo)
        return;
    if (!g_vbo) {
        glGenBuffersARB(1, &g_vbo);
        gp_track_buf(g_vbo);
    }
    glBindBufferARB(GL_ARRAY_BUFFER_ARB, g_vbo);
    glBufferDataARB(GL_ARRAY_BUFFER_ARB, (GLsizeiptrARB)sizeof g_v, g_v, GL_STATIC_DRAW_ARB);
    glBindBufferARB(GL_ARRAY_BUFFER_ARB, 0);
}

/* the scene's index list into an element buffer of type t */
static void ebo_upload(GLenum t)
{
    int s = type_slot(t);
    if (!g_have_vbo)
        return;
    if (!g_ebo[s]) {
        glGenBuffersARB(1, &g_ebo[s]);
        gp_track_buf(g_ebo[s]);
    }
    glBindBufferARB(GL_ELEMENT_ARRAY_BUFFER_ARB, g_ebo[s]);
    glBufferDataARB(GL_ELEMENT_ARRAY_BUFFER_ARB, (GLsizeiptrARB)(g_ni * type_size(t)), type_data(t),
                    GL_STATIC_DRAW_ARB);
    glBindBufferARB(GL_ELEMENT_ARRAY_BUFFER_ARB, 0);
}

static int variant_ok(const variant *v, GLuint maxidx)
{
    if ((v->vbo || v->ebo) && !g_have_vbo)
        return 0;
    if (v->range && !g_have_range)
        return 0;
    if (v->type == GL_UNSIGNED_BYTE && maxidx > 255)
        return 0;
    if (v->type == GL_UNSIGNED_SHORT && maxidx > 65535)
        return 0;
    return 1;
}

/* the vertex arrays: positions and colours (and, with tex, texcoords on unit
 * 0), from the client array or the VBO, starting at vertex voff */
static void arrays_on(int vbo, int voff, int colours, int tex)
{
    const char *base = vbo ? (const char *)0 : (const char *)g_v;
    if (vbo)
        glBindBufferARB(GL_ARRAY_BUFFER_ARB, g_vbo);
    base += (size_t)voff * sizeof(dvtx);
    glEnableClientState(GL_VERTEX_ARRAY);
    glVertexPointer(3, GL_FLOAT, sizeof(dvtx), base);
    if (colours) {
        glEnableClientState(GL_COLOR_ARRAY);
        glColorPointer(4, GL_UNSIGNED_BYTE, sizeof(dvtx), base + 12);
    } else {
        glDisableClientState(GL_COLOR_ARRAY);
    }
    if (tex) {
        glEnableClientState(GL_TEXTURE_COORD_ARRAY);
        glTexCoordPointer(2, GL_FLOAT, sizeof(dvtx), base + 16);
    } else {
        glDisableClientState(GL_TEXTURE_COORD_ARRAY);
    }
}

static void arrays_off(void)
{
    glDisableClientState(GL_VERTEX_ARRAY);
    glDisableClientState(GL_COLOR_ARRAY);
    glDisableClientState(GL_TEXTURE_COORD_ARRAY);
    if (g_have_vbo) {
        glBindBufferARB(GL_ARRAY_BUFFER_ARB, 0);
        glBindBufferARB(GL_ELEMENT_ARRAY_BUFFER_ARB, 0);
    }
}

/* calls [c0, c1) of the scene, the indices as v says */
static void draw_calls(const variant *v, int c0, int c1)
{
    int c, sz = type_size(v->type);
    if (v->ebo)
        glBindBufferARB(GL_ELEMENT_ARRAY_BUFFER_ARB, g_ebo[type_slot(v->type)]);
    for (c = c0; c < c1; c++) {
        const dcall *d = &g_calls[c];
        const void *p = v->ebo ? (const void *)(size_t)(d->first * sz)
                               : (const void *)((const char *)type_data(v->type) + d->first * sz);
        if (v->range)
            glDrawRangeElements(d->prim, d->lo, d->hi, d->count, v->type, p);
        else
            glDrawElements(d->prim, d->count, v->type, p);
    }
    if (v->ebo)
        glBindBufferARB(GL_ELEMENT_ARRAY_BUFFER_ARB, 0);
}

static GLuint scene_max(void)
{
    GLuint m = 0;
    int c;
    for (c = 0; c < g_ncalls; c++)
        if (g_calls[c].hi > m)
            m = g_calls[c].hi;
    return m;
}

/* the scene drawn every way in `vs` (that this ICD and its index type
 * allow), each frame checked against the CPU's picture and against the first
 * frame's CRC. *crc0 in/out: 0 = this call's first frame sets it. */
static int frames_of(const char *scene, const variant *vs, int nv, int voff, unsigned *crc0)
{
    int k, drawn = 0, amb = 0;
    GLuint maxi = scene_max();
    char what[160], detail[96];
    idx_narrow();
    expect_clear();
    expect_calls(voff);
    for (k = 0; k < nv && gp_running(); k++) {
        const variant *v = &vs[k];
        if (!variant_ok(v, maxi))
            continue;
        if (v->ebo)
            ebo_upload(v->type);
        gp_frame(0, 0, 0, 1);
        glShadeModel(GL_FLAT);
        arrays_on(v->vbo, voff, 1, 0);
        draw_calls(v, 0, g_ncalls);
        arrays_off();
        gp_label("%s-%s", scene, v->label);
        gp_grab();
        _snprintf(what, sizeof what - 1, "%s, %s: each pixel its triangle's provoking vertex colour",
                  scene, v->label);
        what[sizeof what - 1] = 0;
        amb = check_picture(what);
        if (!*crc0) {
            *crc0 = gp_last_crc();
        } else {
            _snprintf(what, sizeof what - 1, "%s, %s: the same frame as the first way (CRC)", scene,
                      v->label);
            what[sizeof what - 1] = 0;
            _snprintf(detail, sizeof detail - 1, "%08x against %08x", gp_last_crc(), *crc0);
            detail[sizeof detail - 1] = 0;
            gp_check_true(what, gp_last_crc() == *crc0, detail);
        }
        drawn++;
        gp_show();
    }
    if (amb)
        gp_extra(",\"%s_ambiguous_px\":%d", scene, amb);
    return drawn;
}

static void parts_note(void)
{
    if (g_parts[0])
        gp_extra(",\"parts_skipped\":\"%s\"", g_parts);
}

#define V(t, vbo, ebo, range, label) { t, vbo, ebo, range, label }

/* ---- (a) dense from index 0, (c) every 7th triangle - all three index types ----------------------- */
void gpt_draw_index_types(void)
{
    static const variant vs[] = {
        V(GL_UNSIGNED_BYTE, 0, 0, 0, "ubyte-client"), V(GL_UNSIGNED_SHORT, 0, 0, 0, "ushort-client"),
        V(GL_UNSIGNED_INT, 0, 0, 0, "uint-client"), V(GL_UNSIGNED_BYTE, 1, 0, 0, "ubyte-vbo"),
        V(GL_UNSIGNED_SHORT, 1, 0, 0, "ushort-vbo"), V(GL_UNSIGNED_INT, 1, 0, 0, "uint-vbo"),
        V(GL_UNSIGNED_SHORT, 1, 1, 0, "ushort-vbo-ebo"), V(GL_UNSIGNED_INT, 1, 1, 0, "uint-vbo-ebo"),
        V(GL_UNSIGNED_SHORT, 0, 0, 1, "ushort-client-range") };
    unsigned crc0 = 0;
    gp_tol(0, 0);
    draw_caps();
    poison_all();
    /* (a) 11 x 11 vertices at 0..120, 6 x 5 cells: 60 x 50 px */
    put_grid(0, 11, 11, 8, 8, 6, 5, 0);
    /* (c) 15 x 9 vertices at 121..255, 4 x 3 cells, every 7th triangle */
    put_grid(121, 15, 9, 90, 8, 4, 3, 121);
    vbo_upload();
    idx_reset();
    call_grid(0, 11, 11, 1);
    call_grid(121, 15, 9, 7);
    frames_of("dense0-sparse7", vs, (int)(sizeof vs / sizeof vs[0]), 0, &crc0);
    parts_note();
}

/* ---- (b) indices 5000-5099 of the 20,000, (c) every 7th triangle of a mesh at 10000+ ------------------ */
void gpt_draw_far(void)
{
    static const variant vs[] = {
        V(GL_UNSIGNED_SHORT, 0, 0, 0, "ushort-client"), V(GL_UNSIGNED_INT, 0, 0, 0, "uint-client"),
        V(GL_UNSIGNED_SHORT, 1, 0, 0, "ushort-vbo"), V(GL_UNSIGNED_INT, 1, 0, 0, "uint-vbo"),
        V(GL_UNSIGNED_INT, 1, 1, 0, "uint-vbo-ebo"), V(GL_UNSIGNED_SHORT, 0, 0, 1, "ushort-client-range"),
        V(GL_UNSIGNED_INT, 1, 0, 1, "uint-vbo-range") };
    static const variant vb[] = { V(GL_UNSIGNED_BYTE, 0, 0, 0, "ubyte-client-ptr5000"),
                                  V(GL_UNSIGNED_BYTE, 1, 0, 0, "ubyte-vbo-ptr5000") };
    unsigned crc0 = 0, crcb = 0;
    gp_tol(0, 0);
    draw_caps();
    poison_all();
    /* (b) a 10 x 10 grid at 5000..5099, 6 x 5 cells: 54 x 45 px */
    put_grid(5000, 10, 10, 8, 110, 6, 5, 5000);
    /* (c) an 80 x 40 mesh at 10000..13199, 3 x 2 cells (237 x 78 px), every 7th triangle */
    put_grid(10000, 80, 40, 8, 170, 3, 2, 10000);
    vbo_upload();
    idx_reset();
    call_grid(5000, 10, 10, 1);
    call_grid(10000, 80, 40, 7);
    frames_of("far5000-sparse10000", vs, (int)(sizeof vs / sizeof vs[0]), 0, &crc0);
    /* UBYTE cannot name 5000: the same grid through a vertex pointer AT 5000 */
    if (gp_running()) {
        idx_reset();
        call_grid(0, 10, 10, 1);
        frames_of("ptr5000", vb, 2, 5000, &crcb);
    }
    parts_note();
}

/* ---- (d) 3200 unique vertices in one call, at index 0 and at 15000 -------------------------------- */
void gpt_draw_big(void)
{
    static const variant vs[] = {
        V(GL_UNSIGNED_SHORT, 0, 0, 0, "ushort-client"), V(GL_UNSIGNED_INT, 0, 0, 0, "uint-client"),
        V(GL_UNSIGNED_SHORT, 1, 0, 0, "ushort-vbo"), V(GL_UNSIGNED_INT, 1, 1, 0, "uint-vbo-ebo"),
        V(GL_UNSIGNED_INT, 0, 0, 1, "uint-client-range") };
    unsigned crc0 = 0;
    gp_tol(0, 0);
    draw_caps();
    poison_all();
    /* 64 x 50 = 3200 vertices, 4 x 3 cells: 252 x 147 px - at 0..3199 and again
     * at 15000..18199, the same picture both times */
    put_grid(0, 64, 50, 2, 54, 4, 3, 0);
    put_grid(15000, 64, 50, 2, 54, 4, 3, 0);
    vbo_upload();
    idx_reset();
    call_grid(0, 64, 50, 1);
    frames_of("big0", vs, (int)(sizeof vs / sizeof vs[0]), 0, &crc0);
    if (gp_running()) {
        idx_reset();
        call_grid(15000, 64, 50, 1);
        frames_of("big15000", vs, (int)(sizeof vs / sizeof vs[0]), 0, &crc0);
    }
    gp_extra(",\"vertices_per_call\":3200");
    parts_note();
}

/* ---- (f) strips and fans, every index type, and the same triangles as TRIANGLES -------------------- */
void gpt_draw_strip_fan(void)
{
    static const variant vs[] = {
        V(GL_UNSIGNED_BYTE, 0, 0, 0, "ubyte-client"), V(GL_UNSIGNED_SHORT, 0, 0, 0, "ushort-client"),
        V(GL_UNSIGNED_INT, 0, 0, 0, "uint-client"), V(GL_UNSIGNED_SHORT, 1, 0, 0, "ushort-vbo"),
        V(GL_UNSIGNED_INT, 1, 1, 0, "uint-vbo-ebo"), V(GL_UNSIGNED_BYTE, 1, 1, 0, "ubyte-vbo-ebo") };
    static const variant vt[] = { V(GL_UNSIGNED_INT, 0, 0, 0, "as-triangles-uint-client") };
    unsigned crc0 = 0;
    gp_tol(0, 0);
    draw_caps();
    poison_all();
    /* strips: 12 x 9 vertices at 0..107, 6 x 5 cells (66 x 40 px), one strip a row */
    put_grid(0, 12, 9, 8, 8, 6, 5, 0);
    idx_reset();
    call_strips(0, 12, 9);
    /* fans: two at 120 and 160, around 60 x 50 and 70 x 40 rectangles */
    put_fan(120, 100, 8, 60, 50, 10);
    put_fan(160, 170, 70, 70, 40, 10);
    /* and a TRIANGLES grid beside them: 7 x 7 at 200..248, 6 x 5 */
    put_grid(200, 7, 7, 20, 120, 6, 5, 200);
    call_grid(200, 7, 7, 1);
    vbo_upload();
    frames_of("strip-fan", vs, (int)(sizeof vs / sizeof vs[0]), 0, &crc0);
    /* the cross-check: the very same triangles as one GL_TRIANGLES list */
    if (gp_running()) {
        calls_as_triangles();
        frames_of("strip-fan", vt, 1, 0, &crc0);
    }
    parts_note();
}

/* ---- (g) DOOM 3's multipass: depth pre-pass, then three passes at DepthFunc EQUAL -------------------
 * The mesh: 26 x 21 vertices at 7000..7545 (9 x 8 cells, 225 x 160 px), a BUMPY
 * depth (every vertex its own z), so the passes are equal only if every draw
 * interpolates exactly the depth the pre-pass wrote. Pre-pass: depth only, one
 * draw. Then, at EQUAL with depth writes off and ONE/ONE blending, three passes
 * each drawn as THREE calls (thirds of the index list - a light's subset, as
 * DOOM 3 draws them):
 *   1  red from a 4 x 4 texture through texgen OBJECT_LINEAR (64 px a texel);
 *   2  green 48 from the colour array (every vertex 0,48,0);
 *   3  blue 96, a constant colour.
 * Every mesh pixel must end (tex, 48, 96), every other pixel black; and the
 * depth buffer must be the same, bit for bit, however the arrays came. */
static const unsigned char MP_TEX[16] = { 40, 120, 80, 160, 200, 60, 140, 100,
                                          90, 170, 30, 210, 150, 110, 190, 70 };

static void mp_mesh(int base)
{
    int r, c;
    put_grid(base, 26, 21, 16, 48, 9, 8, base);
    for (r = 0; r < 21; r++)
        for (c = 0; c < 26; c++) {
            dvtx *v = &g_v[base + r * 26 + c];
            v->z = (GLfloat)(0.25 + 0.4 * c / 25.0 + 0.15 * r / 20.0 + 0.03 * ((c * 7 + r * 13) % 5) / 4.0);
            v->c[0] = 0;
            v->c[1] = 48;
            v->c[2] = 0;
            v->c[3] = 255;
        }
}

void gpt_draw_multipass(void)
{
    static const variant vs[] = {
        V(GL_UNSIGNED_SHORT, 1, 0, 0, "ushort-vbo"), V(GL_UNSIGNED_INT, 1, 0, 0, "uint-vbo"),
        V(GL_UNSIGNED_INT, 1, 1, 0, "uint-vbo-ebo"), V(GL_UNSIGNED_SHORT, 0, 0, 0, "ushort-client"),
        V(GL_UNSIGNED_INT, 0, 0, 1, "uint-client-range") };
    static const GLfloat S[4] = { 1.0f / 256.0f, 0, 0, 0 }, T[4] = { 0, 1.0f / 256.0f, 0, 0 };
    unsigned char tex[16 * 4];
    unsigned crc0 = 0, dcrc0 = 0;
    int k, x, y, n3;
    char what[160], detail[96];
    GLuint maxi;
    if (!gp_need_bits("depth", gp.dbits, 16))
        return;
    gp_tol(1, 1);
    draw_caps();
    poison_all();
    mp_mesh(7000);
    vbo_upload();
    idx_reset();
    call_grid(7000, 26, 21, 1);
    /* the passes' three calls: thirds of the same list (each a whole number of triangles) */
    n3 = (g_calls[0].count / 3 / 3) * 3;
    {
        int total = g_calls[0].count;
        g_ncalls = 1;
        g_calls[1] = g_calls[0];
        g_calls[1].count = n3;
        g_calls[2] = g_calls[0];
        g_calls[2].first = n3;
        g_calls[2].count = n3;
        g_calls[3] = g_calls[0];
        g_calls[3].first = 2 * n3;
        g_calls[3].count = total - 2 * n3;
        g_ncalls = 4;
        for (k = 1; k < 4; k++) {
            int e;
            g_calls[k].lo = g_calls[k].hi = g_iu[g_calls[k].first];
            for (e = g_calls[k].first; e < g_calls[k].first + g_calls[k].count; e++) {
                if (g_iu[e] < g_calls[k].lo) g_calls[k].lo = g_iu[e];
                if (g_iu[e] > g_calls[k].hi) g_calls[k].hi = g_iu[e];
            }
        }
    }
    idx_narrow();
    maxi = scene_max();
    for (k = 0; k < 16; k++) {
        tex[k * 4 + 0] = MP_TEX[k];
        tex[k * 4 + 1] = tex[k * 4 + 2] = 0;
        tex[k * 4 + 3] = 255;
    }
    for (k = 0; k < (int)(sizeof vs / sizeof vs[0]) && gp_running(); k++) {
        const variant *v = &vs[k];
        if (!variant_ok(v, maxi))
            continue;
        if (v->ebo)
            ebo_upload(v->type);
        gp_frame(0, 0, 0, 1);
        glEnable(GL_DEPTH_TEST);
        /* the pre-pass: depth only, LESS, one draw */
        glDepthFunc(GL_LESS);
        glColorMask(GL_FALSE, GL_FALSE, GL_FALSE, GL_FALSE);
        arrays_on(v->vbo, 0, 0, 0);
        draw_calls(v, 0, 1);
        /* the passes: EQUAL, no depth writes, ONE/ONE */
        glColorMask(GL_TRUE, GL_TRUE, GL_TRUE, GL_TRUE);
        glDepthMask(GL_FALSE);
        glDepthFunc(GL_EQUAL);
        glEnable(GL_BLEND);
        glBlendFunc(GL_ONE, GL_ONE);
        /* 1: texgen red */
        glEnable(GL_TEXTURE_2D);
        gp_tex2d(4, 4, tex, GL_NEAREST, GL_NEAREST, GL_REPEAT);
        glTexEnvi(GL_TEXTURE_ENV, GL_TEXTURE_ENV_MODE, GL_REPLACE);
        glTexGeni(GL_S, GL_TEXTURE_GEN_MODE, GL_OBJECT_LINEAR);
        glTexGeni(GL_T, GL_TEXTURE_GEN_MODE, GL_OBJECT_LINEAR);
        glTexGenfv(GL_S, GL_OBJECT_PLANE, S);
        glTexGenfv(GL_T, GL_OBJECT_PLANE, T);
        glEnable(GL_TEXTURE_GEN_S);
        glEnable(GL_TEXTURE_GEN_T);
        draw_calls(v, 1, 4);
        glDisable(GL_TEXTURE_GEN_S);
        glDisable(GL_TEXTURE_GEN_T);
        glDisable(GL_TEXTURE_2D);
        /* 2: the colour array's green */
        arrays_on(v->vbo, 0, 1, 0);
        draw_calls(v, 1, 4);
        /* 3: constant blue */
        arrays_on(v->vbo, 0, 0, 0);
        glColor4ub(0, 0, 96, 255);
        draw_calls(v, 1, 4);
        arrays_off();
        glDisable(GL_BLEND);
        glDepthMask(GL_TRUE);
        glDisable(GL_DEPTH_TEST);
        gp_label("multipass-%s", v->label);
        gp_grab();
        for (y = 0; y < GP_BB; y++)
            for (x = 0; x < GP_BB; x++) {
                int in = x >= 16 && x < 16 + 225 && y >= 48 && y < 48 + 160;
                if (in) {
                    if ((x & 63) == 0 || (x & 63) == 63 || (y & 63) == 0 || (y & 63) == 63)
                        continue;       /* a texgen texel's edge */
                    gp_check_rgb("every pre-pass pixel got all three EQUAL passes: (tex, 48, 96)", x, y,
                                 MP_TEX[(y / 64) * 4 + x / 64], 48, 96);
                } else {
                    gp_check_rgb("outside the mesh: untouched", x, y, 0, 0, 0);
                }
            }
        if (gp_grab_depth()) {
            /* the depth the pre-pass wrote, untouched by the EQUAL passes: the same
             * bits whichever way the arrays came */
            if (!dcrc0) {
                dcrc0 = gp_last_depth_crc();
            } else {
                _snprintf(detail, sizeof detail - 1, "%08x against %08x", gp_last_depth_crc(), dcrc0);
                detail[sizeof detail - 1] = 0;
                _snprintf(what, sizeof what - 1, "multipass, %s: the same depth buffer as the first "
                          "way (CRC)", v->label);
                what[sizeof what - 1] = 0;
                gp_check_true(what, gp_last_depth_crc() == dcrc0, detail);
            }
        }
        if (!crc0) {
            crc0 = gp_last_crc();
        } else {
            _snprintf(what, sizeof what - 1, "multipass, %s: the same frame as the first way (CRC)",
                      v->label);
            what[sizeof what - 1] = 0;
            _snprintf(detail, sizeof detail - 1, "%08x against %08x", gp_last_crc(), crc0);
            detail[sizeof detail - 1] = 0;
            gp_check_true(what, gp_last_crc() == crc0, detail);
        }
        gp_show();
    }
    parts_note();
}

/* ---- (h) polygon offset decals: glPolygonOffset(0, units) on the very same triangles --------------
 * Base cells (blue) drawn LESS with depth writes, then a decal (green) on the
 * SAME two triangles - the same vertices, so the same interpolated depth -
 * with glPolygonOffset(0, units) and depth writes off. GL 1.2 section 3.5.5:
 * the offset is units x r, r the smallest resolvable depth difference, so +-1
 * unit decides a coplanar test: LESS wins with -1 and loses with 0 and +1;
 * LEQUAL wins with 0 and loses with +1. DOOM 3's decals use -600 (r_offsetUnits):
 * it must win over its base and still LOSE to an occluder 0.04 nearer (2,600
 * steps of a 16-bit buffer). Flat bases at z 0.5, sloped ones 0.3 -> 0.7 (the
 * offset is still units x r: the factor is 0). */
typedef struct {
    float units;
    GLenum func;
    int win;
    int occluder;               /* the left half covered by a nearer occluder (red) */
    const char *what;
} decal_case;

static const decal_case DC[8] = {
    { -1.0f, GL_LESS, 1, 0, "units -1, LESS: the decal wins" },
    { 1.0f, GL_LESS, 0, 0, "units +1, LESS: the base stays" },
    { 0.0f, GL_LESS, 0, 0, "units 0, LESS: the base stays" },
    { 0.0f, GL_LEQUAL, 1, 0, "units 0, LEQUAL: the decal wins" },
    { 1.0f, GL_LEQUAL, 0, 0, "units +1, LEQUAL: the base stays" },
    { -600.0f, GL_LESS, 1, 0, "units -600 (DOOM 3), LESS: the decal wins" },
    { 600.0f, GL_LEQUAL, 0, 0, "units +600, LEQUAL: the base stays" },
    { -600.0f, GL_LESS, 1, 1, "units -600 under a nearer occluder: the occluder stays" } };

static void decal_cell(int base, int k, int sloped, float dz)
{
    float x0 = (float)(4 + 31 * k), x1 = x0 + 28, y0 = sloped ? 8.0f : 136.0f, y1 = y0 + 112;
    float z0 = sloped ? 0.3f : 0.5f, z1 = sloped ? 0.7f : 0.5f;
    dvtx *v = &g_v[base];
    v[0].x = x0; v[0].y = y0; v[0].z = z0 + dz;
    v[1].x = x1; v[1].y = y0; v[1].z = z1 + dz;
    v[2].x = x1; v[2].y = y1; v[2].z = z1 + dz;
    v[3].x = x0; v[3].y = y1; v[3].z = z0 + dz;
}

void gpt_draw_decal(void)
{
    static const variant vs[] = { V(GL_UNSIGNED_SHORT, 0, 0, 0, "ushort-client"),
                                  V(GL_UNSIGNED_INT, 1, 0, 0, "uint-vbo") };
    unsigned crc0 = 0;
    int k, s, x, y, vk, base, occl_base;
    char what[160], detail[96];
    if (!gp_need_bits("depth", gp.dbits, 16))
        return;
    gp_tol(0, 0);
    draw_caps();
    poison_all();
    /* per cell (8 cases x flat/sloped): 4 base/decal vertices at 9000 + 8 (k + 8 s),
     * and 4 occluder vertices (the left half, 0.04 nearer) at +4 */
    for (s = 0; s < 2; s++)
        for (k = 0; k < 8; k++) {
            base = 9000 + 8 * (k + 8 * s);
            decal_cell(base, k, s, 0.0f);
            occl_base = base + 4;
            decal_cell(occl_base, k, s, -0.04f);
            g_v[occl_base + 1].x = g_v[occl_base + 2].x = g_v[occl_base].x + 14;
            if (s) {                    /* the occluder keeps the base's slope over its half */
                g_v[occl_base + 1].z = g_v[occl_base + 2].z = (GLfloat)(0.3 + 0.4 * 14.0 / 28.0 - 0.04);
            }
        }
    vbo_upload();
    for (vk = 0; vk < 2 && gp_running(); vk++) {
        const variant *v = &vs[vk];
        GLushort qs[6];
        GLuint qi[6];
        if (!variant_ok(v, 65535))
            continue;
        gp_frame(0, 0, 0, 1);
        glShadeModel(GL_FLAT);
        glEnable(GL_DEPTH_TEST);
        arrays_on(v->vbo, 0, 0, 0);
        for (s = 0; s < 2; s++)
            for (k = 0; k < 8; k++) {
                int i;
                base = 9000 + 8 * (k + 8 * s);
                for (i = 0; i < 6; i++) {
                    static const int q[6] = { 0, 1, 2, 0, 2, 3 };
                    qi[i] = (GLuint)(base + q[i]);
                    qs[i] = (GLushort)qi[i];
                }
                /* the base */
                glDepthFunc(GL_LESS);
                glDepthMask(GL_TRUE);
                glColor4ub(0, 0, 200, 255);
                if (v->type == GL_UNSIGNED_INT)
                    glDrawElements(GL_TRIANGLES, 6, GL_UNSIGNED_INT, qi);
                else
                    glDrawElements(GL_TRIANGLES, 6, GL_UNSIGNED_SHORT, qs);
                /* the occluder */
                if (DC[k].occluder) {
                    GLuint oi[6];
                    GLushort os[6];
                    for (i = 0; i < 6; i++) {
                        oi[i] = qi[i] + 4;
                        os[i] = (GLushort)oi[i];
                    }
                    glColor4ub(200, 0, 0, 255);
                    if (v->type == GL_UNSIGNED_INT)
                        glDrawElements(GL_TRIANGLES, 6, GL_UNSIGNED_INT, oi);
                    else
                        glDrawElements(GL_TRIANGLES, 6, GL_UNSIGNED_SHORT, os);
                }
                /* the decal on the same triangles */
                glDepthMask(GL_FALSE);
                glDepthFunc(DC[k].func);
                glEnable(GL_POLYGON_OFFSET_FILL);
                glPolygonOffset(0.0f, DC[k].units);
                glColor4ub(0, 220, 0, 255);
                if (v->type == GL_UNSIGNED_INT)
                    glDrawElements(GL_TRIANGLES, 6, GL_UNSIGNED_INT, qi);
                else
                    glDrawElements(GL_TRIANGLES, 6, GL_UNSIGNED_SHORT, qs);
                glDisable(GL_POLYGON_OFFSET_FILL);
                glPolygonOffset(0.0f, 0.0f);
            }
        arrays_off();
        glDepthMask(GL_TRUE);
        glDisable(GL_DEPTH_TEST);
        gp_label("decal-%s", v->label);
        gp_grab();
        for (s = 0; s < 2; s++)
            for (k = 0; k < 8; k++) {
                int x0 = 4 + 31 * k, y0 = s ? 8 : 136;
                for (y = y0 + 1; y < y0 + 111; y++)
                    for (x = x0 + 1; x < x0 + 27; x++) {
                        int occluded = DC[k].occluder && x < x0 + 14;
                        if (DC[k].occluder && (x == x0 + 13 || x == x0 + 14))
                            continue;   /* the occluder's own edge */
                        _snprintf(what, sizeof what - 1, "%s (%s base)", DC[k].what,
                                  s ? "sloped" : "flat");
                        what[sizeof what - 1] = 0;
                        if (occluded)
                            gp_check_rgb(what, x, y, 200, 0, 0);
                        else if (DC[k].win)
                            gp_check_rgb(what, x, y, 0, 220, 0);
                        else
                            gp_check_rgb(what, x, y, 0, 0, 200);
                    }
            }
        if (!crc0) {
            crc0 = gp_last_crc();
        } else {
            _snprintf(detail, sizeof detail - 1, "%08x against %08x", gp_last_crc(), crc0);
            detail[sizeof detail - 1] = 0;
            gp_check_true("decals, the VBO way: the same frame as the client way (CRC)",
                          gp_last_crc() == crc0, detail);
        }
        gp_show();
    }
    parts_note();
}
