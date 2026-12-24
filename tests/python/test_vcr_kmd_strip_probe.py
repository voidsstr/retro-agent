"""vcr-kmd G49 parts A and B, the d3dprobe side (design
evidence/d3dplan_1112/designs/G49.md section 6, 2026-12-24, clean-room lane;
NOT YET RUN on the 86Box bed or on silicon).

Diag\\D3DFastSetup bit 2 sends a strip or a fan as n + 2 vertices where the
proven path sends every triangle as three. d3dprobe's explicit tests draw each
mesh twice in one frame - copy A through the primitive under test, copy B
128 px to the right as the same triangles in a TRIANGLELIST in Direct3D's own
order - and compare the halves pixel for pixel. This file proves, on the host
and from the TRUE source of tools/d3dprobe.c, that the comparison can only
pass for the right picture and can fail for a wrong one:

  - the meshes: every vertex on the setup unit's 1/16 grid, inside copy A's
    half, no two at one y (the setup unit sorts by y), every triangle one
    facing and wide enough to judge, no colour that can read as the clear;
  - Direct3D's order and facing (ab_tri, ab_area, ab_culled) and the plane
    colour a centroid is checked against (ab_plane);
  - the strip's occluder: every strip pixel under it loses the Z test by a
    margin no rounding reaches, and no checked centroid is under it;
  - the textured strips stay under the S/W guard's 256 (the guard never
    trips), strip_bigst goes past it early and stays inside the iterator;
  - cull_prims: 40 triangles, 15 culled by D3DCULL_CW and 25 by D3DCULL_CCW,
    every centroid inside its own triangle and outside all the others;
  - ilist_ab (part B, Diag\\D3DFastSetup bit 3): the 49-triangle indexed list
    tiles its 6x4 grid (two triangles a quad, one degenerate), one row per
    pattern as section 6 lists them; the planner the driver runs
    (vcr_3dstrip.h) continues it as pinned, with culling on and off, so the
    A/B really draws continued triangles; the y-tie grid is the same list
    with every grid row on one y; ab_crc is zlib's CRC-32;
  - ab_count / ab_pass on synthetic frames in R5G6B5, X1R5G5B5 and X8R8G8B8:
    a pixel drawn in one copy only, a pixel 2 LSB apart and more than 1 %% of
    pixels at 1 LSB each fail; an empty frame fails;
  - perf --prim: 64 primitives of 300 triangles of about 1 px^2 inside the
    back buffer, the list the strip's own triangles, under the guard;
  - the tests are explicit (the default list is the one it was), `prims`
    runs every one but strip_bigst, d3dprobe.exe refuses a --prim it cannot
    mean before any device, and d3dprobe_run.py passes and refuses the same;
  - d3dprobe.c still builds with the Makefile's own mingw line, warning-free.
"""
import argparse
import asyncio
import re
import struct
import zlib
import shutil
import socket
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
KMD = REPO / "voodoo-cleanroom" / "vcr-kmd"
sys.path.insert(0, str(KMD / "tools"))

import d3dprobe_run  # noqa: E402  (imports the client; nothing here connects anywhere)


@pytest.fixture(autouse=True)
def _nothing_connects(monkeypatch):
    """a socket opened from these tests is recorded and FAILS the test"""
    tried = []

    def refuse(what):
        def boom(*a, **k):
            tried.append(what)
            raise OSError(f"network blocked in the G49 probe tests ({what})")
        return boom

    async def aboom(*a, **k):
        tried.append("open_connection")
        raise OSError("network blocked in the G49 probe tests (open_connection)")
    monkeypatch.setattr(socket.socket, "connect", refuse("connect"))
    monkeypatch.setattr(socket.socket, "connect_ex", refuse("connect_ex"))
    monkeypatch.setattr(socket, "create_connection", refuse("create_connection"))
    monkeypatch.setattr(asyncio, "open_connection", aboom)
    yield
    assert not tried, f"a test tried to reach the network: {tried}"


def _read(rel):
    return (KMD / rel).read_text(encoding="latin-1")


def _code(src):
    src = re.sub(r"/\*.*?\*/", "", src, flags=re.S)
    return re.sub(r"//[^\n]*", "", src)


def _fn(src, sig):
    m = re.search(r"^" + re.escape(sig), src, re.M)
    assert m, f"no definition starting with {sig!r}"
    return src[m.start():src.index("\n}\n", m.start()) + 3]


def _between(src, start, end):
    """src from the line starting `start` up to (not including) `end`"""
    m = re.search(r"^" + re.escape(start), src, re.M)
    assert m, f"no line starting with {start!r}"
    return src[m.start():src.index(end, m.start())]


PROBE = _read("tools/d3dprobe.c")
RUN = _read("tools/d3dprobe_run.py")

AB_TESTS = ["strip_ab", "strip_ab_tex", "strip_ab_tex2", "fan_ab", "istrip_ab", "ifan_ab",
            "cull_prims", "ilist_ab", "clipfan", "prim_mix"]
ALL_TESTS = AB_TESTS + ["strip_bigst"]
DEFAULT = ("clear,flat,gouraud,gouraudb,tex,modulate,blend,ztest,bigtex,present,fogtable,"
           "fogvertex,tex2mod,tex2add")


# ---- the pure part, compiled on the host from the TRUE source ----------------------------

HARNESS = r'''
/* tools/d3dprobe.c's G49 A/B helpers and its perf --prim scene, TRUE source */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>
#include "vcr_3dstrip.h"
typedef unsigned int DWORD;
typedef unsigned short WORD;
typedef enum { D3DPT_TRIANGLELIST = 4, D3DPT_TRIANGLESTRIP = 5, D3DPT_TRIANGLEFAN = 6 } D3DPRIMITIVETYPE;
typedef enum { D3DFMT_X8R8G8B8 = 22, D3DFMT_R5G6B5 = 23, D3DFMT_X1R5G5B5 = 24,
               D3DFMT_A1R5G5B5 = 25 } D3DFORMAT;
#define D3DCULL_NONE 1
#define D3DCULL_CW 2
#define D3DCULL_CCW 3
/*@BB@*/
/*@VT2@*/
static D3DFORMAT g_fmt = D3DFMT_R5G6B5;
/*@READBACK@*/
/*@PX@*/
/*@AB@*/
/*@PRIM@*/

static int fails;
#define CHECK(c, ...) do { if (!(c)) { fails++; printf("FAIL line %d: ", __LINE__); \
                                       printf(__VA_ARGS__); printf("\n"); } } while (0)

static int grid16(float f) { return f * 16.0f == floorf(f * 16.0f); }

/* how far (x, y) is inside triangle (a, b, c), in pixels: its nearest
 * edge's signed distance, positive inside, whichever the winding */
static double edge_in(const VT2 *a, const VT2 *b, const VT2 *c, double x, double y)
{
    const VT2 *p[3] = { a, b, c };
    double s = ab_area(a, b, c) > 0 ? 1.0 : -1.0, best = 1e9;
    int i;
    for (i = 0; i < 3; i++) {
        const VT2 *u = p[i], *v = p[(i + 1) % 3];
        double ex = v->x - u->x, ey = v->y - u->y, len = sqrt(ex * ex + ey * ey);
        double d = s * (ex * (y - u->y) - ey * (x - u->x)) / len;
        if (d < best)
            best = d;
    }
    return best;
}

static double tri_in(const ab_mesh *m, int t, double x, double y)
{
    int k[3];
    ab_tri(m, t, k);
    return edge_in(&m->v[k[0]], &m->v[k[1]], &m->v[k[2]], x, y);
}

static double tri_area(const ab_mesh *m, int t)
{
    int k[3];
    ab_tri(m, t, k);
    return ab_area(&m->v[k[0]], &m->v[k[1]], &m->v[k[2]]);
}

/* some channel at least d apart */
static int far_from(DWORD a, DWORD b, int d)
{
    int s;
    for (s = 0; s < 24; s += 8)
        if (abs((int)(a >> s & 255) - (int)(b >> s & 255)) >= d)
            return 1;
    return 0;
}

/* a mesh as section 6 needs it: sizes, the grid, copy A's half, unique y
 * (but with `ties`), colours that cannot read as the clear, triangles one
 * facing and judgeable - but the one at `degen` (-1: none), which must repeat
 * an index and cover nothing */
static void mesh_ok2(const char *name, const ab_mesh *m, int nv, int nt, int facing, int ties,
                     int degen)
{
    int i, j, t, k[3];
    double a;
    CHECK(m->nv == nv && m->nt == nt, "%s: %d vertices %d triangles, want %d %d", name, m->nv,
          m->nt, nv, nt);
    CHECK(m->nv <= AB_MAXV && m->nt <= AB_MAXT, "%s: past AB_MAXV / AB_MAXT", name);
    for (i = 0; i < m->nv; i++) {
        const VT2 *v = &m->v[i];
        CHECK(grid16(v->x) && grid16(v->y), "%s v%d (%g,%g) off the 1/16 grid", name, i, v->x,
              v->y);
        CHECK(v->x >= 0 && v->x <= AB_DX - 1 && v->y >= 0 && v->y <= BB - 1,
              "%s v%d (%g,%g) outside copy A's half", name, i, v->x, v->y);
        CHECK((v->c >> 16 & 255) < 248, "%s v%d R %u: the clear's R5 31", name, i, v->c >> 16 & 255);
        for (j = 0; j < i && !ties; j++)
            CHECK(m->v[j].y != v->y, "%s v%d and v%d share y %g", name, j, i, v->y);
    }
    for (t = 0; t < m->nt; t++) {
        ab_tri(m, t, k);
        for (i = 0; i < 3; i++)
            CHECK(k[i] >= 0 && k[i] < m->nv, "%s tri %d index %d", name, t, k[i]);
        if (t == degen) {
            CHECK((k[0] == k[1] || k[1] == k[2] || k[0] == k[2]) && tri_area(m, t) == 0.0,
                  "%s tri %d: not degenerate", name, t);
            continue;
        }
        CHECK(k[0] != k[1] && k[1] != k[2] && k[0] != k[2], "%s tri %d repeats an index", name, t);
        a = tri_area(m, t);
        CHECK(fabs(a) >= 40.0, "%s tri %d: twice the area %g, too thin to judge", name, t, a);
        if (facing)
            CHECK(facing > 0 ? a > 0 : a < 0, "%s tri %d: area %g, want facing %d", name, t, a,
                  facing);
    }
}

static void mesh_ok(const char *name, const ab_mesh *m, int nv, int nt, int facing)
{
    mesh_ok2(name, m, nv, nt, facing, 0, -1);
}

/* the indices two triangles of a mesh share */
static int shared(const ab_mesh *m, int t, int u)
{
    int a[3], b[3], i, j, n = 0;
    ab_tri(m, t, a);
    ab_tri(m, u, b);
    for (i = 0; i < 3; i++)
        for (j = 0; j < 3; j++)
            n += a[i] == b[j];
    return n;
}

/* the y sort of the setup unit (86Box's voodoo_setup.c; the native test
 * pins it on all 13 orderings): three slots by sVy ascending, a tie the
 * higher slot first - its (A, B, C) as vertex ids */
static void ysort_ids(const ab_mesh *m, const int slot[3], int abc[3])
{
    int i, j, t, o[3] = { 2, 1, 0 };
    for (i = 1; i < 3; i++)
        for (j = i; j > 0 && m->v[slot[o[j]]].y + 0.5f < m->v[slot[o[j - 1]]].y + 0.5f; j--) {
            t = o[j];
            o[j] = o[j - 1];
            o[j - 1] = t;
        }
    for (i = 0; i < 3; i++)
        abc[i] = slot[o[i]];
}

static unsigned ykey(const ab_mesh *m, int v)       /* the sVy word: y + the 0.5 bias */
{
    float f = m->v[v].y + 0.5f;
    unsigned u;
    memcpy(&u, &f, sizeof u);
    return u;
}

/* what the driver's autostrip (strip_b, one DP2 command, no guard trip)
 * makes of a list: S or C per triangle, and the sSetupMode writes - the
 * planner it runs, vcr_3dstrip.h, as it is, given the sVy keys as strip_b
 * gives them (keyed) or none (the census's shadow, and part B before the
 * review). And a model of the setup unit's physical slots under it: the
 * triangles a continuation would set up from another (A, B, C) than the
 * START of the three-vertex stream (sorts), and of those how many from
 * another vertex A - another start value (sort_a) */
static void plan(const ab_mesh *m, unsigned cull, int keyed, char *pat, int *modes, int *sorts,
                 int *sort_a)
{
    vcr_strip s;
    vcr_strip_step o;
    int t, k, slot[3] = { -1, -1, -1 }, age[3] = { 0, 0, 0 }, nage = 0, got[3], ref[3], tv[3];
    unsigned y[3];
    vcr_strip_open(&s);
    *modes = *sorts = *sort_a = 0;
    for (t = 0; t < m->nt; t++) {
        for (k = 0; k < 3; k++) {
            tv[k] = m->li[3 * t + k];
            y[k] = ykey(m, tv[k]);
        }
        vcr_strip_tri(&s, tv[0], tv[1], tv[2], cull, keyed ? y : NULL, &o);
        pat[t] = o.kind == VCR_ST_CONT ? 'C' : 'S';
        *modes += (int)o.set_mode;
        if (o.kind == VCR_ST_START) {           /* slots 0 1 2, ages 0 1 2 */
            for (k = 0; k < 3; k++) {
                slot[k] = (int)o.v[k];
                age[k] = nage++;
            }
        } else {                                /* over the oldest, or (a fan) the median age */
            int lo = 0, mid = -1, w;
            for (k = 1; k < 3; k++)
                if (age[k] < age[lo])
                    lo = k;
            for (k = 0; k < 3; k++)
                if (k != lo && (mid < 0 || age[k] < age[mid]))
                    mid = k;
            w = o.fan ? mid : lo;
            slot[w] = (int)o.v[0];
            age[w] = nage++;
        }
        ysort_ids(m, slot, got);
        ysort_ids(m, tv, ref);
        if (memcmp(got, ref, sizeof got)) {
            (*sorts)++;
            *sort_a += got[0] != ref[0];
        }
    }
    *modes += (int)vcr_strip_close(&s);
    pat[t] = 0;
}

/* a checked centroid: well inside its own triangle, outside every other,
 * not under the occluder, a colour no clear pixel passes at tol 24 */
static void centroid_ok(const char *name, const ab_mesh *m, int tri, int occ)
{
    int k[3], x, y, t;
    DWORD c;
    ab_tri(m, tri, k);
    ab_centroid_px(m, tri, &x, &y);
    CHECK(tri_in(m, tri, x, y) >= 2.0, "%s tri %d centroid (%d,%d) %.2f px inside", name, tri, x,
          y, tri_in(m, tri, x, y));
    for (t = 0; t < m->nt; t++)
        if (t != tri && tri_area(m, t) != 0.0)       /* a degenerate one covers nothing */
            CHECK(tri_in(m, t, x, y) <= -1.0, "%s tri %d centroid (%d,%d) in tri %d", name, tri,
                  x, y, t);
    if (occ)
        CHECK(!(x >= AB_OCC_X0 - 1 && x <= AB_OCC_X1 && y >= AB_OCC_Y0 - 1 && y <= AB_OCC_Y1),
              "%s tri %d centroid (%d,%d) under the occluder", name, tri, x, y);
    c = ab_plane(&m->v[k[0]], &m->v[k[1]], &m->v[k[2]], x, y);
    CHECK(far_from(c, AB_CLEAR, 40), "%s tri %d centroid colour %06x near the clear", name, tri, c);
    printf("CENTROID %s %d %d,%d %06x\n", name, tri, x, y, c);
}

/* the largest |S/W| or |T/W| at a vertex: the HAL's scale, VcrDd3dTexScale
 * (the wider side spans 256; every texture here is square), over `stages` */
static double sw_max(const VT2 *v, int stages)
{
    double c[4], m = 0, s;
    int i;
    c[0] = v->u0; c[1] = v->v0; c[2] = v->u1; c[3] = v->v1;
    for (i = 0; i < 2 * stages; i++) {
        s = fabs(c[i]) * 256.0 * v->rhw;
        if (s > m)
            m = s;
    }
    return m;
}

/* native channels -> the 0x00RRGGBB readback() stores, through expand() */
static int g_maxc[3];
static DWORD nat(D3DFORMAT f, int r, int g, int b)
{
    unsigned char p[4];
    WORD w;
    DWORD d;
    if (f == D3DFMT_R5G6B5) {
        w = (WORD)(r << 11 | g << 5 | b);
        memcpy(p, &w, 2);
    } else if (f == D3DFMT_X1R5G5B5) {
        w = (WORD)(r << 10 | g << 5 | b);
        memcpy(p, &w, 2);
    } else {
        d = (DWORD)(r << 16 | g << 8 | b);
        memcpy(p, &d, 4);
    }
    return expand(f, p);
}

static void fmt_set(D3DFORMAT f)
{
    g_fmt = f;
    g_maxc[0] = g_maxc[2] = f == D3DFMT_X8R8G8B8 ? 255 : 31;
    g_maxc[1] = f == D3DFMT_X8R8G8B8 ? 255 : f == D3DFMT_R5G6B5 ? 63 : 31;
}

static DWORD clear_px(void) { return nat(g_fmt, g_maxc[0], 0, g_maxc[2]); }

/* a frame: all clear, a 40 x 30 block of colours at (20, 50) in copy A and
 * the same in copy B; the green channel never 0, so no block pixel is clear */
static void frame_same(void)
{
    int x, y, i;
    for (i = 0; i < BB * BB; i++)
        g_px[i] = clear_px();
    for (y = 50; y < 80; y++)
        for (x = 20; x < 60; x++) {
            DWORD c = nat(g_fmt, (x * 3) % (g_maxc[0] + 1), 1 + (y * 5) % (g_maxc[1] - 2),
                          (x + y) % (g_maxc[2] + 1));
            g_px[y * BB + x] = c;
            g_px[y * BB + x + AB_DX] = c;
        }
    g_rw = g_rh = BB;
}

/* copy B's pixel (x, y) with its green moved by d native LSBs */
static void nudge_b(int x, int y, int d)
{
    int ch[3];
    ab_native(g_px[y * BB + x + AB_DX], ch);
    g_px[y * BB + x + AB_DX] = nat(g_fmt, ch[0], ch[1] + d, ch[2]);
}

static void ab_cases(D3DFORMAT f, const char *name)
{
    ab_res r;
    int i, ch[3], x, y;
    fmt_set(f);
    /* one LSB of ab_lsb is one native LSB: the round trip through expand() */
    for (i = 0; i <= g_maxc[0]; i += 3) {
        ab_native(nat(f, i, g_maxc[1] - i % (g_maxc[1] + 1), g_maxc[2] - i), ch);
        CHECK(ch[0] == i && ch[1] == g_maxc[1] - i % (g_maxc[1] + 1) && ch[2] == g_maxc[2] - i,
              "%s: native %d,%d,%d", name, ch[0], ch[1], ch[2]);
    }
    CHECK(clear_px() == AB_CLEAR, "%s: the clear reads back %06x", name, clear_px());
    frame_same();
    ab_count(&r);
    printf("AB %s same %d %d %d %d\n", name, r.covered, r.cov_mis, r.over, r.one_lsb);
    CHECK(ab_pass(&r) && r.covered == 1200 && !r.cov_mis && !r.over && !r.one_lsb && r.fx < 0,
          "%s: the same frame", name);
    for (i = 0; i < BB * BB; i++)
        g_px[i] = clear_px();
    ab_count(&r);
    CHECK(!ab_pass(&r) && r.covered == 0, "%s: an empty frame passed", name);
    frame_same();
    g_px[60 * BB + 25 + AB_DX] = clear_px();                    /* missing in B */
    ab_count(&r);
    CHECK(!ab_pass(&r) && r.cov_mis == 1 && r.fx == 25 && r.fy == 60, "%s: missing in B", name);
    frame_same();
    g_px[10 * BB + 100 + AB_DX] = nat(f, 1, 1, 1);              /* drawn in B only */
    ab_count(&r);
    CHECK(!ab_pass(&r) && r.cov_mis == 1 && r.covered == 1200 && r.fx == 100 && r.fy == 10,
          "%s: drawn in B only", name);
    frame_same();
    g_px[10 * BB + 100] = nat(f, 1, 1, 1);                      /* drawn in A only */
    ab_count(&r);
    CHECK(!ab_pass(&r) && r.cov_mis == 1, "%s: drawn in A only", name);
    frame_same();
    nudge_b(30, 55, 2);                                         /* 2 LSB apart */
    ab_count(&r);
    CHECK(!ab_pass(&r) && r.over == 1 && r.fx == 30 && r.fy == 55, "%s: 2 LSB apart", name);
    frame_same();
    for (i = 0; i < 12; i++)                                    /* 1 %: 12 of 1200 at 1 LSB */
        nudge_b(20 + i, 50 + i, (i & 1) ? 1 : -1);
    ab_count(&r);
    CHECK(ab_pass(&r) && r.one_lsb == 12, "%s: 12 of 1200 at 1 LSB", name);
    nudge_b(40, 70, 1);                                         /* 13: past 1 % */
    ab_count(&r);
    CHECK(!ab_pass(&r) && r.one_lsb == 13 && r.over == 0 && r.cov_mis == 0,
          "%s: 13 of 1200 at 1 LSB passed", name);
    /* a window read back short: only the columns both copies have are compared */
    frame_same();
    g_rw = 170;
    ab_count(&r);
    CHECK(r.covered == 30 * (170 - AB_DX - 20), "%s: short window covered %d", name, r.covered);
    (void)x;
    (void)y;
}

int main(void)
{
    ab_mesh m, c[CULL_MESHES], mx[MIX_MESHES], fake, yt;
    char pat[AB_MAXT + 1];
    int st, ix, i, j, t, k[3], x, y, n, first_big, occ_n, kept[4], facing[CULL_MESHES][2];
    double sw, sw_tex = 0, sw_tex2 = 0, sw_big = 0, occ_z = 9, l[3], z;
    VT2 cv[3], out[PRIM_TRIS * 3], strip[PRIM_TRIS + 2];
    WORD p[AB_MAXV];
    static const int sizes[5][2] = { { 256, 256 }, { 320, 240 }, { 640, 480 }, { 800, 600 },
                                     { 1024, 768 } };
    (void)g_readvia;
    (void)g_prim;

    /* D3D's order: a strip's odd triangle (t+1, t, t+2), a fan's (0, t+1, t+2) */
    fake.prim = D3DPT_TRIANGLESTRIP;
    ab_tri(&fake, 0, k); CHECK(k[0] == 0 && k[1] == 1 && k[2] == 2, "strip tri 0");
    ab_tri(&fake, 1, k); CHECK(k[0] == 2 && k[1] == 1 && k[2] == 3, "strip tri 1");
    ab_tri(&fake, 6, k); CHECK(k[0] == 6 && k[1] == 7 && k[2] == 8, "strip tri 6");
    ab_tri(&fake, 7, k); CHECK(k[0] == 8 && k[1] == 7 && k[2] == 9, "strip tri 7");
    fake.prim = D3DPT_TRIANGLEFAN;
    ab_tri(&fake, 4, k); CHECK(k[0] == 0 && k[1] == 5 && k[2] == 6, "fan tri 4");
    /* the facing: above 0 is clockwise on the screen (y down) */
    ab_vtx(&cv[0], 0, 0, 0.5f, 0xffff0000);
    ab_vtx(&cv[1], 10, 0, 0.5f, 0xff00ff00);
    ab_vtx(&cv[2], 0, 10, 0.5f, 0xff0000ff);
    CHECK(ab_area(&cv[0], &cv[1], &cv[2]) == 100.0, "area");
    CHECK(ab_culled(D3DCULL_CW, 1) && !ab_culled(D3DCULL_CW, -1) && ab_culled(D3DCULL_CCW, -1) &&
          !ab_culled(D3DCULL_CCW, 1) && !ab_culled(D3DCULL_NONE, 1) &&
          !ab_culled(D3DCULL_NONE, -1), "ab_culled");
    /* the plane: the vertex colours at the vertices, the mean between them */
    CHECK(ab_plane(&cv[0], &cv[1], &cv[2], 0, 0) == 0xff0000 &&
          ab_plane(&cv[0], &cv[1], &cv[2], 10, 0) == 0x00ff00 &&
          ab_plane(&cv[0], &cv[1], &cv[2], 0, 10) == 0x0000ff &&
          ab_plane(&cv[0], &cv[1], &cv[2], 5, 0) == 0x808000 &&
          ab_plane(&cv[1], &cv[0], &cv[2], 5, 5) == 0x008080, "ab_plane");
    CHECK(ab_snap(1.03f) == 1.0f && ab_snap(1.04f) == 1.0625f && ab_snap(-0.97f) == -1.0f &&
          ab_snap(-0.95f) == -0.9375f,
          "ab_snap");

    /* the A/B meshes */
    CHECK(ab_mesh_of("strip_ab", &m, &st, &ix) && st == 0 && !ix, "strip_ab");
    mesh_ok("strip_ab", &m, 26, 24, -1);
    for (i = 1; i < m.nv; i++)
        CHECK(m.v[i].z > m.v[i - 1].z, "strip Z rises along it");
    centroid_ok("strip_ab", &m, 0, 1);
    centroid_ok("strip_ab", &m, 1, 1);
    centroid_ok("strip_ab", &m, 11, 1);
    centroid_ok("strip_ab", &m, 23, 1);
    /* the occluder: in copy A's half, over strip pixels, every one of them
     * deeper than the occluder's 0.5 by far more than a D16 LSB */
    CHECK(AB_OCC_X1 < AB_DX && AB_OCC_Y1 < BB, "the occluder in copy A's half");
    occ_n = 0;
    for (y = AB_OCC_Y0 - 1; y <= AB_OCC_Y1; y++)
        for (x = AB_OCC_X0 - 1; x <= AB_OCC_X1; x++)
            for (t = 0; t < m.nt; t++) {
                if (tri_in(&m, t, x, y) < -1.0)
                    continue;
                ab_tri(&m, t, k);
                ab_bary(&m.v[k[0]], &m.v[k[1]], &m.v[k[2]], x, y, l);
                z = l[0] * m.v[k[0]].z + l[1] * m.v[k[1]].z + l[2] * m.v[k[2]].z;
                occ_n++;
                if (z < occ_z)
                    occ_z = z;
            }
    printf("OCC %d %.4f\n", occ_n, occ_z);
    CHECK(occ_n > 500 && occ_z > 0.53, "the occluder: %d pixels, min Z %.4f", occ_n, occ_z);
    for (i = 0; i < m.nv; i++)
        CHECK(m.v[i].z < 0.95f, "strip Z under the clear's 1.0");

    CHECK(ab_mesh_of("fan_ab", &m, &st, &ix) && st == 0 && !ix, "fan_ab");
    mesh_ok("fan_ab", &m, 18, 16, 1);
    for (i = 0; i < 16; i += 5)
        centroid_ok("fan_ab", &m, i, 0);
    CHECK(ab_mesh_of("istrip_ab", &m, &st, &ix) && st == 0 && ix && m.prim == D3DPT_TRIANGLESTRIP,
          "istrip_ab");
    CHECK(ab_mesh_of("ifan_ab", &m, &st, &ix) && st == 0 && ix && m.prim == D3DPT_TRIANGLEFAN,
          "ifan_ab");
    CHECK(!ab_mesh_of("ilist_ab", &m, &st, &ix) && !ab_mesh_of("prims", &m, &st, &ix),
          "a name with no mesh");
    /* the indexed copies' shuffle: a permutation, far from the identity */
    for (n = 12; n <= 26; n += 7) {
        int seen[AB_MAXV] = { 0 }, moved = 0;
        ab_perm(p, n);
        for (i = 0; i < n; i++) {
            CHECK(p[i] < n && !seen[p[i]], "ab_perm(%d) repeats %u", n, p[i]);
            if (p[i] < n)
                seen[p[i]] = 1;
            moved += p[i] != i;
        }
        CHECK(moved >= n / 2, "ab_perm(%d) moves %d", n, moved);
    }

    /* the textured strips: under the guard's 256; strip_bigst past it early */
    CHECK(ab_mesh_of("strip_ab_tex", &m, &st, &ix) && st == 1, "strip_ab_tex");
    mesh_ok("strip_ab_tex", &m, 26, 24, -1);
    for (i = 0; i < m.nv; i++)
        if ((sw = sw_max(&m.v[i], 1)) > sw_tex)
            sw_tex = sw;
    CHECK(ab_mesh_of("strip_ab_tex2", &m, &st, &ix) && st == 2, "strip_ab_tex2");
    for (i = 0; i < m.nv; i++)
        if ((sw = sw_max(&m.v[i], 2)) > sw_tex2)
            sw_tex2 = sw;
    CHECK(ab_mesh_of("strip_bigst", &m, &st, &ix) && st == 2 && !ix, "strip_bigst");
    mesh_ok("strip_bigst", &m, 26, 24, -1);
    first_big = -1;
    for (i = 0; i < m.nv; i++) {
        sw = sw_max(&m.v[i], 2);
        if (sw > sw_big)
            sw_big = sw;
        if (sw > 256.0 && first_big < 0)
            first_big = i;
    }
    printf("SW %.2f %.2f %.2f %d\n", sw_tex, sw_tex2, sw_big, first_big);
    CHECK(sw_tex < 240 && sw_tex2 < 240, "the textured strips trip the guard");
    CHECK(sw_big > 1024 && sw_big <= 4096 && first_big >= 3 && first_big <= 8,
          "strip_bigst: %.1f, first past 256 at %d", sw_big, first_big);

    /* cull_prims */
    cull_meshes(c);
    mesh_ok("cull strip ccw", &c[0], 8, 6, -1);
    mesh_ok("cull strip cw", &c[1], 8, 6, 1);
    mesh_ok("cull fan cw", &c[2], 10, 8, 1);
    mesh_ok("cull fan ccw", &c[3], 10, 8, -1);
    mesh_ok("cull list", &c[4], 12, 12, 0);
    for (i = 0; i < 4; i++)
        kept[i] = 0;
    for (i = 0; i < CULL_MESHES; i++) {
        facing[i][0] = facing[i][1] = 0;
        for (t = 0; t < c[i].nt; t++) {
            double a = tri_area(&c[i], t);
            facing[i][a > 0]++;
            kept[D3DCULL_NONE] += !ab_culled(D3DCULL_NONE, a);
            kept[D3DCULL_CW] += !ab_culled(D3DCULL_CW, a);
            kept[D3DCULL_CCW] += !ab_culled(D3DCULL_CCW, a);
            ab_centroid_px(&c[i], t, &x, &y);
            CHECK(tri_in(&c[i], t, x, y) >= 2.0, "cull mesh %d tri %d centroid %.2f inside", i, t,
                  tri_in(&c[i], t, x, y));
            for (j = 0; j < CULL_MESHES; j++) {
                int t2;
                for (t2 = 0; t2 < c[j].nt; t2++)
                    if (j != i || t2 != t)
                        CHECK(tri_in(&c[j], t2, x, y) <= -1.0,
                              "cull mesh %d tri %d centroid in mesh %d tri %d", i, t, j, t2);
            }
            CHECK(far_from(c[i].v[0].c & 0xffffff, AB_CLEAR, 40), "cull colour near the clear");
        }
        for (j = 1; j < c[i].nv; j++)
            CHECK(c[i].v[j].c == c[i].v[0].c, "cull mesh %d: one colour", i);
    }
    printf("CULL %d %d %d\n", kept[D3DCULL_NONE], kept[D3DCULL_CW], kept[D3DCULL_CCW]);
    printf("FACING");
    for (i = 0; i < CULL_MESHES; i++)
        printf(" %d/%d", facing[i][0], facing[i][1]);
    printf("\n");
    for (i = 0; i < CULL_MESHES; i++)
        for (j = 0; j < i; j++)
            CHECK(c[i].v[0].c != c[j].v[0].c, "cull meshes %d and %d one colour", i, j);

    /* prim_mix: a fan, a list, a strip, a fan, a list - and nothing overlaps */
    mix_meshes(mx);
    CHECK(mx[0].prim == D3DPT_TRIANGLEFAN && mx[1].prim == D3DPT_TRIANGLELIST &&
          mx[2].prim == D3DPT_TRIANGLESTRIP && mx[3].prim == D3DPT_TRIANGLEFAN &&
          mx[4].prim == D3DPT_TRIANGLELIST, "the mix's order");
    mesh_ok("mix fan 1", &mx[0], 8, 6, 1);
    mesh_ok("mix list 1", &mx[1], 3, 1, 0);
    mesh_ok("mix strip", &mx[2], 14, 12, -1);
    mesh_ok("mix fan 2", &mx[3], 10, 8, 1);
    mesh_ok("mix list 2", &mx[4], 9, 8, 0);
    for (i = 0; i < MIX_MESHES; i++)
        for (t = 0; t < mx[i].nt; t++) {
            ab_centroid_px(&mx[i], t, &x, &y);
            for (j = 0; j < MIX_MESHES; j++) {
                int t2;
                for (t2 = 0; t2 < mx[j].nt; t2++)
                    if (j != i)
                        CHECK(tri_in(&mx[j], t2, x, y) <= -1.0, "mix %d tri %d in mix %d", i, t,
                              j);
            }
        }
    {
        float bb[MIX_MESHES][4];
        for (i = 0; i < MIX_MESHES; i++) {
            bb[i][0] = bb[i][1] = 1e9f;
            bb[i][2] = bb[i][3] = -1e9f;
            for (j = 0; j < mx[i].nv; j++) {
                if (mx[i].v[j].x < bb[i][0]) bb[i][0] = mx[i].v[j].x;
                if (mx[i].v[j].y < bb[i][1]) bb[i][1] = mx[i].v[j].y;
                if (mx[i].v[j].x > bb[i][2]) bb[i][2] = mx[i].v[j].x;
                if (mx[i].v[j].y > bb[i][3]) bb[i][3] = mx[i].v[j].y;
            }
            for (j = 0; j < i; j++)
                CHECK(bb[i][0] > bb[j][2] + 2 || bb[j][0] > bb[i][2] + 2 ||
                      bb[i][1] > bb[j][3] + 2 || bb[j][1] > bb[i][3] + 2,
                      "mix meshes %d and %d overlap", i, j);
        }
    }

    /* clipfan: across the left edge; 6 samples inside, 2 outside */
    clip_verts(cv);
    CHECK(cv[0].x < 0 && cv[2].x < 0 && cv[1].x > 0, "clipfan: across the left edge");
    for (i = 0; i < 6; i++) {
        double d = edge_in(&cv[0], &cv[1], &cv[2], clip_in[i][0], clip_in[i][1]);
        DWORD col = ab_plane(&cv[0], &cv[1], &cv[2], clip_in[i][0], clip_in[i][1]);
        CHECK(d >= 3.0 && clip_in[i][0] >= 0 && clip_in[i][0] < AB_DX && clip_in[i][1] < BB,
              "clipfan inside %d: %.2f px", i, d);
        CHECK(far_from(col, AB_CLEAR, 40), "clipfan inside %d: %06x near the clear", i, col);
        printf("CLIP in %d %d,%d %.1f %06x\n", i, clip_in[i][0], clip_in[i][1], d, col);
    }
    for (i = 0; i < 2; i++) {
        double d = edge_in(&cv[0], &cv[1], &cv[2], clip_out[i][0], clip_out[i][1]);
        CHECK(d <= -3.0 && clip_out[i][0] >= 0 && clip_out[i][0] < AB_DX && clip_out[i][1] < BB,
              "clipfan outside %d: %.2f px", i, d);
        printf("CLIP out %d %d,%d %.1f\n", i, clip_out[i][0], clip_out[i][1], d);
    }

    /* ilist_ab (part B): the pattern list */
    ilist_mesh(&m, 0);
    CHECK(m.prim == D3DPT_TRIANGLELIST && ILIST_TRIS == 49, "ilist: %d triangles", ILIST_TRIS);
    mesh_ok2("ilist", &m, 35, 49, -1, 0, ILIST_DEGEN);
    {
        int w = ILIST_W + 1, nq[ILIST_W * ILIST_H] = { 0 }, tq[ILIST_W * ILIST_H][2], row,
            lo_r, hi_r, lo_c, hi_c, q, jumps[ILIST_H] = { 0 };
        /* two triangles a quad, one quad a triangle, and the row its list place says */
        for (t = 0; t < m.nt; t++) {
            if (t == ILIST_DEGEN)
                continue;
            ab_tri(&m, t, k);
            lo_r = lo_c = 99;
            hi_r = hi_c = -1;
            for (i = 0; i < 3; i++) {
                if (k[i] / w < lo_r) lo_r = k[i] / w;
                if (k[i] / w > hi_r) hi_r = k[i] / w;
                if (k[i] % w < lo_c) lo_c = k[i] % w;
                if (k[i] % w > hi_c) hi_c = k[i] % w;
            }
            row = t < 2 * ILIST_W + 1 ? 0 : (t - 2 * ILIST_W - 1) / (2 * ILIST_W) + 1;
            CHECK(hi_r == lo_r + 1 && hi_c == lo_c + 1 && lo_r == row,
                  "ilist tri %d: not in one quad of row %d", t, row);
            q = lo_r * ILIST_W + lo_c;
            if (q >= 0 && q < ILIST_W * ILIST_H && nq[q] < 2)
                tq[q][nq[q]] = t;
            if (q >= 0 && q < ILIST_W * ILIST_H)
                nq[q]++;
        }
        for (q = 0; q < ILIST_W * ILIST_H; q++)
            CHECK(nq[q] == 2 && shared(&m, tq[q][0], tq[q][1]) == 2,
                  "ilist quad %d: %d triangles, not two on a diagonal", q, nq[q]);
        /* the patterns: row 0 a strip but at the degenerate; row 1 one jump;
         * row 2 three fans of 4 around their pivots; row 3 mostly jumps */
        for (t = 0; t + 1 < m.nt; t++) {
            int r0 = t < 2 * ILIST_W + 1 ? 0 : (t - 2 * ILIST_W - 1) / (2 * ILIST_W) + 1;
            int r1 = t + 1 < 2 * ILIST_W + 1 ? 0 : (t - 2 * ILIST_W) / (2 * ILIST_W) + 1;
            if (r0 != r1 || t == ILIST_DEGEN || t + 1 == ILIST_DEGEN)
                continue;
            jumps[r0] += shared(&m, t, t + 1) < 2;
        }
        printf("ILIST jumps %d %d %d %d\n", jumps[0], jumps[1], jumps[2], jumps[3]);
        CHECK(jumps[0] == 0 && jumps[1] == 1 && jumps[2] == 0 && jumps[3] >= 6,
              "ilist: the rows' jumps %d %d %d %d", jumps[0], jumps[1], jumps[2], jumps[3]);
        for (t = 4 * ILIST_W + 1; t < 6 * ILIST_W + 1; t++) {     /* row 2: B 5, B 3, B 1 */
            int pivot = 3 * w + ILIST_W - 1 - 2 * ((t - (4 * ILIST_W + 1)) / 4);
            ab_tri(&m, t, k);
            CHECK(k[0] == pivot, "ilist tri %d: not around its pivot %d", t, pivot);
        }
        CHECK(shared(&m, ILIST_DEGEN - 1, ILIST_DEGEN) == 3 &&
              m.li[3 * ILIST_DEGEN] == m.li[3 * ILIST_DEGEN + 1], "ilist: the degenerate");
    }
    for (i = 0; i < 4; i++)
        centroid_ok("ilist", &m, ilist_cen[i], 0);
    /* the autostrip's plan, culling off and on: it continues every pattern
     * but the shuffle, writing the fan bit at the fans; no two vertices on
     * one y, so with the keys or without, and no (A, B, C) changes */
    {
        int modes, sorts, sort_a, c, keyed;
        for (keyed = 1; keyed >= 0; keyed--)
            for (c = 0; c < 2; c++) {
                plan(&m, (unsigned)c, keyed, pat, &modes, &sorts, &sort_a);
                printf("PLAN%s %d %s %d %d %d\n", keyed ? "" : "FREE", c, pat, modes, sorts,
                       sort_a);
            }
    }
    /* the y-tie grid: the same list, every grid row on one y */
    ilist_mesh(&yt, 1);
    mesh_ok2("ilist y-tie", &yt, 35, 49, -1, 1, ILIST_DEGEN);
    CHECK(!memcmp(yt.li, m.li, sizeof m.li), "ilist y-tie: another list");
    for (i = 0; i < yt.nv; i++)
        CHECK(yt.v[i].y == 20.0f + 36.0f * (float)(i / (ILIST_W + 1)) && yt.v[i].x == m.v[i].x &&
              yt.v[i].c == m.v[i].c, "ilist y-tie v%d (%g,%g)", i, yt.v[i].x, yt.v[i].y);
    for (t = 0; t < yt.nt; t++)
        if (t != ILIST_DEGEN) {
            ab_tri(&yt, t, k);
            CHECK((yt.v[k[0]].y == yt.v[k[1]].y) + (yt.v[k[1]].y == yt.v[k[2]].y) +
                  (yt.v[k[0]].y == yt.v[k[2]].y) == 1, "ilist y-tie tri %d: not two on one y", t);
        }
    /* the y-tie grid's plan: with the keys (strip_b) a triangle whose tied pair
     * the setup unit would take in another order than the START is a START, so
     * no (A, B, C) changes; without them (the census's shadow, and part B as
     * the review found it) the pattern list's plan, and its changes */
    {
        int modes, sorts, sort_a, c, keyed;
        for (keyed = 1; keyed >= 0; keyed--)
            for (c = 0; c < 2; c++) {
                plan(&yt, (unsigned)c, keyed, pat, &modes, &sorts, &sort_a);
                printf("PLANY%s %d %s %d %d %d\n", keyed ? "" : "FREE", c, pat, modes, sorts,
                       sort_a);
            }
    }

    /* ab_count / ab_pass */
    ab_cases(D3DFMT_R5G6B5, "565");
    ab_cases(D3DFMT_X1R5G5B5, "1555");
    ab_cases(D3DFMT_X8R8G8B8, "8888");

    /* ab_crc: the two halves of one frame equal; one LSB moves one; zlib's CRC-32 */
    fmt_set(D3DFMT_R5G6B5);
    frame_same();
    CHECK(ab_crc(0) == ab_crc(AB_DX), "ab_crc: the same halves differ");
    nudge_b(30, 55, 1);
    CHECK(ab_crc(0) != ab_crc(AB_DX), "ab_crc: one LSB apart, the same CRC");
    for (i = 0; i < BB * BB; i++)
        g_px[i] = (DWORD)((unsigned)i * 2654435761u) & 0xffffffu;
    g_rw = g_rh = BB;
    printf("CRC %08x %08x\n", ab_crc(0), ab_crc(AB_DX));

    /* perf --prim: the scenes */
    for (n = 0; n < 5; n++) {
        int w = sizes[n][0], h = sizes[n][1], prim, kk;
        static float box[4][64][4];
        for (prim = 1; prim <= 3; prim++)
            for (kk = 0; kk < PRIM_N; kk++) {
                int cnt = prim_scene(prim, kk, w, h, out), want = prim == 1 ? PRIM_TRIS * 3
                                                                           : PRIM_TRIS + 2;
                float *b = box[prim][kk];
                CHECK(cnt == want, "--prim %s %dx%d: %d vertices", g_prim_name[prim], w, h, cnt);
                b[0] = b[1] = 1e9f;
                b[2] = b[3] = -1e9f;
                for (i = 0; i < cnt; i++) {
                    const VT2 *v = &out[i];
                    CHECK(v->x >= 0 && v->x <= w - 1 && v->y >= 0 && v->y <= h - 1,
                          "--prim %s %dx%d prim %d v%d (%g,%g) off the screen",
                          g_prim_name[prim], w, h, kk, i, v->x, v->y);
                    CHECK(v->z == 0.5f && v->rhw == 1.0f && v->c == 0xffffffff, "--prim vertex");
                    CHECK(sw_max(v, 2) < 240, "--prim %s: S/W %.1f", g_prim_name[prim],
                          sw_max(v, 2));
                    if (v->x < b[0]) b[0] = v->x;
                    if (v->y < b[1]) b[1] = v->y;
                    if (v->x > b[2]) b[2] = v->x;
                    if (v->y > b[3]) b[3] = v->y;
                }
                for (t = 0; t < PRIM_TRIS; t++) {
                    double a;
                    if (prim == 1) {
                        k[0] = 3 * t; k[1] = 3 * t + 1; k[2] = 3 * t + 2;
                    } else {
                        fake.prim = prim == 2 ? D3DPT_TRIANGLESTRIP : D3DPT_TRIANGLEFAN;
                        ab_tri(&fake, t, k);
                    }
                    a = fabs(ab_area(&out[k[0]], &out[k[1]], &out[k[2]])) / 2;
                    CHECK(a >= 0.9 && a <= 1.2, "--prim %s tri %d: %.3f px^2", g_prim_name[prim],
                          t, a);
                }
                if (prim == 2)
                    memcpy(strip, out, sizeof strip);
                if (prim == 1) {
                    /* the list is the strip's triangles, in D3D's order */
                    prim_scene(2, kk, w, h, strip);
                    fake.prim = D3DPT_TRIANGLESTRIP;
                    for (t = 0; t < PRIM_TRIS; t++) {
                        ab_tri(&fake, t, k);
                        for (j = 0; j < 3; j++)
                            CHECK(!memcmp(&out[3 * t + j], &strip[k[j]], sizeof(VT2)),
                                  "--prim list %dx%d prim %d tri %d", w, h, kk, t);
                    }
                }
                for (j = 0; j < kk; j++) {
                    float *o = box[prim][j];
                    CHECK(b[0] > o[2] || o[0] > b[2] || b[1] > o[3] || o[1] > b[3],
                          "--prim %s %dx%d: %d overlaps %d", g_prim_name[prim], w, h, kk, j);
                }
            }
    }
    printf("PRIM %d %d %d\n", PRIM_N, PRIM_TRIS, PRIM_N * PRIM_TRIS);

    printf("%s: %d failure(s)\n", fails ? "FAILED" : "PASSED", fails);
    return fails != 0;
}
'''


def _harness_source(probe):
    ab = _between(probe, "#define AB_DX 128", "/* ---- the Direct3D side of the A/B tests ---- */")
    prim = _between(probe, "#define PRIM_N 64", "static int perf_prim(")
    readback = _between(probe, "static DWORD g_px[BB * BB];", "/* lock the back buffer")
    bb = re.search(r"^#define BB 256\b[^\n]*", probe, re.M).group(0)
    vt2 = re.search(r"^typedef struct \{ float x, y, z, rhw; DWORD c; float u0, v0, u1, v1; \} VT2;",
                    probe, re.M).group(0)
    pxf = re.search(r"^static DWORD px\(int x, int y\) \{[^\n]*\}", probe, re.M).group(0)
    return (HARNESS.replace("/*@BB@*/", bb).replace("/*@VT2@*/", vt2)
            .replace("/*@READBACK@*/", readback).replace("/*@PX@*/", pxf)
            .replace("/*@AB@*/", ab).replace("/*@PRIM@*/", prim))


def _run_harness(tmp_path, probe=PROBE, strict=True):
    cc = shutil.which("gcc") or shutil.which("cc")
    if not cc:
        pytest.skip("no host C compiler - the G49 probe's helpers were NOT checked")
    src = tmp_path / "g49probe.c"
    src.write_text(_harness_source(probe))
    exe = tmp_path / "g49probe"
    r = subprocess.run([cc, "-std=gnu11", "-O1", "-Wall", f"-I{KMD / 'include'}", str(src), "-o", str(exe),
                        "-lm"], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    if strict:
        assert "warning" not in r.stderr, r.stderr
    r = subprocess.run([str(exe)], capture_output=True, text=True, timeout=120)
    return r.returncode, r.stdout


def _lines(out, tag):
    return [ln.split()[1:] for ln in out.splitlines() if ln.startswith(tag + " ")]


def test_the_ab_helpers_judge_right_on_the_host(tmp_path):
    """The pure part of the G49 tests from its TRUE source: every mesh, every
    centroid, the occluder, the guard's numbers, cull_prims's counts, ab_count
    on synthetic frames in three formats and the perf --prim scenes. Skips
    loudly without a host compiler."""
    rc, out = _run_harness(tmp_path)
    assert rc == 0 and "PASSED: 0 failure(s)" in out, out
    # D3DCULL_NONE keeps all 40; CW culls the 15 clockwise, CCW the 25 others
    assert _lines(out, "CULL") == [["40", "25", "15"]], out
    # per mesh: counterclockwise / clockwise triangles - the list's triangle 9 the other way round
    assert _lines(out, "FACING") == [["6/0", "0/6", "0/8", "8/0", "11/1"]], out
    # the guard: the textured strips under 256 at every vertex, strip_bigst
    # past it from vertex 6 and at most 4096 (16.32 iterator: 32768)
    sw = _lines(out, "SW")[0]
    assert float(sw[0]) < 240 and float(sw[1]) < 240 and float(sw[2]) == 3840.0 and sw[3] == "6", sw
    occ = _lines(out, "OCC")[0]
    assert int(occ[0]) > 500 and float(occ[1]) > 0.53, occ
    # 4 + 4 centroids (and ilist_ab's 4: the next test); 6 inside and 2 outside the clipped triangle
    assert len([ln for ln in _lines(out, "CENTROID") if ln[0] in ("strip_ab", "fan_ab")]) == 8, out
    assert len([ln for ln in _lines(out, "CLIP") if ln[0] == "in"]) == 6
    assert len([ln for ln in _lines(out, "CLIP") if ln[0] == "out"]) == 2
    for fmt in ("565", "1555", "8888"):
        assert ["same", "1200", "0", "0", "0"] in [ln[1:] for ln in _lines(out, "AB") if ln[0] == fmt]
    assert _lines(out, "PRIM") == [["64", "300", "19200"]], out


# what the driver's autostrip (Diag\\D3DFastSetup bit 3) makes of ilist_ab's list, one DP2
# command: row 0 a strip broken only by the degenerate (and the START after it), row 1 two
# strips around its jump, row 2 one START and eleven fan and strip steps, row 3 the shuffle,
# STARTs but one; the same with culling on (every triangle counterclockwise, so no pair is
# inconsistently wound), and 14 sSetupMode writes - the fan bit on and off at row 2's switches
ILIST_PLAN = "SCCCCCSSCCCCC" "SCCCCCSCCCCC" "SCCCCCCCCCCC" "SSSSCSSSSSSS"
# the same list on the y-tie grid (every grid row on one y), with the y-tie rule (2026-12-24
# review): a triangle whose tied pair the setup unit's y sort (a tie the higher slot first,
# 86Box's voodoo_setup.c) would take in another order than the START's is a START - 17 of 49
# continue (113 vertex commands for 147) and the slot model finds 0 triangles set up from
# another (A, B, C). Without the keys (the census's shadow, and part B as the review found it)
# the plan is ILIST_PLAN, and 14 of its triangles reach the sort in another order, 10 of them
# with another vertex A (the review's 86Box re-implementation: those 10 render 1 LSB apart on
# vertex pixels) - the y-tie frame's copy A would not equal copy B
ILIST_PLAN_YTIE = "SSCSCSSSSCSCS" "SCCCCSSCCCCS" "SSSCCSSCCSSC" "SSSSSSSSSSSS"


def _crc_half(x0):
    b = bytearray()
    for y in range(256):
        for x in range(x0, x0 + 128):
            b += struct.pack("<I", ((y * 256 + x) * 2654435761) & 0xffffff)
    return "%08x" % zlib.crc32(bytes(b))


def test_ilist_ab_tiles_its_grid_and_the_driver_continues_it(tmp_path):
    """ilist_ab (G49 part B) from its TRUE source: the 49-triangle list tiles
    its 6x4 grid - two triangles on a diagonal a quad, every triangle in the
    row its place in the list says, one degenerate - with the patterns of
    section 6 (no jump in row 0 but at the degenerate, one in row 1, none in
    row 2's fans, ten of eleven in row 3's shuffle); the planner the driver
    runs continues 32 of its 49 triangles (83 vertex commands for 147) with
    culling off and on, so the A/B really compares continued triangles; the
    y-tie grid is the same list on rows of one y, where the y-tie rule
    continues 17 (113 commands) and no triangle is set up from another
    (A, B, C) than the three-vertex stream's - without the rule 14 would be,
    10 with another vertex A; the four centroids are
    inside their triangles; ab_crc is zlib's CRC-32."""
    rc, out = _run_harness(tmp_path)
    assert rc == 0 and "PASSED: 0 failure(s)" in out, out
    assert _lines(out, "ILIST") == [["jumps", "0", "1", "0", "10"]], out
    # PLAN* lines: cull, pattern, sSetupMode writes, triangles set up from another (A, B, C)
    # than the three-vertex stream's, and of those how many from another vertex A
    for tag in ("PLAN", "PLANFREE"):            # no ties: the keys change nothing
        plans = {ln[0]: ln[1:] for ln in _lines(out, tag)}
        assert plans == {"0": [ILIST_PLAN, "14", "0", "0"], "1": [ILIST_PLAN, "14", "0", "0"]}, (tag, plans)
    assert ILIST_PLAN.count("C") == 32 and 3 * ILIST_PLAN.count("S") + ILIST_PLAN.count("C") == 83
    plans = {ln[0]: ln[1:] for ln in _lines(out, "PLANY")}
    assert plans == {"0": [ILIST_PLAN_YTIE, "12", "0", "0"], "1": [ILIST_PLAN_YTIE, "12", "0", "0"]}, plans
    assert ILIST_PLAN_YTIE.count("C") == 17 and \
        3 * ILIST_PLAN_YTIE.count("S") + ILIST_PLAN_YTIE.count("C") == 113
    plans = {ln[0]: ln[1:] for ln in _lines(out, "PLANYFREE")}
    assert plans == {"0": [ILIST_PLAN, "14", "14", "10"], "1": [ILIST_PLAN, "14", "14", "10"]}, plans
    assert len([ln for ln in _lines(out, "CENTROID") if ln[0] == "ilist"]) == 4, out
    assert _lines(out, "CRC") == [[_crc_half(0), _crc_half(128)]], out
    # the frame's centroids are the harness's: one list, in the pure part
    assert re.search(r"^static const int ilist_cen\[4\] = \{ 2, 15, 30, 44 \};", PROBE, re.M)


# ---- the source: explicit tests, the alias, the frame each draws -------------------------

def test_the_strip_tests_are_explicit_and_wired():
    pm = _code(_fn(PROBE, "int main("))
    default = re.search(r'\*tests = "([^"]*)"', pm).group(1)
    assert default == DEFAULT, default                 # the 40/40 and 42/42 gates stay as they are
    assert not set(ALL_TESTS + ["prims"]) & set(default.split(","))
    rt = _code(_fn(PROBE, "static void run_test("))
    alias = re.search(r'!strcmp\(t, "prims"\)\) \{\s*static const char \*const grp\[\] = \{(.*?)\};'
                      r'\s*for \(i = 0; i < \(int\)\(sizeof grp / sizeof grp\[0\]\) && !g_focus_lost; i\+\+\)'
                      r'\s*run_test\(grp\[i\]\);', rt, re.S)
    assert alias, rt
    assert re.findall(r'"(\w+)"', alias.group(1)) == AB_TESTS   # every one but strip_bigst (E4)
    ab = re.search(r'\} else if \((!strcmp\(t, "\w+"\)(?: \|\|\s*!strcmp\(t, "\w+"\))*)\) \{\s*test_ab\(t\);',
                   rt)
    assert ab and sorted(re.findall(r'"(\w+)"', ab.group(1))) == sorted(
        ["strip_ab", "strip_ab_tex", "strip_ab_tex2", "fan_ab", "istrip_ab", "ifan_ab", "strip_bigst"])
    for name, fn in (("cull_prims", "test_cull_prims"), ("clipfan", "test_clipfan"),
                     ("prim_mix", "test_prim_mix")):
        assert re.search(r'!strcmp\(t, "%s"\)\) \{\s*%s\(t\);' % (name, fn), rt), name
    # part B's indexed-list test: its own function, dispatched once, never a test_ab mesh
    assert re.search(r'\} else if \(!strcmp\(t, "ilist_ab"\)\) \{\s*test_ilist_ab\(t\);', rt)
    assert _code(PROBE).count("test_ilist_ab(") == 2          # the definition and the call


def test_each_ab_frame_draws_both_copies_and_reads_them_back():
    ab = _code(_fn(PROBE, "static void test_ab("))
    # the occluder first (with a depth buffer), in both copies; copy A
    # through the primitive under test, copy B as its list; Z off again; the
    # frame read back before it is judged, and judged only if it was
    assert ab.index("ab_occluder(0.0f);") < ab.index("ab_occluder((float)AB_DX);") < \
        ab.index("ab_draw_a(&m, stages, indexed);") < ab.index("ab_draw_list(&m, stages, (float)AB_DX);") < \
        ab.index("read = ab_frame_end();") < ab.index("ab_check(t,")
    assert "z = strip && !g_noz;" in ab and "D3DRS_ZFUNC, D3DCMP_LESSEQUAL" in ab
    assert ab.index("D3DRS_ZENABLE, D3DZB_TRUE") < ab.index("D3DRS_ZENABLE, D3DZB_FALSE);\n    read")
    assert "if (read && !stages && !indexed)" in ab
    fe = _code(_fn(PROBE, "static int ab_frame_end("))
    assert fe.index("g_rw = g_rh = 0;") < fe.index("frame_end();")
    ck = _code(_fn(PROBE, "static int ab_check("))
    assert "int whole = g_rw >= 2 * AB_DX && g_rh >= BB, ok;" in ck and "ok = whole && ab_pass(&r);" in ck
    cull = _code(_fn(PROBE, "static void test_cull_prims("))
    assert "{ D3DCULL_NONE, D3DCULL_CW, D3DCULL_CCW }" in cull
    assert cull.index("D3DRS_CULLMODE, mode[f]") < cull.index("D3DRS_CULLMODE, D3DCULL_NONE") < \
        cull.index("ab_frame_end();")
    assert "for (f = 0; f < 3 && !g_focus_lost; f++)" in cull
    assert "ok = whole && checked > 0 && !wrong;" in cull
    da = _code(_fn(PROBE, "static void ab_draw_a("))
    assert "IDirect3DDevice8_DrawIndexedPrimitiveUP(g_dev, m->prim, 0, m->nv, m->nt, idx, D3DFMT_INDEX16," in da
    dl = _code(_fn(PROBE, "static void ab_draw_list("))
    assert "IDirect3DDevice8_DrawPrimitiveUP(g_dev, D3DPT_TRIANGLELIST, m->nt, buf, stride);" in dl
    il = _code(_fn(PROBE, "static void test_ilist_ab("))
    # the pattern list at NONE and CW, the y-tie grid at NONE: copy A indexed,
    # copy B its list; the cull mode put back before the frame is read; the
    # centroids only of frame 1 and only if read; the CRC verdict of frame 3
    assert "{ D3DCULL_NONE, D3DCULL_CW, D3DCULL_NONE }" in il and "ilist_mesh(&m, f == 2);" in il
    assert il.index("D3DRS_CULLMODE, mode[f]") < il.index("ab_draw_a(&m, 0, 1);") < \
        il.index("ab_draw_list(&m, 0, (float)AB_DX);") < il.index("D3DRS_CULLMODE, D3DCULL_NONE") < \
        il.index("read = ab_frame_end();") < il.index("ab_check(t, name[f]);")
    assert "for (f = 0; f < 3 && !g_focus_lost; f++)" in il and "if (f == 0 && read)" in il
    assert "ab_centroid(t, &m, ilist_cen[i]);" in il and "if (f == 2)\n            ab_exact(t, name[f]);" in il
    ex = _code(_fn(PROBE, "static int ab_exact("))
    assert "int whole = g_rw >= 2 * AB_DX && g_rh >= BB, ok;" in ex
    assert "ok = whole && r.covered > 0 && ca == cb;" in ex
    assert ex.index("ab_count(&r);") < ex.index("ok = whole")
    assert "ca = ab_crc(0);" in ex and "cb = ab_crc(AB_DX);" in ex
    tx = _code(_fn(PROBE, "static void ab_textures_off("))
    for s in ("D3DTSS_COLOROP, D3DTOP_DISABLE", "SetTexture(g_dev, 0, NULL)", "SetTexture(g_dev, 1, NULL)",
              "untextured();"):
        assert s in tx, s


def test_perf_prim_is_refused_where_it_cannot_mean_what_it_says():
    pm = _code(_fn(PROBE, "int main("))
    assert 'else if (!strcmp(a, "--prim") && v) {' in pm
    refusal = re.search(r"if \(bad_prim \|\| .*?return 2;", pm, re.S).group(0)
    for cond in ('strcmp(mode, "perf")', "g_fill >= 0", "g_scene_setup", "g_fill_tex < 0",
                 "g_fill_tex > 2"):
        assert cond in refusal, cond
    assert pm.index(refusal) < pm.index("Direct3DCreate8(")
    # --tris is the setup scene's: with --prim it is refused by that scene's own rule
    assert "(g_tris_given && (!g_scene_setup" in pm
    # dispatched before the other perf scenes, numbers said twice like them
    assert pm.index('if (!strcmp(mode, "perf") && g_prim) {') < \
        pm.index('if (!strcmp(mode, "perf") && g_scene_setup) {') < pm.index('if (!strcmp(mode, "perf")) {')
    pp = _code(_fn(PROBE, "static int perf_prim("))
    loop = pp[pp.index("t_start = now_s();"):pp.index("dt = now_s() - t_start;")]
    assert pp.index("prim_scene(g_prim, k, w, h, one)") < pp.index("t_start = now_s();")
    assert loop.count("IDirect3DDevice8_Clear(") == 1 and loop.count("IDirect3DDevice8_Present(") == 1
    assert "for (k = 0; k < PRIM_N; k++)\n            IDirect3DDevice8_DrawPrimitiveUP(g_dev, pt, PRIM_TRIS," in loop
    assert "!g_focus_lost" in loop
    for key in ('\\"sub\\":\\"prim\\"', '\\"tris_s\\":%.0f', '\\"us_per_tri\\":%.4f', '\\"prim\\":\\"%s\\"'):
        assert key in pp, key
    assert re.search(r"#define PRIM_N 64\b", PROBE) and re.search(r"#define PRIM_TRIS 300\b", PROBE)


# ---- d3dprobe_run.py --prim ---------------------------------------------------------------

BASE = dict(mode="perf", res="640x480", bpp=16, frames=200, full=False, novsync=True, tests="",
            zfmt=None, noz=False, pace=None, fill=None, tex=1, zt=False, blend=False, point=False,
            minify=1, scene=None, tris=None, prim=None, expect_fifo=None,
            expect_wraps=d3dprobe_run.LAP_WRAPS_DEFAULT)


def test_the_runner_passes_prim_through_only_when_given():
    assert d3dprobe_run.lab_args(argparse.Namespace(**BASE), "L") == \
        "perf --res 640x480 --bpp 16 --frames 200 --log L --novsync"
    assert d3dprobe_run.lab_args(argparse.Namespace(**dict(BASE, prim="strip", tex=2)), "L") == \
        "perf --res 640x480 --bpp 16 --frames 200 --log L --novsync --prim strip --tex 2"
    assert d3dprobe_run.lab_args(argparse.Namespace(**dict(BASE, prim="list")), "L").endswith(
        "--novsync --prim list --tex 1")
    assert d3dprobe_run.lab_args(argparse.Namespace(**dict(BASE, mode="render", tests="prims,strip_bigst")),
                                 "L").endswith("--tests prims,strip_bigst")
    assert 'ap.add_argument("--prim", choices=("list", "strip", "fan"), default=None,' in RUN


@pytest.mark.parametrize("extra, why", [
    (dict(mode="render", prim="strip"), "--prim with render"),
    (dict(mode="caps", prim="fan"), "--prim with caps"),
    (dict(prim="strip", scene="setup"), "--prim with --scene"),
    (dict(prim="strip", fill=4), "--prim with --scene or --fill"),
    (dict(prim="fan", tex=3), "--tex 3 with --prim fan"),
    (dict(prim="strip", tris=5000), "--tris without --scene"),
    (dict(prim="strip", zt=True), "--zt"),
])
def test_the_runner_refuses_a_prim_it_cannot_mean(extra, why):
    assert why in (d3dprobe_run.arg_refusal(argparse.Namespace(**dict(BASE, **extra))) or "")


def test_the_runner_accepts_the_prim_scenes():
    for prim in ("list", "strip", "fan"):
        for tex in (0, 1, 2):
            ns = argparse.Namespace(**dict(BASE, prim=prim, tex=tex))
            assert d3dprobe_run.arg_refusal(ns) is None, (prim, tex)
    # and --tex without --fill, --scene or --prim is still refused
    assert "--tex" in d3dprobe_run.arg_refusal(argparse.Namespace(**dict(BASE, tex=2)))


# ---- it builds --------------------------------------------------------------------------

def test_d3dprobe_builds_with_the_makefiles_own_line(tmp_path):
    """the Makefile's d3dprobe.exe rule, to a scratch file: no error, no warning"""
    cc = shutil.which("i686-w64-mingw32-gcc")
    if not cc:
        pytest.skip("no i686-w64-mingw32-gcc - d3dprobe.exe was NOT built")
    mk = (KMD / "Makefile").read_text()
    assert "$(CC) -O1 -Wall -march=i586 -Iinclude tools/d3dprobe.c -o $@ -static -ld3d8 -lgdi32 -luser32" in mk
    r = subprocess.run([cc, "-O1", "-Wall", "-march=i586", "-Iinclude", "tools/d3dprobe.c", "-o",
                        str(tmp_path / "d3dprobe.exe"), "-static", "-ld3d8", "-lgdi32", "-luser32"],
                       cwd=KMD, capture_output=True, text=True)
    assert r.returncode == 0 and "warning" not in r.stderr, r.stderr
