/* test_desk_folders.c - TRUE-SOURCE: compiles the REAL agent/shared/deskset.h
 * "desktop FOLDERS" helpers (agent 1.102.0).
 *
 * WHY. The user asked for .243's DOS games "in a subfolder on the desktop"
 * (2026-12-15). launch.txt gained an optional 4th TAB column naming a desktop
 * folder; GAMESYNC makes the shortcut in <desktop>\<folder>\. What this pins:
 *   - the 4-column split, and that 1-, 2- and 3-column lines read as before;
 *   - which folder names are accepted (a bad one would make the .lnk path
 *     unwritable and the title would lose its icon);
 *   - claims are made RELATIVE to the desktop, so an icon moving into a folder
 *     claims "DOS Games\Doom.pif" and the old flat "Doom.pif" is left
 *     unclaimed - the end-of-run sweep moves it away (the migration);
 *   - a folder entry and a flat entry of the same file name are different.
 */
#include "munit.h"
#include <string.h>
#include <stdio.h>

#include "../../agent/shared/deskset.h"

static int split(const char *in, char *t, char *d, char *i, char *f)
{
    char buf[512], *a, *b, *c, *e;
    int ok;
    snprintf(buf, sizeof(buf), "%s", in);
    ok = ds_launch_split(buf, &a, &b, &c, &e);
    if (ok) {
        strcpy(t, a); strcpy(d, b); strcpy(i, c); strcpy(f, e);
    }
    return ok;
}

TEST(four_columns_split)
{
    char t[256], d[256], i[256], f[256];
    CHECK(split("Play Dark Forces.bat\tDark Forces\tDARKFRC.ICO\tDOS Games\r\n", t, d, i, f), "data");
    CHECK(!strcmp(t, "Play Dark Forces.bat"), t);
    CHECK(!strcmp(d, "Dark Forces"), d);
    CHECK(!strcmp(i, "DARKFRC.ICO"), i);
    CHECK(!strcmp(f, "DOS Games"), f);
}

TEST(older_lines_read_exactly_as_before)
{
    char t[256], d[256], i[256], f[256];
    CHECK(split("Play Doom.bat\tDoom\tDOOM.ICO", t, d, i, f), "3 cols");
    CHECK(!strcmp(i, "DOOM.ICO") && !f[0], "icon kept whole, no folder");
    CHECK(split("game.exe\tGame", t, d, i, f), "2 cols");
    CHECK(!strcmp(d, "Game") && !i[0] && !f[0], "no icon, no folder");
    CHECK(split("  game.exe", t, d, i, f), "1 col, leading blanks");
    CHECK(!strcmp(t, "game.exe") && !d[0] && !i[0] && !f[0], "target only");
    CHECK(split("AGAIN\\BUBBA.BAT\tRedneck\tAGAIN\\BUBBA.ICO", t, d, i, f), "paths");
    CHECK(!strcmp(i, "AGAIN\\BUBBA.ICO"), "a backslash in the icon path is untouched");
}

TEST(comments_and_blanks_are_not_data)
{
    char t[256], d[256], i[256], f[256];
    CHECK(!split("# DOS game staged for Windows 9x", t, d, i, f), "comment");
    CHECK(!split("", t, d, i, f), "blank");
    CHECK(!split("   \t ", t, d, i, f), "whitespace");
}

TEST(a_fifth_column_is_ignored_and_tails_trimmed)
{
    char t[256], d[256], i[256], f[256];
    CHECK(split("a.bat\tA \tA.ICO \tDOS Games \tfuture\textra", t, d, i, f), "5+ cols");
    CHECK(!strcmp(f, "DOS Games"), f);
    CHECK(!strcmp(d, "A") && !strcmp(i, "A.ICO"), "trailing blanks trimmed");
    CHECK(split("a.bat\t\t\tDOS Games", t, d, i, f), "empty middle columns");
    CHECK(!d[0] && !i[0] && !strcmp(f, "DOS Games"), "folder still read");
}

TEST(folder_names)
{
    CHECK(ds_folder_ok("DOS Games"), "plain");
    CHECK(ds_folder_ok("DOS Flight Sims"), "plain 2");
    CHECK(!ds_folder_ok(""), "empty");
    CHECK(!ds_folder_ok(NULL), "null");
    CHECK(!ds_folder_ok("Games\\DOS"), "two levels");
    CHECK(!ds_folder_ok("a/b"), "slash");
    CHECK(!ds_folder_ok(".."), "dot-dot");
    CHECK(!ds_folder_ok(".hidden"), "leading dot");
    CHECK(!ds_folder_ok("Games."), "trailing dot - Explorer strips it");
    CHECK(!ds_folder_ok(" Games"), "leading blank");
    CHECK(!ds_folder_ok("Games "), "trailing blank");
    CHECK(!ds_folder_ok("C:"), "colon");
    CHECK(!ds_folder_ok("What?"), "question mark");
    CHECK(!ds_folder_ok("a\tb"), "control char");
    CHECK(ds_folder_ok("0123456789012345678901234567890123456789012345678901234567890123"), "64");
    CHECK(!ds_folder_ok("01234567890123456789012345678901234567890123456789012345678901234"), "65");
}

TEST(claims_are_relative_to_the_desktop)
{
    char buf[260];
    const char *desk = "C:\\WINDOWS\\All Users\\Desktop";
    CHECK(!strcmp(ds_rel_name(desk, "C:\\WINDOWS\\All Users\\Desktop\\DOS Games\\Doom.pif", buf, sizeof buf),
                  "DOS Games\\Doom.pif"), "in a folder");
    CHECK(!strcmp(ds_rel_name(desk, "c:\\windows\\ALL USERS\\desktop\\Doom.pif", buf, sizeof buf),
                  "Doom.pif"), "flat, other case");
    CHECK(!strcmp(ds_rel_name(desk, "C:\\WINDOWS\\Desktop\\Doom.pif", buf, sizeof buf),
                  "Doom.pif"), "another desktop: bare name, as before");
    CHECK(!strcmp(ds_rel_name("", "C:\\X\\Doom.pif", buf, sizeof buf), "Doom.pif"),
          "no sample taken yet: bare name, as before");
    CHECK(!strcmp(ds_rel_name(desk, "C:\\WINDOWS\\All Users\\Desktop2\\Doom.pif", buf, sizeof buf),
                  "Doom.pif"), "a sibling with the desktop as a PREFIX is not below it");
    CHECK(!strcmp(ds_rel_name(desk, "C:\\WINDOWS\\All Users\\Desktop\\DOS Games\\Doom.pif", buf, 8),
                  "Doom.pif"), "does not fit: bare name, never truncated");
}

/* The migration, end to end through the set: the flat icon of a title that
 * now lives in a folder is swept; its folder icon is claimed and stays; a
 * stale icon in our folder is swept; a flat icon still written stays. */
TEST(moving_into_a_folder_sweeps_the_flat_icon)
{
    static ds_set_t s;
    int i, flat = -1, inf = -1, stale = -1, other = -1;
    ds_reset(&s);
    ds_add(&s, "Doom.pif", DS_COMMON);                 /* before: flat */
    ds_add(&s, "Quake II.lnk", DS_COMMON);             /* a Windows game */
    ds_add(&s, "DOS Games\\Wolfenstein 3D.pif", DS_COMMON);  /* no longer staged */
    ds_add(&s, "DOS Games\\Doom.pif", DS_COMMON);      /* already moved once */
    CHECK(ds_claim(&s, "DOS Games\\Doom.pif", DS_COMMON, 1) == 0, "rewrite of a sampled folder icon");
    CHECK(ds_claim(&s, "Quake II.lnk", DS_COMMON, 1) == 0, "rewrite flat");
    CHECK(ds_claim(&s, "DOS Games\\Dark Forces.pif", DS_COMMON, 1) == 1, "new icon in the folder");
    for (i = 0; i < s.n; i++) {
        if (!strcmp(s.e[i].name, "Doom.pif")) flat = i;
        if (!strcmp(s.e[i].name, "DOS Games\\Doom.pif")) inf = i;
        if (!strcmp(s.e[i].name, "DOS Games\\Wolfenstein 3D.pif")) stale = i;
        if (!strcmp(s.e[i].name, "Quake II.lnk")) other = i;
    }
    CHECK(flat >= 0 && inf >= 0 && stale >= 0 && other >= 0, "all sampled");
    CHECK_EQ_U(ds_sweep_bits(&s.e[flat]), DS_COMMON);   /* the old flat icon goes */
    CHECK_EQ_U(ds_sweep_bits(&s.e[stale]), DS_COMMON);  /* stale folder icon goes */
    CHECK_EQ_U(ds_sweep_bits(&s.e[inf]), 0);            /* kept */
    CHECK_EQ_U(ds_sweep_bits(&s.e[other]), 0);          /* kept */
}

MUNIT_MAIN("gamesync: launch.txt desktop folders",
    RUN(four_columns_split);
    RUN(older_lines_read_exactly_as_before);
    RUN(comments_and_blanks_are_not_data);
    RUN(a_fifth_column_is_ignored_and_tails_trimmed);
    RUN(folder_names);
    RUN(claims_are_relative_to_the_desktop);
    RUN(moving_into_a_folder_sweeps_the_flat_icon);
)
