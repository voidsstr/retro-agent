/* test_vcr_kmd_palguard.c - TRUE-SOURCE test of
 * voodoo-cleanroom/vcr-kmd/include/vcr_palguard.h (the palette guard,
 * display/vcrdd.c DrvSetPalette and display/vcrdd_escape.c HWCRLSEXCLUSIVE)
 * and of the 15-32 bpp colour-table helpers fbshot gained the same day
 * (include/vcr_fbshot.h vcr_fb_clut_*), 2026-12-14.
 *
 * Why it exists: the user saw Quake III's colours "all inverted" on .124
 * (V5 6000, 2026-12-05, again 12-11 "the splash screen's colors are all mixed
 * up") while every capture looked right. Most likely cause (its code links
 * confirmed, its XP step not yet observed on the card): Glide's same-mode
 * hack put the desktop at 1024x768x8 under the game; an 8 bpp palette write
 * (GDI applying ioquake3's gamma ramp, or a realization) went to colour-table
 * bank 0 - the bank the Glide overlay reads as a per-channel lookup - and
 * every capture reads memory BEFORE that table.
 * What this pins:
 *   - with Diag\PalGuard on, no palette reaches the chip while a Glide owner
 *     holds it (and the old, unguarded answer: it did);
 *   - with it off, the decision is the build before it, at every input;
 *   - the release reloads the palette at 8 bpp only, and only armed;
 *   - one log line per owner;
 *   - the 3-3-2 palette in that bank turns a brown wall's pixel into a false
 *     colour and inverts the dark end - the picture the user saw - while the
 *     identity table and an overbright ramp do not;
 *   - fbshot's table reader: which bank and bypass bit belong to which layer,
 *     the per-channel lookup, and identity / ramp / palette told apart.
 */
#include "munit.h"
#include "../../voodoo-cleanroom/vcr-kmd/include/vcr_palguard.h"
#include "../../voodoo-cleanroom/vcr-kmd/include/vcr_fbshot.h"

/* the 8 bpp default palette, as display/vcrdd.c make_palette builds it: a
 * 3-3-2 cube, then Windows' 20 reserved colours at 0-9 and 246-255 */
static const unsigned char sys20[20][3] = {
    {0,0,0}, {0x80,0,0}, {0,0x80,0}, {0x80,0x80,0}, {0,0,0x80},
    {0x80,0,0x80}, {0,0x80,0x80}, {0xc0,0xc0,0xc0}, {0xc0,0xdc,0xc0}, {0xa6,0xca,0xf0},
    {0xff,0xfb,0xf0}, {0xa0,0xa0,0xa4}, {0x80,0x80,0x80}, {0xff,0,0},
    {0,0xff,0}, {0xff,0xff,0}, {0,0,0xff}, {0xff,0,0xff}, {0,0xff,0xff}, {0xff,0xff,0xff},
};
static unsigned long pal[256], ident[256], ramp[256];

static void build_tables(void)
{
    unsigned i;
    for (i = 0; i < 256; i++) {
        unsigned long r = ((i >> 5) & 7) * 255 / 7, g = ((i >> 2) & 7) * 255 / 7, b = (i & 3) * 255 / 3;
        pal[i] = r << 16 | g << 8 | b;
        ident[i] = (unsigned long)i * 0x010101UL;
        /* ioquake3's overbright (r_overBrightBits 1): the curve doubled, clamped */
        ramp[i] = (unsigned long)(i * 2 > 255 ? 255 : i * 2) * 0x010101UL;
    }
    for (i = 0; i < 10; i++) {
        pal[i] = (unsigned long)sys20[i][0] << 16 | sys20[i][1] << 8 | sys20[i][2];
        pal[246 + i] = (unsigned long)sys20[10 + i][0] << 16 | sys20[10 + i][1] << 8 |
                       sys20[10 + i][2];
    }
}

/* the decision of the build before the guard: an 8 bpp PDEV always loaded */
static int may_load_old(unsigned bpp, unsigned long owner)
{
    (void)owner;
    return bpp == 8;
}

TEST(the_guard_holds_the_palette_while_glide_owns_the_chip)
{
    CHECK(!vcr_pal_may_load(8, 0x778, 1), "Quake III (pid 1912 = 0x778) owns the chip: held");
    CHECK(may_load_old(8, 0x778), "the old driver wrote it into the overlay's bank");
    CHECK(vcr_pal_may_load(8, 0, 1), "no owner: written, as always");
}

TEST(off_means_the_build_before_it)
{
    static const unsigned long owners[] = { 0, 1, 0x778, 0xffffffffUL };
    static const unsigned bpps[] = { 8, 16, 24, 32 };
    unsigned i, j;
    for (i = 0; i < 4; i++)
        for (j = 0; j < 4; j++)
            CHECK(vcr_pal_may_load(bpps[j], owners[i], 0) == may_load_old(bpps[j], owners[i]),
                  "Diag\\PalGuard off: the old answer at every depth and owner");
}

TEST(only_an_8bpp_pdev_has_a_palette)
{
    CHECK(!vcr_pal_may_load(16, 0, 0) && !vcr_pal_may_load(32, 0, 1), "15-32 bpp: no palette");
}

TEST(the_release_reloads_at_8bpp_when_armed)
{
    CHECK(vcr_pal_reload_at_release(8, 1), "armed, 8 bpp: RESTORE_MODE left identity - reload");
    CHECK(!vcr_pal_reload_at_release(8, 0), "off: nothing new at the release");
    CHECK(!vcr_pal_reload_at_release(32, 1), "a 32 bpp PDEV has no palette to reload");
}

TEST(one_log_line_per_owner)
{
    CHECK(vcr_pal_log_owner_write(0x778, 0), "the first write under an owner is said");
    CHECK(!vcr_pal_log_owner_write(0x778, 0x778), "not again for the same owner");
    CHECK(vcr_pal_log_owner_write(0x31c, 0x778), "a new owner is said again");
    CHECK(!vcr_pal_log_owner_write(0, 0x778), "no owner: nothing to say");
}

TEST(the_palette_in_the_overlays_bank_is_the_false_colour_picture)
{
    unsigned long brown = 0x6b4a2bUL;           /* a Quake III wall */
    unsigned long dark = 0x050505UL;            /* a shadow */
    unsigned long out;
    build_tables();
    CHECK(vcr_fb_clut_apply(brown, ident) == brown, "identity: the wall as drawn");
    out = vcr_fb_clut_apply(brown, pal);
    /* red 0x6b -> entry 107's red 3*255/7 = 109; green 0x4a -> entry 74's green
     * ((74 >> 2) & 7) = 2 -> 72; blue 0x2b -> entry 43's blue (43 & 3) = 3 -> 255 */
    CHECK_EQ_U(out, 0x6d48ffUL);
    CHECK(out != brown, "a brown wall comes out violet-blue");
    out = vcr_fb_clut_apply(dark, pal);
    /* entry 5 is a reserved colour (0x80,0,0x80): a near-black shadow turns
     * dark magenta - the dark end does not stay dark */
    CHECK_EQ_U(out, 0x800080UL);
    CHECK(vcr_fb_clut_apply(0x070707UL, pal) == 0xc0c0c0UL, "(7,7,7) -> light grey");
    CHECK(vcr_fb_clut_apply(0xfafafaUL, pal) == 0x00ff00UL, "near-white (250) -> pure green");
}

TEST(fbshot_reads_the_bank_and_bypass_of_its_own_layer)
{
    /* Quake III's overlay on .124: 026c0101 - desktop off, overlay on, bank 0,
     * nothing bypassed */
    CHECK_EQ_U(vcr_fb_clut_first(0x026c0101UL, 1), 0);
    CHECK(!vcr_fb_clut_bypassed(0x026c0101UL, 1), "the overlay reads its table");
    CHECK_EQ_U(vcr_fb_clut_first(1UL << 13, 1), 256);       /* overlay select: bit 13 */
    CHECK_EQ_U(vcr_fb_clut_first(1UL << 13, 0), 0);         /* not the desktop's */
    CHECK_EQ_U(vcr_fb_clut_first(1UL << 12, 0), 256);       /* desktop select: bit 12 */
    CHECK(vcr_fb_clut_bypassed(1UL << 11, 1) && !vcr_fb_clut_bypassed(1UL << 11, 0),
          "bit 11 bypasses the overlay's table only");
    CHECK(vcr_fb_clut_bypassed(1UL << 10, 0) && !vcr_fb_clut_bypassed(1UL << 10, 1),
          "bit 10 the desktop's only");
}

TEST(fbshot_tells_identity_ramp_and_palette_apart)
{
    build_tables();
    CHECK_EQ_U(vcr_fb_clut_kind(ident), VCR_FB_CLUT_IDENTITY);
    CHECK_EQ_U(vcr_fb_clut_kind(ramp), VCR_FB_CLUT_RAMP);   /* entry 128 = ffffff */
    CHECK_EQ_U(vcr_fb_clut_kind(pal), VCR_FB_CLUT_PALETTE);
    CHECK(ramp[128] == 0xffffffUL, "the overbright signature the hw plan names");
    CHECK(pal[1] == 0x800000UL && pal[7] == 0xc0c0c0UL && pal[128] == 0x910000UL,
          "the palette signature the hw plan names (entries 1, 7, 128)");
}

TEST(fbshot_calls_its_picture_exact_only_at_24_32_bpp_point_sampled)
{
    /* the review (2026-12-14): Glide's 16 bpp overlay goes through a 2x2/4x1
     * dither-subtract filter before the lookup, and a 5/6-bit channel's index
     * into the bank is undocumented - so only the table's kind is exact there */
    CHECK(vcr_fb_clut_exact(3, 0x026c0101UL, 1), "Quake III's 32 bpp point-sampled overlay: exact");
    CHECK(!vcr_fb_clut_exact(1, 0x026c0101UL, 1), "a 565 overlay: approximate");
    CHECK(!vcr_fb_clut_exact(3, 0x026c0101UL | (2UL << 16), 1), "32 bpp through the 4x1 filter: approximate");
    CHECK(vcr_fb_clut_exact(3, 2UL << 16, 0), "the desktop has no overlay filter: exact at 32 bpp");
    CHECK(!vcr_fb_clut_exact(1, 0, 0), "a 16 bpp desktop: approximate");
    CHECK(!vcr_fb_clut_exact(0, 0, 0), "8 bpp is the palette path, not this one");
}

MUNIT_MAIN("vcr-kmd palette guard + fbshot colour table (include/vcr_palguard.h, vcr_fbshot.h)", {
    RUN(the_guard_holds_the_palette_while_glide_owns_the_chip);
    RUN(off_means_the_build_before_it);
    RUN(only_an_8bpp_pdev_has_a_palette);
    RUN(the_release_reloads_at_8bpp_when_armed);
    RUN(one_log_line_per_owner);
    RUN(the_palette_in_the_overlays_bank_is_the_false_colour_picture);
    RUN(fbshot_reads_the_bank_and_bypass_of_its_own_layer);
    RUN(fbshot_tells_identity_ramp_and_palette_apart);
    RUN(fbshot_calls_its_picture_exact_only_at_24_32_bpp_point_sampled);
})
