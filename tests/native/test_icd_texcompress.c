/* test_icd_texcompress.c
 *
 * Guards voodoo-cleanroom ICD 0.1.89's RETROGL_TEXCOMPRESS (fork retro3dfx-gl,
 * branch retro3dfx-089: src/mesa/drivers/glide/fxtexcomp.h, decided in
 * fxddtex.c fxDDTexImage2D, read in fxsetup.c fxSetupShadowReset):
 *
 *   unset / "1" / "game"  the default and 0.1.86's storage exactly: a specific
 *                         compressed internal format (S3TC/DXTn, legacy S3TC,
 *                         FXT1) from glTexImage is stored compressed, S3TC/DXTn
 *                         as FXT1; the generic GL_COMPRESSED_* stay uncompressed;
 *   "0" / "off"           nothing glTexImage stores is compressed: each of those
 *                         formats becomes its base format (GL_RGB / GL_RGBA),
 *                         which is what fxDDChooseTextureFormat then gets.
 *
 * Why the default is "game": on .124 (V5 6000, Quake III demo four,
 * 1024x768x32, 4 chips, vsync off, 2026-12-15) r_ext_compressed_textures 1 -
 * GL_RGB4_S3TC requests stored as FXT1 - read 114.4 / 114.9 fps against
 * 108.0-108.4 uncompressed (+6 %); the user chose "default to compressed, but
 * allow me to change it".
 *
 * TRUE SOURCE when this checkout's fork clone (voodoo-cleanroom/build/
 * retro3dfx-gl) carries fxtexcomp.h, else the pinned byte-identical copy
 * fxtexcomp_pin.h; tests/python/test_icd_texcompress_source.py keeps the two
 * equal, checks every FXTC_GL_* value and every FORMATS[] row below against
 * GL/gl.h + GL/glext.h, checks that FORMATS[] holds every case label of
 * fxDDChooseTextureFormat, checks mesa_is_compressed_format() and
 * ref_0186_teximage() below against the fork's own source (Mesa's teximage.c;
 * fxddtex.c at 64f9764) and checks the call site.
 *
 * Pinned here:
 *   - the mode words: every spelling of both modes; junk, and -1 ("not read
 *     yet"), are the default;
 *   - EVERY internal format value 0..0xFFFF x mode x the two compile-time
 *     inputs (FX_COMPRESS_S3TC_AS_FXT1_HACK, FX_TC_NAPALM): game mode is the
 *     two 0.1.86 blocks it replaced, off stores nothing compressed and each
 *     format the driver would have compressed as its base format;
 *   - idempotence: the generate-mipmap recursion re-decides the format it got.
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

TEST(header_under_test)
{
    printf("    (fxtexcomp.h from the %s)\n", FXTC_FROM);
    CHECK(FXTC_OFF == 0 && FXTC_GAME == 1, "mode values");
    CHECK_EQ_U(FXTC_GL_RGB, 0x1907u);
    CHECK_EQ_U(FXTC_GL_RGBA, 0x1908u);
}

TEST(mode_words_unset_1_game_are_the_default_0_off_turn_it_off)
{
    static const struct { const char *e; int mode, known; } t[] = {
        { NULL, FXTC_GAME, 1 }, { "", FXTC_GAME, 1 }, { "   ", FXTC_GAME, 1 }, { "\t", FXTC_GAME, 1 },
        { "1", FXTC_GAME, 1 }, { " 1 ", FXTC_GAME, 1 }, { "game", FXTC_GAME, 1 },
        { "GAME", FXTC_GAME, 1 }, { "Game", FXTC_GAME, 1 }, { "\tgame ", FXTC_GAME, 1 },
        { "0", FXTC_OFF, 1 }, { " 0", FXTC_OFF, 1 }, { "0 ", FXTC_OFF, 1 }, { "\t0\t", FXTC_OFF, 1 },
        { "off", FXTC_OFF, 1 }, { "OFF", FXTC_OFF, 1 }, { "Off", FXTC_OFF, 1 },
        { " oFf\t", FXTC_OFF, 1 },
        /* none of the words: the default, and the log says so */
        { "2", FXTC_GAME, 0 }, { "-1", FXTC_GAME, 0 }, { "00", FXTC_GAME, 0 },
        { "0.0", FXTC_GAME, 0 }, { "on", FXTC_GAME, 0 }, { "yes", FXTC_GAME, 0 },
        { "no", FXTC_GAME, 0 }, { "false", FXTC_GAME, 0 }, { "of", FXTC_GAME, 0 },
        { "offf", FXTC_GAME, 0 }, { "o ff", FXTC_GAME, 0 }, { "0 0", FXTC_GAME, 0 },
        { "gam", FXTC_GAME, 0 }, { "games", FXTC_GAME, 0 }, { "fxt1", FXTC_GAME, 0 },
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
     * GL_COMPRESSED_RGB_S3TC_DXT1_EXT; RGBA images stay GL_RGBA */
    fxtc_store s;
    s = fxtc_teximage(FXTC_GAME, FXTC_GL_RGB4_S3TC, 1, 0);
    CHECK_EQ_U(s.format, FXTC_GL_COMPRESSED_RGB_FXT1_3DFX);
    CHECK_EQ_I(s.compressed, 1); CHECK_EQ_I(s.kept, 0);
    s = fxtc_teximage(FXTC_OFF, FXTC_GL_RGB4_S3TC, 1, 0);
    CHECK_EQ_U(s.format, FXTC_GL_RGB);
    CHECK_EQ_I(s.compressed, 0); CHECK_EQ_I(s.kept, 1);
    s = fxtc_teximage(FXTC_GAME, FXTC_GL_COMPRESSED_RGB_S3TC_DXT1_EXT, 1, 0);
    CHECK_EQ_U(s.format, FXTC_GL_COMPRESSED_RGB_FXT1_3DFX); CHECK_EQ_I(s.compressed, 1);
    s = fxtc_teximage(FXTC_OFF, FXTC_GL_COMPRESSED_RGBA_S3TC_DXT5_EXT, 1, 0);
    CHECK_EQ_U(s.format, FXTC_GL_RGBA); CHECK_EQ_I(s.compressed, 0); CHECK_EQ_I(s.kept, 1);
    s = fxtc_teximage(FXTC_OFF, FXTC_GL_COMPRESSED_RGBA_FXT1_3DFX, 1, 0);
    CHECK_EQ_U(s.format, FXTC_GL_RGBA); CHECK_EQ_I(s.compressed, 0);
    s = fxtc_teximage(FXTC_GAME, FXTC_GL_RGBA, 1, 0);
    CHECK_EQ_U(s.format, FXTC_GL_RGBA); CHECK_EQ_I(s.compressed, 0); CHECK_EQ_I(s.kept, 0);
    s = fxtc_teximage(FXTC_OFF, FXTC_GL_RGBA, 1, 0);
    CHECK_EQ_U(s.format, FXTC_GL_RGBA); CHECK_EQ_I(s.compressed, 0); CHECK_EQ_I(s.kept, 0);
    /* generic ARB formats were never compressed here (FX_TC_NAPALM is in no build) */
    s = fxtc_teximage(FXTC_GAME, FXTC_GL_COMPRESSED_RGB, 1, 0);
    CHECK_EQ_U(s.format, FXTC_GL_COMPRESSED_RGB); CHECK_EQ_I(s.compressed, 0); CHECK_EQ_I(s.kept, 0);
    s = fxtc_teximage(FXTC_OFF, FXTC_GL_COMPRESSED_RGB, 1, 0);
    CHECK_EQ_U(s.format, FXTC_GL_COMPRESSED_RGB); CHECK_EQ_I(s.compressed, 0); CHECK_EQ_I(s.kept, 0);
    /* -1 (not read yet) is the default */
    s = fxtc_teximage(-1, FXTC_GL_RGB4_S3TC, 1, 0);
    CHECK_EQ_U(s.format, FXTC_GL_COMPRESSED_RGB_FXT1_3DFX); CHECK_EQ_I(s.compressed, 1);
}

static int report(int *n, const char *what, unsigned int f, int mode, int hack, int napalm,
                  const fxtc_store *got, unsigned int want_f, int want_c, int want_k)
{
    if (got->format == want_f && got->compressed == want_c && got->kept == want_k)
        return 1;
    if ((*n)++ < 8)
        fprintf(stderr, "    FAIL %s: 0x%04x mode %d hack %d napalm %d -> 0x%04x c%d k%d, "
                "want 0x%04x c%d k%d\n", what, f, mode, hack, napalm, got->format,
                got->compressed, got->kept, want_f, want_c, want_k);
    return 0;
}

TEST(game_mode_is_the_0186_blocks_for_every_format_value)
{
    /* both compile-time inputs both ways: the build is hack 1, napalm 0 */
    int bad = 0, hack, napalm, mode;
    unsigned int f;
    for (mode = -1; mode <= FXTC_GAME; mode += 2)              /* -1 and FXTC_GAME */
        for (hack = 0; hack <= 1; hack++)
            for (napalm = 0; napalm <= 1; napalm++)
                for (f = 0; f <= 0xFFFFu; f++) {
                    unsigned int rf; int rc;
                    const fxtc_store s = fxtc_teximage(mode, f, hack, napalm);
                    ref_0186_teximage(f, hack, napalm, 1, &rf, &rc);
                    report(&bad, "game != 0.1.86", f, mode, hack, napalm, &s, rf, rc, 0);
                }
    CHECK_EQ_I(bad, 0);
}

TEST(off_never_stores_compressed_and_keeps_the_base_format)
{
    int bad = 0, hack, napalm, n_kept = 0;
    unsigned int f;
    for (hack = 0; hack <= 1; hack++)
        for (napalm = 0; napalm <= 1; napalm++)
            for (f = 0; f <= 0xFFFFu; f++) {
                const fxtc_store s = fxtc_teximage(FXTC_OFF, f, hack, napalm);
                const int generic = (f == 0x84EDu || f == 0x84EEu);
                const int would = mesa_is_compressed_format(f) || (generic && napalm);
                /* a specific format becomes GL_RGB / GL_RGBA; a generic one
                 * (only "would" with FX_TC_NAPALM) stays as asked, which
                 * fxDDChooseTextureFormat already treats as GL_RGB / GL_RGBA */
                const unsigned int want_f = (would && !generic) ? base_of(f) : f;
                report(&bad, "off", f, FXTC_OFF, hack, napalm, &s, want_f, 0, would);
                n_kept += s.kept;
            }
    CHECK_EQ_I(bad, 0);
    CHECK_EQ_I(n_kept, 4 * 10 + 2 * 2);    /* 10 specific formats x 4, the 2 generic x napalm */
}

TEST(off_differs_from_game_only_where_game_compresses)
{
    /* the switch changes nothing for a format the driver never compressed */
    int i, n_diff = 0;
    for (i = 0; i < NFORMATS; i++) {
        const fxtc_store g = fxtc_teximage(FXTC_GAME, FORMATS[i].v, 1, 0);
        const fxtc_store o = fxtc_teximage(FXTC_OFF, FORMATS[i].v, 1, 0);
        if (g.compressed) {
            n_diff++;
            CHECK(o.format == base_of(FORMATS[i].v) && !o.compressed && o.kept, FORMATS[i].name);
            CHECK(g.format == 0x86B0u || g.format == 0x86B1u, "game stores FXT1 (the build has the hack)");
            CHECK_EQ_U(base_of(g.format), base_of(FORMATS[i].v));  /* RGB stays RGB, RGBA RGBA */
        } else {
            CHECK(o.format == g.format && !o.compressed && !o.kept && !g.kept, FORMATS[i].name);
            CHECK_EQ_U(g.format, FORMATS[i].v);
        }
    }
    CHECK_EQ_I(n_diff, 10);          /* exactly the ten specific compressed formats */
}

TEST(the_decision_is_idempotent_for_the_generate_mipmap_recursion)
{
    int bad = 0, mode, hack, napalm;
    unsigned int f;
    for (mode = FXTC_OFF; mode <= FXTC_GAME; mode++)
        for (hack = 0; hack <= 1; hack++)
            for (napalm = 0; napalm <= 1; napalm++)
                for (f = 0; f <= 0xFFFFu; f++) {
                    const fxtc_store a = fxtc_teximage(mode, f, hack, napalm);
                    const fxtc_store b = fxtc_teximage(mode, a.format, hack, napalm);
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
    int n_specific = 0, n_base = 0;
    for (f = 0; f <= 0xFFFFu; f++) {
        CHECK_EQ_I(fxtc_specific(f), mesa_is_compressed_format(f));
        CHECK_EQ_U(fxtc_base(f), base_of(f));
        n_specific += fxtc_specific(f);
        n_base += fxtc_base(f) != 0;
    }
    CHECK_EQ_I(n_specific, 10);
    CHECK_EQ_I(n_base, 12);          /* the ten + GL_COMPRESSED_RGB / _RGBA */
}

MUNIT_MAIN("ICD 0.1.89 RETROGL_TEXCOMPRESS (fxtexcomp.h)", {
    RUN(header_under_test);
    RUN(mode_words_unset_1_game_are_the_default_0_off_turn_it_off);
    RUN(quake3s_requests_game_stores_fxt1_off_stores_plain_rgb);
    RUN(game_mode_is_the_0186_blocks_for_every_format_value);
    RUN(off_never_stores_compressed_and_keeps_the_base_format);
    RUN(off_differs_from_game_only_where_game_compresses);
    RUN(the_decision_is_idempotent_for_the_generate_mipmap_recursion);
    RUN(the_format_lists_agree_with_mesa);
})
