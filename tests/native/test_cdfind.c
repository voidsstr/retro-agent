/* test_cdfind.c - TRUE-SOURCE: compiles the REAL agent/tools/cdfindlogic.h,
 * the decision inside CDFIND9.EXE (2026-12-16).
 *
 * WHY. The Voodoo 2 lane's disc launchers told their games where DAEMON Tools
 * put the disc with constants measured in the build VM - F:, CD unit 1. DT
 * takes the letter that was free when it was installed, so on .243 those were
 * a guess, and a wrong one costs the game (Rollcage, Forsaken: "insert the
 * CD") or its music (Kingpin, Forsaken, Incoming play through MCI cdaudio,
 * whose Default Drive is a CD-drive INDEX). CDFIND9 asks Windows at launch
 * time for the CD-ROM drive whose volume label is the disc's own. What this
 * pins:
 *   - the label compare: case-insensitive, trailing pad spaces ignored, an
 *     empty label never matches (it would match every unlabelled disc);
 *   - the unit is the drive's position among the CD-ROM drives in letter
 *     order and EMPTY drives count (Kingpin, measured: an empty ATAPI E: and
 *     DT's F: -> Default Drive 1 plays from F:); hard disks never count;
 *   - the first match in letter order wins (a real disc in the physical drive
 *     is as good as the image);
 *   - the .bat text: "set CDDRV=F" / "set CDUNIT=01", CRLF, the unit as two
 *     hex digits for a REGEDIT4 hex: value - the old "hex:0%DTUNIT%" form
 *     breaks at unit 10.
 */
#include "munit.h"
#include <string.h>

#include "../../agent/tools/cdfindlogic.h"

static void t_label(void)
{
    CHECK(cdf_label_eq("FORSAKEN", "FORSAKEN") == 1, "exact");
    CHECK(cdf_label_eq("Incoming", "INCOMING") == 1, "case: the PVD says Incoming");
    CHECK(cdf_label_eq("revolt", "REVOLT") == 1, "a Joliet label may be lower case");
    CHECK(cdf_label_eq("KINGPIN    ", "KINGPIN") == 1, "ISO 9660 pads with spaces");
    CHECK(cdf_label_eq("KINGPIN", "KINGPIN  ") == 1, "and so may the argument");
    CHECK(cdf_label_eq("MIDTOWN", "MIDTOWNMADNESS") == 0, "a prefix is not a match");
    CHECK(cdf_label_eq("MIDTOWNMADNESS", "MIDTOWN") == 0, "nor the other way");
    CHECK(cdf_label_eq("MIDTOWN X", "MIDTOWN") == 0, "an interior space is part of it");
    CHECK(cdf_label_eq("RC CD", "RC CD") == 1, "interior spaces match exactly");
    CHECK(cdf_label_eq("", "") == 0, "an empty label matches nothing");
    CHECK(cdf_label_eq("   ", " ") == 0, "nor does an all-space one");
    CHECK(cdf_label_eq("", "FORSAKEN") == 0, "an unlabelled disc is not FORSAKEN");
    CHECK(cdf_label_eq(0, "FORSAKEN") == 0, "no disc");
    CHECK(cdf_label_eq("FORSAKEN", 0) == 0, "no argument");
}

static void t_pick(void)
{
    int unit = 99;
    /* .243-shaped: C: D: E: disks, an empty ATAPI drive, DT's drive after it */
    cdf_drive box[] = {
        {'C', 0, "SYSTEM"}, {'D', 0, "DATA"}, {'E', 0, "GAMES"},
        {'F', 1, 0}, {'G', 1, "FORSAKEN"},
    };
    CHECK(cdf_pick(box, 5, "FORSAKEN", &unit) == 4, "DT's drive");
    CHECK(unit == 1, "unit 1: the empty ATAPI drive is unit 0 - MCI counts it");

    /* the build VM: DT the only CD drive */
    cdf_drive vm[] = {{'C', 0, "W98"}, {'D', 0, "PAYLOAD"}, {'F', 1, "KINGPIN"}};
    CHECK(cdf_pick(vm, 3, "kingpin", &unit) == 2 && unit == 0, "the only CD drive is unit 0");

    /* the real disc in the physical drive comes first in letter order and wins */
    cdf_drive both[] = {{'C', 0, "W98"}, {'E', 1, "ROLLCAGE"}, {'F', 1, "ROLLCAGE"}};
    CHECK(cdf_pick(both, 3, "ROLLCAGE", &unit) == 1 && unit == 0, "first match wins");

    /* a hard disk whose label matches is not a CD drive and counts for nothing */
    cdf_drive disk[] = {{'C', 0, "INCOMING"}, {'E', 1, 0}, {'F', 1, "Incoming"}};
    CHECK(cdf_pick(disk, 3, "INCOMING", &unit) == 2 && unit == 1, "disks are skipped");

    /* not mounted: -1, and the unit says so too */
    cdf_drive none[] = {{'C', 0, "W98"}, {'E', 1, 0}, {'F', 1, "REVOLT"}};
    CHECK(cdf_pick(none, 3, "FORSAKEN", &unit) == -1 && unit == -1, "not found");
    CHECK(cdf_pick(none, 0, "FORSAKEN", &unit) == -1, "no drives at all");
    CHECK(cdf_pick(none, 3, "FORSAKEN", 0) == -1, "a NULL unit is allowed");
}

static void t_bat(void)
{
    char b[64];
    CHECK(cdf_bat(b, sizeof(b), 'F', 1) == 28, "length");
    CHECK(strcmp(b, "set CDDRV=F\r\nset CDUNIT=01\r\n") == 0, "the two lines, CRLF");
    CHECK(cdf_bat(b, sizeof(b), 'g', 0) > 0 && strcmp(b, "set CDDRV=G\r\nset CDUNIT=00\r\n") == 0,
          "a lower-case letter is upper-cased");
    CHECK(cdf_bat(b, sizeof(b), 'Z', 10) > 0 && strstr(b, "CDUNIT=0A\r\n") != 0,
          "unit 10 is hex 0A - the old hex:0%DTUNIT% wrote 010");
    CHECK(cdf_bat(b, sizeof(b), 'Z', 25) > 0 && strstr(b, "CDUNIT=19\r\n") != 0, "unit 25");
    CHECK(cdf_bat(b, sizeof(b), 'F', 26) == -1, "no unit past Z:");
    CHECK(cdf_bat(b, sizeof(b), 'F', -1) == -1, "the not-found unit is never written");
    CHECK(cdf_bat(b, sizeof(b), '3', 1) == -1, "not a drive letter");
    CHECK(cdf_bat(b, 28, 'F', 1) == -1, "no room for the NUL");
    CHECK(cdf_bat(b, 29, 'F', 1) == 28, "exactly enough room");
    CHECK(cdf_bat(0, 64, 'F', 1) == -1, "NULL");
}

MUNIT_MAIN("cdfind: which CD drive holds the disc (cdfindlogic.h)",
    RUN(t_label);
    RUN(t_pick);
    RUN(t_bat);
)
