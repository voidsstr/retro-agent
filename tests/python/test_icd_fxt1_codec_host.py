"""voodoo-cleanroom ICD 0.1.92 RETROGL_TEXCOMPRESS=force: Mesa 6.2's OWN FXT1
codec - the encoder force stores a plain level with, and the decoder a forced
level goes back through - built from the fork clone and run on the host.

fxtexcomp.h and fxddtex.c rest on three facts about that codec; this checks
each against the real code rather than a model:

* a level turned back is the picture the card showed: encode -> decode keeps a
  smooth (lightmap-like) image and a textured one close, and the decode is
  exact enough to tell every 8x4 block of a small level apart;
* fxt1_decode_1(texture, width, i, j) finds a texel's block as
  (j / 4) * (width / 8) + i / 8, so with the level's true width a level
  narrower than 8 texels and taller than 4 (4x8, 2x16: the small mipmaps of a
  tall texture) decodes row 4 and below from the first block row; the width
  rounded up to a whole block (fxtexcomp.h fxtc_fxt1_row_width, which
  fxtc_unforce_level hands it) decodes every level right;
* an in-place update of an FXT1 level cannot go through Mesa's FXT1 store:
  texstore_rgb_fxt1 encodes the sub-image as whole 8x4 blocks starting at the
  block _mesa_compressed_image_address() rounds its offset down to, so an
  update 4 texels in (an offset Mesa's 4-multiple check lets through) rewrites
  texels it was never given - why the force wrappers turn the level back
  first.

Mesa's codec assumes a 32-bit `unsigned long` (16-byte blocks of four, and
pointer arithmetic in it); the copy built here maps the data words to uint32_t
and the addresses to uintptr_t, nothing else. Skips loudly without a fork
clone carrying fxtexcomp.h, or without a host C compiler.
"""
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
CANDIDATES = (ROOT / "voodoo-cleanroom/build/retro3dfx-gl",
              Path("/home/voidsstr/development/retro-agent/voodoo-cleanroom/build/retro3dfx-gl"))

HARNESS = r'''
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>
#include "fxtexcomp.h"
int fxt1_encode(void *ctx, unsigned int width, unsigned int height, int srcFormat,
                const void *source, int srcRowStride, void *dest, int destRowStride);
void fxt1_decode_1(const void *texture, int width, int i, int j, unsigned char *rgba);

static double psnr(const unsigned char *src, const unsigned char *dst, int w, int h)
{
    double se = 0; int x, y, c;
    for (y = 0; y < h; y++) for (x = 0; x < w; x++) { unsigned char t[4];
        fxt1_decode_1(dst, (int) fxtc_fxt1_row_width((unsigned) w), x, y, t);
        for (c = 0; c < 3; c++) { double d = t[c] - src[(y * w + x) * 3 + c]; se += d * d; } }
    return se == 0 ? 99.0 : 10 * log10(255.0 * 255.0 / (se / (w * h * 3)));
}

int main(void)
{
    int w, h, x, y;
    /* 1: round trips of a smooth and a textured 64x64 RGB image */
    {
        static unsigned char src[64 * 64 * 3], dst[8 * 16 * 16];
        for (y = 0; y < 64; y++) for (x = 0; x < 64; x++) {
            src[(y * 64 + x) * 3 + 0] = (unsigned char) (100 + 60 * sin(x * 0.05) * cos(y * 0.04));
            src[(y * 64 + x) * 3 + 1] = (unsigned char) (90 + 50 * sin(x * 0.03 + 1));
            src[(y * 64 + x) * 3 + 2] = (unsigned char) (80 + 40 * cos(y * 0.06));
        }
        fxt1_encode(NULL, 64, 64, 0x1907, src, 64 * 3, dst, 8 * 16);
        printf("smooth %.1f\n", psnr(src, dst, 64, 64));
        for (y = 0; y < 64; y++) for (x = 0; x < 64; x++) {
            int c; for (c = 0; c < 3; c++)
                src[(y * 64 + x) * 3 + c] = (unsigned char) (128 + 60 * sin(x * 0.4 + c) * cos(y * 0.3 * (c + 1)));
        }
        fxt1_encode(NULL, 64, 64, 0x1907, src, 64 * 3, dst, 8 * 16);
        printf("textured %.1f\n", psnr(src, dst, 64, 64));
    }
    /* 2: every power-of-two level 1..64 a side, one flat colour per 8x4
     * block: which texels decode to another block's colour, with the true
     * width and with fxtc_fxt1_row_width() */
    for (w = 1; w <= 64; w <<= 1) for (h = 1; h <= 64; h <<= 1) {
        static unsigned char src[64 * 64 * 3], dst[8 * 16 * 16];
        int raw_bad = 0, round_bad = 0;
        for (y = 0; y < h; y++) for (x = 0; x < w; x++) {
            const int b = (y / 4) * 8 + x / 8;
            src[(y * w + x) * 3 + 0] = (unsigned char) (b * 37 % 256);
            src[(y * w + x) * 3 + 1] = (unsigned char) (255 - b * 53 % 256);
            src[(y * w + x) * 3 + 2] = (unsigned char) (b * 91 % 256);
        }
        memset(dst, 0, sizeof dst);
        fxt1_encode(NULL, w, h, 0x1907, src, w * 3, dst, ((w + 7) / 8) * 16);
        for (y = 0; y < h; y++) for (x = 0; x < w; x++) {
            unsigned char a[4], r[4]; int c;
            fxt1_decode_1(dst, w, x, y, a);
            fxt1_decode_1(dst, (int) fxtc_fxt1_row_width((unsigned) w), x, y, r);
            for (c = 0; c < 3; c++) {
                raw_bad |= abs(a[c] - src[(y * w + x) * 3 + c]) > 12;
                round_bad |= abs(r[c] - src[(y * w + x) * 3 + c]) > 12;
            }
        }
        printf("level %d %d raw %d round %d\n", w, h, raw_bad, round_bad);
    }
    /* 3: a 4x4 update 4 texels into a 16x8 FXT1 level through Mesa's FXT1
     * store: the block the store writes, and the texels it rewrote that the
     * update did not cover */
    {
        static unsigned char lvl[16 * 8 * 3], upd[4 * 4 * 3], dst[2 * 2 * 16];
        int touched = 0;
        for (y = 0; y < 8; y++) for (x = 0; x < 16; x++) {
            lvl[(y * 16 + x) * 3 + 0] = 200; lvl[(y * 16 + x) * 3 + 1] = 40; lvl[(y * 16 + x) * 3 + 2] = 40;
        }
        for (y = 0; y < 4; y++) for (x = 0; x < 4; x++) {
            upd[(y * 4 + x) * 3 + 0] = 20; upd[(y * 4 + x) * 3 + 1] = 220; upd[(y * 4 + x) * 3 + 2] = 20;
        }
        fxt1_encode(NULL, 16, 8, 0x1907, lvl, 16 * 3, dst, 2 * 16);
        /* texstore_rgb_fxt1 for dstXoffset 4: _mesa_compressed_image_address
         * gives block (4 / 8) = 0 of row 0, and fxt1_encode then encodes the
         * 4x4 source - padded to a whole 8x4 block - there */
        fxt1_encode(NULL, 4, 4, 0x1907, upd, 4 * 3, (unsigned char *) dst + ((0 / 4) * 2 + 4 / 8) * 16, 2 * 16);
        for (y = 0; y < 4; y++) for (x = 0; x < 4; x++) {   /* texels 0..3: never part of the update */
            unsigned char t[4];
            fxt1_decode_1(dst, 16, x, y, t);
            touched |= abs(t[0] - 200) > 12 || abs(t[1] - 40) > 12;
        }
        printf("subimage_rewrote_uncovered %d\n", touched);
    }
    return 0;
}
'''


def _clone():
    d = next((p for p in CANDIDATES if (p / "src/mesa/drivers/glide/fxtexcomp.h").is_file()), None)
    if d is None:
        pytest.skip("no retro3dfx-gl clone carrying fxtexcomp.h (branch retro3dfx-092) - Mesa's FXT1 "
                    "codec NOT exercised")
    return d


def _host_codec(clone):
    """texcompress_fxt1.c's codec (encoder + decoder) and texstore.c's
    _mesa_upscale_teximage2d, with only Mesa's 32-bit-long assumptions mapped"""
    src = (clone / "src/mesa/main/texcompress_fxt1.c").read_text(encoding="latin-1")
    ts = (clone / "src/mesa/main/texstore.c").read_text(encoding="latin-1")
    codec = src[src.index("/***************************************************************************\\\n"
                          " * FXT1 encoder"):]
    codec = codec.replace("unsigned long long", "@@ULL@@")
    for a, b in (("(unsigned long)cc", "(uintptr_t)cc"), ("(unsigned long)texture", "(uintptr_t)texture"),
                 ("unsigned long code", "uintptr_t code"),
                 ("static void (*decode_1[]) (unsigned long, int, unsigned char *)",
                  "static void (*decode_1[]) (uintptr_t, int, unsigned char *)")):
        assert a in codec, a
        codec = codec.replace(a, b)
    codec = codec.replace("unsigned long", "uint32_t").replace("@@ULL@@", "unsigned long long")
    up = re.search(r"void\s*\n_mesa_upscale_teximage2d \(.*?\n\}\n", ts, re.S)
    assert up, "_mesa_upscale_teximage2d not found"
    prelude = ("#include <stdint.h>\n#include <stdlib.h>\n#include <string.h>\n"
               "typedef unsigned char GLubyte; typedef GLubyte GLchan; typedef int GLint;\n"
               "typedef int GLsizei; typedef unsigned int GLuint; typedef void GLcontext;\n"
               "#define GL_RGB 0x1907\n#define GL_RGBA 0x1908\n"
               "#define RCOMP 0\n#define GCOMP 1\n#define BCOMP 2\n#define ACOMP 3\n"
               "#define MALLOC(x) malloc(x)\n#define FREE(x) free(x)\n#define ASSERT(x)\n"
               "#define COPY_4UBV(DST, SRC) memcpy((DST), (SRC), 4)\n")
    return prelude + up.group(0) + "\n" + codec


@pytest.fixture(scope="module")
def results(tmp_path_factory):
    clone = _clone()
    cc = shutil.which("gcc") or shutil.which("cc") or shutil.which("clang")
    if not cc:
        pytest.skip("no host C compiler - Mesa's FXT1 codec NOT exercised")
    d = tmp_path_factory.mktemp("fxt1")
    (d / "codec.c").write_text(_host_codec(clone))
    (d / "harness.c").write_text(HARNESS)
    exe = d / "harness"
    r = subprocess.run([cc, "-O1", "-w", "-I", str(clone / "src/mesa/drivers/glide"),
                        str(d / "codec.c"), str(d / "harness.c"), "-lm", "-o", str(exe)],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-2000:]
    out = subprocess.run([str(exe)], capture_output=True, text=True, timeout=120)
    assert out.returncode == 0, out.stderr
    return out.stdout


def test_a_level_turned_back_is_the_picture_the_card_showed(results):
    smooth = float(re.search(r"^smooth ([\d.]+)$", results, re.M).group(1))
    textured = float(re.search(r"^textured ([\d.]+)$", results, re.M).group(1))
    # FXT1 is lossy (4 bits a texel): close, not exact - a lightmap-smooth
    # image keeps 35 dB and more (41 measured), a busy high-frequency texture
    # 20 dB and more (24 measured); a garbage decode reads ~10 dB
    assert smooth > 35.0, smooth
    assert textured > 20.0, textured


def test_the_decoder_needs_the_block_rounded_width_for_narrow_levels(results):
    rows = re.findall(r"^level (\d+) (\d+) raw (\d) round (\d)$", results, re.M)
    assert len(rows) == 49, rows            # 1..64 x 1..64, powers of two
    for w, h, raw, rnd in rows:
        w, h = int(w), int(h)
        assert rnd == "0", ("the rounded width decodes a level wrong", w, h)
        # Mesa's own width is wrong exactly for a level narrower than a block
        # and taller than one block row
        assert raw == ("1" if (w < 8 and h > 4) else "0"), (w, h, raw)


def test_an_unaligned_update_through_the_fxt1_store_rewrites_texels_it_was_not_given(results):
    assert re.search(r"^subimage_rewrote_uncovered 1$", results, re.M), results
