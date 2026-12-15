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
 *                         a forced level, and it is never forced again) or its
 *                         levels would be stored two ways.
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
 *     framebuffer copies and precompressed uploads (a model of fxddtex.c's
 *     fxtc_force_apply / fxtc_unforce_object / dispatch wrappers);
 *   - Quake II's lightmaps and cinematics, Quake III's cinematic scratch
 *     texture, a mipmapped wall texture;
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
           a->why == b->why && a->unforce == b->unforce && a->mark == b->mark;
}

static fxtc_lvl free_level(unsigned int w, unsigned int h)
{
    fxtc_lvl lv;
    lv.w = w; lv.h = h; lv.inplace = 0; lv.copy = 0; lv.respec = 0; lv.peers = 0;
    return lv;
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
        !got->mark)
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
 * levels of power-of-two and odd sizes, and each flag and peer state (256) */
static int lv_variants(fxtc_lvl *out)
{
    static const unsigned int sz[4][2] = { { 256, 256 }, { 1, 1 }, { 12, 12 }, { 4, 64 } };
    int n = 0, s, flags;
    for (s = 0; s < 4; s++)
        for (flags = 0; flags < 8 * 8; flags++) {
            fxtc_lvl lv = free_level(sz[s][0], sz[s][1]);
            lv.inplace = flags & 1;
            lv.copy = (flags >> 1) & 1;
            lv.respec = (flags >> 2) & 1;
            lv.peers = (flags >> 3) & 7;
            out[n++] = lv;
        }
    return n;
}

/* eight of them, one per way force can answer: free (a big and a 1x1 level),
 * a size the encoder refuses, in place, a copy, a re-specification, forced
 * peers alike, peers stored otherwise */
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
     * with eight inputs, one per way force answers, and fxDDChooseTextureFormat's
     * formats with all 256. fxDDTexImage2D builds the input only in force mode
     * (the python test pins the guard), so with the switch unset nothing new is
     * even computed. */
    static fxtc_lvl lvs[4 * 64], sub[8];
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
     * same-size re-specification */
    static const unsigned int fmts[2] = { 0x8051u /* GL_RGB8 */, 0x8058u /* GL_RGBA8 */ };
    int bad = 0, k, flags, n_forced = 0;
    for (k = 0; k < 2; k++)
        for (flags = 0; flags < (1 << 8); flags++) {
            const int napalm = flags & 1, inplace = (flags >> 1) & 1, copy = (flags >> 2) & 1;
            const int respec = (flags >> 3) & 1, badsize = (flags >> 4) & 1;
            const int peers = (flags >> 5) & 7;
            fxtc_lvl lv = free_level(badsize ? 12 : 64, badsize ? 12 : 32);
            fxtc_store s;
            int want;
            lv.inplace = inplace; lv.copy = copy; lv.respec = respec; lv.peers = peers;
            s = fxtc_teximage(FXTC_FORCE, fmts[k], 1, napalm, &lv);
            want = !napalm ? FXTC_WHY_TARGET : inplace ? FXTC_WHY_INPLACE : copy ? FXTC_WHY_COPY
                 : respec ? FXTC_WHY_RESPEC : badsize ? FXTC_WHY_SIZE
                 : (peers & (FXTC_P_UNLIKE | FXTC_P_PLAIN)) ? FXTC_WHY_MIXED : 0;
            if (s.why != want || s.forced + s.fkept != 1 || s.forced != !want ||
                s.unforce != (!s.forced && (peers & (FXTC_P_FORCED | FXTC_P_UNLIKE)) != 0) ||
                s.mark != (copy || respec) || s.kept || s.nofxt1 ||
                s.compressed != s.forced ||
                s.format != (s.forced ? (k ? 0x86B1u : 0x86B0u) : fmts[k]))
                if (bad++ < 8)
                    fprintf(stderr, "    FAIL 0x%04x flags 0x%x: why %d want %d forced %d fkept %d "
                            "unforce %d mark %d\n", fmts[k], flags, s.why, want, s.forced, s.fkept,
                            s.unforce, s.mark);
            n_forced += s.forced;
        }
    CHECK_EQ_I(bad, 0);
    /* forced only with napalm, nothing in place, no copy, no respec, a good
     * size and no peers but FXTC_P_FORCED: 2 peer states (none, forced) */
    CHECK_EQ_I(n_forced, 2 * 2);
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
    if (n1 != request || n2 != plain || (s.forced && !s.compressed) ||
        (s.kept && mode != FXTC_OFF) || (s.compressed && mode == FXTC_OFF) ||
        (s.fkept && (s.why <= 0 || s.why >= FXTC_WHY_N)) || (!s.fkept && s.why)) {
        if ((*bad)++ < 8)
            fprintf(stderr, "    FAIL totals: 0x%04x mode %d hack %d napalm %d input %d: "
                    "c%d k%d n%d f%d fk%d w%d\n", f, mode, hack, napalm, i, s.compressed,
                    s.kept, s.nofxt1, s.forced, s.fkept, s.why);
        return 1;
    }
    return 0;
}

TEST(every_request_lands_in_exactly_one_total)
{
    /* the log's "texcompress totals" add up: a compressed request lands in
     * exactly one of stored (compressed, not forced) / kept / nofxt1 - kept
     * only under "off"; a plain RGB/RGBA request under "force" with a level in
     * exactly one of forced / fkept; any other request in none. Every format
     * value with no input and the eight one-per-answer inputs; the
     * fxDDChooseTextureFormat formats with all 256. */
    static fxtc_lvl lvs[4 * 64], sub[8];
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
 * records the storage the texture would have under 0.1.91 too. */
#define NLV 10
typedef struct {
    int holds, forced;
    unsigned int plain, fxt1;   /* as fxtc_peer (plain = the 0.1.91 texel format) */
    unsigned int w, h;
    unsigned int store_force;   /* texel format id under force */
    unsigned int store_0191;    /* ... under 0.1.91 (game mode) */
} sim_level;
typedef struct {
    sim_level l[NLV];
    int inplace;
    unsigned long forced, kept, unforced;
} sim_tex;

static unsigned int id_of(unsigned int format) { return choose_0191(format); }

static void sim_unforce(sim_tex *t, int skip, int mark)
{
    int i;
    if (mark)
        t->inplace = 1;
    for (i = 0; i < NLV; i++)
        if (i != skip && t->l[i].holds && t->l[i].forced) {
            t->l[i].forced = 0;
            t->l[i].store_force = t->l[i].plain;    /* fxtc_unforce_level */
            t->unforced++;
        }
}

static fxtc_store sim_teximage(sim_tex *t, int level, unsigned int f, unsigned int w,
                               unsigned int h, int copy)
{
    fxtc_peer p[NLV];
    fxtc_lvl lv;
    fxtc_store tc, g;
    const unsigned int base = fxtc_plain_base(f);
    int i;
    for (i = 0; i < NLV; i++) {
        p[i].holds = t->l[i].holds;
        p[i].forced = t->l[i].holds && t->l[i].forced;
        p[i].plain = t->l[i].plain;
        p[i].fxt1 = t->l[i].fxt1;
    }
    lv.w = w; lv.h = h;
    lv.inplace = t->inplace;
    lv.copy = copy;
    lv.respec = t->l[level].holds && t->l[level].forced && t->l[level].w == w && t->l[level].h == h;
    lv.peers = fxtc_peers(p, NLV, level, base ? id_of(f) : 0,
                          base ? (base == 0x1907u ? 0x86B0u : 0x86B1u) : 0);
    tc = fxtc_teximage(FXTC_FORCE, f, 1, 1, &lv);
    g = fxtc_teximage(FXTC_GAME, f, 1, 1, NULL);
    if (tc.unforce || tc.mark)                      /* fxtc_force_apply */
        sim_unforce(t, level, tc.mark);
    t->l[level].holds = 1;
    t->l[level].forced = tc.forced;
    t->l[level].plain = tc.forced ? id_of(f) : 0;
    t->l[level].fxt1 = tc.forced ? tc.format : 0;
    t->l[level].w = w; t->l[level].h = h;
    t->l[level].store_force = id_of(tc.format);
    t->l[level].store_0191 = id_of(g.format);
    t->forced += tc.forced;
    t->kept += tc.fkept;
    return tc;
}

static void sim_subimage(sim_tex *t, int level)       /* fxtc_before_subimage */
{
    if (t->l[level].holds && t->l[level].forced)
        sim_unforce(t, -1, 1);
}

static void sim_compressed(sim_tex *t, int level, unsigned int cf)   /* fxDDCompressedTexImage2D */
{
    sim_unforce(t, level, 0);
    t->l[level].holds = 1;
    t->l[level].forced = 0;
    t->l[level].plain = 0;
    t->l[level].fxt1 = 0;
    t->l[level].store_force = t->l[level].store_0191 = id_of(cf);
}

/* the texture's state is one force may leave: its levels forced alike or none,
 * every level not forced stored exactly as 0.1.91 stores it, every forced one
 * FXT1 of its base with 0.1.91's storage recorded - so it is complete (all
 * levels one texel format) exactly when it is under 0.1.91 */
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
     * precompressed uploads, deletions */
    static const unsigned int fmts[] = {
        3u, 4u, 0x1907u, 0x1908u, 0x8051u, 0x8058u, 0x8050u, 0x8056u, 0x8057u, 0x2A10u,
        0x8059u, 0x1909u, 0x1906u, 0x8049u, 0x190Au, 0x83A1u, 0x83F0u, 0x83F3u, 0x84EDu,
        0x84EEu, 0x84EAu, 0x86B0u, 0x86B1u };
    static const unsigned int cfs[] = { 0x86B0u, 0x86B1u, 0x83F0u, 0x83F1u, 0x83F2u, 0x83F3u };
    const int nf = (int) (sizeof fmts / sizeof fmts[0]);
    unsigned long steps = 0, forced = 0, unforced = 0, tex_forced_whole = 0;
    int bad = 0, life;
    for (life = 0; life < 4000; life++) {
        sim_tex t;
        int op;
        const int favour_plain = life % 3;          /* most lives upload one plain format */
        const unsigned int life_f = fmts[rnd(9)];
        memset(&t, 0, sizeof t);
        for (op = 0; op < 24; op++) {
            const unsigned int r = rnd(100);
            const int level = (int) rnd(NLV);
            const unsigned int w = 256u >> level, h = 128u >> (level < 7 ? level : 7);
            const char *why = "";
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
        {
            int i, all = 1, n = 0;
            for (i = 0; i < NLV; i++)
                if (t.l[i].holds) { n++; all &= t.l[i].forced; }
            tex_forced_whole += (n > 1 && all);
        }
    }
    CHECK_EQ_I(bad, 0);
    /* not vacuous: levels were forced, turned back, and multi-level textures
     * ended forced whole */
    printf("    (%lu steps: %lu levels forced, %lu turned back, %lu textures forced whole)\n",
           steps, forced, unforced, tex_forced_whole);
    CHECK(forced > 1000 && unforced > 100 && tex_forced_whole > 10, "the model exercised force");
}

TEST(quake2_lightmaps_and_cinematics_quake3_scratch_a_mipmapped_wall)
{
    sim_tex t;
    fxtc_store s;
    const char *why = "";
    int i;

    /* Quake II 3.20 lightmap page (LM_UploadBlock: glTexImage2D 128x128,
     * gl_tex_solid_format 3): forced; its first dynamic-light update
     * (glTexSubImage2D into it, every frame after) turns it back, for good -
     * the next map's glTexImage2D of the same page stays uncompressed */
    memset(&t, 0, sizeof t);
    s = sim_teximage(&t, 0, 3u, 128, 128, 0);
    CHECK_EQ_I(s.forced, 1);
    sim_subimage(&t, 0);
    CHECK(!t.l[0].forced && t.inplace && t.l[0].store_force == T_ARGB8888, "lightmap back to 8888");
    s = sim_teximage(&t, 0, 3u, 128, 128, 0);
    CHECK_EQ_I(s.forced, 0); CHECK_EQ_I(s.why, FXTC_WHY_INPLACE);
    sim_subimage(&t, 0);
    CHECK_EQ_U(t.unforced, 1);                 /* turned back once, never encoded again */
    CHECK(sim_ok(&t, &why), why);

    /* Quake II cinematic (Draw_StretchRaw: glTexImage2D 256x256 of texture 0
     * every frame): the first frame is forced, the second - a same-size
     * re-upload of a forced level - is not and marks the texture, the rest
     * are kept as updated in place: one FXT1 encode, not one per frame */
    memset(&t, 0, sizeof t);
    s = sim_teximage(&t, 0, 3u, 256, 256, 0);
    CHECK_EQ_I(s.forced, 1);
    s = sim_teximage(&t, 0, 3u, 256, 256, 0);
    CHECK_EQ_I(s.forced, 0); CHECK_EQ_I(s.why, FXTC_WHY_RESPEC); CHECK_EQ_I(s.mark, 1);
    for (i = 0; i < 10; i++) {
        s = sim_teximage(&t, 0, 3u, 256, 256, 0);
        CHECK_EQ_I(s.forced, 0); CHECK_EQ_I(s.why, FXTC_WHY_INPLACE);
    }
    CHECK_EQ_U(t.forced, 1);
    CHECK(sim_ok(&t, &why), why);

    /* Quake III's cinematic scratch image: created 16x16 GL_RGB8, specified
     * again at the cinematic's size, then glTexSubImage2D per frame
     * (RE_UploadCinematic): forced twice (two sizes), back at the first
     * update */
    memset(&t, 0, sizeof t);
    CHECK_EQ_I(sim_teximage(&t, 0, 0x8051u, 16, 16, 0).forced, 1);
    CHECK_EQ_I(sim_teximage(&t, 0, 0x8051u, 256, 256, 0).forced, 1);
    sim_subimage(&t, 0);
    CHECK(!t.l[0].forced && t.inplace, "scratch back");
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
    /* ... and a same-size re-upload of one of its levels is an update in
     * place: the texture goes back and is never forced again */
    memset(&t, 0, sizeof t);
    for (i = 0; i < 9; i++) {
        const unsigned int w = 256u >> i, h = 128u >> i;
        sim_teximage(&t, i, 0x8058u, w ? w : 1, h ? h : 1, 0);
    }
    s = sim_teximage(&t, 3, 0x8058u, 32, 16, 0);
    CHECK_EQ_I(s.forced, 0); CHECK_EQ_I(s.why, FXTC_WHY_RESPEC); CHECK_EQ_I(s.unforce, 1);
    CHECK_EQ_I(s.mark, 1); CHECK_EQ_I(t.inplace, 1);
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

    /* a texture drawn from the framebuffer (glCopyTexImage2D): never forced */
    memset(&t, 0, sizeof t);
    s = sim_teximage(&t, 0, 0x1907u, 256, 256, 1);
    CHECK_EQ_I(s.forced, 0); CHECK_EQ_I(s.why, FXTC_WHY_COPY); CHECK_EQ_I(t.inplace, 1);
    CHECK_EQ_I(sim_teximage(&t, 0, 0x1907u, 128, 128, 0).forced, 0);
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
})
