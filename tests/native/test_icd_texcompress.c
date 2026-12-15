/* test_icd_texcompress.c
 *
 * Guards voodoo-cleanroom ICD 0.1.89's RETROGL_TEXCOMPRESS and its review fixes,
 * which ship in 0.1.91 (fork retro3dfx-gl: branch retro3dfx-089 eda63f9, merged
 * into retro3dfx-091 841ae17), and 0.1.92's "force" value (branch retro3dfx-092;
 * src/mesa/drivers/glide/fxtexcomp.h, decided in fxddtex.c fxDDTexImage2D,
 * read in fxsetup.c fxSetupShadowReset):
 *
 *   unset / "1" / "game"  the default: a compressed RGB/RGBA internal format
 *                         from glTexImage is stored as FXT1 - a specific one
 *                         (S3TC/DXTn, legacy S3TC, FXT1) as 0.1.86 stored it,
 *                         and since 0.1.91 (the 0.1.89 review) the generic
 *                         GL_COMPRESSED_RGB[A] of a 2D texture on a Voodoo4/5
 *                         too (Mesa's FX_TC_NAPALM block, whose macro no build
 *                         ever defined - fxDDTexImage2D now passes its test,
 *                         tc_napalm, at run time); the generic alpha /
 *                         luminance / intensity formats, and a generic request
 *                         for a 1D texture, stay uncompressed (nofxt1);
 *   "0" / "off"           nothing glTexImage stores is compressed: a specific
 *                         format becomes its base format (GL_RGB / GL_RGBA),
 *                         which is what fxDDChooseTextureFormat then gets; a
 *                         generic one keeps its name and is stored as plain
 *                         texels.
 *   "force" (0.1.92)      game mode, and a PLAIN RGB/RGBA level of a 2D
 *                         texture on a Voodoo4/5 is stored as FXT1 too - unless
 *                         the texture is updated in place (a glTexSubImage2D /
 *                         glCopyTexSubImage2D into a forced level turns every
 *                         forced level of it back to uncompressed, as do a
 *                         glCopyTexImage2D and a same-size re-specification of
 *                         a forced level within FXTC_QUICK_SWAPS SwapBuffers of
 *                         its previous one, and it stays so while the writes
 *                         keep coming) or its levels would be stored two ways.
 *   0.1.92 review         an update in place is writes that keep coming. The
 *                         first build never forced a texture again once it was
 *                         marked, and marked it at ANY same-size
 *                         re-specification of a forced level - and Quake II
 *                         re-specifies every lightmap page at each map load
 *                         and never deletes one, so from the second map of a
 *                         session no page was FXT1 (a page kept as "same-size
 *                         re-upload" on map 2 and "inplace" from map 3), and a
 *                         single-level texture's turn-back reached no log line.
 *                         Now a same-size re-specification marks the texture
 *                         only within FXTC_QUICK_SWAPS swaps of the level's
 *                         previous one, the mark expires when the texture's
 *                         last write is older than that (a reload, decided
 *                         afresh: forced again, counted and logged), and the
 *                         re-specified level's own turn-back is counted and
 *                         logged.
 *
 * Why the default is "game": on .124 (V5 6000, Quake III demo four,
 * 1024x768x32, 4 chips, vsync off, 2026-12-15) r_ext_compressed_textures 1 -
 * GL_RGB4_S3TC requests stored as FXT1 - read 114.4 / 114.9 fps against 108.2
 * uncompressed (+6 %; 0.1.86's opt_round1 arms read 107.8 / 108.4), and the
 * 0.1.89 build d1bcbea3 116.7 against 109.7; the user chose "default to
 * compressed, but allow me to change it". Why "force" exists: the same FXT1
 * storage measured +25-27 % for Quake III at 2x/4x/8x AA on .124, and Quake II,
 * Counter-Strike 1.6 and most titles never ask for compression.
 *
 * TRUE SOURCE when this checkout's fork clone (voodoo-cleanroom/build/
 * retro3dfx-gl) carries fxtexcomp.h, else the pinned byte-identical copy
 * fxtexcomp_pin.h; tests/python/test_icd_texcompress_source.py keeps the two
 * equal, checks every FXTC_GL_* value and every FORMATS[] row below against
 * GL/gl.h + GL/glext.h, checks that FORMATS[] holds every case label of
 * fxDDChooseTextureFormat and that choose_0191() below is that function's
 * answer for each, checks mesa_is_compressed_format(), generic6(),
 * plain_rgb_rgba() and ref_0186_teximage() below against the fork's own source
 * (Mesa's teximage.c; fxddtex.c at 64f9764), mesa_fxt1_block() against
 * texcompress_fxt1.c fxt1_decode_1, and the call sites.
 *
 * Pinned here:
 *   - the mode words: every spelling of the three modes; junk, "2" and -1
 *     ("not read yet") are the default;
 *   - EVERY internal format value 0..0xFFFF x mode x both inputs
 *     (FX_COMPRESS_S3TC_AS_FXT1_HACK; tc_napalm): game mode stores what the
 *     two 0.1.86 blocks stored with those inputs, off stores nothing
 *     compressed and each format the driver would have compressed as its base
 *     format, and every compressed request lands in exactly one of
 *     stored / kept / nofxt1 (the log's totals);
 *   - unset is 0.1.91 call for call: with any mode but force, and in force
 *     mode without a level (below a Voodoo4), the answer is 0.1.91's decision
 *     field for field, whatever the force input holds;
 *   - force: every plain RGB/RGBA format is forced on a free 2D level, every
 *     other format is decided exactly as game mode; the reasons, in their
 *     order; exactly one of forced / fkept per plain request;
 *   - a texture's levels are forced alike or not at all, and its completeness
 *     is 0.1.91's, through random sequences of uploads, in-place updates,
 *     framebuffer copies, precompressed uploads and swaps near and far apart
 *     (a model of fxddtex.c's fxtc_force_inputs / fxtc_force_apply /
 *     fxtc_unforce_object / dispatch wrappers, with rgl_swaps);
 *   - Quake II's lightmaps and cinematics, Quake III's cinematic scratch
 *     texture, a mipmapped wall texture;
 *   - [0.1.92 review] Quake II's lightmap pages are FXT1 at EVERY map load
 *     (the review's harness, through the true header), the re-specified
 *     level's own turn-back is counted (its log line written), the window's
 *     edges, a frozen swap counter is the first build field for field (a
 *     literal copy of fork 3200a5f's decision), and the CPU bound: a level
 *     re-specified every p swaps is FXT1-encoded once when p is inside the
 *     window and once per specification - never more than once per
 *     FXTC_QUICK_SWAPS + 1 swaps - when it is not;
 *   - the FXT1 decoder width: Mesa's fxt1_decode_1 finds the wrong block for a
 *     level narrower than 8 and taller than 4 unless handed the width rounded
 *     to a block (fxtc_fxt1_row_width, used when a level goes back);
 *   - idempotence (a guard: nothing re-decides a compressed format today).
 */
#include "munit.h"
#include <string.h>

#if defined(__has_include)
#  if __has_include("../../voodoo-cleanroom/build/retro3dfx-gl/src/mesa/drivers/glide/fxtexcomp.h")
#    include "../../voodoo-cleanroom/build/retro3dfx-gl/src/mesa/drivers/glide/fxtexcomp.h"
#    define FXTC_FROM "true source: voodoo-cleanroom/build/retro3dfx-gl fxtexcomp.h"
#  endif
#endif
#ifndef FXTEXCOMP_H
#  include "fxtexcomp_pin.h"
#  define FXTC_FROM "pinned copy: tests/native/fxtexcomp_pin.h"
#endif

/* every internal format fxDDChooseTextureFormat has a case for (the python
 * test checks this list holds all of them, with GL/gl.h + GL/glext.h values) */
typedef struct { const char *name; unsigned int v; } fmt;
static const fmt FORMATS[] = {
    { "1", 1u }, { "2", 2u }, { "3", 3u }, { "4", 4u },
    { "GL_ALPHA", 0x1906u }, { "GL_RGB", 0x1907u }, { "GL_RGBA", 0x1908u },
    { "GL_LUMINANCE", 0x1909u }, { "GL_LUMINANCE_ALPHA", 0x190Au },
    { "GL_COLOR_INDEX", 0x1900u }, { "GL_R3_G3_B2", 0x2A10u },
    { "GL_ALPHA4", 0x803Bu }, { "GL_ALPHA8", 0x803Cu }, { "GL_ALPHA12", 0x803Du },
    { "GL_ALPHA16", 0x803Eu }, { "GL_LUMINANCE4", 0x803Fu }, { "GL_LUMINANCE8", 0x8040u },
    { "GL_LUMINANCE12", 0x8041u }, { "GL_LUMINANCE16", 0x8042u },
    { "GL_LUMINANCE4_ALPHA4", 0x8043u }, { "GL_LUMINANCE6_ALPHA2", 0x8044u },
    { "GL_LUMINANCE8_ALPHA8", 0x8045u }, { "GL_LUMINANCE12_ALPHA4", 0x8046u },
    { "GL_LUMINANCE12_ALPHA12", 0x8047u }, { "GL_LUMINANCE16_ALPHA16", 0x8048u },
    { "GL_INTENSITY", 0x8049u }, { "GL_INTENSITY4", 0x804Au }, { "GL_INTENSITY8", 0x804Bu },
    { "GL_INTENSITY12", 0x804Cu }, { "GL_INTENSITY16", 0x804Du },
    { "GL_RGB4", 0x804Fu }, { "GL_RGB5", 0x8050u }, { "GL_RGB8", 0x8051u },
    { "GL_RGB10", 0x8052u }, { "GL_RGB12", 0x8053u }, { "GL_RGB16", 0x8054u },
    { "GL_RGBA2", 0x8055u }, { "GL_RGBA4", 0x8056u }, { "GL_RGB5_A1", 0x8057u },
    { "GL_RGBA8", 0x8058u }, { "GL_RGB10_A2", 0x8059u }, { "GL_RGBA12", 0x805Au },
    { "GL_RGBA16", 0x805Bu },
    { "GL_COLOR_INDEX1_EXT", 0x80E2u }, { "GL_COLOR_INDEX2_EXT", 0x80E3u },
    { "GL_COLOR_INDEX4_EXT", 0x80E4u }, { "GL_COLOR_INDEX8_EXT", 0x80E5u },
    { "GL_COLOR_INDEX12_EXT", 0x80E6u }, { "GL_COLOR_INDEX16_EXT", 0x80E7u },
    { "GL_COMPRESSED_ALPHA", 0x84E9u }, { "GL_COMPRESSED_LUMINANCE", 0x84EAu },
    { "GL_COMPRESSED_LUMINANCE_ALPHA", 0x84EBu }, { "GL_COMPRESSED_INTENSITY", 0x84ECu },
    { "GL_COMPRESSED_RGB", 0x84EDu }, { "GL_COMPRESSED_RGBA", 0x84EEu },
    { "GL_RGB_S3TC", 0x83A0u }, { "GL_RGB4_S3TC", 0x83A1u },
    { "GL_RGBA_S3TC", 0x83A2u }, { "GL_RGBA4_S3TC", 0x83A3u },
    { "GL_COMPRESSED_RGB_S3TC_DXT1_EXT", 0x83F0u }, { "GL_COMPRESSED_RGBA_S3TC_DXT1_EXT", 0x83F1u },
    { "GL_COMPRESSED_RGBA_S3TC_DXT3_EXT", 0x83F2u }, { "GL_COMPRESSED_RGBA_S3TC_DXT5_EXT", 0x83F3u },
    { "GL_COMPRESSED_RGB_FXT1_3DFX", 0x86B0u }, { "GL_COMPRESSED_RGBA_FXT1_3DFX", 0x86B1u },
};
#define NFORMATS ((int) (sizeof FORMATS / sizeof FORMATS[0]))

/* Mesa 6.2 main/teximage.c is_compressed_format(): what Mesa marks
 * IsCompressed before the driver's TexImage2D runs (literal copy; the python
 * test compares its case labels with the fork's teximage.c) */
static int mesa_is_compressed_format(unsigned int f)
{
    switch (f) {
    case 0x86B0u: /* GL_COMPRESSED_RGB_FXT1_3DFX */
    case 0x86B1u: /* GL_COMPRESSED_RGBA_FXT1_3DFX */
    case 0x83F0u: /* GL_COMPRESSED_RGB_S3TC_DXT1_EXT */
    case 0x83F1u: /* GL_COMPRESSED_RGBA_S3TC_DXT1_EXT */
    case 0x83F2u: /* GL_COMPRESSED_RGBA_S3TC_DXT3_EXT */
    case 0x83F3u: /* GL_COMPRESSED_RGBA_S3TC_DXT5_EXT */
    case 0x83A0u: /* GL_RGB_S3TC */
    case 0x83A1u: /* GL_RGB4_S3TC */
    case 0x83A2u: /* GL_RGBA_S3TC */
    case 0x83A3u: /* GL_RGBA4_S3TC */
        return 1;
    default:
        return 0;
    }
}

/* GL_ARB_texture_compression's generic formats: the ones Mesa 6.2's
 * _mesa_base_tex_format() accepts under `if (ctx->Extensions.
 * ARB_texture_compression)` (the python test compares them with the fork's
 * teximage.c) */
static int generic6(unsigned int f)
{
    switch (f) {
    case 0x84E9u: /* GL_COMPRESSED_ALPHA */
    case 0x84EAu: /* GL_COMPRESSED_LUMINANCE */
    case 0x84EBu: /* GL_COMPRESSED_LUMINANCE_ALPHA */
    case 0x84ECu: /* GL_COMPRESSED_INTENSITY */
    case 0x84EDu: /* GL_COMPRESSED_RGB */
    case 0x84EEu: /* GL_COMPRESSED_RGBA */
        return 1;
    default:
        return 0;
    }
}

/* the plain (uncompressed) RGB and RGBA internal formats: the GL_RGB and
 * GL_RGBA groups of the unconditional switch in Mesa 6.2's
 * _mesa_base_tex_format() (the python test compares them with the fork's
 * teximage.c) - 0x1907 / 0x1908 for those, 0 for any other */
static unsigned int plain_rgb_rgba(unsigned int f)
{
    switch (f) {
    case 3u:
    case 0x1907u: /* GL_RGB */
    case 0x2A10u: /* GL_R3_G3_B2 */
    case 0x804Fu: /* GL_RGB4 */
    case 0x8050u: /* GL_RGB5 */
    case 0x8051u: /* GL_RGB8 */
    case 0x8052u: /* GL_RGB10 */
    case 0x8053u: /* GL_RGB12 */
    case 0x8054u: /* GL_RGB16 */
        return 0x1907u;
    case 4u:
    case 0x1908u: /* GL_RGBA */
    case 0x8055u: /* GL_RGBA2 */
    case 0x8056u: /* GL_RGBA4 */
    case 0x8057u: /* GL_RGB5_A1 */
    case 0x8058u: /* GL_RGBA8 */
    case 0x8059u: /* GL_RGB10_A2 */
    case 0x805Au: /* GL_RGBA12 */
    case 0x805Bu: /* GL_RGBA16 */
        return 0x1908u;
    default:
        return 0;
    }
}

/* fxDDChooseTextureFormat's answer on a Voodoo4/5 (allow32bpt: 32-bit
 * textures) for a source in GL_RGBA / GL_UNSIGNED_BYTE (none of its
 * source-dependent shortcuts), as a texel format id - what completeness
 * compares between levels (the python test checks each against the fork's
 * function). 0 for a format it has no case for. */
enum { T_NONE, T_ARGB8888, T_RGB565, T_ARGB4444, T_ARGB1555, T_I8, T_L8, T_A8, T_CI8,
       T_AL88, T_RGB_DXT1, T_RGBA_DXT1, T_RGBA_DXT3, T_RGBA_DXT5, T_RGB_FXT1, T_RGBA_FXT1 };
static unsigned int choose_0191(unsigned int f)
{
    switch (f) {
    case 0x84EDu: case 3u: case 0x1907u: case 0x8051u: case 0x8052u: case 0x8053u: case 0x8054u:
        return T_ARGB8888;    /* GL_COMPRESSED_RGB, 3, GL_RGB, GL_RGB8/10/12/16 */
    case 0x8055u: case 0x8056u:
        return T_ARGB4444;    /* GL_RGBA2, GL_RGBA4 */
    case 0x84EEu: case 4u: case 0x1908u: case 0x8058u: case 0x8059u: case 0x805Au: case 0x805Bu:
        return T_ARGB8888;    /* GL_COMPRESSED_RGBA, 4, GL_RGBA, GL_RGBA8, GL_RGB10_A2, GL_RGBA12/16 */
    case 0x8049u: case 0x804Au: case 0x804Bu: case 0x804Cu: case 0x804Du: case 0x84ECu:
        return T_I8;
    case 1u: case 0x1909u: case 0x803Fu: case 0x8040u: case 0x8041u: case 0x8042u: case 0x84EAu:
        return T_L8;
    case 0x1906u: case 0x803Bu: case 0x803Cu: case 0x803Du: case 0x803Eu: case 0x84E9u:
        return T_A8;
    case 0x1900u: case 0x80E2u: case 0x80E3u: case 0x80E4u: case 0x80E5u: case 0x80E6u:
    case 0x80E7u:
        return T_CI8;
    case 2u: case 0x190Au: case 0x8043u: case 0x8044u: case 0x8045u: case 0x8046u: case 0x8047u:
    case 0x8048u: case 0x84EBu:
        return T_AL88;
    case 0x2A10u: case 0x804Fu: case 0x8050u:
        return T_RGB565;      /* GL_R3_G3_B2, GL_RGB4, GL_RGB5 */
    case 0x8057u:
        return T_ARGB1555;    /* GL_RGB5_A1 */
    case 0x83F0u: case 0x83A0u: case 0x83A1u:
        return T_RGB_DXT1;
    case 0x83F1u:
        return T_RGBA_DXT1;
    case 0x83F2u: case 0x83A2u: case 0x83A3u:
        return T_RGBA_DXT3;
    case 0x83F3u:
        return T_RGBA_DXT5;
    case 0x86B0u:
        return T_RGB_FXT1;
    case 0x86B1u:
        return T_RGBA_FXT1;
    default:
        return T_NONE;
    }
}

/* ICD 0.1.86 fxddtex.c fxDDTexImage2D, the two blocks fxtc_teximage()
 * replaced, as they read (the python test compares the case labels and the
 * targets with fork commit 64f9764). IsCompressed arrives as Mesa set it. */
static void ref_0186_teximage(unsigned int internalFormat, int s3tc_as_fxt1_hack,
                              int fx_tc_napalm, int voodoo4,
                              unsigned int *intFormat_out, int *isCompressed_out)
{
    unsigned int IntFormat = internalFormat;
    int IsCompressed = mesa_is_compressed_format(internalFormat);
    if (s3tc_as_fxt1_hack) {            /* #if FX_COMPRESS_S3TC_AS_FXT1_HACK */
        if (IsCompressed) {
            switch (internalFormat) {
            case 0x83F0u: /* GL_COMPRESSED_RGB_S3TC_DXT1_EXT */
            case 0x83A0u: /* GL_RGB_S3TC */
            case 0x83A1u: /* GL_RGB4_S3TC */
                internalFormat = 0x86B0u;   /* GL_COMPRESSED_RGB_FXT1_3DFX */
                break;
            case 0x83F1u: /* GL_COMPRESSED_RGBA_S3TC_DXT1_EXT */
            case 0x83F2u: /* GL_COMPRESSED_RGBA_S3TC_DXT3_EXT */
            case 0x83F3u: /* GL_COMPRESSED_RGBA_S3TC_DXT5_EXT */
            case 0x83A2u: /* GL_RGBA_S3TC */
            case 0x83A3u: /* GL_RGBA4_S3TC */
                internalFormat = 0x86B1u;   /* GL_COMPRESSED_RGBA_FXT1_3DFX */
            }
            IntFormat = internalFormat;
        }
    }
    if (fx_tc_napalm) {                 /* #if FX_TC_NAPALM */
        if (voodoo4) {
            unsigned int texNapalm = 0;
            if (internalFormat == 0x84EDu)        /* GL_COMPRESSED_RGB */
                texNapalm = 0x86B0u;
            else if (internalFormat == 0x84EEu)   /* GL_COMPRESSED_RGBA */
                texNapalm = 0x86B1u;
            if (texNapalm) {
                IntFormat = internalFormat = texNapalm;
                IsCompressed = 1;
            }
        }
    }
    (void) IntFormat;
    *intFormat_out = internalFormat;    /* == IntFormat on every path */
    *isCompressed_out = IsCompressed;
}

/* the base format, by the groups of Mesa's _mesa_base_tex_format() (the
 * python test checks fxtc_base() against that source directly) */
static unsigned int base_of(unsigned int f)
{
    switch (f) {
    case 0x84EDu: case 0x86B0u: case 0x83F0u: case 0x83A0u: case 0x83A1u:
        return 0x1907u;     /* GL_RGB */
    case 0x84EEu: case 0x86B1u: case 0x83F1u: case 0x83F2u: case 0x83F3u:
    case 0x83A2u: case 0x83A3u:
        return 0x1908u;     /* GL_RGBA */
    default:
        return 0;
    }
}

/* Mesa 6.2 main/texcompress_fxt1.c fxt1_decode_1(): the block a texel (i, j)
 * is read from, for the `width` it is handed (literal copy of its address
 * arithmetic, in blocks; the python test compares it with the fork) */
static unsigned int mesa_fxt1_block(unsigned int width, unsigned int i, unsigned int j)
{
    return ((j / 4) * (width / 8) + (i / 8));
}

/* ... and the block fxt1_encode() WRITES that texel to: whole 8x4 blocks,
 * ceil(w / 8) to a block row (a level narrower than a block is padded to one) */
static unsigned int encoder_block(unsigned int w, unsigned int i, unsigned int j)
{
    return (j / 4) * ((w + 7) / 8) + i / 8;
}

static int same_store(const fxtc_store *a, const fxtc_store *b)
{
    return a->format == b->format && a->compressed == b->compressed && a->kept == b->kept &&
           a->nofxt1 == b->nofxt1 && a->forced == b->forced && a->fkept == b->fkept &&
           a->why == b->why && a->unforce == b->unforce && a->mark == b->mark &&
           a->expire == b->expire && a->again == b->again;
}

static fxtc_lvl free_level(unsigned int w, unsigned int h)
{
    fxtc_lvl lv;
    lv.w = w; lv.h = h; lv.inplace = 0; lv.copy = 0; lv.respec = 0; lv.peers = 0;
    lv.inplace_age = 0; lv.respec_age = 0;
    return lv;
}

/* [0.1.92 review] the FIRST 0.1.92 build's decision (fork 3200a5f
 * fxtexcomp.h fxtc_teximage), as it read - a literal copy, renamed (the
 * python test compares its body with that commit's). It reads none of the
 * new inputs (the ages) and sets none of the new answers (expire, again:
 * fxtc_compressed() zeroes them). The review fix must give its answer, field
 * for field, whenever every age is 0 - a swap counter that never moves. */
static fxtc_store
ref_0192a_teximage(int mode, unsigned int f, int s3tc_as_fxt1, int tc_napalm, const fxtc_lvl *lv)
{
   fxtc_store s = fxtc_compressed(mode, f, s3tc_as_fxt1, tc_napalm);
   const unsigned int base = fxtc_plain_base(f);
   const int others_forced = lv ? (lv->peers & (FXTC_P_FORCED | FXTC_P_UNLIKE)) != 0 : 0;
   int why = 0;

   if (mode != FXTC_FORCE || !lv)
      return s;
   s.mark = lv->copy || lv->respec;
   if (!base) {
      /* not a plain RGB/RGBA request: stored as game mode stores it */
      s.unforce = others_forced;
      return s;
   }
   if (!tc_napalm)
      why = FXTC_WHY_TARGET;
   else if (lv->inplace)
      why = FXTC_WHY_INPLACE;
   else if (lv->copy)
      why = FXTC_WHY_COPY;
   else if (lv->respec)
      why = FXTC_WHY_RESPEC;
   else if (!fxtc_fxt1_size_ok(lv->w, lv->h))
      why = FXTC_WHY_SIZE;
   else if (lv->peers & (FXTC_P_UNLIKE | FXTC_P_PLAIN))
      why = FXTC_WHY_MIXED;
   if (why) {
      s.fkept = 1;
      s.why = why;
      s.unforce = others_forced;
      return s;
   }
   s.format = (base == FXTC_GL_RGB) ? FXTC_GL_COMPRESSED_RGB_FXT1_3DFX
                                    : FXTC_GL_COMPRESSED_RGBA_FXT1_3DFX;
   s.compressed = 1;
   s.forced = 1;
   return s;
}

TEST(header_under_test)
{
    printf("    (fxtexcomp.h from the %s)\n", FXTC_FROM);
    CHECK(FXTC_OFF == 0 && FXTC_GAME == 1 && FXTC_FORCE == 2, "mode values");
    CHECK_EQ_U(FXTC_GL_RGB, 0x1907u);
    CHECK_EQ_U(FXTC_GL_RGBA, 0x1908u);
    CHECK_EQ_U(FXTC_GL_COMPRESSED_ALPHA, 0x84E9u);
    CHECK_EQ_U(FXTC_GL_COMPRESSED_INTENSITY, 0x84ECu);
    CHECK_EQ_U(FXTC_GL_R3_G3_B2, 0x2A10u);
    CHECK_EQ_U(FXTC_GL_RGBA16, 0x805Bu);
    CHECK(FXTC_WHY_N == 7 && FXTC_WHY_TARGET == 1 && FXTC_WHY_MIXED == 6, "reason codes");
    /* [0.1.92 review] the window: 64 SwapBuffers, both edges, and an age
     * taken across the counter's wrap (unsigned now - then) */
    CHECK_EQ_U((unsigned int) FXTC_QUICK_SWAPS, 64u);
    CHECK(fxtc_quick(0) && fxtc_quick(1) && fxtc_quick(64) && !fxtc_quick(65) &&
          !fxtc_quick(100000ul) && !fxtc_quick((unsigned long) -1), "the window's edges");
    {
        const unsigned long then = (unsigned long) -3, now = 5ul;   /* the counter wrapped */
        CHECK(fxtc_quick(now - then) && now - then == 8ul, "an age across the wrap");
    }
}

TEST(mode_words_unset_1_game_are_the_default_0_off_turn_it_off_force_forces)
{
    static const struct { const char *e; int mode, known; } t[] = {
        { NULL, FXTC_GAME, 1 }, { "", FXTC_GAME, 1 }, { "   ", FXTC_GAME, 1 }, { "\t", FXTC_GAME, 1 },
        { "1", FXTC_GAME, 1 }, { " 1 ", FXTC_GAME, 1 }, { "game", FXTC_GAME, 1 },
        { "GAME", FXTC_GAME, 1 }, { "Game", FXTC_GAME, 1 }, { "\tgame ", FXTC_GAME, 1 },
        { "0", FXTC_OFF, 1 }, { " 0", FXTC_OFF, 1 }, { "0 ", FXTC_OFF, 1 }, { "\t0\t", FXTC_OFF, 1 },
        { "off", FXTC_OFF, 1 }, { "OFF", FXTC_OFF, 1 }, { "Off", FXTC_OFF, 1 },
        { " oFf\t", FXTC_OFF, 1 },
        /* 0.1.92 */
        { "force", FXTC_FORCE, 1 }, { "FORCE", FXTC_FORCE, 1 }, { "Force", FXTC_FORCE, 1 },
        { " force", FXTC_FORCE, 1 }, { "force ", FXTC_FORCE, 1 }, { "\tFoRcE\t", FXTC_FORCE, 1 },
        /* none of the words: the default, and the log says so - "2" is not
         * force (FXTC_FORCE's number is not a word) */
        { "2", FXTC_GAME, 0 }, { "-1", FXTC_GAME, 0 }, { "00", FXTC_GAME, 0 },
        { "0.0", FXTC_GAME, 0 }, { "on", FXTC_GAME, 0 }, { "yes", FXTC_GAME, 0 },
        { "no", FXTC_GAME, 0 }, { "false", FXTC_GAME, 0 }, { "of", FXTC_GAME, 0 },
        { "offf", FXTC_GAME, 0 }, { "o ff", FXTC_GAME, 0 }, { "0 0", FXTC_GAME, 0 },
        { "gam", FXTC_GAME, 0 }, { "games", FXTC_GAME, 0 }, { "fxt1", FXTC_GAME, 0 },
        { "forced", FXTC_GAME, 0 }, { "forc", FXTC_GAME, 0 }, { "force1", FXTC_GAME, 0 },
        { "f orce", FXTC_GAME, 0 }, { "force force", FXTC_GAME, 0 }, { "always", FXTC_GAME, 0 },
    };
    int i;
    for (i = 0; i < (int) (sizeof t / sizeof t[0]); i++) {
        int known = 7;
        const int mode = fxtc_mode(t[i].e, &known);
        if (mode != t[i].mode || known != t[i].known) {
            munit_fails++;
            fprintf(stderr, "    FAIL value \"%s\": mode %d known %d, want %d %d\n",
                    t[i].e ? t[i].e : "(unset)", mode, known, t[i].mode, t[i].known);
        }
        CHECK_EQ_I(fxtc_mode(t[i].e, NULL), t[i].mode);   /* known is optional */
    }
}

TEST(quake3s_requests_game_stores_fxt1_off_stores_plain_rgb)
{
    /* id's Quake III 1.32 with r_ext_compressed_textures 1 asks GL_RGB4_S3TC
     * (GL_S3_s3tc) for every opaque image; ioquake3 asks
     * GL_COMPRESSED_RGB_S3TC_DXT1_EXT; RGBA images stay GL_RGBA. A specific
     * format does not depend on tc_napalm. */
    fxtc_store s;
    int nap;
    for (nap = 0; nap <= 1; nap++) {
        s = fxtc_teximage(FXTC_GAME, FXTC_GL_RGB4_S3TC, 1, nap, NULL);
        CHECK_EQ_U(s.format, FXTC_GL_COMPRESSED_RGB_FXT1_3DFX);
        CHECK_EQ_I(s.compressed, 1); CHECK_EQ_I(s.kept, 0); CHECK_EQ_I(s.nofxt1, 0);
        s = fxtc_teximage(FXTC_OFF, FXTC_GL_RGB4_S3TC, 1, nap, NULL);
        CHECK_EQ_U(s.format, FXTC_GL_RGB);
        CHECK_EQ_I(s.compressed, 0); CHECK_EQ_I(s.kept, 1); CHECK_EQ_I(s.nofxt1, 0);
        s = fxtc_teximage(FXTC_GAME, FXTC_GL_COMPRESSED_RGB_S3TC_DXT1_EXT, 1, nap, NULL);
        CHECK_EQ_U(s.format, FXTC_GL_COMPRESSED_RGB_FXT1_3DFX); CHECK_EQ_I(s.compressed, 1);
        s = fxtc_teximage(FXTC_OFF, FXTC_GL_COMPRESSED_RGBA_S3TC_DXT5_EXT, 1, nap, NULL);
        CHECK_EQ_U(s.format, FXTC_GL_RGBA); CHECK_EQ_I(s.compressed, 0); CHECK_EQ_I(s.kept, 1);
        s = fxtc_teximage(FXTC_OFF, FXTC_GL_COMPRESSED_RGBA_FXT1_3DFX, 1, nap, NULL);
        CHECK_EQ_U(s.format, FXTC_GL_RGBA); CHECK_EQ_I(s.compressed, 0);
        s = fxtc_teximage(FXTC_GAME, FXTC_GL_RGBA, 1, nap, NULL);
        CHECK_EQ_U(s.format, FXTC_GL_RGBA); CHECK_EQ_I(s.compressed, 0);
        CHECK_EQ_I(s.kept, 0); CHECK_EQ_I(s.nofxt1, 0);
        s = fxtc_teximage(FXTC_OFF, FXTC_GL_RGBA, 1, nap, NULL);
        CHECK_EQ_U(s.format, FXTC_GL_RGBA); CHECK_EQ_I(s.compressed, 0);
        CHECK_EQ_I(s.kept, 0); CHECK_EQ_I(s.nofxt1, 0);
        /* -1 (not read yet) is the default */
        s = fxtc_teximage(-1, FXTC_GL_RGB4_S3TC, 1, nap, NULL);
        CHECK_EQ_U(s.format, FXTC_GL_COMPRESSED_RGB_FXT1_3DFX); CHECK_EQ_I(s.compressed, 1);
        /* force keeps a compressed request as game mode does */
        {
            const fxtc_lvl lv = free_level(256, 256);
            s = fxtc_teximage(FXTC_FORCE, FXTC_GL_RGB4_S3TC, 1, nap, &lv);
            CHECK_EQ_U(s.format, FXTC_GL_COMPRESSED_RGB_FXT1_3DFX); CHECK_EQ_I(s.compressed, 1);
            CHECK_EQ_I(s.forced, 0); CHECK_EQ_I(s.fkept, 0);
        }
    }
}

TEST(serious_sams_generic_requests_are_fxt1_on_a_voodoo45_2d_texture)
{
    /* Serious Engine's "Compressed" texture quality (tex_iNormalQuality 3x)
     * with its default "OpenGL wrapper" compression (ogl_iTextureCompressionType
     * 1) asks GL_COMPRESSED_RGB_ARB for opaque and GL_COMPRESSED_RGBA_ARB for
     * translucent textures of 64x64 and up (Croteam's Texture.cpp). The ICD
     * advertises GL_ARB_texture_compression on a Voodoo4/5, and fxDDTexImage2D
     * passes tc_napalm = a Voodoo4/5 and a 2D texture. */
    fxtc_store s;
    s = fxtc_teximage(FXTC_GAME, FXTC_GL_COMPRESSED_RGB, 1, 1, NULL);
    CHECK_EQ_U(s.format, FXTC_GL_COMPRESSED_RGB_FXT1_3DFX);
    CHECK_EQ_I(s.compressed, 1); CHECK_EQ_I(s.kept, 0); CHECK_EQ_I(s.nofxt1, 0);
    s = fxtc_teximage(FXTC_GAME, FXTC_GL_COMPRESSED_RGBA, 1, 1, NULL);
    CHECK_EQ_U(s.format, FXTC_GL_COMPRESSED_RGBA_FXT1_3DFX);
    CHECK_EQ_I(s.compressed, 1); CHECK_EQ_I(s.kept, 0); CHECK_EQ_I(s.nofxt1, 0);
    /* "off": kept uncompressed, under its own name (fxDDChooseTextureFormat
     * stores GL_COMPRESSED_RGB[A] as plain RGB / RGBA texels) */
    s = fxtc_teximage(FXTC_OFF, FXTC_GL_COMPRESSED_RGB, 1, 1, NULL);
    CHECK_EQ_U(s.format, FXTC_GL_COMPRESSED_RGB);
    CHECK_EQ_I(s.compressed, 0); CHECK_EQ_I(s.kept, 1); CHECK_EQ_I(s.nofxt1, 0);
    s = fxtc_teximage(FXTC_OFF, FXTC_GL_COMPRESSED_RGBA, 1, 1, NULL);
    CHECK_EQ_U(s.format, FXTC_GL_COMPRESSED_RGBA);
    CHECK_EQ_I(s.compressed, 0); CHECK_EQ_I(s.kept, 1);
    /* THE review finding: 0.1.89 (and 0.1.90) passed tc_napalm = 0 always
     * (#if FX_TC_NAPALM, defined by no build), so these were never
     * compressed - and nothing counted them. tc_napalm = 0 is now only a 1D
     * texture: still uncompressed, but counted as nofxt1 in both modes. */
    s = fxtc_teximage(FXTC_GAME, FXTC_GL_COMPRESSED_RGB, 1, 0, NULL);
    CHECK_EQ_U(s.format, FXTC_GL_COMPRESSED_RGB);
    CHECK_EQ_I(s.compressed, 0); CHECK_EQ_I(s.kept, 0); CHECK_EQ_I(s.nofxt1, 1);
    s = fxtc_teximage(FXTC_OFF, FXTC_GL_COMPRESSED_RGBA, 1, 0, NULL);
    CHECK_EQ_I(s.compressed, 0); CHECK_EQ_I(s.kept, 0); CHECK_EQ_I(s.nofxt1, 1);
    /* FXT1 has no alpha / luminance / intensity format: as asked, counted,
     * whatever the mode and the board */
    {
        static const unsigned int other[4] = {
            FXTC_GL_COMPRESSED_ALPHA, FXTC_GL_COMPRESSED_LUMINANCE,
            FXTC_GL_COMPRESSED_LUMINANCE_ALPHA, FXTC_GL_COMPRESSED_INTENSITY };
        const fxtc_lvl lv = free_level(64, 64);
        int i, mode, nap;
        for (i = 0; i < 4; i++)
            for (mode = FXTC_OFF; mode <= FXTC_FORCE; mode++)
                for (nap = 0; nap <= 1; nap++) {
                    s = fxtc_teximage(mode, other[i], 1, nap, mode == FXTC_FORCE ? &lv : NULL);
                    CHECK_EQ_U(s.format, other[i]);
                    CHECK_EQ_I(s.compressed, 0); CHECK_EQ_I(s.kept, 0);
                    CHECK_EQ_I(s.nofxt1, 1); CHECK_EQ_I(s.forced, 0); CHECK_EQ_I(s.fkept, 0);
                }
    }
}

static int report(int *n, const char *what, unsigned int f, int mode, int hack, int napalm,
                  const fxtc_store *got, unsigned int want_f, int want_c, int want_k,
                  int want_n)
{
    if (got->format == want_f && got->compressed == want_c && got->kept == want_k &&
        got->nofxt1 == want_n && !got->forced && !got->fkept && !got->why && !got->unforce &&
        !got->mark && !got->expire && !got->again)
        return 1;
    if ((*n)++ < 8)
        fprintf(stderr, "    FAIL %s: 0x%04x mode %d hack %d napalm %d -> 0x%04x c%d k%d n%d "
                "f%d fk%d w%d u%d m%d, want 0x%04x c%d k%d n%d\n", what, f, mode, hack, napalm,
                got->format, got->compressed, got->kept, got->nofxt1, got->forced, got->fkept,
                got->why, got->unforce, got->mark, want_f, want_c, want_k, want_n);
    return 0;
}

TEST(game_mode_stores_what_the_0186_blocks_stored_for_every_format_value)
{
    /* both inputs both ways: the build is hack 1; napalm is 1 for a 2D texture
     * on a Voodoo4/5 (and 0 for a 1D one) since 0.1.91 (the 0.1.89 review) - the 0.1.86
     * blocks with FX_TC_NAPALM on, which is what Mesa wrote and no build
     * compiled. A compressed request the blocks left uncompressed is nofxt1.
     * Force without a level (below a Voodoo4: fxDDTexImage2D passes NULL) is
     * game mode exactly. */
    static const int modes[3] = { -1, FXTC_GAME, FXTC_FORCE };
    int bad = 0, hack, napalm, m;
    unsigned int f;
    for (m = 0; m < 3; m++)
        for (hack = 0; hack <= 1; hack++)
            for (napalm = 0; napalm <= 1; napalm++)
                for (f = 0; f <= 0xFFFFu; f++) {
                    unsigned int rf; int rc;
                    const fxtc_store s = fxtc_teximage(modes[m], f, hack, napalm, NULL);
                    ref_0186_teximage(f, hack, napalm, 1, &rf, &rc);
                    report(&bad, "game != 0.1.86 blocks", f, modes[m], hack, napalm, &s, rf, rc,
                           0, generic6(f) && !rc);
                }
    CHECK_EQ_I(bad, 0);
}

TEST(off_never_stores_compressed_and_keeps_the_base_format)
{
    int bad = 0, hack, napalm, n_kept = 0, n_nofxt1 = 0;
    unsigned int f;
    for (hack = 0; hack <= 1; hack++)
        for (napalm = 0; napalm <= 1; napalm++)
            for (f = 0; f <= 0xFFFFu; f++) {
                const fxtc_store s = fxtc_teximage(FXTC_OFF, f, hack, napalm, NULL);
                const int rgb_generic = (f == 0x84EDu || f == 0x84EEu);
                const int would = mesa_is_compressed_format(f) || (rgb_generic && napalm);
                /* a specific format becomes GL_RGB / GL_RGBA; a generic one
                 * stays as asked, which fxDDChooseTextureFormat already
                 * treats as GL_RGB / GL_RGBA / GL_ALPHA / ... */
                const unsigned int want_f = (would && !rgb_generic) ? base_of(f) : f;
                report(&bad, "off", f, FXTC_OFF, hack, napalm, &s, want_f, 0, would,
                       generic6(f) && !would);
                n_kept += s.kept;
                n_nofxt1 += s.nofxt1;
            }
    CHECK_EQ_I(bad, 0);
    /* per (hack, napalm): 10 specific + 2 generic RGB[A] with napalm are kept;
     * the 4 other generic ones + the 2 generic RGB[A] without napalm are nofxt1 */
    CHECK_EQ_I(n_kept, 2 * (10 + 10 + 2));
    CHECK_EQ_I(n_nofxt1, 2 * ((4 + 2) + 4));
}

/* every force input worth trying, for the "unset ignores it" proof: free
 * levels of power-of-two and odd sizes, and each flag and peer state, each
 * [0.1.92 review] with the mark's and the re-specification's age inside the
 * window (0 or 64) and outside it (65 or the largest age) - 1024 */
static int lv_variants(fxtc_lvl *out)
{
    static const unsigned int sz[4][2] = { { 256, 256 }, { 1, 1 }, { 12, 12 }, { 4, 64 } };
    static const unsigned long quick[2] = { 0ul, FXTC_QUICK_SWAPS };
    static const unsigned long old[2] = { FXTC_QUICK_SWAPS + 1, (unsigned long) -1 };
    int n = 0, s, flags;
    for (s = 0; s < 4; s++)
        for (flags = 0; flags < 8 * 8 * 4; flags++) {
            fxtc_lvl lv = free_level(sz[s][0], sz[s][1]);
            lv.inplace = flags & 1;
            lv.copy = (flags >> 1) & 1;
            lv.respec = (flags >> 2) & 1;
            lv.peers = (flags >> 3) & 7;
            lv.inplace_age = ((flags >> 6) & 1) ? old[s & 1] : quick[s & 1];
            lv.respec_age = ((flags >> 7) & 1) ? old[(s >> 1) & 1] : quick[(s >> 1) & 1];
            out[n++] = lv;
        }
    return n;
}

/* ten of them, one per way force can answer: free (a big and a 1x1 level),
 * a size the encoder refuses, in place, a copy, a re-specification, forced
 * peers alike, peers stored otherwise, and [0.1.92 review] an in-place mark
 * and a re-specification older than the window (a reload: forced again) */
static int lv_subset(fxtc_lvl *out)
{
    int n = 0;
    out[n++] = free_level(256, 256);
    out[n++] = free_level(1, 1);
    out[n++] = free_level(12, 12);
    out[n] = free_level(64, 64); out[n++].inplace = 1;
    out[n] = free_level(64, 64); out[n++].copy = 1;
    out[n] = free_level(64, 64); out[n++].respec = 1;
    out[n] = free_level(64, 64); out[n++].peers = FXTC_P_FORCED;
    out[n] = free_level(64, 64); out[n++].peers = FXTC_P_PLAIN | FXTC_P_UNLIKE;
    out[n] = free_level(64, 64); out[n].inplace = 1; out[n++].inplace_age = FXTC_QUICK_SWAPS + 1;
    out[n] = free_level(64, 64); out[n].respec = 1; out[n++].respec_age = FXTC_QUICK_SWAPS + 1;
    return n;
}

/* the formats worth every input: fxDDChooseTextureFormat's cases, and a few
 * values it has none for */
static int some_formats(unsigned int *out)
{
    static const unsigned int extra[] = { 0u, 5u, 0x1902u /* GL_DEPTH_COMPONENT */,
        0x81A5u /* GL_DEPTH_COMPONENT16_SGIX */, 0x8757u /* GL_YCBCR_MESA */, 0xFFFFu };
    int n = 0, i;
    for (i = 0; i < NFORMATS; i++)
        out[n++] = FORMATS[i].v;
    for (i = 0; i < (int) (sizeof extra / sizeof extra[0]); i++)
        out[n++] = extra[i];
    return n;
}

TEST(unset_is_0191_call_for_call_whatever_the_force_input)
{
    /* THE switch-unset proof at the decision: in every mode but "force" - -1
     * (not read yet), off, game - the answer with no force input (lv NULL,
     * what fxDDTexImage2D passes) is fxtc_compressed(), the 0.1.91 decision,
     * for every format value; and no force input could change it - every value
     * with ten inputs, one per way force answers, and fxDDChooseTextureFormat's
     * formats with all 1024. fxDDTexImage2D builds the input only in force mode
     * (the python test pins the guard), so with the switch unset nothing new is
     * even computed. */
    static fxtc_lvl lvs[4 * 256], sub[10];
    static unsigned int fl[NFORMATS + 8];
    static const int modes[3] = { -1, FXTC_OFF, FXTC_GAME };
    const int nlv = lv_variants(lvs), nsub = lv_subset(sub), nfl = some_formats(fl);
    int bad = 0, m, i, k, napalm;
    unsigned int f;
    for (m = 0; m < 3; m++)
        for (napalm = 0; napalm <= 1; napalm++) {
            for (f = 0; f <= 0xFFFFu; f++) {
                const fxtc_store none = fxtc_teximage(modes[m], f, 1, napalm, NULL);
                const fxtc_store ref = fxtc_compressed(modes[m], f, 1, napalm);
                if ((!same_store(&none, &ref) || none.forced || none.fkept || none.why ||
                     none.unforce || none.mark) && bad++ < 8)
                    fprintf(stderr, "    FAIL 0x%04x mode %d: NULL input != 0.1.91\n", f,
                            modes[m]);
                for (i = 0; i < nsub; i++) {
                    const fxtc_store s = fxtc_teximage(modes[m], f, 1, napalm, &sub[i]);
                    if (!same_store(&s, &none) && bad++ < 8)
                        fprintf(stderr, "    FAIL 0x%04x mode %d napalm %d: input %d changed "
                                "the answer\n", f, modes[m], napalm, i);
                }
            }
            for (k = 0; k < nfl; k++)
                for (i = 0; i < nlv; i++) {
                    const fxtc_store none = fxtc_teximage(modes[m], fl[k], 1, napalm, NULL);
                    const fxtc_store s = fxtc_teximage(modes[m], fl[k], 1, napalm, &lvs[i]);
                    if (!same_store(&s, &none) && bad++ < 8)
                        fprintf(stderr, "    FAIL 0x%04x mode %d napalm %d: input %d changed "
                                "the answer\n", fl[k], modes[m], napalm, i);
                }
        }
    CHECK_EQ_I(bad, 0);
}

TEST(force_stores_every_plain_rgb_rgba_format_as_fxt1_and_nothing_else_differs_from_game)
{
    /* a free level (2D, a power-of-two size, nothing in place, nothing beside
     * it): every plain RGB/RGBA internal format - and only those - is stored
     * as the FXT1 format of its base, compressed; every other format is
     * decided exactly as game mode decides it */
    const fxtc_lvl lv = free_level(256, 256);
    int bad = 0, n_forced = 0, hack;
    unsigned int f;
    for (hack = 0; hack <= 1; hack++)
        for (f = 0; f <= 0xFFFFu; f++) {
            const fxtc_store s = fxtc_teximage(FXTC_FORCE, f, hack, 1, &lv);
            const fxtc_store g = fxtc_teximage(FXTC_GAME, f, hack, 1, NULL);
            const unsigned int base = plain_rgb_rgba(f);
            CHECK_EQ_U(fxtc_plain_base(f), base);
            if (base) {
                const unsigned int want = base == 0x1907u ? 0x86B0u : 0x86B1u;
                n_forced += s.forced;
                if (!(s.format == want && s.compressed && s.forced && !s.fkept && !s.why &&
                      !s.kept && !s.nofxt1 && !s.unforce && !s.mark) && bad++ < 8)
                    fprintf(stderr, "    FAIL 0x%04x not forced to 0x%04x\n", f, want);
                /* game and off store it as asked */
                CHECK(!g.compressed && g.format == f, "game stores a plain format as asked");
            } else if (!same_store(&s, &g) && bad++ < 8)
                fprintf(stderr, "    FAIL 0x%04x: force != game for a format it does not force\n", f);
        }
    CHECK_EQ_I(bad, 0);
    CHECK_EQ_I(n_forced, 2 * 18);   /* the nine RGB and nine RGBA formats, both hacks */
}

TEST(quake2_cs16_ut99_plain_requests_are_forced_only_under_force)
{
    /* the requests of titles that never ask for compression: Quake II 3.20's
     * gl_tex_solid_format / gl_tex_alpha_format (3 / 4, its lightmaps 3);
     * GoldSrc (Counter-Strike 1.6) GL_RGBA; Unreal Tournament's OpenGLDrv
     * GL_RGBA8; Quake III without r_ext_compressed_textures GL_RGB8 / GL_RGBA8;
     * a 16-bit request (GL_RGB5 / GL_RGBA4 / GL_RGB5_A1) is forced too */
    static const struct { unsigned int f, fxt1; } t[] = {
        { 3u, 0x86B0u }, { 4u, 0x86B1u }, { 0x1907u, 0x86B0u }, { 0x1908u, 0x86B1u },
        { 0x8051u, 0x86B0u }, { 0x8058u, 0x86B1u }, { 0x8050u, 0x86B0u }, { 0x8056u, 0x86B1u },
        { 0x8057u, 0x86B1u },
    };
    const fxtc_lvl lv = free_level(128, 128);
    int i, mode;
    for (i = 0; i < (int) (sizeof t / sizeof t[0]); i++) {
        fxtc_store s = fxtc_teximage(FXTC_FORCE, t[i].f, 1, 1, &lv);
        CHECK_EQ_U(s.format, t[i].fxt1);
        CHECK_EQ_I(s.compressed, 1); CHECK_EQ_I(s.forced, 1);
        for (mode = -1; mode <= FXTC_GAME; mode++) {
            s = fxtc_teximage(mode, t[i].f, 1, 1, &lv);
            CHECK_EQ_U(s.format, t[i].f);
            CHECK_EQ_I(s.compressed, 0); CHECK_EQ_I(s.forced, 0); CHECK_EQ_I(s.fkept, 0);
        }
    }
}

TEST(force_reasons_in_their_order_and_what_goes_with_them)
{
    /* every combination of the inputs for a plain RGB and a plain RGBA request:
     * the first reason that holds, in the documented order, else forced;
     * exactly one of forced / fkept; the texture's other forced levels go back
     * whenever this one is not forced; mark for a framebuffer copy or a
     * same-size re-specification. [0.1.92 review] The mark and the
     * re-specification count only inside the window (inplace_old /
     * respec_old: the age one past it): an expired mark is cleared (expire)
     * and is no reason, a late re-specification marks nothing and is no
     * reason, and a level forced past either is counted again */
    static const unsigned int fmts[2] = { 0x8051u /* GL_RGB8 */, 0x8058u /* GL_RGBA8 */ };
    int bad = 0, k, flags, n_forced = 0, n_again = 0;
    for (k = 0; k < 2; k++)
        for (flags = 0; flags < (1 << 10); flags++) {
            const int napalm = flags & 1, inplace = (flags >> 1) & 1, copy = (flags >> 2) & 1;
            const int respec = (flags >> 3) & 1, badsize = (flags >> 4) & 1;
            const int peers = (flags >> 5) & 7;
            const int inplace_old = (flags >> 8) & 1, respec_old = (flags >> 9) & 1;
            const int inplace_live = inplace && !inplace_old, respec_live = respec && !respec_old;
            fxtc_lvl lv = free_level(badsize ? 12 : 64, badsize ? 12 : 32);
            fxtc_store s;
            int want;
            lv.inplace = inplace; lv.copy = copy; lv.respec = respec; lv.peers = peers;
            lv.inplace_age = inplace_old ? FXTC_QUICK_SWAPS + 1 : FXTC_QUICK_SWAPS;
            lv.respec_age = respec_old ? FXTC_QUICK_SWAPS + 1 : 0;
            s = fxtc_teximage(FXTC_FORCE, fmts[k], 1, napalm, &lv);
            want = !napalm ? FXTC_WHY_TARGET : inplace_live ? FXTC_WHY_INPLACE : copy ? FXTC_WHY_COPY
                 : respec_live ? FXTC_WHY_RESPEC : badsize ? FXTC_WHY_SIZE
                 : (peers & (FXTC_P_UNLIKE | FXTC_P_PLAIN)) ? FXTC_WHY_MIXED : 0;
            if (s.why != want || s.forced + s.fkept != 1 || s.forced != !want ||
                s.unforce != (!s.forced && (peers & (FXTC_P_FORCED | FXTC_P_UNLIKE)) != 0) ||
                s.mark != (copy || respec_live) || s.kept || s.nofxt1 ||
                s.expire != (inplace && inplace_old) ||
                s.again != (s.forced && ((inplace && inplace_old) || (respec && respec_old))) ||
                s.compressed != s.forced ||
                s.format != (s.forced ? (k ? 0x86B1u : 0x86B0u) : fmts[k]))
                if (bad++ < 8)
                    fprintf(stderr, "    FAIL 0x%04x flags 0x%x: why %d want %d forced %d fkept %d "
                            "unforce %d mark %d expire %d again %d\n", fmts[k], flags, s.why, want,
                            s.forced, s.fkept, s.unforce, s.mark, s.expire, s.again);
            n_forced += s.forced;
            n_again += s.again;
        }
    CHECK_EQ_I(bad, 0);
    /* forced only with napalm, no live mark (3 of the 4 inplace/inplace_old
     * states: none, none, expired), no copy, no live respec (3 of 4 likewise),
     * a good size and no peers but FXTC_P_FORCED (2): 3 * 3 * 2 per format */
    CHECK_EQ_I(n_forced, 2 * 3 * 3 * 2);
    /* ... again where an expired mark or a late re-specification was there:
     * all of those but the 2 * 2 * 2 with neither set */
    CHECK_EQ_I(n_again, 2 * (3 * 3 * 2 - 2 * 2 * 2));
}

static int totals_bad(int *bad, unsigned int f, int mode, int hack, int napalm, int i,
                      const fxtc_lvl *lv)
{
    const fxtc_store s = fxtc_teximage(mode, f, hack, napalm, lv);
    const int request = mesa_is_compressed_format(f) || generic6(f);
    const int plain = mode == FXTC_FORCE && lv && plain_rgb_rgba(f);
    const int stored = s.compressed && !s.forced;
    const int n1 = stored + s.kept + s.nofxt1;
    const int n2 = s.forced + s.fkept;
    const int expired = mode == FXTC_FORCE && lv && lv->inplace && !fxtc_quick(lv->inplace_age);
    if (n1 != request || n2 != plain || (s.forced && !s.compressed) ||
        (s.kept && mode != FXTC_OFF) || (s.compressed && mode == FXTC_OFF) ||
        (s.fkept && (s.why <= 0 || s.why >= FXTC_WHY_N)) || (!s.fkept && s.why) ||
        (s.again && !s.forced) || s.expire != expired) {
        if ((*bad)++ < 8)
            fprintf(stderr, "    FAIL totals: 0x%04x mode %d hack %d napalm %d input %d: "
                    "c%d k%d n%d f%d fk%d w%d a%d e%d\n", f, mode, hack, napalm, i, s.compressed,
                    s.kept, s.nofxt1, s.forced, s.fkept, s.why, s.again, s.expire);
        return 1;
    }
    return 0;
}

TEST(every_request_lands_in_exactly_one_total)
{
    /* the log's "texcompress totals" add up: a compressed request lands in
     * exactly one of stored (compressed, not forced) / kept / nofxt1 - kept
     * only under "off"; a plain RGB/RGBA request under "force" with a level in
     * exactly one of forced / fkept; any other request in none. [0.1.92
     * review] again only with forced (fxtc_reforced counts forced levels), and
     * expire exactly when the texture carries the mark and its last write is
     * older than the window. Every format value with no input and the ten
     * one-per-answer inputs; the fxDDChooseTextureFormat formats with all
     * 1024. */
    static fxtc_lvl lvs[4 * 256], sub[10];
    static unsigned int fl[NFORMATS + 8];
    const int nlv = lv_variants(lvs), nsub = lv_subset(sub), nfl = some_formats(fl);
    int bad = 0, mode, hack, napalm, i, k;
    unsigned int f;
    for (mode = -1; mode <= FXTC_FORCE; mode++)
        for (hack = 0; hack <= 1; hack++)
            for (napalm = 0; napalm <= 1; napalm++) {
                for (f = 0; f <= 0xFFFFu; f++) {
                    totals_bad(&bad, f, mode, hack, napalm, -1, NULL);
                    for (i = 0; mode == FXTC_FORCE && i < nsub; i++)
                        totals_bad(&bad, f, mode, hack, napalm, i, &sub[i]);
                }
                for (k = 0; mode == FXTC_FORCE && k < nfl; k++)
                    for (i = 0; i < nlv; i++)
                        totals_bad(&bad, fl[k], mode, hack, napalm, i, &lvs[i]);
            }
    CHECK_EQ_I(bad, 0);
}

TEST(off_differs_from_game_only_where_game_compresses)
{
    /* the switch changes nothing for a format the driver never compresses;
     * napalm 1 = a 2D texture on a Voodoo4/5 (the only board that advertises
     * compression), napalm 0 = a 1D texture */
    int i, napalm;
    for (napalm = 0; napalm <= 1; napalm++) {
        int n_diff = 0;
        for (i = 0; i < NFORMATS; i++) {
            const fxtc_store g = fxtc_teximage(FXTC_GAME, FORMATS[i].v, 1, napalm, NULL);
            const fxtc_store o = fxtc_teximage(FXTC_OFF, FORMATS[i].v, 1, napalm, NULL);
            if (g.compressed) {
                const int rgb_generic = (FORMATS[i].v == 0x84EDu || FORMATS[i].v == 0x84EEu);
                n_diff++;
                CHECK(!o.compressed && o.kept && !o.nofxt1 &&
                      o.format == (rgb_generic ? FORMATS[i].v : base_of(FORMATS[i].v)),
                      FORMATS[i].name);
                CHECK(g.format == 0x86B0u || g.format == 0x86B1u, "game stores FXT1 (the build has the hack)");
                CHECK_EQ_U(base_of(g.format), base_of(FORMATS[i].v));  /* RGB stays RGB, RGBA RGBA */
            } else {
                CHECK(o.format == g.format && !o.compressed && !o.kept && !g.kept, FORMATS[i].name);
                CHECK(o.nofxt1 == g.nofxt1 && g.nofxt1 == generic6(FORMATS[i].v), FORMATS[i].name);
                CHECK_EQ_U(g.format, FORMATS[i].v);
            }
        }
        /* the ten specific compressed formats, + GL_COMPRESSED_RGB[A] on a 2D texture */
        CHECK_EQ_I(n_diff, 10 + 2 * napalm);
    }
}

TEST(the_decision_is_idempotent)
{
    /* Deciding again about the format the decision returned gives the same
     * answer. A guard, not a path: fxDDTexImage2D's GL_SGIS_generate_mipmap
     * recursion re-enters with the decided format, but that extension is
     * advertised only below a Voodoo4 and the compression extensions only on
     * a Voodoo4/5 (fxdd.c), and Mesa refuses a specific compressed format for
     * a 1D texture (teximage.c) - nothing re-decides a compressed format
     * today. A forced level's FXT1 format is a specific compressed one, which
     * force keeps as game mode does. */
    const fxtc_lvl lv = free_level(64, 64);
    int bad = 0, mode, hack, napalm;
    unsigned int f;
    for (mode = FXTC_OFF; mode <= FXTC_FORCE; mode++)
        for (hack = 0; hack <= 1; hack++)
            for (napalm = 0; napalm <= 1; napalm++)
                for (f = 0; f <= 0xFFFFu; f++) {
                    const fxtc_lvl *in = mode == FXTC_FORCE ? &lv : NULL;
                    const fxtc_store a = fxtc_teximage(mode, f, hack, napalm, in);
                    const fxtc_store b = fxtc_teximage(mode, a.format, hack, napalm, in);
                    if (b.format != a.format || b.compressed != a.compressed) {
                        if (bad++ < 8)
                            fprintf(stderr, "    FAIL idempotence: 0x%04x mode %d hack %d "
                                    "napalm %d -> 0x%04x c%d -> 0x%04x c%d\n", f, mode, hack,
                                    napalm, a.format, a.compressed, b.format, b.compressed);
                    }
                }
    CHECK_EQ_I(bad, 0);
}

TEST(the_format_lists_agree_with_mesa)
{
    unsigned int f;
    int n_specific = 0, n_generic = 0, n_base = 0, n_plain = 0;
    for (f = 0; f <= 0xFFFFu; f++) {
        CHECK_EQ_I(fxtc_specific(f), mesa_is_compressed_format(f));
        CHECK_EQ_I(fxtc_generic(f), generic6(f));
        CHECK_EQ_U(fxtc_base(f), base_of(f));
        CHECK_EQ_U(fxtc_plain_base(f), plain_rgb_rgba(f));
        CHECK(!(fxtc_specific(f) && fxtc_generic(f)), "a format is specific or generic, not both");
        CHECK(!(fxtc_plain_base(f) && (fxtc_specific(f) || fxtc_generic(f))),
              "a plain format is not a compressed one");
        n_specific += fxtc_specific(f);
        n_generic += fxtc_generic(f);
        n_base += fxtc_base(f) != 0;
        n_plain += fxtc_plain_base(f) != 0;
    }
    CHECK_EQ_I(n_specific, 10);
    CHECK_EQ_I(n_generic, 6);
    CHECK_EQ_I(n_base, 12);          /* the ten + GL_COMPRESSED_RGB / _RGBA */
    CHECK_EQ_I(n_plain, 18);         /* 3, GL_RGB + 7 sized; 4, GL_RGBA + 7 sized */
}

TEST(peers_flags)
{
    fxtc_peer p[4];
    memset(p, 0, sizeof p);
    /* nothing else holds an image */
    CHECK_EQ_I(fxtc_peers(p, 4, 0, T_ARGB8888, 0x86B0u), 0);
    /* self never counts */
    p[0].holds = 1; p[0].forced = 0;
    CHECK_EQ_I(fxtc_peers(p, 4, 0, T_ARGB8888, 0x86B0u), 0);
    /* a forced level alike, unlike (other plain, other FXT1), a plain one */
    p[1].holds = 1; p[1].forced = 1; p[1].plain = T_ARGB8888; p[1].fxt1 = 0x86B0u;
    CHECK_EQ_I(fxtc_peers(p, 4, 0, T_ARGB8888, 0x86B0u), FXTC_P_FORCED);
    CHECK_EQ_I(fxtc_peers(p, 4, 0, T_RGB565, 0x86B0u), FXTC_P_UNLIKE);
    CHECK_EQ_I(fxtc_peers(p, 4, 0, T_ARGB8888, 0x86B1u), FXTC_P_UNLIKE);
    CHECK_EQ_I(fxtc_peers(p, 4, 0, 0, 0), FXTC_P_UNLIKE);      /* a request force does not store */
    p[2].holds = 1; p[2].forced = 0;
    CHECK_EQ_I(fxtc_peers(p, 4, 0, T_ARGB8888, 0x86B0u), FXTC_P_FORCED | FXTC_P_PLAIN);
    p[3].holds = 0; p[3].forced = 1;                           /* no image: not a peer */
    CHECK_EQ_I(fxtc_peers(p, 4, 1, T_ARGB8888, 0x86B0u), FXTC_P_PLAIN);
}

TEST(fxt1_sizes_and_the_decoder_width)
{
    unsigned int w, h, i, j;
    int bad = 0, n_raw_wrong = 0;
    /* every power-of-two level the driver stores (1..2048 a side) is one the
     * encoder takes; an odd size of a block or more is refused */
    for (w = 1; w <= 2048; w <<= 1)
        for (h = 1; h <= 2048; h <<= 1)
            CHECK(fxtc_fxt1_size_ok(w, h), "a power-of-two level");
    CHECK(fxtc_fxt1_size_ok(6, 3), "narrower than a block: padded");
    CHECK(!fxtc_fxt1_size_ok(12, 16) && !fxtc_fxt1_size_ok(16, 6) && !fxtc_fxt1_size_ok(0, 8) &&
          !fxtc_fxt1_size_ok(8, 0), "odd sizes, empty");
    /* the width the decoder is handed: rounded up to whole blocks, every
     * texel's own block - and the true width finds a wrong one exactly when
     * the level is narrower than 8 and taller than 4 (Mesa's fxt1_decode_1) */
    for (w = 1; w <= 256; w <<= 1)
        for (h = 1; h <= 256; h <<= 1) {
            int raw_wrong = 0;
            for (j = 0; j < h; j++)
                for (i = 0; i < w; i++) {
                    if (mesa_fxt1_block(fxtc_fxt1_row_width(w), i, j) != encoder_block(w, i, j))
                        bad++;
                    raw_wrong |= mesa_fxt1_block(w, i, j) != encoder_block(w, i, j);
                }
            CHECK_EQ_I(raw_wrong, w < 8 && h > 4);
            n_raw_wrong += raw_wrong;
        }
    CHECK_EQ_I(bad, 0);
    CHECK(n_raw_wrong > 0, "the case the rounding exists for occurs");
    CHECK_EQ_U(fxtc_fxt1_row_width(1), 8u);
    CHECK_EQ_U(fxtc_fxt1_row_width(8), 8u);
    CHECK_EQ_U(fxtc_fxt1_row_width(256), 256u);
}

/* ---- a texture, as fxddtex.c keeps it under force, beside the same texture
 * under 0.1.91 ----------------------------------------------------------------
 * Models fxDDTexImage2D (fxtc_force_inputs -> fxtc_teximage -> fxtc_force_apply,
 * whose unforce turns every other forced level back to the texel format 0.1.91
 * chose for it), the dispatch wrappers (a sub-image or framebuffer sub-copy into
 * a forced level turns the whole texture back and marks it) and
 * fxDDCompressedTexImage2D (stored as it arrives; the others back). Each level
 * records the storage the texture would have under 0.1.91 too.
 * [0.1.92 review] And the clock, where fxddtex.c keeps it: sim_now is rgl_swaps
 * (sim_swap() = SwapBuffers calls), a level's `write` is
 * tfxMipMapLevel.fxtcWriteSwap - set at every specification (fxtc_force_apply,
 * fxDDCompressedTexImage2D) and by a sub-image into a forced level or into a
 * texture carrying the mark (fxtc_before_subimage) - and the ages are taken as
 * fxtc_force_inputs takes them: the texture's newest write among this level's
 * previous one and the levels that hold an image, and this level's previous
 * write. The counters are the driver's: encodes = levels force stored as FXT1
 * (one FXT1 encode each), decodes = levels fxtc_unforce_level turned back (one
 * decode each), unforced / unforced_tex = fxtc_unforced / fxtc_unforced_tex
 * (unforced_tex also counts the "turned back" log lines, the first 16 of which
 * are written), reforced = fxtc_reforced, kept_why = fxtc_fkept. */
#define NLV 10
typedef struct {
    int holds, forced;
    unsigned int plain, fxt1;   /* as fxtc_peer (plain = the 0.1.91 texel format) */
    unsigned int w, h;
    unsigned int store_force;   /* texel format id under force */
    unsigned int store_0191;    /* ... under 0.1.91 (game mode) */
    unsigned long write;        /* tfxMipMapLevel.fxtcWriteSwap (0 from the CALLOC) */
} sim_level;
typedef struct {
    sim_level l[NLV];
    int inplace;
    unsigned long forced, kept, unforced, unforced_tex, reforced, encodes, decodes;
    unsigned long kept_why[FXTC_WHY_N];
} sim_tex;

static unsigned long sim_now;                    /* rgl_swaps */
static void sim_swap(unsigned long n) { sim_now += n; }

static unsigned int id_of(unsigned int format) { return choose_0191(format); }

/* fxtc_unforce_object: self = the skipped level's own forced image ended by
 * the mark (fxtc_force_apply passes tc->mark && wasForced) */
static void sim_unforce(sim_tex *t, int skip, int mark, int self)
{
    int i, n = 0;
    if (mark)
        t->inplace = 1;
    for (i = 0; i < NLV; i++)
        if (i != skip && t->l[i].holds && t->l[i].forced) {
            t->l[i].forced = 0;
            t->l[i].store_force = t->l[i].plain;    /* fxtc_unforce_level */
            n++;
        }
    t->decodes += (unsigned long) n;
    if (n + self) {                                 /* the count, and the log line's condition */
        t->unforced += (unsigned long) (n + self);
        t->unforced_tex++;
    }
}

static fxtc_store sim_teximage(sim_tex *t, int level, unsigned int f, unsigned int w,
                               unsigned int h, int copy)
{
    fxtc_peer p[NLV];
    fxtc_lvl lv;
    fxtc_store tc, g;
    const unsigned int base = fxtc_plain_base(f);
    const int was = t->l[level].holds && t->l[level].forced;   /* mml->fxtcForced */
    unsigned long newest = sim_now - t->l[level].write;        /* this level's previous write */
    int i;
    for (i = 0; i < NLV; i++) {
        p[i].holds = t->l[i].holds;
        p[i].forced = t->l[i].holds && t->l[i].forced;
        p[i].plain = t->l[i].plain;
        p[i].fxt1 = t->l[i].fxt1;
        /* the driver's level `level` holds nothing here (Mesa freed it): its
         * previous write is `newest` already */
        if (i != level && t->l[i].holds && sim_now - t->l[i].write < newest)
            newest = sim_now - t->l[i].write;
    }
    lv.w = w; lv.h = h;
    lv.inplace = t->inplace;
    lv.copy = copy;
    lv.respec = was && t->l[level].w == w && t->l[level].h == h;
    lv.peers = fxtc_peers(p, NLV, level, base ? id_of(f) : 0,
                          base ? (base == 0x1907u ? 0x86B0u : 0x86B1u) : 0);
    lv.inplace_age = lv.inplace ? newest : 0;
    lv.respec_age = lv.respec ? sim_now - t->l[level].write : 0;
    tc = fxtc_teximage(FXTC_FORCE, f, 1, 1, &lv);
    g = fxtc_teximage(FXTC_GAME, f, 1, 1, NULL);
    if (tc.expire)                                  /* fxtc_force_apply */
        t->inplace = 0;
    if (tc.unforce || tc.mark)
        sim_unforce(t, level, tc.mark, tc.mark && was);
    t->l[level].write = sim_now;
    t->l[level].holds = 1;
    t->l[level].forced = tc.forced;
    t->l[level].plain = tc.forced ? id_of(f) : 0;
    t->l[level].fxt1 = tc.forced ? tc.format : 0;
    t->l[level].w = w; t->l[level].h = h;
    t->l[level].store_force = id_of(tc.format);
    t->l[level].store_0191 = id_of(g.format);
    t->forced += (unsigned long) tc.forced;
    t->encodes += (unsigned long) tc.forced;
    t->reforced += (unsigned long) tc.again;
    t->kept += (unsigned long) tc.fkept;
    if (tc.fkept)
        t->kept_why[tc.why]++;
    return tc;
}

static void sim_subimage(sim_tex *t, int level)       /* fxtc_before_subimage */
{
    int forced;
    if (!t->l[level].holds)
        return;
    forced = t->l[level].forced;
    if (forced || t->inplace)
        t->l[level].write = sim_now;
    if (forced)
        sim_unforce(t, -1, 1, 0);
}

static void sim_compressed(sim_tex *t, int level, unsigned int cf)   /* fxDDCompressedTexImage2D */
{
    t->l[level].forced = 0;
    t->l[level].write = sim_now;
    sim_unforce(t, level, 0, 0);
    t->l[level].holds = 1;
    t->l[level].plain = 0;
    t->l[level].fxt1 = 0;
    t->l[level].store_force = t->l[level].store_0191 = id_of(cf);
}

/* the texture's state is one force may leave: its levels forced alike or none,
 * every level not forced stored exactly as 0.1.91 stores it, every forced one
 * FXT1 of its base with 0.1.91's storage recorded - so it is complete (all
 * levels one texel format) exactly when it is under 0.1.91 - and none forced
 * while it carries the in-place mark */
static int sim_ok(const sim_tex *t, const char **why)
{
    int i, any_forced = 0, any_plain = 0, uni_f = 1, uni_0 = 1, first = -1;
    for (i = 0; i < NLV; i++) {
        const sim_level *l = &t->l[i];
        if (!l->holds)
            continue;
        if (first < 0)
            first = i;
        else {
            uni_f &= l->store_force == t->l[first].store_force;
            uni_0 &= l->store_0191 == t->l[first].store_0191;
        }
        if (l->forced) {
            any_forced = 1;
            if (l->plain != l->store_0191) { *why = "forced level lost its 0.1.91 storage"; return 0; }
            if (l->store_force != T_RGB_FXT1 && l->store_force != T_RGBA_FXT1) {
                *why = "forced level not FXT1"; return 0;
            }
            if (l->plain != t->l[first].plain || l->fxt1 != t->l[first].fxt1) {
                *why = "forced levels differ"; return 0;
            }
        } else {
            any_plain = 1;
            if (l->store_force != l->store_0191) { *why = "unforced level not 0.1.91's"; return 0; }
        }
    }
    if (any_forced && any_plain) { *why = "forced beside not forced"; return 0; }
    if (any_forced && t->inplace) { *why = "forced in a texture updated in place"; return 0; }
    if (uni_f != uni_0) { *why = "completeness differs from 0.1.91"; return 0; }
    return 1;
}

static unsigned long rng = 0x1234567u;
static unsigned int rnd(unsigned int n)
{
    rng = rng * 1103515245u + 12345u;
    return (unsigned int) ((rng >> 8) % n);
}

TEST(a_texture_is_forced_whole_or_not_at_all_and_completes_as_0191)
{
    /* random lives of textures: uploads of plain, mixed and compressed
     * formats at varied sizes, framebuffer copies, sub-image updates,
     * precompressed uploads, deletions - and [0.1.92 review] the clock
     * between them: mostly a frame or two, sometimes a few dozen, sometimes a
     * level's worth (a reload) */
    static const unsigned int fmts[] = {
        3u, 4u, 0x1907u, 0x1908u, 0x8051u, 0x8058u, 0x8050u, 0x8056u, 0x8057u, 0x2A10u,
        0x8059u, 0x1909u, 0x1906u, 0x8049u, 0x190Au, 0x83A1u, 0x83F0u, 0x83F3u, 0x84EDu,
        0x84EEu, 0x84EAu, 0x86B0u, 0x86B1u };
    static const unsigned int cfs[] = { 0x86B0u, 0x86B1u, 0x83F0u, 0x83F1u, 0x83F2u, 0x83F3u };
    const int nf = (int) (sizeof fmts / sizeof fmts[0]);
    unsigned long steps = 0, forced = 0, unforced = 0, tex_forced_whole = 0, reforced = 0;
    int bad = 0, life;
    sim_now = 7;
    for (life = 0; life < 4000; life++) {
        sim_tex t;
        int op;
        const int favour_plain = life % 3;          /* most lives upload one plain format */
        const unsigned int life_f = fmts[rnd(9)];
        memset(&t, 0, sizeof t);
        for (op = 0; op < 24; op++) {
            const unsigned int r = rnd(100), c = rnd(100);
            const int level = (int) rnd(NLV);
            const unsigned int w = 256u >> level, h = 128u >> (level < 7 ? level : 7);
            const char *why = "";
            sim_swap(c < 60 ? rnd(3) : c < 90 ? rnd((unsigned int) FXTC_QUICK_SWAPS + 1)
                                              : (unsigned int) FXTC_QUICK_SWAPS + 1 + rnd(5000));
            if (r < 55) {
                const unsigned int f = (favour_plain && rnd(10) < 8) ? life_f : fmts[rnd(nf)];
                sim_teximage(&t, level, f, w ? w : 1, h ? h : 1, 0);
            } else if (r < 62) {
                sim_teximage(&t, level, fmts[rnd(nf)], w ? w : 1, h ? h : 1, 1);
            } else if (r < 80) {
                sim_subimage(&t, level);
            } else if (r < 86) {
                sim_compressed(&t, level, cfs[rnd(6)]);
            } else if (r < 90) {
                memset(&t, 0, sizeof t);            /* glDeleteTextures + reuse of the name */
            } else {
                /* a same-size re-upload of a level that is there */
                if (t.l[level].holds)
                    sim_teximage(&t, level, life_f, t.l[level].w, t.l[level].h, 0);
            }
            steps++;
            if (!sim_ok(&t, &why) && bad++ < 8)
                fprintf(stderr, "    FAIL life %d op %d: %s\n", life, op, why);
        }
        forced += t.forced;
        unforced += t.unforced;
        reforced += t.reforced;
        {
            int i, all = 1, n = 0;
            for (i = 0; i < NLV; i++)
                if (t.l[i].holds) { n++; all &= t.l[i].forced; }
            tex_forced_whole += (n > 1 && all);
        }
    }
    CHECK_EQ_I(bad, 0);
    /* not vacuous: levels were forced, turned back, forced again after a
     * reload, and multi-level textures ended forced whole */
    printf("    (%lu steps: %lu levels forced, %lu of them again after a reload, %lu turned "
           "back, %lu textures forced whole)\n", steps, forced, reforced, unforced, tex_forced_whole);
    CHECK(forced > 1000 && unforced > 100 && reforced > 100 && tex_forced_whole > 10,
          "the model exercised force");
}

TEST(quake2_lightmaps_and_cinematics_quake3_scratch_a_mipmapped_wall)
{
    sim_tex t;
    fxtc_store s;
    const char *why = "";
    int i;

    /* Quake II 3.20 lightmap page (LM_UploadBlock: glTexImage2D 128x128,
     * gl_tex_solid_format 3): forced; a glTexSubImage2D into it (a light that
     * changes it) turns it back. Specified again while the writes keep coming
     * - within the window - it stays uncompressed and is not encoded again
     * (the next MAP's specification is quake2_lightmap_pages_are_fxt1_at_
     * every_map_load) */
    sim_now = 1000;
    memset(&t, 0, sizeof t);
    s = sim_teximage(&t, 0, 3u, 128, 128, 0);
    CHECK_EQ_I(s.forced, 1);
    sim_swap(1);
    sim_subimage(&t, 0);
    CHECK(!t.l[0].forced && t.inplace && t.l[0].store_force == T_ARGB8888, "lightmap back to 8888");
    sim_swap(1);
    s = sim_teximage(&t, 0, 3u, 128, 128, 0);
    CHECK_EQ_I(s.forced, 0); CHECK_EQ_I(s.why, FXTC_WHY_INPLACE); CHECK_EQ_I(s.expire, 0);
    sim_swap(1);
    sim_subimage(&t, 0);
    CHECK_EQ_U(t.unforced, 1);                 /* turned back once, never encoded again */
    CHECK_EQ_U(t.encodes, 1); CHECK_EQ_U(t.decodes, 1);
    CHECK(sim_ok(&t, &why), why);

    /* Quake II cinematic (Draw_StretchRaw: glTexImage2D 256x256 of texture 0
     * every frame): the first frame is forced, the second - a same-size
     * re-upload of a forced level one swap later - is not and marks the
     * texture, the rest are kept as updated in place, the mark renewed by
     * every frame however long the cinematic runs: one FXT1 encode, not one
     * per frame. [0.1.92 review] The second frame's turn-back of the
     * texture's only level is counted and logged (the first build wrote no
     * line: nothing else was turned back) */
    memset(&t, 0, sizeof t);
    s = sim_teximage(&t, 0, 3u, 256, 256, 0);
    CHECK_EQ_I(s.forced, 1);
    sim_swap(1);
    s = sim_teximage(&t, 0, 3u, 256, 256, 0);
    CHECK_EQ_I(s.forced, 0); CHECK_EQ_I(s.why, FXTC_WHY_RESPEC); CHECK_EQ_I(s.mark, 1);
    CHECK_EQ_U(t.unforced, 1); CHECK_EQ_U(t.unforced_tex, 1); CHECK_EQ_U(t.decodes, 0);
    for (i = 0; i < 2000; i++) {
        sim_swap(1);
        s = sim_teximage(&t, 0, 3u, 256, 256, 0);
        if (s.forced || s.why != FXTC_WHY_INPLACE || s.expire) {
            CHECK(0, "a cinematic frame was not kept as updated in place");
            break;
        }
    }
    CHECK_EQ_U(t.forced, 1); CHECK_EQ_U(t.encodes, 1);
    CHECK(sim_ok(&t, &why), why);

    /* Quake III's cinematic scratch image: created 16x16 GL_RGB8, specified
     * again at the cinematic's size, then glTexSubImage2D at each new video
     * frame (RE_UploadCinematic, which re-specifies only when the size
     * changes): forced twice (two sizes), back at the first update; the video
     * plays on (a frame every 4 swaps: 30 Hz at 120 fps) and a next cinematic
     * at another size, 2 swaps after its last frame, is still kept */
    memset(&t, 0, sizeof t);
    CHECK_EQ_I(sim_teximage(&t, 0, 0x8051u, 16, 16, 0).forced, 1);
    sim_swap(3);
    CHECK_EQ_I(sim_teximage(&t, 0, 0x8051u, 256, 256, 0).forced, 1);
    sim_swap(1);
    sim_subimage(&t, 0);
    CHECK(!t.l[0].forced && t.inplace, "scratch back");
    for (i = 0; i < 150; i++) {
        sim_swap(4);
        sim_subimage(&t, 0);
    }
    sim_swap(2);
    s = sim_teximage(&t, 0, 0x8051u, 512, 256, 0);
    CHECK_EQ_I(s.forced, 0); CHECK_EQ_I(s.why, FXTC_WHY_INPLACE);
    CHECK_EQ_U(t.encodes, 2); CHECK_EQ_U(t.decodes, 1);
    CHECK(sim_ok(&t, &why), why);
    /* ... and one a level later (no video in between): a reload - forced
     * again, back at its first video frame */
    sim_swap(5000);
    s = sim_teximage(&t, 0, 0x8051u, 256, 256, 0);
    CHECK_EQ_I(s.forced, 1); CHECK_EQ_I(s.expire, 1); CHECK_EQ_I(s.again, 1);
    CHECK(sim_ok(&t, &why), why);
    sim_swap(4);
    sim_subimage(&t, 0);
    CHECK(!t.l[0].forced && t.inplace, "scratch back again");
    CHECK_EQ_U(t.encodes, 3); CHECK_EQ_U(t.decodes, 2);
    CHECK(sim_ok(&t, &why), why);

    /* a mipmapped wall texture (Quake II / Quake III: every level glTexImage2D
     * with the same internal format, 256x128 down to 1x1): every level forced,
     * alike - the texture stays complete */
    memset(&t, 0, sizeof t);
    for (i = 0; i < 9; i++) {
        const unsigned int w = 256u >> i, h = 128u >> i;
        CHECK_EQ_I(sim_teximage(&t, i, 0x8058u, w ? w : 1, h ? h : 1, 0).forced, 1);
    }
    CHECK(sim_ok(&t, &why), why);
    /* ... and the whole chain specified again a level later (a reload, the
     * same sizes): every level forced again, alike, the texture whole */
    sim_swap(5000);
    for (i = 0; i < 9; i++) {
        const unsigned int w = 256u >> i, h = 128u >> i;
        s = sim_teximage(&t, i, 0x8058u, w ? w : 1, h ? h : 1, 0);
        CHECK_EQ_I(s.forced, 1); CHECK_EQ_I(s.again, 1); CHECK_EQ_I(s.mark, 0);
        CHECK(sim_ok(&t, &why), why);
    }
    CHECK_EQ_U(t.reforced, 9); CHECK_EQ_U(t.decodes, 0);
    /* ... the same chain with its last level asked as RGB while the rest are
     * RGBA (8888 both under 0.1.91: complete): RGB and RGBA FXT1 are two texel
     * formats, so the last level is not forced and the rest go back - still
     * complete, as under 0.1.91 */
    memset(&t, 0, sizeof t);
    for (i = 0; i < 8; i++) {
        const unsigned int w = 256u >> i, h = 128u >> i;
        CHECK_EQ_I(sim_teximage(&t, i, 0x8058u, w ? w : 1, h ? h : 1, 0).forced, 1);
    }
    s = sim_teximage(&t, 8, 0x8051u, 1, 1, 0);
    CHECK_EQ_I(s.forced, 0); CHECK_EQ_I(s.why, FXTC_WHY_MIXED); CHECK_EQ_I(s.unforce, 1);
    CHECK(sim_ok(&t, &why), why);
    for (i = 0; i < 9; i++)
        CHECK_EQ_U(t.l[i].store_force, T_ARGB8888);
    /* ... and a same-size re-upload of one of its levels within the window is
     * an update in place: the texture goes back and stays so while it is
     * written */
    memset(&t, 0, sizeof t);
    for (i = 0; i < 9; i++) {
        const unsigned int w = 256u >> i, h = 128u >> i;
        sim_teximage(&t, i, 0x8058u, w ? w : 1, h ? h : 1, 0);
    }
    sim_swap(1);
    s = sim_teximage(&t, 3, 0x8058u, 32, 16, 0);
    CHECK_EQ_I(s.forced, 0); CHECK_EQ_I(s.why, FXTC_WHY_RESPEC); CHECK_EQ_I(s.unforce, 1);
    CHECK_EQ_I(s.mark, 1); CHECK_EQ_I(t.inplace, 1);
    CHECK_EQ_U(t.unforced, 9); CHECK_EQ_U(t.decodes, 8);   /* 8 decoded + itself */
    CHECK(sim_ok(&t, &why), why);

    /* a 565 level beside 8888 ones (incomplete under 0.1.91): not forced
     * either, so it stays incomplete - never "repaired" into a different
     * picture */
    memset(&t, 0, sizeof t);
    CHECK_EQ_I(sim_teximage(&t, 0, 0x8051u, 64, 64, 0).forced, 1);
    s = sim_teximage(&t, 1, 0x8050u, 32, 32, 0);
    CHECK_EQ_I(s.forced, 0); CHECK_EQ_I(s.why, FXTC_WHY_MIXED);
    CHECK(sim_ok(&t, &why), why);

    /* an alpha / compressed level beside forced ones: stored as game mode
     * stores it, the forced ones back */
    memset(&t, 0, sizeof t);
    CHECK_EQ_I(sim_teximage(&t, 0, 3u, 64, 64, 0).forced, 1);
    s = sim_teximage(&t, 1, 0x83A1u, 32, 32, 0);
    CHECK(s.compressed && !s.forced && s.unforce && s.format == 0x86B0u, "S3TC beside forced");
    CHECK(sim_ok(&t, &why), why);

    /* a texture drawn from the framebuffer (glCopyTexImage2D): never forced
     * while the copies keep coming */
    memset(&t, 0, sizeof t);
    s = sim_teximage(&t, 0, 0x1907u, 256, 256, 1);
    CHECK_EQ_I(s.forced, 0); CHECK_EQ_I(s.why, FXTC_WHY_COPY); CHECK_EQ_I(t.inplace, 1);
    sim_swap(1);
    CHECK_EQ_I(sim_teximage(&t, 0, 0x1907u, 128, 128, 0).forced, 0);
}

/* [0.1.92 review] one Quake II session of `maps` map loads, through the true
 * header and the model of fxddtex.c: at each load GL_BeginBuildingLightmaps
 * specifies the dynamic lightmap (TEXNUM_LIGHTMAPS + 0) and LM_UploadBlock
 * pages A and B (glTexImage2D 128x128, format 3); the map then plays
 * `frames` frames (one SwapBuffers each), the dynamic lightmap re-filled
 * (glTexSubImage2D) every tenth frame of the first four fifths - the frames a
 * dynamic light or an animated light style shows - and page B written in place
 * once, at frame 1000 (a light that changes it). clock 0 holds rgl_swaps still:
 * every age 0, the first 0.1.92 build's rule. load[m][0..2] = the decision for
 * dyn / A / B at map m's load. */
static void q2_session(int maps, int frames, int clock, unsigned long gap_after_first,
                       sim_tex *dyn, sim_tex *a, sim_tex *b, fxtc_store load[][3])
{
    int map, f;
    memset(dyn, 0, sizeof *dyn); memset(a, 0, sizeof *a); memset(b, 0, sizeof *b);
    sim_now = 100;                                  /* the menu, the intro */
    for (map = 0; map < maps; map++) {
        load[map][0] = sim_teximage(dyn, 0, 3u, 128, 128, 0);
        load[map][1] = sim_teximage(a, 0, 3u, 128, 128, 0);
        load[map][2] = sim_teximage(b, 0, 3u, 128, 128, 0);
        if (clock)
            sim_swap(2);                            /* the loading plaque */
        if (map == 0 && gap_after_first) {          /* a second load soon after the first */
            sim_swap(gap_after_first);
            continue;
        }
        for (f = 0; f < frames; f++) {
            if (clock)
                sim_swap(1);
            if (f < frames * 4 / 5 && f % 10 == 0)
                sim_subimage(dyn, 0);
            if (f == 1000)
                sim_subimage(b, 0);
        }
    }
}

TEST(quake2_lightmap_pages_are_fxt1_at_every_map_load)
{
    /* THE review finding (fork 3200a5f, the first 0.1.92 build): Quake II
     * specifies every lightmap page anew at each map load and never deletes
     * one. The review's harness (the true header, fxddtex.c's inputs) read:
     * page A (never written in place) FXT1 on map 1, kept as "same-size
     * re-upload" on map 2 and as "inplace" from map 3; page B (one
     * glTexSubImage2D on map 1) "inplace" from map 2; and no log line for any
     * of it. A session of three maps of 5000 frames (29 s at the 171 fps
     * Quake II read on .124): */
    static fxtc_store load[3][3];
    sim_tex dyn, a, b;
    const char *why = "";
    int m;

    /* the first build's rule - the clock held still - is the review's
     * harness exactly */
    q2_session(3, 5000, 0, 0, &dyn, &a, &b, load);
    CHECK(load[0][1].forced && load[0][2].forced, "map 1: both pages FXT1");
    CHECK(!load[1][1].forced && load[1][1].why == FXTC_WHY_RESPEC, "map 2: A same-size re-upload");
    CHECK(!load[2][1].forced && load[2][1].why == FXTC_WHY_INPLACE, "map 3: A inplace");
    CHECK(!load[1][2].forced && load[1][2].why == FXTC_WHY_INPLACE, "map 2: B inplace");
    CHECK(!load[2][2].forced && load[2][2].why == FXTC_WHY_INPLACE, "map 3: B inplace");
    CHECK_EQ_U(a.unforced_tex, 1);   /* the turn-back of A at map 2 now counts (and is logged) */

    /* the fix: every page and the dynamic lightmap FXT1 at every load */
    q2_session(3, 5000, 1, 0, &dyn, &a, &b, load);
    for (m = 0; m < 3; m++) {
        int k;
        for (k = 0; k < 3; k++) {
            const fxtc_store *s = &load[m][k];
            if (!(s->forced && !s->fkept && !s->mark && s->again == (m > 0) &&
                  s->expire == (m > 0 && k != 1)))
                CHECK(0, "a page or the dynamic lightmap was not FXT1 at a map load");
        }
    }
    CHECK(a.l[0].forced && !a.inplace, "page A FXT1 through the last map");
    CHECK(!b.l[0].forced && b.inplace && !dyn.l[0].forced && dyn.inplace,
          "page B and the dynamic lightmap back at their in-place writes");
    CHECK(sim_ok(&dyn, &why) && sim_ok(&a, &why) && sim_ok(&b, &why), why);
    /* the cost: one FXT1 encode per page per map load (the first build's
     * first map paid the same), one decode per in-place write that ends a
     * forced page - and every turn-back reaches the log */
    CHECK_EQ_U(a.encodes, 3); CHECK_EQ_U(a.decodes, 0); CHECK_EQ_U(a.reforced, 2);
    CHECK_EQ_U(b.encodes, 3); CHECK_EQ_U(b.decodes, 3); CHECK_EQ_U(b.reforced, 2);
    CHECK_EQ_U(dyn.encodes, 3); CHECK_EQ_U(dyn.decodes, 3); CHECK_EQ_U(dyn.reforced, 2);
    CHECK_EQ_U(b.unforced_tex, 3); CHECK_EQ_U(dyn.unforced_tex, 3);

    /* a map loaded again within the window of the first (`map base1; map
     * base2` on one line): kept for that map - an update in place is what
     * the rule cannot tell it from - and FXT1 again at the next load */
    q2_session(3, 5000, 1, 10, &dyn, &a, &b, load);
    CHECK(load[0][1].forced && !load[1][1].forced && load[1][1].why == FXTC_WHY_RESPEC,
          "a reload 12 swaps after the first is kept");
    CHECK(load[2][1].forced && load[2][1].again && load[2][1].expire,
          "and the next load, a map later, is FXT1 again");
    CHECK(sim_ok(&a, &why), why);
}

TEST(the_window_edges)
{
    /* [0.1.92 review] FXTC_QUICK_SWAPS swaps after a write is still part of an
     * update in place; one more is a reload - for a same-size
     * re-specification of a forced level, and for the in-place mark (its
     * last write a sub-image) */
    sim_tex t;
    fxtc_store s;
    const char *why = "";
    unsigned long d;
    for (d = FXTC_QUICK_SWAPS - 1; d <= FXTC_QUICK_SWAPS + 2; d++) {
        const int quick = d <= FXTC_QUICK_SWAPS;
        sim_now = 5000;
        memset(&t, 0, sizeof t);
        sim_teximage(&t, 0, 4u, 64, 64, 0);
        sim_swap(d);
        s = sim_teximage(&t, 0, 4u, 64, 64, 0);
        CHECK(s.forced == !quick && s.mark == quick && s.again == !quick &&
              s.why == (quick ? FXTC_WHY_RESPEC : 0), "a same-size re-specification at the edge");
        CHECK(sim_ok(&t, &why), why);
        memset(&t, 0, sizeof t);
        sim_teximage(&t, 0, 4u, 64, 64, 0);
        sim_swap(3);
        sim_subimage(&t, 0);                        /* back, marked: its last write now */
        sim_swap(d);
        s = sim_teximage(&t, 0, 4u, 32, 32, 0);     /* another size: the mark alone decides */
        CHECK(s.forced == !quick && s.expire == !quick && s.again == !quick &&
              s.why == (quick ? FXTC_WHY_INPLACE : 0), "the mark at the edge");
        CHECK(t.inplace == quick, "an expired mark is cleared");
        CHECK(sim_ok(&t, &why), why);
    }
    /* the mark is renewed by every write to ANY level of the texture: a
     * level written in place one swap before another level's
     * re-specification keeps it - the newest write counts, not the
     * re-specified level's own */
    sim_now = 9000;
    memset(&t, 0, sizeof t);
    sim_teximage(&t, 0, 4u, 64, 64, 0);
    sim_teximage(&t, 1, 4u, 32, 32, 0);
    sim_swap(1);
    sim_subimage(&t, 0);                            /* both back, marked */
    sim_swap(FXTC_QUICK_SWAPS * 3);
    sim_subimage(&t, 0);                            /* level 0 still written */
    sim_swap(1);
    s = sim_teximage(&t, 1, 4u, 32, 32, 0);         /* level 1's own last write is long ago */
    CHECK(!s.forced && s.why == FXTC_WHY_INPLACE && !s.expire, "the newest write keeps the mark");
    CHECK(sim_ok(&t, &why), why);
}

TEST(an_fxt1_encode_at_most_once_per_window_per_level)
{
    /* [0.1.92 review] the CPU bound the in-place rule exists for, on .124's
     * single 2 GHz core: a level re-specified at one size every p swaps is
     * FXT1-encoded ONCE however long it goes on when p is inside the window,
     * and once per specification when it is not - so never more often than
     * once per FXTC_QUICK_SWAPS + 1 swaps. Written in place instead
     * (glTexSubImage2D every p swaps), it is encoded once and decoded once,
     * whatever p. */
    const unsigned long K = FXTC_QUICK_SWAPS;
    unsigned long p;
    int bad = 0;
    for (p = 0; p <= 3 * K; p++) {
        sim_tex t, u;
        int i;
        const int n = 300;
        sim_now = 1u << 20;
        memset(&t, 0, sizeof t);
        memset(&u, 0, sizeof u);
        sim_teximage(&u, 0, 3u, 256, 256, 0);
        for (i = 0; i < n; i++) {
            sim_teximage(&t, 0, 3u, 256, 256, 0);
            sim_swap(p);
            sim_subimage(&u, 0);
        }
        if (t.encodes != (p <= K ? 1ul : (unsigned long) n) || t.decodes != 0 ||
            t.encodes > 1 + (unsigned long) (n - 1) * p / (K + 1) ||
            u.encodes != 1 || u.decodes != 1)
            if (bad++ < 8)
                fprintf(stderr, "    FAIL period %lu: re-specified %lu encodes %lu decodes, "
                        "written in place %lu encodes %lu decodes\n", p, t.encodes, t.decodes,
                        u.encodes, u.decodes);
    }
    CHECK_EQ_I(bad, 0);
}

TEST(a_frozen_swap_counter_is_the_first_0192_build_field_for_field)
{
    /* [0.1.92 review] the fix changes the first 0.1.92 build's decision only
     * past the window: with every age 0 - a swap counter that never moves, as
     * for a game that presents through no wglSwapBuffers of this DLL - and
     * with every age at the window's edge, the answer is fork 3200a5f's
     * (ref_0192a_teximage, a literal copy) field for field: every format
     * value with the ten one-per-answer inputs, and fxDDChooseTextureFormat's
     * formats with every flag and peer state, in every mode */
    static fxtc_lvl lvs[4 * 256], sub[10];
    static unsigned int fl[NFORMATS + 8];
    const int nlv = lv_variants(lvs), nsub = lv_subset(sub), nfl = some_formats(fl);
    int bad = 0, mode, hack, napalm, i, k, edge;
    unsigned int f;
    for (edge = 0; edge <= 1; edge++) {
        const unsigned long age = edge ? FXTC_QUICK_SWAPS : 0ul;
        for (i = 0; i < nsub; i++) { sub[i].inplace_age = age; sub[i].respec_age = age; }
        for (i = 0; i < nlv; i++) { lvs[i].inplace_age = age; lvs[i].respec_age = age; }
        for (mode = -1; mode <= FXTC_FORCE; mode++)
            for (hack = 0; hack <= 1; hack++)
                for (napalm = 0; napalm <= 1; napalm++) {
                    for (f = 0; f <= 0xFFFFu; f++)
                        for (i = -1; i < nsub; i++) {
                            const fxtc_lvl *lv = i < 0 ? NULL : &sub[i];
                            const fxtc_store s = fxtc_teximage(mode, f, hack, napalm, lv);
                            const fxtc_store r = ref_0192a_teximage(mode, f, hack, napalm, lv);
                            if (!same_store(&s, &r) && bad++ < 8)
                                fprintf(stderr, "    FAIL 0x%04x mode %d input %d age %lu: "
                                        "!= 3200a5f\n", f, mode, i, age);
                        }
                    for (k = 0; k < nfl; k++)
                        for (i = 0; i < nlv; i++) {
                            const fxtc_store s = fxtc_teximage(mode, fl[k], hack, napalm, &lvs[i]);
                            const fxtc_store r = ref_0192a_teximage(mode, fl[k], hack, napalm, &lvs[i]);
                            if (!same_store(&s, &r) && bad++ < 8)
                                fprintf(stderr, "    FAIL 0x%04x mode %d variant %d age %lu: "
                                        "!= 3200a5f\n", fl[k], mode, i, age);
                        }
                }
    }
    CHECK_EQ_I(bad, 0);
}

MUNIT_MAIN("ICD 0.1.89/0.1.91/0.1.92 RETROGL_TEXCOMPRESS (fxtexcomp.h)", {
    RUN(header_under_test);
    RUN(mode_words_unset_1_game_are_the_default_0_off_turn_it_off_force_forces);
    RUN(quake3s_requests_game_stores_fxt1_off_stores_plain_rgb);
    RUN(serious_sams_generic_requests_are_fxt1_on_a_voodoo45_2d_texture);
    RUN(game_mode_stores_what_the_0186_blocks_stored_for_every_format_value);
    RUN(off_never_stores_compressed_and_keeps_the_base_format);
    RUN(unset_is_0191_call_for_call_whatever_the_force_input);
    RUN(force_stores_every_plain_rgb_rgba_format_as_fxt1_and_nothing_else_differs_from_game);
    RUN(quake2_cs16_ut99_plain_requests_are_forced_only_under_force);
    RUN(force_reasons_in_their_order_and_what_goes_with_them);
    RUN(every_request_lands_in_exactly_one_total);
    RUN(off_differs_from_game_only_where_game_compresses);
    RUN(the_decision_is_idempotent);
    RUN(the_format_lists_agree_with_mesa);
    RUN(peers_flags);
    RUN(fxt1_sizes_and_the_decoder_width);
    RUN(a_texture_is_forced_whole_or_not_at_all_and_completes_as_0191);
    RUN(quake2_lightmaps_and_cinematics_quake3_scratch_a_mipmapped_wall);
    RUN(quake2_lightmap_pages_are_fxt1_at_every_map_load);
    RUN(the_window_edges);
    RUN(an_fxt1_encode_at_most_once_per_window_per_level);
    RUN(a_frozen_swap_counter_is_the_first_0192_build_field_for_field);
})
