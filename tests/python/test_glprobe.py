"""glprobe - the OpenGL counterpart of d3dprobe (voodoo-cleanroom/vcr-kmd/tools/glprobe*).

glprobe draws ANALYTIC scenes through an OpenGL ICD, reads them back and compares
every pixel with a value it computed itself. That is only worth something if the
values it computes are right, so this file holds the program to three things:

1. THE ARITHMETIC. glprobe_math.h - every expected value's rule - is COMPILED for
   the dev host and its answers compared, input by input, with an INDEPENDENT
   Python computation of the same rule from the specification: the DOT3 formula
   (ARB_texture_env_dot3), the cube map face table (ARB_texture_cube_map), the
   blend equations (GL 1.2 4.1.7), the combine functions and operands, the fixed
   texture environments (GL 1.2 tables 3.18/3.19), the stencil ops, the S3TC and
   FXT1 decoders, triangle coverage to the pixel, the provoking vertex of each
   primitive, the normalization cube's texels, bilinear filtering - and the CRC-32
   and MD5 the RESULT carries (zlib's and hashlib's). (The third check is the Wine
   run against a full GL: tools/glprobe_wine.sh.)

2. THE TABLE and its gating. Every row of GLPROBE_TESTS has its function in its
   area's file and every gpt_ function has a row; the Makefile and the Wine script
   build every area; a test that touches an extension entry point gates on it
   (gp_need*), and a gated test is SKIPPED - never failed; a dropped draw is
   NOT_DRAWN; an informational test is never a failure.

3. THE RUNNER (glprobe_run.py): it refuses a box with a game (or another GL / Glide
   program) up, before anything is uploaded; it closes a glprobe that overran with
   WM_CLOSE - `taskkill` WITHOUT /f - and never force-kills one by itself; its batch
   carries --env as `set "NAME=VALUE"` and writes the exit code without the
   `echo 1> file` redirection trap; and --compare finds identical runs identical
   and a one-pixel difference as one pixel, at the right place.

Plus the build: glprobe.exe imports nothing XP SP3 lacks and nothing from opengl32,
and carries no SSE2 instruction (the target is an Athlon XP: SSE, no SSE2).
"""
import asyncio
import hashlib
import json
import math
import os
import random
import re
import shutil
import struct
import subprocess
import sys
import zlib
from fractions import Fraction
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
KMD = REPO / "voodoo-cleanroom" / "vcr-kmd"
TOOLS = KMD / "tools"
EXE = KMD / "out" / "glprobe.exe"
sys.path.insert(0, str(TOOLS))
sys.path.insert(0, str(REPO))

AREAS = ("base", "cubemap", "dot3", "stencil2", "draw", "perf")


def _src(name):
    return (TOOLS / name).read_text()


# ======================================================================================
# 1. the arithmetic: glprobe_math.h compiled, against Python
# ======================================================================================
HARNESS = r"""
#include <stdio.h>
#include <stdlib.h>
#include "glprobe_math.h"

static unsigned seed = 2026u;
static int rnd(int n) { return (int)(gpm_lcg(&seed) % (unsigned)n); }
static double rndf(void) { return (gpm_lcg(&seed) % 2000001u) / 1000000.0 - 1.0; }

int main(void)
{
    int i, k;
    /* DOT3 */
    for (i = 0; i < 400; i++) {
        unsigned char a[3], b[3];
        int sc = 1 << rnd(3);
        for (k = 0; k < 3; k++) { a[k] = (unsigned char)rnd(256); b[k] = (unsigned char)rnd(256); }
        printf("dot3 %d %d %d %d %d %d %d %.17g %d\n", a[0], a[1], a[2], b[0], b[1], b[2], sc,
               gpm_dot3(a, b, sc), gpm_dot3_u8(a, b, sc));
    }
    /* cube face selection */
    for (i = 0; i < 2000; i++) {
        double s, t, m, x = rndf() * 3, y = rndf() * 3, z = rndf() * 3;
        int f = gpm_cube_face(x, y, z, &s, &t, &m);
        printf("cube %.17g %.17g %.17g %d %.17g %.17g %.17g\n", x, y, z, f, s, t, m);
    }
    /* cube_dir: the centre of texel (i, j) of face f maps back to (f, i, j) */
    for (i = 0; i < 300; i++) {
        int f = rnd(6), sz = 4 << rnd(4), ti = rnd(sz), tj = rnd(sz);
        double d[3];
        gpm_cube_dir(f, sz, ti, tj, d);
        printf("cdir %d %d %d %d %.17g %.17g %.17g\n", f, sz, ti, tj, d[0], d[1], d[2]);
    }
    /* normalization cube texels */
    for (i = 0; i < 300; i++) {
        int f = rnd(6), sz = 32, ti = rnd(sz), tj = rnd(sz);
        unsigned char o[3];
        gpm_normcube_texel(f, sz, ti, tj, o);
        printf("ncube %d %d %d %d %d %d %d\n", f, sz, ti, tj, o[0], o[1], o[2]);
    }
    /* blend */
    for (i = 0; i < 600; i++) {
        double s[4], d[4], o[4];
        int sf = rnd(10), df = rnd(10);
        for (k = 0; k < 4; k++) { s[k] = rnd(256) / 255.0; d[k] = rnd(256) / 255.0; }
        gpm_blend(sf, df, s, d, o);
        printf("blend %d %d %.17g %.17g %.17g %.17g %.17g %.17g %.17g %.17g %.17g %.17g %.17g %.17g\n",
               sf, df, s[0], s[1], s[2], s[3], d[0], d[1], d[2], d[3], o[0], o[1], o[2], o[3]);
    }
    /* combine functions with operands */
    for (i = 0; i < 600; i++) {
        int fn = rnd(6), op = rnd(4);
        double c = rnd(256) / 255.0, a = rnd(256) / 255.0, a1 = rnd(256) / 255.0,
               a2 = rnd(256) / 255.0, sc = 1 << rnd(3);
        double arg0 = gpm_operand(op, c, a);
        printf("comb %d %d %.17g %.17g %.17g %.17g %.17g %.17g\n", fn, op, c, a, a1, a2, sc,
               gpm_combine(fn, arg0, a1, a2, sc));
    }
    /* fixed texture environments */
    for (i = 0; i < 500; i++) {
        double f[4], t[4], c[4], o[4];
        int env = rnd(5), ha = rnd(2);
        for (k = 0; k < 4; k++) { f[k] = rnd(256) / 255.0; t[k] = rnd(256) / 255.0; c[k] = rnd(256) / 255.0; }
        gpm_texenv(env, ha, f, t, c, o);
        printf("tenv %d %d", env, ha);
        for (k = 0; k < 4; k++) printf(" %.17g", f[k]);
        for (k = 0; k < 4; k++) printf(" %.17g", t[k]);
        for (k = 0; k < 4; k++) printf(" %.17g", c[k]);
        for (k = 0; k < 4; k++) printf(" %.17g", o[k]);
        printf("\n");
    }
    /* stencil ops and the test */
    for (i = 0; i < 800; i++) {
        int op = rnd(8), bits = 1 + rnd(8), s = rnd(256) & ((1 << bits) - 1), ref = rnd(256);
        unsigned wm = (unsigned)rnd(256);
        int fn = rnd(8);
        unsigned mask = (unsigned)rnd(256);
        printf("sten %d %d %d %d %u %d %d %u %d\n", op, s, ref, bits, wm,
               gpm_stencil_op(op, s, ref, bits, wm), fn, mask, gpm_stencil_pass(fn, ref, s, mask));
    }
    /* DXT blocks */
    for (i = 0; i < 400; i++) {
        unsigned char blk[16];
        int fmt = (int[]){ 1, 2, 3, 5 }[rnd(4)], x = rnd(4), y = rnd(4);
        for (k = 0; k < 16; k++) blk[k] = (unsigned char)rnd(256);
        printf("dxt %d %d %d", fmt, x, y);
        for (k = 0; k < 16; k++) printf(" %d", blk[k]);
        printf(" %u\n", gpm_dxt_texel(blk, fmt, x, y));
    }
    /* FXT1 blocks: CC_HI and CC_CHROMA */
    for (i = 0; i < 400; i++) {
        unsigned char blk[16];
        int x = rnd(8), y = rnd(4);
        for (k = 0; k < 16; k++) blk[k] = (unsigned char)rnd(256);
        if (i & 1) blk[15] = (unsigned char)((blk[15] & 0x1f) | 0x40); else blk[15] &= 0x3f;
        printf("fxt1 %d %d", x, y);
        for (k = 0; k < 16; k++) printf(" %d", blk[k]);
        printf(" %u\n", gpm_fxt1_texel(blk, x, y));
    }
    /* CRC-32 and MD5 */
    for (i = 0; i < 40; i++) {
        unsigned char buf[300];
        int n = rnd(300);
        char hex[33];
        gpm_md5 m;
        for (k = 0; k < n; k++) buf[k] = (unsigned char)rnd(256);
        gpm_md5_init(&m);
        gpm_md5_update(&m, buf, (unsigned)n);
        gpm_md5_final(&m, hex);
        printf("hash %d", n);
        for (k = 0; k < n; k++) printf(" %d", buf[k]);
        printf(" %08x %s\n", gpm_crc32(0, buf, (size_t)n), hex);
    }
    /* coverage: random triangles on a 1/4 grid, pixel centres around them */
    for (i = 0; i < 150; i++) {
        double a[2], b[2], c[2];
        a[0] = rnd(64) / 4.0; a[1] = rnd(64) / 4.0;
        b[0] = rnd(64) / 4.0; b[1] = rnd(64) / 4.0;
        c[0] = rnd(64) / 4.0; c[1] = rnd(64) / 4.0;
        for (k = 0; k < 20; k++) {
            int px = rnd(16), py = rnd(16);
            printf("tri %.17g %.17g %.17g %.17g %.17g %.17g %d %d %d %d\n", a[0], a[1], b[0], b[1],
                   c[0], c[1], px, py, gpm_tri_side(a, b, c, px + 0.5, py + 0.5), gpm_tri_ccw(a, b, c));
        }
    }
    /* the provoking vertex and the triangle elements of each primitive */
    for (i = 0; i < 3; i++)
        for (k = 0; k < 8; k++) {
            int e[3];
            gpm_tri_elems(i, k, e);
            printf("prim %d %d %d %d %d %d\n", i, k, e[0], e[1], e[2], gpm_provoking(i, k));
        }
    /* bilinear, CLAMP_TO_EDGE */
    {
        unsigned char img[8 * 8];
        for (k = 0; k < 64; k++) img[k] = (unsigned char)rnd(256);
        printf("img");
        for (k = 0; k < 64; k++) printf(" %d", img[k]);
        printf("\n");
        for (i = 0; i < 300; i++) {
            double s = rnd(10001) / 10000.0, t = rnd(10001) / 10000.0, o;
            gpm_bilinear(img, 8, 1, s, t, &o);
            printf("bil %.17g %.17g %.17g\n", s, t, o);
        }
    }
    return 0;
}
"""


def _cc():
    for cand in (os.environ.get("CC"), "gcc", "cc", "clang"):
        if cand and shutil.which(cand):
            return cand
    return None


@pytest.fixture(scope="module")
def harness(tmp_path_factory):
    """glprobe_math.h's answers, one record a line (FAILS without a compiler: an
    unverified header is exactly what this exists to prevent)"""
    cc = _cc()
    assert cc, "no host C compiler (gcc/cc/clang): glprobe_math.h cannot be checked"
    d = tmp_path_factory.mktemp("glprobe_math")
    src, exe = d / "h.c", d / "h"
    src.write_text(HARNESS)
    subprocess.run([cc, "-O1", "-std=gnu99", "-Wall", "-Werror", "-I", str(TOOLS), str(src), "-o",
                    str(exe), "-lm"], check=True, capture_output=True)
    out = subprocess.run([str(exe)], check=True, capture_output=True, text=True).stdout
    recs = {}
    for ln in out.splitlines():
        k, *rest = ln.split()
        recs.setdefault(k, []).append(rest)
    return recs


def u8(f):
    """GL's [0,1] -> 0..255, round to nearest (glprobe's gpm_u8)"""
    if not f > 0:
        return 0
    if f >= 1:
        return 255
    return math.floor(f * 255 + 0.5)


def test_dot3_is_the_arb_formula(harness):
    """ARB_texture_env_dot3: 4 * sum((a - .5)(b - .5)) x RGB_SCALE, clamped"""
    assert len(harness["dot3"]) == 400
    for r in harness["dot3"]:
        a, b, sc = [int(x) for x in r[0:3]], [int(x) for x in r[3:6]], int(r[6])
        want = 4 * sum((a[i] / 255 - 0.5) * (b[i] / 255 - 0.5) for i in range(3)) * sc
        want = min(1.0, max(0.0, want))
        assert abs(float(r[7]) - want) < 1e-12, r
        assert int(r[8]) == u8(want), r
    # the anchors: a unit normal against itself is 1; opposite normals clamp to 0
    up = [128, 128, 255]
    assert u8(min(1.0, 4 * sum((x / 255 - .5) ** 2 for x in up))) >= 250


def spec_cube(rx, ry, rz):
    """the ARB_texture_cube_map selection table, written from the specification"""
    ax, ay, az = abs(rx), abs(ry), abs(rz)
    if ax >= ay and ax >= az:
        face, sc, tc, ma = (0, -rz, -ry, rx) if rx >= 0 else (1, rz, -ry, rx)
    elif ay >= az:
        face, sc, tc, ma = (2, rx, rz, ry) if ry >= 0 else (3, rx, -rz, ry)
    else:
        face, sc, tc, ma = (4, rx, -ry, rz) if rz >= 0 else (5, -rx, -ry, rz)
    return face, (sc / abs(ma) + 1) / 2, (tc / abs(ma) + 1) / 2


def test_cube_face_selection_is_the_spec_table(harness):
    n = 0
    for r in harness["cube"]:
        x, y, z = (float(v) for v in r[0:3])
        f, s, t, m = int(r[3]), float(r[4]), float(r[5]), float(r[6])
        mags = sorted((abs(x), abs(y), abs(z)), reverse=True)
        assert abs(m - (mags[0] - mags[1]) / mags[0]) < 1e-12
        if m < 1e-9:
            continue                    # a tie: the implementation's choice
        wf, ws, wt = spec_cube(x, y, z)
        assert (f, round(s, 12), round(t, 12)) == (wf, round(ws, 12), round(wt, 12)), r
        n += 1
    assert n > 1900
    # every face reached
    assert {int(r[3]) for r in harness["cube"]} == set(range(6))


def test_cube_dir_is_the_inverse_of_the_table(harness):
    for r in harness["cdir"]:
        f, sz, i, j = (int(v) for v in r[0:4])
        d = [float(v) for v in r[4:7]]
        wf, s, t = spec_cube(*d)
        assert wf == f and math.floor(s * sz) == i and math.floor(t * sz) == j, r


def test_normalization_cube_texels(harness):
    """texel (i, j) of face f: normalize(the direction through its centre) * .5 + .5"""
    for r in harness["ncube"]:
        f, sz, i, j = (int(v) for v in r[0:4])
        sc, tc = 2 * (i + 0.5) / sz - 1, 2 * (j + 0.5) / sz - 1
        d = {0: (1, -tc, -sc), 1: (-1, -tc, sc), 2: (sc, 1, tc), 3: (sc, -1, -tc), 4: (sc, -tc, 1),
             5: (-sc, -tc, -1)}[f]
        ln = math.sqrt(sum(v * v for v in d))
        want = [u8(v / ln * 0.5 + 0.5) for v in d]
        assert [int(v) for v in r[4:7]] == want, r


BLEND_NAMES = ("ZERO", "ONE", "SRC_COLOR", "ONE_MINUS_SRC_COLOR", "DST_COLOR", "ONE_MINUS_DST_COLOR",
               "SRC_ALPHA", "ONE_MINUS_SRC_ALPHA", "DST_ALPHA", "ONE_MINUS_DST_ALPHA")


def test_blend_equations(harness):
    """GL 1.2 4.1.7, tables 4.1/4.2: result = S x Sf + D x Df per channel, clamped"""
    def factor(name, ch, s, d):
        return {"ZERO": 0.0, "ONE": 1.0, "SRC_COLOR": s[ch], "ONE_MINUS_SRC_COLOR": 1 - s[ch],
                "DST_COLOR": d[ch], "ONE_MINUS_DST_COLOR": 1 - d[ch], "SRC_ALPHA": s[3],
                "ONE_MINUS_SRC_ALPHA": 1 - s[3], "DST_ALPHA": d[3], "ONE_MINUS_DST_ALPHA": 1 - d[3]}[name]
    for r in harness["blend"]:
        sf, df = BLEND_NAMES[int(r[0])], BLEND_NAMES[int(r[1])]
        v = [float(x) for x in r[2:]]
        s, d, o = v[0:4], v[4:8], v[8:12]
        for ch in range(4):
            want = min(1.0, max(0.0, s[ch] * factor(sf, ch, s, d) + d[ch] * factor(df, ch, s, d)))
            assert abs(o[ch] - want) < 1e-12, (sf, df, ch, r)


def test_combine_functions_and_operands(harness):
    """ARB_texture_env_combine: REPLACE a0, MODULATE a0 a1, ADD, ADD_SIGNED (-0.5),
    INTERPOLATE a0 a2 + a1 (1 - a2), SUBTRACT a0 - a1; then x scale, clamped. Operands:
    SRC_COLOR, ONE_MINUS_SRC_COLOR, SRC_ALPHA, ONE_MINUS_SRC_ALPHA."""
    for r in harness["comb"]:
        fn, op = int(r[0]), int(r[1])
        c, a, a1, a2, sc, got = (float(x) for x in r[2:])
        a0 = (c, 1 - c, a, 1 - a)[op]
        v = (a0, a0 * a1, a0 + a1, a0 + a1 - 0.5, a0 * a2 + a1 * (1 - a2), a0 - a1)[fn]
        assert abs(got - min(1.0, max(0.0, v * sc))) < 1e-12, r


def test_fixed_texture_environments(harness):
    """GL 1.2 tables 3.18/3.19 (and GL 1.3's ADD), RGB vs RGBA base formats"""
    for r in harness["tenv"]:
        env, ha = int(r[0]), int(r[1])
        v = [float(x) for x in r[2:]]
        f, t, c, o = v[0:4], v[4:8], v[8:12], v[12:16]
        at = t[3] if ha else 1.0
        for ch in range(3):
            want = (t[ch], f[ch] * t[ch], f[ch] * (1 - at) + t[ch] * at,
                    f[ch] * (1 - t[ch]) + c[ch] * t[ch], min(1.0, f[ch] + t[ch]))[env]
            assert abs(o[ch] - want) < 1e-12, (env, ha, ch, r)
        if not ha or env == 2:          # RGB textures and DECAL: the fragment's alpha
            wa = f[3]
        elif env == 0:                  # REPLACE an RGBA texture: its alpha
            wa = t[3]
        else:                           # MODULATE, BLEND, ADD: Af x At
            wa = f[3] * t[3]
        assert abs(o[3] - wa) < 1e-12, (env, ha, r)


def test_stencil_ops_and_the_test(harness):
    """GL 1.2 4.1.5 and EXT_stencil_wrap: clamped INCR/DECR, wrapping INCR_WRAP/DECR_WRAP,
    INVERT within the bitplanes, the write mask keeping the bits it leaves out"""
    for r in harness["sten"]:
        op, s, ref, bits, wm, got, fn, mask, passed = (int(x) for x in r)
        mx = (1 << bits) - 1 if bits < 8 else 255
        v = (s, 0, ref & mx, min(s + 1, mx), max(s - 1, 0), ~s & mx, (s + 1) & mx, (s - 1) & mx)[op]
        assert got == ((s & ~wm & mx) | (v & wm & mx)), r
        rr, ss = ref & mask, s & mask
        assert passed == int((False, rr < ss, rr == ss, rr <= ss, rr > ss, rr != ss, rr >= ss,
                              True)[fn]), r


def dxt_decode(blk, fmt, x, y):
    """S3TC, written from EXT_texture_compression_s3tc: RGB565 endpoints expanded by bit
    replication; four-colour mode for DXT3/5 always, and for DXT1 when c0 > c1;
    otherwise (c0 + c1)/2 and black (transparent for DXT1 RGBA). DXT3 alpha: 4-bit
    explicit; DXT5: two 8-bit endpoints and 3-bit indices, 8 or 6 levels."""
    col = blk if fmt in (1, 2) else blk[8:]
    c0, c1 = col[0] | col[1] << 8, col[2] | col[3] << 8

    def ex(v):
        r, g, b = v >> 11 & 31, v >> 5 & 63, v & 31
        return (r << 3 | r >> 2, g << 2 | g >> 4, b << 3 | b >> 2)
    e0, e1 = ex(c0), ex(c1)
    if fmt in (3, 5) or c0 > c1:
        pal = [e0, e1, tuple((2 * p + q) // 3 for p, q in zip(e0, e1)),
               tuple((p + 2 * q) // 3 for p, q in zip(e0, e1))]
    else:
        pal = [e0, e1, tuple((p + q) // 2 for p, q in zip(e0, e1)), (0, 0, 0)]
    bits = col[4] | col[5] << 8 | col[6] << 16 | col[7] << 24
    idx = bits >> (2 * (4 * y + x)) & 3
    a = 255
    if fmt == 2 and c0 <= c1 and idx == 3:
        a = 0
    if fmt == 3:
        n = blk[(4 * y + x) // 2] >> (4 * ((4 * y + x) & 1)) & 15
        a = n * 17
    elif fmt == 5:
        a0, a1 = blk[0], blk[1]
        ab = int.from_bytes(bytes(blk[2:8]), "little")
        if a0 > a1:
            lv = [a0, a1] + [((7 - i) * a0 + i * a1) // 7 for i in range(1, 7)]
        else:
            lv = [a0, a1] + [((5 - i) * a0 + i * a1) // 5 for i in range(1, 5)] + [0, 255]
        a = lv[ab >> (3 * (4 * y + x)) & 7]
    r, g, b = pal[idx]
    return a << 24 | r << 16 | g << 8 | b


def test_s3tc_decoder(harness):
    assert len(harness["dxt"]) == 400
    for r in harness["dxt"]:
        fmt, x, y = int(r[0]), int(r[1]), int(r[2])
        blk = [int(v) for v in r[3:19]]
        assert int(r[19]) == dxt_decode(blk, fmt, x, y), r


def fxt1_decode(blk, x, y):
    """3DFX_texture_compression_FXT1, CC_HI and CC_CHROMA (mode = bits 125-127): texel
    t = x + 4y in the left 4x4, 16 + (x - 4) + 4y in the right; CC_HI: 3-bit indices,
    two RGB555 colours at bits 96 and 111, 7 = transparent black, 1..5 interpolated
    ((6 - i) c0 + i c1 + 3) / 6; CC_CHROMA: 2-bit indices, four RGB555 colours at 64.
    5 -> 8 bits as round(c x 255 / 31)."""
    v = int.from_bytes(bytes(blk), "little")

    def bits(at, n):
        return v >> at & ((1 << n) - 1)

    def up5(c):
        return (c * 255 + 15) // 31
    mode = bits(125, 3)
    t = (x & 3) + 4 * y + (16 if x >= 4 else 0)
    if mode < 2:
        i = bits(3 * t, 3)
        if i == 7:
            return 0
        c0, c1 = bits(96, 15), bits(111, 15)
        ch0 = [up5(c0 >> s & 31) for s in (10, 5, 0)]
        ch1 = [up5(c1 >> s & 31) for s in (10, 5, 0)]
        rgb = [((6 - i) * p + i * q + 3) // 6 for p, q in zip(ch0, ch1)]
    elif mode == 2:
        c = bits(64 + 15 * bits(2 * t, 2), 15)
        rgb = [up5(c >> s & 31) for s in (10, 5, 0)]
    else:
        return 0
    return 0xff000000 | rgb[0] << 16 | rgb[1] << 8 | rgb[2]


def test_fxt1_decoder(harness):
    assert len(harness["fxt1"]) == 400
    for r in harness["fxt1"]:
        x, y = int(r[0]), int(r[1])
        blk = [int(v) for v in r[2:18]]
        assert int(r[18]) == fxt1_decode(blk, x, y), r


def test_crc32_and_md5_are_zlibs_and_hashlibs(harness):
    for r in harness["hash"]:
        n = int(r[0])
        data = bytes(int(v) for v in r[1:1 + n])
        assert r[1 + n] == f"{zlib.crc32(data) & 0xffffffff:08x}"
        assert r[2 + n] == hashlib.md5(data).hexdigest()


def test_coverage_is_exact(harness):
    """gpm_tri_side against exact rationals: inside, outside, on an edge"""
    for r in harness["tri"]:
        ax, ay, bx, by, cx, cy = (Fraction(v) for v in r[0:6])
        px, py = Fraction(int(r[6])) + Fraction(1, 2), Fraction(int(r[7])) + Fraction(1, 2)
        side, ccw = int(r[8]), int(r[9])

        def e(x0, y0, x1, y1):
            return (x1 - x0) * (py - y0) - (y1 - y0) * (px - x0)
        area = (bx - ax) * (cy - ay) - (by - ay) * (cx - ax)
        assert ccw == (1 if area > 0 else 0 if area < 0 else -1)
        if area == 0:
            assert side == 0
            continue
        es = [e(ax, ay, bx, by), e(bx, by, cx, cy), e(cx, cy, ax, ay)]
        if area < 0:
            es = [-x for x in es]
        want = 0 if min(es) < 0 else -1 if 0 in es else 1
        assert side == want, r


def test_provoking_vertex_and_primitive_triangles(harness):
    """GL 1.2 table 2.12: the last vertex of each independent triangle, vertex i + 2 of a
    strip or fan; section 2.6.1: a strip's odd triangles keep one winding"""
    for r in harness["prim"]:
        prim, k, e0, e1, e2, pv = (int(v) for v in r)
        if prim == 0:
            assert (e0, e1, e2, pv) == (3 * k, 3 * k + 1, 3 * k + 2, 3 * k + 2)
        elif prim == 1:
            assert (e0, e1, e2) == ((k + 1, k, k + 2) if k & 1 else (k, k + 1, k + 2)) and pv == k + 2
        else:
            assert (e0, e1, e2, pv) == (0, k + 1, k + 2, k + 2)


def test_bilinear_clamp_to_edge(harness):
    img = [int(v) for v in harness["img"][0]]
    for r in harness["bil"]:
        s, t, got = (float(v) for v in r)
        u, v = s * 8 - 0.5, t * 8 - 0.5
        i0, j0 = math.floor(u), math.floor(v)
        a, b = u - i0, v - j0

        def tx(i, j):
            return img[min(max(j, 0), 7) * 8 + min(max(i, 0), 7)]
        want = ((1 - a) * (1 - b) * tx(i0, j0) + a * (1 - b) * tx(i0 + 1, j0) +
                (1 - a) * b * tx(i0, j0 + 1) + a * b * tx(i0 + 1, j0 + 1)) / 255
        assert abs(got - want) < 1e-12, r


def test_the_dot3_tolerance_is_the_6bit_palettes():
    """dot3_tex2/dot3_doom3 (constant light) must match GL's formula within the 6-bit
    palette's tolerance: RETROGL_DOT3=vertex doubles a ratio stored in a 6-bit palette
    alpha (ARGB 6666), so its rounding reaches 2 x 255/63 = 8.1, plus 1 for the 8-bit
    per-vertex term"""
    src = _src("glprobe_tests_dot3.c")
    m = re.search(r"#define DOT3_TOL (\d+)", src)
    assert m and 2 * 255 / 63 < int(m.group(1)) <= 2 * 255 / 63 + 2
    # the graded tests use it; the _varying twins are informational
    assert "gp_tol(DOT3_TOL, DOT3_APPROX)" in src
    h = _src("glprobe.h")
    for name in ("dot3_tex2_varying", "dot3_doom3_varying"):
        assert re.search(r"X\(%s,\s*dot3,\s*GP_DEFAULT \| GP_INFO" % name, h), name


# ======================================================================================
# 2. the table and its gating
# ======================================================================================
def table_rows():
    rows = re.findall(r"X\((\w+),\s*(\w+),\s*([A-Z_| ]+),\s*\"", _src("glprobe.h"))
    return [(n, a, f.strip()) for n, a, f in rows]


def test_every_row_has_its_function_and_every_function_a_row():
    rows = table_rows()
    assert len(rows) >= 50
    names = [n for n, _, _ in rows]
    assert len(names) == len(set(names)), "a test name twice in the table"
    for name, area, _ in rows:
        assert area in AREAS, (name, area)
        assert re.search(r"^void gpt_%s\(void\)" % name, _src(f"glprobe_tests_{area}.c"), re.M), \
            f"gpt_{name} is not in glprobe_tests_{area}.c"
    for area in AREAS:
        for fn in re.findall(r"^void gpt_(\w+)\(void\)", _src(f"glprobe_tests_{area}.c"), re.M):
            assert (fn, area) in {(n, a) for n, a, _ in rows}, f"gpt_{fn} has no row in glprobe.h"
    # the areas the brief names are all there
    for need in ("cube_normalize", "dot3_tex2", "dot3_doom3", "stencil2_ext", "stencil2_ext_order",
                 "stencil2_ati", "draw_index_types", "draw_far", "draw_big", "draw_strip_fan",
                 "draw_multipass", "draw_decal", "perf_fill", "perf_tris_va", "perf_tris_vbo",
                 "perf_doom3", "combine_subtract", "dstalpha", "stencil_wrap", "lodbias",
                 "texgen_obj", "fxt1", "s3tc_dxt1", "paletted_shared", "masks", "scissor"):
        assert need in names, need
    # perf rows are perf-only, and only perf rows live in the perf area
    for name, area, flags in rows:
        assert ("GP_PERF" in flags) == (area == "perf"), name


def test_the_builds_compile_every_area():
    """the Makefile builds every area (and checks the imports); the Wine reference runs
    the Makefile's own out/glprobe.exe - the exe validated is the exe deployed"""
    mk = (KMD / "Makefile").read_text()
    wine = _src("glprobe_wine.sh")
    for area in AREAS:
        assert f"tools/glprobe_tests_{area}.c" in mk, area
        assert f"glprobe_tests_{area}.c" in wine, area
    assert "-march=pentium3" in mk and "check_imports.py $@" in mk
    assert 'make -s -C "$KMD" CROSS="$CROSS" glprobe' in wine
    assert 'cp "$KMD/out/glprobe.exe" "$OUT/glprobe.exe"' in wine
    import glprobe_run
    assert glprobe_run.build_parser().get_default("exe") == str(KMD / "out" / "glprobe.exe")


def icd_clone():
    """the shared ICD clone: this checkout's voodoo-cleanroom/build/retro3dfx-gl, else the
    main checkout's - found through git's COMMON dir, as glprobe_mesaref.sh finds it (a path
    heuristic on ".claude/worktrees" missed every other checkout and the test that needs
    the clone passed without comparing anything, 2026-12-16) - or None"""
    own = REPO / "voodoo-cleanroom" / "build" / "retro3dfx-gl"
    if (own / ".git").exists():
        return own
    r = subprocess.run(["git", "-C", str(REPO), "rev-parse", "--path-format=absolute", "--git-common-dir"],
                       capture_output=True, text=True)
    if r.returncode != 0 or not r.stdout.strip():
        return None
    cand = Path(r.stdout.strip()).parent / "voodoo-cleanroom" / "build" / "retro3dfx-gl"
    return cand if (cand / ".git").exists() else None


def test_the_mesa_reference_is_the_icds_own_core_built_unchanged():
    """glprobe_mesaref.sh - the SECOND reference: Mesa 6.2.2's swrast from OUR ICD's fork,
    the GDI opengl32 its own Makefile.mgw builds without FX=1, run through --dll. It
    draws what llvmpipe cannot (EXT_paletted_texture: the paletted tests and the DOT3
    tests' paletted normal map) and A/Bs RETROGL_TNL_COMPACT on the ICD's own tnl. Its
    changes to the source are BUILD-ONLY (portable includes, the stub); Mesa 6.2.2's own
    deviations from GL are listed with their source and must each still be seen"""
    sh = _src("glprobe_mesaref.sh")
    assert re.search(r"^REV=26d6ee5$", sh, re.M)                 # ICD 0.1.93 r10: the evidence's
    assert 'git -C "$CLONE" archive "$FULLREV" src/mesa include Makefile.mgw' in sh
    assert "find \"$SRC\" -name '*.o' -delete" in sh              # the fork tracks the FX build's objects
    mk = sh[sh.index('make -C "$SRC" -f Makefile.mgw'):]
    mk = mk[:mk.index("||")]
    assert "FX=" not in mk and "ICD=" not in mk and "X86=" not in mk     # the GDI software path, C only
    assert re.search(r'DRIVER_SOURCES="drivers/windows/gdi/wmesa\.c drivers/windows/gdi/wgl\.c \\\s*'
                     r'drivers/windows/gdi/mesaref_stubs\.c"', mk)
    # the only edit of the fork's source: the include separators of drivers/windows/gdi
    edits = re.findall(r"^\s*sed -i[^\n]*$", sh, re.M)
    assert len(edits) == 1 and '"$SRC"/src/mesa/drivers/windows/gdi/*.[ch]' in edits[0], edits
    assert "#include <GL\\\\' \"$SRC/src/mesa/drivers/windows/gdi/\"" in sh     # and none is left
    # glprobe reaches it through --dll; the compaction A/B; the counters; the compare
    assert "--dll mesa622.dll" in sh
    assert "run mesa_compact0 RETROGL_TNL_COMPACT=0 render --tests $DRAW" in sh
    assert "run mesa_compact1 RETROGL_TNL_COMPACT=1 render --tests $DRAW" in sh
    assert 'GLPROBE_MESAREF_STATS="Z:' in sh and '"--compare"' in sh
    assert "RETROGL_TNL_COMPACT=1 compacted nothing" in sh and "RETROGL_TNL_COMPACT=0 still compacted" in sh
    # the known deviations, each with where it comes from; the paletted pair must PASS
    for name in ("dot3_primary", "dot3_flatmap", "dot3_rgba", "stencil2_ext", "stencil2_ext_order",
                 "stencil2_ext_fallback"):
        assert f'"{name}": ({{' in sh, name
    assert "_SWSETUP_NEW_RENDERINDEX" in sh and "sum((a-128)(b-128)) >> 6" in sh
    assert 'for name in ("paletted", "paletted_shared"):' in sh and '!= "paletted_shared"' in sh
    # the stub: the counters the fork's tnl counts into, the switch, the stats line
    stub = _src("glprobe_mesaref_stubs.c")
    assert "unsigned long fxp_fixup, fxp_choose, fxp_begins, fxp_vsize;" in stub
    assert "unsigned long long fxp_imm_cycles;" in stub and "int fxp_enabled;" in stub
    assert "tnl_compact_mode = 0;" in stub and "tnl_compact_mode = 1;" in stub
    assert "GLPROBE_MESAREF_STATS" in stub and "rebase=%lu gather=%lu loopback=%lu" in stub
    # the pipeline-run counter: a LINK option (--wrap), the real function still called
    assert re.search(r"void __wrap__tnl_run_pipeline\(GLcontext \*ctx\)\s*\{.*__real__tnl_run_pipeline\(ctx\);"
                     r"\s*\}", stub, re.S)
    assert "dot3_runs=%lu" in stub and "GL_DOT3_RGBA_ARB" in stub and "TEXTURE_CUBE_BIT" in stub
    # the link: the wrap and NO PE timestamp (two builds of one key gave 8c8f1ff0 and
    # 754ab65e until 2026-12-16 - the evidence quoted an md5 nobody could rebuild); the
    # cache key carries the link options
    m = re.search(r'^LINK_LIBS="([^"]*)"$', sh, re.M)
    assert m and m.group(1).split() == ["-lgdi32", "-Wl,--wrap=_tnl_run_pipeline", "-Wl,--no-insert-timestamp"]
    assert 'LDLIBS="$LINK_LIBS"' in mk
    assert re.search(r'^KEY="\$FULLREV .*\$LINK_LIBS', sh, re.M)
    # --build-only: build, say the md5, run nothing (the reproducibility check)
    bo = sh.index('if [ "$BUILD_ONLY" = 1 ]; then')
    assert sh.index('md5sum "$OUT/mesa622.dll"') < bo < sh.index("docker run")
    # every known deviation is seen or said gone - one no run reached FAILS; the named-only
    # rows run on their own and are judged like the rest
    assert "a known deviation no run reached" in sh
    assert 'for t in r.get("tests", []) + rx.get("tests", []):' in sh


def test_the_mesa_reference_stub_matches_the_forks_declarations():
    """the stub defines what the fork's core at REV declares extern (fxp_* in
    t_vtx_api.c) and the compaction word t_array_api.c defines. Needs the shared ICD
    clone; without it this SKIPS, loudly - it never passes without comparing"""
    clone = icd_clone()
    if clone is None:
        pytest.skip("no shared ICD clone (voodoo-cleanroom/build/retro3dfx-gl here or in the main "
                    "checkout) - the stub was NOT compared with the fork's declarations")
    r = subprocess.run(["git", "-C", str(clone), "show", "26d6ee5:src/mesa/tnl/t_vtx_api.c"],
                       capture_output=True, text=True)
    if r.returncode != 0:
        pytest.skip(f"{clone} has no 26d6ee5 - the stub was NOT compared with the fork's declarations")
    stub = _src("glprobe_mesaref_stubs.c")
    names = [nm for decl in re.findall(r"^extern ([^;(]*);", r.stdout, re.M)
             for nm in re.findall(r"\b(fxp_\w+)\b", decl)]
    assert names, "t_vtx_api.c at 26d6ee5 declares no fxp_ counter - the check proves nothing"
    for nm in names:
        assert re.search(r"\b%s\b" % nm, stub), nm
    r2 = subprocess.run(["git", "-C", str(clone), "show", "26d6ee5:src/mesa/tnl/t_array_api.c"],
                        capture_output=True, text=True)
    assert "int tnl_compact_mode = -1;" in r2.stdout
    assert re.search(r"unsigned long tnl_compact_n\[5\];", r2.stdout)
    # the wrap's target: wmesa.c points tnl->Driver.RunPipeline at it, t_pipeline.c defines it
    w = subprocess.run(["git", "-C", str(clone), "show", "26d6ee5:src/mesa/drivers/windows/gdi/wmesa.c"],
                       capture_output=True, text=True).stdout
    assert "tnl->Driver.RunPipeline = _tnl_run_pipeline;" in w


EXT_ENTRY_POINTS = ("glActiveTextureARB", "glMultiTexCoord2fARB", "glMultiTexCoord3fARB",
                    "glCompressedTexImage2DARB", "glColorTableEXT", "glActiveStencilFaceEXT",
                    "glStencilOpSeparateATI", "glStencilFuncSeparateATI", "glGenBuffersARB",
                    "glDrawRangeElements", "GL_TEXTURE_CUBE_MAP_ARB", "GL_DOT3_RGBA_ARB",
                    "GL_DOT3_RGB_ARB", "GL_COMBINE_ARB")
GATES = ("gp_need", "gp_need_core", "gp_need_either", "gp_need_units", "gp_need_fn", "gp_has",
         "gp_version_at_least")


def functions(src):
    """{name: body} of the top-level functions of a C file (brace matching that skips
    string and character literals and comments - a '}' in `g_json[n] == '}'` is not
    the end of the function)"""
    out = {}
    for m in re.finditer(r"^(?:static\s+)?[\w \*]+?\b(\w+)\(([^;{]*)\)\s*\{", src, re.M):
        depth, i = 1, m.end()
        while depth and i < len(src):
            ch = src[i]
            if ch in "\"'":
                j = i + 1
                while j < len(src) and src[j] != ch:
                    j += 2 if src[j] == "\\" else 1
                i = j + 1
                continue
            if src.startswith("/*", i):
                i = src.index("*/", i + 2) + 2
                continue
            if src.startswith("//", i):
                i = src.index("\n", i)
                continue
            depth += {"{": 1, "}": -1}.get(ch, 0)
            i += 1
        out[m.group(1)] = src[m.end():i]
    return out


def reach(fns, name, seen=None):
    """every identifier the function `name` uses - itself or through the file's own
    helpers it calls (fns = functions(src))"""
    seen = set() if seen is None else seen
    if name in seen or name not in fns:
        return set()
    seen.add(name)
    got = set(re.findall(r"\b(\w+)\b", fns[name]))
    for callee in list(got):
        if callee in fns:
            got |= reach(fns, callee, seen)
    return got


def test_a_test_that_uses_an_extension_is_gated_on_it():
    """every gpt_ function that reaches an extension entry point or token - itself or
    through the file's helpers - also reaches a gate, so an ICD without it SKIPS"""
    for area in AREAS:
        fns = functions(_src(f"glprobe_tests_{area}.c"))
        for name in fns:
            if not name.startswith("gpt_"):
                continue
            used = reach(fns, name)
            exts = used & set(EXT_ENTRY_POINTS)
            if exts:
                assert used & set(GATES), f"{name} uses {sorted(exts)} with no gp_need*/gp_has gate"


def test_a_gated_test_is_skipped_never_failed():
    c = _src("glprobe.c")
    # gp_need -> gp_skip; a skip without a hard failure is status "skip"
    assert re.search(r"int gp_need\(const char \*ext\)\s*\{\s*if \(gp_has\(ext\)\)\s*return 1;\s*"
                     r"gp_skip\(", c)
    assert re.search(r'if \(T\.skipped && !T\.hard_fail\) \{\s*status = "skip";', c)
    # an advertised extension without its entry point IS a failure (the ICD lied)
    assert re.search(r"int gp_need_fn\([^)]*\)\s*\{\s*if \(fn\)\s*return 1;\s*T\.hard_fail = 1;", c)
    # not_drawn and info are their own statuses, never "pass", never "fail"
    assert '"not_drawn"' in c and 'status = "info"' in c
    assert re.search(r'else if \(T\.not_drawn && !T\.bad\) \{\s*status = "not_drawn";', c)
    assert re.search(r'else if \(info\) \{\s*status = "info";', c)
    # a test that compared nothing is not a pass
    assert re.search(r'else if \(!T\.checked\) \{\s*status = "fail";', c)
    # --hide-ext all is a bare GL 1.1 ICD: core-version gates fall back to 1.1
    assert re.search(r"if \(g_hide_all\)\s*return major < 1 \|\| \(major == 1 && minor <= 1\);", c)


def test_a_dropped_cube_or_dot3_draw_is_not_drawn():
    """our ICD drops every cube map draw but DOOM 3's DOT3 lookup, and every DOT3 draw
    not in DOOM 3's shape: those tests must say NOT_DRAWN, not pass and not skip"""
    cube = _src("glprobe_tests_cubemap.c")
    for fn in ("gpt_cube_faces", "gpt_cube_gradient", "gpt_cube_normalize", "gpt_cube_texgen_normal",
               "gpt_cube_texgen_reflect"):
        assert "gp_not_drawn(" in functions(cube)[fn], fn
    dot3 = functions(_src("glprobe_tests_dot3.c"))
    assert "gp_not_drawn(" in dot3["primary_run"]
    assert "gp_not_drawn(" in dot3["bump_grab"] and "gp_not_drawn(" in dot3["interaction_run"]
    # EVERY DOT3 test reaches a not-drawn verdict - itself or through its helpers (the
    # bump-pass tests share bump_grab): a dropped draw is never a pass
    dot3_rows = [n for n, a, _ in table_rows() if a == "dot3"]
    assert len(dot3_rows) >= 10, dot3_rows
    for n in dot3_rows:
        assert "gp_not_drawn" in reach(dot3, f"gpt_{n}"), n


def test_the_dot3_cases_of_the_icds_later_builds():
    """ICD 0.1.93 r7-r10 made three DOOM 3 shapes their own; glprobe draws each:
    the normalization cube uploaded as DOOM 3 does (GL_RGB8 internal from RGBA bytes:
    0.1.93 stored such faces garbled, r10's fxcm_store fix) - dot3_tex2_rgb8, and pass
    B of dot3_doom3; the ambient cube (one colour on every face, r8's FXCM_KIND_CONST)
    with agreeing vectors and, in a row of its own, DISAGREEING ones (graded, not
    informational: the light is one texel, GL's DOT3 is exact); DOOM 3's unpaletted
    flat normal map (r7's per-vertex path)"""
    src = _src("glprobe_tests_dot3.c")
    fns = functions(src)
    rows = {n: f for n, a, f in table_rows() if a == "dot3"}
    for n in ("dot3_tex2_rgb8", "dot3_ambient", "dot3_ambient_spread", "dot3_flatmap"):
        assert n in rows and "GP_INFO" not in rows[n], n
    # the RGB8 cube: internal GL_RGB8 from GL_RGBA bytes
    assert re.search(r"which == CUBE_NORM_RGBA8 \? GL_RGBA8 : GL_RGB8, n, n, 0, GL_RGBA,", fns["cube_texture"])
    assert "tex2_run(CUBE_NORM_RGB8)" in fns["gpt_dot3_tex2_rgb8"]
    assert "bump_units_begin(0, CUBE_NORM_RGB8, &paletted)" in fns["interaction_run"]
    # the ambient texel: DOOM 3's tr.ambientLightVector (0.5, 0.5 - 0.385, 0.8925) x 255,
    # truncated by idImage's (byte) cast
    m = re.search(r"AMB\[3\] = \{ (\d+), (\d+), (\d+) \}", src)
    assert m and tuple(int(v) for v in m.groups()) == tuple(int(255 * v) for v in (0.5, 0.5 - 0.385, 0.8925))
    # the spread vectors really disagree (mean of the normalised vectors < 1/2: the ICD's
    # fxd3_coherent says no) and the agreeing ones really agree (>= 1/2)
    def vecs(name):
        body = re.search(name + r"\[4\]\[3\] = \{(.*?)\};", src, re.S).group(1)
        return [[float(x) for x in t.split(",")] for t in re.findall(r"\{([^{}]*)\}", body)]

    def mean_len(vs):
        n = [[x / math.sqrt(sum(y * y for y in v)) for x in v] for v in vs]
        s = [sum(v[i] for v in n) for i in range(3)]
        return math.sqrt(sum(x * x for x in s)) / len(vs)
    assert mean_len(vecs("AMB_SPREAD")) < 0.5 <= mean_len(vecs("AMB_AGREE"))
    assert "gpt_dot3_ambient_spread" in fns and "ambient_run(1)" in fns["gpt_dot3_ambient_spread"]


def test_the_flat_map_band_holds_for_the_icds_per_vertex_term():
    """dot3_flatmap's exact band (2) is honest for our ICD's per-vertex path: its term,
    max(0, z/|v|) when it recognises the normalization cube, is within 1 of GL's DOT3 of
    (128, 128, 255) with the cube texel, for every cell light the test uses"""
    src = _src("glprobe_tests_dot3.c")
    ij = [tuple(int(v) for v in p) for p in
          re.findall(r"\{ (\d+), (\d+) \}", re.search(r"ij\[16\]\[2\] = \{(.*?)\};", src, re.S).group(1))]
    assert len(ij) == 16
    assert re.search(r"gp_tol\(2, DOT3_APPROX\);", functions(src)["gpt_dot3_flatmap"])
    for i, j in ij:
        d = [2 * (i + 0.5) / 32 - 1, -(2 * (j + 0.5) / 32 - 1), 1.0]     # +Z face, texel centre
        ln = math.sqrt(sum(x * x for x in d))
        tx = [u8(x / ln * 0.5 + 0.5) for x in d]
        gl = u8(min(1, max(0, 4 * sum((a / 255 - 0.5) * (b / 255 - 0.5)
                                       for a, b in zip((128, 128, 255), tx)))))
        assert abs(gl - u8(d[2] / ln)) <= 1 and abs(gl - int(d[2] / ln * 255)) <= 1, (i, j)


def test_glprobe_imports_no_opengl_and_calls_through_the_icd():
    """every GL call goes through gpgl (the ICD's own entry points) - a direct import of
    opengl32 would load the SYSTEM ICD even under --dll"""
    h = _src("glprobe.h")
    for fn in re.findall(r"X\((gl\w+), ", h):
        assert f"#define {fn} (gpgl.p_{fn})" in h, fn
    if EXE.exists():
        pefile = pytest.importorskip("pefile")
        pe = pefile.PE(str(EXE))
        dlls = {i.dll.decode().lower() for i in pe.DIRECTORY_ENTRY_IMPORT}
        assert "opengl32.dll" not in dlls and "glu32.dll" not in dlls, dlls


# ======================================================================================
# the build: XP SP3 imports, no SSE2
# ======================================================================================
def test_check_imports_knows_xp_sp3_user_mode():
    import check_imports
    k32 = check_imports.xp_exports("kernel32.dll")
    assert k32 and "CreateToolhelp32Snapshot" in k32 and "MoveFileExA" in k32
    assert "GetTickCount64" not in k32           # Vista: a build importing it would not load
    assert "ChoosePixelFormat" in check_imports.xp_exports("gdi32.dll")
    assert check_imports.ALLOWED[".exe"] >= {"kernel32.dll", "user32.dll", "gdi32.dll", "msvcrt.dll"}
    # the kernel roles are unchanged
    assert check_imports.ALLOWED[".sys"] == {"videoprt.sys", "ntoskrnl.exe", "hal.dll"}
    assert "memcmp" not in check_imports.xp_exports("ntoskrnl.exe")


def test_the_build_is_reproducible():
    """no PE timestamp: the same sources give the same md5, so the md5 glprobe_wine.sh
    validated (it heads results.txt and evidence/glprobe_*/) is the md5 deployed"""
    mk = (KMD / "Makefile").read_text()
    rule = mk[mk.index("$(OUT)/glprobe.exe:"):]
    rule = rule[:rule.index("\n\n")]
    assert "-Wl,--no-insert-timestamp" in rule
    if EXE.exists():
        pefile = pytest.importorskip("pefile")
        assert pefile.PE(str(EXE), fast_load=True).FILE_HEADER.TimeDateStamp == 0


def test_the_built_exe_loads_on_xp_sp3():
    if not EXE.exists():
        pytest.skip(f"{EXE} not built (make -C voodoo-cleanroom/vcr-kmd glprobe)")
    import check_imports
    n, problems = check_imports.check(str(EXE))
    assert not problems, problems
    assert n > 50


SSE1 = re.compile(r"(mov(ss|aps|ups|lps|hps|lhps|hlps|ntps|mskps)|(add|sub|mul|div|sqrt|rcp|rsqrt|max|min)"
                  r"(ss|ps)|cmp\w*(ss|ps)|u?comiss|(and|andn|or|xor)ps|shufps|unpck[lh]ps|cvtt?(si2ss|ss2si|"
                  r"pi2ps|ps2pi)\w*)\Z")


def test_the_built_exe_has_no_sse2():
    """.124's Athlon XP has SSE and no SSE2: any xmm instruction outside SSE1's set (or an
    SSE2 fence/flush) would fault there"""
    if not EXE.exists():
        pytest.skip(f"{EXE} not built")
    objdump = shutil.which("i686-w64-mingw32-objdump")
    if not objdump:
        pytest.skip("i686-w64-mingw32-objdump not installed")
    dis = subprocess.run([objdump, "-d", str(EXE)], capture_output=True, text=True, check=True).stdout
    bad = []
    for ln in dis.splitlines():
        m = re.match(r"^\s*[0-9a-f]+:\t[^\t]*\t(\S+)\s*(.*)$", ln)
        if not m:
            continue
        mn, ops = m.group(1), m.group(2)
        if mn in ("lfence", "mfence", "clflush", "movnti", "maskmovdqu"):
            bad.append(ln)
        elif "%xmm" in ops and not SSE1.match(mn):
            bad.append(ln)
    assert not bad, bad[:10]


# ======================================================================================
# 3. the runner
# ======================================================================================
def runner():
    import importlib
    import glprobe_run
    return importlib.reload(glprobe_run)


def args(gr, *extra):
    return gr.build_parser().parse_args(["192.168.1.124", "render", "--exe", __file__, *extra])


def test_env_rides_in_the_batch_as_set_lines():
    gr = runner()
    a = args(gr, "--env", "RETROGL_EMULATE=all", "--env", "RETROGL_TNL_COMPACT=0", "--env",
             "RETROGL_DOT3=")
    bat = gr.launch_batch(a, gr.lab_args(a, r"C:\vcr\glprobe\render.log", r"C:\vcr\glprobe\render.result",
                                         None), r"C:\vcr\glprobe\done.txt").decode()
    assert 'set "RETROGL_EMULATE=all"' in bat and 'set "RETROGL_TNL_COMPACT=0"' in bat
    assert 'set "RETROGL_DOT3="' in bat                 # an empty value removes it
    lines = bat.split("\r\n")
    run = next(i for i, l in enumerate(lines) if l.startswith("glprobe.exe"))
    assert all(lines.index(l) < run for l in lines if l.startswith("set "))
    # the exit code, without `echo 1> file` (which redirects handle 1 and writes "ECHO is off.")
    assert lines[run + 1] == r'>"C:\vcr\glprobe\done.txt" echo rc=%ERRORLEVEL%'
    assert "--deadline 300" in lines[run] and "--result" in lines[run]
    for bad in ("NOEQUALS", "1BAD=1", 'X="q"', "X=50%", "X=a!b"):
        with pytest.raises(ValueError):
            gr.parse_env([bad])


DONE_RESULT = {"mode": "render", "tests": [], "pass": 1, "fail": 0, "approx": 0, "stage": "done",
               "closed": False, "deadline": False, "focus_lost": False, "had_foreground": True}
DIAG_KEY = r"SYSTEM\CurrentControlSet\Services\vcrmp\Diag"
GLIDE_CLASS_KEY = (r"SYSTEM\CurrentControlSet\Control\Class\{4D36E968-E325-11CE-BFC1-08002BE10318}"
                   r"\0000\Settings\Glide")
GLIDE_3DFXVS = r"SYSTEM\CurrentControlSet\Services\3dfxvs\Device0\glide"
BOX_124_REGISTRY = {           # .124 as its evidence shows it: Diag disarmed, cfg 5, no refresh
    ("HKLM", DIAG_KEY): {"SliAA": 0, "SliAALive": 0, "SliAAAutoOff": 55},
    ("HKLM", GLIDE_3DFXVS): {"SSTH3_SLI_AA_CONFIGURATION": "5", "FX_GLIDE_BPP": "16"},
}


class FakeBox:
    """an agent: PROCLIST, MKDIR, UPLOAD, DELETE, DIRLIST, LAUNCH, EXEC, DOWNLOAD - and
    REGREAD of `registry` ({(root, key): {name: data}}; any other key is absent, as .124
    answers one: "Cannot open key: error 0" - GetLastError after a RegOpenKeyExA that does
    not set it; a key in `reg_fail` does not answer at all), HWPROFILE (`hwprofile`: the
    display-class instance driving the desktop, None = an unparsable answer), `vcrctl info`
    (`info`), and `vcrctl pace-kill` under EXECW (the pid leaves PROCLIST; `old_vcrctl`:
    the answer of a vcrctl.exe built before glprobe.exe joined vcr_pace.h's list). A run
    that never finishes (finish False) leaves glprobe.exe (pid 4242) in PROCLIST; done.txt
    says `rc`."""

    def __init__(self, procs=(), finish=True, finish_after_close=False, result=None, files=(),
                 registry=None, info=None, rc="rc=0", hwprofile="0000", reg_fail=(),
                 old_vcrctl=False):
        self.files = set(files)         # what C:\\vcr\\glprobe holds before the run
        self.procs = [(100 + i, n) for i, n in enumerate(procs)]
        self.killed = set()
        self.finish = finish
        self.finish_after_close = finish_after_close
        self.result = result or dict(DONE_RESULT)
        self.registry = {(r, k.upper()): v for (r, k), v in
                         (BOX_124_REGISTRY if registry is None else registry).items()}
        self.reg_fail = {(r, k.upper()) for r, k in reg_fail}
        self.info = info
        self.rc = rc
        self.hwprofile = hwprofile
        self.old_vcrctl = old_vcrctl
        self.cmds = []
        self.launched = False
        self.closed = False

    async def call(self, a, cmd, payload=None, timeout=60):
        self.cmds.append(cmd)
        if cmd == "PROCLIST":
            return 0, json.dumps([{"pid": p, "name": n} for p, n in self.procs
                                  if p not in self.killed]).encode()
        if cmd == "HWPROFILE":
            if self.hwprofile is None:
                return 0, b"not json"
            return 0, json.dumps({"video_cards": [{"attached_to_desktop": True,
                                                   "instance": self.hwprofile}]}).encode()
        if cmd.startswith("REGREAD"):
            m = re.fullmatch(r'REGREAD (\w+) "(.*)"', cmd)
            if m and (m.group(1), m.group(2).upper()) in self.reg_fail:
                raise ConnectionResetError("the agent dropped the connection")
            vals = self.registry.get((m.group(1), m.group(2).upper())) if m else None
            if vals is None:
                return 0xFF, b"Cannot open key: error 0"
            return 0, json.dumps({"root": m.group(1), "path": m.group(2), "subkeys": [],
                                  "values": [{"name": n, "type": "REG_DWORD" if isinstance(v, int)
                                              else "REG_SZ", "data": v}
                                             for n, v in vals.items()]}).encode()
        if cmd.startswith("EXECW") and " pace-kill " in cmd:
            pid = int(cmd.rsplit(" ", 1)[1])
            if self.old_vcrctl:
                return 0, json.dumps({"cmd": "pace-kill", "ok": False, "pid": pid, "error":
                                      "not a vcr-kmd tool - only vcrctl, ddlab, d3dprobe and glidelab "
                                      "are killed"}).encode()
            self.killed.add(pid)
            return 0, json.dumps({"cmd": "pace-kill", "ok": True, "pid": pid, "exited": True}).encode()
        if cmd.startswith("EXEC") and cmd.endswith(" info"):
            return 0, json.dumps(self.info).encode() if self.info is not None else b""
        if cmd.startswith("LAUNCH"):
            self.launched = True
            if not self.finish:
                self.procs.append((4242, "glprobe.exe"))
            return 0, b'{"pid":4242}'
        if cmd.startswith("EXEC") and "taskkill" in cmd:
            self.closed = True
            return 0, b""
        if cmd.startswith("DIRLIST"):
            done = self.launched and (self.finish or (self.finish_after_close and self.closed))
            names = sorted(self.files) + (["done.txt"] if done else [])
            return 0, json.dumps([{"name": n} for n in names]).encode()
        if cmd.startswith("DELETE"):
            self.files.discard(cmd.rsplit("\\", 1)[-1])
            return 0, b"OK"
        if cmd.startswith("UPLOAD"):
            self.files.add(cmd.rsplit("\\", 1)[-1])
            return 0, b"OK"
        if cmd.startswith("DOWNLOAD"):
            if cmd.endswith("done.txt"):
                done = self.launched and (self.finish or (self.finish_after_close and self.closed))
                return (0x01, f"{self.rc}\r\n".encode()) if done else (0xFF, b"no such file")
            if cmd.endswith(".result"):
                return 0x01, json.dumps(self.result).encode()
            if cmd.endswith(".log"):
                return 0x01, b"glprobe 1.0 render\r\n"
            return 0xFF, b"no such file"
        return 0, b"OK"


def run_with(gr, monkeypatch, box, outdir, *extra):
    monkeypatch.setattr(gr, "call", box.call)
    monkeypatch.setattr(gr, "POLL_S", 0)
    monkeypatch.setattr(gr, "CLOSE_GRACE_S", 0)
    monkeypatch.setattr(gr.ms, "switch_s", lambda pace=0: 0)
    monkeypatch.setattr(gr.ms, "PACE_FLOOR_S", 0)       # reap's rest after a kill
    a = args(gr, "--test-bed", "--timeout", "0", "--outdir", str(outdir), *extra)
    a.host = "127.0.0.1"
    return asyncio.run(gr.run_box(a)), a


def test_the_runner_refuses_a_box_with_a_game_up(monkeypatch, capsys, tmp_path):
    gr = runner()
    box = FakeBox(procs=["explorer.exe", "DOOM3.exe"])
    rc, _ = run_with(gr, monkeypatch, box, tmp_path)
    assert rc == 2
    assert not any(c.startswith(("UPLOAD", "LAUNCH", "MKDIR")) for c in box.cmds), box.cmds
    assert "DOOM3.exe" in capsys.readouterr().out
    # and another glprobe is a GL program too
    box = FakeBox(procs=["glprobe.exe"])
    assert run_with(gr, monkeypatch, box, tmp_path)[0] == 2 and not box.launched


def test_the_runner_closes_with_wm_close_and_never_forces(monkeypatch, tmp_path):
    gr = runner()
    # glprobe overran, then ended on WM_CLOSE
    box = FakeBox(finish=False, finish_after_close=True, rc="rc=6",
                  result={**DONE_RESULT, "pass": 3, "closed": True,
                          "error": "stopped by WM_CLOSE - the run was cut short"})
    rc, _ = run_with(gr, monkeypatch, box, tmp_path / "a")
    kills = [c for c in box.cmds if "taskkill" in c or "PROCKILL" in c or "pace-kill" in c]
    assert kills == ["EXEC cmd /c taskkill /im glprobe.exe"], kills
    assert rc == 1                      # a run cut short is not a pass
    # it never ends: still nothing forced without --reap
    box = FakeBox(finish=False, finish_after_close=False)
    run_with(gr, monkeypatch, box, tmp_path / "b")
    assert not any("/f" in c.lower().split("taskkill", 1)[-1] for c in box.cmds if "taskkill" in c)
    assert not any(c.startswith("PROCKILL") or "pace-kill" in c for c in box.cmds), box.cmds
    src = _src("glprobe_run.py")
    assert "taskkill /f" not in src.lower() and "/F " not in src


def test_a_named_test_that_did_not_run_fails_the_run():
    gr = runner()
    a = args(gr, "--tests", "cube_faces,draw_far")
    ok = {"tests": [{"name": "draw_far", "status": "pass"}], "fail": 0, "approx": 0}
    nd = {"tests": [{"name": "cube_faces", "status": "not_drawn"}, {"name": "draw_far", "status": "pass"}],
          "fail": 0, "approx": 0}
    assert gr.exit_code(a, ok) == 0
    assert gr.exit_code(a, nd) == 1 and gr.named_not_run(a, nd) == ["cube_faces"]
    b = args(gr)
    assert gr.exit_code(b, nd) == 0     # a default run: not_drawn is reported, not failed
    assert gr.exit_code(b, {"tests": [], "fail": 1}) == 1
    assert gr.exit_code(b, {"tests": [], "approx": 1}) == 1
    assert gr.exit_code(b, {"tests": [], "focus_lost": True}) == 1


def write_gpd(path, w, h, kind, bpp, data):
    path.write_bytes(b"GLPD" + struct.pack("<II", w, h) + bytes([kind, bpp, 0, 0]) + data)


def fake_run(d, frames):
    """a saved run: result.json + dump/*.gpd"""
    (d / "dump").mkdir(parents=True)
    fr = []
    for i, data in enumerate(frames):
        name = f"draw_far_{i + 1:02d}_x_c.gpd"
        write_gpd(d / "dump" / name, 4, 4, 1, 4, data)
        fr.append({"kind": "rgba", "crc": f"{zlib.crc32(data) & 0xffffffff:08x}", "file": name})
    res = {"tests": [{"name": "draw_far", "status": "pass", "frames": fr}], "gl": {"renderer": "x"}}
    (d / "result.json").write_text(json.dumps({"tool": "glprobe_run", "result": res}))
    return d / "result.json"


def test_compare_identical_and_one_pixel_different(tmp_path):
    gr = runner()
    f0 = bytes(range(64))
    a = fake_run(tmp_path / "a", [f0, f0])
    b = fake_run(tmp_path / "b", [f0, f0])
    same, lines = gr.compare(a, b)
    assert same and "2/2 frames identical" in lines[-1]
    f1 = bytearray(f0)
    f1[4 * (2 * 4 + 3) + 1] ^= 0x10      # pixel (3, 2), green
    c = fake_run(tmp_path / "c", [f0, bytes(f1)])
    same, lines = gr.compare(a, c)
    assert not same and "1/2 frames identical" in lines[-1]
    d = json.loads(next(l for l in lines if l.strip().startswith("{")))
    assert d["pixels"] == 1 and d["max"] == 0x10 and d["bbox"] == [3, 2, 3, 2]
    # a dump that is not the frame its RESULT names is said so
    (tmp_path / "c" / "dump" / "draw_far_02_x_c.gpd").write_bytes(
        b"GLPD" + struct.pack("<II", 4, 4) + bytes([1, 4, 0, 0]) + bytes(64))
    same, lines = gr.compare(a, c)
    assert "not this run's frame" in "\n".join(lines)


def test_compare_exits_by_the_crcs(tmp_path):
    gr = runner()
    f0 = bytes(range(64))
    a = fake_run(tmp_path / "a", [f0])
    b = fake_run(tmp_path / "b", [f0])
    assert gr.main(["--compare", str(a), str(b)]) == 0
    c = fake_run(tmp_path / "c", [bytes(64)])
    assert gr.main(["--compare", str(a), str(c)]) == 1


def test_the_dump_format_matches_the_writer():
    """glprobe.c writes GLPD, u32 w, u32 h, u8 kind, u8 bpp, u16 0, rows bottom-up;
    glprobe_run.py reads the same"""
    c = _src("glprobe.c")
    assert 'memcpy(hdr, "GLPD", 4);' in c and "hdr[12] = (unsigned char)k;" in c
    assert "hdr[13] = (unsigned char)bpp;" in c
    assert "int i, k = f->kind == 'c' ? 1 : f->kind == 's' ? 2 : 3;" in c
    assert 'b[:4] != b"GLPD"' in _src("glprobe_run.py")


def test_a_refused_teardown_keeps_the_tests_in_the_result():
    """the pace gate may refuse the teardown's switches (the context release, --full's
    restore - "pace lock busy" when another tool hangs holding the lock). The RESULT
    then names the refusal AND keeps the tests: until 2026-12-16 a bare
    {"mode","error"} line was said last, and --result's file - what glprobe_run.py
    reads first - lost every test of the run"""
    c = _src("glprobe.c")
    fns = functions(c)
    # the old bare lines are gone
    assert 'error\\":\\"context not released' not in c and 'error\\":\\"desktop not restored' not in c
    main = fns["main"]
    for what, call in (("context not released", "release_context()"), ("desktop not restored", "restore_mode()")):
        branch = main[main.index(f"if (!{call})"):]
        branch = branch[:branch.index("return 4;")]
        assert f'say_teardown_refused("{what}")' in branch, what
        assert "say_line_and_file" not in branch, what
    # ... which says the tests (an open list) with the error, or adds to fail_early's object
    st = fns["say_teardown_refused"]
    assert re.search(r"if \(g_tests_open\) \{\s*say_result\(", st) and "teardown_error" in st
    assert main.count("g_tests_open = 1;") == 2              # render/perf and info both open the list
    for opener in ('js(",\\"tests\\":[");', 'js("],\\"tests\\":[");'):
        assert main.index(opener) < main.index("g_tests_open = 1;", main.index(opener)), opener
    # say_result folds the teardown refusal into the one "error" member
    assert "g_teardown_err" in fns["say_result"]
    # and the Wine reference PROVES it: glprobe_pacehold.exe holds the lock, the release is
    # refused, the RESULT must still carry `clear` and the error, exit 4
    w = _src("glprobe_wine.sh")
    assert "glprobe_pacehold.c" in w and "run pace_refused render --tests $PACE_TESTS" in w
    # the helper takes the lock as soon as the context's switch gave it back - a later
    # marker ("test clear") let glprobe take it first, inside its floor wait (2026-12-16)
    assert "glprobe_pacehold.exe 'Z:\\\\w\\\\pace_refused.log' '-> context;'" in w
    assert "context not released: pace lock busy" in w and "pace_refused rc=4" in w
    hold = _src("glprobe_pacehold.c")
    assert 'CreateMutexA(NULL, FALSE, "vcr-pace")' in hold
    assert '#define VCR_PACE_MUTEX        "vcr-pace"' in _src("vcr_pace.h")


def test_two_sided_stencil_switched_on_inside_a_software_fallback():
    """stencil2_ext_fallback: Mesa 6.2's swrast_setup picks the triangle path that
    computes the facing again on a polygon/light/program change only - our ICD re-picks
    it on ENTERING software. So the test enters software FIRST (a logic op, colour writes
    off, and a primer draw that changes nothing) and only then switches two-sided
    stencil on; GL's answer is stencil2_ext's"""
    fns = functions(_src("glprobe_tests_stencil2.c"))
    body = fns["gpt_stencil2_ext_fallback"]
    order = [body.index(s) for s in ("prepass(0)", "glEnable(GL_COLOR_LOGIC_OP)", "glLogicOp(GL_XOR)",
                                     "gp_rect(0, 0, 256, 256, 0.95f)", "two_sided_state(0, &df_front, &df_back)",
                                     "draw_rects(VOL, 8)", "glDisable(GL_COLOR_LOGIC_OP)", "gp_grab_stencil()")]
    assert order == sorted(order), order
    # the primer is behind every band (0.3..0.9) and KEEPs: it changes nothing
    assert "glStencilOp(GL_KEEP, GL_KEEP, GL_KEEP);" in body
    assert "expect_stencil(g_want, VOL, 8, &df_front, &df_back, 0)" in body
    # colour writes are off during the volume (prepass): the logic op changes no pixel
    assert "glColorMask(GL_FALSE, GL_FALSE, GL_FALSE, GL_FALSE);" in fns["prepass"]
    # every frame starts with the logic op off
    ds = functions(_src("glprobe.c"))["default_state"]
    assert "glDisable(GL_COLOR_LOGIC_OP);" in ds and "glLogicOp(GL_COPY);" in ds
    h = _src("glprobe.h")
    assert "X(glLogicOp, void, (GLenum))" in h and "#define glLogicOp (gpgl.p_glLogicOp)" in h


def test_a_listed_palette_without_its_entry_point_fails_the_dot3_tests():
    """both paletted extensions listed and no glColorTableEXT is the ICD advertising what
    it lacks: a FAILURE (gp_need_fn), never a quiet switch to the RGBA8 normal map - our
    ICD draws an unpaletted map by another path entirely (r7's per-vertex term)"""
    body = functions(_src("glprobe_tests_dot3.c"))["normal_map_texture"]
    assert re.search(r'gp_has\("GL_EXT_shared_texture_palette"\) &&\s*'
                     r'gp_need_fn\(\(const void \*\)gpgl\.p_glColorTableEXT, "glColorTableEXT"\)', body)
    assert "gpgl.p_glColorTableEXT != NULL" not in body


def test_every_switch_is_paced():
    """the context's create/delete (a Glide ICD's fullscreen open/close) and --full's CDS
    in and out all go through vcr_pace.h, and focus loss ends the run"""
    c = _src("glprobe.c")
    fns = functions(c)
    for fn, call in (("set_mode", "ChangeDisplaySettingsA(&dm, CDS_FULLSCREEN)"),
                     ("restore_mode", "ChangeDisplaySettingsA(NULL, 0)"),
                     ("make_context", "p_wglCreateContext(g_dc)"),
                     ("release_context", "p_wglDeleteContext(g_rc)")):
        body = fns[fn]
        assert body.index("vcr_pace_before_switch()") < body.index(call), fn
        assert "vcr_pace_after" in body[body.index(call):], fn
    # a deactivation while a mode is held stamps the unpaced switch and ends the run -
    # after the window HAD the foreground, or (the review of 2026-12-16) once
    # wglCreateContext has been CALLED, foreground or not: XP's foreground lock may refuse
    # SetForegroundWindow and DirectDraw's hook does not care. Only one BEFORE the context
    # in a window that never had the foreground (Wine maps a --full popup that way) is
    # logged, not a loss
    assert re.search(r"if \(w\)\s*g_active = 1;\s*if \(!w && g_held && \(g_active \|\| g_ctx_begun\)\) \{\s*"
                     r"(/\*.*?\*/\s*)?vcr_pace_mark\(\);\s*(/\*.*?\*/\s*)?if \(!g_teardown\)\s*"
                     r"g_focus_lost = 1;", c, re.S)
    mk = fns["make_context"]
    assert mk.index("vcr_pace_before_switch()") < mk.index("g_ctx_begun = 1;") < mk.index("p_wglCreateContext(")
    assert c.count("g_ctx_begun = 1;") == 1
    # ... and the RESULT says whether the window ever had the foreground, said or failed early
    assert 'g_active ? ",\\"had_foreground\\":true" : ",\\"had_foreground\\":false"' in fns["say_result"]
    assert "had_foreground" in fns["fail_early"]
    # ... and the teardown flag is raised before the first paced release, never earlier
    body = c[c.index("teardown:\n"):]
    assert body.index("g_teardown = 1;") < body.index("release_context()")
    assert c.count("g_teardown = 1;") == 1
    assert "#include \"vcr_pace.h\"" in c


def test_named_tests_run_in_their_own_mode():
    """`glprobe render --tests a,b` runs correctness tests and refuses perf ones, `perf
    --tests` the reverse. The first build had the comparison inverted - every named
    correctness test was 'NOT RUN' in render mode (found by glprobe_wine.sh's dll_route
    and full scenarios, 2026-12-16)"""
    c = _src("glprobe.c")
    assert '(strcmp(g_mode, "perf") == 0) != ((t->flags & GP_PERF) != 0)' in c
    assert '!strcmp(g_mode, "perf") != !(t->flags & GP_PERF)' not in c
    # and the Wine reference runs named tests in render mode, both routes
    w = _src("glprobe_wine.sh")
    assert "run dll_route render --dll opengl32.dll --tests" in w
    assert "run full render --full --res 640x480 --tests" in w


def test_a_dll_left_by_an_earlier_run_is_removed(monkeypatch, tmp_path):
    """the loader looks in glprobe's directory before system32 - for the system ICD's
    own imports too - so a glide3x.dll an earlier --stage left there would become this
    run's Glide: every DLL this run does not stage is deleted before the launch"""
    gr = runner()
    box = FakeBox(files=["glide3x.dll", "retrogl.dll", "old.log"])
    local = tmp_path / "myglide.dll"
    local.write_bytes(b"MZ glide")
    rc, a = run_with(gr, monkeypatch, box, tmp_path / "out", "--stage", f"{local}:glide3x.dll")
    deletes = [c for c in box.cmds if c.startswith("DELETE") and c.endswith(".dll")]
    assert deletes == [r"DELETE C:\vcr\glprobe\retrogl.dll"], deletes
    up = [c for c in box.cmds if c.startswith("UPLOAD") and c.endswith("glide3x.dll")]
    assert up and box.cmds.index(deletes[0]) < box.cmds.index(up[0])
    assert box.cmds.index(up[0]) < next(i for i, c in enumerate(box.cmds) if c.startswith("LAUNCH"))
    rec = json.loads((tmp_path / "out" / "result.json").read_text())
    assert rec["removed_dlls"] == ["retrogl.dll"]
    assert rec["staged"]["glide3x.dll"]["md5"] == hashlib.md5(b"MZ glide").hexdigest()
    assert rc == 0


# ======================================================================================
# the review of 2026-12-16: AA, how a run ended, the reap, the gate's blind spots
# ======================================================================================
def test_an_armed_aa_or_a_risky_glide_value_refuses_the_run(monkeypatch, tmp_path):
    """glprobe reads the LFB back in every test, and an LFB read in a multi-chip AA mode
    froze .124 (cfg 3, 2026-09-26): the runner refuses - before anything is uploaded -
    while Diag\\SliAA is armed, while Diag\\SliAALive records an AA session that never
    ended, or while a glide registry key holds an AA configuration (or another RISKY_ENV
    value) the run does not shadow; and a key it cannot READ is unknown, never "nothing
    armed". An absent key - "Cannot open key: error 0", .124's real answer - is absent"""
    gr = runner()

    def go(name, **kw):
        box = FakeBox(**kw)
        rc, _ = run_with(gr, monkeypatch, box, tmp_path / name)
        return rc, box

    # .124 as it is (cfg 5, Diag disarmed, the other glide keys absent with "error 0"): runs
    rc, box = go("ok")
    assert rc == 0 and box.launched
    rec = json.loads((tmp_path / "ok" / "result.json").read_text())
    assert rec["registry"]["Diag"]["SliAA"] == 0 and rec["registry"][f"HKLM\\{GLIDE_3DFXVS}"]
    assert rec["registry"][f"HKCU\\{GLIDE_3DFXVS}"] == "absent"
    for name, reg in (("sliaa", {**BOX_124_REGISTRY, ("HKLM", DIAG_KEY): {"SliAA": 1, "SliAALive": 0}}),
                      ("live", {**BOX_124_REGISTRY, ("HKLM", DIAG_KEY): {"SliAA": 0, "SliAALive": 1}}),
                      ("cfg7", {**BOX_124_REGISTRY, ("HKLM", GLIDE_3DFXVS): {"SSTH3_SLI_AA_CONFIGURATION": "7"}}),
                      ("cfg3hkcu", {**BOX_124_REGISTRY, ("HKCU", GLIDE_3DFXVS): {"SSTH3_SLI_AA_CONFIGURATION": "3"}}),
                      ("class", {**BOX_124_REGISTRY, ("HKLM", GLIDE_CLASS_KEY): {"SSTH3_SLI_AA_CONFIGURATION": "8"}}),
                      ("lfbread", {**BOX_124_REGISTRY, ("HKLM", GLIDE_3DFXVS): {"RETRO_GLIDE_AA_LFB_READ": "1"}}),
                      ("clock", {**BOX_124_REGISTRY, ("HKLM", GLIDE_3DFXVS): {"SSTH3_MEMCLOCK": "200"}})):
        rc, box = go(name, registry=reg)
        assert rc == 2, name
        assert not any(c.startswith(("UPLOAD", "LAUNCH", "MKDIR")) for c in box.cmds), (name, box.cmds)
    # a glide key that does not ANSWER is unknown: refused
    rc, box = go("unread", reg_fail=[("HKLM", GLIDE_3DFXVS)])
    assert rc == 2 and not box.launched
    # no HWPROFILE and no class key list: which display-class key is live is unknown
    rc, box = go("nohw", hwprofile=None)
    assert rc == 2 and not box.launched
    # an AA value shadowed by a safe --env value (hwcGetenv reads the environment first) runs
    reg = {**BOX_124_REGISTRY, ("HKLM", GLIDE_3DFXVS): {"SSTH3_SLI_AA_CONFIGURATION": "7"}}
    box = FakeBox(registry=reg)
    rc, _ = run_with(gr, monkeypatch, box, tmp_path / "shadow", "--env", "SSTH3_SLI_AA_CONFIGURATION=5")
    assert rc == 0 and box.launched
    # the old reader called every "Cannot open key" but "error 2" unknown: .124 says "error 0"
    assert 'startswith("Cannot open key")' in functions_py(_src("glprobe_run.py"))["reg_values"]


def functions_py(src):
    """{name: body} of a Python file's top-level (async) functions"""
    out, starts = {}, list(re.finditer(r"^(?:async )?def (\w+)\(", src, re.M))
    for i, m in enumerate(starts):
        out[m.group(1)] = src[m.start():starts[i + 1].start() if i + 1 < len(starts) else len(src)]
    return out


def test_aa_settings_in_env_are_refused_and_the_batch_pins_the_lfb_read_off():
    """--env SSTH3_SLI_AA_CONFIGURATION=7 / RETRO_GLIDE_AA_LFB_READ=1 (the review
    demonstrated both riding into run.bat) are refused without --allow-risky-env NAME; the
    configurations without AA are not. The batch PINS RETRO_GLIDE_AA_LFB_READ=0 (as
    glidelab.exe does - an inherited 1 must never reach a program that reads the LFB in
    every test) and removes every other risky and refresh name the run does not set"""
    gr = runner()
    for env in ("SSTH3_SLI_AA_CONFIGURATION=7", "SSTH3_SLI_AA_CONFIGURATION=1", "RETRO_GLIDE_AA_LFB_READ=1",
                "FX_GLIDE_AA_SAMPLE=4", "FX_GLIDE_A0_READ_ABORT=1", "H3_MEM_CLOCK=166"):
        why = gr.arg_refusal(args(gr, "--env", env))
        assert why and "--allow-risky-env" in why, env
        assert gr.arg_refusal(args(gr, "--env", env, "--allow-risky-env", env.split("=")[0])) is None, env
    for env in ("SSTH3_SLI_AA_CONFIGURATION=5", "SSTH3_SLI_AA_CONFIGURATION=0", "RETRO_GLIDE_AA_LFB_READ=0",
                "RETRO_GLIDE_AA_LFB_READ=", "RETROGL_EMULATE=all"):
        assert gr.arg_refusal(args(gr, "--env", env)) is None, env
    assert "not one of" in gr.arg_refusal(args(gr, "--allow-risky-env", "RETROGL_EMULATE"))
    a = args(gr, "--env", "RETROGL_EMULATE=all")
    bat = gr.launch_batch(a, gr.lab_args(a, "l", "r", None), r"C:\vcr\glprobe\done.txt").decode()
    lines = bat.split("\r\n")
    run = next(i for i, l in enumerate(lines) if l.startswith("glprobe.exe"))
    assert lines.index('set "RETRO_GLIDE_AA_LFB_READ=0"') < run
    for name in set(gr.RISKY_ENV) | set(gr.REFRESH_ENV):
        if name != "RETRO_GLIDE_AA_LFB_READ":
            assert lines.index(f'set "{name}="') < run, name
    # a name the run gives itself is set once, to its value
    a = args(gr, "--env", "SSTH3_SLI_AA_CONFIGURATION=5")
    bat = gr.launch_batch(a, gr.lab_args(a, "l", "r", None), "d").decode()
    assert bat.count("SSTH3_SLI_AA_CONFIGURATION") == 1 and 'set "SSTH3_SLI_AA_CONFIGURATION=5"' in bat


def test_a_crash_in_the_release_is_not_a_pass(monkeypatch, tmp_path):
    """glprobe says its RESULT before wglDeleteContext (stage before_release) and again,
    last, after it. A crash in the ICD's or Glide's close leaves a RESULT full of passes
    and done.txt `rc=-1073741819` (0xC0000005): the review of 2026-12-16 demonstrated the
    runner exiting 0 on exactly that. done.txt's code is now held against the RESULT"""
    gr = runner()
    passing = {**DONE_RESULT, "tests": [{"name": "clear", "status": "pass"}], "stage": "before_release"}
    box = FakeBox(result=passing, rc="rc=-1073741819")
    rc, a = run_with(gr, monkeypatch, box, tmp_path / "crash")
    rec = json.loads((tmp_path / "crash" / "result.json").read_text())
    assert rc == 1 and "abnormally" in rec["ended"] and "0xC0000005" in rec["ended"]
    assert "ended abnormally" in rec["result"]["error"]
    # the same RESULT said to the end, then a crash at exit (a DLL's detach): not a pass either
    box = FakeBox(result={**passing, "stage": "done"}, rc="rc=-1073741819")
    assert run_with(gr, monkeypatch, box, tmp_path / "exit")[0] == 1
    # the cases glprobe really ends with are consistent
    b = args(gr)
    ok = {**DONE_RESULT, "tests": [{"name": "clear", "status": "pass"}]}
    assert gr.end_problem(b, ok, "rc=0") is None
    assert gr.end_problem(b, {**ok, "fail": 1}, "rc=1") is None
    assert gr.end_problem(b, {**ok, "focus_lost": True}, "rc=5") is None
    assert gr.end_problem(b, {**ok, "closed": True}, "rc=6") is None
    assert gr.end_problem(b, {**ok, "stage": "teardown_refused", "error": "x"}, "rc=4") is None
    assert gr.end_problem(b, {"mode": "render", "error": "no window"}, "rc=3") is None
    assert gr.end_problem(b, ok, None) is None             # no done.txt: the wait said why
    # ... and the ones it does not
    assert gr.end_problem(b, ok, "rc=1")                    # exit 1 with nothing failed
    assert gr.end_problem(b, {**ok, "fail": 1}, "rc=0")     # exit 0 with a failure
    assert gr.end_problem(b, {**ok, "stage": "before_release"}, "rc=0")
    assert gr.end_problem(b, ok, "rc=5") and gr.end_problem(b, ok, "rc=4")
    assert gr.end_problem(b, ok, "rc=3221225477")           # the unsigned spelling
    assert gr.end_problem(b, ok, "garbage")
    assert gr.rc_of("rc=-1073741819\r\n") == -1073741819


def test_a_glprobe_that_outlives_wm_close_is_reaped_by_pid(monkeypatch, tmp_path, capsys):
    """the runner's only recovery for a glprobe that ignores WM_CLOSE: `reap --pid N` (or
    --reap on the run) - `vcrctl pace-kill` BY PID, paced and stamped. vcr_pace.h's
    pace-kill list did not name glprobe.exe until 2026-12-16, so vcrctl refused it and
    --reap could never work: the list names it now, and an OLD vcrctl.exe's refusal is
    said, with what to deploy"""
    gr = runner()
    # --reap on the run: the glprobe it launched (4242) is pace-killed, nothing else
    box = FakeBox(procs=["explorer.exe"], finish=False)
    rc, _ = run_with(gr, monkeypatch, box, tmp_path / "reap", "--reap")
    kills = [c for c in box.cmds if "pace-kill" in c]
    assert kills == [rf"EXECW {gr.ms.PACE_KILL_EXECW_S} C:\vcr\vcrctl.exe pace-kill 4242"], kills
    assert not any("taskkill /f" in c.lower() or c.startswith("PROCKILL") for c in box.cmds)
    rec = json.loads((tmp_path / "reap" / "result.json").read_text())
    assert rec["still_running"] == [4242] and rec["cleanup"]["gone"] and rc == 1
    # `reap --pid N` on its own: only that pid, only a glprobe.exe
    box = FakeBox(procs=["glprobe.exe", "glprobe.exe", "notepad.exe"])
    monkeypatch.setattr(gr, "call", box.call)
    monkeypatch.setattr(gr.ms, "PACE_FLOOR_S", 0)
    assert gr.main(["192.168.1.124", "reap", "--pid", "101"]) == 0
    assert [c for c in box.cmds if "pace-kill" in c][-1].endswith("pace-kill 101")
    assert 100 not in box.killed and 101 in box.killed
    assert gr.main(["192.168.1.124", "reap", "--pid", "102"]) == 2      # notepad: not ours
    assert gr.main(["192.168.1.124", "reap"]) == 2                       # no --pid
    # a vcrctl.exe built before glprobe.exe joined the list: said, with the remedy
    box = FakeBox(procs=["glprobe.exe"], old_vcrctl=True)
    monkeypatch.setattr(gr, "call", box.call)
    assert gr.main(["192.168.1.124", "reap", "--pid", "100"]) == 1
    assert "predates glprobe.exe" in capsys.readouterr().out
    # vcr_pace.h's list itself (tests/native/test_vcr_kmd_pace.c pins its behaviour)
    pace = _src("vcr_pace.h")
    lst = re.search(r"vcr_pace_kill_images\[\] = \{(.*?)\};", pace, re.S).group(1)
    assert '"glprobe.exe"' in lst


def test_tests_and_hide_ext_are_plain_names():
    """--tests and --hide-ext ride in the batch line: `--tests 'clear&calc'` ran calc after
    glprobe and recorded ITS exit code (the review of 2026-12-16)"""
    gr = runner()
    for bad in ("clear&calc", "clear|x", "a>b", "a^b", "a%b", "clear calc", "clear,", ",clear", "a,,b"):
        assert gr.arg_refusal(args(gr, "--tests", bad)), bad
        assert gr.arg_refusal(args(gr, "--hide-ext", bad)), bad
    for ok in ("clear", "clear,flat,dot3_tex2_rgb8"):
        assert gr.arg_refusal(args(gr, "--tests", ok)) is None
    assert gr.arg_refusal(args(gr, "--hide-ext", "all")) is None
    assert gr.arg_refusal(args(gr, "--hide-ext", "GL_EXT_paletted_texture,GL_ARB_multitexture")) is None


def test_expect_lets_a_known_defect_through_and_catches_its_disappearance():
    """two rows encode ICD 0.1.93 r10 defects (dot3_ambient_spread, stencil2_ext_fallback):
    without --expect every run on the card exits 1 and a NEW regression looks like
    yesterday's. --expect TEST=STATUS: 0 when only the expected rows deviate - 1 when an
    expectation is not borne out (a prediction that was wrong is news), or anything else fails"""
    gr = runner()
    res = {**DONE_RESULT, "fail": 1, "tests": [{"name": "dot3_tex2", "status": "pass"},
                                               {"name": "dot3_ambient_spread", "status": "fail"}]}
    assert gr.exit_code(args(gr), res) == 1
    a = args(gr, "--expect", "dot3_ambient_spread=fail")
    assert gr.exit_code(a, res) == 0
    assert gr.expectations(a, res) == (["dot3_ambient_spread=fail"], [])
    # a new failure is still a failure
    res2 = {**res, "fail": 2, "tests": res["tests"] + [{"name": "dot3_tex2_rgb8", "status": "fail"}]}
    assert gr.exit_code(a, res2) == 1
    # the defect gone: the prediction was wrong - exit 1, said
    res3 = {**res, "fail": 0, "tests": [{"name": "dot3_ambient_spread", "status": "pass"}]}
    assert gr.exit_code(a, res3) == 1 and gr.expectations(a, res3)[1]
    # an expected NOT_DRAWN for a named test (RETROGL_DOT3=draw drops the flat map)
    b = args(gr, "--tests", "dot3_flatmap,dot3_tex2", "--expect", "dot3_flatmap=not_drawn")
    res4 = {**DONE_RESULT, "tests": [{"name": "dot3_flatmap", "status": "not_drawn"},
                                     {"name": "dot3_tex2", "status": "pass"}]}
    assert gr.named_not_run(b, res4) == [] and gr.exit_code(b, res4) == 0
    # an error is never excused
    assert gr.exit_code(a, {**res, "error": "x"}) == 1 and gr.exit_code(a, {**res, "halt": "x"}) == 1
    for bad in ("x", "x=passed", "a b=pass", "x=pass,y=fail"):
        assert gr.arg_refusal(args(gr, "--expect", bad)), bad
    assert gr.arg_refusal(args(gr, "--expect", "x=pass", "--expect", "x=fail"))


def test_the_res_is_a_glide_resolution_and_full_is_gated_in_every_depth():
    """a Glide ICD opens the SMALLEST Glide resolution the client fits at the refresh the
    driver lists for the CLIENT's size (fxBestResolution / fxBestRefresh) - --res 1280x768
    would open 1280x960 at 1280x768's rate, a mode the gate never checked; and
    fxBestRefresh scans EVERY depth, so --full is gated at --bpp (the CDS) and in any depth
    (the ICD)"""
    gr = runner()
    assert "not a Glide resolution" in gr.arg_refusal(args(gr, "--res", "1280x768"))
    assert "not a Glide resolution" in gr.arg_refusal(args(gr, "--res", "1024x600", "--full"))
    assert gr.arg_refusal(args(gr, "--res", "1280x768", "--no-switch-expected")) is None
    for ok in ("640x480", "800x600", "1024x768", "1280x960", "1600x1200"):
        assert gr.arg_refusal(args(gr, "--res", ok)) is None, ok
    # the table is the ICD fork's fxResolutions inside --res's range
    icd = {(320, 200), (320, 240), (400, 256), (512, 384), (640, 200), (640, 350), (640, 400), (640, 480),
           (800, 600), (960, 720), (856, 480), (512, 256), (1024, 768), (1280, 1024), (1600, 1200),
           (400, 300), (1152, 864), (1280, 960), (1600, 1024), (1792, 1344), (1856, 1392), (1920, 1440),
           (2048, 1536), (2048, 2048)}
    assert gr.GLIDE_RES == {(w, h) for w, h in icd if 256 <= w <= 2048 and 256 <= h <= 1536}
    assert gr.gate_specs(args(gr), 640, 480) == [(640, 480, 32, True)]
    assert gr.gate_specs(args(gr, "--full", "--bpp", "16"), 640, 480) == [(640, 480, 16, False),
                                                                           (640, 480, 16, True)]


def test_a_refresh_override_is_folded_into_the_gate():
    """our Glide opens at FX_GLIDE_REFRESH whatever the ICD asks (hwcInitVideo, through
    hwcGetenv: the environment, else the glide registry - .124 held 75 there until
    2026-09-29); the ICD's own overrides are snapped down to a Glide rate. Every such rate
    is gated too, and a value that is not a plain rate is refused"""
    gr = runner()
    assert gr.fixed_refreshes(args(gr)) == {}
    assert gr.fixed_refreshes(args(gr, "--env", "FX_GLIDE_REFRESH=75")) == {75: "--env FX_GLIDE_REFRESH"}
    assert gr.fixed_refreshes(args(gr), {75, 85}) == {75: "FX_GLIDE_REFRESH in a glide registry key",
                                                      85: "FX_GLIDE_REFRESH in a glide registry key"}
    # --env FX_GLIDE_REFRESH shadows the registry; it beats the ICD's own
    assert list(gr.fixed_refreshes(args(gr, "--env", "FX_GLIDE_REFRESH=60", "--env",
                                        "FX_GLIDE_REFRESH_RATE=120"), {75})) == [60]
    assert list(gr.fixed_refreshes(args(gr, "--env", "SSTV2_REFRESH_RATE=119"))) == [100]   # snapped down
    assert list(gr.fixed_refreshes(args(gr, "--env", "MESA_FX_REFRESH=50"))) == [60]
    for hz, want in ((121, 120), (85, 85), (84, 80), (73, 72), (59, 60)):
        assert gr.snap_rate(hz) == want, hz
    for bad in ("FX_GLIDE_REFRESH=75Hz", "FX_GLIDE_REFRESH=0", "MESA_FX_REFRESH=9", "FX_GLIDE_REFRESH_RATE=1000"):
        assert gr.arg_refusal(args(gr, "--env", bad)), bad
    assert gr.arg_refusal(args(gr, "--env", "FX_GLIDE_REFRESH=")) is None
    assert gr.hz_value("75") == 75 and gr.hz_value("75 Hz") is None and gr.hz_value("0") is None
    # the run folds them into the gate's mode list and refuses one the monitor cannot prove
    body = functions_py(_src("glprobe_run.py"))["run_box"]
    assert "fixed_refreshes(a, reg_hz)" in body and "ms.out_of_range(extra, rng, calc)" in body
    assert "gate_specs(a, w, h)" in body


def test_the_mode_check_halts_what_nobody_gated():
    """the mode the context really opened (mode_during) against the gated ones, by timing:
    a gated one is quiet, another one inside the monitor a NOTE, one outside it - or any
    screen taken under --no-switch-expected, or by a window that never had the foreground -
    a HALT"""
    gr = runner()
    rng = {"monitor": "m", "h_khz": [30, 96], "v_hz": [50, 160], "pixclk_khz": 230000}
    calc = {"640x480x16@85": {"hkhz_x1000": 43269, "vhz_x1000": 85008, "khz": 36000},
            "640x480x32@200": {"hkhz_x1000": 101000, "vhz_x1000": 200000, "khz": 80000}}
    a = args(gr)

    def res(hz, bpp=32, took=True, fg=True):
        return {"mode_during": {"w": 640, "h": 480, "bpp": bpp, "hz": hz}, "took_screen": took,
                "had_foreground": fg}
    gated = ["640x480x32@85"]
    assert gr.mode_check(a, res(85), gated, rng, calc)[0] is None
    assert gr.mode_check(a, res(85, bpp=16), gated, rng, calc)[0] is None     # same timing
    halt, rep = gr.mode_check(a, res(200), gated, rng, calc)
    assert halt and rep["verdict"] == "HALT"
    halt, rep = gr.mode_check(a, res(75), gated, rng, calc)                    # no timing known
    assert halt
    assert gr.mode_check(a, res(85, fg=False), gated, rng, calc)[0]           # never had the foreground
    assert gr.mode_check(a, res(85, took=False, fg=False), gated, rng, calc)[0] is None
    assert gr.mode_check(args(gr, "--no-switch-expected"), res(85), None, None, None)[0]
    assert gr.mode_check(a, {"took_screen": True}, gated, rng, calc)[0] is None   # nothing to judge


def test_a_lost_context_cannot_spin_glprobe_for_ever():
    """`while (glGetError() != GL_NO_ERROR);` (begin_test, query_context) spun for ever on
    an ICD whose errors never clear - a mode held, no message pumped, so WM_CLOSE could not
    end it either. Every drain is bounded now, and errors that never clear fail the test
    and END the run (a lost context), or end it before any test"""
    c = _src("glprobe.c")
    code = re.sub(r"/\*.*?\*/", "", c, flags=re.S)  # the code, not the comments that quote it
    assert not re.search(r"while\s*\(\s*glGetError\(\)\s*!=\s*GL_NO_ERROR\s*\)\s*;", code)
    for m in re.finditer(r"while\s*\(([^)]*glGetError[^;{]*)\)", code):
        assert "<" in m.group(1), m.group(0)            # every loop over it has a bound
    fns = functions(c)
    assert re.search(r"for \(n = 0; n < GP_ERR_DRAIN; n\+\+\)\s*if \(glGetError\(\) == GL_NO_ERROR\)\s*"
                     r"return 1;\s*return 0;", fns["drain_gl_errors"])
    assert "#define GP_ERR_DRAIN 16" in c
    assert "if (!drain_gl_errors())" in fns["begin_test"] and "g_gl_lost = 1;" in fns["begin_test"]
    assert "if (!drain_gl_errors())\n        return 0;" in fns["query_context"]
    assert "if (!query_context())" in fns["main"]
    assert "!g_gl_lost" in fns["gp_running"] and "if (!g_gl_lost)" in fns["run_one"]
    assert "g_gl_lost" in fns["say_result"]


def test_the_default_run_takes_no_software_path_of_our_icd():
    """the review of 2026-12-16: the first silicon run must not be the first use of the
    ICD's software span path on the 4-chip board (Mesa's swrast writing the aux buffer
    through Glide LFB write locks). The two rows that send our ICD there are named-only
    (GP_EXPLICIT), and both references run them in a run of their own"""
    rows = {n: f for n, _, f in table_rows()}
    for n in ("stencil2_ext_order", "stencil2_ext_fallback"):
        assert rows[n] == "GP_EXPLICIT", n
    # every OTHER correctness row is in the default run (what the references validate)
    for n, f in rows.items():
        if n not in ("stencil2_ext_order", "stencil2_ext_fallback"):
            assert "GP_DEFAULT" in f or "GP_PERF" in f, n
    # no default row turns a logic op on (FX_FALLBACK_LOGICOP) or two-sided state that does
    # not commute (stencil2_ext_order's REPLACE / saturating INCR, DECR)
    for area in AREAS:
        fns = functions(_src(f"glprobe_tests_{area}.c"))
        for n, f in rows.items():
            if f != "GP_EXPLICIT" and f"gpt_{n}" in fns:
                assert "GL_COLOR_LOGIC_OP" not in reach(fns, f"gpt_{n}") or n == "masks", n
    w, m = _src("glprobe_wine.sh"), _src("glprobe_mesaref.sh")
    assert "run explicit render --tests stencil2_ext_order,stencil2_ext_fallback" in w
    assert "run mesa_explicit - render --tests stencil2_ext_order,stencil2_ext_fallback" in m


def test_a_bump_pass_draws_one_pipeline_run_a_cell():
    """our ICD gives a DOT3 bump draw ONE palette per tnl pipeline run (fxvb.c
    fxCheckTexSizes -> fxsetup.c fxd3PaletteForDraw: the mean light of the run). Sixteen
    glBegin/glEnd cells with no state change between them are ONE run in Mesa 6.2's tnl -
    the constant-light tests would have drawn one palette for sixteen lights on the card,
    errors that read as an ICD regression. Each cell is now drawn as DOOM 3 draws a surface:
    its own arrays and its own glDrawElements (cells_draw), and glprobe_mesaref.sh COUNTS
    the runs on the ICD's own core: 16 runs of 4 vertices a bump pass, 1 run of 64 for a
    _varying twin (one draw by design)"""
    src = _src("glprobe_tests_dot3.c")
    fns = functions(src)
    assert "bump_cells" not in src
    cd = fns["cells_draw"]
    assert re.search(r"for \(c = 0; c < 16; c\+\+\) \{\s*glVertexPointer\(.*?"
                     r"glDrawElements\(GL_TRIANGLES, 6, GL_UNSIGNED_INT, idx\);\s*\}", cd, re.S)
    assert "glBegin" not in cd
    for fn in ("tex2_run", "ambient_run", "gpt_dot3_flatmap", "interaction_geometry"):
        assert "cells_draw(" in fns[fn], fn
        assert "glBegin" not in fns[fn], fn
    # the client-array entry point it needs is gated (an ICD that lists multitexture
    # without it FAILS, gp_need_fn)
    assert 'gp_need_fn((const void *)gpgl.p_glClientActiveTextureARB, "glClientActiveTextureARB")' \
        in fns["bump_need"]
    assert "if (!bump_need())" in fns["interaction_run"]
    # the reference counts every DOT3 bump row's runs
    sh = _src("glprobe_mesaref.sh")
    rows = dict((n, (int(r), int(v))) for n, r, v in re.findall(
        r"(dot3_\w+):(\d+):(\d+)", re.search(r'DOT3_ROWS="([^"]*)"', sh, re.S).group(1)))
    dot3 = [n for n, a, _ in table_rows() if a == "dot3" and n not in ("dot3_primary", "dot3_rgba")]
    assert sorted(rows) == sorted(dot3), (sorted(rows), sorted(dot3))
    for n, want in rows.items():
        assert want == ((1, 64) if n.endswith("_varying") else (16, 4)), n
    assert "run mesa_runs_\\$t - render --tests \\$t" in sh


def test_the_gate_checks_every_mode_the_context_may_open(monkeypatch, tmp_path, capsys):
    """run_box through the monitor gate (fullscreen_gate stubbed with a monitor and the
    driver's modes): --full hands it the CDS's spec AND the any-depth one; a refresh the
    ICD is told to open at - here FX_GLIDE_REFRESH in .124's 3dfxvs glide key - is gated
    too, and refused when the monitor cannot be proven to take it; the record keeps every
    gated mode, and the context's real mode is held against all of them"""
    gr = runner()
    rng = {"monitor": "m", "h_khz": [30, 96], "v_hz": [50, 160], "pixclk_khz": 230000}
    calc = {"640x480x32@120": {"hkhz_x1000": 61000, "vhz_x1000": 120000, "khz": 52000},
            "640x480x32@75": {"hkhz_x1000": 37500, "vhz_x1000": 75000, "khz": 31500},
            "640x480x32@200": {"hkhz_x1000": 101000, "vhz_x1000": 200000, "khz": 80000}}
    seen = []

    async def gate(call, tool, specs, saved=None, checked=False):
        seen.append(specs)
        return rng, calc, [f"{w}x{h}x{b}@120" for w, h, b, _ in specs], None
    monkeypatch.setattr(gr.ms, "fullscreen_gate", gate)

    def go(name, reg=None, extra=(), result=None):
        box = FakeBox(registry=reg, result=result)
        monkeypatch.setattr(gr, "call", box.call)
        monkeypatch.setattr(gr, "POLL_S", 0)
        monkeypatch.setattr(gr.ms, "switch_s", lambda pace=0: 0)
        a = args(gr, "--timeout", "0", "--outdir", str(tmp_path / name), *extra)
        rc = asyncio.run(gr.run_box(a))
        rec = json.loads((tmp_path / name / "result.json").read_text()) if (tmp_path / name).exists() else None
        return rc, box, rec

    rc, box, rec = go("plain")
    assert rc == 0 and seen[-1] == [(640, 480, 32, True)] and rec["gated_modes"] == ["640x480x32@120"]
    rc, box, rec = go("full", extra=("--full",))
    assert seen[-1] == [(640, 480, 32, False), (640, 480, 32, True)]
    # .124's old FX_GLIDE_REFRESH=75: gated as well, inside the monitor - runs
    reg75 = {**BOX_124_REGISTRY, ("HKLM", GLIDE_3DFXVS): {"SSTH3_SLI_AA_CONFIGURATION": "5",
                                                          "FX_GLIDE_REFRESH": "75"}}
    during = {**DONE_RESULT, "mode_during": {"w": 640, "h": 480, "bpp": 32, "hz": 75}, "took_screen": True}
    rc, box, rec = go("reg75", reg=reg75, result=during)
    assert rc == 0, rec
    assert rec["gated_modes"] == ["640x480x32@120", "640x480x32@75"] and rec["fixed_refresh"] == {
        "75": "FX_GLIDE_REFRESH in a glide registry key"}
    assert rec["mode_check"]["verdict"] == "a gated mode"
    # 200 Hz in --env: not provably inside the monitor - refused before anything is uploaded
    rc, box, rec = go("env200", extra=("--env", "FX_GLIDE_REFRESH=200"))
    assert rc == 2 and not box.launched and not any(c.startswith("UPLOAD") for c in box.cmds)
    assert "640x480x32@200" in capsys.readouterr().out
    # the context opened a mode outside the monitor: the run HALTS (and exits 1)
    out = {**DONE_RESULT, "mode_during": {"w": 640, "h": 480, "bpp": 32, "hz": 200}, "took_screen": True}
    rc, box, rec = go("halt", result=out)
    assert rc == 1 and rec["mode_check"]["verdict"] == "HALT" and "halt" in rec["result"]


def _clone(name):
    """a shared fork clone (voodoo-cleanroom/build/<name>) here or in the main checkout -
    through git's common dir - or None"""
    own = REPO / "voodoo-cleanroom" / "build" / name
    if (own / ".git").exists():
        return own
    r = subprocess.run(["git", "-C", str(REPO), "rev-parse", "--path-format=absolute", "--git-common-dir"],
                       capture_output=True, text=True)
    cand = Path(r.stdout.strip()).parent / "voodoo-cleanroom" / "build" / name if r.returncode == 0 else None
    return cand if cand and (cand / ".git").exists() else None


def test_the_risky_and_refresh_names_are_what_the_stack_reads():
    """every name the runner refuses, pins, removes or gates is one the code on the box
    really reads - our Glide (fork 104fa84, the glide3x on .124) or the ICD (fork 26d6ee5):
    a misspelt name would be a guard that guards nothing. Needs the shared clones; SKIPS,
    loudly, without them"""
    gr = runner()
    glide, icd = _clone("retro3dfx-glide"), _clone("retro3dfx-gl")
    if glide is None or icd is None:
        pytest.skip("no shared fork clones (voodoo-cleanroom/build/retro3dfx-glide, -gl) - the names "
                    "were NOT checked against the code that reads them")

    def reads(clone, rev, path, name):
        r = subprocess.run(["git", "-C", str(clone), "grep", "-c", "-F", f'"{name}"', rev, "--", path],
                           capture_output=True, text=True)
        if r.returncode not in (0, 1):
            pytest.skip(f"{clone} has no {rev} - the names were NOT checked")
        return r.returncode == 0
    for name in sorted(gr.RISKY_ENV) + [gr.GLIDE_REFRESH]:
        assert reads(glide, "104fa84", "glide3x/h5", name), name
    for name in gr.REFRESH_ENV[1:]:
        assert reads(icd, "26d6ee5", "src/mesa/drivers/glide/fxapi.c", name), name
    # ... and the batch handles every one of them
    a = args(gr)
    bat = gr.launch_batch(a, gr.lab_args(a, "l", "r", None), "d").decode()
    for name in set(gr.RISKY_ENV) | set(gr.REFRESH_ENV):
        assert f'set "{name}=' in bat, name
    for env in ("FX_GLIDE_NUM_CHIPS=2", "SSTH3_DRAMINIT0=0x0c17a9e9", "FX_GLIDE_FORCE_OLD_AA=1"):
        assert "--allow-risky-env" in gr.arg_refusal(args(gr, "--env", env)), env
    assert gr.arg_refusal(args(gr, "--env", "FX_GLIDE_FORCE_OLD_AA=0")) is None


def test_skip_tests_is_the_default_run_without_some():
    """--skip-tests A,B runs glprobe.h's default run without A and B (masks at --bpp 16,
    where our ICD draws it in software): glprobe gets the list as its --tests, but a test of
    that run that SKIPS is not a named test that did not run. And no --tests list may be
    longer than glprobe.c's list_buf, which would cut it off mid-name"""
    gr = runner()
    a = args(gr, "--skip-tests", "masks", "--full", "--bpp", "16")
    assert gr.arg_refusal(a) is None
    la = gr.lab_args(a, "l", "r", None)
    got = la[la.index("--tests") + 1].split(",")
    rows = table_rows()
    assert got == [n for n, _, f in rows if "GP_DEFAULT" in f and n != "masks"]
    assert "stencil2_ext_order" not in got and "masks" not in got
    res = {**DONE_RESULT, "tests": [{"name": "stencil", "status": "skip"}, {"name": "flat", "status": "pass"}]}
    assert gr.named_not_run(a, res) == [] and gr.exit_code(a, res) == 0
    assert gr.arg_refusal(args(gr, "--skip-tests", "masks", "--tests", "clear"))
    assert gr.arg_refusal(args(gr, "--skip-tests", "stencil2_ext_order"))          # not in the run
    assert gr.arg_refusal(args(gr, "--skip-tests", "masks&calc"))
    assert "list_buf" in gr.arg_refusal(args(gr, "--tests", "a" * 1024))
    assert re.search(r"char list_buf\[%d\]" % (gr.TESTS_MAX + 1), _src("glprobe.c"))
    assert gr.table_rows() == rows
