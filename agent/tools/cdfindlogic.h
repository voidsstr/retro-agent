/*
 * cdfindlogic.h - which CD drive holds the disc a launcher wants (CDFIND9.EXE).
 * Pure logic, no Windows calls: tests/native/test_cdfind.c compiles this file.
 *
 * WHY (2026-12-16). Four Voodoo 2 lane launchers need to know where DAEMON
 * Tools 3.47 put their disc: Rollcage's registry Source and Forsaken's IP name
 * the drive LETTER, and Kingpin, Forsaken and Incoming play from the MCI
 * cdaudio device, which opens the drive HKLM\...\MediaResources\mci\cdaudio
 * "Default Drive" names - a CD-drive INDEX in letter order, not a letter
 * (Kingpin's finding). Those were constants measured in the build VM (F:,
 * unit 1). DT takes the letter that was free when it was installed, so on .243
 * - or any box whose drives differ - a constant is a guess, and a wrong one
 * costs the game ("insert the CD") or its music. The finder asks Windows at
 * launch time instead: the CD-ROM drive whose volume label is the disc's own.
 */
#ifndef CDFINDLOGIC_H
#define CDFINDLOGIC_H

typedef struct {
    char letter;          /* 'A'..'Z', in letter order across the array */
    int is_cdrom;         /* GetDriveTypeA() == DRIVE_CDROM */
    const char *label;    /* the volume label, or 0: no disc, or unreadable */
} cdf_drive;

/* Nothing but spaces from here to the end. */
static int cdf_rest_blank(const char *s)
{
    while (*s == ' ')
        s++;
    return *s == 0;
}

/* A volume label equal to the wanted one: ASCII case-insensitive (Windows 98
 * may report an ISO 9660 label or a Joliet one, in either case), and trailing
 * spaces ignored on both (ISO 9660 pads the label with them). An empty or
 * all-space wanted label matches nothing - it would match every unlabelled
 * disc. Both strings are walked together, never measured first: CDFIND9 has no
 * C runtime, and gcc -Os turns a length loop into a call to strlen. */
static int cdf_label_eq(const char *have, const char *want)
{
    int any = 0;
    if (!have || !want)
        return 0;
    while (*have && *want) {
        char a = *have, b = *want;
        if (a >= 'a' && a <= 'z')
            a = (char)(a - 32);
        if (b >= 'a' && b <= 'z')
            b = (char)(b - 32);
        if (a != b)
            return 0;
        if (b != ' ')
            any = 1;
        have++;
        want++;
    }
    return any && cdf_rest_blank(have) && cdf_rest_blank(want);
}

/* The first CD-ROM drive in `d` (letter order) holding a disc labelled `want`:
 * its index in `d`, or -1. *unit gets the drive's position among the CD-ROM
 * drives - EMPTY ones count, they are drives to MCI too - with 0 the first:
 * the MCI cdaudio unit. Measured on Kingpin in the build VM: an empty ATAPI
 * E: and DT's F: -> Default Drive 1 plays from F:. A hard disk counts for
 * nothing, even one whose label happens to match. */
static int cdf_pick(const cdf_drive *d, int n, const char *want, int *unit)
{
    int i, cd = 0;
    if (unit)
        *unit = -1;
    for (i = 0; i < n; i++) {
        if (!d[i].is_cdrom)
            continue;
        if (cdf_label_eq(d[i].label, want)) {
            if (unit)
                *unit = cd;
            return i;
        }
        cd++;
    }
    return -1;
}

/* The answer as the two lines CDFIND9 writes for COMMAND.COM to CALL:
 *     set CDDRV=F
 *     set CDUNIT=01
 * CDUNIT is two hex digits, ready for a REGEDIT4 "hex:%CDUNIT%,00,00,00"
 * value (the launchers once wrote hex:0%DTUNIT%, which breaks at unit 10).
 * Returns the length written, or -1 (bad letter, bad unit, buffer too small). */
static int cdf_bat(char *out, int cch, char letter, int unit)
{
    static const char hexd[] = "0123456789ABCDEF";
    static const char a[] = "set CDDRV=";
    static const char b[] = "\r\nset CDUNIT=";
    int n = 0, i;
    if (letter >= 'a' && letter <= 'z')
        letter = (char)(letter - 32);
    if (!out || letter < 'A' || letter > 'Z' || unit < 0 || unit > 25
        || cch < (int)(sizeof(a) - 1 + 1 + sizeof(b) - 1 + 2 + 2 + 1))
        return -1;
    for (i = 0; a[i]; i++)
        out[n++] = a[i];
    out[n++] = letter;
    for (i = 0; b[i]; i++)
        out[n++] = b[i];
    out[n++] = hexd[(unit >> 4) & 15];
    out[n++] = hexd[unit & 15];
    out[n++] = '\r';
    out[n++] = '\n';
    out[n] = 0;
    return n;
}

#endif
