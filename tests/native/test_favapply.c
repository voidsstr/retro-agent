/* test_favapply.c - TRUE-SOURCE: compiles the REAL agent/shared/favapply.h,
 * the decisions behind the agent applying a box's staged game-server
 * favourites at GAME LAUNCH (agent 1.104.0).
 *
 * THE OLD-BUGGY BEHAVIOUR: nothing on the box put favourites back. The host
 * pushed every five minutes and GAMESYNC copied the library's autoexec.cfg /
 * UT2004.ini back over them (measured on .171), the host refused to write
 * while the game was running, and a box powered on for a session read its
 * config before the first pass ever reached it. The in-game list was empty
 * and every log said the push had succeeded.
 *
 * The one thing these tests exist to pin is the REFUSAL: an unrecognised
 * target is left alone. A launcher hook that overwrites somebody's tuned
 * config is worse than no favourites at all.
 */
#include "munit.h"
#include <string.h>

#include "../../agent/shared/favapply.h"

static unsigned long crcof(const char *s)
{
    return fa_crc32(0, (const unsigned char *)s, (unsigned long)strlen(s));
}

TEST(crc32_is_the_standard_reflected_one)
{
    /* The known answer for "123456789" - so a future table-driven rewrite
     * cannot quietly change what a staged fingerprint means. */
    CHECK_EQ_I((int)(crcof("123456789") == 0xCBF43926UL), 1);
    CHECK_EQ_I((int)(fa_crc32(0, (const unsigned char *)"", 0) == 0UL), 1);
}

TEST(an_index_line_parses_into_target_payload_and_fingerprints)
{
    fa_entry_t e;
    CHECK_EQ_I(fa_parse_line(
        "C:\\Games\\Quake3\tC:\\Games\\Quake3\\baseq3\\autoexec.cfg\t"
        "C:\\RETRO_AGENT\\FAVS\\quake3.fav\t1234:deadbeef\t"
        "900:00c0ffee,1200:12345678\r\n", &e), 1);
    CHECK(strcmp(e.gamedir, "C:\\Games\\Quake3") == 0, "gamedir");
    CHECK(strcmp(e.target, "C:\\Games\\Quake3\\baseq3\\autoexec.cfg") == 0, "target");
    CHECK(strcmp(e.payload, "C:\\RETRO_AGENT\\FAVS\\quake3.fav") == 0, "payload");
    CHECK_EQ_I((int)e.want_len, 1234);
    CHECK_EQ_I((int)(e.want_crc == 0xDEADBEEFUL), 1);
    CHECK_EQ_I(e.naccept, 2);
    CHECK_EQ_I((int)e.acc_len[0], 900);
    CHECK_EQ_I((int)(e.acc_crc[0] == 0x00C0FFEEUL), 1);
    CHECK_EQ_I((int)e.acc_len[1], 1200);
}

TEST(a_blank_comment_or_short_line_is_skipped_never_guessed_at)
{
    fa_entry_t e;
    CHECK_EQ_I(fa_parse_line("", &e), 0);
    CHECK_EQ_I(fa_parse_line("   \r\n", &e), 0);
    CHECK_EQ_I(fa_parse_line("# retro-gameindex staged favourites", &e), 0);
    CHECK_EQ_I(fa_parse_line("C:\\Games\\Q\tC:\\Games\\Q\\a.cfg\tp.fav", &e), 0);
    /* a fingerprint with no colon is not a fingerprint */
    CHECK_EQ_I(fa_parse_line("C:\\G\tC:\\G\\a.cfg\tp.fav\t1234\t", &e), 0);
    /* an entry with NO accept list is legal - it can only ever be settled */
    CHECK_EQ_I(fa_parse_line("C:\\G\tC:\\G\\a.cfg\tp.fav\t12:ab", &e), 1);
    CHECK_EQ_I(e.naccept, 0);
}

TEST(the_accept_list_cannot_overrun_its_array)
{
    fa_entry_t e;
    char line[1024];
    int i;
    strcpy(line, "C:\\G\tC:\\G\\a.cfg\tp.fav\t12:ab\t");
    for (i = 0; i < 40; i++)
        strcat(line, i ? ",7:9" : "7:9");
    CHECK_EQ_I(fa_parse_line(line, &e), 1);
    CHECK_EQ_I((int)(e.naccept <= FA_MAX_ACCEPT), 1);
}

static void mk(fa_entry_t *e, unsigned long wl, unsigned long wc)
{
    memset(e, 0, sizeof(*e));
    e->want_len = wl; e->want_crc = wc;
    e->naccept = 2;
    e->acc_len[0] = 900;  e->acc_crc[0] = 0x111;   /* what we last wrote */
    e->acc_len[1] = 700;  e->acc_crc[1] = 0x222;   /* the library's own copy */
}

TEST(our_own_bytes_are_settled_and_nothing_is_written)
{
    fa_entry_t e; mk(&e, 1000, 0x999);
    CHECK_EQ_I(fa_decide(&e, 1, 1000, 0x999), FA_SETTLED);
}

TEST(a_state_we_put_there_or_rendered_from_is_restored)
{
    fa_entry_t e; mk(&e, 1000, 0x999);
    /* the file as the host last left it - the game rewrote it on exit */
    CHECK_EQ_I(fa_decide(&e, 1, 900, 0x111), FA_WRITE);
    /* the library's own copy - GAMESYNC put it back over ours */
    CHECK_EQ_I(fa_decide(&e, 1, 700, 0x222), FA_WRITE);
}

TEST(an_unrecognised_file_is_LEFT_ALONE)
{
    fa_entry_t e; mk(&e, 1000, 0x999);
    CHECK_EQ_I(fa_decide(&e, 1, 1234, 0x333), FA_FOREIGN);
    /* right length, different content, and vice versa: both are foreign.
     * Length alone was never enough - two renders of the same 16 slots differ
     * only in the addresses. */
    CHECK_EQ_I(fa_decide(&e, 1, 900, 0x444), FA_FOREIGN);
    CHECK_EQ_I(fa_decide(&e, 1, 901, 0x111), FA_FOREIGN);
}

TEST(a_missing_target_is_never_created_by_the_launcher_hook)
{
    /* "the file is not there" is the host's business: for several titles its
     * ABSENCE is the evidence that the build does not use that mechanism (a
     * WON Half-Life has no config\serverbrowser.vdf), and a favourites-only
     * skeleton would be worse than no file. */
    fa_entry_t e; mk(&e, 1000, 0x999);
    CHECK_EQ_I(fa_decide(&e, 0, 0, 0), FA_NO_TARGET);
}

TEST(a_launcher_dir_matches_its_title_in_either_direction)
{
    /* The Unreal family's launcher sits in <title>\System, a level BELOW the
     * install folder the index records; a Quake III launcher sits in the
     * install folder itself. Matching one way only applies nothing for half
     * the library. */
    CHECK_EQ_I(fa_dir_matches("C:\\Games\\Quake3", "C:\\Games\\Quake3"), 1);
    CHECK_EQ_I(fa_dir_matches("C:\\Games\\UnrealTournament",
                              "C:\\Games\\UnrealTournament\\System"), 1);
    CHECK_EQ_I(fa_dir_matches("C:\\Games\\UnrealTournament\\System",
                              "C:\\Games\\UnrealTournament"), 1);
    /* Windows paths: case and slash direction are not a difference */
    CHECK_EQ_I(fa_dir_matches("c:/games/quake3", "C:\\Games\\Quake3\\"), 1);
    /* ...but a sibling whose name merely starts the same is NOT inside it.
     * `UnrealTournament436` is a separate staged title with its own ini. */
    CHECK_EQ_I(fa_dir_matches("C:\\Games\\UnrealTournament",
                              "C:\\Games\\UnrealTournament436"), 0);
    CHECK_EQ_I(fa_dir_matches("C:\\Games\\Quake3", "D:\\Games\\Quake3"), 0);
    CHECK_EQ_I(fa_dir_matches("", "C:\\Games\\Quake3"), 0);
}

TEST(a_launcher_dir_arrives_with_the_quote_percent_dp0_escaped)
{
    /* `%~dp0` always ends with a backslash, so `"%~dp0"` reaches argv as
     * `C:\Games\Quake3-TeamArena"`. Measured on .240: without the trim the
     * launch pass considered 0 of 8 staged targets and said success. */
    char a[FA_PATH];
    strcpy(a, "C:\\Games\\Quake3-TeamArena\"");
    fa_trim_dir(a);
    CHECK(strcmp(a, "C:\\Games\\Quake3-TeamArena") == 0, a);
    CHECK_EQ_I(fa_dir_matches(a, "C:\\Games\\Quake3-TeamArena"), 1);

    strcpy(a, "  \"C:\\Games\\UnrealTournament\\System\\\"  ");
    fa_trim_dir(a);
    CHECK(strcmp(a, "C:\\Games\\UnrealTournament\\System") == 0, a);

    /* a bare drive stays a path */
    strcpy(a, "C:\\");
    fa_trim_dir(a);
    CHECK(strcmp(a, "C:\\") == 0, a);

    strcpy(a, "");
    fa_trim_dir(a);
    CHECK(a[0] == 0, "empty stays empty");
}

MUNIT_MAIN("favourites apply-at-launch (agent/shared/favapply.h, agent 1.104.0)",
    RUN(crc32_is_the_standard_reflected_one);
    RUN(an_index_line_parses_into_target_payload_and_fingerprints);
    RUN(a_blank_comment_or_short_line_is_skipped_never_guessed_at);
    RUN(the_accept_list_cannot_overrun_its_array);
    RUN(our_own_bytes_are_settled_and_nothing_is_written);
    RUN(a_state_we_put_there_or_rendered_from_is_restored);
    RUN(an_unrecognised_file_is_LEFT_ALONE);
    RUN(a_missing_target_is_never_created_by_the_launcher_hook);
    RUN(a_launcher_dir_matches_its_title_in_either_direction);
    RUN(a_launcher_dir_arrives_with_the_quote_percent_dp0_escaped);
)
