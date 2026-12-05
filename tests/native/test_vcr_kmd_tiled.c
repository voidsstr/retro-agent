/* test_vcr_kmd_tiled.c - TRUE-SOURCE test of the tiled buffer lab's rules
 * (voodoo-cleanroom/vcr-kmd/include/vcr_tiled.h): whether a colour or aux
 * buffer can be rendered TILED on the VSA-100, the stride word that says so,
 * the lab's per-target decision, and the patch VcrDd3dTarget applies to the
 * sequence vcr_3dseq.h builds (display/vcrdd_3d.c; the decision is made in
 * display/vcrdd_lab.c VcrDdLabTarget).
 *
 * The lab is MEASUREMENT ONLY (VCR_ESC_LAB, `vcrctl lab set <hex>`, RAM only):
 * one chip fills 0.236-0.955 px/clk under our HAL's LINEAR buffers and 1.89-
 * 1.98 under Glide's TILED ones (evidence/ss2_1204), and this is the switch
 * that A/Bs that on silicon. What it must never do is change a write while it
 * is off, or tile a buffer whose tiled pages are not its own bytes - both are
 * asserted here against the old (linear) answers, so the test fails if the
 * rules are loosened (see the mutation note in tests/README.md).
 *
 * The layout (VSA-100 spec; Glide h5 gsst.c 2191-2197 / 2957-2959, h3defs.h
 * SST_BUFFER_*): a tile is 128 bytes x 32 lines = 4 KB; tiled, the stride
 * register holds the width in tiles (bits 6:0) | SST_BUFFER_MEMORY_TILED
 * (bit 15); the base sits on a page.
 */
#include <string.h>
#include "munit.h"
#include "../../voodoo-cleanroom/vcr-kmd/include/vcr_tiled.h"

TEST(the_tile_is_glide_s) {
    /* gsst.c TILE_WIDTH_PXLS 64 x BYTES_PER_PIXEL 2, TILE_HEIGHT_PXLS 32 */
    CHECK_EQ_U(VCR_TILE_BYTES, 64u * 2u);
    CHECK_EQ_U(VCR_TILE_LINES, 32u);
    CHECK_EQ_U(VCR_TILE_PAGE, VCR_TILE_BYTES * VCR_TILE_LINES);
    CHECK_EQ_U(VCR_TILE_PAGE, 4096u);
    /* h3defs.h SST_BUFFER_TILE_STRIDE 0x7f, SST_BUFFER_MEMORY_TILED BIT(15) */
    CHECK_EQ_U(VCR_TILE_STRIDE_MAX, 0x7fu);
    CHECK_EQ_U(VCR_BS_TILED, 0x8000u);
    /* the registers the words go to */
    CHECK_EQ_U(V3D_COLBUFFERSTRIDE, 0x1f0u);
    CHECK_EQ_U(V3D_AUXBUFFERSTRIDE, 0x1f8u);
}

TEST(the_fill_case_modes_can_be_tiled) {
    /* d3dprobe perf --fill's mode, 1280x1024x16: 2560 bytes = 20 tiles, 1024
     * rows = 32 tile rows - Glide's strideInTiles for 1280 at 16 bpp */
    CHECK_EQ_U(vcr_tiled_check(0x00280000u, 2560, 1024, 0), VCR_TILED_OK);
    CHECK_EQ_U(vcr_tiled_word(2560), 0x8014u);
    /* the same at 32 bpp: 5120 bytes = 40 tiles (strideInTiles = w * 2 / 64) */
    CHECK_EQ_U(vcr_tiled_check(0x00500000u, 5120, 1024, 0), VCR_TILED_OK);
    CHECK_EQ_U(vcr_tiled_word(5120), 0x8028u);
    /* 1024x768, 640x480, 1152x864, 1280x960 at 16 bpp */
    CHECK_EQ_U(vcr_tiled_check(0x00180000u, 2048, 768, 0), VCR_TILED_OK);
    CHECK_EQ_U(vcr_tiled_word(2048), 0x8010u);
    CHECK_EQ_U(vcr_tiled_check(0x00096000u, 1280, 480, 0), VCR_TILED_OK);
    CHECK_EQ_U(vcr_tiled_word(1280), 0x800au);
    CHECK_EQ_U(vcr_tiled_check(0x01000000u, 2304, 864, 0), VCR_TILED_OK);
    CHECK_EQ_U(vcr_tiled_check(0x01000000u, 2560, 960, 0), VCR_TILED_OK);
    /* the widest and the narrowest the 7-bit field holds */
    CHECK_EQ_U(vcr_tiled_check(0, 127u * 128u, 32, 0), VCR_TILED_OK);
    CHECK_EQ_U(vcr_tiled_word(127u * 128u), 0x807fu);
    CHECK_EQ_U(vcr_tiled_check(0, 128, 32, 0), VCR_TILED_OK);
    CHECK_EQ_U(vcr_tiled_word(128), 0x8001u);
    /* offset 0 is a place (vcrdd_3d.h): a page-aligned base like any other */
    CHECK_EQ_U(vcr_tiled_check(0, 2560, 1024, 0), VCR_TILED_OK);
}

TEST(each_refusal_has_its_reason) {
    /* a heap block 16-byte aligned (dwZBufferAlign 16) but off a page */
    CHECK_EQ_U(vcr_tiled_check(0x00280010u, 2560, 1024, 0), VCR_TILED_WHY_BASE);
    CHECK_EQ_U(vcr_tiled_check(0x00280800u, 2560, 1024, 0), VCR_TILED_WHY_BASE);
    CHECK_EQ_U(vcr_tiled_check(0x00281000u, 2560, 1024, 0), VCR_TILED_OK);
    /* 800x600x16: 1600 bytes is 12.5 tiles */
    CHECK_EQ_U(vcr_tiled_check(0x00200000u, 1600, 600, 0), VCR_TILED_WHY_PITCH);
    CHECK_EQ_U(vcr_tiled_check(0x00200000u, 2560 + 16, 1024, 0), VCR_TILED_WHY_PITCH);
    /* the 7-bit field: no tiles, or 128 of them */
    CHECK_EQ_U(vcr_tiled_check(0, 0, 1024, 0), VCR_TILED_WHY_STRIDE);
    CHECK_EQ_U(vcr_tiled_check(0, 128u * 128u, 32, 0), VCR_TILED_WHY_STRIDE);
    /* 1600x1200 and 1920x1080 at 16 bpp: whole tiles across, a part tile row
     * down - refused with nothing to show the last row fits */
    CHECK_EQ_U(vcr_tiled_check(0x00200000u, 3200, 1200, 0), VCR_TILED_WHY_HEIGHT);
    CHECK_EQ_U(vcr_tiled_check(0x00200000u, 3840, 1080, 0), VCR_TILED_WHY_HEIGHT);
    CHECK_EQ_U(vcr_tiled_check(0, 2560, 0, 0), VCR_TILED_WHY_HEIGHT);
    CHECK_EQ_U(vcr_tiled_check(0, 2560, 0x1000, 0), VCR_TILED_WHY_HEIGHT);
    /* the first reason wins, so the log names one: base before pitch before
     * stride before rows */
    CHECK_EQ_U(vcr_tiled_check(0x10u, 1600, 600, 0), VCR_TILED_WHY_BASE);
    CHECK_EQ_U(vcr_tiled_check(0, 1600, 600, 0), VCR_TILED_WHY_PITCH);
    CHECK(VCR_TILED_OK == 0 && VCR_TILED_WHY_BASE != VCR_TILED_WHY_PITCH &&
          VCR_TILED_WHY_PITCH != VCR_TILED_WHY_STRIDE &&
          VCR_TILED_WHY_STRIDE != VCR_TILED_WHY_HEIGHT && VCR_TILED_WHY_HEIGHT < VCR_TILED_WHY_COUNT,
          "distinct reasons in the log");
    CHECK(strcmp(vcr_tiled_why(VCR_TILED_WHY_HEIGHT), vcr_tiled_why(VCR_TILED_WHY_PITCH)) != 0,
          "and distinct words");
}

TEST(a_part_tile_row_needs_an_allocation_that_holds_it) {
    /* 1600x1200x16: tiled, 25 tiles x 38 tile rows = 3,891,200 bytes; the
     * linear buffer is 3,840,000 - the pages of the last tile row run
     * pitch x (32 - 1200 % 32) = 51,200 bytes past it */
    CHECK_EQ_U(vcr_tiled_footprint(3200, 1200), 3891200u);
    CHECK_EQ_U(vcr_tiled_footprint(3200, 1200) - 3200u * 1200u, 3200u * (32u - 1200u % 32u));
    /* its own block (pitch x rows) does not hold it; one byte short does
     * not; the whole pages do */
    CHECK_EQ_U(vcr_tiled_check(0x00200000u, 3200, 1200, 3200u * 1200u), VCR_TILED_WHY_HEIGHT);
    CHECK_EQ_U(vcr_tiled_check(0x00200000u, 3200, 1200, 3891199u), VCR_TILED_WHY_HEIGHT);
    CHECK_EQ_U(vcr_tiled_check(0x00200000u, 3200, 1200, 3891200u), VCR_TILED_OK);
    CHECK_EQ_U(vcr_tiled_check(0x00200000u, 3200, 1200, 0x01000000u), VCR_TILED_OK);
    /* an allocation proves nothing for a bad base or pitch */
    CHECK_EQ_U(vcr_tiled_check(0x00200010u, 3200, 1200, 0x01000000u), VCR_TILED_WHY_BASE);
    CHECK_EQ_U(vcr_tiled_check(0x00200000u, 1600, 600, 0x01000000u), VCR_TILED_WHY_PITCH);
}

TEST(whole_tile_rows_are_exactly_the_linear_bytes) {
    /* the reason no allocation is asked for: tiled and linear cover the same
     * bytes, every mode the fill cases run */
    static const unsigned pr[][2] = {
        { 2560, 1024 }, { 5120, 1024 }, { 2048, 768 }, { 4096, 768 }, { 1280, 480 },
        { 2304, 864 }, { 2560, 960 }, { 128, 32 }, { 127u * 128u, 64 },
    };
    unsigned i;
    for (i = 0; i < sizeof pr / sizeof pr[0]; i++) {
        CHECK_EQ_U(vcr_tiled_footprint(pr[i][0], pr[i][1]), pr[i][0] * pr[i][1]);
        CHECK_EQ_U(vcr_tiled_check(0x00400000u, pr[i][0], pr[i][1], 0), VCR_TILED_OK);
    }
}

TEST(the_word_is_glide_s_never_the_linear_one) {
    unsigned t;
    /* what the HAL writes today for the fill mode's buffers, and what the lab
     * writes instead: bit 15 is the whole difference in kind */
    CHECK_EQ_U(BS_LINEAR_STRIDE(2560), 0xa00u);
    CHECK(!(BS_LINEAR_STRIDE(2560) & VCR_BS_TILED), "a linear stride never carries bit 15");
    CHECK(vcr_tiled_word(2560) != BS_LINEAR_STRIDE(2560), "the tiled word is not the old one");
    /* every word the check can accept: the tile count in 6:0, bit 15, the
     * reserved 13:7 clear */
    for (t = 1; t <= VCR_TILE_STRIDE_MAX; t++) {
        unsigned w = vcr_tiled_word(t * VCR_TILE_BYTES);
        CHECK_EQ_U(w & 0x7fu, t);
        CHECK_EQ_U(w & 0x3f80u, 0u);
        CHECK_EQ_U(w & ~0x807fu, 0u);
        CHECK(w & VCR_BS_TILED, "bit 15 set");
    }
}

TEST(the_lab_off_or_not_a_vsa100_decides_nothing) {
    vcr_tiled_target d;
    /* nothing asked: both words 0, whatever the buffers */
    memset(&d, 0xa5, sizeof d);
    vcr_tiled_decide(1, 0, 0, 0x00280000u, 2560, 0, 0, 1, 0x00500000u, 2560, 2560u * 1024u, 1024, &d);
    CHECK(!d.col_word && !d.aux_word && !d.col_asked && !d.aux_asked, "off: linear");
    CHECK(d.col_why == VCR_TILED_OK && d.aux_why == VCR_TILED_OK, "off: nothing refused");
    /* a Banshee/Voodoo3 (no napalm) is never tiled, whatever is asked */
    vcr_tiled_decide(0, 1, 1, 0x00280000u, 2560, 0, 0, 1, 0x00500000u, 2560, 2560u * 1024u, 1024, &d);
    CHECK(!d.col_word && !d.aux_word && !d.col_asked && !d.aux_asked, "not a VSA-100: linear");
}

TEST(the_lab_tiles_what_it_is_asked_and_nothing_else) {
    vcr_tiled_target d;
    /* VCR_LAB_TILED_Z: the aux buffer alone */
    vcr_tiled_decide(1, 0, 1, 0x00280000u, 2560, 0, 0, 1, 0x00500000u, 2560, 2560u * 1024u, 1024, &d);
    CHECK_EQ_U(d.col_word, 0u);
    CHECK_EQ_U(d.aux_word, 0x8014u);
    CHECK(!d.col_asked && d.aux_asked && d.aux_why == VCR_TILED_OK, "Z only");
    /* VCR_LAB_TILED_RT | Z: both */
    vcr_tiled_decide(1, 1, 1, 0x00280000u, 2560, 0, 0, 1, 0x00500000u, 2560, 2560u * 1024u, 1024, &d);
    CHECK_EQ_U(d.col_word, 0x8014u);
    CHECK_EQ_U(d.aux_word, 0x8014u);
    /* the colour alone */
    vcr_tiled_decide(1, 1, 0, 0x00280000u, 2560, 0, 0, 1, 0x00500000u, 2560, 2560u * 1024u, 1024, &d);
    CHECK(d.col_word == 0x8014u && !d.aux_word && !d.aux_asked, "colour only");
    /* Z asked, no Z on the target: nothing to tile, nothing refused */
    vcr_tiled_decide(1, 0, 1, 0x00280000u, 2560, 0, 0, 0, 0, 0, 0, 1024, &d);
    CHECK(!d.aux_word && !d.aux_asked && d.aux_why == VCR_TILED_OK, "no Z: not asked");
    /* each buffer on its own: a Z off a page is refused and stays linear,
     * the colour beside it is tiled */
    vcr_tiled_decide(1, 1, 1, 0x00280000u, 2560, 0, 0, 1, 0x00500010u, 2560, 2560u * 1024u, 1024, &d);
    CHECK(d.col_word == 0x8014u && !d.aux_word, "the Z refused alone");
    CHECK(d.aux_asked && d.aux_why == VCR_TILED_WHY_BASE, "with its reason");
    /* rows are the target's: a Z taller than an 1200-row target holds the
     * last tile row (1216 rows of its own), the target's colour does not */
    vcr_tiled_decide(1, 1, 1, 0x00200000u, 3200, 3200u * 1200u, 0, 1, 0x00600000u, 3200,
                     3200u * 1216u, 1200, &d);
    CHECK(!d.col_word && d.col_why == VCR_TILED_WHY_HEIGHT, "1200 rows in a 1200-row block");
    CHECK_EQ_U(d.aux_word, 0x8019u);
}

TEST(the_colour_and_the_z_each_use_their_own_pitch) {
    vcr_tiled_target d;
    /* a Z may be wider than its target (vcr_rtfmt.h vcr_rt_zcheck asks only
     * z_pitch >= width x bytes and a Z at least as large), and the aux
     * stride is the Z's own (vcr_3dseq.h: z_pitch ? z_pitch : rt_pitch):
     * a 640x480x16 target, 1280 bytes = 10 tiles, over a 1024x768x16 Z,
     * 2048 bytes = 16 tiles */
    vcr_tiled_decide(1, 1, 1, 0x00280000u, 1280, 1280u * 480u, 0, 1, 0x00500000u, 2048,
                     2048u * 768u, 480, &d);
    CHECK_EQ_U(d.col_word, 0x800au);
    CHECK_EQ_U(d.aux_word, 0x8010u);
    CHECK(d.col_why == VCR_TILED_OK && d.aux_why == VCR_TILED_OK, "both tiled, each its own width");
    /* a Z whose pitch is not whole tiles is refused on ITS pitch; the colour
     * beside it, whose pitch is, is tiled */
    vcr_tiled_decide(1, 1, 1, 0x00280000u, 1280, 1280u * 480u, 0, 1, 0x00500000u, 2000,
                     2000u * 768u, 480, &d);
    CHECK(d.col_word == 0x800au && !d.aux_word, "the Z refused alone");
    CHECK_EQ_U(d.aux_why, VCR_TILED_WHY_PITCH);
    /* the other way round: an 800x600 colour (1600 bytes, 12.5 tiles) is
     * refused on its pitch while its 1024x768 Z is tiled - at 600 rows, a
     * part tile row, which only the Z's OWN allocation can hold: 2048 x 768
     * = 1,572,864 bytes >= 16 tiles x 19 tile rows x 4 KB = 1,245,184; the
     * colour's (1600 x 600 = 960,000) would not */
    vcr_tiled_decide(1, 1, 1, 0x00280000u, 1600, 1600u * 600u, 0, 1, 0x00500000u, 2048,
                     2048u * 768u, 600, &d);
    CHECK(!d.col_word && d.col_why == VCR_TILED_WHY_PITCH, "the colour refused on its pitch");
    CHECK_EQ_U(vcr_tiled_footprint(2048, 600), 1245184u);
    CHECK_EQ_U(d.aux_word, 0x8010u);
    CHECK_EQ_U(vcr_tiled_check(0x00500000u, 2048, 600, 1600u * 600u), VCR_TILED_WHY_HEIGHT);
    /* and each base on its own: the colour off a page, the Z on one */
    vcr_tiled_decide(1, 1, 1, 0x00280010u, 1280, 1280u * 480u, 0, 1, 0x00500000u, 2048,
                     2048u * 768u, 480, &d);
    CHECK(!d.col_word && d.col_why == VCR_TILED_WHY_BASE, "the colour refused on its base");
    CHECK_EQ_U(d.aux_word, 0x8010u);
}

TEST(a_texture_is_never_tiled) {
    vcr_tiled_target d;
    unsigned i;
    /* render to texture: a 256x256x16 colour target - 512 bytes = 4 tiles, 8
     * tile rows, on a page, a shape the check accepts - that the TMU samples
     * and TEXBLT copies, both linearly. Refused for being a texture; its Z
     * (never a texture: the HAL lists no depth texture format) is tiled */
    CHECK_EQ_U(vcr_tiled_check(0x00300000u, 512, 256, 512u * 256u), VCR_TILED_OK);
    vcr_tiled_decide(1, 1, 1, 0x00300000u, 512, 512u * 256u, 1, 1, 0x00400000u, 512,
                     512u * 256u, 256, &d);
    CHECK(d.col_asked && !d.col_word, "asked, refused, linear");
    CHECK_EQ_U(d.col_why, VCR_TILED_WHY_TEXTURE);
    CHECK_EQ_U(d.aux_word, 0x8004u);
    /* the same surface as a plain target is tiled */
    vcr_tiled_decide(1, 1, 1, 0x00300000u, 512, 512u * 256u, 0, 1, 0x00400000u, 512,
                     512u * 256u, 256, &d);
    CHECK_EQ_U(d.col_word, 0x8004u);
    /* a texture of a bad shape too: being a texture is the reason given */
    vcr_tiled_decide(1, 1, 0, 0x00300010u, 500, 0, 1, 0, 0, 0, 0, 250, &d);
    CHECK_EQ_U(d.col_why, VCR_TILED_WHY_TEXTURE);
    /* the colour not asked: nothing refused, a texture or not */
    vcr_tiled_decide(1, 0, 1, 0x00300000u, 512, 512u * 256u, 1, 1, 0x00400000u, 512,
                     512u * 256u, 256, &d);
    CHECK(!d.col_asked && !d.col_word && d.col_why == VCR_TILED_OK, "not asked");
    CHECK_EQ_U(d.aux_word, 0x8004u);
    /* not a VSA-100: nothing asked, nothing refused */
    vcr_tiled_decide(0, 1, 1, 0x00300000u, 512, 512u * 256u, 1, 1, 0x00400000u, 512,
                     512u * 256u, 256, &d);
    CHECK(!d.col_asked && !d.aux_asked && d.col_why == VCR_TILED_OK, "not a VSA-100");
    /* its own reason in the log, one word set apart from the others */
    CHECK_EQ_U(VCR_TILED_WHY_TEXTURE, 5u);
    CHECK_EQ_U(VCR_TILED_WHY_COUNT, 6u);
    for (i = 0; i < VCR_TILED_WHY_COUNT; i++)
        if (i != VCR_TILED_WHY_TEXTURE)
            CHECK(strcmp(vcr_tiled_why(i), vcr_tiled_why(VCR_TILED_WHY_TEXTURE)) != 0,
                  "a distinct reason");
    CHECK(strcmp(vcr_tiled_why(VCR_TILED_WHY_COUNT), "?") == 0, "nothing past the last");
}

TEST(the_desktop_s_room_is_its_own_pages) {
    /* the alloc a colour buffer at the desktop's place gets: the desktop's
     * own pages, on every layout the driver builds. 1600x1200x16 on a 32 MB
     * chip: 3,840,000 bytes, 938 pages = 3,842,048 - and tiled, 1200 rows
     * (37.5 tile rows) cover 3,891,200, 49,152 bytes past them */
    const unsigned fb = 32u << 20, n = 3200u * 1200u, pages = 3842048u, pin = 16u << 20;
    unsigned top;
    CHECK_EQ_U(pages, ((n + 4095u) / 4096u) * 4096u);
    CHECK_EQ_U(vcr_tiled_footprint(3200, 1200) - pages, 49152u);
    /* the default: the desktop is the top page-rounded block
     * (vcr_desktop_offset), its room the rest of memory - refused */
    top = fb - pages;
    CHECK_EQ_U(vcr_tiled_desk_room(top, n, fb), pages);
    CHECK_EQ_U(vcr_tiled_desk_room(top, n, fb), fb - top);
    CHECK_EQ_U(vcr_tiled_check(top, 3200, 1200, vcr_tiled_desk_room(top, n, fb)),
               VCR_TILED_WHY_HEIGHT);
    /* pinned (Diag\DesktopOffset) at 16 MB: the same pages, refused - the old
     * room, everything from the desktop to the end of memory, let the last
     * tile row run 49,152 bytes past the desktop (into no surface today,
     * but not the desktop's) */
    CHECK_EQ_U(vcr_tiled_desk_room(pin, n, fb), pages);
    CHECK_EQ_U(vcr_tiled_check(pin, 3200, 1200, vcr_tiled_desk_room(pin, n, fb)),
               VCR_TILED_WHY_HEIGHT);
    CHECK_EQ_U(vcr_tiled_check(pin, 3200, 1200, fb - pin), VCR_TILED_OK);
    /* the VM: desktop at 0, the heap from the next page up (vcr_ddheap.h) */
    CHECK_EQ_U(vcr_tiled_desk_room(0, n, fb), pages);
    CHECK_EQ_U(vcr_tiled_check(0, 3200, 1200, vcr_tiled_desk_room(0, n, fb)),
               VCR_TILED_WHY_HEIGHT);
    /* whole tile rows need no room beyond the desktop: tiled they are its
     * own bytes - 1280x1024 pinned is tiled */
    CHECK_EQ_U(vcr_tiled_desk_room(pin, 2560u * 1024u, fb), 2560u * 1024u);
    CHECK_EQ_U(vcr_tiled_check(pin, 2560, 1024, vcr_tiled_desk_room(pin, 2560u * 1024u, fb)),
               VCR_TILED_OK);
    /* never past the end of video memory; nothing for a desktop outside it */
    CHECK_EQ_U(vcr_tiled_desk_room(fb - 0x1000u, 0x10000u, fb), 0x1000u);
    CHECK_EQ_U(vcr_tiled_desk_room(fb, n, fb), 0u);
    CHECK_EQ_U(vcr_tiled_desk_room(fb + 0x1000u, n, fb), 0u);
    /* a size past the rest of memory is the rest of memory - never a sum that
     * wrapped: (ULONG)lDelta * cy from a negative lDelta would otherwise end
     * 1.5 MB BELOW the desktop and leave a 4 GB room */
    CHECK_EQ_U(vcr_tiled_desk_room(pin, 0xffe80000u, fb), fb - pin);
    CHECK_EQ_U(vcr_tiled_desk_room(0x1000u, 0xffffffffu, 0x2000u), 0x1000u);
    /* out to the end of the page the last byte is on - not a page more */
    CHECK_EQ_U(vcr_tiled_desk_room(0xf00u, 0x100u, fb), 0x100u);
    CHECK_EQ_U(vcr_tiled_desk_room(0xf00u, 0x101u, fb), 0x1100u);
    CHECK_EQ_U(vcr_tiled_desk_room(0x1000u, 0x1000u, fb), 0x1000u);
    CHECK_EQ_U(vcr_tiled_desk_room(0x1000u, 0x1001u, fb), 0x2000u);
}

TEST(each_word_lands_on_its_own_register) {
    vcr_regw w[VCR_3D_TARGET_MAX], o[VCR_3D_TARGET_MAX];
    unsigned n, i, k;
    /* the 640x480x16 target over the 1024x768 Z: two different words */
    n = vcr_3d_target_seq(1, 0, VCR_RT_16, 0x00280000u, 1280, 0x00500000u, 2048, 640, 480, w);
    CHECK_EQ_U(n, 7u);
    memcpy(o, w, sizeof w);
    CHECK_EQ_U(vcr_tiled_patch(w, n, 0x800au, 0x8010u), 2u);
    for (i = k = 0; i < n; i++) {
        CHECK_EQ_U(w[i].off, o[i].off);
        if (w[i].off == V3D_COLBUFFERSTRIDE) {
            CHECK_EQ_U(w[i].val, 0x800au);
            k++;
        } else if (w[i].off == V3D_AUXBUFFERSTRIDE) {
            CHECK_EQ_U(w[i].val, 0x8010u);
            k++;
        } else
            CHECK_EQ_U(w[i].val, o[i].val);
    }
    CHECK_EQ_U(k, 2u);
    /* the colour's word alone: only the colour's stride write changes, the
     * aux stays the Z's linear 2048 */
    memcpy(w, o, sizeof w);
    CHECK_EQ_U(vcr_tiled_patch(w, n, 0x800au, 0), 1u);
    for (i = k = 0; i < n; i++) {
        if (w[i].val != o[i].val) {
            k++;
            CHECK_EQ_U(w[i].off, V3D_COLBUFFERSTRIDE);
            CHECK_EQ_U(w[i].val, 0x800au);
        }
        if (w[i].off == V3D_AUXBUFFERSTRIDE)
            CHECK_EQ_U(w[i].val, BS_LINEAR_STRIDE(2048));
    }
    CHECK_EQ_U(k, 1u);
}

TEST(the_patch_changes_the_stride_writes_and_nothing_else) {
    vcr_regw w[VCR_3D_TARGET_MAX], o[VCR_3D_TARGET_MAX];
    unsigned n, i, k;
    /* a VSA-100 16 bpp target at 1280x1024: renderMode + the six */
    n = vcr_3d_target_seq(1, 0, VCR_RT_16, 0x00280000u, 2560, 0x00500000u, 2560, 1280, 1024, w);
    CHECK_EQ_U(n, 7u);
    memcpy(o, w, sizeof w);
    /* words 0: the lab off - not one write changes */
    CHECK_EQ_U(vcr_tiled_patch(w, n, 0, 0), 0u);
    CHECK(memcmp(o, w, sizeof w) == 0, "off: the proven sequence, byte for byte");
    /* the aux word alone */
    CHECK_EQ_U(vcr_tiled_patch(w, n, 0, 0x8014u), 1u);
    for (i = k = 0; i < n; i++) {
        CHECK_EQ_U(w[i].off, o[i].off);
        if (w[i].val != o[i].val) {
            k++;
            CHECK_EQ_U(w[i].off, V3D_AUXBUFFERSTRIDE);
            CHECK_EQ_U(w[i].val, 0x8014u);
        }
    }
    CHECK_EQ_U(k, 1u);
    /* both: exactly the two stride writes; the bases stay byte offsets */
    memcpy(w, o, sizeof w);
    CHECK_EQ_U(vcr_tiled_patch(w, n, 0x8014u, 0x8014u), 2u);
    for (i = k = 0; i < n; i++) {
        if (w[i].off == V3D_COLBUFFERSTRIDE || w[i].off == V3D_AUXBUFFERSTRIDE) {
            CHECK_EQ_U(w[i].val, 0x8014u);
            k++;
        } else
            CHECK_EQ_U(w[i].val, o[i].val);
        if (w[i].off == V3D_COLBUFFERADDR)
            CHECK_EQ_U(w[i].val, 0x00280000u);
        if (w[i].off == V3D_AUXBUFFERADDR)
            CHECK_EQ_U(w[i].val, 0x00500000u);
    }
    CHECK_EQ_U(k, 2u);
    /* a 32 bpp target's stencil pair and renderMode are not stride writes */
    n = vcr_3d_target_seq(1, 1, VCR_RT_32, 0x00280000u, 5120, 0x00780000u, 5120, 1280, 1024, w);
    CHECK_EQ_U(n, 9u);
    memcpy(o, w, sizeof w);
    CHECK_EQ_U(vcr_tiled_patch(w, n, 0x8028u, 0x8028u), 2u);
    for (i = 0; i < 3; i++)
        CHECK(w[i].off == o[i].off && w[i].val == o[i].val, "renderMode + stencil untouched");
    /* a refused target is no sequence: nothing to patch */
    CHECK_EQ_U(vcr_tiled_patch(w, 0, 0x8014u, 0x8014u), 0u);
}

MUNIT_MAIN("vcr-kmd tiled buffer lab (vcr_tiled.h)", {
    RUN(the_tile_is_glide_s);
    RUN(the_fill_case_modes_can_be_tiled);
    RUN(each_refusal_has_its_reason);
    RUN(a_part_tile_row_needs_an_allocation_that_holds_it);
    RUN(whole_tile_rows_are_exactly_the_linear_bytes);
    RUN(the_word_is_glide_s_never_the_linear_one);
    RUN(the_lab_off_or_not_a_vsa100_decides_nothing);
    RUN(the_lab_tiles_what_it_is_asked_and_nothing_else);
    RUN(the_colour_and_the_z_each_use_their_own_pitch);
    RUN(a_texture_is_never_tiled);
    RUN(the_desktop_s_room_is_its_own_pages);
    RUN(the_patch_changes_the_stride_writes_and_nothing_else);
    RUN(each_word_lands_on_its_own_register);
})
