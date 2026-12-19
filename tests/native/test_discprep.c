/* test_discprep.c - TRUE-SOURCE: compiles the REAL agent/shared/discprep.h,
 * the decisions behind agent/src/discprep.c (agent 1.106.0, DISCPREP: the
 * agent identifies the installed titles that need a disc and mounts their
 * images at startup).
 *
 * THE OLD BEHAVIOUR (<= 1.105.x): nothing at startup. .186 (Windows 7) had no
 * mounter, so every disc title's Play shortcut was suppressed there, and a
 * silent WinCDEmu install stopped at Windows' driver-trust prompt.
 */
#include "munit.h"
#include <string.h>

#include "../../agent/shared/discprep.h"

/* Descent 3's requires.json after the 2026-12-19 library fix: the word is in
 * the notes, the array is empty. That is NOT a disc title. */
static const char d3_after[] =
    "{\n  \"title\": \"Descent3\",\n  \"requires_capabilities\": [],\n"
    "  \"notes\": \"No disc. disc_mount was dropped 2026-12-19 - it was hiding "
    "every Descent 3 shortcut.\"\n}\n";

/* The same file before the fix: a title-level requirement. */
static const char d3_before[] =
    "{\"title\":\"Descent3\",\"requires_capabilities\":[\"disc_mount\"],"
    "\"notes\":\"The launcher mounts a disc image.\"}";

/* Descent 2: only one shortcut needs the disc, the others carry [] or none. */
static const char d2[] =
    "{\"shortcuts\":{\"Play Descent 2.bat\":{\"requires_capabilities\":[]},"
    "\"Play Descent 2 - original Win95.bat\":{\"requires_capabilities\":[\"disc_mount\"]}}}";

TEST(a_mention_in_the_notes_is_not_a_requirement)
{
    CHECK(!dp_needs_disc(d3_after), "Descent 3's note must not read as disc_mount");
    CHECK(!dp_needs_disc("{\"notes\":\"\\\"requires_capabilities\\\": [\\\"disc_mount\\\"]\"}"),
          "an escaped array inside a string is text, not JSON");
    CHECK(!dp_needs_disc("{\"requires_capabilities\":[\"disc_mounter\"]}"), "a different word");
    CHECK(!dp_needs_disc(""), "empty file");
    CHECK(!dp_needs_disc(NULL), "no file");
}

TEST(a_declared_requirement_is_found_at_any_level)
{
    CHECK(dp_needs_disc(d3_before), "title level");
    CHECK(dp_needs_disc(d2), "shortcut level");
    CHECK(dp_needs_disc("{ \"requires_capabilities\" :\r\n [ \"x\", \"disc_mount\" ] }"),
          "whitespace and CRLF around the array");
}

TEST(a_cue_sheet_beats_its_bin_and_non_images_are_ignored)
{
    CHECK(dp_image_rank("MIDTOWN.CUE") < dp_image_rank("MIDTOWN.BIN"), "cue before bin");
    CHECK(dp_image_rank("BF1942_Disc1.iso") < dp_image_rank("x.cue"), "iso first");
    CHECK_EQ_I(dp_image_rank("readme.txt"), 0);
    CHECK_EQ_I(dp_image_rank("iso"), 0);        /* a bare extension is not a file */
    CHECK_EQ_I(dp_image_rank(NULL), 0);
    CHECK(dp_image_rank("System Shock 2 (USA).bin") > 0, "spaces and parentheses are fine");
}

static void put_pvd(unsigned char *d, const char *label)
{
    size_t i, n = strlen(label);
    d[0] = 1; memcpy(d + 1, "CD001", 5);
    for (i = 0; i < 32; i++) d[40 + i] = (unsigned char)(i < n ? label[i] : ' ');
}

TEST(the_volume_label_is_read_from_cooked_and_raw_sectors)
{
    unsigned char s[2352];
    char out[33];

    memset(s, 0, sizeof(s));
    put_pvd(s, "MOHAA_DISK1");                  /* what .186 showed for E: */
    CHECK(dp_pvd_label(s, 2048, out), "cooked .iso");
    CHECK(strcmp(out, "MOHAA_DISK1") == 0, out);

    memset(s, 0, sizeof(s));
    put_pvd(s + 16, "SOF");                     /* raw mode 1 */
    CHECK(dp_pvd_label(s, sizeof(s), out) && strcmp(out, "SOF") == 0, "mode 1 raw");

    memset(s, 0, sizeof(s));
    put_pvd(s + 24, "STARCRAFT");               /* raw mode 2 form 1 */
    CHECK(dp_pvd_label(s, sizeof(s), out) && strcmp(out, "STARCRAFT") == 0, "mode 2 raw");
}

static void put_joliet(unsigned char *d, const char *label)
{
    size_t i, n = strlen(label);
    d[0] = 2; memcpy(d + 1, "CD001", 5);
    d[88] = '%'; d[89] = '/'; d[90] = 'E';
    for (i = 0; i < 16; i++) { d[40 + 2 * i] = 0; d[41 + 2 * i] = (unsigned char)(i < n ? label[i] : ' '); }
}

TEST(the_joliet_name_is_what_windows_shows)
{
    /* Max Payne's disc: PVD MAX_PAYNE, Joliet "Max Payne" - the drive read
     * the second, and a PVD-only match reported a good mount as FAILED. */
    unsigned char s[2352];
    char out[33];
    memset(s, 0, sizeof(s));
    put_joliet(s + 16, "Max Payne");
    CHECK(dp_joliet_label(s, sizeof(s), out), "raw mode 1 SVD");
    CHECK(strcmp(out, "Max Payne") == 0, out);
    CHECK(!dp_pvd_label(s, sizeof(s), out), "an SVD is not a PVD");

    memset(s, 0, sizeof(s));
    put_pvd(s, "MAX_PAYNE");
    CHECK(!dp_joliet_label(s, sizeof(s), out), "a PVD is not Joliet");
    memset(s, 0, sizeof(s));
    put_joliet(s, "X");
    s[90] = 'Z';                                /* type 2 without the Joliet escape */
    CHECK(!dp_joliet_label(s, sizeof(s), out), "an SVD that is not Joliet");
}

TEST(no_descriptor_means_no_label)
{
    unsigned char s[2352];
    char out[33];
    memset(s, 0, sizeof(s));
    CHECK(!dp_pvd_label(s, sizeof(s), out), "zeros");
    CHECK(out[0] == '\0', "out cleared");
    put_pvd(s, "");
    CHECK(!dp_pvd_label(s, sizeof(s), out), "an all-space label is no label");
    put_pvd(s, "TRUNCATED");
    CHECK(!dp_pvd_label(s, 40, out), "a short read never reads past the buffer");
}

TEST(the_cue_names_its_data_file)
{
    char f[64];
    CHECK(dp_cue_file("FILE \"REVOLT.BIN\" BINARY\r\n  TRACK 01 MODE1/2352\r\n", f, sizeof(f)), "quoted");
    CHECK(strcmp(f, "REVOLT.BIN") == 0, f);
    CHECK(dp_cue_file("REM x\nfile KINGPIN.BIN BINARY\n", f, sizeof(f)) && strcmp(f, "KINGPIN.BIN") == 0,
          "unquoted, lower-case keyword, after a REM");
    CHECK(!dp_cue_file("TRACK 01 AUDIO\n", f, sizeof(f)), "no FILE line");
    CHECK(!dp_cue_file("FILE \"abcdefghij.bin\" BINARY\n", f, 8), "too long for the buffer");
}

TEST(autoplay_for_cd_drives_is_switched_off_and_nothing_else_changes)
{
    CHECK_EQ_U(dp_autorun_value(0, 0), 0xB1u);      /* absent: Windows' 0x91 + CD */
    CHECK_EQ_U(dp_autorun_value(1, 0x91), 0xB1u);
    CHECK_EQ_U(dp_autorun_value(1, 0xFF), 0xFFu);   /* already everything off */
    CHECK_EQ_U(dp_autorun_value(1, 0x04), 0x24u);   /* other bits kept as they were */
}

TEST(mounting_leaves_letters_free)
{
    CHECK_EQ_I(dp_premount_count(0, 20, 6, 0), 0);
    CHECK_EQ_I(dp_premount_count(5, 4, 6, 0), 0);   /* only the reserve is left */
    CHECK_EQ_I(dp_premount_count(5, 6, 6, 0), 2);
    CHECK_EQ_I(dp_premount_count(5, 20, 6, 0), 5);
    CHECK_EQ_I(dp_premount_count(30, 22, 6, 0), DP_MAX_PREMOUNT);   /* .145/.186: 12 held */
}

TEST(xp_stops_well_short_of_wincdemus_eight_drives)
{
    /* .124, 2026-12-19: 11 asked for, drives 9-11 vanished, a fresh 9th failed */
    CHECK_EQ_I(dp_premount_count(11, 22, 5, 0), DP_XP_MAX_MOUNTED);
    CHECK(DP_XP_MAX_MOUNTED <= 6, "leave launcher slots under the 8 measured");
    CHECK_EQ_I(dp_premount_count(11, 22, 5, 3), DP_XP_MAX_MOUNTED - 3);  /* already-mounted count */
    CHECK_EQ_I(dp_premount_count(11, 22, 5, 9), 0);                      /* never negative */
    CHECK_EQ_I(dp_premount_count(11, 22, 6, 9), 11);                     /* Win7 unaffected */
}

TEST(install_only_where_it_cannot_hang_on_a_prompt)
{
    /* .186 on 2026-12-19: Windows 7, managed, nothing installed, 15 disc titles */
    CHECK(dp_install_refusal(6, 1, DP_MOUNTER_NONE, 15, 0, 1, 1) == NULL, ".186 installs");
    CHECK(dp_install_refusal(5, 1, DP_MOUNTER_NONE, 15, 0, 1, 1) != NULL, "XP never");
    CHECK(dp_install_refusal(0, 1, DP_MOUNTER_NONE, 15, 0, 1, 1) != NULL, "9x never");
    CHECK(dp_install_refusal(6, 1, DP_MOUNTER_NONE, 15, 0, 1, 0) != NULL,
          "no certificate = the install would stop at the trust prompt");
    CHECK(dp_install_refusal(6, 1, DP_MOUNTER_NONE, 15, 0, 0, 1) != NULL, "no installer");
    CHECK(dp_install_refusal(6, 1, DP_MOUNTER_DT, 15, 0, 1, 1) != NULL, "DT already there");
    CHECK(dp_install_refusal(6, 1, DP_MOUNTER_OTHER, 15, 0, 1, 1) != NULL, "some other mounter");
    CHECK(dp_install_refusal(6, 1, DP_MOUNTER_NONE, 0, 0, 1, 1) != NULL, "nothing needs one");
    CHECK(dp_install_refusal(6, 0, DP_MOUNTER_NONE, 15, 0, 1, 1) != NULL, "modern host");
    CHECK(dp_install_refusal(6, 1, DP_MOUNTER_NONE, 15, 1, 1, 1) != NULL, "operator opt-out");
}

MUNIT_MAIN("disc titles at startup (agent/shared/discprep.h, agent 1.106.0)",
    RUN(a_mention_in_the_notes_is_not_a_requirement);
    RUN(a_declared_requirement_is_found_at_any_level);
    RUN(a_cue_sheet_beats_its_bin_and_non_images_are_ignored);
    RUN(the_volume_label_is_read_from_cooked_and_raw_sectors);
    RUN(the_joliet_name_is_what_windows_shows);
    RUN(no_descriptor_means_no_label);
    RUN(the_cue_names_its_data_file);
    RUN(autoplay_for_cd_drives_is_switched_off_and_nothing_else_changes);
    RUN(mounting_leaves_letters_free);
    RUN(xp_stops_well_short_of_wincdemus_eight_drives);
    RUN(install_only_where_it_cannot_hang_on_a_prompt);
)
